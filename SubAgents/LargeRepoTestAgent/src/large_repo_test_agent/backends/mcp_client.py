from __future__ import annotations

import asyncio
import concurrent.futures
import json
import queue
import threading
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ..util import AgentError


class ToolClient:
    """Keep one official MCP SDK session alive for a Repository operation scope."""

    def __init__(self, command: list[str], env: dict, timeout: int, max_bytes: int):
        self.command, self.env = command, env
        self.timeout, self.max_bytes = timeout, max_bytes
        self.pending: queue.Queue = queue.Queue()
        self.ready: concurrent.futures.Future = concurrent.futures.Future()
        self.closed = False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        try:
            self.tools = self.ready.result(timeout=timeout)
        except Exception as exc:
            self.close()
            raise AgentError("backend_unavailable", f"MCP initialization failed: {exc}") from exc

    def _run(self):
        try:
            asyncio.run(self._serve())
        except Exception as exc:
            if not self.ready.done():
                self.ready.set_exception(exc)
            while not self.pending.empty():
                item = self.pending.get_nowait()
                if item and not item[2].done():
                    item[2].set_exception(exc)

    async def _serve(self):
        params = StdioServerParameters(command=self.command[0], args=self.command[1:], env=self.env)
        async with (
            stdio_client(params) as (read, write),
            ClientSession(
                read, write, read_timeout_seconds=timedelta(seconds=self.timeout)
            ) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            self.ready.set_result({tool.name: tool.inputSchema for tool in tools.tools})
            while True:
                item = await asyncio.to_thread(self.pending.get)
                if item is None:
                    return
                name, arguments, future = item
                try:
                    result = await session.call_tool(name, arguments)
                    encoded = result.model_dump_json()
                    if len(encoded.encode()) > self.max_bytes:
                        raise AgentError("backend_response_limit", "MCP result exceeds byte budget")
                    if result.isError:
                        raise AgentError("backend_tool_error", encoded[:1000])
                    structured = getattr(result, "structuredContent", None)
                    if structured is None:
                        texts = [item.text for item in result.content if item.type == "text"]
                        if len(texts) != 1:
                            raise AgentError(
                                "backend_protocol", "Expected one structured JSON tool result"
                            )
                        structured = json.loads(texts[0])
                    if not future.done():
                        future.set_result(structured)
                except Exception as exc:
                    if not future.done():
                        future.set_exception(exc)

    def call(self, name: str, arguments: dict):
        if name not in self.tools:
            raise AgentError("backend_capability_unavailable", f"MCP does not expose {name}")
        if self.closed or not self.thread.is_alive():
            raise AgentError("backend_unavailable", "MCP session is closed")
        future: concurrent.futures.Future = concurrent.futures.Future()
        self.pending.put((name, arguments, future))
        try:
            return future.result(timeout=self.timeout + 2)
        except AgentError:
            raise
        except Exception as exc:
            raise AgentError("backend_request_failed", f"{name}: {exc}") from exc

    def close(self):
        if not self.closed:
            self.closed = True
            self.pending.put(None)
            self.thread.join(timeout=self.timeout + 10)

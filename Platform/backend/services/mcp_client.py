"""Lightweight MCP stdio client for calling MCP server tools from platform Python.

This client does NOT depend on any MCP SDK. It communicates with MCP servers
via JSON-RPC over stdio, supporting:
  - initialize / notifications/initialized handshake
  - tools/call request
  - structuredContent or content[0].text response parsing

Used by D2C platform nodes (figma-fetch / build / fidelity-score) to call
anchor-d2c-mcp and deveco-mcp directly, bypassing the Agent process which
runs with --pure (MCP disabled).

Key design decisions:
- Uses subprocess.Popen (NOT asyncio subprocess) because Windows
  ProactorEventLoop's asyncio subprocess pipe reads have unreliable timeout
  cancellation.
- Two dedicated daemon threads handle stdout and stderr: stdout pushes
  complete lines to a queue.Queue; stderr buffers lines into a list.
- The async consumer polls stdout_queue with non-blocking get_nowait() +
  asyncio.sleep(). This avoids run_in_executor entirely, so there are zero
  thread pool workers consumed regardless of how long we wait. (Earlier
  versions used run_in_executor + wait_for or run_in_executor(queue.get,
  timeout), which exhausted the default ThreadPoolExecutor and caused
  deadlocks.)
- stdin writes are synchronous (small JSON lines, never block meaningfully).
- stderr is buffered for error messages and dumped to on_log in finally.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import queue as _queue
import shutil
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _tail_stderr(lines: list[str], max_chars: int = 2000) -> str:
    """Join stderr lines, keeping only the last max_chars characters."""
    if not lines:
        return ""
    text = "\n".join(lines)
    return text[-max_chars:] if len(text) > max_chars else text


def _resolve_command(command: List[str]) -> tuple[List[str], bool, Optional[dict]]:
    """Resolve the executable path for the first element of command.

    Returns (resolved_command, use_shell, creationflags).
    On Windows, `npx`/`npm` are `.cmd` shims; shutil.which resolves them.
    """
    if not command:
        return command, False, None
    exe = command[0]
    resolved = shutil.which(exe)
    if resolved:
        return [resolved] + command[1:], False, None
    if sys.platform == "win32":
        return command, True, None
    return command, False, None


class McpStdioClient:
    """Lightweight MCP stdio client for calling MCP server tools.

    Supports two modes:
    - call_tool: one-shot (spawn → init → call → kill)
    - call_tools: multi-call (spawn → init → call N tools → kill), sharing
      one server process and LSP/build state across calls
    """

    def __init__(
        self,
        task_supervisor=None,
        task_id: Optional[str] = None,
        node_id: Optional[str] = None,
    ) -> None:
        self._task_supervisor = task_supervisor
        self._task_id = task_id
        self._node_id = node_id

    async def call_tools(
        self,
        command: List[str],
        tool_calls: List[Dict[str, Any]],
        env: Optional[Dict[str, str]] = None,
        on_log=None,
    ) -> List[Dict[str, Any]]:
        """Start MCP server once, call multiple tools, return list of results.

        Args:
            command: Command to start MCP server
            tool_calls: List of {tool_name, arguments, timeout} dicts
            env: Extra environment variables
            on_log: Optional async callback for status logs

        Returns:
            List of parsed result dicts, one per tool_call
        """
        merged_env = {**os.environ, **(env or {})}
        resolved_cmd, use_shell, creationflags = _resolve_command(command)

        logger.info("MCP spawn (multi): %s (shell=%s)", resolved_cmd, use_shell)
        if on_log:
            await on_log(f"Spawning MCP: {resolved_cmd[0]}")

        stderr_lines: list[str] = []

        # stderr lines are pushed to stdout_queue as well so the async
        # consumer can forward them to on_log in real time. We tag them
        # with a sentinel prefix so the consumer can distinguish stderr
        # from JSON-RPC stdout responses.
        STDERR_SENTINEL = "__STDERR__:"

        # On Windows, CREATE_NEW_PROCESS_GROUP is required for the MCP server
        # (Node.js) to correctly write JSON-RPC responses back to the stdout
        # pipe. Without it, the child process may inherit the parent's console
        # group and redirect output away from the pipe.
        _creationflags = creationflags or 0
        if sys.platform == "win32":
            _creationflags |= subprocess.CREATE_NEW_PROCESS_GROUP

        try:
            session_kwargs = (
                {"start_new_session": True}
                if sys.platform != "win32"
                else {}
            )
            proc = subprocess.Popen(
                resolved_cmd if not use_shell else subprocess.list2cmdline(resolved_cmd),
                shell=use_shell,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=merged_env,
                creationflags=_creationflags,
                **session_kwargs,
            )
        except Exception as e:
            raise RuntimeError(f"Failed to start MCP server: {e}")

        if self._task_supervisor is not None and self._task_id:
            self._task_supervisor.register_process(
                self._task_id,
                proc,
                node_id=self._node_id,
                name=f"mcp-{resolved_cmd[0]}",
                owner="command",
            )

        if on_log:
            await on_log(f"MCP process started (pid={proc.pid})")

        stdout_queue: _queue.Queue = _queue.Queue()
        reader_stop = threading.Event()

        STDERR_SENTINEL = "__STDERR__:"
        STDOUT_READER_SENTINEL = "__STDOUT_READER__:"

        def _stdout_reader():
            try:
                while not reader_stop.is_set():
                    line = proc.stdout.readline()
                    if not line:
                        stdout_queue.put(None)
                        return
                    stdout_queue.put(line)
            except Exception as e:
                logger.warning("stdout reader thread error: %s", e)
                stdout_queue.put(None)

        reader_thread = threading.Thread(target=_stdout_reader, daemon=True)
        reader_thread.start()

        def _stderr_reader():
            try:
                for raw in proc.stderr:
                    line = raw.decode(errors="replace").rstrip()
                    if not line:
                        continue
                    stderr_lines.append(line)
                    logger.info("MCP stderr: %s", line[:300])
                    stdout_queue.put((STDERR_SENTINEL + line).encode())
            except Exception as e:
                logger.warning("stderr reader thread error: %s", e)

        stderr_thread = threading.Thread(target=_stderr_reader, daemon=True)
        stderr_thread.start()

        results: List[Dict[str, Any]] = []
        try:
            async def send_and_wait(req: Dict[str, Any], req_timeout: int) -> Dict[str, Any]:
                line = (json.dumps(req) + "\n").encode()
                logger.info("MCP -> %s", line.decode().strip())
                if on_log:
                    try:
                        await on_log(f"[mcp-send] {req.get('method')} (id={req.get('id')})")
                    except Exception:
                        pass
                    if req.get("method") == "tools/call" and req.get("params", {}).get("arguments"):
                        try:
                            args_preview = json.dumps(req["params"]["arguments"], ensure_ascii=False)[:800]
                            await on_log(f"[mcp-send] arguments: {args_preview}")
                        except Exception:
                            pass

                try:
                    proc.stdin.write(line)
                    proc.stdin.flush()
                except Exception as e:
                    logger.error("MCP stdin write failed: %s", e)
                    raise RuntimeError(f"Failed to write to MCP stdin. stderr: {_tail_stderr(stderr_lines)}")
                if on_log:
                    try:
                        await on_log(f"[mcp-sent] {req.get('method')} flushed to stdin")
                    except Exception:
                        pass

                # If this tools/call passes a log_path, the MCP server will
                # stream subprocess output to that file (e.g. hvigor build
                # log). We tail the file in real time so the user can see
                # build progress instead of a dead "waiting for response"
                # line for minutes.
                log_path = None
                if req.get("method") == "tools/call":
                    log_path = req.get("params", {}).get("arguments", {}).get("log_path")
                log_pos = 0
                log_read_interval = 2.0  # seconds between file tail polls
                last_log_read = 0.0
                log_tail_announced = False

                elapsed = 0
                heartbeat_interval = 15
                poll_interval = 0.5
                first_wait_logged = False
                got_last_heartbeat = -1
                while elapsed < req_timeout:
                    if not first_wait_logged and on_log:
                        first_wait_logged = True
                        try:
                            await on_log(f"[mcp-recv] waiting for response to {req.get('method')} (timeout={req_timeout}s)")
                        except Exception:
                            pass

                    while True:
                        try:
                            line_bytes = stdout_queue.get_nowait()
                        except _queue.Empty:
                            break

                        if line_bytes is None:
                            raise RuntimeError(
                                f"MCP server closed stdout unexpectedly. stderr: {_tail_stderr(stderr_lines)}"
                            )

                        decoded = line_bytes.decode(errors="replace").strip()
                        if not decoded:
                            continue

                        # stderr lines are forwarded in real time (tagged with sentinel)
                        if decoded.startswith(STDERR_SENTINEL):
                            stderr_line = decoded[len(STDERR_SENTINEL):]
                            if on_log:
                                try:
                                    await on_log(f"[mcp-stderr] {stderr_line}")
                                except Exception:
                                    pass
                            continue

                        logger.info("MCP <- %s", decoded)
                        # Log every raw stdout line in full so we can see
                        # the complete server output (JSON-RPC, notifications,
                        # server→client requests, plain text, etc.)
                        if on_log:
                            try:
                                await on_log(f"[mcp-recv] raw: {decoded}")
                            except Exception:
                                pass
                        try:
                            msg = json.loads(decoded)
                        except json.JSONDecodeError:
                            continue

                        # Intercept server→client requests (these have a
                        # "method" and an "id"). @deveco-codegenie/mcp sends
                        # roots/list right after initialized and blocks until
                        # we reply; if we don't reply, subsequent tools/call
                        # hang forever. We auto-reply with env.PROJECT_PATH
                        # (callers like d2c_service inject this before
                        # spawning), falling back to the Python process cwd
                        # if unset.
                        if "method" in msg and "id" in msg and msg.get("id") is not None:
                            req_method = msg["method"]
                            req_id = msg["id"]
                            if req_method == "roots/list":
                                project_root = env.get("PROJECT_PATH") or os.getcwd()
                                roots_uri = "file://" + project_root.replace("\\", "/")
                                reply = {
                                    "jsonrpc": "2.0",
                                    "id": req_id,
                                    "result": {
                                        "roots": [
                                            {"uri": roots_uri, "name": "project"}
                                        ]
                                    },
                                }
                                try:
                                    proc.stdin.write((json.dumps(reply) + "\n").encode())
                                    proc.stdin.flush()
                                    logger.info("MCP -> (roots/list reply id=%s) %s", req_id, roots_uri)
                                    if on_log:
                                        await on_log(f"[mcp-send] roots/list reply (id={req_id}): {project_root}")
                                except Exception as e:
                                    logger.error("MCP roots/list reply failed: %s", e)
                                continue
                            else:
                                # Unknown server request — log it
                                if on_log:
                                    try:
                                        await on_log(f"[mcp-req] server sent {req_method} (id={req_id}) — not handled")
                                    except Exception:
                                        pass
                                continue

                        # Check if this is the response to our request
                        if msg.get("id") == req["id"]:
                            return msg
                        # Or a notification
                        method = msg.get("method", "")
                        if method and on_log:
                            try:
                                await on_log(f"[mcp-notif] {method}")
                            except Exception:
                                pass

                    await asyncio.sleep(poll_interval)
                    elapsed += poll_interval

                    # Tail log_path file — DISABLED for now. The repeated
                    # await on_log calls after hvigor completes appear to
                    # block the consumer from picking up the MCP JSON-RPC
                    # response sitting in stdout_queue, even when batched
                    # into a single message. We'll re-enable this once the
                    # root cause is confirmed.
                    # if log_path and elapsed - last_log_read >= log_read_interval:
                    #     ...

                    if proc.poll() is not None:
                        raise RuntimeError(
                            f"MCP server process exited (code={proc.returncode}) while waiting for '{req.get('method')}' response. stderr: {_tail_stderr(stderr_lines)}"
                        )

                    whole_secs = int(elapsed)
                    if whole_secs > 0 and whole_secs % heartbeat_interval == 0 and whole_secs != got_last_heartbeat:
                        got_last_heartbeat = whole_secs
                        if on_log:
                            try:
                                await on_log(f"Waiting for '{req.get('method')}' response... ({whole_secs}s elapsed)")
                            except Exception:
                                pass

                raise RuntimeError(
                    f"MCP server timed out ({req_timeout}s) waiting for response to '{req.get('method')}' (id={req.get('id')})"
                )

            # 1. Initialize handshake
            if on_log:
                await on_log("Sending initialize handshake...")
            init_resp = await send_and_wait({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "d2c-platform", "version": "1.0"},
                },
            }, 120)
            if "error" in init_resp:
                raise RuntimeError(f"MCP initialize error: {init_resp['error']}")

            # 2. notifications/initialized
            notif_line = (json.dumps({
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
            }) + "\n").encode()
            logger.info("MCP -> (notification) %s", notif_line.decode().strip())
            if on_log:
                await on_log("[mcp-send] notifications/initialized")
            try:
                proc.stdin.write(notif_line)
                proc.stdin.flush()
            except Exception as e:
                logger.error("MCP stdin write (notif) failed: %s", e)
                raise RuntimeError(f"Failed to send notifications/initialized. stderr: {_tail_stderr(stderr_lines)}")
            # Give the MCP server time to process the initialized notification
            # before sending the first tools/call (matches diag script behavior).
            await asyncio.sleep(1)

            # 3. Call each tool in sequence
            next_id = 2
            for tc in tool_calls:
                tool_name = tc["tool_name"]
                arguments = tc.get("arguments", {})
                timeout = tc.get("timeout", 120)

                # Optional delay BEFORE calling this tool. Useful when a
                # tool kicks off an async device-side operation (e.g.
                # `start_app` booting an emulator) and the next tool
                # (screenshot / get_app_ui_tree) needs the app to be
                # fully ready before it can capture anything meaningful.
                # The delay keeps the MCP session alive (unlike
                # re-spawning between calls), so the server's internal
                # device state is preserved.
                pre_delay = tc.get("pre_delay")
                if pre_delay:
                    if on_log:
                        await on_log(f"[mcp-wait] Sleeping {pre_delay}s before {tool_name} (letting the device settle)...")
                    await asyncio.sleep(pre_delay)

                # Special pseudo-tool name: __list__ means "call tools/list"
                # instead of tools/call. Used to inspect available tools
                # for debugging.
                if tool_name == "__list__":
                    if on_log:
                        await on_log("Calling tools/list...")
                    list_resp = await send_and_wait({
                        "jsonrpc": "2.0",
                        "id": next_id,
                        "method": "tools/list",
                        "params": {},
                    }, timeout)
                    next_id += 1
                    if "error" in list_resp:
                        results.append({"error": list_resp["error"]})
                        continue
                    tools = list_resp.get("result", {}).get("tools", [])
                    tool_names = [t.get("name", "") for t in tools]
                    if on_log:
                        await on_log(f"[mcp-recv] Available tools: {tool_names}")
                    logger.info("MCP available tools: %s", tool_names)
                    results.append({"tools": tools, "tool_names": tool_names})
                    continue

                if on_log:
                    await on_log(f"Calling tool: {tool_name} with args: {list(arguments.keys())}")

                # Retry configuration (per-tool-call). When the tool
                # returns an error whose message contains `retry_on`,
                # we sleep `retry_delay` seconds and re-send the same
                # tools/call, up to `retry_max` times. All retries stay
                # in the SAME MCP session — the server process is NOT
                # killed — so any device state it's tracking (e.g. an
                # emulator mid-boot) keeps progressing. This is critical
                # for `start_app`, which can return
                # "Device error: Timeout waiting for emulator to start"
                # while the emulator is still booting in the background;
                # a retry a few seconds later catches it ready.
                # `retry_on` accepts either a single string or a list of
                # strings; a response matches if ANY entry is a substring
                # (case-insensitive). This lets start_app retry on both
                # JSON-RPC "Timeout waiting for emulator to start" and
                # content-text "failed to start ability" / "Error Code".
                retry_on_raw = tc.get("retry_on")
                if isinstance(retry_on_raw, (list, tuple)):
                    retry_on_list = [str(x) for x in retry_on_raw]
                elif isinstance(retry_on_raw, str) and retry_on_raw:
                    retry_on_list = [retry_on_raw]
                else:
                    retry_on_list = []
                retry_delay = tc.get("retry_delay", 5)
                retry_max = tc.get("retry_max", 1)
                attempt_num = 0

                while True:
                    tool_resp = await send_and_wait({
                        "jsonrpc": "2.0",
                        "id": next_id,
                        "method": "tools/call",
                        "params": {
                            "name": tool_name,
                            "arguments": arguments,
                        },
                    }, timeout)
                    next_id += 1

                    if "error" in tool_resp:
                        err_msg = str(tool_resp.get("error", {}).get("message", ""))
                        # If the tool name is wrong, list available tools
                        # to help debug (no retry for this case).
                        if "tool not found" in err_msg.lower():
                            try:
                                list_resp = await send_and_wait({
                                    "jsonrpc": "2.0",
                                    "id": next_id,
                                    "method": "tools/list",
                                    "params": {},
                                }, 10)
                                next_id += 1
                                tools = list_resp.get("result", {}).get("tools", [])
                                tool_names = [t.get("name", "") for t in tools]
                                if on_log:
                                    await on_log(f"[mcp-debug] Available tools: {tool_names}")
                                logger.info("MCP available tools: %s", tool_names)
                            except Exception:
                                pass
                            results.append({"error": tool_resp["error"]})
                            break

                        # Retry if the error message matches retry_on.
                        if (retry_on_list and attempt_num < retry_max
                                and any(p.lower() in err_msg.lower() for p in retry_on_list)):
                            attempt_num += 1
                            if on_log:
                                await on_log(
                                    f"[mcp-retry] {tool_name} returned error matching "
                                    f"{retry_on_list}; retrying in {retry_delay}s "
                                    f"(attempt {attempt_num}/{retry_max})..."
                                )
                            await asyncio.sleep(retry_delay)
                            continue  # re-send the same tools/call

                        # No retry configured, or retries exhausted — record + move on.
                        results.append({"error": tool_resp["error"]})
                        break
                    # Success — fall through to parse result below.
                    break

                # ── Content-text retry ──────────────────────────────────
                # Some MCP tools return a JSON-RPC `result` (no `error`
                # field) whose content[0].text mixes a success line with a
                # failure line. DevEco's `start_app` does this: it returns
                # "Application installed and started successfully on
                # emulator\n... Start Output:\nerror: failed to start
                # ability.\nError Code:10106102 ..." with no isError flag,
                # so the JSON-RPC-error retry path above never fires. To
                # retry these "partial failure" responses in the same
                # session, we match `retry_on` against content[0].text too.
                if retry_on_list and attempt_num < retry_max:
                    _result_preview = tool_resp.get("result", {}) or {}
                    _content = _result_preview.get("content") if isinstance(_result_preview, dict) else None
                    _content_text = ""
                    if isinstance(_content, list):
                        for _c in _content:
                            if isinstance(_c, dict) and _c.get("type") == "text":
                                _content_text = _c.get("text", "") or ""
                                break
                    elif isinstance(_result_preview, dict) and isinstance(_result_preview.get("text"), str):
                        _content_text = _result_preview["text"]
                    if _content_text and any(p.lower() in _content_text.lower() for p in retry_on_list):
                        attempt_num += 1
                        if on_log:
                            await on_log(
                                f"[mcp-retry] {tool_name} returned content text "
                                f"matching {retry_on_list}; retrying in {retry_delay}s "
                                f"(attempt {attempt_num}/{retry_max})..."
                            )
                        await asyncio.sleep(retry_delay)
                        continue  # re-send the same tools/call

                # 4. Parse result
                result = tool_resp.get("result", {})
                logger.info("MCP tool '%s' result keys: %s", tool_name, list(result.keys()) if isinstance(result, dict) else type(result).__name__)
                if on_log:
                    try:
                        result_keys = list(result.keys()) if isinstance(result, dict) else type(result).__name__
                        await on_log(f"[mcp-recv] result keys: {result_keys}")
                    except Exception:
                        pass
                structured = result.get("structuredContent")
                if structured:
                    results.append(structured)
                    continue
                content = result.get("content", [])
                # Log content structure to debug when MCP returns non-structured output.
                if on_log:
                    try:
                        if isinstance(content, list):
                            items_info = [{"type": c.get("type"), "has_text": bool(c.get("text")), "text_len": len(c.get("text", ""))} for c in content if isinstance(c, dict)]
                            await on_log(f"[mcp-recv] content is list, items: {items_info}")
                        else:
                            await on_log(f"[mcp-recv] content type: {type(content).__name__}")
                    except Exception:
                        pass
                if content and isinstance(content, list) and content[0].get("text"):
                    raw_text = content[0]["text"]
                    if on_log:
                        try:
                            preview = raw_text[:500].replace('\n', '\\n')
                            await on_log(f"[mcp-recv] content[0].text (first 500): {preview}")
                        except Exception:
                            pass
                    try:
                        parsed = json.loads(raw_text)
                        # Preserve isError flag even if the server returned
                        # JSON-structured content, so callers can tell a
                        # failed build (isError=true) from a successful one.
                        if isinstance(parsed, dict):
                            parsed.setdefault("isError", bool(result.get("isError", False)))
                            if result.get("isError"):
                                parsed["isError"] = True
                        results.append(parsed)
                    except (json.JSONDecodeError, TypeError):
                        # Non-JSON text — preserve the raw text AND the
                        # isError flag so build_project can parse the
                        # hvigor output for ArkTS errors.
                        results.append({
                            "text": raw_text,
                            "isError": bool(result.get("isError", False)),
                            "content": content,
                        })
                    continue
                # No content[0].text but isError was set — surface it so
                # callers don't silently treat an error as success.
                if result.get("isError"):
                    results.append({
                        "text": "",
                        "isError": True,
                        "content": content or [],
                    })
                    continue
                results.append({})

            return results

        finally:
            reader_stop.set()
            # On Windows, proc.kill() only kills the immediate child (npx.CMD),
            # not the MCP server (node.exe) or its spawned subprocesses
            # (ArkTSCheck LSP server). Use taskkill /T /F to kill the entire
            # process tree so no orphan node.exe processes remain holding
            # stdin/stdout pipes.
            supervised = False
            if self._task_supervisor is not None and self._task_id:
                supervised = await self._task_supervisor.terminate_process(
                    self._task_id,
                    proc.pid,
                )
                self._task_supervisor.unregister_process(
                    self._task_id,
                    proc.pid,
                )
            if not supervised and sys.platform == "win32":
                try:
                    subprocess.run(
                        ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                        capture_output=True, timeout=10,
                    )
                except Exception:
                    pass
            if not supervised:
                try:
                    if sys.platform != "win32":
                        os.killpg(os.getpgid(proc.pid), 9)
                    else:
                        proc.kill()
                except Exception:
                    pass
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
            try:
                proc.stdout.close()
            except Exception:
                pass
            try:
                proc.stderr.close()
            except Exception:
                pass
            try:
                proc.stdin.close()
            except Exception:
                pass
            reader_thread.join(timeout=0.5)
            stderr_thread.join(timeout=0.5)
            if stderr_lines and on_log:
                try:
                    await on_log(f"[mcp-stderr] tail:\n{_tail_stderr(stderr_lines)}")
                except Exception:
                    pass

    async def call_tool(
        self,
        command: List[str],
        tool_name: str,
        arguments: Dict[str, Any],
        env: Optional[Dict[str, str]] = None,
        timeout: int = 120,
        on_log=None,
    ) -> Dict[str, Any]:
        """Start MCP server, initialize, call tool, return structured result.

        Args:
            command: Command to start MCP server, e.g. ["npx", "-y", "anchor-d2c-mcp@latest", "stdio"]
            tool_name: Tool name to call, e.g. "figma_to_code_convert"
            arguments: Tool arguments dict
            env: Extra environment variables for the subprocess
            timeout: Max seconds to wait for tool response (default 120 = 2min)
            on_log: Optional async callback for status logs

        Returns:
            Parsed result dict from structuredContent or content[0].text JSON
        """
        results = await self.call_tools(
            command,
            [{"tool_name": tool_name, "arguments": arguments, "timeout": timeout}],
            env=env,
            on_log=on_log,
        )
        return results[0] if results else {}

    async def call_tool_by_key(
        self,
        mcp_configs: List[Dict[str, Any]],
        mcp_key: str,
        tool_name: str,
        arguments: Dict[str, Any],
        timeout: int = 120,
        on_log=None,
    ) -> Dict[str, Any]:
        """Find MCP config by key and call tool.

        Args:
            mcp_configs: List of MCP config dicts from _load_mcp_bindings_for_scenario
            mcp_key: MCP key to find (e.g. "anchor-d2c-mcp" or "deveco-mcp")
            tool_name: Tool name to call
            arguments: Tool arguments
            timeout: Max seconds for tool response
            on_log: Optional async callback for status logs
        """
        config = None
        for c in mcp_configs:
            if mcp_key in c.get("key", ""):
                config = c
                break
        if not config:
            raise RuntimeError(
                f"MCP '{mcp_key}' not configured for this scenario. "
                f"Please configure it in the MCP Library page and bind it to the scenario."
            )
        return await self.call_tool(
            command=config["command"],
            tool_name=tool_name,
            arguments=arguments,
            env=config.get("env", {}),
            timeout=timeout,
            on_log=on_log,
        )

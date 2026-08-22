"""Direct chat SSE endpoint for VibeCoding — streams agent events to the frontend."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

vibe_chat_router = APIRouter(prefix="/api/vibe-coding", tags=["vibe-coding"])

_SENTINEL = object()


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    target_path: str
    agent_type: str = "deveco-coder"
    model: Optional[str] = None


def _build_scenario_context(catalog) -> str:
    """Build a system preamble with scenario descriptions for the agent."""
    try:
        scenarios = catalog.list_all()
    except Exception:
        return ""
    if not scenarios:
        return ""
    lines = [
        "你是 HarmonyAINativeSUITE 的 VibeCoding 助手。",
        "当用户的诉求匹配以下 Suite 场景时，请建议用户使用对应场景：\n",
    ]
    for s in scenarios[:20]:
        icon = s.get("icon", "")
        name = s.get("name", s.get("id", ""))
        desc = s.get("description", "")
        sid = s.get("id", "")
        lines.append(f"- {icon} {name}（{sid}）：{desc}")
    lines.append(
        "\n你可以在回答中推荐用户使用上述场景，"
        "但不要替用户做决定。对于一般编程问题，直接回答即可。"
    )
    return "\n".join(lines)


@vibe_chat_router.post("/chat")
async def vibe_chat(request: Request, req: ChatRequest):
    """Send a message to the agent and stream events back via SSE."""
    container = request.app.state.container
    executor = container.agent_executor
    catalog = container.scenario_catalog

    target = Path(req.target_path).expanduser().resolve()
    if not target.is_dir():
        raise HTTPException(status_code=400, detail=f"Target path not found: {req.target_path}")

    scenario_ctx = _build_scenario_context(catalog)
    full_prompt = (
        f"{scenario_ctx}\n\n---\n\n用户请求：{req.message}"
        if scenario_ctx
        else req.message
    )

    queue: asyncio.Queue = asyncio.Queue()

    async def on_stdout(line: str) -> None:
        await queue.put({"type": "stdout", "content": line})

    async def on_stderr(line: str) -> None:
        await queue.put({"type": "stderr", "content": line})

    async def on_event(event: dict) -> None:
        await queue.put({"type": "event", "content": event})

    async def on_session(session_id: str) -> None:
        await queue.put({"type": "session", "session_id": session_id})

    async def run_agent() -> None:
        try:
            chat_task_id = f"vibe-chat-{datetime.now().strftime('%Y%m%d%H%M%S')}"
            chat_node_id = "chat"

            common_kwargs: dict[str, Any] = dict(
                task_id=chat_task_id,
                node_id=chat_node_id,
                working_dir=str(target),
                on_stdout=on_stdout,
                on_stderr=on_stderr,
                on_event=on_event,
                on_session=on_session,
            )
            if req.model:
                common_kwargs["options"] = {"model": req.model}

            if req.session_id:
                result = await executor.continue_session(
                    agent_adapter_name=req.agent_type,
                    session_id=req.session_id,
                    message=full_prompt,
                    **common_kwargs,
                )
            else:
                result = await executor.execute(
                    agent_adapter_name=req.agent_type,
                    skill=None,
                    prompt=full_prompt,
                    inputs={},
                    output_paths={},
                    **common_kwargs,
                )

            await queue.put(
                {
                    "type": "done",
                    "status": result.status.value,
                    "session_id": result.session_id,
                    "exit_code": result.exit_code,
                    "error": result.error,
                }
            )
        except Exception as exc:
            await queue.put({"type": "error", "message": str(exc)})
        finally:
            await queue.put(_SENTINEL)

    task = asyncio.create_task(run_agent())

    async def event_stream():
        try:
            while True:
                item = await queue.get()
                if item is _SENTINEL:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@vibe_chat_router.get("/conversation/{session_id}")
async def vibe_conversation(
    session_id: str,
    request: Request,
    agent_type: str = "deveco-coder",
):
    """Load conversation history for a session from the agent's local store."""
    container = request.app.state.container
    executor = container.agent_executor

    conversation = await executor.load_subagent_conversation(
        agent_adapter_name=agent_type,
        session_id=session_id,
    )
    if conversation is None:
        return {"status": "not_found", "messages": []}
    return {"status": "ok", "conversation": conversation}


@vibe_chat_router.get("/models/{agent_type}")
async def vibe_models(agent_type: str, request: Request):
    """List available models for the given agent by running its CLI."""
    import shutil

    container = request.app.state.container
    registry = container.agent_adapter_registry

    try:
        adapter = registry.get(agent_type)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Unknown agent: {agent_type}")

    executable = shutil.which(adapter.executable_name())
    if not executable:
        raise HTTPException(status_code=400, detail=f"Agent not installed: {agent_type}")

    try:
        proc = await asyncio.create_subprocess_exec(
            executable, "models",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Agent model listing timed out")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if proc.returncode != 0:
        raise HTTPException(status_code=500, detail="Agent model listing failed")

    lines = stdout.decode(errors="replace").strip().splitlines()
    models = [line.strip() for line in lines if line.strip()]
    return {"models": models}

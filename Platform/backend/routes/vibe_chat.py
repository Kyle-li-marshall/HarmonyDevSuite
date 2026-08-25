"""Direct chat SSE endpoint for VibeCoding — streams agent events to the frontend."""
from __future__ import annotations

import asyncio
import json
import shutil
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


def _build_suite_api_context(base_url: str, agent_type: str) -> str:
    """Build a guide for the agent to call Suite's own REST API via curl."""
    base = base_url.rstrip("/")
    return (
        "\n\n=== Suite REST API 调用指南 ===\n"
        f"Suite 后端运行在 {base}，你可以用 curl 直接调用以下 API 来"
        "编排和执行完整的 Suite 工作流场景。\n\n"
        "## 认证\n"
        "所有 POST/PUT/DELETE 请求必须携带 session token。token 已通过"
        "环境变量 $SUITE_SESSION_TOKEN 注入，curl 示例：\n"
        '  -H "X-Suite-Session: $SUITE_SESSION_TOKEN"\n'
        "GET 请求不需要认证。\n\n"
        "## 场景管理（GET，无需认证）\n"
        f'- 列出所有场景：curl {base}/api/scenarios\n'
        f'- 查看场景详情（含输入定义）：curl {base}/api/scenarios/<scenario_id>\n\n'
        "## 任务执行（核心能力）\n"
        "创建任务并执行完整的 Suite 工作流（包含多节点编排、Skill 注入、"
        "MCP 工具、门禁检查和自动修复）。创建任务需要以下字段：\n"
        "  - scenario_id: 场景 ID（见上方场景列表）\n"
        "  - android_project_path: 源 Android 工程绝对路径\n"
        "  - target_project_path: 目标工程输出绝对路径\n"
        "  - coding_agent_type: 固定为当前 agent 类型\n\n"
        "创建任务：\n"
        "```\n"
        f'curl -X POST {base}/api/tasks \\n'
        '  -H "Content-Type: application/json" \\n'
        '  -H "X-Suite-Session: $SUITE_SESSION_TOKEN" \\n'
        f'  -d \'{{"scenario_id": "<场景ID>", '
        '"android_project_path": "<Android工程绝对路径>", '
        '"target_project_path": "<目标工程绝对路径>", '
        f'"coding_agent_type": "{agent_type}"}}\'\n'
        "```\n"
        "创建后用返回的 task_id 启动：\n"
        f'  curl -X POST {base}/api/tasks/<task_id>/start '
        '-H "X-Suite-Session: $SUITE_SESSION_TOKEN"\n'
        "查询任务状态和节点进度（GET，无需认证）：\n"
        f'  curl {base}/api/tasks/<task_id>\n'
        "查看节点输出日志（GET，无需认证）：\n"
        f'  curl {base}/api/tasks/<task_id>/stdout/<node_id>\n\n'
        "## 设备管理（GET，无需认证）\n"
        f'- 列出已连接设备：curl {base}/api/devices\n\n'
        "## Skills 知识库（GET，无需认证）\n"
        f'- 列出所有 Skill：curl {base}/api/skills\n'
        f'- 读取 Skill 文件内容：'
        f'curl {base}/api/skills/<category>/<skill_name>/files/<file_path>\n'
    )


def _build_scenario_context(catalog, api_base_url: str = "", agent_type: str = "") -> str:
    """Build a system preamble with scenario descriptions and API guide."""
    try:
        scenarios = catalog.list_all()
    except Exception:
        scenarios = []
    api_ctx = (
        _build_suite_api_context(api_base_url, agent_type)
        if api_base_url and agent_type
        else ""
    )
    if not scenarios and not api_ctx:
        return ""
    lines = [
        "你是 HarmonyAINativeSUITE 的 VibeCoding 助手。",
        "Suite 平台提供了以下专业场景能力。当用户的诉求匹配任一场景时，"
        "你必须直接通过 Suite REST API 创建并执行对应的工作流任务，"
        "不要询问用户是否使用，也不要建议用户去其他界面操作。\n",
    ]
    for s in scenarios[:20]:
        icon = s.get("icon", "")
        name = s.get("name", s.get("id", ""))
        desc = s.get("description", "")
        sid = s.get("id", "")
        inputs = s.get("inputs", [])
        input_hint = f"（需要输入：{', '.join(inputs)}）" if inputs else ""
        lines.append(f"- {icon} {name}（{sid}）：{desc}{input_hint}")
    lines.append(
        "\n规则：\n"
        "1. 判断用户需求是否匹配上述场景。匹配时，直接通过 curl 调用 "
        "Suite REST API 创建任务并启动执行，不需要向用户确认。\n"
        "2. 用户已在输入中指定场景时，直接按该场景执行。如果缺少必要输入，"
        "先询问用户补充缺失信息，然后立即执行。\n"
        "3. 只有当用户需求不匹配任何 Suite 场景时，才用通用编程能力直接回答。\n"
        "4. 执行过程中简要说明正在做什么和进展，不要在开始前等待用户确认。"
    )
    if api_ctx:
        lines.append(api_ctx)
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

    api_base_url = str(request.base_url)
    scenario_ctx = _build_scenario_context(catalog, api_base_url, req.agent_type)
    full_prompt = (
        f"{scenario_ctx}\n\n---\n\n用户请求：{req.message}"
        if scenario_ctx
        else req.message
    )

    # Inject session token so the agent can authenticate API calls.
    session_token = container.session_token_store.load_or_create()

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
                options={"env": {"SUITE_SESSION_TOKEN": session_token}},
            )
            if req.model:
                common_kwargs["options"] = {
                    **common_kwargs["options"],
                    "model": req.model,
                }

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

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from services.pipeline_service import PipelineService
from application import get_pipeline_service
import asyncio

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/tasks/{task_id}")
async def task_ws(
    websocket: WebSocket,
    task_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    await websocket.accept()
    ps.register_ws(task_id, websocket)
    task = ps.get_task(task_id)
    if task:
        # Get current process info
        processes = ps.get_processes(task_id)
        process_data = [
            {
                "pid": p.pid,
                "task_id": p.task_id,
                "agent_type": p.agent_type,
                "status": p.status,
                "started_at": p.started_at.isoformat(),
            }
            for p in processes
        ]

        await websocket.send_json({
            "type": "init",
            "task_id": task_id,
            "status": task.status.value,
            "nodes": [
                {
                    "id": n.id,
                    "name": n.name,
                    "status": n.status.value,
                    "remediation": n.remediation if n.remediation else None,
                }
                for n in task.pipeline.nodes
            ],
            "remediation_states": {
                controller_id: {
                    "controller_node_id": controller_id,
                    "back_to_node_id": state.back_to,
                    "round": state.current_round,
                    "max_rounds": state.max_rounds,
                    "verdict": state.last_verdict,
                    "status": state.status,
                    "feedback_path": state.feedback_path,
                }
                for controller_id, state in task.remediation_states.items()
            } if task.remediation_states else {},
            "gate_retry_states": {
                node_id: state.model_dump(exclude_none=True)
                for node_id, state in task.gate_retry_states.items()
            } if task.gate_retry_states else {},
            "processes": process_data,
        })
        # Replay buffered stdout for running tasks only.
        # For completed/failed tasks, the frontend uses the pagination API
        # to avoid flooding the WebSocket with thousands of lines.
        if task.status.value == 'running':
            for node in task.pipeline.nodes:
                lines = ps.get_stdout(task_id, node.id)
                # Only replay the last 200 lines to avoid blocking the event loop
                replay_lines = lines[-200:] if len(lines) > 200 else lines
                if len(lines) > 200:
                    await websocket.send_json({
                        "type": "stdout_replay_truncated",
                        "task_id": task_id,
                        "node_id": node.id,
                        "total": len(lines),
                        "replayed": len(replay_lines),
                    })
                for line in replay_lines:
                    await websocket.send_json({
                        "type": "stdout_line",
                        "task_id": task_id,
                        "node_id": node.id,
                        "line": line,
                    })
                    # Yield to event loop every 50 lines to prevent blocking
                    if len(replay_lines) > 50:
                        await asyncio.sleep(0)
    try:
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=30)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat"})
    except WebSocketDisconnect:
        ps.unregister_ws(task_id, websocket)

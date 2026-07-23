from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from services.pipeline_service import PipelineService
import asyncio

router = APIRouter(tags=["websocket"])


def get_pipeline_service():
    from main import pipeline_service
    return pipeline_service


@router.websocket("/ws/tasks/{task_id}")
async def task_ws(websocket: WebSocket, task_id: str):
    await websocket.accept()
    ps = get_pipeline_service()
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
                    "is_loop": n.is_loop,
                    "max_rounds": n.max_rounds,
                    "current_round": n.current_round,
                    "display_round": n.display_round,
                    "started_at": n.started_at.isoformat() if n.started_at else None,
                    "duration_seconds": n.duration_seconds,
                    "sub_nodes": [
                        {"id": sn.id, "name": sn.name, "status": sn.status.value}
                        for sn in n.sub_nodes
                    ],
                }
                for n in task.pipeline.nodes
            ],
            "processes": process_data,
        })
        # Replay buffered stdout for running tasks only.
        # For completed/failed tasks, the frontend uses the pagination API
        # to avoid flooding the WebSocket with thousands of lines.
        if task.status.value == 'running':
            for node in task.pipeline.nodes:
                for node_id in [node.id] + [sn.id for sn in node.sub_nodes]:
                    lines = ps.get_stdout(task_id, node_id)
                    # Only replay the last 200 lines to avoid blocking the event loop
                    replay_lines = lines[-200:] if len(lines) > 200 else lines
                    if len(lines) > 200:
                        await websocket.send_json({
                            "type": "stdout_replay_truncated",
                            "task_id": task_id,
                            "node_id": node_id,
                            "total": len(lines),
                            "replayed": len(replay_lines),
                        })
                    for line in replay_lines:
                        await websocket.send_json({
                            "type": "stdout_line",
                            "task_id": task_id,
                            "node_id": node_id,
                            "line": line,
                        })
                        # Yield to event loop every 50 lines to prevent blocking
                        if len(replay_lines) > 50:
                            await asyncio.sleep(0)
    try:
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        ps.unregister_ws(task_id, websocket)

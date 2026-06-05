from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from services.pipeline_service import PipelineService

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
                    "current_round": n.current_round,
                    "sub_nodes": [
                        {"id": sn.id, "name": sn.name, "status": sn.status.value}
                        for sn in n.sub_nodes
                    ],
                }
                for n in task.pipeline.nodes
            ],
        })
    try:
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        ps.unregister_ws(task_id, websocket)
import asyncio
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import StreamingResponse
from services.pipeline_service import PipelineService

router = APIRouter(tags=["sse"])


def get_pipeline_service():
    from main import pipeline_service
    return pipeline_service


@router.get("/api/tasks/{task_id}/stream/{node_id}")
async def stream_stdout(
    task_id: str,
    node_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    async def event_generator():
        existing = ps.get_stdout(task_id, node_id)
        for line in existing:
            yield f"data: {line}\n\n"
        queue = ps.get_sse_queue(task_id, node_id)
        if queue:
            while True:
                try:
                    line = await asyncio.wait_for(queue.get(), timeout=30)
                    yield f"data: {line}\n\n"
                except asyncio.TimeoutError:
                    task_obj = ps.get_task(task_id)
                    if task_obj and task_obj.status.value in ("completed", "failed", "cancelled"):
                        yield f"data: [STREAM_END]\n\n"
                        break
                    yield f": keepalive\n\n"
        else:
            yield f"data: [STREAM_END]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
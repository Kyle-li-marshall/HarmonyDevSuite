from fastapi import APIRouter, Depends, HTTPException
from models.models import TaskRequest, CustomTaskRequest, TaskExecution, TaskSummary, PipelineNode
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def get_pipeline_service():
    from main import pipeline_service
    return pipeline_service


def get_scenario_service():
    from main import scenario_service
    return scenario_service


@router.post("", response_model=TaskExecution)
async def create_task(
    request: TaskRequest,
    ps: PipelineService = Depends(get_pipeline_service),
    ss: ScenarioService = Depends(get_scenario_service),
):
    try:
        return ps.create_task(request, ss)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/custom", response_model=TaskExecution)
async def create_custom_task(
    request: CustomTaskRequest,
    ps: PipelineService = Depends(get_pipeline_service),
):
    return ps.create_custom_task(request)


@router.get("", response_model=list[TaskSummary])
async def list_tasks(ps: PipelineService = Depends(get_pipeline_service)):
    return ps.list_tasks()


@router.get("/{task_id}", response_model=TaskExecution)
async def get_task(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return task


@router.post("/{task_id}/start")
async def start_task(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    try:
        await ps.start_task(task_id)
        return {"status": "started", "task_id": task_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{task_id}/cancel")
async def cancel_task(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    try:
        ps.cancel_task(task_id)
        return {"status": "cancelled", "task_id": task_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{task_id}/stdout/{node_id}")
async def get_stdout(task_id: str, node_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    lines = ps.get_stdout(task_id, node_id)
    return {"lines": lines, "count": len(lines)}
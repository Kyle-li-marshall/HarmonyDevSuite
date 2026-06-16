from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from models.models import TaskRequest, CustomTaskRequest, TaskExecution, TaskSummary, PipelineNode, CodingAgentType
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService
from services.agent_runner import AgentRunner

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def get_pipeline_service():
    from main import pipeline_service
    return pipeline_service


def get_scenario_service():
    from main import scenario_service
    return scenario_service


class PromptPreviewRequest(BaseModel):
    android_project_path: str
    target_project_path: str
    assets_output_path: str | None = None
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    nodes: list[PipelineNode]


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


@router.post("/preview-prompt")
async def preview_prompt(request: PromptPreviewRequest):
    runner = AgentRunner(coding_agent_type=request.coding_agent_type)
    prompts = []
    for node in request.nodes:
        prompt_text = runner.build_prompt(
            node=node,
            android_path=request.android_project_path,
            target_path=request.target_project_path,
            output_path=request.assets_output_path or "",
        )
        prompts.append({
            "node_id": node.id,
            "node_name": node.name,
            "skill": node.skill,
            "subagent_type": node.subagent_type,
            "prompt": prompt_text,
        })
    # Build the E2E prompt that will actually be sent during execution
    e2e_prompt = runner.build_e2e_prompt(
        nodes=request.nodes,
        android_path=request.android_project_path,
        target_path=request.target_project_path,
        output_path=request.assets_output_path or "",
    )
    available, agent_path = runner._agent_available()
    return {
        "agent_type": request.coding_agent_type.value,
        "agent_available": available,
        "agent_path": agent_path,
        "prompts": prompts,
        "e2e_prompt": e2e_prompt,
    }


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
        await ps.cancel_task(task_id)
        return {"status": "cancelled", "task_id": task_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{task_id}/stdout/{node_id}")
async def get_stdout(task_id: str, node_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    lines = ps.get_stdout(task_id, node_id)
    return {"lines": lines, "count": len(lines)}


@router.get("/{task_id}/processes")
async def get_processes(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    processes = ps.get_processes(task_id)
    return {"processes": [p.model_dump(mode="json") for p in processes]}


@router.post("/{task_id}/kill-process")
async def kill_process(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    """Kill the running agent process for a task."""
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    processes = ps.get_processes(task_id)
    running = [p for p in processes if p.status == "running"]
    if not running:
        raise HTTPException(status_code=404, detail="No running process found")
    killed = []
    for p in running:
        result = await ps.kill_process(task_id, p.pid)
        if result:
            killed.append(result.pid)
    return {"killed": killed, "count": len(killed)}
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from models.models import TaskRequest, CustomTaskRequest, TaskExecution, TaskSummary, PipelineNode, CodingAgentType
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService
from services.agent_runner import AgentRunner
from services.test_execution_service import TestExecutionService

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def get_pipeline_service():
    from main import pipeline_service
    return pipeline_service


def get_scenario_service():
    from main import scenario_service
    return scenario_service


def get_test_execution_service():
    from main import test_execution_service
    return test_execution_service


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


def _find_output_file(android_path: Path, task_id: str, filename: str) -> Path | None:
    task_dir = android_path / "test_pipeline_outputs" / task_id / "source_analysis" / filename
    if task_dir.exists():
        return task_dir
    legacy_dir = android_path / "test_pipeline_outputs" / "source_analysis" / filename
    if legacy_dir.exists():
        return legacy_dir
    outputs_dir = android_path / "test_pipeline_outputs"
    if outputs_dir.exists():
        for d in sorted(outputs_dir.iterdir(), reverse=True):
            candidate = d / "source_analysis" / filename
            if candidate.exists():
                return candidate
    return None


@router.get("/{task_id}/feature-checklist")
async def get_feature_checklist(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    from pathlib import Path
    android_path = Path(task.android_project_path)
    checklist_path = _find_output_file(android_path, task_id, "feature_checklist.md")
    if not checklist_path:
        raise HTTPException(status_code=404, detail="Feature checklist not found")
    from fastapi.responses import Response
    content = checklist_path.read_text(encoding="utf-8")
    return Response(content=content, media_type="text/markdown")


@router.get("/{task_id}/test-intents")
async def get_test_intents(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    from pathlib import Path
    android_path = Path(task.android_project_path)
    intents_path = _find_output_file(android_path, task_id, "test_intents.json")
    if not intents_path:
        raise HTTPException(status_code=404, detail="Test intents not found")
    from fastapi.responses import Response
    content = intents_path.read_text(encoding="utf-8")
    return Response(content=content, media_type="application/json")


class StartTestExecutionRequest(BaseModel):
    selected_ids: list[str] | None = None


@router.get("/{task_id}/test-execution/intents")
async def get_execution_intents(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    try:
        summary = tes.get_intents(task_id, task.android_project_path)
        return summary
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="test_intents.json not found")


@router.post("/{task_id}/test-execution/start")
async def start_test_execution(
    task_id: str,
    request: StartTestExecutionRequest,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    async def broadcast_ws(tid, msg):
        await ps._broadcast_ws(tid, msg)

    try:
        result = await tes.start_execution(
            task_id=task_id,
            android_path=task.android_project_path,
            selected_ids=request.selected_ids,
            broadcast_ws=broadcast_ws,
            pipeline_service=ps,
        )
        return result
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="test_intents.json not found")
    except (RuntimeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{task_id}/test-execution/status")
async def get_test_execution_status(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
):
    status = tes.get_execution_status(task_id)
    if not status:
        raise HTTPException(status_code=404, detail="No test execution found")
    return status


@router.post("/{task_id}/test-execution/cancel")
async def cancel_test_execution(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
):
    result = await tes.cancel_execution(task_id)
    if not result:
        raise HTTPException(status_code=400, detail="No running execution to cancel")
    return {"status": "cancelled", "task_id": task_id}


@router.get("/{task_id}/test-execution/stdout")
async def get_test_execution_stdout(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
):
    lines = tes.get_execution_stdout(task_id)
    return {"lines": lines, "count": len(lines)}


@router.get("/{task_id}/test-execution/reports")
async def list_test_reports(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return tes.list_reports(task_id, task.android_project_path)


@router.get("/{task_id}/test-execution/reports/{exec_id}")
async def get_test_report_detail(
    task_id: str,
    exec_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    detail = tes.get_report_detail(task_id, task.android_project_path, exec_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Report not found")
    return detail


@router.get("/{task_id}/test-execution/reports/{exec_id}/cases/{case_dir}/html")
async def get_case_html_report(
    task_id: str,
    exec_id: str,
    case_dir: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    html = tes.get_case_html(task_id, task.android_project_path, exec_id, case_dir)
    if html is None:
        raise HTTPException(status_code=404, detail="Case HTML report not found")
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)


@router.get("/{task_id}/test-execution/reports/{exec_id}/cases/{case_dir}/asset")
async def get_case_asset(
    task_id: str,
    exec_id: str,
    case_dir: str,
    p: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    result = tes.get_case_asset(task_id, task.android_project_path, exec_id, case_dir, p)
    if result is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    data, mime = result
    from fastapi.responses import Response
    return Response(content=data, media_type=mime)
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from models.models import TaskRequest, CustomTaskRequest, TaskExecution, TaskSummary, PipelineNode, CodingAgentType
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService
from services.agent_runner import AgentRunner
import asyncio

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
    # Flatten nodes: expand sub_nodes for loop/container nodes (same logic as execution)
    flat_nodes = []
    for node in request.nodes:
        if node.is_loop and node.sub_nodes:
            for sn in node.sub_nodes:
                flat_nodes.append(sn)
        else:
            flat_nodes.append(node)
    for node in flat_nodes:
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
async def get_stdout(
    task_id: str,
    node_id: str,
    page: int = 1,
    page_size: int = 0,
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Get stdout lines for a node, with optional pagination.

    - page: 1-based page number (default 1)
    - page_size: lines per page; 0 = return all lines (default 0)
    """
    all_lines = ps.get_stdout(task_id, node_id)
    total = len(all_lines)

    if page_size > 0:
        start = (page - 1) * page_size
        end = start + page_size
        paged_lines = all_lines[start:end]
        total_pages = (total + page_size - 1) // page_size
        return {
            "lines": paged_lines,
            "count": len(paged_lines),
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    return {"lines": all_lines, "count": total, "total": total}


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


@router.get("/{task_id}/artifacts/{artifact_type}")
async def get_task_artifact(task_id: str, artifact_type: str, ps: PipelineService = Depends(get_pipeline_service)):
    """Fetch generated artifacts (feature_tree or test_intents) for a task.

    Searches multiple candidate paths and also does a recursive search
    under the target project to find the file, so artifacts generated
    by any scenario (standalone or embedded in a larger pipeline) are
    always bound to the task.
    """
    import json
    import os
    import glob

    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    target_path = task.target_project_path
    if not target_path or not os.path.isdir(target_path):
        raise HTTPException(status_code=404, detail="Target project path not found")

    # Candidate file names for each artifact type
    artifact_filenames = {
        "feature_tree": ["feature_tree.json"],
        "test_intents": ["test_intents.json"],
    }
    filenames = artifact_filenames.get(artifact_type)
    if not filenames:
        raise HTTPException(status_code=404, detail=f"Unknown artifact type: {artifact_type}")

    # Task-specific output path (set during task creation)
    # Each task gets its own directory: <target>/test_pipeline_outputs/<task_id>/
    task_output = task.assets_output_path or ""
    task_subdirs = {
        "feature_tree": "source_analysis",
        "test_intents": "testcase_design",
    }
    task_subdir = task_subdirs.get(artifact_type, "")

    # Candidate directories — task-specific path FIRST, then legacy shared paths
    candidate_dirs = []
    if task_output:
        candidate_dirs.append(os.path.join(task_output, task_subdir))
        candidate_dirs.append(task_output)
    candidate_dirs.extend([
        os.path.join(target_path, "test_pipeline_outputs", task_id, task_subdir),
        os.path.join(target_path, "test_pipeline_outputs", task_id),
    ])

    file_path = None
    # First try direct paths (task-specific first)
    for d in candidate_dirs:
        for fname in filenames:
            p = os.path.join(d, fname)
            if os.path.isfile(p):
                file_path = p
                break
        if file_path:
            break

    # Fallback: recursive glob search ONLY in the task-specific directory
    # (do NOT search the entire target project — that would find other tasks' artifacts)
    if not file_path and task_output:
        for fname in filenames:
            pattern = os.path.join(task_output, "**", fname)
            matches = glob.glob(pattern, recursive=True)
            # Filter out node_modules and other irrelevant dirs
            matches = [m for m in matches if "node_modules" not in m and ".git" not in m]
            if matches:
                # Pick the most recently modified file
                file_path = max(matches, key=lambda f: os.path.getmtime(f))
                break

    if not file_path:
        raise HTTPException(status_code=404, detail=f"{artifact_type} not generated yet")

    try:
        data = await asyncio.to_thread(_read_json_file, file_path)
        return {"data": data, "file_path": file_path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read {artifact_type}: {str(e)}")


def _read_json_file(path: str):
    """Helper to read a JSON file synchronously (called via to_thread)."""
    import json
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
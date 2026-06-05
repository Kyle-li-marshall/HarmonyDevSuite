from __future__ import annotations
import asyncio
import json
import time
import uuid
from datetime import datetime
from pathlib import Path
from models.models import (
    TaskExecution, TaskRequest, CustomTaskRequest, TaskStatus, NodeStatus,
    Pipeline, PipelineNode, TaskSummary, StdoutLine,
)
from services.agent_runner import AgentRunner
from services.stdout_capture import StdoutCapture


class PipelineService:
    _tasks: dict[str, TaskExecution] = {}
    _running_async_tasks: dict[str, asyncio.Task] = {}
    _stdout_buffers: dict[str, dict[str, list[str]]] = {}
    _ws_subscribers: dict[str, list] = {}
    _sse_queues: dict[str, dict[str, asyncio.Queue]] = {}

    def __init__(self, data_dir: Path):
        self._data_dir = data_dir
        self._data_dir.mkdir(parents=True, exist_ok=True)

    def create_task(self, request: TaskRequest, scenario_service) -> TaskExecution:
        scenario = scenario_service.get_scenario(request.scenario_id)
        if not scenario:
            raise ValueError(f"Scenario {request.scenario_id} not found")
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        pipeline = Pipeline(
            nodes=[self._deep_copy_node(n) for n in scenario.pipeline.nodes],
            custom=scenario.pipeline.custom,
            available_skills=scenario.pipeline.available_skills,
            available_subagents=scenario.pipeline.available_subagents,
        )
        task = TaskExecution(
            id=task_id,
            scenario_id=request.scenario_id,
            scenario_name=scenario.name,
            pipeline=pipeline,
            android_project_path=request.android_project_path,
            target_project_path=request.target_project_path,
            assets_output_path=request.assets_output_path,
            max_rounds_review=request.max_rounds_review,
            max_rounds_test=request.max_rounds_test,
            skip_test=request.skip_test,
        )
        self._tasks[task_id] = task
        self._stdout_buffers[task_id] = {}
        self._sse_queues[task_id] = {}
        self._persist_task(task)
        return task

    def create_custom_task(self, request: CustomTaskRequest) -> TaskExecution:
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        pipeline = Pipeline(
            nodes=[self._deep_copy_node(n) for n in request.nodes],
            custom=True,
        )
        task = TaskExecution(
            id=task_id,
            scenario_name="自定义编排",
            pipeline=pipeline,
            android_project_path=request.android_project_path,
            target_project_path=request.target_project_path,
            assets_output_path=request.assets_output_path,
        )
        self._tasks[task_id] = task
        self._stdout_buffers[task_id] = {}
        self._sse_queues[task_id] = {}
        self._persist_task(task)
        return task

    def _deep_copy_node(self, node: PipelineNode) -> PipelineNode:
        return PipelineNode(
            id=node.id,
            name=node.name,
            skill=node.skill,
            subagent_type=node.subagent_type,
            description=node.description,
            is_loop=node.is_loop,
            max_rounds=node.max_rounds,
            sub_nodes=[self._deep_copy_node(sn) for sn in node.sub_nodes],
        )

    async def start_task(self, task_id: str):
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        if task.status == TaskStatus.RUNNING:
            return
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now()
        self._persist_task(task)
        await self._broadcast_ws(task_id, {"type": "task_started", "task_id": task_id})
        async_task = asyncio.create_task(self._run_pipeline(task_id))
        self._running_async_tasks[task_id] = async_task

    async def _run_pipeline(self, task_id: str):
        task = self._tasks[task_id]
        runner = AgentRunner()
        try:
            for node in task.pipeline.nodes:
                if node.is_loop:
                    await self._run_loop_node(task_id, task, node, runner)
                else:
                    await self._run_single_node(task_id, task, node, runner)
                if task.status == TaskStatus.CANCELLED:
                    break
            if task.status == TaskStatus.RUNNING:
                task.status = TaskStatus.COMPLETED
                task.ended_at = datetime.now()
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.ended_at = datetime.now()
            await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": str(e)})
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "task_completed",
            "task_id": task_id,
            "status": task.status.value,
        })

    async def _run_single_node(self, task_id: str, task: TaskExecution, node: PipelineNode, runner: AgentRunner):
        node.status = NodeStatus.IN_PROGRESS
        node.started_at = datetime.now()
        node.current_round = 0
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": node.status.value,
        })
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        self._stdout_buffers[task_id][node.id] = []
        self._sse_queues[task_id][node.id] = asyncio.Queue()
        node_key = node.id
        try:
            async for line in runner.run_node(
                node=node,
                android_path=task.android_project_path,
                target_path=task.target_project_path,
                output_path=task.assets_output_path or "",
            ):
                self._stdout_buffers[task_id][node_key].append(line)
                await self._sse_queues[task_id][node_key].put(line)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": node_key,
                    "line": line,
                })
            node.status = NodeStatus.COMPLETED
        except Exception as e:
            node.status = NodeStatus.FAILED
            node.error_message = str(e)
        node.ended_at = datetime.now()
        if node.started_at and node.ended_at:
            node.duration_seconds = (node.ended_at - node.started_at).total_seconds()
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": node.status.value,
            "duration_seconds": node.duration_seconds,
        })

    async def _run_loop_node(self, task_id: str, task: TaskExecution, node: PipelineNode, runner: AgentRunner):
        node.status = NodeStatus.IN_PROGRESS
        node.started_at = datetime.now()
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": node.status.value,
        })
        max_rounds = min(node.max_rounds, getattr(task, "max_rounds_review", 2) if "review" in node.id else getattr(task, "max_rounds_test", 2))
        for round_num in range(1, max_rounds + 1):
            node.current_round = round_num
            await self._broadcast_ws(task_id, {
                "type": "loop_round_changed",
                "task_id": task_id,
                "node_id": node.id,
                "round": round_num,
                "max_rounds": max_rounds,
            })
            for sub_node in node.sub_nodes:
                sub_key = f"{node.id}_round{round_num}_{sub_node.id}"
                await self._run_single_node_with_key(task_id, task, sub_node, runner, sub_key)
                if sub_node.status == NodeStatus.FAILED and task.status != TaskStatus.CANCELLED:
                    continue
                if task.status == TaskStatus.CANCELLED:
                    break
            all_passed = all(sn.status == NodeStatus.COMPLETED for sn in node.sub_nodes)
            if all_passed:
                break
            if task.status == TaskStatus.CANCELLED:
                break
        node.status = NodeStatus.COMPLETED if any(sn.status == NodeStatus.COMPLETED for sn in node.sub_nodes) else NodeStatus.FAILED
        node.ended_at = datetime.now()
        if node.started_at and node.ended_at:
            node.duration_seconds = (node.ended_at - node.started_at).total_seconds()
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": node.status.value,
        })

    async def _run_single_node_with_key(self, task_id: str, task: TaskExecution, node: PipelineNode, runner: AgentRunner, key: str):
        node.status = NodeStatus.IN_PROGRESS
        node.started_at = datetime.now()
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": key,
            "status": node.status.value,
        })
        self._stdout_buffers[task_id][key] = []
        self._sse_queues[task_id][key] = asyncio.Queue()
        try:
            async for line in runner.run_node(
                node=node,
                android_path=task.android_project_path,
                target_path=task.target_project_path,
                output_path=task.assets_output_path or "",
            ):
                self._stdout_buffers[task_id][key].append(line)
                await self._sse_queues[task_id][key].put(line)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": key,
                    "line": line,
                })
            node.status = NodeStatus.COMPLETED
        except Exception as e:
            node.status = NodeStatus.FAILED
            node.error_message = str(e)
        node.ended_at = datetime.now()
        if node.started_at and node.ended_at:
            node.duration_seconds = (node.ended_at - node.started_at).total_seconds()
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": key,
            "status": node.status.value,
            "duration_seconds": node.duration_seconds,
        })

    def cancel_task(self, task_id: str):
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")
        task.status = TaskStatus.CANCELLED
        task.ended_at = datetime.now()
        if task_id in self._running_async_tasks:
            self._running_async_tasks[task_id].cancel()
            del self._running_async_tasks[task_id]
        self._persist_task(task)

    def get_task(self, task_id: str) -> TaskExecution | None:
        return self._tasks.get(task_id)

    def list_tasks(self) -> list[TaskSummary]:
        result = []
        for t in self._tasks.values():
            total = len(t.pipeline.nodes)
            completed = sum(1 for n in t.pipeline.nodes if n.status == NodeStatus.COMPLETED)
            dur = None
            if t.started_at and t.ended_at:
                dur = (t.ended_at - t.started_at).total_seconds()
            result.append(TaskSummary(
                id=t.id, scenario_name=t.scenario_name, status=t.status,
                created_at=t.created_at, duration_seconds=dur,
                completed_nodes=completed, total_nodes=total,
            ))
        return sorted(result, key=lambda x: x.created_at, reverse=True)

    def get_stdout(self, task_id: str, node_id: str) -> list[str]:
        buffers = self._stdout_buffers.get(task_id, {})
        return buffers.get(node_id, [])

    def get_sse_queue(self, task_id: str, node_id: str) -> asyncio.Queue | None:
        queues = self._sse_queues.get(task_id, {})
        return queues.get(node_id)

    def register_ws(self, task_id: str, ws):
        if task_id not in self._ws_subscribers:
            self._ws_subscribers[task_id] = []
        self._ws_subscribers[task_id].append(ws)

    def unregister_ws(self, task_id: str, ws):
        if task_id in self._ws_subscribers:
            self._ws_subscribers[task_id] = [w for w in self._ws_subscribers[task_id] if w != ws]

    async def _broadcast_ws(self, task_id: str, message: dict):
        if task_id in self._ws_subscribers:
            dead = []
            for ws in self._ws_subscribers[task_id]:
                try:
                    await ws.send_json(message)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self._ws_subscribers[task_id].remove(ws)

    def _persist_task(self, task: TaskExecution):
        path = self._data_dir / f"{task.id}.json"
        with open(path, "w", encoding="utf-8") as f:
            f.write(task.model_dump_json(indent=2))

    def load_all_tasks(self):
        for path in self._data_dir.glob("task-*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                task = TaskExecution(**data)
                self._tasks[task.id] = task
                if task.status == TaskStatus.RUNNING:
                    task.status = TaskStatus.CREATED
                    self._persist_task(task)
            except Exception:
                pass
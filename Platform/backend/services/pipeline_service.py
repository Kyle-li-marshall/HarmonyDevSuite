from __future__ import annotations
import asyncio
import json
import os
import signal
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from models.models import (
    TaskExecution, TaskRequest, CustomTaskRequest, TaskStatus, NodeStatus,
    Pipeline, PipelineNode, TaskSummary, StdoutLine, CodingAgentType, ProcessInfo,
)
from services.agent_runner import AgentRunner
from services.stdout_capture import StdoutCapture


class PipelineService:
    _tasks: dict[str, TaskExecution] = {}
    _running_async_tasks: dict[str, asyncio.Task] = {}
    _running_processes: dict[str, ProcessInfo] = {}  # key: "{task_id}:{pid}"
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
            coding_agent_type=request.coding_agent_type,
            custom_prompt=request.custom_prompt,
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
            coding_agent_type=request.coding_agent_type,
            custom_prompt=request.custom_prompt,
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
            execution_mode=node.execution_mode,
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
        async_task = asyncio.create_task(self._run_pipeline_e2e(task_id))
        self._running_async_tasks[task_id] = async_task

    # ------------------------------------------------------------------ #
    # E2E pipeline execution — single opencode process, stdout-parsed progress
    # ------------------------------------------------------------------ #

    def _build_skill_node_map(self, nodes: list) -> tuple[dict, list]:
        """Build skill→node mapping and flattened node list from pipeline nodes."""
        skill_to_node = {}
        flat_nodes = []
        for node in nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
                    if sn.skill:
                        skill_to_node[sn.skill] = sn
            else:
                flat_nodes.append(node)
                if node.skill:
                    skill_to_node[node.skill] = node
        return skill_to_node, flat_nodes

    async def _complete_node(self, task_id: str, task: TaskExecution, node, status: NodeStatus, error: str | None = None):
        """Mark a node as completed/failed and broadcast the change."""
        node.status = status
        node.ended_at = datetime.now()
        if node.started_at and node.ended_at:
            node.duration_seconds = (node.ended_at - node.started_at).total_seconds()
        if error:
            node.error_message = error
        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": node.status.value,
            "duration_seconds": node.duration_seconds,
        })

    async def _activate_node(self, task_id: str, task: TaskExecution, node):
        """Mark a node as in_progress, init its buffers, and broadcast."""
        node.status = NodeStatus.IN_PROGRESS
        node.started_at = datetime.now()
        node.current_round = 0
        self._persist_task(task)
        # Init stdout buffers for this node
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        self._stdout_buffers[task_id][node.id] = []
        if task_id not in self._sse_queues:
            self._sse_queues[task_id] = {}
        self._sse_queues[task_id][node.id] = asyncio.Queue()
        await self._broadcast_ws(task_id, {
            "type": "node_status_changed",
            "task_id": task_id,
            "node_id": node.id,
            "status": "in_progress",
        })

    def _check_intent_generation_outputs(self, task: TaskExecution) -> tuple[bool, bool]:
        """Check if intent-generation node outputs already exist.

        Returns (checklist_exists, intents_exists).
        Checks task-specific, legacy, and other task directories.
        """
        android_path = Path(task.android_project_path)
        task_dir = android_path / "test_pipeline_outputs" / task.id / "source_analysis"
        legacy_dir = android_path / "test_pipeline_outputs" / "source_analysis"

        checklist_path = task_dir / "feature_checklist.md"
        if not checklist_path.exists():
            checklist_path = legacy_dir / "feature_checklist.md"
        if not checklist_path.exists():
            outputs_dir = android_path / "test_pipeline_outputs"
            if outputs_dir.exists():
                for d in sorted(outputs_dir.iterdir(), reverse=True):
                    candidate = d / "source_analysis" / "feature_checklist.md"
                    if candidate.exists():
                        checklist_path = candidate
                        break

        intents_path = task_dir / "test_intents.json"
        if not intents_path.exists():
            intents_path = legacy_dir / "test_intents.json"
        if not intents_path.exists():
            outputs_dir = android_path / "test_pipeline_outputs"
            if outputs_dir.exists():
                for d in sorted(outputs_dir.iterdir(), reverse=True):
                    candidate = d / "source_analysis" / "test_intents.json"
                    if candidate.exists():
                        intents_path = candidate
                        break

        return checklist_path.exists(), intents_path.exists()

    def _copy_intent_outputs_to_task_dir(self, task: TaskExecution) -> None:
        """Copy existing intent outputs from legacy dir to task-specific dir."""
        android_path = Path(task.android_project_path)
        legacy_dir = android_path / "test_pipeline_outputs" / "source_analysis"
        task_dir = android_path / "test_pipeline_outputs" / task.id / "source_analysis"

        task_dir.mkdir(parents=True, exist_ok=True)
        import shutil
        for fname in ["feature_checklist.md", "test_intents.json", "feature_tree.json", "intent-manifest.md"]:
            dst = task_dir / fname
            if dst.exists():
                continue
            src = legacy_dir / fname
            if src.exists():
                shutil.copy2(str(src), str(dst))

    async def _run_pipeline_e2e(self, task_id: str):
        """Run the entire pipeline as a single E2E opencode process."""
        task = self._tasks[task_id]
        runner = AgentRunner(coding_agent_type=task.coding_agent_type)

        # Build skill→node mapping
        skill_to_node, flat_nodes = self._build_skill_node_map(task.pipeline.nodes)

        # Init buffers for all nodes upfront
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        if task_id not in self._sse_queues:
            self._sse_queues[task_id] = {}
        for node in flat_nodes:
            self._stdout_buffers[task_id][node.id] = []
            self._sse_queues[task_id][node.id] = asyncio.Queue()

        # For intent-test scenario: check if intent-generation outputs already exist
        nodes_to_execute = task.pipeline.nodes
        skipped_intent_generation = False
        if task.scenario_id == "intent-test":
            checklist_exists, intents_exists = self._check_intent_generation_outputs(task)
            intent_gen_node = None
            for node in flat_nodes:
                if node.id == "intent-generation":
                    intent_gen_node = node
                    break

            if intent_gen_node and checklist_exists and intents_exists:
                # Both outputs exist → skip intent-generation, mark as completed
                skipped_intent_generation = True
                self._copy_intent_outputs_to_task_dir(task)
                await self._activate_node(task_id, task, intent_gen_node)
                skip_msg = "功能清单 & 意图推导节点输出已存在，跳过执行"
                self._stdout_buffers[task_id][intent_gen_node.id].append(skip_msg)
                intent_gen_node.stdout_lines.append(skip_msg)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": intent_gen_node.id,
                    "line": skip_msg,
                })
                await self._complete_node(task_id, task, intent_gen_node, NodeStatus.COMPLETED)

                # Build filtered nodes list excluding intent-generation for E2E prompt
                nodes_to_execute = []
                for node in task.pipeline.nodes:
                    if node.id == "intent-generation":
                        continue
                    nodes_to_execute.append(node)

                # Remove intent-generation skill from skill_to_node so its marker won't activate
                if "app-testcase-design" in skill_to_node:
                    del skill_to_node["app-testcase-design"]

                # Rebuild flat_nodes excluding the skipped node
                flat_nodes = [n for n in flat_nodes if n.id != "intent-generation"]

        direct_nodes = []
        filtered_nodes_to_execute = []
        for node in nodes_to_execute:
            if node.execution_mode == "direct":
                direct_nodes.append(node)
            else:
                filtered_nodes_to_execute.append(node)
        if direct_nodes:
            nodes_to_execute = filtered_nodes_to_execute
            for dn in direct_nodes:
                for skill_name in list(skill_to_node.keys()):
                    if skill_to_node[skill_name] is dn:
                        del skill_to_node[skill_name]
            flat_nodes = [n for n in flat_nodes if n.execution_mode != "direct"]

        active_node = None
        try:
            # If all nodes were skipped, no need to run E2E process
            has_nodes_to_run = any(
                (n.skill or n.subagent_type) for n in nodes_to_execute
                if not (n.is_loop and not n.sub_nodes)
            )

            if not has_nodes_to_run:
                pass
            else:
                async for line in runner.run_e2e(
                    nodes=nodes_to_execute,
                    android_path=task.android_project_path,
                    target_path=task.target_project_path,
                    output_path=task.assets_output_path or "",
                    custom_prompt=task.custom_prompt,
                    task_id=task_id,
                ):
                    if task.status == TaskStatus.CANCELLED:
                        break

                    if line.startswith("__PID__:"):
                        parts = line.split(":")
                        if len(parts) >= 3:
                            pid = int(parts[1])
                            agent_type = parts[2] if len(parts) > 2 else "unknown"
                            proc_info = ProcessInfo(
                                pid=pid,
                                task_id=task_id,
                                agent_type=agent_type,
                                status="running",
                            )
                            key = f"{task_id}:{pid}"
                            self._running_processes[key] = proc_info
                            await self._broadcast_process_update(task_id, proc_info)
                        continue

                    if line.startswith("__SKILL__:"):
                        skill_name = line[10:].strip()
                        new_node = skill_to_node.get(skill_name)
                        if new_node and new_node is not active_node:
                            if active_node and active_node.status == NodeStatus.IN_PROGRESS:
                                await self._complete_node(task_id, task, active_node, NodeStatus.COMPLETED)

                            active_node = new_node
                            await self._activate_node(task_id, task, active_node)

                            for parent_node in task.pipeline.nodes:
                                if parent_node.is_loop and active_node in parent_node.sub_nodes:
                                    round_num = parent_node.current_round + 1
                                    parent_node.current_round = round_num
                                    await self._broadcast_ws(task_id, {
                                        "type": "loop_round_changed",
                                        "task_id": task_id,
                                        "node_id": parent_node.id,
                                        "round": round_num,
                                        "max_rounds": parent_node.max_rounds,
                                    })
                                    break
                        continue

                    if active_node and active_node.status == NodeStatus.IN_PROGRESS:
                        node_key = active_node.id
                        self._stdout_buffers[task_id][node_key].append(line)
                        active_node.stdout_lines.append(line)
                        if node_key in self._sse_queues.get(task_id, {}):
                            await self._sse_queues[task_id][node_key].put(line)
                        await self._broadcast_ws(task_id, {
                            "type": "stdout_line",
                            "task_id": task_id,
                            "node_id": node_key,
                            "line": line,
                        })
                    else:
                        first_node = flat_nodes[0] if flat_nodes else None
                        if first_node:
                            node_key = first_node.id
                            self._stdout_buffers[task_id][node_key].append(line)
                            first_node.stdout_lines.append(line)
                            if node_key in self._sse_queues.get(task_id, {}):
                                await self._sse_queues[task_id][node_key].put(line)
                            await self._broadcast_ws(task_id, {
                                "type": "stdout_line",
                                "task_id": task_id,
                                "node_id": node_key,
                                "line": line,
                            })

            # E2E process finished — complete the last active node
            if active_node and active_node.status == NodeStatus.IN_PROGRESS:
                await self._complete_node(task_id, task, active_node, NodeStatus.COMPLETED)

            # Use ALL pipeline nodes (including skipped ones) for final status
            all_flat_nodes = []
            for node in task.pipeline.nodes:
                if node.is_loop and node.sub_nodes:
                    for sn in node.sub_nodes:
                        all_flat_nodes.append(sn)
                else:
                    all_flat_nodes.append(node)

            direct_node_ids = {n.id for n in direct_nodes}

            # Mark remaining nodes: IN_PROGRESS → COMPLETED, PENDING → SKIPPED
            for node in all_flat_nodes:
                if node.id in direct_node_ids:
                    continue
                if node.status == NodeStatus.IN_PROGRESS:
                    await self._complete_node(task_id, task, node, NodeStatus.COMPLETED)
                elif node.status == NodeStatus.PENDING:
                    await self._complete_node(task_id, task, node, NodeStatus.SKIPPED)

            # Mark parent loop nodes based on sub_nodes status
            for node in task.pipeline.nodes:
                if node.is_loop and node.status not in (NodeStatus.COMPLETED, NodeStatus.SKIPPED, NodeStatus.FAILED):
                    if node.sub_nodes:
                        sub_statuses = [sn.status for sn in node.sub_nodes]
                        if all(s == NodeStatus.COMPLETED for s in sub_statuses):
                            node.status = NodeStatus.COMPLETED
                        elif any(s == NodeStatus.FAILED for s in sub_statuses):
                            node.status = NodeStatus.FAILED
                        else:
                            node.status = NodeStatus.SKIPPED
                    else:
                        node.status = NodeStatus.SKIPPED
                    node.ended_at = datetime.now()
                    if node.started_at and node.ended_at:
                        node.duration_seconds = (node.ended_at - node.started_at).total_seconds()

            if direct_nodes:
                direct_node_info = [{"id": n.id, "name": n.name} for n in direct_nodes]
                await self._broadcast_ws(task_id, {
                    "type": "direct_execution_ready",
                    "task_id": task_id,
                    "direct_nodes": direct_node_info,
                })
                self._persist_task(task)
                return

            if task.status == TaskStatus.RUNNING:
                node_statuses = [n.status for n in all_flat_nodes]
                if any(s == NodeStatus.FAILED for s in node_statuses):
                    task.status = TaskStatus.FAILED
                elif all(s == NodeStatus.COMPLETED for s in node_statuses):
                    task.status = TaskStatus.COMPLETED
                else:
                    task.status = TaskStatus.COMPLETED
                task.ended_at = datetime.now()

                done_line = f"═══ E2E PIPELINE COMPLETED ═══"
                for node in all_flat_nodes:
                    self._stdout_buffers[task_id][node.id].append(done_line)
                    node.stdout_lines.append(done_line)
                    await self._broadcast_ws(task_id, {
                        "type": "stdout_line",
                        "task_id": task_id,
                        "node_id": node.id,
                        "line": done_line,
                    })

            await self._cleanup_processes(task_id, "terminated")

        except Exception as e:
            if active_node and active_node.status == NodeStatus.IN_PROGRESS:
                await self._complete_node(task_id, task, active_node, NodeStatus.FAILED, str(e))
            all_flat_nodes_err = []
            for node in task.pipeline.nodes:
                if node.is_loop and node.sub_nodes:
                    for sn in node.sub_nodes:
                        all_flat_nodes_err.append(sn)
                else:
                    all_flat_nodes_err.append(node)
            for node in all_flat_nodes_err:
                if node.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                    await self._complete_node(task_id, task, node, NodeStatus.FAILED, str(e))
            task.status = TaskStatus.FAILED
            task.ended_at = datetime.now()

            error_line = f"[ERROR] Task failed: {str(e)}"
            for node in all_flat_nodes_err:
                self._stdout_buffers[task_id][node.id].append(error_line)
                node.stdout_lines.append(error_line)
                await self._broadcast_ws(task_id, {
                    "type": "stdout_line",
                    "task_id": task_id,
                    "node_id": node.id,
                    "line": error_line,
                })

            await self._broadcast_ws(task_id, {"type": "task_failed", "task_id": task_id, "error": str(e)})

            # Mark processes as terminated on failure too
            await self._cleanup_processes(task_id, "terminated")

        self._persist_task(task)
        await self._broadcast_ws(task_id, {
            "type": "task_completed",
            "task_id": task_id,
            "status": task.status.value,
        })

    async def cancel_task(self, task_id: str):
        task = self._tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        # Kill all running OS processes for this task FIRST
        await self._kill_all_processes(task_id)

        task.status = TaskStatus.CANCELLED
        task.ended_at = datetime.now()
        if task_id in self._running_async_tasks:
            self._running_async_tasks[task_id].cancel()
            del self._running_async_tasks[task_id]
        self._persist_task(task)
        await self._broadcast_ws(task_id, {"type": "task_cancelled", "task_id": task_id})

    # ------------------------------------------------------------------ #
    # Process management
    # ------------------------------------------------------------------ #

    def get_processes(self, task_id: str) -> list[ProcessInfo]:
        """Get all tracked processes for a task."""
        result = []
        for key, proc_info in self._running_processes.items():
            if key.startswith(f"{task_id}:"):
                result.append(proc_info)
        return result

    async def kill_process(self, task_id: str, pid: int) -> ProcessInfo | None:
        """Kill a specific process by PID, validating it belongs to this task."""
        key = f"{task_id}:{pid}"
        proc_info = self._running_processes.get(key)
        if not proc_info:
            # Search all keys for this task+pid
            for k, p in self._running_processes.items():
                if k.startswith(f"{task_id}:") and p.pid == pid:
                    key = k
                    proc_info = p
                    break
        if not proc_info or proc_info.status != "running":
            return None

        await self._kill_process(proc_info)
        proc_info.status = "killed"
        await self._broadcast_process_update(task_id, proc_info)
        del self._running_processes[key]
        return proc_info

    async def _kill_process(self, proc_info: ProcessInfo) -> None:
        """Kill a process and its entire child tree."""
        try:
            if sys.platform == "win32":
                # Windows: taskkill /F /T /PID kills process + all children
                killer = await asyncio.create_subprocess_exec(
                    "taskkill", "/F", "/T", "/PID", str(proc_info.pid),
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await killer.wait()
            else:
                # Unix: SIGTERM to process group, then SIGKILL
                try:
                    os.killpg(os.getpgid(proc_info.pid), signal.SIGTERM)
                    await asyncio.sleep(1)
                    os.killpg(os.getpgid(proc_info.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    pass
        except Exception:
            pass

    async def _kill_all_processes(self, task_id: str) -> None:
        """Kill all running processes for a task."""
        keys_to_remove = []
        for key, proc_info in self._running_processes.items():
            if key.startswith(f"{task_id}:") and proc_info.status == "running":
                await self._kill_process(proc_info)
                proc_info.status = "killed"
                await self._broadcast_process_update(task_id, proc_info)
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del self._running_processes[key]

    async def _cleanup_processes(self, task_id: str, status: str) -> None:
        """Mark all running processes as terminated/killed and clean up."""
        keys_to_remove = []
        for key, proc_info in self._running_processes.items():
            if key.startswith(f"{task_id}:") and proc_info.status == "running":
                proc_info.status = status
                await self._broadcast_process_update(task_id, proc_info)
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del self._running_processes[key]

    async def _broadcast_process_update(self, task_id: str, proc_info: ProcessInfo):
        """Broadcast process status update via WebSocket."""
        await self._broadcast_ws(task_id, {
            "type": "process_update",
            "task_id": task_id,
            "pid": proc_info.pid,
            "agent_type": proc_info.agent_type,
            "status": proc_info.status,
            "started_at": proc_info.started_at.isoformat(),
        })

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

    def _find_node_by_id(self, task_id: str, node_id: str):
        task = self._tasks.get(task_id)
        if not task:
            return None
        for node in task.pipeline.nodes:
            if node.id == node_id:
                return node
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    if sn.id == node_id:
                        return sn
        return None

    async def activate_node_by_id(self, task_id: str, node_id: str):
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        task = self._tasks[task_id]
        await self._activate_node(task_id, task, node)

    async def write_node_stdout(self, task_id: str, node_id: str, line: str):
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        task = self._tasks.get(task_id)
        if task_id not in self._stdout_buffers:
            self._stdout_buffers[task_id] = {}
        if node_id not in self._stdout_buffers[task_id]:
            self._stdout_buffers[task_id][node_id] = []
        self._stdout_buffers[task_id][node_id].append(line)
        node.stdout_lines.append(line)
        if task_id in self._sse_queues and node_id in self._sse_queues[task_id]:
            await self._sse_queues[task_id][node_id].put(line)
        await self._broadcast_ws(task_id, {
            "type": "stdout_line",
            "task_id": task_id,
            "node_id": node_id,
            "line": line,
        })

    async def complete_node_by_id(self, task_id: str, node_id: str, status: str, error: str | None = None):
        node = self._find_node_by_id(task_id, node_id)
        if not node:
            return
        task = self._tasks[task_id]
        node_status = NodeStatus(status)
        await self._complete_node(task_id, task, node, node_status, error)
        all_done = True
        for n in task.pipeline.nodes:
            if n.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                all_done = False
                break
            if n.is_loop and n.sub_nodes:
                for sn in n.sub_nodes:
                    if sn.status in (NodeStatus.PENDING, NodeStatus.IN_PROGRESS):
                        all_done = False
                        break
        if all_done and task.status == TaskStatus.RUNNING:
            node_statuses = []
            for n in task.pipeline.nodes:
                if n.is_loop and n.sub_nodes:
                    node_statuses.extend(sn.status for sn in n.sub_nodes)
                else:
                    node_statuses.append(n.status)
            if any(s == NodeStatus.FAILED for s in node_statuses):
                task.status = TaskStatus.FAILED
            else:
                task.status = TaskStatus.COMPLETED
            task.ended_at = datetime.now()
            self._persist_task(task)
            await self._broadcast_ws(task_id, {
                "type": "task_completed",
                "task_id": task_id,
                "status": task.status.value,
            })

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
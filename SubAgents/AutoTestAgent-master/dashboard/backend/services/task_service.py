"""
任务管理服务

负责任务的生命周期管理，包括创建、执行、取消、删除等操作。
"""

import asyncio
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from logger import logger, get_task_logger
from constants import PROJECT_DIR, TASKS_DIR
from services.websocket_service import notify_clients
from models.task_models import TaskRequest, TaskStatus
from AutoTest.batch import execute_batch
from AutoTest.common.config import config_manager
from utils.report_utils import _check_case_result


class TaskService:
    """
    任务管理服务
    
    管理单个自动化测试任务的生命周期，包括：
    - 任务创建和存储
    - 任务执行（调用 Single Agent 或 Layered Agent）
    - 任务状态更新
    - 任务取消和删除
    - 报告生成和管理
    
    Attributes:
        tasks_store: 任务数据存储字典（task_id -> task_data）
        running_tasks: 正在运行的任务字典（task_id -> asyncio.Task）
        plans_store: 计划数据存储字典（plan_id -> plan_data）
    """
    
    def __init__(self, tasks_store: dict, running_tasks: dict[str, asyncio.Task], plans_store: dict):
        """
        初始化任务服务
        
        Args:
            tasks_store: 任务数据存储字典
            running_tasks: 正在运行的任务字典
            plans_store: 计划数据存储字典
        """
        self.tasks_store = tasks_store
        self.running_tasks = running_tasks
        self.plans_store = plans_store
        self._execution_semaphore = asyncio.Semaphore(1)
        self._cases_exec_cache: dict[str, dict] | None = None
        self._cases_exec_cache_time: float = 0
        logger.info("任务服务初始化完成")
    
    def save_task(self, task_id: str, data: dict):
        """
        保存任务数据到文件
        
        Args:
            task_id: 任务唯一标识符
            data: 任务数据字典
        """
        with open(TASKS_DIR / f"{task_id}.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.debug(f"任务数据已保存：{task_id}")
    
    def update_task(self, task_id: str, updates: dict):
        """
        更新任务数据
        
        Args:
            task_id: 任务唯一标识符
            updates: 要更新的字段字典
        """
        if task_id not in self.tasks_store:
            return
        task_data = self.tasks_store[task_id]
        task_data.update(updates)
        task_data["updated_at"] = datetime.now().isoformat()
        self.save_task(task_id, task_data)
    
    def load_all_tasks(self):
        """
        加载所有任务数据
        
        从 TASKS_DIR 目录读取所有 .json 文件，加载到 tasks_store 中。
        """
        logger.info("开始加载所有任务数据")
        for task_file in TASKS_DIR.glob("*.json"):
            try:
                with open(task_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.tasks_store[data["task_id"]] = data
            except Exception as e:
                logger.warning(f"加载任务文件失败 {task_file}: {e}")
        logger.info(f"任务数据加载完成，共 {len(self.tasks_store)} 个任务")
    
    async def run_task(self, task_id: str, request: TaskRequest):
        """
        执行任务
        
        统一走批量执行路径。无 cases 时合成 1 个用例的批量任务。
        通过 semaphore 保证同一时刻只有一个任务在执行，避免设备并发冲突。
        
        Args:
            task_id: 任务唯一标识符
            request: 任务请求对象
        """
        async with self._execution_semaphore:
            task_data = self.tasks_store[task_id]
            cases = task_data.get("cases")
            
            if not cases:
                task_name = request.task_name or f"web_task_{task_id[:8]}"
                cases = [{"case_name": task_name, "test_steps": request.task, "uuid": task_id}]
                task_data["cases"] = cases
                self.save_task(task_id, task_data)
            
            await self._run_batch(task_id, task_data, cases)
    
    async def _run_batch(self, task_id: str, task_data: dict, cases: list, start_index: int = 0):
        """
        批量执行：逐个运行 cases 中的用例
        
        Args:
            task_id: 任务唯一标识符
            task_data: 任务数据字典
            cases: 用例列表
            start_index: 断点续执行起始索引（0 表示从头开始，>0 表示跳过已完成用例）
        """
        logger.info(f"开始批量执行任务 {task_id}，共 {len(cases)} 个用例，start_index={start_index}")
        
        # 断点续执行时不重置状态（已经是 running）
        if start_index == 0:
            task_data["status"] = "running"
        task_data["updated_at"] = datetime.now().isoformat()
        self.save_task(task_id, task_data)
        
        task_dir = str(TASKS_DIR / task_id)
        os.makedirs(task_dir, exist_ok=True)
        task_data["task_dir"] = task_dir
        task_data["report_dir"] = task_dir
        self.save_task(task_id, task_data)
        
        batch_logger = get_task_logger(f"batch_{task_id}", task_dir, filename="batch.log")
        total_cases = len(cases)

        try:
            task_data["total_cases"] = total_cases
            self.save_task(task_id, task_data)

            config_manager.load_file_config()
            config = config_manager.get_effective_config()
            remaining_cases = cases[start_index:]
            batch_dir = Path(task_dir) if start_index == 0 else Path(task_dir) / "resume"
            batch_dir.mkdir(parents=True, exist_ok=True)
            testcase_file = batch_dir / f".temp_dashboard_{task_id}.jsonl"
            testcase_file.write_text(
                "".join(json.dumps(case, ensure_ascii=False) + "\n" for case in remaining_cases),
                encoding="utf-8",
            )

            case_indexes = {
                self._case_key(case): idx
                for idx, case in enumerate(cases, 1)
            }
            loop = asyncio.get_running_loop()

            def on_result(result: dict) -> None:
                original_index = case_indexes.get(self._result_key(result), result.get("exec_index", 0))
                asyncio.run_coroutine_threadsafe(
                    notify_clients("case_completed", {
                        "task_id": task_id,
                        "exec_index": original_index,
                        "case_name": result.get("case_name", ""),
                        "status": result.get("status", "UNKNOWN"),
                        "duration": result.get("duration_seconds", 0),
                        "total_cases": total_cases,
                    }),
                    loop,
                )

            batch_logger.info(f"调用 AutoTest 批量入口，共 {len(remaining_cases)} 个用例")
            await asyncio.to_thread(
                execute_batch,
                task_dir=str(batch_dir),
                testcases=str(testcase_file),
                category="dashboard",
                work_dir=str(PROJECT_DIR),
                config="",
                device="",
                ip=config.ip,
                port=config.port,
                playback=False,
                memory_dir="",
                on_result=on_result,
            )
            testcase_file.unlink(missing_ok=True)

            run_results = self._read_jsonl(batch_dir / "task_results.jsonl")
            pass_count = task_data.get("pass_count", 0) if start_index else 0
            fail_count = task_data.get("fail_count", 0) if start_index else 0
            with (Path(task_dir) / "task_results.jsonl").open("a", encoding="utf-8") as result_file:
                for result in run_results:
                    result["exec_index"] = case_indexes.get(self._result_key(result), result.get("exec_index", 0))
                    if result["exec_index"] < 1 or result["exec_index"] > len(cases):
                        raise ValueError(f"AutoTest 返回了无法映射的用例结果: {result.get('case_name', '')}")
                    result_file.write(json.dumps(result, ensure_ascii=False) + "\n")
                    original_case = cases[result["exec_index"] - 1]
                    original_case.update({
                        "exec_index": result["exec_index"],
                        "report_dir": result.get("report_dir", ""),
                        "case_dir": result.get("case_dir", ""),
                        "html_path": result.get("html_path", ""),
                        "report_status": result.get("report_status", ""),
                        "start_time": result.get("start_time", ""),
                        "end_time": result.get("end_time", ""),
                        "duration_seconds": result.get("duration_seconds", 0),
                        "status": result.get("status", "UNKNOWN"),
                        "return_code": result.get("return_code", 0),
                        "reason": result.get("reason", ""),
                    })
                    if result.get("status") == "PASS":
                        pass_count += 1
                    elif result.get("status") in ("FAIL", "UNKNOWN"):
                        fail_count += 1

            task_data["completed_cases"] = min(total_cases, start_index + len(run_results))
            task_data["pass_count"] = pass_count
            task_data["fail_count"] = fail_count
            task_data["current_exec_index"] = task_data["completed_cases"]
            task_data["current_case_dir"] = str(batch_dir)
            task_data["updated_at"] = datetime.now().isoformat()
            self.save_task(task_id, task_data)
            
            task_data["status"] = "completed"
            task_data["result"] = "success"
            self.invalidate_cases_exec_cache()
            
            await notify_clients("task_completed", {
                "task_id": task_id,
                "task_name": task_data.get("task_name"),
                "result": "success",
                "pass_count": pass_count,
                "fail_count": fail_count,
                "total_cases": total_cases,
            })
            
            logger.info(f"批量任务 {task_id} 执行完成")
        
        except asyncio.CancelledError:
            logger.info(f"批量任务 {task_id} 被用户取消")
            task_data["status"] = "cancelled"
            task_data["result"] = "cancelled"
            await notify_clients("task_failed", {
                "task_id": task_id,
                "task_name": task_data.get("task_name"),
                "result": "cancelled"
            })
        
        except Exception as e:
            batch_logger.exception(f"批量任务 {task_id} 执行失败: {e}")
            logger.exception(f"批量任务 {task_id} 执行失败: {e}")
            task_data["status"] = "failed"
            task_data["result"] = "failed"
            task_data["error_message"] = str(e)
            await notify_clients("task_failed", {
                "task_id": task_id,
                "task_name": task_data.get("task_name"),
                "result": "failed",
                "error_message": str(e)[:200]
            })
        
        finally:
            task_data["updated_at"] = datetime.now().isoformat()
            self.save_task(task_id, task_data)
    
    async def _run_batch_gated(self, task_id: str, task_data: dict, cases: list, start_index: int = 0):
        """通过 semaphore 门控的批量执行，用于 resume 场景"""
        async with self._execution_semaphore:
            await self._run_batch(task_id, task_data, cases, start_index)
    
    async def resume_orphan_tasks(self):
        """
        标记被中断的孤儿任务
        
        后端重启时，检测 status == "running" 的孤儿任务，
        将其标记为 "interrupted" 状态，等待用户手动恢复。
        """
        orphan_tasks = [
            (tid, td) for tid, td in self.tasks_store.items()
            if td.get("status") == "running"
        ]
        
        if not orphan_tasks:
            logger.info("未发现孤儿任务")
            return
        
        logger.info(f"发现 {len(orphan_tasks)} 个孤儿任务，标记为 interrupted")
        
        for task_id, task_data in orphan_tasks:
            task_data["status"] = "interrupted"
            task_data["updated_at"] = datetime.now().isoformat()
            self.save_task(task_id, task_data)
            
            await notify_clients("task_interrupted", {
                "task_id": task_id,
                "task_name": task_data.get("task_name"),
            })
    
    async def resume_task(self, task_id: str, start_index: Optional[int] = None) -> dict:
        """
        恢复被中断的任务
        
        从指定位置继续执行批量任务。
        
        Args:
            task_id: 任务唯一标识符
            start_index: 起始用例索引（0-based），None 时自动从断点继续
        
        Returns:
            dict: 包含恢复结果的字典
        """
        if task_id not in self.tasks_store:
            raise ValueError("Task not found")
        
        task_data = self.tasks_store[task_id]
        
        if task_data.get("status") not in ("interrupted", "failed", "cancelled"):
            raise ValueError("Task is not resumable")
        
        cases = task_data.get("cases")
        if not cases:
            raise ValueError("Cannot resume non-batch task")
        
        # 计算断点位置（用户未指定时自动计算）
        if start_index is None:
            start_index = self._count_completed_cases(task_data)
        else:
            # 校验用户指定的索引范围
            if start_index < 0 or start_index > len(cases):
                raise ValueError(f"start_index must be between 0 and {len(cases)}")
        
        logger.info(f"恢复任务 {task_id}，从第 {start_index + 1} 个用例开始执行")
        
        # 更新状态为 running
        task_data["status"] = "running"
        task_data["updated_at"] = datetime.now().isoformat()
        self.save_task(task_id, task_data)
        
        # 后台执行恢复任务
        bg = asyncio.create_task(self._run_batch_gated(task_id, task_data, cases, start_index))
        self.running_tasks[task_id] = bg
        bg.add_done_callback(lambda t, tid=task_id: self.running_tasks.pop(tid, None))
        
        await notify_clients("task_resumed", {
            "task_id": task_id,
            "task_name": task_data.get("task_name"),
            "start_index": start_index,
            "total_cases": len(cases),
        })
        
        return {
            "message": "Task resumed",
            "task_id": task_id,
            "start_index": start_index,
            "total_cases": len(cases),
        }
    
    async def _check_device_available(self, retries: int = 3, delay: float = 2.0) -> bool:
        """检查 HDC 设备是否可用，支持重试（重启时设备可能需要时间重新连接）"""
        from services.device_service import _run_hdc
        for attempt in range(1, retries + 1):
            try:
                result = await asyncio.to_thread(_run_hdc, ["hdc", "list", "targets"])
                if result.returncode == 0:
                    output = result.stdout.strip()
                    if output and output != "[Empty]":
                        return True
                logger.info(f"设备检查第 {attempt}/{retries} 次未通过，{delay}s 后重试")
            except Exception as e:
                logger.warning(f"设备检查第 {attempt}/{retries} 次异常: {e}，{delay}s 后重试")
            if attempt < retries:
                await asyncio.sleep(delay)
        return False
    
    def _count_completed_cases(self, task_data: dict) -> int:
        """从 task_results.jsonl 统计已完成的用例数量，作为断点续执行的 start_index。
        校验 JSON 有效性以排除崩溃时半截写入的行。"""
        task_dir = task_data.get("task_dir")
        if not task_dir:
            return 0
        
        jsonl_file = Path(task_dir) / "task_results.jsonl"
        if not jsonl_file.exists():
            return 0
        
        count = 0
        try:
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        try:
                            json.loads(line)
                            count += 1
                        except json.JSONDecodeError:
                            pass
        except Exception:
            pass
        return count

    @staticmethod
    def _case_key(case: dict) -> tuple[str, ...]:
        uuid_value = case.get("uuid")
        if uuid_value:
            return ("uuid", str(uuid_value))
        return ("case", str(case.get("case_name", "")), str(case.get("test_steps", "")))

    @staticmethod
    def _result_key(result: dict) -> tuple[str, ...]:
        uuid_value = result.get("uuid")
        if uuid_value:
            return ("uuid", str(uuid_value))
        return ("case", str(result.get("case_name", "")), str(result.get("test_steps", "")))

    @staticmethod
    def _read_jsonl(path: Path) -> list[dict]:
        if not path.exists():
            return []
        results = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    results.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return results
    
    async def create_task(self, request: TaskRequest) -> TaskStatus:
        """
        创建新任务
        
        Args:
            request: 任务请求对象，可包含 cases、source_plans、source_cases
        
        Returns:
            TaskStatus: 任务状态对象
        """
        logger.info(f"创建新任务：{request.task}")
        
        now_dt = datetime.now()
        task_id = now_dt.strftime("%Y%m%d_%H%M%S_") + f"{now_dt.microsecond // 1000:03d}"
        now = now_dt.isoformat()
        
        task_data = {
            "task_id": task_id,
            "status": "pending",
            "task": request.task,
            "task_name": request.task_name,
            "cases": request.cases or None,
            "source_plans": request.source_plans or None,
            "source_cases": request.source_cases or None,
            "created_at": now,
            "updated_at": now,
            "result": None,
            "report_dir": None,
            "comparison_group_id": request.comparison_group_id,
        }
        
        self.tasks_store[task_id] = task_data
        self.save_task(task_id, task_data)
        
        bg = asyncio.create_task(self.run_task(task_id, request))
        self.running_tasks[task_id] = bg
        bg.add_done_callback(lambda t: self.running_tasks.pop(task_id, None))
        
        logger.info(f"任务创建成功：{task_id}")
        return TaskStatus(**task_data)
    
    async def cancel_task(self, task_id: str) -> dict:
        """
        取消任务
        
        Args:
            task_id: 任务唯一标识符
        
        Returns:
            dict: 包含取消结果的字典
        """
        logger.info(f"取消任务：{task_id}")
        
        if task_id not in self.tasks_store:
            raise ValueError("Task not found")
        
        task_data = self.tasks_store[task_id]
        
        if task_data["status"] not in ("running", "pending"):
            raise ValueError("Task is not running")
        
        # 取消后台任务并等待其完成清理
        bg = self.running_tasks.get(task_id)
        if bg and not bg.done():
            bg.cancel()
            try:
                await bg
            except (asyncio.CancelledError, Exception):
                pass
        
        # 更新任务状态
        task_data["status"] = "cancelled"
        task_data["result"] = "cancelled"
        task_data["updated_at"] = datetime.now().isoformat()
        self.save_task(task_id, task_data)
        
        await notify_clients("task_failed", {
            "task_id": task_id,
            "task_name": task_data.get("task_name"),
            "result": "cancelled"
        })
        
        logger.info(f"任务 {task_id} 已取消")
        return {"message": "Task cancelled", "task_id": task_id}
    
    async def delete_task(self, task_id: str) -> dict:
        """
        删除任务
        
        Args:
            task_id: 任务唯一标识符
        
        Returns:
            dict: 包含删除结果的字典
        """
        logger.info(f"删除任务：{task_id}")
        
        if task_id not in self.tasks_store:
            raise ValueError("Task not found")
        
        task_data = self.tasks_store.pop(task_id)
        (TASKS_DIR / f"{task_id}.json").unlink(missing_ok=True)
        
        # 删除报告目录及其父目录（如果为空）
        report_dir = task_data.get("report_dir")
        if report_dir and Path(report_dir).exists():
            shutil.rmtree(report_dir, ignore_errors=True)
            logger.info(f"任务 {task_id} 报告目录已删除")
            
            # 尝试删除空的父目录（task_id 目录）
            parent_dir = Path(report_dir).parent
            if parent_dir.exists() and parent_dir != TASKS_DIR:
                try:
                    parent_dir.rmdir()  # 仅在目录为空时删除
                    logger.info(f"任务 {task_id} 父目录已删除")
                except OSError:
                    pass  # 目录不为空，保留
        
        logger.info(f"任务 {task_id} 已删除")
        return {"message": "Task deleted", "task_id": task_id}
    
    async def batch_delete_tasks(self, task_ids: list[str]) -> dict:
        """
        批量删除任务
        
        Args:
            task_ids: 任务ID列表
        
        Returns:
            dict: 包含删除结果的字典
        """
        logger.info(f"批量删除任务：{task_ids}")
        
        deleted = []
        for task_id in task_ids:
            if task_id in self.tasks_store:
                task_data = self.tasks_store.pop(task_id)
                (TASKS_DIR / f"{task_id}.json").unlink(missing_ok=True)
                
                report_dir = task_data.get("report_dir")
                if report_dir and Path(report_dir).exists():
                    shutil.rmtree(report_dir, ignore_errors=True)
                    
                    # 尝试删除空的父目录
                    parent_dir = Path(report_dir).parent
                    if parent_dir.exists() and parent_dir != TASKS_DIR:
                        try:
                            parent_dir.rmdir()
                        except OSError:
                            pass
                
                deleted.append(task_id)
        
        logger.info(f"批量删除完成，已删除 {len(deleted)} 个任务")
        return {"deleted": deleted}
    
    def read_task_results(self, task_data: dict) -> list[dict]:
        """读取任务的 task_results.jsonl（公开方法，供 ComparisonService 等外部调用）"""
        task_dir = task_data.get("task_dir")
        if not task_dir:
            return []
        
        jsonl_file = Path(task_dir) / "task_results.jsonl"
        if not jsonl_file.exists():
            return []
        
        results = []
        try:
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        results.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        except Exception:
            pass
        return results
    
    def get_plan_execution_status(self, plan_id: str) -> dict | None:
        """
        获取计划的执行情况
        
        查找所有引用该计划的任务（通过 source_plans），聚合执行结果。
        
        Args:
            plan_id: 计划唯一标识符
        
        Returns:
            dict: 计划执行状态，包含 total_runs、pass_count、fail_count、pass_rate 等
                  如果没有相关任务则返回 None
        """
        logger.info(f"获取计划执行状态：{plan_id}")
        
        all_runs = []
        
        for task_id, task_data in self.tasks_store.items():
            source_plans = task_data.get("source_plans") or []
            if plan_id not in source_plans:
                continue
            
            results = self.read_task_results(task_data)
            for item in results:
                item["_task_id"] = task_id
                item["_task_status"] = task_data.get("status")
                all_runs.append(item)
        
        if not all_runs:
            return None
        
        durations = [r["duration_seconds"] for r in all_runs if r.get("duration_seconds") and r["duration_seconds"] > 0]
        pass_count = sum(1 for r in all_runs if r.get("status") == "PASS")
        fail_count = sum(1 for r in all_runs if r.get("status") in ("FAIL", "UNKNOWN"))
        
        return {
            "plan_id": plan_id,
            "total_runs": len(all_runs),
            "pass_count": pass_count,
            "fail_count": fail_count,
            "pass_rate": round(pass_count / len(all_runs) * 100, 1) if all_runs else 0,
            "avg_duration": round(sum(durations) / len(durations), 1) if durations else 0,
            "max_duration": round(max(durations), 1) if durations else 0,
            "min_duration": round(min(durations), 1) if durations else 0,
            "last_run": sorted(all_runs, key=lambda r: r.get("start_time", ""), reverse=True)[0] if all_runs else None,
        }
    
    def invalidate_cases_exec_cache(self):
        self._cases_exec_cache = None
        self._cases_exec_cache_time = 0

    def get_cases_execution_status(self) -> dict[str, dict]:
        """
        获取所有用例的执行情况
        
        遍历所有任务的 task_results.jsonl，按 test_steps 聚合执行结果。
        使用 60s TTL 缓存以减少重复计算。
        
        Returns:
            dict: 以 test_steps 为 key 的执行状态字典
        """
        now = time.monotonic()
        if self._cases_exec_cache is not None and (now - self._cases_exec_cache_time) < 60:
            logger.info("返回缓存的用例执行状态")
            return self._cases_exec_cache

        logger.info("获取用例执行状态")
        
        history: dict[str, list[dict]] = {}
        
        for task_id, task_data in self.tasks_store.items():
            results = self.read_task_results(task_data)
            
            if not results:
                report_dir = task_data.get("report_dir", "")
                task_desc = task_data.get("task", "")
                if report_dir and task_desc and task_data.get("status") not in ("pending", "running"):
                    total_tokens = 0
                    rpath = Path(report_dir)
                    if rpath.exists():
                        json_files = [f for f in rpath.rglob("*.json")
                                      if not f.name.endswith("_optimize.json")]
                        if json_files:
                            report_json = max(json_files, key=lambda f: f.stat().st_mtime)
                            try:
                                with open(report_json, "r", encoding="utf-8") as rf:
                                    report_data = json.load(rf)
                                    total_tokens = report_data.get("total_tokens", {}).get("total", 0)
                            except Exception:
                                pass
                    
                    created = task_data.get("created_at", "")
                    updated = task_data.get("updated_at", "")
                    duration = 0
                    if created and updated:
                        try:
                            duration = (datetime.fromisoformat(updated) - datetime.fromisoformat(created)).total_seconds()
                        except Exception:
                                pass
                    
                    case_status, reason = _check_case_result(report_dir)
                    
                    results = [{
                        "test_steps": task_desc,
                        "exec_index": 1,
                        "status": case_status,
                        "duration_seconds": round(duration, 2),
                        "start_time": created,
                        "end_time": updated,
                        "report_dir": report_dir,
                        "reason": reason,
                        "_fallback_tokens": total_tokens,
                    }]
            
            for item in results:
                test_steps = item.get("test_steps", "")
                if not test_steps:
                    continue
                
                if test_steps not in history:
                    history[test_steps] = []
                
                report_dir = item.get("report_dir", "")
                total_tokens = item.get("_fallback_tokens", 0)
                
                if report_dir and total_tokens == 0:
                    report_path = Path(report_dir)
                    if report_path.exists():
                        json_files = [f for f in report_path.rglob("*.json")
                                      if not f.name.endswith("_optimize.json")]
                        if json_files:
                            report_json = max(json_files, key=lambda f: f.stat().st_mtime)
                            try:
                                with open(report_json, "r", encoding="utf-8") as rf:
                                    report_data = json.load(rf)
                                    total_tokens = report_data.get("total_tokens", {}).get("total", 0)
                            except Exception:
                                pass
                
                history[test_steps].append({
                    "task_id": task_id,
                    "exec_index": item.get("exec_index", 0),
                    "status": item.get("status", "UNKNOWN"),
                    "duration_seconds": item.get("duration_seconds", 0),
                    "start_time": item.get("start_time", ""),
                    "end_time": item.get("end_time", ""),
                    "reason": item.get("reason", ""),
                    "total_tokens": total_tokens,
                })
        
        result = {}
        
        for test_steps, runs in history.items():
            durations = [r["duration_seconds"] for r in runs if r.get("duration_seconds") and r["duration_seconds"] > 0]
            pass_count = sum(1 for r in runs if r.get("status") == "PASS")
            fail_count = sum(1 for r in runs if r.get("status") in ("FAIL", "UNKNOWN"))
            tokens_list = [r.get("total_tokens", 0) for r in runs if r.get("total_tokens", 0) > 0]
            
            total_tokens = sum(tokens_list)
            avg_tokens = round(sum(tokens_list) / len(tokens_list)) if tokens_list else 0
            max_tokens = max(tokens_list) if tokens_list else 0
            
            result[test_steps] = {
                "total_runs": len(runs),
                "pass_count": pass_count,
                "fail_count": fail_count,
                "pass_rate": round(pass_count / len(runs) * 100, 1) if runs else 0,
                "avg_duration": round(sum(durations) / len(durations), 1) if durations else 0,
                "max_duration": round(max(durations), 1) if durations else 0,
                "min_duration": round(min(durations), 1) if durations else 0,
                "total_tokens": total_tokens,
                "avg_tokens": avg_tokens,
                "max_tokens": max_tokens,
                "last_run": sorted(runs, key=lambda r: r.get("start_time", ""), reverse=True)[0] if runs else None,
                "runs": sorted(runs, key=lambda r: r.get("start_time", ""), reverse=True),
            }
        
        logger.info(f"返回 {len(result)} 个用例的执行状态")
        self._cases_exec_cache = result
        self._cases_exec_cache_time = time.monotonic()
        return result

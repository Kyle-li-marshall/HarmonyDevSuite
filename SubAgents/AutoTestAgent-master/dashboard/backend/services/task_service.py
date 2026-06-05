"""
任务管理服务

负责任务的生命周期管理，包括创建、执行、取消、删除等操作。
"""

import argparse
import asyncio
import dataclasses
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from logger import logger, get_task_logger
from constants import TASKS_DIR
from services.websocket_service import notify_clients
from models.task_models import TaskRequest, TaskStatus
from AutoTest.config import config_manager
from utils.file_utils import _sanitize_filename
from utils.report_utils import _check_case_result, _strip_bom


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
        
        try:
            config_manager.load_file_config()
            base_config = config_manager.get_effective_config()
            
            clone_kwargs = {}
            config_overrides = task_data.get("config_overrides")
            if config_overrides:
                for key in ("unified_model_name", "unified_temperature", "unified_top_p", "unified_frequency_penalty"):
                    if key in config_overrides:
                        clone_kwargs[key] = config_overrides[key]
            if not base_config.debug_mode:
                clone_kwargs["debug_mode"] = "file"
            clone_kwargs["apirec"] = True
            config = dataclasses.replace(base_config, **clone_kwargs) if clone_kwargs else base_config
            
            prompt_version = task_data.get("prompt_version")
            
            from AutoTest.single_agent.agent import single_agent_chat
            
            total_cases = len(cases)
            jsonl_file = os.path.join(task_dir, "task_results.jsonl")
            
            # 断点续执行时从 task_data 读取已有的通过/失败计数
            if start_index > 0:
                pass_count = task_data.get("pass_count", 0)
                fail_count = task_data.get("fail_count", 0)
            else:
                pass_count = 0
                fail_count = 0
            
            task_data["total_cases"] = total_cases
            self.save_task(task_id, task_data)
            
            for idx in range(1, total_cases + 1):
                # 断点续执行安全守卫：跳过已完成的用例
                if idx <= start_index:
                    continue
                case = cases[idx - 1]
                case_name = case.get('case_name', '') or case.get('app_name', '')
                test_steps = case.get('test_steps', '')
                uuid_str = case.get('uuid', '')
                
                dirname = _sanitize_filename(f"{str(idx).zfill(3)}_{case_name}")
                case_report_dir = os.path.join(task_dir, dirname).replace('\\', '/')
                
                if os.path.exists(case_report_dir):
                    shutil.rmtree(case_report_dir)
                os.makedirs(case_report_dir, exist_ok=True)
                
                task_data["current_exec_index"] = idx
                task_data["current_case_dir"] = case_report_dir
                self.save_task(task_id, task_data)
                
                batch_logger.info(f"[{str(idx).zfill(3)}/{total_cases}] 执行: {case_name}")
                
                # 构造 run_id: {task_id}:{exec_index}:{timestamp}
                run_timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
                run_id = f"{task_id}:{idx}:{run_timestamp}"
                
                args = argparse.Namespace(
                    task=test_steps,
                    task_name=case_name or f"batch_case_{idx}",
                    device=None,
                    ip=config.ip,
                    port=config.port,
                    verbose=False,
                    json_output=True,
                    report_dir=case_report_dir,
                    config=None,
                    mode=config.agent_mode,
                    run_id=run_id,
                )
                
                start_time = datetime.now()
                status = 'UNKNOWN'
                reason = ''
                return_code = 0
                
                try:
                    await single_agent_chat(args, config, prompt_version=prompt_version)
                    status, reason = _check_case_result(case_report_dir)
                except Exception as e:
                    batch_logger.exception(f"用例 {idx} 执行失败: {e}")
                    status = 'FAIL'
                    reason = f'执行异常：{str(e)}'
                    return_code = -1
                
                end_time = datetime.now()
                duration = (end_time - start_time).total_seconds()
                
                if status == 'PASS':
                    pass_count += 1
                elif status == 'FAIL':
                    fail_count += 1
                
                result_data = {
                    'exec_index': idx,
                    'uuid': uuid_str,
                    'case_name': case_name,
                    'test_steps': test_steps,
                    'report_dir': case_report_dir,
                    'start_time': start_time.strftime("%Y-%m-%d %H:%M:%S"),
                    'end_time': end_time.strftime("%Y-%m-%d %H:%M:%S"),
                    'duration_seconds': round(duration, 2),
                    'status': status,
                    'return_code': return_code,
                    'reason': reason,
                }
                
                with open(jsonl_file, 'a', encoding='utf-8') as f:
                    json.dump(result_data, f, ensure_ascii=False)
                    f.write('\n')
                
                # 更新 task_data["cases"] 中的结果字段
                case.update({
                    'exec_index': idx,
                    'report_dir': case_report_dir,
                    'start_time': start_time.strftime("%Y-%m-%d %H:%M:%S"),
                    'end_time': end_time.strftime("%Y-%m-%d %H:%M:%S"),
                    'duration_seconds': round(duration, 2),
                    'status': status,
                    'return_code': return_code,
                    'reason': reason,
                })
                
                task_data["completed_cases"] = idx
                task_data["pass_count"] = pass_count
                task_data["fail_count"] = fail_count
                task_data["updated_at"] = datetime.now().isoformat()
                self.save_task(task_id, task_data)
                
                await notify_clients("case_completed", {
                    "task_id": task_id,
                    "exec_index": idx,
                    "case_name": case_name,
                    "status": status,
                    "duration": round(duration, 2),
                    "pass_count": pass_count,
                    "fail_count": fail_count,
                    "total_cases": total_cases,
                })
            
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
            "config_overrides": request.config_overrides,
            "prompt_version": request.prompt_version,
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
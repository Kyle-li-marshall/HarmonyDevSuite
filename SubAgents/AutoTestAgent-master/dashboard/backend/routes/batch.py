"""
批量计划路由

提供计划管理相关的 API 接口：
- 计划 CRUD（创建、查询、删除）
- 执行计划（创建任务并启动批量执行）
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from logger import logger
from constants import PLANS_DIR, DASHBOARD_DIR, PROJECT_DIR
from models.batch_models import BatchPlan, BatchPlanRequest, BatchDeleteRequest
from models.task_models import TaskRequest, TaskStatus
from models.pagination import PaginatedResponse
from utils.report_utils import _serve_report_html, _find_agent_log, _get_case_dir, _find_all_report_subdirs, load_annotations, _strip_bom
from services.report_service import ReportService
# TASK-2 (RC-3 修复): 使用共享的带缓存路径查找函数，替代本地重复实现
from utils.path_cache import find_case_dir_by_index


def register_batch_routes(app: FastAPI, plan_service, plans_store: dict, tasks_store: dict, task_service=None):
    """
    注册批量计划相关路由
    
    Args:
        app: FastAPI 应用实例
        plan_service: 计划服务实例
        plans_store: 计划数据存储字典
        tasks_store: 任务数据存储字典
        task_service: 任务服务实例（用于执行计划时创建任务）
    """
    
    report_service = ReportService()
    
    @app.post("/api/batch/plans", response_model=BatchPlan)
    async def create_batch_plan(body: BatchPlanRequest):
        """创建计划（只保存元数据，不执行）"""
        logger.info(f"API: 创建计划 - 类别：{body.category}")
        return plan_service.create_plan(body)

    @app.post("/api/batch/execute", response_model=TaskStatus)
    async def execute_batch_plan(body: BatchPlanRequest):
        """
        执行计划：读取计划的用例文件，创建任务并启动批量执行

        Returns:
            TaskStatus: 新创建的任务状态对象
        """
        logger.info(f"API: 执行计划 - 类别：{body.category}")

        testcases_path = body.testcases_path
        if testcases_path.startswith("resources/plans/"):
            testcases_path = str(DASHBOARD_DIR / testcases_path)

        resolved_path = Path(testcases_path).resolve()
        if not str(resolved_path).startswith(str(DASHBOARD_DIR.resolve())) and not str(resolved_path).startswith(str(PROJECT_DIR.resolve())):
            raise HTTPException(status_code=400, detail=f"Invalid testcases path: {body.testcases_path}")
        testcases_path = str(resolved_path)

        if not Path(testcases_path).exists():
            raise HTTPException(status_code=404, detail=f"Testcases file not found: {testcases_path}")

        with open(testcases_path, "r", encoding="utf-8") as f:
            content = f.read()
            content = _strip_bom(content)
            content_stripped = content.strip()
            if content_stripped.startswith("["):
                cases = json.loads(content_stripped)
            else:
                cases = [json.loads(line) for line in content.split("\n") if line.strip()]

        if not cases:
            raise HTTPException(status_code=400, detail="No cases found in testcases file")

        source_plans = []
        for plan_id, plan_data in plans_store.items():
            if plan_data.get("testcases_path") == body.testcases_path:
                source_plans.append(plan_id)

        task_request = TaskRequest(
            task=f"批量执行: {body.category}",
            task_name=body.category,
            cases=cases,
            source_plans=source_plans,
            source_cases=[c.get("uuid", "") for c in cases if c.get("uuid")],
        )

        if not task_service:
            raise HTTPException(status_code=500, detail="Task service not available")
        return await task_service.create_task(task_request)
    
    @app.get("/api/batch/plans")
    async def list_batch_plans(
        page: Optional[int] = None,
        page_size: Optional[int] = None,
    ):
        """
        获取计划列表

        支持分页，不传分页参数时返回全量列表（向后兼容）。
        """
        logger.info("API: 获取计划列表")
        plans = [BatchPlan(**v) for v in plans_store.values()]
        plans.sort(key=lambda p: p.created_at, reverse=True)

        if page is None or page_size is None:
            return plans

        total = len(plans)
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        start = (page - 1) * page_size
        items = plans[start:start + page_size]

        return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)
    
    @app.get("/api/batch/plans/{plan_id}", response_model=BatchPlan)
    async def get_batch_plan(plan_id: str):
        """获取单个计划"""
        if plan_id not in plans_store:
            raise HTTPException(status_code=404, detail="Plan not found")
        return BatchPlan(**plans_store[plan_id])
    
    @app.delete("/api/batch/plans/{plan_id}")
    async def delete_batch_plan(plan_id: str):
        """删除计划"""
        if not plan_service.delete_plan(plan_id):
            raise HTTPException(status_code=404, detail="Plan not found")
        return {"message": "Plan deleted", "plan_id": plan_id}
    
    @app.delete("/api/batch/plans/batch")
    async def batch_delete_batch_plans(request: BatchDeleteRequest):
        """批量删除计划"""
        deleted = []
        for plan_id in request.plan_ids:
            if plan_service.delete_plan(plan_id):
                deleted.append(plan_id)
        return {"deleted": deleted}
    
    @app.get("/api/tasks/{task_id}/cases")
    async def get_task_cases(task_id: str):
        """
        获取任务的用例列表
        
        从 task_results.jsonl 读取已完成用例，
        从 task.cases 补充未完成的用例。
        """
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task = tasks_store[task_id]
        task_dir = task.get("task_dir")
        cases = task.get("cases") or []
        
        if not task_dir:
            return []
        
        completed: dict[int, dict] = {}
        jsonl_file = Path(task_dir) / "task_results.jsonl"
        
        if jsonl_file.exists():
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        completed[item.get("exec_index", 0)] = {
                            "exec_index": item.get("exec_index", 0),
                            "uuid": item.get("uuid", ""),
                            "case_name": item.get("case_name", ""),
                            "test_steps": item.get("test_steps", ""),
                            "status": item.get("status", "UNKNOWN"),
                            "duration_seconds": item.get("duration_seconds", 0),
                            "reason": item.get("reason", ""),
                            "report_dir": item.get("report_dir", ""),
                            "start_time": item.get("start_time", ""),
                            "end_time": item.get("end_time", ""),
                        }
                    except json.JSONDecodeError:
                        continue
        
        annotations = load_annotations()
        task_status = task.get("status", "")
        task_terminated = task_status in ("cancelled", "failed")
        
        for case_data in completed.values():
            uuid = case_data.get("uuid", "")
            if uuid:
                ann = annotations.get(uuid)
                if ann:
                    case_data["annotation"] = ann
            if task_terminated and case_data.get("status") not in ("PASS", "FAIL"):
                case_data["status"] = "FAIL"
                case_data["reason"] = task.get("result", "任务已终止")
        
        if len(completed) == len(cases) and len(completed) > 0:
            return list(completed.values())
        
        # 如果 cases 为空但有已完成的用例（旧任务格式），直接返回已完成的用例
        if not cases and completed:
            return list(completed.values())
        
        result = []
        task_is_running = task_status in ("running", "pending")
        
        for idx, tc in enumerate(cases, 1):
            if idx in completed:
                result.append(completed[idx])
            else:
                if task_terminated:
                    status = "FAIL"
                    reason = task.get("result", "任务已终止")
                elif task_is_running and idx == task.get("current_exec_index"):
                    status = "running"
                    reason = ""
                else:
                    status = "pending"
                    reason = ""
                
                case_item = {
                    "exec_index": idx,
                    "uuid": tc.get("uuid", ""),
                    "case_name": tc.get("case_name", "") or tc.get("app_name", ""),
                    "test_steps": tc.get("test_steps", ""),
                    "status": status,
                    "duration_seconds": 0,
                    "reason": reason,
                    "report_dir": "",
                    "start_time": "",
                    "end_time": "",
                }
                uuid = tc.get("uuid", "")
                if uuid:
                    ann = annotations.get(uuid)
                    if ann:
                        case_item["annotation"] = ann
                result.append(case_item)
        
        return result
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/log")
    async def get_task_case_log(task_id: str, exec_index: int):
        """获取任务中某个用例的执行日志"""
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            return {"log": ""}
        
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            return {"log": ""}
        
        log_path = _find_agent_log(Path(case_dir))
        if not log_path:
            return {"log": ""}
        
        try:
            with open(log_path, "r", encoding="utf-8") as f:
                max_log_size = 10 * 1024 * 1024
                file_size = log_path.stat().st_size
                if file_size > max_log_size:
                    f.seek(file_size - max_log_size)
                    f.readline()
                    return {"log": "...(日志过大，仅显示最后10MB)\n" + f.read()}
                return {"log": f.read()}
        except Exception as e:
            logger.error(f"读取日志失败: {e}")
            return {"log": ""}
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/report-data")
    async def get_task_case_report_data(task_id: str, exec_index: int):
        """获取任务中某个用例的报告数据"""
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            return None
        
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            return None
        
        case_path = Path(case_dir)
        json_files = sorted(case_path.rglob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        report_json = [f for f in json_files if f.parent.name not in ("layout", "analysis")]
        
        if report_json:
            with open(report_json[0], "r", encoding="utf-8") as f:
                content = _strip_bom(f.read())
                data = json.loads(content)
            
            report_subdir = report_json[0].parent
            for event in data.get("events", []):
                if event.get("screenshot_path"):
                    sp = event["screenshot_path"]
                    sp_path = Path(sp)
                    if sp_path.exists() and sp_path.stat().st_size > 0:
                        filename = sp_path.name
                        event["screenshot_url"] = f"/api/tasks/{task_id}/cases/{exec_index}/report/screenPath/{filename}"
                    else:
                        rel_path = sp_path.relative_to(report_subdir) if sp_path.is_relative_to(report_subdir) else None
                        if rel_path:
                            candidate = report_subdir / rel_path
                            if candidate.exists() and candidate.stat().st_size > 0:
                                event["screenshot_url"] = f"/api/tasks/{task_id}/cases/{exec_index}/report/{rel_path.as_posix()}"
                    del event["screenshot_path"]
            
            return data
        
        log_path = _find_agent_log(case_path)
        if not log_path:
            return None
        
        prefix = f"/api/tasks/{task_id}/cases/{exec_index}/report/screenPath"
        return report_service.parse_agent_log(log_path, prefix)
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/report")
    async def get_task_case_report(task_id: str, exec_index: int):
        """获取用例HTML报告"""
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        html_files = sorted(Path(case_dir).rglob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not html_files:
            raise HTTPException(status_code=404, detail="No HTML report found")
        
        optimize_files = [f for f in html_files if "_optimize" in f.name]
        target = optimize_files[0] if optimize_files else html_files[0]
        
        return _serve_report_html(target, f"/api/tasks/{task_id}/cases/{exec_index}/report/")
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/report/{file_path:path}")
    async def get_task_case_report_file(task_id: str, exec_index: int, file_path: str):
        """获取用例报告文件"""
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        case_path = Path(case_dir)
        for report_subdir in _find_all_report_subdirs(case_path):
            requested_file = (report_subdir / file_path).resolve()
            if not str(requested_file).startswith(str(report_subdir.resolve())):
                continue
            if requested_file.exists() and requested_file.is_file() and requested_file.stat().st_size > 0:
                return FileResponse(str(requested_file))
        
        raise HTTPException(status_code=404, detail="File not found")
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/screenshot/{step_number}")
    async def get_step_screenshot(task_id: str, exec_index: int, step_number: int):
        """获取指定步骤的最新截图"""
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        case_path = Path(case_dir)
        screenshot_pattern = f"step_{step_number}_*.jpeg"
        screenshots = sorted(
            case_path.rglob(screenshot_pattern),
            key=lambda p: p.stat().st_mtime,
            reverse=True
        )
        
        if not screenshots:
            raise HTTPException(status_code=404, detail="Screenshot not found")
        
        return FileResponse(str(screenshots[0]))

    logger.info("批量计划路由已注册")


# TASK-2: 本地 _find_case_dir_by_index 已移除，统一使用 utils.path_cache.find_case_dir_by_index
# 消除 debug.py 和 batch.py 中的重复实现

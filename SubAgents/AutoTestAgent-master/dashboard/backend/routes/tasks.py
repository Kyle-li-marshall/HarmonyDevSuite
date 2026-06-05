"""
任务相关路由

提供任务管理相关的 API 接口。
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Union
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from logger import logger
from constants import TASKS_DIR
from models.task_models import TaskStatus, TaskRequest, BatchDeleteTasksRequest
from models.pagination import PaginatedResponse
from services.task_service import TaskService
from utils.report_utils import _serve_report_html, _find_agent_log, _find_all_report_subdirs, _strip_bom, load_annotations

# 版本格式校验：只允许 v 开头，后跟数字和点号（如 v1.0, v2.0, v3.1.2）
VERSION_PATTERN = re.compile(r"^v[\d]+(\.[\d]+)*$")


def _validate_version_format(version: str) -> None:
    """
    校验版本格式，防止路径穿越和恶意输入。

    Raises:
        HTTPException: 400 - 版本格式不合法
    """
    if not VERSION_PATTERN.match(version):
        raise HTTPException(
            status_code=400,
            detail=f"版本格式不合法: '{version}'。只允许 v 开头加数字和点号（如 v1.0, v2.0）"
        )


def _atomic_write_file(file_path: Path, content: str, encoding: str = "utf-8") -> None:
    """
    原子写入文件：先写入临时文件，再 rename 替换目标文件。

    在多请求并发写入同一文件时，避免内容损坏或部分写入。
    rename 在同一文件系统上是原子操作。

    Args:
        file_path: 目标文件路径
        content: 要写入的内容
        encoding: 文件编码

    Raises:
        HTTPException: 500 - 文件写入失败
    """
    try:
        dir_path = file_path.parent
        # 在同一目录下创建临时文件，确保 rename 在同一文件系统
        fd, tmp_path = tempfile.mkstemp(dir=str(dir_path), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding=encoding) as tmp_f:
                tmp_f.write(content)
            # 原子替换（Windows 上 os.replace 会覆盖已存在文件）
            os.replace(tmp_path, str(file_path))
        except Exception:
            # 写入失败时清理临时文件
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except HTTPException:
        raise
    except OSError as e:
        raise HTTPException(
            status_code=500,
            detail=f"文件写入失败: {file_path.name} - {e}"
        )


def _resolve_leaf_report_dir(report_dir: str) -> Path:
    """
    解析 report_dir 为实际的叶子报告目录。

    新格式：report_dir 是父目录（TASKS_DIR/task_id/），需找到第一个用例子目录。
    旧格式：report_dir 本身是叶子目录（含 agent.log），直接返回。
    """
    rd = Path(report_dir)
    if (rd / "agent.log").exists():
        return rd
    for sub in sorted(rd.iterdir()):
        if sub.is_dir() and not sub.name.startswith("."):
            for report_subdir in _find_all_report_subdirs(sub):
                return report_subdir
    return rd


def register_tasks_routes(app: FastAPI, task_service: TaskService, config_service=None):
    """
    注册任务相关路由
    
    Args:
        app: FastAPI 应用实例
        task_service: 任务服务实例
        config_service: 配置服务实例（可选，用于提示词版本管理）
    """
    
    @app.post("/api/tasks", response_model=TaskStatus)
    async def create_task(body: TaskRequest):
        """创建新任务"""
        logger.info(f"API: 创建任务 - {body.task}")
        return await task_service.create_task(body)
    
    @app.get("/api/tasks")
    async def list_tasks(
        page: Optional[int] = None,
        page_size: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        task_type: Optional[str] = None,
    ):
        """
        获取任务列表

        支持分页和服务端过滤。不传 page/page_size 时返回全量列表（向后兼容）。

        Args:
            page: 页码（从 1 开始）
            page_size: 每页大小
            status: 状态过滤（running/pending/completed/failed）
            search: 搜索关键词（匹配任务名称、ID、描述）
            task_type: 类型过滤（single-case/multi-case/single-plan/multi-plan/comparison）
        """
        logger.info("API: 获取任务列表")
        annotations = load_annotations()
        all_tasks = []
        for v in task_service.tasks_store.values():
            data = dict(v)
            task_dir = data.get("task_dir")
            if annotations and task_dir:
                jsonl = Path(task_dir) / "task_results.jsonl"
                if jsonl.exists():
                    correct = 0
                    total = 0
                    try:
                        with open(jsonl, "r", encoding="utf-8") as f:
                            for line in f:
                                line = line.strip()
                                if not line:
                                    continue
                                try:
                                    case = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                uuid = case.get("uuid", "")
                                auto_status = case.get("status", "")
                                ann = annotations.get(uuid)
                                if ann and auto_status in ("PASS", "FAIL"):
                                    total += 1
                                    if ann.get("human_result") == auto_status:
                                        correct += 1
                        if total > 0:
                            data["accuracy"] = round(correct / total * 100, 1)
                    except Exception:
                        pass
            all_tasks.append(TaskStatus(**data))

        # 按创建时间倒序排列
        all_tasks.sort(key=lambda t: t.created_at, reverse=True)

        # 服务端过滤
        if task_type:
            if task_type == "single-case":
                all_tasks = [t for t in all_tasks if len(t.cases or []) <= 1 and not t.source_plans]
            elif task_type == "multi-case":
                all_tasks = [t for t in all_tasks if len(t.cases or []) > 1 and not t.source_plans]
            elif task_type == "single-plan":
                all_tasks = [t for t in all_tasks if len(t.source_plans or []) == 1]
            elif task_type == "multi-plan":
                all_tasks = [t for t in all_tasks if len(t.source_plans or []) > 1]
            elif task_type == "comparison":
                all_tasks = [t for t in all_tasks if t.comparison_group_id]

        if status:
            if status == "failed":
                all_tasks = [t for t in all_tasks if t.status in ("cancelled", "failed", "interrupted")]
            else:
                all_tasks = [t for t in all_tasks if t.status == status]

        if search:
            q = search.lower()
            all_tasks = [t for t in all_tasks if
                         (t.task_name and q in t.task_name.lower()) or
                         q in t.task_id.lower() or
                         (t.task and q in t.task.lower())]

        # 无分页参数时返回全量列表（向后兼容）
        if page is None or page_size is None:
            return all_tasks

        # 分页切片
        total = len(all_tasks)
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        start = (page - 1) * page_size
        items = all_tasks[start:start + page_size]

        return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)
    
    @app.get("/api/tasks/{task_id}", response_model=TaskStatus)
    async def get_task(task_id: str):
        """获取单个任务"""
        logger.info(f"API: 获取任务 {task_id}")
        
        if task_id not in task_service.tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        return TaskStatus(**task_service.tasks_store[task_id])
    
    @app.post("/api/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str):
        """取消任务"""
        logger.info(f"API: 取消任务 {task_id}")
        
        try:
            return await task_service.cancel_task(task_id)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    
    @app.post("/api/tasks/{task_id}/resume")
    async def resume_task(task_id: str, start_index: Optional[int] = None):
        """恢复被中断的任务"""
        logger.info(f"API: 恢复任务 {task_id}, start_index={start_index}")
        
        try:
            return await task_service.resume_task(task_id, start_index)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    
    @app.delete("/api/tasks/batch")
    async def batch_delete_tasks(body: BatchDeleteTasksRequest):
        """批量删除任务"""
        logger.info(f"API: 批量删除任务 - {body.task_ids}")

        return await task_service.batch_delete_tasks(body.task_ids)
    
    @app.get("/api/plans/{plan_id}/execution-status")
    async def get_plan_execution_status(plan_id: str):
        """
        获取计划的执行情况
        
        查找所有引用该计划的任务，聚合执行结果。
        
        Returns:
            dict: 计划执行状态，包含 total_runs、pass_count、fail_count、pass_rate 等
        """
        logger.info(f"API: 获取计划执行状态 - {plan_id}")
        
        result = task_service.get_plan_execution_status(plan_id)
        if result is None:
            raise HTTPException(status_code=404, detail="No execution data found for this plan")
        
        return result
    
    @app.get("/api/cases/execution-status")
    async def get_cases_execution_status():
        """
        获取所有用例的执行情况
        
        遍历所有任务的执行结果，按 test_steps 聚合。
        
        Returns:
            dict: 以 test_steps 为 key 的执行状态字典
        """
        logger.info("API: 获取用例执行状态")
        
        return task_service.get_cases_execution_status()
    
    @app.delete("/api/tasks/{task_id}")
    async def delete_task(task_id: str):
        """删除任务"""
        logger.info(f"API: 删除任务 {task_id}")
        
        try:
            return await task_service.delete_task(task_id)
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
    
    @app.get("/api/tasks/{task_id}/log")
    async def get_task_log(task_id: str):
        """获取任务日志"""
        logger.info(f"API: 获取任务日志 {task_id}")
        
        if task_id not in task_service.tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        report_dir = task_service.tasks_store[task_id].get("report_dir")
        if not report_dir:
            return {"log": ""}
        
        log_files = sorted(Path(report_dir).rglob("agent.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not log_files:
            return {"log": ""}
        
        log_file = log_files[0]
        max_log_size = 10 * 1024 * 1024  # 10MB
        file_size = log_file.stat().st_size
        
        with open(log_file, "r", encoding="utf-8") as f:
            if file_size > max_log_size:
                f.seek(file_size - max_log_size)
                f.readline()
                return {"log": "...(日志过大，仅显示最后10MB)\n" + f.read()}
            return {"log": f.read()}
    
    @app.get("/api/tasks/{task_id}/report")
    async def get_task_report(task_id: str):
        """获取任务HTML报告"""
        logger.info(f"API: 获取任务报告 {task_id}")
        
        if task_id not in task_service.tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        report_dir = task_service.tasks_store[task_id].get("report_dir")
        if not report_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        html_files = sorted(Path(report_dir).rglob("*.html"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not html_files:
            raise HTTPException(status_code=404, detail="No HTML report found")
        
        optimize_files = [f for f in html_files if "_optimize" in f.name]
        target = optimize_files[0] if optimize_files else html_files[0]
        
        return _serve_report_html(target, f"/api/tasks/{task_id}/report/")
    
    @app.get("/api/tasks/{task_id}/report/{file_path:path}")
    async def get_task_report_file(task_id: str, file_path: str):
        """获取任务报告文件"""
        logger.info(f"API: 获取任务报告文件 {task_id}/{file_path}")
        
        if task_id not in task_service.tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        report_dir = task_service.tasks_store[task_id].get("report_dir")
        if not report_dir:
            raise HTTPException(status_code=404, detail="Report not yet available")
        
        report_dir_path = Path(report_dir)
        
        # 先在 report_dir 本身查找报告子目录（新结构：report_dir 已是 case_name 目录）
        for report_subdir in _find_all_report_subdirs(report_dir_path):
            requested_file = (report_subdir / file_path).resolve()
            if not str(requested_file).startswith(str(report_subdir.resolve())):
                continue
            if requested_file.exists() and requested_file.is_file() and requested_file.stat().st_size > 0:
                return FileResponse(str(requested_file))
        
        # 如果没找到，在子目录中查找（旧结构：report_dir 是 task_id 目录，包含 case_name 子目录）
        for case_dir in report_dir_path.iterdir():
            if not case_dir.is_dir():
                continue
            
            for report_subdir in _find_all_report_subdirs(case_dir):
                requested_file = (report_subdir / file_path).resolve()
                if not str(requested_file).startswith(str(report_subdir.resolve())):
                    continue
                if requested_file.exists() and requested_file.is_file() and requested_file.stat().st_size > 0:
                    return FileResponse(str(requested_file))
        
        raise HTTPException(status_code=404, detail="File not found")
    
    @app.get("/api/tasks/{task_id}/report-data")
    async def get_task_report_data(task_id: str):
        """
        获取任务报告数据
        
        返回任务的结构化报告数据，用于前端渲染详细报告。
        包括事件列表、截图、token统计等信息。
        
        Args:
            task_id: str - 任务唯一标识符
        
        Returns:
            dict: 包含事件列表、任务信息、token统计等，或 None（无报告）
        
        Raises:
            HTTPException: 404 - 任务不存在
        
        Example:
            GET /api/tasks/abc123/report-data
        """
        logger.info(f"API: 获取任务报告数据 - 任务：{task_id}")
        
        if task_id not in task_service.tasks_store:
            logger.warning(f"API: 任务不存在 - {task_id}")
            raise HTTPException(status_code=404, detail="Task not found")
        
        report_dir = task_service.tasks_store[task_id].get("report_dir")
        if not report_dir:
            logger.info(f"API: 任务无报告目录 - {task_id}")
            return None
        
        leaf_dir = _resolve_leaf_report_dir(report_dir)
        
        json_files = sorted(leaf_dir.rglob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        report_json = [f for f in json_files if f.parent.name not in ("layout", "analysis")]
        
        if report_json:
            logger.info(f"API: 加载 report.json - {report_json[0]}")
            
            with open(report_json[0], "r", encoding="utf-8") as f:
                content = f.read()
                content = _strip_bom(content)
                data = json.loads(content)
            
            report_subdir = report_json[0].parent
            for event in data.get("events", []):
                if event.get("screenshot_path"):
                    sp = event["screenshot_path"]
                    sp_path = Path(sp)
                    
                    if sp_path.exists() and sp_path.stat().st_size > 0:
                        filename = sp_path.name
                        event["screenshot_url"] = f"/api/tasks/{task_id}/report/screenPath/{filename}"
                    else:
                        rel_path = sp_path.relative_to(report_subdir) if sp_path.is_relative_to(report_subdir) else None
                        if rel_path:
                            candidate = report_subdir / rel_path
                            if candidate.exists() and candidate.stat().st_size > 0:
                                event["screenshot_url"] = f"/api/tasks/{task_id}/report/{rel_path.as_posix()}"
                    
                    del event["screenshot_path"]
            
            logger.info(f"API: 返回报告数据，事件数：{len(data.get('events', []))}")
            return data
        
        log_files = list(leaf_dir.rglob("agent.log"))
        
        if not log_files:
            logger.info(f"API: 无日志文件，返回 None")
            return None
        
        best_log = max(log_files, key=lambda f: f.stat().st_size)
        
        if best_log.stat().st_size == 0:
            others = [f for f in log_files if f != best_log and f.stat().st_size > 0]
            best_log = others[0] if others else None
        
        if not best_log:
            logger.info(f"API: 无有效日志文件，返回 None")
            return None
        
        logger.info(f"API: 解析 agent.log 生成报告数据 - {best_log}")
        
        from services.report_service import ReportService
        report_service = ReportService()
        
        prefix = f"/api/tasks/{task_id}/report/screenPath"
        return report_service.parse_agent_log(best_log, prefix)
    
    @app.post("/api/tasks/{task_id}/open-dir")
    async def open_task_dir(task_id: str):
        """打开任务报告目录"""
        if task_id not in task_service.tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        report_dir = task_service.tasks_store[task_id].get("report_dir")
        if not report_dir or not Path(report_dir).exists():
            raise HTTPException(status_code=404, detail="Report directory not found")
        
        report_path = Path(report_dir)
        # 查找最新的报告子目录
        for report_subdir in _find_all_report_subdirs(report_path):
            report_path = report_subdir
            break
        else:
            for case_dir in report_path.iterdir():
                if case_dir.is_dir():
                    for report_subdir in _find_all_report_subdirs(case_dir):
                        report_path = report_subdir
                        break
        
        dir_path = str(report_path)
        logger.info(f"打开目录: {dir_path}")
        
        if sys.platform == "win32":
            subprocess.Popen(["explorer", dir_path])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", dir_path])
        else:
            subprocess.Popen(["xdg-open", dir_path])
        
        return {"message": "Directory opened", "path": dir_path}
    
    @app.post("/api/tasks/{task_id}/cases/{exec_index}/open-dir")
    async def open_case_dir(task_id: str, exec_index: int):
        """打开批量用例的报告目录"""
        if task_id not in task_service.tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        report_dir = task_service.tasks_store[task_id].get("report_dir")
        if not report_dir or not Path(report_dir).exists():
            raise HTTPException(status_code=404, detail="Report directory not found")
        
        task_dir = Path(report_dir)
        target = task_dir
        
        jsonl_file = task_dir / "task_results.jsonl"
        if jsonl_file.exists():
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        if item.get("exec_index") == exec_index:
                            case_dir = item.get("report_dir", "")
                            if case_dir and Path(case_dir).exists():
                                target = Path(case_dir)
                                break
                    except json.JSONDecodeError:
                        continue
        
        for report_subdir in _find_all_report_subdirs(target):
            target = report_subdir
            break
        
        dir_path = str(target)
        logger.info(f"打开目录: {dir_path}")
        
        if sys.platform == "win32":
            subprocess.Popen(["explorer", dir_path])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", dir_path])
        else:
            subprocess.Popen(["xdg-open", dir_path])
        
        return {"message": "Directory opened", "path": dir_path}
    
    @app.get("/api/prompts/versions")
    async def get_prompt_versions():
        """获取可用的提示词版本列表"""
        logger.info("API: 获取提示词版本列表")
        from AutoTest.single_agent.prompt_loader import get_available_versions
        versions = get_available_versions()
        return {"versions": versions}

    # 注意：/active 路由必须在 /{version} 之前注册，否则 "active" 会被当作 version 参数捕获
    @app.get("/api/exec-prompts/active")
    async def get_active_exec_prompt_version():
        """获取当前活跃的提示词版本"""
        logger.info("API: 获取活跃提示词版本")
        from AutoTest.single_agent.prompt_loader import DEFAULT_VERSION, get_available_versions
        local_config = {}
        if config_service:
            try:
                local_config = config_service.get_local_config()
            except Exception as e:
                logger.warning(f"API: 获取本地配置失败: {e}")
        active_version = None
        if isinstance(local_config, dict):
            agent_cfg = local_config.get("agent", {})
            if isinstance(agent_cfg, dict):
                active_version = agent_cfg.get("prompt_version")
        if not active_version:
            active_version = DEFAULT_VERSION
        available = get_available_versions()
        if active_version not in available:
            active_version = available[0] if available else DEFAULT_VERSION
        return {"active_version": active_version, "available_versions": available}

    @app.put("/api/exec-prompts/active")
    async def set_active_exec_prompt_version(body: dict):
        """设置活跃的提示词版本"""
        version = body.get("version", "")
        if not version:
            raise HTTPException(status_code=400, detail="版本号不能为空")
        _validate_version_format(version)
        logger.info(f"API: 设置活跃提示词版本 - {version}")
        from AutoTest.single_agent.prompt_loader import get_prompt_path, clear_cache
        try:
            prompt_path = get_prompt_path(version)
        except Exception as e:
            logger.error(f"API: 获取提示词路径失败 - {version}: {e}")
            raise HTTPException(status_code=500, detail=f"获取提示词路径失败: {e}")
        if not prompt_path:
            from AutoTest.single_agent.prompt_loader import get_available_versions
            available = get_available_versions()
            raise HTTPException(status_code=404, detail=f"版本 '{version}' 不存在。可用: {available}")
        if not config_service:
            raise HTTPException(status_code=500, detail="配置服务不可用")
        try:
            local_config = config_service.get_local_config()
            agent_cfg = local_config.get("agent", {})
            if not isinstance(agent_cfg, dict):
                agent_cfg = {}
            agent_cfg["prompt_version"] = version
            local_config["agent"] = agent_cfg
            config_service.update_local_config(local_config)
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"API: 更新活跃版本配置失败: {e}")
            raise HTTPException(status_code=500, detail=f"更新配置失败: {e}")
        try:
            clear_cache()
        except Exception as e:
            logger.warning(f"API: 清除提示词缓存失败: {e}")
        return {"active_version": version, "message": "活跃版本已更新，缓存已清除"}

    @app.get("/api/exec-prompts/{version}")
    async def get_exec_prompt_content(version: str):
        """获取指定版本的提示词原始内容"""
        _validate_version_format(version)
        logger.info(f"API: 获取提示词内容 - 版本: {version}")
        from AutoTest.single_agent.prompt_loader import get_prompt_path
        try:
            prompt_path = get_prompt_path(version)
        except Exception as e:
            logger.error(f"API: 获取提示词路径失败 - {version}: {e}")
            raise HTTPException(status_code=500, detail=f"获取提示词路径失败: {e}")
        if not prompt_path:
            from AutoTest.single_agent.prompt_loader import get_available_versions
            available = get_available_versions()
            raise HTTPException(status_code=404, detail=f"版本 '{version}' 不存在。可用: {available}")
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                content = f.read()
            stat = prompt_path.stat()
            return {"version": version, "content": content, "file_size": stat.st_size, "modified_at": stat.st_mtime}
        except OSError as e:
            logger.error(f"API: 读取提示词文件失败 - {prompt_path}: {e}")
            raise HTTPException(status_code=500, detail=f"读取提示词文件失败: {e}")

    @app.put("/api/exec-prompts/{version}")
    async def update_exec_prompt_content(version: str, body: dict):
        """更新指定版本的提示词内容"""
        _validate_version_format(version)
        content = body.get("content", "")
        if not content.strip():
            raise HTTPException(status_code=400, detail="提示词内容不能为空")
        logger.info(f"API: 更新提示词内容 - 版本: {version}")
        from AutoTest.single_agent.prompt_loader import get_prompt_path, clear_cache
        try:
            prompt_path = get_prompt_path(version)
        except Exception as e:
            logger.error(f"API: 获取提示词路径失败 - {version}: {e}")
            raise HTTPException(status_code=500, detail=f"获取提示词路径失败: {e}")
        if not prompt_path:
            from AutoTest.single_agent.prompt_loader import get_available_versions
            available = get_available_versions()
            raise HTTPException(status_code=404, detail=f"版本 '{version}' 不存在。可用: {available}")
        # 使用原子写入，避免并发请求导致文件内容损坏
        _atomic_write_file(prompt_path, content)
        # 清除缓存，确保下次加载时使用新内容
        try:
            clear_cache()
        except Exception as e:
            logger.warning(f"API: 清除提示词缓存失败: {e}")
        return {"version": version, "message": "提示词已更新，缓存已清除"}

    # ===== API 录制记录端点 =====
    from services.api_record_service import ApiRecordService
    api_record_service = ApiRecordService()

    @app.get("/api/tasks/{task_id}/cases/{exec_index}/api-records")
    async def list_api_records(
        task_id: str,
        exec_index: int,
        page: int = 1,
        page_size: int = 20,
        step_number: Optional[int] = None,
    ):
        """查询 API 录制记录列表"""
        logger.info(f"API: 查询 API 录制记录 - task_id={task_id}, exec_index={exec_index}")
        result = api_record_service.list_records(
            task_id=task_id,
            exec_index=exec_index,
            page=page,
            page_size=page_size,
            step_number=step_number,
        )
        return result

    @app.get("/api/tasks/{task_id}/cases/{exec_index}/api-records/{record_id}")
    async def get_api_record_detail(
        task_id: str,
        exec_index: int,
        record_id: int,
    ):
        """获取单条 API 录制记录的完整详情"""
        logger.info(f"API: 获取 API 录制详情 - task_id={task_id}, exec_index={exec_index}, record_id={record_id}")
        detail = api_record_service.get_record_detail(
            task_id=task_id,
            exec_index=exec_index,
            record_id=record_id,
        )
        if not detail:
            raise HTTPException(status_code=404, detail="API record not found")
        return detail.model_dump()

    logger.info("任务路由已注册（19个端点 + 4个提示词管理端点）")
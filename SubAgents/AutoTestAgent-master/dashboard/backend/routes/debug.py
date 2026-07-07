"""
调试路由

提供测试任务调试相关的 API 接口，包括：
- 检查、启动、停止调试会话
- 获取调试历史记录
- 调试聊天交互
"""

import asyncio
import json
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse

from logger import logger
from services.debug_service import DebugService
# TASK-2 (RC-3 修复): 使用带缓存的路径查找函数，避免重复文件操作
from utils.path_cache import find_case_dir_by_index, find_session_db, find_case_bundle_name_by_index
from constants import DASHBOARD_DIR, PROJECT_DIR


def _read_jsonl_items(jsonl_path: Path) -> list[dict]:
    items = []
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return items


def register_debug_routes(app: FastAPI, debug_service: DebugService, plans_store: dict, tasks_store: dict):
    """
    注册调试相关路由
    
    Args:
        app: FastAPI 应用实例
        debug_service: 调试服务实例
        plans_store: 计划数据存储字典
        tasks_store: 任务数据存储字典
    """
    
    # ============================================================================
    # 批量用例调试路由
    # ============================================================================
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/debug/session")
    async def check_task_case_debug_session(task_id: str, exec_index: int):
        """检查任务用例调试会话"""
        logger.info(f"API: 检查任务用例调试会话 - 任务：{task_id}，索引：{exec_index}")
        
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            return {"has_session": False, "active": False}
        
        # TASK-2: 使用缓存版本，避免重复文件操作
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            return {"has_session": False, "active": False}
        
        import debug_session
        
        session_key = f"{task_id}_{exec_index}"
        return {
            "has_session": debug_session.has_session_file(case_dir),
            "active": debug_session.get_debug_session(session_key) is not None,
        }
    
    @app.post("/api/tasks/{task_id}/cases/{exec_index}/debug/start")
    async def start_task_case_debug(task_id: str, exec_index: int):
        """启动任务用例调试"""
        logger.info(f"API: 启动任务用例调试 - 任务：{task_id}，索引：{exec_index}")
        
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        task_dir = tasks_store[task_id].get("task_dir")
        if not task_dir:
            raise HTTPException(status_code=400, detail="No task directory")
        
        # TASK-2: 使用缓存版本
        case_dir = find_case_dir_by_index(task_dir, exec_index)
        if not case_dir:
            raise HTTPException(status_code=400, detail="No case directory")
        
        import debug_session
        
        session_key = f"{task_id}_{exec_index}"
        
        if debug_session.get_debug_session(session_key):
            return {"status": "already_active"}
        
        # 查询被测应用包名：reset() 时仅终止该应用，避免清理所有后台应用
        app_package = find_case_bundle_name_by_index(task_dir, exec_index)
        
        try:
            await debug_session.start_debug_session(session_key, case_dir, app_package=app_package)
            return {"status": "started"}
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except Exception as e:
            logger.exception(f"API: 调试启动失败 - {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @app.get("/api/tasks/{task_id}/cases/{exec_index}/debug/history")
    async def get_task_case_debug_history(task_id: str, exec_index: int):
        """获取任务用例调试历史"""
        logger.info(f"API: 获取任务用例调试历史 - 任务：{task_id}，索引：{exec_index}")
        
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        import debug_session
        
        session_key = f"{task_id}_{exec_index}"
        history = await debug_session.get_history(session_key)
        return {"history": history}
    
    @app.post("/api/tasks/{task_id}/cases/{exec_index}/debug/chat")
    async def task_case_debug_chat(task_id: str, exec_index: int, body: dict):
        """任务用例调试聊天"""
        logger.info(f"API: 任务用例调试聊天 - 任务：{task_id}，索引：{exec_index}")
        
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        message = body.get("message", "")
        if not message:
            raise HTTPException(status_code=400, detail="Missing message")
        
        import debug_session
        
        session_key = f"{task_id}_{exec_index}"
        
        return StreamingResponse(
            debug_session.chat_stream(session_key, message),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    
    @app.post("/api/tasks/{task_id}/cases/{exec_index}/debug/stop")
    async def stop_task_case_debug(task_id: str, exec_index: int):
        """停止任务用例调试"""
        logger.info(f"API: 停止任务用例调试 - 任务：{task_id}，索引：{exec_index}")
        
        if task_id not in tasks_store:
            raise HTTPException(status_code=404, detail="Task not found")
        
        import debug_session
        
        session_key = f"{task_id}_{exec_index}"
        await debug_session.stop_debug_session(session_key)
        return {"status": "stopped"}

    # TASK-3: 添加分页参数 limit/offset
    @app.get("/api/debug/session/task/{task_id}/history")
    async def read_task_session_history(
        task_id: str,
        exec_index: int | None = None,
        limit: int = Query(default=50, ge=1, le=500, description="返回消息数量上限"),
        offset: int = Query(default=0, ge=0, description="跳过的消息数量"),
    ):
        import debug_session

        task_data = tasks_store.get(task_id)
        if not task_data:
            raise HTTPException(status_code=404, detail="Task not found")

        if exec_index is not None:
            task_dir = task_data.get("task_dir")
            if not task_dir:
                raise HTTPException(status_code=404, detail="Task directory not found")
            # TASK-2: 使用缓存版本
            case_dir = find_case_dir_by_index(task_dir, exec_index)
            if not case_dir:
                raise HTTPException(status_code=404, detail="Case directory not found")
            # TASK-2 (Blocker #2): _find_session_db 也使用缓存
            db_path = find_session_db(case_dir)
        else:
            report_dir = task_data.get("report_dir")
            if not report_dir:
                raise HTTPException(status_code=404, detail="Report directory not found")
            # TASK-2 (Blocker #2): _find_session_db 也使用缓存
            db_path = find_session_db(report_dir)

        if not db_path or not db_path.exists():
            raise HTTPException(status_code=404, detail="Session file not found")

        # TASK-3: 传递分页参数
        history = await debug_session.read_history_from_file(str(db_path), limit=limit, offset=offset)
        return {"history": history}

    # TASK-3: 添加分页参数
    @app.post("/api/debug/session/read-history")
    async def read_session_from_file(request: dict):
        db_path = request.get("db_path", "")
        if not db_path:
            raise HTTPException(status_code=400, detail="db_path is required")

        # 路径遍历安全校验：确保 db_path 在项目允许的目录范围内
        # 与 batch.py execute_batch_plan 中的安全模式保持一致
        resolved_path = Path(db_path).resolve()
        if not str(resolved_path).startswith(str(DASHBOARD_DIR.resolve())) and \
           not str(resolved_path).startswith(str(PROJECT_DIR.resolve())):
            raise HTTPException(status_code=400, detail=f"Invalid db_path: path outside allowed directories")

        if not resolved_path.exists():
            raise HTTPException(status_code=404, detail="File not found")

        # TASK-3: 支持分页参数
        limit = request.get("limit", 50)
        offset = request.get("offset", 0)

        import debug_session
        history = await debug_session.read_history_from_file(str(resolved_path), limit=limit, offset=offset)
        return {"history": history}

    logger.info("调试路由已注册（8个端点）")
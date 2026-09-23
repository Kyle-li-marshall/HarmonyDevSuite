"""
其他路由模块

包含配置、设备、分析、WebSocket、SPA等路由的实现。
"""

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.responses import FileResponse, StreamingResponse
from logger import logger
from constants import FRONTEND_DIST_DIR, VALID_DOMAINS
from models.analyze_models import AnalyzeRequest, AnalyzeTaskRequest
from models.resource_models import LocalConfigUpdateRequest


def register_config_routes(app, config_service):
    """注册配置路由"""

    @app.get("/api/config")
    async def get_config():
        """获取当前配置"""
        logger.info("API: 获取配置")
        return config_service.get_config()

    @app.get("/api/config/local")
    async def get_local_config():
        """获取本地配置"""
        logger.info("API: 获取本地配置")
        return config_service.get_local_config()

    @app.put("/api/config/local")
    async def update_local_config(body: LocalConfigUpdateRequest):
        """更新本地配置（仅允许白名单键，通过 Pydantic 验证）"""
        logger.info("API: 更新本地配置")
        return config_service.update_local_config(body.model_dump(exclude_none=True))
    
    logger.info("配置路由已注册（3个端点）")


def register_devices_routes(app, device_service):
    """注册设备路由"""
    
    @app.get("/api/devices")
    async def list_devices():
        """获取设备列表"""
        logger.info("API: 获取设备列表")
        return await device_service.list_devices()
    
    @app.post("/api/devices/{device_sn}/select")
    async def select_device(device_sn: str):
        """选择设备"""
        logger.info(f"API: 选择设备 {device_sn}")
        return device_service.select_device(device_sn)
    
    logger.info("设备路由已注册（2个端点）")


def register_analyze_routes(app, analyze_service):
    """注册AI分析路由"""

    @app.post("/api/analyze")
    async def analyze_case(body: AnalyzeRequest):
        """用例分析"""
        logger.info("API: 用例分析")
        
        return StreamingResponse(
            analyze_service.analyze_case_stream(
                body.report_data, body.report_dir
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    
    @app.post("/api/analyze-task")
    async def analyze_task(body: AnalyzeTaskRequest):
        """分析整个任务"""
        logger.info(f"API: 分析任务 - {body.task_id}")
        
        return StreamingResponse(
            analyze_service.analyze_task_stream(body.task_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    
    logger.info("AI分析路由已注册（2个端点）")


_ws_manager_ref = None


async def _websocket_endpoint(ws: WebSocket):
    """WebSocket连接端点（模块级别，避免闭包兼容性问题）"""
    logger.info("WebSocket: 新连接")
    await _ws_manager_ref.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except Exception:
        _ws_manager_ref.disconnect(ws)


def register_websocket_routes(app, ws_manager):
    """注册WebSocket路由"""
    global _ws_manager_ref
    _ws_manager_ref = ws_manager
    app.add_api_websocket_route("/ws", _websocket_endpoint)
    logger.info("WebSocket路由已注册（1个端点）")


def register_spa_routes(app):
    """注册SPA静态文件路由"""

    @app.get("/{path:path}")
    async def serve_spa(path: str):
        """服务SPA静态文件"""
        logger.info(f"SPA: 服务静态文件 {path}")
        
        file_path = (FRONTEND_DIST_DIR / path).resolve()
        if not str(file_path).startswith(str(FRONTEND_DIST_DIR.resolve())):
            raise HTTPException(status_code=404)
        
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        
        index_file = FRONTEND_DIST_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        
        raise HTTPException(status_code=404)
    
    logger.info("SPA路由已注册（1个端点）")

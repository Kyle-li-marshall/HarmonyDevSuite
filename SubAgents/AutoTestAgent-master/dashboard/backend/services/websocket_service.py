"""
WebSocket 管理服务

负责管理 WebSocket 连接，实现实时通知功能。
"""

import json
from fastapi import WebSocket, WebSocketDisconnect
from logger import logger


class WebSocketManager:
    """
    WebSocket 连接管理器
    
    管理所有活跃的 WebSocket 连接，提供连接、断开、广播功能。
    用于向前端推送任务执行进度、用例完成等实时通知。
    
    Attributes:
        _connections: 活跃的 WebSocket 连接列表
    
    Example:
        >>> manager = WebSocketManager()
        >>> await manager.connect(websocket)
        >>> await manager.broadcast("task_completed", {"task_id": "123"})
    """
    
    def __init__(self):
        """初始化 WebSocket 管理器"""
        self._connections: list[WebSocket] = []
        logger.info("WebSocket 管理器初始化完成")
    
    async def connect(self, ws: WebSocket):
        """
        接受并添加新的 WebSocket 连接
        
        Args:
            ws: WebSocket 连接对象
        """
        await ws.accept()
        self._connections.append(ws)
        logger.info(f"WebSocket 连接已建立，当前连接数：{len(self._connections)}")
    
    def disconnect(self, ws: WebSocket):
        """
        断开并移除 WebSocket 连接
        
        Args:
            ws: WebSocket 连接对象
        """
        if ws in self._connections:
            self._connections.remove(ws)
            logger.info(f"WebSocket 连接已断开，当前连接数：{len(self._connections)}")
    
    async def broadcast(self, event: str, data: dict):
        """
        向所有连接广播消息
        
        将事件和数据封装为 JSON 格式，向所有活跃连接发送消息。
        发送失败的连接会被自动移除。
        
        Args:
            event: 事件名称，如 "task_completed"、"case_completed" 等
            data: 事件数据，包含具体的通知内容
        
        Example:
            >>> await manager.broadcast("task_completed", {
            ...     "task_id": "abc123",
            ...     "result": "success"
            ... })
        """
        msg = json.dumps({"event": event, "data": data}, ensure_ascii=False)
        logger.info(f"广播事件：{event}，数据：{data}")
        
        dead = []
        for ws in self._connections:
            try:
                await ws.send_text(msg)
            except Exception as e:
                logger.warning(f"WebSocket 发送失败，连接将被移除：{e}")
                dead.append(ws)
        
        # 移除失效的连接
        for ws in dead:
            self.disconnect(ws)


# 全局 WebSocket 管理器实例
_ws_manager = WebSocketManager()


async def notify_clients(event: str, data: dict):
    """
    向客户端发送通知
    
    全局通知函数，通过 WebSocket 管理器向所有连接的客户端广播消息。
    
    Args:
        event: 事件名称
        data: 事件数据
    """
    await _ws_manager.broadcast(event, data)


def get_ws_manager() -> WebSocketManager:
    """
    获取全局 WebSocket 管理器实例
    
    Returns:
        WebSocketManager 实例
    """
    return _ws_manager
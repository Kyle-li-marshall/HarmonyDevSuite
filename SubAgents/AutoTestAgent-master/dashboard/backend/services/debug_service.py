"""
Debug 服务

负责测试任务的调试功能，包括会话管理、历史查询等。
"""

from logger import logger
import debug_session


class DebugService:
    """调试服务"""
    
    def check_session(self, task_id: str, report_dir: str) -> dict:
        """检查调试会话"""
        logger.info(f"检查调试会话：{task_id}")
        
        return {
            "has_session": debug_session.has_session_file(report_dir),
            "active": debug_session.get_debug_session(task_id) is not None,
        }
    
    async def start_debug(self, task_id: str, report_dir: str, app_package: str | None = None) -> dict:
        """启动调试会话

        Args:
            task_id: 任务ID
            report_dir: 报告目录
            app_package: 被测应用包名，传入时 reset() 仅终止该应用（不清理其他后台应用）
        """
        logger.info(f"启动调试会话：{task_id}")
        
        if debug_session.get_debug_session(task_id):
            return {"status": "already_active"}
        
        try:
            await debug_session.start_debug_session(task_id, report_dir, app_package=app_package)
            logger.info(f"调试会话启动成功：{task_id}")
            return {"status": "started"}
        except FileNotFoundError as e:
            logger.error(f"调试会话启动失败：{e}")
            raise FileNotFoundError(str(e))
        except Exception as e:
            logger.exception(f"调试会话启动失败：{e}")
            raise Exception(str(e))
    
    async def get_history(self, task_id: str) -> dict:
        """获取调试历史"""
        logger.info(f"获取调试历史：{task_id}")
        
        history = await debug_session.get_history(task_id)
        return {"history": history}
    
    async def stop_debug(self, task_id: str) -> dict:
        """停止调试会话"""
        logger.info(f"停止调试会话：{task_id}")
        
        await debug_session.stop_debug_session(task_id)
        logger.info(f"调试会话已停止：{task_id}")
        return {"status": "stopped"}
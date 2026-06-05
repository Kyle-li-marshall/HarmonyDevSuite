"""
FastAPI 主入口

创建 FastAPI 应用实例，注册所有路由，启动服务器。
"""

import asyncio
import os
import sys
import yaml
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from constants import PROJECT_DIR
sys.path.insert(0, str(PROJECT_DIR))

from logger import logger
from middleware import RequestLoggingMiddleware
from constants import TASKS_DIR, PLANS_DIR, FRONTEND_DIST_DIR, PORTS_CONFIG_PATH
from models.task_models import TaskRequest, TaskStatus
from models.batch_models import BatchPlanRequest, BatchPlan, BatchDeleteRequest
from models.case_models import CaseRequest, UpdateCaseRequest, BatchDeleteCasesRequest, AIParseCasesRequest
from models.resource_models import PlanResourceUpdateRequest, LocalConfigUpdateRequest
from models.analyze_models import AnalyzeRequest, AnalyzeTaskRequest

from services.task_service import TaskService
from services.plan_service import PlanService
from services.case_service import CaseService
from services.config_service import ConfigService
from services.device_service import DeviceService
from services.analytics_service import AnalyticsService
from services.debug_service import DebugService
from services.analyze_service import AnalyzeService
from services.websocket_service import WebSocketManager, get_ws_manager
from services.report_service import ReportService
from services.comparison_service import ComparisonService
from services.prompt_service import PromptService

from routes.tasks import register_tasks_routes
from routes.batch import register_batch_routes
from routes.resources import register_resources_routes
from routes.cases import register_cases_routes
from routes.debug import register_debug_routes
from routes.analytics import register_analytics_routes
from routes.comparison import register_comparison_routes
from routes.prompts import register_prompts_routes
from routes.other_routes import (
    register_config_routes,
    register_devices_routes,
    register_analyze_routes,
    register_websocket_routes,
    register_debug_log_routes,
    register_spa_routes,
)


# ============================================================================
# 全局数据存储
# ============================================================================

_tasks_store: dict = {}
_plans_store: dict = {}
_groups_store: dict = {}
_running_tasks: dict[str, asyncio.Task] = {}


# ============================================================================
# 应用生命周期管理
# ============================================================================

@asynccontextmanager
async def _lifespan(app_instance):
    """应用生命周期：启动时加载数据并恢复孤儿任务，关闭时清理资源"""
    logger.info("应用启动，开始加载数据")
    
    task_service.load_all_tasks()
    plan_service.load_all_plans()
    comparison_service.load_all_groups()
    logger.info(f"已加载 {len(_tasks_store)} 个任务，{len(_plans_store)} 个计划，{len(_groups_store)} 个对比组")
    
    # 恢复被中断的孤儿任务（后端重启场景）
    try:
        await task_service.resume_orphan_tasks()
    except Exception as e:
        logger.exception(f"恢复孤儿任务失败: {e}")
    
    yield
    logger.info("应用关闭，开始清理资源...")
    from debug_session import cleanup_all_sessions
    await cleanup_all_sessions()
    for task_id, task in list(_running_tasks.items()):
        task.cancel()
        logger.info(f"取消运行中任务: {task_id}")
    logger.info("资源清理完成")


# ============================================================================
# 应用初始化
# ============================================================================

logger.info("开始初始化 FastAPI 应用")

app = FastAPI(title="AutoTest Web UI", version="1.0.0", lifespan=_lifespan)

# CORS 配置：从环境变量读取允许的来源，默认为所有来源（开发模式）
# 生产环境应设置 CORS_ALLOWED_ORIGINS 环境变量，如 "http://localhost:5173,http://localhost:20001"
_cors_origins_str = os.environ.get("CORS_ALLOWED_ORIGINS", "*")
_cors_origins = [o.strip() for o in _cors_origins_str.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 添加请求日志中间件（纯 ASGI 中间件，不影响 SSE 流）
app.add_middleware(RequestLoggingMiddleware)

# 速率限制中间件（自定义实现，基于 IP 滑动窗口）
from middleware_rate_limit import RateLimitMiddleware
app.add_middleware(RateLimitMiddleware)

logger.info("中间件配置完成")


# ============================================================================
# 初始化服务实例
# ============================================================================

logger.info("初始化服务实例")

task_service = TaskService(_tasks_store, _running_tasks, _plans_store)
plan_service = PlanService(_plans_store)
case_service = CaseService()
config_service = ConfigService()
device_service = DeviceService()
analytics_service = AnalyticsService()
debug_service = DebugService()
prompt_service = PromptService()
analyze_service = AnalyzeService(_tasks_store, prompt_service)
report_service = ReportService()
comparison_service = ComparisonService(task_service, _groups_store)
ws_manager = get_ws_manager()

logger.info("服务实例初始化完成")


# ============================================================================
# 注册路由
# ============================================================================

logger.info("开始注册路由")

register_tasks_routes(app, task_service, config_service=config_service)
register_batch_routes(app, plan_service, _plans_store, _tasks_store, task_service=task_service)
register_resources_routes(app, _plans_store, task_service=task_service)
register_cases_routes(app, case_service, _plans_store, task_service=task_service)
register_debug_routes(app, debug_service, _plans_store, _tasks_store)
register_analytics_routes(app, analytics_service, _plans_store, _tasks_store)
register_config_routes(app, config_service)
register_devices_routes(app, device_service)
register_analyze_routes(app, analyze_service)
register_debug_log_routes(app)
register_comparison_routes(app, comparison_service)
register_prompts_routes(app, prompt_service)
register_websocket_routes(app, ws_manager)
register_spa_routes(app)

logger.info("所有路由已注册完成")


# ============================================================================
# 健康检查端点
# ============================================================================

# 健康检查和静态资源端点不受速率限制（已在 RateLimitMiddleware 中配置豁免）
@app.get("/api/health")
async def health_check():
    """健康检查端点，返回服务运行状态"""
    return {"status": "ok", "tasks": len(_tasks_store), "plans": len(_plans_store)}


# ============================================================================
# 端口配置
# ============================================================================

def _load_ports_config():
    """加载端口配置"""
    defaults = {
        "backend": {"port": 8000, "host": "0.0.0.0"},
        "frontend": {"port": 5173, "proxy_target": "http://127.0.0.1:8000"}
    }
    
    if PORTS_CONFIG_PATH.exists():
        try:
            with open(PORTS_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if data:
                for key in ("backend", "frontend"):
                    if key in data:
                        defaults[key].update(data[key])
        except Exception as e:
            logger.warning(f"加载端口配置失败: {e}")
    
    return defaults


PORTS_CONFIG = _load_ports_config()
logger.info(f"端口配置加载完成：backend={PORTS_CONFIG['backend']['port']}")


# ============================================================================
# 启动服务器
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    logger.info("启动 FastAPI 服务器")
    
    bc = PORTS_CONFIG["backend"]
    logger.info(f"服务器已启动 - {bc.get('host', '0.0.0.0')}:{bc.get('port', 8000)}")
    uvicorn.run(
        app,
        host=bc.get("host", "0.0.0.0"),
        port=bc.get("port", 8000),
        log_config=None,
    )
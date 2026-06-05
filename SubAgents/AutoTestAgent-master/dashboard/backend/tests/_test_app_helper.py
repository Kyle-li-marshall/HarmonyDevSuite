"""
测试应用工厂

为路由集成测试创建独立的 FastAPI 应用实例，避免依赖 main.py 的全局状态。
每个测试可获取隔离的 app + 内存 store，保证测试间互不影响。
"""

import asyncio
import os
import sys

# 添加 dashboard/backend 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 添加项目根目录到路径（用于导入 AutoTest）
from pathlib import Path
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.task_service import TaskService
from services.plan_service import PlanService
from services.case_service import CaseService
from services.config_service import ConfigService
from services.device_service import DeviceService
from services.analytics_service import AnalyticsService
from services.debug_service import DebugService
from services.analyze_service import AnalyzeService
from services.prompt_service import PromptService


def create_test_app(route_groups: list[str] | None = None) -> tuple:
    """
    创建用于测试的 FastAPI 应用

    Args:
        route_groups: 要注册的路由组列表，可选值：
            "tasks", "batch", "cases", "resources",
            "config", "devices", "analytics", "debug",
            "analyze", "debug_logs", "health"
            默认为 None，表示注册所有路由

    Returns:
        (app, stores) 元组：
            app: FastAPI 应用实例
            stores: dict，包含 tasks_store, plans_store, running_tasks 等引用
    """
    if route_groups is None:
        route_groups = [
            "tasks", "batch", "cases", "resources",
            "config", "devices", "analytics", "debug",
            "analyze", "debug_logs", "health", "prompts",
        ]

    app = FastAPI()

    tasks_store: dict = {}
    plans_store: dict = {}
    running_tasks: dict[str, asyncio.Task] = {}

    task_service = TaskService(tasks_store, running_tasks, plans_store)
    plan_service = PlanService(plans_store)
    case_service = CaseService()
    config_service = ConfigService()
    device_service = DeviceService()
    analytics_service = AnalyticsService()
    debug_service = DebugService()
    prompt_service = PromptService()
    analyze_service = AnalyzeService(tasks_store, prompt_service)

    stores = {
        "tasks_store": tasks_store,
        "plans_store": plans_store,
        "running_tasks": running_tasks,
        "prompt_service": prompt_service,
    }

    if "tasks" in route_groups:
        from routes.tasks import register_tasks_routes
        register_tasks_routes(app, task_service)

    if "batch" in route_groups:
        from routes.batch import register_batch_routes
        register_batch_routes(app, plan_service, plans_store, tasks_store, task_service=task_service)

    if "cases" in route_groups:
        from routes.cases import register_cases_routes
        register_cases_routes(app, case_service, plans_store, task_service=task_service)

    if "resources" in route_groups:
        from routes.resources import register_resources_routes
        register_resources_routes(app, plans_store, task_service=task_service)

    if "config" in route_groups:
        from routes.other_routes import register_config_routes
        register_config_routes(app, config_service)

    if "devices" in route_groups:
        from routes.other_routes import register_devices_routes
        register_devices_routes(app, device_service)

    if "analytics" in route_groups:
        from routes.analytics import register_analytics_routes
        register_analytics_routes(app, analytics_service, plans_store, tasks_store)

    if "debug" in route_groups:
        from routes.debug import register_debug_routes
        register_debug_routes(app, debug_service, plans_store, tasks_store)

    if "analyze" in route_groups:
        from routes.other_routes import register_analyze_routes
        register_analyze_routes(app, analyze_service)

    if "debug_logs" in route_groups:
        from routes.other_routes import register_debug_log_routes
        register_debug_log_routes(app)

    if "prompts" in route_groups:
        from routes.prompts import register_prompts_routes
        register_prompts_routes(app, prompt_service)

    if "health" in route_groups:
        @app.get("/api/health")
        async def health_check():
            return {"status": "ok", "tasks": len(tasks_store), "plans": len(plans_store)}

    return app, stores


def create_test_client(route_groups: list[str] | None = None) -> tuple:
    """
    创建 TestClient 和 stores

    Returns:
        (client, stores) 元组
    """
    app, stores = create_test_app(route_groups)
    client = TestClient(app)
    return client, stores

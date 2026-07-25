"""Application factory + dependency container.

Cuts ARCH-02 (routes import from main, creating circular dependencies).
Services are assembled in ApplicationContainer and injected into routes
via FastAPI Depends(), not via `from main import`.

Gradual migration: existing `from main import` in function bodies still
works because main.py re-exports the container's services as module-level
singletons for backward compatibility. New code should use Depends().
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException


class SPAStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            if path.startswith(("api/", "ws/")):
                raise
            if "." in Path(path).name:
                raise
            return await super().get_response("index.html", scope)

from models.models import TaskStatus
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService
from services.test_execution_service import TestExecutionService
from utils.local_security import (
    DEFAULT_ALLOWED_HOSTS,
    DEFAULT_ALLOWED_ORIGINS,
    LocalSecurityConfig,
    SessionTokenStore,
)
from utils.local_security_middleware import LocalSecurityMiddleware
from utils.task_supervisor import TaskSupervisor
from datetime import datetime

import os
import yaml
import logging

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent / "data"
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
SESSION_TOKEN_PATH = DATA_DIR / ".session_token"


class ApplicationContainer:
    """Holds all service instances. Created once per process."""

    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = data_dir
        self.scenario_service = ScenarioService()
        self.task_supervisor = TaskSupervisor()
        self.pipeline_service = PipelineService(
            data_dir,
            task_supervisor=self.task_supervisor,
        )
        self.test_execution_service = TestExecutionService(
            task_supervisor=self.task_supervisor,
        )
        self.session_token_store = SessionTokenStore(SESSION_TOKEN_PATH)
        # Step 8: Repository/Registry as facades over PipelineService.
        from services.file_task_repository import FileTaskRepository
        from services.task_runtime_registry import TaskRuntimeRegistry
        self.task_repository = FileTaskRepository(self.pipeline_service)
        self.runtime_registry = TaskRuntimeRegistry()


async def graceful_shutdown(
    container: ApplicationContainer,
    timeout: float = 10.0,
) -> None:
    """Stop admission, cancel runtime handles, then persist interruption."""
    supervisor = container.task_supervisor
    pipeline_service = container.pipeline_service
    supervisor.stop_accepting()
    interrupted_ids = [
        task_id
        for task_id, task in list(pipeline_service._tasks.items())
        if task.status == TaskStatus.RUNNING
    ]
    for task_id in interrupted_ids:
        task = pipeline_service._tasks[task_id]
        task.status = TaskStatus.INTERRUPTED
        task.ended_at = datetime.now()

    cancellation = None
    try:
        await supervisor.shutdown(timeout=timeout)
    except asyncio.CancelledError as exc:
        cancellation = exc
        logger.warning("Application shutdown was cancelled; persisting interruptions")
    except Exception:
        logger.exception("TaskSupervisor shutdown failed; persisting interruptions")

    for task_id in interrupted_ids:
        task = pipeline_service._tasks.get(task_id)
        if task is None:
            continue
        task.status = TaskStatus.INTERRUPTED
        task.ended_at = datetime.now()
        try:
            pipeline_service._persist_task(task)
        except Exception:
            logger.exception(
                "Failed to persist interrupted task %s on shutdown",
                task_id,
            )
        finally:
            supervisor.cleanup_task(task_id)
    if cancellation is not None:
        raise cancellation


def _load_ports():
    path = CONFIG_DIR / "ports.yaml"
    defaults = {
        "frontend": {"port": 21001, "proxy_target": "http://127.0.0.1:21002"},
        "backend": {"port": 21002, "host": "127.0.0.1"},
    }
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        for key in ("frontend", "backend"):
            if key in data:
                defaults[key].update(data[key])
    return defaults


def create_app(container: Optional[ApplicationContainer] = None) -> FastAPI:
    """Assemble a FastAPI app with all middleware, routes, and lifespan.

    If container is None, a default ApplicationContainer is created.
    """
    if container is None:
        container = ApplicationContainer()

    @asynccontextmanager
    async def lifespan(app_instance):
        container.session_token_store.load_or_create()
        container.scenario_service.load()
        container.pipeline_service.load_all_tasks()
        yield
        await graceful_shutdown(container, timeout=10.0)

    app = FastAPI(title="FLOW - Full-Link-Optimal-Workflow", version="1.0.0", lifespan=lifespan)
    app.state.container = container

    _cors_env = os.environ.get("CORS_ALLOWED_ORIGINS")
    cors_origins = (
        [o.strip() for o in _cors_env.split(",") if o.strip()]
        if _cors_env else list(DEFAULT_ALLOWED_ORIGINS)
    )
    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Suite-Session", "X-Requested-With"],
    )
    _env_hosts = [h for h in os.environ.get("SUITE_ALLOWED_HOSTS", "").split(",") if h]
    _config = LocalSecurityConfig(
        allowed_hosts=_env_hosts or DEFAULT_ALLOWED_HOSTS,
        allowed_origins=cors_origins,
    )
    app.add_middleware(
        LocalSecurityMiddleware,
        config=_config,
        token_store=container.session_token_store,
    )

    from routes.scenarios import router as scenarios_router
    from routes.tasks import router as tasks_router
    from routes.tasks import vibe_router as vibe_coding_router
    from routes.stdout import router as stdout_router
    from routes.websocket import router as ws_router
    from routes.agents import router as agents_router
    from routes.skills import router as skills_router
    from routes.subagents import router as subagents_router
    from routes.devices import router as devices_router
    from routes.config import router as config_router
    from routes.projects import router as projects_router
    from routes.upload import router as upload_router
    from routes.mcp_library import router as mcp_library_router

    for r in (
        scenarios_router, tasks_router, vibe_coding_router, stdout_router,
        ws_router, agents_router, skills_router, subagents_router,
        devices_router, config_router, projects_router, upload_router,
        mcp_library_router,
    ):
        app.include_router(r)

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    @app.get("/api/session")
    async def session_token():
        return {"token": container.session_token_store.token}

    if FRONTEND_DIST.exists():
        app.mount("/", SPAStaticFiles(directory=str(FRONTEND_DIST), html=True), name="spa")

    return app


# ── FastAPI dependency functions ────────────────────────────────────

def get_pipeline_service(request: Request) -> PipelineService:
    return request.app.state.container.pipeline_service

def get_test_execution_service(request: Request) -> TestExecutionService:
    return request.app.state.container.test_execution_service

def get_scenario_service(request: Request) -> ScenarioService:
    return request.app.state.container.scenario_service

def get_task_supervisor(request: Request) -> TaskSupervisor:
    return request.app.state.container.task_supervisor

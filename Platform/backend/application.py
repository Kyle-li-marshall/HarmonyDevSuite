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
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import HTTPConnection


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

from models.models import NodeStatus, TaskStatus
from services.pipeline_service import PipelineService
from services.agent_adapters import AgentAdapterRegistry, build_agent_environment
from services.agent_executor import AgentExecutor
from services.environment_config_service import (
    get_autotest_config,
    get_platform_capability_status,
    get_platform_config,
)
from services.agent_status_service import AgentStatusService
from services.command_runner import CommandRunner
from services.file_task_repository import FileTaskRepository
from services.scenario_catalog import ScenarioCatalog
from services.scenario_service import ScenarioService
from services.skill_manager import SkillManager
from services.task_runtime_registry import TaskRuntimeRegistry
from services.task_directory_service import TaskDirectoryService
from services.test_execution_service import TestExecutionService
from services.workflow_compiler import WorkflowCompiler
from services.workflow_engine import WorkflowEngine
from utils.local_security import (
    DEFAULT_ALLOWED_HOSTS,
    DEFAULT_ALLOWED_ORIGINS,
    LocalSecurityConfig,
    SessionTokenStore,
)
from utils.local_security_middleware import LocalSecurityMiddleware
from utils.task_supervisor import TaskSupervisor
from utils.secret_resolver import SecretResolver
from version import get_version
from datetime import datetime

import os
import yaml
import logging

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent / "data"
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
SESSION_TOKEN_PATH = DATA_DIR / ".session_token"
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ApplicationSettings:
    data_dir: Path
    frontend_dist: Path
    config_dir: Path
    session_token_path: Path
    env_path: Path
    skills_dir: Path

    @classmethod
    def defaults(cls, data_dir: Path = DATA_DIR) -> "ApplicationSettings":
        resolved_data_dir = Path(data_dir)
        return cls(
            data_dir=resolved_data_dir,
            frontend_dist=FRONTEND_DIST,
            config_dir=CONFIG_DIR,
            session_token_path=resolved_data_dir / ".session_token",
            env_path=PROJECT_ROOT / ".env",
            skills_dir=PROJECT_ROOT / ".skills",
        )


class ApplicationContainer:
    """Holds all service instances. Created once per process."""

    def __init__(
        self,
        settings: ApplicationSettings | Path = DATA_DIR,
    ):
        if isinstance(settings, Path):
            settings = ApplicationSettings.defaults(settings)
        self.settings = settings
        self.data_dir = settings.data_dir
        self.task_directory = TaskDirectoryService(settings.data_dir)
        self.task_repository = FileTaskRepository(
            settings.data_dir,
            self.task_directory,
        )
        self.runtime_registry = TaskRuntimeRegistry()
        self.task_supervisor = TaskSupervisor(self.runtime_registry)
        self.skill_manager = SkillManager(settings.skills_dir)
        self.secret_resolver = SecretResolver(settings.env_path)
        self.agent_adapter_registry = AgentAdapterRegistry.with_defaults(
            secret_resolver=self.secret_resolver,
        )
        self.workflow_compiler = WorkflowCompiler(
            self.agent_adapter_registry,
            self.skill_manager,
            settings.config_dir / "workflow.schema.json",
        )
        self.scenario_catalog = ScenarioCatalog(
            settings.config_dir,
            self.workflow_compiler,
        )
        self.scenario_service = ScenarioService(
            settings.config_dir,
            self.scenario_catalog,
        )
        self.command_runner = CommandRunner(
            self.task_supervisor,
            secret_resolver=self.secret_resolver,
        )
        self.agent_status_service = AgentStatusService(self.task_supervisor)
        self.agent_executor = AgentExecutor(
            self.agent_adapter_registry,
            self.skill_manager,
            self.task_supervisor,
            environment_provider=lambda adapter_name: build_agent_environment(
                adapter_name,
                get_platform_config(),
                autotest_config=get_autotest_config(),
                suite_root=PROJECT_ROOT,
            ),
        )
        self.workflow_engine = WorkflowEngine(
            self.workflow_compiler,
            self.agent_executor,
            self.command_runner,
        )
        self.test_execution_service = TestExecutionService(
            task_supervisor=self.task_supervisor,
        )
        self.pipeline_service = PipelineService(
            settings.data_dir,
            task_supervisor=self.task_supervisor,
            task_repository=self.task_repository,
            runtime_registry=self.runtime_registry,
            workflow_compiler=self.workflow_compiler,
            workflow_engine=self.workflow_engine,
            runtime_capability_checker=get_platform_capability_status,
        )
        self.session_token_store = SessionTokenStore(settings.session_token_path)


async def graceful_shutdown(
    container: ApplicationContainer,
    timeout: float = 10.0,
) -> None:
    """Stop admission, cancel runtime handles, then persist interruption."""
    supervisor = container.task_supervisor
    repository = container.task_repository
    supervisor.stop_accepting()
    interrupted_ids = [
        task.id
        for task in repository.list_all()
        if task.status == TaskStatus.RUNNING
    ]
    for task_id in interrupted_ids:
        task = repository.get(task_id)
        if task is None:
            continue
        task.status = TaskStatus.INTERRUPTED
        task.ended_at = datetime.now()
        for node in repository.directory_service.iter_nodes(task):
            if node.status == NodeStatus.IN_PROGRESS:
                node.status = NodeStatus.INTERRUPTED
                node.ended_at = datetime.now()
                node.error_message = "Interrupted by service shutdown"

    cancellation = None
    try:
        container.runtime_registry.close_resources()
        await supervisor.shutdown(timeout=timeout)
    except asyncio.CancelledError as exc:
        cancellation = exc
        logger.warning("Application shutdown was cancelled; persisting interruptions")
    except Exception:
        logger.exception("TaskSupervisor shutdown failed; persisting interruptions")

    for task_id in interrupted_ids:
        task = repository.get(task_id)
        if task is None:
            continue
        task.status = TaskStatus.INTERRUPTED
        task.ended_at = datetime.now()
        try:
            repository.save(task)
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


def create_app(
    settings: Optional[ApplicationSettings | ApplicationContainer] = None,
    container: Optional[ApplicationContainer] = None,
) -> FastAPI:
    """Assemble a FastAPI app with all middleware, routes, and lifespan.

    Passing an ApplicationContainer as the first argument remains supported.
    """
    if isinstance(settings, ApplicationContainer):
        if container is not None:
            raise TypeError("container was provided twice")
        container = settings
        settings = container.settings
    if settings is None:
        settings = container.settings if container else ApplicationSettings.defaults()
    if container is None:
        container = ApplicationContainer(settings)

    @asynccontextmanager
    async def lifespan(app_instance):
        container.session_token_store.load_or_create()
        container.skill_manager.load()
        container.scenario_service.load()
        container.pipeline_service.load_all_tasks()
        yield
        await graceful_shutdown(container, timeout=10.0)

    app_version = get_version()
    app = FastAPI(
        title="FLOW - Full-Link-Optimal-Workflow",
        version=app_version,
        lifespan=lifespan,
    )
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
    from routes.vibe_chat import vibe_chat_router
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
        scenarios_router, tasks_router, vibe_coding_router, vibe_chat_router,
        stdout_router, ws_router, agents_router, skills_router, subagents_router,
        devices_router, config_router, projects_router, upload_router,
        mcp_library_router,
    ):
        app.include_router(r)

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "version": app_version}

    @app.get("/api/session")
    async def session_token():
        return {"token": container.session_token_store.token}

    if settings.frontend_dist.exists():
        app.mount(
            "/",
            SPAStaticFiles(directory=str(settings.frontend_dist), html=True),
            name="spa",
        )

    return app


# ── FastAPI dependency functions ────────────────────────────────────

def get_pipeline_service(connection: HTTPConnection) -> PipelineService:
    return connection.app.state.container.pipeline_service

def get_test_execution_service(connection: HTTPConnection) -> TestExecutionService:
    return connection.app.state.container.test_execution_service

def get_scenario_service(connection: HTTPConnection) -> ScenarioService:
    return connection.app.state.container.scenario_service

def get_task_supervisor(connection: HTTPConnection) -> TaskSupervisor:
    return connection.app.state.container.task_supervisor

def get_task_repository(connection: HTTPConnection) -> FileTaskRepository:
    return connection.app.state.container.task_repository

def get_agent_executor(connection: HTTPConnection) -> AgentExecutor:
    return connection.app.state.container.agent_executor

def get_agent_adapter_registry(connection: HTTPConnection) -> AgentAdapterRegistry:
    return connection.app.state.container.agent_adapter_registry

def get_command_runner(connection: HTTPConnection) -> CommandRunner:
    return connection.app.state.container.command_runner

def get_agent_status_service(connection: HTTPConnection) -> AgentStatusService:
    return connection.app.state.container.agent_status_service

def get_skill_manager(connection: HTTPConnection) -> SkillManager:
    return connection.app.state.container.skill_manager

import yaml
from typing import Optional, List, Dict, Any
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from models.models import TaskExecution
from services.scenario_service import ScenarioService
from services.pipeline_service import PipelineService
from services.test_execution_service import TestExecutionService
from utils.local_security import (
    DEFAULT_ALLOWED_HOSTS,
    DEFAULT_ALLOWED_ORIGINS,
    TOKEN_HEADER,
    LocalSecurityConfig,
    SessionTokenStore,
)
from utils.local_security_middleware import LocalSecurityMiddleware
from utils.task_supervisor import TaskSupervisor

DATA_DIR = Path(__file__).resolve().parent / "data"
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
SESSION_TOKEN_PATH = DATA_DIR / ".session_token"

scenario_service = ScenarioService()
pipeline_service = PipelineService(DATA_DIR)
test_execution_service = TestExecutionService()
session_token_store = SessionTokenStore(SESSION_TOKEN_PATH)
task_supervisor = TaskSupervisor()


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


PORTS = _load_ports()


@asynccontextmanager
async def lifespan(app_instance):
    session_token_store.load_or_create()
    scenario_service.load()
    pipeline_service.load_all_tasks()
    yield
    # Graceful shutdown (REL-04): stop accepting → cancel tasks →
    # terminate processes → mark running tasks as interrupted → persist.
    await task_supervisor.shutdown(timeout=10.0)
    from models.models import TaskStatus
    from datetime import datetime
    for tid, task in list(pipeline_service._tasks.items()):
        if task.status == TaskStatus.RUNNING:
            task.status = TaskStatus.INTERRUPTED
            task.ended_at = datetime.now()
            try:
                pipeline_service._persist_task(task)
            except Exception:
                pass
            task_supervisor.cleanup_task(tid)


app = FastAPI(title="FLOW - Full-Link-Optimal-Workflow", version="1.0.0", lifespan=lifespan)

# CORS: default to the actual frontend Origin; the wildcard default from
# SEC-01 is intentionally replaced. Operators who need a different Origin can
# still override via CORS_ALLOWED_ORIGINS, but it must be an explicit list.
_cors_env = os.environ.get("CORS_ALLOWED_ORIGINS")
cors_origins = (
    [o.strip() for o in _cors_env.split(",") if o.strip()]
    if _cors_env
    else list(DEFAULT_ALLOWED_ORIGINS)
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", TOKEN_HEADER, "X-Requested-With"],
)
# LocalSecurityMiddleware runs *before* CORS (last-added runs first in the
# starlette stack): a malicious Origin must be rejected before CORS echoes
# its allow-list.
_env_hosts = [h for h in os.environ.get("SUITE_ALLOWED_HOSTS", "").split(",") if h]
_local_security_config = LocalSecurityConfig(
    allowed_hosts=_env_hosts or DEFAULT_ALLOWED_HOSTS,
    allowed_origins=cors_origins,
)
app.add_middleware(
    LocalSecurityMiddleware,
    config=_local_security_config,
    token_store=session_token_store,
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

app.include_router(scenarios_router)
app.include_router(tasks_router)
app.include_router(vibe_coding_router)
app.include_router(stdout_router)
app.include_router(ws_router)
app.include_router(agents_router)
app.include_router(skills_router)
app.include_router(subagents_router)
app.include_router(devices_router)
app.include_router(config_router)
app.include_router(projects_router)
app.include_router(upload_router)
app.include_router(mcp_library_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/session")
async def session_token():
    """Return the local session token for same-origin frontend bootstrap.

    Only reachable from loopback + allowed Origin (enforced by
    LocalSecurityMiddleware). A remote attacker cannot retrieve this token.
    """
    return {"token": session_token_store.token}


if FRONTEND_DIST.exists():
    app.mount("/", SPAStaticFiles(directory=str(FRONTEND_DIST), html=True), name="spa")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=PORTS["backend"]["host"], port=PORTS["backend"]["port"])

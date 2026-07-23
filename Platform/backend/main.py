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

DATA_DIR = Path(__file__).resolve().parent / "data"
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
CONFIG_DIR = Path(__file__).resolve().parent / "config"

scenario_service = ScenarioService()
pipeline_service = PipelineService(DATA_DIR)
test_execution_service = TestExecutionService()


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
    scenario_service.load()
    pipeline_service.load_all_tasks()
    yield


app = FastAPI(title="FLOW - Full-Link-Optimal-Workflow", version="1.0.0", lifespan=lifespan)

cors_origins = os.environ.get("CORS_ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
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
from routes.filesystem import router as filesystem_router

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
app.include_router(filesystem_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


if FRONTEND_DIST.exists():
    app.mount("/", SPAStaticFiles(directory=str(FRONTEND_DIST), html=True), name="spa")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=PORTS["backend"]["host"], port=PORTS["backend"]["port"])

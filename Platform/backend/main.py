import os
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from application import ApplicationContainer, create_app

DATA_DIR = Path(__file__).resolve().parent / "data"
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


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


container = ApplicationContainer(DATA_DIR)
app = create_app(container)

# Backward-compat module-level singletons (for existing `from main import` calls
# in routes/services that haven't been migrated to FastAPI Depends() yet).
scenario_service = container.scenario_service
pipeline_service = container.pipeline_service
test_execution_service = container.test_execution_service
session_token_store = container.session_token_store
task_supervisor = container.task_supervisor


if __name__ == "__main__":
    import uvicorn
    from application import _load_ports
    PORTS = _load_ports()
    uvicorn.run(app, host=PORTS["backend"]["host"], port=PORTS["backend"]["port"])

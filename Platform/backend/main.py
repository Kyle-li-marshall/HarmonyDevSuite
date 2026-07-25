"""Process entrypoint: read settings, assemble one container, export ASGI app."""
from __future__ import annotations

from application import (
    ApplicationContainer,
    ApplicationSettings,
    _load_ports,
    create_app,
)

settings = ApplicationSettings.defaults()
container = ApplicationContainer(settings)
app = create_app(settings, container)

# External compatibility exports. Production routes/services use dependencies
# and constructor injection; these names are not an internal service locator.
scenario_service = container.scenario_service
pipeline_service = container.pipeline_service
test_execution_service = container.test_execution_service
session_token_store = container.session_token_store
task_supervisor = container.task_supervisor


if __name__ == "__main__":
    import uvicorn

    ports = _load_ports()
    uvicorn.run(
        app,
        host=ports["backend"]["host"],
        port=ports["backend"]["port"],
    )

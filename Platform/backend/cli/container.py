"""Container builder for CLI mode — reuses ApplicationContainer without FastAPI.

This module constructs the same ApplicationContainer used by the web mode,
but skips FastAPI/routes/middleware. The initialisation sequence matches
the FastAPI lifespan (minus session_token_store, which is web-only).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from application import (
    ApplicationContainer,
    ApplicationSettings,
    DATA_DIR,
    graceful_shutdown,
    PROJECT_ROOT,
)

logger = logging.getLogger(__name__)

__all__ = [
    "PROJECT_ROOT",
    "build_container",
    "init_container",
    "shutdown_container",
]


def build_container(
    data_dir: Optional[Path] = None,
    skills_dir: Optional[Path] = None,
    env_path: Optional[Path] = None,
) -> ApplicationContainer:
    """Construct an ApplicationContainer with optional overrides.

    When *data_dir* is None, falls back to the default Platform/backend/data.
    When *skills_dir* is None, falls back to PROJECT_ROOT/.skills.
    When *env_path* is None, falls back to PROJECT_ROOT/.env.
    """
    settings = ApplicationSettings.defaults(data_dir or DATA_DIR)
    if skills_dir is not None:
        settings = ApplicationSettings(
            data_dir=settings.data_dir,
            frontend_dist=settings.frontend_dist,
            config_dir=settings.config_dir,
            session_token_path=settings.session_token_path,
            env_path=env_path or settings.env_path,
            skills_dir=skills_dir,
        )
    elif env_path is not None:
        settings = ApplicationSettings(
            data_dir=settings.data_dir,
            frontend_dist=settings.frontend_dist,
            config_dir=settings.config_dir,
            session_token_path=settings.session_token_path,
            env_path=env_path,
            skills_dir=settings.skills_dir,
        )
    return ApplicationContainer(settings)


def init_container(container: ApplicationContainer) -> None:
    """Run the same init sequence as FastAPI lifespan (minus session token)."""
    container.skill_manager.load()
    container.scenario_service.load()
    container.pipeline_service.load_all_tasks()


async def shutdown_container(
    container: ApplicationContainer,
    timeout: float = 10.0,
) -> None:
    """Delegate to graceful_shutdown for process tree cleanup + persist."""
    await graceful_shutdown(container, timeout=timeout)

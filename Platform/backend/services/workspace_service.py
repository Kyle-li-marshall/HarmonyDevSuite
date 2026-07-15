"""Workspace service for space-station integration.

This is a stub that allows the backend to start when the full
workspace_service module is not yet available.
"""
from __future__ import annotations
from pathlib import Path
from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)


class WorkspaceService:
    """Stub workspace service — all methods are no-ops."""

    def __init__(self, data_dir: Path):
        self._data_dir = Path(data_dir)
        self._roots: dict = {}

    def find_project_by_path(self, project_path: str) -> Optional[tuple]:
        return None

    def init_scenario(self, root_id: str, project_id: str, scenario_id: str, **kwargs):
        pass

    def create_task_workspace(
        self,
        root_id: str,
        project_id: str,
        scenario_id: str,
        task_id: str,
        coding_agent_type: str = "opencode",
        **kwargs,
    ) -> Any:
        return None

    def create_task_workspace_by_path(
        self,
        workspace_path: str,
        project_name: str,
        source_project_path: str,
        scenario_id: str,
        task_id: str,
        **kwargs,
    ) -> Optional[Path]:
        return None

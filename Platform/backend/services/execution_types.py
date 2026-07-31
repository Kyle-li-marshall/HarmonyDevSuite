"""Execution facts shared by agent and command nodes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Mapping, Optional


class NodeRunStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True)
class NodeRunResult:
    status: NodeRunStatus
    started_at: datetime
    finished_at: datetime
    exit_code: Optional[int]
    output_paths: Mapping[str, str]
    error: Optional[str]
    session_id: Optional[str] = None

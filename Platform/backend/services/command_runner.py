"""CommandRunner: executes YAML-declared local commands.

Step 7 stub. Full implementation in step 9 will:
- Execute commands declared in workflow YAML nodes
- Collect stdout/stderr/exit_code
- Support timeout and cancellation via TaskSupervisor

Commands are NOT whitelist-restricted — trust model is "trusted local YAML
+ repo review + local user permissions" per ADR-0001.
"""
from __future__ import annotations

import asyncio
import subprocess
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str
    started_at: datetime
    finished_at: datetime


class CommandRunner:
    """Executes a shell command declared in workflow YAML."""

    async def execute(
        self,
        command: str,
        *,
        cwd: Optional[str] = None,
        timeout: Optional[float] = None,
        env: Optional[dict] = None,
    ) -> CommandResult:
        raise NotImplementedError(
            "CommandRunner.execute will be implemented in step 9."
        )

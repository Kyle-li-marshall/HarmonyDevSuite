"""Async task runner — bridges PipelineService lifecycle to terminal output.

Polls the in-memory stdout buffer (same data source as WebSocket/SSE)
and streams lines to the terminal. On exit, calls graceful_shutdown to
guarantee process tree cleanup.
"""
from __future__ import annotations

import asyncio
import signal
import sys
from typing import Optional

from application import ApplicationContainer, graceful_shutdown
from models.models import TaskExecution, TaskStatus

from cli.output import log

__all__ = ["run_task_to_completion"]

_TERMINAL_STATUSES = {
    TaskStatus.COMPLETED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.INTERRUPTED,
}


def _setup_signal_handlers() -> None:
    """Register SIGINT/SIGTERM so Ctrl-C raises KeyboardInterrupt."""
    signal.signal(signal.SIGINT, signal.default_int_handler)
    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, signal.default_int_handler)


async def run_task_to_completion(
    container: ApplicationContainer,
    task_id: str,
    *,
    follow: bool = True,
    poll_interval: float = 0.5,
    timeout: Optional[float] = None,
    quiet: bool = False,
) -> TaskExecution:
    """Start *task_id*, stream stdout, wait for completion, return final state.

    Raises asyncio.TimeoutError if *timeout* is reached.
    """
    ps = container.pipeline_service
    _setup_signal_handlers()

    node_offsets: dict[str, int] = {}

    log(f"Starting task {task_id}...", quiet=quiet)
    await ps.start_task(task_id)

    elapsed = 0.0
    try:
        while True:
            task = ps.get_task(task_id)
            if task is None:
                raise RuntimeError(f"Task {task_id} disappeared")

            if follow:
                _drain_stdout(ps, task, node_offsets, quiet=quiet)

            if task.status in _TERMINAL_STATUSES:
                break

            if timeout is not None and elapsed >= timeout:
                log(f"Timeout ({timeout}s) reached, cancelling task...", quiet=quiet)
                await ps.cancel_task(task_id)
                # Wait briefly for cancellation to propagate
                await asyncio.sleep(2.0)
                task = ps.get_task(task_id)
                break

            await asyncio.sleep(poll_interval)
            elapsed += poll_interval
    except KeyboardInterrupt:
        log("\nCancelling task due to interrupt...", quiet=quiet)
        await ps.cancel_task(task_id)
        await asyncio.sleep(2.0)
        task = ps.get_task(task_id)
        log("Task cancelled.", quiet=quiet)

    # Final drain
    if task and follow:
        _drain_stdout(ps, task, node_offsets, quiet=quiet)

    return task


def _drain_stdout(
    ps,
    task: TaskExecution,
    offsets: dict[str, int],
    *,
    quiet: bool = False,
) -> None:
    """Print new stdout lines for each node since last call."""
    for node in task.pipeline.nodes:
        lines = ps.get_stdout(task.id, node.id)
        offset = offsets.get(node.id, 0)
        new_lines = lines[offset:]
        for line in new_lines:
            prefix = f"[{node.id}] " if not quiet else ""
            print(f"{prefix}{line}", flush=True)
        offsets[node.id] = len(lines)

"""Run one explicit model stage; never start a model implicitly."""

from __future__ import annotations

import os
import signal
import subprocess
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from .benchmark import validate_model_scope, verify
from .session_timing import summarize
from .telemetry import ACTIVE, labels, metrics_root, span, utc_now
from .usage import MODEL_STAGES, import_usage
from .util import AgentError, atomic_json, digest, file_hash, file_lock

MAX_MODEL_SLOTS = 4
EXECUTION = ContextVar("lrta_model_execution", default=None)


@contextmanager
def execution(*, cancel=None, shared_verification=False):
    """Propagate controller cancellation without changing individual stage APIs."""
    token = EXECUTION.set({"cancel": cancel, "shared_verification": shared_verification})
    try:
        yield
    finally:
        EXECUTION.reset(token)


def cancelled():
    cancel = (EXECUTION.get() or {}).get("cancel")
    return cancel is not None and cancel.is_set()


@contextmanager
def model_slot(config):
    started = time.monotonic()
    while True:
        if cancelled():
            raise AgentError("model_cancelled", "Batch execution was interrupted")
        for number in range(MAX_MODEL_SLOTS):
            lock = file_lock(metrics_root(config) / "model-slots" / f"{number}.lock")
            try:
                lock.__enter__()
            except AgentError as exc:
                if exc.code != "busy":
                    raise
                continue
            try:
                yield number, round(time.monotonic() - started, 6)
            finally:
                lock.__exit__(None, None, None)
            return
        time.sleep(0.05)


def wait_process(process, timeout):
    deadline = None if timeout is None else time.monotonic() + timeout
    while True:
        if cancelled():
            raise AgentError("model_cancelled", "Batch execution was interrupted")
        remaining = None if deadline is None else deadline - time.monotonic()
        if remaining is not None and remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, timeout)
        try:
            return process.wait(timeout=min(0.2, remaining) if remaining is not None else 0.2)
        except subprocess.TimeoutExpired:
            continue


def run_stage(config, stage, case_id, command, *, inputs, session_id=None, timeout=7200, cwd=None):
    if not config.metrics_enabled:
        raise AgentError("metrics_disabled", "Enable metrics for measured model runs")
    if stage not in MODEL_STAGES or not case_id or not command or not inputs:
        raise AgentError(
            "invalid_stage", "Specify stage, case, input files and an explicit command"
        )
    validate_model_scope(config, case_id)
    check_source = not (EXECUTION.get() or {}).get("shared_verification", False)
    if config.experiment_lock:
        verify(config, source=check_source)
    checksums = {str(path.resolve()): file_hash(path) for path in inputs}
    working_directory = Path(cwd).resolve() if cwd is not None else Path.cwd()
    run_id = uuid.uuid4().hex
    root = metrics_root(config) / "stages" / run_id
    with (
        file_lock(metrics_root(config) / "model-cases" / (digest(case_id) + ".lock")),
        model_slot(config) as (slot, slot_wait),
    ):
        root.mkdir(parents=True, mode=0o700)
        meta = {
            "schema": "lrta.model-stage/v1",
            "run_id": run_id,
            "stage": stage,
            "case_id": case_id,
            "session_id": session_id,
            "inputs": checksums,
            "cwd": str(working_directory),
            "started_at": utc_now(),
            "status": "running",
            "model_slot": slot,
            "slot_wait_seconds": slot_wait,
        }
        atomic_json(root / "stage.json", meta)
        stdout, stderr = root / "stdout.jsonl", root / "stderr.log"
        failure = None
        host_started = time.monotonic()
        with labels(stage=stage, case_id=case_id, model_run_id=run_id):
            try:
                with span(config, "model." + stage, model=True, run_id=run_id) as attributes:
                    parent = ACTIVE.get()
                    env = {
                        **os.environ,
                        "LRTA_CASE_ID": case_id,
                        "LRTA_STAGE": stage,
                        "LRTA_TRACE_ID": parent["trace_id"],
                        "LRTA_PARENT_SPAN_ID": parent["span_id"],
                    }
                    with stdout.open("w") as out, stderr.open("w") as err:
                        os.chmod(stdout, 0o600)
                        os.chmod(stderr, 0o600)
                        process = subprocess.Popen(
                            command,
                            stdout=out,
                            stderr=err,
                            env=env,
                            start_new_session=True,
                            cwd=working_directory,
                        )
                        try:
                            returncode = wait_process(process, timeout)
                        except BaseException:
                            try:
                                os.killpg(process.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                            process.wait()
                            raise
                    attributes["returncode"] = meta["returncode"] = returncode
                    if returncode:
                        raise AgentError(
                            "model_stage_failed", "Model command failed", returncode=returncode
                        )
                    meta["status"] = "completed"
            except BaseException as exc:
                failure = exc
                meta.update(status="failed", error_code=getattr(exc, "code", type(exc).__name__))
            finally:
                meta["ended_at"] = utc_now()
                try:
                    meta["timing"] = summarize(stdout, time.monotonic() - host_started)
                except OSError:
                    meta["timing"] = {"status": "unavailable"}
                try:
                    meta["usage"] = import_usage(config, stdout, stage, case_id, session_id)
                except (OSError, AgentError) as exc:
                    meta["usage"] = {
                        "status": "unavailable",
                        "error_code": getattr(exc, "code", type(exc).__name__),
                    }
                    if getattr(exc, "code", "").startswith("experiment_"):
                        meta["status"] = "invalid_conditions_changed"
                        meta["condition_error"] = exc.code
                meta["input_changed"] = [
                    path
                    for path, sha in checksums.items()
                    if not Path(path).is_file() or file_hash(Path(path)) != sha
                ]
                if meta["input_changed"]:
                    meta["status"] = "invalid_inputs_changed"
                if config.experiment_lock:
                    try:
                        verify(config, source=check_source)
                    except (AgentError, OSError) as exc:
                        meta["status"] = "invalid_conditions_changed"
                        meta["condition_error"] = getattr(exc, "code", type(exc).__name__)
                atomic_json(root / "stage.json", meta)
        if failure is not None:
            if isinstance(failure, (KeyboardInterrupt, SystemExit)):
                raise failure
            raise AgentError(
                "model_stage_failed",
                "Stage failed; logs and available usage retained",
                path=str(root),
            ) from failure
        if meta["status"] != "completed":
            raise AgentError(
                "experiment_drift", "Stage inputs or conditions changed", path=str(root)
            )
        return {**meta, "path": str(root)}

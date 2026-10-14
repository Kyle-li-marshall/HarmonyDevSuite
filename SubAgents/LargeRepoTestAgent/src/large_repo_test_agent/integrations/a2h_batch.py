"""A small rolling case queue; every worker launches its own Claude session."""

from __future__ import annotations

import copy
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from ..config import host_options
from ..contracts.cases import normalize_cases
from ..indexing.builder import assert_fresh, build_index
from ..retrieval.engine import Repository
from ..stage_runner import MAX_MODEL_SLOTS, execution
from ..telemetry import labels, span, utc_now
from ..usage import usage_summary
from ..util import AgentError, atomic_json, file_hash, file_lock, read_json
from . import a2h


def build_shared(config, rebuild):
    if config.experiment_lock:
        from ..benchmark import verify

        verify(config)
    result = {"mode": "cold_rebuild" if rebuild else "existing_indexes"}
    if rebuild:
        result["index"] = build_index(config, full=True)
    with Repository(config) as repo:
        if rebuild and config.retrieval_backend == "codesearch":
            from ..backends.codesearch import build

            result["codesearch"] = build(repo)
        assert_fresh(config, repo.manifest)
        result["snapshot"] = repo.snapshot
        if config.retrieval_backend == "codesearch":
            result["backend"] = repo.backend().capabilities()
    return result


def counts(report):
    points = report["test_points"]
    totals = {key: 0 for key in ("complete", "partial", "blocked", "unbound")}
    for case in report["cases"]:
        binding = case["stages"].get("binding", {})
        if binding.get("status") == "completed":
            for key in ("complete", "partial", "blocked"):
                totals[key] += binding["result"][key]
        else:
            totals["unbound"] += case["test_points"]
    report["point_counts"] = totals
    report["all_points_complete"] = totals["complete"] == points


def run(
    config,
    config_path,
    cases_path,
    batch_id,
    *,
    concurrency=4,
    rebuild=False,
    claude=None,
    model=None,
    settings=None,
    timeout=None,
    permission_mode=None,
    allow_partial=False,
):
    a2h.binding_path(config, batch_id)
    if type(concurrency) is not int or not 1 <= concurrency <= MAX_MODEL_SLOTS:
        raise AgentError("invalid_argument", "Concurrency must be between 1 and 4")
    if type(allow_partial) is not bool:
        raise AgentError("invalid_argument", "allow_partial must be boolean")
    if len(batch_id) > 48:
        raise AgentError("invalid_argument", "Batch IDs must be at most 48 characters")
    if timeout is not None and timeout < 1:
        raise AgentError("invalid_argument", "Timeout must be positive")
    options = host_options(config, claude=claude, model=model, permission_mode=permission_mode)
    settings = settings if settings is not None else config.claude_settings
    if not config.metrics_enabled:
        raise AgentError("metrics_disabled", "Enable metrics for a measured batch")
    if rebuild and config.codesearch_index:
        raise AgentError(
            "a2h_cold_index", "Cold runs require a new automatically built CodeSearch index"
        )
    cases_document = read_json(cases_path)
    cases = normalize_cases(cases_document)
    root = config.runtime_dir / "a2h-batches" / batch_id
    if root.exists():
        raise AgentError("task_exists", "Use a new batch ID; previous reports are retained")
    started, started_at = time.monotonic(), utc_now()
    cancel, mutex = threading.Event(), threading.Lock()
    report = {
        "schema": "lrta.a2h-batch-report/v1",
        "batch_id": batch_id,
        "status": "running",
        "started_at": started_at,
        "concurrency": concurrency,
        "peak_case_workers": 0,
        "build_seconds": None,
        "cases_file": str(cases_path.resolve()),
        "cases_sha256": file_hash(cases_path),
        "config_path": str(config_path.resolve()),
        "config_sha256": file_hash(config_path),
        "case_count": len(cases),
        "test_points": sum(len(case["test_points"]) for case in cases),
        "model_review": "not_run",
        "completion_required": not allow_partial,
        "binding_scope": "conditional_source_binding",
        "environment_verification": "not_run",
        "semantic_correctness_verified": False,
        "runtime_behavior_verified": False,
        "requested_stages": ["binding"],
        "host_configuration": options,
        "timing_scope": "shared_build_then_rolling_case_queues; overlapping_case_times_are_not_summed",
        "cases": [
            {
                "case_id": case["id"],
                "task_id": f"{batch_id}-c{i + 1:04d}",
                "ordinal": i,
                "test_points": len(case["test_points"]),
                "stages": {},
                "queue_seconds": None,
                "retrieval_binding_seconds": None,
            }
            for i, case in enumerate(cases)
        ],
    }

    def save():
        counts(report)
        report["elapsed_seconds"] = round(time.monotonic() - started, 6)
        atomic_json(root / "report.json", report)

    active = 0

    def worker(entry, phase, queued):
        nonlocal active
        start, stamp = time.monotonic(), utc_now()
        with mutex:
            active += 1
            report["peak_case_workers"] = max(active, report["peak_case_workers"])
            entry["stages"][phase] = {
                "status": "running",
                "started_at": stamp,
                "queue_seconds": round(start - queued, 6),
            }
            save()
        outcome = {}
        try:
            with (
                execution(cancel=cancel, shared_verification=True),
                labels(case_id=entry["case_id"], stage=phase),
            ):
                if cancel.is_set():
                    raise AgentError("model_cancelled", "Batch execution was interrupted")
                a2h.prepare(
                    config,
                    config_path,
                    root / "cases.json",
                    entry["case_id"],
                    entry["task_id"],
                    allow_partial=allow_partial,
                )
                result = a2h.run(
                    config, entry["task_id"], settings=settings, timeout=timeout, **options
                )
                outcome = {"status": "completed", "result": result}
        except Exception as exc:
            outcome = {
                "status": "failed",
                "error_code": getattr(exc, "code", type(exc).__name__),
                "error_details": getattr(exc, "details", {}),
                "task_path": str(a2h.binding_path(config, entry["task_id"])),
            }
            checkpoint = a2h.binding_path(config, entry["task_id"]) / "checkpoint.json"
            if checkpoint.exists():
                outcome["checkpoint"] = read_json(checkpoint)
        finally:
            elapsed = round(time.monotonic() - start, 6)
            with mutex:
                active -= 1
                entry["stages"][phase].update(
                    **outcome, ended_at=utc_now(), elapsed_seconds=elapsed
                )
                if outcome.get("status") == "completed":
                    entry.update(
                        {
                            key: outcome["result"].get(key)
                            for key in (
                                "initial_retrieval_seconds",
                                "binding_with_gap_retrieval_seconds",
                            )
                        }
                    )
                entry["retrieval_binding_seconds"] = elapsed
                entry["queue_seconds"] = entry["stages"][phase]["queue_seconds"]
                save()

    def phase_queue(phase):
        queued = time.monotonic()
        pending = deque()
        with mutex:
            for entry in report["cases"]:
                entry["stages"][phase] = {"status": "queued", "queued_at": utc_now()}
                pending.append(entry)
            save()
        with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="lrta-case") as pool:
            running = set()
            try:
                while pending or running:
                    while pending and len(running) < concurrency and not cancel.is_set():
                        running.add(pool.submit(worker, pending.popleft(), phase, queued))
                    if not running:
                        break
                    done, running = wait(running, timeout=0.2, return_when=FIRST_COMPLETED)
                    for future in done:
                        future.result()
            except BaseException:
                cancel.set()
                for future in running:
                    future.cancel()
                raise
        report[phase + "_wall_seconds"] = round(time.monotonic() - queued, 6)

    with file_lock(config.runtime_dir / ".a2h-batch.lock"):
        if rebuild and any(path.name != ".a2h-batch.lock" for path in config.runtime_dir.iterdir()):
            raise AgentError(
                "experiment_runtime_not_empty",
                "Cold runs require an empty runtime; do not delete old results implicitly",
            )
        root.mkdir(parents=True)
        atomic_json(root / "cases.json", cases_document)
        save()
        try:
            with span(config, "a2h.batch.build"):
                build_start = time.monotonic()
                try:
                    report["shared_build"] = build_shared(config, rebuild)
                finally:
                    report["build_seconds"] = round(time.monotonic() - build_start, 6)
            for phase in report["requested_stages"]:
                phase_queue(phase)
            if config.experiment_lock:
                from ..benchmark import verify

                verify(config)
            if (
                file_hash(cases_path) != report["cases_sha256"]
                or file_hash(config_path) != report["config_sha256"]
            ):
                raise AgentError("a2h_inputs_changed", "Batch inputs changed during execution")
            counts(report)
            failed = any(
                stage["status"] != "completed"
                for entry in report["cases"]
                for stage in entry["stages"].values()
            )
            report["status"] = (
                "completed" if not failed and report["all_points_complete"] else "partial"
            )
        except BaseException as exc:
            cancel.set()
            report.update(
                status="interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
                error_code=getattr(exc, "code", type(exc).__name__),
            )
            raise
        finally:
            report.update(ended_at=utc_now(), e2e_seconds=round(time.monotonic() - started, 6))
            report["model_usage"] = usage_summary(config)
            save()
    return copy.deepcopy(report)

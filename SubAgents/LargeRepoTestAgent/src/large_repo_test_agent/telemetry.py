"""Opt-in wall-clock spans; no prompts, credentials or model usage estimates."""

from __future__ import annotations

import contextlib
import contextvars
import datetime as dt
import fcntl
import functools
import inspect
import json
import os
import time
import uuid

from .util import AgentError, json_text, read_json

ACTIVE = contextvars.ContextVar("lrta_metric_span", default=None)
LABELS = contextvars.ContextVar("lrta_metric_labels", default=None)
TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def utc_now():
    return dt.datetime.now(dt.UTC).isoformat()


def metrics_root(config):
    return config.runtime_dir / "metrics"


def append_record(config, record):
    root = metrics_root(config)
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root / "steps.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.write(json_text(record) + "\n")
        stream.flush()


@contextlib.contextmanager
def labels(**values):
    token = LABELS.set(
        {**(LABELS.get() or {}), **{k: v for k, v in values.items() if v is not None}}
    )
    try:
        yield
    finally:
        LABELS.reset(token)


@contextlib.contextmanager
def span(config, step, *, measurement="monotonic_wall", model=False, **attributes):
    if not config.metrics_enabled:
        yield {}
        return
    parent = ACTIVE.get()
    record = {
        "schema": "lrta.step/v1",
        "experiment_id": config.experiment_id,
        "trace_id": parent["trace_id"]
        if parent
        else os.environ.get("LRTA_TRACE_ID", uuid.uuid4().hex),
        "span_id": uuid.uuid4().hex,
        "parent_span_id": parent["span_id"] if parent else os.environ.get("LRTA_PARENT_SPAN_ID"),
        "step": step,
        "started_at": utc_now(),
        "pid": os.getpid(),
        "case_id": os.environ.get("LRTA_CASE_ID"),
        "stage": os.environ.get("LRTA_STAGE"),
        **(LABELS.get() or {}),
        "measurement": measurement,
        "attributes": attributes,
        "status": "ok",
        "model_usage": {
            "status": "separately_recorded" if model else "not_applicable",
            **{key: None if model else 0 for key in TOKEN_FIELDS},
        },
    }
    token = ACTIVE.set(record)
    started = time.perf_counter_ns()
    try:
        yield record["attributes"]
    except BaseException as exc:
        record.update(status="error", error_code=getattr(exc, "code", type(exc).__name__))
        raise
    finally:
        record.update(ended_at=utc_now(), duration_ms=(time.perf_counter_ns() - started) / 1e6)
        ACTIVE.reset(token)
        # Durations include children. Never sum all rows as end-to-end latency.
        append_record(config, record)


def measured(step):
    def decorate(function):
        first_name = next(iter(inspect.signature(function).parameters))

        @functools.wraps(function)
        def wrapped(*args, **kwargs):
            first = args[0] if args else kwargs[first_name]
            config = getattr(first, "config", None)
            if config is None:
                config = first.repo.config if hasattr(first, "repo") else first
            with span(config, step) as attributes:
                result = function(*args, **kwargs)
                if isinstance(result, dict):
                    for key in ("context_id", "snapshot", "cache_hit", "truncated", "status"):
                        if key in result:
                            attributes[key] = result[key]
                    for key in ("hits", "nodes", "edges", "reads", "frontier"):
                        if isinstance(result.get(key), list):
                            attributes[key + "_count"] = len(result[key])
                    if "estimated_tokens" in result.get("budget", {}):
                        attributes["packet_estimated_tokens"] = result["budget"]["estimated_tokens"]
                return result

        return wrapped

    return decorate


class Accumulated:
    """Accumulate per-file work without producing millions of trace records."""

    def __init__(self, config):
        self.config, self.totals = config, {}

    @contextlib.contextmanager
    def measure(self, step):
        if not self.config.metrics_enabled:
            yield
            return
        started = time.perf_counter_ns()
        entry = self.totals.setdefault(step, {"calls": 0, "duration_ms": 0.0, "errors": 0})
        try:
            yield
        except BaseException:
            entry["errors"] += 1
            raise
        finally:
            entry["calls"] += 1
            entry["duration_ms"] += (time.perf_counter_ns() - started) / 1e6

    def flush(self):
        for step, values in self.totals.items():
            with span(self.config, step, measurement="accumulated_work_intervals") as attributes:
                attributes.update(values)
        self.totals.clear()


def report(config):
    from .usage import usage_summary

    path = metrics_root(config) / "steps.jsonl"
    groups = {}
    packet_estimates = {
        "generated_packets": 0,
        "estimated_tokens": 0,
        "is_model_usage": False,
        "estimator": "UTF-8 JSON bytes / 3",
    }
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_SH)
            for line in stream:
                try:
                    item = json.loads(line)
                except ValueError as exc:
                    raise AgentError(
                        "invalid_metrics", "Incomplete or invalid step record"
                    ) from exc
                if item.get("experiment_id") != config.experiment_id:
                    raise AgentError(
                        "metrics_experiment_mismatch",
                        "Runtime contains another experiment's metrics",
                    )
                key = (item["step"], item.get("case_id"), item.get("stage"), item["measurement"])
                group = groups.setdefault(
                    key,
                    {
                        "step": key[0],
                        "case_id": key[1],
                        "stage": key[2],
                        "measurement": key[3],
                        "invocations": 0,
                        "errors": 0,
                        "duration_ms": 0.0,
                    },
                )
                group["invocations"] += 1
                if item["measurement"] == "accumulated_work_intervals":
                    group["duration_ms"] += item["attributes"]["duration_ms"]
                    group["errors"] += item["attributes"]["errors"]
                    group["work_items"] = group.get("work_items", 0) + item["attributes"]["calls"]
                else:
                    group["duration_ms"] += item["duration_ms"]
                    group["errors"] += item["status"] != "ok"
                if (
                    item["step"] == "context.collect"
                    and "packet_estimated_tokens" in item["attributes"]
                ):
                    packet_estimates["generated_packets"] += 1
                    packet_estimates["estimated_tokens"] += item["attributes"][
                        "packet_estimated_tokens"
                    ]
    runs = []
    for path in sorted((metrics_root(config) / "stages").glob("*/stage.json")):
        item = read_json(path)
        runs.append(
            {
                key: item.get(key)
                for key in (
                    "run_id",
                    "stage",
                    "case_id",
                    "status",
                    "started_at",
                    "ended_at",
                    "usage",
                    "error_code",
                )
            }
            | {"path": str(path.parent)}
        )
    return {
        "schema": "lrta.metrics-report/v1",
        "experiment_id": config.experiment_id,
        "steps": list(groups.values()),
        "model_usage": usage_summary(config),
        "model_runs": runs,
        "packet_estimates": packet_estimates,
        "notes": [
            "Step wall times include nested work; do not sum parent and child rows.",
            "CodeSearch progress timings are observed log boundaries, not function-level CPU time.",
            "Accumulated intervals are summed per-file work, not end-to-end wall time.",
            "Model usage is provider-reported, deduplicated by session and message ID, not a bill.",
            "No model records means unavailable, never zero tokens.",
            "Usage coverage is limited to imported records; import separate subagent logs when present.",
        ],
    }

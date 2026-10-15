import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from large_repo_test_agent.backends import codesearch
from large_repo_test_agent.stage_runner import execution, run_stage
from large_repo_test_agent.util import AgentError, atomic_json, atomic_text, read_json


@pytest.fixture
def measured(config):
    config.metrics_enabled = True
    config.experiment_id = "concurrency"
    return config


def test_global_model_slots_cap_overlapping_processes_at_four(measured, tmp_path):
    source = tmp_path / "input.json"
    atomic_json(source, {})
    command = [
        sys.executable,
        "-c",
        (
            "import json,os,time; "
            "print(json.dumps({'type':'marker','kind':'start','at':time.monotonic(),'pid':os.getpid()}),flush=True); "
            "time.sleep(0.25); "
            "print(json.dumps({'type':'marker','kind':'end','at':time.monotonic(),'pid':os.getpid()}),flush=True)"
        ),
    ]

    def run(number):
        return run_stage(measured, "binding", str(number), command, inputs=[source], timeout=10)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run, range(8)))
    events = []
    for result in results:
        rows = [
            json.loads(line)
            for line in (Path(result["path"]) / "stdout.jsonl").read_text().splitlines()
        ]
        events.extend((row["at"], 1 if row["kind"] == "start" else -1) for row in rows)
    active = peak = 0
    for _, delta in sorted(events):
        active += delta
        peak = max(peak, active)
    assert active == 0 and peak == 4
    assert len(results) == 8 and all(row["status"] == "completed" for row in results)
    assert sum(row["slot_wait_seconds"] > 0.15 for row in results) >= 4


def test_controller_cancellation_reaps_model_process(measured, tmp_path):
    source, pid_path = tmp_path / "input.json", tmp_path / "child.pid"
    atomic_json(source, {})
    cancel = threading.Event()
    command = [
        sys.executable,
        "-c",
        "import os,sys,time; from pathlib import Path; Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(30)",
        str(pid_path),
    ]

    def run():
        with execution(cancel=cancel):
            return run_stage(measured, "binding", "cancelled", command, inputs=[source])

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(run)
        try:
            deadline = time.monotonic() + 5
            while not pid_path.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert pid_path.exists()
        finally:
            cancel.set()
        with pytest.raises(AgentError):
            future.result(timeout=5)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_path.read_text()), 0)
    stage = read_json(next((measured.runtime_dir / "metrics/stages").glob("*/stage.json")))
    assert stage["status"] == "failed" and stage["error_code"] == "model_cancelled"


def test_codesearch_clients_wait_for_short_retrieval_lock(measured, tmp_path, monkeypatch):
    index = tmp_path / "index"
    atomic_json(index / "meta.json", {})
    measured.codesearch_command = ["synthetic-no-execution"]
    binding = {"source_commit": "fixture"}
    monkeypatch.setattr(codesearch, "binding_for", lambda repo: (index, binding))
    lock, barrier = threading.Lock(), threading.Barrier(4)
    active = peak = 0

    class Client:
        def __init__(self, *args):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.03)

        def call(self, tool, arguments):
            return [{"name": "fixture", "lastCommit": "fixture"}]

        def close(self):
            nonlocal active
            with lock:
                active -= 1

    monkeypatch.setattr(codesearch, "ToolClient", Client)

    def run(number):
        barrier.wait(timeout=5)
        repo = SimpleNamespace(config=measured, snapshot="fixture")
        backend = codesearch.CodeSearchBackend(repo)
        try:
            assert backend.name == "fixture"
        finally:
            backend.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(run, range(4)))
    assert peak == 1 and active == 0


def test_usage_concurrent_imports_deduplicate_requests(measured, tmp_path):
    from large_repo_test_agent.usage import import_usage, usage_summary

    paths = []
    for i in range(4):
        path = tmp_path / f"usage-{i}.jsonl"
        atomic_text(
            path,
            json.dumps(
                {
                    "type": "assistant",
                    "session_id": f"session-{i}",
                    "message": {
                        "id": "one",
                        "model": "fixture-model",
                        "usage": {"input_tokens": 10, "output_tokens": 3},
                    },
                }
            )
            + "\n",
        )
        paths.append(path)

    def run(i):
        return import_usage(measured, paths[i % 4], "binding", f"case-{i % 4}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(run, range(16)))
    summary = usage_summary(measured)
    assert summary["requests"] == 4
    assert sum(group["reported_totals"]["input_tokens"] for group in summary["steps"]) == 40

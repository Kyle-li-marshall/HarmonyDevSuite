"""Synthetic host for process-level tests; never invokes a provider."""

import json
import os
import sys
import time
import uuid
from pathlib import Path

from large_repo_test_agent.config import load_config
from large_repo_test_agent.evidence import service
from large_repo_test_agent.integrations import a2h, a2h_decisions
from large_repo_test_agent.util import atomic_json, file_lock, read_json


def full_updates(config, root, task_id):
    state = a2h_decisions.load_state(root)
    with service.Task(config, task_id) as task:
        source = next(iter(task.evidence().values()))
    citation = {
        "aspect": "action",
        "claim": "Synthetic citation, not a semantic judgment",
        "evidence_id": source["evidence_id"],
        "start_line": source["start_line"],
        "end_line": source["end_line"],
    }
    updates = []
    for requirement in state["requirements"]:
        update = {
            "requirement_id": requirement["id"],
            "parts": [
                {
                    "part_id": "whole",
                    "description": requirement["description"],
                    "status": "supported",
                    "scope": "source",
                    "reason": "Synthetic source inspected",
                    "citations": [citation],
                }
            ],
        }
        if requirement["source_ref"].startswith("/test_points/"):
            update["anchor"] = {
                "source_file": source["path"],
                "source_section": "method",
                "raw_identifier": source["uid"],
                "confidence": "high",
                "calibration_notes": "Synthetic source location",
                "call_chain": [
                    {"method": source["uid"], "file": source["path"], "line": source["start_line"]}
                ],
            }
        updates.append(update)
    return updates


def decision_payload(state, updates=None, *, finish=False, request_id="one"):
    result = {
        "schema": "lrta.a2h-finish/v1" if finish else "lrta.a2h-advance/v1",
        "request_id": request_id,
        "expected_revision": state["revision"],
        "updates": updates or [],
    }
    if not finish:
        result["explorations"] = []
        if {u["requirement_id"] for u in updates or []} == {r["id"] for r in state["requirements"]}:
            result["lock_plan"] = True
    return result


def process_event(config, case_id, kind):
    root = config.runtime_dir
    with file_lock(root / "fixture-processes.lock", wait=True):
        path = root / "fixture-processes.json"
        state = (
            read_json(path)
            if path.exists()
            else {"active": 0, "peak": 0, "started": [], "events": []}
        )
        state["active"] += 1 if kind == "start" else -1
        state["peak"] = max(state["peak"], state["active"])
        if kind == "start":
            state["started"].append(case_id)
        state["events"].append(
            {"case_id": case_id, "kind": kind, "at": time.monotonic(), "pid": os.getpid()}
        )
        atomic_json(path, state)


def fake_host():
    root = Path(sys.argv[sys.argv.index("--plugin-dir") + 1]).parent
    manifest = read_json(root / "manifest.json")
    config = load_config(Path(manifest["config_path"]))
    case_id, task_id = manifest["case_id"], manifest["task_id"]
    skills = [a2h.ADAPTER_SKILL, a2h.NATIVE_SKILL]
    session = uuid.uuid4().hex

    def emit(row):
        print(json.dumps({"session_id": session, **row}), flush=True)

    emit(
        {
            "type": "system",
            "subtype": "init",
            "permissionMode": "bypassPermissions"
            if "--dangerously-skip-permissions" in sys.argv
            else sys.argv[sys.argv.index("--permission-mode") + 1],
            "slash_commands": skills,
        }
    )
    emit(
        {
            "type": "assistant",
            "message": {
                "id": uuid.uuid4().hex,
                "model": "fixture-model",
                "usage": {
                    "input_tokens": 11,
                    "output_tokens": 7,
                    "cache_read_input_tokens": 0,
                    "cache_creation_input_tokens": 0,
                },
                "content": [
                    {"type": "tool_use", "id": str(i), "name": "Skill", "input": {"skill": name}}
                    for i, name in enumerate(skills)
                ],
            },
        }
    )
    emit(
        {
            "type": "user",
            "message": {
                "content": [
                    {"type": "tool_result", "tool_use_id": str(i), "is_error": False}
                    for i in range(len(skills))
                ]
            },
        }
    )
    process_event(config, case_id, "start")
    try:
        if "--fixture-barrier" in sys.argv:
            deadline = time.monotonic() + 15
            while len(read_json(config.runtime_dir / "fixture-processes.json")["started"]) < 4:
                if time.monotonic() > deadline:
                    raise RuntimeError("Four-worker barrier did not open")
                time.sleep(0.02)
        if case_id in ("CASE-002", "CASE-003", "CASE-004"):
            time.sleep(1.2)
        if case_id == os.environ.get("LRTA_FIXTURE_FAIL_CASE"):
            raise SystemExit(7)
        state = a2h_decisions.load_state(root)
        if state["status"] != "finished":
            a2h_decisions.submit(
                config,
                task_id,
                decision_payload(state, full_updates(config, root, task_id), request_id="support"),
            )
            a2h_decisions.submit(
                config,
                task_id,
                decision_payload(a2h_decisions.load_state(root), finish=True, request_id="finish"),
                finish=True,
            )
        emit({"type": "result", "subtype": "success", "is_error": False})
    finally:
        process_event(config, case_id, "stop")


if __name__ == "__main__":
    fake_host()

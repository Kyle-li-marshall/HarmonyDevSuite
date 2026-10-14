import copy
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from a2h_helpers import decision_payload, full_updates

from large_repo_test_agent.cli import execute, parser
from large_repo_test_agent.evidence import service
from large_repo_test_agent.integrations import (
    a2h,
    a2h_bundle,
    a2h_decisions,
)
from large_repo_test_agent.util import (
    AgentError,
    atomic_json,
    atomic_text,
    file_hash,
    read_json,
)

ROOT = Path(__file__).resolve().parents[2]


def model_log(
    path,
    *,
    permission="default",
    invoke=True,
    native_error=False,
    skills=None,
    agent=None,
):
    skills = skills or (a2h.ADAPTER_SKILL, a2h.NATIVE_SKILL)
    rows = [
        {
            "type": "system",
            "subtype": "init",
            "permissionMode": permission,
            "slash_commands": list(skills),
        }
    ]
    if invoke:
        for i, name in enumerate(skills):
            rows.extend(
                [
                    {
                        "type": "assistant",
                        "message": {
                            "content": [
                                {
                                    "type": "tool_use",
                                    "id": str(i),
                                    "name": "Skill",
                                    "input": {"skill": name},
                                }
                            ]
                        },
                    },
                    {
                        "type": "user",
                        "message": {
                            "content": [
                                {
                                    "type": "tool_result",
                                    "tool_use_id": str(i),
                                    "is_error": native_error and i == 1,
                                }
                            ]
                        },
                    },
                ]
            )
    else:
        rows.append({"type": "assistant", "message": {"content": f"I invoked {a2h.NATIVE_SKILL}"}})
    if agent:
        rows.extend(
            [
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "name": "Agent",
                                "id": "worker",
                                "input": {"subagent_type": agent},
                            }
                        ]
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "content": [
                            {"type": "tool_result", "tool_use_id": "worker", "is_error": False}
                        ]
                    },
                },
            ]
        )
    rows.append({"type": "result", "subtype": "success", "is_error": False})
    atomic_text(path, "".join(json.dumps(row) + "\n" for row in rows))
    return path


@pytest.fixture
def prepared(indexed, cases_path, tmp_path):
    indexed.metrics_enabled = True
    indexed.experiment_id = "adapter-fixture"
    indexed.require_source_checks = True
    config_path = tmp_path / "config.yaml"
    atomic_text(config_path, "# Fixture configuration identity\n")
    origin = a2h_bundle.BUNDLE / "skills/source-locator"
    result = a2h.prepare(indexed, config_path, cases_path, "PIN-001", "binding")
    return indexed, Path(result["path"]), origin


def draft(prepared, *, expected_supported=True):
    config, root, _ = prepared
    request = read_json(root / "request.json")
    service.create(config, request, "binding")
    job = service.next_packet(config, "binding")
    source = read_json(Path(job["context_path"]))["reads"][0]
    check = {
        "aspect": "action",
        "claim": "Fixture source action",
        "evidence_id": source["evidence_id"],
        "start_line": source["start_line"],
        "end_line": source["end_line"],
        "quote": source["text"].strip(),
    }
    updates = [
        {
            "requirement_id": item["id"],
            "status": "supported"
            if expected_supported or not item["id"].startswith("expected")
            else "missing_source",
            "reason": "Fixture source inspected",
            "evidence_ids": [source["evidence_id"]],
            "checks": [check],
        }
        for item in request["requirements"]
    ]
    service.submit(
        config,
        "binding",
        {
            "schema": "lrta.evidence-feedback/v1",
            "task_id": "binding",
            "delivery_id": job["delivery_id"],
            "outcome": "sufficient" if expected_supported else "partial",
            "updates": updates,
            "exploration": {},
        },
    )
    points = read_json(root / "case.json")["test_points"]
    document = {
        "schema": "lrta.a2h-case-bindings/v1",
        "task_id": "binding",
        "case_id": "PIN-001",
        "snapshot": service.status(config, "binding")["snapshot"],
        "bindings": [
            {
                "test_point_id": point["id"],
                "description": point["description"],
                "status": "complete",
                "parts": [
                    {
                        "description": point["description"],
                        "status": "supported",
                        "reason": "Fixture inspected",
                        "checks": [copy.deepcopy(check)],
                    }
                ],
                "anchor": {
                    "source_file": source["path"],
                    "source_section": "method",
                    "raw_identifier": source["uid"],
                    "confidence": "high",
                    "calibration_notes": "Fixture source citation",
                    "call_chain": [
                        {
                            "method": source["uid"],
                            "file": source["path"],
                            "line": source["start_line"],
                        }
                    ],
                },
                "unresolved_parts": [],
            }
            for point in points
        ],
    }
    atomic_json(root / "bindings.draft.json", document)
    return document


def test_prepare_snapshots_real_inputs_without_creating_task(prepared, cases_doc):
    config, root, origin = prepared
    assert not service.task_path(config, "binding").exists()
    assert read_json(root / "case.json")["source"] == cases_doc["cases"][0]
    assert read_json(root / "feature_scope.json")["official_stage1_catalog"] is False
    assert file_hash(root / "plugin/skills/source-locator/SKILL.md") == file_hash(
        origin / "SKILL.md"
    )
    manifest = read_json(root / "manifest.json")
    assert manifest["native_skill_origin"] == str(origin)
    assert Path(manifest["evidence_protocol"]).is_file()


def test_prepare_loads_binding_resources_outside_source_checkout(
    indexed, cases_path, tmp_path, monkeypatch
):
    working = tmp_path / "caller"
    working.mkdir()
    config_path = tmp_path / "config.yaml"
    atomic_text(config_path, "# Configuration identity\n")
    monkeypatch.chdir(working)
    result = a2h.prepare(indexed, config_path, cases_path, "PIN-001", "external-cwd")
    root = Path(result["path"])
    assert {p.name for p in (root / "plugin/skills").iterdir()} == {
        "a2h-case-binding",
        "source-locator",
    }
    assert not (root / "plugin/agents").exists()
    assert (root / "plugin/skills/a2h-case-binding/references/evidence_contract.md").is_file()
    assert read_json(root / "manifest.json")["execution_cwd"] == str(root)


def test_command_loads_plugin_and_only_explicit_full_permissions(prepared):
    config, root, _ = prepared
    argv = a2h.command(config, "binding", "fixture-claude", "fixture-model")
    assert "--dangerously-skip-permissions" not in argv
    assert argv[argv.index("--permission-mode") + 1] == "default"
    assert argv[argv.index("--plugin-dir") + 1] == str(root / "plugin")
    assert a2h.NATIVE_SKILL in argv[argv.index("-p") + 1]
    full = a2h.command(config, "binding", permission_mode="bypassPermissions")
    assert "--dangerously-skip-permissions" in full
    assert "--model" not in full
    assert full[0] == "claude"


@pytest.mark.parametrize("permission", ["default", "acceptEdits", "dontAsk", "bypassPermissions"])
def test_session_accepts_only_the_requested_permission_mode(tmp_path, permission):
    path = model_log(tmp_path / "stream.jsonl", permission=permission)
    assert a2h.session_proof(path, permission_mode=permission)["permission_mode"] == permission
    other = "default" if permission != "default" else "bypassPermissions"
    with pytest.raises(AgentError, match="permission mode differs"):
        a2h.session_proof(path, permission_mode=other)


@pytest.mark.parametrize(
    "options,code",
    [
        ({"permission": "auto"}, "a2h_permissions"),
        ({"invoke": False}, "a2h_skill_not_invoked"),
        ({"native_error": True}, "a2h_skill_not_invoked"),
    ],
)
def test_session_requires_successful_tool_calls_and_permission(tmp_path, options, code):
    with pytest.raises(AgentError) as exc:
        a2h.session_proof(model_log(tmp_path / "stream.jsonl", **options))
    assert exc.value.code == code


def test_native_skill_snapshot_changes_are_rejected(prepared):
    config, root, _ = prepared
    atomic_text(root / "plugin/skills/source-locator/SKILL.md", "changed")
    with pytest.raises(AgentError) as exc:
        a2h.load_run(config, "binding")
    assert exc.value.code == "a2h_inputs_changed"


def test_bindings_require_real_citations_and_all_points(prepared):
    config, _, _ = prepared
    document = draft(prepared)
    assert a2h.validate_bindings(config, "binding", document)["complete"] == 2
    invalid = copy.deepcopy(document)
    invalid["bindings"][0]["parts"][0]["checks"][0]["quote"] = "Not present in saved source"
    with pytest.raises(AgentError) as exc:
        a2h.validate_bindings(config, "binding", invalid)
    assert exc.value.code == "invalid_source_check"
    document["bindings"].pop()
    with pytest.raises(AgentError) as exc:
        a2h.validate_bindings(config, "binding", document)
    assert exc.value.code == "a2h_point_coverage"


def test_complete_cannot_hide_an_unresolved_part(prepared):
    config, _, _ = prepared
    document = draft(prepared)
    binding = document["bindings"][0]
    binding["parts"].append(
        {
            "description": "Missing callback",
            "status": "missing_source",
            "reason": "Not read",
            "checks": [],
        }
    )
    with pytest.raises(AgentError) as exc:
        a2h.validate_bindings(config, "binding", document)
    assert exc.value.code == "a2h_incomplete_binding"
    binding.update(status="partial", unresolved_parts=["Missing callback"])
    result = a2h.validate_bindings(config, "binding", document)
    assert result["complete"] == result["partial"] == 1
    assert result["semantic_correctness_verified"] is False


def test_uncited_native_call_chain_is_rejected(prepared):
    config, _, _ = prepared
    document = draft(prepared)
    document["bindings"][0]["anchor"]["call_chain"][0]["line"] = 99999
    with pytest.raises(AgentError) as exc:
        a2h.validate_bindings(config, "binding", document)
    assert exc.value.code == "a2h_uncited_anchor"


def test_required_expected_result_cannot_be_dropped(prepared):
    config, _, _ = prepared
    document = draft(prepared, expected_supported=False)
    with pytest.raises(AgentError) as exc:
        a2h.validate_bindings(config, "binding", document)
    assert exc.value.code == "a2h_incomplete_binding"


@pytest.mark.parametrize("pre_retrieve", [False, True])
def test_single_case_run_records_timing_and_native_ledger_calls(
    prepared, monkeypatch, pre_retrieve
):
    config, root, _ = prepared
    if pre_retrieve:
        a2h.retrieve(config, "binding")
    calls = []
    original_run = a2h.subprocess.run

    def stage(config, stage_name, case_id, argv, *, inputs, timeout, cwd):
        assert stage_name == "binding" and case_id == "PIN-001" and timeout is None
        assert "--dangerously-skip-permissions" not in argv
        assert cwd == root
        assert root / "manifest.json" in inputs
        a2h_decisions.submit(
            config,
            "binding",
            decision_payload(a2h_decisions.load_state(root), full_updates(config, root, "binding")),
        )
        logs = root / "fake-model-stage"
        model_log(logs / "stdout.jsonl")
        return {"path": str(logs)}

    def native(argv, **kwargs):
        if "--index-file" not in argv:
            return original_run(argv, **kwargs)
        calls.append(argv)
        index = Path(argv[argv.index("--index-file") + 1])
        if argv[2] == "ledger-init":
            atomic_json(index, {"anchors": {}, "unmatched_paths": []})
        elif argv[2] == "batch-append":
            anchors = read_json(Path(argv[argv.index("--anchors-file") + 1]))
            atomic_json(
                index,
                {"anchors": {item["leaf_path"]: item for item in anchors}, "unmatched_paths": []},
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(a2h, "run_stage", stage)
    monkeypatch.setattr(a2h.subprocess, "run", native)
    elsewhere = root.parent / "caller"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    result = a2h.run(config, "binding")
    assert [argv[2] for argv in calls] == ["ledger-init", "batch-append"]
    assert all(
        argv[1] == str(root / "plugin/skills/source-locator/scripts/source_locator.py")
        for argv in calls
    )
    assert result["skills_invoked"] == sorted((a2h.NATIVE_SKILL, a2h.ADAPTER_SKILL))
    assert result["retrieval_binding_seconds"] >= 0
    assert result["initial_retrieval_seconds"] >= 0
    assert result["binding_with_gap_retrieval_seconds"] >= 0
    assert result["initial_retrieval_prepared_before_attempt"] == pre_retrieve
    assert result["initial_retrieval_in_attempt_seconds"] == (
        0 if pre_retrieve else result["initial_retrieval_seconds"]
    )
    with service.Task(config, "binding") as task:
        assert task.state["rounds"] == 1
    assert result["complete"] == 2 and result["model_review"] == "not_run"
    assert read_json(root / "bindings.json") == read_json(root / "bindings.draft.json")
    assert read_json(root / "run.json")["status"] == "completed"
    with pytest.raises(AgentError) as exc:
        a2h.run(config, "binding")
    assert exc.value.code == "task_exists"


def test_adapter_schema_available_without_config():
    result = execute(parser().parse_args(["schema", "a2h-bindings"]))
    assert result["properties"]["schema"]["const"] == "lrta.a2h-case-bindings/v1"


def test_controller_continues_only_unfinished_case_and_keeps_session_history(prepared, monkeypatch):
    config, root, _ = prepared
    sessions = []

    def stage(config, stage_name, case_id, argv, *, inputs, timeout, cwd):
        updates = full_updates(config, root, "binding")
        if not sessions:
            updates[1]["parts"][0].update(status="missing_source", reason="Callback not read")
        a2h_decisions.submit(
            config,
            "binding",
            decision_payload(
                a2h_decisions.load_state(root), updates, request_id=f"support-{len(sessions)}"
            ),
        )
        logs = root / f"fake-session-{len(sessions)}"
        model_log(logs / "stdout.jsonl")
        sessions.append(str(logs))
        return {"path": str(logs)}

    monkeypatch.setattr(a2h, "run_stage", stage)
    result = a2h.run(config, "binding")
    assert result["complete"] == 2 and result["completion_required"] is True
    assert result["model_sessions"] == sessions and len(sessions) == 2
    assert result["continuation_count"] == 1
    assert result["model_review"] == "not_run"
    assert len(list((root / "attempts").glob("*.json"))) == 1


def test_no_progress_retains_live_evidence_and_can_resume(prepared, monkeypatch):
    config, root, _ = prepared
    calls = []

    def stage(config, stage_name, case_id, argv, *, inputs, timeout, cwd):
        updates = full_updates(config, root, "binding")
        updates[1]["parts"][0].update(
            status="missing_source", reason=f"Same missing callback, explanation {len(calls)}"
        )
        a2h_decisions.submit(
            config,
            "binding",
            decision_payload(
                a2h_decisions.load_state(root), updates, request_id=f"stuck-{len(calls)}"
            ),
        )
        logs = root / f"fake-stuck-{len(calls)}"
        model_log(logs / "stdout.jsonl")
        calls.append(logs)
        return {"path": str(logs)}

    monkeypatch.setattr(a2h, "run_stage", stage)
    with pytest.raises(AgentError) as exc:
        a2h.run(config, "binding")
    assert exc.value.code == "a2h_no_binding_progress"
    assert len(calls) == 1 + config.max_no_progress_rounds
    checkpoint = read_json(root / "checkpoint.json")
    assert checkpoint["ready"] is False and checkpoint["gaps"]
    assert a2h_decisions.load_state(root)["status"] == "active"
    assert not (root / "report.json").exists()
    with service.Task(config, "binding") as task:
        sources = set(task.evidence())

    def recover(config, stage_name, case_id, argv, *, inputs, timeout, cwd):
        a2h_decisions.submit(
            config,
            "binding",
            decision_payload(
                a2h_decisions.load_state(root),
                full_updates(config, root, "binding"),
                request_id="recover",
            ),
        )
        logs = root / "fake-recovered"
        model_log(logs / "stdout.jsonl")
        return {"path": str(logs)}

    monkeypatch.setattr(a2h, "run_stage", recover)
    result = a2h.run(config, "binding", resume=True)
    assert result["complete"] == 2 and result["resumed"] is True
    assert len(list((root / "attempts").glob("*.json"))) == 2
    with service.Task(config, "binding") as task:
        assert set(task.evidence()) == sources


def test_finalization_retry_archives_partial_native_output(prepared):
    config, root, _ = prepared
    draft(prepared)
    atomic_json(root / "source_locator/code_anchor_index.json", {"incomplete_attempt": True})
    result = a2h.finalize(config, "binding", model_log(root / "base-model.jsonl"))
    archived = list((root / "attempts").glob("native-*/code_anchor_index.json"))
    assert len(archived) == 1 and read_json(archived[0]) == {"incomplete_attempt": True}
    assert result["complete"] == 2
    assert read_json(root / "source_locator/code_anchor_index.json")["stats"]["total_leaves"] == 2


def test_pinned_bundle_is_complete_and_rejects_tampering(tmp_path):
    import shutil

    manifest = execute(parser().parse_args(["a2h", "capabilities"]))
    assert len(manifest["files"]) == 3 and not manifest["upstream_modified_files"]
    assert manifest["capabilities"] == ["source_anchoring"]
    target = tmp_path / "bundle"
    shutil.copytree(a2h_bundle.BUNDLE, target)
    atomic_text(target / "skills/source-locator/SKILL.md", "tampered")
    with pytest.raises(AgentError, match="Pinned upstream file differs"):
        a2h_bundle.verify_bundle(target)


@pytest.mark.skipif(shutil.which("claude") is None, reason="Claude Code is not installed")
def test_claude_discovers_binding_skills_without_model_request(tmp_path):
    plugin = a2h_bundle.plugin(tmp_path)
    command = [
        "claude",
        "--setting-sources",
        "",
        "--permission-mode",
        "default",
        "--plugin-dir",
        str(plugin),
        "--no-session-persistence",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "-p",
    ]
    environment = {
        **os.environ,
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:1",
        "ANTHROPIC_API_KEY": "lrta-offline-probe",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }
    for key in (
        "CLAUDE_CODE_SIMPLE",
        "CLAUDE_CODE_SAFE_MODE",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDECODE",
    ):
        environment.pop(key, None)
    request = {
        "type": "control_request",
        "request_id": "lrta-initialize-only",
        "request": {"subtype": "initialize"},
    }
    completed = subprocess.run(
        command,
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        timeout=20,
        cwd=tmp_path,
        env=environment,
    )
    assert completed.returncode == 0, completed.stderr
    responses = [json.loads(line) for line in completed.stdout.splitlines()]
    response = next(row["response"] for row in responses if row.get("type") == "control_response")
    assert response["subtype"] == "success"
    assert not any(item["name"].startswith("lrta-a2h:") for item in response["response"]["agents"])
    commands = {item["name"] for item in response["response"]["commands"]}
    assert {
        "lrta-a2h:source-locator",
        "lrta-a2h:a2h-case-binding",
    } <= commands

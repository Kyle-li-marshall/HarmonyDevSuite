#!/usr/bin/env python3
"""Runtime-neutral controller for the Android-to-KMP two-level migration loop."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.0"
SLICE_RESULT_SCHEMA_VERSION = "1.1"
MIGRATION_DIR = Path(".a2c/kmp-migration")
STATE_NAME = "execution_state.json"
WORK_PACKET_NAME = "work_packet.json"
LEDGER_NAME = "implementation_ledger.json"
FINAL_RESULT_NAME = "validation_result.json"

WORKFLOW_STATUSES = {
    "running",
    "yielded",
    "needs_replan",
    "waiting_external",
    "final_ready",
    "final_validating",
    "complete",
    "invalid",
}
SLICE_STATUSES = {
    "not_started",
    "ready",
    "in_progress",
    "validating",
    "implemented",
    "externally_blocked",
    "needs_replan",
}
EXTERNAL_BLOCKER_KINDS = {
    "missing_sdk",
    "missing_artifact",
    "missing_credentials",
    "missing_device",
    "unavailable_service",
    "other_external",
}
MIGRATION_KNOWLEDGE_TAGS = frozenset(
    {
        "flow-delivery",
        "coroutine-lifecycle",
        "retry-backpressure",
        "kmp-boundaries",
        "coroutine-test-determinism",
        "ui-screenshot-determinism",
        "rxjava-to-flow",
    }
)
EXECUTION_PHASES = frozenset({"compile", "package", "install", "runtime"})
PROOF_TYPES = frozenset({"behavior", "ui", "layout", "platform"})
UI_COVERAGE_LOG_PREFIX = "A2C_UI_COVERAGE "


class LoopError(RuntimeError):
    """A control-plane invariant failed."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise LoopError(f"missing JSON artifact: {path}") from exc
    except json.JSONDecodeError as exc:
        raise LoopError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise LoopError(f"JSON artifact must be an object: {path}")
    return value


def _write_json_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _run_artifact_validator(
    kind: str,
    artifact: Path,
    override: str | None,
) -> None:
    validator = (
        Path(override).expanduser().resolve()
        if override
        else Path(__file__).resolve().with_name("validate_migration_artifacts.py")
    )
    if not validator.is_file():
        raise LoopError(f"missing semantic artifact validator: {validator}")
    process = subprocess.run(
        [
            sys.executable or "python3",
            str(validator),
            "--kind",
            kind,
            str(artifact),
        ],
        cwd=str(artifact.parent),
        text=True,
        capture_output=True,
        check=False,
    )
    if process.returncode != 0:
        detail = (process.stdout + process.stderr).strip()
        raise LoopError(
            f"{kind} semantic validation failed with exit {process.returncode}: {detail}"
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_to_target(path: Path, target: Path) -> str:
    resolved = path.expanduser().resolve()
    try:
        return resolved.relative_to(target).as_posix()
    except ValueError as exc:
        raise LoopError(f"artifact must live under target root: {resolved}") from exc


def _emit(result: str, **fields: Any) -> None:
    payload = {"result": result, **fields}
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _require_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise LoopError(f"{name} must be a non-empty string")
    return value


def _require_string_list(value: Any, name: str, *, non_empty: bool = False) -> list[str]:
    if not isinstance(value, list):
        raise LoopError(f"{name} must be an array")
    if non_empty and not value:
        raise LoopError(f"{name} must be non-empty")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item:
            raise LoopError(f"{name}[{index}] must be a non-empty string")
        result.append(item)
    if len(result) != len(set(result)):
        raise LoopError(f"{name} contains duplicates")
    return result


def _contract_model(contract: dict[str, Any]) -> dict[str, Any]:
    slices = contract.get("slices")
    acceptances = contract.get("acceptanceItems")
    behaviors = contract.get("behaviorContracts", [])
    if not isinstance(slices, list) or not slices:
        raise LoopError("contract.slices must be a non-empty array")
    if not isinstance(acceptances, list) or not acceptances:
        raise LoopError("contract.acceptanceItems must be a non-empty array")

    slice_by_id: dict[str, dict[str, Any]] = {}
    acceptance_by_id: dict[str, dict[str, Any]] = {}
    owner_by_acceptance: dict[str, str] = {}
    behavior_by_id: dict[str, dict[str, Any]] = {}

    if not isinstance(behaviors, list):
        raise LoopError("contract.behaviorContracts must be an array")
    for index, item in enumerate(behaviors):
        if not isinstance(item, dict):
            raise LoopError(f"contract.behaviorContracts[{index}] must be an object")
        behavior_id = _require_string(
            item.get("id"), f"behaviorContracts[{index}].id"
        )
        if behavior_id in behavior_by_id:
            raise LoopError(f"duplicate behavior contract id: {behavior_id}")
        knowledge_tags = _require_string_list(
            item.get("knowledgeTags", []),
            f"behaviorContracts[{index}].knowledgeTags",
        )
        unsupported = sorted(set(knowledge_tags) - MIGRATION_KNOWLEDGE_TAGS)
        if unsupported:
            raise LoopError(
                f"behavior contract {behavior_id} has unsupported knowledge tags: "
                + ", ".join(unsupported)
            )
        normalized_behavior = dict(item)
        normalized_behavior["knowledgeTags"] = knowledge_tags
        behavior_by_id[behavior_id] = normalized_behavior

    for index, item in enumerate(acceptances):
        if not isinstance(item, dict):
            raise LoopError(f"contract.acceptanceItems[{index}] must be an object")
        acceptance_id = _require_string(item.get("id"), f"acceptanceItems[{index}].id")
        if acceptance_id in acceptance_by_id:
            raise LoopError(f"duplicate acceptance id: {acceptance_id}")
        acceptance_by_id[acceptance_id] = item

    for index, item in enumerate(slices):
        if not isinstance(item, dict):
            raise LoopError(f"contract.slices[{index}] must be an object")
        slice_id = _require_string(item.get("id"), f"slices[{index}].id")
        if slice_id in slice_by_id:
            raise LoopError(f"duplicate slice id: {slice_id}")
        depends_on = _require_string_list(
            item.get("dependsOn"), f"slices[{index}].dependsOn"
        )
        acceptance_ids = _require_string_list(
            item.get("acceptanceIds"),
            f"slices[{index}].acceptanceIds",
            non_empty=True,
        )
        if not isinstance(item.get("gates"), list) or not item["gates"]:
            raise LoopError(f"slices[{index}].gates must be a non-empty array")
        normalized = dict(item)
        normalized["dependsOn"] = depends_on
        normalized["acceptanceIds"] = acceptance_ids
        knowledge_tags = _require_string_list(
            item.get("knowledgeTags", []),
            f"slices[{index}].knowledgeTags",
        )
        unsupported = sorted(set(knowledge_tags) - MIGRATION_KNOWLEDGE_TAGS)
        if unsupported:
            raise LoopError(
                f"slice {slice_id} has unsupported knowledge tags: "
                + ", ".join(unsupported)
            )
        behavior_contract_ids = _require_string_list(
            item.get("behaviorContractIds", []),
            f"slices[{index}].behaviorContractIds",
        )
        for behavior_id in behavior_contract_ids:
            if behavior_id not in behavior_by_id:
                raise LoopError(
                    f"slice {slice_id} references missing behavior contract: {behavior_id}"
                )
        normalized["knowledgeTags"] = knowledge_tags
        normalized["behaviorContractIds"] = behavior_contract_ids
        slice_by_id[slice_id] = normalized
        for acceptance_id in acceptance_ids:
            if acceptance_id not in acceptance_by_id:
                raise LoopError(
                    f"slice {slice_id} references missing acceptance: {acceptance_id}"
                )
            if acceptance_id in owner_by_acceptance:
                raise LoopError(
                    f"acceptance {acceptance_id} has multiple owners: "
                    f"{owner_by_acceptance[acceptance_id]}, {slice_id}"
                )
            owner_by_acceptance[acceptance_id] = slice_id

    missing_owners = sorted(set(acceptance_by_id) - set(owner_by_acceptance))
    if missing_owners:
        raise LoopError(
            "acceptance items without a slice owner: " + ", ".join(missing_owners)
        )
    for slice_id, item in slice_by_id.items():
        for dependency in item["dependsOn"]:
            if dependency not in slice_by_id:
                raise LoopError(
                    f"slice {slice_id} depends on missing slice: {dependency}"
                )
            if dependency == slice_id:
                raise LoopError(f"slice {slice_id} cannot depend on itself")

    topology = contract.get("migrationTopology")
    if isinstance(topology, dict) and isinstance(topology.get("orderedSliceIds"), list):
        ordered = _require_string_list(
            topology["orderedSliceIds"],
            "migrationTopology.orderedSliceIds",
            non_empty=True,
        )
    else:
        ordered = [item["id"] for item in slices]
    if set(ordered) != set(slice_by_id):
        raise LoopError(
            "migrationTopology.orderedSliceIds must exactly match contract slice ids"
        )

    visited: set[str] = set()
    visiting: set[str] = set()

    def visit(slice_id: str) -> None:
        if slice_id in visiting:
            raise LoopError(f"slice dependency cycle includes: {slice_id}")
        if slice_id in visited:
            return
        visiting.add(slice_id)
        for dependency in slice_by_id[slice_id]["dependsOn"]:
            visit(dependency)
        visiting.remove(slice_id)
        visited.add(slice_id)

    for slice_id in ordered:
        visit(slice_id)

    ui_coverage_by_subject: dict[str, set[str]] = {}
    for acceptance in acceptances:
        if not isinstance(acceptance, dict):
            continue
        for subject in acceptance.get("subjectRefs", []):
            if not isinstance(subject, dict):
                continue
            subject_id = subject.get("id")
            subject_kind = subject.get("kind")
            if isinstance(subject_id, str) and isinstance(subject_kind, str):
                ui_coverage_by_subject.setdefault(subject_id, set()).add(
                    f"{subject_kind}:{subject_id}"
                )

    ui_contract = contract.get("uiContract")
    if isinstance(ui_contract, dict):
        def node_coverage(node: dict[str, Any]) -> set[str]:
            node_id = node.get("id")
            coverage: set[str] = set()
            if isinstance(node_id, str) and node_id:
                coverage.add(f"node:{node_id}")
            for child in node.get("children", []):
                if isinstance(child, dict):
                    coverage.update(node_coverage(child))
            if isinstance(node_id, str) and node_id:
                ui_coverage_by_subject[node_id] = set(coverage)
            return coverage

        for screen in ui_contract.get("screens", []):
            if not isinstance(screen, dict):
                continue
            screen_id = screen.get("id")
            screen_coverage: set[str] = set()
            if isinstance(screen_id, str) and screen_id:
                screen_coverage.add(f"screen:{screen_id}")
            root = screen.get("root")
            if isinstance(root, dict):
                screen_coverage.update(node_coverage(root))
            for attachment in screen.get("attachments", []):
                if not isinstance(attachment, dict):
                    continue
                attachment_id = attachment.get("id")
                attachment_coverage: set[str] = set()
                if isinstance(attachment_id, str) and attachment_id:
                    attachment_coverage.add(f"surface:{attachment_id}")
                attachment_root = attachment.get("root")
                if isinstance(attachment_root, dict):
                    attachment_coverage.update(node_coverage(attachment_root))
                if isinstance(attachment_id, str) and attachment_id:
                    ui_coverage_by_subject[attachment_id] = attachment_coverage
                screen_coverage.update(attachment_coverage)
            if isinstance(screen_id, str) and screen_id:
                ui_coverage_by_subject[screen_id] = screen_coverage

    return {
        "sliceById": slice_by_id,
        "acceptanceById": acceptance_by_id,
        "behaviorById": behavior_by_id,
        "ownerByAcceptance": owner_by_acceptance,
        "orderedSliceIds": ordered,
        "uiCoverageBySubject": ui_coverage_by_subject,
    }


def _state_map(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    items = state.get("sliceStates")
    if not isinstance(items, list):
        raise LoopError("execution_state.sliceStates must be an array")
    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise LoopError(f"execution_state.sliceStates[{index}] must be an object")
        slice_id = _require_string(item.get("sliceId"), f"sliceStates[{index}].sliceId")
        if slice_id in result:
            raise LoopError(f"duplicate slice state: {slice_id}")
        result[slice_id] = item
    return result


def _validate_external_blocker(
    blocker: Any,
    acceptance_ids: set[str],
    name: str,
) -> dict[str, Any]:
    if not isinstance(blocker, dict):
        raise LoopError(f"{name} must be an object")
    acceptance_id = _require_string(blocker.get("acceptanceId"), f"{name}.acceptanceId")
    if acceptance_id not in acceptance_ids:
        raise LoopError(f"{name}.acceptanceId is not owned by the active slice")
    kind = _require_string(blocker.get("kind"), f"{name}.kind")
    if kind not in EXTERNAL_BLOCKER_KINDS:
        raise LoopError(f"{name}.kind is not an allowed external blocker kind")
    _require_string(blocker.get("reason"), f"{name}.reason")
    _require_string_list(blocker.get("evidence"), f"{name}.evidence", non_empty=True)
    _require_string(blocker.get("unblockCondition"), f"{name}.unblockCondition")
    _require_string_list(
        blocker.get("resumeCommands"),
        f"{name}.resumeCommands",
        non_empty=True,
    )
    return blocker


def _validate_state(
    state: dict[str, Any],
    contract_path: Path,
    contract: dict[str, Any],
    model: dict[str, Any],
) -> None:
    if state.get("schemaVersion") != SCHEMA_VERSION:
        raise LoopError(f"execution_state.schemaVersion must be {SCHEMA_VERSION}")
    if state.get("contractSha256") != _sha256(contract_path):
        raise LoopError("contract hash changed; re-analysis or an audited contract revision is required")
    if not isinstance(state.get("revision"), int) or state["revision"] < 0:
        raise LoopError("execution_state.revision must be a non-negative integer")
    if state.get("workflowStatus") not in WORKFLOW_STATUSES:
        raise LoopError("execution_state.workflowStatus is invalid")
    active_slice = state.get("activeSliceId")
    if active_slice is not None and active_slice not in model["sliceById"]:
        raise LoopError(f"active slice is not in contract: {active_slice}")
    active_acceptances = _require_string_list(
        state.get("activeAcceptanceIds"),
        "execution_state.activeAcceptanceIds",
    )
    if active_slice is None and active_acceptances:
        raise LoopError("activeAcceptanceIds must be empty when activeSliceId is null")
    if active_slice is not None:
        owned = set(model["sliceById"][active_slice]["acceptanceIds"])
        if not set(active_acceptances).issubset(owned):
            raise LoopError("activeAcceptanceIds contains ids not owned by activeSliceId")
    if not isinstance(state.get("maxAttemptsPerFailure"), int):
        raise LoopError("maxAttemptsPerFailure must be an integer")
    if state["maxAttemptsPerFailure"] < 1:
        raise LoopError("maxAttemptsPerFailure must be at least 1")

    states = _state_map(state)
    if set(states) != set(model["sliceById"]):
        raise LoopError("execution_state slice ids must exactly match contract slice ids")
    active_count = 0
    for slice_id, item in states.items():
        status = item.get("status")
        if status not in SLICE_STATUSES:
            raise LoopError(f"invalid status for slice {slice_id}: {status}")
        if status in {"in_progress", "validating", "needs_replan"}:
            active_count += 1
            if active_slice != slice_id:
                raise LoopError(
                    f"slice {slice_id} is {status} but is not the active slice"
                )
        for field in ("attempts", "consecutiveFailureCount"):
            if not isinstance(item.get(field), int) or item[field] < 0:
                raise LoopError(f"slice {slice_id}.{field} must be non-negative")
        signature = item.get("lastFailureSignature")
        if signature is not None and not isinstance(signature, str):
            raise LoopError(f"slice {slice_id}.lastFailureSignature must be string or null")
        blockers = item.get("externalBlockers")
        if not isinstance(blockers, list):
            raise LoopError(f"slice {slice_id}.externalBlockers must be an array")
        for index, blocker in enumerate(blockers):
            _validate_external_blocker(
                blocker,
                set(model["sliceById"][slice_id]["acceptanceIds"]),
                f"sliceStates[{slice_id}].externalBlockers[{index}]",
            )
    if active_count > 1:
        raise LoopError("only one slice may be active")
    if active_slice is not None and active_count != 1:
        raise LoopError("activeSliceId requires one in_progress, validating or needs_replan slice")
    if not isinstance(state.get("reopenQueue"), list):
        raise LoopError("execution_state.reopenQueue must be an array")
    if not isinstance(state.get("replanHistory"), list):
        raise LoopError("execution_state.replanHistory must be an array")
    external_resume_history = state.get("externalResumeHistory", [])
    if not isinstance(external_resume_history, list):
        raise LoopError("execution_state.externalResumeHistory must be an array")
    for index, item in enumerate(external_resume_history):
        prefix = f"execution_state.externalResumeHistory[{index}]"
        if not isinstance(item, dict):
            raise LoopError(f"{prefix} must be an object")
        if item.get("scope") not in {"slice", "final"}:
            raise LoopError(f"{prefix}.scope must be slice or final")
        slice_id = item.get("sliceId")
        if slice_id is not None and slice_id not in model["sliceById"]:
            raise LoopError(f"{prefix}.sliceId is not in the contract")
        acceptance_ids = _require_string_list(
            item.get("acceptanceIds"),
            f"{prefix}.acceptanceIds",
            non_empty=True,
        )
        if not set(acceptance_ids).issubset(model["acceptanceById"]):
            raise LoopError(f"{prefix}.acceptanceIds contains unknown ids")
        _require_string_list(
            item.get("evidence"),
            f"{prefix}.evidence",
            non_empty=True,
        )
        _require_string(item.get("recordedAt"), f"{prefix}.recordedAt")
    _require_string(state.get("lastAction"), "execution_state.lastAction")
    _require_string(state.get("updatedAt"), "execution_state.updatedAt")
    _require_string(state.get("resumeCommand"), "execution_state.resumeCommand")


def _paths(target: Path) -> dict[str, Path]:
    migration_dir = target / MIGRATION_DIR
    return {
        "migrationDir": migration_dir,
        "state": migration_dir / STATE_NAME,
        "workPacket": migration_dir / WORK_PACKET_NAME,
        "ledger": migration_dir / LEDGER_NAME,
        "finalResult": migration_dir / FINAL_RESULT_NAME,
        "sliceResults": migration_dir / "slice-validation-results",
    }


def _load_context(target: Path) -> tuple[
    dict[str, Path],
    dict[str, Any],
    Path,
    dict[str, Any],
    dict[str, Any],
]:
    paths = _paths(target)
    state = _read_json(paths["state"])
    contract_ref = _require_string(state.get("contractRef"), "execution_state.contractRef")
    contract_path = (target / contract_ref).resolve()
    try:
        contract_path.relative_to(target)
    except ValueError as exc:
        raise LoopError("execution_state.contractRef escapes target root") from exc
    contract = _read_json(contract_path)
    model = _contract_model(contract)
    _validate_state(state, contract_path, contract, model)
    return paths, state, contract_path, contract, model


def _resume_command(target: Path) -> str:
    return " ".join(
        [
            shlex.quote(sys.executable or "python3"),
            shlex.quote(str(Path(__file__).resolve())),
            "--target",
            shlex.quote(str(target)),
            "resume",
        ]
    )


def _new_slice_state(slice_id: str) -> dict[str, Any]:
    return {
        "sliceId": slice_id,
        "status": "not_started",
        "attempts": 0,
        "consecutiveFailureCount": 0,
        "lastFailureSignature": None,
        "externalBlockers": [],
    }


def _mark_ready_states(
    state: dict[str, Any],
    model: dict[str, Any],
) -> None:
    states = _state_map(state)
    for slice_id in model["orderedSliceIds"]:
        item = states[slice_id]
        if item["status"] != "not_started":
            continue
        dependencies = model["sliceById"][slice_id]["dependsOn"]
        if all(states[dependency]["status"] == "implemented" for dependency in dependencies):
            item["status"] = "ready"


def _commands_from(value: Any) -> list[str]:
    commands: list[str] = []
    if isinstance(value, dict):
        command = value.get("command")
        if isinstance(command, str) and command:
            commands.append(command)
        for child in value.values():
            commands.extend(_commands_from(child))
    elif isinstance(value, list):
        for child in value:
            commands.extend(_commands_from(child))
    return commands


def _knowledge_refs_for_slice(
    slice_contract: dict[str, Any],
    model: dict[str, Any],
) -> list[dict[str, Any]]:
    reasons_by_tag: dict[str, set[str]] = {}
    slice_id = str(slice_contract["id"])
    for tag in slice_contract.get("knowledgeTags", []):
        reasons_by_tag.setdefault(tag, set()).add(f"slice:{slice_id}")
    for behavior_id in slice_contract.get("behaviorContractIds", []):
        behavior = model["behaviorById"][behavior_id]
        for tag in behavior.get("knowledgeTags", []):
            reasons_by_tag.setdefault(tag, set()).add(f"behavior:{behavior_id}")
    return [
        {
            "id": tag,
            "path": f"migration/{tag}.md",
            "reasonRefs": sorted(reasons),
        }
        for tag, reasons in sorted(reasons_by_tag.items())
    ]


def _required_checks_for_acceptances(
    acceptance_ids: list[str],
    model: dict[str, Any],
) -> list[dict[str, str]]:
    required: list[dict[str, str]] = []
    for acceptance_id in acceptance_ids:
        acceptance = model["acceptanceById"][acceptance_id]
        validation = acceptance.get("validation")
        if not isinstance(validation, list):
            raise LoopError(f"acceptance {acceptance_id}.validation must be an array")
        for index, check in enumerate(validation):
            prefix = f"acceptance {acceptance_id}.validation[{index}]"
            if not isinstance(check, dict):
                raise LoopError(f"{prefix} must be an object")
            check_id = _require_string(check.get("id"), f"{prefix}.id")
            kind = _require_string(check.get("kind"), f"{prefix}.kind")
            targets = _require_string_list(
                check.get("requiredTargets"),
                f"{prefix}.requiredTargets",
                non_empty=True,
            )
            for target in targets:
                required.append(
                    {
                        "acceptanceId": acceptance_id,
                        "acceptanceCheckId": check_id,
                        "kind": kind,
                        "target": target,
                    }
                )
    return required


def _build_work_packet(
    state: dict[str, Any],
    contract: dict[str, Any],
    model: dict[str, Any],
    *,
    phase: str,
) -> dict[str, Any]:
    slice_id = state.get("activeSliceId")
    if not isinstance(slice_id, str):
        raise LoopError("cannot build a work packet without an active slice")
    slice_contract = model["sliceById"][slice_id]
    acceptance_ids = state["activeAcceptanceIds"]
    acceptance_items = [
        model["acceptanceById"][acceptance_id]
        for acceptance_id in acceptance_ids
    ]
    commands = _commands_from(slice_contract.get("gates", []))
    commands.extend(_commands_from(acceptance_items))
    commands = list(dict.fromkeys(commands))
    return {
        "schemaVersion": SCHEMA_VERSION,
        "contractRef": state["contractRef"],
        "stateRevision": state["revision"],
        "sliceId": slice_id,
        "phase": phase,
        "acceptanceIds": acceptance_ids,
        "dependsOn": slice_contract["dependsOn"],
        "gateDefinitions": slice_contract.get("gates", []),
        "requiredCommands": commands,
        "requiredChecks": _required_checks_for_acceptances(acceptance_ids, model),
        "knowledgeRefs": _knowledge_refs_for_slice(slice_contract, model),
        "constraints": [
            "Mutate only the target KMP workspace and only for this slice.",
            "Do not advance, close, or reclassify another slice.",
            "Update ledger mappings only after production code and evidence exist.",
            "Request independent slice validation before any implemented transition.",
        ],
        "generatedAt": _utc_now(),
    }


def _validate_work_packet(
    document: dict[str, Any],
    state: dict[str, Any],
    model: dict[str, Any],
) -> None:
    required = {
        "schemaVersion",
        "contractRef",
        "stateRevision",
        "sliceId",
        "phase",
        "acceptanceIds",
        "dependsOn",
        "gateDefinitions",
        "requiredCommands",
        "constraints",
        "generatedAt",
    }
    allowed = {*required, "knowledgeRefs", "requiredChecks"}
    if not required.issubset(document) or not set(document).issubset(allowed):
        raise LoopError("work packet keys do not match schema 1.0")
    if document.get("schemaVersion") != SCHEMA_VERSION:
        raise LoopError(f"work packet schemaVersion must be {SCHEMA_VERSION}")
    if document.get("contractRef") != state["contractRef"]:
        raise LoopError("work packet contractRef does not match execution state")
    if document.get("stateRevision") != state["revision"]:
        raise LoopError("work packet is stale")
    slice_id = state.get("activeSliceId")
    if document.get("sliceId") != slice_id:
        raise LoopError("work packet does not target the active slice")
    if document.get("phase") not in {"implementation", "remediation"}:
        raise LoopError("work packet phase is invalid")
    acceptance_ids = _require_string_list(
        document.get("acceptanceIds"),
        "workPacket.acceptanceIds",
        non_empty=True,
    )
    if acceptance_ids != state["activeAcceptanceIds"]:
        raise LoopError("work packet acceptance ids do not match execution state")
    owned = set(model["sliceById"][slice_id]["acceptanceIds"])
    if not set(acceptance_ids).issubset(owned):
        raise LoopError("work packet contains acceptance ids outside the active slice")
    depends_on = _require_string_list(
        document.get("dependsOn"),
        "workPacket.dependsOn",
    )
    if depends_on != model["sliceById"][slice_id]["dependsOn"]:
        raise LoopError("work packet dependency ids do not match the contract")
    if not isinstance(document.get("gateDefinitions"), list):
        raise LoopError("workPacket.gateDefinitions must be an array")
    _require_string_list(
        document.get("requiredCommands"),
        "workPacket.requiredCommands",
    )
    required_checks = document.get("requiredChecks")
    if required_checks is not None:
        if not isinstance(required_checks, list):
            raise LoopError("workPacket.requiredChecks must be an array")
        expected_checks = _required_checks_for_acceptances(acceptance_ids, model)
        if required_checks != expected_checks:
            raise LoopError(
                "workPacket.requiredChecks does not match the contract check-target matrix"
            )
    knowledge_refs = document.get("knowledgeRefs", [])
    if not isinstance(knowledge_refs, list):
        raise LoopError("workPacket.knowledgeRefs must be an array")
    seen_knowledge: set[str] = set()
    for index, knowledge_ref in enumerate(knowledge_refs):
        prefix = f"workPacket.knowledgeRefs[{index}]"
        if not isinstance(knowledge_ref, dict):
            raise LoopError(f"{prefix} must be an object")
        if set(knowledge_ref) != {"id", "path", "reasonRefs"}:
            raise LoopError(f"{prefix} keys do not match the knowledge reference schema")
        tag = _require_string(knowledge_ref.get("id"), f"{prefix}.id")
        if tag not in MIGRATION_KNOWLEDGE_TAGS:
            raise LoopError(f"{prefix}.id is unsupported")
        if tag in seen_knowledge:
            raise LoopError(f"duplicate work packet knowledge id: {tag}")
        seen_knowledge.add(tag)
        expected_path = f"migration/{tag}.md"
        if knowledge_ref.get("path") != expected_path:
            raise LoopError(f"{prefix}.path must be {expected_path}")
        _require_string_list(
            knowledge_ref.get("reasonRefs"),
            f"{prefix}.reasonRefs",
            non_empty=True,
        )
    _require_string_list(
        document.get("constraints"),
        "workPacket.constraints",
        non_empty=True,
    )
    _require_string(document.get("generatedAt"), "workPacket.generatedAt")


def _save_state(
    paths: dict[str, Path],
    state: dict[str, Any],
    action: str,
) -> None:
    state["revision"] += 1
    state["updatedAt"] = _utc_now()
    state["lastAction"] = action
    _write_json_atomic(paths["state"], state)


def _activate_next(
    state: dict[str, Any],
    model: dict[str, Any],
) -> tuple[str, str | None]:
    if state.get("activeSliceId") is not None:
        raise LoopError("cannot activate another slice while one is active")
    _mark_ready_states(state, model)
    states = _state_map(state)
    for slice_id in model["orderedSliceIds"]:
        if states[slice_id]["status"] == "ready":
            states[slice_id]["status"] = "in_progress"
            state["activeSliceId"] = slice_id
            state["activeAcceptanceIds"] = list(
                model["sliceById"][slice_id]["acceptanceIds"]
            )
            state["workflowStatus"] = "running"
            return "WORK_READY", slice_id

    statuses = {item["status"] for item in states.values()}
    if statuses == {"implemented"}:
        state["workflowStatus"] = "final_ready"
        return "FINAL_READY", None
    if "needs_replan" in statuses:
        state["workflowStatus"] = "needs_replan"
        return "NEEDS_REPLAN", None
    if "externally_blocked" in statuses:
        state["workflowStatus"] = "waiting_external"
        return "WAITING_EXTERNAL", None
    state["workflowStatus"] = "invalid"
    return "INVALID_STATE", None


def _result_payload(
    paths: dict[str, Path],
    state: dict[str, Any],
    result: str,
    *,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "state": str(paths["state"]),
        "revision": state["revision"],
        "workflowStatus": state["workflowStatus"],
        "activeSliceId": state["activeSliceId"],
        "resumeCommand": state["resumeCommand"],
    }
    if result == "WORK_READY":
        payload["workPacket"] = str(paths["workPacket"])
    if extra:
        payload.update(extra)
    return payload


def _persist_transition(
    paths: dict[str, Path],
    state: dict[str, Any],
    contract: dict[str, Any],
    model: dict[str, Any],
    *,
    action: str,
    result: str,
    phase: str = "implementation",
    extra: dict[str, Any] | None = None,
) -> None:
    _save_state(paths, state, action)
    if result == "WORK_READY":
        packet = _build_work_packet(state, contract, model, phase=phase)
        _write_json_atomic(paths["workPacket"], packet)
    _emit(result, **_result_payload(paths, state, result, extra=extra))


def _ledger_entries(paths: dict[str, Path]) -> dict[str, dict[str, Any]]:
    ledger = _read_json(paths["ledger"])
    entries = ledger.get("entries")
    if not isinstance(entries, list):
        raise LoopError("implementation_ledger.entries must be an array")
    result: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise LoopError(f"implementation_ledger.entries[{index}] must be an object")
        acceptance_id = _require_string(
            entry.get("acceptanceId"),
            f"implementation_ledger.entries[{index}].acceptanceId",
        )
        if acceptance_id in result:
            raise LoopError(f"duplicate ledger acceptance entry: {acceptance_id}")
        result[acceptance_id] = entry
    return result


def _behavior_coverage_refs(behavior: dict[str, Any]) -> set[str]:
    refs = {"trigger", "execution"}
    for item in behavior.get("inputs", []):
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            refs.add(f"input:{item['name']}")
    for field, prefix in (
        ("callEdges", "callEdge"),
        ("dataFlows", "dataFlow"),
        ("outcomes", "outcome"),
    ):
        for item in behavior.get(field, []):
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                refs.add(f"{prefix}:{item['id']}")
    for outcome in behavior.get("outcomes", []):
        if not isinstance(outcome, dict):
            continue
        for effect in outcome.get("effects", []):
            if isinstance(effect, dict) and isinstance(effect.get("id"), str):
                refs.add(f"effect:{effect['id']}")
    return refs


def _observed_ui_coverage(log_path: Path, subject_id: str) -> set[str]:
    observed: set[str] = set()
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise LoopError(f"cannot read UI evidence log: {log_path}") from exc
    for line in lines:
        if not line.startswith(UI_COVERAGE_LOG_PREFIX):
            continue
        try:
            item = json.loads(line[len(UI_COVERAGE_LOG_PREFIX):])
        except json.JSONDecodeError as exc:
            raise LoopError(
                f"invalid {UI_COVERAGE_LOG_PREFIX.strip()} record in {log_path}"
            ) from exc
        if not isinstance(item, dict) or item.get("subjectId") != subject_id:
            continue
        observed.update(
            _require_string_list(
                item.get("coverageRefs"),
                f"UI coverage record for {subject_id}.coverageRefs",
                non_empty=True,
            )
        )
    return observed


def _required_proof_subjects(
    acceptance: dict[str, Any],
) -> set[tuple[str, str]]:
    required: set[tuple[str, str]] = set()
    acceptance_kind = acceptance.get("kind")
    subject_refs = acceptance.get("subjectRefs", [])
    if not isinstance(subject_refs, list):
        raise LoopError(f"acceptance {acceptance.get('id')}.subjectRefs must be an array")
    ui_subject_kinds = {
        "screen",
        "surface",
        "node",
        "state",
        "state_effect",
        "navigation",
    }
    for subject in subject_refs:
        if not isinstance(subject, dict):
            continue
        subject_kind = subject.get("kind")
        subject_id = subject.get("id")
        if not isinstance(subject_id, str) or not subject_id:
            continue
        if subject_kind == "behavior":
            required.add(("behavior", subject_id))
        elif subject_kind == "layout":
            required.add(("layout", subject_id))
        elif subject_kind == "platform":
            required.add(("platform", subject_id))
        elif acceptance_kind in {"ui", "navigation"} and subject_kind in ui_subject_kinds:
            required.add(("ui", subject_id))
    if acceptance_kind in {"ui", "navigation"}:
        for layout_id in acceptance.get("layoutContractIds", []):
            if isinstance(layout_id, str) and layout_id:
                required.add(("layout", layout_id))
    return required


def _validate_slice_result(
    result: dict[str, Any],
    state: dict[str, Any],
    model: dict[str, Any],
    artifact_root: Path,
) -> tuple[str, dict[str, dict[str, Any]], list[dict[str, Any]]]:
    if result.get("schemaVersion") != SLICE_RESULT_SCHEMA_VERSION:
        raise LoopError(
            f"slice result schemaVersion must be {SLICE_RESULT_SCHEMA_VERSION}; "
            "legacy evidence-only results must be rerun"
        )
    if result.get("contractRef") != state["contractRef"]:
        raise LoopError("slice result contractRef does not match execution state")
    if result.get("stateRevision") != state["revision"]:
        raise LoopError(
            "stale slice result: stateRevision does not match execution state"
        )
    slice_id = state.get("activeSliceId")
    if result.get("sliceId") != slice_id:
        raise LoopError("slice result does not target the active slice")
    verdict = result.get("verdict")
    if verdict not in {"APPROVE", "REJECT", "BLOCKED"}:
        raise LoopError("slice result verdict is invalid")
    expected = set(model["sliceById"][slice_id]["acceptanceIds"])

    checks_raw = result.get("checks")
    if not isinstance(checks_raw, list):
        raise LoopError("slice result checks must be an array")
    checks_by_id: dict[str, dict[str, Any]] = {}
    check_log_paths: dict[str, Path] = {}
    check_required_keys = {
        "id",
        "acceptanceIds",
        "acceptanceCheckIds",
        "kind",
        "command",
        "cwd",
        "target",
        "executionPhase",
        "executed",
        "exitCode",
        "logPath",
        "logSha256",
    }
    check_allowed_keys = {
        *check_required_keys,
        "behaviorContractIds",
        "layoutContractIds",
    }
    specs_by_acceptance: dict[str, dict[str, dict[str, Any]]] = {}
    for acceptance_id in expected:
        acceptance = model["acceptanceById"][acceptance_id]
        validation = acceptance.get("validation")
        if not isinstance(validation, list) or not validation:
            raise LoopError(f"acceptance {acceptance_id}.validation must be non-empty")
        specs: dict[str, dict[str, Any]] = {}
        for spec_index, spec in enumerate(validation):
            if not isinstance(spec, dict):
                raise LoopError(
                    f"acceptance {acceptance_id}.validation[{spec_index}] must be an object"
                )
            spec_id = _require_string(
                spec.get("id"),
                f"acceptance {acceptance_id}.validation[{spec_index}].id",
            )
            if spec_id in specs:
                raise LoopError(
                    f"acceptance {acceptance_id} has duplicate validation id {spec_id}"
                )
            specs[spec_id] = spec
        specs_by_acceptance[acceptance_id] = specs

    artifact_root = artifact_root.expanduser().resolve()
    for index, check in enumerate(checks_raw):
        prefix = f"checks[{index}]"
        if not isinstance(check, dict):
            raise LoopError(f"{prefix} must be an object")
        if not check_required_keys.issubset(check) or not set(check).issubset(
            check_allowed_keys
        ):
            raise LoopError(f"{prefix} keys do not match the normalized check schema")
        check_id = _require_string(check.get("id"), f"{prefix}.id")
        if check_id in checks_by_id:
            raise LoopError(f"duplicate slice check id: {check_id}")
        acceptance_ids = _require_string_list(
            check.get("acceptanceIds"),
            f"{prefix}.acceptanceIds",
            non_empty=True,
        )
        if not set(acceptance_ids).issubset(expected):
            raise LoopError(f"{prefix}.acceptanceIds contains ids outside the active slice")
        acceptance_check_ids = _require_string_list(
            check.get("acceptanceCheckIds"),
            f"{prefix}.acceptanceCheckIds",
            non_empty=True,
        )
        kind = _require_string(check.get("kind"), f"{prefix}.kind")
        target = _require_string(check.get("target"), f"{prefix}.target")
        for acceptance_id in acceptance_ids:
            matching_specs = [
                specs_by_acceptance[acceptance_id][spec_id]
                for spec_id in acceptance_check_ids
                if spec_id in specs_by_acceptance[acceptance_id]
            ]
            if not matching_specs:
                raise LoopError(
                    f"{prefix} does not name a contract check for {acceptance_id}"
                )
            if not any(
                spec.get("kind") == kind
                and target in spec.get("requiredTargets", [])
                for spec in matching_specs
            ):
                raise LoopError(
                    f"{prefix} kind/target does not match a contract check for "
                    f"{acceptance_id}"
                )
        _require_string(check.get("command"), f"{prefix}.command")
        _require_string(check.get("cwd"), f"{prefix}.cwd")
        if check.get("executionPhase") not in EXECUTION_PHASES:
            raise LoopError(f"{prefix}.executionPhase is invalid")
        executed = check.get("executed")
        if not isinstance(executed, bool):
            raise LoopError(f"{prefix}.executed must be boolean")
        exit_code = check.get("exitCode")
        if exit_code is not None and (
            not isinstance(exit_code, int) or isinstance(exit_code, bool)
        ):
            raise LoopError(f"{prefix}.exitCode must be integer or null")
        if executed and exit_code is None:
            raise LoopError(f"{prefix}.executed=true requires an exitCode")
        if not executed and exit_code is not None:
            raise LoopError(f"{prefix}.executed=false requires exitCode=null")
        for field in ("behaviorContractIds", "layoutContractIds"):
            if field in check:
                _require_string_list(check[field], f"{prefix}.{field}")
        log_ref = _require_string(check.get("logPath"), f"{prefix}.logPath")
        log_relative = Path(log_ref)
        if log_relative.is_absolute() or ".." in log_relative.parts:
            raise LoopError(f"{prefix}.logPath must stay under the migration artifact root")
        log_path = (artifact_root / log_relative).resolve()
        try:
            log_path.relative_to(artifact_root)
        except ValueError as exc:
            raise LoopError(
                f"{prefix}.logPath escapes the migration artifact root"
            ) from exc
        if not log_path.is_file():
            raise LoopError(f"{prefix}.logPath does not exist: {log_ref}")
        declared_hash = _require_string(
            check.get("logSha256"),
            f"{prefix}.logSha256",
        )
        if len(declared_hash) != 64 or any(
            char not in "0123456789abcdef" for char in declared_hash
        ):
            raise LoopError(f"{prefix}.logSha256 must be lowercase SHA-256")
        if _sha256(log_path) != declared_hash:
            raise LoopError(f"{prefix}.logSha256 does not match the raw log")
        checks_by_id[check_id] = check
        check_log_paths[check_id] = log_path

    acceptance_results = result.get("acceptanceResults")
    if not isinstance(acceptance_results, list):
        raise LoopError("slice result acceptanceResults must be an array")
    by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(acceptance_results):
        if not isinstance(item, dict):
            raise LoopError(f"acceptanceResults[{index}] must be an object")
        acceptance_id = _require_string(
            item.get("acceptanceId"),
            f"acceptanceResults[{index}].acceptanceId",
        )
        if acceptance_id in by_id:
            raise LoopError(f"duplicate slice acceptance result: {acceptance_id}")
        status = item.get("status")
        if status not in {"PASS", "FAIL", "BLOCKED"}:
            raise LoopError(f"invalid result status for {acceptance_id}")
        check_ids = _require_string_list(
            item.get("checkIds"),
            f"acceptanceResults[{index}].checkIds",
        )
        unknown_checks = sorted(set(check_ids) - set(checks_by_id))
        if unknown_checks:
            raise LoopError(
                f"acceptance {acceptance_id} references unknown checks: "
                + ", ".join(unknown_checks)
            )
        for check_id in check_ids:
            if acceptance_id not in checks_by_id[check_id]["acceptanceIds"]:
                raise LoopError(
                    f"check {check_id} is not scoped to acceptance {acceptance_id}"
                )
        if status in {"PASS", "FAIL"} and not check_ids:
            raise LoopError(f"{status} acceptance {acceptance_id} requires checkIds")
        successful = [
            check_id
            for check_id in check_ids
            if checks_by_id[check_id]["executed"]
            and checks_by_id[check_id]["exitCode"] == 0
        ]
        if status == "PASS" and len(successful) != len(check_ids):
            raise LoopError(
                f"PASS acceptance {acceptance_id} references an unsuccessful check"
            )
        if status == "FAIL" and len(successful) == len(check_ids):
            raise LoopError(
                f"FAIL acceptance {acceptance_id} requires a failed or unexecuted check"
            )
        if status == "PASS":
            for spec_id, spec in specs_by_acceptance[acceptance_id].items():
                spec_kind = spec.get("kind")
                targets = _require_string_list(
                    spec.get("requiredTargets"),
                    f"acceptance {acceptance_id}.validation[{spec_id}].requiredTargets",
                    non_empty=True,
                )
                for required_target in targets:
                    matrix_closed = any(
                        acceptance_id in checks_by_id[check_id]["acceptanceIds"]
                        and spec_id
                        in checks_by_id[check_id]["acceptanceCheckIds"]
                        and checks_by_id[check_id]["kind"] == spec_kind
                        and checks_by_id[check_id]["target"] == required_target
                        and checks_by_id[check_id]["executed"]
                        and checks_by_id[check_id]["exitCode"] == 0
                        for check_id in check_ids
                    )
                    if not matrix_closed:
                        raise LoopError(
                            f"PASS acceptance {acceptance_id} is missing successful "
                            f"check {spec_id} for target {required_target}"
                        )
        _require_string(
            item.get("responsibleLayer"),
            f"acceptanceResults[{index}].responsibleLayer",
        )
        _require_string_list(
            item.get("rerunCommands"),
            f"acceptanceResults[{index}].rerunCommands",
        )
        by_id[acceptance_id] = item

    if set(by_id) != expected:
        raise LoopError(
            "slice result acceptance ids must exactly match the active slice"
        )

    proofs_raw = result.get("proofs", [])
    if not isinstance(proofs_raw, list):
        raise LoopError("slice result proofs must be an array")
    proofs_by_subject: dict[tuple[str, str], dict[str, Any]] = {}
    allowed_proof_subjects: set[tuple[str, str]] = set()
    for acceptance_id in expected:
        allowed_proof_subjects.update(
            _required_proof_subjects(model["acceptanceById"][acceptance_id])
        )
    for index, proof in enumerate(proofs_raw):
        prefix = f"proofs[{index}]"
        if not isinstance(proof, dict):
            raise LoopError(f"{prefix} must be an object")
        if set(proof) != {"type", "subjectId", "coverageRefs", "checkIds"}:
            raise LoopError(f"{prefix} keys do not match the proof schema")
        proof_type = _require_string(proof.get("type"), f"{prefix}.type")
        if proof_type not in PROOF_TYPES:
            raise LoopError(f"{prefix}.type is unsupported")
        subject_id = _require_string(proof.get("subjectId"), f"{prefix}.subjectId")
        subject_key = (proof_type, subject_id)
        if subject_key not in allowed_proof_subjects:
            raise LoopError(f"{prefix} is not scoped to an active acceptance subject")
        if subject_key in proofs_by_subject:
            raise LoopError(
                f"duplicate {proof_type} proof for subject {subject_id}"
            )
        coverage_refs = set(
            _require_string_list(
                proof.get("coverageRefs"),
                f"{prefix}.coverageRefs",
                non_empty=True,
            )
        )
        proof_check_ids = _require_string_list(
            proof.get("checkIds"),
            f"{prefix}.checkIds",
            non_empty=True,
        )
        unknown_checks = sorted(set(proof_check_ids) - set(checks_by_id))
        if unknown_checks:
            raise LoopError(
                f"{prefix} references unknown checks: " + ", ".join(unknown_checks)
            )
        if any(
            not checks_by_id[check_id]["executed"]
            or checks_by_id[check_id]["exitCode"] != 0
            for check_id in proof_check_ids
        ):
            raise LoopError(f"{prefix} may reference only successful checks")
        if proof_type == "behavior":
            behavior = model["behaviorById"].get(subject_id)
            if behavior is None:
                raise LoopError(f"{prefix}.subjectId is not a behavior contract")
            required_coverage = _behavior_coverage_refs(behavior)
            unknown_coverage = coverage_refs - required_coverage
            missing_coverage = required_coverage - coverage_refs
            if unknown_coverage:
                raise LoopError(
                    f"{prefix}.coverageRefs contains unknown behavior refs: "
                    + ", ".join(sorted(unknown_coverage))
                )
            if missing_coverage:
                raise LoopError(
                    f"{prefix}.coverageRefs misses behavior refs: "
                    + ", ".join(sorted(missing_coverage))
                )
            if any(
                subject_id
                not in checks_by_id[check_id].get("behaviorContractIds", [])
                for check_id in proof_check_ids
            ):
                raise LoopError(
                    f"{prefix} checks must declare behaviorContractIds={subject_id}"
                )
        elif proof_type == "ui":
            required_coverage = model["uiCoverageBySubject"].get(subject_id)
            if not required_coverage:
                raise LoopError(
                    f"{prefix}.subjectId has no source-backed UI coverage model"
                )
            unknown_coverage = coverage_refs - required_coverage
            missing_coverage = required_coverage - coverage_refs
            if unknown_coverage:
                raise LoopError(
                    f"{prefix}.coverageRefs contains unknown UI refs: "
                    + ", ".join(sorted(unknown_coverage))
                )
            if missing_coverage:
                raise LoopError(
                    f"{prefix}.coverageRefs misses UI refs: "
                    + ", ".join(sorted(missing_coverage))
                )
            if any(
                checks_by_id[check_id].get("kind")
                not in {"ui-structure", "ui-runtime"}
                for check_id in proof_check_ids
            ):
                raise LoopError(
                    f"{prefix} must reference only ui-structure or ui-runtime checks"
                )
            observed_coverage: set[str] = set()
            for check_id in proof_check_ids:
                observed_coverage.update(
                    _observed_ui_coverage(
                        check_log_paths[check_id],
                        subject_id,
                    )
                )
            if observed_coverage != required_coverage:
                missing_observed = required_coverage - observed_coverage
                unknown_observed = observed_coverage - required_coverage
                details: list[str] = []
                if missing_observed:
                    details.append(
                        "missing " + ", ".join(sorted(missing_observed))
                    )
                if unknown_observed:
                    details.append(
                        "unknown " + ", ".join(sorted(unknown_observed))
                    )
                raise LoopError(
                    f"{prefix} UI evidence log does not close observed coverage: "
                    + "; ".join(details)
                )
        elif proof_type == "layout" and any(
            subject_id not in checks_by_id[check_id].get("layoutContractIds", [])
            for check_id in proof_check_ids
        ):
            raise LoopError(
                f"{prefix} checks must declare layoutContractIds={subject_id}"
            )
        proofs_by_subject[subject_key] = proof

    for acceptance_id, item in by_id.items():
        if item["status"] != "PASS":
            continue
        required_subjects = _required_proof_subjects(
            model["acceptanceById"][acceptance_id]
        )
        for proof_type, subject_id in required_subjects:
            proof = proofs_by_subject.get((proof_type, subject_id))
            if proof is None:
                raise LoopError(
                    f"PASS acceptance {acceptance_id} requires a scoped "
                    f"{proof_type} proof for {subject_id}"
                )
            if not any(
                check_id in item["checkIds"]
                and acceptance_id in checks_by_id[check_id]["acceptanceIds"]
                for check_id in proof["checkIds"]
            ):
                raise LoopError(
                    f"{proof_type} proof for {subject_id} has no check scoped to "
                    f"acceptance {acceptance_id}"
                )
            has_semantic_check = False
            for check_id in proof["checkIds"]:
                if check_id not in item["checkIds"]:
                    continue
                check = checks_by_id[check_id]
                for spec_id in check["acceptanceCheckIds"]:
                    spec = specs_by_acceptance[acceptance_id].get(spec_id)
                    if not isinstance(spec, dict):
                        continue
                    oracle = spec.get("oracle")
                    if (
                        isinstance(oracle, dict)
                        and oracle.get("type") != "exit_code"
                    ):
                        has_semantic_check = True
                        break
                if has_semantic_check:
                    break
            if not has_semantic_check:
                raise LoopError(
                    f"{proof_type} proof for {subject_id} must reference a "
                    "contract check with a semantic oracle"
                )

    statuses = {item["status"] for item in by_id.values()}
    derived = (
        "REJECT"
        if "FAIL" in statuses
        else "BLOCKED"
        if "BLOCKED" in statuses
        else "APPROVE"
    )
    if verdict != derived:
        raise LoopError(f"slice verdict {verdict} contradicts derived verdict {derived}")

    blockers_raw = result.get("externalBlockers")
    if not isinstance(blockers_raw, list):
        raise LoopError("slice result externalBlockers must be an array")
    blockers = [
        _validate_external_blocker(blocker, expected, f"externalBlockers[{index}]")
        for index, blocker in enumerate(blockers_raw)
    ]
    blocked_ids = {
        acceptance_id
        for acceptance_id, item in by_id.items()
        if item["status"] == "BLOCKED"
    }
    blocker_ids = {item["acceptanceId"] for item in blockers}
    if verdict == "BLOCKED" and blocker_ids != blocked_ids:
        raise LoopError(
            "externalBlockers must exactly cover BLOCKED acceptance results"
        )
    if verdict != "BLOCKED" and blockers:
        raise LoopError("externalBlockers are allowed only for a BLOCKED verdict")
    return verdict, by_id, blockers


def _failure_signature(
    result: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
) -> str:
    declared = result.get("failureSignature")
    if isinstance(declared, str) and declared:
        return declared
    basis = [
        {
            "acceptanceId": acceptance_id,
            "layer": item.get("responsibleLayer"),
            "rerunCommands": item.get("rerunCommands", []),
        }
        for acceptance_id, item in sorted(by_id.items())
        if item.get("status") == "FAIL"
    ]
    return hashlib.sha256(
        json.dumps(basis, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _validate_ledger_for_verdict(
    paths: dict[str, Path],
    by_id: dict[str, dict[str, Any]],
    verdict: str,
) -> None:
    entries = _ledger_entries(paths)
    missing = sorted(set(by_id) - set(entries))
    if missing:
        raise LoopError("ledger is missing active slice entries: " + ", ".join(missing))
    if verdict == "APPROVE":
        wrong = sorted(
            acceptance_id
            for acceptance_id in by_id
            if entries[acceptance_id].get("status") != "implemented"
        )
        if wrong:
            raise LoopError(
                "APPROVE requires implemented ledger entries: " + ", ".join(wrong)
            )
    elif verdict == "BLOCKED":
        wrong: list[str] = []
        for acceptance_id, result in by_id.items():
            expected = "implemented" if result["status"] == "PASS" else "blocked"
            if entries[acceptance_id].get("status") != expected:
                wrong.append(f"{acceptance_id}={expected}")
        if wrong:
            raise LoopError(
                "BLOCKED verdict contradicts ledger statuses: " + ", ".join(wrong)
            )


def _dependents(model: dict[str, Any], roots: set[str]) -> set[str]:
    result = set(roots)
    changed = True
    while changed:
        changed = False
        for slice_id, item in model["sliceById"].items():
            if slice_id in result:
                continue
            if set(item["dependsOn"]) & result:
                result.add(slice_id)
                changed = True
    return result


def command_init(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    paths = _paths(target)
    if paths["state"].exists() and not args.force:
        raise LoopError(
            f"execution state already exists: {paths['state']} (use --force to replace)"
        )
    contract_path = (
        Path(args.contract).expanduser().resolve()
        if args.contract
        else paths["migrationDir"] / "migration_contract.json"
    )
    contract = _read_json(contract_path)
    _run_artifact_validator("contract", contract_path, args.artifact_validator)
    model = _contract_model(contract)
    contract_ref = _relative_to_target(contract_path, target)
    state: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "contractRef": contract_ref,
        "contractSha256": _sha256(contract_path),
        "revision": 0,
        "workflowStatus": "running",
        "activeSliceId": None,
        "activeAcceptanceIds": [],
        "maxAttemptsPerFailure": args.max_attempts,
        "sliceStates": [
            _new_slice_state(slice_id)
            for slice_id in model["orderedSliceIds"]
        ],
        "reopenQueue": [],
        "replanHistory": [],
        "externalResumeHistory": [],
        "lastAction": "init",
        "updatedAt": _utc_now(),
        "resumeCommand": _resume_command(target),
    }
    result, _ = _activate_next(state, model)
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action="init",
        result=result,
    )


def command_resume(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    workflow_status = state["workflowStatus"]
    active_slice = state["activeSliceId"]
    states = _state_map(state)

    if workflow_status == "complete":
        _emit("COMPLETE", **_result_payload(paths, state, "COMPLETE"))
        return
    if workflow_status == "waiting_external":
        _emit(
            "WAITING_EXTERNAL",
            **_result_payload(paths, state, "WAITING_EXTERNAL"),
        )
        return
    if workflow_status == "final_ready":
        _emit("FINAL_READY", **_result_payload(paths, state, "FINAL_READY"))
        return
    if workflow_status == "final_validating":
        _emit(
            "FINAL_VALIDATION_REQUIRED",
            **_result_payload(
                paths,
                state,
                "FINAL_VALIDATION_REQUIRED",
                extra={"resultPath": str(paths["finalResult"])},
            ),
        )
        return
    if workflow_status == "needs_replan":
        _emit("NEEDS_REPLAN", **_result_payload(paths, state, "NEEDS_REPLAN"))
        return
    if workflow_status == "invalid":
        _emit("INVALID_STATE", **_result_payload(paths, state, "INVALID_STATE"))
        return
    if active_slice is not None:
        active_status = states[active_slice]["status"]
        if active_status == "validating":
            result_path = (
                paths["sliceResults"]
                / f"{active_slice}-r{state['revision']}.json"
            )
            _emit(
                "SLICE_VALIDATION_REQUIRED",
                **_result_payload(
                    paths,
                    state,
                    "SLICE_VALIDATION_REQUIRED",
                    extra={"resultPath": str(result_path)},
                ),
            )
            return
        if active_status in {"in_progress", "needs_replan"}:
            packet = _read_json(paths["workPacket"])
            _validate_work_packet(packet, state, model)
            if workflow_status == "yielded":
                state["workflowStatus"] = "running"
                _persist_transition(
                    paths,
                    state,
                    contract,
                    model,
                    action="resume_after_yield",
                    result="WORK_READY",
                    phase="remediation" if states[active_slice]["attempts"] else "implementation",
                )
                return
            _emit("WORK_READY", **_result_payload(paths, state, "WORK_READY"))
            return

    result, _ = _activate_next(state, model)
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action="resume_select_next",
        result=result,
    )


def command_request_validation(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    slice_id = state.get("activeSliceId")
    if not isinstance(slice_id, str):
        raise LoopError("no active slice to validate")
    slice_state = _state_map(state)[slice_id]
    if slice_state["status"] != "in_progress":
        raise LoopError("active slice must be in_progress before validation")
    packet = _read_json(paths["workPacket"])
    _validate_work_packet(packet, state, model)
    _run_artifact_validator("ledger", paths["ledger"], args.artifact_validator)
    entries = _ledger_entries(paths)
    missing = sorted(
        set(model["sliceById"][slice_id]["acceptanceIds"]) - set(entries)
    )
    if missing:
        raise LoopError(
            "ledger must contain every active slice acceptance before validation: "
            + ", ".join(missing)
        )
    slice_state["status"] = "validating"
    state["workflowStatus"] = "running"
    _save_state(paths, state, "request_slice_validation")
    result_path = paths["sliceResults"] / f"{slice_id}-r{state['revision']}.json"
    _emit(
        "SLICE_VALIDATION_REQUIRED",
        **_result_payload(
            paths,
            state,
            "SLICE_VALIDATION_REQUIRED",
            extra={"resultPath": str(result_path)},
        ),
    )


def command_verify_current(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    slice_id = state.get("activeSliceId")
    if not isinstance(slice_id, str):
        raise LoopError("no active slice to verify")
    slice_state = _state_map(state)[slice_id]
    if slice_state["status"] != "validating":
        raise LoopError("active slice must be validating")
    result_path = Path(args.result).expanduser().resolve()
    result_document = _read_json(result_path)
    verdict, by_id, blockers = _validate_slice_result(
        result_document,
        state,
        model,
        paths["migrationDir"],
    )
    _validate_ledger_for_verdict(paths, by_id, verdict)
    slice_state["attempts"] += 1

    if verdict == "APPROVE":
        slice_state["status"] = "implemented"
        slice_state["consecutiveFailureCount"] = 0
        slice_state["lastFailureSignature"] = None
        slice_state["externalBlockers"] = []
        state["activeSliceId"] = None
        state["activeAcceptanceIds"] = []
        state["reopenQueue"] = [
            item
            for item in state["reopenQueue"]
            if item.get("ownerSlice") != slice_id
        ]
        result_name, _ = _activate_next(state, model)
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action=f"slice_approved:{slice_id}",
            result=result_name,
        )
        return

    if verdict == "BLOCKED":
        slice_state["status"] = "externally_blocked"
        slice_state["externalBlockers"] = blockers
        slice_state["consecutiveFailureCount"] = 0
        slice_state["lastFailureSignature"] = None
        state["activeSliceId"] = None
        state["activeAcceptanceIds"] = []
        result_name, _ = _activate_next(state, model)
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action=f"slice_externally_blocked:{slice_id}",
            result=result_name,
            extra={"externalBlockers": blockers},
        )
        return

    signature = _failure_signature(result_document, by_id)
    if signature == slice_state["lastFailureSignature"]:
        slice_state["consecutiveFailureCount"] += 1
    else:
        slice_state["lastFailureSignature"] = signature
        slice_state["consecutiveFailureCount"] = 1
    failed_ids = [
        acceptance_id
        for acceptance_id, item in by_id.items()
        if item["status"] == "FAIL"
    ]
    state["activeAcceptanceIds"] = failed_ids
    state["reopenQueue"] = [
        {
            "acceptanceId": acceptance_id,
            "ownerSlice": slice_id,
            "reason": "slice validator rejected the acceptance",
        }
        for acceptance_id in failed_ids
    ]
    if slice_state["consecutiveFailureCount"] >= state["maxAttemptsPerFailure"]:
        slice_state["status"] = "needs_replan"
        state["workflowStatus"] = "needs_replan"
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action=f"slice_needs_replan:{slice_id}",
            result="NEEDS_REPLAN",
            extra={
                "failureSignature": signature,
                "failedAcceptanceIds": failed_ids,
            },
        )
        return

    slice_state["status"] = "in_progress"
    state["workflowStatus"] = "running"
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action=f"slice_rejected:{slice_id}",
        result="WORK_READY",
        phase="remediation",
        extra={
            "failureSignature": signature,
            "failedAcceptanceIds": failed_ids,
        },
    )


def command_replan(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    slice_id = state.get("activeSliceId")
    if not isinstance(slice_id, str):
        raise LoopError("no active slice to replan")
    slice_state = _state_map(state)[slice_id]
    if slice_state["status"] != "needs_replan":
        raise LoopError("active slice is not in needs_replan")
    strategy = _require_string(args.strategy, "strategy")
    state["replanHistory"].append(
        {
            "sliceId": slice_id,
            "strategy": strategy,
            "recordedAt": _utc_now(),
        }
    )
    slice_state["status"] = "in_progress"
    slice_state["consecutiveFailureCount"] = 0
    slice_state["lastFailureSignature"] = None
    state["workflowStatus"] = "running"
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action=f"slice_replanned:{slice_id}",
        result="WORK_READY",
        phase="remediation",
    )


def command_resume_external(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    if state["workflowStatus"] != "waiting_external":
        raise LoopError("resume-external requires workflowStatus waiting_external")
    if state.get("activeSliceId") is not None:
        raise LoopError("resume-external requires no active slice")
    evidence = _require_string_list(
        args.evidence,
        "resume-external.evidence",
        non_empty=True,
    )
    history = state.setdefault("externalResumeHistory", [])
    if not isinstance(history, list):
        raise LoopError("execution_state.externalResumeHistory must be an array")
    states = _state_map(state)

    if args.final:
        if any(item["status"] != "implemented" for item in states.values()):
            raise LoopError(
                "final external resume requires every slice to remain implemented"
            )
        blocked_acceptance_ids = [
            item.get("acceptanceId")
            for item in state["reopenQueue"]
            if isinstance(item, dict)
            and item.get("reason")
            == "final validation requires unavailable external evidence"
            and isinstance(item.get("acceptanceId"), str)
        ]
        if not blocked_acceptance_ids:
            raise LoopError("no final-validation external blockers are recorded")
        history.append(
            {
                "scope": "final",
                "sliceId": None,
                "acceptanceIds": blocked_acceptance_ids,
                "evidence": evidence,
                "recordedAt": _utc_now(),
            }
        )
        state["workflowStatus"] = "final_ready"
        state["reopenQueue"] = []
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action="external_prerequisite_resumed:final",
            result="FINAL_READY",
            extra={
                "resumedAcceptanceIds": blocked_acceptance_ids,
                "resumeEvidence": evidence,
            },
        )
        return

    slice_id = _require_string(args.slice, "resume-external.slice")
    if slice_id not in states:
        raise LoopError(f"resume-external slice is not in the contract: {slice_id}")
    slice_state = states[slice_id]
    if slice_state["status"] != "externally_blocked":
        raise LoopError(f"slice {slice_id} is not externally_blocked")
    dependencies = model["sliceById"][slice_id]["dependsOn"]
    if not all(states[dependency]["status"] == "implemented" for dependency in dependencies):
        raise LoopError(f"slice {slice_id} dependencies are no longer implemented")
    blocked_acceptance_ids = [
        blocker["acceptanceId"] for blocker in slice_state["externalBlockers"]
    ]
    if not blocked_acceptance_ids:
        raise LoopError(f"slice {slice_id} has no recorded external blockers")
    history.append(
        {
            "scope": "slice",
            "sliceId": slice_id,
            "acceptanceIds": blocked_acceptance_ids,
            "evidence": evidence,
            "recordedAt": _utc_now(),
        }
    )
    slice_state["status"] = "in_progress"
    slice_state["externalBlockers"] = []
    slice_state["consecutiveFailureCount"] = 0
    slice_state["lastFailureSignature"] = None
    state["workflowStatus"] = "running"
    state["activeSliceId"] = slice_id
    state["activeAcceptanceIds"] = blocked_acceptance_ids
    state["reopenQueue"] = [
        {
            "acceptanceId": acceptance_id,
            "ownerSlice": slice_id,
            "reason": "external prerequisite reported available; rerun implementation gates",
        }
        for acceptance_id in blocked_acceptance_ids
    ]
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action=f"external_prerequisite_resumed:{slice_id}",
        result="WORK_READY",
        phase="remediation",
        extra={
            "resumedAcceptanceIds": blocked_acceptance_ids,
            "resumeEvidence": evidence,
        },
    )


def command_yield(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    if state["workflowStatus"] in {"complete", "waiting_external", "invalid"}:
        raise LoopError(f"cannot yield workflow in {state['workflowStatus']}")
    reason = _require_string(args.reason, "reason")
    state["workflowStatus"] = "yielded"
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action=f"yield:{reason}",
        result="YIELDED",
    )


def _final_acceptance_results(
    document: dict[str, Any],
    model: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    results = document.get("acceptanceResults")
    if not isinstance(results, list):
        raise LoopError("validation_result.acceptanceResults must be an array")
    by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(results):
        if not isinstance(item, dict):
            raise LoopError(f"acceptanceResults[{index}] must be an object")
        acceptance_id = _require_string(
            item.get("acceptanceId"),
            f"acceptanceResults[{index}].acceptanceId",
        )
        if acceptance_id in by_id:
            raise LoopError(f"duplicate final acceptance result: {acceptance_id}")
        if item.get("status") not in {"PASS", "FAIL", "BLOCKED"}:
            raise LoopError(f"invalid final status for acceptance {acceptance_id}")
        owner = item.get("ownerSlice")
        if owner != model["ownerByAcceptance"].get(acceptance_id):
            raise LoopError(
                f"final ownerSlice mismatch for acceptance {acceptance_id}"
            )
        by_id[acceptance_id] = item
    if set(by_id) != set(model["acceptanceById"]):
        raise LoopError(
            "final acceptance results must exactly match contract acceptance ids"
        )
    return by_id


def command_can_finalize(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, _, model = _load_context(target)
    states = _state_map(state)
    non_implemented = [
        {"sliceId": slice_id, "status": states[slice_id]["status"]}
        for slice_id in model["orderedSliceIds"]
        if states[slice_id]["status"] != "implemented"
    ]
    if non_implemented:
        statuses = {item["status"] for item in non_implemented}
        result = "NOT_FINAL_READY"
        if (
            "externally_blocked" in statuses
            and not statuses.intersection(
                {"ready", "in_progress", "validating", "needs_replan"}
            )
        ):
            result = "WAITING_EXTERNAL"
        _emit(
            result,
            **_result_payload(
                paths,
                state,
                result,
                extra={"nonImplementedSlices": non_implemented},
            ),
        )
        return
    _emit("FINAL_READY", **_result_payload(paths, state, "FINAL_READY"))


def command_request_final_validation(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    states = _state_map(state)
    if state.get("activeSliceId") is not None:
        raise LoopError("cannot request final validation while a slice is active")
    if any(item["status"] != "implemented" for item in states.values()):
        raise LoopError("final validation requires every slice to be implemented")
    if state["workflowStatus"] not in {"final_ready", "yielded"}:
        raise LoopError(
            f"cannot request final validation from {state['workflowStatus']}"
        )
    state["workflowStatus"] = "final_validating"
    _persist_transition(
        paths,
        state,
        contract,
        model,
        action="request_final_validation",
        result="FINAL_VALIDATION_REQUIRED",
        extra={"resultPath": str(paths["finalResult"])},
    )


def command_apply_final(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, contract, model = _load_context(target)
    states = _state_map(state)
    if state["workflowStatus"] != "final_validating":
        raise LoopError(
            "apply-final-result requires a prior request-final-validation transition"
        )
    if any(item["status"] != "implemented" for item in states.values()):
        raise LoopError("final validation is allowed only after every slice is implemented")
    result_path = Path(args.result).expanduser().resolve()
    _run_artifact_validator("result", result_path, args.artifact_validator)
    document = _read_json(result_path)
    final_status = document.get("finalStatus")
    if final_status not in {"PASS", "PARTIAL", "FAIL", "BLOCKED"}:
        raise LoopError("validation_result.finalStatus is invalid")
    by_id = _final_acceptance_results(document, model)
    failed_ids = [
        acceptance_id
        for acceptance_id, item in by_id.items()
        if item["status"] == "FAIL"
    ]
    blocked_ids = [
        acceptance_id
        for acceptance_id, item in by_id.items()
        if item["status"] == "BLOCKED"
    ]

    if final_status == "PASS":
        if failed_ids or blocked_ids:
            raise LoopError("final PASS contradicts non-PASS acceptance results")
        state["workflowStatus"] = "complete"
        state["activeSliceId"] = None
        state["activeAcceptanceIds"] = []
        state["reopenQueue"] = []
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action="final_validation_passed",
            result="COMPLETE",
        )
        return

    if failed_ids:
        owner_slices = {
            model["ownerByAcceptance"][acceptance_id]
            for acceptance_id in failed_ids
        }
        invalidated = _dependents(model, owner_slices)
        for slice_id in invalidated:
            states[slice_id]["status"] = "not_started"
            states[slice_id]["externalBlockers"] = []
            states[slice_id]["consecutiveFailureCount"] = 0
            states[slice_id]["lastFailureSignature"] = None
        state["activeSliceId"] = None
        state["activeAcceptanceIds"] = []
        state["reopenQueue"] = [
            {
                "acceptanceId": acceptance_id,
                "ownerSlice": model["ownerByAcceptance"][acceptance_id],
                "reason": "final validator rejected the acceptance",
            }
            for acceptance_id in failed_ids
        ]
        result_name, active_slice = _activate_next(state, model)
        if result_name != "WORK_READY" or active_slice is None:
            raise LoopError("failed final acceptances could not reopen a ready owner slice")
        active_failed_ids = [
            acceptance_id
            for acceptance_id in failed_ids
            if model["ownerByAcceptance"][acceptance_id] == active_slice
        ]
        state["activeAcceptanceIds"] = active_failed_ids or list(
            model["sliceById"][active_slice]["acceptanceIds"]
        )
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action="final_validation_reopened_slices",
            result="WORK_READY",
            phase="remediation",
            extra={
                "failedAcceptanceIds": failed_ids,
                "invalidatedSliceIds": sorted(invalidated),
            },
        )
        return

    if blocked_ids:
        state["workflowStatus"] = "waiting_external"
        state["activeSliceId"] = None
        state["activeAcceptanceIds"] = []
        state["reopenQueue"] = [
            {
                "acceptanceId": acceptance_id,
                "ownerSlice": model["ownerByAcceptance"][acceptance_id],
                "reason": "final validation requires unavailable external evidence",
            }
            for acceptance_id in blocked_ids
        ]
        _persist_transition(
            paths,
            state,
            contract,
            model,
            action="final_validation_waiting_external",
            result="WAITING_EXTERNAL",
            extra={"blockedAcceptanceIds": blocked_ids},
        )
        return

    raise LoopError("non-PASS final result has no failed or blocked acceptance")


def command_status(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, _, _, model = _load_context(target)
    states = _state_map(state)
    counts: dict[str, int] = {}
    for item in states.values():
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    implemented_acceptances = sum(
        len(model["sliceById"][slice_id]["acceptanceIds"])
        for slice_id, item in states.items()
        if item["status"] == "implemented"
    )
    ledger = _read_json(paths["ledger"])
    mapping_counts: dict[str, dict[str, int]] = {}
    for collection in (
        "uiNodeMappings",
        "behaviorMappings",
        "layoutMappings",
        "platformImplementations",
    ):
        collection_counts = {
            status: 0
            for status in ("not_started", "partial", "blocked", "implemented")
        }
        mappings = ledger.get(collection, [])
        if isinstance(mappings, list):
            for mapping in mappings:
                if not isinstance(mapping, dict):
                    continue
                status = mapping.get("status")
                if isinstance(status, str):
                    collection_counts[status] = collection_counts.get(status, 0) + 1
        mapping_counts[collection] = collection_counts
    _emit(
        "STATUS",
        **_result_payload(
            paths,
            state,
            "STATUS",
            extra={
                "sliceCounts": counts,
                "sliceTotal": len(states),
                "implementedAcceptanceCount": implemented_acceptances,
                "acceptanceTotal": len(model["acceptanceById"]),
                "mappingCounts": mapping_counts,
                "reopenQueue": state["reopenQueue"],
            },
        ),
    )


def command_validate(args: argparse.Namespace) -> None:
    target = Path(args.target).expanduser().resolve()
    paths, state, contract_path, contract, model = _load_context(target)
    document_path = Path(args.path).expanduser().resolve() if args.path else None
    if args.kind == "state":
        _validate_state(state, contract_path, contract, model)
    elif args.kind == "work-packet":
        document = _read_json(document_path or paths["workPacket"])
        _validate_work_packet(document, state, model)
    else:
        if document_path is None:
            raise LoopError("--path is required for slice-result validation")
        document = _read_json(document_path)
        _validate_slice_result(document, state, model, paths["migrationDir"])
    _emit(
        "VALID",
        kind=args.kind,
        path=str(
            document_path
            or (paths["workPacket"] if args.kind == "work-packet" else paths["state"])
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Control the runtime-neutral Android-to-KMP migration loops."
    )
    parser.add_argument(
        "--target",
        default=".",
        help="Target KMP project root (default: current directory).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="Initialize durable execution state.")
    init.add_argument("--contract", help="Contract path; defaults under target .a2c.")
    init.add_argument("--max-attempts", type=int, default=3)
    init.add_argument(
        "--artifact-validator",
        help="Override the sibling semantic artifact validator path.",
    )
    init.add_argument("--force", action="store_true")
    init.set_defaults(handler=command_init)

    resume = subparsers.add_parser("resume", help="Resume or select the next action.")
    resume.set_defaults(handler=command_resume)

    request = subparsers.add_parser(
        "request-validation",
        help="Move the active slice from implementation to independent validation.",
    )
    request.add_argument(
        "--artifact-validator",
        help="Override the sibling semantic artifact validator path.",
    )
    request.set_defaults(handler=command_request_validation)

    verify = subparsers.add_parser(
        "verify-current",
        help="Apply an independent slice validation result.",
    )
    verify.add_argument("--result", required=True)
    verify.set_defaults(handler=command_verify_current)

    replan = subparsers.add_parser(
        "replan",
        help="Record a materially different strategy after the attempt cap.",
    )
    replan.add_argument("--strategy", required=True)
    replan.set_defaults(handler=command_replan)

    resume_external = subparsers.add_parser(
        "resume-external",
        help=(
            "Reopen one externally blocked slice or retry final validation after "
            "an external prerequisite becomes available."
        ),
    )
    resume_external_target = resume_external.add_mutually_exclusive_group(required=True)
    resume_external_target.add_argument("--slice")
    resume_external_target.add_argument("--final", action="store_true")
    resume_external.add_argument(
        "--evidence",
        action="append",
        required=True,
        help="Evidence that the external prerequisite changed; may be repeated.",
    )
    resume_external.set_defaults(handler=command_resume_external)

    yielded = subparsers.add_parser(
        "yield",
        help="Persist a non-terminal host interruption.",
    )
    yielded.add_argument("--reason", required=True)
    yielded.set_defaults(handler=command_yield)

    can_finalize = subparsers.add_parser(
        "can-finalize",
        help="Check whether full-project validation is allowed.",
    )
    can_finalize.set_defaults(handler=command_can_finalize)

    request_final = subparsers.add_parser(
        "request-final-validation",
        help="Persist the final_ready to final_validating transition.",
    )
    request_final.set_defaults(handler=command_request_final_validation)

    apply_final = subparsers.add_parser(
        "apply-final-result",
        help="Complete or reopen slices from final independent validation.",
    )
    apply_final.add_argument("--result", required=True)
    apply_final.add_argument(
        "--artifact-validator",
        help="Override the sibling semantic artifact validator path.",
    )
    apply_final.set_defaults(handler=command_apply_final)

    status = subparsers.add_parser("status", help="Print durable loop status.")
    status.set_defaults(handler=command_status)

    validate = subparsers.add_parser(
        "validate",
        help="Validate a control-plane artifact and its live revision.",
    )
    validate.add_argument(
        "--kind",
        choices=("state", "work-packet", "slice-result"),
        required=True,
    )
    validate.add_argument("--path")
    validate.set_defaults(handler=command_validate)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "max_attempts", 1) < 1:
        parser.error("--max-attempts must be at least 1")
    try:
        args.handler(args)
    except LoopError as exc:
        print(f"migration-loop: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

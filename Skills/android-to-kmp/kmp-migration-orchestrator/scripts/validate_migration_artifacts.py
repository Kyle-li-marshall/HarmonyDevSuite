#!/usr/bin/env python3
"""Validate canonical Android-to-KMP migration artifacts without third-party packages."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


KINDS = {"contract", "ledger", "result"}
PRODUCTION_PLACEHOLDERS = {"fake", "stub", "fixture", "mock", "placeholder", "noop", "no-op"}
LEDGER_STATUSES = {"not_started", "implemented", "partial", "blocked"}
RESULT_STATUSES = {"PASS", "PARTIAL", "FAIL", "BLOCKED"}
PLATFORM_ROUTES = {
    "reuse_existing",
    "kmp_library",
    "ohos_capi",
    "arkts_bridge",
    "hybrid_capi_arkts",
    "blocked",
    "out_of_scope",
}
PRODUCTION_PLATFORM_ROUTES = PLATFORM_ROUTES - {"blocked", "out_of_scope"}
PLATFORM_IMPLEMENTATION_STATUSES = {"implemented", "partial", "blocked"}
PLATFORM_RESULT_STATUSES = {"PASS", "FAIL", "BLOCKED"}
BOUNDARY_ONLY_BINDINGS = {
    "actual",
    "bridge declaration",
    "expect actual",
    "expect/actual",
    "expect_actual",
    "generated bridge",
    "interface",
}
DEPENDENCY_DECISIONS = {
    "reuse_existing",
    "replace_with_foundation_library",
    "wrap_with_expect_actual",
    "bounded_port",
    "accepted_fixture",
    "out_of_scope",
    "blocked",
}
FIXTURE_AUTHORIZERS = {"scenario_contract", "user_instruction"}
LAYOUT_KINDS = {
    "viewport_anchor",
    "overlay",
    "sibling_constraint",
    "scroll_topology",
    "collapsing_region",
    "adaptive_variant",
    "composite",
}
LAYOUT_STATUSES = {"implemented", "partial", "blocked"}
LAYOUT_RESULT_STATUSES = {"PASS", "FAIL", "BLOCKED"}
LAYOUT_CHECK_KINDS = {"ui-structure", "ui-runtime"}


def _require_object(document: Any, name: str, errors: list[str]) -> dict[str, Any]:
    if not isinstance(document, dict):
        errors.append(f"{name} must be an object")
        return {}
    return document


def _require_keys(document: dict[str, Any], keys: tuple[str, ...], prefix: str, errors: list[str]) -> None:
    for key in keys:
        if key not in document:
            errors.append(f"{prefix}.{key} is required")


def _non_empty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def _validate_contract(
    document: dict[str, Any],
    artifact_root: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    _require_keys(
        document,
        (
            "schemaVersion",
            "scope",
            "sourceEvidence",
            "targetCapabilities",
            "uiContract",
            "behaviorContracts",
            "dependencyDecisions",
            "platformContracts",
            "platformCapabilityDecisions",
            "slices",
            "acceptanceItems",
        ),
        "contract",
        errors,
    )
    if document.get("schemaVersion") != "2.0":
        errors.append("contract.schemaVersion must be 2.0")

    evidence = document.get("sourceEvidence")
    if not _non_empty_list(evidence):
        errors.append("contract.sourceEvidence must be a non-empty array")
        evidence = []
    evidence_ids: set[str] = set()
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            errors.append(f"sourceEvidence[{index}] must be an object")
            continue
        _require_keys(item, ("id", "path", "kind"), f"sourceEvidence[{index}]", errors)
        evidence_id = item.get("id")
        if isinstance(evidence_id, str) and evidence_id:
            if evidence_id in evidence_ids:
                errors.append(f"duplicate source evidence id: {evidence_id}")
            evidence_ids.add(evidence_id)

    capabilities = _require_object(document.get("targetCapabilities"), "targetCapabilities", errors)
    _require_keys(
        capabilities,
        ("modules", "sourceSets", "requiredTargets", "buildCommands", "resourceSystem", "navigationSystem"),
        "targetCapabilities",
        errors,
    )
    required_targets = capabilities.get("requiredTargets")
    commands = capabilities.get("buildCommands")
    if not _non_empty_list(required_targets):
        errors.append("targetCapabilities.requiredTargets must be non-empty")
    if not isinstance(commands, dict) or not commands:
        errors.append("targetCapabilities.buildCommands must define commands for required targets")
        commands = {}
    for target in required_targets if isinstance(required_targets, list) else []:
        if target not in commands or not commands.get(target):
            errors.append(f"targetCapabilities.buildCommands is missing required target: {target}")

    slices = document.get("slices")
    acceptance = document.get("acceptanceItems")
    if not _non_empty_list(slices):
        errors.append("contract.slices must be a non-empty array")
        slices = []
    if not _non_empty_list(acceptance):
        errors.append("contract.acceptanceItems must be a non-empty array")
        acceptance = []

    acceptance_ids: set[str] = set()
    acceptance_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(acceptance):
        if not isinstance(item, dict):
            errors.append(f"acceptanceItems[{index}] must be an object")
            continue
        _require_keys(item, ("id", "kind", "sourceEvidenceIds", "validation"), f"acceptanceItems[{index}]", errors)
        acceptance_id = item.get("id")
        if isinstance(acceptance_id, str) and acceptance_id:
            acceptance_ids.add(acceptance_id)
            acceptance_by_id[acceptance_id] = item
        for evidence_id in item.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(f"acceptance item {acceptance_id} references missing source evidence: {evidence_id}")
        if not _non_empty_list(item.get("validation")):
            errors.append(f"acceptance item {acceptance_id} must define validation")

    ui_contract = _require_object(document.get("uiContract"), "uiContract", errors)
    _require_keys(ui_contract, ("criticalLayoutContracts",), "uiContract", errors)
    layout_contracts = ui_contract.get("criticalLayoutContracts")
    if not isinstance(layout_contracts, list):
        errors.append("uiContract.criticalLayoutContracts must be an array")
        layout_contracts = []
    layout_ids: set[str] = set()
    layout_by_id: dict[str, dict[str, Any]] = {}
    screens = ui_contract.get("screens")
    screen_ids = {
        str(item.get("id") or item.get("name"))
        for item in screens if isinstance(item, dict) and (item.get("id") or item.get("name"))
    } if isinstance(screens, list) else set()
    if isinstance(screens, list):
        screen_ids.update(str(item) for item in screens if isinstance(item, str) and item)
    for index, layout in enumerate(layout_contracts):
        prefix = f"uiContract.criticalLayoutContracts[{index}]"
        if not isinstance(layout, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            layout,
            (
                "id", "screenId", "kind", "subjects", "sourceEvidenceIds", "acceptanceIds",
                "targetRequirements", "forbiddenPatterns", "stateRules", "variants",
            ),
            prefix,
            errors,
        )
        layout_id = layout.get("id")
        if not isinstance(layout_id, str) or not layout_id:
            errors.append(f"{prefix}.id must be non-empty")
            continue
        if layout_id in layout_ids:
            errors.append(f"duplicate critical layout contract id: {layout_id}")
        layout_ids.add(layout_id)
        layout_by_id[layout_id] = layout
        if screen_ids and layout.get("screenId") not in screen_ids:
            errors.append(f"{prefix}.screenId references missing UI screen: {layout.get('screenId')}")
        if layout.get("kind") not in LAYOUT_KINDS:
            errors.append(f"{prefix}.kind must be one of: {', '.join(sorted(LAYOUT_KINDS))}")
        for field in ("subjects", "sourceEvidenceIds", "acceptanceIds", "targetRequirements"):
            if not _non_empty_list(layout.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty")
        for field in ("forbiddenPatterns", "stateRules", "variants"):
            if not isinstance(layout.get(field), list):
                errors.append(f"{prefix}.{field} must be an array")
        for evidence_id in layout.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(f"critical layout contract {layout_id} references missing source evidence: {evidence_id}")
        for acceptance_id in layout.get("acceptanceIds", []):
            acceptance_item = acceptance_by_id.get(acceptance_id)
            if acceptance_item is None:
                errors.append(f"critical layout contract {layout_id} references missing acceptance item: {acceptance_id}")
                continue
            if layout_id not in acceptance_item.get("layoutContractIds", []):
                errors.append(
                    f"critical layout contract {layout_id} is not linked back from acceptance item {acceptance_id}"
                )
        for field, required_keys in (
            ("stateRules", ("id", "when", "result", "sourceEvidenceIds")),
            ("variants", ("id", "when", "targetRequirements", "sourceEvidenceIds")),
        ):
            seen_case_ids: set[str] = set()
            for case_index, case in enumerate(layout.get(field, [])):
                case_prefix = f"{prefix}.{field}[{case_index}]"
                if not isinstance(case, dict):
                    errors.append(f"{case_prefix} must be an object")
                    continue
                _require_keys(case, required_keys, case_prefix, errors)
                case_id = case.get("id")
                if not isinstance(case_id, str) or not case_id:
                    errors.append(f"{case_prefix}.id must be non-empty")
                elif case_id in seen_case_ids:
                    errors.append(f"duplicate {field} id in {layout_id}: {case_id}")
                else:
                    seen_case_ids.add(case_id)
                case_evidence = case.get("sourceEvidenceIds")
                if not _non_empty_list(case_evidence):
                    errors.append(f"{case_prefix}.sourceEvidenceIds must be non-empty")
                else:
                    for evidence_id in case_evidence:
                        if evidence_id not in evidence_ids:
                            errors.append(f"{case_prefix} references missing source evidence: {evidence_id}")
                if field == "variants" and not _non_empty_list(case.get("targetRequirements")):
                    errors.append(f"{case_prefix}.targetRequirements must be non-empty")
    for acceptance_id, item in acceptance_by_id.items():
        layout_refs = item.get("layoutContractIds", [])
        if not isinstance(layout_refs, list):
            errors.append(f"acceptance item {acceptance_id}.layoutContractIds must be an array")
            continue
        for layout_id in layout_refs:
            layout = layout_by_id.get(layout_id)
            if layout is None:
                errors.append(f"acceptance item {acceptance_id} references missing layout contract: {layout_id}")
            elif acceptance_id not in layout.get("acceptanceIds", []):
                errors.append(
                    f"acceptance item {acceptance_id} is not linked back from critical layout contract {layout_id}"
                )

    sliced_acceptance: set[str] = set()
    slice_ids: set[str] = set()
    slice_order: list[str] = []
    slice_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(slices):
        if not isinstance(item, dict):
            errors.append(f"slices[{index}] must be an object")
            continue
        _require_keys(item, ("id", "dependsOn", "acceptanceIds", "gates"), f"slices[{index}]", errors)
        slice_id = item.get("id")
        if isinstance(slice_id, str) and slice_id:
            if slice_id in slice_ids:
                errors.append(f"duplicate slice id: {slice_id}")
            slice_ids.add(slice_id)
            slice_order.append(slice_id)
            slice_by_id[slice_id] = item
        else:
            errors.append(f"slices[{index}].id must be non-empty")
        if not isinstance(item.get("dependsOn"), list):
            errors.append(f"slice {slice_id} dependsOn must be an array")
        if not _non_empty_list(item.get("acceptanceIds")):
            errors.append(f"slice {slice_id} acceptanceIds must be non-empty")
        for acceptance_id in item.get("acceptanceIds", []):
            sliced_acceptance.add(acceptance_id)
            if acceptance_id not in acceptance_ids:
                errors.append(f"slice {slice_id} references missing acceptance item: {acceptance_id}")
        if not _non_empty_list(item.get("gates")):
            errors.append(f"slice {slice_id} must define at least one gate")
    slice_positions = {slice_id: index for index, slice_id in enumerate(slice_order)}
    for item in slices:
        if not isinstance(item, dict):
            continue
        for dependency in item.get("dependsOn", []):
            if dependency not in slice_ids:
                errors.append(f"slice {item.get('id')} depends on missing slice: {dependency}")
            elif dependency == item.get("id"):
                errors.append(f"slice {item.get('id')} cannot depend on itself")
            elif slice_positions.get(dependency, -1) >= slice_positions.get(str(item.get("id")), -1):
                errors.append(
                    f"slice order is not topological: {item.get('id')} appears before dependency {dependency}"
                )
    for acceptance_id in acceptance_ids - sliced_acceptance:
        errors.append(f"acceptance item is not assigned to a slice: {acceptance_id}")

    visit_state: dict[str, int] = {}

    def visit_slice(slice_id: str, trail: list[str]) -> None:
        state = visit_state.get(slice_id, 0)
        if state == 1:
            cycle_start = trail.index(slice_id) if slice_id in trail else 0
            errors.append(
                "slice dependency cycle: " + " -> ".join([*trail[cycle_start:], slice_id])
            )
            return
        if state == 2:
            return
        visit_state[slice_id] = 1
        for dependency in slice_by_id.get(slice_id, {}).get("dependsOn", []):
            if dependency in slice_by_id:
                visit_slice(dependency, [*trail, slice_id])
        visit_state[slice_id] = 2

    for slice_id in slice_order:
        visit_slice(slice_id, [])

    topology = document.get("migrationTopology")
    if topology is not None:
        topology = _require_object(topology, "migrationTopology", errors)
        _require_keys(
            topology,
            ("orderedSliceIds", "layers", "cycles"),
            "migrationTopology",
            errors,
        )
        ordered = topology.get("orderedSliceIds")
        if ordered != slice_order:
            errors.append(
                "migrationTopology.orderedSliceIds must exactly match the dependency-ordered slices"
            )
        layers = topology.get("layers")
        if not _non_empty_list(layers) or any(not _non_empty_list(layer) for layer in layers):
            errors.append("migrationTopology.layers must be a non-empty array of non-empty arrays")
        elif {
            slice_id
            for layer in layers
            if isinstance(layer, list)
            for slice_id in layer
        } != slice_ids:
            errors.append("migrationTopology.layers must contain every slice exactly once")
        if topology.get("cycles") != []:
            errors.append("migrationTopology.cycles must be empty")

    contract_shards = document.get("contractShards")
    if contract_shards is not None:
        if not _non_empty_list(contract_shards):
            errors.append("contract.contractShards must be a non-empty array when present")
            contract_shards = []
        shard_ids: set[str] = set()
        sharded_slice_ids: list[str] = []
        behavior_ids: set[str] = {
            str(item.get("id"))
            for item in document.get("behaviorContracts", [])
            if isinstance(item, dict) and item.get("id")
        }
        for index, shard_ref in enumerate(contract_shards):
            prefix = f"contractShards[{index}]"
            if not isinstance(shard_ref, dict):
                errors.append(f"{prefix} must be an object")
                continue
            _require_keys(shard_ref, ("id", "path", "sliceIds"), prefix, errors)
            shard_id = shard_ref.get("id")
            if not isinstance(shard_id, str) or not shard_id:
                errors.append(f"{prefix}.id must be non-empty")
            elif shard_id in shard_ids:
                errors.append(f"duplicate contract shard id: {shard_id}")
            else:
                shard_ids.add(shard_id)
            raw_path = shard_ref.get("path")
            if (
                not isinstance(raw_path, str)
                or not raw_path.startswith("contract-shards/")
                or not raw_path.endswith(".json")
                or ".." in Path(raw_path).parts
            ):
                errors.append(f"{prefix}.path must be a safe contract-shards/*.json path")
            shard_slice_ids = shard_ref.get("sliceIds")
            if not _non_empty_list(shard_slice_ids):
                errors.append(f"{prefix}.sliceIds must be non-empty")
                shard_slice_ids = []
            for slice_id in shard_slice_ids:
                if slice_id not in slice_ids:
                    errors.append(f"{prefix} references unknown slice: {slice_id}")
                if slice_id in sharded_slice_ids:
                    errors.append(f"slice is assigned to multiple contract shards: {slice_id}")
                sharded_slice_ids.append(slice_id)
            if artifact_root is None or not isinstance(raw_path, str):
                continue
            shard_path = (artifact_root / raw_path).resolve()
            try:
                shard_path.relative_to(artifact_root.resolve())
            except ValueError:
                errors.append(f"{prefix}.path escapes the contract artifact root")
                continue
            try:
                shard = json.loads(shard_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"{prefix}.path cannot be read: {exc}")
                continue
            if not isinstance(shard, dict):
                errors.append(f"{prefix} document must be an object")
                continue
            shard_behaviors = shard.get("behaviorContracts")
            if not isinstance(shard_behaviors, list):
                errors.append(f"{prefix} document.behaviorContracts must be an array")
                continue
            for behavior_index, behavior in enumerate(shard_behaviors):
                behavior_prefix = f"{prefix}.behaviorContracts[{behavior_index}]"
                if not isinstance(behavior, dict):
                    errors.append(f"{behavior_prefix} must be an object")
                    continue
                _require_keys(
                    behavior,
                    (
                        "id", "sliceId", "sourceEvidenceIds", "trigger", "inputs",
                        "callEdges", "dataFlows", "expectedResult", "validation",
                    ),
                    behavior_prefix,
                    errors,
                )
                behavior_id = behavior.get("id")
                if not isinstance(behavior_id, str) or not behavior_id:
                    errors.append(f"{behavior_prefix}.id must be non-empty")
                elif behavior_id in behavior_ids:
                    errors.append(f"duplicate behavior contract id: {behavior_id}")
                else:
                    behavior_ids.add(behavior_id)
                if behavior.get("sliceId") not in shard_slice_ids:
                    errors.append(
                        f"{behavior_prefix}.sliceId must belong to the shard's sliceIds"
                    )
                for evidence_id in behavior.get("sourceEvidenceIds", []):
                    if evidence_id not in evidence_ids:
                        errors.append(
                            f"{behavior_prefix} references missing source evidence: {evidence_id}"
                        )
                if not _non_empty_list(behavior.get("callEdges")):
                    errors.append(f"{behavior_prefix}.callEdges must be non-empty")
                if not isinstance(behavior.get("dataFlows"), list):
                    errors.append(f"{behavior_prefix}.dataFlows must be an array")
                if not _non_empty_list(behavior.get("validation")):
                    errors.append(f"{behavior_prefix}.validation must be non-empty")
        if set(sharded_slice_ids) != slice_ids:
            errors.append("contractShards must assign every slice exactly once")

    dependency_decisions = document.get("dependencyDecisions")
    if not isinstance(dependency_decisions, list):
        errors.append("contract.dependencyDecisions must be an array")
        dependency_decisions = []
    decision_ids: set[str] = set()
    for index, decision in enumerate(dependency_decisions):
        prefix = f"dependencyDecisions[{index}]"
        if not isinstance(decision, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            decision,
            (
                "id", "dependency", "sourceEvidenceIds", "compatibility", "decision",
                "reason", "alternativesChecked", "acceptanceIds",
            ),
            prefix,
            errors,
        )
        decision_id = decision.get("id")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif decision_id in decision_ids:
            errors.append(f"duplicate dependency decision id: {decision_id}")
        else:
            decision_ids.add(decision_id)
        if decision.get("decision") not in DEPENDENCY_DECISIONS:
            errors.append(
                f"{prefix}.decision must be one of: {', '.join(sorted(DEPENDENCY_DECISIONS))}"
            )
        for evidence_id in decision.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(f"dependency decision {decision_id} references missing source evidence: {evidence_id}")
        for acceptance_id in decision.get("acceptanceIds", []):
            if acceptance_id not in acceptance_ids:
                errors.append(f"dependency decision {decision_id} references missing acceptance item: {acceptance_id}")
        alternatives = decision.get("alternativesChecked")
        if not _non_empty_list(alternatives):
            errors.append(f"{prefix}.alternativesChecked must be non-empty")
            alternatives = []
        for alternative_index, alternative in enumerate(alternatives):
            alternative_prefix = f"{prefix}.alternativesChecked[{alternative_index}]"
            if not isinstance(alternative, dict):
                errors.append(f"{alternative_prefix} must be an object")
                continue
            _require_keys(alternative, ("kind", "candidate", "outcome", "evidence"), alternative_prefix, errors)

        if decision.get("decision") == "accepted_fixture":
            _require_keys(
                decision,
                (
                    "allowedBy", "preservedCapabilities", "missingCapabilities",
                    "userImpact", "replacementBoundary",
                ),
                prefix,
                errors,
            )
            if decision.get("allowedBy") not in FIXTURE_AUTHORIZERS:
                errors.append(f"{prefix}.allowedBy must identify scenario_contract or user_instruction")
            for field in ("preservedCapabilities", "missingCapabilities"):
                if not _non_empty_list(decision.get(field)):
                    errors.append(f"{prefix}.{field} must be non-empty")
            if not decision.get("userImpact"):
                errors.append(f"{prefix}.userImpact is required")
            if not decision.get("replacementBoundary"):
                errors.append(f"{prefix}.replacementBoundary is required")
            if decision.get("compatibility") == "compatible":
                errors.append(f"{prefix} cannot use accepted_fixture for a compatible dependency")
            if any(
                isinstance(alternative, dict) and alternative.get("outcome") in {"available", "selected"}
                for alternative in alternatives
            ):
                errors.append(f"{prefix} cannot use accepted_fixture while an available alternative exists")

        fallback = decision.get("migrationFallback")
        if fallback is not None:
            fallback_prefix = f"{prefix}.migrationFallback"
            if decision.get("decision") != "blocked":
                errors.append(f"{fallback_prefix} is allowed only for a blocked production dependency")
            if not isinstance(fallback, dict):
                errors.append(f"{fallback_prefix} must be an object")
                continue
            _require_keys(
                fallback,
                (
                    "kind", "acceptanceIds", "sourceEvidenceIds", "preservedCapabilities",
                    "missingCapabilities", "userImpact", "replacementBoundary", "replacementRequired",
                ),
                fallback_prefix,
                errors,
            )
            if fallback.get("kind") != "source_derived":
                errors.append(f"{fallback_prefix}.kind must be source_derived")
            if fallback.get("replacementRequired") is not True:
                errors.append(f"{fallback_prefix}.replacementRequired must be true")
            for field in ("acceptanceIds", "sourceEvidenceIds", "preservedCapabilities", "missingCapabilities"):
                if not _non_empty_list(fallback.get(field)):
                    errors.append(f"{fallback_prefix}.{field} must be non-empty")
            if not fallback.get("userImpact"):
                errors.append(f"{fallback_prefix}.userImpact is required")
            if not fallback.get("replacementBoundary"):
                errors.append(f"{fallback_prefix}.replacementBoundary is required")
            for acceptance_id in fallback.get("acceptanceIds", []):
                if acceptance_id not in decision.get("acceptanceIds", []):
                    errors.append(
                        f"{fallback_prefix} acceptance item {acceptance_id} is not affected by {decision_id}"
                    )
                acceptance_item = acceptance_by_id.get(acceptance_id, {})
                if acceptance_item.get("kind") == "platform-host":
                    errors.append(
                        f"{fallback_prefix} cannot cover platform-host acceptance item {acceptance_id}; "
                        "the real platform capability must remain blocked"
                    )
            for evidence_id in fallback.get("sourceEvidenceIds", []):
                if evidence_id not in evidence_ids:
                    errors.append(f"{fallback_prefix} references missing source evidence: {evidence_id}")
            if any(
                isinstance(alternative, dict) and alternative.get("outcome") in {"available", "selected"}
                for alternative in alternatives
            ):
                errors.append(f"{fallback_prefix} cannot be used while a production alternative is available")

    platform_contracts = document.get("platformContracts")
    if not isinstance(platform_contracts, list):
        errors.append("contract.platformContracts must be an array")
        platform_contracts = []
    harmony_targets = [
        target for target in required_targets if isinstance(target, str)
        and ("ohos" in target.lower() or "harmony" in target.lower())
    ] if isinstance(required_targets, list) else []
    platform_by_target = {
        item.get("target"): item
        for item in platform_contracts
        if isinstance(item, dict) and item.get("target")
    }
    for target in harmony_targets:
        platform = platform_by_target.get(target)
        if not isinstance(platform, dict):
            errors.append(f"platformContracts is missing required Harmony target: {target}")
            continue
        _require_keys(
            platform,
            (
                "host", "manifestPath", "capabilities", "permissions",
                "windowPolicy", "runtimeChecks", "acceptanceIds",
            ),
            f"platformContracts[{target}]",
            errors,
        )
        capabilities_set = {
            str(item).lower() for item in platform.get("capabilities", [])
        } if isinstance(platform.get("capabilities"), list) else set()
        permissions = platform.get("permissions")
        if not isinstance(permissions, list):
            errors.append(f"platformContracts[{target}].permissions must be an array")
            permissions = []
        permission_names = {
            item.get("name") for item in permissions if isinstance(item, dict)
        }
        if "network" in capabilities_set and "ohos.permission.INTERNET" not in permission_names:
            errors.append(
                f"platformContracts[{target}] network capability requires ohos.permission.INTERNET"
            )
        window_policy = _require_object(
            platform.get("windowPolicy"), f"platformContracts[{target}].windowPolicy", errors
        )
        _require_keys(
            window_policy,
            ("mode", "systemBars", "insetOwnership", "imePolicy", "transitions"),
            f"platformContracts[{target}].windowPolicy",
            errors,
        )
        if "fullscreenSupport" in window_policy:
            errors.append(
                f"platformContracts[{target}].windowPolicy.fullscreenSupport is ambiguous; "
                "use source-backed transitions"
            )
        if window_policy.get("mode") not in {"fit_system_bars", "edge_to_edge"}:
            errors.append(
                f"platformContracts[{target}].windowPolicy.mode must be fit_system_bars or edge_to_edge"
            )
        if not _non_empty_list(window_policy.get("systemBars")):
            errors.append(f"platformContracts[{target}].windowPolicy.systemBars must be non-empty")
        if not window_policy.get("insetOwnership"):
            errors.append(f"platformContracts[{target}].windowPolicy.insetOwnership is required")
        if not window_policy.get("imePolicy"):
            errors.append(f"platformContracts[{target}].windowPolicy.imePolicy is required")
        runtime_checks = platform.get("runtimeChecks")
        runtime_check_set = set(runtime_checks) if isinstance(runtime_checks, list) else set()
        transitions = window_policy.get("transitions")
        if not isinstance(transitions, list):
            errors.append(f"platformContracts[{target}].windowPolicy.transitions must be an array")
            transitions = []
        transition_phases: set[str] = set()
        for index, transition in enumerate(transitions):
            prefix = f"platformContracts[{target}].windowPolicy.transitions[{index}]"
            if not isinstance(transition, dict):
                errors.append(f"{prefix} must be an object")
                continue
            _require_keys(
                transition,
                (
                    "phase", "trigger", "layoutFullScreen", "visibleSystemBars",
                    "orientation", "sourceEvidenceIds",
                ),
                prefix,
                errors,
            )
            phase = transition.get("phase")
            if phase not in {"enter", "exit"}:
                errors.append(f"{prefix}.phase must be enter or exit")
            else:
                transition_phases.add(phase)
            if not transition.get("trigger"):
                errors.append(f"{prefix}.trigger is required")
            if not isinstance(transition.get("layoutFullScreen"), bool):
                errors.append(f"{prefix}.layoutFullScreen must be boolean")
            if not isinstance(transition.get("visibleSystemBars"), list):
                errors.append(f"{prefix}.visibleSystemBars must be an array")
            if not transition.get("orientation"):
                errors.append(f"{prefix}.orientation is required")
            transition_evidence = transition.get("sourceEvidenceIds")
            if not _non_empty_list(transition_evidence):
                errors.append(f"{prefix}.sourceEvidenceIds must be non-empty")
            else:
                for evidence_id in transition_evidence:
                    if evidence_id not in evidence_ids:
                        errors.append(f"{prefix} references missing source evidence: {evidence_id}")
        if transitions:
            if transition_phases != {"enter", "exit"}:
                errors.append(
                    f"platformContracts[{target}].windowPolicy.transitions requires both enter and exit phases"
                )
            enter_transitions = [item for item in transitions if isinstance(item, dict) and item.get("phase") == "enter"]
            if not any(
                item.get("layoutFullScreen") is True and item.get("visibleSystemBars") == []
                for item in enter_transitions
            ):
                errors.append(
                    f"platformContracts[{target}].windowPolicy enter transition must enable full-screen layout "
                    "and hide status/navigation bars"
                )
            expected_exit_layout = window_policy.get("mode") == "edge_to_edge"
            initial_bars = window_policy.get("systemBars")
            exit_transitions = [item for item in transitions if isinstance(item, dict) and item.get("phase") == "exit"]
            if not any(
                item.get("layoutFullScreen") is expected_exit_layout
                and item.get("visibleSystemBars") == initial_bars
                for item in exit_transitions
            ):
                errors.append(
                    f"platformContracts[{target}].windowPolicy exit transition must restore the initial "
                    "layout and system bars"
                )
            if "window-fullscreen-transition" not in runtime_check_set:
                errors.append(
                    f"platformContracts[{target}] fullscreen transitions require "
                    "window-fullscreen-transition runtime check"
                )
        if "window-insets" not in runtime_check_set:
            errors.append(f"platformContracts[{target}] requires window-insets runtime check")
        if "network" in capabilities_set and "network-smoke" not in runtime_check_set:
            errors.append(f"platformContracts[{target}] network capability requires network-smoke runtime check")
        platform_acceptance = platform.get("acceptanceIds")
        if not _non_empty_list(platform_acceptance):
            errors.append(f"platformContracts[{target}].acceptanceIds must be non-empty")
        else:
            for acceptance_id in platform_acceptance:
                if acceptance_id not in acceptance_ids:
                    errors.append(
                        f"platformContracts[{target}] references missing acceptance item: {acceptance_id}"
                    )
            if transitions and not any(
                "window-fullscreen-transition" in acceptance_by_id.get(acceptance_id, {}).get("validation", [])
                for acceptance_id in platform_acceptance
            ):
                errors.append(
                    f"platformContracts[{target}] fullscreen transitions require a platform acceptance item "
                    "validated by window-fullscreen-transition"
                )

    platform_capability_decisions = document.get("platformCapabilityDecisions")
    if not isinstance(platform_capability_decisions, list):
        errors.append("contract.platformCapabilityDecisions must be an array")
        platform_capability_decisions = []
    decision_by_target_capability: dict[tuple[str, str], dict[str, Any]] = {}
    platform_decision_ids: set[str] = set()
    for index, decision in enumerate(platform_capability_decisions):
        prefix = f"platformCapabilityDecisions[{index}]"
        if not isinstance(decision, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            decision,
            (
                "id", "target", "capability", "sourceEvidenceIds", "acceptanceIds",
                "selectedRoute", "alternativesChecked", "sdkEvidence", "implementationPlan",
                "runtimeChecks", "runtimeVerificationRequired",
            ),
            prefix,
            errors,
        )
        decision_id = decision.get("id")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif decision_id in platform_decision_ids:
            errors.append(f"duplicate platform capability decision id: {decision_id}")
        else:
            platform_decision_ids.add(decision_id)
        target = str(decision.get("target") or "")
        capability = str(decision.get("capability") or "")
        if not target or not capability:
            errors.append(f"{prefix}.target and capability must be non-empty")
        else:
            key = (target, capability.lower())
            if key in decision_by_target_capability:
                errors.append(
                    f"duplicate platform capability decision for {target}/{capability}"
                )
            decision_by_target_capability[key] = decision
        if target not in harmony_targets:
            errors.append(f"{prefix}.target is not a required Harmony target: {target}")
        route = decision.get("selectedRoute")
        if route not in PLATFORM_ROUTES:
            errors.append(
                f"{prefix}.selectedRoute must be one of: {', '.join(sorted(PLATFORM_ROUTES))}"
            )
        for evidence_id in decision.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(
                    f"platform capability decision {decision_id} references missing source evidence: "
                    f"{evidence_id}"
                )
        if not _non_empty_list(decision.get("sourceEvidenceIds")):
            errors.append(f"{prefix}.sourceEvidenceIds must be non-empty")
        if not _non_empty_list(decision.get("acceptanceIds")):
            errors.append(f"{prefix}.acceptanceIds must be non-empty")
        for acceptance_id in decision.get("acceptanceIds", []):
            if acceptance_id not in acceptance_ids:
                errors.append(
                    f"platform capability decision {decision_id} references missing acceptance item: "
                    f"{acceptance_id}"
                )

        alternatives = decision.get("alternativesChecked")
        if not _non_empty_list(alternatives):
            errors.append(f"{prefix}.alternativesChecked must be non-empty")
            alternatives = []
        selected_alternatives = []
        for alternative_index, alternative in enumerate(alternatives):
            alternative_prefix = f"{prefix}.alternativesChecked[{alternative_index}]"
            if not isinstance(alternative, dict):
                errors.append(f"{alternative_prefix} must be an object")
                continue
            _require_keys(
                alternative,
                ("route", "candidate", "outcome", "evidence"),
                alternative_prefix,
                errors,
            )
            if alternative.get("route") not in PRODUCTION_PLATFORM_ROUTES:
                errors.append(f"{alternative_prefix}.route must be a production route")
            if alternative.get("outcome") == "selected":
                selected_alternatives.append(alternative)
        if route in PRODUCTION_PLATFORM_ROUTES and not any(
            item.get("route") == route for item in selected_alternatives
        ):
            errors.append(
                f"{prefix} must select the same production route in alternativesChecked"
            )
        if route == "blocked" and any(
            isinstance(item, dict) and item.get("outcome") in {"available", "selected"}
            for item in alternatives
        ):
            errors.append(f"{prefix} cannot be blocked while a production route is available")

        sdk_evidence = _require_object(
            decision.get("sdkEvidence"), f"{prefix}.sdkEvidence", errors
        )
        _require_keys(
            sdk_evidence,
            ("sdkVersion", "surface", "symbols", "evidence"),
            f"{prefix}.sdkEvidence",
            errors,
        )
        if not sdk_evidence.get("sdkVersion"):
            errors.append(f"{prefix}.sdkEvidence.sdkVersion is required")
        if not sdk_evidence.get("surface"):
            errors.append(f"{prefix}.sdkEvidence.surface is required")
        if not sdk_evidence.get("evidence"):
            errors.append(f"{prefix}.sdkEvidence.evidence is required")
        if route in PRODUCTION_PLATFORM_ROUTES and not _non_empty_list(
            sdk_evidence.get("symbols")
        ):
            errors.append(
                f"{prefix}.sdkEvidence.symbols must name the selected library/API surface"
            )

        implementation_plan = _require_object(
            decision.get("implementationPlan"), f"{prefix}.implementationPlan", errors
        )
        _require_keys(
            implementation_plan,
            (
                "commonBoundary", "ohosImplementation", "productionBinding",
                "generatedSurfaces", "errorAndLifecycleSemantics",
            ),
            f"{prefix}.implementationPlan",
            errors,
        )
        if route in PRODUCTION_PLATFORM_ROUTES:
            for field in (
                "commonBoundary", "ohosImplementation", "productionBinding",
                "errorAndLifecycleSemantics",
            ):
                if not implementation_plan.get(field):
                    errors.append(f"{prefix}.implementationPlan.{field} is required")
            compact_planned_binding = " ".join(
                str(implementation_plan.get("productionBinding") or "")
                .lower()
                .replace("_", " ")
                .split()
            )
            if compact_planned_binding in BOUNDARY_ONLY_BINDINGS:
                errors.append(
                    f"{prefix}.implementationPlan.productionBinding must name the "
                    "production actual beyond the boundary"
                )
            if not _non_empty_list(implementation_plan.get("generatedSurfaces")):
                errors.append(
                    f"{prefix}.implementationPlan.generatedSurfaces must be non-empty"
                )
        if not _non_empty_list(decision.get("runtimeChecks")):
            errors.append(f"{prefix}.runtimeChecks must be non-empty")
        platform_runtime_checks = set(
            platform_by_target.get(target, {}).get("runtimeChecks", [])
        )
        for runtime_check in decision.get("runtimeChecks", []):
            if runtime_check not in platform_runtime_checks:
                errors.append(
                    f"{prefix}.runtimeChecks includes {runtime_check} but "
                    f"platformContracts[{target}].runtimeChecks does not"
                )
        if not isinstance(decision.get("runtimeVerificationRequired"), bool):
            errors.append(f"{prefix}.runtimeVerificationRequired must be boolean")
        if route in {"blocked", "out_of_scope"}:
            if not decision.get("blocker"):
                errors.append(f"{prefix}.blocker is required for route {route}")
            if not decision.get("userImpact"):
                errors.append(f"{prefix}.userImpact is required for route {route}")

    for target in harmony_targets:
        platform = platform_by_target.get(target)
        if not isinstance(platform, dict):
            continue
        for capability in platform.get("capabilities", []):
            key = (target, str(capability).lower())
            if key not in decision_by_target_capability:
                errors.append(
                    f"missing platform capability decision for {target}/{capability}"
                )
    return errors


def _accepted_fixture_decisions(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in contract.get("dependencyDecisions", [])
        if isinstance(item, dict) and item.get("decision") == "accepted_fixture" and item.get("id")
    }


def _migration_fallback_decisions(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Blocked production dependencies with a contract-owned renderable migration seam."""
    if not isinstance(contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in contract.get("dependencyDecisions", [])
        if isinstance(item, dict)
        and item.get("decision") == "blocked"
        and isinstance(item.get("migrationFallback"), dict)
        and item.get("id")
    }


def _critical_layout_contracts(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    ui_contract = contract.get("uiContract")
    if not isinstance(ui_contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in ui_contract.get("criticalLayoutContracts", [])
        if isinstance(item, dict) and item.get("id")
    }


def _platform_capability_decisions(
    contract: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in contract.get("platformCapabilityDecisions", [])
        if isinstance(item, dict) and item.get("id")
    }


def _validate_ledger(document: dict[str, Any], contract: dict[str, Any] | None = None) -> list[str]:
    errors: list[str] = []
    _require_keys(
        document,
        ("schemaVersion", "contractRef", "layoutMappings", "platformImplementations", "entries"),
        "ledger",
        errors,
    )
    if document.get("schemaVersion") != "2.0":
        errors.append("ledger.schemaVersion must be 2.0")
    mappings = document.get("layoutMappings")
    if not isinstance(mappings, list):
        errors.append("ledger.layoutMappings must be an array")
        mappings = []
    layout_contracts = _critical_layout_contracts(contract)
    mapped_layout_ids: set[str] = set()
    for index, mapping in enumerate(mappings):
        prefix = f"layoutMappings[{index}]"
        if not isinstance(mapping, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            mapping,
            (
                "layoutContractId", "status", "targets", "mechanism", "stateHandling",
                "variantHandling", "scrollHandling", "gateEvidence",
            ),
            prefix,
            errors,
        )
        layout_id = mapping.get("layoutContractId")
        if not isinstance(layout_id, str) or not layout_id:
            errors.append(f"{prefix}.layoutContractId must be non-empty")
            continue
        if layout_id in mapped_layout_ids:
            errors.append(f"duplicate layout mapping: {layout_id}")
        mapped_layout_ids.add(layout_id)
        if contract is not None and layout_id not in layout_contracts:
            errors.append(f"layout mapping references unknown critical layout contract: {layout_id}")
        if mapping.get("status") not in LAYOUT_STATUSES:
            errors.append(f"layout mapping {layout_id} status must be one of: {', '.join(sorted(LAYOUT_STATUSES))}")
        if not _non_empty_list(mapping.get("targets")):
            errors.append(f"layout mapping {layout_id}.targets must be non-empty")
        if not mapping.get("mechanism"):
            errors.append(f"layout mapping {layout_id}.mechanism is required")
        if not isinstance(mapping.get("stateHandling"), list):
            errors.append(f"layout mapping {layout_id}.stateHandling must be an array")
        if not isinstance(mapping.get("variantHandling"), list):
            errors.append(f"layout mapping {layout_id}.variantHandling must be an array")
        if not mapping.get("scrollHandling"):
            errors.append(f"layout mapping {layout_id}.scrollHandling is required")
        if not _non_empty_list(mapping.get("gateEvidence")):
            errors.append(f"layout mapping {layout_id}.gateEvidence must be non-empty")
        contract_layout = layout_contracts.get(layout_id, {})
        expected_state_ids = {
            item.get("id") for item in contract_layout.get("stateRules", [])
            if isinstance(item, dict) and item.get("id")
        }
        mapped_state_ids = {
            item.get("sourceRuleId") for item in mapping.get("stateHandling", [])
            if isinstance(item, dict) and item.get("sourceRuleId")
        }
        expected_variant_ids = {
            item.get("id") for item in contract_layout.get("variants", [])
            if isinstance(item, dict) and item.get("id")
        }
        mapped_variant_ids = {
            item.get("variantId") for item in mapping.get("variantHandling", [])
            if isinstance(item, dict) and item.get("variantId")
        }
        for state_id in mapped_state_ids - expected_state_ids:
            errors.append(f"layout mapping {layout_id} references unknown state rule: {state_id}")
        for variant_id in mapped_variant_ids - expected_variant_ids:
            errors.append(f"layout mapping {layout_id} references unknown variant: {variant_id}")
        if mapping.get("status") == "implemented":
            for state_id in expected_state_ids - mapped_state_ids:
                errors.append(f"implemented layout mapping {layout_id} is missing source state rule: {state_id}")
            for variant_id in expected_variant_ids - mapped_variant_ids:
                errors.append(f"implemented layout mapping {layout_id} is missing source variant: {variant_id}")
    if contract is not None:
        for layout_id in set(layout_contracts) - mapped_layout_ids:
            errors.append(f"missing layout mapping for critical layout contract: {layout_id}")

    platform_decisions = _platform_capability_decisions(contract)
    platform_implementations = document.get("platformImplementations")
    if not isinstance(platform_implementations, list):
        errors.append("ledger.platformImplementations must be an array")
        platform_implementations = []
    seen_platform_implementations: set[str] = set()
    for index, implementation in enumerate(platform_implementations):
        prefix = f"platformImplementations[{index}]"
        if not isinstance(implementation, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            implementation,
            (
                "capabilityDecisionId", "status", "route", "targets",
                "productionBinding", "sdkSymbolsUsed", "testRefs", "gateEvidence",
            ),
            prefix,
            errors,
        )
        decision_id = implementation.get("capabilityDecisionId")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.capabilityDecisionId must be non-empty")
            continue
        if decision_id in seen_platform_implementations:
            errors.append(f"duplicate platform implementation: {decision_id}")
        seen_platform_implementations.add(decision_id)
        decision = platform_decisions.get(decision_id)
        if contract is not None and decision is None:
            errors.append(f"{prefix} references unknown capability decision: {decision_id}")
            continue
        status = implementation.get("status")
        if status not in PLATFORM_IMPLEMENTATION_STATUSES:
            errors.append(f"{prefix}.status is invalid")
        expected_route = (
            decision.get("selectedRoute")
            if decision
            else implementation.get("route")
        )
        if decision and implementation.get("route") != expected_route:
            errors.append(
                f"{prefix}.route must match contract selectedRoute {expected_route}"
            )
        if status != "implemented":
            continue
        if expected_route not in PRODUCTION_PLATFORM_ROUTES:
            errors.append(
                f"{prefix} cannot be implemented for non-production route {expected_route}"
            )
            continue
        if not _non_empty_list(implementation.get("targets")):
            errors.append(f"{prefix}.targets must be non-empty")
        if not _non_empty_list(implementation.get("sdkSymbolsUsed")):
            errors.append(f"{prefix}.sdkSymbolsUsed must be non-empty")
        if not _non_empty_list(implementation.get("testRefs")):
            errors.append(f"{prefix}.testRefs must be non-empty")
        if not _non_empty_list(implementation.get("gateEvidence")):
            errors.append(f"{prefix}.gateEvidence must be non-empty")
        binding = str(implementation.get("productionBinding") or "").lower()
        compact_binding = " ".join(binding.replace("_", " ").split())
        found = sorted(
            token for token in PRODUCTION_PLACEHOLDERS
            if token in binding
        )
        if found:
            errors.append(
                f"{prefix}.productionBinding uses non-production {found[0]} wiring"
            )
        if compact_binding in BOUNDARY_ONLY_BINDINGS:
            errors.append(
                f"{prefix}.productionBinding stops at a boundary without a production actual"
            )
        if decision:
            planned_binding = str(
                decision.get("implementationPlan", {}).get("productionBinding") or ""
            )
            if implementation.get("productionBinding") != planned_binding:
                errors.append(
                    f"{prefix}.productionBinding must match the contracted implementation plan"
                )
            planned_surfaces = {
                str(item)
                for item in decision.get("implementationPlan", {}).get("generatedSurfaces", [])
            }
            target_files = {
                str(item.get("file") if isinstance(item, dict) else item)
                for item in implementation.get("targets", [])
            }
            for planned_surface in planned_surfaces - target_files:
                errors.append(
                    f"{prefix}.targets is missing contracted production surface: {planned_surface}"
                )
            contracted_symbols = set(decision.get("sdkEvidence", {}).get("symbols", []))
            used_symbols = set(implementation.get("sdkSymbolsUsed", []))
            for symbol in contracted_symbols - used_symbols:
                errors.append(
                    f"{prefix}.sdkSymbolsUsed is missing contracted SDK symbol: {symbol}"
                )
        target_text = " ".join(
            str(item.get("file") if isinstance(item, dict) else item)
            for item in implementation.get("targets", [])
        ).lower()
        if "ohosmain" not in target_text and "harmonyapp" not in target_text:
            errors.append(
                f"{prefix}.targets must include a real ohosMain or harmonyApp implementation"
            )
        if expected_route in {"arkts_bridge", "hybrid_capi_arkts"} and ".ets" not in target_text:
            errors.append(f"{prefix}.targets must include the ArkTS bridge .ets surface")
        if (
            expected_route in {"ohos_capi", "hybrid_capi_arkts"}
            and not re.search(r"\.(?:c|cc|cpp|h|hpp|def)(?:\s|$)", target_text)
        ):
            errors.append(
                f"{prefix}.targets must include a native or CInterop linkage surface"
            )
    if contract is not None:
        for decision_id, decision in platform_decisions.items():
            if decision.get("selectedRoute") == "out_of_scope":
                continue
            if decision_id not in seen_platform_implementations:
                errors.append(
                    f"missing platform implementation for capability decision: {decision_id}"
                )

    entries = document.get("entries")
    if not _non_empty_list(entries):
        errors.append("ledger.entries must be a non-empty array")
        return errors
    seen: set[str] = set()
    fixture_decisions = _accepted_fixture_decisions(contract)
    fallback_decisions = _migration_fallback_decisions(contract)
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entries[{index}] must be an object")
            continue
        _require_keys(
            entry,
            ("acceptanceId", "sliceId", "status", "targets", "productionWiring", "testRefs", "gateEvidence"),
            f"entries[{index}]",
            errors,
        )
        acceptance_id = str(entry.get("acceptanceId", ""))
        if acceptance_id in seen:
            errors.append(f"duplicate ledger acceptanceId: {acceptance_id}")
        seen.add(acceptance_id)
        if entry.get("status") not in LEDGER_STATUSES:
            errors.append(
                f"entry {acceptance_id} status must be one of: {', '.join(sorted(LEDGER_STATUSES))}"
            )
        if entry.get("status") != "implemented":
            continue
        if not _non_empty_list(entry.get("targets")):
            errors.append(f"implemented entry {acceptance_id} must define targets")
        if not _non_empty_list(entry.get("testRefs")):
            errors.append(f"implemented entry {acceptance_id} must define testRefs")
        if not _non_empty_list(entry.get("gateEvidence")):
            errors.append(f"implemented entry {acceptance_id} must define gateEvidence")
        wiring = _require_object(entry.get("productionWiring"), f"entries[{index}].productionWiring", errors)
        kind = str(wiring.get("implementationKind", "")).lower()
        binding = str(wiring.get("binding", "")).lower()
        if kind == "accepted_fixture":
            dependency_decision_id = wiring.get("dependencyDecisionId")
            decision = fixture_decisions.get(dependency_decision_id)
            if not decision or acceptance_id not in decision.get("acceptanceIds", []):
                errors.append(
                    f"implemented entry {acceptance_id} accepted_fixture is not authorized by "
                    f"dependency decision {dependency_decision_id or '<missing>'}"
                )
            continue
        if kind == "source_derived_fallback":
            dependency_decision_id = wiring.get("dependencyDecisionId")
            decision = fallback_decisions.get(dependency_decision_id)
            fallback = decision.get("migrationFallback", {}) if decision else {}
            if not decision or acceptance_id not in fallback.get("acceptanceIds", []):
                errors.append(
                    f"implemented entry {acceptance_id} source_derived_fallback is not authorized by "
                    f"blocked dependency decision {dependency_decision_id or '<missing>'}"
                )
            if entry.get("productionReadiness") != "blocked_by_dependency":
                errors.append(
                    f"implemented entry {acceptance_id} source_derived_fallback must set "
                    "productionReadiness=blocked_by_dependency"
                )
            compact_binding = binding.replace(" ", "")
            technical_tokens = ("notimplementederror", "unsupportedoperationexception", "blockedrepository")
            if any(token in compact_binding for token in technical_tokens):
                errors.append(
                    f"implemented entry {acceptance_id} source_derived_fallback uses a technical unavailable binding"
                )
            continue
        blocking_decisions = [
            decision for decision in fallback_decisions.values()
            if acceptance_id in decision.get("migrationFallback", {}).get("acceptanceIds", [])
        ]
        if blocking_decisions:
            errors.append(
                f"implemented entry {acceptance_id} must cite source_derived_fallback for blocked dependency "
                f"{blocking_decisions[0].get('id')}"
            )
        found = sorted(token for token in PRODUCTION_PLACEHOLDERS if token in kind or token in binding)
        if found:
            errors.append(
                f"implemented entry {acceptance_id} uses non-production {found[0]} wiring: "
                f"{wiring.get('binding', '')}"
            )
        if kind != "production":
            errors.append(f"implemented entry {acceptance_id} productionWiring.implementationKind must be production")
    return errors


def _validate_result(
    document: dict[str, Any],
    contract: dict[str, Any] | None = None,
    ledger: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    _require_keys(
        document,
        (
            "schemaVersion", "contractRef", "ledgerRef", "finalStatus", "acceptedDifferences",
            "layoutResults", "platformCapabilityResults", "checks", "acceptanceResults",
        ),
        "result",
        errors,
    )
    if document.get("schemaVersion") != "2.0":
        errors.append("result.schemaVersion must be 2.0")
    if document.get("finalStatus") not in RESULT_STATUSES:
        errors.append(
            f"result.finalStatus must be one of: {', '.join(sorted(RESULT_STATUSES))}"
        )
    checks = document.get("checks")
    results = document.get("acceptanceResults")
    if not isinstance(checks, list):
        errors.append("result.checks must be an array")
        checks = []
    if not isinstance(results, list):
        errors.append("result.acceptanceResults must be an array")
        results = []
    check_by_id = {item.get("id"): item for item in checks if isinstance(item, dict) and item.get("id")}
    layout_contracts = _critical_layout_contracts(contract)
    layout_results = document.get("layoutResults")
    if not isinstance(layout_results, list):
        errors.append("result.layoutResults must be an array")
        layout_results = []
    seen_layout_results: set[str] = set()
    for index, layout_result in enumerate(layout_results):
        prefix = f"layoutResults[{index}]"
        if not isinstance(layout_result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(layout_result, ("layoutContractId", "status", "evidenceIds"), prefix, errors)
        layout_id = layout_result.get("layoutContractId")
        if not isinstance(layout_id, str) or not layout_id:
            errors.append(f"{prefix}.layoutContractId must be non-empty")
            continue
        if layout_id in seen_layout_results:
            errors.append(f"duplicate layout result: {layout_id}")
        seen_layout_results.add(layout_id)
        if contract is not None and layout_id not in layout_contracts:
            errors.append(f"layout result references unknown critical layout contract: {layout_id}")
        if layout_result.get("status") not in LAYOUT_RESULT_STATUSES:
            errors.append(f"layout result {layout_id} has invalid status")
        evidence_ids = layout_result.get("evidenceIds")
        if not _non_empty_list(evidence_ids):
            errors.append(f"layout result {layout_id}.evidenceIds must be non-empty")
            continue
        for evidence_id in evidence_ids:
            check = check_by_id.get(evidence_id)
            if check is None:
                errors.append(f"layout result {layout_id} references missing evidence: {evidence_id}")
                continue
            if layout_id not in check.get("layoutContractIds", []):
                errors.append(f"layout evidence {evidence_id} does not cover layout contract {layout_id}")
    if contract is not None:
        for layout_id in set(layout_contracts) - seen_layout_results:
            errors.append(f"missing layout result for critical layout contract: {layout_id}")

    platform_decisions = _platform_capability_decisions(contract)
    platform_results = document.get("platformCapabilityResults")
    if not isinstance(platform_results, list):
        errors.append("result.platformCapabilityResults must be an array")
        platform_results = []
    seen_platform_results: set[str] = set()
    platform_result_by_id: dict[str, dict[str, Any]] = {}
    for index, platform_result in enumerate(platform_results):
        prefix = f"platformCapabilityResults[{index}]"
        if not isinstance(platform_result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            platform_result,
            ("capabilityDecisionId", "status", "runtimeVerified", "evidenceIds"),
            prefix,
            errors,
        )
        decision_id = platform_result.get("capabilityDecisionId")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.capabilityDecisionId must be non-empty")
            continue
        if decision_id in seen_platform_results:
            errors.append(f"duplicate platform capability result: {decision_id}")
        seen_platform_results.add(decision_id)
        platform_result_by_id[decision_id] = platform_result
        decision = platform_decisions.get(decision_id)
        if contract is not None and decision is None:
            errors.append(f"{prefix} references unknown capability decision: {decision_id}")
        if platform_result.get("status") not in PLATFORM_RESULT_STATUSES:
            errors.append(f"{prefix}.status is invalid")
        if not isinstance(platform_result.get("runtimeVerified"), bool):
            errors.append(f"{prefix}.runtimeVerified must be boolean")
        evidence_ids = platform_result.get("evidenceIds")
        if not _non_empty_list(evidence_ids):
            errors.append(f"{prefix}.evidenceIds must be non-empty")
            continue
        for evidence_id in evidence_ids:
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")
    if contract is not None:
        for decision_id, decision in platform_decisions.items():
            if decision.get("selectedRoute") == "out_of_scope":
                continue
            if decision_id not in seen_platform_results:
                errors.append(
                    f"missing platform capability result for decision: {decision_id}"
                )
    accepted_differences = document.get("acceptedDifferences")
    if not isinstance(accepted_differences, list):
        errors.append("result.acceptedDifferences must be an array")
        accepted_differences = []
    difference_by_decision: dict[str, dict[str, Any]] = {}
    fixture_decisions = _accepted_fixture_decisions(contract)
    for index, difference in enumerate(accepted_differences):
        prefix = f"acceptedDifferences[{index}]"
        if not isinstance(difference, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            difference,
            (
                "dependencyDecisionId", "kind", "missingCapabilities", "userImpact",
                "notEvaluatedChecks", "evidenceIds",
            ),
            prefix,
            errors,
        )
        decision_id = difference.get("dependencyDecisionId")
        difference_by_decision[str(decision_id)] = difference
        if difference.get("kind") != "accepted_fixture":
            errors.append(f"{prefix}.kind must be accepted_fixture")
        decision = fixture_decisions.get(decision_id)
        if not decision:
            errors.append(f"{prefix} references unauthorized fixture decision: {decision_id}")
        else:
            if set(difference.get("missingCapabilities", [])) != set(decision.get("missingCapabilities", [])):
                errors.append(f"{prefix}.missingCapabilities must match the contract decision")
            if difference.get("userImpact") != decision.get("userImpact"):
                errors.append(f"{prefix}.userImpact must match the contract decision")
        for field in ("missingCapabilities", "notEvaluatedChecks", "evidenceIds"):
            if not _non_empty_list(difference.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty")
        if not difference.get("userImpact"):
            errors.append(f"{prefix}.userImpact is required")
        for evidence_id in difference.get("evidenceIds", []):
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")
        not_evaluated = set(difference.get("notEvaluatedChecks", []))
        for check in checks:
            if not isinstance(check, dict) or check.get("kind") not in not_evaluated:
                continue
            if check.get("executed") is True and check.get("exitCode") == 0:
                errors.append(
                    f"{prefix}.notEvaluatedChecks includes {check.get('kind')} but result claims a passing check"
                )

    if isinstance(ledger, dict):
        used_fixture_decisions = {
            entry.get("productionWiring", {}).get("dependencyDecisionId")
            for entry in ledger.get("entries", [])
            if isinstance(entry, dict)
            and isinstance(entry.get("productionWiring"), dict)
            and entry["productionWiring"].get("implementationKind") == "accepted_fixture"
        }
        for decision_id in used_fixture_decisions:
            if decision_id not in difference_by_decision:
                errors.append(f"accepted fixture decision {decision_id} is missing an accepted difference")

    migration_fallbacks = document.get("migrationFallbacks", [])
    if not isinstance(migration_fallbacks, list):
        errors.append("result.migrationFallbacks must be an array")
        migration_fallbacks = []
    fallback_by_decision: dict[str, dict[str, Any]] = {}
    fallback_decisions = _migration_fallback_decisions(contract)
    for index, fallback_result in enumerate(migration_fallbacks):
        prefix = f"migrationFallbacks[{index}]"
        if not isinstance(fallback_result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            fallback_result,
            (
                "dependencyDecisionId", "kind", "missingCapabilities", "userImpact",
                "notEvaluatedChecks", "evidenceIds", "replacementRequired",
            ),
            prefix,
            errors,
        )
        decision_id = fallback_result.get("dependencyDecisionId")
        fallback_by_decision[str(decision_id)] = fallback_result
        decision = fallback_decisions.get(decision_id)
        contract_fallback = decision.get("migrationFallback", {}) if decision else {}
        if fallback_result.get("kind") != "source_derived_fallback":
            errors.append(f"{prefix}.kind must be source_derived_fallback")
        if not decision:
            errors.append(f"{prefix} references unauthorized migration fallback decision: {decision_id}")
        else:
            if set(fallback_result.get("missingCapabilities", [])) != set(contract_fallback.get("missingCapabilities", [])):
                errors.append(f"{prefix}.missingCapabilities must match the contract migrationFallback")
            if fallback_result.get("userImpact") != contract_fallback.get("userImpact"):
                errors.append(f"{prefix}.userImpact must match the contract migrationFallback")
        if fallback_result.get("replacementRequired") is not True:
            errors.append(f"{prefix}.replacementRequired must be true")
        for field in ("missingCapabilities", "notEvaluatedChecks", "evidenceIds"):
            if not _non_empty_list(fallback_result.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty")
        for evidence_id in fallback_result.get("evidenceIds", []):
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")

    used_migration_fallbacks: set[str] = set()
    if isinstance(ledger, dict):
        used_migration_fallbacks = {
            entry.get("productionWiring", {}).get("dependencyDecisionId")
            for entry in ledger.get("entries", [])
            if isinstance(entry, dict)
            and isinstance(entry.get("productionWiring"), dict)
            and entry["productionWiring"].get("implementationKind") == "source_derived_fallback"
        }
        for decision_id in used_migration_fallbacks:
            if decision_id not in fallback_by_decision:
                errors.append(f"migration fallback decision {decision_id} is missing migrationFallbacks evidence")
    if used_migration_fallbacks and document.get("finalStatus") == "PASS":
        errors.append("final PASS is forbidden while a source-derived migration fallback requires replacement")

    if document.get("finalStatus") == "PASS":
        if not checks:
            errors.append("PASS requires executed validation checks")
        if not results:
            errors.append("PASS requires acceptance results")
        for check in checks:
            if not isinstance(check, dict):
                errors.append("PASS contains a malformed check")
                continue
            if check.get("executed") is not True:
                errors.append(f"PASS check {check.get('id')} must be executed")
            if check.get("exitCode") != 0:
                errors.append(f"PASS check {check.get('id')} must have exitCode 0")
            if not check.get("logPath"):
                errors.append(f"PASS check {check.get('id')} must record logPath")
        for result in results:
            if not isinstance(result, dict):
                errors.append("PASS contains a malformed acceptance result")
                continue
            if result.get("status") != "PASS":
                errors.append(f"final PASS contains non-PASS acceptance item: {result.get('acceptanceId')}")
            evidence_ids = result.get("evidenceIds")
            if not _non_empty_list(evidence_ids):
                errors.append(f"PASS acceptance item {result.get('acceptanceId')} has no evidenceIds")
                continue
            for evidence_id in evidence_ids:
                if evidence_id not in check_by_id:
                    errors.append(
                        f"PASS acceptance item {result.get('acceptanceId')} references missing evidence: {evidence_id}"
                    )
        layout_result_by_id = {
            item.get("layoutContractId"): item
            for item in layout_results
            if isinstance(item, dict) and item.get("layoutContractId")
        }
        for layout_id, layout_contract in layout_contracts.items():
            layout_result = layout_result_by_id.get(layout_id)
            if not isinstance(layout_result, dict) or layout_result.get("status") != "PASS":
                errors.append(f"final PASS requires PASS layout result for {layout_id}")
                continue
            passing_layout_checks = []
            for evidence_id in layout_result.get("evidenceIds", []):
                check = check_by_id.get(evidence_id)
                if not isinstance(check, dict):
                    continue
                if (
                    check.get("kind") in LAYOUT_CHECK_KINDS
                    and check.get("executed") is True
                    and check.get("exitCode") == 0
                    and layout_id in check.get("layoutContractIds", [])
                    and set(check.get("acceptanceIds", [])) & set(layout_contract.get("acceptanceIds", []))
                ):
                    passing_layout_checks.append(check)
            if not passing_layout_checks:
                errors.append(
                    f"final PASS layout contract {layout_id} requires executed ui-structure or ui-runtime evidence"
                )
        if isinstance(ledger, dict):
            ledger_layout_by_id = {
                item.get("layoutContractId"): item
                for item in ledger.get("layoutMappings", [])
                if isinstance(item, dict) and item.get("layoutContractId")
            }
            for layout_id in layout_contracts:
                mapping = ledger_layout_by_id.get(layout_id)
                if not isinstance(mapping, dict) or mapping.get("status") != "implemented":
                    errors.append(f"final PASS requires implemented ledger layout mapping for {layout_id}")
        if isinstance(contract, dict):
            for decision_id, decision in platform_decisions.items():
                if decision.get("selectedRoute") not in PRODUCTION_PLATFORM_ROUTES:
                    continue
                platform_result = platform_result_by_id.get(decision_id)
                if not isinstance(platform_result, dict) or platform_result.get("status") != "PASS":
                    errors.append(
                        f"final PASS requires PASS platform capability result for {decision_id}"
                    )
                    continue
                if (
                    decision.get("runtimeVerificationRequired") is True
                    and platform_result.get("runtimeVerified") is not True
                ):
                    errors.append(
                        f"final PASS requires runtime verification for platform capability {decision_id}"
                    )
                runtime_check_kinds = set(decision.get("runtimeChecks", []))
                if not any(
                    isinstance(check_by_id.get(evidence_id), dict)
                    and check_by_id[evidence_id].get("kind") in runtime_check_kinds
                    and check_by_id[evidence_id].get("executed") is True
                    and check_by_id[evidence_id].get("exitCode") == 0
                    and set(check_by_id[evidence_id].get("acceptanceIds", []))
                    & set(decision.get("acceptanceIds", []))
                    for evidence_id in platform_result.get("evidenceIds", [])
                ):
                    errors.append(
                        f"final PASS platform capability {decision_id} requires an executed "
                        "zero-exit runtime check"
                    )
            fullscreen_acceptance_ids = {
                item.get("id")
                for item in contract.get("acceptanceItems", [])
                if isinstance(item, dict)
                and "window-fullscreen-transition" in item.get("validation", [])
            }
            for acceptance_id in fullscreen_acceptance_ids:
                if not any(
                    isinstance(check, dict)
                    and check.get("kind") == "window-fullscreen-transition"
                    and acceptance_id in check.get("acceptanceIds", [])
                    and check.get("executed") is True
                    and check.get("exitCode") == 0
                    for check in checks
                ):
                    errors.append(
                        f"PASS acceptance item {acceptance_id} requires an executed "
                        "window-fullscreen-transition check"
                    )
    return errors


def validate_artifact(
    kind: str,
    document: Any,
    *,
    contract: dict[str, Any] | None = None,
    ledger: dict[str, Any] | None = None,
    artifact_root: Path | None = None,
) -> list[str]:
    if kind not in KINDS:
        return [f"unknown artifact kind: {kind}"]
    errors: list[str] = []
    obj = _require_object(document, kind, errors)
    if errors:
        return errors
    if kind == "contract":
        return _validate_contract(obj, artifact_root)
    if kind == "ledger":
        return _validate_ledger(obj, contract)
    return _validate_result(obj, contract, ledger)


def _read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", required=True, choices=sorted(KINDS))
    parser.add_argument("artifact", type=Path)
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.artifact.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read {args.artifact}: {exc}")
        return 2
    contract = None
    ledger = None
    if args.kind in {"ledger", "result"}:
        contract = _read_optional_json(args.artifact.parent / "migration_contract.json")
    if args.kind == "result":
        ledger = _read_optional_json(args.artifact.parent / "implementation_ledger.json")
    errors = validate_artifact(
        args.kind,
        document,
        contract=contract,
        ledger=ledger,
        artifact_root=args.artifact.parent,
    )
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(f"PASS: {args.kind} artifact is valid: {args.artifact}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

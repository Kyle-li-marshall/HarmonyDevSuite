#!/usr/bin/env python3
"""Upgrade a legacy report-shaped implementation ledger to canonical schema v3.1."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


NON_PRODUCTION_KINDS = {"fake", "fixture", "in_memory", "mock", "placeholder", "sample", "stub", "stub_handler"}
V2_STATUSES = {"not_started", "implemented", "partial", "blocked"}


def _slice_by_acceptance(contract: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in contract.get("acceptanceItems", []):
        if isinstance(item, dict) and item.get("id") and item.get("slice"):
            result[str(item["id"])] = str(item["slice"])
    for item in contract.get("slices", []):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        for acceptance_id in item.get("acceptanceIds", []):
            result[str(acceptance_id)] = str(item["id"])
    return result


def _targets(entry: dict[str, Any]) -> list[dict[str, str]]:
    existing = entry.get("targets")
    if isinstance(existing, list) and existing:
        return [item for item in existing if isinstance(item, dict)]
    files = entry.get("targetFiles") if isinstance(entry.get("targetFiles"), list) else []
    symbols = entry.get("targetSymbols") if isinstance(entry.get("targetSymbols"), list) else []
    source_set = str(entry.get("sourceSet") or "unknown")
    return [
        {
            "file": str(path),
            "symbol": str(symbols[index] if index < len(symbols) else symbols[0] if symbols else "unknown"),
            "sourceSet": source_set,
        }
        for index, path in enumerate(files)
    ]


def _behavior_placeholders(contract: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "behaviorId": str(behavior["id"]),
            "status": "not_started",
            "targets": [],
            "triggerTarget": "",
            "executionTarget": "",
            "inputMappings": [],
            "callEdgeMappings": [],
            "dataFlowMappings": [],
            "outcomeMappings": [],
            "effectMappings": [],
            "testRefs": [],
            "gateEvidence": [],
            "coveredAcceptanceIds": [],
            "blockerRefs": [],
        }
        for behavior in contract.get("behaviorContracts", [])
        if isinstance(behavior, dict) and behavior.get("id")
    ]


def _mapping_acceptance_ids(
    contract: dict[str, Any],
) -> dict[str, dict[str, set[str]]]:
    result: dict[str, dict[str, set[str]]] = {
        "uiNodeMappings": {},
        "behaviorMappings": {},
        "layoutMappings": {},
        "platformImplementations": {},
    }
    for behavior in contract.get("behaviorContracts", []):
        if isinstance(behavior, dict) and behavior.get("id"):
            result["behaviorMappings"][str(behavior["id"])] = {
                str(item)
                for item in behavior.get("acceptanceIds", [])
                if item
            }
    ui_contract = contract.get("uiContract", {})
    if isinstance(ui_contract, dict):
        for layout in ui_contract.get("criticalLayoutContracts", []):
            if isinstance(layout, dict) and layout.get("id"):
                result["layoutMappings"][str(layout["id"])] = {
                    str(item)
                    for item in layout.get("acceptanceIds", [])
                    if item
                }
        for screen in ui_contract.get("screens", []):
            if not isinstance(screen, dict):
                continue
            acceptance_ids = {
                str(item)
                for item in screen.get("acceptanceIds", [])
                if item
            }
            stack: list[dict[str, Any]] = []
            if isinstance(screen.get("root"), dict):
                stack.append(screen["root"])
            for attachment in screen.get("attachments", []):
                if isinstance(attachment, dict) and isinstance(attachment.get("root"), dict):
                    stack.append(attachment["root"])
            while stack:
                node = stack.pop()
                if node.get("id"):
                    result["uiNodeMappings"][str(node["id"])] = set(acceptance_ids)
                stack.extend(
                    child
                    for child in node.get("children", [])
                    if isinstance(child, dict)
                )
    for decision in contract.get("platformCapabilityDecisions", []):
        if isinstance(decision, dict) and decision.get("id"):
            result["platformImplementations"][str(decision["id"])] = {
                str(item)
                for item in decision.get("acceptanceIds", [])
                if item
            }
    return result


def _blocked_decision_refs(
    contract: dict[str, Any],
) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for decision in contract.get("dependencyDecisions", []):
        if (
            isinstance(decision, dict)
            and decision.get("id")
            and decision.get("decision") == "blocked"
        ):
            for acceptance_id in decision.get("acceptanceIds", []):
                result.setdefault(str(acceptance_id), set()).add(
                    f"decision:{decision['id']}"
                )
    for decision in contract.get("platformCapabilityDecisions", []):
        if (
            isinstance(decision, dict)
            and decision.get("id")
            and decision.get("selectedRoute") == "blocked"
        ):
            for acceptance_id in decision.get("acceptanceIds", []):
                result.setdefault(str(acceptance_id), set()).add(
                    f"decision:{decision['id']}"
                )
    return result


def _normalize_mapping_states(
    ledger: dict[str, Any],
    contract: dict[str, Any],
) -> None:
    acceptance_ids_by_mapping = _mapping_acceptance_ids(contract)
    blocker_refs_by_acceptance = _blocked_decision_refs(contract)
    id_fields = {
        "uiNodeMappings": "nodeId",
        "behaviorMappings": "behaviorId",
        "layoutMappings": "layoutContractId",
        "platformImplementations": "capabilityDecisionId",
    }
    for collection, id_field in id_fields.items():
        mappings = ledger.get(collection)
        if not isinstance(mappings, list):
            continue
        for mapping in mappings:
            if not isinstance(mapping, dict):
                continue
            applicable = acceptance_ids_by_mapping[collection].get(
                str(mapping.get(id_field) or ""),
                set(),
            )
            status = str(mapping.get("status") or "not_started")
            blocker_refs = sorted(
                {
                    ref
                    for acceptance_id in applicable
                    for ref in blocker_refs_by_acceptance.get(acceptance_id, set())
                }
            )
            if status == "implemented":
                mapping["coveredAcceptanceIds"] = sorted(applicable)
                mapping["blockerRefs"] = []
            elif status == "partial" and mapping.get("targets"):
                mapping["coveredAcceptanceIds"] = sorted(applicable)
                mapping["blockerRefs"] = blocker_refs
            elif status == "blocked" and blocker_refs:
                mapping["coveredAcceptanceIds"] = []
                mapping["blockerRefs"] = blocker_refs
            else:
                mapping["status"] = "not_started"
                mapping["coveredAcceptanceIds"] = []
                mapping["blockerRefs"] = []
                if collection == "uiNodeMappings":
                    for field in (
                        "targets",
                        "mappedAttrs",
                        "resourceMappings",
                        "gateEvidence",
                    ):
                        mapping[field] = []
                    mapping["stateHandling"] = ""
                elif collection == "behaviorMappings":
                    for field in (
                        "targets",
                        "inputMappings",
                        "callEdgeMappings",
                        "dataFlowMappings",
                        "outcomeMappings",
                        "effectMappings",
                        "testRefs",
                        "gateEvidence",
                    ):
                        mapping[field] = []
                    mapping["triggerTarget"] = ""
                    mapping["executionTarget"] = ""
                elif collection == "layoutMappings":
                    for field in (
                        "targets",
                        "stateHandling",
                        "variantHandling",
                        "gateEvidence",
                    ):
                        mapping[field] = []
                    mapping["mechanism"] = ""
                    mapping["scrollHandling"] = ""
                elif collection == "platformImplementations":
                    for field in (
                        "targets",
                        "sdkSymbolsUsed",
                        "testRefs",
                        "gateEvidence",
                    ):
                        mapping[field] = []
                    mapping["productionBinding"] = ""


def _normalize_entries(ledger: dict[str, Any]) -> None:
    allowed_entry_fields = {
        "acceptanceId",
        "sliceId",
        "status",
        "targets",
        "productionWiring",
        "productionReadiness",
        "testRefs",
        "gateEvidence",
    }
    allowed_wiring_fields = {
        "implementationKind",
        "dependencyDecisionId",
        "binding",
    }
    entries = ledger.get("entries")
    if not isinstance(entries, list):
        return
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for field in set(entry) - allowed_entry_fields:
            entry.pop(field, None)
        wiring = entry.get("productionWiring")
        if isinstance(wiring, dict):
            entry["productionWiring"] = {
                field: value
                for field, value in wiring.items()
                if field in allowed_wiring_fields
            }


def upgrade_ledger_document(legacy: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    if (
        legacy.get("schemaVersion") in {"2.0", "3.0", "3.1"}
        and isinstance(legacy.get("entries"), list)
    ):
        upgraded = dict(legacy)
        upgraded["schemaVersion"] = "3.1"
        upgraded["contractSchemaVersion"] = "3.0"
        upgraded.setdefault("uiNodeMappings", [])
        upgraded.setdefault("behaviorMappings", _behavior_placeholders(contract))
        upgraded.setdefault("layoutMappings", [])
        upgraded.setdefault("platformImplementations", [])
        _normalize_mapping_states(upgraded, contract)
        _normalize_entries(upgraded)
        return upgraded

    raw_entries = legacy.get("acceptanceItems")
    if not isinstance(raw_entries, list):
        raw_entries = legacy.get("entries")
    if not isinstance(raw_entries, list):
        raw_entries = []

    slice_lookup = _slice_by_acceptance(contract)
    entries: list[dict[str, Any]] = []
    for raw in raw_entries:
        if not isinstance(raw, dict) or not raw.get("id") and not raw.get("acceptanceId"):
            continue
        acceptance_id = str(raw.get("acceptanceId") or raw.get("id"))
        targets = _targets(raw)
        test_refs = raw.get("testRefs") if isinstance(raw.get("testRefs"), list) else raw.get("tests", [])
        gate_evidence = raw.get("gateEvidence") if isinstance(raw.get("gateEvidence"), list) else raw.get("gateLogs", [])
        wiring = raw.get("productionWiring") if isinstance(raw.get("productionWiring"), dict) else {}
        wiring_kind = str(wiring.get("implementationKind") or "unknown").lower()
        requested_status = str(raw.get("status") or "not_started").lower()
        if requested_status not in V2_STATUSES:
            requested_status = "partial"
        status = requested_status
        if status == "implemented" and (
            wiring_kind != "production"
            or wiring_kind in NON_PRODUCTION_KINDS
            or not targets
            or not test_refs
            or not gate_evidence
        ):
            status = "partial"
        entries.append({
            "acceptanceId": acceptance_id,
            "sliceId": str(raw.get("sliceId") or raw.get("slice") or slice_lookup.get(acceptance_id) or "unknown"),
            "status": status,
            "targets": targets,
            "productionWiring": wiring,
            "testRefs": list(test_refs) if isinstance(test_refs, list) else [],
            "gateEvidence": list(gate_evidence) if isinstance(gate_evidence, list) else [],
        })

    upgraded = {
        "schemaVersion": "3.1",
        "contractSchemaVersion": "3.0",
        "contractRef": "migration_contract.json",
        "uiNodeMappings": [],
        "behaviorMappings": _behavior_placeholders(contract),
        "layoutMappings": [],
        "platformImplementations": [],
        "entries": entries,
    }
    _normalize_mapping_states(upgraded, contract)
    _normalize_entries(upgraded)
    return upgraded


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or args.ledger
    legacy = json.loads(args.ledger.read_text(encoding="utf-8"))
    contract = json.loads(args.contract.read_text(encoding="utf-8"))
    upgraded = upgrade_ledger_document(legacy, contract)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(upgraded, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

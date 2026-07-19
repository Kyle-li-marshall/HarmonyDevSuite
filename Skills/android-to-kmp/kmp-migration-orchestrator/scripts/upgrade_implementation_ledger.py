#!/usr/bin/env python3
"""Upgrade a legacy report-shaped implementation ledger to canonical schema v2."""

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


def upgrade_ledger_document(legacy: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    if legacy.get("schemaVersion") == "2.0" and isinstance(legacy.get("entries"), list):
        upgraded = dict(legacy)
        upgraded.setdefault("layoutMappings", [])
        upgraded.setdefault("platformImplementations", [])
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
            "notes": raw.get("notes", []),
        })

    return {
        "schemaVersion": "2.0",
        "contractRef": "migration_contract.json",
        "layoutMappings": [],
        "platformImplementations": [],
        "entries": entries,
    }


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

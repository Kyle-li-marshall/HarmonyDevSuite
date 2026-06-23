from __future__ import annotations
import json
from pathlib import Path


def convert_intents_to_testcases(
    intents_path: str | Path,
    output_path: str | Path,
    selected_ids: list[str] | None = None,
) -> dict:
    with open(intents_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    app_package = data.get("app_package_name", "")
    independent = data.get("independent_intents", [])
    if not independent and data.get("test_intents"):
        independent = data.get("test_intents", [])
    setup_list = data.get("setup_intents", [])
    dependent = data.get("dependent_intents", [])

    setup_map: dict[str, dict] = {}
    for s in setup_list:
        setup_map[s["id"]] = s

    testcases: list[dict] = []
    stats = {"total": 0, "independent": 0, "setup_dependent": 0, "skipped_blocked": 0}

    for intent in independent:
        if selected_ids and intent["id"] not in selected_ids:
            continue
        tc = _build_testcase(intent, app_package, setup_steps="")
        testcases.append(tc)
        stats["independent"] += 1
        stats["total"] += 1

    for intent in dependent:
        if selected_ids and intent["id"] not in selected_ids:
            continue
        dep_ids = intent.get("depends_on_setup", [])
        setup_steps_parts = []
        for sid in dep_ids:
            s = setup_map.get(sid)
            if s:
                setup_steps_parts.append(s["steps"])
        combined_setup = "，".join(setup_steps_parts) if setup_steps_parts else ""
        tc = _build_testcase(intent, app_package, setup_steps=combined_setup)
        testcases.append(tc)
        stats["setup_dependent"] += 1
        stats["total"] += 1

    stats["skipped_blocked"] = len(data.get("blocked_intents", []))

    with open(output_path, "w", encoding="utf-8") as f:
        for tc in testcases:
            f.write(json.dumps(tc, ensure_ascii=False) + "\n")

    return stats


def _build_testcase(intent: dict, app_package: str, setup_steps: str) -> dict:
    description = intent.get("description") or intent.get("feature_path", "")
    steps = intent.get("steps", "")
    if isinstance(steps, list):
        steps = "，".join(str(step) for step in steps)
    expected_results = intent.get("expected_results")
    if expected_results:
        expected_text = "，".join(str(item) for item in expected_results) if isinstance(expected_results, list) else str(expected_results)
        description = f"{description}\n预期结果：{expected_text}" if description else f"预期结果：{expected_text}"
    return {
        "uuid": intent["id"],
        "case_name": intent.get("title") or intent.get("feature_path", intent.get("id", "")),
        "description": description,
        "app_package": app_package,
        "setup": setup_steps,
        "test_steps": steps,
        "intent_metadata": {
            "source_file": intent.get("source_file", ""),
            "raw_identifier": intent.get("raw_identifier", ""),
            "feature_path": intent.get("feature_path", ""),
            "domain": intent.get("domain", ""),
        },
    }


def get_intents_summary(intents_path: str | Path) -> dict:
    with open(intents_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    domains: dict[str, dict] = {}
    flat_intents = data.get("test_intents", [])

    for intent in flat_intents:
        d = intent.get("domain") or intent.get("feature_path", "test_intents").split(">")[0].strip() or "test_intents"
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        steps = intent.get("steps", "")
        steps_preview = "，".join(str(step) for step in steps) if isinstance(steps, list) else str(steps)
        domains[d]["independent"].append({
            "id": intent["id"],
            "feature_path": intent.get("feature_path", ""),
            "title": intent.get("title", ""),
            "steps_preview": steps_preview[:120],
        })

    for intent in data.get("independent_intents", []):
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        domains[d]["independent"].append({
            "id": intent["id"],
            "feature_path": intent.get("feature_path", ""),
            "steps_preview": intent.get("steps", "")[:120],
        })

    for intent in data.get("setup_intents", []):
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        domains[d]["setup"].append({
            "id": intent["id"],
            "description": intent.get("description", ""),
            "steps_preview": intent.get("steps", "")[:120],
        })

    for intent in data.get("dependent_intents", []):
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        domains[d]["dependent"].append({
            "id": intent["id"],
            "feature_path": intent.get("feature_path", ""),
            "depends_on_setup": intent.get("depends_on_setup", []),
            "steps_preview": intent.get("steps", "")[:120],
        })

    for intent in data.get("blocked_intents", []):
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        domains[d]["blocked"].append({
            "id": intent.get("id", ""),
            "feature_path": intent.get("feature_path", ""),
            "reason": intent.get("reason", ""),
        })

    return {
        "statistics": data.get("statistics", {}) or {"total": len(flat_intents), "independent": len(flat_intents)},
        "app_package_name": data.get("app_package_name", ""),
        "domains": list(domains.values()),
    }

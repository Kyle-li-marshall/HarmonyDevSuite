from __future__ import annotations
from typing import Optional, List, Dict, Any
import json
import re
from pathlib import Path


DEFAULT_HARMONY_APP_PACKAGE = "com.example.harmonyapp"


def resolve_harmony_launch_config(target_project: str | Path) -> dict:
    """Resolve the installed Harmony app identity from project manifests."""
    root = Path(target_project).expanduser()
    app_manifest = root / "harmonyApp" / "AppScope" / "app.json5"
    module_manifest = root / "harmonyApp" / "entry" / "src" / "main" / "module.json5"
    bundle_name = ""
    ability_name = "EntryAbility"
    if app_manifest.is_file():
        match = re.search(r'["\']bundleName["\']\s*:\s*["\']([^"\']+)', app_manifest.read_text(encoding="utf-8"))
        if match:
            bundle_name = match.group(1).strip()
    if module_manifest.is_file():
        match = re.search(r'["\']mainElement["\']\s*:\s*["\']([^"\']+)', module_manifest.read_text(encoding="utf-8"))
        if match:
            ability_name = match.group(1).strip() or ability_name
    return {"bundle_name": bundle_name, "ability_name": ability_name}


def _intent_id(intent: dict) -> str:
    return str(
        intent.get("id")
        or intent.get("intent_id")
        or intent.get("intentId")
        or intent.get("test_id")
        or intent.get("testId")
        or intent.get("case_id")
        or intent.get("caseId")
        or ""
    )


def _flat_intents(data: dict) -> list[dict]:
    return data.get("test_intents") or data.get("testIntents") or data.get("intents") or []


def convert_intents_to_testcases(
    intents_path: str | Path,
    output_path: str | Path,
    selected_ids: Optional[List[str]] = None,
    app_package_override: Optional[str] = None,
    ability_name: str = "EntryAbility",
) -> dict:
    with open(intents_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    source_app_package = data.get("app_package_name") or data.get("appPackageName") or ""
    app_package = app_package_override or source_app_package or DEFAULT_HARMONY_APP_PACKAGE
    independent = data.get("independent_intents") or data.get("independentIntents") or []
    if not independent:
        independent = _flat_intents(data)
    setup_list = data.get("setup_intents") or data.get("setupIntents") or []
    dependent = data.get("dependent_intents") or data.get("dependentIntents") or []

    setup_map: Dict[str, dict] = {}
    for s in setup_list:
        sid = _intent_id(s)
        if sid:
            setup_map[sid] = s

    testcases: List[dict] = []
    stats = {"total": 0, "independent": 0, "setup_dependent": 0, "skipped_blocked": 0}

    for intent in independent:
        iid = _intent_id(intent)
        if selected_ids and iid not in selected_ids:
            continue
        tc = _build_testcase(intent, app_package, setup_steps="", ability_name=ability_name, source_app_package=source_app_package)
        testcases.append(tc)
        stats["independent"] += 1
        stats["total"] += 1

    for intent in dependent:
        iid = _intent_id(intent)
        if selected_ids and iid not in selected_ids:
            continue
        dep_ids = intent.get("depends_on_setup", [])
        setup_steps_parts = []
        for sid in dep_ids:
            s = setup_map.get(sid)
            if s:
                setup_steps_parts.append(s["steps"])
        combined_setup = "，".join(setup_steps_parts) if setup_steps_parts else ""
        tc = _build_testcase(intent, app_package, setup_steps=combined_setup, ability_name=ability_name, source_app_package=source_app_package)
        testcases.append(tc)
        stats["setup_dependent"] += 1
        stats["total"] += 1

    stats["skipped_blocked"] = len(data.get("blocked_intents") or data.get("blockedIntents") or [])

    with open(output_path, "w", encoding="utf-8") as f:
        for tc in testcases:
            f.write(json.dumps(tc, ensure_ascii=False) + "\n")

    return stats


def _build_testcase(
    intent: dict,
    app_package: str,
    setup_steps: str,
    ability_name: str = "EntryAbility",
    source_app_package: str = "",
) -> dict:
    description = intent.get("description") or intent.get("feature_path") or intent.get("featurePath", "")
    steps = intent.get("steps", "")
    if isinstance(steps, list):
        steps = "，".join(str(step) for step in steps)
    open_app_step = (
        f"目标应用已由系统预启动，鸿蒙Bundle Name为{app_package}，默认Ability为{ability_name}；"
        "不要使用Android包名查询或启动应用；"
        "KMP Harmony本身可以是视频播放应用，Live页面、视频列表和搜索图标均可属于目标应用；"
        "不得仅因界面类似YouTube或NewPipe而返回桌面，也不要通过桌面图标坐标反复寻找或启动其他应用；"
        "若目标页面已显示则直接执行测试步骤"
    )
    steps = f"{open_app_step}，{steps}" if steps else open_app_step
    expected_results = intent.get("expected_results") or intent.get("expectedResults")
    if expected_results:
        expected_text = "，".join(str(item) for item in expected_results) if isinstance(expected_results, list) else str(expected_results)
        description = f"{description}\n预期结果：{expected_text}" if description else f"预期结果：{expected_text}"
    return {
        "uuid": _intent_id(intent),
        "case_name": intent.get("title") or intent.get("name") or intent.get("feature_path") or intent.get("featurePath") or _intent_id(intent),
        "description": description,
        "app_package": app_package,
        "ability_name": ability_name,
        "setup": setup_steps,
        "test_steps": steps,
        "intent_metadata": {
            "source_file": intent.get("source_file") or intent.get("sourceFile", ""),
            "raw_identifier": intent.get("raw_identifier") or intent.get("rawIdentifier", ""),
            "feature_path": intent.get("feature_path") or intent.get("featurePath", ""),
            "domain": intent.get("domain", ""),
            "source_app_package": source_app_package,
        },
    }


def get_intents_summary(intents_path: str | Path) -> dict:
    with open(intents_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    domains: Dict[str, dict] = {}
    flat_intents = _flat_intents(data)

    for intent in flat_intents:
        feature_path = intent.get("feature_path") or intent.get("featurePath", "")
        d = intent.get("domain") or feature_path.split(">")[0].strip() or "test_intents"
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        steps = intent.get("steps", "")
        steps_preview = "，".join(str(step) for step in steps) if isinstance(steps, list) else str(steps)
        domains[d]["independent"].append({
            "id": _intent_id(intent),
            "feature_path": feature_path,
            "title": intent.get("title") or intent.get("name", ""),
            "steps_preview": steps_preview[:120],
        })

    for intent in data.get("independent_intents") or data.get("independentIntents") or []:
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        steps = intent.get("steps", "")
        steps_preview = "，".join(str(step) for step in steps) if isinstance(steps, list) else str(steps)
        domains[d]["independent"].append({
            "id": _intent_id(intent),
            "feature_path": intent.get("feature_path") or intent.get("featurePath", ""),
            "steps_preview": steps_preview[:120],
        })

    for intent in data.get("setup_intents") or data.get("setupIntents") or []:
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        steps = intent.get("steps", "")
        steps_preview = "，".join(str(step) for step in steps) if isinstance(steps, list) else str(steps)
        domains[d]["setup"].append({
            "id": _intent_id(intent),
            "description": intent.get("description", ""),
            "steps_preview": steps_preview[:120],
        })

    for intent in data.get("dependent_intents") or data.get("dependentIntents") or []:
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        steps = intent.get("steps", "")
        steps_preview = "，".join(str(step) for step in steps) if isinstance(steps, list) else str(steps)
        domains[d]["dependent"].append({
            "id": _intent_id(intent),
            "feature_path": intent.get("feature_path") or intent.get("featurePath", ""),
            "depends_on_setup": intent.get("depends_on_setup") or intent.get("dependsOnSetup", []),
            "steps_preview": steps_preview[:120],
        })

    for intent in data.get("blocked_intents") or data.get("blockedIntents") or []:
        d = intent.get("domain", "unknown")
        if d not in domains:
            domains[d] = {"domain": d, "independent": [], "setup": [], "dependent": [], "blocked": []}
        domains[d]["blocked"].append({
            "id": _intent_id(intent),
            "feature_path": intent.get("feature_path") or intent.get("featurePath", ""),
            "reason": intent.get("reason", ""),
        })

    return {
        "statistics": data.get("statistics", {}) or {
            "total": data.get("metadata", {}).get("total_intents", len(flat_intents)),
            "independent": len(flat_intents),
        },
        "app_package_name": data.get("app_package_name") or data.get("appPackageName", ""),
        "domains": list(domains.values()),
    }

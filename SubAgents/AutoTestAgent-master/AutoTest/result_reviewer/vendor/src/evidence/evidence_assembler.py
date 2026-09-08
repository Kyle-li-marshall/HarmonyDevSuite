from __future__ import annotations
import json
import re
from pathlib import Path

from src.core.schemas import (
    CaseInput,
    Disposition,
    EvidencePackage,
    default_evidence_package,
)
from src.evidence.target_data_provider import (
    TargetDataProvider,
    get_default_providers,
)


_INJECTION_KEYWORDS = (
    "insert", "inject", "preset", "force", "videoid", "aweme", "feed_debug",
    "强插", "预置", "注入", "调试",
)
_INJECTION_TOOL_DENYLIST = frozenset({
    "load_skill", "read_skill_reference", "summary",
})
_READONLY_SHELL_CMDS = frozenset({
    "cat", "sed", "grep", "rg", "head", "tail", "less", "more", "find", "ls",
})
_SHELL_COMMAND_KEYS = ("command", "cmd", "shell_command", "script")
_TIMEOUT_MARKERS = ("timeout", "超时")
_FAILURE_MARKERS = ("traceback", "exception", "失败")
_RESULT_SUMMARY_MAX = 200


def assemble_evidence_pkg(
    case: CaseInput,
    disposition: Disposition,
    tool_calls: list[dict],
    layout_result: dict,
    assertions: dict,
    screenshots: dict[str, str],
    vl_visual_matches: list[dict] | None = None,
    target_data_providers: list[TargetDataProvider] | None = None,
) -> EvidencePackage:
    pkg = default_evidence_package()
    pkg["uuid"] = case["uuid"]
    pkg["case_name"] = case["case_name"]
    pkg["original_status"] = case["status"]
    pkg["duration_seconds"] = case["duration_seconds"]
    pkg["disposition"] = disposition

    pkg["layout_available"] = bool(layout_result.get("layout_available", False))
    pkg["frame_diff_summary"] = layout_result.get("frame_diff_summary")
    pkg["pre_elements"] = layout_result.get("pre_elements", []) or []
    pkg["post_elements"] = layout_result.get("post_elements", []) or []

    pkg["tool_calls"] = tool_calls or []
    pkg["assertion_semantics"] = assertions.get("assertion_semantics", []) or []

    pkg["tool_facts"] = _build_tool_facts(tool_calls)

    target_truth, target_notes = _build_target_truth(
        case["spec"],
        tool_calls,
        vl_visual_matches,
        target_data_providers,
    )
    pkg["target_truth"] = target_truth

    pkg["screenshot_paths_mapped"] = dict(screenshots or {})

    pkg["agent_claims"] = _build_agent_claims(case, tool_calls)
    pkg["observed"] = _build_observed(tool_calls, screenshots)
    pkg["verified"] = _build_verified(layout_result, vl_visual_matches)

    pkg["missing_evidence_notes"] = _build_missing_notes(
        layout_result=layout_result,
        screenshots=screenshots,
        target_truth=target_truth,
        target_notes=target_notes,
        tool_calls=tool_calls,
        assertions=assertions,
    )

    return pkg


def write_evidence_package(
    evidence: EvidencePackage,
    output_path: str,
) -> Path:
    out = Path(output_path) / "evidence-packages"
    out.mkdir(parents=True, exist_ok=True)
    file_path = out / f"{evidence['uuid']}.json"
    file_path.write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return file_path


def get_evidence_package_size_bytes(evidence: EvidencePackage) -> int:
    return len(json.dumps(evidence, ensure_ascii=False).encode("utf-8"))


def _build_agent_claims(case: CaseInput, tool_calls: list[dict]) -> dict:
    agent_log: list[dict] = []
    observations_description: list[str] = []
    for ev in case.get("events", []) or []:
        ev_type = ev.get("event_type") or ev.get("step_type") or ""
        is_thinking = ev_type in ("planner_thinking", "planner")
        is_obs = ev_type in ("planner_observation", "execute_agent_end")
        if not (is_thinking or is_obs):
            continue
        step = ev.get("step_number") or ev.get("step")
        content = ev.get("content") or ev.get("description") or ""
        if is_thinking and content:
            agent_log.append({"step": step, "content": content})
        elif is_obs and content:
            observations_description.append(content)
    for tc in tool_calls or []:
        note = tc.get("note") or tc.get("log") or ""
        if note:
            observations_description.append(str(note))
    return {
        "agent_log": agent_log,
        "observations_description": observations_description,
    }


def _build_observed(
    tool_calls: list[dict], screenshots: dict[str, str]
) -> dict:
    observed_tool_calls: list[dict] = []
    for tc in tool_calls or []:
        result = tc.get("result")
        cls, obj = _classify_result(result)
        rc = _returncode(obj)
        observed_tool_calls.append({
            "step": tc.get("step"),
            "tool": tc.get("tool") or "",
            "tool_args": tc.get("arguments") or {},
            "tool_result": _result_summary(result),
            "success": cls == "success",
            "tool_returncode": rc,
            "match_method": tc.get("match_method"),
        })
    return {
        "tool_calls": observed_tool_calls,
        "screenshot_paths": dict(screenshots or {}),
    }


def _build_verified(
    layout_result: dict,
    vl_visual_matches: list[dict] | None,
) -> dict:
    return {
        "layout_analysis": {
            "layout_available": bool(layout_result.get("layout_available", False)),
            "frame_diff_summary": layout_result.get("frame_diff_summary"),
            "pre_elements": layout_result.get("pre_elements", []) or [],
            "post_elements": layout_result.get("post_elements", []) or [],
        },
        "vl_augment_results": list(vl_visual_matches or []),
    }


def _build_target_truth(
    task_text: str,
    tool_calls: list[dict],
    vl_visual_matches: list[dict] | None,
    providers: list[TargetDataProvider] | None,
) -> tuple[dict, list[str]]:
    notes: list[str] = []
    target_ids: list[str] = []
    profiles: list[dict] = []

    active_providers = (
        providers if providers is not None else get_default_providers()
    )
    handled = False
    for provider in active_providers:
        try:
            if not provider.can_handle({}, task_text, tool_calls):
                continue
            handled = True
            ids = provider.extract_target_ids(task_text, tool_calls)
            for tid in ids:
                if tid not in target_ids:
                    target_ids.append(tid)
            fetched = provider.fetch_profiles(ids)
            profiles.extend(fetched)
            for p in fetched:
                status = p.get("fetch_status")
                if status in ("failed", "disabled", "no_data", "parse_failed"):
                    notes.append(
                        f"provider {provider.provider_name}: target_id "
                        f"{p.get('target_id')} fetch_status={status}"
                    )
        except Exception as e:
            notes.append(f"provider {provider.provider_name} error: {e}")

    target_truth = {
        "target_ids": target_ids,
        "profiles": profiles,
        "visual_candidates": [],
        "visual_matches": list(vl_visual_matches or []),
    }
    if not handled:
        notes.append("no target_truth — no provider matched")
    return target_truth, notes


def _build_missing_notes(
    *,
    layout_result: dict,
    screenshots: dict[str, str],
    target_truth: dict,
    target_notes: list[str],
    tool_calls: list[dict],
    assertions: dict,
) -> list[str]:
    notes: list[str] = []
    if not layout_result.get("layout_available"):
        notes.append("no layout data")
    if not screenshots:
        notes.append("no screenshots mapped")
    if not tool_calls:
        notes.append("no tool_calls provided")
    if not assertions.get("assertion_semantics"):
        notes.append("no assertion_semantics")
    if not target_truth.get("target_ids"):
        notes.append("no target_truth — no provider matched")
    notes.extend(target_notes)
    return notes


def _build_tool_facts(agent_tool_calls: list[dict]) -> list[dict]:
    facts: list[dict] = []
    for tc in agent_tool_calls or []:
        tool = tc.get("tool") or ""
        step = tc.get("step")
        mm = tc.get("match_method")
        result = tc.get("result")
        arguments = tc.get("arguments") or {}
        summary = _result_summary(result)
        cls, obj = _classify_result(result)
        rc = _returncode(obj)
        is_inj = _is_injection(tool, arguments, result)
        facts.append({
            "step": step,
            "tool": tool,
            "match_method": mm,
            "classification": cls,
            "returncode": rc,
            "result_summary": summary,
            "is_injection": is_inj,
        })
    return facts


def _json_obj(text: str):
    s = text.strip()
    if not (s.startswith("{") or s.startswith("[")):
        return None
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return None


def _returncode(obj) -> int | None:
    if not isinstance(obj, dict):
        return None
    rc = obj.get("returncode")
    if isinstance(rc, bool):
        return None
    if isinstance(rc, int):
        return rc
    if isinstance(rc, str) and rc.lstrip("-").isdigit():
        return int(rc)
    return None


def _classify_result(result) -> tuple[str, dict]:
    if result is None:
        return "missing", {}
    if isinstance(result, dict):
        text = json.dumps(result, ensure_ascii=False)
        obj = result
    elif isinstance(result, str):
        text = result
        obj = _json_obj(result)
    else:
        text = str(result)
        obj = None
    if text.strip() == "":
        return "missing", {}

    low = text.lower()
    if any(m in low for m in _TIMEOUT_MARKERS) or "超时" in text:
        return "timeout", (obj if isinstance(obj, dict) else {})
    if any(m in low for m in _FAILURE_MARKERS) or "失败" in text:
        return "failure", (obj if isinstance(obj, dict) else {})
    if isinstance(obj, dict):
        succ = obj.get("success")
        rc = _returncode(obj)
        if succ is False:
            return "failure", obj
        if rc is not None and rc != 0:
            return "failure", obj
        if succ is True or rc == 0:
            return "success", obj
        return "unknown", obj
    return "unknown", {}


def _result_summary(result) -> str:
    if result is None:
        return ""
    text = (
        result if isinstance(result, str)
        else json.dumps(result, ensure_ascii=False)
    )
    return text[:_RESULT_SUMMARY_MAX]


def _result_text(result) -> str:
    if result is None:
        return ""
    return (
        result if isinstance(result, str)
        else json.dumps(result, ensure_ascii=False)
    )


def _extract_command_text(tool: str, arguments, result=None) -> str:
    if isinstance(arguments, dict):
        for k in _SHELL_COMMAND_KEYS:
            v = arguments.get(k)
            if isinstance(v, str) and v.strip():
                return v
    elif isinstance(arguments, str) and arguments.strip():
        return arguments
    return ""


def _is_readonly_shell_command(command_text: str) -> bool:
    if not command_text or not command_text.strip():
        return False
    saw_segment = False
    for seg in re.split(r"[|&;]+", command_text):
        seg = seg.strip()
        if not seg:
            continue
        saw_segment = True
        first = seg.split()[0]
        base = first.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if base not in _READONLY_SHELL_CMDS:
            return False
    return saw_segment


def _is_injection(tool: str, arguments, result=None) -> bool:
    if not tool:
        return False
    tool_l = tool.lower()
    try:
        args_text = json.dumps(arguments, ensure_ascii=False)
    except (TypeError, ValueError):
        args_text = str(arguments)

    if tool_l == "run_shell_command":
        command_text = _extract_command_text(tool, arguments, result)
        if not command_text or _is_readonly_shell_command(command_text):
            return False

    parts = [tool, args_text]
    if tool_l not in _INJECTION_TOOL_DENYLIST:
        parts.append(_result_text(result))
    blob = " ".join(p for p in parts if p).lower()
    return any(kw.lower() in blob for kw in _INJECTION_KEYWORDS)

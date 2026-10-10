from __future__ import annotations

import urllib.error

from src.core.exceptions import LLMFailureError
from src.llm.llm_client import LLMClient
from src.llm.prompt_templates import build_e5_messages, parse_llm_json_response


_MAX_E5_ATTEMPTS = 3


def e5_classify(tool_calls: list[dict], llm_client: LLMClient) -> list[dict]:
    messages = build_e5_messages(tool_calls)
    last_error: Exception | None = None
    for _ in range(_MAX_E5_ATTEMPTS):
        try:
            response = llm_client.chat_completion_with_tools(messages, tools=[])
            content = response.content or ""
            parsed = parse_llm_json_response(content, required_keys=["tool_calls"])
            if "tool_calls" not in parsed:
                raise ValueError("response missing tool_calls key")
            return _merge_e5_markings(tool_calls, parsed["tool_calls"])
        except (ValueError, urllib.error.URLError) as e:
            last_error = e
            continue
    raise LLMFailureError(
        f"E.5 classification failed after {_MAX_E5_ATTEMPTS} attempts: {last_error}"
    )


_UI_TOOLS = frozenset({
    "click", "swipe", "drag", "input_text", "touch",
    "long_press", "scroll", "type", "tap", "press",
    "double_click", "right_click", "hover", "move",
    "key_down", "key_up", "key_press", "send_keys",
    "select", "clear", "submit",
})

_INJECTION_TOOLS = frozenset({"inject_video", "inject_account", "inject_media", "inject"})
_ASSERTION_PREFIXES = ("assert", "check", "verify", "expect", "should")
_DEBUG_TOOLS = frozenset({"screenshot", "dump_hierarchy", "get_text", "log", "sleep", "wait"})
_START_TOOLS = frozenset({"start_app", "launch_app", "open_app"})


def _classify_tool_name(name: str) -> tuple[str, bool]:
    n = name.lower().strip()
    if not n:
        return "unknown", False
    if n in _INJECTION_TOOLS or n.startswith("inject"):
        return "injection", True
    if n in _START_TOOLS or n.startswith("start_"):
        return "start_app", False
    if n in _UI_TOOLS or n.endswith("_click") or n.endswith("_press"):
        return "ui_operation", False
    if n in _DEBUG_TOOLS or n.startswith("dump_") or n.startswith("get_"):
        return "debug", False
    if n.startswith(_ASSERTION_PREFIXES) or "assert" in n or "check" in n:
        return "assertion", False
    return "unknown", False


def _e5_deterministic_default(tool_calls: list[dict]) -> list[dict]:
    classifications: list[dict] = []
    last_ui_idx = -1
    for i, tc in enumerate(tool_calls):
        tool_name = str(tc.get("tool_name", tc.get("tool", "")))
        tool_type, is_injection = _classify_tool_name(tool_name)
        is_recovery = False
        classifications.append({
            "step": tc.get("step"),
            "tool_name": tool_name,
            "is_injection": is_injection,
            "is_recovery": is_recovery,
            "tool_type": tool_type,
            "is_target_step_candidate": False,
        })
        if tool_type == "ui_operation" and not is_injection and not is_recovery:
            last_ui_idx = i
    if last_ui_idx >= 0:
        classifications[last_ui_idx]["is_target_step_candidate"] = True
    return _merge_e5_markings(tool_calls, classifications)


def _merge_e5_markings(input_calls: list[dict], llm_calls: list[dict]) -> list[dict]:
    by_step: dict = {}
    for call in llm_calls:
        if isinstance(call, dict):
            step = call.get("step")
            if step is not None:
                by_step[step] = call
    result: list[dict] = []
    for call in input_calls:
        matched = by_step.get(call.get("step"))
        enriched = dict(call)
        if matched:
            enriched["is_injection"] = bool(matched.get("is_injection", False))
            enriched["is_recovery"] = bool(matched.get("is_recovery", False))
            enriched["tool_type"] = str(matched.get("tool_type") or "unknown")
            enriched["is_target_step_candidate"] = bool(
                matched.get("is_target_step_candidate", False)
            )
        else:
            enriched["is_injection"] = False
            enriched["is_recovery"] = False
            enriched["tool_type"] = "unknown"
            enriched["is_target_step_candidate"] = False
        result.append(enriched)
    return result

from __future__ import annotations
import urllib.error

from src.core.exceptions import LLMFailureError
from src.llm.llm_client import LLMClient
from src.llm.prompt_templates import (
    GET_STEP_SCREENSHOT_TOOL,
    build_reattribute_messages,
    build_t95_messages,
    parse_llm_json_response,
)
from src.core.schemas import ToolCall
from src.llm.t7_reviewer import (
    _build_tool_call_message,
    _build_tool_result_message,
    _load_and_compress_screenshots as _load_screenshots,
)


MAX_T95_ROUNDS = 5  # bumped from 3 to allow more tool_call rounds before giving up


def t95_spot_check(
    case_review: dict,
    evidence_pkg: dict,
    llm_client: LLMClient,
) -> dict:
    messages = build_t95_messages(case_review, evidence_pkg)

    seen_steps: set[int] = set()
    for round_idx in range(MAX_T95_ROUNDS):
        try:
            response = llm_client.chat_completion_with_tools(
                messages, tools=[GET_STEP_SCREENSHOT_TOOL]
            )
        except (ValueError, urllib.error.URLError, LLMFailureError) as e:
            raise LLMFailureError(f"T9.5 round {round_idx + 1}: {e}") from e

        if response.tool_calls:
            for tc in response.tool_calls:
                if tc.name == "get_step_screenshot":
                    step = tc.arguments.get("step_number")
                    messages.append(_build_tool_call_message(tc))
                    if step is not None and step in seen_steps:
                        messages.append(
                            _build_tool_result_message(
                                tc.id, [], error=f"step {step} screenshot was already provided in a previous round — re-examine from the earlier tool result above"
                            )
                        )
                    else:
                        if step is not None:
                            seen_steps.add(step)
                        img_data = _load_screenshots(step, evidence_pkg)
                        messages.append(_build_tool_result_message(tc.id, img_data))
                else:
                    messages.append(_build_tool_call_message(tc))
                    messages.append(
                        _build_tool_result_message(
                            tc.id, [], error=f"unknown tool: {tc.name}"
                        )
                    )
            continue

        if response.content is None:
            raise LLMFailureError(
                f"T9.5 round {round_idx + 1}: empty content with no tool_calls"
            )
        try:
            return parse_llm_json_response(
                response.content, required_keys=["spot_checks", "flags"]
            )
        except ValueError as e:
            raise LLMFailureError(
                f"T9.5 round {round_idx + 1}: parse failed: {e}"
            ) from e

    raise LLMFailureError(f"T9.5 agent loop exceeded {MAX_T95_ROUNDS} rounds")


def t7_reattribute(
    case_review: dict,
    evidence_pkg: dict,
    t95_flags: list[dict],
    llm_client: LLMClient,
) -> dict:
    messages = build_reattribute_messages(case_review, evidence_pkg, t95_flags)
    try:
        response = llm_client.chat_completion_with_tools(messages, tools=[])
    except (ValueError, urllib.error.URLError, LLMFailureError) as e:
        raise LLMFailureError(f"T7 reattribute: {e}") from e
    if response.content is None:
        raise LLMFailureError("T7 reattribute: empty content")
    try:
        return parse_llm_json_response(
            response.content, required_keys=["uuid", "root_cause"]
        )
    except ValueError as e:
        raise LLMFailureError(f"T7 reattribute: parse failed: {e}") from e


def _has_medium_or_higher(flags: list[dict] | None) -> bool:
    return any(
        f.get("severity") in ("medium", "high") for f in (flags or [])
    )

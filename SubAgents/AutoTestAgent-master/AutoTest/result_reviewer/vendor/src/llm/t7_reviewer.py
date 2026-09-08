from __future__ import annotations
import base64
import json
import urllib.error
from pathlib import Path

from src.core.exceptions import LLMFailureError
from src.llm.llm_client import LLMClient
from src.llm.prompt_templates import (
    GET_STEP_SCREENSHOT_TOOL,
    build_t7_messages,
    parse_llm_json_response,
)
from src.core.schemas import ToolCall


MAX_AGENT_ROUNDS = 5


def t7_attribution(evidence_pkg: dict, llm_client: LLMClient) -> dict:
    messages = build_t7_messages(evidence_pkg)
    suspicious = _identify_suspicious_steps(evidence_pkg)
    _inject_screenshots(messages, suspicious[:2], evidence_pkg)

    seen_steps: set[int] = set()
    for round_idx in range(MAX_AGENT_ROUNDS):
        try:
            response = llm_client.chat_completion_with_tools(
                messages, tools=[GET_STEP_SCREENSHOT_TOOL]
            )
        except (ValueError, urllib.error.URLError, LLMFailureError) as e:
            raise LLMFailureError(f"T7 round {round_idx + 1}: {e}") from e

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
                        img_data = _load_and_compress_screenshots(step, evidence_pkg)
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
                f"T7 round {round_idx + 1}: empty content with no tool_calls"
            )
        return parse_llm_json_response(
            response.content, required_keys=["uuid", "root_cause"]
        )

    raise LLMFailureError(f"T7 agent loop exceeded {MAX_AGENT_ROUNDS} rounds")


def _load_and_compress_screenshots(step_number: int, evidence_pkg: dict) -> list[dict]:
    paths_map = evidence_pkg.get("screenshot_paths_mapped") or {}
    key = str(step_number) if step_number is not None else None
    if not key or key not in paths_map:
        return []
    path = Path(paths_map[key])
    if not path.is_file():
        return []
    try:
        raw = path.read_bytes()
    except OSError:
        return []
    b64 = base64.b64encode(raw).decode("ascii")
    ext = path.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    return [
        {
            "step": int(step_number) if isinstance(step_number, int) else step_number,
            "phase": "post",
            "image_base64": b64,
            "mime_type": mime,
        }
    ]


def _identify_suspicious_steps(evidence_pkg: dict) -> list[int]:
    candidates: list[int] = []

    fl = evidence_pkg.get("failure_localization") or {}
    if isinstance(fl, dict):
        fds = fl.get("first_deviation_step")
        if isinstance(fds, int):
            candidates.append(fds)

    for tf in evidence_pkg.get("tool_facts") or []:
        if not isinstance(tf, dict):
            continue
        success = tf.get("success")
        classification = tf.get("classification")
        is_failed = success is False or classification in ("failure", "timeout")
        step = tf.get("step")
        if is_failed and isinstance(step, int):
            candidates.append(step)

    for a in evidence_pkg.get("assertion_semantics") or []:
        if not isinstance(a, dict):
            continue
        step = a.get("step")
        if a.get("hit") == 0 and isinstance(step, int):
            candidates.append(step)

    aof = evidence_pkg.get("agent_operation_findings") or {}
    if isinstance(aof, dict):
        for s in aof.get("wrong_target_steps") or []:
            if isinstance(s, int):
                candidates.append(s)

    seen: set[int] = set()
    out: list[int] = []
    for s in candidates:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out[:2]


def _inject_screenshots(
    messages: list[dict], step_list: list[int], evidence_pkg: dict
) -> None:
    if not step_list:
        return
    content_parts: list[dict] = [
        {"type": "text", "text": "Pre-injected suspicious step screenshots:"}
    ]
    found_any = False
    for step in step_list:
        imgs = _load_and_compress_screenshots(step, evidence_pkg)
        for img in imgs:
            data_url = f"data:{img['mime_type']};base64,{img['image_base64']}"
            content_parts.append(
                {
                    "type": "text",
                    "text": f"step {img['step']} {img['phase']} screenshot",
                }
            )
            content_parts.append(
                {"type": "image_url", "image_url": {"url": data_url}}
            )
            found_any = True
    if found_any:
        messages.append({"role": "user", "content": content_parts})


def _build_tool_call_message(tc: ToolCall) -> dict:
    return {
        "role": "assistant",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.name,
                    "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                },
            }
        ],
    }


def _build_tool_result_message(
    tool_call_id: str, img_data: list[dict], error: str | None = None
) -> dict:
    if error is not None:
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": error,
        }
    if not img_data:
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": "No screenshots found for this step.",
        }
    content_parts: list[dict] = []
    for img in img_data:
        content_parts.append(
            {
                "type": "text",
                "text": f"step {img['step']} {img['phase']} screenshot:",
            }
        )
        data_url = f"data:{img['mime_type']};base64,{img['image_base64']}"
        content_parts.append(
            {"type": "image_url", "image_url": {"url": data_url}}
        )
    return {
        "role": "tool",
        "tool_call_id": tool_call_id,
        "content": content_parts,
    }

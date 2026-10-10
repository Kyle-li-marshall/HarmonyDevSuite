from __future__ import annotations

import base64
import urllib.error
from pathlib import Path

from src.core.exceptions import LLMFailureError
from src.llm.llm_client import LLMClient
from src.llm.prompt_templates import build_vl_messages, parse_llm_json_response


_MAX_VL_ATTEMPTS = 3

_EXT_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def vl_augment(
    visual_assertions: list[dict],
    screenshots: dict[str, str],
    target_truth: dict,
    llm_client: LLMClient,
) -> list[dict]:
    messages = build_vl_messages(visual_assertions, screenshots, target_truth)
    messages = _inject_screenshots(messages, screenshots)

    last_error: Exception | None = None
    for _ in range(_MAX_VL_ATTEMPTS):
        try:
            response = llm_client.chat_completion_with_tools(messages, tools=[])
            if response.content is None:
                raise ValueError("VL augment: empty content")
            result = parse_llm_json_response(
                response.content, required_keys=["visual_matches"]
            )
            matches = result.get("visual_matches", [])
            return _coerce_hits(matches)
        except (ValueError, urllib.error.URLError) as e:
            last_error = e
            continue

    raise LLMFailureError(
        f"VL augment failed after {_MAX_VL_ATTEMPTS} attempts: {last_error}"
    )


def _coerce_hits(matches: list[dict]) -> list[dict]:
    for m in matches:
        hit = m.get("hit")
        if hit in (1, 0, None, True, False):
            m["hit"] = None if hit is None else (1 if hit is True else (0 if hit is False else int(hit)))
        else:
            m["hit"] = None
    return matches


def _inject_screenshots(
    messages: list[dict],
    screenshots: dict[str, str],
) -> list[dict]:
    if not screenshots:
        return messages

    image_parts: list[dict] = []
    for step in sorted(screenshots.keys(), key=_step_sort_key):
        path_str = screenshots[step]
        try:
            data = Path(path_str).read_bytes()
        except OSError:
            image_parts.append({"type": "text", "text": f"step {step} screenshot: [file not found at {path_str}]"})
            continue
        ext = Path(path_str).suffix.lower()
        mime = _EXT_MIME.get(ext, "image/png")
        b64 = base64.b64encode(data).decode("ascii")
        image_parts.append({"type": "text", "text": f"step {step} screenshot:"})
        image_parts.append(
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
        )

    if not image_parts:
        return messages

    new_messages: list[dict] = []
    for m in messages:
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            new_messages.append({**m, "content": [{"type": "text", "text": m["content"]}] + image_parts})
        else:
            new_messages.append(m)
    return new_messages


def _step_sort_key(step: str) -> tuple[int, int | str]:
    try:
        return (0, int(step))
    except ValueError:
        return (1, step)

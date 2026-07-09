#!/usr/bin/env python3
"""Use the Suite-configured multimodal model to select UI visual issues.

This script intentionally does not use the coding agent's model. It reads
`platform.ui_visual_alignment.multimodal_model` from runtime.yaml and calls an
OpenAI-compatible chat completions endpoint with reference/candidate screenshots.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


DEFAULT_MODEL_CONFIG: dict[str, Any] = {
    "enabled": True,
    "name": "",
    "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "api_key": "",
    "provider": "openai",
    "temperature": 0.1,
    "max_tokens": 4096,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-config", required=True, help="HarmonyAINativeSUITE runtime.yaml")
    parser.add_argument("--reference", required=True, help="Android/reference screenshot")
    parser.add_argument("--candidate", required=True, help="KMP/candidate screenshot")
    parser.add_argument("--score", required=True, help="score.json from ui_visual_score.py")
    parser.add_argument("--out", required=True, help="visual-issues.json output path")
    parser.add_argument("--visual-id", default="default")
    parser.add_argument("--timeout", type=int, default=120)
    return parser.parse_args()


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def read_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except Exception as exc:
        raise RuntimeError(f"PyYAML is required to read runtime config: {exc}") from exc
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_multimodal_config(runtime_config: Path) -> dict[str, Any]:
    raw = read_yaml(runtime_config)
    model = ((raw.get("ui_visual_alignment") or {}).get("multimodal_model") or {})
    return deep_merge(DEFAULT_MODEL_CONFIG, model)


def write_status(out_path: Path, payload: dict[str, Any]) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    status = str(payload.get("status") or "")
    return 0 if status in {"COMPLETE", "SKIPPED"} else 2


def blocked(out_path: Path, visual_id: str, reason: str, model: dict[str, Any] | None = None) -> int:
    safe_model = {}
    if model:
        safe_model = {
            "enabled": bool(model.get("enabled", True)),
            "provider": model.get("provider") or "",
            "name": model.get("name") or "",
            "base_url": model.get("base_url") or "",
        }
    return write_status(
        out_path,
        {
            "status": "BLOCKED",
            "visual_id": visual_id,
            "reason": reason,
            "model": safe_model,
            "overall": None,
            "comparability": 0.0,
            "issues": [],
        },
    )


def log_model_selection(model: dict[str, Any]) -> None:
    print(
        "semantic visual inspector model selected "
        f"provider={model.get('provider') or ''} "
        f"model={model.get('name') or ''} "
        f"base_url={model.get('base_url') or ''}",
        flush=True,
    )


def image_data_url(path: Path) -> str:
    mime_type = mimetypes.guess_type(path.name)[0] or "image/png"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{data}"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def extract_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def chat_completions_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def build_prompt(visual_id: str, score: dict[str, Any]) -> str:
    score_summary = {
        "status": score.get("status"),
        "reference_size": score.get("reference_size"),
        "candidate_size": score.get("candidate_size"),
        "normalized_size": score.get("normalized_size"),
        "ignored_top_px": score.get("ignored_top_px"),
        "metrics": score.get("metrics"),
    }
    return (
        "You are inspecting Android-to-KMP UI visual parity. "
        "Use the two screenshots and deterministic score evidence to select semantic, actionable UI issues.\n\n"
        f"visual_id: {visual_id}\n"
        f"score evidence:\n{json.dumps(score_summary, ensure_ascii=False, indent=2)}\n\n"
        "Rules:\n"
        "- Return JSON only.\n"
        "- Output zero, one, or two issues; never more than two.\n"
        "- Ignore phone status indicators such as time, signal, Wi-Fi, battery, and simulator chrome.\n"
        "- Treat small uniform scale/resolution differences as acceptable unless they cause clipping, overlap, wrong anchors, unreadable text, or materially different visible content.\n"
        "- Do not report pure pixel noise, antialiasing, or dynamic remote image content when layout/crop is correct.\n"
        "- Prefer root-cause issues over symptoms.\n\n"
        "Required JSON schema:\n"
        "{\n"
        '  "status": "COMPLETE",\n'
        '  "visual_id": "<id>",\n'
        '  "overall": 0-100,\n'
        '  "comparability": 0.0-1.0,\n'
        '  "issues": [\n'
        "    {\n"
        '      "area": "named UI region",\n'
        '      "problem": "engineering defect",\n'
        '      "likely_code_area": "component/modifier/state owner to inspect",\n'
        '      "severity": "low|medium|high|critical",\n'
        '      "evidence": "reference/candidate screenshots plus score artifacts"\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def call_model(model: dict[str, Any], visual_id: str, reference: Path, candidate: Path, score: dict[str, Any], timeout: int) -> dict[str, Any]:
    request_payload = {
        "model": model["name"],
        "temperature": float(model.get("temperature", 0.1)),
        "max_tokens": int(model.get("max_tokens", 4096)),
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": build_prompt(visual_id, score)},
                    {"type": "text", "text": "Reference Android screenshot:"},
                    {"type": "image_url", "image_url": {"url": image_data_url(reference)}},
                    {"type": "text", "text": "Candidate KMP screenshot:"},
                    {"type": "image_url", "image_url": {"url": image_data_url(candidate)}},
                ],
            }
        ],
    }
    data = json.dumps(request_payload).encode("utf-8")
    request = urllib.request.Request(
        chat_completions_url(str(model["base_url"])),
        data=data,
        headers={
            "Authorization": f"Bearer {model['api_key']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        response_payload = json.loads(response.read().decode("utf-8"))
    content = response_payload["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "\n".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
    return extract_json(str(content))


def normalize_result(raw: dict[str, Any], visual_id: str, model: dict[str, Any]) -> dict[str, Any]:
    issues = raw.get("issues") if isinstance(raw.get("issues"), list) else []
    safe_issues = []
    for issue in issues[:2]:
        if not isinstance(issue, dict):
            continue
        safe_issues.append(
            {
                "area": str(issue.get("area") or ""),
                "problem": str(issue.get("problem") or ""),
                "likely_code_area": str(issue.get("likely_code_area") or ""),
                "severity": str(issue.get("severity") or "medium"),
                "evidence": str(issue.get("evidence") or ""),
            }
        )
    return {
        "status": "COMPLETE",
        "visual_id": str(raw.get("visual_id") or visual_id),
        "model": {
            "provider": model.get("provider") or "",
            "name": model.get("name") or "",
            "base_url": model.get("base_url") or "",
        },
        "overall": raw.get("overall"),
        "comparability": raw.get("comparability"),
        "issues": safe_issues,
    }


def main() -> int:
    args = parse_args()
    runtime_config = Path(args.runtime_config).expanduser().resolve()
    reference = Path(args.reference).expanduser().resolve()
    candidate = Path(args.candidate).expanduser().resolve()
    score_path = Path(args.score).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()

    for path, label in ((reference, "reference"), (candidate, "candidate"), (score_path, "score")):
        if not path.exists():
            return blocked(out_path, args.visual_id, f"{label} file does not exist: {path}")

    try:
        model = load_multimodal_config(runtime_config)
    except Exception as exc:
        return blocked(out_path, args.visual_id, str(exc))

    if not bool(model.get("enabled", True)):
        return write_status(
            out_path,
            {
                "status": "SKIPPED",
                "visual_id": args.visual_id,
                "reason": "multimodal visual inspection is disabled",
                "model": {"enabled": False},
                "overall": None,
                "comparability": None,
                "issues": [],
            },
        )

    missing = [key for key in ("name", "base_url", "api_key") if not str(model.get(key) or "").strip()]
    if missing:
        return blocked(out_path, args.visual_id, f"multimodal model config missing: {', '.join(missing)}", model)

    try:
        log_model_selection(model)
        score = load_json(score_path)
        raw_result = call_model(model, args.visual_id, reference, candidate, score, args.timeout)
        result = normalize_result(raw_result, args.visual_id, model)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:1200]
        return blocked(out_path, args.visual_id, f"multimodal model HTTP {exc.code}: {body}", model)
    except Exception as exc:
        return blocked(out_path, args.visual_id, f"multimodal visual inspection failed: {exc}", model)

    return write_status(out_path, result)


if __name__ == "__main__":
    raise SystemExit(main())

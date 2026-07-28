#!/usr/bin/env python3
"""Cangjie rule context query wrapper.

The public contract is provider-neutral:
  CangjieContextRequest -> cangjie-context-result.json

Provider details are internal. By default this wrapper uses the hosted Context7
documentation API. The x2cj main-branch local rule recommender is retained as an
explicit opt-in provider for offline or comparison runs. The wrapper does not
summarize rules or make implementation decisions.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


ALLOWED_STAGES = {"planner", "coder"}
ALLOWED_PROVIDERS = {"context7", "x2cj_local"}
DEFAULT_PROVIDER = "context7"
DEFAULT_CONTEXT7_BASE_URL = "https://context7.com"
# Primary X2CJ migration knowledge base. Fixed in code (single source of truth);
# not read from the CONTEXT7_LIBRARY_ID environment variable. A request field may
# still override it for eval/comparison runs.
DEFAULT_CONTEXT7_LIBRARY_ID = "/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb"
DEFAULT_X2CJ_PATH = "C:/w/x2cj-skills"
MAX_OUTPUT_CHARS = 4000
MAX_JAVA_EXCERPT_CHARS = 8000
HTTP_TIMEOUT_SECONDS = 60


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except JSONDecodeErrorCompat as exc:
        raise SystemExit(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit("request must be a JSON object")
    return data


try:
    JSONDecodeErrorCompat = json.JSONDecodeError
except AttributeError:  # pragma: no cover
    JSONDecodeErrorCompat = ValueError


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sanitize_request(data: dict[str, Any]) -> dict[str, Any]:
    sanitized = dict(data)
    if sanitized.get("context7_api_key"):
        sanitized["context7_api_key"] = "[redacted]"
    return sanitized


def normalize(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip())


def normalize_list(value: Any, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise SystemExit(f"{name} must be a list")
    items: list[str] = []
    for item in value:
        normalized = normalize(item)
        if normalized:
            items.append(normalized)
    return items


def normalize_path(value: Any, name: str, *, must_exist: bool = True) -> Path:
    raw = normalize(value)
    if not raw:
        raise SystemExit(f"{name} is required")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise SystemExit(f"{name} must be an absolute path")
    if must_exist and not path.exists():
        raise SystemExit(f"{name} does not exist: {path}")
    return path


def normalize_range(value: Any) -> tuple[int, int]:
    if not isinstance(value, list) or len(value) != 2:
        raise SystemExit("java_range must be [start, end]")
    try:
        start = int(value[0])
        end = int(value[1])
    except (TypeError, ValueError) as exc:
        raise SystemExit("java_range values must be integers") from exc
    if start < 1 or end < start:
        raise SystemExit("java_range must be 1-based and end >= start")
    return start, end


def resolve_provider(request: dict[str, Any]) -> str:
    provider = (
        normalize(request.get("provider"))
        or normalize(os.environ.get("CANGJIE_CONTEXT_PROVIDER"))
        or DEFAULT_PROVIDER
    )
    if provider not in ALLOWED_PROVIDERS:
        allowed = ", ".join(sorted(ALLOWED_PROVIDERS))
        raise SystemExit(f"provider must be one of: {allowed}")
    return provider


def resolve_context7_base_url(request: dict[str, Any]) -> str:
    raw = (
        normalize(request.get("context7_base_url"))
        or normalize(os.environ.get("CONTEXT7_BASE_URL"))
        or DEFAULT_CONTEXT7_BASE_URL
    )
    return raw.rstrip("/")


def resolve_context7_library_id(request: dict[str, Any]) -> str:
    library_id = (
        normalize(request.get("context7_library_id"))
        or DEFAULT_CONTEXT7_LIBRARY_ID
    )
    if not library_id.startswith("/"):
        raise SystemExit("context7_library_id must start with '/'")
    return library_id


def resolve_context7_api_key(request: dict[str, Any]) -> str:
    return normalize(request.get("context7_api_key")) or normalize(os.environ.get("CONTEXT7_API_KEY"))


def resolve_x2cj_path(request: dict[str, Any]) -> Path:
    raw = normalize(request.get("x2cj_path")) or normalize(os.environ.get("X2CJ_SKILLS_PATH"))
    path = Path(raw or DEFAULT_X2CJ_PATH).expanduser()
    if not path.is_absolute():
        raise SystemExit("x2cj_path must be an absolute path")
    if not path.exists():
        raise SystemExit(f"x2cj_path does not exist: {path}")
    return path


def validate_request(request: dict[str, Any]) -> dict[str, Any]:
    stage = normalize(request.get("stage") or "coder")
    if stage not in ALLOWED_STAGES:
        raise SystemExit("stage must be 'planner' or 'coder'")
    provider = resolve_provider(request)

    focus_point = normalize(request.get("focus_point"))
    task_excerpt = normalize(request.get("task_excerpt", request.get("spec_excerpt")))
    if not focus_point:
        raise SystemExit("focus_point is required")
    if not task_excerpt:
        raise SystemExit("task_excerpt is required")

    java_file = normalize_path(request.get("java_file"), "java_file")
    java_range = normalize_range(request.get("java_range"))
    target_cj_file_raw = normalize(request.get("target_cj_file"))
    target_cj_file = str(normalize_path(target_cj_file_raw, "target_cj_file")) if target_cj_file_raw else ""
    classpath = [str(normalize_path(item, "classpath entry")) for item in normalize_list(request.get("classpath"), "classpath")]
    target_symbol = normalize(request.get("target_symbol"))

    x2cj_path = ""
    context7_base_url = ""
    context7_library_id = ""
    context7_api_key = ""
    context7_query = normalize(request.get("context7_query"))
    if provider == "x2cj_local":
        x2cj_path = str(resolve_x2cj_path(request))
    elif provider == "context7":
        if not context7_query:
            raise SystemExit("context7_query is required for provider=context7")
        context7_base_url = resolve_context7_base_url(request)
        context7_library_id = resolve_context7_library_id(request)
        context7_api_key = resolve_context7_api_key(request)

    return {
        "provider": provider,
        "stage": stage,
        "focus_point": focus_point,
        "task_excerpt": task_excerpt,
        "project_evidence": normalize(request.get("project_evidence")) or "none",
        "java_file": str(java_file),
        "java_range": list(java_range),
        "target_cj_file": target_cj_file,
        "target_symbol": target_symbol,
        "classpath": classpath,
        "extra_constraints": normalize_list(request.get("extra_constraints"), "extra_constraints"),
        "x2cj_path": x2cj_path,
        "context7_base_url": context7_base_url,
        "context7_library_id": context7_library_id,
        "context7_api_key": context7_api_key,
        "context7_query": context7_query,
    }


def short_name(stage: str, focus_point: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "_", focus_point).strip("_").lower()
    if not base:
        base = "cangjie_context"
    return f"{stage}_{base[:72].rstrip('_')}"


def truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS].rstrip() + "\n[truncated]"


def read_java_excerpt(java_file: str, java_range: list[int]) -> str:
    start, end = java_range
    lines = Path(java_file).read_text(encoding="utf-8", errors="replace").splitlines()
    excerpt = "\n".join(lines[start - 1 : end])
    if len(excerpt) <= MAX_JAVA_EXCERPT_CHARS:
        return excerpt
    return excerpt[:MAX_JAVA_EXCERPT_CHARS].rstrip() + "\n[truncated]"


def build_context7_query(request: dict[str, Any]) -> str:
    if request.get("context7_query"):
        return request["context7_query"]
    raise SystemExit("context7_query is required for provider=context7")


def context7_context_url(base_url: str, library_id: str, query: str) -> str:
    params = urllib.parse.urlencode(
        {
            "libraryId": library_id,
            "query": query,
            "type": "json",
        }
    )
    return f"{base_url}/api/v2/context?{params}"


def fetch_context7(request: dict[str, Any]) -> tuple[int, dict[str, str], str]:
    query = build_context7_query(request)
    url = context7_context_url(request["context7_base_url"], request["context7_library_id"], query)
    headers = {"Accept": "application/json"}
    if request.get("context7_api_key"):
        headers["Authorization"] = f"Bearer {request['context7_api_key']}"
    http_request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(http_request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            body = response.read().decode("utf-8", errors="replace")
            return response.status, dict(response.headers.items()), body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, dict(exc.headers.items()), body
    except urllib.error.URLError as exc:
        raise SystemExit(f"context7 network error: {exc.reason}") from exc
    except TimeoutError as exc:
        raise SystemExit("context7 network error: request timed out") from exc


def iter_context7_snippets(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    code = payload.get("codeSnippets") or []
    info = payload.get("infoSnippets") or []
    if not isinstance(code, list):
        code = []
    if not isinstance(info, list):
        info = []
    return code, info


def format_context7_rules(request: dict[str, Any], payload: dict[str, Any], rules_file: Path) -> tuple[int, int]:
    code_snippets, info_snippets = iter_context7_snippets(payload)
    query = build_context7_query(request)
    java_excerpt = read_java_excerpt(request["java_file"], request["java_range"])
    lines = [
        "# Cangjie Context7 Rule Evidence",
        "",
        f"- Provider: Context7",
        f"- Library ID: `{request['context7_library_id']}`",
        f"- Stage: `{request['stage']}`",
        f"- Focus: `{request['focus_point']}`",
        f"- Java file: `{request['java_file']}`",
        f"- Java range: `{request['java_range'][0]}-{request['java_range'][1]}`",
    ]
    if request.get("target_cj_file"):
        lines.append(f"- Target Cangjie file: `{request['target_cj_file']}`")
    if request.get("target_symbol"):
        lines.append(f"- Target symbol: `{request['target_symbol']}`")
    lines.extend(
        [
            "",
            "## Query",
            "",
            "```text",
            query,
            "```",
            "",
            "## Java Source Excerpt",
            "",
            "This excerpt is for local audit only and was not sent to Context7.",
            "",
            "```java",
            java_excerpt,
            "```",
            "",
        ]
    )

    for index, snippet in enumerate(info_snippets, start=1):
        title = normalize(snippet.get("title") or snippet.get("codeTitle") or f"Info snippet {index}")
        source = normalize(snippet.get("source") or snippet.get("url") or snippet.get("path"))
        content = normalize(snippet.get("content") or snippet.get("text") or snippet.get("body"))
        lines.extend([f"## Context7 Info: {title}", ""])
        if source:
            lines.extend([f"- Source: `{source}`", ""])
        lines.extend([content or "[empty snippet]", ""])

    for index, snippet in enumerate(code_snippets, start=1):
        title = normalize(snippet.get("codeTitle") or snippet.get("title") or f"Code snippet {index}")
        source = normalize(snippet.get("source") or snippet.get("url") or snippet.get("path"))
        lines.extend([f"## Context7 Code: {title}", ""])
        if source:
            lines.extend([f"- Source: `{source}`", ""])
        code_items = snippet.get("codeList") or snippet.get("codes") or []
        if isinstance(code_items, list) and code_items:
            for code_index, item in enumerate(code_items, start=1):
                code = item.get("code") if isinstance(item, dict) else str(item)
                language = normalize(item.get("language")) if isinstance(item, dict) else ""
                lines.extend([f"### Code {code_index}", "", f"```{language}", code or "", "```", ""])
        else:
            code = normalize(snippet.get("code"))
            lines.extend(["```", code or "[empty snippet]", "```", ""])

    rules_file.parent.mkdir(parents=True, exist_ok=True)
    rules_file.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return len(code_snippets) + len(info_snippets), len(info_snippets)


def build_x2cj_command(request: dict[str, Any], rules_file: Path) -> list[str]:
    recommender = Path(request["x2cj_path"]) / "scripts" / "rule_recommender.py"
    if not recommender.exists():
        raise SystemExit(f"rule_recommender.py not found: {recommender}")
    command = [
        sys.executable,
        str(recommender),
        "-f",
        request["java_file"],
        "--range",
        str(request["java_range"][0]),
        str(request["java_range"][1]),
        "-o",
        str(rules_file),
    ]
    classpath = request.get("classpath") or []
    if classpath:
        command.append("-cp")
        command.extend(classpath)
    return command


def run_x2cj_rule_recommender(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def classify_rules_file(path: Path) -> tuple[str, int, int]:
    if not path.exists():
        return "missing", 0, 0
    text = path.read_text(encoding="utf-8", errors="replace")
    matched_sections = len(re.findall(r"^##\s+", text, flags=re.M))
    matched_files = len(re.findall(r"^skills/x2cj/rules/", text, flags=re.M))
    if "No matched rule sections" in text:
        return "no_matches", matched_files, matched_sections
    if matched_sections > 0:
        return "verified", matched_files, matched_sections
    return "empty_or_unstructured", matched_files, matched_sections


def classify_failure(returncode: int, stderr: str, rule_quality: str) -> str:
    if returncode == 0 and rule_quality not in {"missing"}:
        return "none"
    if "UnsupportedClassVersionError" in stderr:
        return "java_runtime_too_old"
    if "java-analyzer jar not found" in stderr:
        return "java_analyzer_jar_missing"
    if "rule_recommender.py not found" in stderr:
        return "rule_recommender_missing"
    if rule_quality == "missing":
        return "rules_file_missing"
    if returncode != 0:
        return "rule_recommender_failed"
    return "unknown"


def classify_context7_failure(status_code: int, body: str, rule_quality: str) -> str:
    if rule_quality == "dry_run":
        return "none"
    if 200 <= status_code < 300 and rule_quality == "verified":
        return "none"
    if status_code == 202:
        return "context7_library_not_ready"
    if status_code == 400:
        return "context7_bad_request"
    if status_code == 401:
        return "context7_api_key_invalid"
    if status_code == 403:
        return "context7_forbidden"
    if status_code == 404:
        return "context7_library_not_found"
    if status_code == 429:
        return "context7_rate_limited"
    if status_code in {500, 503, 504}:
        return "context7_service_unavailable"
    if rule_quality in {"missing", "no_matches", "empty_or_unstructured"}:
        return "context7_context_empty"
    if body:
        return "context7_failed"
    return "unknown"


def classify_setup_failure(message: str) -> str:
    if "context7_library_id is required" in message:
        return "context7_library_id_missing"
    if "context7_library_id must start" in message:
        return "context7_library_id_invalid"
    if "context7_query is required" in message:
        return "context7_query_missing"
    if "context7 network error" in message:
        return "context7_network_error"
    if "provider must be one of" in message:
        return "invalid_provider"
    if "x2cj_path does not exist" in message:
        return "x2cj_path_missing"
    if "rule_recommender.py not found" in message:
        return "rule_recommender_missing"
    if "does not exist" in message and "java_file" in message:
        return "java_file_missing"
    if "does not exist" in message and "classpath entry" in message:
        return "classpath_entry_missing"
    if "java_range" in message:
        return "invalid_java_range"
    if "invalid JSON" in message:
        return "invalid_request_json"
    return "invalid_request"


def write_failure_result(
    out_dir: Path,
    *,
    provider: str,
    status: str,
    failure_kind: str,
    message: str,
    started: float,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result_path = out_dir / "cangjie-context-result.json"
    trace_path = out_dir / "cangjie-context-trace.json"
    elapsed_ms = int((time.time() - started) * 1000)
    result = {
        "status": status,
        "provider": provider,
        "failure_kind": failure_kind,
        "error": message,
        "rules_file": "",
        "rule_quality": "missing",
        "matched_rule_files": 0,
        "matched_rule_sections": 0,
        "structured_evidence": [
            {
                "type": "translation_rules",
                "quality": "error",
                "response": message,
            }
        ],
        "evidence": [],
        "llm_usage": [
            "Do not edit dependent Cangjie code when rule context setup fails.",
            "Record this failure as a blocker in issues.md if the plan depends on this rule evidence.",
        ],
    }
    trace = {
        "status": status,
        "provider": provider,
        "failure_kind": failure_kind,
        "error": message,
        "elapsed_ms": elapsed_ms,
    }
    write_json(result_path, result)
    write_json(trace_path, trace)
    print(result_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Query Cangjie conversion rule evidence.")
    parser.add_argument("--request", required=True, help="CangjieContextRequest JSON.")
    parser.add_argument("--out-dir", required=True, help="Output directory.")
    parser.add_argument("--dry-run", action="store_true", help="Build provider files without network or local provider execution.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    started = time.time()

    request_path = Path(args.request)
    out_dir = Path(args.out_dir)
    provider_dir = out_dir / "provider"
    result_path = out_dir / "cangjie-context-result.json"
    trace_path = out_dir / "cangjie-context-trace.json"

    try:
        raw_request = load_json(request_path)
        request = validate_request(raw_request)
        module = short_name(request["stage"], request["focus_point"])
        rules_file = out_dir / f"{module}-rules.md"
    except SystemExit as exc:
        message = str(exc)
        write_failure_result(
            out_dir,
            provider=normalize(os.environ.get("CANGJIE_CONTEXT_PROVIDER")) or DEFAULT_PROVIDER,
            status="request_failed",
            failure_kind=classify_setup_failure(message),
            message=message,
            started=started,
        )
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    provider_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "cangjie-context-request.json", sanitize_request(raw_request))

    provider = request["provider"]
    status = "dry_run" if args.dry_run else "ok"
    exit_code = 0
    returncode = 0
    failure_kind = "none"
    provider_evidence: list[dict[str, str]] = []
    provider_trace: dict[str, Any] = {}

    try:
        if provider == "context7":
            query = build_context7_query(request)
            url = context7_context_url(request["context7_base_url"], request["context7_library_id"], query)
            write_json(
                provider_dir / "provider-request.json",
                {
                    "provider": "context7",
                    "base_url": request["context7_base_url"],
                    "library_id": request["context7_library_id"],
                    "query": query,
                    "type": "json",
                    "authorization": "present" if request.get("context7_api_key") else "absent",
                },
            )
            status_code = 0
            response_headers: dict[str, str] = {}
            response_body = ""
            if args.dry_run:
                java_excerpt = read_java_excerpt(request["java_file"], request["java_range"])
                rules_file.write_text(
                    "\n".join(
                        [
                            "# Cangjie Context7 Rule Evidence",
                            "",
                            "- Provider: Context7",
                            f"- Library ID: `{request['context7_library_id']}`",
                            "- Status: dry run; no network request executed.",
                            "",
                            "## Query",
                            "",
                            "```text",
                            query,
                            "```",
                            "",
                            "## Java Source Excerpt",
                            "",
                            "This excerpt is for local audit only and was not sent to Context7.",
                            "",
                            "```java",
                            java_excerpt,
                            "```",
                        ]
                    )
                    + "\n",
                    encoding="utf-8",
                )
                quality = "dry_run"
                matched_files = 0
                matched_sections = 0
            else:
                status_code, response_headers, response_body = fetch_context7(request)
                write_json(
                    provider_dir / "provider-response.json",
                    {
                        "status_code": status_code,
                        "headers": {
                            key: value
                            for key, value in response_headers.items()
                            if key.lower().startswith("ratelimit") or key.lower() == "retry-after"
                        },
                        "body": truncate(response_body),
                    },
                )
                if 200 <= status_code < 300:
                    try:
                        payload = json.loads(response_body or "{}")
                    except JSONDecodeErrorCompat as exc:
                        raise SystemExit(f"context7 invalid JSON response: {exc}") from exc
                    if not isinstance(payload, dict):
                        raise SystemExit("context7 response must be a JSON object")
                    snippet_count, info_count = format_context7_rules(request, payload, rules_file)
                    matched_files = snippet_count
                    matched_sections = snippet_count
                    quality = "verified" if snippet_count else "no_matches"
                    if quality == "no_matches":
                        status = "partial_ok"
                else:
                    quality = "missing"
                    matched_files = 0
                    matched_sections = 0
                    status = "provider_failed"
                    exit_code = 1
                failure_kind = classify_context7_failure(status_code, response_body, quality)
                provider_evidence = [
                    {
                        "type": "context7_http_status",
                        "quality": "info" if 200 <= status_code < 300 else "error",
                        "response": str(status_code),
                    },
                    {
                        "type": "context7_response",
                        "quality": "info" if 200 <= status_code < 300 else "error",
                        "response": truncate(response_body),
                    },
                ]
            provider_trace = {
                "provider": "context7",
                "context7_base_url": request["context7_base_url"],
                "context7_library_id": request["context7_library_id"],
                "context7_api_key": "present" if request.get("context7_api_key") else "absent",
                "context7_status_code": status_code,
                "context7_rate_limit": {
                    key: value
                    for key, value in response_headers.items()
                    if key.lower().startswith("ratelimit") or key.lower() == "retry-after"
                },
                "internal_files": {
                    "request": str(provider_dir / "provider-request.json"),
                    "response": str(provider_dir / "provider-response.json"),
                },
            }
        elif provider == "x2cj_local":
            command = build_x2cj_command(request, rules_file)
            write_json(provider_dir / "provider-command.json", {"command": command, "cwd": request["x2cj_path"]})
            stdout = ""
            stderr = ""
            if args.dry_run:
                rules_file.write_text(
                    "\n".join(
                        [
                            "# Cangjie x2cj Local Rule Evidence",
                            "",
                            "- Provider: x2cj_local",
                            f"- x2cj path: `{request['x2cj_path']}`",
                            "- Status: dry run; local rule recommender was not executed.",
                            "",
                            "## Command",
                            "",
                            "```text",
                            " ".join(command),
                            "```",
                        ]
                    )
                    + "\n",
                    encoding="utf-8",
                )
                quality = "dry_run"
                matched_files = 0
                matched_sections = 0
                failure_kind = "none"
            else:
                completed = run_x2cj_rule_recommender(command, Path(request["x2cj_path"]))
                stdout = completed.stdout
                stderr = completed.stderr
                returncode = completed.returncode
                if returncode != 0:
                    status = "provider_failed"
                    exit_code = returncode or 1
                quality, matched_files, matched_sections = classify_rules_file(rules_file)
                if status == "ok" and quality in {"no_matches", "empty_or_unstructured"}:
                    status = "partial_ok"
                if quality == "missing":
                    status = "provider_failed"
                    exit_code = exit_code or 1
                failure_kind = classify_failure(returncode, stderr, quality)
            provider_evidence = [
                {
                    "type": "x2cj_rule_recommender_stdout",
                    "quality": "info" if returncode == 0 else "error",
                    "response": truncate(stdout),
                },
                {
                    "type": "x2cj_rule_recommender_stderr",
                    "quality": "info" if not stderr else "error",
                    "response": truncate(stderr),
                },
            ]
            provider_trace = {
                "provider": "x2cj_local",
                "x2cj_path": request["x2cj_path"],
                "returncode": returncode,
                "stdout": truncate(stdout),
                "stderr": truncate(stderr),
                "internal_files": {
                    "command": str(provider_dir / "provider-command.json"),
                },
            }
        else:  # defensive; validate_request already rejects this.
            raise SystemExit(f"unsupported provider: {provider}")
    except SystemExit as exc:
        message = str(exc)
        write_failure_result(
            out_dir,
            provider=provider,
            status="provider_failed",
            failure_kind=classify_setup_failure(message),
            message=message,
            started=started,
        )
        return 1

    if not args.dry_run and status == "ok" and failure_kind != "none":
        status = "provider_failed"
        exit_code = exit_code or 1

    elapsed_ms = int((time.time() - started) * 1000)
    result = {
        "status": status,
        "provider": provider,
        "stage": request["stage"],
        "focus_point": request["focus_point"],
        "java_file": request["java_file"],
        "java_range": request["java_range"],
        "target_cj_file": request["target_cj_file"],
        "target_symbol": request["target_symbol"],
        "rules_file": str(rules_file),
        "rule_quality": quality,
        "matched_rule_files": matched_files,
        "matched_rule_sections": matched_sections,
        "returncode": returncode,
        "failure_kind": failure_kind,
        "structured_evidence": [
            {
                "type": "translation_rules",
                "quality": quality,
                "response": (
                    f"Read rules_file before editing: {rules_file}. "
                    f"Matched files: {matched_files}; matched sections: {matched_sections}."
                ),
            }
        ],
        "evidence": provider_evidence,
        "llm_usage": [
            "Use rules_file as the primary Java-to-Cangjie evidence for this source range.",
            "If rule_quality is no_matches, empty_or_unstructured, missing, or dry_run, treat dependent Cangjie edits as unproven unless another plan-approved evidence source covers the same correctness dimensions.",
            "Do not invent Cangjie APIs, mocks, helper declarations, or dependency mappings.",
            "If a required dependency mapping is absent, record a blocker instead of fabricating a replacement.",
        ],
    }
    trace = {
        "status": status,
        **provider_trace,
        "rules_file": str(rules_file),
        "rule_quality": quality,
        "matched_rule_files": matched_files,
        "matched_rule_sections": matched_sections,
        "elapsed_ms": elapsed_ms,
        "dry_run": bool(args.dry_run),
        "failure_kind": failure_kind,
    }

    write_json(result_path, result)
    write_json(trace_path, trace)
    print(result_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

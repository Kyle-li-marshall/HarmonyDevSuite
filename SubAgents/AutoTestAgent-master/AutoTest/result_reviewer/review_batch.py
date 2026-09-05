from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any


_VALID_STATUSES = {"PASS", "FAIL", "UNKNOWN"}
_REVIEW_DIR = "review"
DEFAULT_CONFIG_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "config.yaml"
)


def review_results(
    report_dir: str | Path,
    *,
    enabled: bool = True,
    config: str = "",
    reviewer: Callable[[Path, Path, dict], Any] | None = None,
) -> dict:
    """Review every raw AutoTest result independently.

    ``reviewer`` is injectable for tests and for callers that already own an
    LLM client. Its signature is ``(case_dir, case_output_dir, raw_result)``.
    The callback may return a single case review or the coordinator result
    returned by the vendored reviewer.

    Raw ``status`` and ``reason`` are copied to ``original_status`` and
    ``original_reason`` and are never replaced by reviewer output.
    """
    root = Path(report_dir).expanduser().resolve()
    if not enabled:
        return {
            "review_mode": "disabled",
            "review_status": "disabled",
            "total_cases": 0,
            "cases": [],
        }

    results = _read_results(root / "task_results.jsonl")
    review_root = root / _REVIEW_DIR
    evidence_root = review_root / "evidence-packages"
    evidence_root.mkdir(parents=True, exist_ok=True)
    if reviewer is None:
        try:
            reviewer = _build_default_reviewer(config)
        except Exception as exc:
            # Keep one review record per raw case even when model setup fails.
            # UNKNOWN remains a completed, non-LLM record in _review_one.
            def failed_reviewer(_case_dir, _output_dir, _raw, error=exc):
                raise error

            reviewer = failed_reviewer

    cases: list[dict] = []
    failed_reviews = 0
    status_payload = {
        "review_mode": "full_review",
        "review_status": "running",
        "total_cases": len(results),
        "completed_cases": 0,
        "failed_cases": 0,
    }
    _write_json(review_root / "review-status.json", status_payload)

    for raw in results:
        record = _review_one(root, evidence_root, reviewer, raw)
        cases.append(record)
        if record["review_status"] == "failed":
            failed_reviews += 1
        status_payload["completed_cases"] = len(cases)
        status_payload["failed_cases"] = failed_reviews
        _write_json(review_root / "review-status.json", status_payload)

    review_status = "failed" if failed_reviews else "completed"
    summary = {
        "review_mode": "full_review",
        "review_status": review_status,
        "total_cases": len(cases),
        "completed_cases": len(cases) - failed_reviews,
        "failed_cases": failed_reviews,
        "original_pass_count": sum(1 for case in cases if case["original_status"] == "PASS"),
        "original_fail_count": sum(1 for case in cases if case["original_status"] == "FAIL"),
        "original_unknown_count": sum(1 for case in cases if case["original_status"] == "UNKNOWN"),
        "cases": cases,
    }
    _write_json(review_root / "review-summary.json", summary)
    _write_markdown(review_root / "test-result-review-report.md", summary)
    status_payload.update({"review_status": review_status})
    _write_json(review_root / "review-status.json", status_payload)
    return summary


def _review_one(
    root: Path,
    evidence_root: Path,
    reviewer: Callable[[Path, Path, dict], Any],
    raw: dict,
) -> dict:
    status = str(raw.get("status") or "UNKNOWN").upper()
    if status not in _VALID_STATUSES:
        status = "UNKNOWN"
    uuid = str(raw.get("uuid") or raw.get("exec_index") or "unknown-case")
    original_reason = str(raw.get("reason") or "")
    record = {
        "uuid": uuid,
        "case_name": str(raw.get("case_name") or ""),
        "original_status": status,
        "original_reason": original_reason,
        "review_status": "completed",
        "review_signal": "unknown_signal" if status == "UNKNOWN" else "",
        "root_cause": {"observation": ""},
        "review_reason": "",
        "review_error": "",
        "evidence_package_path": f"{_REVIEW_DIR}/evidence-packages/{_safe_filename(uuid)}.json",
    }

    # UNKNOWN is intentionally recorded but does not enter any LLM stage.
    if status == "UNKNOWN":
        _write_json(evidence_root / f"{_safe_filename(uuid)}.json", record)
        return record

    case_dir = _resolve_case_dir(root, raw.get("report_dir"))
    if case_dir is None:
        record.update({
            "review_status": "failed",
            "review_error": "用例报告目录不在批次报告目录内",
        })
        _write_json(evidence_root / f"{_safe_filename(uuid)}.json", record)
        return record

    case_output_dir = evidence_root.parent / "cases" / _safe_filename(uuid)
    case_output_dir.mkdir(parents=True, exist_ok=True)
    try:
        output = reviewer(case_dir, case_output_dir, raw)
        review = _extract_case_review(output)
        if review:
            record.update(review)
        source_evidence = _extract_evidence_path(output)
        if source_evidence and source_evidence.exists() and source_evidence.is_file():
            destination = evidence_root / f"{_safe_filename(uuid)}.json"
            shutil.copyfile(source_evidence, destination)
        else:
            _write_json(evidence_root / f"{_safe_filename(uuid)}.json", record)
    except Exception as exc:  # reviewer failures must not erase raw results
        record.update({
            "review_status": "failed",
            "review_signal": "llm_failure",
            "review_error": str(exc) or type(exc).__name__,
        })
        _write_json(evidence_root / f"{_safe_filename(uuid)}.json", record)

    # Re-assert immutable raw facts after merging third-party fields.
    record["uuid"] = uuid
    record["original_status"] = status
    record["original_reason"] = original_reason
    record["evidence_package_path"] = (
        f"{_REVIEW_DIR}/evidence-packages/{_safe_filename(uuid)}.json"
    )
    return record


def _extract_case_review(output: Any) -> dict:
    if not isinstance(output, Mapping):
        return {}
    reviews = output.get("case_reviews")
    if isinstance(reviews, list) and reviews and isinstance(reviews[0], Mapping):
        return dict(reviews[0])
    return dict(output)


def _extract_evidence_path(output: Any) -> Path | None:
    if not isinstance(output, Mapping):
        return None
    review = _extract_case_review(output)
    value = review.get("evidence_package_path")
    if not isinstance(value, str) or not value:
        return None
    path = Path(value).expanduser()
    return path.resolve() if path.exists() else None


def _build_default_reviewer(config_path: str) -> Callable[[Path, Path, dict], Any]:
    vendor_root = Path(__file__).resolve().parent / "vendor"
    if str(vendor_root) not in sys.path:
        sys.path.insert(0, str(vendor_root))
    from src.application.coordinator import run_full_review
    from src.llm.llm_client import LLMClient

    model = _load_review_model(config_path)
    api_key = str(model.get("api_key") or "").strip()
    base_url = str(model.get("base_url") or "").strip()
    model_name = str(model.get("name") or "").strip()
    if not api_key:
        raise ValueError("结果审查需要模型 API Key，请配置环境变量或 AutoTest 模型配置")
    if not base_url or not model_name:
        raise ValueError("结果审查需要模型 base_url 和 name")
    client = LLMClient(
        api_key=api_key,
        base_url=base_url,
        model=model_name,
        temperature=float(model.get("temperature", 0.0)),
        top_p=float(model.get("top_p", 0.1)),
    )

    def run(case_dir: Path, output_dir: Path, raw: dict) -> Any:
        return run_full_review(
            report_dir=str(case_dir),
            output_path=str(output_dir),
            llm_client=client,
            vl_available=False,
        )

    return run


def _load_review_model(config_path: str = "") -> dict:
    model: dict[str, Any] = {}
    fallback_model: dict[str, Any] | None = None
    try:
        from AutoTest.common.config import ConfigManager

        path = config_path or str(DEFAULT_CONFIG_PATH)
        data = ConfigManager._load_config_data(path)
        for key in ("unified_model", "decision_model", "execute_model"):
            value = data.get(key)
            if isinstance(value, list):
                value = value[0] if value else None
            if isinstance(value, Mapping):
                model = dict(value)
                model["api_key"] = ""
                env_name = str(model.get("api_key_env") or "").strip()
                if env_name:
                    model["api_key"] = os.environ.get(env_name, "")
                if model.get("name") and model.get("base_url") and fallback_model is None:
                    fallback_model = dict(model)
                # A model is a usable review candidate only when its declared
                # endpoint and secret are both available. In layered mode the
                # unified model may be intentionally unset while the planner
                # or executor model is configured.
                if model.get("name") and model.get("base_url") and model.get("api_key"):
                    break
        if not model.get("api_key") and fallback_model is not None:
            model = fallback_model
    except (ImportError, OSError, ValueError):
        pass
    model["api_key"] = (
        os.environ.get("HMOS_LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or model.get("api_key", "")
    )
    model["base_url"] = os.environ.get("HMOS_LLM_BASE_URL") or model.get("base_url", "")
    model["name"] = os.environ.get("HMOS_LLM_MODEL") or model.get("name", "")
    return model


def _read_results(path: Path) -> list[dict]:
    if not path.exists():
        return []
    results = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            results.append(data)
    return results


def _resolve_case_dir(root: Path, raw_path: Any) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_dir() else None


def _safe_filename(value: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in value)
    return safe or "unknown-case"


def _write_json(path: Path, data: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(data), ensure_ascii=False, indent=2), encoding="utf-8")


def _write_markdown(path: Path, summary: Mapping[str, Any]) -> None:
    lines = ["# 测试结果审查报告", "", f"- 审查状态: {summary.get('review_status', '')}"]
    lines.append(f"- 用例数: {summary.get('total_cases', 0)}")
    lines.append("")
    for case in summary.get("cases", []):
        lines.extend([
            f"## {case.get('case_name') or case.get('uuid')}",
            "",
            f"- 原始状态: {case.get('original_status', 'UNKNOWN')}",
            f"- 原始原因: {case.get('original_reason') or '无'}",
            f"- 审查状态: {case.get('review_status', '')}",
            f"- 审查信号: {case.get('review_signal', '') or '无'}",
            f"- 审查原因: {case.get('review_reason') or (case.get('root_cause') or {}).get('observation') or case.get('review_error') or '无'}",
            "",
        ])
    path.write_text("\n".join(lines), encoding="utf-8")

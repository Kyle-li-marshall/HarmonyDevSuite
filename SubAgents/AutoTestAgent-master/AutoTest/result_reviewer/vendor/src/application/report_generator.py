from __future__ import annotations
import json
from pathlib import Path
from typing import Any

from src.application.metrics import QualityAssessment


def build_review_summary(
    original_summary: dict,
    global_anomaly: dict,
    case_reviews: list[dict],
    skill_design_deficits: list[dict],
    quality_assessment: QualityAssessment,
    vl_available: bool,
) -> dict:
    total_cases = original_summary.get("total_cases", len(case_reviews))

    return {
        "review_mode": "full_review",
        "vl_available": vl_available,
        "total_cases": total_cases,
        "original_pass_rate": original_summary.get("pass_rate", "0%"),
        "global_anomaly": global_anomaly,
        "quality_assessment": {
            "metrics": quality_assessment["metrics"],
            "recommendations": quality_assessment["recommendations"],
        },
        "cases": case_reviews,
    }


def write_review_summary(summary: dict, output_path: str | Path) -> Path:
    out = Path(output_path)
    out.mkdir(parents=True, exist_ok=True)
    file_path = out / "review-summary.json"
    file_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return file_path


def generate_md_report(summary: dict, output_path: str | Path) -> Path:
    lines: list[str] = []
    cases = summary.get("cases", [])

    for case in cases:
        lines.extend(_render_case_report(case))
        lines.append("")

    if not cases:
        lines.append("# 用例审查报告")
        lines.append("")
        lines.append("无用例")
        lines.append("")

    out = Path(output_path)
    out.mkdir(parents=True, exist_ok=True)
    file_path = out / "test-result-review-report.md"
    file_path.write_text("\n".join(lines), encoding="utf-8")
    return file_path


def _fmt(value: Any) -> str:
    if value is None or value == "" or value == []:
        return "N/A"
    if isinstance(value, list):
        return "；".join(str(v) for v in value)
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value)


def _render_case_report(case: dict) -> list[str]:
    lines: list[str] = []
    lines.append("# 用例审查报告")
    lines.append("")

    lines.append("## 基本信息")
    lines.append("")
    lines.append(f"- UUID: {case.get('uuid', '')}")
    lines.append(f"- 原始状态: {_fmt(case.get('original_status'))}")
    lines.append(f"- Triage 分派: {_fmt(case.get('disposition'))}")
    lines.append(f"- 审查信号: {_fmt(case.get('review_signal'))}")
    lines.append(f"- 需人工复核: {_fmt(case.get('escalate_to_human'))}")
    lines.append("")

    lines.extend(_render_t7_section(case))
    lines.extend(_render_evidence_chain(case))
    lines.extend(_render_t95_section(case))
    lines.extend(_render_metadata(case))

    return lines


def _render_t7_section(case: dict) -> list[str]:
    lines: list[str] = []
    root_cause = case.get("root_cause") or {}
    failure_loc = case.get("failure_localization") or {}
    macro = case.get("macro_judgment") or {}
    agent_findings = case.get("agent_operation_findings") or {}

    lines.append("## T7 归因")
    lines.append("")

    lines.append("### 根因")
    lines.append("")
    lines.append(f"- 归因: {_fmt(root_cause.get('attribution'))}")
    lines.append(f"- 二级分类: {_fmt(case.get('root_cause_category_level2'))}")
    lines.append(f"- 观察: {_fmt(root_cause.get('observation'))}")
    lines.append("")

    lines.append("### 失败定位")
    lines.append("")
    lines.append(f"- 首个偏离步骤: {_fmt(failure_loc.get('first_deviation_step'))}")
    lines.append(f"- 偏离类型: {_fmt(failure_loc.get('deviation_type'))}")
    lines.append(f"- 阻断步骤: {_fmt(failure_loc.get('blocking_step'))}")
    lines.append(f"- 期望状态: {_fmt(failure_loc.get('expected_state'))}")
    lines.append(f"- 实际状态: {_fmt(failure_loc.get('actual_state'))}")
    lines.append("")

    multi_chain = root_cause.get("multi_cause_chain") or []
    if multi_chain:
        lines.append("### 多因链")
        lines.append("")
        for i, item in enumerate(multi_chain, 1):
            signal_type = _fmt(item.get("signal_type"))
            observation = _fmt(item.get("observation"))
            evidence_ref = _fmt(item.get("evidence_ref"))
            lines.append(f"{i}. {signal_type}: {observation} (ref: {evidence_ref})")
        lines.append("")

    lines.append("## T7 产出 — 原 T6 吸收")
    lines.append("")

    lines.append("### 宏观判定")
    lines.append("")
    lines.append(f"- 页面身份匹配: {_fmt(macro.get('page_identity_match'))}")
    lines.append(f"- 阻断弹窗: {_fmt(macro.get('blocking_dialog'))}")
    lines.append(f"- 异常状态: {_fmt(macro.get('abnormal_state'))}")
    lines.append("")

    lines.append("### Agent 操作评估")
    lines.append("")
    lines.append(f"- 步骤遗漏: {_fmt(agent_findings.get('step_skipped'))}")
    lines.append(f"- 误点步骤: {_fmt(agent_findings.get('wrong_target_steps'))}")
    lines.append(f"- 恢复步骤: {_fmt(agent_findings.get('recovery_steps'))}")
    lines.append(f"- 推理合理: {_fmt(agent_findings.get('reasoning_sound'))}")
    lines.append(f"- 备注: {_fmt(agent_findings.get('notes'))}")
    lines.append("")

    return lines


def _render_evidence_chain(case: dict) -> list[str]:
    lines: list[str] = []
    evidence_chain = case.get("evidence_chain") or []

    lines.append("## 证据链")
    lines.append("")
    if evidence_chain:
        lines.append("| 源类型 | source_trust | 描述 |")
        lines.append("|---|---|---|")
        for item in evidence_chain:
            source_type = _fmt(item.get("source_type"))
            source_trust = _fmt(item.get("source_trust"))
            description = _fmt(item.get("description"))
            lines.append(f"| {source_type} | {source_trust} | {description} |")
    else:
        lines.append("无证据链条目")
    lines.append("")

    return lines


def _render_t95_section(case: dict) -> list[str]:
    lines: list[str] = []
    flags = case.get("t95_flags")
    spot_checks = case.get("t95_spot_checks")

    lines.append("## T9.5 抽查")
    lines.append("")

    lines.append("### Flags")
    lines.append("")
    if flags:
        lines.append("| Anchor | 严重程度 | 差异 | 建议 |")
        lines.append("|---|---|---|---|")
        for f in flags:
            anchor = _fmt(f.get("anchor"))
            severity = _fmt(f.get("severity"))
            discrepancy = _fmt(f.get("discrepancy"))
            recommendation = _fmt(f.get("recommendation"))
            lines.append(f"| {anchor} | {severity} | {discrepancy} | {recommendation} |")
    else:
        lines.append("无 Flags")
    lines.append("")

    lines.append("### 抽查记录")
    lines.append("")
    if spot_checks:
        lines.append("| Step | Anchor | 看到了什么 | 与 T7 一致 |")
        lines.append("|---|---|---|---|")
        for sc in spot_checks:
            step = _fmt(sc.get("step"))
            anchor = _fmt(sc.get("anchor"))
            found = _fmt(sc.get("found"))
            matches = _fmt(sc.get("matches_t7_claim"))
            lines.append(f"| {step} | {anchor} | {found} | {matches} |")
    else:
        lines.append("无抽查记录")
    lines.append("")

    return lines


def _render_metadata(case: dict) -> list[str]:
    lines: list[str] = []
    lines.append("## 元数据")
    lines.append("")
    lines.append(f"- evidence-package 路径: {_fmt(case.get('evidence_package_path'))}")
    lines.append("")
    return lines

from __future__ import annotations


def build_user_guide(
    summary: dict,
    case_reviews: list[dict],
) -> dict:
    overview = {
        "review_mode": summary.get("review_mode", "full_review"),
        "vl_available": summary.get("vl_available", False),
        "total_cases": summary.get("total_cases", 0),
        "original_pass_rate": summary.get("original_pass_rate", "N/A"),
        "global_anomaly": summary.get("global_anomaly", {}),
    }

    sorted_cases = sorted(
        case_reviews,
        key=lambda c: (not c.get("escalate_to_human", False), c.get("uuid", "")),
    )
    key_findings = []
    for case in sorted_cases[:3]:
        key_findings.append({
            "uuid": case.get("uuid", ""),
            "review_signal": case.get("review_signal", ""),
            "original_status": case.get("original_status", ""),
            "escalate_to_human": bool(case.get("escalate_to_human", False)),
        })

    action_recs = _build_action_recommendations(case_reviews, summary)

    return {
        "overview": overview,
        "key_findings": key_findings,
        "action_recommendations": action_recs,
    }


def _build_action_recommendations(case_reviews: list[dict], summary: dict) -> list[dict]:
    recs: list[dict] = []

    agent_env_count = sum(
        1 for c in case_reviews
        if c.get("root_cause", {}).get("attribution") in ("agent_signal", "env_signal")
    )
    if agent_env_count > 0:
        recs.append({
            "scenario": f"agent/env_signal ({agent_env_count} cases)",
            "recommendation": "确认误判/环境 → 不浪费修复轮次",
        })

    escalate_cases = [c for c in case_reviews if c.get("escalate_to_human")]
    if escalate_cases:
        recs.append({
            "scenario": f"escalate_to_human ({len(escalate_cases)} cases)",
            "recommendation": "人工复核",
            "case_uuids": [c.get("uuid", "") for c in escalate_cases],
        })

    unknown_cases = [c for c in case_reviews if c.get("review_signal") == "unknown_signal"]
    if unknown_cases:
        recs.append({
            "scenario": f"UNKNOWN ({len(unknown_cases)} cases)",
            "recommendation": "手动复测",
            "case_uuids": [c.get("uuid", "") for c in unknown_cases],
        })

    qa = summary.get("quality_assessment", {})
    for rec in qa.get("recommendations", []):
        recs.append({
            "scenario": "quality_note",
            "recommendation": rec,
        })

    if not recs:
        recs.append({
            "scenario": "all_clear",
            "recommendation": "所有用例审查完成",
        })

    return recs


def print_user_guide(user_guide: dict) -> str:
    lines: list[str] = []

    overview = user_guide["overview"]
    lines.append("=" * 60)
    lines.append("hmos 测试结果灰盒审查 - 用户指引")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"审查模式: {overview['review_mode']}")
    lines.append(f"VL 可用: {'是' if overview['vl_available'] else '否'}")
    lines.append(f"总用例数: {overview['total_cases']}")
    lines.append(f"原始通过率: {overview['original_pass_rate']}")
    ga = overview.get("global_anomaly", {})
    if ga.get("detected"):
        lines.append(f"全局异常: {', '.join(ga.get('anomaly_type', []))}")
    else:
        lines.append("全局异常: 无")
    lines.append("")

    lines.append("-" * 60)
    lines.append("关键发现 (top 3, escalate 优先)")
    lines.append("-" * 60)
    for i, finding in enumerate(user_guide["key_findings"], 1):
        lines.append(f"  {i}. {finding['uuid'][:8]} | "
                     f"{finding['review_signal']} | "
                     f"escalate={finding['escalate_to_human']} | "
                     f"original={finding['original_status']}")
    lines.append("")

    lines.append("-" * 60)
    lines.append("行动建议")
    lines.append("-" * 60)
    for rec in user_guide["action_recommendations"]:
        lines.append(f"  [{rec['scenario']}] {rec['recommendation']}")
        if "case_uuids" in rec:
            for uuid in rec["case_uuids"]:
                lines.append(f"    - {uuid}")
    lines.append("")

    lines.append("=" * 60)
    lines.append("完整报告: review-output/review-summary.json + test-result-review-report.md")
    lines.append("=" * 60)

    return "\n".join(lines)

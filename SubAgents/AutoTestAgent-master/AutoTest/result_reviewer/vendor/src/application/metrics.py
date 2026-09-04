from __future__ import annotations
from typing import TypedDict


class QualityMetrics(TypedDict):
    total_cases: int
    by_review_signal: dict[str, int]
    escalate_count: int
    by_root_cause_category_level2: dict[str, int]


class QualityAssessment(TypedDict):
    metrics: QualityMetrics
    recommendations: list[str]


def compute_quality_metrics(
    case_reviews: list[dict],
    original_summary: dict,
) -> QualityMetrics:
    total_cases = original_summary.get("total_cases", len(case_reviews))

    by_review_signal: dict[str, int] = {}
    escalate_count = 0
    by_root_cause_category_level2: dict[str, int] = {}

    for case in case_reviews:
        signal = case.get("review_signal", "")
        if signal:
            by_review_signal[signal] = by_review_signal.get(signal, 0) + 1

        if case.get("escalate_to_human"):
            escalate_count += 1

        level2 = case.get("root_cause_category_level2", "")
        if level2:
            by_root_cause_category_level2[level2] = (
                by_root_cause_category_level2.get(level2, 0) + 1
            )

    return QualityMetrics(
        total_cases=total_cases,
        by_review_signal=by_review_signal,
        escalate_count=escalate_count,
        by_root_cause_category_level2=by_root_cause_category_level2,
    )


def assess_quality(
    case_reviews: list[dict],
    original_summary: dict,
) -> QualityAssessment:
    metrics = compute_quality_metrics(case_reviews, original_summary)

    recommendations: list[str] = []
    if metrics["escalate_count"] > 0:
        recommendations.append(
            f"{metrics['escalate_count']} 用例需人工复核"
        )
    if not recommendations:
        recommendations.append("所有用例审查完成")

    return QualityAssessment(
        metrics=metrics,
        recommendations=recommendations,
    )

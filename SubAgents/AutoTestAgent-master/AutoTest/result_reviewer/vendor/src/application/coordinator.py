from __future__ import annotations
from typing import Callable

from src.core.exceptions import LLMFailureError
from src.llm.llm_client import LLMClient
from src.core.schemas import (
    CaseInput,
    CaseReview,
    CoordinatorResult,
    default_case_review,
)
from src.llm.e_tool_classifier import e5_classify, _e5_deterministic_default
from src.llm.t4_llm_classifier import t45_classify, _t45_deterministic_default
from src.llm.t7_reviewer import t7_attribution
from src.llm.t9_reviewer import t95_spot_check, t7_reattribute, _has_medium_or_higher
from src.evidence.evidence_assembler import assemble_evidence_pkg, write_evidence_package
from src.evidence.layout_analyzer import analyze_layout
from src.evidence.event_stream_parser import find_event_stream, parse_event_stream
from src.application.report_generator import (
    build_review_summary,
    write_review_summary,
    generate_md_report,
)
from src.application.degradation import build_user_guide
from src.application.metrics import assess_quality
from src.llm.vl_augment import vl_augment
from src.evidence.triage import read_case_input, run_triage


def run_full_review(
    report_dir: str,
    output_path: str,
    llm_client: LLMClient,
    vl_available: bool = False,
    interceptor: Callable[[str, dict], None] | None = None,
) -> CoordinatorResult:
    case = read_case_input(report_dir)
    if case["status"] == "UNKNOWN":
        return _build_unknown_result(case, output_path, vl_available)

    disposition = run_triage(case["status"])

    json_path = find_event_stream(case["local_case_dir"])
    segments, _header = parse_event_stream(json_path)
    tool_calls = segments["agent_tool_calls"]
    screenshots = {
        str(o["step"]): o["screenshot_mapped"]
        for o in segments["agent_observations"]
        if o.get("screenshot_mapped")
    }
    agent_observations = list(segments["agent_thinking_summary"])

    try:
        tool_calls = e5_classify(tool_calls, llm_client)
    except LLMFailureError:
        tool_calls = _e5_deterministic_default(tool_calls)
    if interceptor:
        interceptor("e5_output", {"tool_calls": tool_calls})

    target_step = _select_target_step(tool_calls)
    layout_result = (
        analyze_layout(case["local_case_dir"], target_step)
        if target_step is not None
        else {
            "layout_available": False,
            "frame_diff_summary": None,
            "pre_elements": [],
            "post_elements": [],
        }
    )

    try:
        assertions = t45_classify(
            case["spec"], agent_observations, layout_result,
            vl_available, llm_client,
        )
    except LLMFailureError:
        assertions = _t45_deterministic_default()
    if interceptor:
        interceptor("t45_output", assertions)

    evidence_pkg = assemble_evidence_pkg(
        case=case, disposition=disposition, tool_calls=tool_calls,
        layout_result=layout_result, assertions=assertions,
        screenshots=screenshots,
    )
    if interceptor:
        interceptor("evidence_pkg", evidence_pkg)

    if vl_available and not layout_result.get("layout_available"):
        visual_assertions = [
            a for a in assertions.get("assertion_semantics", [])
            if a.get("verification_method") in ("screenshot_macro", "hybrid")
        ]
        if visual_assertions:
            try:
                visual_matches = vl_augment(
                    visual_assertions, screenshots,
                    evidence_pkg.get("target_truth", {}),
                    llm_client,
                )
                evidence_pkg.setdefault("target_truth", {})["visual_matches"] = visual_matches
                if interceptor:
                    interceptor("vl_output", {"visual_matches": visual_matches})
            except LLMFailureError:
                pass

    try:
        case_review = t7_attribution(evidence_pkg, llm_client)
    except LLMFailureError:
        return _build_llm_failure_result(case, evidence_pkg, output_path, vl_available)
    if interceptor:
        interceptor("t7_output", case_review)

    case_review.setdefault("uuid", case["uuid"])
    case_review.setdefault("original_status", case["status"])
    case_review.setdefault("disposition", disposition)

    try:
        t95_result = t95_spot_check(case_review, evidence_pkg, llm_client)
        flags = t95_result.get("flags", [])
        spot_checks = t95_result.get("spot_checks", [])
        if interceptor:
            interceptor("t95_output", t95_result)

        if _has_medium_or_higher(flags):
            try:
                new_review = t7_reattribute(
                    case_review, evidence_pkg, flags, llm_client
                )
                new_review.setdefault("uuid", case["uuid"])
                new_review.setdefault("original_status", case["status"])
                new_review.setdefault("disposition", disposition)
                case_review = new_review
            except LLMFailureError:
                pass
        case_review["t95_flags"] = flags
        case_review["t95_spot_checks"] = spot_checks
    except LLMFailureError:
        case_review["t95_flags"] = None
        case_review["t95_spot_checks"] = None
        if interceptor:
            interceptor("t95_output", {"flags": None, "spot_checks": None})

    if interceptor:
        interceptor("case_review", case_review)

    return _finalize(case_review, case, evidence_pkg, output_path, vl_available)


def _select_target_step(tool_calls: list[dict]) -> int | None:
    candidates = [
        tc["step"] for tc in tool_calls if tc.get("is_target_step_candidate")
    ]
    if candidates:
        return max(candidates)
    fallback = [
        tc["step"] for tc in tool_calls
        if not tc.get("is_injection") and not tc.get("is_recovery")
        and tc.get("tool_type") == "ui_operation"
    ]
    return max(fallback) if fallback else None


def _build_unknown_result(
    case: CaseInput, output_path: str, vl_available: bool = False
) -> CoordinatorResult:
    case_review = CaseReview(
        uuid=case["uuid"],
        original_status="UNKNOWN",
        disposition="unknown",
        review_signal="unknown_signal",
        root_cause={
            "observation": "",
            "attribution": "unattributable",
            "multi_cause_chain": [],
        },
        escalate_to_human=True,
    )
    return _finalize(case_review, case, None, output_path, vl_available)


def _build_llm_failure_result(
    case: CaseInput,
    evidence_pkg: dict,
    output_path: str,
    vl_available: bool = False,
) -> CoordinatorResult:
    case_review = CaseReview(
        uuid=case["uuid"],
        original_status=case["status"],
        disposition="review",
        review_signal="llm_failure",
        root_cause={
            "observation": "",
            "attribution": "unattributable",
            "multi_cause_chain": [],
        },
        escalate_to_human=True,
    )
    return _finalize(case_review, case, evidence_pkg, output_path, vl_available)


def _finalize(
    case_review: dict,
    case: CaseInput,
    evidence_pkg: dict | None,
    output_path: str,
    vl_available: bool = False,
) -> CoordinatorResult:
    merged = {**default_case_review(), **case_review}

    if evidence_pkg is not None:
        try:
            evidence_pkg_path = write_evidence_package(evidence_pkg, output_path)
            merged["evidence_package_path"] = str(evidence_pkg_path)
        except OSError:
            merged.setdefault("evidence_package_path", "")

    original_summary = {
        "total_cases": 1,
        "pass_count": 1 if case["status"] == "PASS" else 0,
        "fail_count": 1 if case["status"] == "FAIL" else 0,
        "unknown_count": 1 if case["status"] == "UNKNOWN" else 0,
        "pass_rate": "100%" if case["status"] == "PASS" else "0%",
    }

    quality_assessment = assess_quality([merged], original_summary)
    review_summary = build_review_summary(
        original_summary=original_summary,
        global_anomaly={"detected": False, "anomaly_type": []},
        case_reviews=[merged],
        skill_design_deficits=[],
        quality_assessment=quality_assessment,
        vl_available=vl_available,
    )
    write_review_summary(review_summary, output_path)
    generate_md_report(review_summary, output_path)

    user_guide = build_user_guide(review_summary, [merged])

    return CoordinatorResult(
        review_summary=review_summary,
        case_reviews=[merged],
        quality_assessment=review_summary.get("quality_assessment", {}),
        output_path=output_path,
        user_guide=user_guide,
    )

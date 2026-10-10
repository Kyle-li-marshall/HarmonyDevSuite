from __future__ import annotations
from typing import Literal, NamedTuple, TypedDict


OriginalStatus = Literal["PASS", "FAIL", "UNKNOWN"]

Disposition = Literal["review", "skip", "unknown"]

ReviewSignal = Literal[
    "credible_pass",
    "mismatched_pass",
    "real_fail_signal",
    "questionable_fail_signal",
    "escalate_to_human",
    "unknown_signal",
    "data_missing",
    "llm_failure",
]

Attribution = Literal[
    "agent_signal",
    "preset_data_signal",
    "env_signal",
    "pre_case_signal",
    "null",
    "unattributable",
]

ToolType = Literal[
    "inject_video",
    "inject_account",
    "start_app",
    "ui_operation",
    "assertion",
    "debug",
    "unknown",
]

AssertionType = Literal[
    "page_navigation",
    "element_state",
    "element_visible",
    "element_style",
    "element_position",
    "element_not_exists",
    "element_exists",
]

VerificationMethod = Literal[
    "layout_match",
    "screenshot_macro",
    "hybrid",
    "unavailable",
]

Hit = Literal[1, 0, None]

Severity = Literal["high", "medium", "low"]

SourceTrust = Literal["observed", "verified", "agent_claim"]


class CaseInput(TypedDict):
    uuid: str
    spec: str
    case_name: str
    local_case_dir: str
    status: OriginalStatus
    duration_seconds: float
    reason: str
    events: list[dict]


class EvidencePackage(TypedDict, total=False):
    uuid: str
    case_name: str
    original_status: OriginalStatus
    duration_seconds: float
    disposition: Disposition
    layout_available: bool
    frame_diff_summary: dict | None
    pre_elements: list[dict]
    post_elements: list[dict]
    tool_calls: list[dict]
    assertion_semantics: list[dict]
    tool_facts: list[dict]
    target_truth: dict
    screenshot_paths_mapped: dict
    agent_claims: dict
    observed: dict
    verified: dict
    missing_evidence_notes: list[str]


class CaseReview(TypedDict, total=False):
    uuid: str
    original_status: OriginalStatus
    disposition: Disposition
    review_signal: ReviewSignal
    root_cause: dict
    failure_localization: dict
    evidence_chain: list[dict]
    macro_judgment: dict
    agent_operation_findings: dict
    root_cause_category_level2: str
    escalate_to_human: bool
    t95_flags: list[dict] | None
    t95_spot_checks: list[dict] | None
    evidence_package_path: str


class CoordinatorResult(TypedDict):
    review_summary: dict
    case_reviews: list[dict]
    quality_assessment: dict
    output_path: str
    user_guide: dict


class ToolCall(NamedTuple):
    id: str
    name: str
    arguments: dict


class LLMResponse(NamedTuple):
    content: str | None
    tool_calls: list[ToolCall]


def default_evidence_package() -> EvidencePackage:
    return EvidencePackage(
        uuid="",
        case_name="",
        original_status="UNKNOWN",
        duration_seconds=0.0,
        disposition="review",
        layout_available=False,
        frame_diff_summary=None,
        pre_elements=[],
        post_elements=[],
        tool_calls=[],
        assertion_semantics=[],
        tool_facts=[],
        target_truth={},
        screenshot_paths_mapped={},
        agent_claims={},
        observed={},
        verified={},
        missing_evidence_notes=[],
    )


def default_case_review() -> CaseReview:
    return CaseReview(
        uuid="",
        original_status="UNKNOWN",
        disposition="unknown",
        review_signal="unknown_signal",
        root_cause={"observation": "", "attribution": "unattributable", "multi_cause_chain": []},
        failure_localization={},
        evidence_chain=[],
        macro_judgment={"page_identity_match": None, "blocking_dialog": None, "abnormal_state": None},
        agent_operation_findings={
            "step_skipped": False,
            "wrong_target_steps": [],
            "recovery_steps": [],
            "pairing_anomaly": False,
            "reasoning_sound": True,
            "final_judgment_corroborated": True,
            "false_pass_suspected": False,
            "false_fail_suspected": False,
            "notes": "",
        },
        root_cause_category_level2="无法归因/证据不足",
        escalate_to_human=True,
        t95_flags=None,
        t95_spot_checks=None,
        evidence_package_path="",
    )

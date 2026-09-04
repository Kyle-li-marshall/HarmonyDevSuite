"""layout_analyzer.py — T3: Layout filter + frame selection + Level.

Reads <case_dir>/<date>/<time>/layout/step_N_*.json files, unwraps the
JSON-encoded JSONL format, applies 3-dimension filter (type/id/bounds),
selects intra-step PRE/POST frames, computes Jaccard and page_signature,
and assigns 4-tier layout_comparison_level (L1 intra_step_paired /
L2 intra_step_single / L3 cross-step_fallback / L4 unavailable).

Usage:
    from layout_analyzer import analyze_layout
    result = analyze_layout(case_dir, target_step=5, agent_tool_calls=...)
"""

from __future__ import annotations
import json
import re
from pathlib import Path
from typing import TypedDict

from src.core.vocabulary import PAGE_SIGNATURES


# === type exclusion list (实测 16 文件 / 1644 元素分布) ===

EXCLUDED_TYPES = frozenset({
    # Pure containers (no text semantics)
    "Stack", "Row", "Column", "Flex", "Grid", "GridItem", "ListItem",
    "RelativeContainer", "Navigation", "NodeContainer",
    # Framework / animation nodes
    "WindowScene", "__Common__", "metaballNode",
    # Icon glyphs (no text)
    "SymbolGlyph",
    # System clock / decorative
    "TextClock", "Blank", "Divider", "Swiper", "EffectComponent",
})

RETAINED_TYPES = frozenset({"Text", "Button", "Marquee", "Image"})


# === id prefix exclusion list (实测状态栏/系统 UI) ===

EXCLUDED_ID_PREFIXES = (
    "StatusBarIconWrapper_",
    "StatusBar",
    "BatteryComponent-",
    "SignalComponent-",
    "TimeView_",
    "ClockStatusView",
    "status_",
    "bluetooth-",
    "ringmode-",
    "HotSpot-",
    "sbg_",
    "metaballNode",
    "LiveMetaBallBaseVm",
    "PluginRootComponent_Stack_status_bar_",
    "session",
    "__",
    "backgroundEffect_",
    "ground_Background_",
    "_Anchor_",
    "[Live]LiveCapsuleListView",
)


# === bounds exclusion ===

STATUS_BAR_Y_MAX = 41  # elements with bounds[1] < 41 are status bar
SCREEN_WIDTH_MAX = 999
SCREEN_HEIGHT_MAX = 1000


# === Level thresholds ===

LEVEL_JACCARD_THRESHOLD = 0.7  # below → strong change detected (L1 candidate)
LEVEL_ELEMENT_DIFF_THRESHOLD = 5  # |pre_count - post_count| >= 5 → L1 candidate
LEVEL_FRAME_SIMILAR_JACCARD = 0.9  # >= 0.9 → frames considered identical

MIN_KEY_ELEMENTS = 5  # threshold for "充分捕获"


# === layout file naming ===

LAYOUT_FILE_RE = re.compile(r'^step_(\d+)_(\d{8})_(\d{6})_(\w+)\.json$')


# === output types ===

class LayoutKeyElement(TypedDict):
    step: int
    id: str
    text: str
    type: str
    bounds: str
    clickable: bool


class LayoutLevelDetails(TypedDict):
    target_step: int
    target_step_business_label: str
    pre_frame_path: str | None
    transition_frame_path: str | None
    post_frame_path: str | None
    fallback_reason: str | None


class LayoutAnalysisResult(TypedDict):
    layout_comparison_level: str  # L1/L2/L3/L4
    layout_level_details: LayoutLevelDetails | None
    layout_key_elements: list[LayoutKeyElement]
    is_real_absence_keywords: dict[str, bool]  # keyword → absence (used by T4)
    page_signature: str | None
    missing_evidence_notes: list[str]
    layout_available: bool
    pre_elements: list[dict]
    post_elements: list[dict]
    frame_diff_summary: dict | None


# === unwrap layout JSON-encoded JSONL ===

def unwrap_layout_file(path: Path) -> list[dict]:
    """Read layout file (JSON-encoded JSONL) and return element list.

    File format: outer JSON string containing \\n-separated JSON objects.
    Steps: read bytes → JSON.parse → split('\\n') → JSON.parse each line.
    """
    raw = path.read_text(encoding="utf-8")
    try:
        unwrapped = json.loads(raw)  # outer JSON string
    except json.JSONDecodeError as e:
        raise ValueError(f"layout file {path.name}: outer JSON parse failed: {e}") from e
    if not isinstance(unwrapped, str):
        # Some files might be plain JSONL already; handle gracefully
        if isinstance(unwrapped, list):
            return unwrapped
        raise ValueError(f"layout file {path.name}: expected string after unwrap, got {type(unwrapped)}")
    lines = unwrapped.split("\n")
    elements: list[dict] = []
    for line_no, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        try:
            elements.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise ValueError(f"layout file {path.name} line {line_no}: {e}") from e
    return elements


# === three-dimension filter ===

def filter_elements(elements: list[dict]) -> list[dict]:
    """Apply 3-dimension filter.

    Returns elements that pass type/id/bounds filters.
    Note: clickable filter is NOT applied here (revised).
    """
    filtered: list[dict] = []
    for el in elements:
        el_type = el.get("type", "")
        el_id = el.get("id", "")
        bounds = el.get("bounds")
        # Dimension 1: type
        if el_type in EXCLUDED_TYPES:
            continue
        if el_type not in RETAINED_TYPES:
            continue
        # Dimension 2: id prefix
        if _matches_excluded_id_prefix(el_id):
            continue
        # Dimension 3: bounds
        if not _is_valid_bounds(bounds):
            continue
        if bounds[1] < STATUS_BAR_Y_MAX:
            continue  # status bar row
        filtered.append(el)
    return filtered


def _matches_excluded_id_prefix(el_id: str) -> bool:
    if not el_id:
        return False
    for prefix in EXCLUDED_ID_PREFIXES:
        if el_id.startswith(prefix):
            return True
    return False


def _is_valid_bounds(bounds) -> bool:
    if not isinstance(bounds, list) or len(bounds) != 4:
        return False
    try:
        x0, y0, x1, y1 = bounds
    except (TypeError, ValueError):
        return False
    if not all(isinstance(v, (int, float)) for v in (x0, y0, x1, y1)):
        return False
    if x0 < 0 or x1 > SCREEN_WIDTH_MAX + 1 or y1 > SCREEN_HEIGHT_MAX + 1:
        return False
    return True


# === frame selection ===

def group_layouts_by_step(layout_dir: Path) -> dict[int, list[Path]]:
    """Group layout files by step_N, sorted by timestamp within each step."""
    if not layout_dir.exists():
        return {}
    groups: dict[int, list[Path]] = {}
    for f in layout_dir.iterdir():
        if not f.is_file():
            continue
        m = LAYOUT_FILE_RE.match(f.name)
        if not m:
            continue
        step = int(m.group(1))
        groups.setdefault(step, []).append(f)
    for step in groups:
        groups[step].sort(key=lambda p: p.name)  # sort by full filename → by timestamp
    return groups


def select_intra_step_frames(step_files: list[Path]) -> tuple[Path | None, Path | None, Path | None]:
    """Select PRE/TRANSITION/POST frames per intra-step 3-frame pattern.

    Returns (pre, transition, post). Falls back to 2-frame (pre, post) or 1-frame (post only).
    """
    if not step_files:
        return None, None, None
    if len(step_files) >= 3:
        return step_files[0], step_files[1], step_files[2]
    if len(step_files) == 2:
        return step_files[0], None, step_files[1]
    return None, None, step_files[0]


# === Jaccard & page_signature ===

def compute_text_set(elements: list[dict]) -> set[str]:
    """Extract text set from filtered elements (text non-empty)."""
    return {el.get("text", "") for el in elements if el.get("text", "")}


def compute_jaccard(set_a: set[str], set_b: set[str]) -> float:
    """Jaccard similarity = |A ∩ B| / |A ∪ B|."""
    if not set_a and not set_b:
        return 1.0  # both empty → identical
    union = set_a | set_b
    if not union:
        return 1.0
    intersection = set_a & set_b
    return len(intersection) / len(union)


def detect_page_signature(post_text_set: set[str]) -> str | None:
    """Detect page_signature per page_signature keyword table.

    Uses substring match (kw in element_text) rather than exact set membership,
    so '登录' matches '登录遇到问题', '一键登录', etc.
    """
    def any_substring_in(keywords: list[str], text_set: set[str]) -> bool:
        return any(kw in t for kw in keywords for t in text_set)

    for page_name, sig in PAGE_SIGNATURES.items():
        required_any = sig.get("required_any", [])
        if not any_substring_in(required_any, post_text_set):
            continue
        required_one_of = sig.get("required_one_of")
        if required_one_of:
            if not any_substring_in(required_one_of, post_text_set):
                continue
        return page_name
    return None


def check_is_real_absence(
    post_elements: list[dict],
    page_signature: str | None,
    keywords: list[str],
) -> dict[str, bool]:
    """Check is_real_absence.

    Returns {keyword: is_absent} per keyword.
    is_real_absence=true requires:
    ① post_frame filtered >= MIN_KEY_ELEMENTS
    ② page_signature matches expected page
    ③ keyword 0 hits in post_frame text set
    """
    post_text_set = compute_text_set(post_elements)
    layout_sufficient = len(post_elements) >= MIN_KEY_ELEMENTS
    signature_ok = page_signature is not None

    result: dict[str, bool] = {}
    for kw in keywords:
        hit_count = sum(1 for t in post_text_set if kw in t)
        is_absent = (
            layout_sufficient
            and signature_ok
            and hit_count == 0
        )
        result[kw] = is_absent
    return result


# === Level judgment ===

def determine_level(
    pre_elements: list[dict] | None,
    post_elements: list[dict] | None,
    adjacent_steps: list[tuple[list[dict], list[dict]]] | None = None,
    *,
    pre_set: set[str] | None = None,
    post_set: set[str] | None = None,
    jaccard: float | None = None,
) -> tuple[str, str | None]:
    """Determine 4-tier layout_comparison_level.

    Returns (level, fallback_reason). Optional pre_set/post_set/jaccard let
    callers reuse a prior computation instead of recomputing here.
    """
    if post_elements is None or len(post_elements) == 0:
        # Try cross-step fallback
        if adjacent_steps:
            for pre_adj, post_adj in adjacent_steps:
                if post_adj and len(post_adj) > 0:
                    return "L3", "cross_step_fallback"
        return "L4", "no_layout_available"

    if pre_elements is None or len(pre_elements) == 0:
        # Only post frame available
        return "L2", "single_frame_no_pre"

    if pre_set is None:
        pre_set = compute_text_set(pre_elements)
    if post_set is None:
        post_set = compute_text_set(post_elements)
    if jaccard is None:
        jaccard = compute_jaccard(pre_set, post_set)
    element_diff = abs(len(pre_elements) - len(post_elements))

    if jaccard >= LEVEL_FRAME_SIMILAR_JACCARD:
        # Frames essentially identical → no real change
        return "L2", "frame_no_state_change"

    if element_diff >= LEVEL_ELEMENT_DIFF_THRESHOLD or jaccard < LEVEL_JACCARD_THRESHOLD:
        return "L1", None  # strong change → paired

    # Some change but below thresholds → still L2
    return "L2", "below_change_thresholds"


# === main analyzer ===

def analyze_layout(
    case_dir: str | Path,
    target_step: int,
    target_step_business_label: str = "",
    is_real_absence_keywords: list[str] | None = None,
) -> LayoutAnalysisResult:
    """Analyze layout for a target step.

    Args:
        case_dir: <uuid>_<case_name> directory path
        target_step: planner step number to analyze (e.g., 5 for step_5)
        target_step_business_label: human-readable label (e.g., "bs_3 点击「立即登录」")
        is_real_absence_keywords: keywords to check for real_absence (e.g., ["微信", "QQ"])

    Returns LayoutAnalysisResult with layout_comparison_level, details, key_elements.
    """
    case_path = Path(case_dir)
    # find layout dir: <case_dir>/<date>/<time>/layout/
    layout_dir = _find_layout_dir(case_path)
    if layout_dir is None:
        return LayoutAnalysisResult(
            layout_comparison_level="L4",
            layout_level_details=None,
            layout_key_elements=[],
            is_real_absence_keywords={kw: True for kw in (is_real_absence_keywords or [])},
            page_signature=None,
            missing_evidence_notes=["layout_dir_not_found"],
            layout_available=False,
            pre_elements=[],
            post_elements=[],
            frame_diff_summary=None,
        )

    step_groups = group_layouts_by_step(layout_dir)
    if target_step not in step_groups:
        return LayoutAnalysisResult(
            layout_comparison_level="L4",
            layout_level_details=None,
            layout_key_elements=[],
            is_real_absence_keywords={kw: True for kw in (is_real_absence_keywords or [])},
            page_signature=None,
            missing_evidence_notes=[f"step_{target_step}_layout_missing"],
            layout_available=False,
            pre_elements=[],
            post_elements=[],
            frame_diff_summary=None,
        )

    target_files = step_groups[target_step]
    pre_path, transition_path, post_path = select_intra_step_frames(target_files)

    # unwrap and filter each frame
    pre_elements = filter_elements(unwrap_layout_file(pre_path)) if pre_path else None
    post_elements = filter_elements(unwrap_layout_file(post_path)) if post_path else None

    # gather adjacent steps for L3 fallback
    adjacent_steps: list[tuple[list[dict], list[dict]]] = []
    for adj_step in (target_step - 1, target_step + 1):
        if adj_step in step_groups:
            adj_pre_p, _adj_trans_p, adj_post_p = select_intra_step_frames(step_groups[adj_step])
            adj_pre = filter_elements(unwrap_layout_file(adj_pre_p)) if adj_pre_p else None
            adj_post = filter_elements(unwrap_layout_file(adj_post_p)) if adj_post_p else None
            if adj_pre is not None or adj_post is not None:
                adjacent_steps.append((adj_pre or [], adj_post or []))

    if pre_elements and post_elements:
        pre_set = compute_text_set(pre_elements)
        post_set = compute_text_set(post_elements)
        jaccard = compute_jaccard(pre_set, post_set)
    else:
        pre_set = set()
        post_set = set()
        jaccard = 1.0

    level, fallback_reason = determine_level(
        pre_elements, post_elements, adjacent_steps,
        pre_set=pre_set, post_set=post_set, jaccard=jaccard,
    )

    page_signature = detect_page_signature(post_set) if post_set else None

    # is_real_absence check
    absence_check = check_is_real_absence(
        post_elements or [], page_signature, is_real_absence_keywords or []
    )

    # build layout_key_elements (post frame, capped at 50)
    layout_key_elements = _build_key_elements(post_elements or [], target_step)[:50]

    layout_available = bool(pre_elements and post_elements)
    top_pre = pre_elements or []
    top_post = post_elements or []
    top_frame_diff_summary: dict | None = None
    if layout_available:
        pre_by_id: dict[str, str] = {
            el.get("id", ""): el.get("text", "")
            for el in top_pre if el.get("id")
        }
        post_by_id: dict[str, str] = {
            el.get("id", ""): el.get("text", "")
            for el in top_post if el.get("id")
        }
        common_ids = set(pre_by_id) & set(post_by_id)
        element_text_changed = sorted(
            id_ for id_ in common_ids if pre_by_id[id_] != post_by_id[id_]
        )
        top_frame_diff_summary = {
            "jaccard": jaccard,
            "element_added": sorted(post_set - pre_set),
            "element_removed": sorted(pre_set - post_set),
            "element_text_changed": element_text_changed,
        }

    details = LayoutLevelDetails(
        target_step=target_step,
        target_step_business_label=target_step_business_label,
        pre_frame_path=str(pre_path.relative_to(case_path)) if pre_path else None,
        transition_frame_path=str(transition_path.relative_to(case_path)) if transition_path else None,
        post_frame_path=str(post_path.relative_to(case_path)) if post_path else None,
        fallback_reason=fallback_reason,
    )

    return LayoutAnalysisResult(
        layout_comparison_level=level,
        layout_level_details=details,
        layout_key_elements=layout_key_elements,
        is_real_absence_keywords=absence_check,
        page_signature=page_signature,
        missing_evidence_notes=[] if level != "L4" else [f"layout_unavailable_for_step_{target_step}"],
        layout_available=layout_available,
        pre_elements=top_pre,
        post_elements=top_post,
        frame_diff_summary=top_frame_diff_summary,
    )


def _find_layout_dir(case_path: Path) -> Path | None:
    """Find layout/ directory under case_path.

    Primary: <case_dir>/<date>/<time>/layout/ (executor's native depth-3 layout).
    Fallback: <case_dir>/layout/ (curated-collection layout where layout/ sits
    at the case root, not nested under date/time).
    """
    if not case_path.exists():
        return None
    for date_dir in case_path.iterdir():
        if not date_dir.is_dir() or not re.match(r"^\d{4}-\d{2}-\d{2}$", date_dir.name):
            continue
        for time_dir in date_dir.iterdir():
            if not time_dir.is_dir() or not re.match(r"^\d{2}-\d{2}-\d{2}$", time_dir.name):
                continue
            layout_dir = time_dir / "layout"
            if layout_dir.exists() and layout_dir.is_dir():
                return layout_dir
    root_layout = case_path / "layout"
    if root_layout.exists() and root_layout.is_dir():
        return root_layout
    return None


def _build_key_elements(elements: list[dict], step: int) -> list[LayoutKeyElement]:
    """Build layout_key_elements list per evidence-package field."""
    result: list[LayoutKeyElement] = []
    for el in elements:
        result.append(LayoutKeyElement(
            step=step,
            id=el.get("id", ""),
            text=el.get("text", ""),
            type=el.get("type", ""),
            bounds=str(el.get("bounds", "")),
            clickable=bool(el.get("clickable", False)),
        ))
    return result

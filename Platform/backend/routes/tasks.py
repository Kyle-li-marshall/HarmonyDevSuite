from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from typing import Optional, List, Dict, Any
from fastapi.responses import FileResponse
from pydantic import BaseModel
from models.models import TaskRequest, TaskExecution, TaskSummary, CodingAgentType
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService
from services.agent_adapters import (
    AgentAdapterError,
    AgentAdapterRegistry,
    AgentServerRequest,
    build_agent_environment,
)
from services.test_execution_service import TestExecutionService
from tools.testcase_input import extract_case_name, parse_batch_test_cases
from utils.task_supervisor import TaskSupervisor
from services.environment_config_service import (
    get_autotest_config,
    get_platform_config,
)
from services.homegraph_service import (
    is_homegraph_enabled_for_task,
    update_index,
)
from application import (
    get_pipeline_service,
    get_agent_adapter_registry,
    get_scenario_service,
    get_task_supervisor,
    get_test_execution_service,
)
import asyncio
import json
from pathlib import Path

from services.trace_service import build_node_trace

router = APIRouter(prefix="/api/tasks", tags=["tasks"])
TEXT_ARTIFACT_SUFFIXES = {".md", ".txt", ".json", ".json5", ".jsonl", ".yaml", ".yml", ".log", ".xml", ".html"}
IMAGE_ARTIFACT_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
FILE_ARTIFACT_SUFFIXES = {".apk", ".aab", ".hap", ".har", ".ipa", ".klib", ".so", ".zip", ".tar", ".gz", ".pdf", ".xlsx", ".xls", ".csv", ".mp4"} | IMAGE_ARTIFACT_SUFFIXES
DIR_ARTIFACT_SUFFIXES = {".framework", ".xcframework"}
ARTIFACT_SUFFIXES = TEXT_ARTIFACT_SUFFIXES | FILE_ARTIFACT_SUFFIXES | DIR_ARTIFACT_SUFFIXES
ARTIFACT_MEDIA_TYPES = {
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".json5": "application/json; charset=utf-8",
    ".jsonl": "application/x-ndjson; charset=utf-8",
    ".yaml": "application/yaml; charset=utf-8",
    ".yml": "application/yaml; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
IGNORED_ARTIFACT_PARTS = {
    ".git",
    ".gradle",
    ".idea",
    ".kotlin",
    ".opencode",
    ".deveco",
    ".claude",
    "node_modules",
    "oh_modules",
    "deriveddata",
}

KMP_ANALYZE_DELIVERABLES = (
    (".a2c/kmp-migration/migration_contract.json", "Migration contract"),
    (".a2c/kmp-migration/spec/prd.md", "PRD"),
    (".a2c/kmp-migration/spec/design.md", "Design"),
    (".a2c/kmp-migration/spec/verification.md", "Verification plan"),
    (".a2c/kmp-migration/nodes/phase1/ui_tree.json", "UI Tree"),
    (".a2c/kmp-migration/nodes/phase1/resource_parity_matrix.json", "Resource parity matrix"),
)
KMP_PREFLIGHT_DELIVERABLES = (
    (".a2c/kmp-migration/nodes/preflight/feature_tree.json", "Feature tree"),
    (".a2c/kmp-migration/nodes/preflight/feature_scope_selection.json", "Feature scope"),
    (".a2c/kmp-migration/nodes/preflight/scope_binding.json", "Scope binding"),
)
KMP_MIGRATION_DELIVERABLES = (
    (".a2c/kmp-migration/implementation_ledger.json", "Implementation ledger"),
    (".a2c/kmp-migration/reports/migration-report.md", "Migration report"),
    (".a2c/kmp-migration/nodes/phase2/logic_fill_status.json", "Logic fill status"),
    (".a2c/kmp-migration/nodes/phase2/resource_fill_status.json", "Resource fill status"),
    (".a2c/kmp-migration/nodes/phase2/post_visual_logic_fill_report.md", "Post-visual logic fill report"),
    (".a2c/kmp-migration/nodes/phase2-migration/report.md", "Phase 2 migration report"),
    (".a2c/kmp-migration/nodes/phase2-migration/visual_alignment.md", "Visual alignment note"),
)
KMP_VALIDATION_DELIVERABLES = (
    (".a2c/kmp-migration/validation_result.json", "Validation result"),
    (".a2c/kmp-migration/nodes/phase3-validation/report.md", "Phase 3 validation report"),
    (".a2c/kmp-migration/nodes/phase3-validation/validation-report.md", "Phase 3 validation report"),
    (".a2c/kmp-migration/nodes/phase3-validation/validation_report.md", "Phase 3 validation report"),
    (".a2c/kmp-migration/nodes/phase3/validation_report.json", "Phase 3 validation report"),
    (".a2c/kmp-migration/nodes/phase3/gate-audit.md", "Phase 3 gate audit"),
    (".a2c/kmp-migration/reports/validation-report.md", "Validation report"),
    (".a2c/kmp-migration/reports/functional-parity-report.md", "Functional parity report"),
    ("test_pipeline_outputs/{task_id}/hap_packaging/hap-packaging.log", "HAP packaging log"),
)
KMP_BENCHMARK_NORMALIZE_DELIVERABLES = (
    (".a2c/kmp-migration/reports/migration-report.md", "Migration report"),
    (".a2c/kmp-migration/source_to_target_mapping.json", "Source mapping"),
    (".a2c/kmp-migration/evaluation/functional_code_parity_matrix.json", "Functional code parity matrix"),
    (".a2c/kmp-migration/reports/functional-parity-report.md", "Functional parity report"),
    (".a2c/kmp-migration/evaluation/ui_code_parity_matrix.json", "UI code parity matrix"),
    (".a2c/kmp-migration/nodes/phase3/fidelity-auditor.md", "Code-level fidelity report"),
)
KMP_TEST_DESIGN_DELIVERABLES = (
    ("test_pipeline_outputs/{task_id}/testcase-gen/test_intents.json", "Test intents"),
    ("test_pipeline_outputs/{task_id}/testcase-gen/test_intents_en.json", "Test intents (EN)"),
)
FEATURE_CHECKLIST_DELIVERABLES = (
    ("test_pipeline_outputs/{task_id}/feature-checklist-gen/feature_tree.json", "Feature tree"),
    ("test_pipeline_outputs/{task_id}/feature-checklist-gen/feature_checklist.md", "Feature checklist"),
    ("test_pipeline_outputs/{task_id}/feature-checklist-gen/feature_tree_en.json", "Feature tree (EN)"),
    ("test_pipeline_outputs/{task_id}/feature-checklist-gen/feature_checklist.xlsx", "Feature checklist (Excel)"),
)
TESTCASE_GEN_DELIVERABLES = (
    ("test_pipeline_outputs/{task_id}/testcase-gen/test_intents.json", "Test intents"),
    ("test_pipeline_outputs/{task_id}/testcase-gen/test_intents_en.json", "Test intents (EN)"),
    ("test_pipeline_outputs/{task_id}/testcase-gen/intent-manifest.md", "Intent manifest"),
)
KMP_FINAL_REPORT_DELIVERABLES = (
    (".a2c/kmp-migration/final_report.md", "Final report"),
    (".a2c/kmp-migration/final_report.json", "Final report"),
    (".a2c/kmp-migration/final-report.md", "Final report"),
    (".a2c/kmp-migration/reports/final-report.md", "Final report"),
)

BACKEND_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _task_history_output_root(task_id: str) -> Optional[Path]:
    root = BACKEND_DATA_DIR / "task_history" / task_id / "outputs"
    return root.resolve() if root.is_dir() else None


def _find_latest_feature_tree(
    test_output_dir: Path,
    preferred_names: List[str],
) -> Optional[Path]:
    """Find a feature tree without following task workspace aliases.

    Agent workspaces may contain symlinks back to the source or target project.
    Restricting lookup to known task artifact directories avoids recursive or
    stale matches below those aliases while preserving language preference.
    """
    known_relative_dirs = (
        Path("source_analysis"),
        Path("feature-checklist-gen"),
        Path(".a2c/kmp-migration/source_analysis"),
        Path(".a2c/kmp-migration/nodes/preflight"),
    )
    try:
        task_dirs = [path for path in test_output_dir.iterdir() if path.is_dir()]
    except OSError:
        return None

    for name in preferred_names:
        matches: List[Path] = []
        for task_dir in task_dirs:
            for relative_dir in known_relative_dirs:
                candidate = task_dir / relative_dir / name
                if candidate.is_file():
                    matches.append(candidate)
        if matches:
            return max(matches, key=lambda path: path.stat().st_mtime)
    return None


KMP_BENCHMARK_SCORE_DELIVERABLES = (
    ("test_pipeline_outputs/{task_id}/benchmark_score/evaluation-report.json", "Benchmark evaluation report"),
    ("test_pipeline_outputs/{task_id}/benchmark_score/evaluation-summary.md", "Benchmark evaluation summary"),
)

# Fidelity evaluation node deliverables
FIDELITY_BASELINE_DELIVERABLES = (
    ("figma_baseline/figma_screenshot.png", "Figma 设计稿截图"),
    ("figma_baseline/figma_layout_raw.json", "Figma 原始布局树"),
    ("figma_baseline/figma_layout_raw_cleaned.json", "Figma 清洗后布局树"),
)
FIDELITY_COMPARE_DELIVERABLES = (
    ("comparison/metrics.json", "对比指标"),
    ("comparison/visual/diff_heatmap.png", "差异热力图"),
    ("comparison/visual/metrics.json", "视觉对比指标"),
    ("comparison/visual/side_by_side.jpg", "并排对比图"),
)
FIDELITY_REPORT_DELIVERABLES = (
    ("report/fidelity_summary.json", "还原度汇总报告"),
    ("report/llm_analysis.json", "LLM 分析报告"),
)


# ─── Figma-to-ArkUI D2C scenario deliverables ──────────────────────
# Each node's explicit artifacts (relative to task_dir). The pipeline
# writes these paths; we just register them so the frontend artifact
# browser can display them per-node.
FIGMA_FETCH_DELIVERABLES = (
    ("figma_fetch/preview.png", "Figma 设计稿截图"),
    ("figma_fetch/FigmaNode.jsx", "Figma JSX 代码"),
    ("figma_fetch/figma_layout_raw.json", "Figma 布局树"),
    ("figma_fetch/figma_meta.json", "Figma 元信息"),
)
REACT_PREVIEW_DELIVERABLES = (
    ("react_preview/src/figma/FigmaNode.jsx", "React JSX 源码"),
    ("react_preview/dist/index.html", "React 构建产物"),
)
ARKUI_BUILD_KEY_ARTIFACTS = (
    "hvigor_build.log",
    "harmony_output/screenshot.png",
    "harmony_output/inspector_tree.json",
    "harmony_output/inspector_tree_content.json",
    "build_errors.json",
)


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _artifact_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".apk", ".aab", ".hap", ".har", ".ipa", ".klib"}:
        return suffix.lstrip(".")
    if suffix in {".framework", ".xcframework"}:
        return "framework"
    if suffix in {".md", ".txt", ".log"}:
        return "text"
    if suffix in IMAGE_ARTIFACT_SUFFIXES:
        return "image"
    if suffix in {".json", ".json5", ".yaml", ".yml", ".xml", ".html"}:
        return "data"
    if suffix == ".pdf":
        return "report"
    return "file"


def _artifact_platform(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".apk", ".aab"}:
        return "android"
    if suffix in {".hap", ".har"}:
        return "harmony"
    if suffix in {".ipa", ".framework", ".xcframework"}:
        return "ios"
    if suffix == ".so":
        parts = {part.lower() for part in path.parts}
        if {"harmonyapp", "ohos", "oh_modules"} & parts:
            return "harmony"
        if {"androidmain", "jnilibs"} & parts:
            return "android"
    return "common"


def _artifact_payload(path: Path, target_root: Path, node_id: str, label: str, task_started_at: Optional[float]) -> dict:
    stat = path.stat()
    is_directory = path.is_dir()
    is_current = task_started_at is None or stat.st_mtime >= task_started_at - 1
    return {
        "node_id": node_id,
        "label": label,
        "path": path.relative_to(target_root).as_posix(),
        "name": path.name,
        "size": 0 if is_directory else stat.st_size,
        "modified_at": stat.st_mtime,
        "type": _artifact_type(path),
        "platform": _artifact_platform(path),
        "is_text": path.suffix.lower() in TEXT_ARTIFACT_SUFFIXES,
        "is_directory": is_directory,
        "origin": "current" if is_current else "existing",
        "is_current": is_current,
    }


def _build_output_label(path: Path, target_root: Path) -> str:
    rel_parts = path.relative_to(target_root).parts
    if path.suffix.lower() in {".framework", ".xcframework"} and "bin" in rel_parts:
        bin_index = rel_parts.index("bin")
        if len(rel_parts) > bin_index + 2:
            target = rel_parts[bin_index + 1]
            build_dir = rel_parts[bin_index + 2].replace("Framework", "")
            return f"Build output · {target} {build_dir}"
    if path.suffix.lower() in {".apk", ".aab", ".hap", ".har", ".ipa"}:
        for part in rel_parts:
            if part in {"debug", "release", "default"}:
                return f"Build output · {part}"
    return "Build output"


def _collect_explicit_files(
    target_root: Path,
    node_id: str,
    files_to_collect: tuple[tuple[str, str], ...],
    task_started_at: Optional[float],
    task_id: Optional[str] = None,
    task_output_root: Optional[Path] = None,
) -> List[dict]:
    items = []
    for rel_path, label in files_to_collect:
        resolved_rel_path = rel_path.format(task_id=task_id) if task_id else rel_path
        for path in _explicit_artifact_candidates(target_root, task_output_root, resolved_rel_path, task_id):
            if path.is_file() and path.suffix.lower() in ARTIFACT_SUFFIXES and _is_inside(path, target_root):
                items.append(_artifact_payload(path, target_root, node_id, label, task_started_at))
                break
    return items


def _explicit_artifact_candidates(
    target_root: Path,
    task_output_root: Optional[Path],
    rel_path: str,
    task_id: Optional[str],
) -> List[Path]:
    candidates: List[Path] = []
    if task_output_root and rel_path.startswith(".a2c/kmp-migration/"):
        candidates.append(task_output_root / rel_path)
        return candidates
    if task_output_root and task_id:
        task_prefix = f"test_pipeline_outputs/{task_id}/"
        if rel_path.startswith(task_prefix):
            candidates.append(task_output_root / rel_path[len(task_prefix):])
    candidates.append(target_root / rel_path)
    return candidates


def _collect_files(root: Path, target_root: Path, node_id: str, label: str, task_started_at: Optional[float]) -> List[dict]:
    if not root.exists():
        return []
    items = []
    for path in sorted(root.rglob("*")):
        if len(items) >= 200:
            break
        if not path.is_file():
            continue
        if any(part.lower() in IGNORED_ARTIFACT_PARTS for part in path.parts):
            continue
        if path.suffix.lower() not in ARTIFACT_SUFFIXES or not _is_inside(path, target_root):
            continue
        items.append(_artifact_payload(path, target_root, node_id, label, task_started_at))
    return items


def _collect_arkui_build_artifacts(
    target_root: Path,
    node_id: str,
    task_started_at: Optional[float],
) -> List[dict]:
    """Scan `build/time-*/round-*/` directories for ArkUI build artifacts.

    The build node nests rounds under time-* groups (fidelity→build
    loop-back creates a new time-* group). We glob for the key files
    (hvigor_build.log, harmony_output/screenshot.png, etc.) in every
    time-*/round-* and return them sorted newest-first so the frontend
    shows the latest round at the top.
    """
    items: List[dict] = []
    build_root = target_root / node_id
    if not build_root.is_dir():
        return items
    # Glob time-*/round-*/<key_file>
    for key_file in ARKUI_BUILD_KEY_ARTIFACTS:
        for path in sorted(
            build_root.glob(f"time-*/round-*/{key_file}"),
            key=lambda p: p.parts,
            reverse=True,
        ):
            if not path.is_file():
                continue
            # Label by round group + file kind
            try:
                time_idx = path.parts[path.parts.index("build") + 1]  # time-N
                round_idx = path.parts[path.parts.index("build") + 2]  # round-N
                label = f"{time_idx}/{round_idx} · {key_file.split('/')[-1]}"
            except (ValueError, IndexError):
                label = key_file
            items.append(_artifact_payload(path, target_root, node_id, label, task_started_at))
    return items


def _collect_build_outputs(
    target_root: Path,
    node_id: str,
    task_started_at: Optional[float],
    include_existing: bool = True,
) -> List[dict]:
    items = []
    # Build artifacts only live below a small set of conventional output roots.
    # Walking the entire project is particularly expensive for KMP repositories
    # containing Gradle, OHPM and generated source trees.
    output_roots: set[Path] = set()
    for pattern in (
        "build/outputs",
        "build/default/outputs",
        "build/bin",
        "*/build/outputs",
        "*/build/default/outputs",
        "*/build/bin",
        "*/*/build/outputs",
        "*/*/build/default/outputs",
        "*/*/build/bin",
    ):
        output_roots.update(path for path in target_root.glob(pattern) if path.is_dir())

    paths = (path for root in output_roots for path in root.rglob("*"))
    for path in sorted(paths):
        if any(part.lower() in IGNORED_ARTIFACT_PARTS for part in path.parts):
            continue
        rel_text = path.relative_to(target_root).as_posix()
        suffix = path.suffix.lower()
        is_build_file = (
            path.is_file()
            and (
                (suffix in {".apk", ".aab"} and "/build/outputs/" in f"/{rel_text}")
                or (suffix in {".hap", ".har"} and ("harmonyApp/" in rel_text or rel_text.startswith("harmonyApp/")))
                or (suffix == ".hap" and ("/build/default/outputs/" in f"/{rel_text}" or "/build/outputs/" in f"/{rel_text}"))
                or suffix == ".ipa"
            )
        )
        is_build_dir = (
            path.is_dir()
            and suffix in DIR_ARTIFACT_SUFFIXES
            and ("/build/bin/" in f"/{rel_text}" or "/build/xcode-frameworks/" in f"/{rel_text}")
        )
        try:
            is_current = task_started_at is None or path.stat().st_mtime >= task_started_at - 1
        except (FileNotFoundError, OSError):
            continue
        if not include_existing and not is_current:
            continue
        if (is_build_file or is_build_dir) and _is_inside(path, target_root):
            items.append(_artifact_payload(path, target_root, node_id, _build_output_label(path, target_root), task_started_at))
    return items


def _artifact_node_dirs(target_root: Path, task_output_root: Optional[Path] = None) -> Dict[str, List[tuple[Path, str]]]:
    private_visual_dir = (
        task_output_root / ".a2c" / "kmp-migration" / "nodes" / "ui-visual-aligner"
        if task_output_root
        else None
    )
    shared_visual_dir = target_root / ".a2c" / "kmp-migration" / "nodes" / "ui-visual-aligner"
    visual_alignment_dirs = [(private_visual_dir, "UI visual alignment artifact")] if private_visual_dir else [(shared_visual_dir, "UI visual alignment artifact")]
    private_loop_dir = (
        task_output_root / ".a2c" / "kmp-migration" / "loops" / "migrate-validate"
        if task_output_root
        else None
    )
    shared_loop_dir = target_root / ".a2c" / "kmp-migration" / "loops" / "migrate-validate"
    migrate_validate_loop_dirs = [(private_loop_dir, "Migrate/validate loop artifact")] if private_loop_dir else [(shared_loop_dir, "Migrate/validate loop artifact")]
    # Android-analysis nodes: scan node-specific output directories
    analysis_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        for node_id, label in (
            ("feature-checklist-gen", "Feature checklist artifact"),
            ("testcase-gen", "Test case artifact"),
        ):
            node_dir = task_output_root / node_id
            if node_dir.is_dir():
                analysis_dirs.setdefault(node_id, []).append((node_dir, label))
        legacy_test_design_dir = task_output_root / "testcase_design"
        if legacy_test_design_dir.is_dir():
            for node_id in ("test-design", "testcase-design", "generate-tests"):
                analysis_dirs.setdefault(node_id, []).append(
                    (legacy_test_design_dir, "Test design artifact")
                )
        legacy_test_execution_dir = task_output_root / "test_execution"
        if legacy_test_execution_dir.is_dir():
            analysis_dirs.setdefault("test-execution", []).append(
                (legacy_test_execution_dir, "Test execution artifact")
            )
    # Fidelity evaluation nodes: directories directly under task_output_root
    fidelity_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        fidelity_dirs["figma-baseline"] = [(task_output_root / "figma_baseline", "Figma baseline data")]
        fidelity_dirs["compare"] = [(task_output_root / "comparison", "Fidelity comparison results")]
        fidelity_dirs["report"] = [(task_output_root / "report", "Fidelity analysis report")]

    # ArkTS OOM single-node output directory
    arkts_oom_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        arkts_dir = task_output_root / "arkts-oom"
        if arkts_dir.is_dir():
            arkts_oom_dirs["arkts-oom"] = [(arkts_dir, "ArkTS OOM诊断产物")]

    # ArkTS OOM (source analysis) single-node output directory
    arkts_oom_source_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        arkts_src_dir = task_output_root / "arkts-oom-source"
        if arkts_src_dir.is_dir():
            arkts_oom_source_dirs["arkts-oom-source"] = [(arkts_src_dir, "ArkTS OOM诊断产物（源码分析）")]

    # Native OOM single-node output directory
    native_oom_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        native_dir = task_output_root / "native-oom"
        if native_dir.is_dir():
            native_oom_dirs["native-oom"] = [(native_dir, "Native OOM诊断产物")]

    # JS Crash single-node output directory
    jscrash_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        jscrash_dir = task_output_root / "jscrash"
        if jscrash_dir.is_dir():
            jscrash_dirs["jscrash"] = [(jscrash_dir, "JS Crash诊断产物")]

    # CPP Crash single-node output directory
    cppcrash_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        cppcrash_dir = task_output_root / "cppcrash"
        if cppcrash_dir.is_dir():
            cppcrash_dirs["cppcrash"] = [(cppcrash_dir, "CPP Crash诊断产物")]

    # AppFreeze single-node output directory
    appfreeze_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        appfreeze_dir = task_output_root / "appfreeze"
        if appfreeze_dir.is_dir():
            appfreeze_dirs["appfreeze"] = [(appfreeze_dir, "AppFreeze诊断产物")]

    return {
        "ui-visual-align": visual_alignment_dirs,
        "migrate": visual_alignment_dirs + migrate_validate_loop_dirs,
        "phase2-migrate": visual_alignment_dirs + migrate_validate_loop_dirs,
        "incremental-migrate": visual_alignment_dirs + migrate_validate_loop_dirs,
        "validate": migrate_validate_loop_dirs,
        "phase3-validate": migrate_validate_loop_dirs,
        **analysis_dirs,
        **fidelity_dirs,
        **arkts_oom_dirs,
        **arkts_oom_source_dirs,
        **native_oom_dirs,
        **jscrash_dirs,
        **cppcrash_dirs,
        **appfreeze_dirs,
    }


def _dedupe_artifacts(items: List[dict]) -> List[dict]:
    seen: set[str] = set()
    unique = []
    for item in items:
        path = item.get("path")
        if path in seen:
            continue
        seen.add(path)
        unique.append(item)
    return unique


def _is_declarative_task(task: TaskExecution) -> bool:
    return bool(task.pipeline.nodes) and all(
        node.type in {"agent", "command"}
        for node in task.pipeline.nodes
    )


def _declarative_task_root(task: TaskExecution) -> Path:
    if not task.assets_output_path:
        raise ValueError("Task output path not configured")
    workspace = Path(task.assets_output_path).expanduser().resolve()
    return workspace.parent if workspace.name == "workspace" else workspace


def _declared_output_path(
    task: TaskExecution,
    output_name: str,
) -> Optional[Path]:
    if not _is_declarative_task(task):
        return None
    task_root = _declarative_task_root(task)
    for node in task.pipeline.nodes:
        spec = node.outputs.get(output_name)
        if not isinstance(spec, dict) or not spec.get("path"):
            continue
        path = (task_root / str(spec["path"])).resolve()
        if _is_inside(path, task_root):
            return path
    return None


def _build_declared_task_artifacts(task: TaskExecution) -> dict:
    task_root = _declarative_task_root(task)
    artifacts: Dict[str, List[dict]] = {}
    for node in task.pipeline.nodes:
        items: List[dict] = []
        for output_name, spec in node.outputs.items():
            if not isinstance(spec, dict) or not spec.get("path"):
                continue
            path = (task_root / str(spec["path"])).resolve()
            if path.is_file() and _is_inside(path, task_root):
                items.append(
                    _artifact_payload(
                        path,
                        task_root,
                        node.id,
                        str(spec.get("label") or output_name),
                        task.started_at.timestamp() if task.started_at else None,
                    )
                )
            elif path.is_dir() and _is_inside(path, task_root):
                items.extend(
                    _collect_files(
                        path,
                        task_root,
                        node.id,
                        str(spec.get("label") or output_name),
                        task.started_at.timestamp() if task.started_at else None,
                    )
                )
        node_dir = task_root / "nodes" / node.id
        artifacts[node.id] = _dedupe_artifacts(items)
        if node.id in {"test-execution", "case-exec"}:
            # AutoTest batch reports are runtime-owned files outside the
            # declared node output projection. Keep them visible through the
            # same task-root artifact boundary without exposing arbitrary
            # workspace files.
            # Static E2E workflows write below the task workspace, while older
            # direct executions wrote the same tree at the task root. Keep
            # both locations visible during the migration.
            reports_roots = (
                task_root / "workspace" / "test_execution" / "reports",
                task_root / "test_execution" / "reports",
            )
            review_files = (
                "review/review-status.json",
                "review/review-summary.json",
                "review/test-result-review-report.md",
            )
            seen_reports_roots: set[Path] = set()
            for reports_root in reports_roots:
                reports_root = reports_root.resolve()
                if reports_root in seen_reports_roots or not reports_root.is_dir():
                    continue
                seen_reports_roots.add(reports_root)
                for report_dir in reports_root.iterdir():
                    if not report_dir.is_dir():
                        continue
                    for relative in review_files:
                        path = report_dir / relative
                        if path.is_file() and _is_inside(path, task_root):
                            items.append(
                                _artifact_payload(
                                    path,
                                    task_root,
                                    node.id,
                                    "Test result review artifact",
                                    task.started_at.timestamp() if task.started_at else None,
                                )
                            )
                    evidence_root = report_dir / "review" / "evidence-packages"
                    if evidence_root.is_dir():
                        for path in evidence_root.glob("*.json"):
                            if path.is_file() and _is_inside(path, task_root):
                                items.append(
                                    _artifact_payload(
                                        path,
                                        task_root,
                                        node.id,
                                        "Test result review evidence",
                                        task.started_at.timestamp() if task.started_at else None,
                                    )
                                )
                artifacts[node.id] = _dedupe_artifacts(items)
    return {
        "task_id": task.id,
        "target_root": str(task_root),
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "artifacts": artifacts,
    }


def _build_task_artifacts(task: TaskExecution, artifact_root: Optional[Path] = None) -> dict:
    if _is_declarative_task(task):
        return _build_declared_task_artifacts(task)
    if artifact_root is not None:
        target_root = artifact_root.expanduser().resolve()
    else:
        assets_root = (
            Path(task.assets_output_path).expanduser().resolve()
            if task.assets_output_path
            else None
        )
        project_root = Path(task.target_project_path).expanduser().resolve()
        target_root = (
            assets_root
            if assets_root is not None and assets_root.is_dir()
            else project_root
            if project_root.is_dir()
            else _task_history_output_root(task.id)
            or assets_root
            or project_root
        )
    result: Dict[str, List[dict]] = {node.id: [] for node in task.pipeline.nodes}
    task_started_at = task.started_at.timestamp() if task.started_at else None
    task_output_root = Path(task.assets_output_path).expanduser().resolve() if task.assets_output_path else target_root
    dirs_by_node = _artifact_node_dirs(target_root, task_output_root)

    for node in task.pipeline.nodes:
        if node.id == "scope-bind":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_PREFLIGHT_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id in {"diff-analyze", "analyze", "phase1-analyze"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_ANALYZE_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id in {"incremental-migrate", "migrate", "phase2-migrate"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_MIGRATION_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id in {"validate", "phase3-validate"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_VALIDATION_DELIVERABLES, task_started_at, task.id, task_output_root))
            if node.status == "completed":
                result[node.id].extend(_collect_build_outputs(target_root, node.id, task_started_at, include_existing=task_output_root is None))
        if node.id in {"benchmark-artifact-normalize"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_BENCHMARK_NORMALIZE_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id in {"test-design", "testcase-design", "generate-tests"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_TEST_DESIGN_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id == "test-execution" and task_output_root:
            testcase_file = task_output_root / "test-execution" / "testcases.jsonl"
            if testcase_file.is_file():
                result[node.id].append(_artifact_payload(testcase_file, target_root, node.id, "Executable test cases", task_started_at))
            reports_root = task_output_root / "test-execution" / "reports"
            for name, label in (
                ("summary.json", "Test summary"),
                ("task_results.jsonl", "Test results"),
                ("task_results.csv", "Test results (CSV)"),
            ):
                for path in sorted(reports_root.glob(f"*/{name}")) if reports_root.is_dir() else []:
                    result[node.id].append(_artifact_payload(path, target_root, node.id, label, task_started_at))
        if node.id in {"feature-checklist-gen", "func-tree-gen"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, FEATURE_CHECKLIST_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id == "testcase-gen":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, TESTCASE_GEN_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id in {"report", "phase4-report"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_FINAL_REPORT_DELIVERABLES, task_started_at, task.id, task_output_root))
            if task_output_root:
                for name, label in (("report.md", "Final report"), ("summary.json", "Task summary")):
                    path = task_output_root / name
                    if path.is_file():
                        result[node.id].append(_artifact_payload(path, target_root, node.id, label, task_started_at))
                reports_root = task_output_root / "test-execution" / "reports"
                for name, label in (
                    ("summary.json", "Test summary"),
                    ("task_results.jsonl", "Test results"),
                    ("task_results.csv", "Test results (CSV)"),
                ):
                    for path in sorted(reports_root.glob(f"*/{name}")) if reports_root.is_dir() else []:
                        result[node.id].append(_artifact_payload(path, target_root, node.id, label, task_started_at))
        if node.id in {"benchmark-score", "score"}:
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_BENCHMARK_NORMALIZE_DELIVERABLES, task_started_at, task.id, task_output_root))
            result[node.id].extend(_collect_explicit_files(target_root, node.id, KMP_BENCHMARK_SCORE_DELIVERABLES, task_started_at, task.id, task_output_root))
        # ─── Figma-to-ArkUI D2C scenario nodes ─────────────────────
        # Each node has its own artifact directory layout:
        #   figma-fetch:    figma_fetch/{preview.png, FigmaNode.jsx, ...}
        #   react-preview:  react_preview/src/figma/FigmaNode.jsx + dist/ +
        #                  react-preview/round-*/{build_errors,fix_report}.json
        #   ui-generate:   Myapplication/entry/src/main/ets/**/*.ets +
        #                  ui-generate/round-*/fix_report.json
        #   build:         build/time-*/round-*/{hvigor_build.log,
        #                  harmony_output/screenshot.png, inspector_tree*.json,
        #                  build_errors.json}
        #   fidelity:      fidelity/round-*/{figma_baseline, comparison, report}/
        if node.id == "figma-fetch":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, FIGMA_FETCH_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id == "react-preview":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, REACT_PREVIEW_DELIVERABLES, task_started_at, task.id, task_output_root))
            # Loop-back fix artifacts (build_errors.json + fix_report.json
            # under <node.id>/round-N/)
            react_loops_dir = target_root / node.id
            if react_loops_dir.is_dir():
                for rf in ("build_errors.json", "fix_report.json"):
                    for path in sorted(react_loops_dir.glob(f"round-*/{rf}"), reverse=True):
                        if path.is_file() and _is_inside(path, target_root):
                            try:
                                round_part = next(p for p in path.parts if p.startswith("round-"))
                                label = f"{round_part} · {rf}"
                            except StopIteration:
                                label = rf
                            result[node.id].append(_artifact_payload(path, target_root, node.id, label, task_started_at))
        if node.id == "ui-generate":
            # Generated ArkTS source files
            arkui_src_root = target_root / "Myapplication" / "entry" / "src" / "main" / "ets"
            if arkui_src_root.is_dir():
                result[node.id].extend(_collect_files(arkui_src_root, target_root, node.id, "ArkTS 源码", task_started_at))
            # Loop-back fix artifacts
            uigen_loops_dir = target_root / node.id
            if uigen_loops_dir.is_dir():
                for rf in ("build_errors.json", "fix_report.json"):
                    for path in sorted(uigen_loops_dir.glob(f"round-*/{rf}"), reverse=True):
                        if path.is_file() and _is_inside(path, target_root):
                            try:
                                round_part = next(p for p in path.parts if p.startswith("round-"))
                                label = f"{round_part} · {rf}"
                            except StopIteration:
                                label = rf
                            result[node.id].append(_artifact_payload(path, target_root, node.id, label, task_started_at))
        if node.id == "build":
            # ArkUI build artifacts (hvigor log, screenshot, UI tree, etc.)
            # nested under build/time-*/round-*/
            result[node.id].extend(_collect_arkui_build_artifacts(target_root, node.id, task_started_at))
        if node.id in ("fidelity", "fidelity-score"):
            # d2c-figma-to-arkui fidelity node delivers only three user-facing
            # artifacts per round:
            #   - report/对比报告.html   (visual comparison HTML report)
            #   - visual_fix_report.json (agent's visual fix summary)
            #   - visual_issues.json     (platform-emitted issue list)
            # Intermediate dirs (figma_baseline/, comparison/, visual/,
            # harmony_output/, etc.) are NOT surfaced — they're internal to
            # the fidelity pipeline and would clutter the artifact browser.
            # The node id in scenarios.yaml is "fidelity-score" but the on-disk
            # artifact directory is always "fidelity/" (see
            # _run_d2c_fidelity_node which writes to task_dir / "fidelity"),
            # so we always scan the "fidelity" subdirectory regardless of id.
            fidelity_root = target_root / "fidelity"
            if fidelity_root.is_dir():
                # Match both legacy fidelity/round-N/ and the current
                # fidelity/loops/visual-fix/round-N/ layouts.
                round_dirs = sorted(
                    list(fidelity_root.glob("round-*"))
                    + list(fidelity_root.glob("loops/*/round-*")),
                    reverse=True,
                )
                for round_dir in round_dirs:
                    if not round_dir.is_dir():
                        continue
                    # 1) report/对比报告.html
                    report_html = round_dir / "report" / "对比报告.html"
                    if report_html.is_file() and _is_inside(report_html, target_root):
                        result[node.id].append(
                            _artifact_payload(report_html, target_root, node.id,
                                             "对比报告", task_started_at)
                        )
                    # 1b) 分维度报告 md（6 份，含 vp 换算 + 同源聚类）
                    for fname, flabel in [
                        ("位置与尺寸报告", "位置与尺寸报告"),
                        ("文本内容报告", "文本内容报告"),
                        ("样式报告-非文本", "样式报告-非文本"),
                        ("样式报告-文本", "样式报告-文本"),
                        ("结构概览报告", "结构概览报告"),
                        ("综合诊断报告", "综合诊断报告"),
                    ]:
                        for md_path in sorted(round_dir.glob(f"report/{fname}*.md")):
                            if md_path.is_file() and _is_inside(md_path, target_root):
                                result[node.id].append(
                                    _artifact_payload(md_path, target_root, node.id,
                                                     flabel, task_started_at)
                                )
                    # 2) round-level visual_fix_report.json + visual_issues.json
                    #    + llm_analysis.json + fix_suggestions.json
                    for fname, flabel in [
                        ("visual_fix_report.json", "视觉修复报告"),
                        ("visual_issues.json", "视觉问题清单"),
                        ("report/llm_analysis.json", "LLM 分析报告"),
                        ("report/fix_suggestions.json", "修复建议"),
                    ]:
                        fpath = round_dir / fname
                        if fpath.is_file() and _is_inside(fpath, target_root):
                            result[node.id].append(
                                _artifact_payload(fpath, target_root, node.id,
                                                 flabel, task_started_at)
                            )
            # Fidelity evaluation nodes: collect key artifacts explicitly
        if node.id == "figma-baseline":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, FIDELITY_BASELINE_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id == "compare":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, FIDELITY_COMPARE_DELIVERABLES, task_started_at, task.id, task_output_root))
        if node.id == "report":
            result[node.id].extend(_collect_explicit_files(target_root, node.id, FIDELITY_REPORT_DELIVERABLES, task_started_at, task.id, task_output_root))
            # Collect Markdown and HTML reports generated by the fidelity
            # report scripts (e.g. "对比报告.md", "对比报告_清洗.html",
            # "元素分析.html", "index.html"). Summary reports ("汇总报告*")
            # are excluded from the artifact list per requirement.
            report_dir = task_output_root / "report" if task_output_root else target_root / "report"
            if report_dir.is_dir():
                for path in sorted(report_dir.glob("*")):
                    if not path.is_file():
                        continue
                    suffix = path.suffix.lower()
                    if suffix not in {".md", ".html"}:
                        continue
                    name = path.name.lower()
                    # Skip summary reports (汇总报告.md / 汇总报告_清洗.html)
                    if "汇总" in path.name or "summary" in name:
                        continue
                    # Skip sub-reports: 对比报告.html is the unified shell that
                    # embeds 对比报告_全量/清洗/内容元素.html and 元素分析.html
                    # via iframes, so only show the shell in the artifact list.
                    if name in {"对比报告_全量.html", "对比报告_清洗.html",
                                "对比报告_内容元素.html", "元素分析.html"}:
                        continue
                    if name == "对比报告.html":
                        # 标签在含视图树与仅元素分析间切换：检查 fidelity_summary.json
                        summary_json_path = path.parent / "fidelity_summary.json"
                        has_layout = True
                        try:
                            if summary_json_path.exists():
                                with open(summary_json_path, encoding="utf-8") as _f:
                                    _sum = json.load(_f)
                                has_layout = bool(_sum.get("has_layout", True))
                        except Exception:
                            pass
                        label = "还原度对比报告(含视图树)" if has_layout else "还原度对比报告(元素分析)"
                    elif name == "index.html":
                        label = "报告总览"
                    elif "对比报告" in name or "report" in name:
                        label = "还原度对比报告"
                    else:
                        label = "还原度报告"
                    if _is_inside(path, target_root):
                        result[node.id].append(_artifact_payload(path, target_root, node.id, label, task_started_at))
        # Skip full directory scan for fidelity nodes (already handled above)
        if node.id not in {"figma-baseline", "compare", "report"}:
            for root, label in dirs_by_node.get(node.id, []):
                result[node.id].extend(_collect_files(root, target_root, node.id, label, task_started_at))

    return {
        "task_id": task.id,
        "target_root": str(target_root),
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "artifacts": {node_id: _dedupe_artifacts(items) for node_id, items in result.items()},
    }


@router.get("/feature-tree-source")
async def get_feature_tree_source(
    lang: str = Query("zh", description="Language preference: 'en' for English, otherwise Chinese"),
):
    """Return the configured feature tree used by the KMP incremental scope picker.

    When lang='en', tries feature_tree_en.json in the same directory first; falls back to feature_tree.json.
    """
    source_path = str((get_platform_config().get("feature_tree") or {}).get("source_path") or "").strip()
    if not source_path:
        raise HTTPException(status_code=404, detail="Feature tree source path is not configured")
    feature_tree_source_path = Path(source_path)
    if not feature_tree_source_path.is_file():
        raise HTTPException(status_code=404, detail=f"Feature tree not found: {feature_tree_source_path}")

    # When English is requested, try feature_tree_en.json in the same directory first
    if lang == "en":
        en_path = feature_tree_source_path.parent / "feature_tree_en.json"
        if en_path.is_file():
            feature_tree_source_path = en_path

    try:
        data = json.loads(feature_tree_source_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=500, detail=f"Invalid feature tree JSON: {e}") from e
    return {
        "source_path": str(feature_tree_source_path),
        "data": data,
        "modified_time": _get_file_modified_time(feature_tree_source_path),
    }


def _get_file_modified_time(path: Path) -> str | None:
    """Return the last-modified time of a file as an ISO 8601 string."""
    import os
    from datetime import datetime, timezone
    try:
        ts = os.path.getmtime(str(path))
        return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().isoformat()
    except Exception:
        return None


@router.get("/feature-tree-from-project")
async def get_feature_tree_from_project(
    android_path: str = Query(..., description="Absolute path to the Android project"),
    lang: str = Query("zh", description="Language preference: 'en' for English, otherwise Chinese"),
):
    """从项目的 test_pipeline_outputs 目录查找 feature_tree[_en].json。"""
    if not android_path:
        raise HTTPException(status_code=400, detail="android_path is required")

    # 从 test_pipeline_outputs 目录查找 feature_tree
    test_output_dir = Path(android_path) / "test_pipeline_outputs"
    if not test_output_dir.is_dir():
        raise HTTPException(status_code=404, detail="未找到功能树文件，请先生成")

    if lang == "en":
        preferred_names = ["feature_tree_en.json", "feature_tree.json"]
    else:
        preferred_names = ["feature_tree.json"]

    latest_path = _find_latest_feature_tree(test_output_dir, preferred_names)

    if not latest_path:
        raise HTTPException(status_code=404, detail="未找到功能树文件，请先生成")

    try:
        data = json.loads(latest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=500, detail=f"Invalid feature tree JSON: {e}") from e

    return {
        "source_path": str(latest_path),
        "data": data,
        "modified_time": _get_file_modified_time(latest_path),
    }


@router.post("", response_model=TaskExecution)
async def create_task(
    request: TaskRequest,
    ps: PipelineService = Depends(get_pipeline_service),
    ss: ScenarioService = Depends(get_scenario_service),
):
    try:
        return ps.create_task(request, ss)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/custom", response_model=TaskExecution)
async def create_custom_task(
    _request: Dict[str, Any],
):
    raise HTTPException(
        status_code=410,
        detail=(
            "Runtime workflow creation has been removed. "
            "Submit a static scenario YAML and create a task by scenario_id."
        ),
    )


@router.post("/preview-prompt")
async def preview_prompt(_request: Dict[str, Any]):
    raise HTTPException(
        status_code=410,
        detail=(
            "Dynamic node prompt preview has been removed. "
            "Prompts are rendered from the selected static scenario YAML."
        ),
    )


@router.get("", response_model=List[TaskSummary])
async def list_tasks(ps: PipelineService = Depends(get_pipeline_service)):
    return ps.list_tasks()


def _task_uses_homegraph(task: TaskExecution) -> bool:
    """Only manage an index when this migration's selected Agent has HomeGraph enabled."""
    return is_homegraph_enabled_for_task(
        task.scenario_id or "",
        task.coding_agent_type,
    )


@router.get("/{task_id}", response_model=TaskExecution)
async def get_task(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return task


@router.delete("/{task_id}")
async def delete_task(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    try:
        ps.delete_task(task_id)
        return {"status": "deleted", "task_id": task_id}
    except ValueError as e:
        detail = str(e)
        status_code = 404 if "not found" in detail else 409
        raise HTTPException(status_code=status_code, detail=detail)


@router.post("/{task_id}/start")
async def start_task(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    try:
        task = ps.get_task(task_id)
        if task and not _is_declarative_task(task) and _task_uses_homegraph(task):
            await asyncio.to_thread(
                update_index,
                task.android_project_path,
                supervisor=ps.task_supervisor,
                task_id=task_id,
            )
        await ps.start_task(task_id)
        return {"status": "started", "task_id": task_id}
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{task_id}/resume-from-failed")
async def resume_task_from_failed(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    try:
        await ps.resume_from_failed(task_id)
        return {"status": "started", "task_id": task_id}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
    tes: TestExecutionService = Depends(get_test_execution_service),
):
    try:
        test_execution_cancelled = await tes.cancel_execution(task_id)
        await ps.cancel_task(task_id)
        return {
            "status": "cancelled",
            "task_id": task_id,
            "test_execution_cancelled": test_execution_cancelled,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{task_id}/stdout/{node_id}")
async def get_stdout(
    task_id: str,
    node_id: str,
    page: int = 1,
    page_size: int = 0,
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Get stdout lines for a node, with optional pagination.

    - page: 1-based page number (default 1)
    - page_size: lines per page; 0 = return all lines (default 0)
    """
    all_lines = ps.get_stdout(task_id, node_id)
    total = len(all_lines)

    if page_size > 0:
        start = (page - 1) * page_size
        end = start + page_size
        paged_lines = all_lines[start:end]
        total_pages = (total + page_size - 1) // page_size
        return {
            "lines": paged_lines,
            "count": len(paged_lines),
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    return {"lines": all_lines, "count": total, "total": total}


@router.get("/{task_id}/processes")
async def get_processes(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    processes = ps.get_processes(task_id)
    return {"processes": [p.model_dump(mode="json") for p in processes]}


@router.get("/{task_id}/trace/{node_id}")
async def get_node_trace(
    task_id: str,
    node_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
    registry: AgentAdapterRegistry = Depends(get_agent_adapter_registry),
):
    """Get session trace data for a node: messages, timings, skills, prompt."""
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if _is_declarative_task(task):
        task_root = _declarative_task_root(task)
    elif task.assets_output_path:
        workspace = Path(task.assets_output_path).expanduser().resolve()
        task_root = workspace.parent if workspace.name == "workspace" else workspace
    else:
        raise HTTPException(status_code=404, detail="Task output path not configured")
    node_dir = task_root / "nodes" / node_id
    if not node_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Node directory not found: {node_id}")
    return build_node_trace(node_dir, adapter_registry=registry)


def _get_fidelity_artifact_root(task: TaskExecution) -> Optional[Path]:
    """For fidelity tasks, assets_output_path is the task_id directory itself."""
    if task.scenario_id != "eval-ui-fidelity":
        return None
    if task.assets_output_path:
        root = Path(task.assets_output_path).expanduser().resolve()
        if root.is_dir():
            return root
    return None


@router.get("/{task_id}/artifacts")
async def get_task_artifacts(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if _is_declarative_task(task):
        return _build_declared_task_artifacts(task)
    fidelity_root = _get_fidelity_artifact_root(task)
    if fidelity_root and fidelity_root.is_dir():
        return _build_task_artifacts(task, fidelity_root)
    target_root = Path(task.assets_output_path).expanduser() if task.assets_output_path else Path(task.target_project_path).expanduser()
    if not target_root.is_dir():
        raise HTTPException(status_code=404, detail="Target project path not found")
    return _build_task_artifacts(task)


@router.get("/{task_id}/artifacts/file")
async def get_task_artifact_file(
    task_id: str,
    path: str = Query(...),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if _is_declarative_task(task):
        target_root = _declarative_task_root(task)
    else:
        fidelity_root = _get_fidelity_artifact_root(task)
        target_root = (
            fidelity_root
            if fidelity_root and fidelity_root.is_dir()
            else Path(task.assets_output_path).expanduser().resolve()
            if task.assets_output_path
            else Path(task.target_project_path).expanduser().resolve()
        )
    file_path = (target_root / path).resolve()
    if not _is_inside(file_path, target_root):
        raise HTTPException(status_code=400, detail="Artifact path escapes target project")
    if not file_path.exists() or file_path.is_dir():
        raise HTTPException(status_code=404, detail="Artifact file not found")
    media_type = ARTIFACT_MEDIA_TYPES.get(file_path.suffix.lower())
    disposition = "inline" if file_path.suffix.lower() in ARTIFACT_MEDIA_TYPES else "attachment"
    return FileResponse(
        str(file_path),
        filename=file_path.name,
        media_type=media_type,
        content_disposition_type=disposition,
    )


@router.get("/{task_id}/artifacts/raw/{file_path:path}")
async def get_task_artifact_raw_file(
    task_id: str,
    file_path: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Serve an artifact file via a path-based URL.

    Unlike the query-param ``file`` endpoint, this route encodes the file path
    in the URL path segment, so that relative URLs inside HTML files (e.g.
    ``<img src="assets/figma/1.png">``) resolve correctly against this URL
    instead of being interpreted as sibling routes.
    """
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if _is_declarative_task(task):
        target_root = _declarative_task_root(task)
    else:
        fidelity_root = _get_fidelity_artifact_root(task)
        target_root = (
            fidelity_root
            if fidelity_root and fidelity_root.is_dir()
            else Path(task.assets_output_path).expanduser().resolve()
            if task.assets_output_path
            else Path(task.target_project_path).expanduser().resolve()
        )
    resolved = (target_root / file_path).resolve()
    if not _is_inside(resolved, target_root):
        raise HTTPException(status_code=400, detail="Artifact path escapes target project")
    if not resolved.exists() or resolved.is_dir():
        raise HTTPException(status_code=404, detail="Artifact file not found")
    media_type = ARTIFACT_MEDIA_TYPES.get(resolved.suffix.lower())
    disposition = "inline" if resolved.suffix.lower() in ARTIFACT_MEDIA_TYPES else "attachment"
    return FileResponse(
        str(resolved),
        filename=resolved.name,
        media_type=media_type,
        content_disposition_type=disposition,
    )


@router.post("/{task_id}/kill-process")
async def kill_process(task_id: str, ps: PipelineService = Depends(get_pipeline_service)):
    """Kill the running agent process for a task."""
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    processes = ps.get_processes(task_id)
    running = [p for p in processes if p.status == "running"]
    if not running:
        raise HTTPException(status_code=404, detail="No running process found")
    killed = []
    for p in running:
        result = await ps.kill_process(task_id, p.pid)
        if result:
            killed.append(result.pid)
    return {"killed": killed, "count": len(killed)}


@router.get("/{task_id}/artifacts/{artifact_type}")
async def get_task_artifact(
    task_id: str,
    artifact_type: str,
    lang: str = Query("zh", description="Language preference: 'en' for English, otherwise Chinese"),
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Fetch generated artifacts (feature_tree or test_intents) for a task.

    Searches multiple candidate paths and also does a recursive search
    under the target project to find the file, so artifacts generated
    by any scenario (standalone or embedded in a larger pipeline) are
    always bound to the task.

    When lang='en', tries English variants first for localized artifacts;
    falls back to Chinese/default files.
    """
    import json
    import os

    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    if _is_declarative_task(task):
        declared = _declared_output_path(task, artifact_type)
        if not declared or not declared.is_file():
            raise HTTPException(
                status_code=404,
                detail=f"{artifact_type} not generated yet",
            )
        try:
            data = await asyncio.to_thread(_read_json_file, str(declared))
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to read {artifact_type}: {exc}",
            ) from exc
        return {"data": data, "file_path": str(declared)}

    task_output = task.assets_output_path or ""
    if not task_output:
        raise HTTPException(status_code=404, detail="Task output path not configured")

    # Candidate file names for each artifact type
    if lang == "en":
        artifact_filenames = {
            "feature_tree": ["feature_tree_en.json", "feature_tree.json"],
            "test_intents": ["test_intents_en.json", "test_intents.json"],
        }
    else:
        artifact_filenames = {
            "feature_tree": ["feature_tree.json"],
            "test_intents": ["test_intents.json"],
        }
    filenames = artifact_filenames.get(artifact_type)
    if not filenames:
        raise HTTPException(status_code=404, detail=f"Unknown artifact type: {artifact_type}")

    # Search in node-specific subdirectory first, then output root
    task_subdirs = {
        "feature_tree": "feature-checklist-gen",
        "test_intents": "testcase-gen",
    }
    task_subdir = task_subdirs.get(artifact_type, "")

    candidate_dirs = []
    if task_subdir:
        candidate_dirs.append(os.path.join(task_output, task_subdir))
    candidate_dirs.append(task_output)

    file_path = None
    for d in candidate_dirs:
        for fname in filenames:
            p = os.path.join(d, fname)
            if os.path.isfile(p):
                file_path = p
                break
        if file_path:
            break

    if not file_path:
        raise HTTPException(status_code=404, detail=f"{artifact_type} not generated yet")

    try:
        data = await asyncio.to_thread(_read_json_file, file_path)
        return {"data": data, "file_path": file_path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read {artifact_type}: {str(e)}")


def _read_json_file(path: str):
    """Helper to read a JSON file synchronously (called via to_thread)."""
    import json
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ #
# Test execution endpoints (driven by TestExecutionService / AutoTestAgent)
# ------------------------------------------------------------------ #

def _find_task_output_file(task: TaskExecution, filename: str | list[str]) -> Optional[Path]:
    filenames = [filename] if isinstance(filename, str) else filename
    if not task.assets_output_path:
        return None
    if _is_declarative_task(task):
        for node in task.pipeline.nodes:
            for spec in node.outputs.values():
                if not isinstance(spec, dict) or not spec.get("path"):
                    continue
                candidate = (
                    _declarative_task_root(task) / str(spec["path"])
                ).resolve()
                if (
                    candidate.name in filenames
                    and candidate.exists()
                    and _is_inside(candidate, _declarative_task_root(task))
                ):
                    return candidate
        return None
    output_root = Path(task.assets_output_path)
    for name in filenames:
        for subdir in ("feature-checklist-gen", "testcase-gen"):
            candidate = output_root / subdir / name
            if candidate.exists():
                return candidate
        candidate = output_root / name
        if candidate.exists():
            return candidate
    return None


@router.get("/{task_id}/test-intents")
async def get_test_intents(
    task_id: str,
    lang: str = Query("zh", description="Language preference: 'en' for English, otherwise Chinese"),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    filenames = ["test_intents_en.json", "test_intents.json"] if lang == "en" else ["test_intents.json"]
    intents_path = _find_task_output_file(task, filenames)
    if not intents_path:
        # Fallback for e2e-test-execution: return user-input test cases
        if task.single_test_case or task.batch_test_cases:
            import json
            test_cases = []
            idx = 0
            if task.single_test_case:
                idx += 1
                test_cases.append({
                    "id": f"user-case-{idx}",
                    "title": f"用户输入用例-{idx}",
                    "steps": task.single_test_case.strip(),
                    "feature_path": "",
                    "source_file": "",
                })
            if task.batch_test_cases:
                for steps in parse_batch_test_cases(task.batch_test_cases):
                    if not steps:
                        continue
                    idx += 1
                    test_cases.append({
                        "id": f"user-case-{idx}",
                        "title": extract_case_name(steps) or f"导入用例-{idx}",
                        "steps": steps,
                        "feature_path": "",
                        "source_file": "",
                    })
            return {"statistics": {"independent": len(test_cases), "total": len(test_cases)}, "independent_intents": test_cases}
        raise HTTPException(status_code=404, detail="Test intents not found")
    from fastapi.responses import Response
    content = intents_path.read_text(encoding="utf-8")
    return Response(content=content, media_type="application/json")


class StartTestExecutionRequest(BaseModel):
    selected_ids: Optional[List[str]] = None
    model_override: Optional[dict] = None
    enable_result_review: bool = True


class ContinueFunctionalLoopRequest(BaseModel):
    reports_dir: str


@router.post("/{task_id}/functional-loop/continue-from-report")
async def continue_functional_loop_from_report(
    task_id: str,
    request: ContinueFunctionalLoopRequest,
):
    raise HTTPException(
        status_code=410,
        detail=(
            "The legacy functional remediation loop has been removed. "
            "Create or resume a static declarative workflow instead."
        ),
    )


@router.get("/{task_id}/test-execution/intents")
async def get_execution_intents(
    task_id: str,
    lang: str = Query("zh", description="Language preference: 'en' for English, otherwise Chinese"),
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    try:
        summary = tes.get_intents(task_id, task.target_project_path, lang, task_output_path=task.assets_output_path)
        return summary
    except FileNotFoundError:
        # Fallback: build a synthetic summary from user-provided test cases
        single = (task.single_test_case or "").strip()
        batch = (task.batch_test_cases or "").strip()
        items = []
        if single:
            items.append({"id": "user-case-1", "steps_preview": single, "description": single})
        if batch:
            for steps in parse_batch_test_cases(batch):
                if steps:
                    items.append({
                        "id": f"user-case-{len(items) + 1}",
                        "steps_preview": steps,
                        "description": steps,
                        "case_name": extract_case_name(steps),
                    })
        if not items:
            raise HTTPException(status_code=404, detail="test_intents.json not found")
        return {
            "statistics": {
                "total": len(items),
                "independent": len(items),
                "setup": 0,
                "dependent": 0,
                "blocked": 0,
                "function_points": 0,
            },
            "app_package_name": "",
            "domains": [{
                "domain": "用户输入用例" if lang != "en" else "User Test Cases",
                "independent": items,
                "setup": [],
                "dependent": [],
                "blocked": [],
            }],
        }


@router.post("/{task_id}/test-execution/start")
async def start_test_execution(
    task_id: str,
    request: StartTestExecutionRequest,
    lang: str = Query("zh", description="Language preference: 'en' for English, otherwise Chinese"),
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if _is_declarative_task(task):
        raise HTTPException(
            status_code=409,
            detail=(
                "Declarative workflow tasks must execute through WorkflowEngine; "
                "the legacy direct test-execution endpoint is unavailable."
            ),
        )

    async def broadcast_ws(tid, msg):
        await ps._broadcast_ws(tid, msg)

    try:
        result = await tes.start_execution(
            task_id=task_id,
            android_path=task.target_project_path,
            selected_ids=request.selected_ids,
            model_override=request.model_override,
            enable_result_review=request.enable_result_review,
            broadcast_ws=broadcast_ws,
            pipeline_service=None,
            lang=lang,
            task_output_path=task.assets_output_path,
            device_sn_override=task.device_sn,
            device_sns_override=task.device_sns,
        )
        return result
    except FileNotFoundError:
        # No test_intents.json — fall back to user-provided test cases
        if task.single_test_case or task.batch_test_cases:
            result = await tes.start_execution_from_testcases(
                task_id=task_id,
                android_path=task.target_project_path or task.assets_output_path or "",
                single_test_case=task.single_test_case,
                batch_test_cases=task.batch_test_cases,
                device_sn_override=task.device_sn,
                device_sns_override=task.device_sns,
                model_override=request.model_override,
                enable_result_review=request.enable_result_review,
                broadcast_ws=broadcast_ws,
                pipeline_service=None,
                task_output_path=task.assets_output_path,
            )
            return result
        raise HTTPException(status_code=404, detail="test_intents.json not found")
    except (RuntimeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{task_id}/test-execution/status")
async def get_test_execution_status(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    status = tes.get_execution_status_from_task(task_id, task.target_project_path, task, task_output_path=task.assets_output_path)
    if not status:
        raise HTTPException(status_code=404, detail="No test execution found")
    return status


@router.post("/{task_id}/test-execution/cancel")
async def cancel_test_execution(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
):
    result = await tes.cancel_execution(task_id)
    if not result:
        raise HTTPException(status_code=400, detail="No running execution to cancel")
    return {"status": "cancelled", "task_id": task_id}


@router.get("/{task_id}/test-execution/reports")
async def list_test_reports(
    task_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return tes.list_reports(task_id, task.target_project_path or task.assets_output_path or "", task_output_path=task.assets_output_path)


@router.get("/{task_id}/test-execution/reports/{exec_id}")
async def get_test_report_detail(
    task_id: str,
    exec_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    detail = tes.get_report_detail(task_id, task.target_project_path or task.assets_output_path or "", exec_id, task_output_path=task.assets_output_path)
    if not detail:
        raise HTTPException(status_code=404, detail="Report not found")
    return detail


@router.get("/{task_id}/test-execution/reports/{exec_id}/summary/html")
async def get_test_summary_html_report(
    task_id: str,
    exec_id: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    html = tes.get_summary_html(
        task_id,
        task.target_project_path or task.assets_output_path or "",
        exec_id,
        task_output_path=task.assets_output_path,
    )
    if html is None:
        raise HTTPException(status_code=404, detail="Summary HTML report not found")
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)


@router.get("/{task_id}/test-execution/reports/{exec_id}/summary/asset")
async def get_test_summary_asset(
    task_id: str,
    exec_id: str,
    p: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    asset = tes.get_summary_asset(
        task_id,
        task.target_project_path or task.assets_output_path or "",
        exec_id,
        p,
        task_output_path=task.assets_output_path,
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    data, mime = asset
    from fastapi.responses import Response
    return Response(content=data, media_type=mime)


@router.get("/{task_id}/test-execution/reports/{exec_id}/cases/{case_dir}/html")
async def get_case_html_report(
    task_id: str,
    exec_id: str,
    case_dir: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    html = tes.get_case_html(task_id, task.target_project_path or task.assets_output_path or "", exec_id, case_dir, task_output_path=task.assets_output_path)
    if html is None:
        raise HTTPException(status_code=404, detail="Case HTML report not found")
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)


@router.get("/{task_id}/test-execution/reports/{exec_id}/cases/{case_dir}/asset")
async def get_case_asset(
    task_id: str,
    exec_id: str,
    case_dir: str,
    p: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    asset = tes.get_case_asset(task_id, task.target_project_path or task.assets_output_path or "", exec_id, case_dir, p, task_output_path=task.assets_output_path)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    data, mime = asset
    from fastapi.responses import Response
    return Response(content=data, media_type=mime)


@router.get("/{task_id}/test-execution/reports/{exec_id}/review/{artifact_path:path}")
async def get_review_artifact(
    task_id: str,
    exec_id: str,
    artifact_path: str,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    artifact = tes.get_review_artifact(
        task_id,
        task.target_project_path or task.assets_output_path or "",
        exec_id,
        f"review/{artifact_path}",
        task_output_path=task.assets_output_path,
    )
    if artifact is None:
        raise HTTPException(status_code=404, detail="Review artifact not found")
    data, mime = artifact
    from fastapi.responses import Response
    return Response(content=data, media_type=mime)


_EVIDENCE_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


@router.get("/{task_id}/test-execution/evidence-asset")
async def get_evidence_asset(
    task_id: str,
    path: str = Query(...),
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Serve an evidence image (e.g. AutoTest screenshots) by absolute or task-relative path.

    Screenshot paths recorded in evidence packages are backend-local filesystem
    paths. This endpoint maps them to HTTP without exposing arbitrary files:
    the resolved path must stay inside the task root and be an image file.
    """
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    if _is_declarative_task(task):
        target_root = _declarative_task_root(task)
    else:
        target_root = (
            Path(task.assets_output_path).expanduser().resolve()
            if task.assets_output_path
            else Path(task.target_project_path).expanduser().resolve()
        )
    candidate = Path(path).expanduser()
    file_path = candidate.resolve() if candidate.is_absolute() else (target_root / path).resolve()
    if not _is_inside(file_path, target_root):
        print(f"[WARN] evidence-asset escapes task dir: {path}", flush=True)
        raise HTTPException(status_code=400, detail="Evidence path escapes task directory")
    if not file_path.is_file():
        print(f"[WARN] evidence-asset not found: {path} (resolved: {file_path})", flush=True)
        raise HTTPException(status_code=404, detail="Evidence asset not found")
    if file_path.suffix.lower() not in _EVIDENCE_IMAGE_SUFFIXES:
        raise HTTPException(status_code=400, detail="Not an evidence image")
    media_type = ARTIFACT_MEDIA_TYPES.get(file_path.suffix.lower(), "application/octet-stream")
    return FileResponse(str(file_path), filename=file_path.name, media_type=media_type)


# ── Vibe Coding (opencode web embed) ──

import subprocess
import shutil
from pathlib import Path as _Path
from utils.which import which as _which

class VibeStartRequest(BaseModel):
    port: int = 21300
    target_path: str = ""


def _vibe_process_group_kwargs() -> dict:
    if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def _vibe_process(
    supervisor: TaskSupervisor,
    key: str,
) -> Optional[subprocess.Popen]:
    managed = _vibe_record(supervisor, key)
    return managed.process if managed else None


def _vibe_record(supervisor: TaskSupervisor, key: str):
    return next(
        (
            record
            for record in reversed(supervisor.list_managed(key))
            if record.owner == "vibe" and record.pid is not None
        ),
        None,
    )


def _prepare_vibe_server(
    registry: AgentAdapterRegistry,
    agent_type: CodingAgentType,
    port: int,
    target: _Path,
    *,
    pure: bool,
    cors: tuple[str, ...] = (),
    scenario_id: Optional[str] = None,
):
    if agent_type == CodingAgentType.JIUWENSWARM:
        raise HTTPException(
            status_code=400,
            detail="JiuwenSwarm 当前不提供可嵌入的 serve/Web 模式，Vibe Coding 不会回退到 OpenCode",
        )
    adapter = registry.get(agent_type.value)
    runtime_config = get_platform_config()
    autotest_config = get_autotest_config()
    env = build_agent_environment(
        adapter.name,
        runtime_config,
        autotest_config=autotest_config,
        suite_root=_Path(__file__).resolve().parents[3],
        scenario_id=scenario_id,
    )
    env.pop("OPENCODE_SERVER_PASSWORD", None)
    env.pop("OPENCODE_SERVER_USERNAME", None)
    try:
        invocation = adapter.prepare_server(
            AgentServerRequest(
                working_dir=target,
                port=port,
                options={
                    "pure": pure,
                    "cors": cors,
                    "env": env,
                    "runtime_config": runtime_config,
                    "autotest_config": autotest_config,
                },
            )
        )
    except AgentAdapterError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return invocation, adapter.display_name or adapter.name

@router.post("/{task_id}/vibe-coding/start")
async def start_vibe_coding(
    task_id: str,
    req: VibeStartRequest,
    ps: PipelineService = Depends(get_pipeline_service),
    adapters: AgentAdapterRegistry = Depends(get_agent_adapter_registry),
):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    # Stop existing if any
    existing = _vibe_record(ps.task_supervisor, task_id)
    if existing is not None and existing.pid is not None:
        await ps.task_supervisor.terminate_process(task_id, existing.pid)

    target = req.target_path or task.target_project_path or task.android_project_path
    if not target or not _Path(target).exists():
        raise HTTPException(status_code=400, detail=f"Target path not found: {target}")

    import socket
    def is_port_free(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return True
            except OSError:
                return False

    # Find a free port starting from req.port
    actual_port = req.port
    for _ in range(20):
        if is_port_free(actual_port):
            break
        actual_port += 1
    else:
        raise HTTPException(status_code=500, detail="No free port available for Vibe Coding")

    invocation, agent_label = _prepare_vibe_server(
        adapters,
        task.coding_agent_type,
        actual_port,
        _Path(target),
        pure=True,
        scenario_id=task.scenario_id,
    )

    proc = None
    try:
        proc = subprocess.Popen(
            invocation.command,
            cwd=invocation.cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=invocation.env,
            **_vibe_process_group_kwargs(),
        )
        ps.task_supervisor.register_process(
            task_id,
            proc,
            name="vibe-server",
            owner="vibe",
            metadata={
                "port": actual_port,
                "agent": agent_label,
                "agent_type": task.coding_agent_type.value,
            },
        )
        # Wait briefly to check if process stays alive
        await asyncio.sleep(5)
        if proc.poll() is not None:
            ps.task_supervisor.unregister_process(task_id, proc.pid, "failed")
            raise HTTPException(
                status_code=500,
                detail=f"{agent_label} web exited immediately",
            )

        return {
            "status": "ok",
            "port": actual_port,
            "url": f"http://127.0.0.1:{actual_port}",
            "pid": proc.pid,
            "agent_type": task.coding_agent_type.value,
            "agent_label": agent_label,
        }
    except asyncio.CancelledError:
        if proc is not None:
            await ps.task_supervisor.terminate_process(task_id, proc.pid)
            ps.task_supervisor.unregister_process(task_id, proc.pid, "cancelled")
        raise
    except HTTPException:
        raise
    except Exception as e:
        if proc is not None:
            await ps.task_supervisor.terminate_process(task_id, proc.pid)
            ps.task_supervisor.unregister_process(task_id, proc.pid, "failed")
        raise HTTPException(status_code=500, detail=f"Failed to start opencode web: {e}")


@router.post("/{task_id}/vibe-coding/stop")
async def stop_vibe_coding(
    task_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    record = _vibe_record(ps.task_supervisor, task_id)
    if record is not None and record.pid is not None:
        port = (record.metadata or {}).get("port")
        await ps.task_supervisor.terminate_process(task_id, record.pid)
        _terminate_vibe_port(port)
    return {"status": "ok"}


@router.get("/{task_id}/vibe-coding/status")
async def vibe_coding_status(
    task_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    record = _vibe_record(ps.task_supervisor, task_id)
    if record is None or record.pid is None:
        return {"status": "stopped"}
    port = (record.metadata or {}).get("port")
    if not (
        ps.task_supervisor.is_process_running(task_id, record.pid)
        or _is_vibe_port_listening(port)
    ):
        ps.task_supervisor.unregister_process(task_id, record.pid)
        return {"status": "stopped"}
    return {"status": "running", "pid": record.pid}


@router.get("/{task_id}/vibe-coding/port")
async def get_vibe_port(
    task_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    record = _vibe_record(ps.task_supervisor, task_id)
    port = (record.metadata or {}).get("port") if record else None
    if port:
        return {"port": port}
    raise HTTPException(status_code=404, detail="Vibe coding not started")


# ── Standalone Vibe Coding (no task required) ──
# Registered on a separate router to avoid path collision with /{task_id}/vibe-coding/*

from fastapi import APIRouter as _AR

vibe_router = _AR(prefix="/api/vibe-coding", tags=["vibe-coding"])
_STANDALONE_VIBE_DEFAULT_PATH = _Path(__file__).resolve().parents[3]

class StandaloneVibeStartRequest(BaseModel):
    port: int = 21300
    target_path: str = ""
    agent_type: str = "auto"


def _standalone_vibe_agent_options(
    registry: AgentAdapterRegistry,
) -> List[Dict[str, Any]]:
    return [
        {
            "id": name,
            "label": registry.get(name).display_name,
            "available": registry.get(name).is_available(),
        }
        for name in ("deveco-coder", "opencode")
    ]


def _resolve_standalone_vibe_agent(
    agent_type: str,
    registry: AgentAdapterRegistry,
) -> tuple[str, str]:
    requested = (agent_type or "auto").strip().lower()
    if requested not in {"auto", "deveco-coder", "opencode"}:
        raise HTTPException(status_code=400, detail=f"Unsupported Vibe Coding agent: {agent_type}")

    candidates = ["deveco-coder", "opencode"] if requested == "auto" else [requested]
    for candidate in candidates:
        adapter = registry.get(candidate)
        if adapter.is_available():
            return adapter.display_name, candidate

    requested_label = "DevEco Code" if requested == "deveco-coder" else "OpenCode"
    if requested == "auto":
        requested_label = "DevEco Code / OpenCode"
    raise HTTPException(status_code=500, detail=f"{requested_label} CLI not found in PATH")


def _is_vibe_port_listening(port: Optional[int]) -> bool:
    if not port:
        return False
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        try:
            sock.connect(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _terminate_vibe_port(port: Optional[int]) -> None:
    if not port:
        return
    try:
        import psutil

        listener_pids = {
            connection.pid
            for connection in psutil.net_connections(kind="inet")
            if connection.pid
            and connection.status == psutil.CONN_LISTEN
            and connection.laddr
            and connection.laddr.port == port
        }
        processes = []
        for pid in listener_pids:
            try:
                process = psutil.Process(pid)
                process.terminate()
                processes.append(process)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        if processes:
            _, alive = psutil.wait_procs(processes, timeout=0.5)
            for process in alive:
                try:
                    process.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
    except Exception:
        pass

    if not _is_vibe_port_listening(port):
        return

    # macOS may deny psutil's system-wide connection scan even when lsof can
    # inspect this user-owned listener.
    try:
        import os
        import signal
        import time

        result = subprocess.run(
            ["lsof", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        listener_pids = [
            int(raw_pid.strip())
            for raw_pid in result.stdout.splitlines()
            if raw_pid.strip().isdigit()
        ]
        for pid in listener_pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for _ in range(10):
            if not _is_vibe_port_listening(port):
                return
            time.sleep(0.05)
        for pid in listener_pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        for _ in range(10):
            if not _is_vibe_port_listening(port):
                return
            time.sleep(0.05)
    except (OSError, subprocess.SubprocessError):
        pass


def _encode_vibe_directory(directory: str) -> str:
    import base64

    return base64.urlsafe_b64encode(directory.encode("utf-8")).decode("ascii").rstrip("=")


def _path_is_same_or_descendant(path_value: str, candidate_value: str) -> bool:
    try:
        path = _Path(path_value).expanduser().resolve(strict=False)
        candidate = _Path(candidate_value).expanduser().resolve(strict=False)
    except (OSError, ValueError):
        return False

    try:
        path.relative_to(candidate)
        return True
    except ValueError:
        return False


def _session_task_match_score(session: Dict[str, Any], task: TaskExecution) -> Optional[int]:
    directory = str(session.get("directory") or "")
    if not directory:
        return None

    try:
        session_task_ids = {
            part for part in _Path(directory).parts
            if part.startswith("task-")
        }
        if session_task_ids:
            return 1_000_000 if task.id in session_task_ids else None
    except (OSError, ValueError):
        pass

    # Prefer task-specific output paths over project roots. A session directory
    # may be equal to or nested inside a task path, but a generic parent
    # directory must never match every task below it.
    task_paths = (
        (task.assets_output_path, 40_000),
        (task.report_output_path, 30_000),
        (task.target_project_path, 20_000),
        (task.android_project_path, 10_000),
    )
    scores = []
    for task_path, priority in task_paths:
        if not task_path or not _path_is_same_or_descendant(directory, str(task_path)):
            continue
        try:
            path_depth = len(_Path(str(task_path)).expanduser().resolve(strict=False).parts)
        except (OSError, ValueError):
            path_depth = 0
        scores.append(priority + path_depth)
    return max(scores) if scores else None


def _session_matches_task(session: Dict[str, Any], task: TaskExecution) -> bool:
    return _session_task_match_score(session, task) is not None


def _select_vibe_session_task_id(
    session: Dict[str, Any],
    tasks: List[TaskExecution],
) -> Optional[str]:
    scored = [
        (score, task.id)
        for task in tasks
        if (score := _session_task_match_score(session, task)) is not None
    ]
    if not scored:
        return None

    best_score = max(score for score, _ in scored)
    best_task_ids = {task_id for score, task_id in scored if score == best_score}
    # Shared project paths cannot prove which task owns the session. Hiding an
    # ambiguous session is safer than repeating the same record under each task.
    return next(iter(best_task_ids)) if len(best_task_ids) == 1 else None


def _normalize_vibe_session(session: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    session_id = str(session.get("id") or "")
    directory = str(session.get("directory") or "")
    if not session_id or not directory:
        return None

    time_data = session.get("time") if isinstance(session.get("time"), dict) else {}
    model_data = session.get("model") if isinstance(session.get("model"), dict) else {}
    return {
        "id": session_id,
        "title": str(session.get("title") or session.get("slug") or session_id),
        "slug": str(session.get("slug") or ""),
        "directory": directory,
        "agent": str(session.get("agent") or ""),
        "model": str(model_data.get("id") or ""),
        "created_at": time_data.get("created"),
        "updated_at": time_data.get("updated"),
        "web_path": f"/{_encode_vibe_directory(directory)}/session/{session_id}",
    }


def _fetch_vibe_sessions(port: int) -> List[Dict[str, Any]]:
    import urllib.request

    with urllib.request.urlopen(f"http://127.0.0.1:{port}/session", timeout=3) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, list):
        return []
    # Child sessions are implementation details of a main coding session and
    # would make the history selector noisy and confusing.
    return [item for item in data if isinstance(item, dict) and not item.get("parentID")]


def _wait_for_vibe_server(
    process: subprocess.Popen,
    port: int,
    timeout_seconds: float = 15,
) -> bool:
    import time
    import urllib.request

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/session",
                timeout=0.4,
            ) as response:
                if response.status == 200:
                    return True
        except Exception:
            pass

        # DevEco Code may let its wrapper exit after spawning the actual HTTP
        # listener, so process.poll() alone cannot determine startup failure.
        time.sleep(0.1)
    return False


@vibe_router.post("/start")
async def start_standalone_vibe_coding(
    req: StandaloneVibeStartRequest,
    supervisor: TaskSupervisor = Depends(get_task_supervisor),
    adapters: AgentAdapterRegistry = Depends(get_agent_adapter_registry),
):
    """Start or switch the standalone Vibe Coding Agent server."""
    key = "_standalone"
    target = req.target_path.strip() or str(_STANDALONE_VIBE_DEFAULT_PATH)
    if not target or not _Path(target).exists():
        raise HTTPException(status_code=400, detail=f"Target path not found: {target}")

    agent_label, selected_agent_type = _resolve_standalone_vibe_agent(
        req.agent_type,
        adapters,
    )

    existing_record = _vibe_record(supervisor, key)
    existing_metadata = (existing_record.metadata or {}) if existing_record else {}
    existing_port = existing_metadata.get("port")
    existing_pid = existing_record.pid if existing_record else None
    existing_proc = existing_record.process if existing_record else None
    existing_server_running = _is_vibe_port_listening(existing_port)
    if (
        existing_server_running
        and existing_metadata.get("agent_type") == selected_agent_type
    ):
        return {
            "status": "ok",
            "port": existing_port,
            "url": f"http://127.0.0.1:{existing_port}",
            "pid": existing_proc.pid if existing_proc else None,
            "agent": existing_metadata.get("agent", agent_label),
            "agent_type": selected_agent_type,
            "available_agents": _standalone_vibe_agent_options(adapters),
        }

    # Stop the wrapper and its actual listener before switching Agent. Some CLI
    # versions spawn the HTTP server as a child and let the wrapper exit.
    if existing_pid is not None:
        await supervisor.terminate_process(key, existing_pid)
    if existing_server_running:
        _terminate_vibe_port(existing_port)

    import socket

    def is_port_free(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return True
            except OSError:
                return False

    actual_port = req.port
    for _ in range(50):
        if is_port_free(actual_port):
            break
        actual_port += 1
    else:
        raise HTTPException(status_code=500, detail="No free port available")

    invocation, agent_label = _prepare_vibe_server(
        adapters,
        CodingAgentType(selected_agent_type),
        actual_port,
        _Path(target),
        pure=False,
        cors=(
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ),
    )

    proc = None
    try:
        import time

        startup_started_at = time.monotonic()
        proc = subprocess.Popen(
            invocation.command,
            cwd=invocation.cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=invocation.env,
            **_vibe_process_group_kwargs(),
        )
        supervisor.register_process(
            key,
            proc,
            name="standalone-vibe-server",
            owner="vibe",
            metadata={
                "port": actual_port,
                "agent": agent_label,
                "agent_type": selected_agent_type,
            },
        )
        server_ready = await asyncio.to_thread(_wait_for_vibe_server, proc, actual_port)
        if not server_ready:
            await supervisor.terminate_process(key, proc.pid)
            supervisor.unregister_process(key, proc.pid, "failed")
            _terminate_vibe_port(actual_port)
            raise HTTPException(
                status_code=500,
                detail=f"{agent_label} web 启动失败: 服务在 15 秒内未就绪",
            )

        return {
            "status": "ok",
            "port": actual_port,
            "url": f"http://127.0.0.1:{actual_port}",
            "pid": proc.pid,
            "agent": agent_label,
            "agent_type": selected_agent_type,
            "startup_ms": round((time.monotonic() - startup_started_at) * 1000),
            "available_agents": _standalone_vibe_agent_options(adapters),
        }
    except asyncio.CancelledError:
        if proc is not None:
            await supervisor.terminate_process(key, proc.pid)
            supervisor.unregister_process(key, proc.pid, "cancelled")
        raise
    except HTTPException:
        raise
    except Exception as e:
        if proc is not None:
            await supervisor.terminate_process(key, proc.pid)
            supervisor.unregister_process(key, proc.pid, "failed")
        raise HTTPException(status_code=500, detail=f"Failed to start: {e}")

@vibe_router.post("/stop")
async def stop_standalone_vibe_coding(
    supervisor: TaskSupervisor = Depends(get_task_supervisor),
):
    key = "_standalone"
    record = _vibe_record(supervisor, key)
    metadata = (record.metadata or {}) if record else {}
    port = metadata.get("port")
    if record is not None and record.pid is not None:
        await supervisor.terminate_process(key, record.pid)
    _terminate_vibe_port(port)
    return {"status": "ok"}


@vibe_router.get("/history")
async def standalone_vibe_coding_history(
    request: Request,
    ps: PipelineService = Depends(get_pipeline_service),
    agent_type: str = "deveco-coder",
):
    key = "_standalone"
    record = _vibe_record(ps.task_supervisor, key)
    metadata = (record.metadata or {}) if record else {}
    port = metadata.get("port")
    if not port:
        # Server not running — list sessions directly from the agent's SQLite store
        container = request.app.state.container
        executor = container.agent_executor
        try:
            sessions = await executor.list_sessions(agent_type, limit=100)
        except Exception:
            sessions = []
        return {"status": "ok", "tasks": sessions}

    try:
        raw_sessions = await asyncio.to_thread(_fetch_vibe_sessions, port)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to load Agent sessions: {exc}")

    active_agent_type = metadata.get("agent_type")
    task_entries = []
    for summary in ps.list_tasks():
        task = ps.get_task(summary.id)
        if not task:
            continue
        if active_agent_type and task.coding_agent_type.value != active_agent_type:
            continue
        task_entries.append((summary, task))

    sessions_by_task: Dict[str, List[Dict[str, Any]]] = {
        task.id: [] for _, task in task_entries
    }
    eligible_tasks = [task for _, task in task_entries]
    for raw_session in raw_sessions:
        task_id = _select_vibe_session_task_id(raw_session, eligible_tasks)
        if not task_id:
            continue
        normalized = _normalize_vibe_session(raw_session)
        if normalized:
            sessions_by_task[task_id].append(normalized)

    tasks = []
    for summary, task in task_entries:
        task_sessions = sessions_by_task[task.id]
        if not task_sessions:
            continue
        task_sessions.sort(key=lambda item: item.get("updated_at") or 0, reverse=True)
        tasks.append({
            "id": summary.id,
            "scenario_id": summary.scenario_id,
            "scenario_name": summary.scenario_name,
            "status": summary.status.value,
            "created_at": summary.created_at.isoformat(),
            "target_path": task.target_project_path or task.android_project_path,
            "sessions": task_sessions,
        })

    return {
        "status": "ok",
        "port": port,
        "agent_type": active_agent_type,
        "tasks": tasks,
    }


@vibe_router.get("/status")
async def standalone_vibe_coding_status(
    supervisor: TaskSupervisor = Depends(get_task_supervisor),
    adapters: AgentAdapterRegistry = Depends(get_agent_adapter_registry),
):
    key = "_standalone"
    record = _vibe_record(supervisor, key)
    metadata = (record.metadata or {}) if record else {}
    port = metadata.get("port")
    pid = record.pid if record else None
    proc = record.process if record else None
    if _is_vibe_port_listening(port):
        return {
            "status": "running",
            "pid": proc.pid if proc else None,
            "port": port,
            "agent": metadata.get("agent", "DevEco Code"),
            "agent_type": metadata.get("agent_type", "deveco-coder"),
            "available_agents": _standalone_vibe_agent_options(adapters),
            "default_target_path": str(_STANDALONE_VIBE_DEFAULT_PATH),
        }

    if pid is not None:
        await supervisor.terminate_process(key, pid)
    return {
        "status": "stopped",
        "default_target_path": str(_STANDALONE_VIBE_DEFAULT_PATH),
        "available_agents": _standalone_vibe_agent_options(adapters),
    }

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional, List, Dict, Any
from fastapi.responses import FileResponse
from pydantic import BaseModel
from models.models import TaskRequest, CustomTaskRequest, TaskExecution, TaskSummary, PipelineNode, CodingAgentType, ReportLanguageModel
from services.pipeline_service import PipelineService
from services.scenario_service import ScenarioService
from services.agent_runner import AgentRunner
from services.test_execution_service import TestExecutionService
from services.environment_config_service import get_platform_config
from services.homegraph_service import update_index
import asyncio
import json
from pathlib import Path

router = APIRouter(prefix="/api/tasks", tags=["tasks"])
MCP_LIBRARY_FILE = Path(__file__).resolve().parent.parent / "data" / "mcp_library.json"
TEXT_ARTIFACT_SUFFIXES = {".md", ".txt", ".json", ".json5", ".yaml", ".yml", ".log", ".xml", ".html"}
IMAGE_ARTIFACT_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
FILE_ARTIFACT_SUFFIXES = {".apk", ".aab", ".hap", ".har", ".ipa", ".klib", ".so", ".zip", ".tar", ".gz", ".pdf", ".xlsx", ".xls", ".csv"} | IMAGE_ARTIFACT_SUFFIXES
DIR_ARTIFACT_SUFFIXES = {".framework", ".xcframework"}
ARTIFACT_SUFFIXES = TEXT_ARTIFACT_SUFFIXES | FILE_ARTIFACT_SUFFIXES | DIR_ARTIFACT_SUFFIXES
ARTIFACT_MEDIA_TYPES = {
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".json5": "application/json; charset=utf-8",
    ".yaml": "application/yaml; charset=utf-8",
    ".yml": "application/yaml; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".pdf": "application/pdf",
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


def get_pipeline_service():
    from main import pipeline_service
    return pipeline_service


def get_scenario_service():
    from main import scenario_service
    return scenario_service


def get_test_execution_service():
    from main import test_execution_service
    return test_execution_service


class PromptPreviewRequest(ReportLanguageModel):
    android_project_path: str
    target_project_path: str
    assets_output_path: Optional[str] = None
    coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE
    nodes: List[PipelineNode]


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
    # Fidelity evaluation nodes: directories directly under task_output_root
    fidelity_dirs: Dict[str, List[tuple[Path, str]]] = {}
    if task_output_root:
        fidelity_dirs["figma-baseline"] = [(task_output_root / "figma_baseline", "Figma baseline data")]
        fidelity_dirs["compare"] = [(task_output_root / "comparison", "Fidelity comparison results")]
        fidelity_dirs["report"] = [(task_output_root / "report", "Fidelity analysis report")]

    return {
        "ui-visual-align": visual_alignment_dirs,
        "migrate": visual_alignment_dirs,
        "phase2-migrate": visual_alignment_dirs,
        "incremental-migrate": visual_alignment_dirs + migrate_validate_loop_dirs,
        "validate": migrate_validate_loop_dirs,
        "phase3-validate": migrate_validate_loop_dirs,
        **analysis_dirs,
        **fidelity_dirs,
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


def _build_task_artifacts(task: TaskExecution, artifact_root: Optional[Path] = None) -> dict:
    target_root = artifact_root or (Path(task.assets_output_path).expanduser().resolve() if task.assets_output_path else Path(task.target_project_path).expanduser().resolve())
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

    # 递归在 test_pipeline_outputs 目录下查找 feature_tree 文件
    latest_path = None
    latest_mtime = None
    for fname in preferred_names:
        for candidate in test_output_dir.rglob(fname):
            if not candidate.is_file():
                continue
            try:
                mtime = candidate.stat().st_mtime
            except OSError:
                continue
            if latest_mtime is None or mtime > latest_mtime:
                latest_path = candidate
                latest_mtime = mtime
        if latest_path:
            break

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
    request: CustomTaskRequest,
    ps: PipelineService = Depends(get_pipeline_service),
):
    return ps.create_custom_task(request)


@router.post("/preview-prompt")
async def preview_prompt(request: PromptPreviewRequest):
    runner = AgentRunner(
        coding_agent_type=request.coding_agent_type,
        report_language=request.report_language,
    )
    prompts = []
    # Flatten nodes: expand sub_nodes for loop/container nodes (same logic as execution)
    flat_nodes = []
    for node in request.nodes:
        if node.is_loop and node.sub_nodes:
            for sn in node.sub_nodes:
                flat_nodes.append(sn)
        else:
            flat_nodes.append(node)
    for node in flat_nodes:
        prompt_text = runner.build_prompt(
            node=node,
            android_path=request.android_project_path,
            target_path=request.target_project_path,
            output_path=request.assets_output_path or "",
        )
        prompts.append({
            "node_id": node.id,
            "node_name": node.name,
            "skill": node.skill,
            "subagent_type": node.subagent_type,
            "prompt": prompt_text,
        })
    # Build the E2E prompt that will actually be sent during execution
    e2e_prompt = runner.build_e2e_prompt(
        nodes=request.nodes,
        android_path=request.android_project_path,
        target_path=request.target_project_path,
        output_path=request.assets_output_path or "",
    )
    available, agent_path = runner._agent_available()
    return {
        "agent_type": request.coding_agent_type.value,
        "agent_available": available,
        "agent_path": agent_path,
        "prompts": prompts,
        "e2e_prompt": e2e_prompt,
    }


@router.get("", response_model=List[TaskSummary])
async def list_tasks(ps: PipelineService = Depends(get_pipeline_service)):
    return ps.list_tasks()


def _task_uses_homegraph(task: TaskExecution) -> bool:
    """Only manage an index when this migration's selected Agent has HomeGraph enabled."""
    scenario_id = task.scenario_id or ""
    if "android-to-kmp" not in scenario_id and "android-to-arkts" not in scenario_id:
        return False
    agent_type = "deveco-code" if task.coding_agent_type == CodingAgentType.DEVECO_CODER else task.coding_agent_type.value
    try:
        data = json.loads(MCP_LIBRARY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return any(
        item.get("templateId") == "homegraph"
        and item.get("enabled", True)
        and item.get("agentType") == agent_type
        for item in data.get("instances", [])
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
        if task and _task_uses_homegraph(task):
            await asyncio.to_thread(update_index, task.android_project_path)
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
    fidelity_root = _get_fidelity_artifact_root(task)
    if fidelity_root and fidelity_root.is_dir():
        target_root = fidelity_root
    else:
        target_root = Path(task.assets_output_path).expanduser().resolve() if task.assets_output_path else Path(task.target_project_path).expanduser().resolve()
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
    fidelity_root = _get_fidelity_artifact_root(task)
    if fidelity_root and fidelity_root.is_dir():
        target_root = fidelity_root
    else:
        target_root = Path(task.assets_output_path).expanduser().resolve() if task.assets_output_path else Path(task.target_project_path).expanduser().resolve()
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
        if task.scenario_id == "e2e-test-execution" and (task.single_test_case or task.batch_test_cases):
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
                for line in task.batch_test_cases.strip().splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    idx += 1
                    test_cases.append({
                        "id": f"user-case-{idx}",
                        "title": f"导入用例-{idx}",
                        "steps": line,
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


class ContinueFunctionalLoopRequest(BaseModel):
    reports_dir: str


@router.post("/{task_id}/functional-loop/continue-from-report")
async def continue_functional_loop_from_report(
    task_id: str,
    request: ContinueFunctionalLoopRequest,
    tes: TestExecutionService = Depends(get_test_execution_service),
    ps: PipelineService = Depends(get_pipeline_service),
):
    try:
        await ps.continue_functional_loop_from_report(
            task_id, Path(request.reports_dir), tes,
        )
        return {"status": "started", "task_id": task_id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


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
        summary = tes.get_intents(task_id, task.target_project_path, lang)
        return summary
    except FileNotFoundError:
        # Fallback: build a synthetic summary from user-provided test cases
        single = (task.single_test_case or "").strip()
        batch = (task.batch_test_cases or "").strip()
        items = []
        if single:
            items.append({"id": "user-case-1", "steps_preview": single, "description": single})
        if batch:
            for idx, line in enumerate(batch.splitlines(), 1):
                line = line.strip()
                if line:
                    items.append({
                        "id": f"user-case-{len(items) + 1}",
                        "steps_preview": line,
                        "description": line,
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

    async def broadcast_ws(tid, msg):
        await ps._broadcast_ws(tid, msg)

    try:
        result = await tes.start_execution(
            task_id=task_id,
            android_path=task.target_project_path,
            selected_ids=request.selected_ids,
            model_override=request.model_override,
            broadcast_ws=broadcast_ws,
            pipeline_service=ps,
            lang=lang,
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
                model_override=request.model_override,
                broadcast_ws=broadcast_ws,
                pipeline_service=ps,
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
    status = tes.get_execution_status_from_task(task_id, task.target_project_path, task)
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
    return tes.list_reports(task_id, task.target_project_path or task.assets_output_path or "")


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
    detail = tes.get_report_detail(task_id, task.target_project_path or task.assets_output_path or "", exec_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Report not found")
    return detail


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
    html = tes.get_case_html(task_id, task.target_project_path or task.assets_output_path or "", exec_id, case_dir)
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
    asset = tes.get_case_asset(task_id, task.target_project_path or task.assets_output_path or "", exec_id, case_dir, p)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    data, mime = asset
    from fastapi.responses import Response
    return Response(content=data, media_type=mime)


# ── Vibe Coding (opencode web embed) ──

import subprocess
import shutil
from pathlib import Path as _Path

_vibe_processes: dict[str, subprocess.Popen] = {}
_vibe_ports: dict[str, int] = {}
_vibe_agents: dict[str, str] = {}

class VibeStartRequest(BaseModel):
    port: int = 21300
    target_path: str = ""


def _build_vibe_agent_command(agent_type: CodingAgentType, port: int) -> tuple[list[str], str]:
    if agent_type == CodingAgentType.OPENCODE:
        executable = shutil.which("opencode") or shutil.which("opencode.CMD") or shutil.which("opencode.exe")
        label = "OpenCode"
    elif agent_type == CodingAgentType.DEVECO_CODER:
        executable = shutil.which("deveco") or shutil.which("deveco.CMD") or shutil.which("deveco.exe")
        label = "DevEco Coder"
    else:
        raise HTTPException(
            status_code=400,
            detail="JiuwenSwarm 当前不提供可嵌入的 serve/Web 模式，Vibe Coding 不会回退到 OpenCode",
        )
    if not executable:
        raise HTTPException(status_code=500, detail=f"{label} CLI not found in PATH")
    return [
        executable,
        "serve",
        "--pure",
        "--port",
        str(port),
        "--hostname",
        "127.0.0.1",
    ], label

@router.post("/{task_id}/vibe-coding/start")
async def start_vibe_coding(task_id: str, req: VibeStartRequest, ps: PipelineService = Depends(get_pipeline_service)):
    task = ps.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    # Stop existing if any
    if task_id in _vibe_processes:
        proc = _vibe_processes.pop(task_id)
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    target = req.target_path or task.target_project_path or task.android_project_path
    if not target or not _Path(target).exists():
        raise HTTPException(status_code=400, detail=f"Target path not found: {target}")

    import socket
    def is_port_free(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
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

    command, agent_label = _build_vibe_agent_command(task.coding_agent_type, actual_port)

    try:
        import os as _os
        env = dict(_os.environ)
        # Remove password env to avoid auth popup - local use doesn't need auth
        env.pop("OPENCODE_SERVER_PASSWORD", None)
        env.pop("OPENCODE_SERVER_USERNAME", None)

        proc = subprocess.Popen(
            command,
            cwd=target,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP") else 0,
        )
        _vibe_processes[task_id] = proc
        # Wait briefly to check if process stays alive
        import time
        time.sleep(5)
        if proc.poll() is not None:
            stderr_out = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
            # Check if it's a Bun crash (known issue on Windows)
            if "Bun has crashed" in stderr_out or "reached unreachable" in stderr_out:
                raise HTTPException(status_code=500, detail="opencode web 不支持当前 Windows 环境（Bun 运行时崩溃），请使用 opencode TUI 或桌面版")
            raise HTTPException(status_code=500, detail=f"{agent_label} web exited immediately: {stderr_out[:500]}")

        _vibe_ports[task_id] = actual_port
        return {
            "status": "ok",
            "port": actual_port,
            "url": f"http://127.0.0.1:{actual_port}",
            "pid": proc.pid,
            "agent_type": task.coding_agent_type.value,
            "agent_label": agent_label,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start opencode web: {e}")


@router.post("/{task_id}/vibe-coding/stop")
async def stop_vibe_coding(task_id: str):
    _vibe_ports.pop(task_id, None)
    if task_id in _vibe_processes:
        proc = _vibe_processes.pop(task_id)
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    return {"status": "ok"}


@router.get("/{task_id}/vibe-coding/status")
async def vibe_coding_status(task_id: str):
    if task_id not in _vibe_processes:
        return {"status": "stopped"}
    proc = _vibe_processes[task_id]
    if proc.poll() is not None:
        _vibe_processes.pop(task_id, None)
        return {"status": "stopped"}
    return {"status": "running", "pid": proc.pid}


@router.get("/{task_id}/vibe-coding/port")
async def get_vibe_port(task_id: str):
    port = _vibe_ports.get(task_id)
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

@vibe_router.post("/start")
async def start_standalone_vibe_coding(req: StandaloneVibeStartRequest):
    """Start deveco serve (or fallback to opencode serve) — standalone vibe coding page."""
    key = "_standalone"

    # Check if already running (in-memory process)
    if key in _vibe_processes:
        proc = _vibe_processes[key]
        if proc.poll() is None:
            # Process still alive — reuse it
            port = _vibe_ports.get(key, 21300)
            return {
                "status": "ok",
                "port": port,
                "url": f"http://127.0.0.1:{port}",
                "pid": proc.pid,
                "agent": _vibe_agents.get(key, "DevEco Code"),
            }
        # Process dead — clean up
        _vibe_processes.pop(key, None)
        _vibe_ports.pop(key, None)

    # Also check if a deveco/opencode serve is already listening on any port in range
    import socket
    def is_port_listening(port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            try:
                s.connect(("127.0.0.1", port))
                return True
            except (OSError, ConnectionRefusedError):
                return False

    # Scan for existing deveco/opencode serve on ports 21300-21349
    for check_port in range(21300, 21350):
        if is_port_listening(check_port):
            # Try to verify it's a deveco/opencode server
            import urllib.request
            try:
                r = urllib.request.urlopen(f"http://127.0.0.1:{check_port}/openapi.json", timeout=1)
                if r.status == 200:
                    # Found an existing server — reuse it
                    _vibe_ports[key] = check_port
                    _vibe_agents[key] = "DevEco Code"
                    return {
                        "status": "ok",
                        "port": check_port,
                        "url": f"http://127.0.0.1:{check_port}",
                        "pid": None,
                        "agent": "DevEco Code (existing)",
                    }
            except Exception:
                pass

    target = req.target_path.strip() or str(_STANDALONE_VIBE_DEFAULT_PATH)
    if not target or not _Path(target).exists():
        raise HTTPException(status_code=400, detail=f"Target path not found: {target}")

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

    # Prefer deveco code, fallback to opencode
    executable = shutil.which("deveco") or shutil.which("deveco.CMD") or shutil.which("deveco.exe")
    agent_label = "DevEco Code"
    if not executable:
        executable = shutil.which("opencode") or shutil.which("opencode.CMD") or shutil.which("opencode.exe")
        agent_label = "OpenCode"
    if not executable:
        raise HTTPException(status_code=500, detail="deveco/opencode CLI not found in PATH. Install with: npm install -g @deveco/deveco-code")

    command = [executable, "serve", "--port", str(actual_port), "--hostname", "127.0.0.1", "--cors", "http://127.0.0.1:5173", "--cors", "http://localhost:5173"]

    try:
        import os as _os
        env = dict(_os.environ)
        env.pop("OPENCODE_SERVER_PASSWORD", None)
        env.pop("OPENCODE_SERVER_USERNAME", None)

        proc = subprocess.Popen(
            command,
            cwd=target,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP") else 0,
        )
        _vibe_processes[key] = proc
        import time
        time.sleep(5)
        if proc.poll() is not None:
            stderr_out = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
            if "Bun has crashed" in stderr_out or "reached unreachable" in stderr_out:
                raise HTTPException(status_code=500, detail=f"{agent_label} web 不支持当前 Windows 环境（Bun 运行时崩溃）")
            raise HTTPException(status_code=500, detail=f"{agent_label} web exited immediately: {stderr_out[:500]}")

        _vibe_ports[key] = actual_port
        _vibe_agents[key] = agent_label
        return {
            "status": "ok",
            "port": actual_port,
            "url": f"http://127.0.0.1:{actual_port}",
            "pid": proc.pid,
            "agent": agent_label,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start: {e}")

@vibe_router.post("/stop")
async def stop_standalone_vibe_coding():
    key = "_standalone"
    _vibe_ports.pop(key, None)
    _vibe_agents.pop(key, None)
    if key in _vibe_processes:
        proc = _vibe_processes.pop(key)
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    else:
        # No in-memory process — kill any listening deveco/opencode serve on 21300-21349
        import socket
        for port in range(21300, 21350):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.3)
                try:
                    s.connect(("127.0.0.1", port))
                except (OSError, ConnectionRefusedError):
                    continue
            # Port is listening — find and kill the process
            try:
                conns = __import__('psutil', fromlist=['net_connections']).net_connections(kind='inet')
                for c in conns:
                    if c.laddr.port == port and c.status == 'LISTEN':
                        try:
                            __import__('psutil', fromlist=['Process']).Process(c.pid).terminate()
                        except Exception:
                            pass
            except ImportError:
                pass
    return {"status": "ok"}

@vibe_router.get("/status")
async def standalone_vibe_coding_status():
    key = "_standalone"
    if key not in _vibe_processes:
        return {
            "status": "stopped",
            "default_target_path": str(_STANDALONE_VIBE_DEFAULT_PATH),
        }
    proc = _vibe_processes[key]
    if proc.poll() is not None:
        _vibe_processes.pop(key, None)
        _vibe_ports.pop(key, None)
        _vibe_agents.pop(key, None)
        return {
            "status": "stopped",
            "default_target_path": str(_STANDALONE_VIBE_DEFAULT_PATH),
        }
    port = _vibe_ports.get(key, 21300)
    return {
        "status": "running",
        "pid": proc.pid,
        "port": port,
        "agent": _vibe_agents.get(key, "DevEco Code"),
        "default_target_path": str(_STANDALONE_VIBE_DEFAULT_PATH),
    }

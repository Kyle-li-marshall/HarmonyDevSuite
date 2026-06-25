from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from models.models import TaskExecution
from services.environment_config_service import get_platform_config


DEFAULT_BENCHMARK_SUITE_PATH = (
    Path(__file__).resolve().parent.parent / "benchmarks" / "kmp-migration-bench" / "suite.yaml"
)


class BenchmarkScoreService:
    """Scores full Android-to-KMP conversion output against a benchmark contract."""

    def _ts(self) -> str:
        return datetime.now().strftime("%H:%M:%S")

    def _parse_custom_prompt(self, custom_prompt: str | None) -> dict[str, str]:
        result: dict[str, str] = {}
        if not custom_prompt:
            return result
        for raw_line in custom_prompt.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower().replace("-", "_")
            value = value.strip()
            if key in {"benchmark_id", "benchmark_suite_path"} and value:
                result[key] = value
        return result

    def _default_suite_path(self) -> Path:
        configured = (
            (get_platform_config().get("kmp_benchmark") or {}).get("suite_path")
            or DEFAULT_BENCHMARK_SUITE_PATH
        )
        return Path(str(configured)).expanduser()

    def _load_yaml(self, path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _resolve_benchmark(self, suite_path: Path, benchmark_id: str | None) -> tuple[dict[str, Any] | None, Path | None]:
        if not benchmark_id:
            return None, None
        benchmark_path = suite_path.parent / "benchmarks" / f"{benchmark_id}.yaml"
        if not benchmark_path.is_file():
            return None, benchmark_path
        return self._load_yaml(benchmark_path), benchmark_path

    def _default_workspace_root(self) -> Path:
        configured = (get_platform_config().get("kmp_benchmark") or {}).get("workspace_root")
        if configured:
            return Path(str(configured)).expanduser()
        return Path(__file__).resolve().parent.parent / "data" / "kmp-benchmark-runs"

    def _benchmark_context(self, custom_prompt: str | None) -> tuple[Path, str, dict[str, Any], dict[str, Any]]:
        prompt_config = self._parse_custom_prompt(custom_prompt)
        suite_path = Path(prompt_config.get("benchmark_suite_path") or self._default_suite_path()).expanduser()
        benchmark_id = prompt_config.get("benchmark_id")
        if not benchmark_id:
            raise ValueError("benchmark_id is required for benchmark workspace preparation")
        if not suite_path.is_file():
            raise FileNotFoundError(f"benchmark suite file not found: {suite_path}")
        suite = self._load_yaml(suite_path)
        benchmark, benchmark_path = self._resolve_benchmark(suite_path, benchmark_id)
        if not benchmark:
            raise FileNotFoundError(f"benchmark case not found: {benchmark_path}")
        return suite_path, benchmark_id, suite, benchmark

    def prepare_task_workspace(self, task: TaskExecution) -> tuple[list[str], dict[str, str]]:
        suite_path, benchmark_id, suite, benchmark = self._benchmark_context(task.custom_prompt)
        workspace_root = self._default_workspace_root()
        run_dir = workspace_root / benchmark_id / task.id
        source_dir = run_dir / "source"
        reference_dir = run_dir / "reference"
        target_parent = run_dir / "target"

        logs = [
            f"Benchmark: {benchmark_id}",
            f"Suite: {suite_path}",
            f"Run directory: {run_dir}",
        ]

        run_dir.mkdir(parents=True, exist_ok=True)

        source_repo = ((benchmark.get("source") or {}).get("repo") or "").strip()
        if not source_repo:
            raise ValueError(f"benchmark {benchmark_id} is missing source.repo")
        if not source_dir.exists():
            logs.append(f"Cloning source repo: {source_repo}")
            subprocess.run(
                ["git", "clone", "--depth", "1", source_repo, str(source_dir)],
                check=True,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=1800,
            )
        else:
            logs.append(f"Source repo already exists: {source_dir}")

        reference_repo = ((benchmark.get("reference") or {}).get("repo") or "").strip()
        if reference_repo:
            if not reference_dir.exists():
                logs.append(f"Cloning reference KMP repo: {reference_repo}")
                subprocess.run(
                    ["git", "clone", "--depth", "1", reference_repo, str(reference_dir)],
                    check=True,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=1800,
                )
            else:
                logs.append(f"Reference KMP repo already exists: {reference_dir}")

        template = suite.get("default_target_template") or {}
        zip_path = Path(str(template.get("zip_path") or "")).expanduser()
        if not zip_path.is_absolute():
            zip_path = suite_path.parent / zip_path
        if not zip_path.is_file():
            raise FileNotFoundError(f"target template zip not found: {zip_path}")

        unpack_dir_name = str(template.get("unpack_dir_name") or "").strip()
        target_root = target_parent / unpack_dir_name if unpack_dir_name else target_parent
        if not target_root.exists():
            logs.append(f"Extracting target template: {zip_path}")
            if target_parent.exists():
                shutil.rmtree(target_parent)
            target_parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zip_path) as zf:
                zf.extractall(target_parent)
            if not target_root.exists():
                extracted_dirs = [p for p in target_parent.iterdir() if p.is_dir()]
                if len(extracted_dirs) == 1:
                    target_root = extracted_dirs[0]
                else:
                    target_root = target_parent
        else:
            logs.append(f"Target template already exists: {target_root}")

        task.android_project_path = str(source_dir)
        task.target_project_path = str(target_root)
        task.assets_output_path = str(target_root / "test_pipeline_outputs" / task.id)
        Path(task.assets_output_path).mkdir(parents=True, exist_ok=True)

        logs.extend([
            f"Android source path: {task.android_project_path}",
            f"Reference KMP path: {reference_dir if reference_repo else 'none'}",
            f"KMP target path: {task.target_project_path}",
            f"Output path: {task.assets_output_path}",
        ])
        return logs, {
            "run_dir": str(run_dir),
            "source_dir": task.android_project_path,
            "reference_dir": str(reference_dir) if reference_repo else "",
            "target_dir": task.target_project_path,
            "output_dir": task.assets_output_path,
        }

    def _exists_any(self, root: Path, rel_paths: list[str]) -> tuple[bool, str | None]:
        for rel_path in rel_paths:
            if (root / rel_path).exists():
                return True, rel_path
        return False, None

    def _collect_build_outputs(self, target_root: Path) -> list[str]:
        if not target_root.exists():
            return []
        suffixes = {".apk", ".aab", ".hap", ".har", ".ipa", ".framework", ".xcframework", ".so", ".klib"}
        ignored = {".git", ".gradle", ".idea", ".kotlin", "node_modules", "oh_modules"}
        outputs: list[str] = []
        for path in sorted(target_root.rglob("*")):
            if len(outputs) >= 200:
                break
            if any(part.lower() in ignored for part in path.parts):
                continue
            if path.suffix.lower() not in suffixes:
                continue
            rel = path.relative_to(target_root).as_posix()
            if "/build/" in f"/{rel}" or rel.startswith("harmonyApp/"):
                outputs.append(rel)
        return outputs

    def _target_for_output(self, rel_path: str) -> str | None:
        rel = rel_path.lower()
        suffix = Path(rel).suffix
        if suffix in {".apk", ".aab"}:
            return "android"
        if suffix in {".hap", ".har"}:
            return "harmonyos"
        if suffix == ".so" and ("ohosarm64" in rel or "arm64-v8a" in rel):
            return "ohosArm64"
        if suffix == ".so" and ("ohosx64" in rel or "x86_64" in rel):
            return "ohosX64"
        if suffix == ".so" and ("ohos" in rel or "harmonyapp" in rel or "entry/libs" in rel):
            return "harmonyos"
        if suffix in {".ipa", ".framework", ".xcframework"} or "ios" in rel:
            return "ios"
        if suffix == ".klib" and "ios" in rel:
            return "ios"
        return None

    def _collect_build_outputs_by_target(self, target_root: Path) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {"android": [], "ios": [], "harmonyos": [], "ohosArm64": [], "ohosX64": []}
        for rel_path in self._collect_build_outputs(target_root):
            target = self._target_for_output(rel_path)
            if target:
                result.setdefault(target, []).append(rel_path)
        return result

    def _relative_files(self, root: Path, suffixes: set[str], ignored_parts: set[str] | None = None) -> list[str]:
        if not root.exists():
            return []
        ignored = ignored_parts or {".git", ".gradle", ".idea", ".kotlin", "build", "node_modules", "oh_modules"}
        files: list[str] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in suffixes:
                continue
            if any(part.lower() in ignored for part in path.parts):
                continue
            files.append(path.relative_to(root).as_posix())
        return files

    def _target_source_files(self, target_root: Path) -> list[str]:
        source_roots = [
            target_root / "composeApp" / "src" / "commonMain",
            target_root / "composeApp" / "src" / "androidMain",
            target_root / "composeApp" / "src" / "iosMain",
            target_root / "composeApp" / "src" / "ohosMain",
            target_root / "shared" / "src" / "commonMain",
        ]
        files: list[str] = []
        for source_root in source_roots:
            for rel in self._relative_files(source_root, {".kt"}):
                files.append(source_root.relative_to(target_root).as_posix() + "/" + rel)
        return sorted(files)

    def _source_main_files(self, android_root: Path) -> list[str]:
        candidates = [
            android_root / "app" / "src" / "main",
            android_root / "src" / "main",
        ]
        for root in candidates:
            if root.exists():
                return self._relative_files(root, {".kt", ".java", ".xml"})
        return self._relative_files(android_root, {".kt", ".java", ".xml"})

    def _build_source_mapping(self, android_root: Path, target_root: Path) -> dict[str, Any]:
        source_files = self._source_main_files(android_root)
        target_files = self._target_source_files(target_root)
        target_by_name: dict[str, list[str]] = {}
        for rel in target_files:
            target_by_name.setdefault(Path(rel).name, []).append(rel)

        mappings = []
        for source_rel in source_files:
            source_name = Path(source_rel).name
            matches = target_by_name.get(source_name, [])
            source_kind = "resource" if "/res/" in f"/{source_rel}" or source_rel.startswith("res/") else "kotlin"
            if matches:
                status = "mapped"
                target_rel = matches[0]
            elif source_kind == "resource" and source_name == "strings.xml":
                status = "mapped"
                target_rel = "composeApp/src/commonMain/composeResources/values/strings.xml"
            else:
                status = "missing"
                target_rel = None
            mappings.append({
                "source": source_rel,
                "target": target_rel,
                "kind": source_kind,
                "status": status,
            })
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "source_root": str(android_root),
            "target_root": str(target_root),
            "summary": {
                "source_files": len(source_files),
                "target_kotlin_files": len(target_files),
                "mapped": sum(1 for item in mappings if item["status"] == "mapped"),
                "missing": sum(1 for item in mappings if item["status"] == "missing"),
            },
            "mappings": mappings,
        }

    def _build_ui_code_parity(self, android_root: Path, target_root: Path) -> dict[str, Any]:
        source_files = self._source_main_files(android_root)
        target_files = self._target_source_files(target_root)
        target_set = set(target_files)

        expected = [
            {
                "id": "headline_screen",
                "source": "java/dev/myhappyplace/headlineduel/ui/screen/HeadlineScreen.kt",
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/ui/screen/HeadlineScreen.kt",
                "requirements": ["question", "loading", "answer", "error", "category_buttons", "next", "retry"],
            },
            {
                "id": "information_screen",
                "source": "java/dev/myhappyplace/headlineduel/ui/screen/InformationScreen.kt",
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/ui/screen/InformationScreen.kt",
                "requirements": ["top_app_bar", "back", "title", "body"],
            },
            {
                "id": "headline_view_model",
                "source": "java/dev/myhappyplace/headlineduel/ui/viewmodel/HeadlineViewModel.kt",
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/ui/viewmodel/HeadlineViewModel.kt",
                "requirements": ["initial_headline", "answer_loading", "retry", "next_headline", "error_mapping"],
            },
            {
                "id": "strings",
                "source": "res/values/strings.xml",
                "target": "composeApp/src/commonMain/composeResources/values/strings.xml",
                "requirements": ["app_text", "labels", "error_messages", "information_copy"],
            },
        ]

        items = []
        for item in expected:
            target_rel = item["target"]
            source_present = any(rel.endswith(item["source"]) for rel in source_files)
            target_present = target_rel in target_set or (target_root / target_rel).is_file()
            items.append({
                **item,
                "source_present": source_present,
                "target_present": target_present,
                "status": "match" if source_present and target_present else "missing",
                "evidence": target_rel if target_present else None,
            })

        matched = sum(1 for item in items if item["status"] == "match")
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "mode": "code_only",
            "pixel_level_parity": "not_evaluated",
            "summary": {
                "items": len(items),
                "matched": matched,
                "missing": len(items) - matched,
                "known_differences": 0,
                "status": "partial" if matched < len(items) else "match",
            },
            "items": items,
            "known_differences": [],
        }

    def _build_functional_code_parity(self, android_root: Path, target_root: Path) -> dict[str, Any]:
        def read_rel(rel_path: str) -> str:
            path = target_root / rel_path
            return path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""

        checks = [
            {
                "id": "local_headline_data",
                "weight": 15,
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/LocalHeadlineDataSource.kt",
                "signals": ["maxLength = 250", "correctClassification", "Random.nextInt", "excludedIndices"],
                "source_behavior": "Random non-repeated local headline selection with 250-character truncation.",
            },
            {
                "id": "classification_usecase_repository",
                "weight": 15,
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/data/repository/NewsClassifierRepositoryImpl.kt",
                "signals": ["remoteDataSource.classifyHeadline"],
                "source_behavior": "Use case delegates through repository to the remote classifier.",
            },
            {
                "id": "prediction_parser",
                "weight": 15,
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/NewsClassifierRemoteDataSource.kt",
                "signals": ["extractDataLine", "parsePrediction", "substringAfter", "toDoubleOrNull"],
                "source_behavior": "Parses Gradio SSE `data:` payload into label and numeric score.",
            },
            {
                "id": "android_live_inference",
                "weight": 20,
                "target": "composeApp/src/androidMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/NewsClassifierRemoteDataSourceImpl.kt",
                "signals": ["hf.space/gradio_api/call/predict", "client.post", "client.get", "ContentType.Text.EventStream"],
                "source_behavior": "Android performs live Hugging Face Spaces inference.",
            },
            {
                "id": "ohos_live_inference",
                "weight": 25,
                "target": "composeApp/src/ohosMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/RemoteDataSourceFactory.ohos.kt",
                "signals": ["hf.space/gradio_api/call/predict", "client.post", "client.get"],
                "source_behavior": "Required ohosArm64 target should preserve the live model classification capability.",
            },
            {
                "id": "answer_state_retry_next",
                "weight": 10,
                "target": "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/ui/viewmodel/HeadlineViewModel.kt",
                "signals": ["onUserAnswer", "retry", "nextHeadline", "isLoading", "error"],
                "source_behavior": "Answer, loading, retry, error, and next-headline state transitions.",
            },
        ]

        items = []
        known_differences = []
        earned = 0
        for check in checks:
            target_rel = check["target"]
            text = read_rel(target_rel)
            target_present = bool(text)
            matched_signals = [signal for signal in check["signals"] if signal in text]
            status = "match" if target_present and len(matched_signals) == len(check["signals"]) else "missing"
            score = check["weight"] if status == "match" else 0

            if check["id"] == "ohos_live_inference" and target_present and "UnavailableRemoteDataSource" in text:
                status = "different"
                score = 5
                known_differences.append({
                    "id": "ohos_live_inference_unavailable",
                    "severity": "major",
                    "source_behavior": "Android calls the Hugging Face Spaces Gradio API for live classification.",
                    "target_behavior": "ohosArm64 returns UnavailableRemoteDataSource and shows a generic connection error.",
                    "impact": "Core gameplay on ohosArm64 cannot compare the user's answer with the model prediction.",
                    "evidence": target_rel,
                })

            earned += score
            items.append({
                "id": check["id"],
                "weight": check["weight"],
                "score": score,
                "status": status,
                "source_behavior": check["source_behavior"],
                "target": target_rel,
                "target_present": target_present,
                "matched_signals": matched_signals,
                "missing_signals": [signal for signal in check["signals"] if signal not in matched_signals],
            })

        total = sum(check["weight"] for check in checks)
        score = round((earned / total) * 100) if total else 0
        status = "match" if score >= 90 and not known_differences else "partial" if score >= 60 else "fail"
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "mode": "code_only",
            "summary": {
                "score": score,
                "earned": earned,
                "total": total,
                "items": len(items),
                "matched": sum(1 for item in items if item["status"] == "match"),
                "different": sum(1 for item in items if item["status"] == "different"),
                "missing": sum(1 for item in items if item["status"] == "missing"),
                "known_differences": len(known_differences),
                "status": status,
            },
            "items": items,
            "known_differences": known_differences,
        }

    def _reference_root_for_task(self, task: TaskExecution, benchmark: dict[str, Any] | None = None) -> Path | None:
        if not benchmark or not ((benchmark.get("reference") or {}).get("repo")):
            return None
        try:
            android_root = Path(task.android_project_path).expanduser().resolve()
        except Exception:
            return None
        candidate = android_root.parent / "reference"
        if candidate.exists():
            return candidate
        return None

    def _read_first_existing(self, root: Path, rel_paths: list[str]) -> tuple[str | None, str]:
        for rel_path in rel_paths:
            path = root / rel_path
            if path.is_file():
                return rel_path, path.read_text(encoding="utf-8", errors="ignore")
        return None, ""

    def _contains_any(self, text: str, needles: list[str]) -> bool:
        return any(needle in text for needle in needles)

    def _zh_status(self, status: Any) -> str:
        raw = str(status or "").strip()
        labels = {
            "PASS": "通过",
            "PARTIAL": "部分通过",
            "FAIL": "失败",
            "INVALID": "无效",
            "match": "匹配",
            "partial": "部分匹配",
            "different": "存在差异",
            "missing": "缺失",
            "unreadable": "无法读取",
            "fail": "失败",
            "not_applicable": "不适用",
        }
        if not raw:
            return "缺失"
        return f"{labels.get(raw, raw)} ({raw})"

    def _zh_missing(self, value: Any) -> Any:
        return value if value not in (None, "") else "缺失"

    def _zh_failure(self, failure_id: str) -> str:
        labels = {
            "benchmark_suite_not_loaded": "Benchmark 套件未加载",
            "benchmark_case_not_loaded": "Benchmark case 未加载",
            "migration_report_missing": "迁移报告缺失",
            "source_to_target_mapping_missing": "源码到目标映射缺失",
            "build_outputs_missing": "构建产物缺失",
            "required_target_outputs_missing": "必需 target 产物缺失",
            "functional_parity_evidence_missing": "功能还原证据缺失",
            "functional_code_parity_partial": "功能代码还原不完整",
            "ui_parity_evidence_missing": "UI 还原证据缺失",
            "ui_code_parity_partial": "UI 代码还原不完整",
            "reference_alignment_missing": "KMP 参考仓对齐证据缺失",
            "reference_alignment_partial": "KMP 参考仓对齐不完整",
            "common_main_platform_pollution": "commonMain 存在平台污染",
        }
        return f"{labels.get(failure_id, failure_id)} ({failure_id})"

    def _zh_known_difference(self, item: dict[str, Any]) -> str:
        diff_id = str(item.get("id") or "unknown")
        severity = str(item.get("severity") or "unknown")
        if diff_id == "ohos_live_inference_unavailable":
            return (
                f"- `{diff_id}` ({severity}): ohosArm64 未实现远端实时分类，"
                "核心答题流程无法在鸿蒙侧与模型预测结果比较。"
                f" 证据: `{item.get('evidence')}`"
            )
        if diff_id == "reference_live_inference_not_preserved_for_ohos":
            return (
                f"- `{diff_id}` ({severity}): 参考 KMP 保留了 shared live classifier，"
                "但目标工程的 ohosMain 将该能力降级为不可用，required ohosArm64 核心流程不完整。"
                f" 参考证据: `{item.get('reference_evidence')}`; 目标证据: `{item.get('target_evidence')}`"
            )
        impact = item.get("impact") or item.get("target_behavior") or item.get("detail") or "存在未分类差异。"
        evidence = item.get("evidence") or item.get("target_evidence") or item.get("reference_evidence") or "缺失"
        return f"- `{diff_id}` ({severity}): {impact} 证据: `{evidence}`"

    def _build_reference_alignment(
        self,
        reference_root: Path | None,
        target_root: Path,
        benchmark: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if not reference_root or not reference_root.exists():
            return {
                "schema_version": 1,
                "generated_by": "benchmark-artifact-normalize",
                "available": False,
                "summary": {
                    "score": None,
                    "items": 0,
                    "matched": 0,
                    "different": 0,
                    "missing": 0,
                    "status": "missing",
                },
                "items": [],
                "known_differences": [],
            }

        reference_paths = (benchmark or {}).get("scope", {}).get("reference_paths") or []
        if reference_paths:
            search_roots = [reference_root / rel for rel in reference_paths if (reference_root / rel).exists()]
        else:
            search_roots = [reference_root]

        def any_file(pattern: str, root: Path = reference_root) -> bool:
            return any(root.glob(pattern))

        ref_remote_rel, ref_remote_text = self._read_first_existing(reference_root, [
            "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduelkmp/data/datasource/NewsClassifierRemoteDataSourceImpl.kt",
            "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/NewsClassifierRemoteDataSourceImpl.kt",
        ])
        target_remote_rel, target_remote_text = self._read_first_existing(target_root, [
            "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/NewsClassifierRemoteDataSourceImpl.kt",
            "composeApp/src/commonMain/kotlin/dev/myhappyplace/headlineduelkmp/data/datasource/NewsClassifierRemoteDataSourceImpl.kt",
            "composeApp/src/androidMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/NewsClassifierRemoteDataSourceImpl.kt",
        ])
        ohos_factory_rel, ohos_factory_text = self._read_first_existing(target_root, [
            "composeApp/src/ohosMain/kotlin/dev/myhappyplace/headlineduel/data/datasource/RemoteDataSourceFactory.ohos.kt",
            "composeApp/src/ohosMain/kotlin/dev/myhappyplace/headlineduelkmp/data/datasource/RemoteDataSourceFactory.ohos.kt",
        ])

        ref_build_rel, ref_build_text = self._read_first_existing(reference_root, ["composeApp/build.gradle.kts"])
        target_build_rel, target_build_text = self._read_first_existing(target_root, ["composeApp/build.gradle.kts"])

        items: list[dict[str, Any]] = []
        known_differences: list[dict[str, Any]] = []

        def add_item(
            item_id: str,
            status: str,
            weight: int,
            reference_evidence: str | None,
            target_evidence: str | None,
            description: str,
            detail: str | None = None,
        ) -> None:
            items.append({
                "id": item_id,
                "weight": weight,
                "score": weight if status == "match" else 0 if status == "missing" else max(0, weight // 4),
                "status": status,
                "description": description,
                "reference_evidence": reference_evidence,
                "target_evidence": target_evidence,
                "detail": detail,
            })

        reference_has_shared_remote = bool(ref_remote_text) and self._contains_any(ref_remote_text, [
            "gradio_api/call/predict",
            "client.post",
            "client.get",
            "ContentType.Text.EventStream",
        ])
        target_has_remote = bool(target_remote_text) and self._contains_any(target_remote_text, [
            "gradio_api/call/predict",
            "client.post",
            "client.get",
        ])
        ohos_unavailable = "UnavailableRemoteDataSource" in ohos_factory_text or "RemoteInferenceUnavailableException" in ohos_factory_text
        if reference_has_shared_remote and target_has_remote and not ohos_unavailable:
            remote_status = "match"
            remote_detail = None
        elif reference_has_shared_remote and target_has_remote and ohos_unavailable:
            remote_status = "different"
            remote_detail = "Reference KMP keeps live classifier behavior in shared code; target disables live inference for ohosMain."
            known_differences.append({
                "id": "reference_live_inference_not_preserved_for_ohos",
                "severity": "major",
                "reference_behavior": "Shared KMP remote data source performs live Gradio API inference.",
                "target_behavior": "ohosMain returns an unavailable remote data source.",
                "impact": "Required ohosArm64 target cannot run the core classification flow.",
                "reference_evidence": ref_remote_rel,
                "target_evidence": ohos_factory_rel,
            })
        elif reference_has_shared_remote:
            remote_status = "missing"
            remote_detail = "Reference KMP has a live classifier data source, but target evidence is missing."
        else:
            remote_status = "missing"
            remote_detail = "Reference live classifier evidence is missing or unreadable."
        add_item(
            "reference_live_classifier_alignment",
            remote_status,
            45,
            ref_remote_rel,
            ohos_factory_rel or target_remote_rel,
            "Live classifier implementation should align with the reference KMP architecture.",
            remote_detail,
        )

        reference_engine_injection = "HttpClientEngine" in ref_build_text or any(
            self._contains_any(path.read_text(encoding="utf-8", errors="ignore"), ["OkHttp.create()", "Darwin.create()"])
            for root in search_roots
            for path in root.rglob("*.kt")
            if path.is_file()
        )
        target_engine_or_blocker = self._contains_any(target_build_text, [
            "ktor-client",
            "HttpClientEngine",
            "OkHttp",
            "Darwin",
        ]) or ohos_unavailable
        add_item(
            "reference_network_engine_strategy",
            "match" if reference_engine_injection and target_engine_or_blocker else "missing",
            20,
            ref_build_rel,
            target_build_rel or ohos_factory_rel,
            "Target should either implement the reference Ktor engine strategy or record an explicit target blocker.",
            "Current target records an ohos blocker instead of implementing an engine." if ohos_unavailable else None,
        )

        ref_common_ui = any_file("composeApp/src/commonMain/kotlin/**/ui/**/*.kt")
        target_common_ui = any_file("composeApp/src/commonMain/kotlin/**/ui/**/*.kt", target_root)
        add_item(
            "reference_shared_ui_structure",
            "match" if ref_common_ui and target_common_ui else "missing",
            20,
            "composeApp/src/commonMain/kotlin/**/ui/**/*.kt" if ref_common_ui else None,
            "composeApp/src/commonMain/kotlin/**/ui/**/*.kt" if target_common_ui else None,
            "Compose UI should live in shared commonMain like the reference KMP project.",
        )

        ref_tests = any_file("composeApp/src/commonTest/kotlin/**/*.kt")
        target_tests = any_file("composeApp/src/commonTest/kotlin/**/*.kt", target_root)
        add_item(
            "reference_common_tests",
            "match" if ref_tests and target_tests else "missing",
            15,
            "composeApp/src/commonTest/kotlin/**/*.kt" if ref_tests else None,
            "composeApp/src/commonTest/kotlin/**/*.kt" if target_tests else None,
            "Target should preserve common tests for parser/repository/use-case behavior when reference tests exist.",
        )

        earned = sum(int(item["score"]) for item in items)
        total = sum(int(item["weight"]) for item in items)
        score = round((earned / total) * 100) if total else None
        status = "match" if score is not None and score >= 90 and not known_differences else "partial" if score is not None and score >= 60 else "fail"
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "available": True,
            "reference_root": str(reference_root),
            "summary": {
                "score": score,
                "earned": earned,
                "total": total,
                "items": len(items),
                "matched": sum(1 for item in items if item["status"] == "match"),
                "different": sum(1 for item in items if item["status"] == "different"),
                "missing": sum(1 for item in items if item["status"] == "missing"),
                "known_differences": len(known_differences),
                "status": status,
            },
            "items": items,
            "known_differences": known_differences,
        }

    def normalize_task_artifacts(self, task: TaskExecution) -> tuple[list[str], str]:
        """Materialize canonical benchmark evidence files under .a2c/kmp-migration."""
        android_root = Path(task.android_project_path).expanduser().resolve()
        target_root = Path(task.target_project_path).expanduser().resolve()
        if not target_root.exists():
            raise FileNotFoundError(f"target project not found: {target_root}")
        prompt_config = self._parse_custom_prompt(task.custom_prompt)
        suite_path = Path(prompt_config.get("benchmark_suite_path") or self._default_suite_path()).expanduser()
        benchmark, _benchmark_path = self._resolve_benchmark(suite_path, prompt_config.get("benchmark_id"))
        reference_root = self._reference_root_for_task(task, benchmark)

        a2c_root = target_root / ".a2c" / "kmp-migration"
        reports_dir = a2c_root / "reports"
        evaluation_dir = a2c_root / "evaluation"
        phase3_dir = a2c_root / "nodes" / "phase3"
        for directory in [reports_dir, evaluation_dir, phase3_dir]:
            directory.mkdir(parents=True, exist_ok=True)

        source_mapping = self._build_source_mapping(android_root, target_root)
        ui_code_parity = self._build_ui_code_parity(android_root, target_root)
        functional_code_parity = self._build_functional_code_parity(android_root, target_root)
        reference_alignment = self._build_reference_alignment(reference_root, target_root, benchmark)
        build_outputs_by_target = self._collect_build_outputs_by_target(target_root)

        source_mapping_path = a2c_root / "source_to_target_mapping.json"
        ui_code_parity_path = evaluation_dir / "ui_code_parity_matrix.json"
        functional_code_parity_path = evaluation_dir / "functional_code_parity_matrix.json"
        reference_alignment_path = evaluation_dir / "reference_alignment_matrix.json"
        functional_report_path = reports_dir / "functional-parity-report.md"
        fidelity_path = phase3_dir / "fidelity-auditor.md"
        migration_report_path = reports_dir / "migration-report.md"

        source_mapping_path.write_text(json.dumps(source_mapping, ensure_ascii=False, indent=2), encoding="utf-8")
        ui_code_parity_path.write_text(json.dumps(ui_code_parity, ensure_ascii=False, indent=2), encoding="utf-8")
        functional_code_parity_path.write_text(json.dumps(functional_code_parity, ensure_ascii=False, indent=2), encoding="utf-8")
        reference_alignment_path.write_text(json.dumps(reference_alignment, ensure_ascii=False, indent=2), encoding="utf-8")

        target_files = self._target_source_files(target_root)
        known_difference_lines = [
            self._zh_known_difference(item)
            for item in ui_code_parity.get("known_differences") or []
        ] or ["- 无"]
        migration_report = "\n".join([
            "# KMP 迁移报告",
            "",
            f"- 任务: `{task.id}`",
            f"- 生成节点: `benchmark-artifact-normalize`",
            f"- Android 源工程: `{android_root}`",
            f"- KMP 目标工程: `{target_root}`",
            f"- 源码到目标映射: `.a2c/kmp-migration/source_to_target_mapping.json`",
            f"- UI 代码还原矩阵: `.a2c/kmp-migration/evaluation/ui_code_parity_matrix.json`",
            f"- 功能代码还原矩阵: `.a2c/kmp-migration/evaluation/functional_code_parity_matrix.json`",
            f"- KMP 参考仓对齐矩阵: `.a2c/kmp-migration/evaluation/reference_alignment_matrix.json`",
            f"- 目标 Kotlin 文件数: `{len(target_files)}`",
            f"- Android 产物数: `{len(build_outputs_by_target.get('android') or [])}`",
            f"- HarmonyOS 产物数: `{len(build_outputs_by_target.get('harmonyos') or [])}`",
            f"- ohosArm64 产物数: `{len(build_outputs_by_target.get('ohosArm64') or [])}`",
            f"- UI 代码还原状态: `{self._zh_status(ui_code_parity['summary']['status'])}`",
            f"- 功能得分: `{functional_code_parity['summary']['score']}`",
            f"- 功能状态: `{self._zh_status(functional_code_parity['summary']['status'])}`",
            f"- KMP 参考仓对齐得分: `{reference_alignment['summary']['score']}`",
            f"- KMP 参考仓对齐状态: `{self._zh_status(reference_alignment['summary']['status'])}`",
            "",
            "## 已知差异",
            "",
            *known_difference_lines,
            "",
        ])
        migration_report_path.write_text(migration_report, encoding="utf-8")

        functional_difference_lines = [
            self._zh_known_difference(item)
            for item in functional_code_parity.get("known_differences") or []
        ] or ["- 无"]
        functional_report = "\n".join([
            "# 功能还原报告",
            "",
            f"- 任务: `{task.id}`",
            "- 评测模式: `code_only`",
            f"- 功能得分: `{functional_code_parity['summary']['score']}`",
            f"- 状态: `{self._zh_status(functional_code_parity['summary']['status'])}`",
            f"- 矩阵文件: `{functional_code_parity_path.relative_to(target_root).as_posix()}`",
            "",
            "## 已知差异",
            "",
            *functional_difference_lines,
            "",
        ])
        functional_report_path.write_text(functional_report, encoding="utf-8")

        fidelity_report = "\n".join([
            "# 代码级 UI 还原审计",
            "",
            "- 审计模式: `INLINE_FALLBACK`",
            "- 截图差异: `暂未评测`",
            f"- UI 代码还原矩阵: `{ui_code_parity_path.relative_to(target_root).as_posix()}`",
            f"- 匹配项: `{ui_code_parity['summary']['matched']}/{ui_code_parity['summary']['items']}`",
            f"- 已知差异数: `{ui_code_parity['summary']['known_differences']}`",
            f"- 结论: `{'部分还原 (FIDELITY_PARTIAL)' if ui_code_parity['summary']['status'] == 'partial' else '通过 (FIDELITY_PASS)'}`",
            "",
        ])
        fidelity_path.write_text(fidelity_report, encoding="utf-8")

        logs = [
            f"Migration report: {migration_report_path.relative_to(target_root).as_posix()}",
            f"Source mapping: {source_mapping_path.relative_to(target_root).as_posix()}",
            f"UI code parity: {ui_code_parity_path.relative_to(target_root).as_posix()}",
            f"Functional code parity: {functional_code_parity_path.relative_to(target_root).as_posix()}",
            f"Reference alignment: {reference_alignment_path.relative_to(target_root).as_posix()}",
            f"Functional parity report: {functional_report_path.relative_to(target_root).as_posix()}",
            f"Fidelity auditor report: {fidelity_path.relative_to(target_root).as_posix()}",
            f"Source mappings: {source_mapping['summary']['mapped']} mapped, {source_mapping['summary']['missing']} missing",
            f"UI code parity: {ui_code_parity['summary']['status']}",
            f"Functional score: {functional_code_parity['summary']['score']} ({functional_code_parity['summary']['status']})",
            f"Reference alignment score: {reference_alignment['summary']['score']} ({reference_alignment['summary']['status']})",
        ]
        return logs, str(a2c_root)

    def _required_targets(self, suite: dict[str, Any] | None, benchmark: dict[str, Any] | None) -> list[str]:
        required: set[str] = set()
        for source in [
            ((suite or {}).get("default_target_template") or {}).get("targets") or {},
            (benchmark or {}).get("targets") or {},
        ]:
            for target, mode in source.items():
                if mode == "required":
                    required.add(str(target))
        return sorted(required)

    def _find_evidence_file(self, target_root: Path, names: set[str]) -> str | None:
        if not target_root.exists():
            return None
        ignored = {".git", ".gradle", ".idea", ".kotlin", "node_modules", "oh_modules"}
        for path in sorted(target_root.rglob("*")):
            if any(part.lower() in ignored for part in path.parts):
                continue
            if path.is_file() and path.name in names:
                return path.relative_to(target_root).as_posix()
        return None

    def _has_ui_evidence(self, target_root: Path) -> tuple[bool, list[str]]:
        evidence = []
        matrix = self._find_evidence_file(target_root, {
            "ui_parity_matrix.json",
            "ui_code_parity_matrix.json",
            "fidelity-auditor.md",
        })
        if matrix:
            evidence.append(matrix)
        if target_root.exists():
            for path in sorted(target_root.rglob("*")):
                if len(evidence) >= 20:
                    break
                if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    rel = path.relative_to(target_root).as_posix()
                    rel_lower = rel.lower()
                    if "/build/" in f"/{rel_lower}" or "/res/mipmap" in f"/{rel_lower}":
                        continue
                    if any(key in rel_lower for key in ["screenshot", "screenshots", "visual", "ui_parity", "parity", ".a2c"]):
                        evidence.append(rel)
        return bool(evidence), evidence

    def _ui_code_parity_status(self, target_root: Path) -> tuple[str | None, int, str | None]:
        rel = self._find_evidence_file(target_root, {"ui_code_parity_matrix.json"})
        if not rel:
            return None, 0, None
        path = target_root / rel
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return "unreadable", 0, rel
        summary = data.get("summary") or {}
        known_differences = data.get("known_differences") or []
        status = str(summary.get("status") or "").strip() or None
        return status, len(known_differences), rel

    def _functional_code_parity(self, target_root: Path) -> tuple[int | None, str | None, int, str | None]:
        rel = self._find_evidence_file(target_root, {"functional_code_parity_matrix.json"})
        if not rel:
            return None, None, 0, None
        path = target_root / rel
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return 0, "unreadable", 0, rel
        summary = data.get("summary") or {}
        known_differences = data.get("known_differences") or []
        raw_score = summary.get("score")
        try:
            score = int(raw_score)
        except Exception:
            score = None
        status = str(summary.get("status") or "").strip() or None
        return score, status, len(known_differences), rel

    def _reference_alignment(self, target_root: Path) -> tuple[int | None, str | None, int, str | None]:
        rel = self._find_evidence_file(target_root, {"reference_alignment_matrix.json"})
        if not rel:
            return None, None, 0, None
        path = target_root / rel
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return 0, "unreadable", 0, rel
        summary = data.get("summary") or {}
        known_differences = data.get("known_differences") or []
        raw_score = summary.get("score")
        try:
            score = int(raw_score)
        except Exception:
            score = None
        status = str(summary.get("status") or "").strip() or None
        return score, status, len(known_differences), rel

    def _ui_evidence_required(self, benchmark: dict[str, Any] | None) -> bool:
        if not benchmark:
            return False
        ui_weight = (((benchmark.get("evaluation") or {}).get("weights") or {}).get("ui_parity") or 0)
        hard_gates = set(benchmark.get("hard_gates") or [])
        return ui_weight > 0 or "visual_evidence_for_ui_states" in hard_gates

    def _has_functional_evidence(self, target_root: Path) -> tuple[bool, str | None]:
        evidence = self._find_evidence_file(target_root, {
            "functional_code_parity_matrix.json",
            "functional-parity-report.md",
            "functional_parity_matrix.json",
            "logic_behavior_contract.json",
            "target_build_matrix.json",
            "test-results.json",
            "summary.json",
        })
        if evidence:
            return True, evidence
        if target_root.exists():
            for path in sorted(target_root.rglob("TEST-*.xml")):
                rel = path.relative_to(target_root).as_posix()
                if "/build/test-results/" in f"/{rel}":
                    return True, rel
        return evidence is not None, evidence

    def _scan_common_main_platform_pollution(self, target_root: Path) -> list[str]:
        common_roots = [
            target_root / "composeApp" / "src" / "commonMain",
            target_root / "shared" / "src" / "commonMain",
        ]
        patterns = [
            r"\bandroid\.",
            r"\bandroidx\.activity\b",
            r"\bjava\.io\.File\b",
            r"\bjava\.net\.",
            r"\bplatform\.UIKit\b",
            r"\bohos\.",
            r"\bcom\.huawei\.",
        ]
        regex = re.compile("|".join(patterns))
        findings: list[str] = []
        for root in common_roots:
            if not root.exists():
                continue
            for path in sorted(root.rglob("*.kt")):
                text = path.read_text(encoding="utf-8", errors="ignore")
                if regex.search(text):
                    findings.append(path.relative_to(target_root).as_posix())
                    if len(findings) >= 50:
                        return findings
        return findings

    def _score(self, checks: dict[str, Any]) -> tuple[int, str, list[str]]:
        score = 100
        failures: list[str] = []

        if not checks["target_project_exists"]:
            return 0, "INVALID", ["target_project_missing"]
        if not checks["suite_loaded"]:
            score -= 10
            failures.append("benchmark_suite_not_loaded")
        if checks["benchmark_requested"] and not checks["benchmark_loaded"]:
            score -= 10
            failures.append("benchmark_case_not_loaded")
        if not checks["migration_report_found"]:
            score -= 20
            failures.append("migration_report_missing")
        if not checks["source_mapping_found"]:
            score -= 10
            failures.append("source_to_target_mapping_missing")
        if not checks["build_outputs"]:
            score -= 20
            failures.append("build_outputs_missing")
        if checks["missing_required_targets"]:
            score = min(score - 30, 59)
            failures.append("required_target_outputs_missing")
        if not checks["functional_evidence_found"]:
            score = min(score - 15, 79)
            failures.append("functional_parity_evidence_missing")
        if checks.get("functional_code_parity_status") in {"partial", "different", "missing", "unreadable", "fail"}:
            score = min(score - 15, 84)
            failures.append("functional_code_parity_partial")
        if checks["ui_evidence_required"] and not checks["ui_evidence_found"]:
            score = min(score - 15, 79)
            failures.append("ui_parity_evidence_missing")
        if checks.get("ui_code_parity_status") in {"partial", "different", "missing", "unreadable"}:
            score = min(score - 15, 84)
            failures.append("ui_code_parity_partial")
        if checks["reference_required"] and not checks["reference_alignment_path"]:
            score = min(score - 10, 89)
            failures.append("reference_alignment_missing")
        if checks.get("reference_alignment_status") in {"partial", "different", "missing", "unreadable", "fail"}:
            score = min(score - 10, 84)
            failures.append("reference_alignment_partial")
        if checks["common_main_platform_pollution"]:
            score = min(score - 25, 59)
            failures.append("common_main_platform_pollution")

        score = max(score, 0)
        if score >= 85 and not failures:
            status = "PASS"
        elif score >= 60:
            status = "PARTIAL"
        else:
            status = "FAIL"
        return score, status, failures

    def score_task(self, task: TaskExecution) -> tuple[dict[str, Any], str]:
        prompt_config = self._parse_custom_prompt(task.custom_prompt)
        suite_path = Path(prompt_config.get("benchmark_suite_path") or self._default_suite_path()).expanduser()
        benchmark_id = prompt_config.get("benchmark_id")

        suite: dict[str, Any] | None = None
        suite_error: str | None = None
        if suite_path.is_file():
            try:
                suite = self._load_yaml(suite_path)
            except Exception as exc:
                suite_error = f"{type(exc).__name__}: {exc}"
        else:
            suite_error = f"suite file not found: {suite_path}"

        benchmark, benchmark_path = self._resolve_benchmark(suite_path, benchmark_id)
        target_root = Path(task.target_project_path).expanduser().resolve()

        migration_report_found, migration_report_path = self._exists_any(target_root, [
            ".a2c/kmp-migration/reports/migration-report.md",
            ".a2c/kmp-migration/migration-report.md",
            "migration_report.md",
        ])
        source_mapping_found, source_mapping_path = self._exists_any(target_root, [
            ".a2c/kmp-migration/source_to_target_mapping.json",
            ".a2c/kmp-migration/reports/source_to_target_mapping.json",
            "source_to_target_mapping.json",
        ])

        build_outputs = self._collect_build_outputs(target_root)
        build_outputs_by_target = self._collect_build_outputs_by_target(target_root)
        required_targets = self._required_targets(suite, benchmark)
        missing_required_targets = [
            target for target in required_targets
            if target in {"android", "ios", "harmonyos", "ohosArm64", "ohosX64"} and not build_outputs_by_target.get(target)
        ]
        ui_evidence_found, ui_evidence_paths = self._has_ui_evidence(target_root)
        ui_code_parity_status, ui_code_parity_known_differences, ui_code_parity_path = self._ui_code_parity_status(target_root)
        functional_score, functional_code_parity_status, functional_code_parity_known_differences, functional_code_parity_path = self._functional_code_parity(target_root)
        reference_alignment_score, reference_alignment_status, reference_alignment_known_differences, reference_alignment_path = self._reference_alignment(target_root)
        functional_report_path = self._find_evidence_file(target_root, {"functional-parity-report.md"})
        functional_evidence_found, functional_evidence_path = self._has_functional_evidence(target_root)

        checks = {
            "target_project_exists": target_root.exists(),
            "suite_loaded": suite is not None,
            "benchmark_requested": bool(benchmark_id),
            "benchmark_loaded": benchmark is not None,
            "migration_report_found": migration_report_found,
            "migration_report_path": migration_report_path,
            "source_mapping_found": source_mapping_found,
            "source_mapping_path": source_mapping_path,
            "build_outputs": build_outputs,
            "build_outputs_by_target": build_outputs_by_target,
            "required_targets": required_targets,
            "missing_required_targets": missing_required_targets,
            "functional_evidence_found": functional_evidence_found,
            "functional_evidence_path": functional_evidence_path,
            "functional_score": functional_score,
            "functional_code_parity_status": functional_code_parity_status,
            "functional_code_parity_known_differences": functional_code_parity_known_differences,
            "functional_code_parity_path": functional_code_parity_path,
            "functional_report_path": functional_report_path,
            "reference_required": bool((benchmark or {}).get("reference", {}).get("repo")),
            "reference_alignment_score": reference_alignment_score,
            "reference_alignment_status": reference_alignment_status,
            "reference_alignment_known_differences": reference_alignment_known_differences,
            "reference_alignment_path": reference_alignment_path,
            "ui_evidence_required": self._ui_evidence_required(benchmark),
            "ui_evidence_found": ui_evidence_found,
            "ui_evidence_paths": ui_evidence_paths,
            "ui_code_parity_status": ui_code_parity_status,
            "ui_code_parity_known_differences": ui_code_parity_known_differences,
            "ui_code_parity_path": ui_code_parity_path,
            "common_main_platform_pollution": self._scan_common_main_platform_pollution(target_root),
        }
        score, status, failures = self._score(checks)

        report = {
            "schema_version": 1,
            "task_id": task.id,
            "scenario_id": task.scenario_id,
            "benchmark_suite_path": str(suite_path),
            "benchmark_suite_id": suite.get("id") if suite else None,
            "benchmark_id": benchmark_id or "ad-hoc-full-migration",
            "benchmark_path": str(benchmark_path) if benchmark_path else None,
            "benchmark_loaded": benchmark is not None,
            "android_project_path": task.android_project_path,
            "target_project_path": str(target_root),
            "score": score,
            "status": status,
            "failures": failures,
            "dimension_scores": {
                "functional": functional_score,
                "reference_alignment": reference_alignment_score,
                "ui_code": 100 if ui_code_parity_status == "match" else 80 if ui_code_parity_status == "partial" else None,
                "target_outputs": 100 if not missing_required_targets else 0,
                "build_outputs": 100 if build_outputs else 0,
            },
            "checks": checks,
            "suite_error": suite_error,
            "created_at": datetime.now().isoformat(),
        }

        evaluation_dir = target_root / "test_pipeline_outputs" / task.id / "benchmark_score"
        evaluation_dir.mkdir(parents=True, exist_ok=True)
        report_path = evaluation_dir / "evaluation-report.json"
        summary_path = evaluation_dir / "evaluation-summary.md"

        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        summary_path.write_text(self._summary_markdown(report), encoding="utf-8")
        return report, str(evaluation_dir)

    def _summary_markdown(self, report: dict[str, Any]) -> str:
        failures = report.get("failures") or []
        checks = report.get("checks") or {}
        build_outputs = checks.get("build_outputs") or []
        pollution = checks.get("common_main_platform_pollution") or []
        required_targets = checks.get("required_targets") or []
        missing_targets = checks.get("missing_required_targets") or []
        dimension_scores = report.get("dimension_scores") or {}
        failure_text = "；".join(self._zh_failure(str(item)) for item in failures) if failures else "无"
        return "\n".join([
            "# KMP 迁移 Benchmark 评分摘要",
            "",
            f"- 任务: `{report.get('task_id')}`",
            f"- Benchmark: `{report.get('benchmark_id')}`",
            f"- 总状态: `{self._zh_status(report.get('status'))}`",
            f"- 总分: `{report.get('score')}`",
            f"- 功能得分: `{dimension_scores.get('functional') if dimension_scores.get('functional') is not None else '缺失'}`",
            f"- KMP 参考仓对齐得分: `{dimension_scores.get('reference_alignment') if dimension_scores.get('reference_alignment') is not None else '缺失'}`",
            f"- UI 代码还原得分: `{dimension_scores.get('ui_code') if dimension_scores.get('ui_code') is not None else '缺失'}`",
            f"- 目标产物得分: `{dimension_scores.get('target_outputs')}`",
            f"- 失败项: `{failure_text}`",
            f"- 迁移报告: `{checks.get('migration_report_path') or '缺失'}`",
            f"- 源码到目标映射: `{checks.get('source_mapping_path') or '缺失'}`",
            f"- 构建产物数: `{len(build_outputs)}`",
            f"- 必需 target: `{', '.join(required_targets) if required_targets else '无'}`",
            f"- 缺失必需 target: `{', '.join(missing_targets) if missing_targets else '无'}`",
            f"- 功能还原证据: `{checks.get('functional_evidence_path') or '缺失'}`",
            f"- 功能还原报告: `{checks.get('functional_report_path') or '缺失'}`",
            f"- 功能代码还原状态: `{self._zh_status(checks.get('functional_code_parity_status') or 'not_applicable')}`",
            f"- 功能代码已知差异数: `{checks.get('functional_code_parity_known_differences') or 0}`",
            f"- KMP 参考仓对齐矩阵: `{checks.get('reference_alignment_path') or '缺失'}`",
            f"- KMP 参考仓对齐状态: `{self._zh_status(checks.get('reference_alignment_status') or 'not_applicable')}`",
            f"- KMP 参考仓已知差异数: `{checks.get('reference_alignment_known_differences') or 0}`",
            f"- UI 还原证据: `{', '.join(checks.get('ui_evidence_paths') or []) or '缺失'}`",
            f"- UI 代码还原状态: `{self._zh_status(checks.get('ui_code_parity_status') or 'not_applicable')}`",
            f"- UI 代码已知差异数: `{checks.get('ui_code_parity_known_differences') or 0}`",
            f"- commonMain 平台污染发现数: `{len(pollution)}`",
            "",
        ])

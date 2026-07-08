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

    def _parse_custom_prompt(self, custom_prompt: Optional[str]) -> Dict[str, str]:
        result: Dict[str, str] = {}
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

    def _load_yaml(self, path: Path) -> Dict[str, Any]:
        with path.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _resolve_benchmark(self, suite_path: Path, benchmark_id: Optional[str]) -> tuple[Dict[str, Any] | None, Optional[Path]]:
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

    def _benchmark_context(self, custom_prompt: Optional[str]) -> tuple[Path, str, Dict[str, Any], Dict[str, Any]]:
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

    def prepare_task_workspace(self, task: TaskExecution) -> tuple[List[str], Dict[str, str]]:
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
        if reference_dir.exists():
            shutil.rmtree(reference_dir)
            logs.append("Existing reference KMP repo removed before migration; it will be recloned for scoring")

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
            "Reference KMP path: reserved for benchmark scoring only",
            f"KMP target path: {task.target_project_path}",
            f"Output path: {task.assets_output_path}",
        ])
        return logs, {
            "run_dir": str(run_dir),
            "source_dir": task.android_project_path,
            "target_dir": task.target_project_path,
            "output_dir": task.assets_output_path,
        }

    def _task_kmp_artifact_root(self, task: TaskExecution, target_root: Path) -> Path:
        if task.assets_output_path:
            return Path(task.assets_output_path).expanduser().resolve() / ".a2c" / "kmp-migration"
        return target_root / ".a2c" / "kmp-migration"

    @staticmethod
    def _display_path(path: Path, target_root: Path) -> str:
        try:
            return path.relative_to(target_root).as_posix()
        except ValueError:
            return str(path)

    @staticmethod
    def _path_from_display(display_path: str, target_root: Path) -> Path:
        path = Path(display_path)
        return path if path.is_absolute() else target_root / path

    def _exists_task_artifact_any(
        self,
        task: TaskExecution,
        target_root: Path,
        rel_paths: List[str],
    ) -> tuple[bool, Optional[str]]:
        private_root = self._task_kmp_artifact_root(task, target_root)
        legacy_root = target_root / ".a2c" / "kmp-migration"
        for rel_path in rel_paths:
            candidates: List[Path] = []
            if rel_path.startswith(".a2c/kmp-migration/"):
                suffix = rel_path.removeprefix(".a2c/kmp-migration/")
                candidates.append(private_root / suffix)
            candidates.append(target_root / rel_path)

            seen: set[str] = set()
            for path in candidates:
                key = str(path)
                if key in seen:
                    continue
                seen.add(key)
                if path.exists():
                    return True, self._display_path(path, target_root)

        if private_root == legacy_root:
            return False, None
        return False, None

    def _collect_build_outputs(self, target_root: Path) -> List[str]:
        if not target_root.exists():
            return []
        suffixes = {".apk", ".aab", ".hap", ".har", ".ipa", ".framework", ".xcframework", ".so", ".klib"}
        ignored = {".git", ".gradle", ".idea", ".kotlin", "node_modules", "oh_modules"}
        outputs: List[str] = []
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

    def _target_for_output(self, rel_path: str) -> Optional[str]:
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

    def _collect_build_outputs_by_target(self, target_root: Path) -> Dict[str, List[str]]:
        result: Dict[str, List[str]] = {"android": [], "ios": [], "harmonyos": [], "ohosArm64": [], "ohosX64": []}
        for rel_path in self._collect_build_outputs(target_root):
            target = self._target_for_output(rel_path)
            if target:
                result.setdefault(target, []).append(rel_path)
        return result

    def _relative_files(self, root: Path, suffixes: set[str], ignored_parts: set[str] | None = None) -> List[str]:
        if not root.exists():
            return []
        ignored = ignored_parts or {".git", ".gradle", ".idea", ".kotlin", "build", "node_modules", "oh_modules"}
        files: List[str] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in suffixes:
                continue
            if any(part.lower() in ignored for part in path.parts):
                continue
            files.append(path.relative_to(root).as_posix())
        return files

    def _target_source_files(self, target_root: Path) -> List[str]:
        source_roots = [
            target_root / "composeApp" / "src" / "commonMain",
            target_root / "composeApp" / "src" / "androidMain",
            target_root / "composeApp" / "src" / "iosMain",
            target_root / "composeApp" / "src" / "ohosMain",
            target_root / "shared" / "src" / "commonMain",
        ]
        files: List[str] = []
        for source_root in source_roots:
            for rel in self._relative_files(source_root, {".kt"}):
                files.append(source_root.relative_to(target_root).as_posix() + "/" + rel)
        return sorted(files)

    def _source_main_files(self, android_root: Path) -> List[str]:
        candidates = [
            android_root / "app" / "src" / "main",
            android_root / "src" / "main",
        ]
        for root in candidates:
            if root.exists():
                return self._relative_files(root, {".kt", ".java", ".xml"})
        return self._relative_files(android_root, {".kt", ".java", ".xml"})

    def _scope_terms(self, benchmark: Dict[str, Any] | None) -> set[str]:
        scope = (benchmark or {}).get("scope") or {}
        chunks: List[str] = [
            str(scope.get("name") or ""),
            str(scope.get("description") or ""),
        ]
        for key in ("in_scope", "entry_points"):
            chunks.extend(str(item) for item in (scope.get(key) or []))
        stop_words = {
            "and", "the", "for", "from", "with", "into", "needed", "required",
            "screen", "screens", "layout", "route", "flow", "state", "states",
            "shared", "model", "models", "repositories", "repository", "ui",
            "app", "root", "target", "source", "kmp", "compose", "multiplatform",
        }
        terms: set[str] = set()
        for chunk in chunks:
            for token in re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", chunk.lower()):
                if token not in stop_words:
                    terms.add(token)
        return terms

    def _out_of_scope_terms(self, benchmark: Dict[str, Any] | None) -> set[str]:
        scope = (benchmark or {}).get("scope") or {}
        ignored = {
            "and", "the", "for", "from", "with", "full", "beyond", "migration",
            "dependencies", "dependency", "app", "in", "on", "of", "to", "or",
            "if", "is", "are", "already", "unless", "scope", "reference",
            "every", "platform",
        }
        in_scope_terms = self._scope_terms(benchmark)
        terms: set[str] = set()
        for item in scope.get("out_of_scope") or []:
            for token in re.findall(r"[A-Za-z][A-Za-z0-9_]{1,}", str(item).lower()):
                if len(token) >= 3 and token not in ignored and token not in in_scope_terms:
                    terms.add(token)
        return terms

    def _rel_matches_scope(self, rel_path: str, text: str, terms: set[str], benchmark: Dict[str, Any] | None) -> bool:
        scope = (benchmark or {}).get("scope") or {}
        scope_type = str(scope.get("type") or "").lower()
        if scope_type in {"project", "sdk"}:
            return True
        rel_lower = rel_path.lower()
        if any(term in rel_lower for term in self._out_of_scope_terms(benchmark)):
            return False
        if not terms:
            return True
        haystack = f"{rel_path}\n{text[:20000]}".lower()
        return any(term in haystack for term in terms)

    def _read_rel_text(self, root: Path, rel_path: str) -> str:
        path = root / rel_path
        return path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""

    def _sanitize_id(self, rel_path: str) -> str:
        stem = re.sub(r"\.[^.]+$", "", rel_path)
        return re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()[:120] or "item"

    def _target_matches_by_name(self, target_root: Path) -> Dict[str, List[str]]:
        target_by_name: Dict[str, List[str]] = {}
        for rel in self._target_source_files(target_root):
            target_by_name.setdefault(Path(rel).name, []).append(rel)
        return target_by_name

    def _extract_code_signals(self, text: str, limit: int = 12) -> List[str]:
        signals: List[str] = []
        seen: set[str] = set()
        for match in re.finditer(r"\b(?:class|interface|object|fun|val|var)\s+([A-Za-z_][A-Za-z0-9_]*)", text):
            name = match.group(1)
            if name in seen or name.startswith("_"):
                continue
            seen.add(name)
            signals.append(name)
            if len(signals) >= limit:
                break
        return signals

    def _source_files_for_category(
        self,
        android_root: Path,
        benchmark: Dict[str, Any] | None,
        category: str,
        limit: int,
    ) -> List[Dict[str, str]]:
        terms = self._scope_terms(benchmark)
        selected: List[Dict[str, str]] = []
        for rel in self._source_main_files(android_root):
            lower = rel.lower()
            if category == "ui":
                category_match = (
                    lower.endswith((".kt", ".java"))
                    and (
                        "/ui/" in f"/{lower}"
                        or "screen" in lower
                        or "activity" in lower
                    )
                )
            else:
                category_match = (
                    lower.endswith((".kt", ".java"))
                    and any(part in f"/{lower}" for part in [
                        "/data/", "/domain/", "/repository/", "/network/", "/viewmodel/",
                        "/model/", "/player/", "/usecase/", "/util/",
                    ])
                )
            if not category_match:
                continue
            text = self._read_rel_text(android_root, rel)
            if self._rel_matches_scope(rel, text, terms, benchmark):
                selected.append({"source": rel, "text": text})
            if len(selected) >= limit:
                break
        if selected:
            return selected
        for rel in self._source_main_files(android_root):
            if rel.lower().endswith((".kt", ".java")):
                selected.append({"source": rel, "text": self._read_rel_text(android_root, rel)})
            if len(selected) >= limit:
                break
        return selected

    def _build_source_mapping(self, android_root: Path, target_root: Path) -> Dict[str, Any]:
        source_files = self._source_main_files(android_root)
        target_files = self._target_source_files(target_root)
        target_by_name: Dict[str, List[str]] = {}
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

    def _build_ui_code_parity(
        self,
        android_root: Path,
        target_root: Path,
        benchmark: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        target_by_name = self._target_matches_by_name(target_root)
        source_items = self._source_files_for_category(android_root, benchmark, "ui", limit=60)

        items = []
        known_differences: List[Dict[str, Any]] = []
        for source_item in source_items:
            source_rel = source_item["source"]
            source_name = Path(source_rel).name
            matches = target_by_name.get(source_name, [])
            target_rel = matches[0] if matches else None
            source_present = True
            target_present = bool(target_rel)
            requirements = sorted(
                term for term in self._scope_terms(benchmark)
                if term in f"{source_rel}\n{source_item['text'][:20000]}".lower()
            )[:10]
            items.append({
                "id": self._sanitize_id(source_rel),
                "source": source_rel,
                "target": target_rel,
                "requirements": requirements,
                "source_present": source_present,
                "target_present": target_present,
                "status": "match" if target_present else "missing",
                "evidence": target_rel,
            })

        matched = sum(1 for item in items if item["status"] == "match")
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "benchmark_id": (benchmark or {}).get("id"),
            "mode": "code_only",
            "pixel_level_parity": "not_evaluated",
            "summary": {
                "items": len(items),
                "matched": matched,
                "missing": len(items) - matched,
                "known_differences": len(known_differences),
                "status": "partial" if matched < len(items) else "match",
            },
            "items": items,
            "known_differences": known_differences,
        }

    def _build_functional_code_parity(
        self,
        android_root: Path,
        target_root: Path,
        benchmark: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        source_items = self._source_files_for_category(android_root, benchmark, "functional", limit=80)
        target_by_name = self._target_matches_by_name(target_root)
        checks = []
        weight = max(1, round(100 / len(source_items))) if source_items else 0
        for source_item in source_items:
            source_rel = source_item["source"]
            source_name = Path(source_rel).name
            matches = target_by_name.get(source_name, [])
            signals = self._extract_code_signals(source_item["text"])
            checks.append({
                "id": self._sanitize_id(source_rel),
                "weight": weight,
                "source": source_rel,
                "target": matches[0] if matches else None,
                "signals": signals,
                "source_behavior": f"Source scope behavior represented by `{source_rel}`.",
            })

        items = []
        known_differences = []
        earned = 0
        for check in checks:
            target_rel = check["target"]
            text = self._read_rel_text(target_root, target_rel) if target_rel else ""
            target_present = bool(text)
            matched_signals = [signal for signal in check["signals"] if signal in text]
            signal_count = len(check["signals"])
            if target_present and (not signal_count or len(matched_signals) >= max(1, round(signal_count * 0.5))):
                status = "match"
            elif target_present:
                status = "different"
            else:
                status = "missing"
            score = check["weight"] if status == "match" else 0
            if status == "different":
                score = max(1, check["weight"] // 4)
                known_differences.append({
                    "id": f"{check['id']}_signals_partial",
                    "severity": "medium",
                    "source_behavior": check["source_behavior"],
                    "target_behavior": "Target file exists, but source-derived behavior signals are only partially present.",
                    "impact": "Functional parity needs review for this source-scope file.",
                    "evidence": target_rel,
                })

            earned += score
            items.append({
                "id": check["id"],
                "weight": check["weight"],
                "score": score,
                "status": status,
                "source": check["source"],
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
            "benchmark_id": (benchmark or {}).get("id"),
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

    def _target_text_corpus(self, target_root: Path) -> tuple[str, set[str]]:
        texts: List[str] = []
        rels: set[str] = set()
        for rel in self._target_source_files(target_root):
            path = target_root / rel
            if not path.is_file():
                continue
            rels.add(rel)
            texts.append(f"\n// FILE: {rel}\n")
            texts.append(path.read_text(encoding="utf-8", errors="ignore"))
        for path in sorted(target_root.rglob("*.xml")):
            rel = path.relative_to(target_root).as_posix()
            if "/build/test-results/" in f"/{rel}":
                rels.add(rel)
                texts.append(f"\n// FILE: {rel}\n")
                texts.append(path.read_text(encoding="utf-8", errors="ignore"))
        for path in sorted(target_root.rglob("*.hap")):
            rels.add(path.relative_to(target_root).as_posix())
        return "\n".join(texts), rels

    def _feature_capability_definitions(self, benchmark: Dict[str, Any] | None) -> List[Dict[str, Any]]:
        scope = (benchmark or {}).get("scope") or {}
        haystack = " ".join([
            str((benchmark or {}).get("id") or ""),
            str(scope.get("name") or ""),
            str(scope.get("description") or ""),
            " ".join(str(item) for item in scope.get("in_scope") or []),
            " ".join(str(item) for item in scope.get("entry_points") or []),
        ]).lower()
        if "topic" in haystack and "bookmark" in haystack:
            return [
                {
                    "id": "topic_detail_display",
                    "title": "Topic detail page displays selected topic content",
                    "signals": ["TopicScreen", "TopicHeader", "TopicUiState", "topicId", "description"],
                    "test_signals": ["TopicViewModelTest", "uiStateTopic_whenSuccess"],
                    "reference_terms": ["TopicScreen", "TopicViewModel"],
                },
                {
                    "id": "topic_follow_toggle",
                    "title": "Topic follow/unfollow action updates topic state",
                    "signals": ["followTopicToggle", "setTopicIdFollowed", "isFollowed"],
                    "test_signals": ["uiStateTopic_whenFollowingTopic"],
                    "reference_terms": ["followTopicToggle", "setTopicIdFollowed"],
                },
                {
                    "id": "topic_news_feed",
                    "title": "Topic page shows related news resources",
                    "signals": ["NewsUiState", "UserNewsResource", "NewsResourceCard", "getNewsResources"],
                    "test_signals": ["uiStateNews", "NewsUiState"],
                    "reference_terms": ["NewsUiState", "UserNewsResource"],
                },
                {
                    "id": "bookmark_toggle",
                    "title": "News bookmark action updates saved state",
                    "signals": ["bookmarkNews", "setNewsResourceBookmarked", "isSaved"],
                    "test_signals": ["bookmarkIsRestored", "oneBookmark"],
                    "reference_terms": ["setNewsResourceBookmarked", "bookmarkNews"],
                },
                {
                    "id": "bookmarks_list_filtering",
                    "title": "Bookmarks page lists only saved resources",
                    "signals": ["BookmarksScreen", "BookmarksViewModel", "observeAllBookmarked", "LazyVerticalStaggeredGrid"],
                    "test_signals": ["oneBookmark_showsInFeed", "stateIsInitiallyLoading"],
                    "reference_terms": ["BookmarksScreen", "BookmarksViewModel"],
                },
                {
                    "id": "remove_bookmark",
                    "title": "Removing a bookmark updates the feed",
                    "signals": ["removeFromSavedResources", "setNewsResourceBookmarked"],
                    "test_signals": ["oneBookmark_whenRemoving_removesFromFeed"],
                    "reference_terms": ["removeFromSavedResources"],
                },
                {
                    "id": "undo_bookmark_removal",
                    "title": "Undo snackbar restores removed bookmark",
                    "signals": ["undoBookmarkRemoval", "shouldDisplayUndoBookmark", "SnackbarHost", "clearUndoState"],
                    "test_signals": ["undoneBookmarkRemoval_bookmarkIsRestored"],
                    "reference_terms": ["undoBookmarkRemoval", "shouldDisplayUndoBookmark"],
                },
                {
                    "id": "bookmark_persistence",
                    "title": "Bookmark state is persisted beyond in-memory UI state",
                    "signals": ["DataStore", "Room", "database", "datastore", "SavedState"],
                    "anti_signals": ["InMemoryUserDataRepository", "sample data", "MutableStateFlow(UserData"],
                    "test_signals": ["persistence", "restart", "recreate"],
                    "reference_terms": ["UserDataRepository", "DataStore"],
                },
                {
                    "id": "loading_empty_error_states",
                    "title": "Loading, empty, and error UI states are represented",
                    "signals": ["Loading", "Error", "EmptyState", "LoadingState", "CircularProgressIndicator"],
                    "test_signals": ["stateIsInitiallyLoading", "whenInitialized_thenShowLoading"],
                    "reference_terms": ["Loading", "EmptyState"],
                },
                {
                    "id": "harmony_packaging",
                    "title": "HarmonyOS HAP package can be produced",
                    "signals": [".hap"],
                    "test_signals": [],
                    "reference_terms": ["harmonyApp"],
                    "artifact": "hap",
                },
            ]
        return []

    def _build_feature_capability_matrix(
        self,
        reference_root: Optional[Path],
        target_root: Path,
        benchmark: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        definitions = self._feature_capability_definitions(benchmark)
        corpus, rels = self._target_text_corpus(target_root)
        lower_corpus = corpus.lower()
        items: List[Dict[str, Any]] = []
        total = 0
        earned = 0
        for definition in definitions:
            weight = 10
            total += weight
            signals = definition.get("signals") or []
            test_signals = definition.get("test_signals") or []
            anti_signals = definition.get("anti_signals") or []
            matched = [signal for signal in signals if signal.lower() in lower_corpus]
            matched_tests = [signal for signal in test_signals if signal.lower() in lower_corpus]
            matched_anti = [signal for signal in anti_signals if signal.lower() in lower_corpus]
            artifact_ok = False
            if definition.get("artifact") == "hap":
                artifact_ok = any(rel.endswith(".hap") for rel in rels)
                if artifact_ok:
                    matched.append(".hap")
            signal_ratio = (len(matched) / len(signals)) if signals else 0
            test_bonus = bool(matched_tests)
            if artifact_ok or (signal_ratio >= 0.75 and test_bonus and not matched_anti):
                status = "match"
                score = weight
            elif signal_ratio >= 0.5 or (signal_ratio >= 0.35 and test_bonus):
                status = "partial"
                score = round(weight * 0.6)
            elif signal_ratio > 0 or test_bonus:
                status = "weak"
                score = round(weight * 0.3)
            else:
                status = "missing"
                score = 0
            if matched_anti and status in {"match", "partial"}:
                status = "partial"
                score = min(score, round(weight * 0.5))
            earned += score
            items.append({
                "id": definition["id"],
                "title": definition["title"],
                "weight": weight,
                "score": score,
                "status": status,
                "matched_signals": matched,
                "matched_test_signals": matched_tests,
                "limiting_signals": matched_anti,
                "missing_signals": [signal for signal in signals if signal not in matched],
                "reference_terms": definition.get("reference_terms") or [],
                "reference_usage": "behavior_oracle_only",
            })
        score = round((earned / total) * 100) if total else None
        status = (
            "match" if score is not None and score >= 85
            else "partial" if score is not None and score >= 60
            else "fail" if score is not None
            else "missing"
        )
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "benchmark_id": (benchmark or {}).get("id"),
            "mode": "feature_capability",
            "reference_root": str(reference_root) if reference_root else None,
            "reference_policy": "Reference is used as a behavior oracle; target structure is not required to match reference file layout.",
            "summary": {
                "score": score,
                "earned": earned,
                "total": total,
                "items": len(items),
                "matched": sum(1 for item in items if item["status"] == "match"),
                "partial": sum(1 for item in items if item["status"] == "partial"),
                "weak": sum(1 for item in items if item["status"] == "weak"),
                "missing": sum(1 for item in items if item["status"] == "missing"),
                "status": status,
            },
            "items": items,
            "known_differences": [
                {
                    "id": f"{item['id']}_not_complete",
                    "severity": "medium" if item["status"] in {"partial", "weak"} else "high",
                    "impact": item["title"],
                    "evidence": item["matched_signals"] or item["matched_test_signals"] or "missing",
                }
                for item in items
                if item["status"] != "match"
            ],
        }

    def _sample_files(
        self,
        root: Optional[Path],
        rel_candidates: List[str],
        max_chars: int = 4000,
    ) -> List[Dict[str, str]]:
        if not root or not root.exists():
            return []
        samples: List[Dict[str, str]] = []
        seen: set[str] = set()
        for rel in rel_candidates:
            path = root / rel
            if not path.is_file() or rel in seen:
                continue
            seen.add(rel)
            samples.append({
                "path": rel,
                "excerpt": path.read_text(encoding="utf-8", errors="ignore")[:max_chars],
            })
        return samples

    def _select_reference_samples(self, reference_root: Optional[Path], benchmark: Dict[str, Any] | None) -> List[Dict[str, str]]:
        if not reference_root or not reference_root.exists():
            return []
        terms = self._scope_terms(benchmark)
        priority = ["topic", "bookmark", "userdata", "repository", "screen", "viewmodel", "navigation"]
        candidates: List[str] = []
        for path in sorted(reference_root.rglob("*.kt")):
            if not path.is_file() or any(part.lower() in {".git", ".gradle", "build"} for part in path.parts):
                continue
            rel = path.relative_to(reference_root).as_posix()
            lower = rel.lower()
            if any(item in lower for item in priority):
                candidates.append(rel)
            elif len(candidates) < 12:
                text = path.read_text(encoding="utf-8", errors="ignore")[:12000].lower()
                if terms and any(term in text or term in lower for term in terms):
                    candidates.append(rel)
            if len(candidates) >= 18:
                break
        return self._sample_files(reference_root, candidates[:18], max_chars=3000)

    def _select_platform_actual_samples(
        self,
        root: Optional[Path],
        platform_terms: List[str],
        limit: int = 18,
        extensions: tuple[str, ...] = (".kt",),
    ) -> List[Dict[str, str]]:
        if not root or not root.exists():
            return []
        candidates: List[str] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file() or any(part.lower() in {".git", ".gradle", "build"} for part in path.parts):
                continue
            if path.suffix.lower() not in extensions:
                continue
            rel = path.relative_to(root).as_posix()
            lower = rel.lower()
            if any(term in lower for term in platform_terms):
                candidates.append(rel)
            if len(candidates) >= limit:
                break
        return self._sample_files(root, candidates, max_chars=3000)

    def _build_evidence_pack(
        self,
        task: TaskExecution,
        android_root: Path,
        reference_root: Optional[Path],
        target_root: Path,
        benchmark: Dict[str, Any] | None,
        static_evidence: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_files = self._target_source_files(target_root)
        target_priority = [
            rel for rel in target_files
            if any(term in rel.lower() for term in ["topic", "bookmark", "repository", "appcontainer", "app.kt", "navigator"])
        ][:24]
        common_main_files = [
            rel for rel in target_files
            if "/commonmain/" in f"/{rel.lower()}/"
        ]
        ohos_target_files = [
            rel for rel in target_files
            if any(term in rel.lower() for term in ["/ohosmain/", "/harmony", "harmonyapp/"])
        ]
        ohos_target_extensions = {".kt", ".kts", ".ets", ".ts", ".js", ".json5", ".json", ".xml"}
        ohos_generated_dirs = {"build", ".hvigor", "oh_modules", ".idea", ".cxx", ".gradle", "node_modules"}
        ohos_app_files = [
            path.relative_to(target_root).as_posix()
            for path in sorted(target_root.rglob("*"))
            if path.is_file()
            and path.suffix.lower() in ohos_target_extensions
            and any(term in path.relative_to(target_root).as_posix().lower() for term in [
                "harmonyapp",
                "/ohosmain/",
                "/ets/",
                "/arkts/",
                "module.json5",
                "app.json5",
            ])
            and not any(part in ohos_generated_dirs for part in path.parts)
        ]
        ohos_target_files = list(dict.fromkeys([*ohos_target_files, *ohos_app_files]))
        ohos_target_files.sort(key=lambda rel: (
            0 if rel.endswith(".ets") else
            1 if "/ohosMain/" in rel or "/ohosmain/" in rel.lower() else
            2 if rel.endswith((".json5", ".xml")) else
            3,
            rel,
        ))
        if not ohos_target_files:
            ohos_target_files = [
                path.relative_to(target_root).as_posix()
                for path in sorted(target_root.rglob("*"))
                if path.is_file()
                and path.suffix.lower() in ohos_target_extensions
                and any(term in path.relative_to(target_root).as_posix().lower() for term in ["harmonyapp", "ohos"])
                and not any(part in ohos_generated_dirs for part in path.parts)
            ][:80]
        source_priority = [
            rel for rel in self._source_main_files(android_root)
            if any(term in rel.lower() for term in ["topic", "bookmark", "userdata", "repository", "screen", "viewmodel"])
        ][:24]
        build_outputs_by_target = self._collect_build_outputs_by_target(target_root)
        return {
            "schema_version": 1,
            "generated_by": "benchmark-artifact-normalize",
            "review_mode": "ai_semantic_prd_reference_review",
            "task": {
                "id": task.id,
                "scenario_id": task.scenario_id,
                "android_project_path": task.android_project_path,
                "target_project_path": str(target_root),
            },
            "benchmark": benchmark or {},
            "review_policy": {
                "primary_goal": "Score HarmonyOS/OHOS-side user-visible effectiveness for the generated KMP project.",
                "common_main_policy": "commonMain shared business logic must preserve PRD/source/reference behavior because HarmonyOS consumes this logic through the OHOS target.",
                "ohos_actual_policy": "When the paired reference KMP project has no HarmonyOS/OHOS target, evaluate generated ohosMain, Harmony-specific actual implementations, and ArkTS/ETS app code against source Android behavior plus reference Android/iOS/native actual behavior. Do not mark OHOS behavior unscored just because the reference lacks an OHOS target.",
                "reference_usage": "Use the reference KMP project as behavior and platform-strategy oracle. Do not require identical package, module, file, or symbol structure.",
                "static_checks_are_auxiliary": True,
                "must_penalize": [
                    "stub or sample-only data replacing required behavior",
                    "missing persistence for state required by PRD",
                    "commonMain logic that diverges from source/reference behavior",
                    "ohosMain or ETS/ArkTS behavior that is weaker than comparable source/reference Android/iOS/native behavior without an explicit accepted blocker",
                    "missing build/runtime evidence for required targets",
                    "UI states or interactions absent despite compiling",
                    "tests that do not cover the PRD behavior they claim",
                ],
            },
            "static_evidence": static_evidence,
            "artifacts": {
                "build_outputs_by_target": build_outputs_by_target,
                "hap_files": [
                    path.relative_to(target_root).as_posix()
                    for path in sorted(target_root.rglob("*.hap"))
                ],
                "test_result_files": [
                    path.relative_to(target_root).as_posix()
                    for path in sorted(target_root.rglob("TEST-*.xml"))
                    if "/build/test-results/" in f"/{path.relative_to(target_root).as_posix()}"
                ][:80],
            },
            "target": {
                "source_files": target_files[:240],
                "key_file_excerpts": self._sample_files(target_root, target_priority, max_chars=3500),
                "common_main_files": common_main_files[:120],
                "ohos_or_harmony_files": ohos_target_files[:120],
                "ohos_or_harmony_excerpts": self._sample_files(target_root, ohos_target_files[:20], max_chars=3000),
            },
            "source": {
                "root": str(android_root),
                "key_file_excerpts": self._sample_files(android_root, source_priority, max_chars=2500),
            },
            "reference": {
                "root": str(reference_root) if reference_root else None,
                "key_file_excerpts": self._select_reference_samples(reference_root, benchmark),
                "android_actual_excerpts": self._select_platform_actual_samples(reference_root, ["androidmain", "/android/", ".android."], limit=16),
                "ios_or_native_actual_excerpts": self._select_platform_actual_samples(reference_root, ["iosmain", "nativemain", "/ios/", "/native/"], limit=16),
                "ohos_target_available": bool(reference_root and any("ohos" in path.as_posix().lower() for path in reference_root.rglob("*.kt"))),
            },
            "expected_ai_report_schema": {
                "overall_score": "integer 0..100",
                "status": "PASS|PARTIAL|FAIL|INVALID",
                "feature_scores": [
                    {
                        "id": "string",
                        "title": "string",
                        "score": "integer 0..10",
                        "status": "match|partial|missing|not_applicable",
                        "evidence": ["file paths or artifact references"],
                        "reason": "string",
                    }
                ],
                "reference_behavior_assessment": "string",
                "harmony_assessment": "string",
                "top_gaps": ["string"],
                "recommended_fixes": ["string"],
            },
        }

    def _build_ai_review_prompt(self, evidence_pack_path: Path, report_schema_path: Optional[Path] = None) -> str:
        schema_note = f"\nSchema file: `{report_schema_path}`" if report_schema_path else ""
        return "\n".join([
            "# AI Benchmark Review Prompt",
            "",
            "You are evaluating an Android-to-KMP migration benchmark.",
            "",
            "Use the evidence pack as the source of truth:",
            f"- Evidence pack: `{evidence_pack_path}`",
            schema_note.strip(),
            "",
            "Primary scoring policy:",
            "- Score HarmonyOS/OHOS-side user-visible effectiveness first.",
            "- Score by PRD/benchmark feature behavior and generated app effectiveness.",
            "- commonMain shared business logic must align with PRD, source Android, and reference behavior because the HarmonyOS target consumes it.",
            "- If the reference project has no HarmonyOS/OHOS target, evaluate generated ohosMain/Harmony actual implementations and ArkTS/ETS app code against source Android behavior plus reference Android/iOS/native actual behavior.",
            "- Use the reference KMP project as a behavior oracle and implementation comparison aid.",
            "- Do not require identical package, module, file, or symbol structure.",
            "- Treat deterministic static matrices as auxiliary evidence, not final truth.",
            "- Penalize sample-only or in-memory stubs when the PRD requires persistent behavior.",
            "- Penalize commonMain divergence or weaker OHOS actual/ArkTS/ETS behavior unless the evidence pack documents an accepted blocker.",
            "- Every score must cite evidence from target files, tests, build artifacts, source, or reference excerpts.",
            "",
            "Required output:",
            "- `evaluation-report.json` following the `expected_ai_report_schema` in the evidence pack.",
            "- `evaluation-summary.md` with concise findings, score breakdown, top gaps, and next fixes.",
            "",
        ])

    def _reference_root_for_task(self, task: TaskExecution, benchmark: Dict[str, Any] | None = None) -> Optional[Path]:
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

    def _ensure_reference_root_for_scoring(self, task: TaskExecution, benchmark: Dict[str, Any] | None = None) -> Optional[Path]:
        """Materialize the paired KMP reference only after migration has finished."""
        reference_repo = ((benchmark or {}).get("reference") or {}).get("repo")
        if not reference_repo:
            return None
        try:
            android_root = Path(task.android_project_path).expanduser().resolve()
        except Exception:
            return None
        reference_root = android_root.parent / "reference"
        if reference_root.exists():
            return reference_root
        reference_root.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", str(reference_repo).strip(), str(reference_root)],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=1800,
        )
        return reference_root

    def _benchmark_source_root(self, android_root: Path, benchmark: Dict[str, Any] | None) -> Path:
        subdir = str(((benchmark or {}).get("source") or {}).get("subdir") or "").strip()
        if not subdir:
            return android_root
        scoped_root = android_root / subdir
        return scoped_root if scoped_root.exists() else android_root

    def _read_first_existing(self, root: Path, rel_paths: List[str]) -> tuple[Optional[str], str]:
        for rel_path in rel_paths:
            path = root / rel_path
            if path.is_file():
                return rel_path, path.read_text(encoding="utf-8", errors="ignore")
        return None, ""

    def _contains_any(self, text: str, needles: List[str]) -> bool:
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
            "feature_capability_partial": "PRD 功能点未完整达成",
            "ui_parity_evidence_missing": "UI 还原证据缺失",
            "ui_code_parity_partial": "UI 代码还原不完整",
            "reference_alignment_missing": "KMP 参考仓对齐证据缺失",
            "reference_alignment_partial": "KMP 参考仓对齐不完整",
            "reference_behavior_partial": "参考实现行为对照未完整达成",
            "common_main_platform_pollution": "commonMain 存在平台污染",
        }
        return f"{labels.get(failure_id, failure_id)} ({failure_id})"

    def _zh_known_difference(self, item: Dict[str, Any]) -> str:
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
        reference_root: Optional[Path],
        target_root: Path,
        benchmark: Dict[str, Any] | None,
    ) -> Dict[str, Any]:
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
        items: List[Dict[str, Any]] = []
        known_differences: List[Dict[str, Any]] = []

        terms = self._scope_terms(benchmark)
        reference_files: List[tuple[str, str]] = []
        for root in search_roots:
            for path in sorted(root.rglob("*.kt")):
                if not path.is_file() or any(part.lower() in {".git", ".gradle", "build"} for part in path.parts):
                    continue
                rel = path.relative_to(reference_root).as_posix()
                text = path.read_text(encoding="utf-8", errors="ignore")
                if self._rel_matches_scope(rel, text, terms, benchmark):
                    reference_files.append((rel, text))
                if len(reference_files) >= 120:
                    break
            if len(reference_files) >= 120:
                break

        target_by_name = self._target_matches_by_name(target_root)
        weight = max(1, round(100 / len(reference_files))) if reference_files else 0
        for ref_rel, ref_text in reference_files:
            matches = target_by_name.get(Path(ref_rel).name, [])
            target_rel = matches[0] if matches else None
            target_text = self._read_rel_text(target_root, target_rel) if target_rel else ""
            signals = self._extract_code_signals(ref_text)
            matched_signals = [signal for signal in signals if signal in target_text]
            if target_rel and (not signals or len(matched_signals) >= max(1, round(len(signals) * 0.5))):
                status = "match"
            elif target_rel:
                status = "different"
            else:
                status = "missing"
            score = weight if status == "match" else 0 if status == "missing" else max(1, weight // 4)
            if status == "different":
                known_differences.append({
                    "id": f"{self._sanitize_id(ref_rel)}_reference_signals_partial",
                    "severity": "medium",
                    "reference_evidence": ref_rel,
                    "target_evidence": target_rel,
                    "impact": "Target has a same-named file, but does not preserve enough source-derived reference signals.",
                })
            items.append({
                "id": self._sanitize_id(ref_rel),
                "weight": weight,
                "score": score,
                "status": status,
                "description": "Reference KMP scoped file should have an aligned target implementation.",
                "reference_evidence": ref_rel,
                "target_evidence": target_rel,
                "matched_signals": matched_signals,
                "missing_signals": [signal for signal in signals if signal not in matched_signals],
            })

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

    def normalize_task_artifacts(self, task: TaskExecution) -> tuple[List[str], str]:
        """Materialize canonical benchmark evidence files under .a2c/kmp-migration."""
        android_root = Path(task.android_project_path).expanduser().resolve()
        target_root = Path(task.target_project_path).expanduser().resolve()
        if not target_root.exists():
            raise FileNotFoundError(f"target project not found: {target_root}")
        prompt_config = self._parse_custom_prompt(task.custom_prompt)
        suite_path = Path(prompt_config.get("benchmark_suite_path") or self._default_suite_path()).expanduser()
        benchmark, _benchmark_path = self._resolve_benchmark(suite_path, prompt_config.get("benchmark_id"))
        reference_root = self._ensure_reference_root_for_scoring(task, benchmark)
        android_root = self._benchmark_source_root(android_root, benchmark)

        a2c_root = self._task_kmp_artifact_root(task, target_root)
        reports_dir = a2c_root / "reports"
        evaluation_dir = a2c_root / "evaluation"
        phase3_dir = a2c_root / "nodes" / "phase3"
        for directory in [reports_dir, evaluation_dir, phase3_dir]:
            directory.mkdir(parents=True, exist_ok=True)

        source_mapping = self._build_source_mapping(android_root, target_root)
        ui_code_parity = self._build_ui_code_parity(android_root, target_root, benchmark)
        functional_code_parity = self._build_functional_code_parity(android_root, target_root, benchmark)
        reference_alignment = self._build_reference_alignment(reference_root, target_root, benchmark)
        feature_capability = self._build_feature_capability_matrix(reference_root, target_root, benchmark)
        build_outputs_by_target = self._collect_build_outputs_by_target(target_root)

        source_mapping_path = a2c_root / "source_to_target_mapping.json"
        ui_code_parity_path = evaluation_dir / "ui_code_parity_matrix.json"
        functional_code_parity_path = evaluation_dir / "functional_code_parity_matrix.json"
        reference_alignment_path = evaluation_dir / "reference_alignment_matrix.json"
        feature_capability_path = evaluation_dir / "feature_capability_matrix.json"
        evidence_pack_path = evaluation_dir / "evidence-pack.json"
        functional_report_path = reports_dir / "functional-parity-report.md"
        fidelity_path = phase3_dir / "fidelity-auditor.md"
        migration_report_path = reports_dir / "migration-report.md"
        ai_review_prompt_path = reports_dir / "ai-review-prompt.md"

        source_mapping_path.write_text(json.dumps(source_mapping, ensure_ascii=False, indent=2), encoding="utf-8")
        ui_code_parity_path.write_text(json.dumps(ui_code_parity, ensure_ascii=False, indent=2), encoding="utf-8")
        functional_code_parity_path.write_text(json.dumps(functional_code_parity, ensure_ascii=False, indent=2), encoding="utf-8")
        reference_alignment_path.write_text(json.dumps(reference_alignment, ensure_ascii=False, indent=2), encoding="utf-8")
        feature_capability_path.write_text(json.dumps(feature_capability, ensure_ascii=False, indent=2), encoding="utf-8")
        evidence_pack = self._build_evidence_pack(
            task=task,
            android_root=android_root,
            reference_root=reference_root,
            target_root=target_root,
            benchmark=benchmark,
            static_evidence={
                "source_to_target_mapping_path": self._display_path(source_mapping_path, target_root),
                "ui_code_parity_path": self._display_path(ui_code_parity_path, target_root),
                "functional_code_parity_path": self._display_path(functional_code_parity_path, target_root),
                "reference_structure_alignment_path": self._display_path(reference_alignment_path, target_root),
                "feature_capability_path": self._display_path(feature_capability_path, target_root),
                "feature_capability_summary": feature_capability.get("summary"),
                "ui_code_parity_summary": ui_code_parity.get("summary"),
                "reference_structure_alignment_summary": reference_alignment.get("summary"),
            },
        )
        evidence_pack_path.write_text(json.dumps(evidence_pack, ensure_ascii=False, indent=2), encoding="utf-8")
        schema_path = Path(__file__).resolve().parent.parent / "benchmarks" / "kmp-migration-bench" / "templates" / "evaluation-report.schema.json"
        ai_review_prompt_path.write_text(
            self._build_ai_review_prompt(
                Path(self._display_path(evidence_pack_path, target_root)),
                schema_path if schema_path.is_file() else None,
            ),
            encoding="utf-8",
        )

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
            f"- 源码到目标映射: `{self._display_path(source_mapping_path, target_root)}`",
            f"- UI 代码还原矩阵: `{self._display_path(ui_code_parity_path, target_root)}`",
            f"- 功能代码还原矩阵: `{self._display_path(functional_code_parity_path, target_root)}`",
            f"- KMP 参考仓对齐矩阵: `{self._display_path(reference_alignment_path, target_root)}`",
            f"- PRD 功能点能力矩阵: `{self._display_path(feature_capability_path, target_root)}`",
            f"- AI 评审证据包: `{self._display_path(evidence_pack_path, target_root)}`",
            f"- AI 评审提示: `{self._display_path(ai_review_prompt_path, target_root)}`",
            f"- 目标 Kotlin 文件数: `{len(target_files)}`",
            f"- Android 产物数: `{len(build_outputs_by_target.get('android') or [])}`",
            f"- HarmonyOS 产物数: `{len(build_outputs_by_target.get('harmonyos') or [])}`",
            f"- ohosArm64 产物数: `{len(build_outputs_by_target.get('ohosArm64') or [])}`",
            f"- UI 代码还原状态: `{self._zh_status(ui_code_parity['summary']['status'])}`",
            f"- 功能得分: `{functional_code_parity['summary']['score']}`",
            f"- 功能状态: `{self._zh_status(functional_code_parity['summary']['status'])}`",
            f"- PRD 功能点得分: `{feature_capability['summary']['score']}`",
            f"- PRD 功能点状态: `{self._zh_status(feature_capability['summary']['status'])}`",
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
            f"- 矩阵文件: `{self._display_path(functional_code_parity_path, target_root)}`",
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
            f"- UI 代码还原矩阵: `{self._display_path(ui_code_parity_path, target_root)}`",
            f"- 匹配项: `{ui_code_parity['summary']['matched']}/{ui_code_parity['summary']['items']}`",
            f"- 已知差异数: `{ui_code_parity['summary']['known_differences']}`",
            f"- 结论: `{'部分还原 (FIDELITY_PARTIAL)' if ui_code_parity['summary']['status'] == 'partial' else '通过 (FIDELITY_PASS)'}`",
            "",
        ])
        fidelity_path.write_text(fidelity_report, encoding="utf-8")

        logs = [
            f"Migration report: {self._display_path(migration_report_path, target_root)}",
            f"Source mapping: {self._display_path(source_mapping_path, target_root)}",
            f"UI code parity: {self._display_path(ui_code_parity_path, target_root)}",
            f"Functional code parity: {self._display_path(functional_code_parity_path, target_root)}",
            f"Reference alignment: {self._display_path(reference_alignment_path, target_root)}",
            f"Feature capability: {self._display_path(feature_capability_path, target_root)}",
            f"Evidence pack: {self._display_path(evidence_pack_path, target_root)}",
            f"AI review prompt: {self._display_path(ai_review_prompt_path, target_root)}",
            f"Functional parity report: {self._display_path(functional_report_path, target_root)}",
            f"Fidelity auditor report: {self._display_path(fidelity_path, target_root)}",
            f"Source mappings: {source_mapping['summary']['mapped']} mapped, {source_mapping['summary']['missing']} missing",
            f"UI code parity: {ui_code_parity['summary']['status']}",
            f"Functional score: {functional_code_parity['summary']['score']} ({functional_code_parity['summary']['status']})",
            f"Feature capability score: {feature_capability['summary']['score']} ({feature_capability['summary']['status']})",
            f"Reference alignment score: {reference_alignment['summary']['score']} ({reference_alignment['summary']['status']})",
        ]
        return logs, str(a2c_root)

    def _required_targets(self, suite: Dict[str, Any] | None, benchmark: Dict[str, Any] | None) -> List[str]:
        required: set[str] = set()
        for source in [
            ((suite or {}).get("default_target_template") or {}).get("targets") or {},
            (benchmark or {}).get("targets") or {},
        ]:
            for target, mode in source.items():
                if mode == "required":
                    required.add(str(target))
        return sorted(required)

    def _find_evidence_file(
        self,
        target_root: Path,
        names: set[str],
        preferred_roots: Optional[List[Path]] = None,
    ) -> Optional[str]:
        ignored = {".git", ".gradle", ".idea", ".kotlin", "node_modules", "oh_modules"}
        roots = [root for root in (preferred_roots or []) if root.exists()]
        if target_root.exists():
            roots.append(target_root)
        seen: set[str] = set()
        for root in roots:
            for path in sorted(root.rglob("*")):
                key = str(path)
                if key in seen:
                    continue
                seen.add(key)
                if any(part.lower() in ignored for part in path.parts):
                    continue
                if path.is_file() and path.name in names:
                    return self._display_path(path, target_root)
        return None

    def _has_ui_evidence(self, target_root: Path, preferred_roots: Optional[List[Path]] = None) -> tuple[bool, List[str]]:
        evidence = []
        matrix = self._find_evidence_file(target_root, {
            "ui_parity_matrix.json",
            "ui_code_parity_matrix.json",
            "fidelity-auditor.md",
        }, preferred_roots)
        if matrix:
            evidence.append(matrix)
        roots = [root for root in (preferred_roots or []) if root.exists()]
        if target_root.exists():
            roots.append(target_root)
        seen: set[str] = set()
        for root in roots:
            for path in sorted(root.rglob("*")):
                key = str(path)
                if key in seen:
                    continue
                seen.add(key)
                if len(evidence) >= 20:
                    break
                if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    rel = self._display_path(path, target_root)
                    rel_lower = rel.lower()
                    if "/build/" in f"/{rel_lower}" or "/res/mipmap" in f"/{rel_lower}":
                        continue
                    if any(key in rel_lower for key in ["screenshot", "screenshots", "visual", "ui_parity", "parity", ".a2c"]):
                        evidence.append(rel)
        return bool(evidence), evidence

    def _ui_code_parity_status(self, target_root: Path, preferred_roots: Optional[List[Path]] = None) -> tuple[Optional[str], int, Optional[str]]:
        rel = self._find_evidence_file(target_root, {"ui_code_parity_matrix.json"}, preferred_roots)
        if not rel:
            return None, 0, None
        path = self._path_from_display(rel, target_root)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return "unreadable", 0, rel
        summary = data.get("summary") or {}
        known_differences = data.get("known_differences") or []
        status = str(summary.get("status") or "").strip() or None
        return status, len(known_differences), rel

    def _functional_code_parity(self, target_root: Path, preferred_roots: Optional[List[Path]] = None) -> tuple[Optional[int], Optional[str], int, Optional[str]]:
        rel = self._find_evidence_file(target_root, {"functional_code_parity_matrix.json"}, preferred_roots)
        if not rel:
            return None, None, 0, None
        path = self._path_from_display(rel, target_root)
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

    def _reference_alignment(self, target_root: Path, preferred_roots: Optional[List[Path]] = None) -> tuple[Optional[int], Optional[str], int, Optional[str]]:
        rel = self._find_evidence_file(target_root, {"reference_alignment_matrix.json"}, preferred_roots)
        if not rel:
            return None, None, 0, None
        path = self._path_from_display(rel, target_root)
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

    def _feature_capability(self, target_root: Path, preferred_roots: Optional[List[Path]] = None) -> tuple[Optional[int], Optional[str], int, Optional[str]]:
        rel = self._find_evidence_file(target_root, {"feature_capability_matrix.json"}, preferred_roots)
        if not rel:
            return None, None, 0, None
        path = self._path_from_display(rel, target_root)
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

    def _ui_evidence_required(self, benchmark: Dict[str, Any] | None) -> bool:
        if not benchmark:
            return False
        ui_weight = (((benchmark.get("evaluation") or {}).get("weights") or {}).get("ui_parity") or 0)
        hard_gates = set(benchmark.get("hard_gates") or [])
        return ui_weight > 0 or "visual_evidence_for_ui_states" in hard_gates

    def _has_functional_evidence(self, target_root: Path, preferred_roots: Optional[List[Path]] = None) -> tuple[bool, Optional[str]]:
        evidence = self._find_evidence_file(target_root, {
            "functional_code_parity_matrix.json",
            "feature_capability_matrix.json",
            "functional-parity-report.md",
            "functional_parity_matrix.json",
            "logic_behavior_contract.json",
            "target_build_matrix.json",
            "test-results.json",
            "summary.json",
        }, preferred_roots)
        if evidence:
            return True, evidence
        if target_root.exists():
            for path in sorted(target_root.rglob("TEST-*.xml")):
                rel = path.relative_to(target_root).as_posix()
                if "/build/test-results/" in f"/{rel}":
                    return True, rel
        return evidence is not None, evidence

    def _scan_common_main_platform_pollution(self, target_root: Path) -> List[str]:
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
        findings: List[str] = []
        for root in common_roots:
            if not root.exists():
                continue
            for path in sorted(root.rglob("*.kt")):
                text = path.read_text(encoding="utf-8", errors="ignore")
                code_text = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
                code_text = re.sub(r'"""[\s\S]*?"""', '""""""', code_text)
                if regex.search(code_text):
                    findings.append(path.relative_to(target_root).as_posix())
                    if len(findings) >= 50:
                        return findings
        return findings

    def _score(self, checks: Dict[str, Any]) -> tuple[int, str, List[str]]:
        score = 100
        failures: List[str] = []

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
        functional_status = checks.get("feature_capability_status") or checks.get("functional_code_parity_status")
        if functional_status in {"partial", "different", "missing", "unreadable", "fail"}:
            score = min(score - 15, 84)
            failures.append("feature_capability_partial" if checks.get("feature_capability_status") else "functional_code_parity_partial")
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
            failures.append("reference_behavior_partial" if checks.get("feature_capability_status") else "reference_alignment_partial")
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

    def score_task(self, task: TaskExecution) -> tuple[Dict[str, Any], str]:
        prompt_config = self._parse_custom_prompt(task.custom_prompt)
        suite_path = Path(prompt_config.get("benchmark_suite_path") or self._default_suite_path()).expanduser()
        benchmark_id = prompt_config.get("benchmark_id")

        suite: Dict[str, Any] | None = None
        suite_error: Optional[str] = None
        if suite_path.is_file():
            try:
                suite = self._load_yaml(suite_path)
            except Exception as exc:
                suite_error = f"{type(exc).__name__}: {exc}"
        else:
            suite_error = f"suite file not found: {suite_path}"

        benchmark, benchmark_path = self._resolve_benchmark(suite_path, benchmark_id)
        target_root = Path(task.target_project_path).expanduser().resolve()
        artifact_root = self._task_kmp_artifact_root(task, target_root)
        preferred_artifact_roots = [artifact_root] if artifact_root.exists() else []

        migration_report_found, migration_report_path = self._exists_task_artifact_any(task, target_root, [
            ".a2c/kmp-migration/reports/migration-report.md",
            ".a2c/kmp-migration/migration-report.md",
            "migration_report.md",
        ])
        source_mapping_found, source_mapping_path = self._exists_task_artifact_any(task, target_root, [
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
        ui_evidence_found, ui_evidence_paths = self._has_ui_evidence(target_root, preferred_artifact_roots)
        ui_code_parity_status, ui_code_parity_known_differences, ui_code_parity_path = self._ui_code_parity_status(target_root, preferred_artifact_roots)
        functional_score, functional_code_parity_status, functional_code_parity_known_differences, functional_code_parity_path = self._functional_code_parity(target_root, preferred_artifact_roots)
        reference_alignment_score, reference_alignment_status, reference_alignment_known_differences, reference_alignment_path = self._reference_alignment(target_root, preferred_artifact_roots)
        feature_capability_score, feature_capability_status, feature_capability_known_differences, feature_capability_path = self._feature_capability(target_root, preferred_artifact_roots)
        effective_functional_score = feature_capability_score if feature_capability_score is not None else functional_score
        effective_functional_status = feature_capability_status or functional_code_parity_status
        functional_report_path = self._find_evidence_file(target_root, {"functional-parity-report.md"}, preferred_artifact_roots)
        evidence_pack_path = self._find_evidence_file(target_root, {"evidence-pack.json"}, preferred_artifact_roots)
        ai_review_prompt_path = self._find_evidence_file(target_root, {"ai-review-prompt.md"}, preferred_artifact_roots)
        functional_evidence_found, functional_evidence_path = self._has_functional_evidence(target_root, preferred_artifact_roots)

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
            "functional_score": effective_functional_score,
            "functional_code_parity_score": functional_score,
            "functional_code_parity_status": functional_code_parity_status,
            "functional_code_parity_known_differences": functional_code_parity_known_differences,
            "functional_code_parity_path": functional_code_parity_path,
            "feature_capability_score": feature_capability_score,
            "feature_capability_status": feature_capability_status,
            "feature_capability_known_differences": feature_capability_known_differences,
            "feature_capability_path": feature_capability_path,
            "functional_report_path": functional_report_path,
            "evidence_pack_path": evidence_pack_path,
            "ai_review_prompt_path": ai_review_prompt_path,
            "reference_required": bool((benchmark or {}).get("reference", {}).get("repo")),
            "reference_alignment_score": feature_capability_score if feature_capability_score is not None else reference_alignment_score,
            "reference_alignment_status": feature_capability_status or reference_alignment_status,
            "reference_structure_alignment_score": reference_alignment_score,
            "reference_structure_alignment_status": reference_alignment_status,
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
            "scoring_mode": "static_fallback",
            "preferred_scoring_mode": "ai_semantic_prd_reference_review",
            "note": "Static fallback score is auxiliary. Preferred final evaluation should be generated by AI from evidence-pack.json and validated against the report schema.",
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
                "functional": effective_functional_score,
                "reference_behavior": feature_capability_score,
                "reference_structure_alignment": reference_alignment_score,
                "ui_code": 100 if ui_code_parity_status == "match" else 80 if ui_code_parity_status == "partial" else None,
                "target_outputs": 100 if not missing_required_targets else 0,
                "build_outputs": 100 if build_outputs else 0,
            },
            "checks": checks,
            "artifacts": {
                "evidence_pack": evidence_pack_path or "",
                "ai_review_prompt": ai_review_prompt_path or "",
                "static_evaluation_report": "test_pipeline_outputs/{}/benchmark_score/evaluation-report.json".format(task.id),
            },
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

    def _summary_markdown(self, report: Dict[str, Any]) -> str:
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
            f"- 评分模式: `{report.get('scoring_mode')}`",
            f"- 推荐评分模式: `{report.get('preferred_scoring_mode')}`",
            f"- 总状态: `{self._zh_status(report.get('status'))}`",
            f"- 总分: `{report.get('score')}`",
            f"- 功能得分: `{dimension_scores.get('functional') if dimension_scores.get('functional') is not None else '缺失'}`",
            f"- 参考行为功能点得分: `{dimension_scores.get('reference_behavior') if dimension_scores.get('reference_behavior') is not None else '缺失'}`",
            f"- 参考结构辅助得分: `{dimension_scores.get('reference_structure_alignment') if dimension_scores.get('reference_structure_alignment') is not None else '缺失'}`",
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
            f"- PRD 功能点矩阵: `{checks.get('feature_capability_path') or '缺失'}`",
            f"- AI 评审证据包: `{checks.get('evidence_pack_path') or '缺失'}`",
            f"- AI 评审提示: `{checks.get('ai_review_prompt_path') or '缺失'}`",
            f"- PRD 功能点状态: `{self._zh_status(checks.get('feature_capability_status') or 'not_applicable')}`",
            f"- 旧版功能代码结构状态: `{self._zh_status(checks.get('functional_code_parity_status') or 'not_applicable')}`",
            f"- 旧版功能代码结构差异数: `{checks.get('functional_code_parity_known_differences') or 0}`",
            f"- KMP 参考结构矩阵: `{checks.get('reference_alignment_path') or '缺失'}`",
            f"- KMP 参考结构状态: `{self._zh_status(checks.get('reference_structure_alignment_status') or 'not_applicable')}`",
            f"- KMP 参考仓已知差异数: `{checks.get('reference_alignment_known_differences') or 0}`",
            f"- UI 还原证据: `{', '.join(checks.get('ui_evidence_paths') or []) or '缺失'}`",
            f"- UI 代码还原状态: `{self._zh_status(checks.get('ui_code_parity_status') or 'not_applicable')}`",
            f"- UI 代码已知差异数: `{checks.get('ui_code_parity_known_differences') or 0}`",
            f"- commonMain 平台污染发现数: `{len(pollution)}`",
            "",
        ])

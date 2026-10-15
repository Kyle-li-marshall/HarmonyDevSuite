"""Freeze experiment inputs without building indexes or contacting a model."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

from .backends.codesearch_patches import runtime_identity
from .contracts.cases import normalize_cases
from .indexing.builder import toolchain
from .telemetry import utc_now
from .util import AgentError, atomic_json, digest, file_hash, file_lock, read_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def effective_config(config):
    return json.loads(json.dumps(asdict(config), default=str))


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode:
        raise AgentError("experiment_source_invalid", "Cannot inspect source Git state")
    return result.stdout


def source_state(config):
    # Require a committed source baseline; dirty source cannot be frozen by commit alone.
    if git(config.repo_path, "status", "--porcelain=v1", "--untracked-files=all"):
        raise AgentError(
            "experiment_source_dirty", "Commit or remove source changes before freezing"
        )
    submodules = git(config.repo_path, "submodule", "status", "--recursive").splitlines()
    if any(line.startswith(("+", "U")) for line in submodules):
        raise AgentError("experiment_source_dirty", "Submodules must match their recorded commits")
    return {
        "path": str(config.repo_path),
        "commit": git(config.repo_path, "rev-parse", "HEAD").strip(),
        "submodules": submodules,
        "uninitialized_submodules": sum(line.startswith("-") for line in submodules),
        "working_tree": "clean",
    }


def runtime_versions():
    result = {
        "python": platform.python_version(),
        "python_executable": str(Path(os.sys.executable).resolve()),
    }
    for name in ("node", "git", "uv", "claude"):
        executable = shutil.which(name)
        if executable:
            output = subprocess.run(
                [executable, "--version"], capture_output=True, text=True, timeout=30
            )
            if output.returncode:
                raise AgentError("experiment_tool_unavailable", f"Cannot read {name} version")
            result[name] = {
                "path": str(Path(executable).resolve()),
                "version": output.stdout.strip(),
            }
        else:
            result[name] = None
    return result


def tracked_files(spec):
    lock_root = next(
        (root for root in (PROJECT_ROOT, *PROJECT_ROOT.parents) if (root / "uv.lock").is_file()),
        PROJECT_ROOT,
    )
    paths = {
        Path(spec["cases_file"]).resolve(),
        lock_root / "uv.lock",
        lock_root / "pyproject.toml",
        PROJECT_ROOT / "pyproject.toml",
    }
    for value in spec.get("tracked_paths", []):
        path = Path(value).resolve()
        if path.is_dir():
            paths.update(
                item
                for item in path.rglob("*")
                if item.is_file()
                and "__pycache__" not in item.parts
                and item.suffix in (".md", ".py", ".json")
            )
        else:
            paths.add(path)
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise AgentError("experiment_input_missing", "Frozen inputs are missing", paths=missing)
    return {str(path): file_hash(path) for path in sorted(paths)}


def load_lock(config):
    if not config.metrics_enabled or not config.experiment_lock:
        raise AgentError(
            "experiment_not_configured", "Set metrics_enabled, experiment_id and experiment_lock"
        )
    if not config.experiment_lock.is_file():
        raise AgentError("experiment_not_frozen", "Run benchmark freeze before this experiment")
    lock = read_json(config.experiment_lock)
    checksum = lock.pop("digest", None)
    if checksum != digest(lock) or lock.get("schema") != "lrta.experiment/v1":
        raise AgentError("experiment_lock_changed", "Experiment lock is invalid")
    lock["digest"] = checksum
    return lock


def freeze(config, spec_path):
    if not config.metrics_enabled or not config.experiment_lock:
        raise AgentError(
            "experiment_not_configured", "Configure a separate experiment runtime and lock"
        )
    with file_lock(config.experiment_lock.with_suffix(".lock")):
        if config.experiment_lock.exists():
            raise AgentError(
                "experiment_exists", "Do not overwrite a baseline; use a new experiment"
            )
        if config.runtime_dir.exists() and any(config.runtime_dir.iterdir()):
            raise AgentError(
                "experiment_runtime_not_empty", "A new experiment requires an empty runtime"
            )
        spec = read_json(spec_path)
        if spec.get("experiment_id") != config.experiment_id:
            raise AgentError("experiment_id_mismatch", "Specification and config IDs differ")
        for name in ("model", "provider", "cases_file"):
            if not isinstance(spec.get(name), str) or not spec[name]:
                raise AgentError("invalid_experiment_spec", f"Specify {name}")
        cases = normalize_cases(read_json(Path(spec["cases_file"])))
        identity = runtime_identity(config.codesearch_command)
        if config.retrieval_backend == "codesearch" and not identity:
            raise AgentError(
                "experiment_tool_unavailable", "Use the reviewed local CodeSearch runtime"
            )
        lock = {
            "schema": "lrta.experiment/v1",
            "created_at": utc_now(),
            "experiment_id": config.experiment_id,
            "spec_path": str(spec_path.resolve()),
            "spec_sha256": file_hash(spec_path),
            "conditions": spec,
            "config": effective_config(config),
            "source": source_state(config),
            "case_ids": [case["id"] for case in cases],
            "files": tracked_files(spec),
            "toolchain": toolchain(),
            "codesearch": identity,
            "runtimes": runtime_versions(),
            "host": {
                "system": platform.platform(),
                "cpu_count": os.cpu_count(),
                "machine": platform.machine(),
                "cpu_affinity": sorted(os.sched_getaffinity(0)),
                "physical_memory_bytes": os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"),
            },
        }
        lock["digest"] = digest(lock)
        atomic_json(config.experiment_lock, lock)
    return {
        "ok": True,
        "baseline": str(config.experiment_lock),
        "digest": lock["digest"],
        "cases": len(cases),
        "source": lock["source"],
        "experiment_started": False,
    }


def verify(config, *, source=True):
    lock = load_lock(config)
    changes = []
    for name, observed in (
        ("config", effective_config(config)),
        ("toolchain", toolchain()),
        ("codesearch", runtime_identity(config.codesearch_command)),
    ):
        if lock[name] != observed:
            changes.append(name)
    if tracked_files(lock["conditions"]) != lock["files"]:
        changes.append("tracked_file_set")
    inputs = {**lock["files"], lock["spec_path"]: lock["spec_sha256"]}
    for path, checksum in inputs.items():
        if not Path(path).is_file() or file_hash(Path(path)) != checksum:
            changes.append(path)
    if source:
        if lock["source"] != source_state(config):
            changes.append("source")
        if lock["runtimes"] != runtime_versions():
            changes.append("runtimes")
    if changes:
        raise AgentError(
            "experiment_drift", "Experiment conditions changed; use a new baseline", changed=changes
        )
    return {
        "ok": True,
        "experiment_id": config.experiment_id,
        "digest": lock["digest"],
        "verification": "inputs_source_and_runtimes" if source else "inputs_and_implementation",
        "source_commit": lock["source"]["commit"],
        "cases": len(lock["case_ids"]),
    }


def validate_model_scope(config, case_id, model=None):
    if not config.experiment_lock:
        return
    lock = load_lock(config)
    if case_id not in (*lock["case_ids"], "shared"):
        raise AgentError("experiment_case_mismatch", "Case ID is outside the frozen dataset")
    if model is not None and model != lock["conditions"]["model"]:
        raise AgentError(
            "experiment_model_mismatch", "Reported model differs from the frozen model"
        )

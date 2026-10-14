"""Load the real A2H source-locator Skill and adapt manual cases to LRTA.

Code validates provenance and citations. The host model performs anchoring and
binding judgments; A2H's unchanged ledger writer persists the inferred anchors.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import time
import uuid
from pathlib import Path

from ..config import host_options
from ..contracts.cases import normalize_cases
from ..evidence import service
from ..evidence.contracts import REQUEST, validate
from ..evidence.coverage import validate_checks
from ..stage_runner import run_stage
from ..telemetry import labels, span, utc_now
from ..util import AgentError, atomic_json, atomic_text, digest, file_hash, file_lock, read_json
from . import a2h_bundle, a2h_context, a2h_decisions
from .a2h_contract import ADVANCE, BINDINGS, FINISH

NATIVE_SKILL = "lrta-a2h:source-locator"
ADAPTER_SKILL = "lrta-a2h:a2h-case-binding"


def binding_path(config, task_id):
    service.task_path(config, task_id)  # Use the same identifier rules as evidence tasks.
    return config.runtime_dir / "a2h" / task_id


def prepare(
    config,
    config_path,
    cases_path,
    case_id,
    task_id,
    a2h_root=None,
    *,
    allow_partial=False,
    reuse_task=None,
):
    if type(allow_partial) is not bool:
        raise AgentError("invalid_argument", "allow_partial must be boolean")
    cases = [case for case in normalize_cases(read_json(cases_path)) if case["id"] == case_id]
    if len(cases) != 1:
        raise AgentError("case_selection_required", "Select one existing case with --case")
    case = cases[0]
    request = a2h_decisions.request_for_case(case)
    validate(REQUEST, request)
    upstream = a2h_bundle.verify_bundle()
    if a2h_root:
        for name, checksum in upstream["files"].items():
            source = a2h_root.resolve() / ".claude" / name
            if not source.is_file() or file_hash(source) != checksum:
                raise AgentError(
                    "a2h_upstream_mismatch",
                    "Upstream differs from pinned bundle; explicitly refresh scripts/vendor_a2h.py",
                    path=name,
                )
    origin = a2h_bundle.BUNDLE / "skills/source-locator"
    root = binding_path(config, task_id)
    if root.exists() or service.task_path(config, task_id).exists():
        raise AgentError("task_exists", "Use a new task ID; existing binding runs are retained")
    reused, prior = None, None
    if reuse_task:
        previous, _ = load_run(config, reuse_task)
        with file_lock(previous / "run.lock"), service.Task(config, reuse_task) as task:
            task.assert_policy()
            if digest(task.request) != digest(request):
                raise AgentError("a2h_case_mismatch", "Reuse requires the same original case")
            reused = (
                {
                    "schema": "lrta.evidence-package/v1",
                    "snapshot": task.meta["snapshot"],
                    "repo_id": task.meta["repo_id"],
                    "input_digest": task.meta["input_digest"],
                },
                list(task.evidence().values()),
            )
            if (previous / "decisions.json").exists():
                prior = a2h_decisions.load_state(previous)
    root.mkdir(parents=True)
    if reused is not None:
        atomic_json(root / "reuse-sources/evidence_package.json", reused[0])
        atomic_json(root / "reuse-sources/source_evidence.json", reused[1])
    if prior is not None:
        atomic_json(root / "prior-decisions.json", {"reference_only": True, "decisions": prior})
    plugin = a2h_bundle.plugin(root)
    protocol = plugin / "skills/a2h-case-binding/references/evidence_contract.md"
    atomic_json(root / "case.json", case)
    atomic_json(root / "request.json", request)
    atomic_json(root / "bindings.schema.json", BINDINGS)
    atomic_json(root / "advance.schema.json", ADVANCE)
    atomic_json(root / "finish.schema.json", FINISH)
    policy = {
        "require_complete": not allow_partial,
        "binding_scope": "conditional_source_binding",
        "environment_verification": "not_run",
    }
    atomic_json(root / "completion-policy.json", policy)
    atomic_json(
        root / "feature_scope.json",
        {
            "schema": "lrta.manual-feature-scope/v1",
            "input_kind": "manual_test_points",
            "official_stage1_catalog": False,
            "features": [
                {
                    "test_point_id": point["id"],
                    "leaf_path": " > ".join((case["domain"], case_id, point["id"])),
                    "description": point["description"],
                    "expected": point["expected"],
                }
                for point in case["test_points"]
            ],
        },
    )
    cli = shlex.join(
        [sys.executable, "-m", "large_repo_test_agent", "--config", str(config_path.resolve())]
    )
    mode = (
        "This session uses the LRTA manual-case adapter for A2H source-locator. "
        "Invoke both Skills named in the manifest through the Skill tool. "
        "Apply source-locator's source interpretation, anchor schema, confidence and isolation rules. "
        "The adapter supplies manual test points instead of black-box traversal leaves, "
        "and LRTA supplies indexed search, local graphs and persisted source windows. "
        "For this mode, replace native full-repository index/check-deps, traversal, scroll hints, "
        "subagent dispatch and sweep orchestration with the adapter workflow. "
        "Native call_graph.json, layout_manifest.json and adapter_registry.json are not prerequisites; "
        "obtain relevant source structure and resources through LRTA context, search and local graphs. "
        "Process this whole case in this session. Other cases have independent sessions. "
        "Initial indexed retrieval is already prepared, without marking the task complete. "
        "Use the manifest CLI a2h context command for overview, requirements, individual source "
        "windows, navigation and schemas. Follow its revision/offset/digest continuation. "
        "Do not Read whole context/catalog/schema files or write scripts to parse those files. "
        "Declare all original requirements, classify prerequisite assumptions, and lock the coverage plan "
        "with a2h advance lock_plan=true before finishing. Source assertions require cited implementation; "
        "environment assumptions may only describe prerequisites with owner and verification instructions. "
        "A source binding is conditional on those assumptions; runtime verification is not performed. "
        "Completion dependencies must be acyclic; use shared citations rather than reciprocal dependencies. "
        "Use a2h advance for incremental decisions and per-requirement batch exploration, "
        "including every final change; a2h finish only validates the stable revision. "
        "Persist supported assertions immediately, together with any targeted gap requests. "
        "Do not defer all judgments until exploration ends. Inspect changes and unresolved "
        "requirements; reuse established evidence unless the actual claim or prerequisites changed. "
        "Handle needs_recheck using the retained citations and anchors. "
        "Strict completion is enforced by the protected policy; allow_partial cannot override it. "
        "If a session ends with gaps, the controller continues this case from current.json. "
        "Reuse each source-backed claim for retrieval feedback and binding; "
        "do not add a separate mandatory source_review or final_review model pass. "
        "The program writes the binding draft; the controller invokes the original native ledger commands. "
        "Keep every unresolved part explicit; never shorten the work by marking incomplete points complete."
    )
    atomic_text(root / "mode.txt", mode + "\n")
    atomic_text(
        root / "prompt.md",
        f"Invoke {ADAPTER_SKILL} through the Skill tool. The manifest is {root / 'manifest.json'}.\n"
        f"Invoke {NATIVE_SKILL} through the Skill tool before source anchoring.\n"
        f"Use {cli} a2h context {task_id} --section overview, then case and requirements.\n"
        "Initial retrieval is ready. Bind from persisted sources; request further retrieval only "
        "for explicit gaps. Page context with the returned continuation; avoid whole-file Read.\n"
        "Submit decision deltas and batch exploration via a2h advance; submit a2h finish when done.\n"
        "The controller will validate citations and persist the anchors using the original A2H entrypoint.\n",
    )
    protected = {
        str(path.relative_to(root)): file_hash(path) for path in root.rglob("*") if path.is_file()
    }
    manifest = {
        "schema": "lrta.a2h-adapter/v1",
        "task_id": task_id,
        "case_id": case_id,
        "source_root": str(config.repo_path),
        "app_name": config.name,
        "skills_root": str(plugin / "skills"),
        "output_dir": str(root),
        "runtime_dir": str(config.runtime_dir),
        "config_path": str(config_path.resolve()),
        "config_sha256": file_hash(config_path),
        "a2h_root": str(a2h_root.resolve()) if a2h_root else None,
        "upstream_commit": upstream["upstream_commit"],
        "native_skill_origin": str(origin),
        "native_skill": NATIVE_SKILL,
        "adapter_skill": ADAPTER_SKILL,
        "binding_protocol": a2h_decisions.PROTOCOL,
        "context_interface": a2h_context.INTERFACE,
        "completion_policy": policy,
        "reuse_task": reuse_task,
        "reuse_export": str(root / "reuse-sources") if reused is not None else None,
        "prior_decisions": str(root / "prior-decisions.json") if prior is not None else None,
        "source_material_mode": "revalidated_prior_task" if reuse_task else "fresh_retrieval",
        "evidence_protocol": str(protocol),
        "execution_cwd": str(root),
        "cli": cli,
        "created_at": utc_now(),
        "protected_files": protected,
    }
    atomic_json(root / "manifest.json", manifest)
    return {
        "task_id": task_id,
        "case_id": case_id,
        "path": str(root),
        "native_skill": NATIVE_SKILL,
        "adapter_skill": ADAPTER_SKILL,
        "model_started": False,
    }


def load_run(config, task_id):
    root = binding_path(config, task_id)
    manifest = read_json(root / "manifest.json")
    if (
        manifest.get("schema") != "lrta.a2h-adapter/v1"
        or manifest["task_id"] != task_id
        or manifest["runtime_dir"] != str(config.runtime_dir)
        or manifest["source_root"] != str(config.repo_path)
    ):
        raise AgentError("a2h_run_mismatch", "Binding run belongs to another configuration")
    if file_hash(Path(manifest["config_path"])) != manifest["config_sha256"]:
        raise AgentError("a2h_inputs_changed", "Configuration changed; prepare a new run")
    for name, expected in manifest["protected_files"].items():
        path = root / name
        if not path.is_file() or file_hash(path) != expected:
            raise AgentError(
                "a2h_inputs_changed", "Prepared Skill or input changed", path=str(path)
            )
    return root, manifest


def retrieve(config, task_id):
    """Prepare initial material explicitly, leaving the evidence task open for gap retrieval."""
    root, _ = load_run(config, task_id)
    with file_lock(root / "run.lock"):
        return _retrieve(config, task_id, root)


def _retrieve(config, task_id, root):
    path = root / "retrieval.json"
    previous = read_json(path) if path.exists() else None
    if previous and previous["status"] == "ready":
        with service.Task(config, task_id) as task:
            task.assert_policy()
        return {**previous, "already_prepared": True}
    if not previous and (
        (root / "decisions.json").exists() or service.task_path(config, task_id).exists()
    ):
        raise AgentError(
            "task_exists", "Initial material already exists without preparation timing"
        )
    started, started_at = time.monotonic(), utc_now()
    elapsed_before = previous.get("initial_retrieval_seconds", 0) if previous else 0
    timing_complete = not previous or (
        previous["status"] != "preparing" and previous.get("timing_complete", True)
    )
    atomic_json(
        path,
        {
            "schema": "lrta.a2h-retrieval/v1",
            "task_id": task_id,
            "status": "preparing",
            "started_at": started_at,
            "initial_retrieval_seconds": elapsed_before,
            "timing_complete": timing_complete,
        },
    )
    try:
        with labels(task_id=task_id), span(config, "a2h.initial_retrieval"):
            result = a2h_decisions.bootstrap(config, task_id)
    except BaseException as exc:
        atomic_json(
            path,
            {
                **read_json(path),
                "status": "failed",
                "ended_at": utc_now(),
                "initial_retrieval_seconds": elapsed_before + round(time.monotonic() - started, 6),
                "error_code": getattr(exc, "code", type(exc).__name__),
            },
        )
        raise
    elapsed = round(time.monotonic() - started, 6)
    record = {
        "schema": "lrta.a2h-retrieval/v1",
        "task_id": task_id,
        "status": "ready",
        "model_started": False,
        "snapshot": result["snapshot"],
        "initial_revision": result["revision"],
        "started_at": started_at,
        "ended_at": utc_now(),
        "initial_retrieval_seconds": round(elapsed_before + elapsed, 6),
        "preparation_attempt_seconds": elapsed,
        "timing_complete": timing_complete,
    }
    atomic_json(path, record)
    return {**record, "already_prepared": False}


def session_proof(path, *, permission_mode="default"):
    """Require actual successful Skill tool calls, not names in model prose."""
    init = None
    calls, successful = {}, set()
    result_ok = False
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise AgentError("a2h_invalid_session", "Incomplete model session log") from exc
            if row.get("type") == "system" and row.get("subtype") == "init":
                init = row
            if row.get("type") == "result":
                result_ok = row.get("subtype") == "success" and not row.get("is_error", False)
            content = row.get("message", {}).get("content", [])
            if not isinstance(content, list):
                continue
            for item in content:
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "tool_use" and item.get("name") == "Skill":
                    calls[item["id"]] = item.get("input", {}).get("skill")
                if item.get("type") == "tool_result" and not item.get("is_error", False):
                    skill = calls.get(item.get("tool_use_id"))
                    if skill:
                        successful.add(skill)
    required = {NATIVE_SKILL, ADAPTER_SKILL}
    if not init or init.get("permissionMode") != permission_mode:
        raise AgentError(
            "a2h_permissions", "Binding session permission mode differs from the request"
        )
    if not required.issubset(set(init.get("slash_commands", []))) or not required.issubset(
        successful
    ):
        raise AgentError(
            "a2h_skill_not_invoked", "Both adapter and native A2H Skills must be loaded and invoked"
        )
    if not result_ok:
        raise AgentError("a2h_session_failed", "Model session did not finish successfully")
    proof = {
        "permission_mode": init["permissionMode"],
        "skills_invoked": sorted(successful & required),
    }
    return proof


def validate_bindings(config, task_id, document):
    root, manifest = load_run(config, task_id)
    validate(BINDINGS, document)
    case = read_json(root / "case.json")
    with service.Task(config, task_id) as task:
        task.assert_policy()
        if digest(task.request) != digest(read_json(root / "request.json")):
            raise AgentError("a2h_case_mismatch", "Evidence task has a different request")
        if (document["task_id"], document["case_id"], document["snapshot"]) != (
            task_id,
            manifest["case_id"],
            task.meta["snapshot"],
        ):
            raise AgentError("a2h_case_mismatch", "Binding task, case or snapshot differs")
        if task.state["status"] != "completed":
            raise AgentError(
                "a2h_task_unfinished", "Finish the LRTA task, preserving any partial findings"
            )
        evidence = task.evidence()
        requirements = {item["id"]: item for item in task.requirements()}
    points = {point["id"]: point for point in case["test_points"]}
    ids = [item["test_point_id"] for item in document["bindings"]]
    if len(ids) != len(set(ids)) or set(ids) != set(points):
        raise AgentError("a2h_point_coverage", "Bind every original test point exactly once")
    scope = {
        item["test_point_id"]: item for item in read_json(root / "feature_scope.json")["features"]
    }
    anchors, unmatched = [], []
    for binding in document["bindings"]:
        point_id = binding["test_point_id"]
        if binding["description"] != points[point_id]["description"]:
            raise AgentError(
                "a2h_point_changed", "Original test point descriptions must be preserved"
            )
        checks = []
        for part in binding["parts"]:
            validate_checks(
                part["checks"],
                evidence,
                requirements[point_id]["evidence_ids"],
                required=part["status"] == "supported",
            )
            checks.extend(part["checks"])
        missing = any(part["status"] != "supported" for part in binding["parts"])
        if binding["status"] == "complete" and (
            missing
            or binding["unresolved_parts"]
            or requirements[point_id]["status"] != "supported"
            or not binding["anchor"]
            or binding["anchor"]["confidence"] != "high"
        ):
            raise AgentError(
                "a2h_incomplete_binding",
                "Complete bindings need supported parts and source anchors",
            )
        if binding["status"] != "complete" and not binding["unresolved_parts"]:
            raise AgentError(
                "a2h_missing_gaps", "Partial and blocked bindings must describe their gaps"
            )
        anchor = binding["anchor"]
        if anchor:
            validate_anchor(anchor, checks, evidence)
            anchors.append(
                {**anchor, "leaf_path": scope[point_id]["leaf_path"], "anchored_round": 1}
            )
        else:
            unmatched.append(scope[point_id]["leaf_path"])
    complete = sum(item["status"] == "complete" for item in document["bindings"])
    state = a2h_decisions.load_state(root) if (root / "decisions.json").exists() else None
    canonical = {r["id"]: r for r in state["requirements"]} if state else {}
    if complete == len(points) and any(
        item["required"]
        and item["status"] != "supported"
        and not (
            state
            and a2h_decisions.conditional(state)
            and item["source_ref"].startswith("/preconditions/")
            and item["status"] == "external_boundary"
            and any(p.get("scope") == "environment" for p in canonical[item["id"]]["parts"])
            and a2h_decisions.supported(canonical[item["id"]], canonical, assumptions=True)
        )
        for item in requirements.values()
    ):
        raise AgentError(
            "a2h_incomplete_binding", "Required expected results also need source support"
        )
    result = {
        "case_id": manifest["case_id"],
        "task_id": task_id,
        "snapshot": document["snapshot"],
        "test_points": len(points),
        "complete": complete,
        "partial": sum(item["status"] == "partial" for item in document["bindings"]),
        "blocked": sum(item["status"] == "blocked" for item in document["bindings"]),
        "citation_validation": "passed",
        "semantic_correctness_verified": False,
        "runtime_behavior_verified": False,
        "anchors": anchors,
        "unmatched_paths": unmatched,
    }
    if state and a2h_decisions.conditional(state):
        readiness = a2h_decisions.completion(root, state, evidence)
        if complete == len(points) and not readiness["ready"]:
            raise AgentError(
                "a2h_incomplete_binding",
                "Canonical coverage plan or judgments remain incomplete",
                completion=readiness,
            )
        result.update(
            binding_scope=readiness["binding_scope"],
            environment_assumptions=readiness["environment_assumptions"],
            environment_verification="not_run",
            coverage_plan_locked=state["coverage_plan_locked"],
        )
    return result


def validate_anchor(anchor, checks, evidence):
    cited = [
        (evidence[check["evidence_id"]]["path"], check["start_line"], check["end_line"])
        for check in checks
    ]
    if anchor["source_file"] not in {path for path, _, _ in cited}:
        raise AgentError("a2h_uncited_anchor", "Anchor must refer to cited saved source")
    for hop in anchor["call_chain"]:
        if not any(
            hop["file"] == path and start <= hop["line"] <= end for path, start, end in cited
        ):
            raise AgentError(
                "a2h_uncited_anchor", "Call-chain locations must have saved source citations"
            )


def finalize(config, task_id, session_path, *, permission_mode=None):
    root, manifest = load_run(config, task_id)
    proof = session_proof(
        session_path,
        permission_mode=host_options(config, permission_mode=permission_mode)["permission_mode"],
    )
    document = read_json(root / "bindings.draft.json")
    result = validate_bindings(config, task_id, document)
    source_locator = root / "source_locator"
    index = source_locator / "code_anchor_index.json"
    if (root / "report.json").exists():
        raise AgentError(
            "a2h_already_finalized", "Native anchor output already exists; retain the old run"
        )
    if source_locator.exists():
        archive = root / "attempts" / ("native-" + uuid.uuid4().hex)
        archive.parent.mkdir(parents=True, exist_ok=True)
        source_locator.rename(archive)
    atomic_json(source_locator / "anchors.json", result.pop("anchors"))
    entry = root / "plugin/skills/source-locator/scripts/source_locator.py"
    commands = [
        [
            sys.executable,
            str(entry),
            "ledger-init",
            "--index-file",
            str(index),
            "--source-root",
            manifest["source_root"],
        ],
        [
            sys.executable,
            str(entry),
            "batch-append",
            "--anchors-file",
            str(source_locator / "anchors.json"),
            "--index-file",
            str(index),
        ],
    ]
    commands.extend(
        [
            sys.executable,
            str(entry),
            "mark-unmatched",
            "--index-file",
            str(index),
            "--leaf-path",
            leaf,
        ]
        for leaf in result.pop("unmatched_paths")
    )
    ledger_runs = []
    for command in commands:
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        ledger_runs.append(
            {
                "command": command,
                "returncode": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        )
        atomic_json(source_locator / "native_calls.json", ledger_runs)
        if completed.returncode:
            raise AgentError(
                "a2h_ledger_failed", "Original A2H ledger command failed", path=str(source_locator)
            )
    native = read_json(index)
    if len(native["anchors"]) + len(native["unmatched_paths"]) != result["test_points"]:
        raise AgentError(
            "a2h_ledger_failed", "Original A2H ledger did not retain all scoped points"
        )
    service.status(config, task_id, export=True)
    atomic_json(root / "bindings.json", document)
    report = {
        "schema": "lrta.a2h-binding-report/v1",
        **result,
        **proof,
        "manifest_path": str(root / "manifest.json"),
        "native_anchor_index": str(index),
        "model_review": "not_run",
        "binding_protocol": manifest.get("binding_protocol"),
        "source_material_mode": manifest.get("source_material_mode", "legacy"),
    }
    atomic_json(root / "report.json", report)
    return report


def command(config, task_id, claude=None, model=None, settings=None, *, permission_mode=None):
    root, _ = load_run(config, task_id)
    options = host_options(config, claude=claude, model=model, permission_mode=permission_mode)
    return host_command(root, settings=settings or config.claude_settings, **options)


def host_command(root, claude, model=None, settings=None, *, permission_mode="default"):
    argv = [
        claude,
        *(
            ["--dangerously-skip-permissions"]
            if permission_mode == "bypassPermissions"
            else ["--permission-mode", permission_mode]
        ),
        "--plugin-dir",
        str(root / "plugin"),
        "--append-system-prompt",
        (root / "mode.txt").read_text(),
        *(["--model", model] if model is not None else []),
        "--disallowedTools",
        "Agent,Task",
        "--output-format",
        "stream-json",
        "--verbose",
        "-p",
        (root / "prompt.md").read_text(),
    ]
    if settings:
        argv.extend(("--settings", str(settings.resolve())))
    return argv


def run(
    config,
    task_id,
    claude=None,
    model=None,
    settings=None,
    timeout=None,
    *,
    resume=False,
    permission_mode=None,
):
    root, manifest = load_run(config, task_id)
    options = host_options(config, claude=claude, model=model, permission_mode=permission_mode)
    settings = settings if settings is not None else config.claude_settings
    if (root / "report.json").exists():
        raise AgentError("task_exists", "Use a new task ID for a fresh measured run")
    argv = command(config, task_id, settings=settings, **options)
    inputs = [root / "manifest.json", *(root / name for name in manifest["protected_files"])]
    if settings:
        inputs.append(settings)
    with file_lock(root / "run.lock"):
        attempts = sorted((root / "attempts").glob("*.json"))
        if attempts and not resume:
            raise AgentError(
                "task_exists", "Use --resume to retry this task without discarding evidence"
            )
        if resume and not attempts:
            raise AgentError("a2h_no_attempt", "No prior attempt to resume")
        if not attempts and service.task_path(config, task_id).exists():
            if not (root / "retrieval.json").exists():
                raise AgentError("task_exists", "Existing evidence is not a prepared measured run")
            if (root / "decisions.json").exists():
                prepared = a2h_decisions.load_state(root)
                if prepared["revision"] != 0 or prepared["status"] != "active":
                    raise AgentError(
                        "task_exists", "Prepared material already has binding decisions"
                    )
        attempt = root / "attempts" / f"{len(attempts) + 1:04d}.json"
        start, started_at = time.monotonic(), utc_now()
        stage = None
        sessions = []
        retrieval = None
        retrieval_in_attempt = 0.0
        binding_started = None
        session_timings = []
        atomic_json(
            attempt,
            {
                "status": "running",
                "started_at": started_at,
                "resumed": resume,
                "host_configuration": options,
            },
        )
        try:
            if (root / "retrieval.json").exists() or not service.task_path(
                config, task_id
            ).exists():
                retrieval = _retrieve(config, task_id, root)
                if not retrieval["already_prepared"]:
                    retrieval_in_attempt = retrieval["preparation_attempt_seconds"]
            else:
                # Older interrupted attempts have no separate preparation measurement.
                a2h_decisions.bootstrap(config, task_id)
            binding_started = time.monotonic()
            fingerprints = {a2h_decisions.progress_signature(config, root)}
            no_progress = 0
            while True:
                stage = run_stage(
                    config,
                    "binding",
                    manifest["case_id"],
                    argv,
                    inputs=inputs,
                    timeout=timeout,
                    cwd=root,
                )
                sessions.append(stage["path"])
                if stage.get("timing"):
                    session_timings.append({"path": stage["path"], **stage["timing"]})
                session_proof(
                    Path(stage["path"]) / "stdout.jsonl", permission_mode=options["permission_mode"]
                )
                state = a2h_decisions.load_state(root)
                progress = a2h_decisions.checkpoint(config, root)
                pending = a2h_decisions.pending_operations(root)
                if state["status"] == "finished" and not pending:
                    break
                if not pending and (
                    progress["ready"]
                    or not state.get("completion_policy", {}).get("require_complete", False)
                ):
                    a2h_decisions.submit(
                        config,
                        task_id,
                        {
                            "schema": "lrta.a2h-finish/v1",
                            "request_id": "controller-" + uuid.uuid4().hex,
                            "expected_revision": state["revision"],
                            "updates": [],
                            "allow_partial": not progress["ready"],
                        },
                        finish=True,
                    )
                    break
                fingerprint = a2h_decisions.progress_signature(config, root)
                no_progress = no_progress + 1 if fingerprint in fingerprints else 0
                fingerprints.add(fingerprint)
                if no_progress >= config.max_no_progress_rounds:
                    raise AgentError(
                        "a2h_no_binding_progress",
                        "Repeated sessions made no new binding progress; "
                        "checkpoint retained for explicit resume, completion not accepted",
                        completion=progress,
                        checkpoint_path=str(root / "checkpoint.json"),
                    )
            result = finalize(
                config,
                task_id,
                Path(stage["path"]) / "stdout.jsonl",
                permission_mode=options["permission_mode"],
            )
        except BaseException as exc:
            failure = {
                "status": "failed",
                "host_configuration": options,
                "started_at": started_at,
                "ended_at": utc_now(),
                "elapsed_seconds": round(time.monotonic() - start, 3),
                "error_code": getattr(exc, "code", type(exc).__name__),
                "attempt_path": str(attempt),
                "error_details": getattr(exc, "details", {}),
                "model_sessions": sessions,
                "initial_retrieval_seconds": retrieval["initial_retrieval_seconds"]
                if retrieval
                else None,
                "initial_retrieval_in_attempt_seconds": retrieval_in_attempt,
                "binding_with_gap_retrieval_seconds": round(time.monotonic() - binding_started, 3)
                if binding_started is not None
                else None,
                "model_stage_path": stage["path"]
                if stage
                else getattr(exc, "details", {}).get("path"),
            }
            atomic_json(root / "run.json", failure)
            atomic_json(attempt, failure)
            raise
        result.update(
            started_at=started_at,
            host_configuration=options,
            ended_at=utc_now(),
            retrieval_binding_seconds=round(time.monotonic() - start, 3),
            timing_scope="one_case_retrieval_expansion_binding_and_programmatic_validation",
            initial_retrieval_seconds=retrieval["initial_retrieval_seconds"] if retrieval else None,
            initial_retrieval_in_attempt_seconds=retrieval_in_attempt,
            initial_retrieval_prepared_before_attempt=bool(
                retrieval and retrieval["already_prepared"]
            ),
            initial_retrieval_timing_complete=retrieval.get("timing_complete", True)
            if retrieval
            else False,
            binding_with_gap_retrieval_seconds=round(time.monotonic() - binding_started, 3),
            session_timings=session_timings,
            model_stage_path=stage["path"],
            model_sessions=sessions,
            continuation_count=max(0, len(sessions) - 1),
            completion_required=manifest.get("completion_policy", {}).get(
                "require_complete", False
            ),
            attempt_path=str(attempt),
            resumed=resume,
            retrieval_binding_attempts_seconds=round(
                time.monotonic()
                - start
                + sum(read_json(path).get("elapsed_seconds", 0) for path in attempts),
                3,
            ),
        )
        atomic_json(root / "report.json", result)
        atomic_json(root / "run.json", {"status": "completed", **result})
        atomic_json(attempt, {"status": "completed", **result})
        return result

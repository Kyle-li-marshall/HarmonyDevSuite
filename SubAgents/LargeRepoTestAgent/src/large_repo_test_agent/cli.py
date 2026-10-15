from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .config import PERMISSION_MODES, load_config
from .contracts.cases import normalize_cases
from .evidence import service as evidence_service
from .evidence.contracts import EXPANSION, FEEDBACK, REQUEST, from_case
from .indexing.builder import assert_fresh, build_index, current_snapshot, toolchain
from .retrieval.engine import Repository
from .retrieval.ranking import PURPOSES
from .telemetry import labels, span
from .usage import MODEL_STAGES
from .util import AgentError, atomic_json, read_json


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="lrta", description="LargeRepoTestAgent: Claude Code repository context tools"
    )
    root.add_argument(
        "--config",
        type=Path,
        default=Path("lrta.yaml"),
        help="User configuration (default: lrta.yaml)",
    )
    commands = root.add_subparsers(dest="command", required=True)
    benchmark = commands.add_parser(
        "benchmark", help="Freeze/verify experiment inputs; no builds"
    ).add_subparsers(dest="action", required=True)
    freeze = benchmark.add_parser("freeze")
    freeze.add_argument("--spec", type=Path, required=True)
    benchmark.add_parser("verify")
    metrics = commands.add_parser(
        "metrics", help="Step timings and provider-reported usage"
    ).add_subparsers(dest="action", required=True)
    report = metrics.add_parser("report")
    report.add_argument("--output", type=Path)
    usage = metrics.add_parser("import-usage")
    usage.add_argument("--file", type=Path, required=True)
    usage.add_argument("--stage", choices=MODEL_STAGES, required=True)
    usage.add_argument("--case", dest="case_id", required=True)
    usage.add_argument("--session-id")
    usage.add_argument("--start")
    usage.add_argument("--end")
    run = metrics.add_parser("run", help="Explicitly run one measured model stage")
    run.add_argument("--stage", choices=MODEL_STAGES, required=True)
    run.add_argument("--case", dest="case_id", required=True)
    run.add_argument("--input", type=Path, action="append", dest="inputs", required=True)
    run.add_argument("--session-id")
    run.add_argument("--timeout", type=int, default=7200)
    run.add_argument("program", nargs=argparse.REMAINDER)
    commands.add_parser("doctor", help="Check local environment and configuration")
    schema = commands.add_parser("schema", help="Print source analysis JSON Schema")
    schema.add_argument(
        "kind",
        choices=(
            "evidence-request",
            "evidence-feedback",
            "evidence-expansion",
            "a2h-bindings",
            "a2h-advance",
            "a2h-finish",
        ),
    )
    a2h = commands.add_parser(
        "a2h", help="Retrieve sources and bind manual test cases through A2H"
    ).add_subparsers(dest="action", required=True)
    prepare = a2h.add_parser(
        "prepare", help="Prepare one case and a local Skill plugin; no model call"
    )
    prepare.add_argument("--cases", type=Path, required=True)
    prepare.add_argument("--case", dest="case_id", required=True)
    prepare.add_argument("--id", dest="task_id", required=True)
    prepare.add_argument(
        "--reuse-task",
        help="Revalidate sources from the same case into a new task; old results remain unchanged",
    )
    prepare.add_argument(
        "--allow-partial",
        action="store_true",
        help="Explicit diagnostic mode permitting a partial final result; default requires full binding",
    )
    prepare.add_argument(
        "--a2h-root", type=Path, help="Optionally verify upstream against the pinned bundle"
    )
    a2h.add_parser(
        "capabilities", help="Show pinned upstream version and file hashes; no model call"
    )
    for name in ("advance", "finish"):
        operation = a2h.add_parser(name, help="Apply a canonical decision delta; no model call")
        operation.add_argument("task_id")
        operation.add_argument("--file", type=Path, required=True)
    status = a2h.add_parser("status", help="Show canonical completion gaps; no model call")
    status.add_argument("task_id")
    retrieve = a2h.add_parser(
        "retrieve", help="Prepare initial source material without starting a model"
    )
    retrieve.add_argument("task_id")
    from .integrations.a2h_context import SECTIONS

    context = a2h.add_parser("context", help="Read focused, fully pageable binding material")
    context.add_argument("task_id")
    context.add_argument("--section", choices=SECTIONS, default="overview")
    context.add_argument("--requirement")
    context.add_argument("--evidence")
    context.add_argument("--revision", type=int)
    context.add_argument("--offset", type=int, default=0)
    context.add_argument("--digest", dest="content_digest")
    context.add_argument("--start-line", type=int)
    context.add_argument("--max-lines", type=int)
    context.add_argument(
        "--find", help="Literal search inside the selected persisted source window"
    )
    batch = a2h.add_parser("batch", help="Run a rolling queue of independent whole-case sessions")
    batch.add_argument("--cases", type=Path, required=True)
    batch.add_argument("--id", dest="batch_id", required=True)
    batch.add_argument("--concurrency", type=int, default=4)
    batch.add_argument(
        "--rebuild",
        action="store_true",
        help="Build fresh LRTA and CodeSearch indexes in an empty runtime",
    )
    batch.add_argument("--claude", help="Override the configured Claude executable")
    batch.add_argument(
        "--model", help="Override the configured model; otherwise use the host default"
    )
    batch.add_argument("--permission-mode", choices=PERMISSION_MODES)
    batch.add_argument("--settings", type=Path)
    batch.add_argument("--timeout", type=int)
    batch.add_argument(
        "--allow-partial",
        action="store_true",
        help="Explicit diagnostic mode; default requires full binding",
    )
    bind = a2h.add_parser("run", help="Explicitly run one measured retrieval and binding session")
    bind.add_argument("task_id")
    bind.add_argument("--claude", help="Override the configured Claude executable")
    bind.add_argument(
        "--model", help="Override the configured model; otherwise use the host default"
    )
    bind.add_argument("--permission-mode", choices=PERMISSION_MODES)
    bind.add_argument("--settings", type=Path)
    bind.add_argument(
        "--resume",
        action="store_true",
        help="Retry a failed case, keeping evidence, decisions and attempt logs",
    )
    bind.add_argument(
        "--timeout", type=int, help="Optional process timeout in seconds; default unlimited"
    )
    check = a2h.add_parser(
        "validate", help="Check a binding draft against saved source; no model call"
    )
    check.add_argument("task_id")
    check.add_argument("--file", type=Path)
    index = commands.add_parser("index").add_subparsers(dest="action", required=True)
    build = index.add_parser("build")
    build.add_argument("--full", action="store_true")
    index.add_parser("status")
    index.add_parser("verify", help="Explicit full source inventory verification")
    reuse = index.add_parser(
        "reuse", help="Attest unchanged index inputs against an LRTA Git revision"
    )
    reuse.add_argument("--revision", default="HEAD", help="LRTA revision used to build the index")
    coverage = index.add_parser("coverage")
    coverage.add_argument("--status")
    coverage.add_argument("--limit", type=int, default=50)
    coverage.add_argument("--offset", type=int, default=0)
    search = commands.add_parser(
        "search", help="search_entities: return source metadata, not full files"
    )
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=12)
    search.add_argument("--module", action="append", dest="modules")
    search.add_argument("--snapshot")
    search.add_argument("--purpose", choices=PURPOSES, default="behavior")
    search.add_argument("--all-locales", action="store_true")
    search.add_argument("--all-shards", action="store_true")
    backend = commands.add_parser("backend").add_subparsers(dest="action", required=True)
    backend.add_parser("status")
    backend_build = backend.add_parser("build")
    backend_build.add_argument(
        "--mode", choices=("single", "modules", "incremental"), default="single"
    )
    backend_build.add_argument("--previous", type=Path)
    evidence = commands.add_parser(
        "evidence", help="Source evidence access and context recovery"
    ).add_subparsers(dest="action", required=True)
    evidence_create = evidence.add_parser("create")
    inputs = evidence_create.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--request", type=Path)
    inputs.add_argument("--cases", type=Path)
    evidence_create.add_argument("--case", dest="case_id")
    evidence_create.add_argument("--id", dest="task_id", required=True)
    evidence_create.add_argument("--reuse-export", type=Path)
    for name in (
        "next",
        "status",
        "checkpoint",
        "restore",
        "submit",
        "pause",
        "resume",
        "export",
        "read",
        "expand",
    ):
        command = evidence.add_parser(name)
        command.add_argument("task_id")
        if name in ("submit", "expand"):
            command.add_argument("--file", type=Path, required=True)
        if name == "restore":
            command.add_argument("--evidence", action="append", dest="evidence_ids")
        if name == "read":
            command.add_argument("--id", dest="evidence_id")
    route = commands.add_parser(
        "route", help="Discover likely logical modules from the global symbol catalog"
    )
    route.add_argument("query")
    route.add_argument("--limit", type=int, default=3)
    route.add_argument("--snapshot")
    route.add_argument("--purpose", choices=PURPOSES, default="behavior")
    locate = commands.add_parser(
        "locate", help="Resolve an indexed file/line or qualified symbol without global search"
    )
    locate.add_argument("path")
    locate.add_argument("--line", type=int)
    locate.add_argument("--name")
    locate.add_argument("--snapshot")
    find = commands.add_parser("find", help="Find a literal within an indexed entity")
    find.add_argument("uid")
    find.add_argument("text")
    find.add_argument("--start-line", type=int)
    find.add_argument("--limit", type=int, default=20)
    find.add_argument("--snapshot")
    graph = commands.add_parser("graph", help="traverse_graph: bounded graph traversal")
    graph.add_argument("seeds", nargs="+")
    graph.add_argument("--depth", type=int, default=2)
    graph.add_argument("--max-nodes", type=int, default=40)
    graph.add_argument("--max-edges", type=int, default=100)
    graph.add_argument("--fanout", type=int, default=15)
    graph.add_argument("--kind", action="append", dest="kinds")
    graph.add_argument("--direction", choices=("in", "out", "both"), default="both")
    graph.add_argument("--snapshot")
    graph.add_argument("--query", default="")
    read = commands.add_parser(
        "read", help="read_entities: validated source window with continuation cursor"
    )
    read.add_argument("uid")
    read.add_argument("--start-line", type=int)
    read.add_argument("--start-column", type=int)
    read.add_argument("--max-lines", type=int, default=60)
    read.add_argument("--max-chars", type=int, default=6000)
    read.add_argument("--snapshot")
    return root


def execute(args) -> dict:
    if args.command == "schema":
        from .integrations.a2h_contract import ADVANCE, BINDINGS, FINISH

        return {
            "evidence-request": REQUEST,
            "evidence-feedback": FEEDBACK,
            "evidence-expansion": EXPANSION,
            "a2h-bindings": BINDINGS,
            "a2h-advance": ADVANCE,
            "a2h-finish": FINISH,
        }[args.kind]
    if args.command == "a2h" and args.action == "capabilities":
        from .integrations.a2h_bundle import verify_bundle

        return verify_bundle()
    config = load_config(args.config)
    if args.command == "doctor":
        if config.experiment_lock:
            from .benchmark import verify

            verify(config, source=False)
        return dispatch(args, config)
    if args.command == "a2h":
        from .integrations import a2h

        if args.action == "prepare":
            return a2h.prepare(
                config,
                args.config,
                args.cases,
                args.case_id,
                args.task_id,
                args.a2h_root,
                allow_partial=args.allow_partial,
                reuse_task=args.reuse_task,
            )
        if args.action == "status":
            from .integrations import a2h_context, a2h_decisions

            root, manifest = a2h.load_run(config, args.task_id)
            if manifest.get("context_interface") == a2h_context.INTERFACE:
                return a2h_context.read(config, args.task_id, "pending")
            return a2h_decisions.view(config, root, a2h_decisions.load_state(root))
        if args.action == "retrieve":
            return a2h.retrieve(config, args.task_id)
        if args.action == "context":
            from .integrations import a2h_context

            return a2h_context.read(
                config,
                args.task_id,
                **{
                    key: getattr(args, key)
                    for key in (
                        "section",
                        "requirement",
                        "evidence",
                        "revision",
                        "offset",
                        "content_digest",
                        "start_line",
                        "max_lines",
                        "find",
                    )
                },
            )
        if args.action == "validate":
            path = args.file or a2h.binding_path(config, args.task_id) / "bindings.draft.json"
            result = a2h.validate_bindings(config, args.task_id, read_json(path))
            return {
                key: value
                for key, value in result.items()
                if key not in ("anchors", "unmatched_paths")
            }
        if args.action in ("advance", "finish"):
            from .integrations import a2h_context, a2h_decisions

            with labels(task_id=args.task_id), span(config, "a2h." + args.action):
                result = a2h_decisions.submit(
                    config, args.task_id, read_json(args.file), finish=args.action == "finish"
                )
                _, manifest = a2h.load_run(config, args.task_id)
                return (
                    a2h_context.receipt(result)
                    if manifest.get("context_interface") == a2h_context.INTERFACE
                    else result
                )
        if args.action == "batch":
            from .integrations import a2h_batch

            return a2h_batch.run(
                config,
                args.config,
                args.cases,
                args.batch_id,
                concurrency=args.concurrency,
                rebuild=args.rebuild,
                claude=args.claude,
                model=args.model,
                settings=args.settings,
                timeout=args.timeout,
                permission_mode=args.permission_mode,
                allow_partial=args.allow_partial,
            )
        if args.timeout is not None and args.timeout < 1:
            raise AgentError("invalid_argument", "Timeout must be positive")
        return a2h.run(
            config,
            args.task_id,
            args.claude,
            args.model,
            args.settings,
            args.timeout,
            resume=args.resume,
            permission_mode=args.permission_mode,
        )
    if args.command == "benchmark":
        from .benchmark import freeze, verify

        return freeze(config, args.spec) if args.action == "freeze" else verify(config)
    if args.command == "metrics":
        if not config.metrics_enabled:
            raise AgentError("metrics_disabled", "Enable metrics in a separate experiment config")
        if args.action == "report":
            from .telemetry import report

            result = report(config)
            if args.output:
                atomic_json(args.output, result)
            return result
        if args.action == "import-usage":
            from .usage import import_usage

            return import_usage(
                config, args.file, args.stage, args.case_id, args.session_id, args.start, args.end
            )
        from .stage_runner import run_stage

        command = args.program[1:] if args.program[:1] == ["--"] else args.program
        if args.timeout < 1:
            raise AgentError("invalid_argument", "Timeout must be positive")
        return run_stage(
            config,
            args.stage,
            args.case_id,
            command,
            inputs=args.inputs,
            session_id=args.session_id,
            timeout=args.timeout,
        )
    context = {"task_id": getattr(args, "task_id", None), "case_id": getattr(args, "case_id", None)}
    if args.command == "evidence" and context["task_id"]:
        if args.action != "create":
            path = evidence_service.task_path(config, args.task_id) / "input.json"
            if path.exists():
                context["case_id"] = read_json(path)["id"]
        elif args.request:
            context["case_id"] = read_json(args.request).get("id")
    with (
        labels(**context),
        span(config, "cli." + args.command + "." + getattr(args, "action", "call")),
    ):
        if config.experiment_lock:
            from .benchmark import verify

            with span(config, "experiment.verify"):
                verify(config, source=args.command in ("index", "backend"))
        return dispatch(args, config)


def dispatch(args, config) -> dict:
    if args.command == "doctor":
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(text)")
        return {
            "ok": True,
            "read_only": True,
            "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version,
            "fts5": True,
            "toolchain": toolchain(),
            "repo_path": str(config.repo_path),
            "runtime_dir": str(config.runtime_dir),
            "build_target": config.build_target,
            "host": "claude-code",
            "llm_calls_from_python": False,
            "checks_not_run": ["model_authentication", "backend_health", "source_inventory"],
            "notes": [
                "No repository build or device tests are performed.",
                "Local indexing does not prevent the host from sending read snippets to its model provider.",
            ],
        }
    if args.command == "index":
        if args.action == "build":
            return build_index(config, args.full)
        if args.action == "status":
            return read_json(current_snapshot(config) / "manifest.json")
        if args.action == "verify":
            manifest = read_json(current_snapshot(config) / "manifest.json")
            assert_fresh(config, manifest)
            return {"ok": True, "snapshot": manifest["snapshot"], "verification": "full_inventory"}
        if args.action == "reuse":
            from .indexing.compatibility import attest_reuse

            return attest_reuse(config, args.revision)
        with Repository(config) as repo:
            return repo.coverage(args.limit, args.offset, args.status)
    if args.command in ("search", "graph", "read", "route", "locate", "find"):
        with Repository(config, args.snapshot) as repo:
            if args.command == "find":
                return repo.find(args.uid, args.text, args.start_line, args.limit)
            if args.command == "locate":
                return repo.locate(args.path, args.line, args.name)
            if args.command == "route":
                return repo.route(args.query, args.limit, args.purpose)
            if args.command == "search":
                return repo.search(
                    args.query,
                    args.limit,
                    args.modules,
                    args.purpose,
                    args.all_locales,
                    args.all_shards,
                )
            if args.command == "graph":
                return repo.traverse(
                    args.seeds,
                    args.depth,
                    args.max_nodes,
                    args.fanout,
                    args.kinds,
                    args.direction,
                    args.max_edges,
                    args.query,
                )
            return repo.read(
                args.uid, args.start_line, args.max_lines, args.max_chars, args.start_column
            )
    if args.command == "backend":
        from .backends.codesearch import build as build_backend

        with Repository(config) as repo:
            if args.action == "build":
                return build_backend(repo, args.mode, args.previous)
            if config.retrieval_backend == "native":
                return {
                    "backend": "native",
                    "snapshot": repo.snapshot,
                    "graph_mode": repo.manifest.get("graph_mode", "materialized"),
                }
            provider = repo.backend()
            return {
                "backend": "codesearch",
                "snapshot": repo.snapshot,
                "capabilities": provider.capabilities(),
                "binding": provider.binding,
            }
    if args.command == "evidence":
        if args.action == "create":
            if args.request:
                document = read_json(args.request)
            else:
                cases = normalize_cases(read_json(args.cases))
                selected = [
                    case for case in cases if not args.case_id or case["id"] == args.case_id
                ]
                if len(selected) != 1:
                    raise AgentError(
                        "case_selection_required", "Select exactly one existing case with --case"
                    )
                document = from_case(selected[0])
            return evidence_service.create(config, document, args.task_id, args.reuse_export)
        if args.action == "next":
            return evidence_service.next_packet(config, args.task_id)
        if args.action == "submit":
            return evidence_service.submit(config, args.task_id, read_json(args.file))
        if args.action == "expand":
            return evidence_service.expand(config, args.task_id, read_json(args.file))
        if args.action in ("status", "export"):
            return evidence_service.status(config, args.task_id, args.action == "export")
        if args.action == "checkpoint":
            return evidence_service.checkpoint(config, args.task_id)
        if args.action == "restore":
            return evidence_service.restore(config, args.task_id, args.evidence_ids)
        if args.action in ("pause", "resume"):
            return evidence_service.set_state(config, args.task_id, args.action)
        if args.action == "read":
            return evidence_service.evidence(config, args.task_id, args.evidence_id)
    raise AgentError("invalid_command", "Unknown command")


def main() -> None:
    args = parser().parse_args()
    try:
        result = execute(args)
    except AgentError as exc:
        print(
            json.dumps(
                {"ok": False, "error": {"code": exc.code, "message": str(exc), **exc.details}},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        raise SystemExit(2) from None
    except (OSError, sqlite3.Error, ValueError, TypeError) as exc:
        print(
            json.dumps(
                {"ok": False, "error": {"code": "tool_error", "message": str(exc)}},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        raise SystemExit(2) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if (
        args.command == "a2h"
        and args.action == "batch"
        and result.get("completion_required")
        and result.get("status") != "completed"
    ):
        raise SystemExit(2)

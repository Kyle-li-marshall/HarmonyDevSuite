"""Task commands — create, start, status, list, cancel, resume, artifacts, stdout."""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from cli.container import shutdown_container


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "task",
        help="Manage task lifecycle (create, start, status, ...)",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    # create
    p_create = sub.add_parser("create", help="Create a task from a scenario")
    p_create.add_argument("--scenario", required=True, help="Scenario ID")
    p_create.add_argument(
        "--agent", required=True,
        help=(
            "Coding agent: opencode|copilot|dsh|jiuwenswarm|deveco-coder|claude"
        ),
    )
    p_create.add_argument("--source", required=True, help="Source project path")
    p_create.add_argument("--target", required=True, help="Target project path")
    p_create.add_argument("--device", default=None, help="Device serial number")
    p_create.add_argument("--nodes", default=None, help="Comma-separated node IDs")
    p_create.add_argument(
        "--input", action="append", default=[],
        help="Workflow input key=value (repeatable)",
    )
    p_create.add_argument("--language", default="zh", help="Report language: zh|en")
    p_create.set_defaults(_func=cmd_create, _needs_container=True, _needs_init=True)

    # start
    p_start = sub.add_parser("start", help="Start task and wait for completion")
    p_start.add_argument("task_id", help="Task ID")
    p_start.add_argument("--no-follow", action="store_true", help="Don't stream stdout")
    p_start.add_argument("--timeout", type=float, default=None, help="Timeout in seconds")
    p_start.set_defaults(_func=cmd_start, _needs_container=True, _needs_init=True)

    # status
    p_status = sub.add_parser("status", help="Show task status")
    p_status.add_argument("task_id", help="Task ID")
    p_status.set_defaults(_func=cmd_status, _needs_container=True, _needs_init=True)

    # list
    p_list = sub.add_parser("list", help="List all tasks")
    p_list.add_argument("--status", default=None, help="Filter by status")
    p_list.set_defaults(_func=cmd_list, _needs_container=True, _needs_init=True)

    # cancel
    p_cancel = sub.add_parser("cancel", help="Cancel a running task")
    p_cancel.add_argument("task_id", help="Task ID")
    p_cancel.set_defaults(_func=cmd_cancel, _needs_container=True, _needs_init=True)

    # resume
    p_resume = sub.add_parser("resume", help="Resume from failed/cancelled/interrupted")
    p_resume.add_argument("task_id", help="Task ID")
    p_resume.add_argument("--no-follow", action="store_true", help="Don't stream stdout")
    p_resume.add_argument("--timeout", type=float, default=None, help="Timeout in seconds")
    p_resume.set_defaults(_func=cmd_resume, _needs_container=True, _needs_init=True)

    # artifacts
    p_art = sub.add_parser("artifacts", help="List task artifacts")
    p_art.add_argument("task_id", help="Task ID")
    p_art.add_argument("--node", default=None, help="Filter by node ID")
    p_art.set_defaults(_func=cmd_artifacts, _needs_container=True, _needs_init=True)

    # stdout
    p_stdout = sub.add_parser("stdout", help="Show node stdout")
    p_stdout.add_argument("task_id", help="Task ID")
    p_stdout.add_argument("node_id", help="Node ID")
    p_stdout.add_argument("--lines", type=int, default=0, help="Max lines (0=all)")
    p_stdout.set_defaults(_func=cmd_stdout, _needs_container=True, _needs_init=True)


def _parse_workflow_inputs(input_args: List[str]) -> Dict[str, Any]:
    """Parse --input key=value pairs into a dict with type inference."""
    result: Dict[str, Any] = {}
    for item in input_args:
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        key = key.strip()
        value = value.strip()
        # Type inference
        if value.lower() == "true":
            result[key] = True
        elif value.lower() == "false":
            result[key] = False
        elif value.isdigit():
            result[key] = int(value)
        else:
            result[key] = value
    return result


def _task_to_dict(task) -> Dict[str, Any]:
    return {
        "id": task.id,
        "scenario_id": task.scenario_id,
        "scenario_name": task.scenario_name,
        "status": task.status.value if hasattr(task.status, "value") else str(task.status),
        "created_at": str(task.created_at) if task.created_at else None,
        "started_at": str(task.started_at) if task.started_at else None,
        "ended_at": str(task.ended_at) if task.ended_at else None,
        "coding_agent_type": (
            task.coding_agent_type.value
            if hasattr(task.coding_agent_type, "value")
            else str(task.coding_agent_type)
        ),
        "android_project_path": task.android_project_path,
        "target_project_path": task.target_project_path,
        "assets_output_path": task.assets_output_path,
        "nodes": [
            {
                "id": n.id,
                "name": n.name,
                "type": n.type,
                "status": (
                    n.status.value if hasattr(n.status, "value") else str(n.status)
                ),
                "depends_on": n.depends_on,
                "duration_seconds": n.duration_seconds,
                "error_message": n.error_message,
            }
            for n in task.pipeline.nodes
        ],
    }


def _summary_to_dict(s) -> Dict[str, Any]:
    return {
        "id": s.id,
        "scenario_id": s.scenario_id,
        "scenario_name": s.scenario_name,
        "status": s.status.value if hasattr(s.status, "value") else str(s.status),
        "created_at": str(s.created_at),
        "duration_seconds": s.duration_seconds,
        "completed_nodes": s.completed_nodes,
        "total_nodes": s.total_nodes,
    }


def cmd_create(args, container) -> int:
    from models.models import CodingAgentType, TaskRequest

    from cli.output import log, print_json_ok

    # Parse workflow inputs
    workflow_inputs = _parse_workflow_inputs(args.input)

    # Parse selected nodes
    selected_nodes = None
    if args.nodes:
        selected_nodes = [n.strip() for n in args.nodes.split(",") if n.strip()]

    # Resolve agent type
    agent_str = args.agent.strip().lower()
    try:
        agent_type = CodingAgentType(agent_str)
    except ValueError:
        log(f"Error: Unknown agent '{args.agent}'. "
            f"Valid: {', '.join(a.value for a in CodingAgentType)}")
        return 1

    request = TaskRequest(
        scenario_id=args.scenario,
        android_project_path=args.source,
        target_project_path=args.target,
        coding_agent_type=agent_type,
        device_sn=args.device,
        workflow_inputs=workflow_inputs,
        selected_nodes=selected_nodes,
        report_language=args.language,
    )

    try:
        task = container.pipeline_service.create_task(
            request, container.scenario_service,
        )
    except Exception as exc:
        if args.json:
            print_json_ok = None
            from cli.output import print_json_error

            print_json_error("TASK_CREATE_FAILED", str(exc))
        else:
            log(f"Error: {exc}")
        return 1

    task_dir = container.task_repository.task_dir(task.id)

    if args.json:
        print_json_ok({
            "task_id": task.id,
            "scenario_id": task.scenario_id,
            "task_dir": str(task_dir),
            "nodes": [n.id for n in task.pipeline.nodes],
        })
    else:
        log(f"Task created: {task.id}")
        log(f"  Scenario: {task.scenario_id}")
        log(f"  Directory: {task_dir}")
        log(f"  Nodes: {', '.join(n.id for n in task.pipeline.nodes)}")
        log(f"\nStart with: suite task start {task.id}")
    return 0


def cmd_start(args, container) -> int:
    import asyncio

    from cli.output import log, print_json_ok
    from cli.runner import run_task_to_completion

    task = container.pipeline_service.get_task(args.task_id)
    if not task:
        log(f"Error: Task {args.task_id} not found")
        return 1

    async def _run():
        try:
            result = await run_task_to_completion(
                container,
                args.task_id,
                follow=not args.no_follow,
                timeout=args.timeout,
                quiet=args.quiet,
            )
            return result
        finally:
            await shutdown_container(container, timeout=10.0)

    try:
        result = asyncio.run(_run())
    except Exception as exc:
        log(f"Error: {exc}")
        return 1

    if args.json:
        print_json_ok(_task_to_dict(result))
    else:
        log(f"\nTask {result.id}: {result.status.value.upper()}")
        log(f"  Directory: {container.task_repository.task_dir(result.id)}")
    return 0 if result.status.value == "completed" else 1


def cmd_status(args, container) -> int:
    from cli.output import log, print_json_ok, print_kv, print_section

    task = container.pipeline_service.get_task(args.task_id)
    if not task:
        log(f"Error: Task {args.task_id} not found")
        return 1

    if args.json:
        print_json_ok(_task_to_dict(task))
        return 0

    status_val = (
        task.status.value if hasattr(task.status, "value") else str(task.status)
    )
    print_section(f"Task: {task.id}")
    print_kv("Scenario", task.scenario_id or "(none)")
    print_kv("Status", status_val)
    print_kv("Agent", (
        task.coding_agent_type.value
        if hasattr(task.coding_agent_type, "value")
        else str(task.coding_agent_type)
    ))
    print_kv("Created", task.created_at)
    print_kv("Started", task.started_at or "(not started)")
    print_kv("Ended", task.ended_at or "(running)")

    print(f"\n  Nodes:")
    for node in task.pipeline.nodes:
        node_status = (
            node.status.value if hasattr(node.status, "value") else str(node.status)
        )
        duration = f"{node.duration_seconds:.1f}s" if node.duration_seconds else ""
        print(f"    [{node.id}] {node.name:<30} {node_status.upper():<12} {duration}")
        if node.error_message:
            print(f"      error: {node.error_message}")

    if task.assets_output_path:
        print(f"\n  Outputs:")
        print(f"    workspace: {task.assets_output_path}")
    return 0


def cmd_list(args, container) -> int:
    from cli.output import log, print_json_ok, print_table

    summaries = container.pipeline_service.list_tasks()

    if args.status:
        summaries = [s for s in summaries if s.status.value == args.status]

    if args.json:
        print_json_ok({"tasks": [_summary_to_dict(s) for s in summaries]})
        return 0

    rows = [
        {
            "id": s.id,
            "scenario": s.scenario_id or "",
            "status": s.status.value,
            "nodes": f"{s.completed_nodes}/{s.total_nodes}",
            "created": str(s.created_at) if s.created_at else "",
        }
        for s in summaries
    ]
    print_table(
        rows,
        [("id", "Task ID"), ("scenario", "Scenario"),
         ("status", "Status"), ("nodes", "Nodes"), ("created", "Created")],
    )
    return 0


def cmd_cancel(args, container) -> int:
    import asyncio

    from cli.output import log, print_json_ok

    async def _run():
        await container.pipeline_service.cancel_task(args.task_id)
        await shutdown_container(container, timeout=10.0)

    try:
        asyncio.run(_run())
    except Exception as exc:
        log(f"Error: {exc}")
        return 1

    if args.json:
        print_json_ok({"task_id": args.task_id, "status": "cancelled"})
    else:
        log(f"Task {args.task_id} cancelled.")
    return 0


def cmd_resume(args, container) -> int:
    import asyncio

    from cli.output import log, print_json_ok
    from cli.runner import run_task_to_completion

    async def _run():
        try:
            await container.pipeline_service.resume_from_failed(args.task_id)
            result = await run_task_to_completion(
                container,
                args.task_id,
                follow=not args.no_follow,
                timeout=args.timeout,
                quiet=args.quiet,
            )
            return result
        finally:
            await shutdown_container(container, timeout=10.0)

    try:
        result = asyncio.run(_run())
    except Exception as exc:
        log(f"Error: {exc}")
        return 1

    if args.json:
        print_json_ok(_task_to_dict(result))
    else:
        log(f"\nTask {result.id}: {result.status.value.upper()}")
    return 0 if result.status.value == "completed" else 1


def cmd_artifacts(args, container) -> int:
    from cli.output import log, print_json_ok, print_table

    task = container.pipeline_service.get_task(args.task_id)
    if not task:
        log(f"Error: Task {args.task_id} not found")
        return 1

    task_dir = container.task_repository.task_dir(task.id)
    artifacts: List[Dict[str, Any]] = []

    nodes = task.pipeline.nodes
    if args.node:
        nodes = [n for n in nodes if n.id == args.node]

    for node in nodes:
        node_dir = task_dir / "nodes" / node.id / "outputs"
        if node_dir.is_dir():
            for path in sorted(node_dir.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(task_dir)
                    artifacts.append({
                        "node_id": node.id,
                        "path": str(rel),
                        "size": path.stat().st_size,
                    })
        # Also check gates
        gates_dir = task_dir / "nodes" / node.id / "gates"
        if gates_dir.is_dir():
            for path in sorted(gates_dir.glob("*.json")):
                rel = path.relative_to(task_dir)
                artifacts.append({
                    "node_id": node.id,
                    "path": str(rel),
                    "size": path.stat().st_size,
                })

    # Workspace
    workspace_dir = task_dir / "workspace"
    if workspace_dir.is_dir():
        for path in sorted(workspace_dir.rglob("*")):
            if path.is_file():
                rel = path.relative_to(task_dir)
                artifacts.append({
                    "node_id": "workspace",
                    "path": str(rel),
                    "size": path.stat().st_size,
                })

    # Reports
    reports_dir = task_dir / "reports"
    if reports_dir.is_dir():
        for path in sorted(reports_dir.glob("*")):
            if path.is_file():
                rel = path.relative_to(task_dir)
                artifacts.append({
                    "node_id": "report",
                    "path": str(rel),
                    "size": path.stat().st_size,
                })

    if args.json:
        print_json_ok({"task_id": args.task_id, "artifacts": artifacts})
        return 0

    if not artifacts:
        log("(no artifacts found)")
        return 0

    print_table(
        artifacts,
        [("node_id", "Node"), ("path", "Path"), ("size", "Size(bytes)")],
    )
    return 0


def cmd_stdout(args, container) -> int:
    from cli.output import log, print_json_ok

    ps = container.pipeline_service
    lines = ps.get_stdout(args.task_id, args.node_id)

    if args.lines and args.lines > 0:
        lines = lines[-args.lines:]

    if args.json:
        print_json_ok({
            "task_id": args.task_id,
            "node_id": args.node_id,
            "lines": lines,
        })
        return 0

    for line in lines:
        print(line)
    return 0

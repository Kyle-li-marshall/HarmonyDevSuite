"""Agent commands — list available coding agents and their capabilities."""
from __future__ import annotations

import argparse
from typing import Any, Dict


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "agent",
        help="List available coding agents",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_list = sub.add_parser("list", help="List all agents")
    p_list.set_defaults(_func=cmd_list, _needs_container=True, _needs_init=True)


def _agent_to_dict(name: str, adapter) -> Dict[str, Any]:
    return {
        "name": name,
        "display_name": getattr(adapter, "display_name", name),
        "capabilities": sorted(adapter.capabilities) if adapter.capabilities else [],
    }


def cmd_list(args, container) -> int:
    registry = container.agent_adapter_registry
    names = registry.list_names()

    if args.json:
        from cli.output import print_json_ok

        agents = []
        for name in names:
            adapter = registry.get(name)
            agents.append(_agent_to_dict(name, adapter))
        print_json_ok({"agents": agents})
        return 0

    from cli.output import print_table

    rows = []
    for name in names:
        adapter = registry.get(name)
        caps = ", ".join(sorted(adapter.capabilities)) if adapter.capabilities else "(none)"
        rows.append({
            "name": name,
            "display_name": getattr(adapter, "display_name", name),
            "capabilities": caps,
        })
    print_table(
        rows,
        [("name", "Name"), ("display_name", "Display Name"),
         ("capabilities", "Capabilities")],
    )
    return 0

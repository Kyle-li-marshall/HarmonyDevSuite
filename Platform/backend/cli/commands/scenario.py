"""Scenario commands — list and show available static workflows."""
from __future__ import annotations

import argparse
from typing import Any, Dict, List


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "scenario",
        help="List and inspect available scenarios",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_list = sub.add_parser("list", help="List all scenarios")
    p_list.add_argument("--group", default=None, help="Filter by group")
    p_list.set_defaults(_func=cmd_list, _needs_container=True, _needs_init=True)

    p_show = sub.add_parser("show", help="Show scenario details")
    p_show.add_argument("scenario_id", help="Scenario ID")
    p_show.set_defaults(_func=cmd_show, _needs_container=True, _needs_init=True)


def _scenario_to_dict(s) -> Dict[str, Any]:
    return {
        "id": s.id,
        "name": s.name,
        "group": s.group,
        "category": s.category,
        "description": s.description,
        "icon": s.icon,
        "color": s.color,
        "enabled": s.enabled,
        "supported_agents": s.supported_agents,
        "inputs": s.inputs,
        "outputs": s.outputs,
    }


def cmd_list(args, container) -> int:
    ss = container.scenario_service
    scenarios = ss.list_scenarios()

    if args.group:
        scenarios = [s for s in scenarios if s.group == args.group]

    if args.json:
        from cli.output import print_json_ok

        print_json_ok({"scenarios": [_scenario_to_dict(s) for s in scenarios]})
        return 0

    from cli.output import print_table

    rows = [
        {
            "group": s.group,
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "agents": ", ".join(s.supported_agents),
        }
        for s in sorted(scenarios, key=lambda x: (x.group, x.id))
    ]
    print_table(
        rows,
        [("group", "Group"), ("id", "ID"), ("name", "Name"),
         ("category", "Category"), ("agents", "Agents")],
    )
    return 0


def cmd_show(args, container) -> int:
    ss = container.scenario_service
    scenario = ss.get_scenario(args.scenario_id)
    if not scenario:
        if args.json:
            from cli.output import print_json_error

            print_json_error("SCENARIO_NOT_FOUND", f"Scenario {args.scenario_id} not found")
        else:
            from cli.output import log

            log(f"Error: Scenario {args.scenario_id} not found")
        return 1

    if args.json:
        from cli.output import print_json_ok

        data = _scenario_to_dict(scenario)
        data["pipeline"] = {
            "inputs": scenario.pipeline.inputs,
            "nodes": [
                {
                    "id": n.id,
                    "name": n.name,
                    "type": n.type,
                    "depends_on": n.depends_on,
                    "skill": n.skill,
                    "outputs": n.outputs,
                    "gates": n.gates,
                    "timeout": n.timeout,
                    "remediation": n.remediation,
                }
                for n in scenario.pipeline.nodes
            ],
            "available_skills": scenario.pipeline.available_skills,
            "available_subagents": scenario.pipeline.available_subagents,
        }
        print_json_ok(data)
        return 0

    from cli.output import print_kv, print_section

    print_section(f"{scenario.icon} {scenario.name}")
    print_kv("ID", scenario.id)
    print_kv("Group", scenario.group)
    print_kv("Category", scenario.category)
    print_kv("Description", scenario.description)
    print_kv("Enabled", scenario.enabled)
    print_kv("Supported Agents", ", ".join(scenario.supported_agents))
    print_kv("Inputs", ", ".join(scenario.inputs) if scenario.inputs else "(none)")
    print_kv("Outputs", ", ".join(scenario.outputs) if scenario.outputs else "(none)")

    print(f"\n  Pipeline Inputs:")
    for name, spec in (scenario.pipeline.inputs or {}).items():
        req = "required" if spec.get("required") else "optional"
        default = spec.get("default", "")
        print(f"    {name}: type={spec.get('type', '?')}, {req}"
              + (f", default={default}" if default else ""))

    print(f"\n  Nodes:")
    for node in scenario.pipeline.nodes:
        deps = ", ".join(node.depends_on) if node.depends_on else "(none)"
        print(f"    [{node.id}] {node.name} ({node.type or 'unknown'})"
              f"  depends_on: {deps}")
        if node.skill:
            print(f"      skill: {node.skill}")
        for out_name, out_spec in (node.outputs or {}).items():
            print(f"      output: {out_name} -> {out_spec.get('path', '?')}")
    return 0

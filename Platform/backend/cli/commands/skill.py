"""Skill commands — list and show installed Skills."""
from __future__ import annotations

import argparse
from typing import Any, Dict


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "skill",
        help="List and inspect installed Skills",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_list = sub.add_parser("list", help="List all Skills")
    p_list.set_defaults(_func=cmd_list, _needs_container=True, _needs_init=True)

    p_show = sub.add_parser("show", help="Show Skill content")
    p_show.add_argument("skill_name", help="Skill name")
    p_show.set_defaults(_func=cmd_show, _needs_container=True, _needs_init=True)


def _skill_to_dict(skill) -> Dict[str, Any]:
    return {
        "name": skill.name,
        "path": str(skill.path),
        "source": skill.source,
        "instructions_length": len(skill.instructions),
        "companion_agents": [ca.name for ca in skill.companion_agents],
    }


def cmd_list(args, container) -> int:
    sm = container.skill_manager
    skills = sm.loaded_skills()

    if args.json:
        from cli.output import print_json_ok

        print_json_ok({"skills": [_skill_to_dict(s) for s in skills]})
        return 0

    from cli.output import print_table

    rows = [
        {
            "name": s.name,
            "source": s.source,
            "path": str(s.path),
        }
        for s in skills
    ]
    print_table(rows, [("name", "Name"), ("source", "Source"), ("path", "Path")])
    return 0


def cmd_show(args, container) -> int:
    sm = container.skill_manager
    skill = sm.resolve(args.skill_name)
    if not skill:
        if args.json:
            from cli.output import print_json_error

            print_json_error("SKILL_NOT_FOUND", f"Skill {args.skill_name} not found")
        else:
            from cli.output import log

            log(f"Error: Skill {args.skill_name} not found")
        return 1

    if args.json:
        from cli.output import print_json_ok

        data = _skill_to_dict(skill)
        data["instructions"] = skill.instructions
        print_json_ok(data)
        return 0

    from cli.output import print_kv, print_section

    print_section(f"Skill: {skill.name}")
    print_kv("Path", skill.path)
    print_kv("Source", skill.source)
    print(f"\n--- SKILL.md ---\n{skill.instructions}")
    return 0

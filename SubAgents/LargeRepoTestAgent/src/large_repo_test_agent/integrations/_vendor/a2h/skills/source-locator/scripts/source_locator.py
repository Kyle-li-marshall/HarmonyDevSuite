#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""源码定位（AST 索引 / 锚点 / 审计） —— 本 skill 的唯一入口脚本。

用法：
    python source_locator.py <子命令> [该子命令自身的参数...]

本文件只做子命令分发；实现在同目录的模块里，那些模块不再单独作入口执行
（各自的 __main__ 块已移除），仅通过本入口调用。
"""
import importlib
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# 子命令 -> (同目录模块名, 注入给该模块的前置子命令；None = 其余参数原样透传)
COMMANDS = {
    "index":                   ("ast_indexer", "index"),
    "check-deps":              ("ast_indexer", "check-deps"),
    "suggest":                 ("anchor_suggester", "suggest"),
    "suggest-batch":           ("anchor_suggester", "suggest-batch"),
    "ledger-init":             ("ledger_writer", "init"),
    "ledger-append":           ("ledger_writer", "append"),
    "batch-append":            ("ledger_writer", "batch-append"),
    "mark-unmatched":          ("ledger_writer", "mark-unmatched"),
    "hints-init":              ("scroll_hints_writer", "init"),
    "upsert":                  ("scroll_hints_writer", "upsert"),
    "mark-consumed":           ("scroll_hints_writer", "mark-consumed"),
    "mark-expired":            ("scroll_hints_writer", "mark-expired"),
    "prune-expired":           ("scroll_hints_writer", "prune-expired"),
    "detect-and-write":        ("scroll_hints_writer", "detect-and-write"),
    "sweep-scan":              ("calibration_checker", "sweep-scan"),
    "audit-children":          ("audit_child_counts", "audit"),
    "audit-children-resolved": ("audit_child_counts", "mark-resolved"),
    "audit-unreached":         ("unreached_activity_audit", "audit"),
    "detect":                  ("precondition_detector", "detect"),
    "detect-resolved":         ("precondition_detector", "mark-resolved"),
    "next-batch":              ("locator_loop", "next-batch"),
    "progress":                ("locator_loop", "progress"),
}

_USAGE = """源码定位（AST 索引 / 锚点 / 审计） —— 单一入口

用法: python source_locator.py <子命令> [参数...]

可用子命令:
    index                   → ast_indexer index
    check-deps              → ast_indexer check-deps
    suggest                 → anchor_suggester suggest
    suggest-batch           → anchor_suggester suggest-batch
    ledger-init             → ledger_writer init
    ledger-append           → ledger_writer append
    batch-append            → ledger_writer batch-append
    mark-unmatched          → ledger_writer mark-unmatched
    hints-init              → scroll_hints_writer init
    upsert                  → scroll_hints_writer upsert
    mark-consumed           → scroll_hints_writer mark-consumed
    mark-expired            → scroll_hints_writer mark-expired
    prune-expired           → scroll_hints_writer prune-expired
    detect-and-write        → scroll_hints_writer detect-and-write
    sweep-scan              → calibration_checker sweep-scan
    audit-children          → audit_child_counts audit
    audit-children-resolved → audit_child_counts mark-resolved
    audit-unreached         → unreached_activity_audit audit
    detect                  → precondition_detector detect
    detect-resolved         → precondition_detector mark-resolved
    next-batch              → locator_loop next-batch
    progress                → locator_loop progress

各子命令的具体参数见对应模块的 --help，例如:
    python source_locator.py index --help
"""


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(_USAGE)
        sys.exit(0)
    cmd = argv[0]
    if cmd not in COMMANDS:
        sys.stderr.write("[ERROR] 未知子命令: %s\n\n%s\n" % (cmd, _USAGE))
        sys.exit(2)
    mod_name, inject = COMMANDS[cmd]
    module = importlib.import_module(mod_name)
    prog = "%s %s" % (os.path.basename(sys.argv[0]), cmd)
    sys.argv = [prog] + ([inject] if inject else []) + argv[1:]
    rc = module.main()
    sys.exit(rc if isinstance(rc, int) else 0)


if __name__ == "__main__":
    main()

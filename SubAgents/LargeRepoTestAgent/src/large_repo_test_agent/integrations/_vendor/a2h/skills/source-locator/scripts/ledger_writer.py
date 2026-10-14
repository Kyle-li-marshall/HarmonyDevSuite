#!/usr/bin/env python3
"""ledger_writer.py

把 sub-agent 决策后的 anchor 原子追加到 code_anchor_index.json。

特性：
- 原子写（tmp + os.replace）
- 文件不存在时自动初始化 schema
- 已存在的 anchor（同 leaf_path）会被覆盖（更新），不会重复
- 维护 stats 字段（total/located/unmatched/high_confidence/medium_confidence）

Usage:
    python ledger_writer.py append \
        --anchor '<anchor_json>' \
        --index-file <path>

    python ledger_writer.py init \
        --index-file <path> \
        --source-root <path>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def _load_index(path: str) -> dict:
    """加载索引；不存在时返回空骨架。"""
    if not os.path.isfile(path):
        return {
            "schema_version": 1,
            "source_root": "",
            "anchors": {},
            "unmatched_paths": [],
            "stats": {
                "total_leaves": 0,
                "located": 0,
                "unmatched": 0,
                "high_confidence": 0,
                "medium_confidence": 0,
            },
        }
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERROR] 加载失败: {e}", file=sys.stderr)
        return {
            "schema_version": 1,
            "source_root": "",
            "anchors": {},
            "unmatched_paths": [],
            "stats": {},
        }


def _save_atomic(data: Any, path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _recompute_stats(index: dict) -> None:
    """重算 stats。"""
    anchors = index.get("anchors", {})
    unmatched = index.get("unmatched_paths", [])
    located = len(anchors)
    high = sum(1 for a in anchors.values() if a.get("confidence") == "high")
    medium = sum(1 for a in anchors.values() if a.get("confidence") == "medium")
    index["stats"] = {
        "total_leaves": located + len(unmatched),
        "located": located,
        "unmatched": len(unmatched),
        "high_confidence": high,
        "medium_confidence": medium,
    }


def _gen_anchor_id(index: dict) -> str:
    """生成下一个 anchor_id。"""
    existing = index.get("anchors", {}).values()
    max_n = 0
    for a in existing:
        aid = a.get("anchor_id", "")
        if aid.startswith("A"):
            try:
                n = int(aid[1:])
                if n > max_n:
                    max_n = n
            except ValueError:
                pass
    return f"A{max_n + 1:03d}"


def append_anchor(anchor: dict, index_file: str) -> dict:
    """追加 anchor 到索引文件（原子操作）。"""
    index = _load_index(index_file)
    leaf_path = anchor.get("leaf_path")
    if not leaf_path:
        raise ValueError("anchor 缺少 leaf_path 字段")

    # 填充元字段
    if not anchor.get("anchor_id"):
        anchor["anchor_id"] = _gen_anchor_id(index)
    if not anchor.get("anchored_at"):
        anchor["anchored_at"] = datetime.now().isoformat(timespec="seconds")

    # 写入（覆盖同 leaf_path 的旧 anchor）
    index.setdefault("anchors", {})[leaf_path] = anchor
    # 同时从 unmatched_paths 中移除（如有）
    if leaf_path in index.get("unmatched_paths", []):
        index["unmatched_paths"] = [p for p in index["unmatched_paths"] if p != leaf_path]

    _recompute_stats(index)
    _save_atomic(index, index_file)
    return index


def mark_unmatched(leaf_path: str, reason: str, index_file: str) -> dict:
    """把 leaf_path 标记为未匹配（从 anchors 移除，加入 unmatched_paths）。"""
    index = _load_index(index_file)
    anchors = index.get("anchors", {})
    if leaf_path in anchors:
        del anchors[leaf_path]
    unmatched = index.setdefault("unmatched_paths", [])
    if leaf_path not in unmatched:
        unmatched.append(leaf_path)
    _recompute_stats(index)
    _save_atomic(index, index_file)
    return index


def init_index(index_file: str, source_root: str = "") -> dict:
    """初始化空索引文件。"""
    index = {
        "schema_version": 1,
        "source_root": source_root,
        "anchors": {},
        "unmatched_paths": [],
        "stats": {
            "total_leaves": 0,
            "located": 0,
            "unmatched": 0,
            "high_confidence": 0,
            "medium_confidence": 0,
        },
    }
    _save_atomic(index, index_file)
    return index


def batch_append(anchors: list[dict], index_file: str) -> dict:
    """批量追加 anchor（一次原子写，比逐个 append 高效）。

    Args:
        anchors: 多个 anchor dict（每个必须含 leaf_path）
        index_file: 索引文件路径

    Returns:
        更新后的 index dict
    """
    index = _load_index(index_file)
    existing_anchors = index.setdefault("anchors", {})
    existing_unmatched = index.setdefault("unmatched_paths", [])

    new_count = 0
    update_count = 0
    for anchor in anchors:
        leaf_path = anchor.get("leaf_path")
        if not leaf_path:
            continue
        if not anchor.get("anchor_id"):
            anchor["anchor_id"] = _gen_anchor_id(index)
        if not anchor.get("anchored_at"):
            anchor["anchored_at"] = datetime.now().isoformat(timespec="seconds")
        if leaf_path in existing_anchors:
            update_count += 1
        else:
            new_count += 1
        existing_anchors[leaf_path] = anchor
        if leaf_path in existing_unmatched:
            existing_unmatched.remove(leaf_path)

    _recompute_stats(index)
    _save_atomic(index, index_file)
    print(f"[OK] batch-append: 新增 {new_count} / 更新 {update_count}", file=sys.stderr)
    print(f"     stats: {index['stats']}", file=sys.stderr)
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description="anchor 索引原子写入器")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_append = sub.add_parser("append", help="追加 anchor")
    p_append.add_argument("--anchor", required=True, help="anchor JSON 字符串")
    p_append.add_argument("--index-file", required=True)

    p_batch = sub.add_parser("batch-append", help="⭐ 批量追加（一次原子写，配合 watch 模式）")
    p_batch.add_argument("--anchors-file", required=True,
                         help='批量 anchor JSON 文件路径（list[dict]）')
    p_batch.add_argument("--index-file", required=True)

    p_unmatch = sub.add_parser("mark-unmatched", help="标记为未匹配")
    p_unmatch.add_argument("--leaf-path", required=True)
    p_unmatch.add_argument("--reason", default="")
    p_unmatch.add_argument("--index-file", required=True)

    p_init = sub.add_parser("init", help="初始化空索引")
    p_init.add_argument("--index-file", required=True)
    p_init.add_argument("--source-root", default="")

    args = parser.parse_args()

    if args.cmd == "append":
        try:
            anchor = json.loads(args.anchor)
        except json.JSONDecodeError as e:
            print(f"[ERROR] anchor JSON 解析失败: {e}", file=sys.stderr)
            return 1
        index = append_anchor(anchor, args.index_file)
        print(f"[OK] 已追加 anchor: {anchor.get('leaf_path')} -> {anchor.get('source_file')}")
        print(f"     stats: {index['stats']}")
        return 0

    if args.cmd == "batch-append":
        if not os.path.isfile(args.anchors_file):
            print(f"[ERROR] anchors 文件不存在: {args.anchors_file}", file=sys.stderr)
            return 1
        try:
            with open(args.anchors_file, "r", encoding="utf-8") as f:
                anchors = json.load(f)
            if not isinstance(anchors, list):
                print(f"[ERROR] anchors 必须是 JSON 数组", file=sys.stderr)
                return 1
        except (OSError, json.JSONDecodeError) as e:
            print(f"[ERROR] anchors 加载失败: {e}", file=sys.stderr)
            return 1
        batch_append(anchors, args.index_file)
        return 0

    if args.cmd == "mark-unmatched":
        index = mark_unmatched(args.leaf_path, args.reason, args.index_file)
        print(f"[OK] 已标记未匹配: {args.leaf_path}")
        print(f"     stats: {index['stats']}")
        return 0

    if args.cmd == "init":
        index = init_index(args.index_file, args.source_root)
        print(f"[OK] 已初始化: {args.index_file}")
        return 0

    return 1

#!/usr/bin/env python3
"""
ArkTS Code Review - 规则陈旧检测工具

用途：
  检测 arkts_code_check_references/ 中的来源文档是否发生变更，
  并定位哪些检测规则可能需要同步更新。

用法：
  python tools/check_staleness.py           # 检查是否有文档变更
  python tools/check_staleness.py --update  # 更新哈希快照
  python tools/check_staleness.py --report  # 输出完整规则-文档映射表
  python tools/check_staleness.py --init    # 首次初始化（等同 --update）

工作流：
  1. 参考文档更新后，运行本脚本查看受影响规则
  2. 阅读变更文档的对应章节，修改对应 detect_* 方法
  3. 运行 python tools/check_staleness.py --update 刷新哈希
  4. 更新 rules_registry.yaml 中对应规则的 last_reviewed 字段
"""

import sys
import json
import hashlib
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any

# 不依赖外部库（使用内置 re 解析 YAML 子集）
import re


# ── 路径配置 ──────────────────────────────────────────────────────────────────

SKILL_ROOT = Path(__file__).parent.parent   # skill/arkts-code-check/
REGISTRY_FILE = Path(__file__).parent / "rules_registry.yaml"
HASHES_FILE = Path(__file__).parent / "doc_hashes.json"


# ── 工具函数 ──────────────────────────────────────────────────────────────────

def sha256_file(path: Path) -> str:
    """计算文件 SHA-256 哈希值"""
    h = hashlib.sha256()
    try:
        h.update(path.read_bytes())
    except FileNotFoundError:
        return "FILE_NOT_FOUND"
    return h.hexdigest()


def load_registry() -> List[Dict[str, Any]]:
    """
    加载规则注册表（轻量 YAML 解析，无外部依赖）。

    本解析器仅处理 rules_registry.yaml 使用的 YAML 子集：
    - 顶层键值对（str: str / int）
    - rules: 列表，每个元素为 mapping
    - 每个 rule 的字段：str/null/list(str) 类型
    - source_docs: 列表，每个元素含 path: 和 section: 字段
    """
    if not REGISTRY_FILE.exists():
        print(f"错误：找不到规则注册表 {REGISTRY_FILE}")
        sys.exit(1)

    content = REGISTRY_FILE.read_text(encoding="utf-8")
    rules: List[Dict[str, Any]] = []
    current_rule: Dict[str, Any] = {}
    in_rules_block = False
    in_source_docs = False
    current_source: Dict[str, str] = {}

    for raw_line in content.splitlines():
        line = raw_line.rstrip()
        stripped = line.lstrip()

        # 进入 rules: 列表
        if stripped == "rules:":
            in_rules_block = True
            continue

        if not in_rules_block:
            continue

        # 新 rule 条目（顶层列表项）
        if re.match(r'^  - id:', line):
            if current_rule:
                if current_source:
                    current_rule.setdefault("source_docs", []).append(current_source)
                    current_source = {}
                rules.append(current_rule)
            current_rule = {}
            in_source_docs = False
            m = re.match(r'^  - id:\s*"?([^"\n]+)"?\s*$', line)
            if m:
                current_rule["id"] = m.group(1).strip()
            continue

        # source_docs 块
        if re.match(r'^\s+source_docs:', line):
            in_source_docs = True
            continue

        # source_docs 列表项（path:）
        if in_source_docs and re.match(r'^\s+- path:', line):
            if current_source:
                current_rule.setdefault("source_docs", []).append(current_source)
            current_source = {}
            m = re.match(r'^\s+- path:\s*"?([^"\n]+)"?\s*$', line)
            if m:
                current_source["path"] = m.group(1).strip()
            continue

        # source_docs section
        if in_source_docs and re.match(r'^\s+section:', line):
            m = re.match(r'^\s+section:\s*"?([^"\n]+)"?\s*$', line)
            if m:
                current_source["section"] = m.group(1).strip()
            continue

        # 退出 source_docs（遇到其他非缩进字段）
        if in_source_docs and re.match(r'^    \w', line) and not re.match(r'^      ', line):
            if current_source:
                current_rule.setdefault("source_docs", []).append(current_source)
                current_source = {}
            in_source_docs = False

        # 普通字段（rule 属性）
        if current_rule is not None and re.match(r'^    \w', line):
            field_match = re.match(r'^    (\w+):\s*(.*)\s*$', line)
            if field_match:
                key = field_match.group(1)
                val = field_match.group(2).strip().strip('"')
                if key not in ("source_docs",):
                    current_rule[key] = val if val not in ("null", "") else None

    # 收尾：保存最后一个 rule
    if current_rule:
        if current_source:
            current_rule.setdefault("source_docs", []).append(current_source)
        rules.append(current_rule)

    return rules


def load_hashes() -> Dict[str, Any]:
    """加载哈希快照，不存在时返回空字典"""
    if not HASHES_FILE.exists():
        return {}
    with HASHES_FILE.open(encoding="utf-8") as f:
        return json.load(f)


def save_hashes(hashes: Dict[str, Any]) -> None:
    """保存哈希快照"""
    hashes["_generated"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    hashes["_description"] = (
        "来源文档的 SHA-256 快照，由 check_staleness.py --update 生成。"
        "请将此文件提交到 git，以便追踪文档变更历史。"
    )
    with HASHES_FILE.open("w", encoding="utf-8") as f:
        json.dump(hashes, f, ensure_ascii=False, indent=2)
    print(f"✓ 哈希快照已写入 {HASHES_FILE.relative_to(SKILL_ROOT.parent)}")


def build_doc_to_rules_map(rules: List[Dict]) -> Dict[str, List[Dict]]:
    """构建 文档路径 → 规则列表 的映射"""
    doc_map: Dict[str, List[Dict]] = {}
    for rule in rules:
        for src in rule.get("source_docs", []):
            doc_path = src["path"]
            doc_map.setdefault(doc_path, []).append(rule)
    return doc_map


# ── 核心命令 ──────────────────────────────────────────────────────────────────

def cmd_check(rules: List[Dict], hashes: Dict) -> int:
    """检查是否有文档变更，返回变更文档数量"""
    if not hashes:
        print("⚠  尚无哈希快照，请先运行：python tools/check_staleness.py --init")
        return 0

    doc_map = build_doc_to_rules_map(rules)
    stale_docs: List[Dict] = []

    for doc_path, meta in hashes.items():
        if doc_path.startswith("_"):
            continue   # 跳过元信息字段
        abs_path = SKILL_ROOT / doc_path
        current_hash = sha256_file(abs_path)

        if current_hash != meta.get("sha256", ""):
            stale_docs.append({
                "path": doc_path,
                "old_hash": meta.get("sha256", "(无)"),
                "new_hash": current_hash,
                "affects_rules": doc_map.get(doc_path, []),
            })

    if not stale_docs:
        print("✓ 所有来源文档未变更，检测规则无需更新。")
        return 0

    print(f"\n{'='*60}")
    print(f"⚠  发现 {len(stale_docs)} 个文档已变更，以下规则可能需要更新：")
    print(f"{'='*60}")

    for item in stale_docs:
        print(f"\n  文档: {item['path']}")
        if item["new_hash"] == "FILE_NOT_FOUND":
            print(f"  状态: ⛔ 文件已删除或路径变更")
        else:
            print(f"  状态: 📝 内容已变更")

        affected = item["affects_rules"]
        if affected:
            print(f"  影响规则:")
            for rule in affected:
                print(f"    → {rule['id']:15s} [{rule['title']}]")
                print(f"       实现: {rule['detector']}.{rule['method']}")
        else:
            print(f"  影响规则: (无规则直接引用此文档)")

    print(f"\n{'─'*60}")
    print(f"处理步骤：")
    print(f"  1. 阅读上述文档的变更内容（可用 git diff 查看）")
    print(f"  2. 修改对应 detect_* 方法中的检测逻辑")
    print(f"  3. 运行：python tools/check_staleness.py --update")
    print(f"  4. 更新 rules_registry.yaml 中对应规则的 last_reviewed 字段")
    return len(stale_docs)


def cmd_update(rules: List[Dict]) -> None:
    """更新哈希快照（扫描所有 source_docs 并重新计算哈希）"""
    doc_map = build_doc_to_rules_map(rules)
    new_hashes: Dict[str, Any] = {}
    missing: List[str] = []

    print(f"正在扫描 {len(doc_map)} 个来源文档...")

    for doc_path, affected_rules in sorted(doc_map.items()):
        abs_path = SKILL_ROOT / doc_path
        current_hash = sha256_file(abs_path)

        if current_hash == "FILE_NOT_FOUND":
            missing.append(doc_path)
            status = "⚠ 未找到"
        else:
            status = "✓"

        new_hashes[doc_path] = {
            "sha256": current_hash,
            "last_checked": datetime.now().strftime("%Y-%m-%d"),
            "affects_rules": [r["id"] for r in affected_rules],
        }
        print(f"  {status} {doc_path}")

    if missing:
        print(f"\n⚠  以下 {len(missing)} 个文档在 rules_registry.yaml 中引用，但实际不存在：")
        for path in missing:
            print(f"   - {path}")
        print("   请检查 rules_registry.yaml 中的 source_docs 路径是否正确。")

    save_hashes(new_hashes)
    print(f"\n共处理 {len(doc_map)} 个来源文档，覆盖 {len(rules)} 条规则。")


def cmd_report(rules: List[Dict], hashes: Dict) -> None:
    """输出完整的规则-文档映射表"""
    print(f"\n{'='*70}")
    print(f"ArkTS Code Review 规则注册表（共 {len(rules)} 条规则）")
    print(f"{'='*70}")

    # 按 detector 分组
    by_detector: Dict[str, List[Dict]] = {}
    for rule in rules:
        det = rule.get("detector", "Unknown")
        by_detector.setdefault(det, []).append(rule)

    for detector, det_rules in by_detector.items():
        print(f"\n── {detector} ({len(det_rules)} 条) ──")
        for rule in det_rules:
            print(f"\n  {rule['id']:15s} {rule['title']}")
            print(f"  方法: {rule['method']}")
            if rule.get("applies_to"):
                print(f"  仅限: {rule['applies_to']}")
            if rule.get("notes"):
                notes = rule["notes"].strip().replace("\n", "\n           ")
                print(f"  备注: {notes}")
            src_docs = rule.get("source_docs", [])
            if src_docs:
                print(f"  来源文档:")
                for src in src_docs:
                    path = src["path"]
                    section = src.get("section", "")
                    exists = (SKILL_ROOT / path).exists()
                    status = "✓" if exists else "⚠ 不存在"
                    hash_info = ""
                    if path in hashes and not path.startswith("_"):
                        stored = hashes[path].get("sha256", "")
                        current = sha256_file(SKILL_ROOT / path)
                        if stored and stored != current:
                            hash_info = " [已变更]"
                    print(f"    {status} {path}")
                    if section:
                        print(f"       章节: {section}{hash_info}")
            else:
                print(f"  来源文档: (未配置)")

    print(f"\n{'='*70}")
    print(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


# ── 入口 ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="ArkTS Code Review 规则陈旧检测工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python tools/check_staleness.py           检查文档变更
  python tools/check_staleness.py --update  更新哈希快照
  python tools/check_staleness.py --report  查看完整规则映射
  python tools/check_staleness.py --init    首次初始化快照
        """
    )
    parser.add_argument("--update", action="store_true", help="更新哈希快照")
    parser.add_argument("--init", action="store_true", help="首次初始化（同 --update）")
    parser.add_argument("--report", action="store_true", help="输出完整规则-文档映射表")
    args = parser.parse_args()

    rules = load_registry()
    hashes = load_hashes()

    print(f"规则注册表：{REGISTRY_FILE.relative_to(SKILL_ROOT.parent)}")
    print(f"规则总数：{len(rules)} 条")

    if args.update or args.init:
        cmd_update(rules)
    elif args.report:
        cmd_report(rules, hashes)
    else:
        # 默认：检查变更
        stale_count = cmd_check(rules, hashes)
        if stale_count > 0:
            sys.exit(1)   # 非零退出码，便于 CI 集成


if __name__ == "__main__":
    main()

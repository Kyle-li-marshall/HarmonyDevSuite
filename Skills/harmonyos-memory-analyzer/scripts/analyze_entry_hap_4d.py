#!/usr/bin/env python3
"""
entry.hap 四维分析脚本

基于 MemoryAnalyzer 的四维分析模型，独立生成 entry.hap 专项报告：
1. 内存影响面（链级去重）
2. 实际分配者分布
3. ArkTS 入口函数聚类
4. Top 5 入口函数的分配者明细

用法:
    python3 analyze_entry_hap_4d.py <db_file> [-o report.md]
"""

import argparse
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from analyze_memory_enhanced import MemoryAnalyzer


def generate_report(db_path: str, output_path: str = None) -> str:
    analyzer = MemoryAnalyzer(db_path, verbose=True)

    report = []
    report.append("# entry.hap 四维分析报告")
    report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"\n数据库: {db_path}")
    report.append("\n---\n")

    entry_dedup = analyzer.get_entry_hap_dedup_total()

    if entry_dedup['chains'] == 0:
        report.append("- 未检测到 entry.hap 相关内存分配")
        report_text = "\n".join(report)
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
        return report_text

    report.append("## 1. 内存影响面（链级去重，全类型）\n")
    report.append("> 全栈包含 entry.hap 的调用链，按 callchain_id 去重，统计所有内存类型。")
    report.append("> 一条调用链上 entry.hap 可能出现多次（ArkTS 帧与 stateMgmt.abc 交替），")
    report.append("> 必须按 callchain_id 去重，否则会导致数倍膨胀。\n")

    report.append("### 1.1 总量\n")
    report.append("| 指标 | 数值 |")
    report.append("|------|------|")
    report.append(f"| 涉及调用链数 | {entry_dedup['chains']:,} |")
    report.append(f"| 全量调用链数 | {entry_dedup['total_chains']:,} |")
    report.append(f"| 链占比 | {entry_dedup['chain_ratio']:.1f}% |")
    report.append(f"| 总申请量 | {entry_dedup['total_apply']/(1024*1024):.2f} MB |")
    report.append(f"| 总释放量 | {entry_dedup['total_release']/(1024*1024):.2f} MB |")
    report.append(f"| **总净增量** | **{entry_dedup['net_increase']/(1024*1024):.2f} MB** |")
    report.append(f"| 释放率 | {entry_dedup['release_rate']:.1f}% |")

    by_type = entry_dedup.get('by_type', [])
    if by_type:
        report.append("\n### 1.2 按内存类型分列\n")
        report.append("> ⚠️ arkts_heap 与 malloc 可能追踪同一块内存的不同视角，不应简单相加。")
        report.append("> so_loading 的 release 语义不同（dlclose），净增量 = 申请量是正常的。\n")
        report.append("| 类型 | 说明 | 链数 | 申请量 | 释放量 | **净增量** | 释放率 |")
        report.append("|------|------|------|--------|--------|-----------|--------|")
        for t in by_type:
            overlap = ""
            if t['type_name'] == 'arkts_heap':
                overlap = " ⚠️ 可能与 malloc 重叠"
            elif t['type_name'] == 'so_loading':
                overlap = " （dlclose 不释放）"
            report.append(f"| {t['type_name']} | {t['type_desc']}{overlap} | "
                        f"{t['chains']:,} | "
                        f"{t['total_apply']/(1024*1024):.2f} MB | "
                        f"{t['total_release']/(1024*1024):.2f} MB | "
                        f"**{t['net_increase']/(1024*1024):.2f} MB** | "
                        f"{t['release_rate']:.1f}% |")

    report.append("\n## 2. 实际分配者分布\n")
    report.append("> entry.hap 触发的内存，最终由谁执行分配？（归属帧聚合）")
    report.append("> 由于 ArkTS 调用栈结构（ArkTS → JS Runtime → NAPI → Native），")
    report.append("> 归属帧几乎不会落在 entry.hap 上，而是落在系统 SO 上。\n")

    attr_dist = analyzer.get_entry_hap_attribution_distribution(limit=15)
    if attr_dist:
        report.append("| 实际分配者 | 链数 | 占比 | 申请量 | **净增量** | 释放率 |")
        report.append("|-------------|------|------|--------|-----------|--------|")
        for a in attr_dist:
            attr_name = a['attr_file'][-55:] if len(a['attr_file']) > 55 else a['attr_file']
            report.append(f"| {attr_name} | {a['chain_count']:,} | "
                        f"{a['chain_ratio']:.1f}% | "
                        f"{a['total_apply']/(1024*1024):.2f} MB | "
                        f"**{a['net_increase']/(1024*1024):.2f} MB** | "
                        f"{a['release_rate']:.1f}% |")
    else:
        report.append("- 无数据")

    report.append("\n## 3. ArkTS 入口函数聚类\n")
    report.append("> 按 depth=0 的 entry.hap 帧聚合。")
    report.append("> 优化排名靠前的入口函数，可砍掉其下所有分配链。\n")

    clusters = analyzer.get_entry_hap_entry_function_clusters(limit=30)
    if clusters:
        report.append("| # | 入口函数 | 源码位置 | 链数 | 申请量 | **净增量** | 释放率 |")
        report.append("|---|---------|---------|------|--------|-----------|--------|")
        for i, c in enumerate(clusters, 1):
            report.append(f"| {i} | {c['entry_func']} | {c['source_info']} | "
                        f"{c['chain_count']:,} | "
                        f"{c['total_apply']/(1024*1024):.2f} MB | "
                        f"**{c['net_increase']/(1024*1024):.2f} MB** | "
                        f"{c['release_rate']:.1f}% |")
    else:
        report.append("- 无数据")

    report.append("\n## 4. Top 入口函数的分配者明细\n")
    report.append("> 每个入口函数下，内存实际由谁分配？帮助定位具体优化方向。\n")

    top_n = min(10, len(clusters)) if clusters else 0
    for c in clusters[:top_n]:
        func_name = c['entry_func']
        report.append(f"### {func_name}\n")
        report.append(f"- 链数: {c['chain_count']:,}")
        report.append(f"- 净增量: **{c['net_increase']/(1024*1024):.2f} MB**")
        report.append(f"- 释放率: {c['release_rate']:.1f}%")
        if c['source_info']:
            report.append(f"- 源码: `{c['source_info']}`")
        report.append("")

        sub_attr = analyzer.get_entry_hap_entry_func_attribution(func_name, limit=8)
        if sub_attr:
            report.append("**分配者分布：**\n")
            report.append("| 分配者 | 链数 | 申请量 | 净增量 |")
            report.append("|--------|------|--------|--------|")
            for sa in sub_attr:
                report.append(f"| {sa['attr_file']} | {sa['chain_count']:,} | "
                            f"{sa['total_apply']/(1024*1024):.2f} MB | "
                            f"{sa['net_increase']/(1024*1024):.2f} MB |")
        report.append("")

        variants = analyzer.get_entry_func_callchain_variants(func_name, limit=10)
        if variants:
            report.append(f"**不同调用链变体（Top {len(variants)}）：**\n")
            report.append("> 同一入口函数下，ArkTS 代码可能走不同的调用路径。以下按净增量排序。\n")
            report.append("| # | ArkTS 调用路径 | 链数 | 申请量 | **净增量** | 释放率 |")
            report.append("|---|---------------|------|--------|-----------|--------|")
            for j, v in enumerate(variants, 1):
                report.append(f"| {j} | {v['signature']} | "
                            f"{v['variant_chains']:,} | "
                            f"{v['total_apply']/(1024*1024):.2f} MB | "
                            f"**{v['net_increase']/(1024*1024):.2f} MB** | "
                            f"{v['release_rate']:.1f}% |")
            
            unreleased = [v for v in variants if v['release_rate'] == 0]
            if unreleased:
                report.append(f"\n**⚠️ 完全未释放的调用链变体（{len(unreleased)} 条）：**\n")
                report.append("> 以下调用路径在 trace 期间完全没有释放，可能存在内存泄漏。\n")
                for v in unreleased:
                    report.append(f"- `{v['signature']}` — {v['variant_chains']:,} 链，"
                                f"净增量 **{v['net_increase']/(1024*1024):.2f} MB**")
        report.append("")

        top_chain = analyzer.get_entry_func_top_callchain(func_name)
        if top_chain:
            report.append(f"**净增量最大调用链 #{top_chain['callchain_id']}**"
                        f"（申请 {top_chain['total_apply']/(1024*1024):.2f} MB，"
                        f"净增量 {top_chain['net_increase']/(1024*1024):.2f} MB，"
                        f"释放率 {top_chain['release_rate']:.1f}%）\n")
            report.append("```")
            for frame in top_chain['frames']:
                indent = "  " * frame['depth']
                lib_name = frame.get('file', '')
                sym = frame.get('symbolized') or frame.get('symbol', '??')
                offset = frame.get('offset', '')
                if offset:
                    report.append(f"{indent}depth={frame['depth']} | {offset} | {lib_name}")
                    if frame.get('symbolized'):
                        report.append(f"    → {frame['symbolized']}")
                else:
                    report.append(f"{indent}depth={frame['depth']} | {lib_name} | {sym}")
            report.append("```\n")

    report.append("\n---\n")
    report.append("*报告由 analyze_entry_hap_4d.py 生成（四维分析模型）*")

    report_text = "\n".join(report)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"报告已保存到: {output_path}")

    return report_text


def main():
    parser = argparse.ArgumentParser(description='entry.hap 四维分析')
    parser.add_argument('db_file', help='memory.db 文件路径')
    parser.add_argument('-o', '--output', help='输出报告路径')
    args = parser.parse_args()

    if not Path(args.db_file).exists():
        print(f"错误: 数据库文件不存在: {args.db_file}")
        sys.exit(1)

    generate_report(args.db_file, args.output)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
批量阻塞率分析脚本

分析多个 trace 数据库，计算平均值和标准差
"""

import argparse
import sqlite3
import os
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass
import statistics


@dataclass
class BlockingResult:
    """单个 trace 的阻塞率结果"""
    db_file: str
    anchor_ts: int
    blocking_rate: float
    blocking_dur_ms: float
    main_exclusive_rate: float
    parallel_rate: float
    idle_rate: float

    def to_dict(self):
        return {
            'db_file': self.db_file,
            'anchor_ts': self.anchor_ts,
            'blocking_rate': self.blocking_rate,
            'blocking_dur_ms': self.blocking_dur_ms,
            'main_exclusive_rate': self.main_exclusive_rate,
            'parallel_rate': self.parallel_rate,
            'idle_rate': self.idle_rate
        }


def find_threads(db_path: str) -> Optional[Dict]:
    """查找主线程和 TARO_JS 线程"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 查找主线程 (com.jd.hm.mall)
    cursor.execute("""
        SELECT tid, name FROM thread
        WHERE name LIKE 'com.jd.hm.mall' AND is_main_thread = 1
        LIMIT 1
    """)
    main_row = cursor.fetchone()

    if not main_row:
        conn.close()
        return None

    main_tid = main_row['tid']

    # 查找 TARO_JS 线程
    cursor.execute("""
        SELECT tid, name FROM thread
        WHERE name LIKE 'TARO_JS%'
        ORDER BY tid
        LIMIT 1
    """)
    js_row = cursor.fetchone()

    if not js_row:
        conn.close()
        return None

    js_tid = js_row['tid']
    js_name = js_row['name']

    conn.close()
    return {
        'main_tid': main_tid,
        'js_tid': js_tid,
        'js_name': js_name
    }


def find_anchor(db_path: str, main_tid: int) -> Optional[int]:
    """查找点击事件锚点"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.ts as anchor_ts
        FROM callstack c
        WHERE c.name LIKE 'H:DispatchTouchEvent%type=1%'
          AND c.callid = (SELECT id FROM thread WHERE tid = ? AND is_main_thread = 1)
        ORDER BY c.ts
        LIMIT 1
    """, (main_tid,))

    row = cursor.fetchone()
    conn.close()

    return row[0] if row else None


def calculate_blocking_rate(db_path: str, main_tid: int, js_tid: int,
                             anchor_ts: int, window_s: float) -> BlockingResult:
    """计算阻塞率"""
    conn = sqlite3.connect(db_path)
    window_ns = int(window_s * 1000000000)
    start_ts = anchor_ts
    end_ts = anchor_ts + window_ns

    # 计算各场景重叠
    scenarios = [
        ('blocking', 'S', 'Running'),
        ('main_exclusive', 'Running', 'S'),
        ('parallel', 'Running', 'Running'),
        ('idle', 'S', 'S'),
    ]

    results = {}

    for scenario_name, main_state, js_state in scenarios:
        sql = f"""
        WITH window AS (
            SELECT {start_ts} as start_ts, {end_ts} as end_ts
        ),
        main AS (
            SELECT
                MAX(ts, (SELECT start_ts FROM window)) as seg_start,
                MIN(ts + dur, (SELECT end_ts FROM window)) as seg_end
            FROM thread_state
            WHERE tid = {main_tid} AND state = '{main_state}'
              AND ts + dur > (SELECT start_ts FROM window)
              AND ts < (SELECT end_ts FROM window)
        ),
        js AS (
            SELECT
                MAX(ts, (SELECT start_ts FROM window)) as seg_start,
                MIN(ts + dur, (SELECT end_ts FROM window)) as seg_end
            FROM thread_state
            WHERE tid = {js_tid} AND state = '{js_state}'
              AND ts + dur > (SELECT start_ts FROM window)
              AND ts < (SELECT end_ts FROM window)
        ),
        overlap AS (
            SELECT
                MIN(m.seg_end, j.seg_end) - MAX(m.seg_start, j.seg_start) as overlap_dur
            FROM main m
            JOIN js j
            WHERE m.seg_end > j.seg_start AND j.seg_end > m.seg_start
        )
        SELECT COALESCE(SUM(overlap_dur), 0) as overlap_dur
        FROM overlap
        WHERE overlap_dur > 0
        """

        cursor = conn.cursor()
        cursor.execute(sql)
        row = cursor.fetchone()
        dur_ns = row[0] if row else 0
        rate = dur_ns * 100.0 / window_ns
        results[scenario_name] = {'dur_ns': dur_ns, 'rate': rate}

    conn.close()

    return BlockingResult(
        db_file=db_path,
        anchor_ts=anchor_ts,
        blocking_rate=results['blocking']['rate'],
        blocking_dur_ms=results['blocking']['dur_ns'] / 1000000.0,
        main_exclusive_rate=results['main_exclusive']['rate'],
        parallel_rate=results['parallel']['rate'],
        idle_rate=results['idle']['rate']
    )


def analyze_directory(dir_path: str, window_s: float = 2.0) -> List[BlockingResult]:
    """分析目录下所有数据库"""
    results = []

    # 找到所有 .db 文件
    db_files = sorted(Path(dir_path).glob('*.db'))

    for db_file in db_files:
        print(f"分析: {db_file.name}")

        threads = find_threads(str(db_file))
        if not threads:
            print(f"  跳过: 无法找到线程信息")
            continue

        anchor = find_anchor(str(db_file), threads['main_tid'])
        if not anchor:
            print(f"  跳过: 无法找到点击事件锚点")
            continue

        print(f"  主线程: tid={threads['main_tid']}")
        print(f"  JS线程: tid={threads['js_tid']} ({threads['js_name']})")
        print(f"  锚点: {anchor}")

        result = calculate_blocking_rate(
            str(db_file),
            threads['main_tid'],
            threads['js_tid'],
            anchor,
            window_s
        )
        results.append(result)
        print(f"  阻塞率: {result.blocking_rate:.2f}%")

    return results


def generate_report(base_results: List[BlockingResult],
                    dongjs_results: List[BlockingResult],
                    window_s: float,
                    output_path: str = None) -> str:
    """生成对比报告"""
    report = []

    report.append("# 批量阻塞率分析报告（基于点击事件锚点）")
    report.append(f"\n生成时间: {os.popen('date').read().strip()}")
    report.append(f"分析窗口: {window_s} 秒")
    report.append("")

    # 基础版本详细结果
    report.append("## taro_base_trace 详细结果\n")
    report.append(f"分析数量: {len(base_results)} 个 trace")
    report.append("")
    report.append("| Trace 文件 | 锚点时间戳 | 阻塞时间(ms) | 阻塞率 | 主线程独占 | 并行 | 空闲 |")
    report.append("|------------|-----------|-------------|--------|-----------|------|------|")
    for r in base_results:
        fname = Path(r.db_file).name
        report.append(f"| {fname[:30]} | {r.anchor_ts} | {r.blocking_dur_ms:.2f} | {r.blocking_rate:.2f}% | {r.main_exclusive_rate:.2f}% | {r.parallel_rate:.2f}% | {r.idle_rate:.2f}% |")
    report.append("")

    # 基础版本统计
    if base_results:
        base_blocking = [r.blocking_rate for r in base_results]
        report.append("### taro_base_trace 统计\n")
        report.append(f"| 指标 | 数值 |")
        report.append("|------|------|")
        report.append(f"| **平均阻塞率** | **{statistics.mean(base_blocking):.2f}%** |")
        report.append(f"| 标准差 | {statistics.stdev(base_blocking):.2f}% |")
        report.append(f"| 最小值 | {min(base_blocking):.2f}% |")
        report.append(f"| 最大值 | {max(base_blocking):.2f}% |")
        report.append("")

    # dongjs-opt版本详细结果
    report.append("## taro_dongjs_opt_trace 详细结果\n")
    report.append(f"分析数量: {len(dongjs_results)} 个 trace")
    report.append("")
    report.append("| Trace 文件 | 锚点时间戳 | 阻塞时间(ms) | 阻塞率 | 主线程独占 | 并行 | 空闲 |")
    report.append("|------------|-----------|-------------|--------|-----------|------|------|")
    for r in dongjs_results:
        fname = Path(r.db_file).name
        report.append(f"| {fname[:30]} | {r.anchor_ts} | {r.blocking_dur_ms:.2f} | {r.blocking_rate:.2f}% | {r.main_exclusive_rate:.2f}% | {r.parallel_rate:.2f}% | {r.idle_rate:.2f}% |")
    report.append("")

    # dongjs-base版本统计
    if dongjs_results:
        dongjs_blocking = [r.blocking_rate for r in dongjs_results]
        report.append("### taro_dongjs_opt_trace 统计\n")
        report.append(f"| 指标 | 数值 |")
        report.append("|------|------|")
        report.append(f"| **平均阻塞率** | **{statistics.mean(dongjs_blocking):.2f}%** |")
        if len(dongjs_blocking) >= 2:
            report.append(f"| 标准差 | {statistics.stdev(dongjs_blocking):.2f}% |")
        else:
            report.append(f"| 标准差 | N/A (仅1样本) |")
        report.append(f"| 最小值 | {min(dongjs_blocking):.2f}% |")
        report.append(f"| 最大值 | {max(dongjs_blocking):.2f}% |")
        report.append("")

    # 对比汇总
    report.append("## 平均值对比\n")
    report.append("| 版本 | 平均阻塞率 | 标准差 | 样本数 | 变化 |")
    report.append("|------|-----------|--------|--------|------|")

    if base_results and dongjs_results:
        base_avg = statistics.mean([r.blocking_rate for r in base_results])
        dongjs_avg = statistics.mean([r.blocking_rate for r in dongjs_results])
        diff = base_avg - dongjs_avg
        diff_str = f"↓{diff:.2f}%" if diff > 0 else f"↑{abs(diff):.2f}%"

        base_stdev = statistics.stdev([r.blocking_rate for r in base_results]) if len(base_results) >= 2 else "N/A"
        dongjs_stdev = statistics.stdev([r.blocking_rate for r in dongjs_results]) if len(dongjs_results) >= 2 else "N/A"
        base_stdev_str = f"{base_stdev:.2f}%" if isinstance(base_stdev, float) else base_stdev
        dongjs_stdev_str = f"{dongjs_stdev:.2f}%" if isinstance(dongjs_stdev, float) else dongjs_stdev

        report.append(f"| taro_base_trace | **{base_avg:.2f}%** | {base_stdev_str} | {len(base_results)} | 基准 |")
        report.append(f"| taro_dongjs_opt_trace | **{dongjs_avg:.2f}%** | {dongjs_stdev_str} | {len(dongjs_results)} | {diff_str} |")
        report.append("")

        # 平均阻塞时间对比
        base_dur_avg = statistics.mean([r.blocking_dur_ms for r in base_results])
        dongjs_dur_avg = statistics.mean([r.blocking_dur_ms for r in dongjs_results])
        dur_diff = base_dur_avg - dongjs_dur_avg

        report.append("### 平均阻塞时间对比\n")
        report.append(f"| 版本 | 平均阻塞时间 | 变化 |")
        report.append("|------|-------------|------|")
        report.append(f"| taro_base_trace | {base_dur_avg:.2f}ms | 基准 |")
        report.append(f"| taro_dongjs_opt_trace | {dongjs_dur_avg:.2f}ms | ↓{dur_diff:.2f}ms |")
        report.append("")

    report.append("---")
    report.append("*报告由 batch_blocking_analysis.py 自动生成*")

    report_text = "\n".join(report)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"报告已保存到: {output_path}")

    return report_text


def main():
    parser = argparse.ArgumentParser(description='批量阻塞率分析')
    parser.add_argument('--base-dir', required=True, help='基准版本目录 (taro_base_trace)')
    parser.add_argument('--dongjs-dir', required=True, help='dongjs-base版本目录 (taro_dongjs_opt_trace)')
    parser.add_argument('--window', type=float, default=2.0, help='分析窗口（秒）')
    parser.add_argument('--output', '-o', help='报告输出路径')

    args = parser.parse_args()

    print("=" * 50)
    print("批量阻塞率分析")
    print("=" * 50)

    print(f"\n分析基准版本: {args.base_dir}")
    base_results = analyze_directory(args.base_dir, args.window)

    print(f"\n分析dongjs-opt版本: {args.dongjs_dir}")
    dongjs_results = analyze_directory(args.dongjs_dir, args.window)

    print("\n生成对比报告...")
    report = generate_report(base_results, dongjs_results, args.window, args.output)
    print(report)


if __name__ == '__main__':
    main()
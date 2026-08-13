#!/usr/bin/env python3
"""
线程状态重叠分析脚本

功能：
1. 分析两个线程的状态重叠情况
2. 统计主线程 Sleeping + JS线程 Running 的耗时
3. 统计各种状态组合的时间占比
4. 生成可视化分析报告

用法:
    python3 analyze_thread_overlap.py <db_file> --main <main_tid> --js <js_tid> --output report.md

示例:
    python3 analyze_thread_overlap.py memory.db --main 52646 --js 1184 -o overlap_report.md
"""

import argparse
import sqlite3
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass
from typing import List, Dict, Tuple


@dataclass
class ThreadStateStats:
    """线程状态统计"""
    state: str
    count: int
    total_dur_ns: int

    @property
    def total_dur_ms(self) -> float:
        return self.total_dur_ns / 1000000.0

    @property
    def total_dur_s(self) -> float:
        return self.total_dur_ns / 1000000000.0


@dataclass
class OverlapStats:
    """重叠统计"""
    main_state: str
    js_state: str
    overlap_count: int
    overlap_dur_ns: int

    @property
    def overlap_dur_ms(self) -> float:
        return self.overlap_dur_ns / 1000000.0

    @property
    def overlap_dur_s(self) -> float:
        return self.overlap_dur_ns / 1000000000.0


class ThreadOverlapAnalyzer:
    """线程状态重叠分析器"""

    # 状态映射（用于显示）
    STATE_MAP = {
        'S': 'Sleeping',
        'Running': 'Running',
        'R': 'Runnable',
        'R+': 'Runnable+',
        'D': 'Disk Sleep',
        'D-IO': 'Disk I/O',
        'D-NIO': 'Disk Non-IO',
        'X': 'Exit',
    }

    def __init__(self, db_path: str, main_tid: int, js_tid: int):
        self.db_path = db_path
        self.main_tid = main_tid
        self.js_tid = js_tid
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.trace_dur_ns = self._get_trace_duration()

    def close(self):
        self.conn.close()

    def _get_trace_duration(self) -> int:
        """获取 trace 总时长"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                MAX(ts + dur) - MIN(ts) as trace_dur
            FROM thread_state
        """)
        row = cursor.fetchone()
        return row['trace_dur'] if row else 0

    def _get_thread_name(self, tid: int) -> str:
        """获取线程名称"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT name, is_main_thread FROM thread WHERE tid = ?
        """, (tid,))
        row = cursor.fetchone()
        if row:
            return f"{row['name']} (tid={tid}, is_main={row['is_main_thread']})"
        return f"Unknown (tid={tid})"

    def get_thread_stats(self, tid: int) -> List[ThreadStateStats]:
        """获取线程各状态统计"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                state,
                COUNT(*) as count,
                SUM(dur) as total_dur
            FROM thread_state
            WHERE tid = ?
            GROUP BY state
            ORDER BY SUM(dur) DESC
        """, (tid,))

        results = []
        for row in cursor.fetchall():
            results.append(ThreadStateStats(
                state=row['state'],
                count=row['count'],
                total_dur_ns=row['total_dur']
            ))
        return results

    def calculate_overlap(self, main_state: str, js_state: str) -> OverlapStats:
        """计算两个线程特定状态的重叠时间"""
        cursor = self.conn.cursor()

        # 使用时间段交集计算
        cursor.execute("""
            WITH main AS (
                SELECT ts, ts + dur as end_ts, dur
                FROM thread_state
                WHERE tid = ? AND state = ?
            ),
            js AS (
                SELECT ts, ts + dur as end_ts, dur
                FROM thread_state
                WHERE tid = ? AND state = ?
            ),
            overlap AS (
                SELECT
                    MIN(m.end_ts, j.end_ts) - MAX(m.ts, j.ts) as overlap_dur
                FROM main m
                JOIN js j
                WHERE m.end_ts > j.ts AND j.end_ts > m.ts
                  AND MIN(m.end_ts, j.end_ts) > MAX(m.ts, j.ts)
            )
            SELECT
                COUNT(*) as overlap_count,
                SUM(overlap_dur) as overlap_dur
            FROM overlap
            WHERE overlap_dur > 0
        """, (self.main_tid, main_state, self.js_tid, js_state))

        row = cursor.fetchone()
        if row:
            return OverlapStats(
                main_state=main_state,
                js_state=js_state,
                overlap_count=row['overlap_count'] or 0,
                overlap_dur_ns=row['overlap_dur'] or 0
            )
        return OverlapStats(main_state, js_state, 0, 0)

    def analyze_all_overlaps(self) -> List[OverlapStats]:
        """分析所有状态组合的重叠"""
        results = []

        # 主要状态组合
        state_pairs = [
            ('S', 'Running'),        # 主线程 Sleeping, JS Running
            ('Running', 'S'),        # 主线程 Running, JS Sleeping
            ('Running', 'Running'),  # 两者同时 Running
            ('S', 'S'),              # 两者同时 Sleeping
            ('S', 'R'),              # 主线程 Sleeping, JS Runnable
            ('R', 'S'),              # 主线程 Runnable, JS Sleeping
            ('Running', 'R'),        # 主线程 Running, JS Runnable
            ('R', 'Running'),        # 主线程 Runnable, JS Running
        ]

        for main_state, js_state in state_pairs:
            overlap = self.calculate_overlap(main_state, js_state)
            if overlap.overlap_count > 0:
                results.append(overlap)

        return results

    def generate_report(self, output_path: str = None) -> str:
        """生成分析报告"""
        report = []

        # 标题
        report.append("# 线程状态重叠分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"数据库: {self.db_path}")
        report.append("")

        # 基本信息
        report.append("## 1. 基本信息\n")
        report.append(f"- **Trace 总时长**: {self.trace_dur_ns/1000000000:.2f}s")
        report.append(f"- **主线程**: {self._get_thread_name(self.main_tid)}")
        report.append(f"- **JS 线程**: {self._get_thread_name(self.js_tid)}")
        report.append("")

        # 线程状态统计
        report.append("## 2. 线程状态统计\n")

        # 主线程
        report.append("### 2.1 主线程状态分布\n")
        main_stats = self.get_thread_stats(self.main_tid)
        main_total = sum(s.total_dur_ns for s in main_stats)

        report.append("| 状态 | 次数 | 时长(ms) | 时长(s) | 占线程比例 | 占 Trace 比例 |")
        report.append("|------|------|----------|---------|-----------|--------------|")
        for s in main_stats:
            pct_thread = s.total_dur_ns * 100 / main_total if main_total > 0 else 0
            pct_trace = s.total_dur_ns * 100 / self.trace_dur_ns if self.trace_dur_ns > 0 else 0
            state_name = self.STATE_MAP.get(s.state, s.state)
            report.append(f"| {state_name} | {s.count} | {s.total_dur_ms:.2f} | {s.total_dur_s:.2f} | {pct_thread:.2f}% | {pct_trace:.2f}% |")
        report.append("")

        # JS线程
        report.append("### 2.2 JS 线程状态分布\n")
        js_stats = self.get_thread_stats(self.js_tid)
        js_total = sum(s.total_dur_ns for s in js_stats)

        report.append("| 状态 | 次数 | 时长(ms) | 时长(s) | 占线程比例 | 占 Trace 比例 |")
        report.append("|------|------|----------|---------|-----------|--------------|")
        for s in js_stats:
            pct_thread = s.total_dur_ns * 100 / js_total if js_total > 0 else 0
            pct_trace = s.total_dur_ns * 100 / self.trace_dur_ns if self.trace_dur_ns > 0 else 0
            state_name = self.STATE_MAP.get(s.state, s.state)
            report.append(f"| {state_name} | {s.count} | {s.total_dur_ms:.2f} | {s.total_dur_s:.2f} | {pct_thread:.2f}% | {pct_trace:.2f}% |")
        report.append("")

        # 状态重叠分析
        report.append("## 3. 状态重叠分析\n")

        overlaps = self.analyze_all_overlaps()
        overlaps.sort(key=lambda x: x.overlap_dur_ns, reverse=True)

        report.append("| 主线程状态 | JS线程状态 | 重叠次数 | 重叠时长(ms) | 重叠时长(s) | 占 Trace 比例 |")
        report.append("|-----------|-----------|---------|-------------|-------------|--------------|")

        for o in overlaps:
            pct_trace = o.overlap_dur_ns * 100 / self.trace_dur_ns if self.trace_dur_ns > 0 else 0
            main_name = self.STATE_MAP.get(o.main_state, o.main_state)
            js_name = self.STATE_MAP.get(o.js_state, o.js_state)
            report.append(f"| {main_name} | {js_name} | {o.overlap_count} | {o.overlap_dur_ms:.2f} | {o.overlap_dur_s:.2f} | {pct_trace:.2f}% |")
        report.append("")

        # 可视化时间分布
        report.append("## 4. 时间分布可视化\n")

        # 计算各主要场景占比
        main_sleep_js_run = self.calculate_overlap('S', 'Running')
        main_run_js_sleep = self.calculate_overlap('Running', 'S')
        both_running = self.calculate_overlap('Running', 'Running')
        both_sleeping = self.calculate_overlap('S', 'S')

        report.append("```")
        report.append(f"Trace 总时长 ({self.trace_dur_ns/1000000000:.2f}s) 的主要组成：")
        report.append("")
        report.append(f"├─ 主线程 Sleeping + JS Running    {main_sleep_js_run.overlap_dur_s:.2f}s ({main_sleep_js_run.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)  ← JS 独占执行")
        report.append(f"├─ 主线程 Running + JS Sleeping    {main_run_js_sleep.overlap_dur_s:.2f}s ({main_run_js_sleep.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)  ← 主线程独占")
        report.append(f"├─ 两者同时 Running                 {both_running.overlap_dur_s:.2f}s ({both_running.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)   ← 并行执行")
        report.append(f"├─ 两者同时 Sleeping                {both_sleeping.overlap_dur_s:.2f}s ({both_sleeping.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)   ← 都空闲")
        report.append(f"└─ 其他状态组合                     ~{(self.trace_dur_ns - main_sleep_js_run.overlap_dur_ns - main_run_js_sleep.overlap_dur_ns - both_running.overlap_dur_ns - both_sleeping.overlap_dur_ns)/1000000000:.2f}s")
        report.append("```")
        report.append("")

        # 关键发现
        report.append("## 5. 关键发现\n")

        findings = []

        # 主线程等待 JS
        if main_sleep_js_run.overlap_dur_ns > 0:
            findings.append(f"1. **主线程等待 JS 执行**: {main_sleep_js_run.overlap_dur_s:.2f}s ({main_sleep_js_run.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)\n   - 重叠次数 {main_sleep_js_run.overlap_count}，主线程频繁等待 JS 完成\n   - 典型场景：主线程调用 JS 函数后等待返回")

        # JS 等待主线程
        if main_run_js_sleep.overlap_dur_ns > 0:
            findings.append(f"2. **JS 等待主线程执行**: {main_run_js_sleep.overlap_dur_s:.2f}s ({main_run_js_sleep.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)\n   - 重叠次数 {main_run_js_sleep.overlap_count}，JS 等待主线程\n   - 典型场景：JS 等待 Native UI 渲染完成")

        # 并行执行
        if both_running.overlap_dur_ns > 0:
            findings.append(f"3. **真正的并行执行**: {both_running.overlap_dur_s:.2f}s ({both_running.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)\n   - 重叠次数 {both_running.overlap_count}，两者同时使用 CPU\n   - 需确保多核 CPU 充分利用")

        # 都空闲
        if both_sleeping.overlap_dur_ns > self.trace_dur_ns * 0.15:
            findings.append(f"4. **两者同时空闲时间较长**: {both_sleeping.overlap_dur_s:.2f}s ({both_sleeping.overlap_dur_ns*100/self.trace_dur_ns:.1f}%)\n   - 可能存在不必要的等待，检查是否有可并行化的任务")

        for f in findings:
            report.append(f)
            report.append("")

        # 优化建议
        report.append("## 6. 性能优化建议\n")

        suggestions = []

        if main_sleep_js_run.overlap_dur_ns > self.trace_dur_ns * 0.05:
            suggestions.append(f"- **减少主线程等待时间**: 主线程等待 JS {main_sleep_js_run.overlap_dur_s:.2f}s，建议优化 JS 函数耗时")

        if main_run_js_sleep.overlap_dur_ns > self.trace_dur_ns * 0.05:
            suggestions.append(f"- **减少 JS 等待时间**: JS 等待主线程 {main_run_js_sleep.overlap_dur_s:.2f}s，建议优化 Native 处理")

        if both_running.overlap_dur_ns < self.trace_dur_ns * 0.05:
            suggestions.append(f"- **并行度不足**: 两者同时 Running 仅 {both_running.overlap_dur_s:.2f}s，建议检查是否有可并行化的任务")

        if both_sleeping.overlap_dur_ns > self.trace_dur_ns * 0.25:
            suggestions.append(f"- **整体空闲时间过长**: {both_sleeping.overlap_dur_s:.2f}s，建议检查是否有不必要的阻塞等待")

        # Runnable 状态检查
        main_r_stats = [s for s in main_stats if s.state in ('R', 'R+')]
        js_r_stats = [s for s in js_stats if s.state in ('R', 'R+')]

        if main_r_stats and sum(s.total_dur_ns for s in main_r_stats) > 50000000:
            suggestions.append(f"- **主线程 Runnable 时间过长**: 可能存在 CPU 调度竞争")

        if js_r_stats and sum(s.total_dur_ns for s in js_r_stats) > 50000000:
            suggestions.append(f"- **JS 线程 Runnable 时间过长**: 可能存在 CPU 调度竞争")

        if suggestions:
            for s in suggestions:
                report.append(s)
        else:
            report.append("- 状态分布较为合理，无明显优化空间")

        report.append("\n---")
        report.append("*报告由 analyze_thread_overlap.py 自动生成*")

        report_text = "\n".join(report)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            print(f"报告已保存到: {output_path}")

        return report_text


def main():
    parser = argparse.ArgumentParser(
        description='线程状态重叠分析工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 分析京东鸿蒙应用主线程和 TARO_JS_2 线程
  python3 analyze_thread_overlap.py memory.db --main 52646 --js 1184 -o overlap_report.md

  # 查看线程列表
  sqlite3 memory.db "SELECT tid, name, is_main_thread FROM thread WHERE name LIKE '%com.jd%' OR name LIKE '%TARO%'"
        """
    )
    parser.add_argument('db_file', help='数据库文件路径')
    parser.add_argument('--main', '-m', type=int, required=True, help='主线程 tid')
    parser.add_argument('--js', '-j', type=int, required=True, help='JS 线程 tid')
    parser.add_argument('--output', '-o', default=None, help='报告输出路径')

    args = parser.parse_args()

    if not Path(args.db_file).exists():
        print(f"错误: 文件不存在 {args.db_file}")
        exit(1)

    analyzer = ThreadOverlapAnalyzer(args.db_file, args.main, args.js)

    try:
        report = analyzer.generate_report(args.output)
        print(report)
    finally:
        analyzer.close()


if __name__ == '__main__':
    main()
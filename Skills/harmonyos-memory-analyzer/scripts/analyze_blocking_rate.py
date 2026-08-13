#!/usr/bin/env python3
"""
基于点击事件的阻塞率分析脚本

功能：
1. 以京东主线程 DispatchTouchEvent type=1 为起始点（点击事件）
2. 在点击后固定窗口内计算阻塞率
3. 统计 TARO_JS 线程阻塞主线程的耗时及占比
4. 支持多个 trace 对比分析
5. 生成标准化对比报告

阻塞率定义：
- 阻塞率 = (主线程 Sleeping + JS Running 重叠时间) / 窗口时长
- 表示主线程被 JS 执行阻塞的比例

用法:
    # 默认使用点击事件锚点，窗口 2秒
    python3 analyze_blocking_rate.py <db_file> --main <tid> --js <tid>

    # 指定窗口时长
    python3 analyze_blocking_rate.py memory.db --main 42766 --js 46347 --window 5

    # 手动指定锚点时间戳
    python3 analyze_blocking_rate.py memory.db --main 42766 --js 46347 --anchor 2134645328320 --window 2

    # 对比两个 trace
    python3 analyze_blocking_rate.py --compare \
        --trace base6:memory.db:42766:46347 \
        --trace perf6:perf6_analysis/memory.db:52646:1184 \
        --window 2

示例（京东 trace 分析）:
    # base6 trace
    python3 analyze_blocking_rate.py memory.db --main 42766 --js 46347 --window 2

    # perf6 trace
    python3 analyze_blocking_rate.py perf6_analysis/memory.db --main 52646 --js 1184 --window 2
"""

import argparse
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass


@dataclass
class BlockingStats:
    """阻塞统计"""
    scenario: str
    overlap_count: int
    overlap_dur_ns: int
    rate_pct: float

    @property
    def overlap_dur_ms(self) -> float:
        return self.overlap_dur_ns / 1000000.0

    @property
    def overlap_dur_s(self) -> float:
        return self.overlap_dur_ns / 1000000000.0


class BlockingRateAnalyzer:
    """阻塞率分析器"""

    SCENARIOS = [
        ('主线程被JS阻塞', 'S', 'Running'),
        ('主线程独占', 'Running', 'S'),
        ('并行执行', 'Running', 'Running'),
        ('都空闲', 'S', 'S'),
    ]

    def __init__(self, db_path: str, main_tid: int, js_tid: int):
        self.db_path = db_path
        self.main_tid = main_tid
        self.js_tid = js_tid
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def find_anchor(self, anchor_type: str = 'touch') -> Optional[int]:
        """
        自动查找锚点

        Args:
            anchor_type: 锚点类型
                - 'touch': 主线程上的 DispatchTouchEvent type=1（点击事件，默认）
                - 'evaluateJS': 最后一次 evaluateJavaScript 结束时间

        Returns:
            锚点时间戳（点击事件的开始时间）
        """
        cursor = self.conn.cursor()

        if anchor_type == 'touch':
            # 查找主线程上的 DispatchTouchEvent type=1（点击事件）
            # 使用 tid 过滤，确保是京东主线程
            cursor.execute("""
                SELECT c.ts as anchor_ts
                FROM callstack c
                WHERE c.name LIKE 'H:DispatchTouchEvent%type=1%'
                  AND c.callid = (SELECT id FROM thread WHERE tid = ? AND is_main_thread = 1)
                ORDER BY c.ts
                LIMIT 1
            """, (self.main_tid,))
        else:
            # 默认：evaluateJavaScript
            cursor.execute("""
                SELECT ts + dur as anchor_ts
                FROM callstack
                WHERE name LIKE 'H:evaluateJavaScript%'
                ORDER BY ts DESC
                LIMIT 1
            """)

        row = cursor.fetchone()
        return row['anchor_ts'] if row else None

    def get_window_stats(self, anchor_ts: int, window_s: float) -> Dict:
        """获取窗口内的统计数据"""
        window_ns = int(window_s * 1000000000)
        start_ts = anchor_ts
        end_ts = anchor_ts + window_ns

        results = {}

        for scenario_name, main_state, js_state in self.SCENARIOS:
            stats = self._calculate_overlap(start_ts, end_ts, main_state, js_state, window_ns)
            results[scenario_name] = BlockingStats(
                scenario=scenario_name,
                overlap_count=stats['count'],
                overlap_dur_ns=stats['dur'],
                rate_pct=stats['dur'] * 100.0 / window_ns
            )

        return results

    def _calculate_overlap(self, start_ts: int, end_ts: int,
                           main_state: str, js_state: str,
                           window_ns: int) -> Dict:
        """计算指定状态的重叠"""
        cursor = self.conn.cursor()

        # 构建重叠计算SQL
        sql = f"""
        WITH window AS (
            SELECT {start_ts} as start_ts, {end_ts} as end_ts
        ),
        main AS (
            SELECT
                MAX(ts, (SELECT start_ts FROM window)) as seg_start,
                MIN(ts + dur, (SELECT end_ts FROM window)) as seg_end
            FROM thread_state
            WHERE tid = {self.main_tid} AND state = '{main_state}'
              AND ts + dur > (SELECT start_ts FROM window)
              AND ts < (SELECT end_ts FROM window)
        ),
        js AS (
            SELECT
                MAX(ts, (SELECT start_ts FROM window)) as seg_start,
                MIN(ts + dur, (SELECT end_ts FROM window)) as seg_end
            FROM thread_state
            WHERE tid = {self.js_tid} AND state = '{js_state}'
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
        SELECT
            COUNT(*) as overlap_count,
            COALESCE(SUM(overlap_dur), 0) as overlap_dur
        FROM overlap
        WHERE overlap_dur > 0
        """

        cursor.execute(sql)
        row = cursor.fetchone()
        return {
            'count': row['overlap_count'] if row else 0,
            'dur': row['overlap_dur'] if row else 0
        }

    def get_thread_info(self) -> Dict:
        """获取线程信息"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT tid, name, is_main_thread
            FROM thread
            WHERE tid = ? OR tid = ?
        """, (self.main_tid, self.js_tid))
        rows = cursor.fetchall()
        result = {}
        for row in rows:
            result[row['tid']] = {
                'name': row['name'],
                'is_main_thread': row['is_main_thread']
            }
        return result

    def generate_report(self, anchor_ts: int, window_s: float,
                        anchor_type: str = 'touch',
                        output_path: str = None,
                        compare_data: List[Dict] = None) -> str:
        """生成分析报告"""
        report = []

        stats = self.get_window_stats(anchor_ts, window_s)
        thread_info = self.get_thread_info()

        # 标题
        report.append("# 基于点击事件的阻塞率分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"数据库: {self.db_path}")
        report.append("")

        # 分析方法
        report.append("## 分析方法\n")
        if anchor_type == 'touch':
            report.append(f"- **锚点**: 主线程 `DispatchTouchEvent type=1` 开始时间（点击事件）")
            report.append(f"- **锚点时间戳**: `{anchor_ts}`")
        else:
            report.append(f"- **锚点**: `{anchor_ts}` (evaluateJavaScript 结束时间)")
        report.append(f"- **分析窗口**: 锚点后 **{window_s} 秒**")
        report.append(f"- **阻塞率定义**: 主线程 Sleeping + TARO_JS Running 重叠时间占比")
        report.append("")

        # 线程信息
        report.append("## 线程信息\n")
        report.append(f"- **主线程**: tid={self.main_tid} ({thread_info.get(self.main_tid, {}).get('name', 'Unknown')})")
        report.append(f"- **JS 线程**: tid={self.js_tid} ({thread_info.get(self.js_tid, {}).get('name', 'Unknown')})")
        report.append("")

        # 阻塞率（核心指标）
        block_stats = stats['主线程被JS阻塞']
        report.append("## 阻塞率（核心指标）\n")
        report.append(f"| 指标 | 数值 |")
        report.append("|------|------|")
        report.append(f"| 阻塞时间 | {block_stats.overlap_dur_ms:.2f}ms ({block_stats.overlap_dur_s:.2f}s) |")
        report.append(f"| 阻塞率 | **{block_stats.rate_pct:.2f}%** |")
        report.append(f"| 阻塞次数 | {block_stats.overlap_count} |")
        report.append(f"| 窗口时长 | {window_s}s |")
        report.append("")

        # 各场景统计
        report.append("## 各场景统计\n")
        report.append("| 场景 | 重叠次数 | 时间(ms) | 占比 |")
        report.append("|------|---------|----------|------|")
        for scenario_name, s in stats.items():
            report.append(f"| {scenario_name} | {s.overlap_count} | {s.overlap_dur_ms:.2f} | {s.rate_pct:.2f}% |")
        report.append("")

        # 可视化
        report.append("## 时间分布可视化\n")
        report.append("```")
        total_rate = sum(s.rate_pct for s in stats.values())
        for scenario_name, s in stats.items():
            bar_len = int(s.rate_pct / 2)
            bar = "█" * bar_len
            report.append(f"  {scenario_name:<20} {bar:<30} {s.rate_pct:.2f}%")
        report.append("```")
        report.append("")

        # 对比分析（如果提供了对比数据）
        if compare_data:
            report.append("## 与其他 Trace 对比\n")
            report.append("| Trace | 阻塞率 | 变化 |")
            report.append("|-------|-------|------|")
            base_rate = block_stats.rate_pct
            for comp in compare_data:
                comp_rate = comp['blocking_rate']
                diff = base_rate - comp_rate
                diff_str = f"↑{diff:.2f}%" if diff > 0 else f"↓{abs(diff):.2f}%"
                report.append(f"| {comp['name']} | {comp_rate:.2f}% | {diff_str} |")
            report.append("")

        # 优化建议
        report.append("## 性能优化建议\n")
        suggestions = []
        if block_stats.rate_pct > 25:
            suggestions.append("- **阻塞率较高 (>25%)**: 建议优化 JS 函数耗时，减少同步阻塞")
        elif block_stats.rate_pct > 15:
            suggestions.append("- **阻塞率适中 (15-25%)**: 可考虑将部分 JS 任务异步化")
        else:
            suggestions.append("- **阻塞率较低 (<15%)**: JS 对主线程影响较小")

        idle_stats = stats['都空闲']
        if idle_stats.rate_pct > 30:
            suggestions.append(f"- **空闲时间长 ({idle_stats.rate_pct:.2f}%)**: 可检查是否有可预加载或并行化的任务")

        parallel_stats = stats['并行执行']
        if parallel_stats.rate_pct < 10:
            suggestions.append(f"- **并行度低 ({parallel_stats.rate_pct:.2f}%)**: 建议检查 CPU 利用情况")

        for s in suggestions:
            report.append(s)
        report.append("")

        report.append("---")
        report.append("*报告由 analyze_blocking_rate.py 自动生成*")

        report_text = "\n".join(report)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            print(f"报告已保存到: {output_path}")

        return report_text


def compare_traces(trace_configs: List[Dict], window_s: float = 2.0,
                   anchor_type: str = 'touch',
                   output_path: str = None) -> str:
    """对比多个 trace 的阻塞率"""
    results = []

    for config in trace_configs:
        analyzer = BlockingRateAnalyzer(config['db'], config['main_tid'], config['js_tid'])
        anchor = analyzer.find_anchor(anchor_type)
        if anchor:
            stats = analyzer.get_window_stats(anchor, window_s)
            block_rate = stats['主线程被JS阻塞'].rate_pct
            results.append({
                'name': config['name'],
                'db': config['db'],
                'anchor': anchor,
                'blocking_rate': block_rate,
                'stats': stats
            })
        analyzer.close()

    # 生成对比报告
    report = []
    report.append("# 多 Trace 阻塞率对比报告（基于点击事件锚点）")
    report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"分析窗口: {window_s} 秒")
    report.append("")

    # 锚点信息
    report.append("## 锚点信息\n")
    report.append("| Trace | 点击锚点时间戳 |")
    report.append("|-------|---------------|")
    for r in results:
        report.append(f"| {r['name']} | {r['anchor']} |")
    report.append("")

    report.append("## 阻塞率对比\n")
    report.append("| Trace | 阻塞率 | 变化(相对基准) |")
    report.append("|-------|-------|---------------|")

    if results:
        base_rate = results[0]['blocking_rate']
        for r in results:
            if r == results[0]:
                diff_str = "基准"
            else:
                diff = r['blocking_rate'] - base_rate
                diff_str = f"↑{diff:.2f}%" if diff > 0 else f"↓{abs(diff):.2f}%"
            report.append(f"| {r['name']} | {r['blocking_rate']:.2f}% | {diff_str} |")
    report.append("")

    report.append("## 各场景对比\n")
    report.append("| Trace | 阻塞 | 主线程独占 | 并行 | 空闲 |")
    report.append("|-------|------|-----------|------|------|")
    for r in results:
        s = r['stats']
        report.append(f"| {r['name']} | {s['主线程被JS阻塞'].rate_pct:.2f}% | {s['主线程独占'].rate_pct:.2f}% | {s['并行执行'].rate_pct:.2f}% | {s['都空闲'].rate_pct:.2f}% |")
    report.append("")

    report.append("---")
    report.append("*报告由 analyze_blocking_rate.py 自动生成*")

    report_text = "\n".join(report)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"对比报告已保存到: {output_path}")

    return report_text


def main():
    parser = argparse.ArgumentParser(
        description='基于点击事件的阻塞率分析工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 默认使用点击事件锚点，窗口 2秒
  python3 analyze_blocking_rate.py memory.db --main 42766 --js 46347

  # 对比两个 trace（默认窗口 2秒）
  python3 analyze_blocking_rate.py --compare \
      --trace base6:memory.db:42766:46347 \
      --trace perf6:perf6_analysis/memory.db:52646:1184

  # 使用其他窗口时长
  python3 analyze_blocking_rate.py memory.db --main 42766 --js 46347 --window 5

  # 使用 evaluateJavaScript 作为锚点
  python3 analyze_blocking_rate.py memory.db --main 42766 --js 46347 --anchor-type evaluateJS
        """
    )

    # 单个 trace 分析参数
    parser.add_argument('db_file', nargs='?', help='数据库文件路径')
    parser.add_argument('--main', '-m', type=int, help='主线程 tid')
    parser.add_argument('--js', '-j', type=int, help='JS 线程 tid')
    parser.add_argument('--anchor', '-a', type=int, help='锚点时间戳（默认自动查找点击事件）')
    parser.add_argument('--anchor-type', choices=['touch', 'evaluateJS'],
                        default='touch', help='锚点类型: touch（点击事件，默认）或 evaluateJS')
    parser.add_argument('--window', '-w', type=float, default=2.0, help='分析窗口时长（秒，默认 2秒）')
    parser.add_argument('--output', '-o', default=None, help='报告输出路径')

    # 对比模式参数
    parser.add_argument('--compare', action='store_true', help='对比多个 trace')
    parser.add_argument('--trace', action='append', help='trace 配置: name:db:main_tid:js_tid')

    args = parser.parse_args()

    if args.compare:
        # 对比模式
        if not args.trace:
            print("错误: 对比模式需要 --trace 参数")
            exit(1)

        trace_configs = []
        for t in args.trace:
            parts = t.split(':')
            if len(parts) != 4:
                print(f"错误: trace 配置格式错误 '{t}'，应为 name:db:main_tid:js_tid")
                exit(1)
            trace_configs.append({
                'name': parts[0],
                'db': parts[1],
                'main_tid': int(parts[2]),
                'js_tid': int(parts[3])
            })

        report = compare_traces(trace_configs, args.window, args.anchor_type, args.output)
        print(report)

    elif args.db_file:
        # 单 trace 分析
        if not args.main or not args.js:
            print("错误: 需要指定 --main 和 --js 参数")
            exit(1)

        analyzer = BlockingRateAnalyzer(args.db_file, args.main, args.js)

        try:
            # 查找锚点
            anchor = args.anchor or analyzer.find_anchor(args.anchor_type)
            if not anchor:
                if args.anchor_type == 'touch':
                    print("错误: 无法找到锚点（DispatchTouchEvent type=1 点击事件）")
                else:
                    print("错误: 无法找到锚点（evaluateJavaScript 调用）")
                exit(1)

            anchor_desc = "点击事件开始" if args.anchor_type == 'touch' else "evaluateJavaScript 结束"
            print(f"锚点: {anchor} ({anchor_desc})")
            print(f"窗口: {args.window} 秒")

            report = analyzer.generate_report(anchor, args.window, args.anchor_type, args.output)
            print(report)
        finally:
            analyzer.close()

    else:
        parser.print_help()


if __name__ == '__main__':
    main()
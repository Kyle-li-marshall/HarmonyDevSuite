#!/usr/bin/env python3
"""
Taro_JS 线程性能分析脚本

功能：
1. 分析 ftrace 数据库中 Taro_JS 线程的调用情况
2. 统计各函数调用次数、耗时
3. 分析调用关系
4. 生成性能分析报告

用法:
    python3 analyze_taro_js.py <db_file> [--output report.md]
"""

import argparse
import sqlite3
import json
import sys
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from pathlib import Path
from datetime import datetime


@dataclass
class FunctionStats:
    """函数统计信息"""
    name: str
    category: str
    count: int
    total_dur_ns: int
    min_dur_ns: int
    max_dur_ns: int
    avg_dur_ns: float

    @property
    def total_dur_ms(self) -> float:
        return self.total_dur_ns / 1000000.0

    @property
    def avg_dur_us(self) -> float:
        return self.avg_dur_ns / 1000.0


@dataclass
class CallRelation:
    """调用关系"""
    caller: str
    callee: str
    count: int
    total_dur_ns: int


class TaroJsAnalyzer:
    """Taro_JS 线程分析器"""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.taro_thread_id = None
        self.taro_thread_name = None

    def close(self):
        self.conn.close()

    def find_taro_threads(self) -> List[Dict]:
        """查找所有 Taro 相关线程"""
        cursor = self.conn.cursor()
        query = """
            SELECT id, itid, tid, name, ipid, is_main_thread
            FROM thread
            WHERE name LIKE '%TARO%' OR name LIKE '%taro%' OR name LIKE '%Taro%'
            ORDER BY name
        """
        cursor.execute(query)
        return [dict(row) for row in cursor.fetchall()]

    def get_thread_stats(self, thread_id: int) -> Dict:
        """获取线程统计信息"""
        cursor = self.conn.cursor()

        # 通过 callstack 表查找与该线程相关的调用
        # 注意：callstack 表可能没有直接的线程关联，需要通过其他方式
        query = """
            SELECT
                COUNT(*) as call_count,
                SUM(dur) as total_dur,
                AVG(dur) as avg_dur
            FROM callstack
            WHERE dur > 0
        """
        cursor.execute(query)
        row = cursor.fetchone()
        return dict(row) if row else {}

    def analyze_function_stats(self, name_filter: str = None, limit: int = 50) -> List[FunctionStats]:
        """分析函数调用统计"""
        cursor = self.conn.cursor()

        if name_filter:
            query = f"""
                SELECT
                    name,
                    cat as category,
                    COUNT(*) as count,
                    SUM(dur) as total_dur_ns,
                    MIN(dur) as min_dur_ns,
                    MAX(dur) as max_dur_ns,
                    AVG(dur) as avg_dur_ns
                FROM callstack
                WHERE name LIKE '%{name_filter}%'
                AND dur > 0
                GROUP BY name, cat
                ORDER BY SUM(dur) DESC
                LIMIT ?
            """
            cursor.execute(query, (limit,))
        else:
            query = """
                SELECT
                    name,
                    cat as category,
                    COUNT(*) as count,
                    SUM(dur) as total_dur_ns,
                    MIN(dur) as min_dur_ns,
                    MAX(dur) as max_dur_ns,
                    AVG(dur) as avg_dur_ns
                FROM callstack
                WHERE dur > 0
                GROUP BY name, cat
                ORDER BY SUM(dur) DESC
                LIMIT ?
            """
            cursor.execute(query, (limit,))

        results = []
        for row in cursor.fetchall():
            results.append(FunctionStats(
                name=row['name'],
                category=row['category'] or '',
                count=row['count'],
                total_dur_ns=row['total_dur_ns'] or 0,
                min_dur_ns=row['min_dur_ns'] or 0,
                max_dur_ns=row['max_dur_ns'] or 0,
                avg_dur_ns=row['avg_dur_ns'] or 0
            ))

        return results

    def analyze_taro_specific(self) -> Dict[str, Any]:
        """分析 Taro 特定调用"""
        cursor = self.conn.cursor()

        # TaroAnimation 相关
        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE name LIKE '%TaroAnimation%'
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
        """)
        animation_stats = [dict(row) for row in cursor.fetchall()]

        # TaroDirtyPipeline 相关
        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE name LIKE '%TaroDirtyPipeline%'
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
            LIMIT 20
        """)
        pipeline_stats = [dict(row) for row in cursor.fetchall()]

        # TaroElement 相关
        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE name LIKE '%TaroElement%'
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
        """)
        element_stats = [dict(row) for row in cursor.fetchall()]

        # TaroCommand 相关
        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE name LIKE '%TaroCommand%'
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
        """)
        command_stats = [dict(row) for row in cursor.fetchall()]

        return {
            'animation': animation_stats,
            'pipeline': pipeline_stats,
            'element': element_stats,
            'command': command_stats
        }

    def analyze_native_js_bridge(self) -> Dict[str, Any]:
        """分析 Native<->JS 桥接调用"""
        cursor = self.conn.cursor()

        # Native -> JS
        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE name LIKE 'H:Native->JS%'
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
            LIMIT 20
        """)
        native_to_js = [dict(row) for row in cursor.fetchall()]

        # JS -> Native
        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE name LIKE 'H:JS->Native%'
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
            LIMIT 20
        """)
        js_to_native = [dict(row) for row in cursor.fetchall()]

        return {
            'native_to_js': native_to_js,
            'js_to_native': js_to_native
        }

    def analyze_utf8_operations(self) -> List[Dict]:
        """分析 UTF8 相关操作"""
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', MIN(dur)/1000.0) as min_us,
                printf('%.2f', MAX(dur)/1000.0) as max_us,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE (name LIKE '%utf8%' OR name LIKE '%UTF8%')
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
        """)

        return [dict(row) for row in cursor.fetchall()]

    def analyze_jsi_operations(self) -> List[Dict]:
        """分析 JSI 相关操作"""
        cursor = self.conn.cursor()

        cursor.execute("""
            SELECT
                name,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms,
                printf('%.2f', AVG(dur)/1000.0) as avg_us
            FROM callstack
            WHERE (name LIKE '%jsi%' OR name LIKE '%JSI%' OR name LIKE '%Jsi%')
            AND dur > 0
            GROUP BY name
            ORDER BY SUM(dur) DESC
            LIMIT 20
        """)

        return [dict(row) for row in cursor.fetchall()]

    def analyze_call_depth(self, name_pattern: str = '%Taro%') -> List[Dict]:
        """分析调用深度分布"""
        cursor = self.conn.cursor()

        cursor.execute(f"""
            SELECT
                name,
                depth,
                COUNT(*) as cnt,
                printf('%.2f', SUM(dur)/1000000.0) as total_ms
            FROM callstack
            WHERE name LIKE '{name_pattern}'
            AND dur > 0
            GROUP BY name, depth
            ORDER BY SUM(dur) DESC
            LIMIT 30
        """)

        return [dict(row) for row in cursor.fetchall()]

    def get_top_slow_calls(self, limit: int = 20) -> List[Dict]:
        """获取最慢的单次调用"""
        cursor = self.conn.cursor()

        cursor.execute(f"""
            SELECT
                name,
                ts,
                dur,
                printf('%.2f', dur/1000000.0) as dur_ms,
                depth
            FROM callstack
            WHERE dur > 0
            ORDER BY dur DESC
            LIMIT {limit}
        """)

        return [dict(row) for row in cursor.fetchall()]

    def generate_report(self, output_path: str = None) -> str:
        """生成分析报告"""
        report = []
        report.append("# Taro_JS 线程性能分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"数据库: {self.db_path}")
        report.append("\n---\n")

        # 1. 线程信息
        report.append("## 1. Taro 线程信息\n")
        threads = self.find_taro_threads()
        if threads:
            report.append("| 线程名 | 线程ID | 内核线程ID | 进程ID | 主线程 |")
            report.append("|--------|--------|-----------|--------|--------|")
            for t in threads:
                report.append(f"| {t['name']} | {t['id']} | {t['tid']} | {t['ipid']} | {'是' if t['is_main_thread'] else '否'} |")
        else:
            report.append("未找到 Taro 相关线程")
        report.append("")

        # 2. Taro 特定分析
        report.append("## 2. Taro 模块分析\n")
        taro_stats = self.analyze_taro_specific()

        # Animation
        report.append("### 2.1 TaroAnimation 调用\n")
        if taro_stats['animation']:
            report.append("| 函数 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in taro_stats['animation']:
                name = s['name'][:50] + '...' if len(s['name']) > 50 else s['name']
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        else:
            report.append("无数据")
        report.append("")

        # Pipeline
        report.append("### 2.2 TaroDirtyPipeline 阶段\n")
        if taro_stats['pipeline']:
            report.append("| 阶段 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in taro_stats['pipeline']:
                name = s['name'][:60] + '...' if len(s['name']) > 60 else s['name']
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        report.append("")

        # Element
        report.append("### 2.3 TaroElement 操作\n")
        if taro_stats['element']:
            report.append("| 操作 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in taro_stats['element']:
                name = s['name'][:50] + '...' if len(s['name']) > 50 else s['name']
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        report.append("")

        # Command
        report.append("### 2.4 TaroCommand 操作\n")
        if taro_stats['command']:
            report.append("| 命令 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in taro_stats['command']:
                name = s['name'][:50] + '...' if len(s['name']) > 50 else s['name']
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        report.append("")

        # 3. Native<->JS 桥接
        report.append("## 3. Native↔JS 桥接调用\n")
        bridge_stats = self.analyze_native_js_bridge()

        report.append("### 3.1 Native → JS 调用 Top 20\n")
        if bridge_stats['native_to_js']:
            report.append("| 函数 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in bridge_stats['native_to_js']:
                name = s['name'].replace('H:Native->JS[', '').replace(']', '')[:40]
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        report.append("")

        report.append("### 3.2 JS → Native 调用 Top 20\n")
        if bridge_stats['js_to_native']:
            report.append("| 函数 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in bridge_stats['js_to_native']:
                name = s['name'].replace('H:JS->Native[', '').replace(']', '')[:40]
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        report.append("")

        # 4. UTF8 操作
        report.append("## 4. UTF8 操作分析\n")
        utf8_stats = self.analyze_utf8_operations()
        if utf8_stats:
            report.append("| 操作 | 调用次数 | 总耗时(ms) | 最小(μs) | 最大(μs) | 平均(μs) |")
            report.append("|------|---------|-----------|---------|---------|---------|")
            for s in utf8_stats:
                name = s['name'][:30] + '...' if len(s['name']) > 30 else s['name']
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['min_us']} | {s['max_us']} | {s['avg_us']} |")
        report.append("")

        # 5. JSI 操作
        report.append("## 5. JSI 操作分析\n")
        jsi_stats = self.analyze_jsi_operations()
        if jsi_stats:
            report.append("| 操作 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
            report.append("|------|---------|-----------|-------------|")
            for s in jsi_stats:
                name = s['name'][:50] + '...' if len(s['name']) > 50 else s['name']
                report.append(f"| {name} | {s['cnt']} | {s['total_ms']} | {s['avg_us']} |")
        report.append("")

        # 6. 最慢的单次调用
        report.append("## 6. 最慢的单次调用 Top 20\n")
        slow_calls = self.get_top_slow_calls(20)
        if slow_calls:
            report.append("| 函数 | 耗时(ms) | 深度 |")
            report.append("|------|---------|------|")
            for s in slow_calls:
                name = s['name'][:50] + '...' if len(s['name']) > 50 else s['name']
                report.append(f"| {name} | {s['dur_ms']} | {s['depth']} |")
        report.append("")

        # 7. 性能建议
        report.append("## 7. 性能优化建议\n")

        # 分析瓶颈
        bottlenecks = []

        # 检查 TaroAnimationTick
        for s in taro_stats['animation']:
            if 'TaroAnimationTick' in s['name']:
                total_ms = float(s['total_ms'])
                if total_ms > 500:
                    bottlenecks.append(f"- **TaroAnimationTick** 总耗时 {total_ms}ms，建议检查动画频率")

        # 检查 loadLibrarySync
        for s in bridge_stats['js_to_native']:
            if 'loadLibrarySync' in s['name']:
                total_ms = float(s['total_ms'])
                if total_ms > 100:
                    bottlenecks.append(f"- **loadLibrarySync** 总耗时 {total_ms}ms，建议预加载或懒加载")

        # 检查 UTF8 操作
        total_utf8_ms = sum(float(s['total_ms']) for s in utf8_stats)
        if total_utf8_ms > 500:
            bottlenecks.append(f"- **UTF8 操作** 总耗时 {total_utf8_ms:.2f}ms，建议缓存常用属性名")

        if bottlenecks:
            report.extend(bottlenecks)
        else:
            report.append("未发现明显性能瓶颈")

        report.append("\n---\n")
        report.append("*报告由 analyze_taro_js.py 自动生成*")

        report_text = "\n".join(report)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            print(f"报告已保存到: {output_path}")

        return report_text


def main():
    parser = argparse.ArgumentParser(description='Taro_JS 线程性能分析工具')
    parser.add_argument('db_file', help='数据库文件路径')
    parser.add_argument('--output', '-o', default=None, help='报告输出路径')

    args = parser.parse_args()

    if not Path(args.db_file).exists():
        print(f"错误: 文件不存在 {args.db_file}")
        sys.exit(1)

    analyzer = TaroJsAnalyzer(args.db_file)

    try:
        report = analyzer.generate_report(args.output)
        print(report)
    finally:
        analyzer.close()


if __name__ == '__main__':
    main()
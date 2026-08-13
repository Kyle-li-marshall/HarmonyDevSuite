#!/usr/bin/env python3
"""
JSI 接口调用分析脚本
分析 Taro_JS_2 线程中 JSI (JavaScript Interface) 接口调用行为
"""

import argparse
import sqlite3
from pathlib import Path
from datetime import datetime

def analyze_jsi_calls(db_path: str, thread_id: int, output_path: str = None):
    """分析 JSI 接口调用"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    report = []
    report.append("# Taro_JS_2 线程 JSI 接口调用分析报告")
    report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"数据库: {db_path}")
    report.append(f"分析线程: Taro_JS_2 (callid={thread_id})")
    report.append("\n---\n")

    # 1. 总体概览
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) as total_calls, SUM(dur) as total_dur
        FROM callstack WHERE callid = ?
    """, (thread_id,))
    overview = cursor.fetchone()

    cursor.execute("""
        SELECT COUNT(*) as jsi_calls, SUM(dur) as jsi_dur
        FROM callstack WHERE callid = ? AND name LIKE 'H:%'
    """, (thread_id,))
    jsi_overview = cursor.fetchone()

    report.append("## 1. 总体概览\n")
    report.append(f"| 指标 | 数值 |")
    report.append("|------|------|")
    report.append(f"| 线程总调用数 | {overview['total_calls']} |")
    report.append(f"| 线程总耗时 | {overview['total_dur']/1000000:.2f} ms |")
    report.append(f"| JSI 接口调用数 | {jsi_overview['jsi_calls']} |")
    report.append(f"| JSI 接口总耗时 | {jsi_overview['jsi_dur']/1000000:.2f} ms |")
    jsi_pct = jsi_overview['jsi_dur'] * 100.0 / overview['total_dur'] if overview['total_dur'] > 0 else 0
    report.append(f"| JSI 耗时占比 | {jsi_pct:.2f}% |")
    report.append("")

    # 2. JSI 接口分类统计
    report.append("## 2. JSI 接口调用统计（按耗时排序）\n")
    report.append("| JSI 接口 | 调用次数 | 总耗时(ms) | 平均(μs) | 最小(μs) | 最大(μs) | 耗时占比 |")
    report.append("|----------|---------|-----------|---------|---------|---------|---------|")

    cursor.execute("""
        SELECT
            REPLACE(name, '|M62', '') as jsi_interface,
            COUNT(*) as call_count,
            SUM(dur) as total_dur,
            AVG(dur) as avg_dur,
            MIN(dur) as min_dur,
            MAX(dur) as max_dur
        FROM callstack
        WHERE callid = ?
        AND name LIKE 'H:%'
        AND name NOT LIKE 'H:JSVMRuntime%'
        AND name NOT LIKE 'H:global%'
        AND name NOT LIKE 'H:onTrace%'
        GROUP BY name
        ORDER BY SUM(dur) DESC
    """, (thread_id,))

    jsi_stats = cursor.fetchall()
    for row in jsi_stats:
        pct = row['total_dur'] * 100.0 / jsi_overview['jsi_dur'] if jsi_overview['jsi_dur'] > 0 else 0
        report.append(f"| {row['jsi_interface']} | {row['call_count']} | {row['total_dur']/1000000:.2f} | {row['avg_dur']/1000:.2f} | {row['min_dur']/1000:.2f} | {row['max_dur']/1000000:.2f} | {pct:.2f}% |")
    report.append("")

    # 3. 接口分类分析
    report.append("## 3. JSI 接口分类分析\n")

    # 函数调用类
    cursor.execute("""
        SELECT COUNT(*) as cnt, SUM(dur) as total_dur, AVG(dur) as avg_dur
        FROM callstack WHERE callid = ?
        AND (name LIKE 'H:call%' OR name LIKE 'H:callAsConstructor%' OR name LIKE 'H:isFunction%')
    """, (thread_id,))
    func_calls = cursor.fetchone()

    # 属性访问类
    cursor.execute("""
        SELECT COUNT(*) as cnt, SUM(dur) as total_dur, AVG(dur) as avg_dur
        FROM callstack WHERE callid = ?
        AND (name LIKE 'H:getProperty%' OR name LIKE 'H:setProperty%' OR name LIKE 'H:hasProperty%')
    """, (thread_id,))
    prop_calls = cursor.fetchone()

    # 对象创建类
    cursor.execute("""
        SELECT COUNT(*) as cnt, SUM(dur) as total_dur, AVG(dur) as avg_dur
        FROM callstack WHERE callid = ?
        AND (name LIKE 'H:create%' OR name LIKE 'H:new%')
    """, (thread_id,))
    create_calls = cursor.fetchone()

    # 字符串/UTF8 操作类
    cursor.execute("""
        SELECT COUNT(*) as cnt, SUM(dur) as total_dur, AVG(dur) as avg_dur
        FROM callstack WHERE callid = ?
        AND (name LIKE 'H:utf8%' OR name LIKE 'H:createString%' OR name LIKE 'H:createPropNameID%')
    """, (thread_id,))
    str_calls = cursor.fetchone()

    # 数组操作类
    cursor.execute("""
        SELECT COUNT(*) as cnt, SUM(dur) as total_dur, AVG(dur) as avg_dur
        FROM callstack WHERE callid = ?
        AND (name LIKE 'H:array%' OR name LIKE 'H:getValueAtIndex%' OR name LIKE 'H:setValueAt%' OR name LIKE 'H:size_array%')
    """, (thread_id,))
    array_calls = cursor.fetchone()

    # 任务执行类
    cursor.execute("""
        SELECT COUNT(*) as cnt, SUM(dur) as total_dur, AVG(dur) as avg_dur
        FROM callstack WHERE callid = ?
        AND (name LIKE 'H:drainMicrotasks%' OR name LIKE 'H:queueMicrotask%' OR name LIKE 'H:evaluateJavaScript%')
    """, (thread_id,))
    task_calls = cursor.fetchone()

    report.append("### 3.1 接口分类耗时汇总\n")
    report.append("| 接口类型 | 调用次数 | 总耗时(ms) | 平均耗时(μs) | 说明 |")
    report.append("|----------|---------|-----------|-------------|------|")
    report.append(f"| 函数调用 | {func_calls['cnt']} | {func_calls['total_dur']/1000000:.2f} | {func_calls['avg_dur']/1000:.2f} | call, callAsConstructor, isFunction |")
    report.append(f"| 属性访问 | {prop_calls['cnt']} | {prop_calls['total_dur']/1000000:.2f} | {prop_calls['avg_dur']/1000:.2f} | getProperty, setProperty, hasProperty |")
    report.append(f"| 对象创建 | {create_calls['cnt']} | {create_calls['total_dur']/1000000:.2f} | {create_calls['avg_dur']/1000:.2f} | createObject, createArray, createPromise 等 |")
    report.append(f"| 字符串操作 | {str_calls['cnt']} | {str_calls['total_dur']/1000000:.2f} | {str_calls['avg_dur']/1000:.2f} | utf8转换, createString, createPropNameID |")
    report.append(f"| 数组操作 | {array_calls['cnt']} | {array_calls['total_dur']/1000000:.2f} | {array_calls['avg_dur']/1000:.2f} | getValueAtIndex, setValueAtIndex, size_array |")
    report.append(f"| 任务执行 | {task_calls['cnt']} | {task_calls['total_dur']/1000000:.2f} | {task_calls['avg_dur']/1000:.2f} | drainMicrotasks, evaluateJavaScript |")
    report.append("")

    # 4. 高频调用接口
    report.append("## 4. 高频调用接口 Top 10\n")
    report.append("| JSI 接口 | 调用次数 | 总耗时(ms) | 平均耗时(μs) |")
    report.append("|----------|---------|-----------|-------------|")

    cursor.execute("""
        SELECT
            REPLACE(name, '|M62', '') as jsi_interface,
            COUNT(*) as call_count,
            SUM(dur) as total_dur,
            AVG(dur) as avg_dur
        FROM callstack
        WHERE callid = ?
        AND name LIKE 'H:%'
        AND name NOT LIKE 'H:JSVMRuntime%'
        GROUP BY name
        ORDER BY COUNT(*) DESC
        LIMIT 10
    """, (thread_id,))

    for row in cursor.fetchall():
        report.append(f"| {row['jsi_interface']} | {row['call_count']} | {row['total_dur']/1000000:.2f} | {row['avg_dur']/1000:.2f} |")
    report.append("")

    # 5. 慢调用分析（耗时 > 10ms）
    report.append("## 5. 慢调用分析（单次耗时 > 10ms）\n")

    # H:call 慢调用
    report.append("### 5.1 H:call 慢调用\n")
    report.append("| 时间戳 | 耗时(ms) | 深度 |")
    report.append("|--------|---------|------|")

    cursor.execute("""
        SELECT ts, dur, depth
        FROM callstack
        WHERE callid = ? AND name LIKE 'H:call%'
        AND dur > 10000000
        ORDER BY dur DESC
        LIMIT 20
    """, (thread_id,))

    for row in cursor.fetchall():
        report.append(f"| {row['ts']} | {row['dur']/1000000:.2f} | {row['depth']} |")
    report.append("")

    # drainMicrotasks 慢调用
    report.append("### 5.2 H:drainMicrotasks 慢调用\n")
    report.append("| 时间戳 | 耗时(ms) | 深度 |")
    report.append("|--------|---------|------|")

    cursor.execute("""
        SELECT ts, dur, depth
        FROM callstack
        WHERE callid = ? AND name LIKE 'H:drainMicrotasks%'
        AND dur > 10000000
        ORDER BY dur DESC
    """, (thread_id,))

    for row in cursor.fetchall():
        report.append(f"| {row['ts']} | {row['dur']/1000000:.2f} | {row['depth']} |")
    report.append("")

    # evaluateJavaScript 慢调用
    report.append("### 5.3 H:evaluateJavaScript 调用\n")
    report.append("| 时间戳 | 耗时(ms) | 深度 |")
    report.append("|--------|---------|------|")

    cursor.execute("""
        SELECT ts, dur, depth
        FROM callstack
        WHERE callid = ? AND name LIKE 'H:evaluateJavaScript%'
        ORDER BY dur DESC
    """, (thread_id,))

    for row in cursor.fetchall():
        report.append(f"| {row['ts']} | {row['dur']/1000000:.2f} | {row['depth']} |")
    report.append("")

    # 6. 性能建议
    report.append("## 6. 性能优化建议\n")

    # 分析热点
    slow_call_total = 0
    for row in jsi_stats:
        if 'H:call' in row['jsi_interface']:
            slow_call_total = row['total_dur']
            if row['max_dur'] > 100000000:  # 100ms
                report.append(f"- **H:call** 存在超长调用（最大 {row['max_dur']/1000000:.2f}ms），建议检查调用目标函数的性能")

    # drainMicrotasks 分析
    for row in jsi_stats:
        if 'drainMicrotasks' in row['jsi_interface']:
            if row['max_dur'] > 50000000:  # 50ms
                report.append(f"- **H:drainMicrotasks** 存在长耗时调用（最大 {row['max_dur']/1000000:.2f}ms），建议减少微任务积压")

    # 高频字符串操作
    str_total = str_calls['total_dur']
    if str_total > 50000000:  # 50ms
        report.append(f"- **字符串/属性名操作** 总耗时 {str_total/1000000:.2f}ms，建议缓存常用属性名和字符串")

    # 高频属性访问
    prop_total = prop_calls['total_dur']
    if prop_total > 50000000:  # 50ms
        report.append(f"- **属性访问操作** 总耗时 {prop_total/1000000:.2f}ms（{prop_calls['cnt']}次），高频调用可能存在优化空间")

    report.append("\n---\n")
    report.append("*报告由 analyze_jsi_calls.py 自动生成*")

    conn.close()

    report_text = "\n".join(report)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"报告已保存到: {output_path}")

    return report_text


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='JSI 接口调用分析工具')
    parser.add_argument('db_file', help='数据库文件路径')
    parser.add_argument('--thread', '-t', type=int, default=964, help='线程 callid（默认 964=Taro_JS_2）')
    parser.add_argument('--output', '-o', default=None, help='报告输出路径')

    args = parser.parse_args()

    if not Path(args.db_file).exists():
        print(f"错误: 文件不存在 {args.db_file}")
        exit(1)

    report = analyze_jsi_calls(args.db_file, args.thread, args.output)
    print(report)
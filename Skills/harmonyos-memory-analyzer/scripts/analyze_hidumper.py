#!/usr/bin/env python3
"""
hidumper 内存数据分析和峰值对比脚本

功能：
1. 解析 hidumper CSV 数据（详细分类）
2. 解析 smaps CSV 数据（高频汇总）
3. 找出峰值内存时刻
4. 与 trace 分析的峰值时刻对比
5. 生成对比报告

用法:
    python3 analyze_hidumper.py <hidumper_csv> <smaps_csv> <trace_db> [-o report.md]
"""

import argparse
import csv
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from analyze_memory_enhanced import MemoryAnalyzer


def parse_hidumper_csv(csv_path: str) -> list:
    """解析 hidumper CSV 文件（详细分类格式）"""
    data = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                timestamp = int(row['timestamp'])
                pss_total_kb = int(row.get('pss_total', 0))
                native_heap_kb = int(row.get('native_heap_pss', 0))
                arkts_heap_kb = int(row.get('arkts_heap', 0))
                so_kb = int(row.get('so_size', 0))
                gl_kb = int(row.get('gl_size', 0))
                graph_kb = int(row.get('graph_size', 0))
                anonpage_other_kb = int(row.get('anonpage_other', 0))
                filepage_other_kb = int(row.get('filepage_other', 0))
                swap_total_kb = int(row.get('swap_total', 0))
                ttf_kb = int(row.get('ttf_size', 0))
                hap_kb = int(row.get('hap_size', 0))
                db_kb = int(row.get('db_size', 0))
                stack_kb = int(row.get('stack_size', 0))
                arkweb_pa_heap_kb = int(row.get('arkweb_pa_heap', 0))
                jsvm_heap_kb = int(row.get('jsvm_heap', 0))
                musl_heap_kb = int(row.get('musl_heap', 0))
                
                data.append({
                    'timestamp': timestamp,
                    'pss_total_kb': pss_total_kb,
                    'native_heap_kb': native_heap_kb,
                    'arkts_heap_kb': arkts_heap_kb,
                    'so_kb': so_kb,
                    'gl_kb': gl_kb,
                    'graph_kb': graph_kb,
                    'anonpage_other_kb': anonpage_other_kb,
                    'filepage_other_kb': filepage_other_kb,
                    'swap_total_kb': swap_total_kb,
                    'ttf_kb': ttf_kb,
                    'hap_kb': hap_kb,
                    'db_kb': db_kb,
                    'stack_kb': stack_kb,
                    'arkweb_pa_heap_kb': arkweb_pa_heap_kb,
                    'jsvm_heap_kb': jsvm_heap_kb,
                    'musl_heap_kb': musl_heap_kb,
                    'total_memory': pss_total_kb
                })
            except (ValueError, KeyError) as e:
                print(f"警告: 跳过无效行: {e}")
                continue
    
    return data


def parse_smaps_csv(csv_path: str) -> list:
    """解析 smaps CSV 文件（高频汇总格式）"""
    data = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                timestamp = int(row['timestamp'])
                rss_kb = int(row['rss_kb'])
                pss_kb = int(row['pss_kb'])
                pss_hhp_kb = int(row.get('pss_hhp_kb', 0))
                pss_anon_kb = int(row['pss_anon_kb'])
                pss_file_kb = int(row['pss_file_kb'])
                pss_shmem_kb = int(row['pss_shmem_kb'])
                anonymous_kb = int(row['anonymous_kb'])
                swap_kb = int(row['swap_kb'])
                
                data.append({
                    'timestamp': timestamp,
                    'rss_kb': rss_kb,
                    'pss_kb': pss_kb,
                    'pss_hhp_kb': pss_hhp_kb,
                    'pss_anon_kb': pss_anon_kb,
                    'pss_file_kb': pss_file_kb,
                    'pss_shmem_kb': pss_shmem_kb,
                    'anonymous_kb': anonymous_kb,
                    'swap_kb': swap_kb,
                    'total_memory': pss_kb
                })
            except (ValueError, KeyError) as e:
                print(f"警告: 跳过无效行: {e}")
                continue
    
    return data


def find_peak_from_hidumper(data: list) -> dict:
    """从 hidumper 数据中找出峰值"""
    if not data:
        return None
    
    peak = max(data, key=lambda x: x['total_memory'])
    min_ts = min(d['timestamp'] for d in data)
    
    return {
        'timestamp': peak['timestamp'],
        'offset_sec': (peak['timestamp'] - min_ts) / 1000.0,
        'gl_kb': peak['gl_kb'],
        'graph_kb': peak['graph_kb'],
        'arkts_heap_kb': peak['arkts_heap_kb'],
        'native_heap_kb': peak['native_heap_kb'],
        'hap_kb': peak['hap_kb'],
        'anonpage_other_kb': peak['anonpage_other_kb'],
        'stack_kb': peak['stack_kb'],
        'db_kb': peak['db_kb'],
        'so_kb': peak['so_kb'],
        'ttf_kb': peak['ttf_kb'],
        'filepage_other_kb': peak['filepage_other_kb'],
        'pss_total_kb': peak['pss_total_kb'],
        'total_memory_kb': peak['total_memory'],
        'total_memory_mb': peak['total_memory'] / 1024.0
    }


def find_peak_from_smaps(data: list) -> dict:
    """从 smaps 数据中找出峰值"""
    if not data:
        return None
    
    peak = max(data, key=lambda x: x['total_memory'])
    min_ts = min(d['timestamp'] for d in data)
    
    return {
        'timestamp': peak['timestamp'],
        'offset_sec': (peak['timestamp'] - min_ts) / 1000.0,
        'rss_kb': peak['rss_kb'],
        'pss_kb': peak['pss_kb'],
        'pss_hhp_kb': peak['pss_hhp_kb'],
        'pss_anon_kb': peak['pss_anon_kb'],
        'pss_file_kb': peak['pss_file_kb'],
        'pss_shmem_kb': peak['pss_shmem_kb'],
        'anonymous_kb': peak['anonymous_kb'],
        'swap_kb': peak['swap_kb'],
        'total_memory_kb': peak['total_memory'],
        'total_memory_mb': peak['total_memory'] / 1024.0
    }


def find_peak_from_trace(db_path: str) -> dict:
    """从 trace 数据库中找出峰值"""
    analyzer = MemoryAnalyzer(db_path, verbose=False)
    cursor = analyzer.conn.cursor()
    
    cursor.execute("""
        WITH callchain_events AS (
            SELECT 
                callchain_id,
                ts,
                (apply_size - release_size) as net_bytes,
                LAG(apply_size - release_size, 1, 0) OVER (PARTITION BY callchain_id ORDER BY ts) as prev_net_bytes
            FROM native_hook_statistic
            WHERE type = 0
        ),
        deltas AS (
            SELECT 
                ts,
                callchain_id,
                net_bytes - prev_net_bytes as delta
            FROM callchain_events
        ),
        bucket_deltas AS (
            SELECT 
                (ts / 1000000000) as bucket_sec,
                SUM(delta) as bucket_delta
            FROM deltas
            GROUP BY bucket_sec
        ),
        running_total AS (
            SELECT 
                bucket_sec,
                SUM(bucket_delta) OVER (ORDER BY bucket_sec) as total_bytes
            FROM bucket_deltas
        )
        SELECT 
            bucket_sec,
            total_bytes
        FROM running_total
        ORDER BY total_bytes DESC
        LIMIT 1
    """)
    
    row = cursor.fetchone()
    if not row:
        return None
    
    bucket_sec, total_bytes = row
    
    cursor.execute("""
        SELECT MIN(ts) / 1000000000
        FROM native_hook_statistic
        WHERE type = 0
    """)
    min_bucket = cursor.fetchone()[0]
    
    return {
        'bucket_sec': bucket_sec,
        'offset_sec': bucket_sec - min_bucket,
        'total_bytes': total_bytes,
        'total_mb': total_bytes / (1024 * 1024)
    }


def generate_comparison_report(hidumper_csv: str, smaps_csv: str, trace_db: str, output_path: str = None) -> str:
    """生成对比报告"""
    report = []
    report.append("# hidumper vs smaps vs Trace 峰值对比报告")
    report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"\nhidumper 数据: {hidumper_csv}")
    report.append(f"\nsmaps 数据: {smaps_csv}")
    report.append(f"\nTrace 数据库: {trace_db}")
    report.append("\n---\n")
    
    # 解析 hidumper 数据
    print("解析 hidumper 数据...")
    hidumper_data = parse_hidumper_csv(hidumper_csv)
    if not hidumper_data:
        report.append("错误: 无法解析 hidumper 数据")
        return "\n".join(report)
    
    print(f"  样本数: {len(hidumper_data)}")
    
    # 解析 smaps 数据
    print("解析 smaps 数据...")
    smaps_data = parse_smaps_csv(smaps_csv)
    if not smaps_data:
        report.append("错误: 无法解析 smaps 数据")
        return "\n".join(report)
    
    print(f"  样本数: {len(smaps_data)}")
    
    # 找出 hidumper 峰值
    print("分析 hidumper 峰值...")
    hidumper_peak = find_peak_from_hidumper(hidumper_data)
    if not hidumper_peak:
        report.append("错误: 无法找到 hidumper 峰值")
        return "\n".join(report)
    
    # 找出 smaps 峰值
    print("分析 smaps 峰值...")
    smaps_peak = find_peak_from_smaps(smaps_data)
    if not smaps_peak:
        report.append("错误: 无法找到 smaps 峰值")
        return "\n".join(report)
    
    # 找出 trace 峰值
    print("分析 trace 峰值...")
    trace_peak = find_peak_from_trace(trace_db)
    if not trace_peak:
        report.append("错误: 无法找到 trace 峰值")
        return "\n".join(report)
    
    # 生成报告
    report.append("## 1. 峰值对比\n")
    report.append("| 数据源 | 峰值时刻 (秒) | 峰值内存 (MB) |")
    report.append("|--------|--------------|--------------|")
    report.append(f"| hidumper (详细) | **{hidumper_peak['offset_sec']:.2f}** | **{hidumper_peak['total_memory_mb']:.2f}** |")
    report.append(f"| smaps (高频) | **{smaps_peak['offset_sec']:.2f}** | **{smaps_peak['total_memory_mb']:.2f}** |")
    report.append(f"| trace | **{trace_peak['offset_sec']:.2f}** | **{trace_peak['total_mb']:.2f}** |")
    
    time_diff_hidumper_trace = abs(hidumper_peak['offset_sec'] - trace_peak['offset_sec'])
    time_diff_smaps_trace = abs(smaps_peak['offset_sec'] - trace_peak['offset_sec'])
    memory_diff_hidumper_trace = abs(hidumper_peak['total_memory_mb'] - trace_peak['total_mb'])
    memory_diff_smaps_trace = abs(smaps_peak['total_memory_mb'] - trace_peak['total_mb'])
    
    report.append(f"\n**hidumper vs trace 时间差**: {time_diff_hidumper_trace:.2f} 秒")
    report.append(f"\n**smaps vs trace 时间差**: {time_diff_smaps_trace:.2f} 秒")
    report.append(f"\n**hidumper vs trace 内存差**: {memory_diff_hidumper_trace:.2f} MB")
    report.append(f"\n**smaps vs trace 内存差**: {memory_diff_smaps_trace:.2f} MB")
    
    if time_diff_hidumper_trace < 5 and time_diff_smaps_trace < 5:
        report.append("\n✅ 峰值时刻高度一致 (< 5 秒)")
    elif time_diff_hidumper_trace < 15 and time_diff_smaps_trace < 15:
        report.append("\n⚠️ 峰值时刻基本一致 (< 15 秒)")
    else:
        report.append("\n❌ 峰值时刻差异较大 (> 15 秒)")
    
    # hidumper 详细数据
    report.append("\n## 2. hidumper 峰值详情（详细分类）\n")
    report.append("| 指标 | 数值 (KB) | 数值 (MB) |")
    report.append("|------|----------|----------|")
    report.append(f"| **PSS Total (峰值)** | **{hidumper_peak['pss_total_kb']}** | **{hidumper_peak['pss_total_kb']/1024:.2f}** |")
    report.append(f"| GL | {hidumper_peak['gl_kb']} | {hidumper_peak['gl_kb']/1024:.2f} |")
    report.append(f"| Graph | {hidumper_peak['graph_kb']} | {hidumper_peak['graph_kb']/1024:.2f} |")
    report.append(f"| ArkTS Heap | {hidumper_peak['arkts_heap_kb']} | {hidumper_peak['arkts_heap_kb']/1024:.2f} |")
    report.append(f"| Native Heap | {hidumper_peak['native_heap_kb']} | {hidumper_peak['native_heap_kb']/1024:.2f} |")
    report.append(f"| HAP | {hidumper_peak['hap_kb']} | {hidumper_peak['hap_kb']/1024:.2f} |")
    report.append(f"| TTF | {hidumper_peak['ttf_kb']} | {hidumper_peak['ttf_kb']/1024:.2f} |")
    report.append(f"| DB | {hidumper_peak['db_kb']} | {hidumper_peak['db_kb']/1024:.2f} |")
    report.append(f"| Stack | {hidumper_peak['stack_kb']} | {hidumper_peak['stack_kb']/1024:.2f} |")
    report.append(f"| SO | {hidumper_peak['so_kb']} | {hidumper_peak['so_kb']/1024:.2f} |")
    report.append(f"| AnonPage other | {hidumper_peak['anonpage_other_kb']} | {hidumper_peak['anonpage_other_kb']/1024:.2f} |")
    report.append(f"| FilePage other | {hidumper_peak['filepage_other_kb']} | {hidumper_peak['filepage_other_kb']/1024:.2f} |")
    report.append(f"| Swap Total | {hidumper_peak.get('swap_total_kb', 0)} | {hidumper_peak.get('swap_total_kb', 0)/1024:.2f} |")
    report.append(f"| ArkWeb PA Heap | {hidumper_peak.get('arkweb_pa_heap_kb', 0)} | {hidumper_peak.get('arkweb_pa_heap_kb', 0)/1024:.2f} |")
    report.append(f"| JSVM Heap | {hidumper_peak.get('jsvm_heap_kb', 0)} | {hidumper_peak.get('jsvm_heap_kb', 0)/1024:.2f} |")
    report.append(f"| Musl Heap | {hidumper_peak.get('musl_heap_kb', 0)} | {hidumper_peak.get('musl_heap_kb', 0)/1024:.2f} |")
    
    # smaps 详细数据
    report.append("\n## 3. smaps 峰值详情（高频汇总）\n")
    report.append("| 指标 | 数值 (KB) | 数值 (MB) |")
    report.append("|------|----------|----------|")
    report.append(f"| RSS | {smaps_peak['rss_kb']} | {smaps_peak['rss_kb']/1024:.2f} |")
    report.append(f"| **PSS (峰值)** | **{smaps_peak['pss_kb']}** | **{smaps_peak['pss_kb']/1024:.2f}** |")
    report.append(f"| Pss_HHP | {smaps_peak['pss_hhp_kb']} | {smaps_peak['pss_hhp_kb']/1024:.2f} |")
    report.append(f"| Pss_Anon | {smaps_peak['pss_anon_kb']} | {smaps_peak['pss_anon_kb']/1024:.2f} |")
    report.append(f"| Pss_File | {smaps_peak['pss_file_kb']} | {smaps_peak['pss_file_kb']/1024:.2f} |")
    report.append(f"| Pss_Shmem | {smaps_peak['pss_shmem_kb']} | {smaps_peak['pss_shmem_kb']/1024:.2f} |")
    report.append(f"| Anonymous | {smaps_peak['anonymous_kb']} | {smaps_peak['anonymous_kb']/1024:.2f} |")
    report.append(f"| Swap | {smaps_peak['swap_kb']} | {smaps_peak['swap_kb']/1024:.2f} |")
    
    # hidumper 内存趋势
    report.append("\n## 4. hidumper 内存趋势 (每 10 秒)\n")
    report.append("| 时间 (秒) | PSS Total (MB) | Native Heap (MB) | ArkTS Heap (MB) |")
    report.append("|----------|----------------|------------------|-----------------|")
    
    min_ts = min(d['timestamp'] for d in hidumper_data)
    for i in range(0, len(hidumper_data), 10):
        if i < len(hidumper_data):
            d = hidumper_data[i]
            offset = (d['timestamp'] - min_ts) / 1000.0
            report.append(f"| {offset:.1f} | {d['pss_total_kb']/1024:.2f} | {d['native_heap_kb']/1024:.2f} | {d['arkts_heap_kb']/1024:.2f} |")
    
    # smaps 内存趋势
    report.append("\n## 5. smaps 内存趋势 (每 10 个样本)\n")
    report.append("| 时间 (秒) | PSS (MB) | Pss_Anon (MB) | Pss_File (MB) |")
    report.append("|----------|----------|---------------|---------------|")
    
    min_ts = min(d['timestamp'] for d in smaps_data)
    for i in range(0, len(smaps_data), 10):
        if i < len(smaps_data):
            d = smaps_data[i]
            offset = (d['timestamp'] - min_ts) / 1000.0
            report.append(f"| {offset:.1f} | {d['pss_kb']/1024:.2f} | {d['pss_anon_kb']/1024:.2f} | {d['pss_file_kb']/1024:.2f} |")
    
    # 生成报告
    report_text = "\n".join(report)
    
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"\n报告已保存到: {output_path}")
    
    return report_text


def main():
    parser = argparse.ArgumentParser(description='hidumper 内存数据分析和峰值对比')
    parser.add_argument('hidumper_csv', help='hidumper CSV 文件路径（详细分类）')
    parser.add_argument('smaps_csv', help='smaps CSV 文件路径（高频汇总）')
    parser.add_argument('trace_db', help='trace 数据库文件路径')
    parser.add_argument('-o', '--output', help='报告输出路径')
    
    args = parser.parse_args()
    
    generate_comparison_report(args.hidumper_csv, args.smaps_csv, args.trace_db, args.output)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
数据模式分析脚本 - 轻量版
用法: python3 analyze_data_mode.py <hidumper_csv> <smaps_csv> [-o output_dir]
"""

import argparse
import csv
import sys
from pathlib import Path

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.ticker as ticker
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


def parse_hidumper_csv(filepath):
    samples = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sample = {
                'timestamp': int(float(row['timestamp'])),
                'pss_total': int(float(row.get('pss_total', 0))),
                'native_heap_pss': int(float(row.get('native_heap_pss', 0))),
                'arkts_heap': int(float(row.get('arkts_heap', 0))),
                'so_size': int(float(row.get('so_size', 0))),
                'graph_size': int(float(row.get('graph_size', 0))),
                'gl_size': int(float(row.get('gl_size', 0))),
                'hap_size': int(float(row.get('hap_size', 0))),
                'filepage_other': int(float(row.get('filepage_other', 0))),
                'anonpage_other': int(float(row.get('anonpage_other', 0))),
            }
            samples.append(sample)
    return samples


def parse_smaps_csv(filepath):
    samples = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sample = {
                'timestamp': int(row['timestamp']),
                'pss_kb': int(row.get('pss_kb', 0)),
                'pss_anon_kb': int(row.get('pss_anon_kb', 0)),
                'pss_file_kb': int(row.get('pss_file_kb', 0)),
                'swap_kb': int(row.get('swap_kb', 0)),
            }
            samples.append(sample)
    return samples


def find_peak(samples, key='pss_total'):
    if not samples:
        return None
    return max(samples, key=lambda s: s[key])


def draw_chart(smaps_samples, hidumper_samples, output_path):
    if not HAS_MATPLOTLIB:
        print("警告: matplotlib 未安装，跳过画图")
        return

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), sharex=False)
    fig.suptitle('Memory PSS Trend (Data Mode)', fontsize=14, fontweight='bold')

    if smaps_samples:
        min_ts = smaps_samples[0]['timestamp']
        times = [(s['timestamp'] - min_ts) / 1000.0 for s in smaps_samples]
        pss_values = [s['pss_kb'] / 1024.0 for s in smaps_samples]
        anon_values = [s['pss_anon_kb'] / 1024.0 for s in smaps_samples]
        file_values = [s['pss_file_kb'] / 1024.0 for s in smaps_samples]

        peak_idx = pss_values.index(max(pss_values))

        ax1.fill_between(times, pss_values, alpha=0.3, color='blue')
        ax1.plot(times, pss_values, 'b-', linewidth=1.5, label='PSS Total')
        ax1.plot(times, anon_values, 'r-', linewidth=1, alpha=0.7, label='PSS Anon')
        ax1.plot(times, file_values, 'g-', linewidth=1, alpha=0.7, label='PSS File')
        ax1.axvline(x=times[peak_idx], color='red', linestyle='--', alpha=0.5)
        ax1.plot(times[peak_idx], pss_values[peak_idx], 'r*', markersize=15, zorder=5)
        y_range = max(pss_values) - min(pss_values)
        ax1.annotate(
            f'Peak: {pss_values[peak_idx]:.1f} MB\n@ {times[peak_idx]:.1f}s',
            xy=(times[peak_idx], pss_values[peak_idx]),
            xytext=(times[peak_idx] + max(times) * 0.05, pss_values[peak_idx] - y_range * 0.25),
            arrowprops=dict(arrowstyle='->', color='red', lw=1.5),
            fontsize=10, fontweight='bold', color='red',
            bbox=dict(boxstyle='round,pad=0.5', fc='yellow', ec='red', alpha=0.8)
        )
        ax1.set_ylabel('PSS (MB)')
        ax1.set_title(f'smaps PSS Trend — Peak: {pss_values[peak_idx]:.1f} MB @ {times[peak_idx]:.1f}s')
        ax1.legend(loc='upper left')
        ax1.grid(True, alpha=0.3)
        ax1.set_xlabel('Time (s)')

    if hidumper_samples:
        min_ts = hidumper_samples[0]['timestamp']
        times = [(s['timestamp'] - min_ts) / 1000.0 for s in hidumper_samples]
        pss_values = [s['pss_total'] / 1024.0 for s in hidumper_samples]
        nh_values = [s['native_heap_pss'] / 1024.0 for s in hidumper_samples]
        arkts_values = [s['arkts_heap'] / 1024.0 for s in hidumper_samples]
        graph_values = [s['graph_size'] / 1024.0 for s in hidumper_samples]
        gl_values = [s['gl_size'] / 1024.0 for s in hidumper_samples]

        peak_idx = pss_values.index(max(pss_values))

        ax2.plot(times, pss_values, 'b-o', linewidth=1.5, markersize=4, label='PSS Total')
        ax2.plot(times, nh_values, 'r-s', linewidth=1, markersize=3, alpha=0.7, label='Native Heap')
        ax2.plot(times, arkts_values, 'g-^', linewidth=1, markersize=3, alpha=0.7, label='ArkTS Heap')
        ax2.plot(times, graph_values, 'm-D', linewidth=1, markersize=3, alpha=0.7, label='Graph')
        ax2.plot(times, gl_values, 'c-v', linewidth=1, markersize=3, alpha=0.7, label='GL')
        ax2.axvline(x=times[peak_idx], color='red', linestyle='--', alpha=0.5)
        ax2.plot(times[peak_idx], pss_values[peak_idx], 'r*', markersize=15, zorder=5)
        y_range = max(pss_values) - min(pss_values)
        ax2.annotate(
            f'Peak: {pss_values[peak_idx]:.1f} MB\n@ {times[peak_idx]:.1f}s',
            xy=(times[peak_idx], pss_values[peak_idx]),
            xytext=(times[peak_idx] + max(times) * 0.05, pss_values[peak_idx] - y_range * 0.25),
            arrowprops=dict(arrowstyle='->', color='red', lw=1.5),
            fontsize=10, fontweight='bold', color='red',
            bbox=dict(boxstyle='round,pad=0.5', fc='yellow', ec='red', alpha=0.8)
        )
        ax2.set_ylabel('Memory (MB)')
        ax2.set_title(f'hidumper Memory Breakdown — Peak: {pss_values[peak_idx]:.1f} MB @ {times[peak_idx]:.1f}s')
        ax2.legend(loc='upper left', ncol=3)
        ax2.grid(True, alpha=0.3)
        ax2.set_xlabel('Time (s)')

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"图表已保存到: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='数据模式分析（轻量版）')
    parser.add_argument('hidumper_csv', help='hidumper CSV 文件路径')
    parser.add_argument('smaps_csv', nargs='?', default=None, help='smaps CSV 文件路径（可选）')
    parser.add_argument('-o', '--output', default=None, help='输出目录（默认与输入文件同目录）')
    args = parser.parse_args()

    output_dir = Path(args.output) if args.output else Path(args.hidumper_csv).parent
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"加载 hidumper 数据: {args.hidumper_csv}")
    hidumper_samples = parse_hidumper_csv(args.hidumper_csv)
    print(f"  样本数: {len(hidumper_samples)}")

    smaps_samples = []
    if args.smaps_csv:
        print(f"加载 smaps 数据: {args.smaps_csv}")
        smaps_samples = parse_smaps_csv(args.smaps_csv)
        print(f"  样本数: {len(smaps_samples)}")

    if hidumper_samples:
        peak = find_peak(hidumper_samples, 'pss_total')
        min_ts = hidumper_samples[0]['timestamp']
        peak_time = (peak['timestamp'] - min_ts) / 1000.0
        print(f"\n峰值时刻: {peak_time:.2f}s, PSS: {peak['pss_total']/1024.0:.2f} MB")

    if smaps_samples:
        peak = find_peak(smaps_samples, 'pss_kb')
        min_ts = smaps_samples[0]['timestamp']
        peak_time = (peak['timestamp'] - min_ts) / 1000.0
        print(f"smaps 峰值: {peak_time:.2f}s, PSS: {peak['pss_kb']/1024.0:.2f} MB")

    chart_path = output_dir / "memory_time_series.png"
    draw_chart(smaps_samples, hidumper_samples, chart_path)
    print(f"图表已保存到: {chart_path}")


if __name__ == '__main__':
    main()

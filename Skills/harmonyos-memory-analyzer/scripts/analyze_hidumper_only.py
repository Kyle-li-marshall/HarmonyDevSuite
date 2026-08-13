#!/usr/bin/env python3
"""
纯 hidumper + smaps 内存分析脚本（不需要 trace 数据）

功能：
1. 解析 hidumper CSV 数据（详细分类）
2. 解析 smaps CSV 数据（高频汇总）
3. 找出峰值内存时刻
4. 内存组成分析（占比 + 优化优先级）
5. 阶段对比分析（启动期 vs 稳定期 vs 峰值期）
6. 增长趋势分析（增长率 + 泄漏判断）
7. 异常检测（突增/突降 + 可能原因）
8. 优化建议（基于数据的具体建议）

用法:
    python3 analyze_hidumper_only.py <hidumper_csv> <smaps_csv> [-o report.md]
"""

import argparse
import csv
import sys
from pathlib import Path
from datetime import datetime

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


# hidumper 内存类型字段定义
HIDUMPER_MEMORY_TYPES = [
    ('native_heap_kb', 'Native Heap'),
    ('arkts_heap_kb', 'ArkTS Heap'),
    ('so_kb', 'SO'),
    ('graph_kb', 'Graph'),
    ('gl_kb', 'GL'),
    ('hap_kb', 'HAP'),
    ('anonpage_other_kb', 'AnonPage other'),
    ('filepage_other_kb', 'FilePage other'),
    ('stack_kb', 'Stack'),
    ('ttf_kb', 'TTF'),
    ('db_kb', 'DB'),
    ('arkweb_pa_heap_kb', 'ArkWeb PA Heap'),
    ('jsvm_heap_kb', 'JSVM Heap'),
    ('musl_heap_kb', 'Musl Heap'),
]


def parse_hidumper_csv(csv_path: str) -> list:
    """解析 hidumper CSV 文件（详细分类格式）"""
    data = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                timestamp = int(float(row['timestamp']))
                pss_total_kb = int(float(row.get('pss_total', 0)))
                native_heap_kb = int(float(row.get('native_heap_pss', 0)))
                native_heap_size_kb = int(float(row.get('native_heap_size', 0)))
                native_heap_alloc_kb = int(float(row.get('native_heap_alloc', 0)))
                native_heap_free_kb = int(float(row.get('native_heap_free', 0)))
                arkts_heap_kb = int(float(row.get('arkts_heap', 0)))
                so_kb = int(float(row.get('so_size', 0)))
                gl_kb = int(float(row.get('gl_size', 0)))
                graph_kb = int(float(row.get('graph_size', 0)))
                anonpage_other_kb = int(float(row.get('anonpage_other', 0)))
                filepage_other_kb = int(float(row.get('filepage_other', 0)))
                swap_total_kb = int(float(row.get('swap_total', 0)))
                ttf_kb = int(float(row.get('ttf_size', 0)))
                hap_kb = int(float(row.get('hap_size', 0)))
                db_kb = int(float(row.get('db_size', 0)))
                stack_kb = int(float(row.get('stack_size', 0)))
                arkweb_pa_heap_kb = int(float(row.get('arkweb_pa_heap', 0)))
                jsvm_heap_kb = int(float(row.get('jsvm_heap', 0)))
                musl_heap_kb = int(float(row.get('musl_heap', 0)))
                
                data.append({
                    'timestamp': timestamp,
                    'pss_total_kb': pss_total_kb,
                    'native_heap_kb': native_heap_kb,
                    'native_heap_size_kb': native_heap_size_kb,
                    'native_heap_alloc_kb': native_heap_alloc_kb,
                    'native_heap_free_kb': native_heap_free_kb,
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
    
    result = {
        'timestamp': peak['timestamp'],
        'offset_sec': (peak['timestamp'] - min_ts) / 1000.0,
        'pss_total_kb': peak['pss_total_kb'],
        'total_memory_kb': peak['total_memory'],
        'total_memory_mb': peak['total_memory'] / 1024.0,
        'native_heap_size_kb': peak.get('native_heap_size_kb', 0),
        'native_heap_alloc_kb': peak.get('native_heap_alloc_kb', 0),
        'native_heap_free_kb': peak.get('native_heap_free_kb', 0),
    }
    for key, _ in HIDUMPER_MEMORY_TYPES:
        result[key] = peak.get(key, 0)
    
    return result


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


def analyze_memory_composition(peak: dict) -> list:
    """分析内存组成（占比 + 优化优先级）"""
    total_kb = peak['pss_total_kb']
    if total_kb == 0:
        return []
    
    compositions = []
    for key, name in HIDUMPER_MEMORY_TYPES:
        kb = peak.get(key, 0)
        if kb > 0:
            pct = (kb / total_kb) * 100
            if pct >= 20:
                priority = '🔴 高'
            elif pct >= 5:
                priority = '🟡 中'
            else:
                priority = '🟢 低'
            compositions.append({
                'name': name,
                'kb': kb,
                'mb': kb / 1024.0,
                'pct': pct,
                'priority': priority,
            })
    
    compositions.sort(key=lambda x: -x['pct'])
    return compositions


def analyze_stages(data: list, peak_offset: float) -> dict:
    """阶段对比分析（启动期 vs 峰值期 vs 稳定期）"""
    if len(data) < 3:
        return None
    
    min_ts = min(d['timestamp'] for d in data)
    max_ts = max(d['timestamp'] for d in data)
    duration = (max_ts - min_ts) / 1000.0
    
    if duration < 5:
        return None
    
    startup_end = min(peak_offset, duration * 0.3)
    stable_start = max(peak_offset + 2, duration * 0.6)
    
    startup = [d for d in data if (d['timestamp'] - min_ts) / 1000.0 <= startup_end]
    peak_zone = [d for d in data if abs((d['timestamp'] - min_ts) / 1000.0 - peak_offset) <= 2]
    stable = [d for d in data if (d['timestamp'] - min_ts) / 1000.0 >= stable_start]
    
    def avg_field(samples, field):
        if not samples:
            return 0
        return sum(d.get(field, 0) for d in samples) / len(samples)
    
    stages = {}
    for stage_name, samples, time_range in [
        ('启动期', startup, f'0-{startup_end:.0f}s'),
        ('峰值期', peak_zone, f'{peak_offset-2:.0f}-{peak_offset+2:.0f}s'),
        ('稳定期', stable, f'{stable_start:.0f}-{duration:.0f}s'),
    ]:
        if samples:
            stages[stage_name] = {
                'time_range': time_range,
                'sample_count': len(samples),
                'pss_total_mb': avg_field(samples, 'pss_total_kb') / 1024.0,
                'native_heap_mb': avg_field(samples, 'native_heap_kb') / 1024.0,
                'arkts_heap_mb': avg_field(samples, 'arkts_heap_kb') / 1024.0,
                'so_mb': avg_field(samples, 'so_kb') / 1024.0,
                'graph_mb': avg_field(samples, 'graph_kb') / 1024.0,
            }
    
    return stages


def analyze_growth_trends(data: list, peak_offset: float) -> list:
    """增长趋势分析（各类型增长率 + 泄漏判断）
    
    比较峰值期 vs 稳定期的平均值，而非首尾样本，
    避免把启动加载误判为泄漏。
    """
    if len(data) < 3:
        return []
    
    min_ts = min(d['timestamp'] for d in data)
    max_ts = max(d['timestamp'] for d in data)
    duration = (max_ts - min_ts) / 1000.0
    
    if duration < 3:
        return []
    
    peak_zone = [d for d in data if abs((d['timestamp'] - min_ts) / 1000.0 - peak_offset) <= 2]
    stable_start = max(peak_offset + 3, duration * 0.6)
    stable_zone = [d for d in data if (d['timestamp'] - min_ts) / 1000.0 >= stable_start]
    
    if not peak_zone or not stable_zone:
        first = data[0]
        last = data[-1]
        peak_zone = [first]
        stable_zone = [last]
    
    def avg_field(samples, field):
        return sum(d.get(field, 0) for d in samples) / len(samples)
    
    first = data[0]
    last = data[-1]
    
    trends = []
    for key, name in HIDUMPER_MEMORY_TYPES:
        peak_val = avg_field(peak_zone, key)
        stable_val = avg_field(stable_zone, key)
        change = stable_val - peak_val
        
        if peak_val > 0:
            change_pct = (change / peak_val) * 100
        elif stable_val > 0:
            change_pct = float('inf')
        else:
            change_pct = 0
        
        start_val = first.get(key, 0)
        end_val = last.get(key, 0)
        
        if change_pct == float('inf'):
            trend_icon = '🆕'
            trend_text = '新增'
        elif change_pct > 10:
            trend_icon = '📈'
            trend_text = '峰值后增长'
        elif change_pct > 3:
            trend_icon = '↗️'
            trend_text = '峰值后微增'
        elif change_pct < -10:
            trend_icon = '📉'
            trend_text = '峰值后下降'
        elif change_pct < -3:
            trend_icon = '↘️'
            trend_text = '峰值后微降'
        else:
            trend_icon = '➡️'
            trend_text = '峰值后稳定'
        
        leak_flag = ''
        if change_pct > 5 and change > 5 * 1024:
            leak_flag = ' ⚠️ 可能泄漏'
        
        overall_change = end_val - start_val
        if start_val > 0:
            overall_pct = (overall_change / start_val) * 100
        elif end_val > 0:
            overall_pct = float('inf')
        else:
            overall_pct = 0
        
        trends.append({
            'name': name,
            'start_mb': start_val / 1024.0,
            'end_mb': end_val / 1024.0,
            'peak_mb': peak_val / 1024.0,
            'stable_mb': stable_val / 1024.0,
            'change_mb': change / 1024.0,
            'change_pct': change_pct,
            'trend_icon': trend_icon,
            'trend_text': trend_text,
            'leak_flag': leak_flag,
        })
    
    trends.sort(key=lambda x: -abs(x['change_mb']))
    return trends


def detect_anomalies(data: list) -> list:
    """异常检测（突增/突降）"""
    if len(data) < 3:
        return []
    
    min_ts = min(d['timestamp'] for d in data)
    anomalies = []
    
    for i in range(1, len(data)):
        prev = data[i - 1]
        curr = data[i]
        
        prev_pss = prev['pss_total_kb']
        curr_pss = curr['total_memory']
        
        if prev_pss == 0:
            continue
        
        change_kb = curr_pss - prev_pss
        change_pct = (change_kb / prev_pss) * 100
        time_diff = (curr['timestamp'] - prev['timestamp']) / 1000.0
        
        if abs(change_pct) < 10 or abs(change_kb) < 20 * 1024:
            continue
        
        offset = (curr['timestamp'] - min_ts) / 1000.0
        
        main_contributors = []
        for key, name in HIDUMPER_MEMORY_TYPES:
            type_change = curr.get(key, 0) - prev.get(key, 0)
            if abs(type_change) > 5 * 1024:
                main_contributors.append((name, type_change / 1024.0))
        
        main_contributors.sort(key=lambda x: -abs(x[1]))
        
        if change_pct > 0:
            event_type = '📈 突增'
        else:
            event_type = '📉 突降'
        
        anomalies.append({
            'offset_sec': offset,
            'event_type': event_type,
            'change_mb': change_kb / 1024.0,
            'change_pct': change_pct,
            'time_diff_sec': time_diff,
            'contributors': main_contributors[:3],
        })
    
    anomalies.sort(key=lambda x: -abs(x['change_mb']))
    return anomalies[:10]


def generate_optimization_suggestions(compositions: list, trends: list, anomalies: list) -> list:
    """生成优化建议"""
    suggestions = []
    
    for comp in compositions:
        if comp['pct'] >= 20:
            name = comp['name']
            mb = comp['mb']
            pct = comp['pct']
            
            if name == 'ArkTS Heap':
                suggestions.append({
                    'priority': '🔴 高',
                    'title': f'{name} ({mb:.0f} MB, {pct:.1f}%)',
                    'details': [
                        'ArkTS 对象占用过大，是主要内存消耗',
                        '建议: 减少临时对象创建，使用对象池复用',
                        '建议: 检查是否有大数组或大对象未及时释放',
                        '建议: 使用 trace 模式深度分析 ArkTS 调用栈',
                    ]
                })
            elif name == 'Native Heap':
                suggestions.append({
                    'priority': '🔴 高',
                    'title': f'{name} ({mb:.0f} MB, {pct:.1f}%)',
                    'details': [
                        'Native 堆内存占用较大',
                        '建议: 使用 trace 模式定位具体泄漏调用栈',
                        '建议: 检查 C/C++ 代码中的 malloc/free 配对',
                        '建议: 考虑使用内存池减少频繁分配',
                    ]
                })
            elif name == 'SO':
                suggestions.append({
                    'priority': '🟡 中',
                    'title': f'{name} ({mb:.0f} MB, {pct:.1f}%)',
                    'details': [
                        '动态库代码段和数据段占用较高',
                        '建议: 检查是否有不必要的 SO 加载',
                        '建议: 考虑延迟加载（dlopen）非关键 SO',
                    ]
                })
            elif name == 'Graph':
                suggestions.append({
                    'priority': '🟡 中',
                    'title': f'{name} ({mb:.0f} MB, {pct:.1f}%)',
                    'details': [
                        '图形渲染内存占用较高',
                        '建议: 优化 UI 组件，减少复杂图层',
                        '建议: 检查是否有离屏渲染或过度绘制',
                    ]
                })
            elif name == 'GL':
                suggestions.append({
                    'priority': '🟡 中',
                    'title': f'{name} ({mb:.0f} MB, {pct:.1f}%)',
                    'details': [
                        'OpenGL 纹理/缓冲区占用较高',
                        '建议: 减小纹理尺寸，使用压缩纹理格式',
                        '建议: 及时释放不再使用的 GL 资源',
                    ]
                })
            else:
                suggestions.append({
                    'priority': '🟡 中' if comp['pct'] >= 10 else '🟢 低',
                    'title': f'{name} ({mb:.0f} MB, {pct:.1f}%)',
                    'details': [
                        f'{name} 占用 {pct:.1f}%，可关注',
                    ]
                })
    
    leak_trends = [t for t in trends if t['leak_flag']]
    if leak_trends:
        names = ', '.join(t['name'] for t in leak_trends)
        suggestions.append({
            'priority': '🔴 高',
            'title': f'疑似内存泄漏: {names}',
            'details': [
                '以下内存类型在采集期间持续增长，可能存在泄漏',
                '建议: 使用 trace 模式（--type nativehook）深度分析',
                '建议: 延长采集时间观察是否持续增长',
            ]
        })
    
    if anomalies:
        big_anomalies = [a for a in anomalies if abs(a['change_mb']) > 50]
        if big_anomalies:
            suggestions.append({
                'priority': '🟡 中',
                'title': f'检测到 {len(big_anomalies)} 次大幅内存波动 (>50 MB)',
                'details': [
                    '大幅波动通常与页面加载、大数据解析、GC 触发相关',
                    '建议: 对照应用操作日志，定位波动原因',
                    '建议: 减少一次性大内存分配，改为流式处理',
                ]
            })
    
    return suggestions


def generate_time_series_chart(hidumper_data: list, output_dir: str) -> str:
    """生成 hidumper 时间序列图表，返回图片文件名"""
    if not HAS_MATPLOTLIB or not hidumper_data:
        return None
    
    min_ts = min(d['timestamp'] for d in hidumper_data)
    
    times = [(d['timestamp'] - min_ts) / 1000.0 for d in hidumper_data]
    pss_total = [d['pss_total_kb'] / 1024.0 for d in hidumper_data]
    native = [d['native_heap_kb'] / 1024.0 for d in hidumper_data]
    arkts = [d['arkts_heap_kb'] / 1024.0 for d in hidumper_data]
    so = [d['so_kb'] / 1024.0 for d in hidumper_data]
    graph = [d['graph_kb'] / 1024.0 for d in hidumper_data]
    gl = [d['gl_kb'] / 1024.0 for d in hidumper_data]
    
    plt.rcParams['font.size'] = 10
    plt.rcParams['axes.labelsize'] = 11
    plt.rcParams['legend.fontsize'] = 9
    
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), sharex=True)
    
    ax1.plot(times, pss_total, 'k-', linewidth=2.5, label='PSS Total', zorder=5)
    ax1.fill_between(times, 0, pss_total, alpha=0.08, color='black')
    
    peak_idx = pss_total.index(max(pss_total))
    ax1.annotate(f'Peak: {pss_total[peak_idx]:.0f} MB',
                xy=(times[peak_idx], pss_total[peak_idx]),
                xytext=(times[peak_idx] + 2, pss_total[peak_idx] + 30),
                arrowprops=dict(arrowstyle='->', color='red', lw=1.5),
                fontsize=10, color='red', fontweight='bold')
    
    ax1.set_ylabel('Memory (MB)')
    ax1.set_title('Memory Time Series (hidumper)', fontsize=14, fontweight='bold')
    ax1.legend(loc='upper left', framealpha=0.9)
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(bottom=0)
    
    ax2.plot(times, native, '#e74c3c', linewidth=1.8, label='Native Heap')
    ax2.plot(times, arkts, '#3498db', linewidth=1.8, label='ArkTS Heap')
    ax2.plot(times, so, '#2ecc71', linewidth=1.5, label='SO')
    ax2.plot(times, graph, '#9b59b6', linewidth=1.5, label='Graph')
    ax2.plot(times, gl, '#f39c12', linewidth=1.5, label='GL')
    
    ax2.set_xlabel('Time (seconds)')
    ax2.set_ylabel('Memory (MB)')
    ax2.set_title('Memory Breakdown by Type', fontsize=12, fontweight='bold')
    ax2.legend(loc='upper left', ncol=3, framealpha=0.9)
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(bottom=0)
    
    plt.tight_layout()
    
    chart_filename = 'memory_time_series.png'
    chart_path = str(Path(output_dir) / chart_filename)
    plt.savefig(chart_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    
    print(f"  时间序列图表已保存: {chart_path}")
    return chart_filename


def generate_comparison_report(hidumper_csv: str, smaps_csv: str = None, output_path: str = None) -> str:
    """生成对比报告"""
    report = []
    report.append("# hidumper 内存深度分析报告（采样模式）")
    report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"\nhidumper 数据: {hidumper_csv}")
    if smaps_csv:
        report.append(f"\nsmaps 数据: {smaps_csv}")
    report.append("\n---\n")
    
    print("解析 hidumper 数据...")
    hidumper_data = parse_hidumper_csv(hidumper_csv)
    if not hidumper_data:
        report.append("错误: 无法解析 hidumper 数据")
        return "\n".join(report)
    print(f"  样本数: {len(hidumper_data)}")
    
    smaps_data = None
    smaps_peak = None
    if smaps_csv:
        print("解析 smaps 数据...")
        smaps_data = parse_smaps_csv(smaps_csv)
        if smaps_data:
            print(f"  样本数: {len(smaps_data)}")
        else:
            print("  警告: smaps 数据为空，跳过 smaps 分析")
    
    print("分析 hidumper 峰值...")
    hidumper_peak = find_peak_from_hidumper(hidumper_data)
    if not hidumper_peak:
        report.append("错误: 无法找到 hidumper 峰值")
        return "\n".join(report)
    
    if smaps_data:
        print("分析 smaps 峰值...")
        smaps_peak = find_peak_from_smaps(smaps_data)
    
    min_ts = min(d['timestamp'] for d in hidumper_data)
    max_ts = max(d['timestamp'] for d in hidumper_data)
    duration = (max_ts - min_ts) / 1000.0
    
    sample_info = f"**采集时长**: {duration:.1f} 秒 | **hidumper 样本**: {len(hidumper_data)}"
    if smaps_data:
        sample_info += f" | **smaps 样本**: {len(smaps_data)}"
    report.append(sample_info)
    
    # Section 1: 峰值对比
    report.append("\n## 1. 峰值对比\n")
    report.append("| 数据源 | 峰值时刻 (秒) | 峰值内存 (MB) |")
    report.append("|--------|--------------|--------------|")
    report.append(f"| hidumper (详细) | **{hidumper_peak['offset_sec']:.2f}** | **{hidumper_peak['total_memory_mb']:.2f}** |")
    if smaps_peak:
        report.append(f"| smaps (高频) | **{smaps_peak['offset_sec']:.2f}** | **{smaps_peak['total_memory_mb']:.2f}** |")
        
        time_diff = abs(hidumper_peak['offset_sec'] - smaps_peak['offset_sec'])
        memory_diff = abs(hidumper_peak['total_memory_mb'] - smaps_peak['total_memory_mb'])
        
        report.append(f"\n**时间差**: {time_diff:.2f} 秒 | **内存差**: {memory_diff:.2f} MB")
        
        if time_diff < 5:
            report.append("\n✅ 峰值时刻高度一致 (< 5 秒)")
        elif time_diff < 15:
            report.append("\n⚠️ 峰值时刻基本一致 (< 15 秒)")
        else:
            report.append("\n❌ 峰值时刻差异较大 (> 15 秒)")
    
    # Section 2: 内存组成分析
    print("分析内存组成...")
    compositions = analyze_memory_composition(hidumper_peak)
    
    report.append("\n## 2. 内存组成分析（峰值时刻）\n")
    report.append("| 类型 | 大小 (MB) | 占比 | 优化优先级 |")
    report.append("|------|----------|------|-----------|")
    for comp in compositions:
        report.append(f"| {comp['name']} | {comp['mb']:.2f} | {comp['pct']:.1f}% | {comp['priority']} |")
    
    top_types = compositions[:3]
    if top_types:
        top_pct = sum(c['pct'] for c in top_types)
        top_names = ' + '.join(c['name'] for c in top_types)
        report.append(f"\n**洞察**: {top_names} 合计占比 **{top_pct:.1f}%**，是主要优化目标")
    
    # Section 3: 阶段对比分析
    print("分析阶段对比...")
    stages = analyze_stages(hidumper_data, hidumper_peak['offset_sec'])
    
    report.append("\n## 3. 阶段对比分析\n")
    if stages and len(stages) >= 2:
        report.append("| 阶段 | 时间范围 | PSS (MB) | Native (MB) | ArkTS (MB) | SO (MB) | Graph (MB) |")
        report.append("|------|---------|----------|-------------|------------|---------|-----------|")
        for stage_name in ['启动期', '峰值期', '稳定期']:
            if stage_name in stages:
                s = stages[stage_name]
                report.append(f"| {stage_name} | {s['time_range']} | {s['pss_total_mb']:.1f} | {s['native_heap_mb']:.1f} | {s['arkts_heap_mb']:.1f} | {s['so_mb']:.1f} | {s['graph_mb']:.1f} |")
        
        if '启动期' in stages and '峰值期' in stages:
            startup_pss = stages['启动期']['pss_total_mb']
            peak_pss = stages['峰值期']['pss_total_mb']
            if startup_pss > 0:
                growth = peak_pss - startup_pss
                growth_pct = (growth / startup_pss) * 100
                report.append(f"\n**洞察**: 启动期 → 峰值期 PSS 增长 **{growth:.1f} MB ({growth_pct:.1f}%)**")
        
        if '峰值期' in stages and '稳定期' in stages:
            peak_pss = stages['峰值期']['pss_total_mb']
            stable_pss = stages['稳定期']['pss_total_mb']
            if peak_pss > 0:
                drop = stable_pss - peak_pss
                drop_pct = (drop / peak_pss) * 100
                if drop < 0:
                    report.append(f"\n**洞察**: 峰值期 → 稳定期 PSS 回落 **{abs(drop):.1f} MB ({abs(drop_pct):.1f}%)**，说明有临时对象被释放")
                else:
                    report.append(f"\n**洞察**: 峰值期 → 稳定期 PSS 未回落 (+{drop:.1f} MB)，可能存在内存泄漏")
    else:
        report.append("样本数不足，无法进行阶段对比分析")
    
    # Section 4: 增长趋势分析
    print("分析增长趋势...")
    trends = analyze_growth_trends(hidumper_data, hidumper_peak['offset_sec'])
    
    report.append("\n## 4. 增长趋势分析（峰值后变化）\n")
    if trends:
        report.append("| 类型 | 峰值期 (MB) | 稳定期 (MB) | 变化 (MB) | 变化率 | 趋势 |")
        report.append("|------|------------|------------|----------|--------|------|")
        for t in trends:
            if t['change_pct'] == float('inf'):
                pct_str = '新增'
            else:
                pct_str = f"{t['change_pct']:+.1f}%"
            report.append(f"| {t['name']} | {t['peak_mb']:.1f} | {t['stable_mb']:.1f} | {t['change_mb']:+.1f} | {pct_str} | {t['trend_icon']} {t['trend_text']}{t['leak_flag']} |")
        
        leak_trends = [t for t in trends if t['leak_flag']]
        if leak_trends:
            report.append(f"\n**⚠️ 泄漏警告**: {', '.join(t['name'] for t in leak_trends)} 持续增长，建议使用 trace 模式深度分析")
    else:
        report.append("样本数不足，无法进行增长趋势分析")
    
    # Section 5: 异常检测
    print("检测异常...")
    anomalies = detect_anomalies(hidumper_data)
    
    report.append("\n## 5. 异常检测\n")
    if anomalies:
        report.append("| 时刻 (秒) | 事件 | 变化 (MB) | 变化率 | 主要贡献 |")
        report.append("|----------|------|----------|--------|---------|")
        for a in anomalies:
            contributors_str = ', '.join(f"{name} ({change:+.0f} MB)" for name, change in a['contributors'])
            report.append(f"| {a['offset_sec']:.1f} | {a['event_type']} | {a['change_mb']:+.1f} | {a['change_pct']:+.1f}% | {contributors_str} |")
        
        big_anomalies = [a for a in anomalies if abs(a['change_mb']) > 50]
        if big_anomalies:
            report.append(f"\n**洞察**: 检测到 {len(big_anomalies)} 次大幅波动 (>50 MB)，通常与页面加载、大数据解析、GC 触发相关")
    else:
        report.append("未检测到显著异常波动（变化 <10% 或 <20 MB）")
    
    # Section 6: 优化建议
    print("生成优化建议...")
    suggestions = generate_optimization_suggestions(compositions, trends, anomalies)
    
    report.append("\n## 6. 优化建议\n")
    if suggestions:
        for i, s in enumerate(suggestions, 1):
            report.append(f"### {i}. {s['priority']} {s['title']}\n")
            for detail in s['details']:
                report.append(f"- {detail}")
            report.append("")
    else:
        report.append("当前内存使用合理，暂无特别优化建议")
    
    # Section 7: hidumper 峰值详情
    report.append("\n## 7. hidumper 峰值详情（详细分类）\n")
    report.append("| 指标 | 数值 (KB) | 数值 (MB) |")
    report.append("|------|----------|----------|")
    report.append(f"| **PSS Total (峰值)** | **{hidumper_peak['pss_total_kb']}** | **{hidumper_peak['pss_total_kb']/1024:.2f}** |")
    for key, name in HIDUMPER_MEMORY_TYPES:
        kb = hidumper_peak.get(key, 0)
        report.append(f"| {name} | {kb} | {kb/1024:.2f} |")
    report.append(f"| Swap Total | {hidumper_peak.get('swap_total_kb', 0)} | {hidumper_peak.get('swap_total_kb', 0)/1024:.2f} |")
    
    # Section 8: smaps 峰值详情
    if smaps_peak:
        report.append("\n## 8. smaps 峰值详情（高频汇总）\n")
        report.append("| 指标 | 数值 (KB) | 数值 (MB) |")
        report.append("|------|----------|----------|")
        report.append(f"| RSS | {smaps_peak['rss_kb']} | {smaps_peak['rss_kb']/1024:.2f} |")
        report.append(f"| **PSS (峰值)** | **{smaps_peak['pss_kb']}** | **{smaps_peak['pss_kb']/1024:.2f}** |")
        report.append(f"| Pss_Anon | {smaps_peak['pss_anon_kb']} | {smaps_peak['pss_anon_kb']/1024:.2f} |")
        report.append(f"| Pss_File | {smaps_peak['pss_file_kb']} | {smaps_peak['pss_file_kb']/1024:.2f} |")
        report.append(f"| Pss_Shmem | {smaps_peak['pss_shmem_kb']} | {smaps_peak['pss_shmem_kb']/1024:.2f} |")
        report.append(f"| Anonymous | {smaps_peak['anonymous_kb']} | {smaps_peak['anonymous_kb']/1024:.2f} |")
        report.append(f"| Swap | {smaps_peak['swap_kb']} | {smaps_peak['swap_kb']/1024:.2f} |")
    
    # 生成时间序列图表
    chart_filename = None
    if output_path:
        output_dir = str(Path(output_path).parent)
        print("生成时间序列图表...")
        chart_filename = generate_time_series_chart(hidumper_data, output_dir)
    
    # Section 9: 完整时间序列
    report.append("\n## 9. hidumper 完整时间序列\n")
    
    if chart_filename:
        report.append(f"![Memory Time Series]({chart_filename})\n")
    
    report.append("| 时间 (秒) | PSS Total (MB) | Native (MB) | ArkTS (MB) | SO (MB) | Graph (MB) |")
    report.append("|----------|---------------|-------------|------------|---------|-----------|")
    for d in hidumper_data:
        offset = (d['timestamp'] - min_ts) / 1000.0
        report.append(f"| {offset:.1f} | {d['pss_total_kb']/1024:.1f} | {d['native_heap_kb']/1024:.1f} | {d['arkts_heap_kb']/1024:.1f} | {d['so_kb']/1024:.1f} | {d['graph_kb']/1024:.1f} |")
    
    report.append("\n---\n")
    report.append("*报告由 analyze_hidumper_only.py 生成（采样模式深度分析）*")
    
    report_text = "\n".join(report)
    
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"\n报告已保存到: {output_path}")
    
    return report_text


def main():
    parser = argparse.ArgumentParser(description='hidumper 内存深度分析（采样模式）')
    parser.add_argument('hidumper_csv', help='hidumper CSV 文件路径')
    parser.add_argument('smaps_csv', nargs='?', default=None, help='smaps CSV 文件路径（可选）')
    parser.add_argument('-o', '--output', help='输出报告路径')
    
    args = parser.parse_args()
    
    generate_comparison_report(args.hidumper_csv, args.smaps_csv, args.output)


if __name__ == '__main__':
    main()

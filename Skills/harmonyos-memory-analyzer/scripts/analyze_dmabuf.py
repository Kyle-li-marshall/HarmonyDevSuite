#!/usr/bin/env python3
"""
DMA Buffer 分析报告生成脚本
解析 /proc/process_dmabuf_info 原始数据，生成 Markdown 分析报告

支持单独执行，不需要 trace。

用法:
    python3 analyze_dmabuf.py --input dmabuf_raw.txt --output dmabuf_analysis.md
    python3 analyze_dmabuf.py -i dmabuf_raw.txt -o dmabuf_analysis.md --target-pkg com.jd.hm.mall
    python3 analyze_dmabuf.py -i dmabuf_raw.txt  # 输出到 stdout

输入: dmabuf_raw.txt（capture_dmabuf_device.sh 的输出，或 hdc shell "cat /proc/process_dmabuf_info" 的重定向）
输出: Markdown 分析报告
"""

import argparse
import os
import re
import sys
from collections import defaultdict
from datetime import datetime


def parse_raw_file(filepath):
    """解析原始 dmabuf 文件"""
    with open(filepath, 'r', errors='ignore') as f:
        lines = f.readlines()

    samples = []
    current_ts = None
    current_buffers = []
    current_totals = []

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith('===SAMPLE_TS:'):
            if current_ts is not None:
                samples.append((current_ts, current_buffers, current_totals))
            current_ts = line.split(':')[1].rstrip('=')
            current_buffers = []
            current_totals = []
        elif line.startswith('Total dmabuf size of'):
            current_totals.append(line)
        elif line.startswith('Dma-buf objects usage') or line.startswith('#'):
            continue
        else:
            if 'size_bytes' in line and 'buf_type' in line:
                continue
            parts = line.split()
            if len(parts) >= 10:
                try:
                    int(parts[3])
                except ValueError:
                    continue
                buf = {
                    'process': parts[0],
                    'pid': parts[1],
                    'fd': parts[2],
                    'size_bytes': int(parts[3]),
                    'ino': parts[4],
                    'exp_pid': parts[5] if len(parts) > 5 else '',
                    'exp_task_comm': parts[6] if len(parts) > 6 else '',
                    'buf_name': parts[7] if len(parts) > 7 else '',
                    'exp_name': parts[8] if len(parts) > 8 else '',
                    'can_reclaim': parts[9] if len(parts) > 9 else '',
                    'is_reclaim': parts[10] if len(parts) > 10 else '',
                    'buf_type': parts[11] if len(parts) > 11 else 'NULL',
                    'reclaim_info': parts[12] if len(parts) > 12 else 'NULL',
                    'leak_type': parts[13] if len(parts) > 13 else 'NULL',
                }
                current_buffers.append(buf)

    if current_ts is not None:
        samples.append((current_ts, current_buffers, current_totals))

    return samples


def extract_web_surface_id(buf):
    """提取 web-surface-id"""
    text = f"{buf.get('buf_type', '')} {buf.get('reclaim_info', '')} {buf.get('leak_type', '')}"
    match = re.search(r'web-surface-(\S+)', text)
    if match:
        sid = match.group(1).strip()
        return sid if sid else None
    return None


def format_mb(bytes_val):
    """格式化为 MB"""
    return f"{bytes_val / 1024 / 1024:.1f} MB"


def is_target_related(buf, target_pkg):
    """判断是否与目标应用相关"""
    if not target_pkg:
        return True  # 不过滤
    text = f"{buf['process']} {buf.get('exp_task_comm', '')} {buf.get('buf_type', '')} {buf.get('reclaim_info', '')}"
    pkg_short = target_pkg.replace('com.', '').split('.')[-1] if '.' in target_pkg else target_pkg
    return target_pkg in text or pkg_short in text or 'jd.hm' in text if 'jd' in target_pkg.lower() else target_pkg in text


def generate_report(samples, target_pkg=None):
    """生成 Markdown 报告"""
    lines = []
    lines.append("# DMA Buffer 分析报告")
    lines.append("")
    lines.append(f"> 分析时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if target_pkg:
        lines.append(f"> 目标应用: {target_pkg}")
    lines.append(f"> 采样点数: {len(samples)}")
    lines.append("")

    if not samples:
        lines.append("无采样数据。")
        return '\n'.join(lines)

    # 如果只有一个采样点（单次抓取），分析该点
    # 如果有多个采样点，分析最后一个（最新）+趋势

    last_ts, last_buffers, last_totals = samples[-1]

    # === 1. 总览 ===
    lines.append("## 1. 总览")
    lines.append("")

    all_inos = set()
    total_fd_refs = 0
    total_bytes_fd = 0
    for buf in last_buffers:
        all_inos.add(buf['ino'])
        total_fd_refs += 1
        total_bytes_fd += buf['size_bytes']

    ino_sizes = {}
    for buf in last_buffers:
        if buf['ino'] not in ino_sizes:
            ino_sizes[buf['ino']] = buf['size_bytes']

    physical_total = sum(ino_sizes.values())

    lines.append("| 指标 | 值 |")
    lines.append("|------|-----|")
    lines.append(f"| FD 引用总数 | {total_fd_refs} |")
    lines.append(f"| FD 引用总大小（含重复） | {format_mb(total_bytes_fd)} |")
    lines.append(f"| 唯一 buffer 数（ino 去重） | {len(all_inos)} |")
    lines.append(f"| **物理 DMA 总量（去重后）** | **{format_mb(physical_total)}** |")
    lines.append("")

    # === 2. 全部进程汇总 ===
    lines.append("## 2. 全部进程 DMA 汇总")
    lines.append("")
    lines.append("| 进程 | FD 数 | 总大小 | 唯一 buffer | 物理大小 |")
    lines.append("|------|-------|--------|------------|---------|")

    by_proc = defaultdict(lambda: {'fds': 0, 'total': 0, 'inos': set(), 'pid': ''})
    for buf in last_buffers:
        info = by_proc[buf['process']]
        info['fds'] += 1
        info['total'] += buf['size_bytes']
        info['inos'].add(buf['ino'])
        info['pid'] = buf['pid']

    for proc, info in sorted(by_proc.items(), key=lambda x: -x[1]['total']):
        proc_ino_sizes = {}
        for buf in last_buffers:
            if buf['process'] == proc and buf['ino'] not in proc_ino_sizes:
                proc_ino_sizes[buf['ino']] = buf['size_bytes']
        proc_physical = sum(proc_ino_sizes.values())
        lines.append(f"| {proc} | {info['fds']} | {format_mb(info['total'])} | {len(info['inos'])} | {format_mb(proc_physical)} |")

    lines.append("")

    # Process totals from raw output
    if last_totals:
        lines.append("**系统进程 DMA 总量**（原始输出）:")
        lines.append("```")
        for t in last_totals:
            lines.append(f"  {t}")
        lines.append("```")
        lines.append("")

    # === 3. 按 buf_type 汇总 ===
    lines.append("## 3. 按 buf_type 汇总（ino 去重）")
    lines.append("")
    lines.append("| buf_type | buffer 数 | 物理大小 | FD 引用数 | 说明 |")
    lines.append("|----------|---------|---------|---------|------|")

    by_type = defaultdict(lambda: {
        'inos': {}, 'fd_count': 0, 'fd_total': 0
    })

    for buf in last_buffers:
        bt = buf.get('buf_type', 'NULL')
        ri = buf.get('reclaim_info', 'NULL')

        eff_type = bt if bt and bt != 'NULL' else 'NULL'
        if 'web-surface' in ri:
            eff_type = 'web-surface'

        info = by_type[eff_type]
        info['fd_count'] += 1
        info['fd_total'] += buf['size_bytes']
        if buf['ino'] not in info['inos']:
            info['inos'][buf['ino']] = buf['size_bytes']

    type_desc = {
        'hw-video-decoder': '视频解码帧',
        'pixelmap': '图片 PixelMap',
        'web': 'WebView surface（活跃）',
        'web-surface': 'WebView surface（含 last_buffer）',
        'last_buffer': '待释放 buffer',
        'xcomponent': 'XComponent 渲染 surface',
        'canvas': 'Canvas 画布',
        'NULL': '未分类',
    }

    for eff_type, info in sorted(by_type.items(), key=lambda x: -sum(x[1]['inos'].values())):
        physical = sum(info['inos'].values())
        desc = type_desc.get(eff_type, '')
        lines.append(f"| {eff_type} | {len(info['inos'])} | {format_mb(physical)} | {info['fd_count']} | {desc} |")

    lines.append("")

    # === 4. ArkWeb DMA 分析 ===
    lines.append("## 4. ArkWeb DMA 分析")
    lines.append("")

    web_components = defaultdict(lambda: {
        'inos': {}, 'fd_count': 0, 'fd_total': 0,
        'active': 0, 'last_buffer': 0, 'processes': set()
    })

    for buf in last_buffers:
        web_id = extract_web_surface_id(buf)
        if web_id:
            info = web_components[web_id]
            info['fd_count'] += 1
            info['fd_total'] += buf['size_bytes']
            if buf['ino'] not in info['inos']:
                info['inos'][buf['ino']] = buf['size_bytes']
            info['processes'].add(buf['process'])

            bt = buf.get('buf_type', '')
            ri = buf.get('reclaim_info', '')
            if bt == 'last_buffer' or 'last_buffer' in ri:
                info['last_buffer'] += 1
            elif bt == 'web' or bt == 'xcomponent':
                info['active'] += 1

    if web_components:
        active_count = sum(1 for info in web_components.values() if info['active'] > 0)
        total_web_physical = sum(sum(info['inos'].values()) for info in web_components.values())

        lines.append(f"- Web 组件总数: **{len(web_components)}**（活跃: {active_count}）")
        lines.append(f"- Web DMA 总量（去重）: **{format_mb(total_web_physical)}**")
        lines.append("")

        if active_count > 1:
            lines.append(f"⚠️ **发现 {active_count} 个活跃 Web 组件**，建议对非活跃组件设置 Inactive")
            lines.append("- 参考文档: https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-web-on-active-check")
            lines.append("- 离线模式: https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/web-offline-mode")
            lines.append("")

        lines.append("| web-surface-id | buffer 数 | 物理大小 | 活跃 | last_buffer | 引用进程 |")
        lines.append("|---------------|----------|---------|------|------------|---------|")

        for web_id, info in sorted(web_components.items(), key=lambda x: -sum(x[1]['inos'].values())):
            physical = sum(info['inos'].values())
            status = '✅ 活跃' if info['active'] > 0 else '🔄 待释放' if info['last_buffer'] > 0 else '未知'
            procs = ', '.join(sorted(info['processes']))
            lines.append(f"| {web_id[:40]} | {len(info['inos'])} | {format_mb(physical)} | {info['active']} | {info['last_buffer']} | {procs} |")

        lines.append("")
    else:
        lines.append("未检测到 Web 组件。")
        lines.append("")

    # === 5. last_buffer 检测 ===
    lines.append("## 5. last_buffer 检测（待释放 buffer）")
    lines.append("")

    last_bufs = []
    for buf in last_buffers:
        bt = buf.get('buf_type', '')
        ri = buf.get('reclaim_info', '')
        if bt == 'last_buffer' or 'last_buffer' in ri:
            last_bufs.append(buf)

    if last_bufs:
        last_inos = {}
        for buf in last_bufs:
            if buf['ino'] not in last_inos:
                last_inos[buf['ino']] = buf['size_bytes']
        last_physical = sum(last_inos.values())

        lines.append(f"- last_buffer 数: {len(last_bufs)} 个 FD 引用（{len(last_inos)} 个唯一 buffer）")
        lines.append(f"- 待释放 DMA: **{format_mb(last_physical)}**")
        lines.append("")

        if len(samples) > 1:
            prev_ts, prev_buffers, _ = samples[-2]
            prev_last = [b for b in prev_buffers if b.get('buf_type', '') == 'last_buffer'
                        or 'last_buffer' in b.get('reclaim_info', '')]
            if prev_last:
                prev_inos = set(b['ino'] for b in prev_last)
                curr_inos = set(b['ino'] for b in last_bufs)
                persistent = prev_inos & curr_inos
                if persistent:
                    lines.append(f"⚠️ **{len(persistent)} 个 last_buffer 在上次采样中已存在**——可能存在 DMA 泄漏")
                    lines.append("")
    else:
        lines.append("未检测到 last_buffer。")
        lines.append("")

    # === 6. 共享 buffer 分析 ===
    lines.append("## 6. 共享 buffer 分析（多进程引用）")
    lines.append("")

    ino_refs = defaultdict(list)
    for buf in last_buffers:
        ino_refs[buf['ino']].append(buf)

    shared = {ino: bufs for ino, bufs in ino_refs.items()
              if len(set(b['process'] for b in bufs)) > 1}

    if shared:
        lines.append(f"- 共享 buffer 数: {len(shared)}（被多个进程通过 FD 引用）")
        lines.append("")

        lines.append("| ino | 大小 | 引用进程数 | 进程列表 |")
        lines.append("|-----|------|----------|---------|")

        for ino, bufs in sorted(shared.items(), key=lambda x: -x[1][0]['size_bytes'])[:15]:
            size = bufs[0]['size_bytes']
            procs = sorted(set(b['process'] for b in bufs))
            lines.append(f"| {ino} | {format_mb(size)} | {len(procs)} | {', '.join(procs)} |")

        if len(shared) > 15:
            lines.append(f"\n... 共 {len(shared)} 个共享 buffer")
        lines.append("")
    else:
        lines.append("未检测到跨进程共享 buffer。")
        lines.append("")

    # === 7. 趋势分析（多采样点） ===
    if len(samples) > 1:
        lines.append("## 7. 趋势分析")
        lines.append("")
        lines.append("| 采样点 | 总 FD 引用 | 物理 DMA | 唯一 buffer | last_buffer |")
        lines.append("|--------|----------|---------|------------|------------|")

        for idx, (ts, buffers, _) in enumerate(samples):
            buf_list = [b for b in buffers]
            all_inos = {}
            total_fd = 0
            total_bytes = 0
            lb_count = 0

            for buf in buf_list:
                total_fd += 1
                total_bytes += buf['size_bytes']
                if buf['ino'] not in all_inos:
                    all_inos[buf['ino']] = buf['size_bytes']
                bt = buf.get('buf_type', '')
                ri = buf.get('reclaim_info', '')
                if bt == 'last_buffer' or 'last_buffer' in ri:
                    lb_count += 1

            physical = sum(all_inos.values())
            lines.append(f"| #{idx} ({ts}) | {total_fd} | {format_mb(physical)} | {len(all_inos)} | {lb_count} |")

        lines.append("")

    # === 8. 分析说明 ===
    lines.append("## 8. 分析说明")
    lines.append("")
    lines.append("- **物理 DMA（ino 去重）**: 同一个 buffer 被多进程通过 FD 引用，物理内存只算一次")
    lines.append("- **buf_type**: buffer 的用途分类，如 hw-video-decoder（视频）、web（WebView）、pixelmap（图片）")
    lines.append("- **web-surface-id**: 相同 ID = 同一个 Web 组件，1-5 个 buffer/组件为正常开销")
    lines.append("- **last_buffer**: 标记为待释放的 buffer，未立即释放可能造成临时内存叠加")
    lines.append("- **共享 buffer**: 被 av_codec_servic → composer_host → app 等多进程引用的 DMA buffer")
    lines.append("- 详细分析方法参考: `references/dmabuf_analysis_experience.md`")
    lines.append("")

    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(
        description='DMA Buffer 分析报告生成（支持单独执行，不需要 trace）'
    )
    parser.add_argument(
        '--input', '-i', required=True,
        help='dmabuf_raw.txt 文件路径'
    )
    parser.add_argument(
        '--output', '-o', default=None,
        help='输出 Markdown 文件路径（默认输出到 stdout）'
    )
    parser.add_argument(
        '--target-pkg', '-p', default=None,
        help='目标应用包名（用于过滤分析范围）'
    )
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f'错误: 输入文件不存在: {args.input}')
        sys.exit(1)

    samples = parse_raw_file(args.input)

    if not samples:
        # 单次抓取（无时间戳标记），作为单个采样点处理
        with open(args.input, 'r', errors='ignore') as f:
            lines = f.readlines()

        buffers = []
        totals = []
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#') or line.startswith('Dma-buf objects usage'):
                continue
            if line.startswith('Total dmabuf size of'):
                totals.append(line)
                continue
            if 'size_bytes' in line and 'buf_type' in line:
                continue
            parts = line.split()
            if len(parts) >= 10:
                try:
                    int(parts[3])
                except ValueError:
                    continue
                buf = {
                    'process': parts[0],
                    'pid': parts[1],
                    'fd': parts[2],
                    'size_bytes': int(parts[3]),
                    'ino': parts[4],
                    'exp_pid': parts[5] if len(parts) > 5 else '',
                    'exp_task_comm': parts[6] if len(parts) > 6 else '',
                    'buf_name': parts[7] if len(parts) > 7 else '',
                    'exp_name': parts[8] if len(parts) > 8 else '',
                    'can_reclaim': parts[9] if len(parts) > 9 else '',
                    'is_reclaim': parts[10] if len(parts) > 10 else '',
                    'buf_type': parts[11] if len(parts) > 11 else 'NULL',
                    'reclaim_info': parts[12] if len(parts) > 12 else 'NULL',
                    'leak_type': parts[13] if len(parts) > 13 else 'NULL',
                }
                buffers.append(buf)

        if buffers:
            samples = [('single', buffers, totals)]

    if not samples:
        print('错误: 未找到任何有效数据')
        sys.exit(1)

    report = generate_report(samples, args.target_pkg)

    if args.output:
        os.makedirs(os.path.dirname(args.output) if os.path.dirname(args.output) else '.', exist_ok=True)
        with open(args.output, 'w') as f:
            f.write(report)
        print(f'报告已生成: {args.output}')
    else:
        print(report)


if __name__ == '__main__':
    main()

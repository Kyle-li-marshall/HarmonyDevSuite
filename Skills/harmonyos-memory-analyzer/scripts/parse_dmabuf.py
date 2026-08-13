#!/usr/bin/env python3
"""
DMA Buffer 解析脚本
解析 /proc/process_dmabuf_info 原始数据，输出 CSV 汇总和明细

用法:
    python3 parse_dmabuf.py --input dmabuf_raw.txt --output-dir output/
    python3 parse_dmabuf.py -i dmabuf_raw.txt -o output/

输入: dmabuf_raw.txt（capture_dmabuf_device.sh 的输出）
输出:
    dmabuf_summary.csv - 按时间点×buf_type 汇总
    dmabuf_detail.csv - 每个 buffer 的明细
    dmabuf_by_process.csv - 按时间点×进程 汇总
    dmabuf_web_components.csv - Web 组件分析
"""

import argparse
import csv
import os
import re
import sys
from collections import defaultdict


def parse_raw_file(filepath):
    """解析原始 dmabuf 文件，返回按时间点分组的 buffer 列表"""
    with open(filepath, 'r', errors='ignore') as f:
        lines = f.readlines()

    samples = []
    current_ts = None
    current_header = None
    current_buffers = []

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith('===SAMPLE_TS:'):
            if current_ts is not None and current_buffers:
                samples.append((current_ts, current_header, current_buffers))
            current_ts = line.split(':')[1].rstrip('=')
            current_header = None
            current_buffers = []
        elif line.startswith('Dma-buf objects usage'):
            current_header = line
        elif line.startswith('Total dmabuf size of'):
            current_buffers.append({'_total_line': line})
        elif current_header is not None and not line.startswith('#'):
            # Skip column header row (contains "size_bytes" etc.)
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

    if current_ts is not None and current_buffers:
        samples.append((current_ts, current_header, current_buffers))

    # Fallback: if no SAMPLE_TS markers, treat entire file as single sample
    if not samples and current_buffers:
        samples.append(('single', current_header, current_buffers))

    return samples


def extract_web_surface_id(buf_type, reclaim_info, leak_type=''):
    """从 buf_type/reclaim_info/leak_type 中提取 web-surface-id"""
    text = f"{buf_type} {reclaim_info} {leak_type}"
    match = re.search(r'web-surface-(\S+)', text)
    if match:
        sid = match.group(1).strip()
        return sid if sid else None
    return None


def is_jd_related(process, exp_task_comm, buf_type, reclaim_info):
    """判断是否与目标应用相关（需根据实际应用名调整）"""
    text = f"{process} {exp_task_comm} {buf_type} {reclaim_info}"
    return 'com.jd' in text or 'jd.hm' in text


def write_summary_csv(samples, output_path, target_pkg=None):
    """写按时间点×buf_type 汇总 CSV（ino 去重）"""
    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            'timestamp', 'sample_index', 'buf_type', 'buffer_count',
            'total_bytes', 'unique_ino_count', 'physical_bytes',
            'last_buffer_count', 'last_buffer_bytes'
        ])

        for idx, (ts, header, buffers) in enumerate(samples):
            buf_list = [b for b in buffers if '_total_line' not in b]

            by_type = defaultdict(lambda: {
                'count': 0, 'total': 0,
                'inos': set(), 'lb_count': 0, 'lb_total': 0
            })

            for buf in buf_list:
                bt = buf.get('buf_type', 'NULL')
                ri = buf.get('reclaim_info', 'NULL')
                lt = buf.get('leak_type', 'NULL')

                eff_type = bt if bt and bt != 'NULL' else 'NULL'
                if 'web-surface' in ri or 'web-surface' in lt:
                    eff_type = 'web-surface'

                info = by_type[eff_type]
                info['count'] += 1
                info['total'] += buf['size_bytes']
                info['inos'].add(buf['ino'])

                if bt == 'last_buffer' or 'last_buffer' in ri or 'last_buffer' in lt:
                    info['lb_count'] += 1
                    info['lb_total'] += buf['size_bytes']

            for eff_type, info in sorted(by_type.items(), key=lambda x: -x[1]['total']):
                physical = sum(
                    buf['size_bytes'] for buf in buf_list
                    if buf.get('buf_type', 'NULL') == eff_type or
                    (eff_type == 'web-surface' and 'web-surface' in buf.get('reclaim_info', ''))
                    and buf['ino'] in info['inos']
                )
                # Physical = unique ino sizes
                ino_sizes = {}
                for buf in buf_list:
                    bt = buf.get('buf_type', 'NULL')
                    ri = buf.get('reclaim_info', 'NULL')
                    eff = bt if bt and bt != 'NULL' else f'reclaim:{ri[:30]}' if ri and ri != 'NULL' else 'NULL'
                    if 'web-surface' in ri:
                        eff = 'web-surface'
                    if eff == eff_type:
                        if buf['ino'] not in ino_sizes:
                            ino_sizes[buf['ino']] = buf['size_bytes']

                physical_bytes = sum(ino_sizes.values())

                writer.writerow([
                    ts, idx, eff_type, info['count'],
                    info['total'], len(info['inos']), physical_bytes,
                    info['lb_count'], info['lb_total']
                ])


def write_detail_csv(samples, output_path):
    """写每个 buffer 的明细 CSV"""
    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            'timestamp', 'sample_index', 'process', 'pid', 'fd',
            'size_bytes', 'ino', 'exp_pid', 'exp_task_comm',
            'buf_name', 'exp_name', 'can_reclaim', 'is_reclaim',
            'buf_type', 'reclaim_info', 'leak_type',
            'web_surface_id'
        ])

        for idx, (ts, header, buffers) in enumerate(samples):
            for buf in buffers:
                if '_total_line' in buf:
                    continue

                web_id = extract_web_surface_id(
                    buf.get('buf_type', ''),
                    buf.get('reclaim_info', ''),
                    buf.get('leak_type', '')
                )

                writer.writerow([
                    ts, idx, buf['process'], buf['pid'], buf['fd'],
                    buf['size_bytes'], buf['ino'], buf.get('exp_pid', ''),
                    buf.get('exp_task_comm', ''), buf.get('buf_name', ''),
                    buf.get('exp_name', ''), buf.get('can_reclaim', ''),
                    buf.get('is_reclaim', ''), buf.get('buf_type', 'NULL'),
                    buf.get('reclaim_info', 'NULL'), buf.get('leak_type', 'NULL'),
                    web_id or ''
                ])


def write_process_csv(samples, output_path):
    """写按时间点×进程 汇总 CSV"""
    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            'timestamp', 'sample_index', 'process', 'pid',
            'fd_count', 'total_bytes', 'unique_ino_count', 'physical_bytes'
        ])

        for idx, (ts, header, buffers) in enumerate(samples):
            buf_list = [b for b in buffers if '_total_line' not in b]

            by_proc = defaultdict(lambda: {
                'fds': 0, 'total': 0, 'inos': set(), 'pid': ''
            })

            for buf in buf_list:
                proc = buf['process']
                info = by_proc[proc]
                info['fds'] += 1
                info['total'] += buf['size_bytes']
                info['inos'].add(buf['ino'])
                info['pid'] = buf['pid']

            for proc, info in sorted(by_proc.items(), key=lambda x: -x[1]['total']):
                ino_sizes = {}
                for buf in buf_list:
                    if buf['process'] == proc:
                        if buf['ino'] not in ino_sizes:
                            ino_sizes[buf['ino']] = buf['size_bytes']

                writer.writerow([
                    ts, idx, proc, info['pid'],
                    info['fds'], info['total'],
                    len(info['inos']), sum(ino_sizes.values())
                ])


def write_web_components_csv(samples, output_path):
    """写 Web 组件分析 CSV"""
    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            'timestamp', 'sample_index', 'web_surface_id',
            'buffer_count', 'total_bytes', 'physical_bytes',
            'active_count', 'last_buffer_count',
            'processes', 'status'
        ])

        for idx, (ts, header, buffers) in enumerate(samples):
            buf_list = [b for b in buffers if '_total_line' not in b]

            by_web_id = defaultdict(lambda: {
                'count': 0, 'total': 0, 'inos': set(),
                'active': 0, 'last_buffer': 0,
                'processes': set()
            })

            for buf in buf_list:
                web_id = extract_web_surface_id(
                    buf.get('buf_type', ''),
                    buf.get('reclaim_info', ''),
                    buf.get('leak_type', '')
                )
                if web_id:
                    info = by_web_id[web_id]
                    info['count'] += 1
                    info['total'] += buf['size_bytes']
                    info['inos'].add(buf['ino'])
                    info['processes'].add(buf['process'])

                    bt = buf.get('buf_type', '')
                    ri = buf.get('reclaim_info', '')
                    if bt == 'last_buffer' or 'last_buffer' in ri:
                        info['last_buffer'] += 1
                    elif bt == 'web' or bt == 'xcomponent':
                        info['active'] += 1

            for web_id, info in sorted(by_web_id.items(), key=lambda x: -x[1]['total']):
                ino_sizes = {}
                for buf in buf_list:
                    wid = extract_web_surface_id(
                        buf.get('buf_type', ''), buf.get('reclaim_info', ''), buf.get('leak_type', '')
                    )
                    if wid == web_id and buf['ino'] not in ino_sizes:
                        ino_sizes[buf['ino']] = buf['size_bytes']

                status = 'active' if info['active'] > 0 else \
                         'last_buffer' if info['last_buffer'] > 0 else 'unknown'

                writer.writerow([
                    ts, idx, web_id,
                    info['count'], info['total'], sum(ino_sizes.values()),
                    info['active'], info['last_buffer'],
                    ', '.join(sorted(info['processes'])), status
                ])


def main():
    parser = argparse.ArgumentParser(
        description='解析 /proc/process_dmabuf_info 原始数据'
    )
    parser.add_argument(
        '--input', '-i', required=True,
        help='dmabuf_raw.txt 文件路径'
    )
    parser.add_argument(
        '--output-dir', '-o', default='.',
        help='输出目录（默认当前目录）'
    )
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f'错误: 输入文件不存在: {args.input}')
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)

    print(f'解析: {args.input}')
    samples = parse_raw_file(args.input)
    print(f'采样点数: {len(samples)}')

    if not samples:
        print('警告: 未找到任何采样数据')
        sys.exit(0)

    # 写 CSV
    write_summary_csv(samples, os.path.join(args.output_dir, 'dmabuf_summary.csv'))
    write_detail_csv(samples, os.path.join(args.output_dir, 'dmabuf_detail.csv'))
    write_process_csv(samples, os.path.join(args.output_dir, 'dmabuf_by_process.csv'))
    write_web_components_csv(samples, os.path.join(args.output_dir, 'dmabuf_web_components.csv'))

    # 打印摘要
    total_bufs = sum(len([b for b in bufs if '_total_line' not in b]) for _, _, bufs in samples)
    print(f'总 buffer 记录: {total_bufs}')
    print(f'输出文件:')
    print(f'  dmabuf_summary.csv')
    print(f'  dmabuf_detail.csv')
    print(f'  dmabuf_by_process.csv')
    print(f'  dmabuf_web_components.csv')


if __name__ == '__main__':
    main()

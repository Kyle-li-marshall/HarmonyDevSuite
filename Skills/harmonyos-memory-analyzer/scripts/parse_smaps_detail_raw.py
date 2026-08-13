#!/usr/bin/env python3
"""解析 smaps 原始数据为 CSV（按 SO 聚合）
支持两种格式:
1. /proc/pid/smaps (开发者设备): 多行 per mapping, key:value 格式
2. hidumper --mem-smaps (普通设备): 单行 per mapping, 表格格式
"""

import sys
import re
from collections import defaultdict


def parse_smaps_proc_format(data, so_data):
    """解析 /proc/pid/smaps 格式"""
    segments = re.split(r'\n(?=[0-9a-f]{8,}-)', data)
    for seg in segments:
        lines = seg.strip().split('\n')
        if not lines:
            continue

        first = lines[0]
        path_match = re.search(r'\s+(/\S+)\s*$', first)
        anon_match = re.search(r'\[([^\]]+)\]', first)
        anon_inode_match = re.search(r'\s+(anon_inode:.+?)\s*$', first)

        if path_match:
            path = path_match.group(1)
            name = path.split('/')[-1]
        elif anon_match:
            name = f'[anon:{anon_match.group(1)}]'
        elif anon_inode_match:
            name = anon_inode_match.group(1)
        else:
            name = '[anon:unnamed]'

        for line in lines[1:]:
            if ':' not in line:
                continue
            key, val = line.split(':', 1)
            key = key.strip()
            val_match = re.search(r'(\d+)', val)
            if not val_match:
                continue
            val = int(val_match.group(1))

            if key == 'Size':
                so_data[name]['size_kb'] += val
            elif key == 'Rss':
                so_data[name]['rss_kb'] += val
            elif key == 'Pss':
                so_data[name]['pss_kb'] += val
            elif key == 'Shared_Clean':
                so_data[name]['shared_clean_kb'] += val
            elif key == 'Shared_Dirty':
                so_data[name]['shared_dirty_kb'] += val
            elif key == 'Private_Clean':
                so_data[name]['private_clean_kb'] += val
            elif key == 'Private_Dirty':
                so_data[name]['private_dirty_kb'] += val
            elif key == 'Swap':
                so_data[name]['swap_kb'] += val
            elif key == 'SwapPss':
                so_data[name]['swap_pss_kb'] += val

        so_data[name]['segments'] += 1


def parse_hidumper_memsmaps_format(data, so_data):
    """解析 hidumper --mem-smaps 格式"""
    for line in data.strip().split('\n'):
        line = line.strip()
        if not line:
            continue
        # 跳过头部、分隔线、Summary 行
        if line.startswith('---') or line.startswith('Size') or 'Summary' in line:
            continue
        # 跳过空行和纯标题行
        if not re.match(r'^\d+\s', line):
            continue

        # 解析: Size Rss Pss Shared_Clean Shared_Dirty Private_Clean Private_Dirty Swap SwapPss Counts Category Name
        # Name 可能包含空格，所以用 split 限制分割次数
        parts = line.split(None, 10)  # 最多分割 10 次，得到 11 部分
        if len(parts) < 11:
            continue

        try:
            size_kb = int(parts[0])
            rss_kb = int(parts[1])
            pss_kb = int(parts[2])
            shared_clean = int(parts[3])
            shared_dirty = int(parts[4])
            private_clean = int(parts[5])
            private_dirty = int(parts[6])
            swap_kb = int(parts[7])
            swap_pss = int(parts[8])
            counts = int(parts[9])
            # parts[10] = "Category  Name" — Name 可能含空格
            cat_name = parts[10].strip()
            # 分离 Category 和 Name：Category 是第一列，Name 是剩余
            cat_name_parts = cat_name.split(None, 1)
            if len(cat_name_parts) == 2:
                name = cat_name_parts[1].strip()
            else:
                name = cat_name_parts[0].strip()
        except (ValueError, IndexError):
            continue

        # 提取文件名作为 name（对于 SO 路径）
        if name.startswith('/'):
            name = name.split('/')[-1]
        elif name.startswith('anon_inode:'):
            pass  # 保留完整 ashmem 名

        so_data[name]['size_kb'] += size_kb
        so_data[name]['rss_kb'] += rss_kb
        so_data[name]['pss_kb'] += pss_kb
        so_data[name]['shared_clean_kb'] += shared_clean
        so_data[name]['shared_dirty_kb'] += shared_dirty
        so_data[name]['private_clean_kb'] += private_clean
        so_data[name]['private_dirty_kb'] += private_dirty
        so_data[name]['swap_kb'] += swap_kb
        so_data[name]['swap_pss_kb'] += swap_pss
        so_data[name]['segments'] += counts


def parse_smaps_detail_raw(raw_file: str, output_csv: str):
    with open(raw_file, 'r') as f:
        content = f.read()

    samples = re.split(r'===SAMPLE_TS:(\d+)===', content)

    header = "timestamp,name,size_kb,rss_kb,pss_kb,shared_clean_kb,shared_dirty_kb,private_clean_kb,private_dirty_kb,swap_kb,swap_pss_kb,segments"

    rows = []
    for i in range(1, len(samples), 2):
        ts = samples[i]
        data = samples[i + 1] if i + 1 < len(samples) else ""

        so_data = defaultdict(lambda: {
            'size_kb': 0, 'rss_kb': 0, 'pss_kb': 0,
            'shared_clean_kb': 0, 'shared_dirty_kb': 0,
            'private_clean_kb': 0, 'private_dirty_kb': 0,
            'swap_kb': 0, 'swap_pss_kb': 0, 'segments': 0
        })

        # 自动检测格式
        if 'Category' in data or re.search(r'^\d+\s+\d+\s+\d+\s', data, re.MULTILINE):
            # hidumper --mem-smaps 格式
            parse_hidumper_memsmaps_format(data, so_data)
        else:
            # /proc/pid/smaps 格式
            parse_smaps_proc_format(data, so_data)

        for name, d in so_data.items():
            name = name.replace(',', ';')
            rows.append(f"{ts},{name},{d['size_kb']},{d['rss_kb']},{d['pss_kb']},"
                       f"{d['shared_clean_kb']},{d['shared_dirty_kb']},"
                       f"{d['private_clean_kb']},{d['private_dirty_kb']},"
                       f"{d['swap_kb']},{d['swap_pss_kb']},{d['segments']}")

    with open(output_csv, 'w') as f:
        f.write(header + '\n')
        f.write('\n'.join(rows) + '\n')

    sample_count = len(set(r.split(',')[0] for r in rows))
    entry_count = len(rows)
    print(f"解析完成: {sample_count} 个样本, {entry_count} 条记录 -> {output_csv}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("用法: python3 parse_smaps_detail_raw.py <raw_file> <output_csv>")
        sys.exit(1)

    parse_smaps_detail_raw(sys.argv[1], sys.argv[2])

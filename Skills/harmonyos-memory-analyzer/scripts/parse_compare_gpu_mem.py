#!/usr/bin/env python3
"""
解析 compare_gpu_mem_device.sh 的原始数据，对比 hidumper GL 和 gpumem used summary

用法: python3 parse_compare_gpu_mem.py <raw_file> <output_csv>
"""

import sys
import re
from pathlib import Path


def parse_raw(raw_file: str, output_csv: str, target_pid: str = ''):
    with open(raw_file, 'r') as f:
        content = f.read()

    samples = re.split(r'===SAMPLE_TS:(\d+)===', content)

    header = (
        "timestamp,hidumper_pss,hidumper_gl,hidumper_graph,"
        "gpumem_vk_used_summary,gpumem_vk_device_used,gpumem_vk_device_alloc,"
        "gpumem_vk_host_used,gpumem_vk_host_alloc,gpumem_vk_external,gpumem_vk_cq,"
        "gpumem_vk_driver,gpumem_vk_kmd,"
        "gpumem_glcl_used_summary,gpumem_glcl_driver,gpumem_glcl_kmd,"
        "vk_summary_plus_ext,trace_gap\n"
    )

    rows = []

    for i in range(1, len(samples), 2):
        ts = samples[i]
        data = samples[i + 1] if i + 1 < len(samples) else ""

        hidumper_section = ""
        gpumem_section = ""

        if "---HIDUMPER---" in data and "---GPUMEM---" in data:
            hidumper_section = data.split("---HIDUMPER---")[1].split("---GPUMEM---")[0]
            gpumem_section = data.split("---GPUMEM---")[1].split("---END---")[0]

        # 解析 hidumper
        pss = gl = graph = 0
        for line in hidumper_section.split('\n'):
            l = line.strip()
            if l.startswith('Total ') and not l.startswith('Total used') and not l.startswith('Total alloc') and not l.startswith('Total purged') and not l.startswith('Total using'):
                parts = l.split()
                if len(parts) >= 2:
                    try:
                        val = int(parts[1])
                        if 'PSS' not in l and len(parts) > 2:
                            pass
                    except ValueError:
                        pass
            # GL 行
            if re.match(r'^\s*GL\s+\d+', l):
                parts = l.split()
                gl = int(parts[1])
            # Graph 行
            if re.match(r'^\s*Graph\s+\d+', l):
                parts = l.split()
                graph = int(parts[1])
            # Total 行 (PSS)
            if re.match(r'^\s*Total\s+\d+\s+\d+', l) and 'memory' not in l.lower() and 'heap' not in l.lower():
                parts = l.split()
                pss = int(parts[1])

        # 解析 gpumem - 找 WeChat 的 VK 和 GLCL 上下文
        vk_summary = vk_dev_used = vk_dev_alloc = 0
        vk_host_used = vk_host_alloc = vk_external = vk_cq = 0
        vk_driver = vk_kmd = 0
        glcl_summary = glcl_driver = glcl_kmd = 0

        # 按 ctx_ 分割
        ctx_blocks = re.split(r'(?=^ctx_\d+\s)', gpumem_section, flags=re.MULTILINE)

        for block in ctx_blocks:
            if not block.strip().startswith('ctx_'):
                continue
            lines = block.strip().split('\n')
            ctx_header = lines[0]

            # 提取 pid
            parts = ctx_header.split()
            if len(parts) < 3:
                continue
            ctx_pid = parts[2]

            # 判断类型
            is_vk = 'Total U(device)' in block or 'Total U(host)' in block
            is_glcl = 'Channel:' in block and 'Total used memory' in block

            # used summary
            m = re.search(r'summary:(\d+)', ctx_header)
            summary = int(m.group(1)) if m else 0
            m = re.search(r'driver:(\d+)', ctx_header)
            driver = int(m.group(1)) if m else 0
            m = re.search(r'kmd:(\d+)', ctx_header)
            kmd = int(m.group(1)) if m else 0

            if is_vk and ctx_pid == target_pid:
                vk_summary = summary
                vk_driver = driver
                vk_kmd = kmd
                # Total U(device)
                m = re.search(r'Total U\(device\):\s*(\d+)', block)
                vk_dev_used = int(m.group(1)) if m else 0
                m = re.search(r'Total A\(device\):\s*(\d+)', block)
                vk_dev_alloc = int(m.group(1)) if m else 0
                m = re.search(r'Total U\(host\):\s*(\d+)', block)
                vk_host_used = int(m.group(1)) if m else 0
                m = re.search(r'Total A\(host\):\s*(\d+)', block)
                vk_host_alloc = int(m.group(1)) if m else 0
                # external
                m = re.search(r'vulkan external memory\(not in total memory\)\s*:\s*(\d+)', block)
                vk_external = int(m.group(1)) if m else 0
                # cq
                m = re.search(r'cq memory\(not in total memory\)\s*:\s*(\d+)', block)
                vk_cq = int(m.group(1)) if m else 0
            elif is_glcl and ctx_pid == target_pid:
                glcl_summary = summary
                glcl_driver = driver
                glcl_kmd = kmd

        vk_summary_plus_ext = vk_summary + vk_external + vk_cq

        row = f"{ts},{pss},{gl},{graph},"
        row += f"{vk_summary},{vk_dev_used},{vk_dev_alloc},"
        row += f"{vk_host_used},{vk_host_alloc},{vk_external},{vk_cq},"
        row += f"{vk_driver},{vk_kmd},"
        row += f"{glcl_summary},{glcl_driver},{glcl_kmd},"
        row += f"{vk_summary_plus_ext},"
        rows.append(row)

    with open(output_csv, 'w') as f:
        f.write(header)
        f.write('\n'.join(rows))
        if rows:
            f.write('\n')

    print(f"解析完成: {len(rows)} 个样本 -> {output_csv}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python3 parse_compare_gpu_mem.py <raw_file> <output_csv> [pid]")
        sys.exit(1)
    pid = sys.argv[3] if len(sys.argv) > 3 else ''
    parse_raw(sys.argv[1], sys.argv[2], pid)

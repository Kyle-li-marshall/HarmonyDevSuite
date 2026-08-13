#!/usr/bin/env python3
"""
解析设备端保存的 /proc/gpumem_process_info 原始数据为 CSV 格式

用法: python3 parse_gpumem_raw.py <raw_file> <summary_csv> <channels_csv>

输出两个 CSV:
  - summary_csv:  每个 ctx 的 device/host/external 汇总
  - channels_csv: 每个 ctx 的 channel × memory_type 明细
"""

import sys
import re
from pathlib import Path


def parse_gpumem_raw(raw_file: str, summary_csv: str, channels_csv: str):
    """解析 gpumem 原始数据文件"""

    with open(raw_file, 'r') as f:
        content = f.read()

    # 按样本分割
    samples = re.split(r'===SAMPLE_TS:(\d+)===', content)

    summary_header = (
        "timestamp,ctx_id,pid,process_name,ctx_type,"
        "device_used,device_alloc,device_purged,"
        "host_used,host_alloc,host_purged,"
        "external_memory,cq_memory,"
        "total_used,total_allocated,"
        "driver,kmd,jit,map_count\n"
    )
    channel_header = (
        "timestamp,ctx_id,pid,ctx_type,channel_name,channel_total,in_total,"
        "memory_type_id,count,size_bytes\n"
    )

    summary_rows = []
    channel_rows = []

    for i in range(1, len(samples), 2):
        ts = samples[i]
        data = samples[i + 1] if i + 1 < len(samples) else ""

        # 按 ctx_ 分割上下文块
        ctx_blocks = re.split(r'(?=^ctx_\d+\s)', data, flags=re.MULTILINE)

        for block in ctx_blocks:
            if not block.strip() or not block.startswith('ctx_'):
                continue

            ctx_info = parse_ctx_block(block, ts)
            if ctx_info is None:
                continue

            summary_rows.append(ctx_info['summary_row'])
            channel_rows.extend(ctx_info['channel_rows'])

    with open(summary_csv, 'w') as f:
        f.write(summary_header)
        f.write('\n'.join(summary_rows))
        if summary_rows:
            f.write('\n')

    with open(channels_csv, 'w') as f:
        f.write(channel_header)
        f.write('\n'.join(channel_rows))
        if channel_rows:
            f.write('\n')

    print(f"解析完成: {len(summary_rows)} 条 summary, {len(channel_rows)} 条 channel")
    print(f"  summary  -> {summary_csv}")
    print(f"  channels -> {channels_csv}")


def parse_ctx_block(block: str, ts: str) -> dict:
    """解析单个 ctx 块"""

    lines = block.strip().split('\n')
    if not lines:
        return None

    # 解析 ctx 头: ctx_NNN  pid  tgid used summary:XXX grow:XXX driver:XXX kmd:XXX jit:XXX map:XX 0 0
    ctx_match = re.match(
        r'ctx_(\d+)\s+(\d+)\s+(\d+)\s+'
        r'used\s+summary:(\d+)\s+'
        r'grow:(\d+)\s+'
        r'driver:(\d+)\s+'
        r'kmd:(\d+)\s+'
        r'jit:(\d+)\s+'
        r'map:(\d+)',
        lines[0]
    )
    if not ctx_match:
        return None

    ctx_id = ctx_match.group(1)
    # group(2) 是 ctx 行的 pid，group(3) 是 tgid
    # 实际进程 pid 用 tgid (group 3)，因为 VK_Impeller 的 ctx 行是 "ctx_259  37785  37785"
    # 而 GLCL 的 ctx 行可能是 "ctx_261  40984  40984"（worker thread pid = tgid）
    pid = ctx_match.group(3)
    summary_val = ctx_match.group(4)
    grow = ctx_match.group(5)
    driver = ctx_match.group(6)
    kmd = ctx_match.group(7)
    jit = ctx_match.group(8)
    map_count = ctx_match.group(9)

    # 进程名：ctx 头的下一行
    process_name = ""
    if len(lines) > 1:
        process_name = lines[1].strip().rstrip(':')

    # 判断 ctx 类型并提取数据
    block_text = '\n'.join(lines[2:]) if len(lines) > 2 else ""

    if 'Total U(device):' in block_text or 'Total U(host):' in block_text:
        ctx_type = 'VK'
        return parse_vk_context(ts, ctx_id, pid, process_name, ctx_type,
                                summary_val, driver, kmd, jit, map_count,
                                block_text)
    elif 'Channel:' in block_text:
        ctx_type = 'GLCL'
        return parse_glcl_context(ts, ctx_id, pid, process_name, ctx_type,
                                  summary_val, driver, kmd, jit, map_count,
                                  block_text)
    else:
        # 未知类型，仅保存 summary
        ctx_type = 'UNKNOWN'
        summary_row = "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}".format(
            ts, ctx_id, pid, process_name, ctx_type,
            "", "", "",  # device
            "", "", "",  # host
            "", "",      # external, cq
            "", "",      # total_used, total_allocated
            driver, kmd, jit, map_count
        )
        return {'summary_row': summary_row, 'channel_rows': []}


def parse_vk_context(ts, ctx_id, pid, process_name, ctx_type,
                     summary_val, driver, kmd, jit, map_count,
                     block_text: str) -> dict:
    """解析 VK 类型的上下文"""

    device_used = extract_int(block_text, r'Total U\(device\):\s*(\d+)')
    device_alloc = extract_int(block_text, r'Total A\(device\):\s*(\d+)')
    device_purged = extract_int(block_text, r'Total P\(device\):\s*(\d+)')
    host_used = extract_int(block_text, r'Total U\(host\):\s*(\d+)')
    host_alloc = extract_int(block_text, r'Total A\(host\):\s*(\d+)')
    host_purged = extract_int(block_text, r'Total P\(host\):\s*(\d+)')

    # external 和 cq 从 one-liner C: 行提取
    external_memory = extract_int(block_text, r'vulkan external memory\(not in total memory\)\s*:\s*(\d+)')
    cq_memory = extract_int(block_text, r'cq memory\(not in total memory\)\s*:\s*(\d+)')

    # total_used = device_used + host_used (如果有的话)
    total_used = ""
    total_allocated = ""
    m = re.search(r'Total used memory:\s*(\d+)', block_text)
    if m:
        total_used = m.group(1)

    summary_row = "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}".format(
        ts, ctx_id, pid, process_name, ctx_type,
        device_used, device_alloc, device_purged,
        host_used, host_alloc, host_purged,
        external_memory, cq_memory,
        total_used, total_allocated,
        driver, kmd, jit, map_count
    )

    # 解析 channel 明细
    channel_rows = parse_vk_channels(ts, ctx_id, pid, ctx_type, block_text)

    return {'summary_row': summary_row, 'channel_rows': channel_rows}


def parse_glcl_context(ts, ctx_id, pid, process_name, ctx_type,
                       summary_val, driver, kmd, jit, map_count,
                       block_text: str) -> dict:
    """解析 GLCL (OpenGL) 类型的上下文"""

    total_used = extract_int(block_text, r'Total used memory:\s*(\d+)')
    total_allocated = extract_int(block_text, r'Total allocated memory:\s*(\d+)')

    summary_row = "{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}".format(
        ts, ctx_id, pid, process_name, ctx_type,
        "", "", "",  # device
        "", "", "",  # host
        "", "",      # external, cq
        total_used, total_allocated,
        driver, kmd, jit, map_count
    )

    # 解析 channel 明细
    channel_rows = parse_glcl_channels(ts, ctx_id, pid, ctx_type, block_text)

    return {'summary_row': summary_row, 'channel_rows': channel_rows}


def parse_vk_channels(ts, ctx_id, pid, ctx_type, block_text: str) -> list:
    """解析 VK 上下文的 channel 明细

    VK 格式:
      C: vulkan image (Total memory: 8912896)
        20:                    1 / 524288
        23:                    2 / 8388608
    """
    rows = []

    # 匹配 C: xxx (Total memory: NNN) 后跟 type_id: count / size 行
    # 注意 "not in total memory" 的 channel 也需要解析
    pattern = re.compile(
        r'C:\s+(.+?)\s+\(Total memory:\s*(\d+)\)',
        re.MULTILINE
    )

    for m in pattern.finditer(block_text):
        channel_name = m.group(1).strip()
        channel_total = m.group(2)
        in_total = "0" if "not in total" in channel_name else "1"

        # 找该 channel 下的 type_id 行（在 match.end 之后，直到下一个 C: 或 Channel: 或空行段）
        start_pos = m.end()
        next_channel = re.search(r'\n\s*(?:C:|Channel:)', block_text[start_pos:])
        end_pos = start_pos + next_channel.start() if next_channel else len(block_text)

        channel_section = block_text[start_pos:end_pos]

        # 匹配 type_id: count / size
        type_pattern = re.compile(r'(\d+):\s+(\d+)\s*/\s*(\d+)')
        type_matches = type_pattern.findall(channel_section)

        if type_matches:
            for type_id, count, size in type_matches:
                rows.append("{},{},{},{},{},{},{},{},{},{}".format(
                    ts, ctx_id, pid, ctx_type,
                    channel_name, channel_total, in_total,
                    type_id, count, size
                ))
        else:
            # 没有 type 明细，只记录 channel 总量
            rows.append("{},{},{},{},{},{},{},{},{}".format(
                ts, ctx_id, pid, ctx_type,
                channel_name, channel_total, in_total,
                "", ""
            ))

    return rows


def parse_glcl_channels(ts, ctx_id, pid, ctx_type, block_text: str) -> list:
    """解析 GLCL 上下文的 channel 明细

    GLCL 格式:
      Channel: Unnamed (Total memory: 2645288)
        7:                  328 / 20992
        8:                  120 / 19200
    """
    rows = []

    pattern = re.compile(
        r'Channel:\s+(.+?)\s+\(Total memory:\s*(\d+)\)',
        re.MULTILINE
    )

    for m in pattern.finditer(block_text):
        channel_name = m.group(1).strip()
        channel_total = m.group(2)
        in_total = "1"

        start_pos = m.end()
        next_channel = re.search(r'\n\s*(?:Channel:|C:|Total |Purgeable:|DMA:|Ashmem:)', block_text[start_pos:])
        end_pos = start_pos + next_channel.start() if next_channel else len(block_text)

        channel_section = block_text[start_pos:end_pos]

        type_pattern = re.compile(r'(\d+):\s+(\d+)\s*/\s*(\d+)')
        type_matches = type_pattern.findall(channel_section)

        if type_matches:
            for type_id, count, size in type_matches:
                rows.append("{},{},{},{},{},{},{},{},{},{}".format(
                    ts, ctx_id, pid, ctx_type,
                    channel_name, channel_total, in_total,
                    type_id, count, size
                ))
        else:
            rows.append("{},{},{},{},{},{},{},{},{}".format(
                ts, ctx_id, pid, ctx_type,
                channel_name, channel_total, in_total,
                "", ""
            ))

    return rows


def extract_int(text: str, pattern: str) -> str:
    """从文本中提取整数"""
    match = re.search(pattern, text)
    return match.group(1) if match else ""


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("用法: python3 parse_gpumem_raw.py <raw_file> <summary_csv> <channels_csv>")
        sys.exit(1)

    parse_gpumem_raw(sys.argv[1], sys.argv[2], sys.argv[3])

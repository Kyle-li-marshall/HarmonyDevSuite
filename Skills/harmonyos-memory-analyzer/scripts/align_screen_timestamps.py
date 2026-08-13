#!/usr/bin/env python3
"""
屏幕截屏时间戳对齐脚本

读取 memory.db 中的 clock_snapshot 表，将截屏帧的 device_ts (realtime)
转换为 rel_sec (距 trace 开始的秒数)，与 trace 事件使用同一时间轴。

时间对齐原理:
  clock_snapshot 表记录了 boottime 和 realtime 的映射:
    offset = realtime - boottime
  
  trace 事件使用 boottime:  start_ts (boottime)
  截屏帧使用 realtime:      device_ts_ns (realtime)
  
  转换:
    frame_boottime = device_ts_ns - offset
    rel_sec = (frame_boottime - trace_start_boottime) / 1e9

用法:
  python3 align_screen_timestamps.py \
    --db output/nativehook_xxx/memory.db \
    --screen-dir output/nativehook_xxx/screen_capture

输出:
  <screen-dir>/timestamps.csv  (含 rel_sec 列)
"""

import argparse
import csv
import os
import sqlite3
import sys


def get_clock_info(db_path: str):
    """从 memory.db 读取 clock_snapshot 和 trace 起始时间"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 读取 clock_snapshot
    cursor.execute("SELECT ts, clock_name FROM clock_snapshot")
    clocks = {}
    for ts, name in cursor.fetchall():
        clocks[name] = ts

    boottime = clocks.get('boottime')
    realtime = clocks.get('realtime')

    if boottime is None or realtime is None:
        conn.close()
        raise ValueError(f"clock_snapshot 缺少 boottime 或 realtime: {clocks}")

    offset = realtime - boottime  # realtime = boottime + offset

    # 读取 trace 起始时间 (native_hook 最早事件)
    cursor.execute("SELECT MIN(start_ts) FROM native_hook")
    row = cursor.fetchone()
    trace_start_boottime = row[0] if row else None

    # 备选: 从 trace_range 表获取
    if trace_start_boottime is None:
        try:
            cursor.execute("SELECT MIN(start_ts) FROM trace_range")
            row = cursor.fetchone()
            trace_start_boottime = row[0] if row else None
        except sqlite3.OperationalError:
            pass

    conn.close()

    if trace_start_boottime is None:
        raise ValueError("无法获取 trace 起始时间 (native_hook 和 trace_range 表均为空)")

    return {
        'boottime': boottime,
        'realtime': realtime,
        'offset': offset,
        'trace_start_boottime': trace_start_boottime,
    }


def align_timestamps(raw_csv: str, clock_info: dict):
    """将 raw_timestamps.csv 中的 device_ts 转换为 rel_sec 和 trace_time"""
    offset = clock_info['offset']
    trace_start = clock_info['trace_start_boottime']
    boottime = clock_info['boottime']
    realtime = clock_info['realtime']

    rows = []
    with open(raw_csv, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            device_ts = int(row['device_ts_ns'])
            # realtime → boottime
            frame_boottime = device_ts - offset
            # rel_sec: 相对第一条 trace 事件
            rel_sec = round((frame_boottime - trace_start) / 1e9, 3)
            # trace_time: 相对 clock_snapshot（和分析脚本的 trace_time 一致）
            trace_time = round((device_ts - realtime) / 1e9, 3)

            rows.append({
                'frame_id': int(row['frame_id']),
                'filename': row['filename'],
                'device_ts_ns': device_ts,
                'rel_sec': rel_sec,
                'trace_time': trace_time,
            })

    return rows


def write_timestamps_csv(rows: list, output_path: str):
    """写入对齐后的 timestamps.csv"""
    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['frame_id', 'filename', 'device_ts_ns', 'rel_sec', 'trace_time'])
        for row in rows:
            writer.writerow([
                row['frame_id'],
                row['filename'],
                row['device_ts_ns'],
                row['rel_sec'],
                row['trace_time'],
            ])


def find_nearest_frame(rows: list, target_rel_sec: float):
    """找到最接近目标 rel_sec 的帧"""
    if not rows:
        return None
    return min(rows, key=lambda r: abs(r['rel_sec'] - target_rel_sec))


def main():
    parser = argparse.ArgumentParser(description='屏幕截屏时间戳对齐')
    parser.add_argument('--db', required=True, help='memory.db 路径')
    parser.add_argument('--screen-dir', required=True, help='screen_capture 目录路径')
    parser.add_argument('--lookup', type=float, nargs='*',
                        help='查找指定 rel_sec 对应的截屏帧 (可多个)')
    args = parser.parse_args()

    raw_csv = os.path.join(args.screen_dir, 'raw_timestamps.csv')
    if not os.path.exists(raw_csv):
        print(f"错误: raw_timestamps.csv 不存在: {raw_csv}")
        sys.exit(1)

    if not os.path.exists(args.db):
        print(f"错误: memory.db 不存在: {args.db}")
        sys.exit(1)

    # 读取时钟信息
    print(f"读取时钟信息: {args.db}")
    clock_info = get_clock_info(args.db)
    print(f"  boottime:  {clock_info['boottime']:,}")
    print(f"  realtime:  {clock_info['realtime']:,}")
    print(f"  offset:    {clock_info['offset']:,}")
    print(f"  trace 起点: {clock_info['trace_start_boottime']:,}")

    # 对齐时间戳
    print(f"\n对齐时间戳: {raw_csv}")
    rows = align_timestamps(raw_csv, clock_info)
    print(f"  共 {len(rows)} 帧")

    if rows:
        print(f"  时间范围: {rows[0]['rel_sec']:.3f}s ~ {rows[-1]['rel_sec']:.3f}s")
        print(f"  平均间隔: {(rows[-1]['rel_sec'] - rows[0]['rel_sec']) / max(len(rows)-1, 1):.3f}s")

    # 写入对齐后的 CSV
    output_csv = os.path.join(args.screen_dir, 'timestamps.csv')
    write_timestamps_csv(rows, output_csv)
    print(f"\n✅ 已生成: {output_csv}")

    # 查找指定时间点的帧
    if args.lookup:
        print(f"\n查找指定时间点的截屏帧:")
        for target in args.lookup:
            frame = find_nearest_frame(rows, target)
            if frame:
                print(f"  rel_sec={target:.2f}s → frame {frame['frame_id']:06d} "
                      f"({frame['filename']}, rel_sec={frame['rel_sec']:.3f}s, "
                      f"差值={abs(frame['rel_sec'] - target):.3f}s)")
            else:
                print(f"  rel_sec={target:.2f}s → 无可用帧")


if __name__ == '__main__':
    main()

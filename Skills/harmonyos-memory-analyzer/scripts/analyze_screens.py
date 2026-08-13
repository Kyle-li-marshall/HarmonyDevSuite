#!/usr/bin/env python3
"""
Screenshot analysis pipeline for memory trend charts.

Workflow:
  1. analyze  - Frame diff analysis, scene transition detection, key frame sampling
  2. identify - Generate vision agent prompt for key frames
  3. annotate - Parse vision agent results and generate scene annotations JSON
  4. plot     - Generate memory trend chart with scene annotations

Usage:
  python scripts/analyze_screens.py analyze <output_dir>
  python scripts/analyze_screens.py identify <output_dir>
  python scripts/analyze_screens.py annotate <output_dir> <vision_results.json>
  python scripts/analyze_screens.py plot <output_dir>
  python scripts/analyze_screens.py all <output_dir> [vision_results.json]
"""

import argparse
import csv
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

plt.rcParams['font.sans-serif'] = ['PingFang SC', 'Heiti SC', 'STHeiti', 'Arial Unicode MS']
plt.rcParams['axes.unicode_minus'] = False

SCROLL_THRESHOLD = 25
SCENE_SWITCH_THRESHOLD = 80
MIN_SCROLL_FRAMES = 2

SCENE_COLORS = [
    "#E0E0E0", "#FF6B6B", "#87CEEB", "#FFD700", "#FFA500",
    "#98FB98", "#FF69B4", "#87CEFA", "#DDA0DD", "#F0E68C",
    "#B0C4DE", "#FFB6C1", "#90EE90", "#DEB887",
]


def load_timestamps(output_dir):
    ts_path = output_dir / "screen_capture" / "timestamps.csv"
    if not ts_path.exists():
        print(f"timestamps.csv not found, generating from raw_timestamps...")
        import subprocess
        subprocess.run([
            "python3", "scripts/align_screen_timestamps.py",
            "--db", str(output_dir / "memory.db"),
            "--screen-dir", str(output_dir / "screen_capture"),
        ], check=True)

    with open(ts_path) as f:
        reader = csv.DictReader(f)
        return {int(r['frame_id']): float(r['rel_sec']) for r in reader}


def load_case_log(output_dir):
    case_path = output_dir / "case.log"
    if not case_path.exists():
        return []
    with open(case_path) as f:
        lines = [l.strip() for l in f if l.strip()]
    return lines


def load_frames_dir(output_dir):
    frames_dir = output_dir / "screen_capture" / "frames"
    files = sorted([f for f in frames_dir.iterdir() if f.suffix == '.jpeg'])
    return files


def analyze_frames(frames_files, timestamps):
    prev_img = None
    diffs = []

    for fpath in frames_files:
        img = np.array(Image.open(fpath))
        fid = int(fpath.stem)
        if prev_img is not None:
            diff = np.mean(np.abs(img.astype(float) - prev_img.astype(float)))
            diffs.append({'frame_id': fid, 'diff': diff, 'rel_sec': timestamps.get(fid, 0)})
        prev_img = img

    return diffs


def detect_scene_switches(diffs):
    switches = []
    for d in diffs:
        if d['diff'] > SCENE_SWITCH_THRESHOLD:
            switches.append(d)
    return switches


def detect_scroll_events(diffs):
    events = []
    current = []
    for d in diffs:
        if d['diff'] > SCROLL_THRESHOLD:
            current.append(d)
        else:
            if len(current) >= MIN_SCROLL_FRAMES:
                events.append({
                    'start_frame': current[0]['frame_id'],
                    'end_frame': current[-1]['frame_id'],
                    'start_sec': current[0]['rel_sec'],
                    'end_sec': current[-1]['rel_sec'],
                    'frame_count': len(current),
                    'avg_diff': np.mean([c['diff'] for c in current]),
                })
            current = []
    if len(current) >= MIN_SCROLL_FRAMES:
        events.append({
            'start_frame': current[0]['frame_id'],
            'end_frame': current[-1]['frame_id'],
            'start_sec': current[0]['rel_sec'],
            'end_sec': current[-1]['rel_sec'],
            'frame_count': len(current),
            'avg_diff': np.mean([c['diff'] for c in current]),
        })
    return events


def sample_key_frames(diffs, timestamps, scene_switches, scroll_events):
    key_frames = set()

    key_frames.add(0)
    max_fid = max(d['frame_id'] for d in diffs) if diffs else 0
    key_frames.add(max_fid)

    for sw in scene_switches:
        key_frames.add(sw['frame_id'])
        key_frames.add(sw['frame_id'] - 1 if sw['frame_id'] > 0 else 0)

    for se in scroll_events:
        key_frames.add(se['start_frame'])
        key_frames.add(se['end_frame'])

    if len(key_frames) < 10 and max_fid > 0:
        step = max_fid // 8
        for i in range(0, max_fid + 1, step):
            key_frames.add(i)

    return sorted(key_frames)


def cmd_analyze(args):
    output_dir = Path(args.output_dir)
    timestamps = load_timestamps(output_dir)
    case_log = load_case_log(output_dir)
    frames_files = load_frames_dir(output_dir)

    print(f"=== {output_dir.name} ===")
    print(f"Frames: {len(frames_files)}")
    print(f"Timestamps: {len(timestamps)}")
    print(f"Case log: {len(case_log)} operations")
    for line in case_log:
        print(f"  {line}")

    diffs = analyze_frames(frames_files, timestamps)
    scene_switches = detect_scene_switches(diffs)
    scroll_events = detect_scroll_events(diffs)
    key_frames = sample_key_frames(diffs, timestamps, scene_switches, scroll_events)

    print(f"\n=== Scene Switches (diff > {SCENE_SWITCH_THRESHOLD}) ===")
    for sw in scene_switches:
        print(f"  frame {sw['frame_id']:03d}: rel_sec={sw['rel_sec']:.2f}s, diff={sw['diff']:.1f}")

    print(f"\n=== Scroll Events ({len(scroll_events)} detected) ===")
    for i, se in enumerate(scroll_events):
        print(f"  #{i+1}: frame {se['start_frame']:03d}-{se['end_frame']:03d} "
              f"({se['start_sec']:.1f}s~{se['end_sec']:.1f}s, "
              f"{se['frame_count']} frames, avg_diff={se['avg_diff']:.1f})")

    print(f"\n=== Key Frames for Vision Agent ({len(key_frames)} frames) ===")
    for fid in key_frames:
        sec = timestamps.get(fid, -1)
        print(f"  frame {fid:03d}: rel_sec={sec:.2f}s")

    result = {
        'output_dir': str(output_dir),
        'case_log': case_log,
        'frame_count': len(frames_files),
        'scene_switches': scene_switches,
        'scroll_events': scroll_events,
        'key_frames': key_frames,
        'timestamps': {str(k): v for k, v in timestamps.items()},
    }

    result_path = output_dir / "screen_analysis.json"
    with open(result_path, 'w') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"\nSaved: {result_path}")

    return result


def cmd_identify(args):
    output_dir = Path(args.output_dir)
    result_path = output_dir / "screen_analysis.json"

    if not result_path.exists():
        print("Running analyze first...")
        result = cmd_analyze(args)
    else:
        with open(result_path) as f:
            result = json.load(f)

    key_frames = result['key_frames']
    case_log = result['case_log']
    timestamps = {int(k): v for k, v in result['timestamps'].items()}

    print("=== Vision Agent Prompt ===\n")
    print("请识别以下截图，描述每个截图中的屏幕内容。\n")
    print("case.log 操作记录：")
    for line in case_log:
        print(f"  {line}")
    print()
    print("需要识别的截图文件：")
    for fid in key_frames:
        sec = timestamps.get(fid, 0)
        fpath = output_dir / "screen_capture" / "frames" / f"{fid:06d}.jpeg"
        print(f"- {fpath} (rel_sec={sec:.2f})")
    print()
    print("输出格式（表格）：")
    print("| frame_id | rel_sec | description | scene |")
    print()
    print("请根据实际看到的图片内容判断场景。")


def cmd_annotate(args):
    output_dir = Path(args.output_dir)
    vision_path = Path(args.vision_results)

    with open(vision_path) as f:
        vision_data = json.load(f)

    timestamps = load_timestamps(output_dir)

    scenes = []
    prev_end = None
    for i, entry in enumerate(vision_data):
        fid = entry['frame_id']
        scene = entry['scene']
        ts_val = timestamps.get(fid)
        sec = ts_val if ts_val is not None else float(entry.get('rel_sec', 0))

        if prev_end is None:
            ts_vals = list(timestamps.values())
            start = min(ts_vals) if ts_vals else sec - 5
        else:
            start = prev_end

        if i + 1 < len(vision_data):
            next_fid = vision_data[i + 1]['frame_id']
            next_val = timestamps.get(next_fid)
            end = next_val if next_val is not None else sec + 10
        else:
            ts_vals = list(timestamps.values())
            end = max(ts_vals) if ts_vals else sec + 10

        color = SCENE_COLORS[i % len(SCENE_COLORS)]
        scenes.append({
            'start': round(start, 2),
            'end': round(end, 2),
            'label': scene,
            'color': color,
        })
        prev_end = end

    merged = []
    for s in scenes:
        if merged and merged[-1]['label'] == s['label']:
            merged[-1]['end'] = s['end']
        else:
            merged.append(s)

    annotation = {
        'output_dir': str(output_dir),
        'scenes': merged,
    }

    annotation_path = output_dir / "scene_annotations.json"
    with open(annotation_path, 'w') as f:
        json.dump(annotation, f, indent=2, ensure_ascii=False)
    print(f"Saved: {annotation_path}")
    print(f"Scenes: {len(merged)}")
    for s in merged:
        print(f"  {s['start']:.1f}s ~ {s['end']:.1f}s: {s['label']}")


def cmd_plot(args):
    output_dir = Path(args.output_dir)
    annotation_path = output_dir / "scene_annotations.json"

    if not annotation_path.exists():
        print(f"scene_annotations.json not found in {output_dir}")
        print("Run 'annotate' first with vision agent results.")
        sys.exit(1)

    with open(annotation_path) as f:
        annotation = json.load(f)

    scenes = [(s['start'], s['end'], s['label'], s['color']) for s in annotation['scenes']]

    with open(output_dir / "screen_capture" / "timestamps.csv") as f:
        reader = csv.DictReader(f)
        first_frame = next(reader)
        trace_start_ns = int(first_frame['device_ts_ns']) - float(first_frame['trace_time']) * 1e9

    with open(output_dir / "hidumper_capture.csv") as f:
        reader = csv.DictReader(f)
        hidumper = list(reader)

    data = []
    for row in hidumper:
        ts_ms = int(row['timestamp'])
        ts_ns = ts_ms * 1_000_000
        rel_sec = (ts_ns - trace_start_ns) / 1e9
        data.append({
            'rel_sec': rel_sec,
            'pss_total': int(row['pss_total']) / 1024,
            'native_heap': int(row['native_heap_pss']) / 1024,
            'arkts_heap': int(row['arkts_heap']) / 1024,
            'so_size': int(row['so_size']) / 1024,
            'gl_size': int(row['gl_size']) / 1024,
            'graph_size': int(row['graph_size']) / 1024,
        })

    case_log = load_case_log(output_dir)
    title_suffix = " / ".join([l.split('.')[-1].split('：')[0] for l in case_log[:3]]) if case_log else ""
    title = f"内存趋势 ({output_dir.name}) — {title_suffix}" if title_suffix else f"内存趋势 ({output_dir.name})"

    fig, ax = plt.subplots(figsize=(16, 9))

    rel_secs = [d['rel_sec'] for d in data]
    pss = [d['pss_total'] for d in data]
    native = [d['native_heap'] for d in data]
    arkts = [d['arkts_heap'] for d in data]
    so = [d['so_size'] for d in data]
    gl = [d['gl_size'] for d in data]
    graph = [d['graph_size'] for d in data]

    for start, end, label, color in scenes:
        ax.axvspan(start, end, alpha=0.15, color=color)
        mid = (start + end) / 2
        ax.text(mid, max(pss) * 1.05, label, ha='center', va='bottom',
                fontsize=8, bbox=dict(boxstyle='round,pad=0.3', facecolor=color, alpha=0.7))

    ax.plot(rel_secs, pss, 'b-', linewidth=2.5, label='PSS Total', marker='o', markersize=5)
    ax.plot(rel_secs, native, 'r--', linewidth=1.5, label='Native Heap', marker='s', markersize=3)
    ax.plot(rel_secs, arkts, 'g--', linewidth=1.5, label='ArkTS Heap', marker='^', markersize=3)
    ax.plot(rel_secs, so, 'm--', linewidth=1.5, label='SO Size', marker='D', markersize=3)
    ax.plot(rel_secs, gl, 'c--', linewidth=1.5, label='GL', marker='v', markersize=3)
    ax.plot(rel_secs, graph, color='orange', linewidth=1.5, label='Graph/DMA', marker='>', markersize=3, linestyle='--')

    peak_idx = pss.index(max(pss))
    peak_sec = rel_secs[peak_idx]
    peak_val = pss[peak_idx]
    ax.annotate(f'峰值: {peak_val:.0f} MB\n@ {peak_sec:.1f}s',
                xy=(peak_sec, peak_val), xytext=(peak_sec + 5, peak_val + 50),
                arrowprops=dict(arrowstyle='->', color='red'),
                fontsize=11, color='red', fontweight='bold')

    ax.set_xlabel('时间 (秒)', fontsize=12)
    ax.set_ylabel('内存 (MB)', fontsize=12)
    ax.set_title(title, fontsize=14, fontweight='bold')
    ax.grid(True, alpha=0.3)
    ax.legend(loc='upper left', fontsize=10)
    ax.set_xlim(min(rel_secs) - 5, max(rel_secs) + 5)
    ax.set_ylim(0, max(pss) * 1.2)

    plt.tight_layout()
    out_path = output_dir / "memory_trend_with_scenes.png"
    plt.savefig(out_path, dpi=150, bbox_inches='tight')
    plt.close()

    print(f"Chart: {out_path}")
    print(f"PSS: {min(pss):.0f}~{max(pss):.0f} MB, peak {peak_val:.0f} MB @ {peak_sec:.1f}s")


def cmd_all(args):
    result = cmd_analyze(args)
    cmd_identify(args)
    vision_results = getattr(args, 'vision_results', None)
    if vision_results:
        cmd_annotate(args)
        cmd_plot(args)
    else:
        print("\n⏳ Waiting for vision agent results...")
        print("   Run: python scripts/analyze_screens.py annotate <output_dir> <vision_results.json>")
        print("   Then: python scripts/analyze_screens.py plot <output_dir>")


def main():
    parser = argparse.ArgumentParser(description='Screenshot analysis pipeline')
    sub = parser.add_subparsers(dest='command')

    for cmd in ['analyze', 'identify', 'plot', 'all']:
        p = sub.add_parser(cmd)
        p.add_argument('output_dir', help='Output directory path')
        if cmd == 'all':
            p.add_argument('vision_results', nargs='?', help='Vision results JSON')

    p = sub.add_parser('annotate')
    p.add_argument('output_dir', help='Output directory path')
    p.add_argument('vision_results', help='Vision results JSON file')

    args = parser.parse_args()

    if args.command == 'analyze':
        cmd_analyze(args)
    elif args.command == 'identify':
        cmd_identify(args)
    elif args.command == 'annotate':
        cmd_annotate(args)
    elif args.command == 'plot':
        cmd_plot(args)
    elif args.command == 'all':
        cmd_all(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
SO 文件收集和推送工具

从 input_so.txt 读取 SO 文件名列表，在当前目录递归查找，
复制到 output 目录，并通过 hdc file send 推送到设备。

用法:
    python3 collect_and_push_so.py [input_so.txt] [output_dir]
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def find_so(so_name: str, search_root: Path) -> Path | None:
    for p in search_root.rglob(so_name):
        if p.is_file():
            return p
    return None


def hdc_push(local: Path, remote: str) -> bool:
    try:
        result = subprocess.run(
            ["hdc", "file", "send", str(local), remote],
            capture_output=True, text=True, timeout=30
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def hdc_mkdir(remote_dir: str) -> bool:
    try:
        result = subprocess.run(
            ["hdc", "shell", f"mkdir -p {remote_dir}"],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def main():
    parser = argparse.ArgumentParser(description="SO 文件收集和推送工具")
    parser.add_argument("input_file", nargs="?", default="input_so.txt",
                        help="SO 文件名列表（默认: input_so.txt）")
    parser.add_argument("output_dir", nargs="?", default="output",
                        help="输出目录（默认: output）")
    parser.add_argument("--device-dir", default="/data/local/tmp/so",
                        help="设备目标目录（默认: /data/local/tmp/so）")
    parser.add_argument("--search-root", default=".",
                        help="搜索根目录（默认: 当前目录）")
    parser.add_argument("--no-push", action="store_true",
                        help="只收集不推送到设备")
    args = parser.parse_args()

    input_path = Path(args.input_file)
    if not input_path.exists():
        print(f"错误: 输入文件不存在: {input_path}")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    search_root = Path(args.search_root).resolve()

    so_names = [
        line.strip() for line in input_path.read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    if not so_names:
        print("错误: 输入文件为空")
        sys.exit(1)

    print("=" * 50)
    print("  SO 文件收集和推送工具")
    print("=" * 50)
    print(f"输入文件: {input_path}")
    print(f"搜索目录: {search_root}")
    print(f"输出目录: {output_dir}")
    print(f"设备目录: {args.device_dir}")
    print(f"SO 数量:  {len(so_names)}")
    print()

    skip_push = args.no_push
    if not skip_push:
        print("检查设备连接...")
        if not hdc_mkdir(args.device_dir):
            print("  ⚠ 设备未连接，将只收集不推送")
            skip_push = True
        else:
            print("  ✓ 设备已连接")
    print()

    found_list = []
    not_found_list = []
    pushed = 0
    push_failed = 0

    for i, so_name in enumerate(so_names, 1):
        print(f"[{i}/{len(so_names)}] {so_name}")

        so_path = find_so(so_name, search_root)
        if so_path is None:
            not_found_list.append(so_name)
            print(f"  ✗ 未找到")
            continue

        dest = output_dir / so_name
        shutil.copy2(so_path, dest)
        found_list.append((so_name, so_path, dest))
        size_mb = dest.stat().st_size / 1024 / 1024
        print(f"  ✓ 找到: {so_path.relative_to(search_root)} ({size_mb:.1f} MB)")

        if not skip_push:
            remote = f"{args.device_dir}/{so_name}"
            if hdc_push(dest, remote):
                pushed += 1
                print(f"  ✓ 已推送: {remote}")
            else:
                push_failed += 1
                print(f"  ✗ 推送失败")

    print()
    print("=" * 50)
    print("  执行结果")
    print("=" * 50)
    print(f"总计:     {len(so_names)}")
    print(f"找到:     {len(found_list)}")
    print(f"未找到:   {len(not_found_list)}")
    if not skip_push:
        print(f"推送成功: {pushed}")
        print(f"推送失败: {push_failed}")
    else:
        print(f"推送:     跳过")

    if not_found_list:
        print(f"\n未找到的 SO:")
        for name in not_found_list:
            print(f"  - {name}")

    if found_list:
        total_mb = sum(d.stat().st_size for _, _, d in found_list) / 1024 / 1024
        print(f"\n收集的文件 ({total_mb:.1f} MB):")
        for name, _, dest in found_list:
            size_mb = dest.stat().st_size / 1024 / 1024
            print(f"  {name} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()

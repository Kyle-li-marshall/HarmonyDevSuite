#!/usr/bin/env python3
"""ArkUI 节点树 dump 工具

通过 hidumper WindowManagerService 获取指定窗口的 ArkUI 节点树，
保存到本地文件。

用法:
  python3 scripts/get_arkui_node.py [--package PACKAGE_NAME]

流程:
  1. hidumper -s WindowManagerService -a '-a' 列出所有窗口
  2. 用户输入 windowId
  3. 清理设备端旧的 arkui.dump 文件
  4. hidumper -s WindowManagerService -a '-w <windowId> -default' 生成节点树
  5. 拉取 arkui.dump 到本地
  6. 重命名为 <timestamp>_<windowId>_tree.dump
"""

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime


def run_hdc(args: str, timeout: int = 30) -> str:
    result = subprocess.run(
        f'hdc shell "{args}"',
        shell=True, capture_output=True, text=True, timeout=timeout
    )
    return result.stdout.strip()


def pull_file(device_path: str, local_path: str, timeout: int = 60) -> bool:
    result = subprocess.run(
        ['hdc', 'file', 'recv', device_path, local_path],
        capture_output=True, text=True, timeout=timeout
    )
    return result.returncode == 0


def main():
    parser = argparse.ArgumentParser(description='ArkUI 节点树 dump 工具')
    parser.add_argument('--package', default=None,
                        help='目标包名（用于过滤窗口列表）')
    parser.add_argument('--window-id', default=None,
                        help='直接指定 windowId，跳过交互选择')
    parser.add_argument('--output-dir', default='.',
                        help='输出目录（默认当前目录）')
    args = parser.parse_args()

    # Step 1: 列出所有窗口
    print('=== 获取窗口列表 ===')
    windows = run_hdc('hidumper -s WindowManagerService -a \'-a\'')
    if not windows:
        print('错误: 无法获取窗口列表，请检查设备连接')
        sys.exit(1)
    print(windows)
    print()

    # Step 2: 选择窗口
    if args.window_id:
        window_id = args.window_id
    else:
        if args.package:
            # 尝试从窗口列表中找到匹配包名的窗口
            for line in windows.split('\n'):
                if args.package in line:
                    parts = line.split()
                    for p in parts:
                        if p.isdigit():
                            window_id = p
                            print(f'自动匹配: windowId={window_id} (包名={args.package})')
                            break
                    else:
                        continue
                    break
            else:
                window_id = input('未自动匹配到窗口，请输入 windowId: ').strip()
        else:
            window_id = input('请输入 windowId: ').strip()

    if not window_id:
        print('错误: windowId 不能为空')
        sys.exit(1)

    # Step 3: 清理设备端旧 arkui.dump
    print('\n=== 清理旧文件 ===')
    find_result = run_hdc('find data/ -name arkui.dump', timeout=10)
    if find_result:
        for f in find_result.split('\n'):
            f = f.strip()
            if f:
                run_hdc(f'rm {f}', timeout=10)
                print(f'  已删除: {f}')

    # Step 4: 生成节点树 dump（hidumper 输出到 stdout，直接捕获）
    print(f'\n=== 生成 ArkUI 节点树 (windowId={window_id}) ===')
    result = subprocess.run(
        f'hdc shell "hidumper -s WindowManagerService -a \'-w {window_id} -default\'"',
        shell=True, capture_output=True, text=True, timeout=60
    )
    dump_content = result.stdout
    if not dump_content or len(dump_content) < 100:
        print('错误: 未获取到节点树数据')
        sys.exit(1)
    print(f'  生成完成 ({len(dump_content)} 字节)')

    # Step 5: 保存到本地文件
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    local_filename = f'{timestamp}_{window_id}_tree.dump'
    local_path = os.path.join(args.output_dir, local_filename)

    os.makedirs(args.output_dir, exist_ok=True)
    with open(local_path, 'w') as f:
        f.write(dump_content)
    file_size = os.path.getsize(local_path)
    line_count = dump_content.count('\n')
    print(f'  已保存: {local_path} ({file_size / 1024:.1f} KB, {line_count} 行)')

    print(f'\n完成！节点树文件: {local_path}')


if __name__ == '__main__':
    main()

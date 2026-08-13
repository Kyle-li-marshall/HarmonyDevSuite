#!/usr/bin/env python3
"""
符号化 SO 文件收集和上传脚本

功能：
1. 从当前目录及子目录查找需要符号化的 SO 文件
2. 通过 hdc file send 上传到设备的 /data/local/tmp/so 目录

用法：
    python3 collect_so_files.py [--dry-run] [--dir <搜索目录>]

参数：
    --dry-run      仅列出找到的文件，不实际上传
    --dir <目录>   指定搜索目录（默认当前目录）
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple


# 需要查找的 SO 文件列表（来自内存分析报告中的高优先级库）
REQUIRED_SO_FILES = [
    # 高优先级
    "libark_jsruntime.so",
    "libeventhandler.z.so",
    "ld-musl-aarch64.so.1",
    "libruntime.z.so",
    "libappkit_native.z.so",
    "libnative_hook.z.so",
    # 中优先级
    "libace_napi.z.so",
    "libjs_environment.z.so",
    "libtaskpool.z.so",
    "libnative_rdb.z.so",
    "libsqlite.z.so",
    "libffrt.so",
    "libhiappevent_base.z.so",
    "libcrypto_openssl.z.so",
    "libdistributeddb_client.z.so",
    "libace_compatible.z.so",
    "libwebview_napi.z.so",
    # 低优先级
    "libfs.z.so",
    "libutil.z.so",
    "stub.an",
]

# 设备目标目录
DEVICE_SO_DIR = "/data/local/tmp/so"


def check_device_connection() -> bool:
    """检查设备连接"""
    try:
        result = subprocess.run(
            ["hdc", "shell", "echo", "connected"],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.returncode == 0
    except Exception:
        return False


def create_device_directory() -> bool:
    """在设备上创建目标目录"""
    try:
        result = subprocess.run(
            ["hdc", "shell", f"mkdir -p {DEVICE_SO_DIR}"],
            capture_output=True,
            text=True,
            timeout=10
        )
        return result.returncode == 0
    except Exception as e:
        print(f"创建目录失败: {e}")
        return False


def find_so_file(so_name: str, search_dir: Path) -> Path or None:
    """在搜索目录中查找 SO 文件"""
    for root, dirs, files in os.walk(search_dir):
        if so_name in files:
            return Path(root) / so_name
    return None


def get_file_size(file_path: Path) -> str:
    """获取文件大小的人类可读格式"""
    size = file_path.stat().st_size
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def upload_file(file_path: Path) -> bool:
    """上传文件到设备"""
    try:
        result = subprocess.run(
            ["hdc", "file", "send", str(file_path), f"{DEVICE_SO_DIR}/{file_path.name}"],
            capture_output=True,
            text=True,
            timeout=60
        )
        return result.returncode == 0
    except Exception as e:
        print(f"  上传失败: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="符号化 SO 文件收集和上传工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
    # 预览模式
    python3 collect_so_files.py --dry-run

    # 实际上传
    python3 collect_so_files.py

    # 指定搜索目录
    python3 collect_so_files.py --dir /path/to/symbols
        """
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅列出找到的文件，不实际上传"
    )
    parser.add_argument(
        "--dir",
        type=str,
        default=".",
        help="指定搜索目录（默认当前目录）"
    )

    args = parser.parse_args()
    dry_run = args.dry_run
    search_dir = Path(args.dir).resolve()

    print("=" * 50)
    print("  符号化 SO 文件收集和上传工具")
    print("=" * 50)
    print()

    # 检查搜索目录
    if not search_dir.exists():
        print(f"错误: 搜索目录不存在: {search_dir}")
        sys.exit(1)

    print(f"搜索目录: {search_dir}")

    # 检查设备连接（非预览模式）
    if not dry_run:
        print()
        print("[0] 检查设备连接...")
        if not check_device_connection():
            print("错误: 未检测到设备连接，请确保设备已通过 hdc 连接")
            sys.exit(1)
        print("设备已连接")

        # 创建设备目录
        print()
        print("[1] 创建设备目录...")
        if not create_device_directory():
            print("警告: 创建目录可能失败")

    # 搜索文件
    print()
    print("[2] 搜索 SO 文件...")
    print()

    found_files: List[Tuple[str, Path]] = []
    not_found_files: List[str] = []

    for so_name in REQUIRED_SO_FILES:
        print(f"查找: {so_name}")
        file_path = find_so_file(so_name, search_dir)

        if file_path:
            size = get_file_size(file_path)
            print(f"  ✓ 找到: {file_path} ({size})")
            found_files.append((so_name, file_path))
        else:
            print("  ✗ 未找到")
            not_found_files.append(so_name)

    # 汇总结果
    print()
    print("=" * 50)
    print("  搜索结果汇总")
    print("=" * 50)
    print()

    found_count = len(found_files)
    not_found_count = len(not_found_files)
    total_count = len(REQUIRED_SO_FILES)

    print(f"找到文件数: {found_count}/{total_count}")
    print(f"未找到文件数: {not_found_count}/{total_count}")
    print()

    if not_found_files:
        print("未找到的文件列表:")
        for so_name in not_found_files:
            print(f"  - {so_name}")
        print()
        print("提示: 请将带符号的 SO 文件放入搜索目录或子目录中")
        print("      通常带符号的 SO 文件位于编译输出目录的 unstripped/ 目录")

    if found_count == 0:
        print()
        print("警告: 没有找到任何 SO 文件，请检查目录是否包含带符号的 SO 文件")
        sys.exit(0)

    # 预览模式
    if dry_run:
        print()
        print("=== 预览模式结束 ===")
        print(f"找到的文件将上传到设备目录: {DEVICE_SO_DIR}")
        print()
        print("如需实际上传，请执行: python3 collect_so_files.py")
        sys.exit(0)

    # 上传文件
    print()
    print("[3] 上传 SO 文件到设备...")
    print()

    upload_count = 0
    for so_name, file_path in found_files:
        print(f"上传: {so_name}")
        if upload_file(file_path):
            upload_count += 1
            print("  ✓ 上传成功")
        else:
            print("  ✗ 上传失败")

    # 完成
    print()
    print("=" * 50)
    print("  上传完成")
    print("=" * 50)
    print()
    print(f"成功上传: {upload_count}/{found_count} 个文件")
    print(f"设备目录: {DEVICE_SO_DIR}")
    print()
    print("查看设备上的文件:")
    print(f'  hdc shell "ls -lh {DEVICE_SO_DIR}"')
    print()
    print("符号化使用方法:")
    print(f'  hdc shell "llvm-symbolizer -e {DEVICE_SO_DIR}/libark_jsruntime.so -f 0x3af488"')
    print()


if __name__ == "__main__":
    main()
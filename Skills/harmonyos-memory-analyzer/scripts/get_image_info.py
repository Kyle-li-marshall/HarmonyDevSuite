#!/usr/bin/env python3
"""HarmonyOS Image Dump 抓取工具

从设备拉取多媒体图片 dump 的 .dat 文件（需要预先开启 dump 开关）。

用法:
  python3 scripts/get_image_info.py --package com.jd.hm.mall
  python3 scripts/get_image_info.py --package com.jd.hm.mall --enable-dump
  python3 scripts/get_image_info.py --package com.jd.hm.mall --clean
  python3 scripts/get_image_info.py --disable-dump

流程:
  1. (可选) 设置 persist.multimedia.image.dumpimage.enabled=true
  2. 根据包名定位 /data/app/el2/100/base/<package>/files 目录
  3. 设备端打包 files 目录下的 .dat 文件为 tar
  4. 拉取 tar 到本地
  5. 清理设备端 tar
  6. 本地解压
  7. (可选) 清理设备端 .dat 文件
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime


def run_hdc(args: str, timeout: int = 30) -> tuple:
    result = subprocess.run(
        f'hdc shell "{args}"',
        shell=True, capture_output=True, text=True, timeout=timeout
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def run_cmd(cmd: list, timeout: int = 60) -> tuple:
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def check_device():
    rc, out, _ = run_cmd(['hdc', 'list', 'targets'])
    if rc != 0 or not out or 'Empty' in out:
        print("错误: 未检测到设备，请确认 hdc 连接")
        sys.exit(1)
    print(f"设备: {out.split()[0] if out else 'unknown'}")


def enable_dump():
    print("设置 persist.multimedia.image.dumpimage.enabled=true ...")
    rc, out, err = run_hdc("param set persist.multimedia.image.dumpimage.enabled true")
    if rc != 0:
        print(f"  警告: 设置失败: {err}")
    else:
        print("  已启用图片 dump")


def disable_dump():
    print("设置 persist.multimedia.image.dumpimage.enabled=false ...")
    rc, out, err = run_hdc("param set persist.multimedia.image.dumpimage.enabled false")
    if rc != 0:
        print(f"  警告: 设置失败: {err}")
    else:
        print("  已关闭图片 dump")


def get_app_folder(package: str) -> str:
    return f"/data/app/el2/100/base/{package}"


def remount_root():
    print("重新挂载根文件系统为读写 ...")
    rc, out, err = run_hdc("mount -o rw,remount /")
    if rc != 0:
        print(f"  警告: remount 失败: {err}")
        print("  可能需要 root 权限")


def check_files_dir(folder: str) -> bool:
    rc, out, err = run_hdc(f"ls {folder}/files")
    if rc != 0 or 'No such file' in err or 'No such file' in out:
        print(f"错误: {folder}/files 目录不存在")
        print(f"  请确认包名正确且应用已安装")
        return False
    rc2, dat_out, _ = run_hdc(f"find {folder}/files -maxdepth 1 -name '*.dat' 2>/dev/null | wc -l")
    dat_count = int(dat_out.strip()) if dat_out.strip().isdigit() else 0
    rc3, pm_out, _ = run_hdc(f"find {folder}/files -maxdepth 1 -name '*pixelMap*' 2>/dev/null | wc -l")
    pm_count = int(pm_out.strip()) if pm_out.strip().isdigit() else 0
    print(f"  {folder}/files 下有 {pm_count} 个 pixelMap dump 文件")
    return True


def clean_device_dats(folder: str):
    print(f"清理设备端 .dat 文件 ...")
    rc, out, err = run_hdc(f"find {folder}/files -maxdepth 1 -name '*.dat' -delete 2>/dev/null")
    if rc != 0:
        print(f"  警告: 清理失败: {err}")
    else:
        print(f"  已清理")


def dump_and_pull(folder: str, output_dir: str) -> bool:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    device_tar = f"{folder}/image_dump.tar"
    local_tar = os.path.join(output_dir, f"image_dump_{timestamp}.tar")
    local_extract = os.path.join(output_dir, f"image_dump_{timestamp}")

    print(f"设备端打包 .dat 文件 ...")
    rc, out, err = run_hdc(
        f"cd {folder}/files && find . -maxdepth 1 -name '*.dat' | tar -cvf ../image_dump.tar -T -",
        timeout=120
    )
    if rc != 0:
        print(f"  打包失败: {err}")
        return False

    rc2, count_out, _ = run_hdc(f"tar -tf {device_tar} 2>/dev/null | wc -l")
    file_count = int(count_out.strip()) if count_out.strip().isdigit() else 0
    if file_count == 0:
        print(f"  没有找到 .dat 文件，dump 可能未生效")
        run_hdc(f"rm {device_tar}")
        return False
    print(f"  打包完成: {file_count} 个 .dat 文件")

    print(f"拉取 {device_tar} ...")
    rc, out, err = run_cmd(['hdc', 'file', 'recv', device_tar, local_tar], timeout=120)
    if rc != 0:
        print(f"  拉取失败: {err}")
        run_hdc(f"rm {device_tar}")
        return False
    tar_size = os.path.getsize(local_tar) if os.path.exists(local_tar) else 0
    print(f"  拉取完成: {tar_size / 1024 / 1024:.1f} MB")

    print(f"清理设备端 tar ...")
    run_hdc(f"rm {device_tar}")

    dat_files_dir = os.path.join(local_extract, "dat_files")
    os.makedirs(dat_files_dir, exist_ok=True)
    print(f"本地解压到 {dat_files_dir} ...")
    rc, out, err = run_cmd(['tar', '-xf', local_tar, '-C', dat_files_dir])
    if rc != 0:
        print(f"  解压失败: {err}")
        return False

    os.remove(local_tar)

    actual_count = sum(len(files) for _, _, files in os.walk(dat_files_dir))
    print(f"  解压完成: {actual_count} 个文件")
    print(f"  输出目录: {local_extract}")
    print(f"  .dat 文件: {dat_files_dir}")
    return True


def main():
    parser = argparse.ArgumentParser(description='HarmonyOS Image Dump 抓取工具')
    parser.add_argument('--package', default=None,
                        help='目标应用包名（如 com.jd.hm.mall）')
    parser.add_argument('--enable-dump', action='store_true',
                        help='启用图片 dump 开关（首次使用需要）')
    parser.add_argument('--disable-dump', action='store_true',
                        help='关闭图片 dump 开关（使用完毕后关闭）')
    parser.add_argument('--clean', action='store_true',
                        help='清理设备端 .dat 文件（拉取后执行）')
    parser.add_argument('--output-dir', default='output',
                        help='输出目录（默认 output）')
    args = parser.parse_args()

    if args.enable_dump and args.disable_dump:
        parser.error("--enable-dump 和 --disable-dump 不能同时使用")

    if not args.package and not args.disable_dump:
        parser.error("--package 是必需的（除非仅使用 --disable-dump）")

    check_device()

    if args.enable_dump:
        enable_dump()

    if args.disable_dump and not args.package:
        disable_dump()
        print("\n完成")
        return

    if not args.package:
        return

    folder = get_app_folder(args.package)
    print(f"目标: {args.package}")
    print(f"路径: {folder}")

    remount_root()

    if not check_files_dir(folder):
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)

    if not dump_and_pull(folder, args.output_dir):
        sys.exit(1)

    if args.clean:
        clean_device_dats(folder)

    print("\n完成")


if __name__ == '__main__':
    main()

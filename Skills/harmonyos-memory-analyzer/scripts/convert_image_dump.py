#!/usr/bin/env python3
"""HarmonyOS Image Dump 转换工具

将 .dat 原始像素数据转换为可查看的 PNG 图片。

用法:
  python3 scripts/convert_image_dump.py --input output/image_dump_xxx/dat_files
  python3 scripts/convert_image_dump.py --input output/image_dump_xxx/dat_files --output preview

支持的像素格式:
  - pixelFormat 3: RGBA_8888 (4 bytes/pixel)
  - pixelFormat 4: BGRA_8888 (4 bytes/pixel)
  - pixelFormat 2: RGB_565 (2 bytes/pixel)

输出目录结构:
  <output>/
  ├── pixelMap/          # 普通解码图片
  ├── beforeEncode/      # 编码前截图
  └── data/              # 原始压缩数据（跳过）
"""

import argparse
import os
import re
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("错误: 需要安装 Pillow 库")
    print("安装命令: pip3 install Pillow")
    exit(1)


def parse_filename(filename: str) -> dict:
    """从文件名解析图片参数"""
    info = {}
    
    # 提取文件类型
    if 'beforeEncode' in filename:
        info['type'] = 'beforeEncode'
    elif 'pixelMap' in filename:
        info['type'] = 'pixelMap'
    elif '_data_' in filename:
        info['type'] = 'data'
    else:
        info['type'] = 'unknown'
    
    # 提取尺寸和格式（仅对 pixelMap 类型）
    if info['type'] in ['pixelMap', 'beforeEncode']:
        patterns = {
            'width': r'_w(\d+)_',
            'height': r'_h(\d+)_',
            'stride': r'rowStride(\d+)_',
            'format': r'pixelFormat(\d+)_',
            'uniqueId': r'uniqueId(\d+)',
        }
        
        for key, pattern in patterns.items():
            match = re.search(pattern, filename)
            if match:
                info[key] = int(match.group(1))
    
    # 提取时间戳
    time_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}_\d{2}_\d{2}\.\d+)', filename)
    if time_match:
        info['timestamp'] = time_match.group(1).replace('_', ':')
    
    return info


def convert_dat_to_png(dat_path: str, output_path: str, info: dict) -> bool:
    """将 .dat 文件转换为 PNG"""
    try:
        with open(dat_path, 'rb') as f:
            raw_data = f.read()
        
        width = info['width']
        height = info['height']
        stride = info['stride']
        pixel_format = info['format']
        
        # 根据像素格式确定 Pillow 参数
        if pixel_format == 3:  # RGBA_8888
            mode = 'RGBA'
            raw_mode = 'RGBA'
            expected_size = width * height * 4
        elif pixel_format == 4:  # BGRA_8888
            mode = 'RGBA'
            raw_mode = 'BGRA'
            expected_size = width * height * 4
        elif pixel_format == 2:  # RGB_565
            mode = 'RGB'
            raw_mode = 'RGB;16'
            expected_size = width * height * 2
        else:
            print(f"  警告: 不支持的像素格式 {pixel_format}, 跳过")
            return False
        
        # 验证数据大小
        if len(raw_data) < expected_size:
            print(f"  警告: 数据大小不足 ({len(raw_data)} < {expected_size}), 跳过")
            return False
        
        # 转换图片
        img = Image.frombytes(mode, (width, height), raw_data, 'raw', raw_mode, stride)
        
        # 保存为 PNG
        img.save(output_path, 'PNG')
        return True
        
    except Exception as e:
        print(f"  错误: 转换失败 - {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description='HarmonyOS Image Dump 转换工具')
    parser.add_argument('--input', required=True, help='输入目录（包含 .dat 文件）')
    parser.add_argument('--output', default='preview', help='输出目录（默认: preview）')
    parser.add_argument('--type', choices=['pixelMap', 'beforeEncode', 'all'], 
                       default='all', help='转换类型（默认: all）')
    
    args = parser.parse_args()
    
    input_dir = Path(args.input)
    output_dir = Path(args.output)
    
    if not input_dir.exists():
        print(f"错误: 输入目录不存在: {input_dir}")
        exit(1)
    
    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / 'pixelMap').mkdir(exist_ok=True)
    (output_dir / 'beforeEncode').mkdir(exist_ok=True)
    
    # 扫描 .dat 文件
    dat_files = sorted(input_dir.glob('*.dat'))
    print(f"找到 {len(dat_files)} 个 .dat 文件")
    
    # 分类统计
    stats = {'pixelMap': 0, 'beforeEncode': 0, 'data': 0, 'unknown': 0, 'converted': 0, 'failed': 0}
    
    for dat_file in dat_files:
        info = parse_filename(dat_file.name)
        file_type = info['type']
        
        stats[file_type] = stats.get(file_type, 0) + 1
        
        # 跳过 data 类型（原始压缩数据）
        if file_type == 'data':
            continue
        
        # 根据 --type 参数过滤
        if args.type != 'all' and file_type != args.type:
            continue
        
        # 跳过未知类型
        if file_type == 'unknown':
            continue
        
        # 生成输出文件名
        timestamp = info.get('timestamp', 'unknown').replace(':', '_').replace('.', '_')
        unique_id = info.get('uniqueId', '0')
        output_filename = f"{file_type}_{timestamp}_uid{unique_id}.png"
        output_path = output_dir / file_type / output_filename
        
        # 转换
        print(f"转换: {dat_file.name}")
        if convert_dat_to_png(str(dat_file), str(output_path), info):
            stats['converted'] += 1
            print(f"  -> {output_path}")
        else:
            stats['failed'] += 1
    
    # 打印统计
    print("\n转换完成:")
    print(f"  pixelMap: {stats['pixelMap']} 个")
    print(f"  beforeEncode: {stats['beforeEncode']} 个")
    print(f"  data: {stats['data']} 个（跳过）")
    print(f"  成功转换: {stats['converted']} 个")
    print(f"  失败: {stats['failed']} 个")
    print(f"\n输出目录: {output_dir}")


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GPU 内存分析脚本

分析 hiprofiler 抓取的 GPU 相关内存数据，生成分析报告。

功能：
1. 分析内存分配和泄漏情况
2. 识别缺少符号的 so 文件
3. 支持使用带符号的 so 解析调用栈

使用方法：
  # 基本分析
  python analyze_gpu_memory.py gpu.db -o report.md

  # 使用带符号的 so 解析调用栈
  python analyze_gpu_memory.py gpu.db -o report.md --symbol-dir ./symbols/

GPU 资源类型：
- RES_GPU_VK: Vulkan 资源
- RES_GPU_GLES_IMAGE: OpenGL ES 图像资源
- RES_GPU_GLES_BUFFER: OpenGL ES 缓冲区资源
- RES_GPU_CL_IMAGE: OpenCL 图像资源
- RES_GPU_CL_BUFFER: OpenCL 缓冲区资源
"""

import argparse
import sqlite3
import os
import sys
import re
import subprocess
import struct
from collections import defaultdict
from datetime import datetime


# 内存类型说明
MEMORY_TYPES = {
    1: 'malloc',
    2: 'mmap',
    3: 'munmap',
    4: 'free',
    5: 'prctl',
    6: 'gpu_resource',  # GPU 资源
    7: 'memtrace',      # 内存追踪
    8: 'dlopen',
    9: 'dlclose',
}

# GPU 相关库
GPU_LIBS = [
    'libvulkan.so',
    'libhvgr',
    'libGLES',
    'libEGL',
    'vulkan.hvgr',
    'libgpu',
    'libgralloc',
    'libdisplay_buffer',
]


class SymbolResolver:
    """符号解析器 - 使用带符号的 so 文件解析地址"""

    def __init__(self, symbol_dir: str = None):
        """
        初始化符号解析器

        参数:
            symbol_dir: 带符号的 so 文件目录
        """
        self.symbol_dir = symbol_dir
        self.symbol_cache = {}  # so_name -> (base_addr, symbols)
        self.elf_info = {}  # so_name -> (min_addr, max_addr)

    def find_symbol_file(self, so_name: str) -> str:
        """
        查找带符号的 so 文件

        参数:
            so_name: so 文件名

        返回:
            str: 文件路径，未找到返回 None
        """
        if not self.symbol_dir or not os.path.isdir(self.symbol_dir):
            return None

        # 尝试多种查找方式
        candidates = [
            os.path.join(self.symbol_dir, so_name),
            os.path.join(self.symbol_dir, 'arm64', so_name),
            os.path.join(self.symbol_dir, 'lib64', so_name),
            os.path.join(self.symbol_dir, 'lib', so_name),
        ]

        for path in candidates:
            if os.path.isfile(path):
                return path

        return None

    def get_elf_info(self, so_path: str) -> tuple:
        """
        获取 ELF 文件的基本地址信息

        参数:
            so_path: so 文件路径

        返回:
            tuple: (min_vaddr, max_vaddr) 或 None
        """
        try:
            with open(so_path, 'rb') as f:
                # 读取 ELF 头
                magic = f.read(4)
                if magic != b'\x7fELF':
                    return None

                # 64-bit ELF
                f.seek(32)
                e_phoff = struct.unpack('<Q', f.read(8))[0]
                f.seek(54)
                e_phentsize = struct.unpack('<H', f.read(2))[0]
                e_phnum = struct.unpack('<H', f.read(2))[0]

                # 读取程序头
                min_vaddr = 0xFFFFFFFFFFFFFFFF
                max_vaddr = 0

                f.seek(e_phoff)
                for i in range(e_phnum):
                    ph = f.read(e_phentsize)
                    p_type = struct.unpack('<I', ph[0:4])[0]
                    if p_type == 1:  # PT_LOAD
                        p_vaddr = struct.unpack('<Q', ph[16:24])[0]
                        p_memsz = struct.unpack('<Q', ph[40:48])[0]
                        if p_memsz > 0:
                            min_vaddr = min(min_vaddr, p_vaddr)
                            max_vaddr = max(max_vaddr, p_vaddr + p_memsz)

                if min_vaddr != 0xFFFFFFFFFFFFFFFF:
                    return (min_vaddr, max_vaddr)
        except Exception as e:
            pass

        return None

    def resolve_address(self, so_name: str, offset: int) -> str:
        """
        解析地址对应的符号

        参数:
            so_name: so 文件名
            offset: 偏移地址

        返回:
            str: 符号名称，解析失败返回 None
        """
        so_path = self.find_symbol_file(so_name)
        if not so_path:
            return None

        try:
            # 使用 llvm-symbolizer 或 addr2line
            addr_hex = hex(offset)

            # 尝试 llvm-symbolizer
            result = subprocess.run(
                ['llvm-symbolizer', '-e', so_path, '-f', addr_hex],
                capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0 and result.stdout:
                lines = result.stdout.strip().split('\n')
                if lines and lines[0] and not lines[0].startswith('?'):
                    func_name = lines[0].strip()
                    if func_name and func_name != '??':
                        return func_name

            # 尝试 addr2line
            result = subprocess.run(
                ['addr2line', '-e', so_path, '-f', addr_hex],
                capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0 and result.stdout:
                lines = result.stdout.strip().split('\n')
                if lines and lines[0] and not lines[0].startswith('?'):
                    func_name = lines[0].strip()
                    if func_name and func_name != '??':
                        return func_name

        except Exception as e:
            pass

        return None


class GPUAnalyzer:
    """GPU 内存分析器"""

    def __init__(self, db_path: str, symbol_dir: str = None):
        """
        初始化分析器

        参数:
            db_path: trace 数据库文件路径
            symbol_dir: 带符号的 so 文件目录
        """
        self.db_path = db_path
        self.conn = None
        self.cursor = None
        self.symbol_resolver = SymbolResolver(symbol_dir) if symbol_dir else None
        self.missing_symbols = defaultdict(set)  # so_name -> set of offsets

    def connect(self):
        """连接数据库"""
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"数据库文件不存在: {self.db_path}")

        self.conn = sqlite3.connect(self.db_path)
        self.cursor = self.conn.cursor()

    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()

    def get_tables(self) -> list:
        """获取数据库中的所有表"""
        self.cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        return [row[0] for row in self.cursor.fetchall()]

    def get_data_dict(self) -> dict:
        """获取 data_dict 映射"""
        self.cursor.execute("SELECT id, data FROM data_dict")
        return {row[0]: row[1] for row in self.cursor.fetchall()}

    def is_offset_only(self, symbol: str) -> bool:
        """
        判断符号是否只有偏移地址（缺少真实符号）

        参数:
            symbol: 符号字符串

        返回:
            bool: 是否只是偏移地址
        """
        if not symbol:
            return True
        # 格式如 "libxxx.so+0x123456" 或 "xxx.z.so+0x123456" 或 "0x123456"
        # 如果包含函数名（有字母开头且不是 so 文件名），则认为有符号
        if re.match(r'^[a-zA-Z_][a-zA-Z0-9_:]*\(', symbol):
            # 函数调用格式，如 "OHOS::AppExecFwk::MainThread::Start()"
            return False
        if re.match(r'^0x[0-9a-fA-F]+$', symbol):
            # 纯地址格式
            return True
        if re.search(r'\.so\+0x[0-9a-fA-F]+$', symbol):
            # so+offset 格式，缺少符号
            return True
        if re.search(r'\.z\.so\+0x[0-9a-fA-F]+$', symbol):
            # .z.so+offset 格式，缺少符号
            return True
        # 如果包含 "()" 则认为是函数名
        if '(' in symbol and ')' in symbol:
            return False
        return False

    def analyze_native_hook_statistic(self) -> dict:
        """
        分析 native_hook_statistic 表

        返回:
            dict: 分析结果
        """
        result = {
            'by_type': {},
            'by_lib': {},
            'gpu_related': {}
        }

        data_dict = self.get_data_dict()

        # 按类型统计
        self.cursor.execute("""
            SELECT
                type,
                COUNT(*) as cnt,
                SUM(apply_size) as total_apply,
                SUM(release_size) as total_release
            FROM native_hook_statistic
            GROUP BY type
            ORDER BY total_apply DESC
        """)

        for row in self.cursor.fetchall():
            type_id, count, apply_size, release_size = row
            leak_size = (apply_size or 0) - (release_size or 0)
            result['by_type'][type_id] = {
                'type_name': MEMORY_TYPES.get(type_id, f'unknown_{type_id}'),
                'count': count,
                'apply_size': apply_size or 0,
                'release_size': release_size or 0,
                'leak_size': leak_size
            }

        # 按库统计
        self.cursor.execute("""
            SELECT
                nhs.type,
                nhs.last_lib_id,
                COUNT(*) as alloc_count,
                SUM(nhs.apply_size) as apply_size,
                SUM(nhs.release_size) as release_size
            FROM native_hook_statistic nhs
            GROUP BY nhs.type, nhs.last_lib_id
            ORDER BY apply_size DESC
            LIMIT 50
        """)

        for row in self.cursor.fetchall():
            type_id, lib_id, count, apply_size, release_size = row
            lib_name = data_dict.get(lib_id, f'unknown_{lib_id}')
            leak_size = (apply_size or 0) - (release_size or 0)

            key = (type_id, lib_id)
            result['by_lib'][key] = {
                'type_id': type_id,
                'type_name': MEMORY_TYPES.get(type_id, f'unknown_{type_id}'),
                'lib_id': lib_id,
                'lib_name': lib_name,
                'count': count,
                'apply_size': apply_size or 0,
                'release_size': release_size or 0,
                'leak_size': leak_size
            }

            # 检查是否是 GPU 相关库
            lib_lower = lib_name.lower()
            if any(gpu_lib.lower() in lib_lower for gpu_lib in GPU_LIBS):
                if lib_name not in result['gpu_related']:
                    result['gpu_related'][lib_name] = {
                        'allocations': [],
                        'total_apply': 0,
                        'total_release': 0,
                        'total_leak': 0
                    }
                result['gpu_related'][lib_name]['allocations'].append({
                    'type': MEMORY_TYPES.get(type_id, f'unknown_{type_id}'),
                    'apply_size': apply_size or 0,
                    'release_size': release_size or 0,
                    'leak_size': leak_size
                })
                result['gpu_related'][lib_name]['total_apply'] += apply_size or 0
                result['gpu_related'][lib_name]['total_release'] += release_size or 0
                result['gpu_related'][lib_name]['total_leak'] += leak_size

        return result

    def analyze_callstacks(self, limit: int = 10) -> list:
        """
        分析调用栈，合并相同的调用栈

        参数:
            limit: 返回的调用栈数量限制

        返回:
            list: 调用栈列表
        """
        callstacks = []
        data_dict = self.get_data_dict()

        # 获取所有调用链的基本信息
        self.cursor.execute("""
            SELECT
                callchain_id,
                SUM(apply_size) as total_apply,
                SUM(apply_size) - SUM(release_size) as leak_size,
                SUM(apply_count) as total_count,
                MIN(ts) as first_ts,
                COUNT(*) as event_count
            FROM native_hook_statistic
            GROUP BY callchain_id
            ORDER BY leak_size DESC
        """)

        callchain_stats = self.cursor.fetchall()

        # 用于检测重复调用栈
        callchain_frames_cache = {}  # frames_signature -> merged_callstack
        merged_callstacks = []

        for row in callchain_stats:
            callchain_id, total_apply, leak_size, total_count, first_ts, event_count = row

            # 获取调用栈帧
            self.cursor.execute("""
                SELECT
                    nhf.depth,
                    nhf.ip,
                    nhf.symbol_id,
                    nhf.file_id,
                    nhf.symbol_offset
                FROM native_hook_frame nhf
                WHERE nhf.callchain_id = ?
                ORDER BY nhf.depth
                LIMIT 15
            """, (callchain_id,))

            frames = []
            frames_signature_parts = []
            for frame_row in self.cursor.fetchall():
                depth, ip, symbol_id, file_id, symbol_offset = frame_row

                # 获取符号信息
                symbol_raw = data_dict.get(symbol_id, '') if symbol_id else ''
                file_name = data_dict.get(file_id, '') if file_id else ''

                # 提取 so 文件名
                if file_name:
                    so_name = os.path.basename(file_name)
                else:
                    so_name = 'unknown'

                # 生成签名用于去重
                frames_signature_parts.append(f"{symbol_id}:{file_id}")

                # 判断是否缺少符号
                is_missing_symbol = self.is_offset_only(symbol_raw)

                # 尝试解析符号
                resolved_symbol = None
                if is_missing_symbol and self.symbol_resolver and so_name != 'unknown':
                    if '+' in symbol_raw:
                        match = re.search(r'0x([0-9a-fA-F]+)', symbol_raw.split('+')[-1])
                        if match:
                            offset = int(match.group(1), 16)
                            resolved_symbol = self.symbol_resolver.resolve_address(so_name, offset)

                # 确定显示的符号
                if resolved_symbol:
                    symbol_display = resolved_symbol
                elif symbol_raw:
                    if '+' in symbol_raw:
                        so_part, offset_part = symbol_raw.rsplit('+', 1)
                        symbol_display = f"{os.path.basename(so_part)}+{offset_part}"
                    else:
                        symbol_display = symbol_raw
                else:
                    symbol_display = f'0x{ip:x}' if ip else '???'

                # 记录缺少符号的 so
                if is_missing_symbol and so_name != 'unknown':
                    self.missing_symbols[so_name].add(symbol_raw)

                frames.append({
                    'depth': depth,
                    'ip': ip,
                    'symbol': symbol_display,
                    'so_name': so_name,
                    'so_path': file_name,
                    'offset': symbol_offset,
                    'has_symbol': not is_missing_symbol or resolved_symbol is not None
                })

            # 生成调用栈签名
            frames_signature = '|'.join(frames_signature_parts)

            # 检查是否已有相同的调用栈
            if frames_signature in callchain_frames_cache:
                # 合并到已有调用栈
                existing = callchain_frames_cache[frames_signature]
                existing['total_apply'] += total_apply or 0
                existing['leak_size'] += leak_size or 0
                existing['total_count'] += total_count or 0
                existing['event_count'] += event_count
                existing['callchain_ids'].append(callchain_id)
            else:
                # 创建新的合并调用栈
                merged = {
                    'callchain_id': callchain_id,
                    'callchain_ids': [callchain_id],  # 记录所有原始 ID
                    'total_apply': total_apply or 0,
                    'leak_size': leak_size or 0,
                    'total_count': total_count or 0,
                    'event_count': event_count,
                    'first_ts': first_ts,
                    'frames': frames
                }
                callchain_frames_cache[frames_signature] = merged
                merged_callstacks.append(merged)

        # 按泄漏大小排序并限制数量
        merged_callstacks.sort(key=lambda x: x['leak_size'], reverse=True)
        return merged_callstacks[:limit]

    def analyze_gpu_memory(self) -> dict:
        """
        分析 GPU 内存表

        返回:
            dict: GPU 内存分析结果
        """
        result = {
            'process_gpu': [],
            'window_gpu': []
        }

        try:
            self.cursor.execute("SELECT COUNT(*) FROM memory_process_gpu")
            count = self.cursor.fetchone()[0]
            if count > 0:
                self.cursor.execute("""
                    SELECT ts, gpu_name_id, all_gpu_size, used_gpu_size
                    FROM memory_process_gpu
                    ORDER BY ts
                """)
                data_dict = self.get_data_dict()
                for row in self.cursor.fetchall():
                    ts, gpu_name_id, all_size, used_size = row
                    result['process_gpu'].append({
                        'timestamp': ts,
                        'gpu_name': data_dict.get(gpu_name_id, f'id_{gpu_name_id}'),
                        'total_size': all_size,
                        'used_size': used_size
                    })
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute("SELECT COUNT(*) FROM memory_window_gpu")
            count = self.cursor.fetchone()[0]
            if count > 0:
                self.cursor.execute("""
                    SELECT ts, window_name_id, module_name_id, size, count
                    FROM memory_window_gpu
                    ORDER BY ts
                    LIMIT 100
                """)
                data_dict = self.get_data_dict()
                for row in self.cursor.fetchall():
                    ts, win_id, mod_id, size, cnt = row
                    result['window_gpu'].append({
                        'timestamp': ts,
                        'window': data_dict.get(win_id, f'id_{win_id}'),
                        'module': data_dict.get(mod_id, f'id_{mod_id}'),
                        'size': size,
                        'count': cnt
                    })
        except sqlite3.OperationalError:
            pass

        return result

    def generate_report(self, output_file: str = None) -> str:
        """
        生成分析报告

        参数:
            output_file: 输出文件路径（可选）

        返回:
            str: 报告内容
        """
        self.connect()

        try:
            # 分析数据
            statistic_result = self.analyze_native_hook_statistic()
            callstacks = self.analyze_callstacks(limit=10)
            gpu_memory = self.analyze_gpu_memory()

            report_lines = []

            # 报告头
            report_lines.append("=" * 80)
            report_lines.append("GPU 内存分析报告")
            report_lines.append("=" * 80)
            report_lines.append("")
            report_lines.append(f"分析时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            report_lines.append(f"数据库文件: {self.db_path}")
            db_size = os.path.getsize(self.db_path) / 1024 / 1024
            report_lines.append(f"数据库大小: {db_size:.2f} MB")

            if self.symbol_resolver and self.symbol_resolver.symbol_dir:
                report_lines.append(f"符号目录: {self.symbol_resolver.symbol_dir}")

            report_lines.append("")

            # 一、内存分配类型概览
            report_lines.append("-" * 40)
            report_lines.append("一、内存分配类型概览")
            report_lines.append("-" * 40)
            report_lines.append("")

            if statistic_result['by_type']:
                total_apply = sum(d['apply_size'] for d in statistic_result['by_type'].values())
                total_release = sum(d['release_size'] for d in statistic_result['by_type'].values())
                total_leak = total_apply - total_release

                report_lines.append(f"{'类型':<20} {'分配次数':>10} {'分配大小(MB)':>15} {'释放大小(MB)':>15} {'泄漏(MB)':>12}")
                report_lines.append("-" * 80)

                for type_id, data in sorted(statistic_result['by_type'].items(),
                                           key=lambda x: x[1]['apply_size'], reverse=True):
                    apply_mb = data['apply_size'] / 1024 / 1024
                    release_mb = data['release_size'] / 1024 / 1024
                    leak_mb = data['leak_size'] / 1024 / 1024
                    report_lines.append(
                        f"{data['type_name']:<20} {data['count']:>10} "
                        f"{apply_mb:>15.2f} {release_mb:>15.2f} {leak_mb:>12.2f}"
                    )

                report_lines.append("-" * 80)
                report_lines.append(
                    f"{'总计':<20} {'':>10} "
                    f"{total_apply/1024/1024:>15.2f} {total_release/1024/1024:>15.2f} "
                    f"{total_leak/1024/1024:>12.2f}"
                )
                report_lines.append("")

            # 二、GPU 相关库内存分析
            report_lines.append("-" * 40)
            report_lines.append("二、GPU 相关库内存分析")
            report_lines.append("-" * 40)
            report_lines.append("")

            if statistic_result['gpu_related']:
                for lib_name, data in sorted(statistic_result['gpu_related'].items(),
                                            key=lambda x: x[1]['total_leak'], reverse=True):
                    apply_mb = data['total_apply'] / 1024 / 1024
                    release_mb = data['total_release'] / 1024 / 1024
                    leak_mb = data['total_leak'] / 1024 / 1024

                    report_lines.append(f"### {os.path.basename(lib_name)}")
                    report_lines.append(f"  - 分配总量: {apply_mb:.2f} MB")
                    report_lines.append(f"  - 释放总量: {release_mb:.2f} MB")
                    report_lines.append(f"  - **泄漏量**: {leak_mb:.2f} MB")
                    report_lines.append("")

                    for alloc in data['allocations']:
                        alloc_apply_mb = alloc['apply_size'] / 1024 / 1024
                        alloc_leak_mb = alloc['leak_size'] / 1024 / 1024
                        report_lines.append(f"    - {alloc['type']}: 分配 {alloc_apply_mb:.2f} MB, 泄漏 {alloc_leak_mb:.2f} MB")
                    report_lines.append("")
            else:
                report_lines.append("未检测到明显的 GPU 相关库")
                report_lines.append("")

            # 三、内存分配最大的库（TOP 15）
            report_lines.append("-" * 40)
            report_lines.append("三、内存分配最大的库 (TOP 15)")
            report_lines.append("-" * 40)
            report_lines.append("")

            sorted_libs = sorted(statistic_result['by_lib'].values(),
                               key=lambda x: x['leak_size'], reverse=True)[:15]

            report_lines.append(f"{'库名':<50} {'类型':<12} {'分配(MB)':>12} {'泄漏(MB)':>12}")
            report_lines.append("-" * 90)

            for data in sorted_libs:
                lib_short = os.path.basename(data['lib_name'])[:48]
                apply_mb = data['apply_size'] / 1024 / 1024
                leak_mb = data['leak_size'] / 1024 / 1024
                report_lines.append(
                    f"{lib_short:<50} {data['type_name']:<12} {apply_mb:>12.2f} {leak_mb:>12.2f}"
                )
            report_lines.append("")

            # 四、典型调用栈
            report_lines.append("-" * 40)
            report_lines.append("四、内存泄漏最大的调用栈")
            report_lines.append("-" * 40)
            report_lines.append("")

            for i, cs in enumerate(callstacks[:5], 1):
                leak_mb = cs['leak_size'] / 1024 / 1024
                apply_mb = cs['total_apply'] / 1024 / 1024
                event_count = cs.get('event_count', 1)

                # 显示合并信息
                if event_count > 1:
                    report_lines.append(f"### 调用栈 {i} (泄漏: {leak_mb:.2f} MB, 分配: {apply_mb:.2f} MB, **{event_count} 次相同调用**)")
                else:
                    report_lines.append(f"### 调用栈 {i} (泄漏: {leak_mb:.2f} MB, 分配: {apply_mb:.2f} MB)")
                report_lines.append("")

                prev_so = None
                for frame in cs['frames'][:12]:
                    indent = "  " * (frame['depth'] + 1)
                    so_name = frame.get('so_name', 'unknown')
                    symbol = frame.get('symbol', '???')
                    has_symbol = frame.get('has_symbol', False)

                    # 显示调用链关系
                    if prev_so and prev_so != so_name:
                        report_lines.append(f"{indent}↓ ({prev_so} → {so_name})")

                    # 格式化输出，标记无符号的帧
                    if len(symbol) > 60:
                        symbol = symbol[:57] + "..."

                    if has_symbol:
                        report_lines.append(f"{indent}#{frame['depth']}: [{so_name}] {symbol}")
                    else:
                        report_lines.append(f"{indent}#{frame['depth']}: [{so_name}] {symbol} [无符号]")

                    prev_so = so_name

                report_lines.append("")

            # 五、符号缺失提醒
            report_lines.append("-" * 40)
            report_lines.append("五、符号缺失提醒")
            report_lines.append("-" * 40)
            report_lines.append("")

            if self.missing_symbols:
                report_lines.append("以下 so 文件缺少调试符号，调用栈无法显示具体函数名：")
                report_lines.append("")

                for so_name in sorted(self.missing_symbols.keys()):
                    offset_count = len(self.missing_symbols[so_name])
                    report_lines.append(f"  - **{so_name}** ({offset_count} 个地址待解析)")

                report_lines.append("")
                report_lines.append("**解决方案：**")
                report_lines.append("")
                report_lines.append("1. 获取带符号的 so 文件（编译时保留 debug 信息）")
                report_lines.append("2. 将带符号的 so 文件放入指定目录")
                report_lines.append("3. 使用 --symbol-dir 参数重新运行分析：")
                report_lines.append("")
                report_lines.append("   ```bash")
                report_lines.append(f"   python analyze_gpu_memory.py {self.db_path} -o report.md --symbol-dir ./symbols/")
                report_lines.append("   ```")
                report_lines.append("")
                report_lines.append("**符号文件目录结构示例：**")
                report_lines.append("")
                report_lines.append("   ```")
                report_lines.append("   symbols/")
                for so_name in sorted(self.missing_symbols.keys())[:5]:
                    report_lines.append(f"   ├── {so_name}")
                if len(self.missing_symbols) > 5:
                    report_lines.append(f"   └── ... (共 {len(self.missing_symbols)} 个)")
                report_lines.append("   ```")
                report_lines.append("")
            else:
                report_lines.append("所有调用栈符号解析正常。")
                report_lines.append("")

            # 六、GPU 内存表数据
            if gpu_memory['process_gpu'] or gpu_memory['window_gpu']:
                report_lines.append("-" * 40)
                report_lines.append("六、GPU 内存表数据")
                report_lines.append("-" * 40)
                report_lines.append("")

                if gpu_memory['process_gpu']:
                    report_lines.append("### process_gpu 表")
                    for item in gpu_memory['process_gpu'][:10]:
                        total_mb = item['total_size'] / 1024 / 1024
                        used_mb = item['used_size'] / 1024 / 1024
                        report_lines.append(f"  - {item['gpu_name']}: 总计 {total_mb:.2f} MB, 使用 {used_mb:.2f} MB")
                    report_lines.append("")

                if gpu_memory['window_gpu']:
                    report_lines.append("### window_gpu 表")
                    for item in gpu_memory['window_gpu'][:10]:
                        size_mb = item['size'] / 1024 / 1024
                        report_lines.append(f"  - {item['window']}/{item['module']}: {size_mb:.2f} MB ({item['count']} 个)")
                    report_lines.append("")

            # 七、分析建议
            report_lines.append("-" * 40)
            report_lines.append("七、分析建议")
            report_lines.append("-" * 40)
            report_lines.append("")

            # 根据分析结果给出建议
            if statistic_result['gpu_related']:
                for lib_name, data in statistic_result['gpu_related'].items():
                    if data['total_leak'] > 10 * 1024 * 1024:  # > 10MB
                        leak_mb = data['total_leak'] / 1024 / 1024
                        lib_short = os.path.basename(lib_name)
                        report_lines.append(f"- **{lib_short}** 泄漏 {leak_mb:.2f} MB，建议检查 GPU 资源释放")

            # 检查 mmap 类型的大额泄漏
            type_2_data = statistic_result['by_type'].get(2, {})
            if type_2_data.get('leak_size', 0) > 100 * 1024 * 1024:  # > 100MB
                leak_mb = type_2_data['leak_size'] / 1024 / 1024
                report_lines.append(f"- **mmap 类型**泄漏 {leak_mb:.2f} MB，可能有大块内存未 munmap")

            # 检查 WebView 相关泄漏
            webview_libs = [lib for lib in statistic_result['by_lib'].values()
                          if 'nweb' in lib['lib_name'].lower() or 'arkweb' in lib['lib_name'].lower()]
            if webview_libs:
                total_webview_leak = sum(lib['leak_size'] for lib in webview_libs)
                if total_webview_leak > 50 * 1024 * 1024:  # > 50MB
                    leak_mb = total_webview_leak / 1024 / 1024
                    report_lines.append(f"- **WebView 相关**泄漏 {leak_mb:.2f} MB，建议检查网页资源释放")

            report_lines.append("")
            report_lines.append("=" * 80)

            report = "\n".join(report_lines)

            # 保存报告
            if output_file:
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(report)
                print(f"报告已保存: {output_file}")

            return report

        finally:
            self.close()


def main():
    parser = argparse.ArgumentParser(
        description='GPU 内存分析工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 基本分析
  python analyze_gpu_memory.py gpu.db -o report.md

  # 使用带符号的 so 解析调用栈
  python analyze_gpu_memory.py gpu.db -o report.md --symbol-dir ./symbols/

符号目录结构:
  symbols/
  ├── libarkweb_engine.so
  ├── libnweb_ohos_adapter.z.so
  └── ...
        """
    )
    parser.add_argument('db_path', help='trace 数据库文件路径')
    parser.add_argument('--output', '-o', help='输出报告文件路径')
    parser.add_argument('--symbol-dir', '-s', help='带符号的 so 文件目录路径')

    args = parser.parse_args()

    analyzer = GPUAnalyzer(args.db_path, args.symbol_dir)
    report = analyzer.generate_report(args.output)

    if not args.output:
        print(report)


if __name__ == '__main__':
    main()
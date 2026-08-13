#!/usr/bin/env python3
"""
鸿蒙应用 Native Memory 增强版分析脚本

功能：
1. 分析 native_hook_statistic 表中的内存分配数据
2. 按 SO 库聚合内存分配
3. 分析调用栈
4. 检测符号缺失并提示解决方案
5. 支持符号化偏移地址（需要提供带符号的 SO 文件）
6. 区分系统 SO 和应用自有 SO
7. 生成详细的分析报告

用法:
    python3 analyze_memory_enhanced.py <db_file> [--so libxxx.so] [-o report.md] [--so-dir <目录>] [--llvm-symbolizer <路径>]
"""

import argparse
import sqlite3
import json
import sys
import os
import subprocess
import re
from dataclasses import dataclass, asdict, field
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
from datetime import datetime


TS_PATTERN = re.compile(
    r'([^:]+):\[url:([^:|]+)\|([^|]+)\|([^:|]+)\|([^|\]]*):(\d+):(\d+)\]$'
)


def normalize_library_path(path: str, symbol: str = None) -> str:
    """
    归一化库路径：处理 /proc/<pid>/ 和 .hap/.hsp 文件

    BUGFIX(E009): .hap/.hsp 文件必须返回 TS_PATTERN.group(3) 即 package 字段，
    不能返回 group(2) 即 module 字段。module 几乎都是 "entry"，取错会导致
    所有 .hap 文件的库归属显示为 "entry"，无法区分不同业务包。
    TS_PATTERN groups: (1)=func, (2)=module, (3)=package, (4)=version, (5)=file, (6)=line, (7)=col
    """
    if not path:
        return path
    
    if (path.endswith('.hap') or path.endswith('.hsp')) and symbol:
        m = TS_PATTERN.search(symbol)
        if m:
            # BUGFIX(E009): group(3) = package，不是 group(2) = module
            return m.group(3)
    
    if path.startswith('/proc/'):
        parts = path.split('/')
        if len(parts) > 2 and parts[2].isdigit():
            rest_path = '/'.join(parts[3:])
            return f'/proc/<pid>/{rest_path}'
    
    return path


def normalize_library_path_simple(path: str) -> str:
    """简化版归一化：仅处理 /proc/<pid>/ 和提取文件名"""
    if not path:
        return path
    
    if path.endswith('.hap') or path.endswith('.hsp'):
        return Path(path).name
    
    if path.startswith('/proc/'):
        parts = path.split('/')
        if len(parts) > 2 and parts[2].isdigit():
            rest_path = '/'.join(parts[3:])
            return f'/proc/<pid>/{rest_path}'
    
    return path


@dataclass
class LibraryMemoryStats:
    """SO 库内存统计"""
    library: str
    allocation_points: int
    apply_count: int
    apply_size: int
    release_count: int
    release_size: int
    net_increase: int
    is_system: bool = True  # 是否为系统库

    @property
    def apply_size_mb(self) -> float:
        return self.apply_size / (1024 * 1024)

    @property
    def net_increase_mb(self) -> float:
        return self.net_increase / (1024 * 1024)


@dataclass
class SymbolizationNeeded:
    """待符号化库信息"""
    library: str
    offset_count: int
    affected_memory: int
    priority: str
    is_system: bool = True

    @property
    def affected_memory_mb(self) -> float:
        return self.affected_memory / (1024 * 1024)


@dataclass
class HotspotFunction:
    """热点函数"""
    symbol: str
    library: str
    count: int  # 调用链数量
    apply_size: int
    depth: int
    release_size: int = 0  # 释放量
    apply_count: int = 0  # 申请次数
    release_count: int = 0  # 释放次数
    symbolized_symbol: str = ""  # 符号化后的函数名
    source_file: str = ""  # 源码文件
    source_line: int = 0  # 源码行号

    @property
    def apply_size_kb(self) -> float:
        return self.apply_size / 1024

    @property
    def net_increase(self) -> int:
        """净增量"""
        return self.apply_size - self.release_size

    @property
    def net_increase_mb(self) -> float:
        """净增量（MB）"""
        return self.net_increase / (1024 * 1024)

    @property
    def release_rate(self) -> float:
        """释放率"""
        if self.apply_size > 0:
            return self.release_size * 100.0 / self.apply_size
        return 0.0


@dataclass
class CallStack:
    """调用栈"""
    callchain_id: int
    frames: List[Dict[str, Any]]
    apply_size: int
    symbolized_frames: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class SymbolizedResult:
    """符号化结果"""
    original_offset: str
    function_name: str
    source_file: str
    source_line: int


class Symbolizer:
    """符号化器"""

    def __init__(self, so_dir: str = None, llvm_symbolizer: str = None):
        self.so_dir = Path(so_dir) if so_dir else None
        self.llvm_symbolizer = self._find_llvm_symbolizer(llvm_symbolizer)
        self._cache: Dict[str, SymbolizedResult] = {}

    def _find_llvm_symbolizer(self, specified_path: str = None) -> Optional[str]:
        """查找 llvm-symbolizer 工具"""
        if specified_path and Path(specified_path).exists():
            return specified_path

        # 常见路径
        common_paths = [
            "/Users/ext.chenkang17/workspace/command-line-tools/sdk/default/openharmony/native/llvm/bin/llvm-symbolizer",
            "/usr/local/bin/llvm-symbolizer",
            "/usr/bin/llvm-symbolizer",
        ]

        for path in common_paths:
            if Path(path).exists():
                return path

        # 尝试在 PATH 中查找
        try:
            result = subprocess.run(["which", "llvm-symbolizer"], capture_output=True, text=True)
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass

        return None

    def is_available(self) -> bool:
        """检查符号化工具是否可用"""
        return self.llvm_symbolizer is not None and self.so_dir is not None

    def find_so_file(self, library_name: str) -> Optional[Path]:
        """在 SO 目录中查找对应的符号文件"""
        if not self.so_dir:
            return None

        # 提取库名（去除路径前缀）
        lib_basename = Path(library_name).name

        # 直接匹配
        so_path = self.so_dir / lib_basename
        if so_path.exists():
            return so_path

        # 递归查找
        for so_file in self.so_dir.rglob(lib_basename):
            return so_file

        return None

    def symbolize(self, library: str, offset: str) -> Optional[SymbolizedResult]:
        """符号化偏移地址"""
        if not self.is_available():
            return None

        cache_key = f"{library}:{offset}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        # 查找 SO 文件
        so_path = self.find_so_file(library)
        if not so_path:
            return None

        # 提取偏移值
        match = re.search(r'\+0x([0-9a-fA-F]+)', offset)
        if not match:
            return None

        offset_value = match.group(1)

        try:
            result = subprocess.run(
                [self.llvm_symbolizer, "-e", str(so_path), "-f", "-C", f"0x{offset_value}"],
                capture_output=True,
                text=True,
                timeout=5
            )

            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                if lines:
                    function_name = lines[0] if lines[0] else ""
                    source_info = lines[1] if len(lines) > 1 else ""

                    # 解析源码信息
                    source_file = ""
                    source_line = 0
                    if source_info and ':' in source_info:
                        parts = source_info.rsplit(':', 1)
                        source_file = parts[0]
                        try:
                            source_line = int(parts[1].split(':')[0])
                        except (ValueError, IndexError):
                            pass

                    symbolized = SymbolizedResult(
                        original_offset=offset,
                        function_name=function_name,
                        source_file=source_file,
                        source_line=source_line
                    )
                    self._cache[cache_key] = symbolized
                    return symbolized
        except Exception:
            pass

        return None


class MemoryAnalyzer:
    """内存分析器"""

    # 系统 SO 路径前缀
    SYSTEM_PATH_PREFIXES = [
        '/system/',
        '/system/lib',
        '/system/lib64',
        '/system/bin',
        '/dev/',
    ]

    # 需要过滤的库（不统计进内存分析）
    # 注意：不过滤任何库，包括 ld-musl-aarch64.so.1（系统动态链接器）
    # 因为 dlopen、动态链接等操作是真实的内存分配，应计入全量统计
    FILTERED_LIBRARIES = []

    # 需要过滤的符号模式（统计模式的元数据）
    FILTERED_SYMBOL_PATTERNS = [
        'alloc size(',  # hiprofiler 统计模式的虚拟空间预留记录
    ]

    # ============================================
    # 内存类型定义（完整映射）
    # ============================================
    # type 0/1 来自 protobuf 官方枚举 MemoryType { MALLOC=0; MMAP=1; }
    # type 2-15 来自设备端 hiprofiler nativehook 插件扩展
    MEMORY_TYPE_INFO = {
        0: {
            'name': 'native_heap',
            'desc': 'Native 堆内存（malloc）',
            'physical': 'high',  # 立即分配物理内存
            'note': '真实堆内存，malloc/calloc/realloc 分配',
            'leak_analysis': True,  # 参与泄漏分析
        },
        1: {
            'name': 'mmap',
            'desc': '内存映射（无 sub_type）',
            'physical': 'low',  # 虚拟预留，按需 fault-in
            'note': '内存映射，无具体子类型',
            'leak_analysis': False,
        },
        2: {
            'name': 'file_page_msg',
            'desc': '文件映射消息',
            'physical': 'low',
            'note': '带 sub_type_id 的文件映射（ashmem/dmabuf/.so 等）',
            'leak_analysis': False,
            'has_sub_type': True,  # 需要按 sub_type 展开
        },
        3: {
            'name': 'memory_using_msg',
            'desc': '内存使用消息',
            'physical': 'none',
            'note': '内存使用统计信息',
            'leak_analysis': False,
        },
        4: {
            'name': 'fd',
            'desc': '文件描述符',
            'physical': 'none',
            'note': 'FD 资源追踪（socket/pipe/epoll 等）',
            'leak_analysis': False,
        },
        5: {
            'name': 'thread',
            'desc': '线程',
            'physical': 'none',
            'note': '线程资源追踪',
            'leak_analysis': False,
        },
        6: {
            'name': 'gpu_vk',
            'desc': 'GPU 资源（Vulkan）',
            'physical': 'high',
            'note': 'Vulkan GPU 内存',
            'leak_analysis': False,
        },
        7: {
            'name': 'gpu_gles',
            'desc': 'GPU 资源（OpenGL ES）',
            'physical': 'high',
            'note': 'OpenGL ES GPU 内存',
            'leak_analysis': False,
        },
        8: {
            'name': 'gpu_cl',
            'desc': 'GPU 资源（OpenCL）',
            'physical': 'high',
            'note': 'OpenCL GPU 内存',
            'leak_analysis': False,
        },
        9: {
            'name': 'so_size',
            'desc': 'SO 库大小',
            'physical': 'high',  # SO 代码段和数据段占用物理内存
            'note': 'SO 加载时 mmap 的代码段/数据段，release 语义不同（dlclose），不参与泄漏分析',
            'leak_analysis': False,
        },
        10: {
            'name': 'arkts_heap',
            'desc': 'ArkTS 堆内存',
            'physical': 'high',  # ArkTS 堆上的对象
            'note': 'RES_ARKTS_HEAP_MASK 追踪的 ArkTS 堆对象，可能与 native_heap (type 0) 部分重叠',
            'leak_analysis': False,
            'overlap_warning': 'native_heap',  # 可能与 type 0 重叠
        },
        11: {
            'name': 'js_heap',
            'desc': 'JS 堆内存',
            'physical': 'high',
            'note': 'RES_JS_HEAP_MASK 追踪的 JS 堆分配',
            'leak_analysis': False,
        },
        12: {
            'name': 'kmp_heap',
            'desc': 'KMP 堆内存',
            'physical': 'high',
            'note': 'Kotlin Multiplatform 堆分配',
            'leak_analysis': False,
        },
        13: {
            'name': 'rn_heap',
            'desc': 'React Native 堆内存',
            'physical': 'high',
            'note': 'React Native 堆分配',
            'leak_analysis': False,
        },
        14: {
            'name': 'ashmem',
            'desc': '匿名共享内存',
            'physical': 'high',  # 真实物理内存
            'note': 'Android/HarmonyOS 匿名共享内存，计入进程 PSS',
            'leak_analysis': False,
        },
        15: {
            'name': 'dma',
            'desc': 'DMA 缓冲区',
            'physical': 'high',  # GPU/多媒体管线用的物理内存
            'note': 'RES_DMABUF_MASK，GPU/显示/多媒体管线的物理内存，通过 fd 共享',
            'leak_analysis': False,
        },
    }

    # 物理内存影响等级说明
    PHYSICAL_IMPACT_DESC = {
        'high': '✅ 高 - 直接占用物理内存（计入 RSS/PSS）',
        'medium': '⚠️ 中 - 虚拟空间预留，物理页按需分配',
        'low': '⚠️ 低 - 文件映射，物理页按需 fault-in',
        'none': '— 无 - 事件追踪，不占用内存',
    }

    @staticmethod
    def _truncate_library_name(library: str, max_len: int = 60) -> str:
        """截断库名，保留路径末尾部分"""
        if not library:
            return library
        
        # 先归一化路径
        library = normalize_library_path_simple(library)
        
        if len(library) <= max_len:
            return library
        
        # 从前面截断，保留末尾部分
        truncated = library[-(max_len - 3):]
        
        # 尝试在路径分隔符处截断，使显示更清晰
        slash_pos = truncated.find('/')
        if slash_pos > 0 and slash_pos < len(truncated) - 10:
            truncated = truncated[slash_pos:]
        
        return "..." + truncated

    def __init__(self, db_path: str, symbolizer: Symbolizer = None, verbose: bool = True):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.symbolizer = symbolizer
        self.verbose = verbose

        # 创建归属临时表（提升查询性能）
        self._create_attribution_table()

    def _create_attribution_table(self):
        """创建归属临时表

        统计规则（来自 SKILL.md）：
        内存归属判定规则：找申请内存的前一帧（hook 点前一帧），归属到该帧对应的 SO。

        穿透规则（增强）：
        如果归属帧的 SO 是基础设施库（C++ 标准库或 ld-musl），则继续往上找，
        直到找到非基础设施库的 SO。
        - C++ 标准库：libc++_shared.so、libc++.so、libstdc++ 等
        - ld-musl：系统 C 库，提供 malloc/posix_memalign/mmap 等基础设施

        示例：
          depth=0 | libavutil.so | av_malloc                    ← 穿透后归属帧
          depth=1 | ld-musl-aarch64.so.1 | posix_memalign      ← 穿透（基础设施）
          depth=2 | libnative_hook.z.so | ohos_malloc_hook     ← hook 点

        过滤规则：
        - 过滤 alloc size(...) 符号（hiprofiler 统计模式元数据，非真实分配）
        - 不过滤任何库（ld-musl 等系统库的 dlopen/链接操作是真实内存分配）
        """
        cursor = self.conn.cursor()

        if self.verbose:
            print("  创建归属临时表...")

        import time
        start = time.time()

        # 删除旧表（如果存在）
        cursor.execute("DROP TABLE IF EXISTS temp_attribution")

        # 第一步：创建初始归属表
        # 识别 hook 点：优先按符号名（ohos_malloc_hook*），回退按库路径（libnative_hook）
        # 当 offline_symbolization=false 时，libnative_hook.z.so 的符号未解析，
        # 需要按库路径匹配 hook 点
        # 统计模式（statistics_interval>0）不包含 hook 基础设施帧，
        # 调用栈最内层是 operator new / malloc 本身，需要用 MAX(depth) 回退
        cursor.execute("""
            CREATE TEMP TABLE temp_attribution AS
            WITH hook_frames AS (
                -- 事件模式：找到 hook 点（ohos_malloc_hook 或 libnative_hook）
                SELECT nhf.callchain_id, MIN(nhf.depth) as hook_depth
                FROM native_hook_frame nhf
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                WHERE dd_sym.data LIKE 'ohos_malloc_hook%'
                   OR dd_file.data LIKE '%/libnative_hook.z.so'
                   OR dd_file.data LIKE '%/libnative_hook.so'
                GROUP BY nhf.callchain_id

                UNION

                -- 统计模式回退：无 hook 点时，用最内层帧（MAX depth）作为 hook 点
                SELECT nhf2.callchain_id, MAX(nhf2.depth) as hook_depth
                FROM native_hook_frame nhf2
                WHERE nhf2.callchain_id NOT IN (
                    SELECT DISTINCT callchain_id
                    FROM native_hook_frame nhf3
                    JOIN data_dict dd_sym3 ON nhf3.symbol_id = dd_sym3.id
                    JOIN data_dict dd_file3 ON nhf3.file_id = dd_file3.id
                    WHERE dd_sym3.data LIKE 'ohos_malloc_hook%'
                       OR dd_file3.data LIKE '%/libnative_hook.z.so'
                       OR dd_file3.data LIKE '%/libnative_hook.so'
                )
                GROUP BY nhf2.callchain_id
            )
            SELECT
                hf.callchain_id,
                hf.hook_depth,
                nhf.file_id as attribution_file_id,
                nhf.symbol_id as attribution_symbol_id,
                nhf.depth as attribution_depth
            FROM hook_frames hf
            JOIN native_hook_frame nhf ON hf.callchain_id = nhf.callchain_id
                AND nhf.depth = hf.hook_depth - 1
        """)

        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_attr_callchain ON temp_attribution(callchain_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_attr_file ON temp_attribution(attribution_file_id)")

        # 第二步：应用 C++ 库穿透规则
        self._apply_cpp_library_penetration(cursor)

        # 第三步：创建去重统计表（statistics_interval 导致累积数据重复）
        self._create_deduplicated_statistic_table(cursor)

        self.conn.commit()

        if self.verbose:
            count = cursor.execute("SELECT COUNT(*) FROM temp_attribution").fetchone()[0]
            print(f"  归属临时表创建完成: {count:,} 条记录, 耗时 {time.time() - start:.2f}秒")

    def _create_deduplicated_statistic_table(self, cursor):
        """创建去重统计表

        statistics_interval 配置会导致 hiprofiler 每隔 N 秒输出一次累积统计数据，
        同一个 callchain_id 在多个时间点出现，apply_size/release_size 是累积值。
        如果直接 SUM 会把中间时间点的值也加起来，导致数据膨胀。

        解决方案：对每个 (callchain_id, type) 只保留最后一个时间点（ts 最大）的记录。
        """
        cursor.execute("DROP TABLE IF EXISTS temp_statistic_latest")
        
        # 使用窗口函数按 ts 去重（rowid 顺序可能与 ts 不一致）
        cursor.execute("""
            CREATE TEMP TABLE temp_statistic_latest AS
            SELECT callchain_id, ipid, ts, type, sub_type_id, 
                   apply_count, release_count, apply_size, release_size,
                   last_lib_id, last_symbol_id
            FROM (
                SELECT *,
                       ROW_NUMBER() OVER (PARTITION BY callchain_id, type ORDER BY ts DESC) as rn
                FROM native_hook_statistic
            )
            WHERE rn = 1
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stat_latest_callchain ON temp_statistic_latest(callchain_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_stat_latest_type ON temp_statistic_latest(type)")

        # DMA is_valid 过滤：删除包含系统级操作的 DMA 调用链
        # WriteFileDescriptor: Parcel 写 FD 时产生的 DMA 分配，系统级，不归业务管
        # CloneNativeBufferHandle: Buffer clone 操作，Parcel unmarsh 时多次 clone，同一 Bitmap 可能 clone 多份
        cursor.execute("""
            DELETE FROM temp_statistic_latest
            WHERE type = 15
              AND callchain_id IN (
                  SELECT DISTINCT nhf.callchain_id
                  FROM native_hook_frame nhf
                  JOIN data_dict dd ON nhf.symbol_id = dd.id
                  WHERE dd.data LIKE '%WriteFileDescriptor%'
                     OR dd.data LIKE '%CloneNativeBufferHandle%'
              )
        """)
        deleted_dma = cursor.rowcount
        if self.verbose and deleted_dma > 0:
            print(f"  DMA is_valid 过滤: 删除 {deleted_dma} 条记录（WriteFileDescriptor/CloneNativeBufferHandle）")

        # DMA 归一化：对于包含 ExtractFromParcel 的 DMA 调用链，按未释放次数归一化
        # 原因：DMA buffer 可能被多次 clone，同一个 callchain 对应多个 buffer 实例
        # 归一化后 heap_size 表示"每个未释放 buffer 的平均大小"，便于跨 callchain 比较
        cursor.execute("""
            UPDATE temp_statistic_latest
            SET 
                apply_size = CAST(apply_size AS REAL) / (apply_count - release_count),
                release_size = CAST(release_size AS REAL) / (apply_count - release_count)
            WHERE type = 15
              AND apply_count > release_count
              AND callchain_id IN (
                  SELECT DISTINCT callchain_id
                  FROM native_hook_frame
                  WHERE symbol_id IN (
                      SELECT id FROM data_dict
                      WHERE data LIKE '%ExtractFromParcel%'
                  )
              )
        """)
        normalized_count = cursor.rowcount
        if self.verbose and normalized_count > 0:
            print(f"  DMA 归一化: {normalized_count} 条记录（ExtractFromParcel 调用链按未释放次数归一化）")

        if self.verbose:
            orig_count = cursor.execute("SELECT COUNT(*) FROM native_hook_statistic").fetchone()[0]
            dedup_count = cursor.execute("SELECT COUNT(*) FROM temp_statistic_latest").fetchone()[0]
            if orig_count > dedup_count:
                print(f"  去重统计表: {orig_count:,} → {dedup_count:,} 条记录（去重 {orig_count - dedup_count:,} 条）")

    def _get_mmap_sub_type_meaning(self, sub_type_name: str) -> str:
        name_lower = (sub_type_name or '').lower()
        if 'entry.hap' in name_lower or '.hap' in name_lower:
            return 'ArkTS GC 堆（应用主包堆空间预留）'
        if 'hvgr' in name_lower:
            return 'GPU 驱动（图形渲染管线）'
        if 'dmabuf' in name_lower or 'anon_inode' in name_lower:
            return 'DMA 缓冲区（GPU/多媒体共享内存）'
        if '.db' in name_lower:
            return '数据库文件映射'
        if '.ttf' in name_lower or '.otf' in name_lower:
            return '字体文件映射'
        if '.hsp' in name_lower:
            return 'HSP 共享包映射'
        if 'arkweb' in name_lower:
            return 'WebView 引擎堆空间'
        if name_lower == '(unnamed)' or not sub_type_name:
            return '未命名匿名映射'
        return '其他匿名映射'

    def _is_cpp_library(self, library_path: str) -> bool:
        """判断是否为 C++ 标准库"""
        if not library_path:
            return False
        cpp_patterns = [
            'libc++_shared.so',
            'libc++.so',
            'libstdc++',
            'libstdc++.so',
        ]
        lib_lower = library_path.lower()
        return any(pattern.lower() in lib_lower for pattern in cpp_patterns)

    def _is_ld_musl(self, library_path: str) -> bool:
        """判断是否为 ld-musl（系统 C 库）"""
        if not library_path:
            return False
        return 'ld-musl-aarch64.so' in library_path or 'ld-musl-arm.so' in library_path

    def _is_infrastructure_library(self, library_path: str) -> bool:
        """判断是否为基础设施库（需要穿透）

        基础设施库包括：
        1. 系统 C/C++ 标准库（ld-musl, libc++, libc-sys 等）
        2. ArkTS 运行时（libark_jsruntime.so, stub.an, stateMgmt.abc 等）
        3. NAPI 接口（libace_napi.z.so）
        4. Native hook 库（libnative_hook.z.so）
        5. 设备硬件抽象层（libdh-*.so）
        6. 多媒体库（libhmulibs.so）
        7. 动态帧分配（libdfmalloc.z.so）
        8. 系统目录下的基础库（/bin/, /lib/, /liblinux/）
        """
        if not library_path:
            return False

        # 精确匹配的基础设施库
        exact_matches = [
            # 系统 C/C++ 库
            'libc-sys.so',
            'libdfmalloc.z.so',
            'libnative_hook.z.so',
            # ArkTS 运行时
            'libark_jsruntime.so',
            'libark_jsoptimizer.so',
            'libace_napi.z.so',
            'stub.an',
            'stateMgmt.abc',
            # 设备硬件抽象
            'libdh-linux.so',
            'libdh-lnxbase.so.1.0',
            'libdh.so.0.1',
            # 多媒体库
            'libhmulibs.so.0.1',
        ]

        # 检查精确匹配
        for pattern in exact_matches:
            if pattern in library_path:
                return True

        # C++ 标准库（包括各种路径变体）
        if self._is_cpp_library(library_path):
            return True

        # ld-musl（系统 C 库）
        if self._is_ld_musl(library_path):
            return True

        # 系统目录模式匹配
        system_dir_patterns = [
            '/bin/',
            '/lib/',
            '/liblinux/',
        ]
        for pattern in system_dir_patterns:
            if library_path.startswith(pattern):
                return True

        # 特殊文件类型
        special_extensions = ['.elf', '.ko']
        for ext in special_extensions:
            if library_path.endswith(ext):
                return True

        # ArkTS 缓存文件
        if '/ark-cache/' in library_path and library_path.endswith('.an'):
            return True

        # 应用 native 库（libappnative.so）
        if 'libappnative.so' in library_path:
            return True

        return False

    def _should_penetrate(self, library_path: str) -> bool:
        """判断归属帧是否需要穿透

        需要穿透的情况：
        1. C++ 标准库（libc++_shared.so 等）- 只是内存分配的中间层
        2. ld-musl（系统 C 库）- 提供 malloc/posix_memalign/mmap 等基础设施
        3. ArkTS 运行时 - JS 执行引擎和编译器
        4. NAPI 接口 - Native API 桥接层
        5. 其他基础设施库 - 系统级服务和抽象层
        """
        return self._is_infrastructure_library(library_path)

    def _apply_cpp_library_penetration(self, cursor):
        """应用穿透规则

        如果归属帧的 SO 是 C++ 标准库或 ld-musl，继续往调用栈上方查找，
        直到找到非基础设施库的 SO。
        
        优化：使用纯 SQL 实现穿透逻辑，避免在 Python 中加载大量帧数据。
        """
        # 查找所有需要穿透的调用链
        cursor.execute("""
            SELECT
                ta.callchain_id,
                ta.hook_depth,
                ta.attribution_depth,
                dd_file.data as library_path
            FROM temp_attribution ta
            JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
        """)

        penetrate_attributions = []
        for row in cursor.fetchall():
            library_path = row['library_path'] or ''
            if self._should_penetrate(library_path):
                penetrate_attributions.append({
                    'callchain_id': row['callchain_id'],
                    'hook_depth': row['hook_depth'],
                    'current_depth': row['attribution_depth']
                })

        if not penetrate_attributions:
            return

        if self.verbose:
            print(f"  需要穿透的调用链: {len(penetrate_attributions):,} 条")

        cursor.execute("DROP TABLE IF EXISTS temp_penetrate_callchains")
        cursor.execute("""
            CREATE TEMP TABLE temp_penetrate_callchains (
                callchain_id INTEGER PRIMARY KEY,
                hook_depth INTEGER,
                current_depth INTEGER
            )
        """)
        
        batch_size = 1000
        for i in range(0, len(penetrate_attributions), batch_size):
            batch = penetrate_attributions[i:i + batch_size]
            cursor.executemany("""
                INSERT INTO temp_penetrate_callchains (callchain_id, hook_depth, current_depth)
                VALUES (?, ?, ?)
            """, [(item['callchain_id'], item['hook_depth'], item['current_depth']) for item in batch])
        
        # 使用 SQL 查找新的归属帧（向上查找第一个非基础设施库）
        # 策略：对于每个需要穿透的调用链，找到 hook_depth 之上、current_depth 之下的第一个非基础设施库帧
        cursor.execute("""
            WITH candidate_frames AS (
                SELECT 
                    pc.callchain_id,
                    nhf.depth,
                    nhf.file_id,
                    nhf.symbol_id,
                    dd_file.data as library_path,
                    ROW_NUMBER() OVER (
                        PARTITION BY pc.callchain_id 
                        ORDER BY nhf.depth DESC
                    ) as rn
                FROM temp_penetrate_callchains pc
                JOIN native_hook_frame nhf ON pc.callchain_id = nhf.callchain_id
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                WHERE nhf.depth < pc.current_depth
                  AND nhf.depth >= 0
                  AND dd_file.data NOT LIKE '%libc++_shared.so%'
                  AND dd_file.data NOT LIKE '%libc++.so%'
                  AND dd_file.data NOT LIKE '%libstdc++%'
                  AND dd_file.data NOT LIKE '%ld-musl-aarch64.so%'
                  AND dd_file.data NOT LIKE '%ld-musl-arm.so%'
                  AND dd_file.data NOT LIKE '%libc-sys.so%'
                  AND dd_file.data NOT LIKE '%libdfmalloc.z.so%'
                  AND dd_file.data NOT LIKE '%libnative_hook.z.so%'
                  AND dd_file.data NOT LIKE '%libark_jsruntime.so%'
                  AND dd_file.data NOT LIKE '%libark_jsoptimizer.so%'
                  AND dd_file.data NOT LIKE '%libace_napi.z.so%'
                  AND dd_file.data NOT LIKE '%stub.an%'
                  AND dd_file.data NOT LIKE '%stateMgmt.abc%'
                  AND dd_file.data NOT LIKE '%libdh-linux.so%'
                  AND dd_file.data NOT LIKE '%libdh-lnxbase.so%'
                  AND dd_file.data NOT LIKE '%libdh.so%'
                  AND dd_file.data NOT LIKE '%libhmulibs.so%'
                  AND dd_file.data NOT LIKE '/bin/%'
                  AND dd_file.data NOT LIKE '/lib/%'
                  AND dd_file.data NOT LIKE '/liblinux/%'
                  AND dd_file.data NOT LIKE '%.elf'
                  AND dd_file.data NOT LIKE '%.ko'
                  AND dd_file.data NOT LIKE '%/ark-cache/%.an'
                  AND dd_file.data NOT LIKE '%libappnative.so%'
            )
            SELECT callchain_id, depth, file_id, symbol_id
            FROM candidate_frames
            WHERE rn = 1
        """)
        
        # 批量更新归属表
        updates = cursor.fetchall()
        if updates and self.verbose:
            print(f"    找到 {len(updates):,} 条新的归属帧")
        
        for row in updates:
            cursor.execute("""
                UPDATE temp_attribution
                SET attribution_file_id = ?,
                    attribution_symbol_id = ?,
                    attribution_depth = ?
                WHERE callchain_id = ?
            """, (row['file_id'], row['symbol_id'], row['depth'], row['callchain_id']))
        
        # Fallback: 对于仍然无法找到非基础设施库的调用链，使用最浅的帧（depth=0）
        # 这些调用链的调用栈中只有基础设施库
        updated_callchain_ids = [row['callchain_id'] for row in updates]
        if updated_callchain_ids:
            # 分批删除已更新的调用链
            batch_size = 900
            for i in range(0, len(updated_callchain_ids), batch_size):
                batch_ids = updated_callchain_ids[i:i + batch_size]
                placeholders = ','.join('?' * len(batch_ids))
                cursor.execute(f"""
                    DELETE FROM temp_penetrate_callchains
                    WHERE callchain_id IN ({placeholders})
                """, batch_ids)
        
        # 检查是否还有未更新的调用链
        cursor.execute("SELECT COUNT(*) as count FROM temp_penetrate_callchains")
        remaining_count = cursor.fetchone()['count']
        
        if remaining_count > 0 and self.verbose:
            print(f"    {remaining_count:,} 条调用链无法穿透（调用栈中只有基础设施库），使用 depth=0 的帧")
        
        if remaining_count > 0:
            # 对于这些调用链，使用 depth=0 的帧作为归属帧
            cursor.execute("""
                SELECT 
                    pc.callchain_id,
                    nhf.depth,
                    nhf.file_id,
                    nhf.symbol_id
                FROM temp_penetrate_callchains pc
                JOIN native_hook_frame nhf ON pc.callchain_id = nhf.callchain_id
                WHERE nhf.depth = 0
            """)
            
            fallback_updates = cursor.fetchall()
            if fallback_updates and self.verbose:
                print(f"    为 {len(fallback_updates):,} 条调用链设置 depth=0 的归属帧")
            
            for row in fallback_updates:
                cursor.execute("""
                    UPDATE temp_attribution
                    SET attribution_file_id = ?,
                        attribution_symbol_id = ?,
                        attribution_depth = ?
                    WHERE callchain_id = ?
                """, (row['file_id'], row['symbol_id'], row['depth'], row['callchain_id']))
        
        cursor.execute("DROP TABLE IF EXISTS temp_penetrate_callchains")

    def close(self):
        self.conn.close()

    def is_system_library(self, library_path: str) -> bool:
        """判断是否为系统库"""
        for prefix in self.SYSTEM_PATH_PREFIXES:
            if library_path.startswith(prefix):
                return True
        return False

    def is_filtered_library(self, library_path: str) -> bool:
        """判断是否需要过滤的库（不统计）"""
        for filtered in self.FILTERED_LIBRARIES:
            if filtered in library_path:
                return True
        return False

    def is_filtered_symbol(self, symbol: str) -> bool:
        """判断是否需要过滤的符号（统计模式元数据）"""
        if not symbol:
            return False
        for pattern in self.FILTERED_SYMBOL_PATTERNS:
            if pattern in symbol:
                return True
        return False

    def get_basic_stats(self, memory_type: int = None) -> Dict[str, Any]:
        """获取基本统计信息（使用归属临时表）
        
        Args:
            memory_type: 内存类型过滤（None=全部，0=仅 native_heap）
        """
        cursor = self.conn.cursor()
        stats = {}

        # 检查表是否存在
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        stats['tables'] = tables

        # Native hook statistic 统计
        if 'native_hook_statistic' in tables:
            cursor.execute("SELECT COUNT(*) as cnt FROM temp_statistic_latest")
            stats['statistic_count'] = cursor.fetchone()['cnt']

            # 使用归属临时表进行统计，应用过滤规则
            type_clause = "AND nhs.type = ?" if memory_type is not None else ""
            type_params = (memory_type,) if memory_type is not None else ()
            
            cursor.execute(f"""
                SELECT
                    SUM(nhs.apply_count) as total_apply_count,
                    SUM(nhs.apply_size) as total_apply_size,
                    SUM(nhs.release_count) as total_release_count,
                    SUM(nhs.release_size) as total_release_size
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                LEFT JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
                WHERE (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
            """, type_params)
            row = cursor.fetchone()
            stats['total_apply_count'] = row['total_apply_count'] or 0
            stats['total_apply_size'] = row['total_apply_size'] or 0
            stats['total_release_count'] = row['total_release_count'] or 0
            stats['total_release_size'] = row['total_release_size'] or 0
            stats['net_increase'] = stats['total_apply_size'] - stats['total_release_size']

        # Native hook 统计（非统计模式）
        if 'native_hook' in tables:
            cursor.execute("SELECT COUNT(*) as cnt FROM native_hook")
            stats['native_hook_count'] = cursor.fetchone()['cnt']

        # Frame 统计
        if 'native_hook_frame' in tables:
            cursor.execute("SELECT COUNT(*) as cnt FROM native_hook_frame")
            stats['frame_count'] = cursor.fetchone()['cnt']

        return stats

    def get_process_info(self) -> Dict[str, Any]:
        """获取进程信息"""
        cursor = self.conn.cursor()
        info = {}

        if 'process' in self.get_basic_stats()['tables']:
            cursor.execute("SELECT * FROM process LIMIT 1")
            row = cursor.fetchone()
            if row:
                info = dict(row)

        return info

    def get_memory_type_distribution(self) -> List[Dict]:
        """获取内存类型分布（直接查询 native_hook_statistic，不依赖归属表）"""
        cursor = self.conn.cursor()

        query = """
            SELECT
                nhs.type,
                COUNT(*) as count,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release
            FROM temp_statistic_latest nhs
            LEFT JOIN data_dict dd_sym ON nhs.last_symbol_id = dd_sym.id
            WHERE (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
            GROUP BY nhs.type
            ORDER BY total_apply DESC
        """
        cursor.execute(query)

        results = []
        for row in cursor.fetchall():
            type_id = row['type']
            info = self.MEMORY_TYPE_INFO.get(type_id, {
                'name': f'unknown({type_id})',
                'desc': '未知类型（需查阅 trace_streamer 源码确认）',
                'physical': 'unknown',
                'note': '',
                'leak_analysis': False,
            })
            net_increase = (row['total_apply'] or 0) - (row['total_release'] or 0)
            results.append({
                'type': info['name'],
                'type_id': type_id,
                'desc': info['desc'],
                'physical': info['physical'],
                'note': info['note'],
                'leak_analysis': info.get('leak_analysis', False),
                'overlap_warning': info.get('overlap_warning'),
                'count': row['count'],
                'total_apply': row['total_apply'] or 0,
                'total_release': row['total_release'] or 0,
                'net_increase': net_increase,
                'total_apply_mb': (row['total_apply'] or 0) / (1024 * 1024),
                'net_increase_mb': net_increase / (1024 * 1024)
            })

        return results

    def get_mmap_anonymous_breakdown(self) -> List[Dict]:
        """按 sub_type 细分 mmap(anonymous) (type=2) 的内存分布"""
        cursor = self.conn.cursor()

        query = """
            SELECT
                dd_sub.data as sub_type_name,
                nhs.sub_type_id,
                COUNT(*) as count,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release
            FROM temp_statistic_latest nhs
            LEFT JOIN data_dict dd_sub ON nhs.sub_type_id = dd_sub.id
            WHERE nhs.type = 2
            GROUP BY nhs.sub_type_id
            ORDER BY total_apply DESC
            LIMIT 20
        """
        cursor.execute(query)

        results = []
        for row in cursor.fetchall():
            sub_name = row['sub_type_name'] or '(unnamed)'
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            results.append({
                'sub_type_name': sub_name,
                'sub_type_id': row['sub_type_id'],
                'count': row['count'],
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'total_apply_mb': total_apply / (1024 * 1024),
                'net_increase_mb': (total_apply - total_release) / (1024 * 1024),
            })

        return results

    def get_library_memory_stats_by_type(self, memory_type: int = 0, library_filter: str = None, limit: int = 20) -> List[LibraryMemoryStats]:
        """获取 SO 库内存统计（按内存类型分类）

        Args:
            memory_type: 内存类型（0=malloc, 1=mmap(file), 2=mmap(anonymous)）
            library_filter: SO 库过滤
            limit: 返回数量限制
        """
        cursor = self.conn.cursor()

        if library_filter:
            query = """
                WITH target_ids AS (
                    SELECT id FROM data_dict
                    WHERE data LIKE ?
                    AND data NOT LIKE '%+0x%'
                )
                SELECT
                    dd.data as library,
                    COUNT(DISTINCT nhs.callchain_id) as allocation_points,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.apply_size) as apply_size,
                    SUM(nhs.release_count) as release_count,
                    SUM(nhs.release_size) as release_size
                FROM temp_statistic_latest nhs
                JOIN temp_attribution ta ON nhs.callchain_id = ta.callchain_id
                JOIN data_dict dd ON ta.attribution_file_id = dd.id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE ta.attribution_file_id IN (SELECT id FROM target_ids)
                AND nhs.type = ?
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                GROUP BY dd.data
                ORDER BY apply_size DESC
            """
            cursor.execute(query, (f'%{library_filter}%', memory_type))
        else:
            query = """
                SELECT
                    dd.data as library,
                    COUNT(DISTINCT nhs.callchain_id) as allocation_points,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.apply_size) as apply_size,
                    SUM(nhs.release_count) as release_count,
                    SUM(nhs.release_size) as release_size
                FROM temp_statistic_latest nhs
                JOIN temp_attribution ta ON nhs.callchain_id = ta.callchain_id
                JOIN data_dict dd ON ta.attribution_file_id = dd.id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE nhs.type = ?
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                GROUP BY dd.data
                ORDER BY apply_size DESC
                LIMIT ?
            """
            cursor.execute(query, (memory_type, limit))

        results = []
        for row in cursor.fetchall():
            apply_size = row['apply_size'] or 0
            release_size = row['release_size'] or 0
            library = row['library']
            results.append(LibraryMemoryStats(
                library=library,
                allocation_points=row['allocation_points'] or 0,
                apply_count=row['apply_count'] or 0,
                apply_size=apply_size,
                release_count=row['release_count'] or 0,
                release_size=release_size,
                net_increase=apply_size - release_size,
                is_system=self.is_system_library(library)
            ))

        return results

    def get_library_memory_stats(self, library_filter: str = None, limit: int = 20, 
                                  memory_types: List[int] = None) -> List[LibraryMemoryStats]:
        """获取 SO 库内存统计（过滤统计模式元数据）
        
        Args:
            library_filter: SO 库过滤
            limit: 返回数量限制
            memory_types: 要包含的内存类型列表，默认为 [0, 10, 11, 12, 13, 14, 15]
                         （堆内存类型，具有 malloc/free 语义）
                         排除: 1(mmap), 2(file_page_msg), 3(memory_using_msg), 
                               4(fd), 5(thread), 6-8(gpu), 9(so_size)
                         这些类型的 apply/release 语义与堆内存不同，混合统计会产生误导
        """
        if memory_types is None:
            # 默认只包含堆内存类型（具有 malloc/free 语义）
            memory_types = [0, 10, 11, 12, 13, 14, 15]
        
        cursor = self.conn.cursor()
        
        type_filter = ','.join(str(t) for t in memory_types)

        if library_filter:
            query = f"""
                WITH target_ids AS (
                    SELECT id FROM data_dict
                    WHERE data LIKE ?
                    AND data NOT LIKE '%+0x%'
                )
                SELECT
                    dd.data as library,
                    COUNT(DISTINCT nhs.callchain_id) as allocation_points,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.apply_size) as apply_size,
                    SUM(nhs.release_count) as release_count,
                    SUM(nhs.release_size) as release_size
                FROM temp_statistic_latest nhs
                JOIN temp_attribution ta ON nhs.callchain_id = ta.callchain_id
                JOIN data_dict dd ON ta.attribution_file_id = dd.id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE ta.attribution_file_id IN (SELECT id FROM target_ids)
                AND nhs.type IN ({type_filter})
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                GROUP BY dd.data
                ORDER BY apply_size DESC
            """
            cursor.execute(query, (f'%{library_filter}%',))
        else:
            query = f"""
                SELECT
                    dd.data as library,
                    COUNT(DISTINCT nhs.callchain_id) as allocation_points,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.apply_size) as apply_size,
                    SUM(nhs.release_count) as release_count,
                    SUM(nhs.release_size) as release_size
                FROM temp_statistic_latest nhs
                JOIN temp_attribution ta ON nhs.callchain_id = ta.callchain_id
                JOIN data_dict dd ON ta.attribution_file_id = dd.id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE nhs.type IN ({type_filter})
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                GROUP BY dd.data
                ORDER BY apply_size DESC
                LIMIT ?
            """
            cursor.execute(query, (limit,))

        results = []
        for row in cursor.fetchall():
            apply_size = row['apply_size'] or 0
            release_size = row['release_size'] or 0
            library = row['library']
            results.append(LibraryMemoryStats(
                library=library,
                allocation_points=row['allocation_points'] or 0,
                apply_count=row['apply_count'] or 0,
                apply_size=apply_size,
                release_count=row['release_count'] or 0,
                release_size=release_size,
                net_increase=apply_size - release_size,
                is_system=self.is_system_library(library)
            ))

        return results

    def get_unsymbolized_libraries(self, limit: int = 20) -> List[SymbolizationNeeded]:
        """获取待符号化的库列表"""
        cursor = self.conn.cursor()

        query = """
            SELECT
                REPLACE(SUBSTR(dd_sym.data, 1, INSTR(dd_sym.data, '+') - 1), '(', '') as library,
                COUNT(DISTINCT dd_sym.data) as offset_count,
                SUM(nhs.apply_size) as affected_memory
            FROM temp_attribution ta
            JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
            JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
            WHERE dd_sym.data LIKE '%+0x%'
            AND dd_sym.data NOT LIKE 'alloc size(%'
            GROUP BY library
            ORDER BY affected_memory DESC
            LIMIT ?
        """
        cursor.execute(query, (limit,))

        results = []
        for row in cursor.fetchall():
            affected_memory = row['affected_memory'] or 0
            library = row['library']

            # 根据影响内存量判断优先级
            if affected_memory > 10 * 1024 * 1024:
                priority = '高'
            elif affected_memory > 1 * 1024 * 1024:
                priority = '中'
            else:
                priority = '低'

            results.append(SymbolizationNeeded(
                library=library,
                offset_count=row['offset_count'],
                affected_memory=affected_memory,
                priority=priority,
                is_system=self.is_system_library(library)
            ))

        return results

    def get_hotspot_functions(self, library_filter: str = None, limit: int = 20) -> List[HotspotFunction]:
        """获取热点函数（去重后，包含净增量，过滤统计模式元数据）

        优化：先在 SQL 中按 (symbol, library) 聚合，减少传入 Python 的数据量，
        然后再做符号化和函数名清理，最后按清理后的函数名再次聚合。
        """
        cursor = self.conn.cursor()

        # 在 SQL 中按 (attribution_symbol_id, attribution_file_id) 聚合
        if library_filter:
            query = """
                SELECT
                    ta.attribution_symbol_id,
                    ta.attribution_file_id,
                    dd_sym.data as symbol,
                    dd_file.data as library,
                    SUM(nhs.apply_size) as apply_size,
                    SUM(nhs.release_size) as release_size,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.release_count) as release_count,
                    COUNT(*) as callchain_count
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
                WHERE dd_file.data LIKE ?
                AND dd_file.data NOT LIKE '%+0x%'
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                GROUP BY ta.attribution_symbol_id, ta.attribution_file_id
                ORDER BY SUM(nhs.apply_size) DESC
            """
            cursor.execute(query, (f'%{library_filter}%',))
        else:
            query = """
                SELECT
                    ta.attribution_symbol_id,
                    ta.attribution_file_id,
                    dd_sym.data as symbol,
                    dd_file.data as library,
                    SUM(nhs.apply_size) as apply_size,
                    SUM(nhs.release_size) as release_size,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.release_count) as release_count,
                    COUNT(*) as callchain_count
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
                WHERE (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                GROUP BY ta.attribution_symbol_id, ta.attribution_file_id
                ORDER BY SUM(nhs.apply_size) DESC
            """
            cursor.execute(query)

        # 在 Python 中做符号化和函数名清理，然后按清理后的函数名再次聚合
        func_stats = {}
        for row in cursor.fetchall():
            symbol = row['symbol'] or '<unknown>'
            library = row['library'] or '<unknown>'

            # 符号化
            symbolized = symbol
            if self.symbolizer and '+0x' in symbol:
                sym_result = self.symbolizer.symbolize(library, symbol)
                if sym_result and sym_result.function_name:
                    symbolized = sym_result.function_name

            # 清理函数名
            func_name = symbolized
            if func_name and func_name != '??':
                if func_name.startswith('kfun:'):
                    func_name = func_name[5:]
                if '#' in func_name:
                    parts = func_name.split('#')
                    if len(parts) > 1:
                        func_name = parts[-1]
                if '__at__' in func_name:
                    func_name = func_name.split('__at__')[0]
                if '{' in func_name:
                    func_name = func_name.split('{')[0]
                if '(' in func_name:
                    func_name = func_name.split('(')[0]
                func_name = func_name.strip()[:100]
            else:
                # 应用路径归一化，并组合库名和符号
                normalized_lib = normalize_library_path_simple(library)
                normalized_sym = normalize_library_path_simple(symbol)
                func_name = f"{normalized_lib}:{normalized_sym}"

            # 按清理后的函数名聚合
            if func_name in func_stats:
                func_stats[func_name]['apply_size'] += row['apply_size'] or 0
                func_stats[func_name]['release_size'] += row['release_size'] or 0
                func_stats[func_name]['apply_count'] += row['apply_count'] or 0
                func_stats[func_name]['release_count'] += row['release_count'] or 0
                func_stats[func_name]['callchain_count'] += row['callchain_count']
            else:
                func_stats[func_name] = {
                    'symbol': symbol,
                    'library': library,
                    'apply_size': row['apply_size'] or 0,
                    'release_size': row['release_size'] or 0,
                    'apply_count': row['apply_count'] or 0,
                    'release_count': row['release_count'] or 0,
                    'callchain_count': row['callchain_count'],
                    'symbolized': symbolized,
                }

        # 转换为 HotspotFunction 列表
        results = []
        for func_name, stats in func_stats.items():
            hf = HotspotFunction(
                symbol=func_name,
                library=stats['library'],
                count=stats['callchain_count'],
                apply_size=stats['apply_size'],
                depth=0,
                release_size=stats['release_size'],
                apply_count=stats.get('apply_count', 0),
                release_count=stats.get('release_count', 0),
                symbolized_symbol=stats['symbolized'],
            )
            results.append(hf)

        # 按净增量排序
        results.sort(key=lambda x: x.net_increase, reverse=True)
        return results[:limit]

    def get_non_system_libraries(self, exclude_entry_hap: bool = True, memory_type: int = None) -> List[LibraryMemoryStats]:
        """获取非系统库（应用自有库）的内存统计（过滤统计模式元数据）

        Args:
            exclude_entry_hap: 是否排除 entry.hap（因为单独分析）
            memory_type: 内存类型过滤（None=全部，0=仅 native_heap）
        """
        cursor = self.conn.cursor()

        type_clause = "AND nhs.type = ?" if memory_type is not None else ""
        type_params = (memory_type,) if memory_type is not None else ()

        query = f"""
            SELECT
                dd.data as library,
                COUNT(DISTINCT nhs.callchain_id) as allocation_points,
                SUM(nhs.apply_count) as apply_count,
                SUM(nhs.apply_size) as apply_size,
                SUM(nhs.release_count) as release_count,
                SUM(nhs.release_size) as release_size
            FROM temp_statistic_latest nhs
            JOIN temp_attribution ta ON nhs.callchain_id = ta.callchain_id
            JOIN data_dict dd ON ta.attribution_file_id = dd.id
            LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            WHERE dd.data NOT LIKE '/system/%'
            AND dd.data NOT LIKE '/dev/%'
            AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
            {type_clause}
        """
        if exclude_entry_hap:
            query += "\n            AND dd.data NOT LIKE '%entry.hap%'"

        query += """
            GROUP BY dd.data
            ORDER BY apply_size DESC
        """
        cursor.execute(query, type_params)

        results = []
        for row in cursor.fetchall():
            apply_size = row['apply_size'] or 0
            release_size = row['release_size'] or 0
            results.append(LibraryMemoryStats(
                library=row['library'],
                allocation_points=row['allocation_points'] or 0,
                apply_count=row['apply_count'] or 0,
                apply_size=apply_size,
                release_count=row['release_count'] or 0,
                release_size=release_size,
                net_increase=apply_size - release_size,
                is_system=False
            ))

        return results

    def get_entry_hap_dedup_by_type(self) -> List[Dict]:
        """entry.hap 去重统计，按内存类型分列（链级去重）"""
        cursor = self.conn.cursor()

        query = """
            SELECT
                nhs.type,
                COUNT(DISTINCT nhs.callchain_id) as chains,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release
            FROM temp_statistic_latest nhs
            WHERE nhs.callchain_id IN (
                SELECT DISTINCT nhf.callchain_id
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                WHERE dd.data LIKE '%entry.hap%'
            )
            GROUP BY nhs.type
            ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
        """
        cursor.execute(query)

        results = []
        for row in cursor.fetchall():
            type_id = row['type']
            info = self.MEMORY_TYPE_INFO.get(type_id, {
                'name': f'unknown({type_id})',
                'desc': '未知类型',
            })
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            results.append({
                'type_id': type_id,
                'type_name': info['name'],
                'type_desc': info['desc'],
                'chains': row['chains'] or 0,
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
            })

        return results

    def get_entry_hap_dedup_total(self) -> Dict[str, Any]:
        """entry.hap 去重总量（全类型，链级去重）"""
        by_type = self.get_entry_hap_dedup_by_type()

        total_apply = sum(t['total_apply'] for t in by_type)
        total_release = sum(t['total_release'] for t in by_type)
        chains = max((t['chains'] for t in by_type), default=0)

        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(DISTINCT callchain_id) as total FROM temp_statistic_latest")
        total_chains = cursor.fetchone()['total']

        return {
            'chains': chains,
            'total_chains': total_chains,
            'chain_ratio': (chains * 100.0 / total_chains) if total_chains > 0 else 0,
            'total_apply': total_apply,
            'total_release': total_release,
            'net_increase': total_apply - total_release,
            'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
            'by_type': by_type,
        }

    def get_entry_hap_attribution_distribution(self, limit: int = 10) -> List[Dict]:
        """entry.hap 调用链的实际分配者分布（归属帧聚合）

        回答：entry.hap 触发的内存，最终是谁在执行分配？
        """
        cursor = self.conn.cursor()

        query = """
            WITH entry_chains AS (
                SELECT DISTINCT nhf.callchain_id
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                WHERE dd.data LIKE '%entry.hap%'
            )
            SELECT
                dd.data as attr_file,
                COUNT(DISTINCT ta.callchain_id) as chain_count,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release
            FROM temp_attribution ta
            JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
            JOIN data_dict dd ON ta.attribution_file_id = dd.id
            LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            WHERE ta.callchain_id IN (SELECT callchain_id FROM entry_chains)
            AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
            GROUP BY dd.data
            ORDER BY chain_count DESC
            LIMIT ?
        """
        cursor.execute(query, (limit,))

        results = []
        total_chains = 0
        for row in cursor.fetchall():
            total_chains += (row['chain_count'] or 0)

        cursor.execute(query, (limit,))
        for row in cursor.fetchall():
            chain_count = row['chain_count'] or 0
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            results.append({
                'attr_file': row['attr_file'],
                'chain_count': chain_count,
                'chain_ratio': (chain_count * 100.0 / total_chains) if total_chains > 0 else 0,
                'total_apply': total_apply,
                'net_increase': total_apply - total_release,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
            })

        return results

    def get_entry_hap_entry_function_clusters(self, limit: int = 20) -> List[Dict]:
        """按 ArkTS 入口函数聚类（depth=0 的 entry.hap 帧）

        回答：哪些业务入口触发了最多的内存分配？优化哪个入口收益最大？
        """
        cursor = self.conn.cursor()

        query = """
            WITH entry_at_depth0 AS (
                SELECT
                    nhf.callchain_id,
                    dd_sym.data as symbol
                FROM native_hook_frame nhf
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd_file.data LIKE '%entry.hap%'
                AND nhf.depth = 0
            ),
            entry_funcs AS (
                SELECT
                    callchain_id,
                    CASE
                        WHEN INSTR(symbol, ':') > 0
                        THEN SUBSTR(symbol, 1, INSTR(symbol, ':') - 1)
                        ELSE symbol
                    END as entry_func,
                    symbol as full_symbol
                FROM entry_at_depth0
            )
            SELECT
                ef.entry_func,
                MAX(ef.full_symbol) as sample_symbol,
                COUNT(DISTINCT nhs.callchain_id) as chain_count,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release,
                SUM(nhs.apply_count) as total_apply_count
            FROM entry_funcs ef
            JOIN temp_statistic_latest nhs ON ef.callchain_id = nhs.callchain_id
            GROUP BY ef.entry_func
            ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
            LIMIT ?
        """
        cursor.execute(query, (limit,))

        results = []
        for row in cursor.fetchall():
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            full_symbol = row['sample_symbol'] or ''

            source_info = ''
            if '[url:' in full_symbol:
                url_part = full_symbol.split('[url:')[1] if '[url:' in full_symbol else ''
                url_part = url_part.rstrip(']')
                if '|' in url_part:
                    parts = url_part.split('|')
                    if len(parts) >= 4:
                        source_info = f"{parts[1]}|{parts[3]}"
                    elif len(parts) >= 2:
                        source_info = parts[1]

            results.append({
                'entry_func': row['entry_func'],
                'source_info': source_info,
                'chain_count': row['chain_count'] or 0,
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
            })

        return results

    def get_entry_hap_entry_func_attribution(self, entry_func: str, limit: int = 5) -> List[Dict]:
        """获取指定入口函数的实际分配者分布"""
        cursor = self.conn.cursor()

        query = """
            WITH target_chains AS (
                SELECT DISTINCT nhf.callchain_id
                FROM native_hook_frame nhf
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd_file.data LIKE '%entry.hap%'
                AND nhf.depth = 0
                AND (
                    dd_sym.data LIKE ? || ':%'
                    OR dd_sym.data = ?
                )
            )
            SELECT
                dd.data as attr_file,
                COUNT(DISTINCT ta.callchain_id) as chain_count,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release
            FROM temp_attribution ta
            JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
            JOIN data_dict dd ON ta.attribution_file_id = dd.id
            LEFT JOIN data_dict dd_sym2 ON ta.attribution_symbol_id = dd_sym2.id
            WHERE ta.callchain_id IN (SELECT callchain_id FROM target_chains)
            AND (dd_sym2.data IS NULL OR dd_sym2.data NOT LIKE 'alloc size(%')
            GROUP BY dd.data
            ORDER BY chain_count DESC
            LIMIT ?
        """
        cursor.execute(query, (entry_func, entry_func, limit))

        results = []
        for row in cursor.fetchall():
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            results.append({
                'attr_file': row['attr_file'],
                'chain_count': row['chain_count'] or 0,
                'total_apply': total_apply,
                'net_increase': total_apply - total_release,
            })

        return results

    def get_entry_func_top_callchain(self, entry_func: str) -> Optional[Dict]:
        """获取指定入口函数中净增量最大的调用链"""
        cursor = self.conn.cursor()

        query = """
            WITH target_chains AS (
                SELECT DISTINCT nhf.callchain_id
                FROM native_hook_frame nhf
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd_file.data LIKE '%entry.hap%'
                AND nhf.depth = 0
                AND (
                    dd_sym.data LIKE ? || ':%'
                    OR dd_sym.data = ?
                )
            )
            SELECT
                nhs.callchain_id,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release
            FROM temp_statistic_latest nhs
            WHERE nhs.callchain_id IN (SELECT callchain_id FROM target_chains)
            GROUP BY nhs.callchain_id
            ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
            LIMIT 1
        """
        cursor.execute(query, (entry_func, entry_func))
        row = cursor.fetchone()
        if not row:
            return None

        callchain_id = row['callchain_id']
        total_apply = row['total_apply'] or 0
        total_release = row['total_release'] or 0
        frames = self.get_callchain_with_offsets(callchain_id)

        return {
            'callchain_id': callchain_id,
            'total_apply': total_apply,
            'total_release': total_release,
            'net_increase': total_apply - total_release,
            'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
            'frames': frames,
        }

    def get_entry_func_callchain_variants(self, entry_func: str, limit: int = 10) -> List[Dict]:
        """获取指定入口函数下的不同 ArkTS 调用链变体"""
        cursor = self.conn.cursor()

        query = """
            WITH target_chains AS (
                SELECT DISTINCT nhf.callchain_id
                FROM native_hook_frame nhf
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd_file.data LIKE '%entry.hap%'
                AND nhf.depth = 0
                AND (
                    dd_sym.data LIKE ? || ':%'
                    OR dd_sym.data = ?
                )
            ),
            arkts_frames AS (
                SELECT nhf.callchain_id, nhf.depth,
                       CASE WHEN INSTR(dd_sym.data, ':') > 0
                            THEN SUBSTR(dd_sym.data, 1, INSTR(dd_sym.data, ':') - 1)
                            ELSE dd_sym.data END as func_name
                FROM native_hook_frame nhf
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE nhf.callchain_id IN (SELECT callchain_id FROM target_chains)
                AND dd_file.data LIKE '%entry.hap%'
            ),
            chain_sigs AS (
                SELECT callchain_id,
                       GROUP_CONCAT(func_name, ' → ') as signature
                FROM arkts_frames
                GROUP BY callchain_id
            ),
            sig_stats AS (
                SELECT cs.signature,
                       COUNT(DISTINCT cs.callchain_id) as variant_chains,
                       SUM(nhs.apply_size) as total_apply,
                       SUM(nhs.release_size) as total_release
                FROM chain_sigs cs
                JOIN temp_statistic_latest nhs ON cs.callchain_id = nhs.callchain_id
                GROUP BY cs.signature
                ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
                LIMIT ?
            )
            SELECT * FROM sig_stats
        """
        cursor.execute(query, (entry_func, entry_func, limit))

        results = []
        for row in cursor.fetchall():
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            results.append({
                'signature': row['signature'] or '',
                'variant_chains': row['variant_chains'] or 0,
                'total_apply': total_apply,
                'net_increase': total_apply - total_release,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
            })

        return results

    def get_offset_symbolization_map(self, library: str) -> Dict[str, Tuple[str, str]]:
        """获取指定库的偏移地址符号化映射"""
        cursor = self.conn.cursor()

        query = """
            SELECT DISTINCT
                dd_sym.data as offset,
                SUM(nhs.apply_size) as total_size
            FROM temp_attribution ta
            JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
            JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
            WHERE dd_file.data LIKE ?
            AND dd_sym.data LIKE '%+0x%'
            GROUP BY dd_sym.data
            ORDER BY total_size DESC
            LIMIT 50
        """
        cursor.execute(query, (f'%{library}%',))

        results = {}
        for row in cursor.fetchall():
            offset = row['offset']
            if self.symbolizer:
                sym_result = self.symbolizer.symbolize(library, offset)
                if sym_result:
                    results[offset] = (sym_result.function_name, sym_result.source_file)

        return results

    def get_net_increase_stats(self, library_filter: str = None, memory_type: int = None) -> Dict[str, Any]:
        """获取净增量统计（使用归属临时表）

        Args:
            library_filter: SO 库过滤
            memory_type: 内存类型过滤（None=全部，0=仅 malloc）
        """
        cursor = self.conn.cursor()

        type_clause = "AND nhs.type = ?" if memory_type is not None else ""
        type_params = (memory_type,) if memory_type is not None else ()

        if library_filter:
            query = f"""
                WITH target_ids AS (
                    SELECT id FROM data_dict
                    WHERE data LIKE ?
                    AND data NOT LIKE '%+0x%'
                )
                SELECT
                    SUM(nhs.apply_size) as total_apply,
                    SUM(nhs.release_size) as total_release
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE ta.attribution_file_id IN (SELECT id FROM target_ids)
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
            """
            cursor.execute(query, (f'%{library_filter}%',) + type_params)
        else:
            query = f"""
                SELECT
                    SUM(nhs.apply_size) as total_apply,
                    SUM(nhs.release_size) as total_release
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                LEFT JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
                WHERE (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
            """
            cursor.execute(query, type_params)

        row = cursor.fetchone()
        total_apply = row['total_apply'] or 0
        total_release = row['total_release'] or 0

        return {
            'total_apply': total_apply,
            'total_release': total_release,
            'net_increase': total_apply - total_release,
            'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0
        }

    def get_net_increase_by_callchain(self, library_filter: str = None, limit: int = 15, memory_type: int = None) -> List[Dict]:
        """按调用链获取净增量排行（使用归属临时表）"""
        cursor = self.conn.cursor()

        type_clause = "AND nhs.type = ?" if memory_type is not None else ""
        type_params = (memory_type,) if memory_type is not None else ()

        if library_filter:
            query = f"""
                WITH target_ids AS (
                    SELECT id FROM data_dict
                    WHERE data LIKE ?
                    AND data NOT LIKE '%+0x%'
                )
                SELECT
                    ta.callchain_id,
                    SUM(nhs.apply_size) as total_apply,
                    SUM(nhs.release_size) as total_release,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.release_count) as release_count
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE ta.attribution_file_id IN (SELECT id FROM target_ids)
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
                GROUP BY ta.callchain_id
                ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
                LIMIT ?
            """
            cursor.execute(query, (f'%{library_filter}%',) + type_params + (limit,))
        else:
            query = f"""
                SELECT
                    ta.callchain_id,
                    SUM(nhs.apply_size) as total_apply,
                    SUM(nhs.release_size) as total_release,
                    SUM(nhs.apply_count) as apply_count,
                    SUM(nhs.release_count) as release_count
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                LEFT JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
                WHERE (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
                GROUP BY ta.callchain_id
                ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
                LIMIT ?
            """
            cursor.execute(query, type_params + (limit,))

        results = []
        for row in cursor.fetchall():
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            results.append({
                'callchain_id': row['callchain_id'],
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'apply_count': row['apply_count'] or 0,
                'release_count': row['release_count'] or 0,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0
            })

        return results

    def get_unreleased_callchains(self, library_filter: str = None, limit: int = 10, memory_type: int = None) -> List[Dict]:
        """获取完全未释放的调用链（释放率 = 0%，使用归属临时表）"""
        cursor = self.conn.cursor()

        type_clause = "AND nhs.type = ?" if memory_type is not None else ""
        type_params = (memory_type,) if memory_type is not None else ()

        if library_filter:
            query = f"""
                WITH target_ids AS (
                    SELECT id FROM data_dict
                    WHERE data LIKE ?
                    AND data NOT LIKE '%+0x%'
                )
                SELECT
                    ta.callchain_id,
                    SUM(nhs.apply_size) as total_apply,
                    SUM(nhs.apply_count) as apply_count
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                WHERE ta.attribution_file_id IN (SELECT id FROM target_ids)
                AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
                GROUP BY ta.callchain_id
                HAVING SUM(nhs.release_size) = 0 OR SUM(nhs.release_size) IS NULL
                ORDER BY total_apply DESC
                LIMIT ?
            """
            cursor.execute(query, (f'%{library_filter}%',) + type_params + (limit,))
        else:
            query = f"""
                SELECT
                    ta.callchain_id,
                    SUM(nhs.apply_size) as total_apply,
                    SUM(nhs.apply_count) as apply_count
                FROM temp_attribution ta
                JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
                LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
                LEFT JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
                WHERE (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
                {type_clause}
                GROUP BY ta.callchain_id
                HAVING SUM(nhs.release_size) = 0 OR SUM(nhs.release_size) IS NULL
                ORDER BY total_apply DESC
                LIMIT ?
            """
            cursor.execute(query, type_params + (limit,))

        return [dict(row) for row in cursor.fetchall()]

    def get_all_callstacks_merged(self, library_filter: str, limit: int = 100) -> List[Dict]:
        """获取目标 SO 的调用栈（合并后），只处理 Top N 高内存调用链

        注意：对于每个调用链，只统计目标 SO 中深度最小的那个 frame，
        这与 get_hotspot_functions 的逻辑保持一致。
        """
        cursor = self.conn.cursor()

        # 第一步：获取目标 SO 相关的所有调用链（不限 depth），后续在 Python 中筛选
        # 过滤 alloc size( 符号（hiprofiler 元数据，非真实分配）
        query = """
            WITH target_ids AS (
                SELECT id FROM data_dict
                WHERE data LIKE ?
                AND data NOT LIKE '%+0x%'
            )
            SELECT DISTINCT
                ta.callchain_id
            FROM temp_attribution ta
            LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            WHERE ta.attribution_file_id IN (SELECT id FROM target_ids)
            AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
        """
        cursor.execute(query, (f'%{library_filter}%',))
        callchain_ids = [row['callchain_id'] for row in cursor.fetchall()]

        # 第二步：获取这些调用链的统计数据
        if not callchain_ids:
            return []

        # 获取统计数据
        placeholders = ','.join('?' * len(callchain_ids))
        stats_query = f"""
            SELECT
                callchain_id,
                SUM(apply_size) as total_apply,
                SUM(release_size) as total_release,
                SUM(apply_count) as apply_count,
                SUM(release_count) as release_count
            FROM temp_statistic_latest
            WHERE callchain_id IN ({placeholders})
            GROUP BY callchain_id
            ORDER BY total_apply DESC
            LIMIT ?
        """
        cursor.execute(stats_query, callchain_ids + [limit])

        callchains = []
        for row in cursor.fetchall():
            callchain_id = row['callchain_id']
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0

            # 获取调用栈帧
            frame_query = """
                SELECT
                    nhf.depth,
                    dd_sym.data as symbol,
                    dd_file.data as file
                FROM native_hook_frame nhf
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                WHERE nhf.callchain_id = ?
                ORDER BY nhf.depth
                LIMIT 50
            """
            cursor.execute(frame_query, (callchain_id,))

            frames = []
            for frame in cursor.fetchall():
                frame_dict = dict(frame)
                # 符号化
                if self.symbolizer and '+0x' in frame['symbol']:
                    sym_result = self.symbolizer.symbolize(frame['file'], frame['symbol'])
                    if sym_result and sym_result.function_name and sym_result.function_name != '??':
                        frame_dict['symbolized'] = sym_result.function_name
                        frame_dict['source'] = f"{sym_result.source_file}:{sym_result.source_line}" if sym_result.source_file else ""
                    else:
                        frame_dict['symbolized'] = frame['symbol']
                        frame_dict['source'] = ""
                else:
                    frame_dict['symbolized'] = frame['symbol']
                    frame_dict['source'] = ""

                frames.append(frame_dict)

            # 生成调用栈签名（只保留用户函数，过滤内部分配器）
            def clean_func_name(sym: str) -> str:
                """清理函数名，去除前缀和简化"""
                if not sym or sym == '??':
                    return ''
                # 去掉 kfun: 前缀
                if sym.startswith('kfun:'):
                    sym = sym[5:]
                # 去掉包名前缀（如 kotlin.collections#）
                if '#' in sym:
                    # 取 # 后面的函数名部分
                    parts = sym.split('#')
                    if len(parts) > 1:
                        sym = parts[-1]  # 取最后一部分作为函数名
                # 去掉 __at__ 后缀（如 __at__kotlin.CharArray）
                if '__at__' in sym:
                    sym = sym.split('__at__')[0]
                # 去掉模板参数 {}
                if '{' in sym:
                    sym = sym.split('{')[0]
                # 去掉括号内的参数类型（如 (kotlin.String)）
                if '(' in sym and ')' in sym:
                    # 保留函数名，去掉参数
                    paren_idx = sym.index('(')
                    sym = sym[:paren_idx]
                # 截断过长的名字
                if len(sym) > 35:
                    sym = sym[:35]
                return sym.strip()

            def is_internal_function(sym: str) -> bool:
                """判断是否是内部分配器/hook函数（需要过滤）"""
                # 前缀匹配的模式（使用 startswith）
                prefix_patterns = [
                    'ohos_malloc_hook',
                    'hook_malloc',
                ]
                # 子字符串匹配的模式（使用 in）
                substring_patterns = [
                    'kotlin::alloc::',
                    'CustomAllocator::Allocate',
                    'PageStore<',
                    'CollectStackInfo',
                    'operator new(unsigned long)',
                    'Kotlin_String_unsafeString',
                    'Kotlin_String_plusImpl',
                    'utf8ToUtf16',
                    'unsafeStringToUtf8',
                    '(anonymous namespace)::',
                ]
                
                # 检查前缀匹配
                for pattern in prefix_patterns:
                    if sym.startswith(pattern):
                        return True
                
                # 检查子字符串匹配
                for pattern in substring_patterns:
                    if pattern in sym:
                        return True
                
                return False

            # 找出目标 SO 中深度最小的帧（与热点函数逻辑一致）
            target_so_frames = []
            for f in frames:
                if library_filter and library_filter in f['file']:
                    target_so_frames.append(f)

            # 如果没有目标 SO 帧，使用所有帧
            if not target_so_frames:
                target_so_frames = frames

            # 取目标 SO 中深度最小的帧作为关键函数
            key_frame = min(target_so_frames, key=lambda f: f['depth']) if target_so_frames else None

            # 提取关键函数的偏移地址
            key_offset = None
            if key_frame:
                sym = key_frame.get('symbol', '')
                if '+0x' in sym:
                    # 提取偏移部分，如 "libkmp.so+0x13e358" -> "0x13e358"
                    parts = sym.split('+0x')
                    if len(parts) > 1:
                        key_offset = f"0x{parts[1]}"
                elif sym and not sym.startswith('<'):
                    key_offset = sym[:30] if len(sym) > 30 else sym

            # 生成调用栈签名：以关键函数为起点，包含后续几帧
            signature_parts = []
            source_info = ''
            key_depth = key_frame['depth'] if key_frame else 0

            # 从关键帧开始，取后续几帧
            for f in frames:
                if f['depth'] < key_depth:
                    continue  # 跳过关键帧之前的帧
                sym = f.get('symbolized', f['symbol'])
                if sym and sym != '??' and not is_internal_function(sym):
                    cleaned = clean_func_name(sym)
                    if cleaned:
                        signature_parts.append(cleaned)
                        # 取第一个有源码信息的
                        if not source_info and f.get('source'):
                            source_info = f['source']

            # 生成简洁的签名
            if signature_parts:
                # 只显示前2个关键函数
                if len(signature_parts) >= 2:
                    signature = f"{signature_parts[0]} → {signature_parts[1]}"
                else:
                    signature = signature_parts[0]
                # 添加源码位置（如果有）
                if source_info:
                    # 只取文件名，不要完整路径
                    source_file = source_info.split('/')[-1] if '/' in source_info else source_info
                    signature = f"{signature} ({source_file})"
            else:
                signature = f"callchain_{callchain_id}"

            callchains.append({
                'callchain_id': callchain_id,
                'signature': signature,
                'key_offset': key_offset,
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'apply_count': row['apply_count'] or 0,
                'release_count': row['release_count'] or 0,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
                'frames': frames
            })

        # 按签名合并
        merged = {}
        for cc in callchains:
            sig = cc['signature']
            if sig in merged:
                merged[sig]['total_apply'] += cc['total_apply']
                merged[sig]['total_release'] += cc['total_release']
                merged[sig]['net_increase'] += cc['net_increase']
                merged[sig]['apply_count'] += cc['apply_count']
                merged[sig]['release_count'] += cc['release_count']
                merged[sig]['callchain_count'] += 1
                merged[sig]['callchain_ids'].append(cc['callchain_id'])
                # 保留申请量最大的调用栈详情
                if cc['total_apply'] > merged[sig]['best_callchain']['total_apply']:
                    merged[sig]['best_callchain'] = cc
            else:
                merged[sig] = {
                    'signature': sig,
                    'key_offset': cc['key_offset'],
                    'total_apply': cc['total_apply'],
                    'total_release': cc['total_release'],
                    'net_increase': cc['net_increase'],
                    'apply_count': cc['apply_count'],
                    'release_count': cc['release_count'],
                    'callchain_count': 1,
                    'callchain_ids': [cc['callchain_id']],
                    'best_callchain': cc,
                    'release_rate': cc['release_rate']
                }

        # 重新计算释放率
        for sig, data in merged.items():
            if data['total_apply'] > 0:
                data['release_rate'] = data['total_release'] * 100.0 / data['total_apply']

        # 按申请量排序
        result = sorted(merged.values(), key=lambda x: x['total_apply'], reverse=True)
        return result

    def get_callchain_with_offsets(self, callchain_id: int) -> List[Dict]:
        """获取调用链完整信息（含原始偏移地址），显示到 hook 点为止

        hook 点是 ohos_malloc_hook* 符号所在的帧，是实际内存分配的位置。
        显示 hook 点及之前的帧（业务代码调用链），不显示 hook 点后的系统帧。
        """
        cursor = self.conn.cursor()

        # 查询所有帧，不限制数量
        query = """
            SELECT
                nhf.depth,
                dd_sym.data as symbol,
                dd_file.data as file
            FROM native_hook_frame nhf
            JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            JOIN data_dict dd_file ON nhf.file_id = dd_file.id
            WHERE nhf.callchain_id = ?
            ORDER BY nhf.depth
        """
        cursor.execute(query, (callchain_id,))

        all_frames = []
        hook_depth = None

        for frame in cursor.fetchall():
            frame_dict = dict(frame)
            symbol = frame['symbol']

            # 检测 hook 点
            if symbol and symbol.startswith('ohos_malloc_hook'):
                hook_depth = frame['depth']

            # 提取偏移地址（保留原始格式）
            if '+0x' in symbol:
                frame_dict['offset'] = symbol
                frame_dict['library'] = frame['file']
            else:
                frame_dict['offset'] = None
                frame_dict['library'] = frame['file']

            # 符号化
            if self.symbolizer and '+0x' in symbol:
                sym_result = self.symbolizer.symbolize(frame['file'], symbol)
                if sym_result and sym_result.function_name and sym_result.function_name != '??':
                    frame_dict['symbolized'] = sym_result.function_name
                    frame_dict['source'] = f"{sym_result.source_file}:{sym_result.source_line}" if sym_result.source_file else ""
                else:
                    frame_dict['symbolized'] = None
                    frame_dict['source'] = None
            else:
                frame_dict['symbolized'] = symbol if symbol != '??' else None
                frame_dict['source'] = None

            # 标记 hook 点
            if symbol and symbol.startswith('ohos_malloc_hook'):
                frame_dict['is_hook'] = True

            all_frames.append(frame_dict)

        # 只返回 hook 点及之前的帧
        if hook_depth is not None:
            frames = [f for f in all_frames if f['depth'] <= hook_depth]
        else:
            # 如果没有找到 hook 点，返回所有帧（最多 50 层）
            frames = all_frames[:50]

        return frames

    def get_net_increase_callchains_detail(self, library_filter: str, limit: int = 10) -> List[Dict]:
        """获取净增量调用链详情（含完整偏移地址，过滤统计模式元数据）"""
        cursor = self.conn.cursor()

        # 使用归属临时表获取净增量 TOP 调用链
        query = """
            SELECT
                ta.callchain_id,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release,
                SUM(nhs.apply_count) as apply_count,
                SUM(nhs.release_count) as release_count
            FROM temp_attribution ta
            JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
            JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
            LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            WHERE dd_file.data LIKE ?
            AND dd_file.data NOT LIKE '%+0x%'
            AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
            GROUP BY ta.callchain_id
            ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
            LIMIT ?
        """
        cursor.execute(query, (f'%{library_filter}%', limit))

        results = []
        for row in cursor.fetchall():
            callchain_id = row['callchain_id']
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0

            # 获取完整调用栈（含偏移地址）
            frames = self.get_callchain_with_offsets(callchain_id)

            results.append({
                'callchain_id': callchain_id,
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'apply_count': row['apply_count'] or 0,
                'release_count': row['release_count'] or 0,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0,
                'frames': frames
            })

        return results

    def get_net_increase_callchains_merged(self, library_filter: str, limit: int = 10, memory_type: int = None) -> List[Dict]:
        """获取净增量调用链详情（按调用栈签名合并，避免重复展示）

        很多情况下，不同的 callchain_id 实际上有相同的调用栈结构，
        只是因为分配时间/大小不同被分开记录。此方法按调用栈签名合并，
        汇总相同调用栈的内存统计。

        Args:
            library_filter: SO 库过滤
            limit: 返回数量限制
            memory_type: 内存类型过滤（None=全部，0=仅 native_heap）

        Returns:
            每个元素包含：
            - signature: 调用栈签名（用于区分不同调用栈）
            - total_apply/release/net_increase: 合并后的内存统计
            - callchain_ids: 合并的 callchain_id 列表
            - callchain_count: 合并了多少个 callchain
            - best_callchain: 申请量最大的那个 callchain 详情（含完整调用栈）
            - frames: 完整调用栈帧
        """
        cursor = self.conn.cursor()

        type_clause = "AND nhs.type = ?" if memory_type is not None else ""
        type_params = (memory_type,) if memory_type is not None else ()

        # 第一步：获取目标 SO 所有 callchain 的统计
        query = f"""
            SELECT
                ta.callchain_id,
                SUM(nhs.apply_size) as total_apply,
                SUM(nhs.release_size) as total_release,
                SUM(nhs.apply_count) as apply_count,
                SUM(nhs.release_count) as release_count
            FROM temp_attribution ta
            JOIN temp_statistic_latest nhs ON ta.callchain_id = nhs.callchain_id
            JOIN data_dict dd_file ON ta.attribution_file_id = dd_file.id
            LEFT JOIN data_dict dd_sym ON ta.attribution_symbol_id = dd_sym.id
            WHERE dd_file.data LIKE ?
            AND dd_file.data NOT LIKE '%+0x%'
            AND (dd_sym.data IS NULL OR dd_sym.data NOT LIKE 'alloc size(%')
            {type_clause}
            GROUP BY ta.callchain_id
            ORDER BY (SUM(nhs.apply_size) - SUM(nhs.release_size)) DESC
        """
        cursor.execute(query, (f'%{library_filter}%',) + type_params)

        callchains_stats = []
        for row in cursor.fetchall():
            callchain_id = row['callchain_id']
            total_apply = row['total_apply'] or 0
            total_release = row['total_release'] or 0
            callchains_stats.append({
                'callchain_id': callchain_id,
                'total_apply': total_apply,
                'total_release': total_release,
                'net_increase': total_apply - total_release,
                'apply_count': row['apply_count'] or 0,
                'release_count': row['release_count'] or 0,
                'release_rate': (total_release * 100.0 / total_apply) if total_apply > 0 else 0
            })

        if not callchains_stats:
            return []

        # 第二步：获取每个 callchain 的调用栈帧，生成签名
        # 增加候选数量：如果总体归属内存较多，需要更多候选才能覆盖
        # 取 min(limit * 10, len(callchains_stats)) 个候选
        candidate_count = min(limit * 10, len(callchains_stats))
        callchains_with_frames = []
        for cc in callchains_stats[:candidate_count]:
            frames = self.get_callchain_with_offsets(cc['callchain_id'])
            # 生成签名：取前几帧的关键函数名
            signature_parts = []
            for frame in frames[:5]:  # 只取前5帧生成签名
                sym = frame.get('symbolized') or frame.get('symbol', '')
                if sym and not sym.startswith('ohos_malloc_hook'):
                    # 清理函数名
                    clean_sym = sym
                    if '(' in clean_sym:
                        clean_sym = clean_sym.split('(')[0]
                    if clean_sym.startswith('Silk::'):
                        clean_sym = clean_sym[6:]  # 去掉命名空间前缀
                    if len(clean_sym) > 30:
                        clean_sym = clean_sym[:30]
                    signature_parts.append(clean_sym)

            signature = ' → '.join(signature_parts) if signature_parts else f'callchain_{cc["callchain_id"]}'

            callchains_with_frames.append({
                **cc,
                'signature': signature,
                'frames': frames
            })

        # 第三步：按签名合并
        merged = {}
        for cc in callchains_with_frames:
            sig = cc['signature']
            if sig in merged:
                merged[sig]['total_apply'] += cc['total_apply']
                merged[sig]['total_release'] += cc['total_release']
                merged[sig]['net_increase'] += cc['net_increase']
                merged[sig]['apply_count'] += cc['apply_count']
                merged[sig]['release_count'] += cc['release_count']
                merged[sig]['callchain_count'] += 1
                merged[sig]['callchain_ids'].append(cc['callchain_id'])
                # 保留申请量最大的调用栈详情
                if cc['total_apply'] > merged[sig]['best_callchain']['total_apply']:
                    merged[sig]['best_callchain'] = cc
                    merged[sig]['frames'] = cc['frames']
            else:
                merged[sig] = {
                    'signature': sig,
                    'total_apply': cc['total_apply'],
                    'total_release': cc['total_release'],
                    'net_increase': cc['net_increase'],
                    'apply_count': cc['apply_count'],
                    'release_count': cc['release_count'],
                    'callchain_count': 1,
                    'callchain_ids': [cc['callchain_id']],
                    'best_callchain': cc,
                    'frames': cc['frames'],
                    'release_rate': cc['release_rate']
                }

        # 重新计算释放率
        for sig, data in merged.items():
            if data['total_apply'] > 0:
                data['release_rate'] = data['total_release'] * 100.0 / data['total_apply']

        # 按净增量排序
        result = sorted(merged.values(), key=lambda x: x['net_increase'], reverse=True)
        return result[:limit]

    def generate_single_so_report(self, library_filter: str, output_path: str = None) -> str:
        """生成单个 SO 深度分析报告（重点展示净增量调用栈，保留偏移地址）"""
        report = []
        report.append(f"# {library_filter} 内存深度分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"\n数据库: {self.db_path}")

        if self.symbolizer and self.symbolizer.is_available():
            report.append(f"\n符号化工具: {self.symbolizer.llvm_symbolizer}")
            report.append(f"符号文件目录: {self.symbolizer.so_dir}")

        report.append(f"\n目标库: {library_filter}")
        report.append("\n---\n")

        # 1. 总体统计
        report.append("## 1. 总体统计\n")
        net_stats = self.get_net_increase_stats(library_filter, memory_type=0)
        report.append(f"- **总申请量**: {net_stats['total_apply']/(1024*1024):.2f} MB")
        report.append(f"- **总释放量**: {net_stats['total_release']/(1024*1024):.2f} MB")
        report.append(f"- **净增量**: **{net_stats['net_increase']/(1024*1024):.2f} MB**")
        report.append(f"- **释放率**: {net_stats['release_rate']:.2f}%")

        # 2. 净增量重点分析（核心）
        report.append("\n## 2. 净增量重点分析（核心）\n")

        # 2.1 净增量 TOP 10 调用链（按签名合并后）
        report.append("### 2.1 净增量 Top 10 调用链（合并后）\n")
        report.append("**说明：相同调用栈结构会合并统计，避免重复展示。**\n")
        net_callchains_merged = self.get_net_increase_callchains_merged(library_filter, limit=10, memory_type=0)
        if net_callchains_merged:
            report.append("| 排名 | 调用栈签名 | 合并数 | 申请量 | 释放量 | **净增量** | 释放率 |")
            report.append("|-----|------------|--------|--------|--------|-----------|--------|")
            for i, nc in enumerate(net_callchains_merged, 1):
                warning = " ⚠️" if nc['release_rate'] == 0 else ""
                sig_display = nc['signature'][:40] if len(nc['signature']) > 40 else nc['signature']
                ids_str = f"{nc['callchain_ids'][0]} +{nc['callchain_count']-1}" if nc['callchain_count'] > 1 else str(nc['callchain_ids'][0])
                report.append(f"| {i} | {sig_display} | {nc['callchain_count']} | {nc['total_apply']/(1024*1024):.2f} MB | {nc['total_release']/(1024*1024):.2f} MB | **{nc['net_increase']/(1024*1024):.2f} MB** | {nc['release_rate']:.1f}%{warning} |")
        else:
            report.append("- 无数据")

        # 2.2 完全未释放的调用链（合并后）
        report.append("\n### 2.2 完全未释放的调用链（释放率 = 0%）⚠️\n")
        report.append("以下调用链在 trace 期间完全没有释放，可能存在内存泄漏风险：\n")
        # 过滤出合并后释放率为 0 的调用栈
        unreleased_merged = [nc for nc in net_callchains_merged if nc['release_rate'] == 0]
        if unreleased_merged:
            report.append("| 调用栈签名 | 合并 callchain 数 | 申请量 | 申请次数 |")
            report.append("|------------|------------------|--------|---------|")
            for u in unreleased_merged[:10]:
                sig_display = u['signature'][:40] if len(u['signature']) > 40 else u['signature']
                report.append(f"| **{sig_display}** | {u['callchain_count']} | **{u['total_apply']/(1024*1024):.2f} MB** | {u['apply_count']} |")

            # 显示完全未释放调用栈的详情（展示第一个 callchain 的完整调用栈）
            report.append("\n**未释放调用栈详情：**\n")
            for u in unreleased_merged[:5]:
                frames = u.get('frames', [])
                if not frames:
                    frames = self.get_callchain_with_offsets(u['callchain_ids'][0])
                report.append(f"\n调用栈签名: **{u['signature']}**（合并 {u['callchain_count']} 个 callchain）\n")
                report.append(f"- 涉及 callchain_id: {', '.join(map(str, u['callchain_ids'][:5]))}{'...' if len(u['callchain_ids']) > 5 else ''}\n")
                report.append("```")
                for frame in frames:
                    lib_name = Path(frame['library']).name if frame['library'] else 'unknown'
                    if frame['offset']:
                        report.append(f"  depth={frame['depth']} | {frame['offset']} | {lib_name}")
                        if frame.get('symbolized'):
                            report.append(f"    → 符号化: {frame['symbolized']}")
                    else:
                        report.append(f"  depth={frame['depth']} | {frame['symbol']} | {lib_name}")
                report.append("```\n")
        else:
            report.append("- 无完全未释放的调用链")

        # 2.3 净增量调用栈详情（合并后，含偏移地址）
        report.append("\n### 2.3 净增量调用栈详情（合并后）\n")
        report.append("**按净增量排序，展示合并后的调用栈详情（保留偏移地址）。**\n")

        for i, nc in enumerate(net_callchains_merged[:10], 1):
            frames = nc.get('frames', [])
            if not frames:
                frames = self.get_callchain_with_offsets(nc['callchain_ids'][0])

            ids_display = ', '.join(map(str, nc['callchain_ids'][:3])) + ('...' if len(nc['callchain_ids']) > 3 else '')

            report.append(f"\n#### 调用栈 #{i}（净增量 {nc['net_increase']/(1024*1024):.2f} MB，合并 {nc['callchain_count']} 个 callchain）\n")
            report.append(f"- **签名**: {nc['signature']}")
            report.append(f"- **涉及 callchain_id**: {ids_display}")
            report.append(f"- 申请量: {nc['total_apply']/(1024*1024):.2f} MB")
            report.append(f"- 释放量: {nc['total_release']/(1024*1024):.2f} MB")
            report.append(f"- 净增量: **{nc['net_increase']/(1024*1024):.2f} MB**")
            report.append(f"- 申请次数: {nc['apply_count']}")
            report.append(f"- 释放率: {nc['release_rate']:.1f}%")

            # 原始调用栈（含偏移地址）
            report.append("\n**原始调用栈（含偏移地址）：**\n")
            report.append("```")
            report.append("depth | 偏移地址        | 库文件                      | 符号化结果")
            report.append("------|-----------------|-----------------------------|------------------")
            for frame in frames:
                lib_name = Path(frame['library']).name if frame['library'] else 'unknown'
                if frame['offset']:
                    offset_str = frame['offset']
                    symbolized_str = frame.get('symbolized') or '??'
                    report.append(f"  {frame['depth']}  | {offset_str:15s} | {lib_name:27s} | {symbolized_str}")
                else:
                    symbol = frame['symbol']
                    report.append(f"  {frame['depth']}  | (已符号化)      | {lib_name:27s} | {symbol}")
            report.append("```\n")

            # 符号化调用栈（简洁版）
            report.append("**符号化调用栈（简洁版）：**\n")
            report.append("```")
            for frame in frames:
                indent = "  " * frame['depth']
                if frame.get('symbolized'):
                    source_info = f" ({frame['source']})" if frame.get('source') else ""
                    report.append(f"{indent}#{frame['depth']} {frame['symbolized']}{source_info}")
                elif frame['offset']:
                    lib_name = Path(frame['library']).name if frame['library'] else 'unknown'
                    report.append(f"{indent}#{frame['depth']} {frame['offset']} [{lib_name}]")
                else:
                    report.append(f"{indent}#{frame['depth']} {frame['symbol']}")
            report.append("```\n")

        # 3. 调用栈明细（合并后，Top 20）
        report.append("\n## 3. 调用栈明细（合并后，Top 20）\n")
        merged_callstacks = self.get_all_callstacks_merged(library_filter)
        if merged_callstacks:
            report.append("| callchain_id | 关键偏移 | 关键函数 | 源码位置 | 申请量 | 释放量 | **净增量** | 次数 | 释放率 |")
            report.append("|--------------|----------|----------|----------|--------|--------|-----------|------|--------|")
            # 只输出 Top 20
            for mc in merged_callstacks[:20]:
                warning = " ⚠️" if mc['release_rate'] == 0 else ""
                # 从 best_callchain 获取源码位置
                best = mc.get('best_callchain', {})
                frames = best.get('frames', [])
                source_loc = ""
                for f in frames:
                    if f.get('source') and 'out:0:0' not in f.get('source', ''):
                        # 只取文件名，不显示完整路径
                        full_source = f['source']
                        if '/' in full_source:
                            source_loc = full_source.split('/')[-1]
                        else:
                            source_loc = full_source
                        break
                # 简化签名显示
                sig = mc['signature']
                if len(sig) > 30:
                    sig = sig[:30] + "..."
                # 获取关键偏移
                key_offset = mc.get('key_offset', '-')
                if key_offset and len(str(key_offset)) > 12:
                    key_offset = str(key_offset)[:12] + "..."
                # 获取 callchain_ids（显示前3个）
                callchain_ids = mc.get('callchain_ids', [])
                if len(callchain_ids) > 3:
                    ids_str = f"{callchain_ids[0]} +{len(callchain_ids)-1}"
                elif callchain_ids:
                    ids_str = ', '.join(map(str, callchain_ids[:3]))
                else:
                    ids_str = '-'
                report.append(f"| {ids_str} | {key_offset or '-'} | {sig} | {source_loc} | {mc['total_apply']/(1024*1024):.2f} MB | {mc['total_release']/(1024*1024):.2f} MB | **{mc['net_increase']/(1024*1024):.2f} MB** | {mc['apply_count']} | {mc['release_rate']:.1f}%{warning} |")
        else:
            report.append("- 无数据")

        # 4. 热点函数 Top 10（去重后，按净增量排序）
        report.append("\n## 4. 热点函数 Top 10（去重后）\n")
        hotspots = self.get_hotspot_functions(library_filter, limit=10)
        if hotspots:
            report.append("| 函数 | 申请量 | 释放量 | **净增量** | 次数 | 释放率 |")
            report.append("|------|--------|--------|-----------|------|--------|")
            for h in hotspots:
                # 使用清理后的函数名
                symbol = h.symbol[:40] if len(h.symbol) > 40 else h.symbol
                warning = " ⚠️" if h.release_rate == 0 else ""
                report.append(f"| {symbol} | {h.apply_size/(1024*1024):.2f} MB | {h.release_size/(1024*1024):.2f} MB | **{h.net_increase_mb:.2f} MB** | {h.count:,} | {h.release_rate:.1f}%{warning} |")
        else:
            report.append("- 无数据")

        report.append("\n---\n")
        report.append("*报告由 harmonyos-memory-analyzer-enhanced 生成*")

        report_text = "\n".join(report)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            print(f"报告已保存到: {output_path}")

        return report_text

    def generate_report(self, library_filter: str = None, output_path: str = None) -> str:
        """生成分析报告（按用途分层）"""
        report = []
        report.append("# 鸿蒙应用 Native Memory 分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"\n数据库: {self.db_path}")

        if self.symbolizer and self.symbolizer.is_available():
            report.append(f"\n符号化工具: {self.symbolizer.llvm_symbolizer}")
            report.append(f"符号文件目录: {self.symbolizer.so_dir}")

        if library_filter:
            report.append(f"\n目标库: {library_filter}")

        report.append("\n---\n")

        # ============================================================
        # 1. 总览
        # ============================================================
        stats = self.get_basic_stats(memory_type=0)
        type_dist = self.get_memory_type_distribution()

        report.append("## 1. 总览\n")

        if 'statistic_count' in stats:
            report.append(f"- **统计记录数**: {stats['statistic_count']:,}")
            report.append(f"- **总申请量**: {stats['total_apply_size'] / (1024*1024):.2f} MB")
            report.append(f"- **总释放量**: {stats['total_release_size'] / (1024*1024):.2f} MB")
            report.append(f"- **净增量**: {stats['net_increase'] / (1024*1024):.2f} MB")

        if type_dist:
            total_apply = sum(t['total_apply'] for t in type_dist)

            heap_types = [0, 10, 11, 12, 13]
            gpu_types = [6, 7, 8]
            system_types = [9, 14, 15]
            tracking_types = [3, 4, 5]
            other_types = [1, 2]

            categories = [
                ('堆内存（可优化）', heap_types),
                ('GPU 资源', gpu_types),
                ('系统资源', system_types),
                ('资源追踪（事件）', tracking_types),
                ('内存映射', other_types),
            ]

            report.append("\n### 按用途分类汇总\n")
            report.append("| 用途分类 | 包含类型 | 申请量 | 净增量 | 占比 |")
            report.append("|---------|---------|--------|--------|------|")

            for cat_name, cat_types in categories:
                cat_data = [t for t in type_dist if t['type_id'] in cat_types]
                if cat_data:
                    apply_sum = sum(t['total_apply'] for t in cat_data)
                    net_sum = sum(t['net_increase'] for t in cat_data)
                    pct = (apply_sum / total_apply * 100) if total_apply > 0 else 0
                    type_names = ', '.join(t['type'] for t in cat_data)
                    report.append(f"| {cat_name} | {type_names} | "
                                f"{apply_sum/(1024*1024):.2f} MB | "
                                f"**{net_sum/(1024*1024):.2f} MB** | "
                                f"{pct:.1f}% |")

        report.append("\n---\n")

        # ============================================================
        # 2. 堆内存分析（可优化部分）
        # ============================================================
        report.append("## 2. 堆内存分析\n")
        report.append("> 堆内存是开发者可以直接优化的部分。\n")

        for type_id in [0, 10, 11, 12, 13]:
            type_info = self.MEMORY_TYPE_INFO.get(type_id)
            if not type_info:
                continue

            type_data = [t for t in (type_dist or []) if t['type_id'] == type_id]
            if not type_data or type_data[0]['total_apply'] == 0:
                continue

            t = type_data[0]
            report.append(f"\n### 2.{type_id} {type_info['name']}（{type_info['desc']}）\n")
            report.append(f"- 申请量: {t['total_apply']/(1024*1024):.2f} MB")
            report.append(f"- 释放量: {t['total_release']/(1024*1024):.2f} MB")
            report.append(f"- **净增量**: **{t['net_increase_mb']:.2f} MB**")

            lib_stats = self.get_library_memory_stats_by_type(
                memory_type=type_id, library_filter=library_filter, limit=10)
            if lib_stats:
                report.append(f"\n**Top 10 SO 库：**\n")
                report.append("| SO 库 | 申请量 | 净增量 | 释放率 | 类型 |")
                report.append("|-------|--------|--------|--------|------|")
                for lib in lib_stats:
                    lib_name = self._truncate_library_name(lib.library, 60)
                    lib_type = "系统" if lib.is_system else "⚠️ 应用"
                    release_rate = (lib.release_size * 100.0 / lib.apply_size) if lib.apply_size > 0 else 0
                    report.append(f"| {lib_name} | {lib.apply_size_mb:.2f} MB | "
                                f"**{lib.net_increase_mb:.2f} MB** | "
                                f"{release_rate:.1f}% | {lib_type} |")

        # 应用自有 SO
        non_system_libs = self.get_non_system_libraries(exclude_entry_hap=True, memory_type=0)
        if non_system_libs:
            report.append("\n### 应用自有 SO（重点关注）⚠️\n")
            report.append("| SO 库 | 分配点数 | 申请量 | 释放量 | **净增量** | 释放率 |")
            report.append("|-------|----------|--------|--------|-----------|--------|")
            for lib in non_system_libs:
                lib_name = self._truncate_library_name(lib.library, 60)
                release_rate = (lib.release_size * 100.0 / lib.apply_size) if lib.apply_size > 0 else 0
                report.append(f"| ⚠️ {lib_name} | {lib.allocation_points} | "
                            f"{lib.apply_size_mb:.2f} MB | "
                            f"{lib.release_size/(1024*1024):.2f} MB | "
                            f"**{lib.net_increase_mb:.2f} MB** | "
                            f"{release_rate:.1f}% |")

        # 热点函数
        hotspots = self.get_hotspot_functions(library_filter, limit=10)
        if hotspots:
            report.append("\n### 内存热点函数 Top 10\n")
            report.append("| 函数 | 申请量 | 释放量 | **净增量** | 次数 | 释放率 |")
            report.append("|------|--------|--------|-----------|------|--------|")
            for h in hotspots:
                # 先归一化路径，再截断
                symbol = normalize_library_path_simple(h.symbol)
                symbol = symbol[:80] if len(symbol) > 80 else symbol
                warning = " ⚠️" if h.release_rate == 0 else ""
                report.append(f"| {symbol} | "
                            f"{h.apply_size/(1024*1024):.2f} MB | "
                            f"{h.release_size/(1024*1024):.2f} MB | "
                            f"**{h.net_increase_mb:.2f} MB** | "
                            f"{h.count:,} | "
                            f"{h.release_rate:.1f}%{warning} |")

        report.append("\n---\n")

        # ============================================================
        # 3. 系统资源
        # ============================================================
        report.append("## 3. 系统资源\n")
        report.append("> GPU、SO 加载、共享内存等系统资源。\n")

        for type_id in [6, 7, 8, 9, 14, 15]:
            type_info = self.MEMORY_TYPE_INFO.get(type_id)
            if not type_info:
                continue

            type_data = [t for t in (type_dist or []) if t['type_id'] == type_id]
            if not type_data or type_data[0]['total_apply'] == 0:
                continue

            t = type_data[0]
            report.append(f"- **{type_info['name']}**（{type_info['desc']}）: "
                        f"{t['total_apply']/(1024*1024):.2f} MB"
                        f"（净增量 {t['net_increase_mb']:.2f} MB）")

        report.append("\n---\n")

        # ============================================================
        # 4. 泄漏检测（仅 native_heap）
        # ============================================================
        report.append("## 4. 泄漏检测\n")
        report.append("> 仅针对 native_heap (type=0) 进行泄漏检测。\n")

        net_stats = self.get_net_increase_stats(library_filter, memory_type=0)
        report.append("### 4.1 净增量汇总（native_heap）\n")
        report.append("| 指标 | 数值 |")
        report.append("|-----|------|")
        report.append(f"| **总申请量** | {net_stats['total_apply']/(1024*1024):.2f} MB |")
        report.append(f"| **总释放量** | {net_stats['total_release']/(1024*1024):.2f} MB |")
        report.append(f"| **净增量** | **{net_stats['net_increase']/(1024*1024):.2f} MB** |")
        report.append(f"| **释放率** | {net_stats['release_rate']:.2f}% |")

        report.append("\n### 4.2 净增量 Top 10 调用链\n")
        net_callchains = self.get_net_increase_by_callchain(library_filter, limit=10, memory_type=0)
        if net_callchains:
            report.append("| 排名 | callchain_id | 申请量 | 释放量 | **净增量** | 释放率 |")
            report.append("|-----|-------------|--------|--------|-----------|--------|")
            for i, nc in enumerate(net_callchains, 1):
                net_mb = nc['net_increase'] / (1024*1024)
                release_rate = nc['release_rate']
                warning = " ⚠️" if release_rate == 0 else ""
                report.append(f"| {i} | {nc['callchain_id']} | "
                            f"{nc['total_apply']/(1024*1024):.2f} MB | "
                            f"{nc['total_release']/(1024*1024):.2f} MB | "
                            f"**{net_mb:.2f} MB** | "
                            f"{release_rate:.1f}%{warning} |")
        else:
            report.append("- 无数据")

        unreleased = self.get_unreleased_callchains(library_filter, limit=5, memory_type=0)
        if unreleased:
            report.append("\n### 4.3 完全未释放的调用链（释放率 = 0%）⚠️\n")
            report.append("| callchain_id | 申请量 | 申请次数 |")
            report.append("|-------------|--------|---------|")
            for u in unreleased:
                report.append(f"| {u['callchain_id']} | "
                            f"{u['total_apply']/(1024*1024):.2f} MB | "
                            f"{u['apply_count']} |")

        malloc_lib_stats = self.get_library_memory_stats_by_type(
            memory_type=0, library_filter=library_filter, limit=15)
        low_release_libs = [lib for lib in (malloc_lib_stats or [])
                          if lib.apply_size > 0
                          and (lib.release_size * 100.0 / lib.apply_size) < 20
                          and lib.net_increase > 1024 * 1024]
        if low_release_libs:
            report.append("\n### 4.4 低释放率 SO 库（< 20%，净增量 > 1 MB）⚠️\n")
            report.append("| SO 库 | 申请量 | 释放量 | **净增量** | 释放率 | 类型 |")
            report.append("|-------|--------|--------|-----------|--------|------|")
            for lib in low_release_libs:
                lib_name = self._truncate_library_name(lib.library, 60)
                lib_type = "系统" if lib.is_system else "⚠️ 应用"
                release_rate = (lib.release_size * 100.0 / lib.apply_size) if lib.apply_size > 0 else 0
                report.append(f"| {lib_name} | "
                            f"{lib.apply_size_mb:.2f} MB | "
                            f"{lib.release_size/(1024*1024):.2f} MB | "
                            f"**{lib.net_increase_mb:.2f} MB** | "
                            f"{release_rate:.1f}% | {lib_type} |")

        report.append("\n---\n")

        # ============================================================
        # 5. 待符号化库清单
        # ============================================================
        report.append("## 5. 待符号化库清单\n")
        unsymbolized = self.get_unsymbolized_libraries()
        if unsymbolized:
            report.append("| 库名 | 偏移地址数量 | 影响内存量 | 优先级 | 类型 |")
            report.append("|------|-------------|-----------|--------|------|")
            for u in unsymbolized:
                lib_type = "系统" if u.is_system else "⚠️ 应用"
                lib_name = normalize_library_path_simple(u.library)
                report.append(f"| {lib_name} | {u.offset_count} | "
                            f"{u.affected_memory_mb:.2f} MB | {u.priority} | {lib_type} |")

            report.append("\n### 符号化方法\n")
            report.append("```bash")
            report.append("llvm-symbolizer -e libxxx.so -f 0x19b5a8")
            report.append("# 或使用本脚本：")
            report.append("python3 analyze_memory_enhanced.py db_file --so-dir /path/to/symbols")
            report.append("```")
        else:
            report.append("- 所有调用栈均已符号化")

        report.append("\n---\n")
        report.append("*报告由 harmonyos-memory-analyzer-enhanced 生成（按用途分层）*")

        report_text = "\n".join(report)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            print(f"报告已保存到: {output_path}")

        return report_text

    def print_summary(self, library_filter: str = None):
        """打印简要摘要"""
        stats = self.get_basic_stats(memory_type=0)

        print("\n" + "=" * 70)
        print("           内存分析摘要")
        print("=" * 70)

        if self.symbolizer and self.symbolizer.is_available():
            print(f"\n符号化: 已启用 ({self.symbolizer.llvm_symbolizer})")

        if library_filter:
            print(f"\n目标库: {library_filter}")

        if 'statistic_count' in stats:
            print(f"\n记录数: {stats['statistic_count']:,}")
            print(f"总申请: {stats['total_apply_size'] / (1024*1024):.2f} MB")
            print(f"总释放: {stats['total_release_size'] / (1024*1024):.2f} MB")
            print(f"净增量: {stats['net_increase'] / (1024*1024):.2f} MB")

        # 检查非系统库
        non_system = self.get_non_system_libraries(memory_type=0)
        if non_system:
            print(f"\n⚠️ 应用自有库: {len(non_system)} 个")
            for lib in non_system[:3]:
                print(f"  - {Path(lib.library).name}: {lib.apply_size_mb:.2f} MB")

        # 检查待符号化库
        unsymbolized = self.get_unsymbolized_libraries()
        if unsymbolized:
            print(f"\n待符号化库: {len(unsymbolized)} 个")
            print("前 5 个:")
            for u in unsymbolized[:5]:
                lib_type = "应用" if not u.is_system else "系统"
                print(f"  - {u.library}: {u.affected_memory_mb:.2f} MB ({u.priority}优先级) [{lib_type}]")

        print("\n" + "=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description='鸿蒙应用 Native Memory 增强版分析工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
    # 基本分析
    python3 analyze_memory_enhanced.py memory.db

    # 指定目标库
    python3 analyze_memory_enhanced.py memory.db --so libark_jsruntime

    # 启用符号化
    python3 analyze_memory_enhanced.py memory.db --so-dir /path/to/symbols

    # 指定符号化工具
    python3 analyze_memory_enhanced.py memory.db --so-dir /path/to/symbols --llvm-symbolizer /path/to/llvm-symbolizer

    # 生成报告文件
    python3 analyze_memory_enhanced.py memory.db -o report.md
        """
    )
    parser.add_argument('db_file', help='数据库文件路径')
    parser.add_argument('--so', default=None, help='目标 SO 文件名 (如: libark_jsruntime)')
    parser.add_argument('--output', '-o', default=None, help='报告输出路径 (默认: 控制台输出)')
    parser.add_argument('--so-dir', default=None, help='带符号的 SO 文件目录 (默认: ../so/so/)')
    parser.add_argument('--llvm-symbolizer', default=None, help='llvm-symbolizer 工具路径')
    parser.add_argument('--json', action='store_true', help='输出 JSON 格式')

    args = parser.parse_args()

    if not Path(args.db_file).exists():
        print(f"错误: 文件不存在 {args.db_file}")
        sys.exit(1)

    # 默认符号文件目录
    so_dir = args.so_dir
    if not so_dir:
        # 脚本所在目录的上级目录下的 so/so/
        script_dir = Path(__file__).parent
        default_so_dir = script_dir.parent.parent / "so" / "so"
        if default_so_dir.exists():
            so_dir = str(default_so_dir)
            print(f"使用默认符号文件目录: {so_dir}")

    # 创建符号化器
    symbolizer = None
    if so_dir:
        symbolizer = Symbolizer(so_dir, args.llvm_symbolizer)
        if not symbolizer.is_available():
            print("警告: 符号化工具不可用，将跳过符号化步骤")
            if not symbolizer.llvm_symbolizer:
                print("  - 未找到 llvm-symbolizer 工具")
            if not so_dir:
                print("  - 未指定 SO 文件目录")

    analyzer = MemoryAnalyzer(args.db_file, symbolizer)

    try:
        if args.json:
            # JSON 输出
            stats = analyzer.get_basic_stats(memory_type=0)
            lib_stats = analyzer.get_library_memory_stats(args.so)
            unsymbolized = analyzer.get_unsymbolized_libraries()
            non_system = analyzer.get_non_system_libraries(memory_type=0)

            data = {
                'basic_stats': stats,
                'library_stats': [asdict(s) for s in lib_stats],
                'non_system_libraries': [asdict(s) for s in non_system],
                'unsymbolized': [asdict(u) for u in unsymbolized]
            }

            output = json.dumps(data, indent=2, ensure_ascii=False)
            print(output)
        elif args.output:
            # 生成报告文件
            if args.so:
                # 单个 SO 深度分析
                analyzer.generate_single_so_report(args.so, args.output)
            else:
                # 完整报告
                analyzer.generate_report(args.so, args.output)
        else:
            # 控制台输出
            if args.so:
                # 单个 SO 深度分析
                print(analyzer.generate_single_so_report(args.so))
            else:
                # 完整报告
                analyzer.print_summary(args.so)
                print("\n完整报告:")
                print(analyzer.generate_report(args.so))
    finally:
        analyzer.close()


if __name__ == '__main__':
    main()
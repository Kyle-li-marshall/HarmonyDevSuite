#!/usr/bin/env python3
"""
归因聚类分析报告生成脚本 (Attribution Cluster Analysis Report Generator)

生成聚类归因报告，包含模块聚类、显著调用链、联合模块分析、优化方向。
保留原有总览、差距分析、Top SO/包、ION/GPU/JS Heap 各维度归因。

复用核心逻辑:
  - 穿透归属: first non-infra app frame (data/storage/el1/bundle/ or .hap/.hsp)
  - 地址聚合: SUM(alloc) - SUM(free) per addr, 归属到最后一次 alloc 的 callchain
  - ARKTS Heap: Python-side address matching (E029/E032 safe)

新增:
  - 模块聚类: 按 configs/module_groups.json 分组关联 SO
  - 显著调用链: 总量大 (>1MB) / 单次大 (>500KB) 的调用链
  - 联合模块分析: Top 3 模块深度拆解
  - func_main_0 分析: ConstantPool + 释放率 + 触发方式
  - 优化方向: 基于数据生成, 带预期数值

用法:
    python3 scripts/analyze_attribution.py \
        --db output/nativehook_jd_20260709_183807_001/memory.db \
        --hidumper output/nativehook_jd_20260709_183807_001/hidumper_capture.csv \
        --output output/nativehook_jd_20260709_183807_001/attribution_cluster_report.md \
        --config configs/module_groups.json
"""

import argparse
import bisect
import csv
import json
import os
import re
import sqlite3
import time
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Tuple


MEMORY_TYPES = [
    ('AllocEvent', 'FreeEvent', 'Native Heap'),
    ('ARKTS_HEAP_Alloc_Event', 'ARKTS_HEAP_Free_Event', 'ARKTS Heap'),
    ('ION_Alloc_Event', 'ION_Free_Event', 'ION'),
    ('GPU_VK_Alloc_Event', 'GPU_VK_Free_Event', 'GPU (VK)'),
    ('GPU_GLES_Alloc_Event', 'GPU_GLES_Free_Event', 'GPU (GLES)'),
    ('JS_HEAP_Alloc_Event', 'JS_HEAP_Free_Event', 'JS Heap'),
]

INFRA_PATTERNS = [
    'libnative_hook', 'libc++_shared', 'libc++.', 'ld-musl',
    'libc.so', 'libace_napi', 'libuv', 'libace_compatible',
    'stub.an', 'libark_jsruntime',
]


def _is_infra(lib_path: str) -> bool:
    return any(p in lib_path for p in INFRA_PATTERNS)


# SO 符号解析缓存
_so_symbol_cache: dict = {}
# 本地 SO 搜索路径
_SO_SEARCH_DIRS = [
    '/Users/ext.chenkang17/workspace/code/jd_hm_phone/entry/build/default/intermediates/libs/default/arm64-v8a',
    '/Users/ext.chenkang17/workspace/code/jd_hm_phone/oh_modules/.ohpm',
    '/Users/ext.chenkang17/workspace/code/TaroNativeHarmonyOS',
]


def _simple_demangle(mangled: str) -> str:
    """简单解析 C++ mangled name (_Z 前缀) 为可读格式。处理常见 Itanium ABI 格式。"""
    import re
    if not mangled or not mangled.startswith('_Z'):
        return mangled

    s = mangled[2:]  # 去掉 _Z
    # 处理 Z 前缀（local entity, 如 lambda）: _ZZN...
    if s.startswith('Z'):
        s = s[1:]

    # 解析嵌套名 N<len><name>...E
    if s.startswith('N'):
        s = s[1:]
        parts = []
        i = 0
        while i < len(s) and s[i] != 'E':
            # 处理修饰符 K(const), V(volatile), r(restrict)
            if s[i] in 'KVrRF':
                i += 1
                continue
            # 处理 std::namespace:: 前缀如 St
            if s[i] == 'S':
                if s[i+1:i+3] == 't_':
                    parts.append('std')
                    i += 3
                    continue
                # S_ 等替换引用
                break
            # 读取长度前缀
            num_str = ''
            while i < len(s) and s[i].isdigit():
                num_str += s[i]
                i += 1
            if num_str:
                length = int(num_str)
                name = s[i:i+length]
                parts.append(name)
                i += length
            else:
                break
        # 跳过 E
        if i < len(s) and s[i] == 'E':
            i += 1
        # 剩余部分是参数或 lambda 编码
        rest = s[i:]
        param_str = '()'
        if rest.startswith('v') or not rest:
            param_str = '()'
        elif rest.startswith('K'):
            # const 方法
            rest = rest[1:]

        result = '::'.join(parts) + param_str
        # 清理 lambda 编码
        result = re.sub(r'\$_\d+', '_lambda', result)
        result = re.sub(r'clE?v?$', '', result)
        return result

    # 简单格式 _Z<len><name>...
    num_str = ''
    i = 0
    while i < len(s) and s[i].isdigit():
        num_str += s[i]
        i += 1
    if num_str:
        length = int(num_str)
        name = s[i:i+length]
        return name + '()'

    return mangled


def _resolve_so_symbol(lib_path: str, sym: str) -> str:
    """尝试用 nm 解析未解析的 SO 偏移为函数名。返回解析后的符号或原始 sym。"""
    if not sym or not lib_path:
        return sym
    # 检测是否为未解析偏移格式: "libxxx.so+0x12345"
    import re
    m = re.match(r'(.+\.so)\+0x([0-9a-fA-F]+)', sym)
    if not m:
        return sym

    so_name = m.group(1).split('/')[-1]
    offset_str = m.group(2)
    cache_key = (so_name, offset_str)
    if cache_key in _so_symbol_cache:
        return _so_symbol_cache[cache_key]

    import subprocess, os
    target_addr = int(offset_str, 16)

    # 搜索本地 SO 文件（直接检查已知路径，不用 os.walk 避免性能问题）
    so_file = None
    import glob
    for search_dir in _SO_SEARCH_DIRS:
        # 直接在目录中查找
        candidate = os.path.join(search_dir, so_name)
        if os.path.isfile(candidate):
            so_file = candidate
            break
        # 在子目录中查找（限制深度）
        for candidate in glob.glob(os.path.join(search_dir, '**', so_name), recursive=True):
            if os.path.isfile(candidate):
                # 验证不是 stripped 版本
                try:
                    result = subprocess.run(['nm', candidate], capture_output=True, text=True, timeout=10)
                    if result.stdout.strip():
                        so_file = candidate
                        break
                except Exception:
                    continue
        if so_file:
            break

    if not so_file:
        _so_symbol_cache[cache_key] = sym
        return sym

    # 用 nm 找最近的符号
    try:
        result = subprocess.run(['nm', so_file], capture_output=True, text=True, timeout=30)
        nearest_sym = None
        nearest_addr = 0
        for line in result.stdout.strip().split('\n'):
            parts = line.split()
            if len(parts) >= 3:
                try:
                    addr = int(parts[0], 16)
                    if addr <= target_addr and addr > nearest_addr:
                        nearest_addr = addr
                        nearest_sym = ' '.join(parts[2:])
                except ValueError:
                    continue
        if nearest_sym:
            # 简单 demangle: 尝试 c++filt，失败时手动解析
            try:
                filt_result = subprocess.run(
                    ['c++filt', nearest_sym], capture_output=True, text=True, timeout=5)
                resolved = filt_result.stdout.strip()
            except Exception:
                resolved = nearest_sym
            # 如果 c++filt 没有变化（无法处理 lambda），手动解析 mangled name
            if resolved == nearest_sym and nearest_sym.startswith('_Z'):
                resolved = _simple_demangle(nearest_sym)
            offset = target_addr - nearest_addr
            if offset > 0:
                resolved = f"{resolved} (+{offset}B)"
            _so_symbol_cache[cache_key] = resolved
            return resolved
    except Exception:
        pass

    _so_symbol_cache[cache_key] = sym
    return sym


def _so_short_name(lib_path: str) -> str:
    if not lib_path:
        return '(unknown)'
    base = lib_path.split('/')[-1]
    if base.startswith('lib') and '.' in base:
        return base
    if '.hap' in base or '.hsp' in base:
        return 'entry.hap'
    return base


def _match_module_group(so_name: str, native_groups: list) -> str:
    for group in native_groups:
        for so_pattern in group['sos']:
            if so_pattern in so_name:
                return group['name']
    if 'data/storage/el1/bundle' in so_name or '.hap' in so_name:
        return '其他应用库'
    if '/system/' in so_name:
        return '系统库'
    return '其他'


def _extract_entry_package(attr_sym: str) -> str:
    """Extract business package name from entry.hap attribution symbol.

    attr_sym format: [url:entry|package|version|file:line:col]
    or: [url:@jd-oh/package|version|file:line:col]
    Returns package name, or '(unsymbolized)' if no url found.
    """
    if not attr_sym:
        return '(unsymbolized)'
    m = re.search(r'\[url:[^|]+\|([^|]+)\|', attr_sym)
    if m:
        pkg = m.group(1)
        if pkg == 'entry':
            return 'entry 自身'
        return pkg
    return '(unsymbolized)'


def _match_entry_hap_module_group(display_name: str, lib_path: str,
                                  native_groups: list) -> str:
    """Match module group for entry.hap business package rows.

    display_name format: 'entry.hap | package' or 'entry.hap | 其他'
    """
    if display_name.startswith('entry.hap |'):
        pkg_part = display_name.split('|', 1)[1].strip() if '|' in display_name else ''
        # Check if package matches any module group SO pattern
        for group in native_groups:
            for so_pattern in group['sos']:
                if so_pattern in pkg_part:
                    return group['name']
        # TN framework packages
        tn_patterns = ['silktaronativelib', 'silktnjdmalladapter',
                       'taro_native', 'SilkTaroKit']
        for pat in tn_patterns:
            if pat in pkg_part:
                return 'TN 框架'
        # IJK player
        if 'hmplayer' in pkg_part or 'ijkplayer' in pkg_part:
            return 'IJK 媒体'
        # WebView
        if 'arkweb' in pkg_part or 'web' in pkg_part.lower():
            return 'WebView'
        return 'entry.hap'
    # Non-entry.hap: use regular matching
    return _match_module_group(lib_path, native_groups)


def _match_arkts_package(pkg_name: str, arkts_groups: list) -> str:
    for group in arkts_groups:
        for prefix in group['prefixes']:
            if pkg_name.startswith(prefix):
                return group['name']
    return '其他'


class ClusterAttributionAnalyzer:

    def __init__(self, db_path: str, hidumper_path: str,
                 output_path: str, config_path: str,
                 target_pid: int = None,
                 peak_strategy: str = 'pss_max',
                 smaps_detail_path: str = None,
                 verbose: bool = True):
        self.db_path = db_path
        self.hidumper_path = hidumper_path
        self.output_path = output_path
        self.target_pid = target_pid
        self.peak_strategy = peak_strategy
        self.smaps_detail_path = smaps_detail_path
        self.smaps_detail_data = []
        self.verbose = verbose

        with open(config_path) as f:
            self.config = json.load(f)

        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute("PRAGMA cache_size = -2000000")
        self.cursor.execute("PRAGMA temp_store = FILE")

        self.temp_db_path = db_path + '.cluster_temp'
        # Clean up stale temp database from previous run
        if os.path.exists(self.temp_db_path):
            os.remove(self.temp_db_path)
        self.cursor.execute(
            f"ATTACH DATABASE '{self.temp_db_path}' AS temp_db")

        self.hidumper_data = []
        self.peak_info = {}
        self.peak_ts_ns = 0
        self.clock_snapshot = {}
        self.trace_range = (0, 0)

    # ── Data Loading ──

    def _load_smaps_detail(self):
        if not self.smaps_detail_path:
            return
        if self.verbose:
            print(f"加载 smaps 详细数据: {self.smaps_detail_path}")
        import csv as _csv
        try:
            with open(self.smaps_detail_path, 'r') as f:
                reader = _csv.DictReader(f)
                for row in reader:
                    try:
                        self.smaps_detail_data.append({
                            'timestamp': int(row['timestamp']),
                            'name': row['name'],
                            'pss_kb': int(row.get('pss_kb', 0)),
                            'rss_kb': int(row.get('rss_kb', 0)),
                            'size_kb': int(row.get('size_kb', 0)),
                            'swap_kb': int(row.get('swap_kb', 0)),
                            'swap_pss_kb': int(row.get('swap_pss_kb', 0)),
                            'segments': int(row.get('segments', 0)),
                        })
                    except (ValueError, KeyError):
                        continue
            if self.verbose:
                print(f"  样本数: {len(self.smaps_detail_data)}")
        except Exception as e:
            if self.verbose:
                print(f"  警告: 无法加载 smaps 详细数据: {e}")

    def _get_peak_smaps(self):
        """Get smaps data closest to peak timestamp"""
        if not self.smaps_detail_data:
            return []
        peak_ts_ms = self.peak_info.get('timestamp', 0)
        timestamps = sorted(set(e['timestamp'] for e in self.smaps_detail_data))
        if not timestamps:
            return []
        closest_ts = min(timestamps, key=lambda x: abs(x - peak_ts_ms))
        return [e for e in self.smaps_detail_data if e['timestamp'] == closest_ts]

    def _simplify_smaps_name(self, name):
        if '.db.map' in name or 'preferences' in name.lower():
            return '.db.map (Preferences)'
        if name.endswith('.db-shm'):
            return '.db-shm (SQLite SHM)'
        if name.endswith('.db-wal'):
            return '.db-wal (SQLite WAL)'
        if 'icudt' in name:
            return 'icudt74l.dat (ICU)'
        if 'UnifiedResource' in name:
            return 'UnifiedResource'
        return name

    def _describe_smaps_entry(self, name):
        if 'ashmem' in name:
            return '共享内存'
        if '.db' in name:
            return '数据库文件'
        if '.res' in name:
            return '资源文件'
        return ''

    def _load_hidumper(self):
        if self.verbose:
            print(f"加载 hidumper: {self.hidumper_path}")
        with open(self.hidumper_path) as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    pss_val = row.get('pss_total') or row.get('pss_kb', 0)
                    self.hidumper_data.append({
                        'timestamp': int(float(row['timestamp'])),
                        'pss_kb': int(float(pss_val)),
                        'native_heap_kb': int(float(row.get('native_heap_pss', 0))),
                        'arkts_heap_kb': int(float(row.get('arkts_heap', 0))),
                        'so_size_kb': int(float(row.get('so_size', 0))),
                        'filepage_other_kb': int(float(row.get('filepage_other', 0))),
                        'gl_size_kb': int(float(row.get('gl_size', 0))),
                        'graph_size_kb': int(float(row.get('graph_size', 0))),
                        'swap_kb': int(float(row.get('swap_total', 0))),
                        'anonpage_other_kb': int(float(row.get('anonpage_other', 0))),
                        'arkweb_pa_heap_kb': int(float(row.get('arkweb_pa_heap', 0))),
                    })
                except (ValueError, KeyError):
                    continue
        if self.verbose:
            print(f"  样本数: {len(self.hidumper_data)}")

    def _detect_peak(self):
        if not self.hidumper_data:
            raise ValueError("hidumper 数据为空")
        self.peak_info = max(self.hidumper_data, key=lambda x: x['pss_kb'])
        if self.verbose:
            print(f"  峰值 PSS: {self.peak_info['pss_kb'] / 1024:.2f} MB")

    def _load_clock(self):
        self.cursor.execute(
            "SELECT clock_name, ts FROM clock_snapshot "
            "WHERE clock_name IN ('boottime', 'realtime')")
        for row in self.cursor.fetchall():
            self.clock_snapshot[row[0]] = row[1]
        if 'boottime' not in self.clock_snapshot or \
           'realtime' not in self.clock_snapshot:
            raise ValueError("clock_snapshot 缺少 boottime/realtime")

    def _align_timestamp(self):
        hidumper_ts_ns = self.peak_info['timestamp'] * 1_000_000
        offset = self.clock_snapshot['realtime'] - \
            self.clock_snapshot['boottime']
        self.peak_ts_ns = hidumper_ts_ns - offset
        self.cursor.execute(
            "SELECT MIN(start_ts), MAX(start_ts) FROM native_hook")
        self.trace_range = self.cursor.fetchone()
        if self.verbose:
            print(f"  峰值 trace_ts: {self.peak_ts_ns:,} ns")

    # ── Temp Tables (reuse attribution logic) ──

    def _build_temp_tables(self):
        t0 = time.time()
        if self.verbose:
            print("构建临时表...")

        # E046: cc_evt 索引（33s for 45M rows）加速所有 callchain_id 查询
        # 不创建 addr 索引（30 min for 45M rows）——全表扫描 + Python 排序更快
        idx_t0 = time.time()
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_nh_cc_evt "
            "ON native_hook(callchain_id, event_type, start_ts)")
        self.conn.commit()
        if self.verbose:
            print(f"  cc_evt 索引已创建 ({time.time() - idx_t0:.1f}s)")

        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_peak_chains")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_peak_chains AS
            SELECT DISTINCT callchain_id FROM native_hook WHERE start_ts <= ?
        """, (self.peak_ts_ns,))
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_pc "
            "ON temp_peak_chains(callchain_id)")

        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_addr_stats")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_addr_stats AS
            SELECT addr,
                SUM(CASE WHEN event_type IN (
                    'AllocEvent', 'ARKTS_HEAP_Alloc_Event', 'ION_Alloc_Event',
                    'GPU_GLES_Alloc_Event', 'GPU_VK_Alloc_Event',
                    'JS_HEAP_Alloc_Event'
                ) THEN heap_size ELSE 0 END) as alloc_size,
                SUM(CASE WHEN event_type IN (
                    'FreeEvent', 'ARKTS_HEAP_Free_Event', 'ION_Free_Event',
                    'GPU_GLES_Free_Event', 'GPU_VK_Free_Event',
                    'JS_HEAP_Free_Event'
                ) THEN heap_size ELSE 0 END) as free_size
            FROM native_hook WHERE start_ts <= ?
            GROUP BY addr
        """, (self.peak_ts_ns,))
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_as "
            "ON temp_addr_stats(addr)")

        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_addr_last_alloc")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_addr_last_alloc AS
            SELECT addr, callchain_id FROM (
                SELECT addr, callchain_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY addr ORDER BY start_ts DESC
                    ) as rn
                FROM native_hook
                WHERE event_type IN (
                    'AllocEvent', 'ARKTS_HEAP_Alloc_Event', 'ION_Alloc_Event',
                    'GPU_GLES_Alloc_Event', 'GPU_VK_Alloc_Event',
                    'JS_HEAP_Alloc_Event'
                ) AND start_ts <= ?
            ) WHERE rn = 1
        """, (self.peak_ts_ns,))
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_ala "
            "ON temp_addr_last_alloc(addr)")

        # Pre-compute alloc type addrs
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_alloc_type_addrs")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_alloc_type_addrs AS
            SELECT DISTINCT addr, event_type FROM native_hook
            WHERE event_type IN (
                'AllocEvent', 'ION_Alloc_Event',
                'GPU_GLES_Alloc_Event', 'GPU_VK_Alloc_Event',
                'JS_HEAP_Alloc_Event'
            ) AND start_ts <= ?
        """, (self.peak_ts_ns,))
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_ata "
            "ON temp_alloc_type_addrs(event_type, addr)")

        # Build unreleased per type (non-ARKTS)
        for alloc_type, free_type, label in MEMORY_TYPES:
            if label == 'ARKTS Heap':
                continue
            safe = label.replace(' ', '_').replace('(', '').replace(')', '')
            tbl = f"temp_db.temp_unreleased_{safe}"
            self.cursor.execute(f"DROP TABLE IF EXISTS {tbl}")
            self.cursor.execute(f"""
                CREATE TABLE {tbl} AS
                SELECT a.addr, la.callchain_id,
                    a.alloc_size - a.free_size as unreleased_size
                FROM temp_db.temp_addr_stats a
                JOIN temp_db.temp_addr_last_alloc la ON a.addr = la.addr
                JOIN temp_db.temp_alloc_type_addrs ata
                  ON a.addr = ata.addr AND ata.event_type = ?
                WHERE a.alloc_size > a.free_size
            """, (alloc_type,))
            self.cursor.execute(
                f"CREATE INDEX IF NOT EXISTS temp_db.idx_unr_{safe} "
                f"ON temp_unreleased_{safe}(callchain_id)")

        # Native attribution (penetration)
        self._build_native_attribution()

        # ARKTS attribution (by package)
        self._build_arkts_attribution()

        # ARKTS Heap: Python-side matching (E029/E032 safe)
        # Must come after ARKTS attribution for AllocEvent fallback
        self._compute_arkts_unreleased()

        # Pre-compute entry functions (depth=0) for all peak callchains
        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_entry_functions")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_entry_functions AS
            SELECT nhf.callchain_id,
                   dd_sym.data as entry_sym,
                   dd_file.data as entry_lib
            FROM native_hook_frame nhf
            INNER JOIN temp_db.temp_peak_chains tpc
              ON nhf.callchain_id = tpc.callchain_id
            LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            LEFT JOIN data_dict dd_file ON nhf.file_id = dd_file.id
            WHERE nhf.depth = 0
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_ef "
            "ON temp_entry_functions(callchain_id)")

        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_alloc_type_addrs")
        self.conn.commit()
        if self.verbose:
            print(f"  临时表构建完成 ({time.time() - t0:.1f}s)")

    def _compute_arkts_unreleased(self):
        t0 = time.time()
        if self.verbose:
            print("  ARKTS Heap 地址匹配...")

        alloc_count = self.cursor.execute(
            "SELECT COUNT(*) FROM native_hook "
            "WHERE event_type = 'ARKTS_HEAP_Alloc_Event' AND start_ts <= ?",
            (self.peak_ts_ns,)).fetchone()[0]

        if alloc_count == 0:
            if self.verbose:
                print("    无 ARKTS_HEAP_Alloc_Event，回退到 AllocEvent + [url: 帧...")
            # 用 JOIN 代替 EXISTS，避免 12M 行扫描
            self.cursor.execute(
                "DROP TABLE IF EXISTS temp_db.temp_arkts_ccids")
            self.cursor.execute(
                "CREATE TABLE temp_db.temp_arkts_ccids AS "
                "SELECT DISTINCT callchain_id FROM temp_db.temp_arkts_attr")
            self.cursor.execute(
                "CREATE INDEX IF NOT EXISTS temp_db.idx_arkts_ccids "
                "ON temp_arkts_ccids(callchain_id)")
            self.conn.commit()

            alloc_count = self.cursor.execute(
                "SELECT COUNT(*) FROM native_hook nh "
                "INNER JOIN temp_db.temp_arkts_ccids ac "
                "ON nh.callchain_id = ac.callchain_id "
                "WHERE nh.event_type = 'AllocEvent' AND nh.start_ts <= ?",
                (self.peak_ts_ns,)).fetchone()[0]
            if alloc_count == 0:
                if self.verbose:
                    print("    无 ARKTS alloc 事件")
                self.cursor.execute(
                    "DROP TABLE IF EXISTS temp_db.temp_unreleased_ARKTS_Heap")
                self.cursor.execute("""
                    CREATE TABLE temp_db.temp_unreleased_ARKTS_Heap (
                        addr INTEGER, alloc_ts INTEGER,
                        unreleased_size INTEGER, callchain_id INTEGER
                    )
                """)
                self.conn.commit()
                return

            self.cursor.execute("""
                SELECT nh.addr, nh.start_ts, nh.heap_size, nh.callchain_id
                FROM native_hook nh
                INNER JOIN temp_db.temp_arkts_ccids ac
                  ON nh.callchain_id = ac.callchain_id
                WHERE nh.event_type = 'AllocEvent' AND nh.start_ts <= ?
                ORDER BY nh.addr, nh.start_ts
            """, (self.peak_ts_ns,))
            allocs = self.cursor.fetchall()

            self.cursor.execute("""
                SELECT nh.addr, nh.start_ts FROM native_hook nh
                WHERE nh.event_type = 'FreeEvent'
                ORDER BY nh.addr, nh.start_ts
            """)
            frees = self.cursor.fetchall()
        else:
            self.cursor.execute("""
                SELECT addr, start_ts, heap_size, callchain_id
                FROM native_hook
                WHERE event_type = 'ARKTS_HEAP_Alloc_Event' AND start_ts <= ?
                ORDER BY addr, start_ts
            """, (self.peak_ts_ns,))
            allocs = self.cursor.fetchall()

            self.cursor.execute("""
                SELECT addr, start_ts FROM native_hook
                WHERE event_type = 'ARKTS_HEAP_Free_Event' ORDER BY addr, start_ts
            """)
            frees = self.cursor.fetchall()

        free_by_addr = defaultdict(list)
        for addr, free_ts in frees:
            free_by_addr[addr].append(free_ts)
        for addr in free_by_addr:
            free_by_addr[addr].sort()

        end_ts = self.peak_ts_ns
        unreleased = []
        for addr, alloc_ts, heap_size, callchain_id in allocs:
            free_list = free_by_addr.get(addr)
            if free_list is None:
                unreleased.append(
                    (addr, alloc_ts, heap_size, callchain_id))
                continue
            idx = bisect.bisect_right(free_list, alloc_ts)
            if idx < len(free_list) and free_list[idx] <= end_ts:
                continue
            unreleased.append(
                (addr, alloc_ts, heap_size, callchain_id))

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_unreleased_ARKTS_Heap")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_unreleased_ARKTS_Heap (
                addr INTEGER, alloc_ts INTEGER,
                unreleased_size INTEGER, callchain_id INTEGER
            )
        """)
        self.cursor.executemany(
            "INSERT INTO temp_db.temp_unreleased_ARKTS_Heap "
            "VALUES (?, ?, ?, ?)", unreleased)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_unr_arkts "
            "ON temp_unreleased_ARKTS_Heap(callchain_id)")
        self.conn.commit()

        if self.verbose:
            total = sum(r[2] for r in unreleased) / 1024 / 1024
            print(f"    ARKTS: {len(unreleased):,} 地址, "
                  f"{total:.2f} MB ({time.time() - t0:.1f}s)")

    def _build_native_attribution(self):
        t0 = time.time()
        if self.verbose:
            print("  Native 穿透归属...")

        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_all_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_all_frames AS
            SELECT nhf.callchain_id, nhf.depth, nhf.file_id,
                   nhf.symbol_id,
                   dd_file.data as lib_path,
                   dd_sym.data as sym_data
            FROM native_hook_frame nhf
            INNER JOIN temp_db.temp_peak_chains tpc
              ON nhf.callchain_id = tpc.callchain_id
            LEFT JOIN data_dict dd_file ON nhf.file_id = dd_file.id
            LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_af "
            "ON temp_all_frames(callchain_id, depth)")

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_native_app_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_native_app_frames AS
            SELECT callchain_id, depth, file_id, lib_path
            FROM temp_db.temp_all_frames
            WHERE lib_path LIKE '%data/storage/el1/bundle/%'
               OR lib_path LIKE '%.hap' OR lib_path LIKE '%.hsp'
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_naf "
            "ON temp_native_app_frames(callchain_id, depth)")

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_native_top_app")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_native_top_app AS
            SELECT callchain_id, MIN(depth) as min_depth
            FROM temp_db.temp_native_app_frames GROUP BY callchain_id
        """)

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_native_attr_frame")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_native_attr_frame AS
            SELECT af.callchain_id, af.depth as attr_depth,
                   af.file_id as attr_file_id
            FROM temp_db.temp_native_app_frames af
            JOIN temp_db.temp_native_top_app ta
              ON af.callchain_id = ta.callchain_id
             AND af.depth = ta.min_depth
        """)

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_native_depth0")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_native_depth0 AS
            SELECT callchain_id, file_id as attr_file_id, 0 as attr_depth
            FROM temp_db.temp_all_frames
            WHERE depth = 0 AND callchain_id NOT IN (
                SELECT callchain_id FROM temp_db.temp_native_attr_frame)
        """)

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_native_attr_named")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_native_attr_named AS
            SELECT na.callchain_id, na.attr_file_id, na.attr_depth,
                   dd.data as attr_lib_name
            FROM (
                SELECT callchain_id, attr_file_id, attr_depth
                FROM temp_db.temp_native_attr_frame
                UNION ALL
                SELECT callchain_id, attr_file_id, attr_depth
                FROM temp_db.temp_native_depth0
            ) na
            JOIN data_dict dd ON na.attr_file_id = dd.id
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_natr "
            "ON temp_native_attr_named(callchain_id)")

        # Pre-compute attribution symbols
        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_attr_symbols")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_attr_symbols AS
            SELECT na.callchain_id, dd_sym.data as attr_sym
            FROM temp_db.temp_native_attr_named na
            LEFT JOIN native_hook_frame nhf
              ON nhf.callchain_id = na.callchain_id
             AND nhf.depth = na.attr_depth
            LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_asym "
            "ON temp_attr_symbols(callchain_id)")

        # Denormalized table: pre-join unreleased + attribution + symbols
        # Eliminates repeated JOINs in report generation (major perf win)
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_native_full")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_native_full AS
            SELECT u.callchain_id, u.addr, u.unreleased_size,
                   na.attr_file_id, na.attr_lib_name,
                   asym.attr_sym
            FROM temp_db.temp_unreleased_Native_Heap u
            JOIN temp_db.temp_native_attr_named na
              ON u.callchain_id = na.callchain_id
            LEFT JOIN temp_db.temp_attr_symbols asym
              ON u.callchain_id = asym.callchain_id
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_nfull_cc "
            "ON temp_native_full(callchain_id)")
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_nfull_lib "
            "ON temp_native_full(attr_lib_name)")
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_nfull_sym "
            "ON temp_native_full(attr_sym)")

        for tbl in ['temp_native_app_frames',
                     'temp_native_top_app', 'temp_native_attr_frame',
                     'temp_native_depth0']:
            self.cursor.execute(f"DROP TABLE IF EXISTS temp_db.{tbl}")
        self.conn.commit()
        if self.verbose:
            count = self.cursor.execute(
                "SELECT COUNT(*) FROM temp_db.temp_native_attr_named"
            ).fetchone()[0]
            print(f"    Native 归因: {count:,} 条 ({time.time() - t0:.1f}s)")

    def _build_arkts_attribution(self):
        t0 = time.time()
        if self.verbose:
            print("  ARKTS 归因...")

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_arkts_frames_all")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_arkts_frames_all AS
            SELECT nhf.callchain_id, nhf.depth, nhf.symbol_id,
                   dd_sym.data as symbol_data, dd_file.data as lib_path
            FROM native_hook_frame nhf
            JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            JOIN data_dict dd_file ON nhf.file_id = dd_file.id
            WHERE dd_sym.data LIKE '%[url:%'
              AND nhf.callchain_id IN (
                  SELECT callchain_id FROM temp_db.temp_peak_chains)
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_arkts_f "
            "ON temp_arkts_frames_all(callchain_id, depth)")

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_arkts_top_depth")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_arkts_top_depth AS
            SELECT callchain_id, MIN(depth) as min_depth
            FROM temp_db.temp_arkts_frames_all GROUP BY callchain_id
        """)

        self.cursor.execute(
            "DROP TABLE IF EXISTS temp_db.temp_arkts_attr")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_arkts_attr AS
            SELECT af.callchain_id, af.depth as attr_depth,
                   af.symbol_data, af.lib_path
            FROM temp_db.temp_arkts_frames_all af
            JOIN temp_db.temp_arkts_top_depth td
              ON af.callchain_id = td.callchain_id
             AND af.depth = td.min_depth
        """)
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_arkts_attr "
            "ON temp_arkts_attr(callchain_id)")

        for tbl in ['temp_arkts_frames_all', 'temp_arkts_top_depth']:
            self.cursor.execute(f"DROP TABLE IF EXISTS temp_db.{tbl}")
        self.conn.commit()
        if self.verbose:
            count = self.cursor.execute(
                "SELECT COUNT(*) FROM temp_db.temp_arkts_attr"
            ).fetchone()[0]
            print(f"    ARKTS 归因: {count:,} 条 ({time.time() - t0:.1f}s)")

    # ── Report Generation ──

    def generate_report(self):
        t0 = time.time()
        if self.verbose:
            print("\n生成报告...")

        # Read existing report to preserve manual edits
        manual_sections = []
        if os.path.exists(self.output_path):
            with open(self.output_path, 'r') as f:
                old_content = f.read()
            # Extract content between manual-analysis markers
            import re as _re
            manual_sections = _re.findall(
                r'<!-- manual-analysis-start -->\n(.*?)<!-- manual-analysis-end -->',
                old_content, _re.DOTALL)

        lines = []
        _sections = [
            ("header", lambda ls: self._gen_header(ls)),
            ("overview", lambda ls: self._gen_overview(ls)),
            ("gap", lambda ls: self._gen_gap_analysis(ls)),
            ("native_heap", lambda ls: self._gen_native_heap(ls, manual_sections)),
            ("arkts_heap", lambda ls: self._gen_arkts_heap(ls)),
            ("other_types", lambda ls: self._gen_other_types(ls, manual_sections)),
            ("optimization", lambda ls: self._gen_optimization(ls)),
        ]
        for name, fn in _sections:
            _t = time.time()
            fn(lines)
            if self.verbose:
                print(f"  §{name}: {time.time() - _t:.1f}s")

        with open(self.output_path, 'w') as f:
            f.write('\n'.join(lines))

        if self.verbose:
            print(f"  报告已写入: {self.output_path}")
            if manual_sections:
                print(f"  保留了 {len(manual_sections)} 段手动编辑内容")
            print(f"  总耗时: {time.time() - t0:.1f}s")

    def _gen_header(self, lines):
        peak_pss = self.peak_info['pss_kb'] / 1024
        trace_dur = (self.trace_range[1] - self.trace_range[0]) / 1e9
        peak_ts_ms = self.peak_info['timestamp']
        peak_dt = datetime.fromtimestamp(peak_ts_ms / 1000)
        peak_time_str = peak_dt.strftime('%Y-%m-%d %H:%M:%S')
        # Calculate relative time from trace start using trace time (boottime)
        peak_rel_sec = (self.peak_ts_ns - self.trace_range[0]) / 1e9
        lines.append("# 归因聚类分析报告")
        lines.append("")
        lines.append(f"> 数据源: `{self.db_path}`")
        lines.append(f"> 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"> 峰值策略: {self.peak_strategy}")
        lines.append(
            f"> 峰值时刻: trace 开始后 {peak_rel_sec:.2f} 秒 "
            f"({peak_time_str}) (PSS: {peak_pss:.2f} MB)")
        lines.append(f"> Trace 时长: {trace_dur:.2f} 秒")
        lines.append(
            f"> 配置: configs/module_groups.json")
        lines.append("")
        lines.append("---")
        lines.append("")

        # Section 0: 关键发现摘要
        lines.append("## 0. 关键发现摘要")
        lines.append("")
        lines.append(f"**峰值 PSS**：{peak_pss:.2f} MB")
        lines.append("")
        lines.append("> Top 5 优化方向和详细分析见 §12（优化路线图）、§3.3（Native Heap 联合模块分析）、§4.2（ARKTS Top 包深度分析）。")
        lines.append("")
        lines.append("---")
        lines.append("")

    def _gen_overview(self, lines):
        lines.append("## 1. 总览")
        lines.append("")
        lines.append(
            "| 内存类型 | 总分配 | 总释放 | **未释放** | 释放率 |")
        lines.append(
            "|---------|--------|--------|-----------|--------|")

        type_totals = {}
        for alloc_type, free_type, label in MEMORY_TYPES:
            safe = label.replace(' ', '_').replace(
                '(', '').replace(')', '')
            tbl = f"temp_db.temp_unreleased_{safe}"

            alloc_total = self.cursor.execute(f"""
                SELECT COALESCE(SUM(heap_size), 0)
                FROM native_hook
                WHERE event_type = ? AND start_ts <= ?
            """, (alloc_type, self.peak_ts_ns)).fetchone()[0]

            free_total = self.cursor.execute(f"""
                SELECT COALESCE(SUM(heap_size), 0)
                FROM native_hook
                WHERE event_type = ? AND start_ts <= ?
            """, (free_type, self.peak_ts_ns)).fetchone()[0]

            try:
                unreleased = self.cursor.execute(f"""
                    SELECT COALESCE(SUM(unreleased_size), 0)
                    FROM {tbl}
                """).fetchone()[0]
            except sqlite3.OperationalError:
                unreleased = 0

            alloc_mb = alloc_total / 1024 / 1024
            free_mb = free_total / 1024 / 1024
            unrel_mb = unreleased / 1024 / 1024
            rate = (free_total / alloc_total * 100) if alloc_total > 0 else 0
            type_totals[label] = unrel_mb

            lines.append(
                f"| {label} | {alloc_mb:.2f} MB | "
                f"{free_mb:.2f} MB | "
                f"**{unrel_mb:.2f} MB** | "
                f"{rate:.0f}% |")

        total_alloc_mb = sum(
            self.cursor.execute("""
                SELECT COALESCE(SUM(heap_size), 0)
                FROM native_hook
                WHERE event_type = ? AND start_ts <= ?
            """, (at, self.peak_ts_ns)).fetchone()[0] / 1024 / 1024
            for at, _, _ in MEMORY_TYPES)
        total_free_mb = sum(
            self.cursor.execute("""
                SELECT COALESCE(SUM(heap_size), 0)
                FROM native_hook
                WHERE event_type = ? AND start_ts <= ?
            """, (ft, self.peak_ts_ns)).fetchone()[0] / 1024 / 1024
            for _, ft, _ in MEMORY_TYPES)
        total_unrel_mb = sum(type_totals.values())
        total_rate = (total_free_mb / total_alloc_mb * 100) if total_alloc_mb > 0 else 0

        # Non-trace types from hidumper
        so_size_mb = self.peak_info.get('so_size_kb', 0) / 1024
        filepage_mb = self.peak_info.get('filepage_other_kb', 0) / 1024
        swap_mb = self.peak_info.get('swap_kb', 0) / 1024
        anonpage_mb = self.peak_info.get('anonpage_other_kb', 0) / 1024
        arkweb_pa_mb = self.peak_info.get('arkweb_pa_heap_kb', 0) / 1024
        lines.append(
            f"| filepage other | {filepage_mb:.2f} MB | — | "
            f"**{filepage_mb:.2f} MB** | — |")
        lines.append(
            f"| SO 代码段映射 | {so_size_mb:.2f} MB | — | "
            f"**{so_size_mb:.2f} MB** | — |")
        lines.append(
            f"| Swap | {swap_mb:.2f} MB | — | "
            f"**{swap_mb:.2f} MB** | — |")
        lines.append(
            f"| AnonPage Other | {anonpage_mb:.2f} MB | — | "
            f"**{anonpage_mb:.2f} MB** | — |")
        lines.append(
            f"| ArkWeb PA Heap | {arkweb_pa_mb:.2f} MB | — | "
            f"**{arkweb_pa_mb:.2f} MB** | — |")

        grand_alloc = total_alloc_mb + filepage_mb + so_size_mb + swap_mb + anonpage_mb + arkweb_pa_mb
        grand_free = total_free_mb
        grand_unrel = total_unrel_mb + filepage_mb + so_size_mb + swap_mb + anonpage_mb + arkweb_pa_mb
        grand_rate = (grand_free / grand_alloc * 100) if grand_alloc > 0 else 0
        lines.append(
            f"| **合计** | **{grand_alloc:.2f} MB** | "
            f"**{grand_free:.2f} MB** | "
            f"**{grand_unrel:.2f} MB** | "
            f"{grand_rate:.0f}% |")

        lines.append("")
        peak_pss = self.peak_info['pss_kb'] / 1024
        so_size = self.peak_info.get('so_size_kb', 0) / 1024
        filepage = self.peak_info.get(
            'filepage_other_kb', 0) / 1024
        swap = self.peak_info.get('swap_kb', 0) / 1024
        lines.append(
            f"峰值时刻 PSS: {peak_pss:.2f} MB")
        lines.append("")
        lines.append("---")
        lines.append("")

    def _gen_gap_analysis(self, lines):
        lines.append("## 2. 差距分析")
        lines.append("")
        lines.append("解释归因报告与 hidumper PSS 之间的差异。")
        lines.append("")

        total_unreleased = 0
        for _, _, label in MEMORY_TYPES:
            safe = label.replace(' ', '_').replace(
                '(', '').replace(')', '')
            tbl = f"temp_db.temp_unreleased_{safe}"
            total_unreleased += self.cursor.execute(f"""
                SELECT COALESCE(SUM(unreleased_size), 0)
                FROM {tbl}
            """).fetchone()[0] / 1024 / 1024

        so_size = self.peak_info.get('so_size_kb', 0) / 1024
        filepage = self.peak_info.get(
            'filepage_other_kb', 0) / 1024
        swap = self.peak_info.get('swap_kb', 0) / 1024
        anonpage = self.peak_info.get('anonpage_other_kb', 0) / 1024
        arkweb_pa = self.peak_info.get('arkweb_pa_heap_kb', 0) / 1024
        peak_pss = self.peak_info['pss_kb'] / 1024
        grand_total = total_unreleased + so_size + filepage + swap + anonpage + arkweb_pa

        lines.append("### 2.1 数据对比")
        lines.append("")
        lines.append("| 指标 | 数值 |")
        lines.append("|------|------|")
        lines.append(f"| hidumper PSS 峰值 | {peak_pss:.2f} MB |")
        lines.append(
            f"| 归因报告总计 | {grand_total:.2f} MB |")
        gap = peak_pss - grand_total
        gap_pct = gap / peak_pss * 100 if peak_pss > 0 else 0
        lines.append(f"| 差距 | {gap:.2f} MB ({gap_pct:.1f}%) |")
        lines.append("")

        lines.append("### 2.2 差距来源")
        lines.append("")
        lines.append("| 来源 | 估算 | 说明 |")
        lines.append("|------|------|------|")
        lines.append(
            "| **分配器元数据** | ~60-80 MB | "
            "jemalloc 内部结构，hook 无法捕获 |")
        lines.append(
            "| **内存碎片** | ~20-40 MB | "
            "分配器预留但未完全使用的页面 |")
        lines.append(
            "| **Hook 安装前的极早期分配** | ~0-10 MB | "
            "startup_mode 下 hook 库加载前仍有微小窗口 |")
        lines.append(
            f"| SO 代码段映射 | {so_size:.2f} MB | "
            "已加载 SO 的代码段 PSS |")
        lines.append(
            f"| 文件页 | {filepage:.2f} MB | "
            "文件映射页 |")
        lines.append(
            f"| Swap | {swap:.2f} MB | "
            "Swap PSS |")
        lines.append("")
        lines.append("---")
        lines.append("")

    def _gen_native_heap(self, lines, manual_sections=None):
        lines.append("## 3. Native Heap 归因")
        lines.append("")

        # 3.1 Top SO
        lines.append("### 3.1 Top SO 库")
        lines.append("")
        lines.append(
            "| 排名 | SO 库 | **未释放** | 占比 | 模块组 |")
        lines.append(
            "|------|-------|--------|------|--------|")

        so_data_raw = self.cursor.execute("""
            SELECT dd.data as lib_path,
                   COALESCE(SUM(nf.unreleased_size), 0) as total,
                   COUNT(*) as addr_cnt
            FROM temp_db.temp_native_full nf
            JOIN data_dict dd ON nf.attr_file_id = dd.id
            GROUP BY dd.data
            ORDER BY total DESC
        """).fetchall()

        total_native = self.cursor.execute("""
            SELECT COALESCE(SUM(unreleased_size), 0)
            FROM temp_db.temp_native_full
        """).fetchone()[0]

        native_groups = self.config.get('native_module_groups', [])

        # For entry.hap, break down by business package extracted from attr_sym
        entry_hap_rows = []
        other_so_rows = []
        for lib_path, total, cnt in so_data_raw:
            if 'entry.hap' in lib_path and total > 0:
                entry_hap_rows.append((lib_path, total, cnt))
            else:
                other_so_rows.append((lib_path, total, cnt))

        entry_expanded = []
        if entry_hap_rows:
            pkg_data = self.cursor.execute("""
                SELECT nf.attr_sym,
                       SUM(nf.unreleased_size) as total,
                       COUNT(*) as addr_cnt
                FROM temp_db.temp_native_full nf
                JOIN data_dict dd ON nf.attr_file_id = dd.id
                WHERE dd.data LIKE '%/entry.hap'
                GROUP BY nf.attr_sym
                ORDER BY total DESC
            """).fetchall()

            pkg_groups = defaultdict(lambda: {'total': 0, 'cnt': 0})
            for sym, sym_total, sym_cnt in pkg_data:
                pkg = _extract_entry_package(sym)
                pkg_groups[pkg]['total'] += sym_total
                pkg_groups[pkg]['cnt'] += sym_cnt

            for pkg, data in sorted(pkg_groups.items(),
                                    key=lambda x: -x[1]['total']):
                display_name = f'entry.hap | {pkg}'
                entry_expanded.append(
                    (display_name, data['total'], data['cnt']))

        ENTRY_MAX_ROWS = 8
        if len(entry_expanded) > ENTRY_MAX_ROWS:
            entry_shown = entry_expanded[:ENTRY_MAX_ROWS]
            entry_other_total = sum(
                t for _, t, _ in entry_expanded[ENTRY_MAX_ROWS:])
            entry_other_cnt = sum(
                c for _, _, c in entry_expanded[ENTRY_MAX_ROWS:])
            entry_shown.append(
                ('entry.hap | 其他', entry_other_total, entry_other_cnt))
            entry_expanded = entry_shown

        so_data = entry_expanded + [
            (lp, t, c) for lp, t, c in other_so_rows]
        so_data.sort(key=lambda x: x[1], reverse=True)
        so_data = so_data[:20]

        top_total = 0
        for i, (display_name, total, cnt) in enumerate(so_data):
            if display_name.startswith('entry.hap |'):
                so_name = display_name
                lib_path_for_group = 'entry.hap'
            else:
                so_name = _so_short_name(display_name)
                lib_path_for_group = display_name
            mb = total / 1024 / 1024
            pct = total / total_native * 100 if total_native > 0 else 0
            group = _match_entry_hap_module_group(
                so_name, lib_path_for_group, native_groups)
            so_name_esc = so_name.replace('|', '\\|')
            lines.append(
                f"| {i+1} | {so_name_esc} | **{mb:.2f} MB** | "
                f"{pct:.1f}% | {group} |")
            top_total += total
        top_mb = top_total / 1024 / 1024
        top_pct = top_total / total_native * 100 if total_native > 0 else 0
        total_mb = total_native / 1024 / 1024
        lines.append(
            f"| | **Top {len(so_data)} 合计** | "
            f"**{top_mb:.2f} MB** | **{top_pct:.1f}%** | |")
        lines.append(f"> Native Heap 总未释放：{total_mb:.2f} MB")
        lines.append("")

        # Compute group stats for joint analysis (no 3.2 table output)
        group_stats = defaultdict(
            lambda: {'total': 0, 'sos': set()})
        for display_name, total, cnt in so_data:
            if display_name.startswith('entry.hap |'):
                group = _match_entry_hap_module_group(
                    display_name, 'entry.hap', native_groups)
                group_stats[group]['sos'].add(display_name)
            else:
                so_name = _so_short_name(display_name)
                group = _match_module_group(
                    display_name, native_groups)
                if group == '其他应用库' and 'entry.hap' in display_name:
                    group = 'entry.hap'
                group_stats[group]['sos'].add(so_name)
            group_stats[group]['total'] += total

        # 3.2 联合模块分析 and 3.3 显著调用链
        # Use separate buffers to control output order: 3.2 (joint analysis) first, then 3.3 (significant callchains)
        displayed_cc_ids = set()  # Track callchain IDs shown in 3.2 deep analysis for dedup in 3.3
        lines_joint = []  # Buffer for 3.2 联合模块分析
        lines_sig = []    # Buffer for 3.3 显著调用链

        total_thresh = 5 * 1024 * 1024  # 5 MB
        single_thresh = self.config.get(
            'thresholds', {}).get(
            'native_single_large_kb', 512) * 1024

        # 3.2 Joint module analysis (exclude system infrastructure - no app-level guidance)
        lines_joint.append("### 3.2 联合模块分析")
        lines_joint.append("")

        top_groups = sorted(
            [g for g in group_stats.keys()
             if g not in ('系统基础设施', '系统库')],
            key=lambda x: group_stats[x]['total'],
            reverse=True)[:3]
        for group in top_groups:
            stats = group_stats[group]
            mb = stats['total'] / 1024 / 1024
            pct = stats['total'] / total_native * 100 if total_native > 0 else 0
            sos_str = ', '.join(
                s.replace('|', '\\|') if '|' in s else s
                for s in sorted(stats['sos']))

            # Build SO filter using nf.* (temp_native_full denormalized table)
            entry_sos = [s for s in stats['sos']
                         if s.startswith('entry.hap |')]
            other_sos = [s for s in stats['sos']
                         if not s.startswith('entry.hap |')]
            filter_parts = []
            entry_sym_filters = []
            for s in entry_sos:
                pkg = s.split('|', 1)[1].strip() if '|' in s else ''
                if pkg == 'entry 自身':
                    entry_sym_filters.append(
                        "nf.attr_sym LIKE '%[url:entry|entry|%'")
                elif pkg and pkg != '其他':
                    entry_sym_filters.append(
                        f"nf.attr_sym LIKE '%|{pkg}|%'")
            if entry_sym_filters:
                filter_parts.append(
                    "(nf.attr_lib_name LIKE '%/entry.hap' AND ("
                    + " OR ".join(entry_sym_filters) + "))")
            elif entry_sos:
                filter_parts.append("nf.attr_lib_name LIKE '%/entry.hap'")
            for s in other_sos:
                filter_parts.append(f"nf.attr_lib_name LIKE '%{s}%'")
            so_filter = " OR ".join(filter_parts) if filter_parts else "1=1"

            # Get alloc total for release rate
            group_alloc = self.cursor.execute(f"""
                SELECT COALESCE(SUM(nh.heap_size), 0)
                FROM native_hook nh
                JOIN temp_db.temp_native_full nf ON nh.callchain_id = nf.callchain_id
                WHERE nh.event_type = 'AllocEvent' AND nh.start_ts <= ?
                  AND ({so_filter})
            """, (self.peak_ts_ns,)).fetchone()[0]
            release_rate = (group_alloc - stats['total']) / group_alloc * 100 if group_alloc > 0 else 0

            lines_joint.append(f"#### {group}（{mb:.2f} MB，占 {pct:.1f}%）")
            lines_joint.append("")
            lines_joint.append(f"**SO**：{sos_str}")
            lines_joint.append(f"**释放率**：{release_rate:.1f}%")
            lines_joint.append("")

            # Aggregate by attribution function
            func_data = self.cursor.execute(f"""
                SELECT nf.attr_sym,
                       SUM(nf.unreleased_size) as total,
                       COUNT(*) as addr_cnt
                FROM temp_db.temp_native_full nf
                WHERE {so_filter}
                GROUP BY nf.attr_sym
                ORDER BY total DESC
            """).fetchall()

            lines_joint.append("**归因函数聚合**：")
            lines_joint.append("")
            lines_joint.append(
                "| 归因函数 | 未释放 MB | 占模块组 | 地址数 |")
            lines_joint.append(
                "|---------|----------|---------|--------|")

            func_total = sum(t for _, t, _ in func_data)
            shown_total = 0
            shown_cnt = 0
            for sym, total, cnt in func_data:
                func_mb = total / 1024 / 1024
                if func_mb < 1.0:
                    break
                if shown_cnt >= 5:
                    break
                func_pct = total / stats['total'] * 100 if stats['total'] > 0 else 0
                sym_s = sym[:120] if sym else '(unsymbolized)'
                lines_joint.append(
                    f"| {sym_s} | **{func_mb:.2f}** | "
                    f"{func_pct:.1f}% | {cnt} |")
                shown_total += total
                shown_cnt += 1

            other_total = stats['total'] - shown_total
            if other_total > 0 and len(func_data) > shown_cnt:
                other_pct = other_total / stats['total'] * 100 if stats['total'] > 0 else 0
                lines_joint.append(
                    f"| 其他 ({len(func_data)-shown_cnt} 个函数) | "
                    f"**{other_total / 1024 / 1024:.2f}** | "
                    f"{other_pct:.1f}% | — |")
            lines_joint.append("")

            # Size distribution
            lines_joint.append("**对象大小分布**：")
            lines_joint.append("")
            lines_joint.append(
                "| 类别 | 未释放 MB | 占比 |")
            lines_joint.append(
                "|------|----------|------|")

            for label, lo, hi in [("大对象(>=100KB)", 102400, 999999999),
                                  ("中等(1-100KB)", 1024, 102399),
                                  ("小对象(<1KB)", 0, 1023)]:
                sz_total = self.cursor.execute(f"""
                    SELECT COALESCE(SUM(nf.unreleased_size), 0)
                    FROM temp_db.temp_native_full nf
                    WHERE ({so_filter})
                      AND nf.unreleased_size >= ? AND nf.unreleased_size < ?
                """, (lo, hi)).fetchone()[0]
                sz_mb = sz_total / 1024 / 1024
                sz_pct = sz_total / stats['total'] * 100 if stats['total'] > 0 else 0
                lines_joint.append(
                    f"| {label} | {sz_mb:.2f} | {sz_pct:.1f}% |")
            lines_joint.append("")

            # Deep analysis on top functions (each > 5 MB, up to 3)
            for top_sym, top_total, top_cnt in func_data[:3]:
                if top_total <= 5 * 1024 * 1024:
                    break
                top_mb = top_total / 1024 / 1024

                lines_joint.append(f"**深度拆解：{top_sym[:120] if top_sym else '(unsymbolized)'}（{top_mb:.2f} MB，{top_cnt} 个地址）**")
                lines_joint.append("")

                # Get ALL callchains for this function with their totals
                all_ccs = self.cursor.execute(f"""
                    SELECT nf.callchain_id, SUM(nf.unreleased_size) as total,
                           COUNT(*) as cnt
                    FROM temp_db.temp_native_full nf
                    WHERE ({so_filter}) AND nf.attr_sym = ?
                    GROUP BY nf.callchain_id
                    ORDER BY total DESC
                """, (top_sym,)).fetchall()

                # Track all callchain IDs in this deep analysis for dedup in 3.3
                for cc_row in all_ccs:
                    displayed_cc_ids.add(cc_row[0])

                cc_count = len(all_ccs)
                if cc_count == 0:
                    lines_joint.append("- 无调用链数据")
                    lines_joint.append("")
                elif cc_count == 1:
                    # Only one callchain - show it directly
                    cc_id, cc_total, cc_cnt = all_ccs[0]
                    displayed_cc_ids.add(cc_id)
                    lines_joint.append(f"- 仅 1 条调用链（cc={cc_id}），未释放 {cc_total/1024/1024:.2f} MB")
                    lines_joint.append("")
                    lines_joint.append("```")
                    for depth, lib, sym in self.cursor.execute("""
                        SELECT nhf.depth, nhf.lib_path as lib, nhf.sym_data as sym
                        FROM temp_db.temp_all_frames nhf
                        WHERE nhf.callchain_id = ?
                        ORDER BY nhf.depth
                    """, (cc_id,)):
                        lib_s = lib.split('/')[-1] if lib else '?'
                        sym_s = sym if sym else '(unsymbolized)'
                        lines_joint.append(f"  d={depth}: {lib_s} | {sym_s}")
                    lines_joint.append("```")
                    lines_joint.append("")
                else:
                    # Multiple callchains - find common path FROM ATTRIBUTION FRAME toward malloc
                    top_ccs = all_ccs[:500]
                    cc_ids = [c[0] for c in top_ccs]

                    # Get frames for all these callchains
                    cc_frames = {}  # cc_id → [(depth, lib, sym), ...]
                    batch_size = 900
                    for batch_start in range(0, len(cc_ids), batch_size):
                        batch = cc_ids[batch_start:batch_start+batch_size]
                        placeholders = ','.join('?' * len(batch))
                        for cc_id, depth, lib, sym in self.cursor.execute(f"""
                            SELECT nhf.callchain_id, nhf.depth,
                                   nhf.lib_path as lib, nhf.sym_data as sym
                            FROM temp_db.temp_all_frames nhf
                            WHERE nhf.callchain_id IN ({placeholders})
                            ORDER BY nhf.callchain_id, nhf.depth
                        """, batch):
                            if cc_id not in cc_frames:
                                cc_frames[cc_id] = []
                            cc_frames[cc_id].append((depth, lib, sym))

                    cc_totals = {c[0]: c[1] for c in top_ccs}
                    cc_addrs = {c[0]: c[2] for c in top_ccs}

                    # For each callchain, extract frames BELOW the attribution frame
                    # (from attr_depth+1 toward malloc, i.e. deeper frames)
                    # The attribution frame is the frame matching the top_sym
                    cc_subpaths = {}  # cc_id → [(lib, sym), ...] (from attr+1 to malloc)
                    for cc_id, frames in cc_frames.items():
                        attr_idx = None
                        for i, (depth, lib, sym) in enumerate(frames):
                            if sym and top_sym in sym:
                                attr_idx = i
                                break
                        if attr_idx is not None and attr_idx + 1 < len(frames):
                            # Extract frames from attr_idx+1 to end (toward malloc)
                            cc_subpaths[cc_id] = [
                                (lib, sym)
                                for _, lib, sym in frames[attr_idx+1:]
                            ]
                        else:
                            cc_subpaths[cc_id] = []

                    lines_joint.append(f"- 调用链数：{cc_count} 条（Top {len(top_ccs)} 覆盖 {sum(cc_totals.values()) / top_total * 100:.0f}% 内存）")
                    lines_joint.append("")

                    # Find common path from attribution frame toward malloc
                    subpaths_list = list(cc_subpaths.values())
                    if subpaths_list:
                        min_len = min(len(s) for s in subpaths_list) if subpaths_list else 0
                        common_len = 0
                        for d in range(min_len):
                            frames_at_d = set()
                            for subpath in subpaths_list:
                                frames_at_d.add(subpath[d])
                            if len(frames_at_d) == 1:
                                common_len = d + 1
                            else:
                                break

                        if common_len > 0:
                            lines_joint.append(f"- 调用链概要（公共路径 {common_len} 帧）：")
                            lines_joint.append("")
                            lines_joint.append("```")
                            for d in range(common_len):
                                lib, sym = subpaths_list[0][d]
                                lib_s = lib.split('/')[-1] if lib else '?'
                                sym_s = sym if sym else '(unsymbolized)'
                                sym_s = _resolve_so_symbol(lib or '', sym_s)
                                if sym_s and '[' in sym_s:
                                    func_part = sym_s.split('[')[0].strip()
                                    sym_display = func_part if func_part else sym_s[:120]
                                elif sym_s and '+0x' in sym_s:
                                    offset = sym_s.split('+0x')[-1] if '+0x' in sym_s else ''
                                    sym_display = f'+0x{offset}（未解析）' if offset else sym_s[:120]
                                else:
                                    sym_display = sym_s[:120] if sym_s else '?'
                                indent = "  " + "  " * d
                                arrow = "→ " if d > 0 else ""
                                lines_joint.append(f"{indent}{arrow}{lib_s} | {sym_display}")
                            lines_joint.append("```")
                            lines_joint.append("")
                            lines_joint.append(f"  调用链在此分叉 ↓")
                            lines_joint.append("")

                        # Branch analysis at divergence point
                        branch_idx = common_len
                        if branch_idx < min_len:
                            lines_joint.append(f"")
                            lines_joint.append(f"")

                            branches = defaultdict(lambda: {'total': 0, 'cnt': 0, 'ccs': 0})
                            for cc_id, subpath in cc_subpaths.items():
                                if branch_idx < len(subpath):
                                    key = subpath[branch_idx]
                                    branches[key]['total'] += cc_totals.get(cc_id, 0)
                                    branches[key]['cnt'] += cc_addrs.get(cc_id, 0)
                                    branches[key]['ccs'] += 1

                            sorted_branches = [(k, v) for k, v in sorted(
                                branches.items(), key=lambda x: x[1]['total'], reverse=True)
                                if v['total'] >= 1024]

                            lines_joint.append("| C++ 函数 | 未释放 MB | 地址数 | 调用链数 | 占比 |")
                            lines_joint.append("|---------|----------|--------|---------|------|")
                            for (lib, sym), stats in sorted_branches[:5]:
                                lib_s = lib.split('/')[-1] if lib else '?'
                                sym_s = sym if sym else '(unsymbolized)'
                                sym_s = _resolve_so_symbol(lib or '', sym_s)
                                if sym_s and '[' in sym_s:
                                    sym_display = sym_s.split('[')[0].strip()[:120]
                                    if not sym_display:
                                        sym_display = sym_s[:120]
                                elif sym_s and '+0x' in sym_s:
                                    offset = sym_s.split('+0x')[-1] if '+0x' in sym_s else ''
                                    if offset:
                                        sym_display = f'+0x{offset}（未解析）'
                                    else:
                                        sym_display = sym_s[:120]
                                else:
                                    sym_display = sym_s[:120] if sym_s else '?'
                                mb = stats['total'] / 1024 / 1024
                                pct = stats['total'] / top_total * 100 if top_total > 0 else 0
                                lines_joint.append(
                                    f"| {lib_s} \\| {sym_display} | "
                                    f"**{mb:.2f}** | {stats['cnt']} | "
                                    f"{stats['ccs']} | {pct:.1f}% |")

                            other_branches = sorted_branches[5:]
                            if other_branches:
                                other_total = sum(s['total'] for _, s in other_branches)
                                other_cnt = sum(s['cnt'] for _, s in other_branches)
                                other_pct = other_total / top_total * 100 if top_total > 0 else 0
                                lines_joint.append(
                                    f"| 其他 ({len(other_branches)} 个分支) | "
                                    f"**{other_total / 1024 / 1024:.2f}** | "
                                    f"{other_cnt} | {sum(s['ccs'] for _, s in other_branches)} | "
                                    f"{other_pct:.1f}% |")
                            lines_joint.append("")
                        elif common_len == 0:
                            lines_joint.append("- 归因帧下方无公共路径，调用链立即分叉")
                            lines_joint.append("")

                    # Churn analysis
                    total_alloc = 0
                    for cc_row in top_ccs[:100]:
                        total_alloc += self.cursor.execute("""
                            SELECT COUNT(*) FROM native_hook nh
                            WHERE nh.callchain_id = ? AND nh.event_type = 'AllocEvent'
                              AND nh.start_ts <= ?
                        """, (cc_row[0], self.peak_ts_ns)).fetchone()[0]
                    total_unreleased_addrs = sum(c[2] for c in top_ccs[:100])
                    if total_unreleased_addrs > 0:
                        overall_churn = total_alloc / total_unreleased_addrs
                        if overall_churn > 5:
                            lines_joint.append(f"- 频繁分配/释放（{total_alloc} 次分配 / {total_unreleased_addrs} 个未释放地址），优化应聚焦缓冲复用")
                        elif overall_churn < 2:
                            lines_joint.append(f"- 分配后基本不释放（{total_alloc} 次分配 / {total_unreleased_addrs} 个未释放地址），属于持久对象")
                        else:
                            lines_joint.append(f"- 分配/释放比 {overall_churn:.1f}（{total_alloc} 次分配 / {total_unreleased_addrs} 个未释放地址）")
                    lines_joint.append("")

                    # Auto-generated optimization conclusion based on deep analysis
                    _churn = overall_churn if 'overall_churn' in locals() else 0
                    lines_joint.append(f"**优化结论（{top_sym if top_sym else 'unknown'}）**：")
                    lines_joint.append("")
                    lines_joint.append(f"- 现象：{top_cnt} 个地址，平均 {top_total / top_cnt / 1024:.1f} KB/地址"
                                 f"{f'，分配后基本不释放' if total_unreleased_addrs > 0 and _churn < 2 else ''}"
                                 f"{f'，频繁分配/释放' if total_unreleased_addrs > 0 and _churn > 5 else ''}")

                    # Find the dominant branch
                    _branches = sorted_branches if 'sorted_branches' in locals() else []
                    if _branches:
                        dom_lib, dom_sym = _branches[0][0]
                        dom_stats = sorted_branches[0][1]
                        dom_pct = dom_stats['total'] / top_total * 100 if top_total > 0 else 0
                        dom_mb = dom_stats['total'] / 1024 / 1024
                        dom_sym_resolved = _resolve_so_symbol(dom_lib or '', dom_sym)
                        dom_sym_s = dom_sym_resolved if dom_sym_resolved else '(unsymbolized)'
                        dom_lib_s = dom_lib.split('/')[-1] if dom_lib else '?'
                        if dom_sym_s and '[' in dom_sym_s:
                            dom_func_name = dom_sym_s.split('[')[0].strip()
                            if not dom_func_name:
                                dom_func_name = dom_sym_s[:120]
                        elif dom_sym_s and '+0x' in dom_sym_s:
                            offset = dom_sym_s.split('+0x')[-1] if '+0x' in dom_sym_s else ''
                            dom_func_name = f'+0x{offset}（未解析）' if offset else dom_sym_s[:120]
                        else:
                            dom_func_name = dom_sym_s[:120] if dom_sym_s else '?'
                        lines_joint.append(f"- 主路径（{dom_pct:.1f}%，{dom_mb:.2f} MB）：{dom_lib_s} | {dom_func_name}")

                        # Derive cause from branch function name + source info
                        cause = ""
                        dom_lower = (dom_sym_resolved or dom_sym or '').lower()
                        # Extract source file from [url:] format
                        import re as _re
                        url_match = _re.search(r'\[url:[^|]+\|[^|]+\|[^|]+\|([^]|]+)', dom_sym or '')
                        source_file = url_match.group(1) if url_match else ''
                        source_short = source_file.split('/')[-1] if source_file else ''
                        func_name = dom_func_name

                        if 'setattribute' in dom_lower or 'setcommon' in dom_lower or 'setstack' in dom_lower:
                            cause = "渲染命令处理中为每个节点设置属性，libace_ndk 内部为每次属性设置分配小对象，随节点生命周期存活不释放"
                        elif 'createcard' in dom_lower or 'createtemplate' in dom_lower:
                            cause = "每次创建卡片容器都全量初始化子结构（回调桥、组件实例、模板解析），创建后不销毁"
                        elif 'uv_' in dom_lower or 'async' in dom_lower:
                            cause = "每个工作线程初始化 libuv 事件循环，uv handle 随线程存活不释放"
                        elif 'runevent' in dom_lower or 'event' in dom_lower:
                            cause = f"事件回调 {func_name}（{source_short}）触发分配，分配后不释放"
                        elif 'readfile' in dom_lower or 'read' in dom_lower:
                            cause = f"文件读取 {func_name}（{source_short}）触发分配，每次读取分配 buffer 且不释放"
                        elif 'handlebdc' in dom_lower or 'bdc' in dom_lower:
                            cause = f"{func_name} 处理 BDC 数据到达回调，回调中分配的对象随渲染生命周期存活"
                        elif 'posttask' in dom_lower or 'blockingqueue' in dom_lower:
                            cause = f"{func_name} 向阻塞队列投递任务，任务对象随队列存活"
                        elif dom_sym and '+0x' in dom_sym and dom_sym_resolved == dom_sym:
                            cause = f"未解析符号 {dom_func_name}，需检查 SO 符号表"
                        else:
                            cause = f"{func_name}（{source_short}）触发分配，分配后不释放"
                        lines_joint.append(f"- 原因：{cause}")

                        # Derive suggestion from cause
                        suggestion = ""
                        expected = top_mb * 0.3
                        if 'setattribute' in dom_lower or 'setcommon' in dom_lower or 'setstack' in dom_lower:
                            suggestion = f"渲染节点池化复用——已销毁节点回收属性数据结构供新节点复用，避免 libace_ndk 反复分配。预期 ~{expected:.0f} MB"
                        elif 'createcard' in dom_lower or 'createtemplate' in dom_lower:
                            suggestion = f"卡片容器复用——页面切换时重置状态复用已有容器，模板缓存避免重复解析。预期 ~{expected:.0f} MB"
                        elif 'uv_' in dom_lower or 'async' in dom_lower:
                            suggestion = f"限制工作线程数量或复用线程的 uv handle。预期 ~{expected:.0f} MB"
                        elif 'runevent' in dom_lower or 'event' in dom_lower:
                            suggestion = f"结合源码分析 {source_short} 中 {func_name} 的分配逻辑，考虑事件回调结果缓存或减少回调次数。预期 ~{expected:.0f} MB"
                        elif 'readfile' in dom_lower or 'read' in dom_lower:
                            suggestion = f"文件内容缓存——同一文件不应重复读取，读取结果缓存后复用。预期 ~{expected:.0f} MB"
                        elif 'handlebdc' in dom_lower or 'bdc' in dom_lower:
                            suggestion = f"查看 {func_name} 源码确认 BDC 回调中的对象是否有池化机会。预期 ~{expected:.0f} MB"
                        elif 'posttask' in dom_lower or 'blockingqueue' in dom_lower:
                            suggestion = f"任务队列对象复用——已处理完的任务对象回收供新任务复用。预期 ~{expected:.0f} MB"
                        elif dom_sym and '+0x' in dom_sym and dom_sym_resolved == dom_sym:
                            suggestion = f"符号 {dom_func_name} 未解析，需检查 SO 符号表或用 addr2line 手动定位。预期 ~{expected:.0f} MB"
                        else:
                            suggestion = f"结合源码分析 {source_short} 中 {func_name} 的分配逻辑，定位可复用/缓存的机会。预期 ~{expected:.0f} MB"
                        lines_joint.append(f"- 建议：{suggestion}")
                    lines_joint.append("")
                    lines_joint.append("")

            # Optimization direction summary (after deep analysis)
            lines_joint.append("**优化方向汇总**：")
            lines_joint.append("")

            pss_pct = mb / (self.peak_info['pss_kb'] / 1024) * 100
            if release_rate > 90:
                lines_joint.append(
                    f"> 释放率 {release_rate:.1f}%，"
                    f"{mb:.2f} MB 为活跃内存非泄漏。"
                    f"占 PSS 峰值 {pss_pct:.1f}%"
                    f"{'，非峰值优化重点' if pss_pct < 5 else ''}。")
            elif release_rate < 30:
                lines_joint.append(
                    f"> 释放率仅 {release_rate:.1f}%，"
                    f"存在泄漏风险，需重点关注。")
            else:
                lines_joint.append(
                    f"> 释放率 {release_rate:.1f}%，"
                    f"部分内存可回收。")
            lines_joint.append("")

            lines_joint.append(
                "| 优先级 | 方向 | 预期收益 | 可行性 | 说明 |")
            lines_joint.append(
                "|--------|------|---------|--------|------|")

            priority = 1
            for sym, total, cnt in func_data:
                func_mb = total / 1024 / 1024
                if func_mb < 1.0:
                    continue
                if priority > 5:
                    break

                sym_lower = (sym or '').lower()
                is_unsymbolized = (not sym) or sym.startswith('/') or '+0x' in sym
                is_system = '/system/' in (sym or '')

                if is_unsymbolized and sym and '/proc/' in sym:
                    display = sym.split('/')[-1] if '/' in sym else sym
                elif is_unsymbolized and sym and '/system/' in sym:
                    display = sym.split('/')[-1] if '/' in sym else sym
                else:
                    display = sym if sym else '(unsymbolized)'

                avg_sz = total / cnt if cnt > 0 else 0
                avg_kb = avg_sz / 1024
                phenomenon = (f"{func_mb:.2f} MB 未释放，{cnt} 个地址，"
                              f"平均 {avg_kb:.1f} KB/地址")

                if is_system or (is_unsymbolized and '/proc/' not in (sym or '')):
                    lines_joint.append(
                        f"| — | {display} | 无法优化 | — | "
                        f"{phenomenon}；系统库内部分配，应用无法控制 |")
                elif release_rate > 90:
                    expected = func_mb * 0.2
                    lines_joint.append(
                        f"| P{priority} | {display} | "
                        f"~{expected:.1f} MB | 低 | "
                        f"{phenomenon}；释放率 {release_rate:.0f}%，"
                        f"为活跃内存非泄漏，"
                        f"{'占 PSS 比重低，非优化重点' if func_mb < 10 else '可考虑缓冲复用减少峰值'} |")
                    priority += 1
                elif is_unsymbolized:
                    expected = func_mb * 0.3
                    # 尝试解析符号
                    resolved_display = _resolve_so_symbol('', display)
                    if resolved_display != display:
                        lines_joint.append(
                            f"| P{priority} | {resolved_display[:60]} | "
                            f"~{expected:.1f} MB | 中 | "
                            f"{phenomenon}；"
                            f"符号已解析，结合源码分析优化机会 |")
                    else:
                        lines_joint.append(
                            f"| P{priority} | {display} | "
                            f"~{expected:.1f} MB | 中 | "
                            f"{phenomenon}；"
                            f"符号未解析，需检查 SO 符号表 |")
                    priority += 1
                elif 'render' in sym_lower or 'layout' in sym_lower:
                    expected = func_mb * 0.3
                    cause = (f"渲染流程触发大量分配"
                             f"{'，小对象为主（频繁创建/销毁节点和属性）' if avg_kb < 1 else ''}"
                             f"{'，大对象为主（缓冲分配）' if avg_kb > 100 else ''}")
                    lines_joint.append(
                        f"| P{priority} | {display} | "
                        f"~{expected:.1f} MB | 中 | "
                        f"{phenomenon}；{cause}，"
                        f"缓存渲染结果/复用节点可减少重复分配 |")
                    priority += 1
                elif 'init' in sym_lower or 'create' in sym_lower:
                    expected = func_mb * 0.5
                    lines_joint.append(
                        f"| P{priority} | {display} | "
                        f"~{expected:.1f} MB | 高 | "
                        f"{phenomenon}；初始化分配未释放，"
                        f"单例/复用可避免重复创建实例 |")
                    priority += 1
                else:
                    if avg_kb > 100:
                        cause = "大对象为主，可能为缓冲区分配"
                        suggestion = "缓冲复用，避免重复分配大块内存"
                    elif avg_kb < 1:
                        cause = "小对象为主，频繁分配/释放"
                        suggestion = "对象池化，统一管理生命周期"
                    else:
                        cause = "中等对象分配"
                        suggestion = "复用已有对象，减少新建"
                    expected = func_mb * 0.3
                    lines_joint.append(
                        f"| P{priority} | {display} | "
                        f"~{expected:.1f} MB | 中 | "
                        f"{phenomenon}；{cause}，{suggestion} |")
                    priority += 1

            if func_data:
                large_total_sz = self.cursor.execute(f"""
                    SELECT COALESCE(SUM(nf.unreleased_size), 0)
                    FROM temp_db.temp_native_full nf
                    WHERE ({so_filter})
                      AND nf.unreleased_size >= 102400
                """).fetchone()[0]
                large_pct_sz = large_total_sz / stats['total'] * 100 if stats['total'] > 0 else 0
                if large_pct_sz > 70 and priority <= 5:
                    large_mb_sz = large_total_sz / 1024 / 1024
                    lines_joint.append(
                        f"| P{priority} | 模块组大对象 | "
                        f"~{large_mb_sz * 0.5:.0f} MB | 中 | "
                        f"大对象占 {large_pct_sz:.0f}%"
                        f"（{large_mb_sz:.1f} MB），"
                        f"池化复用可减少峰值 |")
            lines_joint.append("")

            lines_joint.append("<!-- manual-analysis-start -->")
            lines_joint.append("<!-- 此标记之间的内容在重新生成报告时会保留 -->")
            manual_idx = len(lines)
            if manual_sections:
                # Insert preserved manual content for this section
                # manual_sections[0] is for the first module group, etc.
                section_idx = len([s for s in manual_sections
                                  if s.strip() and s.strip() != '<!-- 此标记之间的内容在重新生成报告时会保留 -->'])
                if section_idx < len(manual_sections):
                    content = manual_sections[section_idx]
                    if content.strip() and content.strip() != '<!-- 此标记之间的内容在重新生成报告时会保留 -->':
                        lines_joint.append(content.rstrip())
            lines_joint.append("<!-- manual-analysis-end -->")
            lines_joint.append("")
        lines_joint.append("---")
        lines_joint.append("")

        # 3.3.1 Total large (>= 5 MB) with detailed callstack + count
        lines_sig.append("### 3.3 显著调用链")
        lines_sig.append("")
        lines_sig.append(
            f"#### 3.3.1 总量大 ({total_thresh / 1024 / 1024:.0f} MB 以上)")
        lines_sig.append("")

        cc_data = self.cursor.execute(f"""
            SELECT nf.attr_lib_name, nf.callchain_id,
                   SUM(nf.unreleased_size) as total,
                   MAX(nf.unreleased_size) as max_single,
                   COUNT(*) as addr_cnt
            FROM temp_db.temp_native_full nf
            WHERE nf.attr_lib_name LIKE '%/data/storage/el1/bundle/%'
               OR nf.attr_lib_name LIKE '%entry.hap%'
            GROUP BY nf.callchain_id
            HAVING total > ?
            ORDER BY total DESC
        """, (total_thresh,)).fetchall()

        for i, (lib_path, cc_id, total, max_s, cnt) in enumerate(cc_data):
            group = _match_module_group(lib_path, native_groups)
            if group == '其他应用库' and 'entry.hap' in lib_path:
                group = 'entry.hap'
            so_name = _so_short_name(lib_path)
            attr_sym_row = self.cursor.execute(
                "SELECT attr_sym FROM temp_db.temp_native_full "
                "WHERE callchain_id = ? LIMIT 1", (cc_id,)).fetchone()
            attr_sym = attr_sym_row[0] if attr_sym_row and attr_sym_row[0] \
                else '(unsymbolized)'
            mb = total / 1024 / 1024
            # Dedup: skip full callstack if already shown in 3.2
            if cc_id in displayed_cc_ids:
                lines_sig.append(
                    f"**#{i+1}** {group} | {so_name} | {attr_sym} | "
                    f"cc={cc_id} | 未释放 **{mb:.2f} MB** | "
                    f"{cnt} 个地址")
                lines_sig.append("")
                lines_sig.append(
                    f"> 调用栈已在 3.2 联合模块分析中展示（cc={cc_id}），此处不再重复。")
                lines_sig.append("")
                continue
            lines_sig.append(
                f"**#{i+1}** {group} | {so_name} | {attr_sym} | "
                f"cc={cc_id} | 未释放 **{mb:.2f} MB** | "
                f"{cnt} 个地址")
            lines_sig.append("")
            lines_sig.append("```")
            for depth, lib, sym in self.cursor.execute("""
                SELECT nhf.depth,
                       nhf.lib_path as lib,
                       nhf.sym_data as sym
                FROM temp_db.temp_all_frames nhf
                WHERE nhf.callchain_id = ?
                ORDER BY nhf.depth
            """, (cc_id,)):
                lib_s = lib.split('/')[-1] if lib else '?'
                sym_s = sym if sym else '(unsymbolized)'
                lines_sig.append(f"  d={depth}: {lib_s} | {sym_s}")
            lines_sig.append("```")
            lines_sig.append("")

        # 3.3.2 Single large with callstack
        lines_sig.append(
            f"#### 3.3.2 单次大 ({single_thresh / 1024:.0f} KB 以上)")
        lines_sig.append("")

        single_data = self.cursor.execute(f"""
            SELECT nf.attr_lib_name, nf.callchain_id,
                   MAX(nf.unreleased_size) as max_single,
                   COUNT(*) as cnt,
                   SUM(nf.unreleased_size) as total
            FROM temp_db.temp_native_full nf
            WHERE nf.attr_lib_name LIKE '%/data/storage/el1/bundle/%'
               OR nf.attr_lib_name LIKE '%entry.hap%'
            GROUP BY nf.callchain_id
            HAVING max_single > ? AND total >= 1048576
            ORDER BY max_single DESC
        """, (single_thresh,)).fetchall()

        for i, (lib_path, cc_id, max_s, cnt, total) in enumerate(single_data):
            group = _match_module_group(lib_path, native_groups)
            if group == '其他应用库' and 'entry.hap' in lib_path:
                group = 'entry.hap'
            so_name = _so_short_name(lib_path)
            attr_sym_row = self.cursor.execute(
                "SELECT attr_sym FROM temp_db.temp_native_full "
                "WHERE callchain_id = ? LIMIT 1", (cc_id,)).fetchone()
            attr_sym = attr_sym_row[0] if attr_sym_row and attr_sym_row[0] \
                else '(unsymbolized)'
            # Dedup: skip full callstack if already shown in 3.2
            if cc_id in displayed_cc_ids:
                lines_sig.append(
                    f"**#{i+1}** {group} | {so_name} | {attr_sym} | "
                    f"单次 {max_s / 1024:.0f} KB | "
                    f"{cnt} 次 | 未释放 **{total / 1024 / 1024:.2f} MB**")
                lines_sig.append("")
                lines_sig.append(
                    f"> 调用栈已在 3.2 联合模块分析中展示（cc={cc_id}），此处不再重复。")
                lines_sig.append("")
                continue
            lines_sig.append(
                f"**#{i+1}** {group} | {so_name} | {attr_sym} | "
                f"单次 {max_s / 1024:.0f} KB | "
                f"{cnt} 次 | 未释放 **{total / 1024 / 1024:.2f} MB**")
            lines_sig.append("")
            lines_sig.append("```")
            for depth, lib, sym in self.cursor.execute("""
                SELECT nhf.depth,
                       nhf.lib_path as lib,
                       nhf.sym_data as sym
                FROM temp_db.temp_all_frames nhf
                WHERE nhf.callchain_id = ?
                ORDER BY nhf.depth
            """, (cc_id,)):
                lib_s = lib.split('/')[-1] if lib else '?'
                sym_s = sym if sym else '(unsymbolized)'
                lines_sig.append(f"  d={depth}: {lib_s} | {sym_s}")
            lines_sig.append("```")
            lines_sig.append("")

        # Append buffers to main lines in correct order: 3.2 (joint) first, then 3.3 (sig)
        lines.extend(lines_joint)
        lines.extend(lines_sig)


    def _gen_arkts_heap(self, lines):
        lines.append("## 4. ARKTS Heap 归因")
        lines.append("")

        # 4.1 Top packages (merged by package name, with analysis)
        lines.append("### 4.1 Top 包")
        lines.append("")

        # Query raw data grouped by symbol+lib, then merge by package in Python
        raw_pkg = self.cursor.execute("""
            SELECT aa.symbol_data, aa.lib_path,
                   SUM(u.unreleased_size) as total,
                   COUNT(*) as cnt
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_db.temp_arkts_attr aa ON u.callchain_id = aa.callchain_id
            GROUP BY aa.symbol_data, aa.lib_path
            ORDER BY total DESC
        """).fetchall()

        # Merge by package name
        pkg_merged = {}
        for sym, lib, total, cnt in raw_pkg:
            pkg = self._extract_package(sym)
            func = self._extract_func(sym)
            if pkg not in pkg_merged:
                pkg_merged[pkg] = {'total': 0, 'cnt': 0, 'funcs': {}}
            pkg_merged[pkg]['total'] += total
            pkg_merged[pkg]['cnt'] += cnt
            pkg_merged[pkg]['funcs'][func] = pkg_merged[pkg]['funcs'].get(func, 0) + total

        # Sort and filter >= 1 MB
        sorted_pkgs = sorted(pkg_merged.items(), key=lambda x: x[1]['total'], reverse=True)
        filtered_pkgs = [(p, d) for p, d in sorted_pkgs if d['total'] >= 1024 * 1024]

        total_arkts = self.cursor.execute("""
            SELECT COALESCE(SUM(unreleased_size), 0)
            FROM temp_db.temp_unreleased_ARKTS_Heap
        """).fetchone()[0]

        lines.append(
            "| 排名 | 包 | **未释放** | 占比 | 主要分配类型 | 优化方向 |")
        lines.append(
            "|------|-----|-----------|------|------------|---------|")
        for i, (pkg, data) in enumerate(filtered_pkgs[:15]):
            mb = data['total'] / 1024 / 1024
            pct = data['total'] / total_arkts * 100 if total_arkts > 0 else 0
            # Find dominant function type
            top_func = max(data['funcs'].items(), key=lambda x: x[1])
            top_func_name = top_func[0]
            top_func_mb = top_func[1] / 1024 / 1024
            func_pct = top_func[1] / data['total'] * 100 if data['total'] > 0 else 0

            # Derive allocation type from function name
            func_lower = top_func_name.lower()
            if 'func_main_0' in func_lower:
                alloc_type = f"func_main_0 (模块初始化, {func_pct:.0f}%)"
                direction = "ConstantPool 优化"
            elif 'init' in func_lower:
                alloc_type = f"init (初始化, {func_pct:.0f}%)"
                direction = "延迟初始化/单例"
            elif 'execute' in func_lower or 'task' in func_lower:
                alloc_type = f"execute (任务执行, {func_pct:.0f}%)"
                direction = "任务池化"
            elif 'manageexecutetask' in func_lower:
                alloc_type = f"manageExecuteTask (TaskPool, {func_pct:.0f}%)"
                direction = "任务池化"
            elif 'anonymous' in func_lower:
                alloc_type = f"anonymous (回调, {func_pct:.0f}%)"
                direction = "回调结果缓存"
            else:
                alloc_type = f"{top_func_name} ({func_pct:.0f}%)"
                direction = "结合源码分析"

            lines.append(
                f"| {i+1} | {pkg} | **{mb:.2f} MB** | "
                f"{pct:.1f}% | {alloc_type} | {direction} |")

        # Summary row
        top_total = sum(d['total'] for _, d in filtered_pkgs[:15])
        top_pct = top_total / total_arkts * 100 if total_arkts > 0 else 0
        lines.append(
            f"| | **Top {min(15, len(filtered_pkgs))} 合计** | "
            f"**{top_total / 1024 / 1024:.2f} MB** | "
            f"**{top_pct:.1f}%** | | |")
        lines.append(f"> ARKTS Heap 总未释放：{total_arkts / 1024 / 1024:.2f} MB")
        lines.append("")

        # 4.2 Top package deep analysis (packages > 5 MB)
        lines.append("### 4.2 Top 包深度分析")
        lines.append("")

        # System packages can't be optimized from app side - put them last
        sys_patterns = ['ace_engine', 'ets_utils', 'arkts', 'stateMgmt',
                        'AppStorage', 'Persistence', 'commonlibrary']
        app_pkgs = [(p, d) for p, d in filtered_pkgs
                    if not any(s in p for s in sys_patterns) and d['total'] / 1024 / 1024 >= 5]
        sys_pkgs = [(p, d) for p, d in filtered_pkgs
                    if any(s in p for s in sys_patterns) and d['total'] / 1024 / 1024 >= 5]
        deep_pkgs = app_pkgs + sys_pkgs
        deep_pkg_names = set(p for p, _ in deep_pkgs)

        # Query all significant callchains (>= 1 MB), grouped by package for use in 4.2 and 4.3
        all_significant_cc = self.cursor.execute("""
            SELECT aa.symbol_data, u.callchain_id,
                   SUM(u.unreleased_size) as total,
                   COUNT(*) as cnt
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_db.temp_arkts_attr aa ON u.callchain_id = aa.callchain_id
            GROUP BY u.callchain_id
            HAVING total >= 1048576
            ORDER BY total DESC
        """).fetchall()

        # Group by package
        cc_by_pkg_deep = {}  # callchains for packages in deep analysis
        cc_by_pkg_other = {}  # callchains for packages NOT in deep analysis
        for sym, cc_id, total, cnt in all_significant_cc:
            pkg = self._extract_package(sym)
            target = cc_by_pkg_deep if pkg in deep_pkg_names else cc_by_pkg_other
            if pkg not in target:
                target[pkg] = []
            target[pkg].append((sym, cc_id, total, cnt))

        for pkg, data in deep_pkgs:
            pkg_mb = data['total'] / 1024 / 1024
            is_system = any(s in pkg for s in sys_patterns)

            lines.append(f"#### {pkg}（{pkg_mb:.2f} MB，占 {data['total'] / total_arkts * 100:.1f}%）")
            lines.append("")
            if is_system:
                lines.append("> 系统侧引入，应用侧无法直接优化。")
                lines.append("")

            # Release rate for this package
            pkg_alloc = self.cursor.execute("""
                SELECT COALESCE(SUM(heap_size), 0)
                FROM native_hook nh
                JOIN temp_db.temp_arkts_attr aa ON nh.callchain_id = aa.callchain_id
                WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
                  AND nh.start_ts <= ?
                  AND aa.symbol_data LIKE ?
            """, (self.peak_ts_ns, f'%{pkg.split(" ")[0]}%')).fetchone()[0]
            release_rate = (pkg_alloc - data['total']) / pkg_alloc * 100 if pkg_alloc > 0 else 0
            lines.append(f"**释放率**：{release_rate:.1f}%")
            lines.append("")

            # Function aggregation within package
            sorted_funcs = sorted(data['funcs'].items(), key=lambda x: x[1], reverse=True)
            lines.append("**归因函数聚合**：")
            lines.append("")
            lines.append("| 函数 | 未释放 MB | 占包 | 说明 |")
            lines.append("|------|----------|------|------|")
            shown_total = 0
            for func, func_total in sorted_funcs:
                func_mb = func_total / 1024 / 1024
                if func_mb < 1.0:
                    break
                func_pct = func_total / data['total'] * 100 if data['total'] > 0 else 0
                func_lower = func.lower()
                if 'func_main_0' in func_lower:
                    desc = "模块顶层初始化 (ConstantPool)"
                elif 'init' in func_lower:
                    desc = "初始化分配"
                elif 'execute' in func_lower or 'task' in func_lower:
                    desc = "任务执行分配"
                elif 'anonymous' in func_lower:
                    desc = "回调分配"
                else:
                    desc = "—"
                lines.append(f"| {func} | **{func_mb:.2f}** | {func_pct:.1f}% | {desc} |")
                shown_total += func_total
            other_total = data['total'] - shown_total
            if other_total > 0:
                other_mb = other_total / 1024 / 1024
                lines.append(f"| 其他 | **{other_mb:.2f}** | {other_total / data['total'] * 100:.1f}% | — |")
            lines.append("")

            # Significant callchains for this package (full callstacks)
            pkg_ccs = cc_by_pkg_deep.get(pkg, [])
            if pkg_ccs:
                lines.append("**显著调用链**：")
                lines.append("")
                for sym, cc_id, cc_total, cc_cnt in pkg_ccs:
                    func = self._extract_func(sym)
                    cc_mb = cc_total / 1024 / 1024
                    lines.append(
                        f"\n**{func} | cc={cc_id} | 未释放 {cc_mb:.2f} MB | {cc_cnt} 个地址**\n")
                    lines.append("```")
                    for depth, lib, sym_frame in self.cursor.execute("""
                        SELECT nhf.depth, nhf.lib_path as lib, nhf.sym_data as sym
                        FROM temp_db.temp_all_frames nhf
                        WHERE nhf.callchain_id = ?
                        ORDER BY nhf.depth
                    """, (cc_id,)):
                        lib_s = lib.split('/')[-1] if lib else '?'
                        sym_s = sym_frame if sym_frame else '(unsymbolized)'
                        lines.append(f"depth={depth}: {lib_s} | {sym_s}")
                    lines.append("```")
                    lines.append("")

            # Optimization conclusion
            top_func = sorted_funcs[0] if sorted_funcs else ('', 0)
            top_func_name = top_func[0]
            top_func_mb = top_func[1] / 1024 / 1024
            func_lower = top_func_name.lower()
            expected = pkg_mb * 0.3

            lines.append("**优化结论**：")
            lines.append("")
            lines.append(f"- 现象：{pkg_mb:.2f} MB 未释放，释放率 {release_rate:.1f}%，主要分配类型 {top_func_name}（{top_func_mb:.2f} MB）")
            if release_rate < 30:
                cause = "低释放率，分配后基本不释放"
            elif release_rate > 90:
                cause = "高释放率，活跃内存非泄漏"
            else:
                cause = f"释放率 {release_rate:.0f}%，部分可回收"
            lines.append(f"- 原因：{cause}")

            if 'func_main_0' in func_lower:
                suggestion = f"ConstantPool 优化——减少 sendable 标记（启用缓存）、减少 TaskPool worker 数量（避免重复分配）、模块合并（减少 ConstantPool 总数）。预期 ~{expected:.0f} MB"
            elif 'init' in func_lower:
                suggestion = f"延迟初始化——在使用时再初始化，避免提前分配。预期 ~{expected:.0f} MB"
            elif 'execute' in func_lower or 'task' in func_lower:
                suggestion = f"任务池化——复用 TaskPool 任务对象，减少频繁创建。预期 ~{expected:.0f} MB"
            elif 'anonymous' in func_lower:
                suggestion = f"回调结果缓存——减少回调次数或缓存回调结果。预期 ~{expected:.0f} MB"
            else:
                suggestion = f"结合源码分析 {top_func_name} 的分配逻辑，定位可复用/缓存的机会。预期 ~{expected:.0f} MB"
            lines.append(f"- 建议：{suggestion}")
            lines.append("")

        # 4.3 Significant callchains (supplementary - not in deep analysis packages)
        lines.append("### 4.3 显著调用链（补充）")
        lines.append("")
        lines.append("> 4.2 深度分析中已包含主要包（> 5 MB）的显著调用链，以下仅列出未纳入深度分析的调用链。")
        lines.append("")

        for pkg, ccs in sorted(cc_by_pkg_other.items(),
                               key=lambda x: sum(t for _, _, t, _ in x[1]),
                               reverse=True):
            pkg_total = sum(t for _, _, t, _ in ccs)
            lines.append(f"#### {pkg}（{pkg_total / 1024 / 1024:.2f} MB）")
            lines.append("")
            for sym, cc_id, cc_total, cc_cnt in ccs:
                func = self._extract_func(sym)
                cc_mb = cc_total / 1024 / 1024
                lines.append(
                    f"\n**{func} | cc={cc_id} | 未释放 {cc_mb:.2f} MB | {cc_cnt} 个地址**\n")
                lines.append("```")
                for depth, lib, sym_frame in self.cursor.execute("""
                    SELECT nhf.depth, nhf.lib_path as lib, nhf.sym_data as sym
                    FROM temp_db.temp_all_frames nhf
                    WHERE nhf.callchain_id = ?
                    ORDER BY nhf.depth
                """, (cc_id,)):
                    lib_s = lib.split('/')[-1] if lib else '?'
                    sym_s = sym_frame if sym_frame else '(unsymbolized)'
                    lines.append(f"depth={depth}: {lib_s} | {sym_s}")
                lines.append("```")
                lines.append("")

        lines.append("---")
        lines.append("")

    def _gen_func_main_0(self, lines):
        lines.append("### 4.3 func_main_0 分析")
        lines.append("")

        fm_ids = [r[0] for r in self.cursor.execute(
            "SELECT id FROM data_dict "
            "WHERE data LIKE 'func_main_0:[url:entry|%'").fetchall()]
        if not fm_ids:
            lines.append("无 func_main_0 数据。")
            return

        self.cursor.execute("CREATE TEMP TABLE temp_fm_ids (id INTEGER)")
        self.cursor.executemany(
            "INSERT INTO temp_fm_ids VALUES (?)",
            [(i,) for i in fm_ids])

        fm_ccs = [r[0] for r in self.cursor.execute("""
            SELECT DISTINCT nhf.callchain_id
            FROM temp_db.temp_all_frames nhf
            JOIN temp_fm_ids t ON nhf.symbol_id = t.id
            WHERE nhf.callchain_id IN (
                SELECT callchain_id FROM temp_db.temp_peak_chains)
        """).fetchall()]

        self.cursor.execute("CREATE TEMP TABLE temp_fm_ccs (cid INTEGER)")
        self.cursor.executemany(
            "INSERT INTO temp_fm_ccs VALUES (?)",
            [(i,) for i in fm_ccs])
        self.cursor.execute(
            "CREATE INDEX idx_fm_ccs ON temp_fm_ccs(cid)")

        # Total alloc (peak) - E031: use peak_ts
        alloc_cnt, alloc_sz = self.cursor.execute("""
            SELECT COUNT(*), COALESCE(SUM(heap_size), 0)
            FROM native_hook nh JOIN temp_fm_ccs t ON nh.callchain_id = t.cid
            WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
              AND nh.start_ts <= ?
        """, (self.peak_ts_ns,)).fetchone()

        # Unreleased using ARKTS matching (E029/E032 safe)
        unreleased = self.cursor.execute("""
            SELECT COALESCE(SUM(u.unreleased_size), 0)
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_fm_ccs t ON u.callchain_id = t.cid
        """).fetchone()[0]

        freed = alloc_sz - unreleased
        rate = freed / alloc_sz * 100 if alloc_sz > 0 else 0

        lines.append(
            "| 指标 | 数值 |")
        lines.append(
            "|------|------|")
        lines.append(
            f"| 分配 | {alloc_cnt:,} 次, "
            f"{alloc_sz / 1024 / 1024:.2f} MB |")
        lines.append(
            f"| 释放率 | {rate:.1f}% |")
        lines.append(
            f"| **未释放** | "
            f"**{unreleased / 1024 / 1024:.2f} MB** |")

        total_arkts = self.cursor.execute("""
            SELECT COALESCE(SUM(unreleased_size), 0)
            FROM temp_db.temp_unreleased_ARKTS_Heap
        """).fetchone()[0]
        pct = unreleased / total_arkts * 100 if total_arkts > 0 else 0
        lines.append(
            f"| 占 ARKTS Heap | {pct:.1f}% |")
        lines.append("")

        # HandleDefineclasswithbuffer
        dcb_ids = [r[0] for r in self.cursor.execute(
            "SELECT id FROM data_dict "
            "WHERE data LIKE '%HandleDefineclasswithbuffer%'").fetchall()]
        self.cursor.execute("CREATE TEMP TABLE temp_dcb_ids (id INTEGER)")
        self.cursor.executemany(
            "INSERT INTO temp_dcb_ids VALUES (?)",
            [(i,) for i in dcb_ids])

        dcb_overlap = self.cursor.execute("""
            SELECT COUNT(DISTINCT a.callchain_id)
            FROM (SELECT DISTINCT nhf.callchain_id FROM temp_db.temp_all_frames nhf
                  JOIN temp_fm_ids t ON nhf.symbol_id = t.id
                  WHERE nhf.callchain_id IN (
                      SELECT callchain_id FROM temp_db.temp_peak_chains)) a
            JOIN (SELECT DISTINCT nhf2.callchain_id FROM temp_db.temp_all_frames nhf2
                  JOIN temp_dcb_ids d ON nhf2.symbol_id = d.id
                  WHERE nhf2.callchain_id IN (
                      SELECT callchain_id FROM temp_db.temp_peak_chains)) b
            ON a.callchain_id = b.callchain_id
        """).fetchone()[0]

        self.cursor.execute("CREATE TEMP TABLE temp_ov_ids (oid INTEGER)")
        overlap_ccs = [r[0] for r in self.cursor.execute("""
            SELECT DISTINCT a.callchain_id
            FROM (SELECT DISTINCT nhf.callchain_id FROM temp_db.temp_all_frames nhf
                  JOIN temp_fm_ids t ON nhf.symbol_id = t.id
                  WHERE nhf.callchain_id IN (
                      SELECT callchain_id FROM temp_db.temp_peak_chains)) a
            JOIN (SELECT DISTINCT nhf2.callchain_id FROM temp_db.temp_all_frames nhf2
                  JOIN temp_dcb_ids d ON nhf2.symbol_id = d.id
                  WHERE nhf2.callchain_id IN (
                      SELECT callchain_id FROM temp_db.temp_peak_chains)) b
            ON a.callchain_id = b.callchain_id
        """).fetchall()]
        self.cursor.executemany(
            "INSERT INTO temp_ov_ids VALUES (?)",
            [(i,) for i in overlap_ccs])

        dcb_alloc = self.cursor.execute("""
            SELECT COALESCE(SUM(heap_size), 0)
            FROM native_hook nh JOIN temp_ov_ids t ON nh.callchain_id = t.oid
            WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
              AND nh.start_ts <= ?
        """, (self.peak_ts_ns,)).fetchone()[0]

        dcb_unreleased = self.cursor.execute("""
            SELECT COALESCE(SUM(u.unreleased_size), 0)
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_ov_ids t ON u.callchain_id = t.oid
        """).fetchone()[0]

        lines.append(
            f"| HandleDefineclasswithbuffer | "
            f"{dcb_overlap:,} 调用链, "
            f"{dcb_alloc / 1024 / 1024:.2f} MB alloc, "
            f"{dcb_unreleased / 1024 / 1024:.2f} MB 未释放 |")
        lines.append("")

        # ConstantPool
        cp_data = self.cursor.execute("""
            SELECT COUNT(*), COALESCE(SUM(heap_size), 0)
            FROM native_hook nh JOIN temp_ov_ids t ON nh.callchain_id = t.oid
            WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
              AND nh.start_ts <= ? AND nh.heap_size >= 480000
        """, (self.peak_ts_ns,)).fetchone()
        cp_cnt, cp_sz = cp_data
        lines.append(
            f"| ConstantPool (≥480KB) | {cp_cnt} 次, "
            f"{cp_sz / 1024 / 1024:.2f} MB |")
        lines.append("")

        # Top 5 packages
        lines.append("**Top 5 包**：")
        lines.append("")
        lines.append(
            "| 包 | 未释放 MB |")
        lines.append(
            "|-----|----------|")

        # Batch query: get package for all fm callchains
        cc_pkg = {}
        for cc_id, sym in self.cursor.execute("""
            SELECT nhf.callchain_id, dd.data
            FROM temp_db.temp_all_frames nhf
            JOIN temp_fm_ids t ON nhf.symbol_id = t.id
            JOIN data_dict dd ON nhf.symbol_id = dd.id
            WHERE nhf.callchain_id IN (SELECT cid FROM temp_fm_ccs)
        """).fetchall():
            cc_pkg[cc_id] = self._extract_package(sym)

        pkg_unreleased = defaultdict(int)
        for r in self.cursor.execute("""
            SELECT u.callchain_id, u.unreleased_size
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_fm_ccs t ON u.callchain_id = t.cid
        """).fetchall():
            pkg = cc_pkg.get(r[0], 'unknown')
            pkg_unreleased[pkg] += r[1]

        for pkg in sorted(pkg_unreleased.keys(),
                          key=lambda x: pkg_unreleased[x],
                          reverse=True)[:5]:
            lines.append(
                f"| {pkg} | "
                f"**{pkg_unreleased[pkg] / 1024 / 1024:.2f}** |")
        lines.append("")

        for t in ['temp_fm_ids', 'temp_fm_ccs',
                   'temp_dcb_ids', 'temp_ov_ids']:
            self.cursor.execute(f"DROP TABLE IF EXISTS {t}")

    def _gen_other_types(self, lines, manual_sections=None):
        section_num = 4
        for alloc_type, free_type, label in MEMORY_TYPES:
            if label in ('Native Heap', 'ARKTS Heap'):
                continue
            safe = label.replace(' ', '_').replace(
                '(', '').replace(')', '')
            tbl = f"temp_db.temp_unreleased_{safe}"

            total = self.cursor.execute(f"""
                SELECT COALESCE(SUM(unreleased_size), 0)
                FROM {tbl}
            """).fetchone()[0]
            if total == 0:
                continue

            section_num += 1
            lines.append(
                f"## {section_num}. {label} 归因")
            lines.append("")

            # Top SO
            lines.append(f"### {section_num}.1 Top SO 库")
            lines.append("")
            lines.append(
                "| 排名 | SO 库 | **未释放** | 占比 | 分配次数 |")
            lines.append(
                "|------|-------|--------|------|---------|")

            so_data = self.cursor.execute(f"""
                SELECT dd.data as lib_path,
                       COALESCE(SUM(u.unreleased_size), 0) as total,
                       COUNT(*) as cnt
                FROM {tbl} u
                JOIN temp_db.temp_native_attr_named na
                  ON u.callchain_id = na.callchain_id
                JOIN data_dict dd ON na.attr_file_id = dd.id
                GROUP BY dd.data
                ORDER BY total DESC LIMIT 10
            """).fetchall()

            for i, (lib_path, t, c) in enumerate(so_data):
                so_name = _so_short_name(lib_path)
                mb = t / 1024 / 1024
                pct = t / total * 100 if total > 0 else 0
                lines.append(
                    f"| {i+1} | {so_name} | "
                    f"**{mb:.2f} MB** | {pct:.1f}% | {c} |")

            total_sum = sum(t for _, t, _ in so_data)
            total_pct = total_sum / total * 100 if total > 0 else 0
            lines.append(
                f"| | **Top {len(so_data)} 合计** | "
                f"**{total_sum / 1024 / 1024:.2f} MB** | "
                f"**{total_pct:.1f}%** | |")
            lines.append("")

            # Top callchain (full callstack)
            lines.append(f"### {section_num}.2 Top 调用链")
            lines.append("")

            cc_data = self.cursor.execute(f"""
                SELECT na.attr_lib_name, u.callchain_id,
                       SUM(u.unreleased_size) as total,
                       COUNT(*) as cnt
                FROM {tbl} u
                JOIN temp_db.temp_native_attr_named na
                  ON u.callchain_id = na.callchain_id
                GROUP BY u.callchain_id
                ORDER BY total DESC LIMIT 5
            """).fetchall()

            for i, (lib_path, cc_id, cc_total, cc_cnt) in enumerate(cc_data):
                so_name = _so_short_name(lib_path)
                mb = cc_total / 1024 / 1024
                lines.append(
                    f"\n**#{i+1} {so_name} | "
                    f"cc={cc_id} ({mb:.2f} MB, {cc_cnt} 次)**\n")
                lines.append("```")
                for depth, lib, sym in self.cursor.execute("""
                    SELECT nhf.depth, nhf.lib_path as lib, nhf.sym_data as sym
                    FROM temp_db.temp_all_frames nhf
                    WHERE nhf.callchain_id = ?
                    ORDER BY nhf.depth
                """, (cc_id,)):
                    lib_s = lib.split('/')[-1] if lib else '?'
                    sym_s = sym if sym else '(unsymbolized)'
                    marker = " ← 归因目标" if sym_s == so_name else ""
                    lines.append(f"depth={depth}: {lib_s} | {sym_s}{marker}")
                lines.append("```")
            lines.append("")

        lines.append("---")
        lines.append("")

        # filepage other (smaps)
        section_num += 1
        lines.append(f"## {section_num}. filepage other (smaps)")
        lines.append("")
        lines.append(
            "> **解读**：unique_stack_table 是 hiprofiler trace 工具自身的开销，非应用内存。"
            "PixelMap + EXTRawData 是图片管线共享内存，详见 §12 图片资源优化。")
        lines.append("")
        lines.append(
            "| 排名 | 文件/类别 | PSS | 说明 |")
        lines.append(
            "|------|----------|-----|------|")

        peak_smaps = self._get_peak_smaps()
        if peak_smaps:
            # Exclude .so, .hap, .hsp, .ttf and anon mappings
            other_entries = []
            for entry in peak_smaps:
                name = entry['name']
                if any(name.endswith(ext) for ext in ('.hap', '.hsp', '.ttf')):
                    continue
                if name.startswith('[anon:'):
                    continue
                if name.endswith('.so') or '.so.' in name:
                    continue
                if entry['pss_kb'] <= 0:
                    continue
                other_entries.append(entry)

            # Aggregate by simplified name
            aggregated = {}
            for entry in other_entries:
                key = self._simplify_smaps_name(entry['name'])
                if key not in aggregated:
                    aggregated[key] = {'pss_kb': 0, 'count': 0}
                aggregated[key]['pss_kb'] += entry['pss_kb']
                aggregated[key]['count'] += 1

            sorted_other = sorted(aggregated.items(), key=lambda x: x[1]['pss_kb'], reverse=True)
            for i, (name, stats) in enumerate(sorted_other[:20]):
                pss_mb = stats['pss_kb'] / 1024
                desc = self._describe_smaps_entry(name)
                cnt_str = f" ({stats['count']} 个)" if stats['count'] > 1 else ""
                lines.append(
                    f"| {i+1} | {name}{cnt_str} | "
                    f"{pss_mb:.2f} MB | {desc} |")
        else:
            lines.append(
                "| — | smaps 数据不可用 | — | 需提供 --smaps-detail |")
        lines.append("")

        # SO code segments
        section_num += 1
        lines.append(f"## {section_num}. SO 代码段映射 (smaps)")
        lines.append("")
        lines.append("SO 库的代码段和数据段映射（只读，非 heap 分配）。")
        lines.append("")
        lines.append(
            "> **解读**：libarkweb_engine.so 是最大的 SO 库，占 SO 总量的 ~25%，"
            "详见 §12 WebView 延迟初始化。TN 框架相关 SO 合计 ~18 MB，是 TN 框架的代码段开销。")
        lines.append("")

        if peak_smaps:
            so_entries = []
            for entry in peak_smaps:
                name = entry['name']
                pss = entry['pss_kb']
                if pss <= 0:
                    continue
                if name.endswith('.so') or '.so.' in name:
                    so_entries.append(entry)

            # Aggregate by name
            so_agg = {}
            for entry in so_entries:
                name = entry['name']
                if name not in so_agg:
                    so_agg[name] = {'pss_kb': 0, 'rss_kb': 0, 'size_kb': 0, 'count': 0}
                so_agg[name]['pss_kb'] += entry['pss_kb']
                so_agg[name]['rss_kb'] += entry['rss_kb']
                so_agg[name]['size_kb'] += entry['size_kb']
                so_agg[name]['count'] += 1

            sorted_so = sorted(so_agg.items(), key=lambda x: x[1]['pss_kb'], reverse=True)
            if sorted_so:
                total_pss = sum(s['pss_kb'] for _, s in sorted_so)
                total_rss = sum(s['rss_kb'] for _, s in sorted_so)
                total_size = sum(s['size_kb'] for _, s in sorted_so)
                lines.append(
                    f"**总计**: {len(sorted_so)} 个 SO 库, "
                    f"PSS {total_pss / 1024:.2f} MB, "
                    f"RSS {total_rss / 1024:.2f} MB, "
                    f"Size {total_size / 1024 / 1024:.2f} MB")
                lines.append("")
                lines.append(
                    "| 排名 | SO 库 | PSS | RSS | Size | 映射段数 |")
                lines.append(
                    "|------|-------|-----|-----|------|---------|")
                for i, (name, stats) in enumerate(sorted_so[:20]):
                    lines.append(
                        f"| {i+1} | {name.split('/')[-1]} | "
                        f"{stats['pss_kb'] / 1024:.2f} MB | "
                        f"{stats['rss_kb'] / 1024:.2f} MB | "
                        f"{stats['size_kb'] / 1024 / 1024:.2f} MB | {stats['count']} |")
        else:
            lines.append("smaps 数据不可用。")
        lines.append("")

        # Swap
        section_num += 1
        lines.append(f"## {section_num}. Swap 内存 (smaps)")
        lines.append("")
        lines.append("已换出到磁盘的内存页面。")
        lines.append("")
        lines.append(
            "> **解读**：Swap 表示不活跃的内存被系统换出。jemalloc native heap 换出最多，"
            "说明部分不活跃的 native 内存被系统回收。libarkweb_engine.so 换出量可反映 WebView 代码段利用率。")
        lines.append("")

        if peak_smaps:
            swap_entries = [e for e in peak_smaps if e['swap_kb'] > 0]
            # Aggregate by name
            swap_agg = {}
            for entry in swap_entries:
                name = entry['name']
                if name not in swap_agg:
                    swap_agg[name] = {'swap_kb': 0, 'swap_pss_kb': 0, 'count': 0}
                swap_agg[name]['swap_kb'] += entry['swap_kb']
                swap_agg[name]['swap_pss_kb'] += entry['swap_pss_kb']
                swap_agg[name]['count'] += 1

            sorted_swap = sorted(swap_agg.items(), key=lambda x: x[1]['swap_kb'], reverse=True)
            if sorted_swap:
                total_swap = sum(s['swap_kb'] for _, s in sorted_swap)
                total_swap_pss = sum(s['swap_pss_kb'] for _, s in sorted_swap)
                lines.append(
                    f"**总计**: Swap {total_swap / 1024:.1f} MB, "
                    f"SwapPss {total_swap_pss / 1024:.1f} MB")
                lines.append("")
                lines.append(
                    "| 排名 | 名称 | Swap | SwapPss | 段数 |")
                lines.append(
                    "|------|------|------|---------|------|")
                for i, (name, stats) in enumerate(sorted_swap[:20]):
                    lines.append(
                        f"| {i+1} | {name} | "
                        f"{stats['swap_kb'] / 1024:.1f} MB | "
                        f"{stats['swap_pss_kb'] / 1024:.1f} MB | {stats['count']} |")
        else:
            lines.append("smaps 数据不可用或无 Swap。")
        lines.append("")

    def _gen_optimization(self, lines):
        lines.append("## 12. 优化路线图")
        lines.append("")
        lines.append(
            "> 详细分析见 §3.3（Native Heap 联合模块分析）和 §4.2（ARKTS Top 包深度分析）。"
            "本章聚焦实施优先级、依赖关系和验证方法。")
        lines.append("")

        # Collect data for optimization items
        native_groups = self.config.get('native_module_groups', [])
        group_stats = defaultdict(lambda: {'total': 0, 'sos': set()})

        so_data = self.cursor.execute("""
            SELECT dd.data as lib_path,
                   COALESCE(SUM(nf.unreleased_size), 0) as total
            FROM temp_db.temp_native_full nf
            JOIN data_dict dd ON nf.attr_file_id = dd.id
            GROUP BY dd.data
            ORDER BY total DESC
        """).fetchall()

        for lib_path, total in so_data:
            so_name = _so_short_name(lib_path)
            group = _match_module_group(lib_path, native_groups)
            if group == '其他应用库' and 'entry.hap' in lib_path:
                group = 'entry.hap'
            group_stats[group]['total'] += total
            group_stats[group]['sos'].add(so_name)

        # ARKTS func_main_0
        fm_unreleased = self.cursor.execute("""
            SELECT COALESCE(SUM(u.unreleased_size), 0)
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_db.temp_arkts_attr aa ON u.callchain_id = aa.callchain_id
            WHERE aa.symbol_data LIKE 'func_main_0:%'
        """).fetchone()[0]
        fm_mb = fm_unreleased / 1024 / 1024

        # ARKTS large packages
        large_pkgs = self.cursor.execute("""
            SELECT aa.symbol_data,
                   SUM(u.unreleased_size) as total
            FROM temp_db.temp_unreleased_ARKTS_Heap u
            JOIN temp_db.temp_arkts_attr aa ON u.callchain_id = aa.callchain_id
            WHERE aa.symbol_data NOT LIKE 'func_main_0:%'
            GROUP BY aa.symbol_data, aa.lib_path
            HAVING total > 5 * 1024 * 1024
            ORDER BY total DESC LIMIT 5
        """).fetchall()

        # smaps data
        peak_smaps = self._get_peak_smaps()
        pixelmap_mb = 0
        extrawdata_mb = 0
        webview_mb = 0
        if peak_smaps:
            for entry in peak_smaps:
                name = entry['name']
                pss = entry['pss_kb'] / 1024
                if 'PixelMap' in name:
                    pixelmap_mb += pss
                elif 'EXTRawData' in name:
                    extrawdata_mb += pss
                elif 'libarkweb_engine' in name:
                    webview_mb += pss

        # Build optimization items
        items = []

        # Native Heap items
        sys_patterns = ['ace_engine', 'ets_utils', 'arkts', 'stateMgmt',
                        'AppStorage', 'Persistence', 'commonlibrary',
                        '系统基础设施', '系统库']
        for group in sorted(group_stats.keys(),
                            key=lambda x: group_stats[x]['total'],
                            reverse=True):
            mb = group_stats[group]['total'] / 1024 / 1024
            if mb < 5:
                continue
            if any(s in group for s in sys_patterns):
                continue
            benefit = mb * 0.35
            priority = 'P0' if mb > 20 else 'P1'
            feasibility = '中' if mb > 40 else '高'
            ref = '§3.3 ' + group
            items.append({
                'direction': f'{group} 优化',
                'benefit': benefit,
                'priority': priority,
                'feasibility': feasibility,
                'scope': 'Native Heap',
                'ref': ref,
            })

        # ARKTS func_main_0
        if fm_mb > 10:
            items.append({
                'direction': 'func_main_0 ConstantPool 优化',
                'benefit': fm_mb * 0.25,
                'priority': 'P0',
                'feasibility': '中',
                'scope': 'ARKTS Heap',
                'ref': '§4.2 各包深度分析',
            })

        # ARKTS large packages
        for sym, total in large_pkgs:
            pkg = self._extract_package(sym)
            mb = total / 1024 / 1024
            items.append({
                'direction': f'{pkg} 优化',
                'benefit': mb * 0.3,
                'priority': 'P1',
                'feasibility': '高',
                'scope': 'ARKTS Heap',
                'ref': f'§4.2 {pkg}',
            })

        # Cross-dimension: images
        img_mb = pixelmap_mb + extrawdata_mb
        if img_mb > 10:
            items.append({
                'direction': '图片资源优化',
                'benefit': img_mb * 0.6,
                'priority': 'P0',
                'feasibility': '高',
                'scope': '跨维度',
                'ref': '§9 filepage',
            })

        # Cross-dimension: WebView
        if webview_mb > 10:
            items.append({
                'direction': 'WebView 延迟初始化',
                'benefit': webview_mb * 0.3,
                'priority': 'P1',
                'feasibility': '中',
                'scope': '跨维度',
                'ref': '§10 SO 代码段',
            })

        # Sort by priority (P0 first) then benefit
        items.sort(key=lambda x: (0 if x['priority'] == 'P0' else 1, -x['benefit']))

        # 12.1 实施顺序
        lines.append("### 12.1 实施顺序")
        lines.append("")
        lines.append(
            "| 阶段 | 方向 | 预计收益 | 可行性 | 依赖 | 验证方法 |")
        lines.append(
            "|------|------|---------|--------|------|---------|")

        phase = 1
        current_priority = 'P0'
        for item in items:
            if item['priority'] != current_priority:
                phase += 1
                current_priority = item['priority']
            dep = '无' if item['feasibility'] == '高' else '需评估'
            verify = f"对比 {item['scope']} PSS"
            lines.append(
                f"| **Phase {phase}** | {item['direction']} | "
                f"~{item['benefit']:.0f} MB | {item['feasibility']} | "
                f"{dep} | {verify} |")
        lines.append("")

        # 12.2 收益与风险
        lines.append("### 12.2 收益与风险")
        lines.append("")
        lines.append(
            "| 优先级 | 方向 | 预计收益 | 影响范围 | 详见 |")
        lines.append(
            "|--------|------|---------|---------|------|")

        p0_total = 0
        p1_total = 0
        for item in items:
            lines.append(
                f"| {item['priority']} | {item['direction']} | "
                f"~{item['benefit']:.0f} MB | {item['scope']} | {item['ref']} |")
            if item['priority'] == 'P0':
                p0_total += item['benefit']
            else:
                p1_total += item['benefit']

        total_benefit = p0_total + p1_total
        peak_pss = self.peak_info['pss_kb'] / 1024
        lines.append("")
        lines.append(
            f"**总计预期收益**：~{total_benefit:.0f} MB"
            f"（P0: {p0_total:.0f} MB + P1: {p1_total:.0f} MB）")
        lines.append("")
        lines.append(f"**当前峰值 PSS**：{peak_pss:.2f} MB")
        expected_pss = peak_pss - total_benefit
        pct = total_benefit / peak_pss * 100 if peak_pss > 0 else 0
        lines.append(
            f"**优化后预期 PSS**：~{expected_pss:.0f} MB（降低 {pct:.1f}%）")
        lines.append("")

        # 12.3 注意事项
        lines.append("### 12.3 注意事项")
        lines.append("")
        lines.append(
            "1. **收益重叠**：部分优化方向可能同时影响多个维度，实际收益可能低于简单加总")
        lines.append(
            "2. **Phase 1 优先**：可行性高的项目建议首先实施")
        lines.append(
            "3. **逐项验证**：每个 Phase 完成后重新抓取 trace，对比 PSS 峰值变化，确认实际收益")
        lines.append("")

    # ── Helpers ──

    # BUGFIX(E029): System ArkTS frames use file-path format without pipes.
    _SYS_MODULE_MAP = [
        ('ace_engine', 'ArkUI (ace_engine)'),
        ('ets_utils', 'ETS Utils (系统)'),
        ('arkts', 'ArkTS Runtime'),
        ('stateMgmt', 'ArkUI stateMgmt'),
        ('AppStorage', 'AppStorage'),
        ('Persistence', 'Persistence'),
        ('commonlibrary', '系统公共库'),
    ]

    def _extract_package(self, symbol_data: str) -> str:
        if not symbol_data:
            return '(unknown)'
        m = re.match(
            r'\S+\[url:[^|]+\|([^|]+)\|', symbol_data)
        if m:
            return m.group(1)
        # BUGFIX(E029): Handle system ArkTS frames
        m = re.match(r'\S+\[url:(/usr1/hmos_for_system/[^\]]+)', symbol_data)
        if m:
            path = m.group(1)
            for pattern, name in self._SYS_MODULE_MAP:
                if pattern in path:
                    return name
            return '(system)'
        m = re.match(r'\S+\[url:([^|\]]+)', symbol_data)
        if m:
            path = m.group(1)
            parts = path.split('/')
            return parts[-1] if parts else path
        return symbol_data

    def _extract_func(self, symbol_data: str) -> str:
        if not symbol_data:
            return ''
        m = re.match(r'(\S+)', symbol_data)
        return m.group(1) if m else ''

    def cleanup(self):
        for t in ['temp_peak_chains', 'temp_addr_stats',
                  'temp_addr_last_alloc', 'temp_alloc_type_addrs',
                  'temp_native_attr_named', 'temp_arkts_attr',
                  'temp_entry_functions', 'temp_attr_symbols']:
            self.cursor.execute(
                f"DROP TABLE IF EXISTS temp_db.{t}")
        for label in ['Native_Heap', 'ARKTS_Heap', 'ION',
                      'GPU_VK', 'GPU_GLES', 'JS_Heap']:
            self.cursor.execute(
                f"DROP TABLE IF EXISTS "
                f"temp_db.temp_unreleased_{label}")
        self.conn.commit()
        self.conn.close()
        if os.path.exists(self.temp_db_path):
            os.remove(self.temp_db_path)

    def run(self):
        self._load_hidumper()
        self._detect_peak()
        self._load_clock()
        self._align_timestamp()
        self._load_smaps_detail()
        self._build_temp_tables()
        self.generate_report()
        self.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description='归因聚类分析报告生成')
    parser.add_argument('--db', required=True,
                        help='memory.db 路径')
    parser.add_argument('--hidumper', required=True,
                        help='hidumper_capture.csv 路径')
    parser.add_argument('--output', required=True,
                        help='输出报告路径')
    parser.add_argument(
        '--config', default='configs/module_groups.json',
        help='模块组配置文件')
    parser.add_argument('--target-pid', type=int, default=None)
    parser.add_argument(
        '--peak-strategy', default='pss_max',
        choices=['pss_max', 'anon_max', 'smoothed'])
    parser.add_argument(
        '--smaps-detail', default=None,
        help='smaps_detail.csv 路径（用于 filepage/SO/Swap 分析）')
    parser.add_argument('-q', '--quiet', action='store_true')
    args = parser.parse_args()

    analyzer = ClusterAttributionAnalyzer(
        db_path=args.db,
        hidumper_path=args.hidumper,
        output_path=args.output,
        config_path=args.config,
        target_pid=args.target_pid,
        peak_strategy=args.peak_strategy,
        smaps_detail_path=args.smaps_detail,
        verbose=not args.quiet,
    )
    analyzer.run()


if __name__ == '__main__':
    main()

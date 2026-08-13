#!/usr/bin/env python3

import argparse
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path


INFRA_LIBS = [
    # 系统 C/C++ 库
    'libc++_shared.so',
    'libc++.so',
    'libstdc++',
    'libstdc++.so',
    'libc-sys.so',
    'ld-musl-aarch64.so',
    'ld-musl-arm.so',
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
    'libdh-lnxbase.so',
    'libdh.so',
    # 多媒体库
    'libhmulibs.so',
    # 应用 native 库
    'libappnative.so',
]

HOOK_LIB = 'libnative_hook'


def fmt(size_bytes):
    if size_bytes is None or size_bytes == 0:
        return "0 B"
    abs_val = abs(size_bytes)
    if abs_val < 1024:
        return f"{size_bytes} B"
    elif abs_val < 1024 * 1024:
        return f"{size_bytes / 1024:.2f} KB"
    elif abs_val < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


def pct(part, total):
    if total == 0:
        return 0.0
    return part * 100.0 / total


def is_infra(lib_name):
    if not lib_name:
        return True
    for infra in INFRA_LIBS:
        if infra in lib_name:
            return True
    if lib_name.startswith('/bin/') or lib_name.startswith('/lib/') or lib_name.startswith('/liblinux/'):
        return True
    if lib_name.endswith('.elf') or lib_name.endswith('.ko'):
        return True
    if '/ark-cache/' in lib_name and lib_name.endswith('.an'):
        return True
    return False


def short_lib(path, max_len=60):
    if not path:
        return "??"
    if '/bundle/' in path:
        path = path.split('/bundle/')[-1]
    elif '/system/' in path:
        path = path.split('/system/')[-1]
    if len(path) > max_len:
        path = "..." + path[-(max_len - 3):]
    return path


class InstantAnalyzer:
    def __init__(self, db_path, verbose=True):
        self.db_path = db_path
        self.verbose = verbose
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._validate()
        self._build_attribution()

    def _validate(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM native_hook")
        count = cur.fetchone()[0]
        if count == 0:
            print("错误: native_hook 表为空，请确认使用 statistics_interval=0 配置")
            sys.exit(1)

        cur.execute("SELECT COUNT(*) FROM native_hook_statistic")
        stat_count = cur.fetchone()[0]
        if stat_count > 0:
            print(f"警告: native_hook_statistic 有 {stat_count} 条记录，建议使用 analyze_entry_hap_4d.py")

    def _build_attribution(self):
        if self.verbose:
            print("  构建归属临时表...")
        start = time.time()
        cur = self.conn.cursor()

        cur.execute("DROP TABLE IF EXISTS temp_entry_chains")
        cur.execute("DROP TABLE IF EXISTS temp_instant_attr")

        cur.execute("""
            CREATE TEMP TABLE temp_entry_chains AS
            SELECT DISTINCT nhf.callchain_id
            FROM native_hook_frame nhf
            JOIN data_dict dd ON nhf.file_id = dd.id
            WHERE dd.data LIKE '%entry.hap%'
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_ec_chain ON temp_entry_chains(callchain_id)")

        cur.execute("""
            CREATE TEMP TABLE temp_instant_attr AS
            SELECT 
                nhf.callchain_id,
                nhf.file_id as attr_file_id,
                nhf.symbol_id as attr_symbol_id,
                nhf.depth as attr_depth,
                dd.data as attr_lib_name
            FROM native_hook_frame nhf
            JOIN data_dict dd ON nhf.file_id = dd.id
            WHERE nhf.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
              AND nhf.depth = 0
              AND dd.data NOT LIKE '%libnative_hook.z.so%'
              AND dd.data NOT LIKE '%ld-musl-aarch64.so%'
              AND dd.data NOT LIKE '%ld-musl-arm.so%'
              AND dd.data NOT LIKE '%libc++_shared.so%'
              AND dd.data NOT LIKE '%libc++.so%'
              AND dd.data NOT LIKE '%libstdc++%'
              AND dd.data NOT LIKE '%libc-sys.so%'
              AND dd.data NOT LIKE '%libdfmalloc.z.so%'
              AND dd.data NOT LIKE '%libark_jsruntime.so%'
              AND dd.data NOT LIKE '%libark_jsoptimizer.so%'
              AND dd.data NOT LIKE '%libace_napi.z.so%'
              AND dd.data NOT LIKE '%stub.an%'
              AND dd.data NOT LIKE '%stateMgmt.abc%'
              AND dd.data NOT LIKE '%libdh-linux.so%'
              AND dd.data NOT LIKE '%libdh-lnxbase.so%'
              AND dd.data NOT LIKE '%libdh.so%'
              AND dd.data NOT LIKE '%libhmulibs.so%'
              AND dd.data NOT LIKE '%libappnative.so%'
              AND dd.data NOT LIKE '%/bin/%'
              AND dd.data NOT LIKE '%/lib/%'
              AND dd.data NOT LIKE '%/liblinux/%'
              AND dd.data NOT LIKE '%.elf'
              AND dd.data NOT LIKE '%.ko'
              AND dd.data NOT LIKE '%/ark-cache/%.an'
        """)

        cur.execute("CREATE INDEX IF NOT EXISTS idx_ia_chain ON temp_instant_attr(callchain_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_ia_file ON temp_instant_attr(attr_file_id)")

        cur.execute("DROP TABLE IF EXISTS temp_freed_addrs")
        cur.execute("""
            CREATE TEMP TABLE temp_freed_addrs AS
            SELECT DISTINCT addr, heap_size as free_size
            FROM native_hook
            WHERE event_type IN ('FreeEvent','ARKTS_HEAP_Free_Event','JS_HEAP_Free_Event','ION_Free_Event')
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_fa_addr ON temp_freed_addrs(addr)")

        cur.execute("DROP TABLE IF EXISTS temp_entry_addr_stats")
        cur.execute("""
            CREATE TEMP TABLE temp_entry_addr_stats AS
            SELECT
                nh.addr,
                nh.callchain_id,
                nh.heap_size as alloc_size,
                COALESCE(fa.free_size, 0) as free_size
            FROM native_hook nh
            LEFT JOIN temp_freed_addrs fa ON nh.addr = fa.addr
            WHERE nh.event_type IN ('AllocEvent','ARKTS_HEAP_Alloc_Event','JS_HEAP_Alloc_Event','ION_Alloc_Event')
              AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_eas_chain ON temp_entry_addr_stats(callchain_id)")
        self.conn.commit()

        if self.verbose:
            count = cur.execute("SELECT COUNT(*) FROM temp_instant_attr").fetchone()[0]
            freed_count = cur.execute("SELECT COUNT(*) FROM temp_freed_addrs").fetchone()[0]
            addr_count = cur.execute("SELECT COUNT(*) FROM temp_entry_addr_stats").fetchone()[0]
            print(f"  归属表: {count:,} 条, 已释放: {freed_count:,} 条, 入口地址: {addr_count:,} 条, 耗时 {time.time() - start:.2f}s")

    def dim1_impact(self):
        cur = self.conn.cursor()

        cur.execute("""
            SELECT
                (SELECT COUNT(*) FROM temp_entry_chains) as entry_chain_count,
                (SELECT COUNT(DISTINCT callchain_id) FROM native_hook_frame) as total_chain_count
        """)
        row = cur.fetchone()
        entry_chains = row[0]
        total_chains = row[1]

        cur.execute("""
            SELECT
                nh.event_type,
                COUNT(*) as cnt,
                SUM(nh.heap_size) as total_size,
                COUNT(DISTINCT nh.callchain_id) as chains,
                COUNT(DISTINCT nh.itid) as threads
            FROM native_hook nh
            WHERE nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            GROUP BY nh.event_type
            ORDER BY cnt DESC
        """)
        events = [dict(r) for r in cur.fetchall()]

        cur.execute("""
            SELECT
                COUNT(*) as alloc_cnt,
                SUM(nh.heap_size) as alloc_size,
                SUM(CASE WHEN nh.end_ts IS NOT NULL AND nh.end_ts > 0 THEN 1 ELSE 0 END) as freed_cnt,
                SUM(CASE WHEN nh.end_ts IS NOT NULL AND nh.end_ts > 0 THEN nh.heap_size ELSE 0 END) as freed_size,
                SUM(CASE WHEN nh.end_ts IS NULL OR nh.end_ts = 0 THEN 1 ELSE 0 END) as leak_cnt,
                SUM(CASE WHEN nh.end_ts IS NULL OR nh.end_ts = 0 THEN nh.heap_size ELSE 0 END) as leak_size
            FROM native_hook nh
            WHERE nh.event_type = 'AllocEvent'
              AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
        """)
        leak_row = cur.fetchone()

        return {
            'entry_chains': entry_chains,
            'total_chains': total_chains,
            'chain_ratio': pct(entry_chains, total_chains),
            'events': events,
            'alloc_cnt': leak_row[0],
            'alloc_size': leak_row[1] or 0,
            'freed_cnt': leak_row[2],
            'freed_size': leak_row[3] or 0,
            'leak_cnt': leak_row[4],
            'leak_size': leak_row[5] or 0,
        }

    def dim2_attribution(self, limit=15):
        cur = self.conn.cursor()

        cur.execute("""
            WITH chain_stats AS (
                SELECT
                    nh.callchain_id,
                    SUM(CASE WHEN nh.event_type = 'AllocEvent' THEN nh.heap_size ELSE 0 END) as alloc_size,
                    SUM(CASE WHEN nh.event_type = 'AllocEvent' AND (nh.end_ts IS NULL OR nh.end_ts = 0) THEN nh.heap_size ELSE 0 END) as leak_size,
                    SUM(CASE WHEN nh.event_type = 'AllocEvent' THEN 1 ELSE 0 END) as alloc_cnt,
                    SUM(CASE WHEN nh.event_type = 'AllocEvent' AND (nh.end_ts IS NULL OR nh.end_ts = 0) THEN 1 ELSE 0 END) as leak_cnt
                FROM native_hook nh
                WHERE nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
                GROUP BY nh.callchain_id
            )
            SELECT
                ia.attr_lib_name,
                COUNT(DISTINCT cs.callchain_id) as chain_count,
                SUM(cs.alloc_size) as alloc_size,
                SUM(cs.leak_size) as leak_size,
                SUM(cs.alloc_cnt) as alloc_cnt,
                SUM(cs.leak_cnt) as leak_cnt
            FROM chain_stats cs
            JOIN temp_instant_attr ia ON cs.callchain_id = ia.callchain_id
            GROUP BY ia.attr_lib_name
            ORDER BY SUM(cs.alloc_size) DESC
            LIMIT ?
        """, (limit,))

        return [dict(r) for r in cur.fetchall()]

    def dim3_entry_clusters(self, limit=30):
        cur = self.conn.cursor()

        cur.execute("""
            WITH entry_depth0 AS (
                SELECT
                    nhf.callchain_id,
                    COALESCE(dd_sym.data, nhf.vaddr) as entry_func
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd.data LIKE '%entry.hap%'
                  AND nhf.depth = 0
                  AND nhf.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            ),
            chain_stats AS (
                SELECT
                    nh.callchain_id,
                    SUM(nh.heap_size) as alloc_size,
                    SUM(CASE WHEN nh.end_ts IS NULL OR nh.end_ts = 0 THEN nh.heap_size ELSE 0 END) as leak_size,
                    COUNT(*) as alloc_cnt
                FROM native_hook nh
                WHERE nh.event_type = 'AllocEvent'
                  AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
                GROUP BY nh.callchain_id
            )
            SELECT
                ed.entry_func,
                COUNT(DISTINCT ed.callchain_id) as chain_count,
                SUM(cs.alloc_cnt) as alloc_cnt,
                SUM(cs.alloc_size) as alloc_size,
                SUM(cs.leak_size) as leak_size
            FROM entry_depth0 ed
            LEFT JOIN chain_stats cs ON ed.callchain_id = cs.callchain_id
            GROUP BY ed.entry_func
            ORDER BY SUM(cs.alloc_size) DESC
            LIMIT ?
        """, (limit,))

        return [dict(r) for r in cur.fetchall()]

    def dim4_leak_deep(self):
        cur = self.conn.cursor()

        cur.execute("""
            SELECT
                CASE
                    WHEN nh.heap_size < 32 THEN '< 32B'
                    WHEN nh.heap_size < 64 THEN '32-64B'
                    WHEN nh.heap_size < 128 THEN '64-128B'
                    WHEN nh.heap_size < 256 THEN '128-256B'
                    WHEN nh.heap_size < 512 THEN '256-512B'
                    WHEN nh.heap_size < 1024 THEN '512B-1KB'
                    WHEN nh.heap_size < 4096 THEN '1KB-4KB'
                    WHEN nh.heap_size < 65536 THEN '4KB-64KB'
                    WHEN nh.heap_size < 1048576 THEN '64KB-1MB'
                    ELSE '> 1MB'
                END as size_range,
                COUNT(*) as leak_cnt,
                SUM(nh.heap_size) as leak_size
            FROM native_hook nh
            WHERE nh.event_type = 'AllocEvent'
              AND (nh.end_ts IS NULL OR nh.end_ts = 0)
              AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            GROUP BY size_range
            ORDER BY
                CASE size_range
                    WHEN '< 32B' THEN 1 WHEN '32-64B' THEN 2 WHEN '64-128B' THEN 3
                    WHEN '128-256B' THEN 4 WHEN '256-512B' THEN 5 WHEN '512B-1KB' THEN 6
                    WHEN '1KB-4KB' THEN 7 WHEN '4KB-64KB' THEN 8 WHEN '64KB-1MB' THEN 9
                    ELSE 10
                END
        """)
        by_size = [dict(r) for r in cur.fetchall()]

        cur.execute("""
            SELECT
                t.name as thread_name,
                COUNT(*) as leak_cnt,
                SUM(nh.heap_size) as leak_size
            FROM native_hook nh
            JOIN thread t ON nh.itid = t.itid
            WHERE nh.event_type = 'AllocEvent'
              AND (nh.end_ts IS NULL OR nh.end_ts = 0)
              AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            GROUP BY t.name
            ORDER BY SUM(nh.heap_size) DESC
            LIMIT 10
        """)
        by_thread = [dict(r) for r in cur.fetchall()]

        cur.execute("""
            WITH base_ts AS (SELECT MIN(start_ts) as t0 FROM native_hook)
            SELECT
                CAST((nh.start_ts - bt.t0) / 1000000000 AS INT) as second,
                COUNT(*) as leak_cnt,
                SUM(nh.heap_size) as leak_size
            FROM native_hook nh, base_ts bt
            WHERE nh.event_type = 'AllocEvent'
              AND (nh.end_ts IS NULL OR nh.end_ts = 0)
              AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            GROUP BY second
            ORDER BY second
        """)
        by_time = [dict(r) for r in cur.fetchall()]

        cur.execute("""
            WITH chain_leak AS (
                SELECT
                    nh.callchain_id,
                    COUNT(*) as leak_cnt,
                    SUM(nh.heap_size) as leak_size
                FROM native_hook nh
                WHERE nh.event_type = 'AllocEvent'
                  AND (nh.end_ts IS NULL OR nh.end_ts = 0)
                  AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
                GROUP BY nh.callchain_id
                ORDER BY SUM(nh.heap_size) DESC
                LIMIT 20
            )
            SELECT
                cl.callchain_id,
                cl.leak_cnt,
                cl.leak_size,
                ia.attr_lib_name
            FROM chain_leak cl
            LEFT JOIN temp_instant_attr ia ON cl.callchain_id = ia.callchain_id
        """)
        top_leak_chains = [dict(r) for r in cur.fetchall()]

        return {
            'by_size': by_size,
            'by_thread': by_thread,
            'by_time': by_time,
            'top_chains': top_leak_chains,
        }

    def dim5_timeline(self):
        cur = self.conn.cursor()

        cur.execute("""
            WITH base_ts AS (SELECT MIN(start_ts) as t0 FROM native_hook)
            SELECT
                CAST((nh.start_ts - bt.t0) / 1000000000 AS INT) as second,
                COUNT(*) as alloc_cnt,
                SUM(nh.heap_size) as alloc_size,
                SUM(CASE WHEN nh.end_ts IS NULL OR nh.end_ts = 0 THEN nh.heap_size ELSE 0 END) as leak_size,
                SUM(CASE WHEN nh.end_ts IS NOT NULL AND nh.end_ts > 0 THEN nh.heap_size ELSE 0 END) as freed_size
            FROM native_hook nh, base_ts bt
            WHERE nh.event_type = 'AllocEvent'
              AND nh.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            GROUP BY second
            ORDER BY second
        """)
        return [dict(r) for r in cur.fetchall()]

    def get_top_leak_chain_stack(self, callchain_id):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT nhf.depth, dd.data as lib, s.funcname, nhf.vaddr
            FROM native_hook_frame nhf
            LEFT JOIN data_dict dd ON nhf.file_id = dd.id
            LEFT JOIN symbols s ON nhf.symbol_id = s.id
            WHERE nhf.callchain_id = ?
            ORDER BY nhf.depth
        """, (callchain_id,))
        return [dict(r) for r in cur.fetchall()]

    def get_entry_func_variants(self, entry_func, limit=10):
        cur = self.conn.cursor()
        cur.execute("""
            WITH target_chains AS (
                SELECT DISTINCT nhf.callchain_id
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd.data LIKE '%entry.hap%'
                  AND nhf.depth = 0
                  AND COALESCE(dd_sym.data, nhf.vaddr) = ?
            ),
            chain_stats AS (
                SELECT
                    nh.callchain_id,
                    SUM(nh.heap_size) as alloc_size,
                    SUM(CASE WHEN nh.end_ts IS NULL OR nh.end_ts = 0 THEN nh.heap_size ELSE 0 END) as leak_size,
                    COUNT(*) as alloc_cnt
                FROM native_hook nh
                WHERE nh.event_type = 'AllocEvent'
                  AND nh.callchain_id IN (SELECT callchain_id FROM target_chains)
                GROUP BY nh.callchain_id
            ),
            chain_path AS (
                SELECT
                    nhf.callchain_id,
                    GROUP_CONCAT(
                        CASE WHEN dd.data NOT LIKE '%ld-musl%' AND dd.data NOT LIKE '%libnative_hook%'
                             THEN short_lib(dd.data) END,
                        ' → '
                    ) as path
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                WHERE nhf.callchain_id IN (SELECT callchain_id FROM target_chains)
                  AND nhf.depth <= 6
                GROUP BY nhf.callchain_id
            )
            SELECT
                cs.callchain_id,
                cs.alloc_cnt,
                cs.alloc_size,
                cs.leak_size,
                cp.path
            FROM chain_stats cs
            LEFT JOIN chain_path cp ON cs.callchain_id = cp.callchain_id
            ORDER BY cs.leak_size DESC
            LIMIT ?
        """, (entry_func, limit))
        return [dict(r) for r in cur.fetchall()]

    def dim6_module_aggregation(self):
        cur = self.conn.cursor()
        cur.execute("""
            WITH entry_depth0 AS (
                SELECT
                    nhf.callchain_id,
                    dd_sym.data as entry_func,
                    CASE
                        WHEN dd_sym.data LIKE '%|%' THEN
                            SUBSTR(
                                SUBSTR(dd_sym.data, INSTR(dd_sym.data, '|') + 1),
                                1,
                                INSTR(SUBSTR(dd_sym.data, INSTR(dd_sym.data, '|') + 1), '|') - 1
                            )
                        ELSE 'unknown'
                    END as package_name
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd.data LIKE '%entry.hap%'
                  AND nhf.depth = 0
                  AND nhf.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            )
            SELECT
                ed.package_name,
                COUNT(DISTINCT eas.callchain_id) as chain_count,
                COUNT(DISTINCT eas.addr) as addr_count,
                ROUND(SUM(eas.alloc_size) / 1024.0 / 1024.0, 2) as alloc_mb,
                ROUND(SUM(eas.free_size) / 1024.0 / 1024.0, 2) as free_mb,
                ROUND(SUM(eas.alloc_size - eas.free_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_entry_addr_stats eas
            JOIN entry_depth0 ed ON eas.callchain_id = ed.callchain_id
            WHERE eas.alloc_size > eas.free_size
            GROUP BY ed.package_name
            ORDER BY unreleased_mb DESC
            LIMIT 20
        """)
        return [dict(r) for r in cur.fetchall()]

    def dim7_entry_allocators(self, top_n=5):
        cur = self.conn.cursor()

        cur.execute("""
            WITH entry_depth0 AS (
                SELECT
                    nhf.callchain_id,
                    dd_sym.data as entry_func
                FROM native_hook_frame nhf
                JOIN data_dict dd ON nhf.file_id = dd.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd.data LIKE '%entry.hap%'
                  AND nhf.depth = 0
                  AND nhf.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
            )
            SELECT
                ed.entry_func,
                SUM(eas.alloc_size - eas.free_size) as unreleased
            FROM temp_entry_addr_stats eas
            JOIN entry_depth0 ed ON eas.callchain_id = ed.callchain_id
            WHERE eas.alloc_size > eas.free_size
            GROUP BY ed.entry_func
            ORDER BY unreleased DESC
            LIMIT ?
        """, (top_n,))

        top_entries = [dict(r) for r in cur.fetchall()]

        result = {}
        for entry in top_entries:
            entry_func = entry['entry_func']

            cur.execute("""
                WITH target_chains AS (
                    SELECT DISTINCT nhf.callchain_id
                    FROM native_hook_frame nhf
                    JOIN data_dict dd ON nhf.file_id = dd.id
                    JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                    WHERE dd.data LIKE '%entry.hap%'
                      AND nhf.depth = 0
                      AND dd_sym.data = ?
                      AND nhf.callchain_id IN (SELECT callchain_id FROM temp_entry_chains)
                )
                SELECT
                    ia.attr_lib_name as allocator,
                    COUNT(DISTINCT eas.addr) as addr_count,
                    ROUND(SUM(eas.alloc_size - eas.free_size) / 1024.0 / 1024.0, 2) as unreleased_mb
                FROM temp_entry_addr_stats eas
                JOIN temp_instant_attr ia ON eas.callchain_id = ia.callchain_id
                WHERE eas.callchain_id IN (SELECT callchain_id FROM target_chains)
                  AND eas.alloc_size > eas.free_size
                GROUP BY ia.attr_lib_name
                ORDER BY unreleased_mb DESC
                LIMIT 10
            """, (entry_func,))

            result[entry_func] = [dict(r) for r in cur.fetchall()]

        return result

    def dim8_optimization_recommendations(self, module_data, entry_data, cluster_data):
        recommendations = []

        for mod in module_data:
            module = mod['package_name']
            unreleased_mb = mod['unreleased_mb']
            alloc_mb = mod['alloc_mb']
            free_mb = mod['free_mb']
            chain_count = mod['chain_count']

            if unreleased_mb > 5:
                priority = 'P0'
            elif unreleased_mb >= 1:
                priority = 'P1'
            else:
                priority = 'P2'

            if priority == 'P2':
                continue

            unreleased_rate = 0
            if alloc_mb > 0:
                unreleased_rate = (alloc_mb - free_mb) / alloc_mb * 100

            recs = []
            if unreleased_rate > 50:
                recs.append("未释放率过高，可能存在内存泄漏")

            if chain_count > 10000:
                recs.append("调用链数量大，考虑减少调用频次或合并请求")

            if entry_data:
                found_native = False
                found_arkts = False
                for entry_func, allocators in entry_data.items():
                    for alloc in allocators:
                        allocator = alloc.get('allocator', '')
                        if allocator and '.so' in allocator and 'entry.hap' not in allocator:
                            so_name = short_lib(allocator)
                            if not found_native:
                                recs.append(f"Native 层内存未释放，需检查 {so_name} 的释放逻辑")
                                found_native = True
                        elif 'entry.hap' in allocator:
                            if not found_arkts:
                                recs.append("ArkTS 对象未释放，检查是否有全局引用持有")
                                found_arkts = True

            if not recs:
                recs.append("建议进一步分析未释放对象的生命周期")

            for rec in recs:
                recommendations.append({
                    'priority': priority,
                    'module': module,
                    'unreleased_mb': unreleased_mb,
                    'recommendation': rec,
                    'details': f"分配 {alloc_mb:.2f} MB, 释放 {free_mb:.2f} MB, 未释放率 {unreleased_rate:.1f}%, 链数 {chain_count:,}"
                })

        priority_order = {'P0': 0, 'P1': 1, 'P2': 2}
        recommendations.sort(key=lambda x: (priority_order.get(x['priority'], 9), -x['unreleased_mb']))
        return recommendations

    def close(self):
        self.conn.close()


def generate_report(analyzer, output_path=None):
    r = []
    r.append("# entry.hap 瞬时模式分析报告（八维模型）")
    r.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    r.append(f"\n数据库: {analyzer.db_path}")
    r.append("\n> **瞬时模式**：基于 `statistics_interval=0` 配置，分析 `native_hook` 表中的逐事件数据。")
    r.append("> 与统计模式（4D 模型）不同，瞬时模式可精确到每次 malloc/free，支持未释放内存检测和时间序列重建。")
    r.append(">")
    r.append("> **说明**：报告中的\"未释放\"指在 trace 采集期间未观察到对应的 free 操作，可能是真正的内存泄漏，")
    r.append("> 也可能是对象生命周期尚未结束。需要结合业务逻辑和更长时间的观测来判断。")
    r.append("\n---\n")

    d1 = analyzer.dim1_impact()

    r.append("## 1. 内存影响面（事件级）\n")
    r.append("> 全栈包含 entry.hap 的调用链，按 callchain_id 去重，统计 AllocEvent 的分配/释放/未释放。\n")

    r.append("### 1.1 总量\n")
    r.append("| 指标 | 数值 |")
    r.append("|------|------|")
    r.append(f"| 涉及调用链数 | {d1['entry_chains']:,} |")
    r.append(f"| 全量调用链数 | {d1['total_chains']:,} |")
    r.append(f"| 链占比 | {d1['chain_ratio']:.1f}% |")
    r.append(f"| 分配次数 | {d1['alloc_cnt']:,} |")
    r.append(f"| 分配总量 | {fmt(d1['alloc_size'])} |")
    r.append(f"| 已释放量 | {fmt(d1['freed_size'])} |")
    r.append(f"| **未释放量** | **{fmt(d1['leak_size'])}** |")
    r.append(f"| 释放率 | {pct(d1['freed_size'], d1['alloc_size']):.1f}% |")

    r.append("\n### 1.2 事件类型分布\n")
    r.append("| 事件类型 | 次数 | 总大小 | 涉及链数 | 涉及线程数 |")
    r.append("|---------|------|--------|---------|-----------|")
    for e in d1['events']:
        r.append(f"| {e['event_type']} | {e['cnt']:,} | {fmt(e['total_size'])} | {e['chains']:,} | {e['threads']:,} |")

    attr = analyzer.dim2_attribution()

    r.append("\n## 2. 实际分配者分布（穿透归属）\n")
    r.append("> entry.hap 触发的内存，最终由谁执行分配？")
    r.append("> 穿透规则：从 depth=0 向上，跳过 ld-musl / libc++_shared 等基础设施库，取第一个非基础设施帧。\n")

    if attr:
        total_attr_chains = sum(a['chain_count'] for a in attr)
        r.append("| 实际分配者 | 链数 | 占比 | 分配量 | 未释放量 | 未释放率 |")
        r.append("|-------------|------|------|--------|--------|--------|")
        for a in attr:
            lib = short_lib(a['attr_lib_name'])
            r.append(f"| {lib} | {a['chain_count']:,} | "
                     f"{pct(a['chain_count'], total_attr_chains):.1f}% | "
                     f"{fmt(a['alloc_size'])} | "
                     f"**{fmt(a['leak_size'])}** | "
                     f"{pct(a['leak_size'], a['alloc_size']):.1f}% |")
    else:
        r.append("- 无数据")

    clusters = analyzer.dim3_entry_clusters()

    r.append("\n## 3. ArkTS 入口函数聚类\n")
    r.append("> 按 depth=0 的 entry.hap 帧聚合。优化排名靠前的入口函数，可砍掉其下所有分配链。\n")

    if clusters:
        r.append("| # | 入口函数 | 链数 | 分配次数 | 分配量 | 未释放量 | 未释放率 |")
        r.append("|---|---------|------|---------|--------|--------|--------|")
        for i, c in enumerate(clusters[:30], 1):
            func = c['entry_func'] or '??'
            r.append(f"| {i} | `{func}` | {c['chain_count']:,} | "
                     f"{c['alloc_cnt']:,} | "
                     f"{fmt(c['alloc_size'])} | "
                     f"**{fmt(c['leak_size'])}** | "
                     f"{pct(c['leak_size'], c['alloc_size']):.1f}% |")
    else:
        r.append("- 无数据")

    r.append("\n## 4. 未释放深度分析\n")
    r.append("> 仅针对未释放的 AllocEvent（end_ts 为空或 0）进行分析。\n")

    leak = analyzer.dim4_leak_deep()

    r.append("### 4.1 按分配大小分布\n")
    r.append("| 大小范围 | 未释放次数 | 未释放量 |")
    r.append("|---------|---------|--------|")
    for s in leak['by_size']:
        r.append(f"| {s['size_range']} | {s['leak_cnt']:,} | {fmt(s['leak_size'])} |")

    r.append("\n### 4.2 按线程分布\n")
    r.append("| 线程名称 | 未释放次数 | 未释放量 |")
    r.append("|---------|---------|--------|")
    for t in leak['by_thread']:
        r.append(f"| {t['thread_name']} | {t['leak_cnt']:,} | {fmt(t['leak_size'])} |")

    r.append("\n### 4.3 按时间分布（秒级）\n")
    r.append("| 秒 | 未释放次数 | 未释放量 |")
    r.append("|---|---------|--------|")
    for t in leak['by_time']:
        r.append(f"| {t['second']} | {t['leak_cnt']:,} | {fmt(t['leak_size'])} |")

    r.append("\n### 4.4 Top 未释放调用链\n")
    r.append("| # | 调用链 ID | 未释放次数 | 未释放量 | 归属库 |")
    r.append("|---|----------|---------|--------|--------|")
    for i, c in enumerate(leak['top_chains'][:10], 1):
        lib = short_lib(c.get('attr_lib_name', ''))
        r.append(f"| {i} | {c['callchain_id']} | {c['leak_cnt']:,} | "
                 f"**{fmt(c['leak_size'])}** | {lib} |")

    if leak['top_chains']:
        r.append("\n#### Top 1 未释放链完整调用栈\n")
        top_chain = leak['top_chains'][0]
        frames = analyzer.get_top_leak_chain_stack(top_chain['callchain_id'])
        r.append(f"调用链 #{top_chain['callchain_id']}（未释放 {fmt(top_chain['leak_size'])}）\n")
        r.append("```")
        for f in frames:
            indent = "  " * f['depth']
            lib = f.get('lib', '') or '??'
            sym = f.get('funcname') or f.get('vaddr') or '??'
            r.append(f"{indent}depth={f['depth']} | {lib} | {sym}")
        r.append("```\n")

    timeline = analyzer.dim5_timeline()

    r.append("\n## 5. 时间维度分析\n")
    r.append("> 按秒重建 entry.hap 的内存分配和未释放曲线。\n")

    r.append("| 秒 | 分配次数 | 分配量 | 已释放量 | 未释放量 | 累积未释放 |")
    r.append("|---|---------|--------|---------|--------|---------|")
    cumulative_leak = 0
    for t in timeline:
        cumulative_leak += (t['leak_size'] or 0)
        r.append(f"| {t['second']} | {t['alloc_cnt']:,} | "
                 f"{fmt(t['alloc_size'])} | "
                 f"{fmt(t['freed_size'])} | "
                 f"{fmt(t['leak_size'])} | "
                 f"**{fmt(cumulative_leak)}** |")

    if timeline:
        peak_sec = max(timeline, key=lambda x: x['alloc_size'])
        r.append(f"\n- **分配峰值**: 第 {peak_sec['second']} 秒，分配 {fmt(peak_sec['alloc_size'])}")
        leak_sec = max(timeline, key=lambda x: x['leak_size'])
        r.append(f"- **未释放峰值**: 第 {leak_sec['second']} 秒，未释放 {fmt(leak_sec['leak_size'])}")
        r.append(f"- **累积未释放**: {fmt(cumulative_leak)}")

    module_data = analyzer.dim6_module_aggregation()

    r.append("\n## 6. 按模块聚合分析\n")
    r.append("> 按入口函数符号中的包名聚合，使用全事件类型（Alloc + Free）计算未释放量。\n")

    if module_data:
        r.append("| 模块 | 链数 | 地址数 | 分配量(MB) | 释放量(MB) | 未释放量(MB) |")
        r.append("|------|------|--------|-----------|-----------|-------------|")
        for m in module_data:
            r.append(f"| {m['package_name']} | {m['chain_count']:,} | "
                     f"{m['addr_count']:,} | "
                     f"{m['alloc_mb']:.2f} | "
                     f"{m['free_mb']:.2f} | "
                     f"**{m['unreleased_mb']:.2f}** |")
    else:
        r.append("- 无数据")

    entry_allocators = analyzer.dim7_entry_allocators()

    r.append("\n## 7. 入口函数实际分配者\n")
    r.append("> 对未释放量最大的入口函数，穿透查找实际分配者并聚合。\n")

    if entry_allocators:
        for entry_func, allocators in entry_allocators.items():
            func_display = entry_func or '??'
            if len(func_display) > 80:
                func_display = func_display[:77] + "..."
            r.append(f"\n### `{func_display}`\n")
            if allocators:
                r.append("| 实际分配者 | 地址数 | 未释放量(MB) |")
                r.append("|-------------|--------|-------------|")
                for a in allocators:
                    alloc_name = short_lib(a.get('allocator', ''))
                    r.append(f"| {alloc_name} | {a['addr_count']:,} | "
                             f"**{a['unreleased_mb']:.2f}** |")
            else:
                r.append("- 无穿透分配者数据")
    else:
        r.append("- 无数据")

    recommendations = analyzer.dim8_optimization_recommendations(module_data, entry_allocators, clusters)

    r.append("\n## 8. 优化方向与建议\n")
    r.append("> 基于模块聚合和入口函数分析，生成优先级排序的优化建议。\n")

    if recommendations:
        r.append("| 优先级 | 模块 | 未释放(MB) | 优化建议 |")
        r.append("|--------|------|-----------|---------|")
        for rec in recommendations:
            r.append(f"| **{rec['priority']}** | {rec['module']} | "
                     f"{rec['unreleased_mb']:.2f} | {rec['recommendation']} |")

        r.append("\n### 详细说明\n")
        for rec in recommendations:
            r.append(f"- **[{rec['priority']}] {rec['module']}**: {rec['recommendation']}")
            r.append(f"  - {rec['details']}")
    else:
        r.append("- 无优化建议（所有模块未释放量均低于 1 MB）")

    r.append("\n---\n")
    r.append("*报告由 analyze_entry_hap_instant.py 生成（瞬时模式八维模型）*")

    report_text = "\n".join(r)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"报告已保存到: {output_path}")

    return report_text


def main():
    parser = argparse.ArgumentParser(description='entry.hap 瞬时模式八维分析')
    parser.add_argument('db_file', help='memory.db 文件路径')
    parser.add_argument('-o', '--output', help='输出报告路径')
    args = parser.parse_args()

    if not Path(args.db_file).exists():
        print(f"错误: 数据库文件不存在: {args.db_file}")
        sys.exit(1)

    analyzer = InstantAnalyzer(args.db_file, verbose=True)
    try:
        generate_report(analyzer, args.output)
    finally:
        analyzer.close()


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""分析指定 ArkTS 包的 ARKTS Heap 未释放内存。

用法: python3 scripts/analyze_package_arkts.py <db_path> <package_name> [--top N] [--output report.md]

优化策略（解决 6G+ DB 查询超时问题）:
1. 使用 temp_db 隔离临时表
2. 预计算 unreleased 地址表（一次性 NOT IN，后续全用 JOIN）
3. 在 temp 表上创建索引
4. 批量查询用 IN + JOIN 替代子查询

BUGFIX E043: 手动查询必须用穿透归属口径（最浅 [url: 帧），不能用"含某包帧"
参考 analyze_attribution.py 的 _build_arkts_attribution 逻辑

BUGFIX: 必须使用 Method C（峰值时间窗口）计算未释放，不能用 Method B（全局地址匹配）
Method B 会低估（峰值后释放的地址被排除），与归因报告数据不一致
自动从同目录 hidumper_capture.csv 检测峰值时间，通过 clock_snapshot 对齐
"""

import sqlite3
import sys
import time
import argparse
import os
import csv
import glob
from collections import Counter


def _find_peak_ts(conn, db_path):
    """从同目录 hidumper_capture.csv 检测峰值 PSS 时间，转换为 trace boottime ns"""
    db_dir = os.path.dirname(os.path.abspath(db_path))
    
    # 找 hidumper CSV
    hidumper_files = glob.glob(os.path.join(db_dir, 'hidumper_capture.csv'))
    if not hidumper_files:
        return None, None
    
    peak_pss = 0
    peak_realtime_ms = None
    with open(hidumper_files[0], 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                pss_val = row.get('pss_total') or row.get('PSS_Total') or '0'
                ts_val = row.get('timestamp') or row.get('timestamp_ms') or row.get('rel_ms')
                if not ts_val:
                    continue
                pss = int(float(pss_val))
                ts = int(float(ts_val))
                if pss > peak_pss:
                    peak_pss = pss
                    peak_realtime_ms = ts
            except (ValueError, TypeError):
                continue
    
    if peak_realtime_ms is None:
        return None, None
    
    # 通过 clock_snapshot 转换 realtime → boottime
    # clock_snapshot 表: id, clock_id, ts(ns), clock_name
    c = conn.cursor()
    c.execute("SELECT ts FROM clock_snapshot WHERE clock_name = 'realtime' LIMIT 1")
    realtime_row = c.fetchone()
    c.execute("SELECT ts FROM clock_snapshot WHERE clock_name = 'boottime' LIMIT 1")
    boottime_row = c.fetchone()
    
    if realtime_row and boottime_row:
        realtime_ns = realtime_row[0]
        boottime_ns = boottime_row[0]
        offset = realtime_ns - boottime_ns
        peak_boottime_ns = peak_realtime_ms * 1000000 - offset
        return peak_boottime_ns, peak_pss
    
    return None, peak_pss

# BUGFIX E043: 手动查询必须用穿透归属口径（最浅 [url: 帧），不能用"含某包帧"
# 参考 analyze_attribution.py 的 _build_arkts_attribution 逻辑

def analyze_package(db_path: str, package: str, top_n: int = 20, output=None):
    conn = sqlite3.connect(db_path, timeout=300)
    c = conn.cursor()
    t0 = time.time()
    
    # 使用 temp_db 隔离临时表
    c.execute("ATTACH DATABASE ':memory:' AS temp_db")
    
    # ── Step 0: 检测峰值时间（Method C）──
    print(f"[{time.time()-t0:.1f}s] Step 0: 检测峰值时间...")
    peak_ts, peak_pss = _find_peak_ts(conn, db_path)
    if peak_ts:
        print(f"[{time.time()-t0:.1f}s]   峰值 PSS: {peak_pss} KB, boottime_ts: {peak_ts}")
    else:
        print(f"[{time.time()-t0:.1f}s]   未找到 hidumper CSV，使用 Method B（全局地址匹配）")
        print(f"  ⚠️ Method B 会低估未释放量，建议提供 hidumper_capture.csv 使用 Method C")
    
    # ── Step 1: 预计算 unreleased 地址表（Method C: 峰值时间窗口）──
    # Method C: alloc_ts <= peak_ts AND NOT (free_ts <= peak_ts AND free_ts > alloc_ts)
    # 即：峰值前分配，且峰值前未释放
    print(f"[{time.time()-t0:.1f}s] Step 1: 预计算 unreleased 地址表{'（Method C 峰值窗口）' if peak_ts else '（Method B 全局匹配）'}...")
    
    # 先过滤 ARKTS_HEAP 事件到 temp 表（31M → ~5M，大幅缩小）
    c.execute("""
        CREATE TABLE temp_db.temp_arkts_events AS
        SELECT addr, heap_size, start_ts, event_type
        FROM native_hook
        WHERE event_type IN ('ARKTS_HEAP_Alloc_Event', 'ARKTS_HEAP_Free_Event')
    """)
    c.execute("CREATE INDEX temp_db.idx_ae_addr ON temp_arkts_events(addr)")
    c.execute("CREATE INDEX temp_db.idx_ae_ts ON temp_arkts_events(start_ts)")
    evt_cnt = c.execute("SELECT COUNT(*) FROM temp_db.temp_arkts_events").fetchone()[0]
    print(f"[{time.time()-t0:.1f}s]   ARKTS_HEAP 事件数: {evt_cnt:,}")
    
    if peak_ts:
        # Step 1a: 峰值前分配
        c.execute(f"""
            CREATE TABLE temp_db.temp_alloc_peak AS
            SELECT addr, SUM(heap_size) as total_bytes, COUNT(*) as alloc_cnt,
                   MAX(start_ts) as last_alloc_ts
            FROM temp_db.temp_arkts_events
            WHERE event_type = 'ARKTS_HEAP_Alloc_Event'
              AND start_ts <= {peak_ts}
            GROUP BY addr
        """)
        c.execute("CREATE INDEX temp_db.idx_ap_addr ON temp_alloc_peak(addr)")
        cnt_a = c.execute("SELECT COUNT(*), SUM(total_bytes) FROM temp_db.temp_alloc_peak").fetchone()
        print(f"[{time.time()-t0:.1f}s]   峰值前分配: {cnt_a[0]:,} 地址, {cnt_a[1]/1048576:.2f} MB")
        
        # Step 1b: 峰值前释放（用 MAX 取最后一次释放，而非第一次）
        c.execute(f"""
            CREATE TABLE temp_db.temp_free_peak AS
            SELECT addr, MAX(start_ts) as last_free_ts
            FROM temp_db.temp_arkts_events
            WHERE event_type = 'ARKTS_HEAP_Free_Event'
              AND start_ts <= {peak_ts}
            GROUP BY addr
        """)
        c.execute("CREATE INDEX temp_db.idx_fp_addr ON temp_free_peak(addr)")
        
        # Step 1c: 按事件匹配（非按地址聚合）→ unreleased at peak
        # 对每个 alloc 事件，检查是否存在同地址的 free 事件且 free_ts > alloc_ts 且 free_ts <= peak_ts
        c.execute(f"""
            CREATE TABLE temp_db.temp_unreleased AS
            SELECT a.addr, a.heap_size as total_bytes, 1 as alloc_cnt
            FROM temp_db.temp_arkts_events a
            WHERE a.event_type = 'ARKTS_HEAP_Alloc_Event'
              AND a.start_ts <= {peak_ts}
              AND NOT EXISTS (
                SELECT 1 FROM temp_db.temp_arkts_events f
                WHERE f.addr = a.addr
                  AND f.event_type = 'ARKTS_HEAP_Free_Event'
                  AND f.start_ts > a.start_ts
                  AND f.start_ts <= {peak_ts}
              )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_unreleased_addr ON temp_unreleased(addr)")
        cnt = c.execute("SELECT COUNT(*), SUM(total_bytes) FROM temp_db.temp_unreleased").fetchone()
        print(f"[{time.time()-t0:.1f}s]   峰值未释放: {cnt[0]:,} 地址, {cnt[1]/1048576:.2f} MB")
    else:
        c.execute("""
            CREATE TABLE temp_db.temp_unreleased AS
            SELECT addr, SUM(heap_size) as total_bytes, COUNT(*) as alloc_cnt
            FROM temp_db.temp_arkts_events
            WHERE event_type = 'ARKTS_HEAP_Alloc_Event'
            GROUP BY addr
            HAVING addr NOT IN (
                SELECT addr FROM temp_db.temp_arkts_events 
                WHERE event_type = 'ARKTS_HEAP_Free_Event'
            )
        """)
    c.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_unreleased_addr ON temp_unreleased(addr)")
    cnt = c.execute("SELECT COUNT(*), SUM(total_bytes) FROM temp_db.temp_unreleased").fetchone()
    if peak_ts:
        print(f"[{time.time()-t0:.1f}s]   峰值未释放（Method C）: {cnt[0]:,} 地址, {cnt[1]/1048576:.2f} MB")
    else:
        print(f"[{time.time()-t0:.1f}s]   unreleased（Method B）: {cnt[0]:,} 地址, {cnt[1]/1048576:.2f} MB")
    
    # ── Step 2: 找含 [url: 的帧（只取需要的列）──
    print(f"[{time.time()-t0:.1f}s] Step 2: 提取 ArkTS 帧...")
    c.execute("""
        CREATE TABLE temp_db.temp_arkts_frames AS
        SELECT nhf.callchain_id, nhf.depth, nhf.symbol_id, nhf.file_id
        FROM native_hook_frame nhf
        WHERE nhf.symbol_id IN (
            SELECT id FROM data_dict WHERE data LIKE '%[url:%'
        )
    """)
    c.execute("CREATE INDEX temp_db.idx_af_cc ON temp_arkts_frames(callchain_id)")
    c.execute("CREATE INDEX temp_db.idx_af_sym ON temp_arkts_frames(symbol_id)")
    frame_cnt = c.execute("SELECT COUNT(*) FROM temp_db.temp_arkts_frames").fetchone()[0]
    print(f"[{time.time()-t0:.1f}s]   ArkTS 帧数: {frame_cnt:,}")
    
    # ── Step 3: 每个调用链的最浅 [url: 帧（归因帧）──
    print(f"[{time.time()-t0:.1f}s] Step 3: 计算归因帧（最浅 [url:）...")
    c.execute("""
        CREATE TABLE temp_db.temp_top_depth AS
        SELECT callchain_id, MIN(depth) as min_depth
        FROM temp_db.temp_arkts_frames
        GROUP BY callchain_id
    """)
    c.execute("CREATE INDEX temp_db.idx_td_cc ON temp_top_depth(callchain_id)")
    
    c.execute("""
        CREATE TABLE temp_db.temp_attr AS
        SELECT af.callchain_id, af.depth, af.symbol_id, af.file_id
        FROM temp_db.temp_arkts_frames af
        JOIN temp_db.temp_top_depth td 
          ON af.callchain_id = td.callchain_id AND af.depth = td.min_depth
    """)
    c.execute("CREATE INDEX temp_db.idx_attr_cc ON temp_attr(callchain_id)")
    attr_cnt = c.execute("SELECT COUNT(*) FROM temp_db.temp_attr").fetchone()[0]
    print(f"[{time.time()-t0:.1f}s]   归因帧数: {attr_cnt:,}")
    
    # ── Step 4: 筛选目标包的归因调用链 ──
    pkg_pattern = f'%{package}%'
    c.execute(f"""
        CREATE TABLE temp_db.temp_pkg_ccs AS
        SELECT a.callchain_id, a.symbol_id
        FROM temp_db.temp_attr a
        JOIN data_dict dd ON a.symbol_id = dd.id
        WHERE dd.data LIKE ?
    """, (pkg_pattern,))
    c.execute("CREATE INDEX temp_db.idx_pkg_cc ON temp_pkg_ccs(callchain_id)")
    pkg_cc_cnt = c.execute("SELECT COUNT(*) FROM temp_db.temp_pkg_ccs").fetchone()[0]
    print(f"[{time.time()-t0:.1f}s] Step 4: {package} topmost 调用链数: {pkg_cc_cnt:,}")
    
    if pkg_cc_cnt == 0:
        print(f"未找到 {package} 的归因调用链")
        conn.close()
        return
    
    # ── Step 5: 查未释放总量 ──
    print(f"[{time.time()-t0:.1f}s] Step 5: 查未释放...")
    c.execute("""
        SELECT COUNT(*), COALESCE(SUM(u.total_bytes), 0)
        FROM temp_db.temp_pkg_ccs pcc
        JOIN native_hook nh ON nh.callchain_id = pcc.callchain_id
        JOIN temp_db.temp_unreleased u ON nh.addr = u.addr
        WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
    """)
    row = c.fetchone()
    total_addr = row[0]
    total_bytes = row[1]
    total_mb = total_bytes / 1048576
    print(f"[{time.time()-t0:.1f}s]   未释放: {total_addr:,} 地址, {total_mb:.2f} MB")
    
    # 总分配量（用于计算释放率）
    c.execute("""
        SELECT COUNT(*), COALESCE(SUM(nh.heap_size), 0)
        FROM native_hook nh
        WHERE nh.callchain_id IN (SELECT callchain_id FROM temp_db.temp_pkg_ccs)
          AND nh.event_type = 'ARKTS_HEAP_Alloc_Event'
    """)
    alloc_row = c.fetchone()
    alloc_mb = alloc_row[1] / 1048576
    release_rate = (1 - total_mb / alloc_mb) * 100 if alloc_mb > 0 else 0
    print(f"[{time.time()-t0:.1f}s]   总分配: {alloc_mb:.2f} MB, 释放率: {release_rate:.1f}%")
    
    # ── Step 6: 入口函数聚合 ──
    print(f"\n[{time.time()-t0:.1f}s] Step 6: 入口函数聚合:")
    c.execute("""
        SELECT dd.data as entry_sym, 
               COUNT(DISTINCT nh.addr) as addr_cnt,
               SUM(nh.heap_size) as bytes,
               COUNT(DISTINCT nh.callchain_id) as cc_cnt
        FROM temp_db.temp_pkg_ccs pcc
        JOIN native_hook nh ON nh.callchain_id = pcc.callchain_id
        JOIN temp_db.temp_unreleased u ON nh.addr = u.addr
        JOIN data_dict dd ON pcc.symbol_id = dd.id
        WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
        GROUP BY dd.data
        ORDER BY bytes DESC
    """)
    entries = c.fetchall()
    cumul_pct = 0
    entry_list = []
    other_mb = 0
    other_addr = 0
    other_cc = 0
    other_cnt = 0
    other_pct = 0
    other_funcs = []
    for sym, addr_cnt, bytes_val, cc_cnt in entries:
        mb = bytes_val / 1048576
        pct = bytes_val / total_bytes * 100 if total_bytes > 0 else 0
        cumul_pct += pct
        func = sym.split(':[url:')[0] if sym and ':[url:' in sym else (sym or '?')[:80]
        if mb >= 0.1:
            entry_list.append((sym, func, mb, pct, cumul_pct, addr_cnt, cc_cnt))
            print(f"  {func[:50]:50s} | {mb:6.2f} MB | {pct:5.1f}% | cumul {cumul_pct:5.1f}% | {addr_cnt:6d} addr | {cc_cnt:5d} cc")
        else:
            other_mb += bytes_val
            other_addr += addr_cnt
            other_cc += cc_cnt
            other_cnt += 1
            other_funcs.append(func)
    if other_cnt > 0:
        other_pct = other_mb / total_bytes * 100 if total_bytes > 0 else 0
        cumul_pct += other_pct
        func_counts = Counter(other_funcs)
        top_other = func_counts.most_common(5)
        other_desc = ", ".join(f"{f}({n})" for f, n in top_other)
        print(f"  {'其他（' + str(other_cnt) + ' 个函数）':50s} | {other_mb/1048576:6.2f} MB | {other_pct:5.1f}% | cumul {cumul_pct:5.1f}% | {other_addr:6d} addr | {other_cc:5d} cc")
        print(f"    主要函数: {other_desc}")
    
    # ── Step 7: Top N 调用链 ──
    print(f"\n[{time.time()-t0:.1f}s] Step 7: Top {top_n} 调用链:")
    c.execute("""
        SELECT nh.callchain_id, 
               COUNT(DISTINCT nh.addr) as addr_cnt,
               SUM(nh.heap_size) as bytes
        FROM temp_db.temp_pkg_ccs pcc
        JOIN native_hook nh ON nh.callchain_id = pcc.callchain_id
        JOIN temp_db.temp_unreleased u ON nh.addr = u.addr
        WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
        GROUP BY nh.callchain_id
        ORDER BY bytes DESC
        LIMIT ?
    """, (top_n,))
    top_ccs = c.fetchall()
    top_cover = sum(b for _,_,b in top_ccs) / total_bytes * 100 if total_bytes > 0 else 0
    print(f"  Top {top_n} 覆盖率: {top_cover:.1f}%")
    
    # ── Step 8: 调用栈 ──
    print(f"\n[{time.time()-t0:.1f}s] Step 8: 调用栈:")
    for cc, addr_cnt, bytes_val in top_ccs[:10]:
        mb = bytes_val / 1048576
        c.execute("""
            SELECT nhf.depth, 
                   (SELECT data FROM data_dict WHERE id = nhf.file_id) as lib,
                   (SELECT data FROM data_dict WHERE id = nhf.symbol_id) as func
            FROM native_hook_frame nhf
            WHERE nhf.callchain_id = ?
            ORDER BY nhf.depth
        """, (cc,))
        frames = c.fetchall()
        print(f"\n  --- cc={cc} ({mb:.2f} MB, {addr_cnt} addr) ---")
        for d, lib, func in frames:
            lib_s = lib.split('/')[-1] if lib else '?'
            func_s = (func or '?')[:100]
            print(f"    d={d}: {lib_s} | {func_s}")
    
    # ── Step 9: 大小分布 ──
    print(f"\n[{time.time()-t0:.1f}s] Step 9: 大小分布:")
    size_ranges = [(0, 64, '0-64B'), (64, 256, '64-256B'), (256, 1024, '256B-1KB'),
                   (1024, 8192, '1-8KB'), (8192, 65536, '8-64KB'), 
                   (65536, 524288, '64-512KB'), (524288, 9999999999, '512KB+')]
    for lo, hi, label in size_ranges:
        c.execute("""
            SELECT COUNT(*), COALESCE(SUM(nh.heap_size), 0)
            FROM temp_db.temp_pkg_ccs pcc
            JOIN native_hook nh ON nh.callchain_id = pcc.callchain_id
            JOIN temp_db.temp_unreleased u ON nh.addr = u.addr
            WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
              AND nh.heap_size >= ? AND nh.heap_size < ?
        """, (lo, hi))
        cnt, b = c.fetchone()
        if cnt and cnt > 0:
            print(f"  {label:12s}: {cnt:6d} addr, {b/1048576:6.2f} MB ({b/total_bytes*100:.1f}%)")
    
    elapsed = time.time() - t0
    print(f"\n[{elapsed:.1f}s] 完成")
    
    # ── 输出 Markdown 报告 ──
    if output:
        with open(output, 'w') as f:
            f.write(f"# {package} ARKTS Heap 分析\n\n")
            f.write(f"**未释放**: {total_mb:.2f} MB | **总分配**: {alloc_mb:.2f} MB | **释放率**: {release_rate:.1f}% | **调用链数**: {pkg_cc_cnt:,}\n\n")
            
            f.write(f"## 入口函数聚合\n\n")
            f.write(f"| 函数 | 未释放 MB | 占比 | 累计 | 地址数 | 调用链数 |\n")
            f.write(f"|------|----------|------|------|--------|---------|\n")
            for sym, func, mb, pct, cumul, addr_cnt, cc_cnt in entry_list:
                f.write(f"| {func[:60]} | {mb:.2f} | {pct:.1f}% | {cumul:.1f}% | {addr_cnt} | {cc_cnt} |\n")
            if other_cnt > 0:
                f.write(f"| 其他（{other_cnt} 个函数） | {other_mb/1048576:.2f} | {other_pct:.1f}% | {cumul_pct:.1f}% | {other_addr} | {other_cc} |\n")
                f.write(f"\n> 其他主要函数: {', '.join(f'{f}({n})' for f, n in Counter(other_funcs).most_common(8))}\n")
            
            f.write(f"\n## Top {top_n} 调用链\n\n")
            top_cover_val = sum(b for _,_,b in top_ccs) / total_bytes * 100 if total_bytes > 0 else 0
            f.write(f"覆盖率: {top_cover_val:.1f}%\n\n")
            f.write(f"| # | 调用链 | MB | 地址数 |\n")
            f.write(f"|---|--------|-----|--------|\n")
            for i, (cc, addr_cnt, bytes_val) in enumerate(top_ccs):
                f.write(f"| {i+1} | {cc} | {bytes_val/1048576:.2f} | {addr_cnt} |\n")
            
            f.write(f"\n## 调用栈\n\n")
            for cc, addr_cnt, bytes_val in top_ccs[:10]:
                mb = bytes_val / 1048576
                f.write(f"### cc={cc} ({mb:.2f} MB)\n\n```\n")
                c.execute("""
                    SELECT nhf.depth,
                           (SELECT data FROM data_dict WHERE id = nhf.file_id) as lib,
                           (SELECT data FROM data_dict WHERE id = nhf.symbol_id) as func
                    FROM native_hook_frame nhf
                    WHERE nhf.callchain_id = ?
                    ORDER BY nhf.depth
                """, (cc,))
                for d, lib, func in c.fetchall():
                    lib_s = lib.split('/')[-1] if lib else '?'
                    func_s = (func or '?')[:120]
                    f.write(f"d={d}: {lib_s} | {func_s}\n")
                f.write("```\n\n")
        
        # ── 分析与建议（保留已有分析，无则生成模板）──
        # 读取已有报告中的分析章节（如果存在）
        existing_analysis = ""
        if os.path.exists(output):
            with open(output, 'r') as old_f:
                old_content = old_f.read()
                marker = "## 分析与建议"
                if marker in old_content:
                    existing_analysis = old_content[old_content.index(marker):]
        
        if existing_analysis:
            f.write(existing_analysis)
        else:
            f.write("## 分析与建议\n\n")
            f.write("> 以下内容由 AI 基于上述数据生成，需结合源码验证\n\n")
            f.write("### 发现\n\n")
            f.write(f"- 总未释放 {total_mb:.2f} MB，释放率 {release_rate:.1f}%\n")
            f.write(f"- 调用链数 {pkg_cc_cnt:,}，Top {top_n} 覆盖率 {top_cover:.1f}%\n\n")
            f.write("### 问题\n\n")
            f.write("（AI 后处理：哪些不可优化、哪些是框架约束、哪些可应用侧改进）\n\n")
            f.write("### 优化建议\n\n")
            f.write("（AI 后处理：按优先级排列，附预期收益和匹配的专家经验场景 ID）\n\n")
        
        print(f"报告已写入: {output}")
    
    # 清理 temp_db
    c.execute("DETACH DATABASE temp_db")
    conn.close()
    return total_mb, alloc_mb, release_rate, pkg_cc_cnt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='分析指定 ArkTS 包的 ARKTS Heap 内存')
    parser.add_argument('db_path', help='memory.db 路径')
    parser.add_argument('package', help='包名（如 @jd-oh/jdg）')
    parser.add_argument('--top', type=int, default=20, help='Top N 调用链数')
    parser.add_argument('--output', help='输出 Markdown 报告路径')
    args = parser.parse_args()
    
    analyze_package(args.db_path, args.package, args.top, args.output)

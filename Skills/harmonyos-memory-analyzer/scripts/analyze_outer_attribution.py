#!/usr/bin/env python3
"""
内存分配归因分析 - 优先归因到三方应用库

策略:
1. 优先: 调用栈中有路径包含 data/storage/el1/bundle 的帧 → 取最外层三方库帧
2. 回退: 无三方库帧 → 取最外层非基础设施帧（系统库）

用法:
  python3 analyze_outer_attribution.py --db memory.db --hidumper hidumper_capture.csv [--output report.md]
"""

import argparse, csv, sqlite3, sys, os
from collections import defaultdict

INFRA_PATTERNS = [
    'ld-musl', 'libc++', 'libc++_shared', 'libc++_static', 'libstdc++', 'libc-sys',
    'libnative_hook', 'libdfmalloc', 'libuv.so', 'libffrt.so', 'libtaskpool',
    'libipc_single', 'libbegetutil', 'appspawn', 'libace_napi', 'stub.an',
    'libark_jsruntime', 'libark_jsoptimizer', 'libdh-linux', 'libhmulibs', 'libappnative',
]

APP_LIB_PATTERN = '%data/storage/el1/bundle%'

def get_peak_ts(db_path, hidumper_csv=None):
    db = sqlite3.connect(db_path)
    c = db.cursor()
    c.execute("SELECT clock_name, ts FROM clock_snapshot WHERE clock_name IN ('boottime','realtime')")
    clocks = dict(c.fetchall())
    boottime = clocks.get('boottime', 0)
    realtime = clocks.get('realtime', 0)
    offset = realtime - boottime
    if hidumper_csv and os.path.exists(hidumper_csv):
        with open(hidumper_csv) as f:
            rows = list(csv.DictReader(f))
        peak_row = max(rows, key=lambda r: int(r['pss_total']))
        db.close()
        return int(peak_row['timestamp']) * 1000000 - offset
    db.close()
    return boottime + 60 * 10**9

def analyze(db_path, peak_ts_ns, output=None):
    db = sqlite3.connect(db_path)
    c = db.cursor()

    infra_conditions = " AND ".join([f"COALESCE(dd.data, '') NOT LIKE '%{p}%'" for p in INFRA_PATTERNS])

    c.execute(f"""
    WITH unreleased AS (
        SELECT addr, SUM(CASE WHEN event_type='AllocEvent' THEN heap_size ELSE -heap_size END) as net
        FROM native_hook WHERE event_type IN ('AllocEvent','FreeEvent') AND start_ts <= {peak_ts_ns}
        GROUP BY addr HAVING net > 0
    ),
    last_alloc AS (
        SELECT addr, callchain_id FROM (
            SELECT addr, callchain_id, ROW_NUMBER() OVER (PARTITION BY addr ORDER BY start_ts DESC) as rn
            FROM native_hook WHERE event_type='AllocEvent' AND start_ts <= {peak_ts_ns}
        ) WHERE rn = 1
    ),
    app_frames AS (
        SELECT la.addr, nhf.depth, dd.data as lib, dd_sym.data as sym,
            -- depth=0 = outermost caller, higher depth = innermost (closer to malloc)
            -- ASC picks lowest depth = outermost app frame
            -- NOTE: some trace databases may use opposite direction (depth=0 = innermost)
            -- If results show innermost functions (e.g. destructors), change ASC to DESC
            ROW_NUMBER() OVER (PARTITION BY la.addr ORDER BY nhf.depth ASC) as rn
        FROM last_alloc la
        JOIN native_hook_frame nhf ON la.callchain_id = nhf.callchain_id
        LEFT JOIN data_dict dd ON nhf.file_id = dd.id
        LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
        WHERE dd.data LIKE '{APP_LIB_PATTERN}'
          AND {infra_conditions}
    ),
    app_outer AS (
        SELECT addr, lib, sym FROM app_frames WHERE rn = 1
    ),
    sys_frames AS (
        SELECT la.addr, nhf.depth, dd.data as lib, dd_sym.data as sym,
            ROW_NUMBER() OVER (PARTITION BY la.addr ORDER BY nhf.depth ASC) as rn
        FROM last_alloc la
        JOIN native_hook_frame nhf ON la.callchain_id = nhf.callchain_id
        LEFT JOIN data_dict dd ON nhf.file_id = dd.id
        LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
        WHERE {infra_conditions}
    ),
    sys_outer AS (
        SELECT addr, lib, sym FROM sys_frames WHERE rn = 1
    )
    SELECT 
        u.addr, u.net,
        COALESCE(ao.lib, so.lib, '(穿透失败)') as attr_lib,
        COALESCE(ao.sym, so.sym, '(null)') as attr_sym,
        CASE WHEN ao.lib IS NOT NULL THEN 'app' WHEN so.lib IS NOT NULL THEN 'system' ELSE 'failed' END as attr_type
    FROM unreleased u
    LEFT JOIN app_outer ao ON u.addr = ao.addr
    LEFT JOIN sys_outer so ON u.addr = so.addr
    ORDER BY u.net DESC
    """)

    rows = c.fetchall()
    total_mb = sum(r[1] for r in rows) / 1048576
    app_count = sum(1 for r in rows if r[4] == 'app')
    sys_count = sum(1 for r in rows if r[4] == 'system')
    fail_count = sum(1 for r in rows if r[4] == 'failed')
    app_mb = sum(r[1] for r in rows if r[4] == 'app') / 1048576
    sys_mb = sum(r[1] for r in rows if r[4] == 'system') / 1048576
    fail_mb = sum(r[1] for r in rows if r[4] == 'failed') / 1048576

    print(f"未释放: {len(rows)} addrs, {total_mb:.2f} MB")
    print(f"  三方应用库: {app_count} addrs, {app_mb:.2f} MB ({app_mb/total_mb*100:.1f}%)")
    print(f"  系统库:     {sys_count} addrs, {sys_mb:.2f} MB ({sys_mb/total_mb*100:.1f}%)")
    print(f"  穿透失败:   {fail_count} addrs, {fail_mb:.2f} MB ({fail_mb/total_mb*100:.1f}%)")

    clusters = defaultdict(lambda: {'count': 0, 'mb': 0, 'type': ''})
    for addr, net, attr_lib, attr_sym, attr_type in rows:
        short_lib = attr_lib.split('/')[-1] if '/' in attr_lib else attr_lib
        if '+' in attr_sym:
            short_sym = attr_sym.rsplit('+', 1)[0].split('/')[-1]
        elif attr_sym == '(null)':
            short_sym = '(偏移地址)'
        else:
            short_sym = attr_sym[:60]
        key = (short_lib, short_sym, attr_type)
        clusters[key]['count'] += 1
        clusters[key]['mb'] += net
        clusters[key]['type'] = attr_type

    lines = []
    lines.append("# AllocEvent 归因分析（优先三方应用库）\n")
    lines.append(f"> 策略: 优先归因到 data/storage/el1/bundle 路径的三方库，无三方库时归因到系统库")
    lines.append(f"> 未释放总量: {total_mb:.2f} MB ({len(rows)} addrs)")
    lines.append(f"> 三方应用库: {app_mb:.2f} MB ({app_count} addrs, {app_mb/total_mb*100:.1f}%)")
    lines.append(f"> 系统库: {sys_mb:.2f} MB ({sys_count} addrs, {sys_mb/total_mb*100:.1f}%)")
    lines.append(f"> 穿透失败: {fail_mb:.2f} MB ({fail_count} addrs, {fail_mb/total_mb*100:.1f}%)\n")
    lines.append("---\n")

    lines.append("## 按归因目标聚类（Top 30）\n")
    lines.append("| # | 类型 | SO 库 | 函数 | 数量 | MB | 占比 |")
    lines.append("|---|------|-------|------|------|-----|------|")

    sorted_clusters = sorted(clusters.items(), key=lambda x: -x[1]['mb'])
    for i, ((lib, sym, typ), v) in enumerate(sorted_clusters[:30], 1):
        pct = v['mb'] / 1048576 / total_mb * 100 if total_mb > 0 else 0
        lines.append(f"| {i} | {typ} | {lib[:40]} | {sym[:50]} | {v['count']:,} | {v['mb']/1048576:.2f} | {pct:.1f}% |")

    lines.append("\n---\n")
    lines.append("## 三方应用库汇总\n")
    lines.append("| SO 库 | 数量 | MB |")
    lines.append("|-------|------|-----|")
    app_libs = defaultdict(lambda: [0, 0])
    for (lib, sym, typ), v in clusters.items():
        if typ == 'app':
            app_libs[lib][0] += v['count']
            app_libs[lib][1] += v['mb']
    for lib, (cnt, mb) in sorted(app_libs.items(), key=lambda x: -x[1][1]):
        lines.append(f"| {lib[:50]} | {cnt:,} | {mb/1048576:.2f} |")

    lines.append("\n---\n")
    lines.append("## 系统库汇总\n")
    lines.append("| SO 库 | 数量 | MB |")
    lines.append("|-------|------|-----|")
    sys_libs = defaultdict(lambda: [0, 0])
    for (lib, sym, typ), v in clusters.items():
        if typ == 'system':
            sys_libs[lib][0] += v['count']
            sys_libs[lib][1] += v['mb']
    for lib, (cnt, mb) in sorted(sys_libs.items(), key=lambda x: -x[1][1]):
        lines.append(f"| {lib[:50]} | {cnt:,} | {mb/1048576:.2f} |")

    lines.append("\n---\n")
    lines.append("## 大小分布\n")
    lines.append("| 大小区间 | 数量 | MB |")
    lines.append("|---------|------|-----|")
    size_buckets = defaultdict(lambda: [0, 0])
    for r in rows:
        net = r[1]
        if net >= 1048576: bucket = '>=1MB'
        elif net >= 262144: bucket = '256KB-1MB'
        elif net >= 65536: bucket = '64-256KB'
        elif net >= 16384: bucket = '16-64KB'
        elif net >= 4096: bucket = '4-16KB'
        else: bucket = '<4KB'
        size_buckets[bucket][0] += 1
        size_buckets[bucket][1] += net
    for bucket in ['>=1MB', '256KB-1MB', '64-256KB', '16-64KB', '4-16KB', '<4KB']:
        if bucket in size_buckets:
            cnt, mb = size_buckets[bucket]
            lines.append(f"| {bucket} | {cnt:,} | {mb/1048576:.2f} |")

    report = '\n'.join(lines)
    if output:
        with open(output, 'w') as f:
            f.write(report)
        print(f"报告已保存: {output}")
    else:
        print(report)
    db.close()

if __name__ == '__main__':
    p = argparse.ArgumentParser(description='AllocEvent 归因分析（优先三方库）')
    p.add_argument('--db', required=True)
    p.add_argument('--hidumper', default='')
    p.add_argument('--peak-ts', type=int, default=0)
    p.add_argument('--output', default='')
    args = p.parse_args()

    if args.peak_ts:
        peak_ts = args.peak_ts
    else:
        peak_ts = get_peak_ts(args.db, args.hidumper or None)
    print(f"峰值: {peak_ts}")
    analyze(args.db, peak_ts, args.output or None)

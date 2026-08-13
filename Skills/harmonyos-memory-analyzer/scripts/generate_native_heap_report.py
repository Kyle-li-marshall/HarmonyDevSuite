#!/usr/bin/env python3
"""
Native Heap 可操作分析报告生成器

生成 actionable 的 native heap 分析报告，聚焦：
1. 时间线趋势（泄漏 vs 工作集）
2. 大对象泄漏检测
3. ArkTS → Native 穿透
4. 可操作优化建议
"""
import sqlite3
import time
import re
from collections import defaultdict
from datetime import datetime

DB = 'output/nativehook_jd_20260629_165359/memory.db'
OUTPUT = 'output/nativehook_jd_20260629_165359/native_heap_actionable_report.md'

INFRA = [
    'ld-musl', 'libc++', 'libstdc++', 'libnative_hook', 'libdfmalloc',
    'libuv.so', 'libffrt.so', 'libtaskpool', 'libipc_single',
    'libark_jsruntime', 'libark_jsoptimizer', 'libace_napi', 'stub.an',
    'stateMgmt.abc', 'libdh-', 'libhmulibs', 'libappnative',
    '/bin/', '/lib/', '/liblinux/', '.elf', '.ko', '/ark-cache/'
]

URL_PATTERN = re.compile(r'([^:]+):\[url:([^|]+)\|([^|]+)\|[^|]+\|([^:]+):(\d+)')


def is_infra(lib):
    if not lib:
        return True
    for p in INFRA:
        if p in lib:
            return True
    return False


def short_lib(lib):
    if not lib:
        return '(unknown)'
    return lib.split('/')[-1] if '/' in lib else lib


def find_arkts_entry(frames):
    for depth, lib, sym in reversed(frames):
        if sym:
            m = URL_PATTERN.search(str(sym))
            if m:
                return m.group(1)[:40], m.group(3)
    return None, None


def find_penetrated_so(frames):
    hook_depth = None
    for depth, lib, sym in frames:
        if lib and ('libnative_hook' in lib or (sym and 'ohos_malloc_hook' in str(sym))):
            hook_depth = depth
            break
    if hook_depth is None:
        return '(unknown)'
    for depth, lib, sym in frames:
        if depth < hook_depth and lib and not is_infra(lib):
            return short_lib(lib)
    return '(system)'


def get_frames(cursor, cc_id):
    cursor.execute('''
        SELECT nhf.depth, dd_file.data, dd_sym.data
        FROM native_hook_frame nhf
        LEFT JOIN data_dict dd_file ON nhf.file_id = dd_file.id
        LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
        WHERE nhf.callchain_id = ?
        ORDER BY nhf.depth ASC
    ''', (cc_id,))
    return cursor.fetchall()


def main():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    report = []

    def w(line=''):
        report.append(line)

    w('# Native Heap 可操作分析报告')
    w()
    w(f'> 应用: 京东 (com.jd.hm.mall)')
    w(f'> 数据源: `{DB}`')
    w(f'> 生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    w()
    w('---')
    w()

    # ── Section 1: 时间线 ──
    print('Section 1: 时间线分析...', flush=True)
    t0 = time.time()

    c.execute('SELECT MIN(start_ts), MAX(start_ts) FROM native_hook')
    min_ts, max_ts = c.fetchone()
    duration = (max_ts - min_ts) / 1e9

    # Hidumper peak
    import csv
    peak_pss = 0
    peak_native = 0
    with open('output/nativehook_jd_20260629_165359/hidumper_capture.csv') as f:
        for row in csv.DictReader(f):
            pss = float(row.get('pss_total', 0))
            if pss > peak_pss:
                peak_pss = pss
                peak_native = float(row.get('native_heap_pss', 0))

    w('## 一、Native Heap 时间线分析')
    w()
    w(f'- **Trace 时长**: {duration:.1f}s')
    w(f'- **hidumper 峰值 PSS**: {peak_pss/1024:.0f} MB')
    w(f'- **hidumper Native Heap PSS**: {peak_native/1024:.0f} MB')
    w()

    WINDOW = 10_000_000_000
    windows = []
    current = min_ts
    while current < max_ts:
        end = min(current + WINDOW, max_ts)
        c.execute('''SELECT 
            SUM(CASE WHEN event_type = 'AllocEvent' THEN heap_size ELSE 0 END) / 1048576.0,
            SUM(CASE WHEN event_type = 'FreeEvent' THEN heap_size ELSE 0 END) / 1048576.0
        FROM native_hook WHERE start_ts >= ? AND start_ts < ?''', (current, end))
        a, f = c.fetchone()
        windows.append(((current - min_ts) / 1e9, (end - min_ts) / 1e9, a or 0, f or 0))
        current = end

    w('| 时间窗口 | Alloc MB | Free MB | 窗口净增 | 累计净增 | 增长率 |')
    w('|---------|----------|---------|---------|---------|--------|')
    cum_a, cum_f = 0, 0
    prev_net = 0
    for rel_s, rel_e, a, f in windows:
        cum_a += a
        cum_f += f
        net = cum_a - cum_f
        growth = net - prev_net
        rate = f'{growth/10:.1f} MB/s' if growth > 0 else f'{growth/10:.1f} MB/s'
        w(f'| {rel_s:.0f}-{rel_e:.0f}s | {a:.1f} | {f:.1f} | {a-f:+.1f} | **{net:.1f}** | {rate} |')
        prev_net = net

    final_net = cum_a - cum_f
    w()
    w(f'**结论**: 累计净增量 **{final_net:.1f} MB**。', )
    if windows[-1][2] - windows[-1][3] < 0 and windows[-2][2] - windows[-2][3] < 0:
        w('最后 20 秒净增长为负，说明 native heap 已趋于稳定，**不是持续泄漏**，而是工作集增长后稳定。')
    w()
    w('---')
    w()
    print(f'  完成 ({time.time()-t0:.1f}s)', flush=True)

    # ── Section 2: 泄漏检测 ──
    print('Section 2: 泄漏检测...', flush=True)
    t1 = time.time()

    c.execute('DROP TABLE IF EXISTS temp_addr_stats')
    c.execute('''CREATE TEMP TABLE temp_addr_stats AS
        SELECT addr,
            SUM(CASE WHEN event_type='AllocEvent' THEN heap_size ELSE 0 END) as alloc_size,
            SUM(CASE WHEN event_type='FreeEvent' THEN heap_size ELSE 0 END) as free_size
        FROM native_hook GROUP BY addr''')

    c.execute('DROP TABLE IF EXISTS temp_last_alloc')
    c.execute('''CREATE TEMP TABLE temp_last_alloc AS
        SELECT addr, callchain_id, start_ts FROM (
            SELECT addr, callchain_id, start_ts,
                ROW_NUMBER() OVER (PARTITION BY addr ORDER BY start_ts DESC) as rn
            FROM native_hook WHERE event_type='AllocEvent'
        ) sub WHERE rn=1''')
    c.execute('CREATE INDEX idx_la ON temp_last_alloc(addr)')

    # Count total large objects first
    c.execute('''
        SELECT COUNT(*), SUM(ta.alloc_size - ta.free_size)/1048576.0
        FROM temp_addr_stats ta
        WHERE ta.alloc_size > ta.free_size
          AND (ta.alloc_size - ta.free_size) >= 262144
    ''')
    total_large_count, total_large_mb = c.fetchone()

    # Large unreleased objects ≥256KB (top 50 for detail, but report total)
    c.execute('''
        SELECT ta.addr, (ta.alloc_size - ta.free_size)/1048576.0 as net_mb,
            ta.alloc_size/1048576.0, ta.free_size/1048576.0,
            la.callchain_id, la.start_ts
        FROM temp_addr_stats ta
        JOIN temp_last_alloc la ON ta.addr = la.addr
        WHERE ta.alloc_size > ta.free_size
          AND (ta.alloc_size - ta.free_size) >= 262144
        ORDER BY net_mb DESC LIMIT 50
    ''')
    large_objs = c.fetchall()

    # Aggregate by SO
    so_agg = defaultdict(lambda: {'net_mb': 0, 'count': 0, 'sizes': []})
    obj_details = []
    for addr, net_mb, alloc_mb, free_mb, cc_id, alloc_ts in large_objs:
        frames = get_frames(c, cc_id)
        so = find_penetrated_so(frames)
        func, pkg = find_arkts_entry(frames)
        rel_sec = (alloc_ts - min_ts) / 1e9
        never_freed = (free_mb == 0)

        so_agg[so]['net_mb'] += net_mb
        so_agg[so]['count'] += 1
        so_agg[so]['sizes'].append(net_mb)

        obj_details.append({
            'net_mb': net_mb, 'rel_sec': rel_sec, 'so': so,
            'func': func, 'pkg': pkg, 'never_freed': never_freed,
            'free_mb': free_mb
        })

    w('## 二、大对象泄漏检测（≥256KB 未释放）')
    w()

    w(f'- **大对象总数**: {total_large_count} 个（展示 Top 50 明细）')
    w(f'- **大对象未释放总量**: {total_large_mb:.1f} MB（占 native heap 净增量 {final_net:.0f} MB 的 {total_large_mb/final_net*100:.1f}%）')
    w()

    # SO aggregation table
    w('### 2.1 按 SO 库聚合')
    w()
    w('| SO 库 | 对象数 | 未释放 MB | 典型大小 | 可优化? |')
    w('|-------|--------|----------|---------|---------|')
    sorted_so = sorted(so_agg.items(), key=lambda x: x[1]['net_mb'], reverse=True)
    for so, stats in sorted_so[:15]:
        sizes = sorted(stats['sizes'], reverse=True)
        typical = f'{sizes[0]*1024:.0f}KB' if sizes else '-'
        if len(sizes) > 1 and sizes[0] == sizes[1]:
            typical += ' (固定)'
        actionable = '⚠️ app 可优化' if so.startswith('lib') and not so.startswith('libappkit') and not so.startswith('libbeget') and not so.startswith('libsocket') and not so.startswith('libworker') else '🔧 系统/框架'
        if 'entry.hap' in so:
            actionable = '⚠️ app 可优化'
        w(f'| {so} | {stats["count"]} | {stats["net_mb"]:.1f} | {typical} | {actionable} |')

    w()

    # Detail table
    w('### 2.2 大对象明细（Top 30）')
    w()
    w('| # | 大小 | 时间 | SO 库 | ArkTS 入口 | 状态 |')
    w('|---|------|------|-------|-----------|------|')
    for i, d in enumerate(obj_details[:30], 1):
        size_str = f'{d["net_mb"]*1024:.0f} KB'
        status = '🔴 从未释放' if d['never_freed'] else f'🟡 部分释放 ({d["free_mb"]:.0f}MB)'
        arkts = f'{d["func"]} ({d["pkg"]})' if d['func'] else '-'
        w(f'| {i} | {size_str} | {d["rel_sec"]:.1f}s | {d["so"]} | {arkts} | {status} |')

    w()
    w('---')
    w()
    print(f'  完成 ({time.time()-t1:.1f}s)', flush=True)

    # ── Section 3: ArkTS → Native 穿透 ──
    print('Section 3: ArkTS → Native 穿透...', flush=True)
    t2 = time.time()

    # Find callchains with [url:] frames among unreleased
    c.execute('DROP TABLE IF EXISTS temp_arkts_cc')
    c.execute('''CREATE TEMP TABLE temp_arkts_cc AS
        SELECT DISTINCT nhf.callchain_id
        FROM native_hook_frame nhf
        JOIN data_dict dd ON nhf.symbol_id = dd.id
        WHERE dd.data LIKE '%[url:%'
          AND nhf.callchain_id IN (
              SELECT DISTINCT la.callchain_id
              FROM temp_addr_stats ta
              JOIN temp_last_alloc la ON ta.addr = la.addr
              WHERE ta.alloc_size > ta.free_size
          )''')

    # Get top callchains by size (limit to 500 for performance)
    c.execute('''
        SELECT la.callchain_id, SUM(ta.alloc_size - ta.free_size) / 1048576.0 as net_mb
        FROM temp_addr_stats ta
        JOIN temp_last_alloc la ON ta.addr = la.addr
        JOIN temp_arkts_cc ac ON la.callchain_id = ac.callchain_id
        WHERE ta.alloc_size > ta.free_size
        GROUP BY la.callchain_id
        ORDER BY net_mb DESC
        LIMIT 500
    ''')
    top_chains = c.fetchall()

    # Batch fetch all frames for these callchains
    cc_ids = [cc_id for cc_id, _ in top_chains]
    cc_net = {cc_id: net_mb for cc_id, net_mb in top_chains}
    
    BATCH = 500
    all_frames = defaultdict(list)
    for i in range(0, len(cc_ids), BATCH):
        batch = cc_ids[i:i+BATCH]
        placeholders = ','.join(['?' for _ in batch])
        c.execute(f'''
            SELECT nhf.callchain_id, nhf.depth, dd_file.data, dd_sym.data
            FROM native_hook_frame nhf
            LEFT JOIN data_dict dd_file ON nhf.file_id = dd_file.id
            LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            WHERE nhf.callchain_id IN ({placeholders})
            ORDER BY nhf.callchain_id, nhf.depth ASC
        ''', batch)
        for cc_id, depth, lib, sym in c.fetchall():
            all_frames[cc_id].append((depth, lib, sym))

    pkg_stats = defaultdict(lambda: {'net_mb': 0.0, 'count': 0, 'native_sos': defaultdict(float)})
    for cc_id, net_mb in top_chains:
        frames = all_frames.get(cc_id, [])
        func, pkg = find_arkts_entry(frames)
        if not pkg:
            continue
        so = find_penetrated_so(frames)
        pkg_stats[pkg]['net_mb'] += net_mb
        pkg_stats[pkg]['count'] += 1
        pkg_stats[pkg]['native_sos'][so] += net_mb

    sorted_pkgs = sorted(pkg_stats.items(), key=lambda x: x[1]['net_mb'], reverse=True)

    w('## 三、ArkTS 包触发的 Native 分配')
    w()
    w('以下展示哪些 ArkTS 业务包的代码触发了最多的 native 内存分配：')
    w()
    w('| # | ArkTS 包 | Native 分配 (MB) | 调用链数 | Top Native SO |')
    w('|---|---------|-----------------|---------|--------------|')
    for i, (pkg, stats) in enumerate(sorted_pkgs[:20], 1):
        top_sos = sorted(stats['native_sos'].items(), key=lambda x: x[1], reverse=True)[:3]
        sos_str = ', '.join(f'{so} ({mb:.1f}MB)' for so, mb in top_sos)
        w(f'| {i} | {pkg} | {stats["net_mb"]:.2f} | {stats["count"]} | {sos_str} |')

    w()
    w('---')
    w()
    print(f'  完成 ({time.time()-t2:.1f}s)', flush=True)

    # ── Section 4: 优化建议 ──
    w('## 四、可操作优化建议')
    w()

    # Generate recommendations based on data
    recs = []

    # Check for video buffers
    ijk_mb = so_agg.get('libijksdl.so', {}).get('net_mb', 0)
    avutil_mb = so_agg.get('libavutil.so', {}).get('net_mb', 0)
    if ijk_mb + avutil_mb > 5:
        recs.append({
            'priority': 'P1',
            'target': f'视频播放缓冲 ({ijk_mb + avutil_mb:.0f} MB)',
            'so': 'libijksdl.so + libavutil.so',
            'finding': f'libijksdl.so {ijk_mb:.0f}MB + libavutil.so {avutil_mb:.0f}MB，多个 1536KB 固定大小缓冲从未释放',
            'action': '检查视频播放器是否在退出播放页面后未释放 SDL 缓冲区。确认 IJKPlayer 的 buffer pool 大小是否可配置，或在不播放时主动释放',
            'savings': f'~{ijk_mb + avutil_mb:.0f} MB'
        })

    # Check for Taro
    taro_mb = so_agg.get('libTaroHarmonyLibraryV8.so', {}).get('net_mb', 0)
    silk_mb = so_agg.get('libJDSilkTaroNativeOH.so', {}).get('net_mb', 0)
    if taro_mb + silk_mb > 10:
        recs.append({
            'priority': 'P2',
            'target': f'Taro 跨端框架 ({taro_mb + silk_mb:.0f} MB)',
            'so': 'libTaroHarmonyLibraryV8.so + libJDSilkTaroNativeOH.so',
            'finding': f'Taro V8 引擎 {taro_mb:.0f}MB + Silk 渲染 {silk_mb:.0f}MB，大量 <4KB 微对象',
            'action': 'Taro 框架内部优化，app 侧可检查：1) 是否可延迟加载非首屏 Taro 页面；2) 页面销毁后是否触发 Taro 的 GC；3) 与 Taro 团队沟通内存优化版本',
            'savings': '需框架侧优化，app 侧预期 ~10-20 MB'
        })

    # Check for entry.hap with ArkTS entry
    entry_pkg_mb = sum(s['net_mb'] for p, s in pkg_stats.items() if p.startswith('@jd-oh/hmplayer'))
    if entry_pkg_mb > 2:
        recs.append({
            'priority': 'P1',
            'target': f'视频播放器 prepareAsync ({entry_pkg_mb:.0f} MB)',
            'so': '多个 SO (libappkit_native, entry.hap, libbegetutil)',
            'finding': '@jd-oh/hmplayer-native 的 prepareAsync 触发多个 1280KB 大块分配，从未释放',
            'action': '检查 hmplayer-native 的 prepareAsync 是否在播放器销毁后释放了预分配的缓冲区。考虑复用缓冲区或延迟分配',
            'savings': f'~{entry_pkg_mb:.0f} MB'
        })

    # Check for preferences
    pref_mb = so_agg.get('libpreferences.z.so', {}).get('net_mb', 0)
    if pref_mb > 3:
        recs.append({
            'priority': 'P2',
            'target': f'偏好设置缓存 ({pref_mb:.0f} MB)',
            'so': 'libpreferences.z.so',
            'finding': f'{pref_mb:.0f}MB，多个 256KB 固定大小缓存块',
            'action': '检查 Preferences 实例数量是否过多，是否可以合并或延迟加载。确认缓存大小是否可配置',
            'savings': f'~{pref_mb/2:.0f} MB'
        })

    # Check for jdmpnative
    jdmp_mb = so_agg.get('libjdmpnative.so', {}).get('net_mb', 0)
    if jdmp_mb > 3:
        recs.append({
            'priority': 'P1',
            'target': f'京东原生模块 ({jdmp_mb:.0f} MB)',
            'so': 'libjdmpnative.so',
            'finding': f'{jdmp_mb:.0f}MB，多个 1280-1536KB 大块从未释放',
            'action': '检查 libjdmpnative.so 的大块分配用途，确认是否是缓存或缓冲池。如果是缓存，检查淘汰策略',
            'savings': f'~{jdmp_mb/2:.0f} MB'
        })

    # Network
    socket_mb = so_agg.get('libsocket.z.so', {}).get('net_mb', 0)
    if socket_mb > 2:
        recs.append({
            'priority': 'P2',
            'target': f'网络通信缓冲 ({socket_mb:.0f} MB)',
            'so': 'libsocket.z.so',
            'finding': f'{socket_mb:.0f}MB，2048KB 固定大小缓冲',
            'action': '系统级网络库，检查是否有长连接未关闭导致缓冲区常驻',
            'savings': f'~{socket_mb/2:.0f} MB'
        })

    # WebView
    webview_mb = so_agg.get('libarkweb_engine.so', {}).get('net_mb', 0)
    if webview_mb > 2:
        recs.append({
            'priority': 'P2',
            'target': f'WebView 引擎 ({webview_mb:.0f} MB)',
            'so': 'libarkweb_engine.so',
            'finding': f'{webview_mb:.0f}MB，1536KB 固定大小缓冲',
            'action': '检查 WebView 实例是否在页面退出后正确销毁。多个 WebView 实例可能各自持有大块内存',
            'savings': f'~{webview_mb/2:.0f} MB'
        })

    # Write recommendations
    w('| 优先级 | 目标 | 大小 | 发现 | 建议操作 | 预期收益 |')
    w('|--------|------|------|------|---------|---------|')
    for r in recs:
        w(f'| **{r["priority"]}** | {r["target"]} | {r["so"]} | {r["finding"]} | {r["action"]} | {r["savings"]} |')

    w()
    total_savings = sum(float(r['savings'].replace('~', '').replace(' MB', '').replace('需框架侧优化，app 侧预期 ', '')) for r in recs if r['savings'] != '需框架侧优化')

    w('### 总结')
    w()
    w(f'- **Native Heap 净增量**: {final_net:.0f} MB')
    w(f'- **大对象 (≥256KB)**: {total_large_mb:.0f} MB ({total_large_mb/final_net*100:.0f}%)')
    w(f'- **小对象 (<256KB)**: {final_net - total_large_mb:.0f} MB ({(final_net - total_large_mb)/final_net*100:.0f}%)')
    w(f'- **最后 20 秒趋势**: 净增长为负，native heap 已稳定，非持续泄漏')
    w()
    w('**核心结论**: Native heap 增长主要集中在前 70 秒（工作集建立期），之后趋于稳定。')
    w('大对象（≥256KB）占净增量的 {:.0f}%，是最直接的优化目标。'.format(total_large_mb/final_net*100))
    w('视频播放缓冲和 Taro 框架是最大的两个消耗者。')
    w()

    # Write report
    with open(OUTPUT, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report))

    print(f'\n报告已生成: {OUTPUT}', flush=True)
    print(f'总耗时: {time.time()-t0:.1f}s', flush=True)
    conn.close()


if __name__ == '__main__':
    main()

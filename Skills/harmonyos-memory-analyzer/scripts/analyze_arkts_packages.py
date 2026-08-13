#!/usr/bin/env python3
"""
ArkTS 包聚类分析脚本 (SQL 优化版 v2)

核心优化：使用 materialized temp tables + indexes 替代 CTE，
将 373K 调用链的包映射从 600s+ 降到 ~40s。

规则：
1. 从 depth 0 开始往下扫描
2. 找到最顶层的 ArkTS 业务包（depth 最小的 [url:...] 帧）
3. 归因到它
4. @ohos/* 和 entry 模块：如果是最顶层的就单独统计，如果被其他包调用就归到调用方
5. 纯系统栈（无 [url:] 帧）忽略不计

用法：
    python3 analyze_arkts_packages.py \
        --db output/xxx/memory.db \
        [--output output/xxx/arkts_package_analysis.md]
"""

import argparse
import sqlite3
import re
import time
from typing import Dict, Optional
from collections import defaultdict
from datetime import datetime


class ArkTSPackageAnalyzer:
    """ArkTS 包聚类分析器 (SQL 优化版 v2)"""
    
    def __init__(self, db_path: str, verbose: bool = True):
        self.db_path = db_path
        self.verbose = verbose
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.peak_ts_ns = self._get_peak_timestamp()
        if self.verbose:
            print(f"峰值时间戳: {self.peak_ts_ns} ns")
    
    def _get_peak_timestamp(self) -> int:
        self.cursor.execute("SELECT MAX(start_ts) FROM native_hook")
        result = self.cursor.fetchone()
        return result[0] if result else 0
    
    def _extract_package_name(self, symbol_data: str) -> Optional[str]:
        """
        从符号数据提取包名。
        格式: [url:module|package|version|file:line:col]
        - module: 编译后的模块名（通常是 entry）
        - package: 实际的包名（@jd-oh/base-network, @ohos/axios 等）
        始终使用 package 字段，因为 entry 模块包含所有编译后的业务代码。

        BUGFIX(E009): 必须取 group(2) 即 package 字段，不能取 group(1) 即 module 字段。
        module 几乎都是 "entry"，取错会导致 70%+ 内存归到 entry，看不到真正的业务包。
        """
        if not symbol_data:
            return None
        match = re.search(r'\[url:([^|]+)\|([^|]+)\|', symbol_data)
        if match:
            # BUGFIX(E009): group(2) = package，不是 group(1) = module
            package = match.group(2)
            return package
        return None
    
    def analyze_packages(self) -> Dict:
        """
        分析 ArkTS 包聚类（materialized temp tables 版本）

        BUGFIX(E011): 必须用 materialized temp tables + indexes，不能用 CTE 自连接。
        SQLite CTE 不物化，373K 调用链 × 100万帧的 CTE 自连接会超时 >600s。
        BUGFIX(E014): 必须用峰值时间戳过滤 (start_ts <= peak_ts_ns)，否则数据偏大 ~39%。
        """
        t0 = time.time()
        
        # ── Step 1: 创建未释放分配临时表（带峰值时间戳过滤） ──
        if self.verbose:
            print("Step 1: 创建未释放分配临时表...")
        
        self.cursor.execute("DROP TABLE IF EXISTS temp_unreleased_arkts")
        self.cursor.execute("""
            CREATE TEMP TABLE temp_unreleased_arkts AS
            SELECT 
                nh.callchain_id,
                nh.addr,
                nh.heap_size
            FROM native_hook nh
            WHERE nh.event_type = 'ARKTS_HEAP_Alloc_Event'
              AND nh.start_ts <= ?
              AND nh.addr NOT IN (
                  SELECT addr FROM native_hook
                  WHERE event_type = 'ARKTS_HEAP_Free_Event'
                    AND start_ts <= ?
              )
        """, (self.peak_ts_ns, self.peak_ts_ns))
        
        self.cursor.execute("SELECT COUNT(*), SUM(heap_size)/1024.0/1024.0 FROM temp_unreleased_arkts")
        count, total_mb = self.cursor.fetchone()
        if self.verbose:
            print(f"  未释放分配: {count}, 总内存: {total_mb:.2f} MB ({time.time()-t0:.1f}s)")
        
        # ── Step 2: 提取所有 ArkTS 帧（materialized，不用 CTE） ──
        t1 = time.time()
        if self.verbose:
            print("Step 2: 提取 ArkTS 帧到临时表...")
        
        self.cursor.execute("DROP TABLE IF EXISTS temp_arkts_frames")
        self.cursor.execute("""
            CREATE TEMP TABLE temp_arkts_frames AS
            SELECT 
                nhf.callchain_id,
                nhf.depth,
                dd_sym.data as symbol_data
            FROM native_hook_frame nhf
            JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            WHERE dd_sym.data LIKE '%[url:%'
              AND nhf.callchain_id IN (SELECT DISTINCT callchain_id FROM temp_unreleased_arkts)
        """)
        
        self.cursor.execute("SELECT COUNT(*) FROM temp_arkts_frames")
        frame_count = self.cursor.fetchone()[0]
        if self.verbose:
            print(f"  ArkTS 帧数: {frame_count} ({time.time()-t1:.1f}s)")
        
        # ── Step 3: 创建索引加速 min-depth 查询 ──
        t2 = time.time()
        if self.verbose:
            print("Step 3: 创建索引...")
        
        self.cursor.execute("CREATE INDEX idx_af_cc_depth ON temp_arkts_frames(callchain_id, depth)")
        if self.verbose:
            print(f"  索引创建完成 ({time.time()-t2:.1f}s)")
        
        # ── Step 4: 找每个调用链的 min-depth ArkTS 帧 ──
        t3 = time.time()
        if self.verbose:
            print("Step 4: 找每个调用链的最顶层 ArkTS 帧...")
        
        self.cursor.execute("DROP TABLE IF EXISTS temp_min_depth")
        self.cursor.execute("""
            CREATE TEMP TABLE temp_min_depth AS
            SELECT callchain_id, MIN(depth) as min_depth
            FROM temp_arkts_frames
            GROUP BY callchain_id
        """)
        
        self.cursor.execute("DROP TABLE IF EXISTS temp_callchain_top_pkg")
        self.cursor.execute("""
            CREATE TEMP TABLE temp_callchain_top_pkg AS
            SELECT af.callchain_id, af.depth, af.symbol_data
            FROM temp_arkts_frames af
            JOIN temp_min_depth md 
              ON af.callchain_id = md.callchain_id AND af.depth = md.min_depth
        """)
        
        self.cursor.execute("SELECT COUNT(*) FROM temp_callchain_top_pkg")
        cc_count = self.cursor.fetchone()[0]
        if self.verbose:
            print(f"  有 ArkTS 帧的调用链: {cc_count} ({time.time()-t3:.1f}s)")
        
        # ── Step 5: 在 Python 中解析包名 ──
        t4 = time.time()
        if self.verbose:
            print("Step 5: 解析包名...")
        
        self.cursor.execute("SELECT callchain_id, symbol_data FROM temp_callchain_top_pkg")
        
        callchain_pkg_map = {}
        for callchain_id, symbol_data in self.cursor.fetchall():
            pkg = self._extract_package_name(symbol_data)
            if pkg:
                callchain_pkg_map[callchain_id] = pkg
        
        if self.verbose:
            print(f"  成功解析包名: {len(callchain_pkg_map)} ({time.time()-t4:.1f}s)")
        
        # ── Step 6: 穿透 @ohos/* 顶层 ──
        t5 = time.time()
        if self.verbose:
            print("Step 6: 穿透 @ohos/* 顶层，查找更深层的业务包...")
        
        ohos_callchains = [cc_id for cc_id, pkg in callchain_pkg_map.items() 
                          if pkg.startswith('@ohos/')]
        
        penetrated = 0
        if ohos_callchains:
            # 用 materialized temp table 替代 CTE
            self.cursor.execute("DROP TABLE IF EXISTS temp_ohos_top")
            
            # 分批插入 @ohos/* 调用链的 top depth
            ohos_data = [(cc_id, ) for cc_id in ohos_callchains]
            self.cursor.execute("""
                CREATE TEMP TABLE temp_ohos_top AS
                SELECT callchain_id, depth as top_depth 
                FROM temp_callchain_top_pkg 
                WHERE callchain_id IN ({})
            """.format(','.join(['?' for _ in ohos_callchains])), ohos_callchains)
            
            # 找更深层的 ArkTS 帧
            self.cursor.execute("DROP TABLE IF EXISTS temp_deeper_frames")
            self.cursor.execute("""
                CREATE TEMP TABLE temp_deeper_frames AS
                SELECT 
                    af.callchain_id,
                    af.depth,
                    af.symbol_data
                FROM temp_arkts_frames af
                JOIN temp_ohos_top ot ON af.callchain_id = ot.callchain_id
                WHERE af.depth > ot.top_depth
            """)
            
            self.cursor.execute("DROP TABLE IF EXISTS temp_min_deeper")
            self.cursor.execute("""
                CREATE TEMP TABLE temp_min_deeper AS
                SELECT callchain_id, MIN(depth) as min_depth
                FROM temp_deeper_frames
                GROUP BY callchain_id
            """)
            
            self.cursor.execute("""
                SELECT df.callchain_id, df.symbol_data
                FROM temp_deeper_frames df
                JOIN temp_min_deeper md 
                  ON df.callchain_id = md.callchain_id AND df.depth = md.min_depth
            """)
            
            for cc_id, sym_data in self.cursor.fetchall():
                deeper_pkg = self._extract_package_name(sym_data)
                if deeper_pkg and not deeper_pkg.startswith('@ohos/'):
                    callchain_pkg_map[cc_id] = deeper_pkg
                    penetrated += 1
            
            # Cleanup intermediate tables
            for tbl in ['temp_ohos_top', 'temp_deeper_frames', 'temp_min_deeper']:
                self.cursor.execute(f"DROP TABLE IF EXISTS {tbl}")
        
        if self.verbose:
            print(f"  @ohos/* 顶层: {len(ohos_callchains)}, 穿透到业务包: {penetrated} ({time.time()-t5:.1f}s)")
        
        # ── Step 7: 聚合统计（纯 SQL） ──
        t6 = time.time()
        if self.verbose:
            print("Step 7: 聚合统计...")
        
        # 创建 callchain→pkg 映射表
        self.cursor.execute("DROP TABLE IF EXISTS temp_cc_pkg")
        self.cursor.execute("""
            CREATE TEMP TABLE temp_cc_pkg (
                callchain_id INTEGER PRIMARY KEY,
                package TEXT
            )
        """)
        
        # 批量插入
        pkg_items = [(cc_id, pkg) for cc_id, pkg in callchain_pkg_map.items()]
        self.cursor.executemany("INSERT INTO temp_cc_pkg VALUES (?, ?)", pkg_items)
        
        # 纯 SQL 聚合
        self.cursor.execute("""
            SELECT 
                cp.package,
                COUNT(*) as addr_count,
                SUM(ua.heap_size) / 1024.0 / 1024.0 as unreleased_mb
            FROM temp_unreleased_arkts ua
            JOIN temp_cc_pkg cp ON ua.callchain_id = cp.callchain_id
            GROUP BY cp.package
            ORDER BY unreleased_mb DESC
        """)
        
        results = []
        for pkg, addr_count, unreleased_mb in self.cursor.fetchall():
            results.append({
                'package': pkg,
                'addr_count': addr_count,
                'unreleased_mb': round(unreleased_mb, 2),
            })
        
        if self.verbose:
            print(f"  聚合完成 ({time.time()-t6:.1f}s)")
        
        # ── 内置校验：检测常见 bug 回归 ──
        total_mb = sum(r['unreleased_mb'] for r in results)
        if total_mb > 0:
            entry_mb = sum(r['unreleased_mb'] for r in results if r['package'] == 'entry')
            entry_pct = entry_mb / total_mb * 100
            if entry_pct > 50:
                print(f"\n⚠️  WARNING: entry 占比 {entry_pct:.1f}%（{entry_mb:.2f}/{total_mb:.2f} MB）")
                print("   可能原因: _extract_package_name() 取了 module 字段而非 package 字段 (E009)")
                print("   检查: [url:entry|@jd-oh/xxx|...] 中应取第二个字段 @jd-oh/xxx，不是 entry")
        
        # Cleanup all temp tables
        for tbl in ['temp_unreleased_arkts', 'temp_arkts_frames', 'temp_min_depth',
                     'temp_callchain_top_pkg', 'temp_cc_pkg']:
            self.cursor.execute(f"DROP TABLE IF EXISTS {tbl}")
        
        total_time = time.time() - t0
        if self.verbose:
            print(f"\n总耗时: {total_time:.1f}s")
        
        return {
            'packages': results,
            'total_unreleased_mb': sum(r['unreleased_mb'] for r in results),
            'total_addr_count': sum(r['addr_count'] for r in results),
            'total_callchains_with_pkg': len(callchain_pkg_map),
        }
    
    def generate_report(self, output_path: str):
        if self.verbose:
            print("生成分析报告...\n")
        
        analysis = self.analyze_packages()
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# ArkTS 包聚类分析报告\n\n")
            f.write(f"> 数据源: `{self.db_path}`\n")
            f.write(f"> 峰值时间戳: {self.peak_ts_ns} ns\n")
            f.write(f"> 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            f.write("---\n\n")
            
            f.write("## 一、总体概况\n\n")
            f.write(f"- **未释放内存总量**: {analysis['total_unreleased_mb']:.2f} MB\n")
            f.write(f"- **未释放分配数量**: {analysis['total_addr_count']}\n")
            f.write(f"- **有包归属的调用链数**: {analysis['total_callchains_with_pkg']}\n")
            f.write(f"- **ArkTS 包数量**: {len(analysis['packages'])}\n\n")
            
            f.write("---\n\n")
            
            f.write("## 二、包聚类统计 (Top 30)\n\n")
            f.write("| 排名 | 包名 | 地址数 | 未释放内存 (MB) | 占比 |\n")
            f.write("|------|------|--------|----------------|------|\n")
            
            for i, pkg in enumerate(analysis['packages'][:30], 1):
                pct = (pkg['unreleased_mb'] / analysis['total_unreleased_mb'] * 100) if analysis['total_unreleased_mb'] > 0 else 0
                f.write(f"| {i} | {pkg['package']} | {pkg['addr_count']} | {pkg['unreleased_mb']:.2f} | {pct:.1f}% |\n")
            
            f.write("\n---\n\n")
            
            f.write("## 三、Top 10 包详细分析\n\n")
            
            for i, pkg in enumerate(analysis['packages'][:10], 1):
                f.write(f"### {i}. {pkg['package']}\n\n")
                f.write(f"- **未释放内存**: {pkg['unreleased_mb']:.2f} MB\n")
                f.write(f"- **地址数量**: {pkg['addr_count']}\n")
                if pkg['addr_count'] > 0:
                    avg_bytes = pkg['unreleased_mb'] * 1024 * 1024 / pkg['addr_count']
                    f.write(f"- **平均分配大小**: {avg_bytes:.0f} bytes\n")
                f.write("\n")
            
            f.write("---\n\n")
            
            # 分类汇总
            f.write("## 四、分类汇总\n\n")
            
            ohos_mb = sum(p['unreleased_mb'] for p in analysis['packages'] if p['package'].startswith('@ohos/'))
            ohos_count = sum(p['addr_count'] for p in analysis['packages'] if p['package'].startswith('@ohos/'))
            entry_mb = sum(p['unreleased_mb'] for p in analysis['packages'] if p['package'] == 'entry')
            entry_count = sum(p['addr_count'] for p in analysis['packages'] if p['package'] == 'entry')
            biz_mb = sum(p['unreleased_mb'] for p in analysis['packages'] 
                        if not p['package'].startswith('@ohos/') and p['package'] != 'entry')
            biz_count = sum(p['addr_count'] for p in analysis['packages'] 
                           if not p['package'].startswith('@ohos/') and p['package'] != 'entry')
            
            total = analysis['total_unreleased_mb']
            f.write("| 分类 | 地址数 | 未释放内存 (MB) | 占比 |\n")
            f.write("|------|--------|----------------|------|\n")
            if total > 0:
                f.write(f"| 业务包 (@jd-oh/* 等) | {biz_count} | {biz_mb:.2f} | {biz_mb/total*100:.1f}% |\n")
                f.write(f"| entry 模块 | {entry_count} | {entry_mb:.2f} | {entry_mb/total*100:.1f}% |\n")
                f.write(f"| 系统包 (@ohos/*) | {ohos_count} | {ohos_mb:.2f} | {ohos_mb/total*100:.1f}% |\n")
            f.write(f"| **合计** | **{analysis['total_addr_count']}** | **{total:.2f}** | **100%** |\n")
            
            f.write("\n---\n\n")
            
            f.write("## 五、优化建议\n\n")
            top3 = analysis['packages'][:3]
            if top3:
                f.write("### 优先优化 Top 3 包\n\n")
                for pkg in top3:
                    f.write(f"- **{pkg['package']}** ({pkg['unreleased_mb']:.2f} MB): ")
                    if pkg['package'].startswith('@ohos/'):
                        f.write("系统包，检查是否有不必要的调用或缓存\n")
                    elif pkg['package'] == 'entry':
                        f.write("应用入口模块，检查页面级内存管理\n")
                    else:
                        f.write("业务包，检查内存泄漏和缓存策略\n")
                f.write("\n")
            
            f.write("### 通用建议\n\n")
            f.write("1. **检查内存泄漏**: 对于未释放内存较多的包，检查是否有对象未释放\n")
            f.write("2. **优化缓存策略**: 大对象应考虑 LRU 缓存，避免无限增长\n")
            f.write("3. **检查图片资源**: 图片解码是常见的内存大户，确认分辨率适配\n")
        
        if self.verbose:
            print(f"报告已生成: {output_path}")
    
    def close(self):
        self.conn.close()


def main():
    parser = argparse.ArgumentParser(description='ArkTS 包聚类分析 (SQL 优化版 v2)')
    parser.add_argument('--db', required=True, help='memory.db 路径')
    parser.add_argument('--output', default='arkts_package_analysis.md', help='输出报告路径')
    parser.add_argument('--verbose', action='store_true', default=True, help='显示详细信息')
    
    args = parser.parse_args()
    
    analyzer = ArkTSPackageAnalyzer(args.db, args.verbose)
    try:
        analyzer.generate_report(args.output)
    finally:
        analyzer.close()


if __name__ == '__main__':
    main()

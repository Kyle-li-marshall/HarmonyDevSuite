#!/usr/bin/env python3
"""
峰值内存分析脚本（事件模式）

基于 statistics_interval=0 的事件模式数据，分析峰值时刻的内存分配情况。

功能：
1. 从 hidumper CSV 识别峰值时刻
2. 通过 clock_snapshot 对齐到 trace 时间轴
3. 分析从 trace 开始到峰值时刻的累计内存分配
4. 多维度分解：SO库、穿透归属、入口函数、分配大小、线程

用法：
    python3 analyze_peak_memory.py \
        --db output/xxx/memory.db \
        --hidumper output/xxx/hidumper_memory.csv \
        [--output output/xxx/peak_memory_report.md] \
        [--peak-strategy pss_max]
"""

import argparse
import csv
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

try:
    import matplotlib
    matplotlib.use('Agg')  # 使用非交互式后端
    import matplotlib.pyplot as plt
    import numpy as np
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


class PeakMemoryAnalyzer:
    """峰值内存分析器（事件模式）"""
    
    def __init__(self, db_path: str, hidumper_path: str, 
                 peak_strategy: str = 'pss_max', verbose: bool = True,
                 hidumper_detail_path: str = None,
                 smaps_detail_path: str = None,
                 gpumem_path: str = None,
                 gpumem_channels_path: str = None):
        self.db_path = db_path
        self.hidumper_path = hidumper_path
        # E026: 如果 hidumper_detail_path 未指定，fallback 到 hidumper_path
        # 两者通常是同一个文件（hidumper_capture.csv），避免 PSS/GL 显示 0
        self.hidumper_detail_path = hidumper_detail_path or hidumper_path
        self.smaps_detail_path = smaps_detail_path
        self.gpumem_path = gpumem_path
        self.gpumem_channels_path = gpumem_channels_path
        self.peak_strategy = peak_strategy
        self.verbose = verbose
        
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        
        self.hidumper_data = []
        self.hidumper_detail_data = []
        self.smaps_detail_data = []
        self.gpumem_summary = []
        self.gpumem_channels = []
        self.peak_info = {}
        self.peak_ts_ns = 0
        self.clock_snapshot = {}
        
        self._load_hidumper_data()
        self._load_hidumper_detail()
        self._detect_peak()
        self._load_clock_snapshot()
        self._align_timestamp()
        if self.smaps_detail_path:
            self._load_smaps_detail()
        if self.gpumem_path or self.gpumem_channels_path:
            self.load_gpumem_data()
        self._build_temp_tables()
    
    def _load_hidumper_data(self):
        """加载 hidumper CSV 数据"""
        if self.verbose:
            print(f"加载 hidumper 数据: {self.hidumper_path}")
        
        with open(self.hidumper_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    # 支持 pss_kb 或 pss_total 列名
                    pss_value = row.get('pss_kb') or row.get('pss_total')
                    if pss_value is None:
                        raise KeyError('pss_kb or pss_total')
                    
                    entry = {
                        'timestamp': int(float(row['timestamp'])),
                        'pss_kb': int(float(pss_value)),
                        'pss_anon_kb': int(float(row.get('pss_anon_kb', 0))),
                        'pss_mb': int(float(pss_value)) / 1024.0,
                        'pss_anon_mb': int(float(row.get('pss_anon_kb', 0))) / 1024.0,
                        'rss_kb': int(float(row.get('rss_kb', 0))),
                        'pss_file_kb': int(float(row.get('pss_file_kb', 0))),
                        'pss_shmem_kb': int(float(row.get('pss_shmem_kb', 0))),
                        'anonymous_kb': int(float(row.get('anonymous_kb', 0))),
                        'swap_kb': int(float(row.get('swap_kb', 0))),
                        'shared_clean_kb': int(float(row.get('shared_clean_kb', 0))),
                        'shared_dirty_kb': int(float(row.get('shared_dirty_kb', 0))),
                        'private_clean_kb': int(float(row.get('private_clean_kb', 0))),
                        'private_dirty_kb': int(float(row.get('private_dirty_kb', 0))),
                        'referenced_kb': int(float(row.get('referenced_kb', 0))),
                        'anon_hugepages_kb': int(float(row.get('anon_hugepages_kb', 0))),
                        'shmem_pmd_mapped_kb': int(float(row.get('shmem_pmd_mapped_kb', 0))),
                        'shared_hugetlb_kb': int(float(row.get('shared_hugetlb_kb', 0))),
                        'private_hugetlb_kb': int(float(row.get('private_hugetlb_kb', 0))),
                        'swap_pss_kb': int(float(row.get('swap_pss_kb', 0))),
                        'locked_kb': int(row.get('locked_kb', 0)),
                    }
                    self.hidumper_data.append(entry)
                except (ValueError, KeyError) as e:
                    if self.verbose:
                        print(f"  警告: 跳过无效行: {e}")
                    continue
        
        if self.verbose:
            print(f"  样本数: {len(self.hidumper_data)}")
            if self.hidumper_data:
                print(f"  时间范围: {self.hidumper_data[0]['timestamp']} ~ {self.hidumper_data[-1]['timestamp']} ms")
    
    def _detect_peak(self):
        """检测峰值时刻"""
        if not self.hidumper_data:
            raise ValueError("hidumper 数据为空，无法检测峰值")
        
        if self.verbose:
            print(f"\n检测峰值（策略: {self.peak_strategy}）...")
        
        # 使用 hidumper_detail_data 的 pss_total 作为峰值（历史数据显示其峰值始终比 smaps 高 23%）
        self.hidumper_peak_ts = None
        if self.hidumper_detail_data:
            peak_detail = max(self.hidumper_detail_data, key=lambda x: x['pss_total_kb'])
            peak_ts = peak_detail['timestamp']
            self.hidumper_peak_ts = peak_ts
            peak = min(self.hidumper_data, key=lambda x: abs(x['timestamp'] - peak_ts))
            
            if self.verbose:
                print(f"  使用 hidumper 峰值（pss_total）: {peak_detail['pss_total_kb']:,} KB = {peak_detail['pss_total_kb']/1024:.2f} MB")
                print(f"  峰值时刻: {peak_ts} ms")
        else:
            if self.peak_strategy == 'pss_max':
                peak = max(self.hidumper_data, key=lambda x: x['pss_kb'])
            elif self.peak_strategy == 'anon_max':
                peak = max(self.hidumper_data, key=lambda x: x['pss_anon_kb'])
            elif self.peak_strategy == 'smoothed':
                window = 5
                if len(self.hidumper_data) < window:
                    peak = max(self.hidumper_data, key=lambda x: x['pss_kb'])
                else:
                    smoothed = []
                    for i in range(len(self.hidumper_data) - window + 1):
                        window_data = self.hidumper_data[i:i+window]
                        avg_pss = sum(d['pss_kb'] for d in window_data) / window
                        smoothed.append({
                            'timestamp': window_data[window//2]['timestamp'],
                            'pss_kb': int(avg_pss),
                            'pss_anon_kb': window_data[window//2]['pss_anon_kb'],
                            'pss_mb': avg_pss / 1024.0,
                            'pss_anon_mb': window_data[window//2]['pss_anon_mb'],
                            **{k: window_data[window//2].get(k, 0) for k in ['rss_kb', 'pss_file_kb', 'pss_shmem_kb', 'anonymous_kb', 'swap_kb', 'shared_clean_kb', 'shared_dirty_kb', 'private_clean_kb', 'private_dirty_kb', 'referenced_kb', 'anon_hugepages_kb', 'shmem_pmd_mapped_kb', 'shared_hugetlb_kb', 'private_hugetlb_kb', 'swap_pss_kb', 'locked_kb']}
                        })
                    peak = max(smoothed, key=lambda x: x['pss_kb'])
            else:
                raise ValueError(f"未知的峰值策略: {self.peak_strategy}")
        
        self.peak_info = peak
        
        if self.verbose:
            print(f"  峰值时刻: {peak['timestamp']} ms")
            print(f"  峰值 PSS: {peak['pss_mb']:.2f} MB")
            
            has_smaps_detail = (peak.get('pss_anon_mb', 0) + peak.get('rss_kb', 0)) > 0
            if has_smaps_detail:
                print(f"  峰值 PSS_Anon: {peak['pss_anon_mb']:.2f} MB")
                print(f"  峰值 RSS: {peak['rss_kb']/1024:.2f} MB")
    
    def _load_clock_snapshot(self):
        """加载 clock_snapshot"""
        if self.verbose:
            print(f"\n加载 clock_snapshot...")
        
        self.cursor.execute("""
            SELECT clock_name, ts 
            FROM clock_snapshot 
            WHERE clock_name IN ('boottime', 'realtime')
        """)
        
        for row in self.cursor.fetchall():
            self.clock_snapshot[row[0]] = row[1]
        
        if 'boottime' not in self.clock_snapshot or 'realtime' not in self.clock_snapshot:
            raise ValueError("clock_snapshot 表中缺少 boottime 或 realtime")
        
        if self.verbose:
            print(f"  boottime: {self.clock_snapshot['boottime']:,} ns")
            print(f"  realtime: {self.clock_snapshot['realtime']:,} ns")
    
    def _align_timestamp(self):
        """对齐时间戳"""
        if self.verbose:
            print(f"\n对齐时间戳...")
        
        # 使用 hidumper 峰值时刻（如果有）或 smaps 峰值时刻
        if self.hidumper_peak_ts:
            hidumper_ts_ns = self.hidumper_peak_ts * 1_000_000
        else:
            hidumper_ts_ns = self.peak_info['timestamp'] * 1_000_000
        offset = self.clock_snapshot['realtime'] - self.clock_snapshot['boottime']
        self.peak_ts_ns = hidumper_ts_ns - offset
        
        if self.verbose:
            print(f"  峰值对齐到 trace: {self.peak_ts_ns:,} ns")
        
        self.cursor.execute("SELECT MIN(start_ts), MAX(start_ts) FROM native_hook")
        min_ts, max_ts = self.cursor.fetchone()
        
        self.trace_range = (min_ts, max_ts)
        self.trace_duration_sec = (max_ts - min_ts) / 1e9
        
        if self.verbose:
            print(f"  trace 时间范围: {min_ts:,} ~ {max_ts:,} ns")
            print(f"  trace 时长: {self.trace_duration_sec:.2f} 秒")
        
        if min_ts <= self.peak_ts_ns <= max_ts:
            if self.verbose:
                print(f"  ✓ 峰值时刻在 trace 范围内")
                print(f"    距离 trace 开始: {(self.peak_ts_ns - min_ts) / 1e9:.2f} 秒")
                print(f"    距离 trace 结束: {(max_ts - self.peak_ts_ns) / 1e9:.2f} 秒")
        else:
            # 如果峰值在 trace 范围外，使用 trace 的最后一个时间点
            if self.peak_ts_ns > max_ts:
                if self.verbose:
                    print(f"  ⚠ 峰值时刻在 trace 结束后 {(self.peak_ts_ns - max_ts) / 1e9:.2f} 秒")
                    print(f"  → 使用 trace 最后一个时间点作为分析终点")
                self.peak_ts_ns = max_ts
            else:
                if self.verbose:
                    print(f"  ⚠ 峰值时刻在 trace 开始前 {(min_ts - self.peak_ts_ns) / 1e9:.2f} 秒")
                    print(f"  → 使用 trace 第一个时间点作为分析起点")
                self.peak_ts_ns = min_ts
    
    def _is_cpp_library(self, library_path: str) -> bool:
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
        if not library_path:
            return False
        return 'ld-musl-aarch64.so' in library_path or 'ld-musl-arm.so' in library_path
    
    def _is_infrastructure_library(self, library_path: str) -> bool:
        """
        判断是否是基础设施库（需要穿透到更上层的业务调用者）。

        BUGFIX(E008): libuv.so 和 libffrt.so 必须在此列表中，否则穿透时
        会停在这些系统级库，导致 76 MB+ 归错库。发现新的系统级库被错误归属时，
        及时加入此列表。
        BUGFIX(E007): 非基础设施库不应被穿透。只有真正的系统级库才在此列表中。
        """
        if not library_path:
            return False
        
        exact_matches = [
            'libc-sys.so',
            'libdfmalloc.z.so',
            'libnative_hook.z.so',
            'libark_jsruntime.so',
            'libark_jsoptimizer.so',
            'libace_napi.z.so',
            'stub.an',
            'stateMgmt.abc',
            'libdh-linux.so',
            'libdh-lnxbase.so.1.0',
            'libdh.so.0.1',
            'libhmulibs.so.0.1',
            'libappnative.so',
            'libipc_single.z.so',
            'libtaskpool.z.so',
            'libuv.so',
            'libffrt.so',
        ]
        
        for pattern in exact_matches:
            if pattern in library_path:
                return True
        
        if self._is_cpp_library(library_path):
            return True
        
        if self._is_ld_musl(library_path):
            return True
        
        system_dir_patterns = ['/bin/', '/lib/', '/liblinux/']
        for pattern in system_dir_patterns:
            if library_path.startswith(pattern):
                return True
        
        special_extensions = ['.elf', '.ko']
        for ext in special_extensions:
            if library_path.endswith(ext):
                return True
        
        if '/ark-cache/' in library_path and library_path.endswith('.an'):
            return True
        
        return False
    
    def _should_penetrate(self, library_path: str) -> bool:
        return self._is_infrastructure_library(library_path)
    
    def _load_hidumper_detail(self):
        """加载 hidumper 详细分类数据（来自 hidumper_capture.csv）"""
        if self.verbose:
            print(f"加载 hidumper 详细数据: {self.hidumper_detail_path}")
        
        try:
            with open(self.hidumper_detail_path, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        entry = {
                            'timestamp': int(row['timestamp']),
                            'pss_total_kb': int(row.get('pss_total', 0)),
                            'native_heap_pss_kb': int(row.get('native_heap_pss', 0)),
                            'native_heap_size_kb': int(row.get('native_heap_size', 0)),
                            'native_heap_alloc_kb': int(row.get('native_heap_alloc', 0)),
                            'native_heap_free_kb': int(row.get('native_heap_free', 0)),
                            'arkts_heap_kb': int(row.get('arkts_heap', 0)),
                            'so_size_kb': int(row.get('so_size', 0)),
                            'gl_size_kb': int(row.get('gl_size', 0)),
                            'graph_size_kb': int(row.get('graph_size', 0)),
                            'anonpage_other_kb': int(row.get('anonpage_other', 0)),
                            'filepage_other_kb': int(row.get('filepage_other', 0)),
                            'swap_total_kb': int(row.get('swap_total', 0)),
                            'ttf_size_kb': int(row.get('ttf_size', 0)),
                            'hap_size_kb': int(row.get('hap_size', 0)),
                            'db_size_kb': int(row.get('db_size', 0)),
                            'stack_size_kb': int(row.get('stack_size', 0)),
                            'arkweb_pa_heap_kb': int(row.get('arkweb_pa_heap', 0)),
                            'jsvm_heap_kb': int(row.get('jsvm_heap', 0)),
                            'musl_heap_kb': int(row.get('musl_heap', 0)),
                        }
                        self.hidumper_detail_data.append(entry)
                    except (ValueError, KeyError) as e:
                        if self.verbose:
                            print(f"  警告: 跳过无效行: {e}")
                        continue
            
            if self.verbose:
                print(f"  样本数: {len(self.hidumper_detail_data)}")
        except Exception as e:
            if self.verbose:
                print(f"  警告: 无法加载 hidumper 详细数据: {e}")
    
    def _get_hidumper_detail_at_peak(self) -> dict:
        """获取峰值时刻附近的 hidumper 详细数据
        
        优先使用 hidumper 自己的峰值（pss_total 最大），
        而不是 smaps 的峰值，因为两者的峰值时刻可能不同。
        """
        if not self.hidumper_detail_data:
            return None
        
        # 使用 hidumper 自己的峰值（pss_total 最大）
        peak = max(self.hidumper_detail_data, key=lambda x: x['pss_total_kb'])
        
        if self.verbose:
            print(f"  hidumper 峰值时刻: {peak['timestamp']} ms")
            print(f"  hidumper 峰值 PSS: {peak['pss_total_kb']:,} KB = {peak['pss_total_kb']/1024:.2f} MB")
        
        return peak
    
    def _load_smaps_detail(self):
        """加载 smaps 详细数据（来自 smaps_detail.csv）"""
        if self.verbose:
            print(f"加载 smaps 详细数据: {self.smaps_detail_path}")
        
        try:
            with open(self.smaps_detail_path, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        entry = {
                            'timestamp': int(row['timestamp']),
                            'name': row['name'],
                            'size_kb': int(row.get('size_kb', 0)),
                            'rss_kb': int(row.get('rss_kb', 0)),
                            'pss_kb': int(row.get('pss_kb', 0)),
                            'shared_clean_kb': int(row.get('shared_clean_kb', 0)),
                            'shared_dirty_kb': int(row.get('shared_dirty_kb', 0)),
                            'private_clean_kb': int(row.get('private_clean_kb', 0)),
                            'private_dirty_kb': int(row.get('private_dirty_kb', 0)),
                            'swap_kb': int(row.get('swap_kb', 0)),
                            'swap_pss_kb': int(row.get('swap_pss_kb', 0)),
                            'segments': int(row.get('segments', 0)),
                        }
                        self.smaps_detail_data.append(entry)
                    except (ValueError, KeyError) as e:
                        if self.verbose:
                            print(f"  警告: 跳过无效行: {e}")
                        continue
            
            if self.verbose:
                print(f"  样本数: {len(self.smaps_detail_data)}")
        except Exception as e:
            if self.verbose:
                print(f"  警告: 无法加载 smaps 详细数据: {e}")
    
    def _get_smaps_detail_at_peak(self) -> List[dict]:
        """获取峰值时刻附近的 smaps 详细数据"""
        if not self.smaps_detail_data:
            return []
        
        peak_ts_ms = self.peak_info['timestamp']
        timestamps = sorted(set(entry['timestamp'] for entry in self.smaps_detail_data))
        closest_ts = min(timestamps, key=lambda x: abs(x - peak_ts_ms))
        
        return [entry for entry in self.smaps_detail_data if entry['timestamp'] == closest_ts]
    
    def load_gpumem_data(self):
        """加载 GPU 显存数据（gpumem_capture.csv 和 gpumem_channels.csv）"""
        # 加载 summary 数据
        if self.gpumem_path:
            if self.verbose:
                print(f"加载 GPU 显存摘要数据: {self.gpumem_path}")
            
            try:
                with open(self.gpumem_path, 'r') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        try:
                            entry = {
                                'timestamp': int(row['timestamp']),
                                'ctx_id': row.get('ctx_id', ''),
                                'pid': int(row.get('pid') or 0),
                                'process_name': row.get('process_name', ''),
                                'ctx_type': row.get('ctx_type', ''),
                                'device_used': int(row.get('device_used') or 0),
                                'device_alloc': int(row.get('device_alloc') or 0),
                                'device_purged': int(row.get('device_purged') or 0),
                                'host_used': int(row.get('host_used') or 0),
                                'host_alloc': int(row.get('host_alloc') or 0),
                                'host_purged': int(row.get('host_purged') or 0),
                                'external_memory': int(row.get('external_memory') or 0),
                                'cq_memory': int(row.get('cq_memory') or 0),
                                'total_used': int(row.get('total_used') or 0),
                                'total_allocated': int(row.get('total_allocated') or 0),
                                'driver': int(row.get('driver') or 0),
                                'kmd': int(row.get('kmd') or 0),
                                'jit': int(row.get('jit') or 0),
                                'map_count': int(row.get('map_count') or 0),
                            }
                            self.gpumem_summary.append(entry)
                        except (ValueError, KeyError) as e:
                            if self.verbose:
                                print(f"  警告: 跳过无效行: {e}")
                            continue
                
                if self.verbose:
                    print(f"  GPU 显存摘要样本数: {len(self.gpumem_summary)}")
            except Exception as e:
                if self.verbose:
                    print(f"  警告: 无法加载 GPU 显存摘要数据: {e}")
        
        # 加载 channels 数据
        if self.gpumem_channels_path:
            if self.verbose:
                print(f"加载 GPU 显存 channel 数据: {self.gpumem_channels_path}")
            
            try:
                with open(self.gpumem_channels_path, 'r') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        try:
                            entry = {
                                'timestamp': int(row['timestamp']),
                                'ctx_id': row.get('ctx_id', ''),
                                'pid': int(row.get('pid') or 0),
                                'ctx_type': row.get('ctx_type', ''),
                                'channel_name': row.get('channel_name', ''),
                                'channel_total': int(row.get('channel_total') or 0),
                                'in_total': int(row.get('in_total') or 0),
                                'memory_type_id': int(row.get('memory_type_id') or 0),
                                'count': int(row.get('count') or 0),
                                'size_bytes': int(row.get('size_bytes') or 0),
                            }
                            self.gpumem_channels.append(entry)
                        except (ValueError, KeyError) as e:
                            if self.verbose:
                                print(f"  警告: 跳过无效行: {e}")
                            continue
                
                if self.verbose:
                    print(f"  GPU 显存 channel 样本数: {len(self.gpumem_channels)}")
            except Exception as e:
                if self.verbose:
                    print(f"  警告: 无法加载 GPU 显存 channel 数据: {e}")
    
    def _get_gpumem_at_peak(self) -> List[Dict]:
        """获取峰值时刻附近的 GPU 显存 summary 数据"""
        if not self.gpumem_summary:
            return []
        
        peak_ts_ms = self.peak_info['timestamp']
        timestamps = sorted(set(entry['timestamp'] for entry in self.gpumem_summary))
        closest_ts = min(timestamps, key=lambda x: abs(x - peak_ts_ms))
        
        return [entry for entry in self.gpumem_summary if entry['timestamp'] == closest_ts]
    
    def _get_gpumem_channels_at_peak(self) -> List[Dict]:
        """获取峰值时刻附近的 GPU 显存 channel 数据"""
        if not self.gpumem_channels:
            return []
        
        peak_ts_ms = self.peak_info['timestamp']
        timestamps = sorted(set(entry['timestamp'] for entry in self.gpumem_channels))
        closest_ts = min(timestamps, key=lambda x: abs(x - peak_ts_ms))
        
        return [entry for entry in self.gpumem_channels if entry['timestamp'] == closest_ts]
    
    def _build_temp_tables(self):
        """构建临时表"""
        if self.verbose:
            print(f"\n构建临时表...")
        
        # 使用单独的数据库文件存储临时表，避免主数据库文件过大
        temp_db_path = self.db_path + '.temp'
        self.cursor.execute(f"ATTACH DATABASE '{temp_db_path}' AS temp_db")
        
        start = time.time()
        
        # 构建 temp_peak_chains
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_peak_chains")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_peak_chains AS
            SELECT DISTINCT callchain_id
            FROM native_hook
            WHERE start_ts <= ?
        """, (self.peak_ts_ns,))
        
        chain_count = self.cursor.execute("SELECT COUNT(*) FROM temp_db.temp_peak_chains").fetchone()[0]
        if self.verbose:
            print(f"  temp_peak_chains: {chain_count:,} 条调用链")
        
        # 构建 temp_instant_attr（归属帧表）
        # 规则：
        # 1. 找到 hook 点（libnative_hook 或 ohos_malloc_hook*）
        # 2. 取 hook 点前一帧（depth - 1）作为归属帧
        # 3. 如果归属帧是基础设施库，穿透找下一个非基础设施帧
        # 4. 如果归属帧不是基础设施库，直接使用
        
        # Step 1: 创建 hook_frames 临时表
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_hook_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_hook_frames AS
            SELECT 
                nhf.callchain_id,
                MIN(nhf.depth) as hook_depth
            FROM native_hook_frame nhf
            JOIN data_dict dd ON nhf.file_id = dd.id
            WHERE nhf.callchain_id IN (SELECT callchain_id FROM temp_db.temp_peak_chains)
              AND (dd.data LIKE '%libnative_hook%' OR dd.data LIKE '%ohos_malloc_hook%')
            GROUP BY nhf.callchain_id
        """)
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_hook_frames_chain ON temp_hook_frames(callchain_id)")
        
        # Step 2: 创建 attr_frames 临时表（归属帧 = hook_depth - 1）
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_attr_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_attr_frames AS
            SELECT 
                hf.callchain_id,
                nhf.file_id as attr_file_id,
                nhf.depth as attr_depth,
                dd.data as attr_lib_name
            FROM temp_db.temp_hook_frames hf
            JOIN native_hook_frame nhf ON hf.callchain_id = nhf.callchain_id 
                AND nhf.depth = hf.hook_depth - 1
            JOIN data_dict dd ON nhf.file_id = dd.id
        """)
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_attr_frames_chain ON temp_attr_frames(callchain_id)")
        
        # Step 3: 识别需要穿透的归属帧（基础设施库）
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_infra_attr_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_infra_attr_frames AS
            SELECT 
                callchain_id,
                attr_depth,
                attr_file_id
            FROM temp_db.temp_attr_frames
            WHERE attr_lib_name LIKE '%libc++_shared.so%'
               OR attr_lib_name LIKE '%libc++.so%'
               OR attr_lib_name LIKE '%libstdc++%'
               OR attr_lib_name LIKE '%ld-musl-aarch64.so%'
               OR attr_lib_name LIKE '%ld-musl-arm.so%'
               OR attr_lib_name LIKE '%libc-sys.so%'
               OR attr_lib_name LIKE '%libdfmalloc.z.so%'
               OR attr_lib_name LIKE '%libnative_hook.z.so%'
               OR attr_lib_name LIKE '%libark_jsruntime.so%'
               OR attr_lib_name LIKE '%libark_jsoptimizer.so%'
               OR attr_lib_name LIKE '%libace_napi.z.so%'
               OR attr_lib_name LIKE '%stub.an%'
               OR attr_lib_name LIKE '%stateMgmt.abc%'
               OR attr_lib_name LIKE '%libdh-linux.so%'
               OR attr_lib_name LIKE '%libdh-lnxbase.so%'
               OR attr_lib_name LIKE '%libdh.so%'
               OR attr_lib_name LIKE '%libhmulibs.so%'
               OR attr_lib_name LIKE '%libappnative.so%'
                OR attr_lib_name LIKE '%libipc_single.z.so%'
                OR attr_lib_name LIKE '%libtaskpool.z.so%'
                OR attr_lib_name LIKE '%libuv.so%'
                OR attr_lib_name LIKE '%libffrt.so%'
                OR attr_lib_name LIKE '/bin/%'
                OR attr_lib_name LIKE '/lib/%'
                OR attr_lib_name LIKE '/liblinux/%'
         """)
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_infra_attr_chain ON temp_infra_attr_frames(callchain_id)")
        
        # Step 4: 对需要穿透的帧，找上一个非基础设施帧（更浅，更靠近调用栈顶部）
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_penetrated_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_penetrated_frames AS
            SELECT 
                sub.callchain_id,
                sub.file_id as attr_file_id,
                sub.depth as attr_depth
            FROM (
                SELECT 
                    iaf.callchain_id,
                    nhf.file_id,
                    nhf.depth,
                    ROW_NUMBER() OVER (PARTITION BY iaf.callchain_id ORDER BY nhf.depth DESC) as rn
                FROM temp_db.temp_infra_attr_frames iaf
                JOIN native_hook_frame nhf ON iaf.callchain_id = nhf.callchain_id
                JOIN data_dict dd ON nhf.file_id = dd.id
                WHERE nhf.depth < iaf.attr_depth
                  AND dd.data NOT LIKE '%libc++_shared.so%'
                  AND dd.data NOT LIKE '%libc++.so%'
                  AND dd.data NOT LIKE '%libstdc++%'
                  AND dd.data NOT LIKE '%ld-musl-aarch64.so%'
                  AND dd.data NOT LIKE '%ld-musl-arm.so%'
                  AND dd.data NOT LIKE '%libc-sys.so%'
                  AND dd.data NOT LIKE '%libdfmalloc.z.so%'
                  AND dd.data NOT LIKE '%libnative_hook.z.so%'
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
                  AND dd.data NOT LIKE '%libipc_single.z.so%'
                  AND dd.data NOT LIKE '%libtaskpool.z.so%'
                  AND dd.data NOT LIKE '%libuv.so%'
                  AND dd.data NOT LIKE '%libffrt.so%'
                  AND dd.data NOT LIKE '/bin/%'
                  AND dd.data NOT LIKE '/lib/%'
                  AND dd.data NOT LIKE '/liblinux/%'
                  AND dd.data NOT LIKE '%.elf'
                  AND dd.data NOT LIKE '%.ko'
                  AND dd.data NOT LIKE '%/ark-cache/%.an'
            ) sub
            WHERE sub.rn = 1
        """)
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_penetrated_chain ON temp_penetrated_frames(callchain_id)")
        
        # Step 5: 合并结果（优先使用穿透后的帧，否则使用 depth=0 作为回退）
        # 创建 depth=0 帧的临时表
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_depth0_frames")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_depth0_frames AS
            SELECT 
                callchain_id,
                file_id as attr_file_id,
                0 as attr_depth
            FROM native_hook_frame
            WHERE depth = 0
              AND callchain_id IN (SELECT callchain_id FROM temp_db.temp_peak_chains)
        """)
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_depth0_chain ON temp_depth0_frames(callchain_id)")
        
        # 合并结果
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_instant_attr")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_instant_attr AS
            SELECT 
                af.callchain_id,
                COALESCE(pf.attr_file_id, d0.attr_file_id, af.attr_file_id) as attr_file_id,
                COALESCE(pf.attr_depth, d0.attr_depth, af.attr_depth) as attr_depth
            FROM temp_db.temp_attr_frames af
            LEFT JOIN temp_db.temp_penetrated_frames pf ON af.callchain_id = pf.callchain_id
            LEFT JOIN temp_db.temp_depth0_frames d0 ON af.callchain_id = d0.callchain_id
                AND af.callchain_id IN (SELECT callchain_id FROM temp_db.temp_infra_attr_frames)
        """)
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_instant_attr_chain ON temp_instant_attr(callchain_id)")
        
        # 清理中间表
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_hook_frames")
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_attr_frames")
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_infra_attr_frames")
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_penetrated_frames")
        
        # 添加库名字段
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_instant_attr_with_name AS
            SELECT 
                tia.callchain_id,
                tia.attr_file_id,
                dd.data as attr_lib_name
            FROM temp_db.temp_instant_attr tia
            JOIN data_dict dd ON tia.attr_file_id = dd.id
        """)
        
        self.cursor.execute("DROP TABLE temp_db.temp_instant_attr")
        self.cursor.execute("ALTER TABLE temp_db.temp_instant_attr_with_name RENAME TO temp_instant_attr")
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_instant_attr_chain ON temp_instant_attr(callchain_id)")
        
        self.conn.commit()
        
        attr_count = self.cursor.execute("SELECT COUNT(*) FROM temp_db.temp_instant_attr").fetchone()[0]
        if self.verbose:
            print(f"  temp_instant_attr: {attr_count:,} 条归属记录")
        
        # 构建 temp_addr_stats
        # BUGFIX(E006): 必须 GROUP BY addr，不能 GROUP BY (addr, callchain_id)。
        # FreeEvent 的 callchain_id 通常是 -1 或与 AllocEvent 不同，
        # 按 (addr, callchain_id) 分组会导致 free 匹配不上 alloc，重复计算 ~43%。
        # BUGFIX(E002): event_type IN (...) 必须包含所有分配/释放事件类型，
        # 不能只写 AllocEvent/FreeEvent，否则遗漏 ARKTS_HEAP/ION/GPU 等 ~61%。
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_addr_stats")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_addr_stats AS
            SELECT 
                addr,
                SUM(CASE WHEN event_type IN ('AllocEvent', 'ARKTS_HEAP_Alloc_Event', 'ION_Alloc_Event', 'GPU_GLES_Alloc_Event', 'GPU_VK_Alloc_Event', 'JS_HEAP_Alloc_Event') THEN heap_size ELSE 0 END) as alloc_size,
                SUM(CASE WHEN event_type IN ('FreeEvent', 'ARKTS_HEAP_Free_Event', 'ION_Free_Event', 'GPU_GLES_Free_Event', 'GPU_VK_Free_Event', 'JS_HEAP_Free_Event') THEN heap_size ELSE 0 END) as free_size
            FROM native_hook
            WHERE start_ts <= ?
            GROUP BY addr
        """, (self.peak_ts_ns,))
        
        # 预计算每个 addr 最近一次分配的 callchain_id（用于穿透归属）
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_addr_last_alloc")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_addr_last_alloc AS
            SELECT addr, callchain_id
            FROM (
                SELECT addr, callchain_id,
                    ROW_NUMBER() OVER (PARTITION BY addr ORDER BY start_ts DESC) as rn
                FROM native_hook
                WHERE event_type IN ('AllocEvent', 'ARKTS_HEAP_Alloc_Event', 'ION_Alloc_Event', 'GPU_GLES_Alloc_Event', 'GPU_VK_Alloc_Event', 'JS_HEAP_Alloc_Event')
                  AND start_ts <= ?
            ) sub
            WHERE rn = 1
        """, (self.peak_ts_ns,))
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_last_alloc_addr ON temp_addr_last_alloc(addr)")
        
        # 构建 temp_unreleased（JOIN 方式，避免关联子查询）
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_unreleased")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_unreleased AS
            SELECT 
                u.addr,
                la.callchain_id,
                u.alloc_size,
                u.free_size,
                u.alloc_size - u.free_size as unreleased_size
            FROM temp_db.temp_addr_stats u
            JOIN temp_db.temp_addr_last_alloc la ON u.addr = la.addr
            WHERE u.alloc_size > u.free_size
        """)
        
        self.conn.commit()
        
        elapsed = time.time() - start
        if self.verbose:
            print(f"  临时表构建完成，耗时 {elapsed:.2f} 秒")
    
    def get_memory_footprint_breakdown(self) -> List[Dict]:
        """按内存类型分解峰值时刻的 Trace 内存占用"""
        alloc_free_pairs = [
            ('AllocEvent', 'FreeEvent', 'Native Heap (malloc/free)'),
            ('ARKTS_HEAP_Alloc_Event', 'ARKTS_HEAP_Free_Event', 'ArkTS Heap'),
            ('ION_Alloc_Event', 'ION_Free_Event', 'ION (DMA/多媒体)'),
            ('JS_HEAP_Alloc_Event', 'JS_HEAP_Free_Event', 'JS Heap (V8)'),
            ('GPU_GLES_Alloc_Event', 'GPU_GLES_Free_Event', 'GPU (OpenGL ES)'),
            ('GPU_VK_Alloc_Event', 'GPU_VK_Free_Event', 'GPU (Vulkan)'),
            ('MmapEvent', 'MunmapEvent', 'Mmap (内存映射)'),
        ]
        
        results = []
        for alloc_type, free_type, label in alloc_free_pairs:
            self.cursor.execute("""
                SELECT 
                    (SELECT COUNT(*) FROM native_hook WHERE event_type = ? AND start_ts <= ?) as alloc_count,
                    (SELECT COALESCE(SUM(heap_size), 0) FROM native_hook WHERE event_type = ? AND start_ts <= ?) as alloc_size,
                    (SELECT COUNT(*) FROM native_hook WHERE event_type = ? AND start_ts <= ?) as free_count,
                    (SELECT COALESCE(SUM(heap_size), 0) FROM native_hook WHERE event_type = ? AND start_ts <= ?) as free_size
            """, (alloc_type, self.peak_ts_ns, alloc_type, self.peak_ts_ns,
                  free_type, self.peak_ts_ns, free_type, self.peak_ts_ns))
            
            row = self.cursor.fetchone()
            alloc_count = row[0] or 0
            alloc_size = (row[1] or 0) / 1024.0 / 1024.0
            free_count = row[2] or 0
            free_size = (row[3] or 0) / 1024.0 / 1024.0
            net_size = alloc_size - free_size
            
            if alloc_count > 0 or free_count > 0:
                results.append({
                    'label': label,
                    'alloc_type': alloc_type,
                    'free_type': free_type,
                    'alloc_count': alloc_count,
                    'alloc_mb': alloc_size,
                    'free_count': free_count,
                    'free_mb': free_size,
                    'net_mb': net_size,
                })
        
        # FD 事件
        self.cursor.execute("""
            SELECT 
                (SELECT COUNT(*) FROM native_hook WHERE event_type = 'FD_Open_Event' AND start_ts <= ?) as open_count,
                (SELECT COUNT(*) FROM native_hook WHERE event_type = 'FD_Close_Event' AND start_ts <= ?) as close_count
        """, (self.peak_ts_ns, self.peak_ts_ns))
        row = self.cursor.fetchone()
        if row and (row[0] or 0) > 0:
            results.append({
                'label': 'FD (文件描述符)',
                'alloc_type': 'FD_Open_Event',
                'free_type': 'FD_Close_Event',
                'alloc_count': row[0] or 0,
                'alloc_mb': 0,
                'free_count': row[1] or 0,
                'free_mb': 0,
                'net_mb': 0,
                'is_fd': True,
            })
        
        return results
    
    def get_event_type_breakdown(self) -> List[Dict]:
        self.cursor.execute("""
            SELECT 
                event_type,
                COUNT(*) as event_count,
                ROUND(SUM(heap_size) / 1024.0 / 1024.0, 2) as total_mb
            FROM native_hook
            WHERE start_ts <= ?
            GROUP BY event_type
            ORDER BY 
                CASE 
                    WHEN event_type LIKE '%Alloc%' THEN 1
                    WHEN event_type LIKE '%Free%' THEN 2
                    WHEN event_type LIKE '%Open%' THEN 1
                    WHEN event_type LIKE '%Close%' THEN 2
                    ELSE 3
                END,
                total_mb DESC
        """, (self.peak_ts_ns,))
        
        results = []
        alloc_count = 0
        for row in self.cursor.fetchall():
            event_type = row[0]
            event_count = row[1]
            total_mb = row[2]
            
            detail = None
            if ('Alloc' in event_type or 'Open' in event_type or event_type == 'MmapEvent') and alloc_count < 6:
                detail = self._get_event_type_detail(event_type)
                alloc_count += 1
            
            results.append({
                'event_type': event_type,
                'event_count': event_count,
                'total_mb': total_mb,
                'detail': detail
            })
        
        return results
    
    def _get_event_type_detail(self, event_type: str) -> Dict:
        if event_type == 'MmapEvent':
            free_event_type = 'MunmapEvent'
        else:
            free_event_type = event_type.replace('Alloc', 'Free').replace('Open', 'Close')
        
        # BUGFIX(E001): 使用 temp_unreleased 表统计净未释放量（alloc - free），
        # 不能用 NOT IN (SELECT addr WHERE FreeEvent)，否则遗漏部分释放的地址。
        # BUGFIX(E007): 不能 JOIN native_hook ON (addr, callchain_id)，因为同一
        # (addr, callchain_id) 对可能有多条 AllocEvent 记录（同一地址被同一调用链
        # 多次分配），JOIN 会产生重复行导致 SUM(unreleased_size) 虚高。
        # 改用预计算的 addr 集合 JOIN，避免重复且性能更优（0.4s vs 65s）。
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_event_addrs")
        self.cursor.execute(f"""
            CREATE TABLE temp_db.temp_event_addrs AS
            SELECT DISTINCT addr FROM native_hook
            WHERE event_type = ? AND start_ts <= ?
        """, (event_type, self.peak_ts_ns))
        self.cursor.execute(
            "CREATE INDEX IF NOT EXISTS temp_db.idx_ea_addr ON temp_event_addrs(addr)")
        
        self.cursor.execute("""
            SELECT 
                COUNT(*) as unreleased_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN temp_db.temp_event_addrs ea ON u.addr = ea.addr
        """)
        
        row = self.cursor.fetchone()
        unreleased_count = row[0] or 0
        unreleased_mb = row[1] or 0.0
        
        # BUGFIX(E007): JOIN with pre-computed addr set instead of native_hook
        self.cursor.execute("""
            SELECT 
                tia.attr_lib_name as library,
                COUNT(DISTINCT u.addr) as addr_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN temp_db.temp_event_addrs ea ON u.addr = ea.addr
            JOIN temp_db.temp_instant_attr tia ON u.callchain_id = tia.callchain_id
            GROUP BY tia.attr_lib_name
            HAVING unreleased_mb > 0.1
            ORDER BY unreleased_mb DESC
            LIMIT 10
        """)
        
        top_libraries = []
        for row in self.cursor.fetchall():
            top_libraries.append({
                'library': row[0],
                'addr_count': row[1],
                'unreleased_mb': row[2]
            })
        
        # 计算已列出 SO 的总量，与总数对比，显示差额
        listed_mb = sum(lib['unreleased_mb'] for lib in top_libraries)
        if listed_mb < unreleased_mb - 0.5:
            top_libraries.append({
                'library': '(无穿透归属/无 callchain)',
                'addr_count': 0,
                'unreleased_mb': round(unreleased_mb - listed_mb, 2)
            })
        
        # Cleanup
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_event_addrs")
        
        return {
            'unreleased_count': unreleased_count,
            'unreleased_mb': unreleased_mb,
            'top_libraries': top_libraries
        }
    
    def get_library_breakdown(self, limit: int = 20) -> List[Dict]:
        """按 SO 库分解"""
        self.cursor.execute("""
            SELECT 
                dd.data as library,
                COUNT(DISTINCT u.addr) as addr_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN native_hook_frame nhf ON u.callchain_id = nhf.callchain_id AND nhf.depth = 0
            JOIN data_dict dd ON nhf.file_id = dd.id
            GROUP BY dd.data
            HAVING unreleased_mb > 0.5
            ORDER BY unreleased_mb DESC
            LIMIT ?
        """, (limit,))
        
        results = []
        for row in self.cursor.fetchall():
            results.append({
                'library': row[0],
                'addr_count': row[1],
                'unreleased_mb': row[2]
            })
        
        return results
    
    def get_attribution_breakdown(self, limit: int = 20) -> List[Dict]:
        """按穿透归属分解"""
        self.cursor.execute("""
            SELECT 
                tia.attr_lib_name as real_library,
                COUNT(DISTINCT u.addr) as addr_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN temp_db.temp_instant_attr tia ON u.callchain_id = tia.callchain_id
            GROUP BY tia.attr_lib_name
            HAVING unreleased_mb > 0.5
            ORDER BY unreleased_mb DESC
            LIMIT ?
        """, (limit,))
        
        results = []
        for row in self.cursor.fetchall():
            results.append({
                'library': row[0],
                'addr_count': row[1],
                'unreleased_mb': row[2]
            })
        
        return results
    
    def get_entry_function_breakdown(self, limit: int = 30) -> List[Dict]:
        """按入口函数分解"""
        self.cursor.execute("""
            WITH entry_funcs AS (
                SELECT 
                    nhf.callchain_id,
                    MIN(nhf.depth) as entry_depth,
                    dd_sym.data as entry_func
                FROM native_hook_frame nhf
                JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                WHERE dd_file.data LIKE '%.hap%'
                  AND nhf.callchain_id IN (
                      SELECT DISTINCT nhf2.callchain_id
                      FROM native_hook_frame nhf2
                      JOIN data_dict dd2 ON nhf2.file_id = dd2.id
                      WHERE dd2.data LIKE '%.hap%'
                        AND nhf2.callchain_id IN (SELECT callchain_id FROM temp_db.temp_peak_chains)
                  )
                GROUP BY nhf.callchain_id
            )
            SELECT 
                ef.entry_func,
                COUNT(DISTINCT u.addr) as addr_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN entry_funcs ef ON u.callchain_id = ef.callchain_id
            GROUP BY ef.entry_func
            HAVING unreleased_mb > 0.1
            ORDER BY unreleased_mb DESC
            LIMIT ?
        """, (limit,))
        
        results = []
        for row in self.cursor.fetchall():
            results.append({
                'entry_func': row[0],
                'addr_count': row[1],
                'unreleased_mb': row[2]
            })
        
        return results
    
    def get_size_breakdown(self) -> List[Dict]:
        """按分配大小分解"""
        self.cursor.execute("""
            SELECT 
                CASE 
                    WHEN alloc_size < 1024 THEN '< 1KB'
                    WHEN alloc_size < 10240 THEN '1KB - 10KB'
                    WHEN alloc_size < 102400 THEN '10KB - 100KB'
                    WHEN alloc_size < 1048576 THEN '100KB - 1MB'
                    ELSE '> 1MB'
                END as size_range,
                COUNT(*) as addr_count,
                ROUND(SUM(unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased
            GROUP BY size_range
            ORDER BY 
                CASE size_range
                    WHEN '< 1KB' THEN 1
                    WHEN '1KB - 10KB' THEN 2
                    WHEN '10KB - 100KB' THEN 3
                    WHEN '100KB - 1MB' THEN 4
                    ELSE 5
                END
        """)
        
        results = []
        for row in self.cursor.fetchall():
            results.append({
                'size_range': row[0],
                'addr_count': row[1],
                'unreleased_mb': row[2]
            })
        
        return results
    
    def get_thread_breakdown(self, limit: int = 10) -> List[Dict]:
        """按线程分解"""
        # BUGFIX(E007): JOIN native_hook on (addr, callchain_id) can produce duplicate
        # rows when the same (addr, callchain_id) has multiple AllocEvent records.
        # Use a subquery to get one thread_id per (addr, callchain_id) pair.
        self.cursor.execute("""
            SELECT 
                t.name as thread_name,
                COUNT(DISTINCT u.addr) as addr_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN (
                SELECT DISTINCT addr, callchain_id, itid
                FROM native_hook
                WHERE event_type = 'AllocEvent' AND start_ts <= ?
            ) nh ON u.callchain_id = nh.callchain_id AND u.addr = nh.addr
            JOIN thread t ON nh.itid = t.itid
            GROUP BY t.name
            HAVING unreleased_mb > 0.5
            ORDER BY unreleased_mb DESC
            LIMIT ?
        """, (self.peak_ts_ns, limit))
        
        results = []
        for row in self.cursor.fetchall():
            results.append({
                'thread_name': row[0],
                'addr_count': row[1],
                'unreleased_mb': row[2]
            })
        
        return results
    
    def _compute_phases(self):
        """将 hidumper 采样点划分为 4 个阶段
        
        阶段: startup(启动期), steady(运行期/稳定态), peak(峰值期), post_peak(峰值后)
        返回 None 表示采样点太少(< 10)，应跳过阶段划分。
        """
        sorted_data = sorted(self.hidumper_data, key=lambda x: x['timestamp'])
        n = len(sorted_data)
        
        if n < 10:
            return None
        
        # 找到峰值索引
        peak_idx = None
        for i, d in enumerate(sorted_data):
            if d['timestamp'] == self.peak_info['timestamp']:
                peak_idx = i
                break
        
        if peak_idx is None:
            # 回退: 找最接近的
            min_diff = float('inf')
            for i, d in enumerate(sorted_data):
                diff = abs(d['timestamp'] - self.peak_info['timestamp'])
                if diff < min_diff:
                    min_diff = diff
                    peak_idx = i
        
        # 阶段 1: 启动期 — 前 5 个点
        if peak_idx < 5:
            # 峰值在前 5 个点，无启动期
            startup = []
            startup_end = 0
        else:
            startup_end = 5
            startup = sorted_data[:startup_end]
        
        # 阶段 3: 峰值期 — 峰值 ± 2（共 5 个点）
        peak_window_start = max(startup_end, peak_idx - 2)
        peak_window_end = min(n, peak_idx + 3)
        peak_window = sorted_data[peak_window_start:peak_window_end]
        
        # 阶段 2: 运行期（稳定态）— 排除启动期和峰值窗口
        steady = [d for i, d in enumerate(sorted_data)
                  if startup_end <= i < n and not (peak_window_start <= i < peak_window_end)]
        
        # 阶段 4: 峰值后 — 最后 5 个点
        if peak_idx >= n - 5:
            # 峰值在最后 5 个点，无峰值后
            post_peak = []
        else:
            post_peak_start = max(peak_window_end, n - 5)
            post_peak = sorted_data[post_peak_start:]
        
        return {
            'startup': startup,
            'steady': steady,
            'peak': peak_window,
            'post_peak': post_peak,
            'peak_idx': peak_idx,
            'total': n,
        }
    
    def get_peak_vs_steady_state(self) -> Optional[Dict]:
        """峰值 vs 稳定态对比分析
        
        返回 dict 包含各阶段均值和对比 deltas，或 None（采样点太少时返回简化结果）。
        """
        phases = self._compute_phases()
        
        def compute_phase_stats(data_list):
            if not data_list:
                return None
            return {
                'count': len(data_list),
                'time_range': (data_list[0]['timestamp'], data_list[-1]['timestamp']),
                'pss_mb': sum(d['pss_kb'] for d in data_list) / len(data_list) / 1024.0,
                'pss_anon_mb': sum(d['pss_anon_kb'] for d in data_list) / len(data_list) / 1024.0,
                'pss_file_mb': sum(d['pss_file_kb'] for d in data_list) / len(data_list) / 1024.0,
                'rss_mb': sum(d['rss_kb'] for d in data_list) / len(data_list) / 1024.0,
                'swap_mb': sum(d['swap_kb'] for d in data_list) / len(data_list) / 1024.0,
            }
        
        if phases is None:
            # 采样点太少，只输出峰值 vs 整体均值
            sorted_data = sorted(self.hidumper_data, key=lambda x: x['timestamp'])
            overall = compute_phase_stats(sorted_data)
            peak_data = [d for d in sorted_data if d['timestamp'] == self.peak_info['timestamp']]
            peak_stat = compute_phase_stats(peak_data) if peak_data else None
            return {
                'skip_phases': True,
                'overall': overall,
                'peak': peak_stat,
            }
        
        result = {'skip_phases': False}
        for phase_name in ['startup', 'steady', 'peak', 'post_peak']:
            result[phase_name] = compute_phase_stats(phases[phase_name])
        
        result['phases'] = phases
        
        # 峰值 vs 稳定态对比
        if result.get('steady') and result.get('peak'):
            steady = result['steady']
            peak = result['peak']
            metrics = ['pss_mb', 'pss_anon_mb', 'pss_file_mb', 'rss_mb', 'swap_mb']
            result['peak_vs_steady'] = {}
            for key in metrics:
                delta = peak[key] - steady[key]
                pct = (delta / steady[key] * 100) if steady[key] > 0 else 0
                result['peak_vs_steady'][key] = {'delta': delta, 'pct': pct}
        
        # 峰值后回落检测
        if result.get('peak') and result.get('post_peak'):
            peak = result['peak']
            post = result['post_peak']
            result['post_peak_drop'] = {}
            for key in ['pss_mb', 'pss_anon_mb']:
                delta = post[key] - peak[key]
                pct = (delta / peak[key] * 100) if peak[key] > 0 else 0
                # 判断规则: < -5% 已回落, -5%~+5% 持平, > +5% 持续增长
                if pct < -5:
                    label = '✓ 已回落'
                elif pct <= 5:
                    label = '— 持平'
                else:
                    label = '⚠ 未回落，持续增长'
                result['post_peak_drop'][key] = {'delta': delta, 'pct': pct, 'label': label}
        
        # 稳定态数据可靠性
        if result.get('steady') and result['steady']['count'] < 3:
            result['steady_unreliable'] = True
        else:
            result['steady_unreliable'] = False
        
        return result
    
    def get_mmap_breakdown(self) -> Dict:
        """Mmap 细分分析
        
        按 sub_type_id 聚合 Mmap/Munmap 事件，分类到预定义类别。
        """
        self.cursor.execute("""
            SELECT 
                COALESCE(dd.data, '') as sub_type,
                SUM(CASE WHEN nh.event_type = 'MmapEvent' THEN 1 ELSE 0 END) as alloc_count,
                SUM(CASE WHEN nh.event_type = 'MmapEvent' THEN nh.heap_size ELSE 0 END) as alloc_size,
                SUM(CASE WHEN nh.event_type = 'MunmapEvent' THEN 1 ELSE 0 END) as free_count,
                SUM(CASE WHEN nh.event_type = 'MunmapEvent' THEN nh.heap_size ELSE 0 END) as free_size
            FROM native_hook nh
            LEFT JOIN data_dict dd ON nh.sub_type_id = dd.id
            WHERE nh.event_type IN ('MmapEvent', 'MunmapEvent')
              AND nh.start_ts <= ?
            GROUP BY nh.sub_type_id
            ORDER BY alloc_size DESC
        """, (self.peak_ts_ns,))
        
        rows = self.cursor.fetchall()
        
        # 分类优先级: GPU > 应用包 > DMA > 匿名共享 > 字体 > SO库 > 匿名映射
        def classify_mmap(sub_type):
            if not sub_type:
                return '匿名映射'
            if 'hvgr0' in sub_type or 'vulkan.' in sub_type:
                return 'GPU 显存'
            if 'entry.hap' in sub_type or 'entry_Pandafile' in sub_type or 'ArkWebCore.hap' in sub_type:
                return '应用包映射'
            if 'dmabuf' in sub_type:
                return 'DMA 缓冲'
            if 'ashmem' in sub_type:
                return '匿名共享内存'
            if '.ttf' in sub_type or '.ams' in sub_type:
                return '字体/资源'
            if '.so' in sub_type:
                return 'SO 库映射'
            return '匿名映射'
        
        CATEGORY_DESCRIPTIONS = {
            'GPU 显存': '图形渲染',
            '应用包映射': 'ArkTS/Web 包',
            'SO 库映射': '动态库代码段',
            '匿名共享内存': 'IPC 共享',
            'DMA 缓冲': '多媒体',
            '字体/资源': '字体文件',
            '匿名映射': '虚拟地址预留',
        }
        
        CATEGORY_ORDER = ['GPU 显存', '应用包映射', 'SO 库映射', '匿名共享内存', 'DMA 缓冲', '字体/资源', '匿名映射']
        
        categorized = {cat: {'alloc_size': 0, 'free_size': 0, 'alloc_count': 0, 'free_count': 0}
                       for cat in CATEGORY_ORDER}
        
        detailed = []
        for row in rows:
            sub_type = row[0] or ''
            alloc_count = row[1] or 0
            alloc_size = row[2] or 0
            free_count = row[3] or 0
            free_size = row[4] or 0
            
            category = classify_mmap(sub_type)
            categorized[category]['alloc_size'] += alloc_size
            categorized[category]['free_size'] += free_size
            categorized[category]['alloc_count'] += alloc_count
            categorized[category]['free_count'] += free_count
            
            detailed.append({
                'sub_type': sub_type if sub_type else '(匿名)',
                'alloc_count': alloc_count,
                'alloc_size': alloc_size,
                'free_count': free_count,
                'free_size': free_size,
                'net_size': alloc_size - free_size,
            })
        
        # 按净占用排序 detailed
        detailed.sort(key=lambda x: abs(x['net_size']), reverse=True)
        
        return {
            'categories': categorized,
            'category_order': CATEGORY_ORDER,
            'category_descriptions': CATEGORY_DESCRIPTIONS,
            'detailed': detailed,
        }
    
    def generate_call_chain_report(self, output_path: str, top_n: int = 10,
                                    top_m: int = 5, max_depth: int = 20) -> str:
        """生成调用链深度分析报告"""
        report = []
        report.append("# 调用链深度分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"分析范围: 峰值时刻 {self.peak_ts_ns:,} ns 之前的未释放内存")
        
        # Get Top N unreleased SOs (using penetrated attribution)
        self.cursor.execute("""
            SELECT 
                tia.attr_lib_name as library,
                COUNT(DISTINCT u.addr) as addr_count,
                ROUND(SUM(u.unreleased_size) / 1024.0 / 1024.0, 2) as unreleased_mb
            FROM temp_db.temp_unreleased u
            JOIN temp_db.temp_instant_attr tia ON u.callchain_id = tia.callchain_id
            GROUP BY tia.attr_lib_name
            HAVING unreleased_mb > 0.5
            ORDER BY unreleased_mb DESC
            LIMIT ?
        """, (top_n,))
        
        top_libraries = self.cursor.fetchall()
        
        for lib_idx, (library, addr_count, unreleased_mb) in enumerate(top_libraries, 1):
            report.append(f"\n---\n")
            report.append(f"## {lib_idx}. {library} (穿透后 {unreleased_mb} MB)\n")
            
            # Get Top M call chains for this SO (using penetrated attribution)
            self.cursor.execute("""
                WITH lib_chains AS (
                    SELECT 
                        u.callchain_id,
                        COUNT(DISTINCT u.addr) as addr_count,
                        SUM(u.unreleased_size) as total_unreleased
                    FROM temp_db.temp_unreleased u
                    JOIN temp_db.temp_instant_attr tia ON u.callchain_id = tia.callchain_id
                    WHERE tia.attr_lib_name = ?
                    GROUP BY u.callchain_id
                    ORDER BY total_unreleased DESC
                    LIMIT ?
                )
                SELECT 
                    lc.callchain_id,
                    lc.addr_count,
                    ROUND(lc.total_unreleased / 1024.0 / 1024.0, 2) as unreleased_mb
                FROM lib_chains lc
            """, (library, top_m))
            
            chains = self.cursor.fetchall()
            
            for chain_idx, (callchain_id, chain_addr_count, chain_unreleased_mb) in enumerate(chains, 1):
                report.append(f"### 调用链 #{chain_idx} — {chain_unreleased_mb} MB, {chain_addr_count} 个地址\n")
                report.append("| depth | 函数 | SO |")
                report.append("|-------|------|-----|")
                
                # Get frames
                self.cursor.execute("""
                    SELECT 
                        nhf.depth,
                        COALESCE(dd_sym.data, 'unknown') as symbol,
                        COALESCE(dd_file.data, 'unknown') as file_path,
                        nhf.ip
                    FROM native_hook_frame nhf
                    LEFT JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
                    LEFT JOIN data_dict dd_file ON nhf.file_id = dd_file.id
                    WHERE nhf.callchain_id = ?
                      AND nhf.depth <= ?
                    ORDER BY nhf.depth
                """, (callchain_id, max_depth))
                
                for depth, symbol, file_path, ip in self.cursor.fetchall():
                    sym_display = symbol if len(symbol) <= 80 else symbol[:77] + "..."
                    file_display = file_path if len(file_path) <= 40 else "..." + file_path[-37:]
                    report.append(f"| {depth} | {sym_display} | {file_display} |")
            
            report.append("")
        
        report.append(f"\n---\n")
        report.append("*报告由 analyze_peak_memory.py 生成（调用链深度分析）*")
        
        report_text = "\n".join(report)
        
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            if self.verbose:
                print(f"\n调用链报告已保存到: {output_path}")
        
        return report_text
    
    def generate_time_series_report(self, output_path: str, window_sec: float = 5.0) -> str:
        """生成时间序列分析报告"""
        report = []
        report.append("# 时间序列分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"Trace 时长: {self.trace_duration_sec:.2f} 秒")
        
        trace_start_ns = self.trace_range[0]
        peak_relative_sec = (self.peak_ts_ns - trace_start_ns) / 1e9
        report.append(f"峰值时刻: 第 {peak_relative_sec:.2f} 秒")
        
        report.append("\n---\n")
        
        # Section 1: Hidumper 时间序列
        report.append("## 1. Hidumper 时间序列\n")
        
        sorted_data = sorted(self.hidumper_data, key=lambda x: x['timestamp'])
        first_ts = sorted_data[0]['timestamp'] if sorted_data else 0
        
        has_smaps_detail = any(
            (d.get('pss_anon_kb', 0) + d.get('pss_file_kb', 0) + 
             d.get('rss_kb', 0) + d.get('swap_kb', 0)) > 0 
            for d in sorted_data
        )
        
        if has_smaps_detail:
            report.append("| 时间 (s) | PSS (MB) | PSS_Anon (MB) | PSS_File (MB) | RSS (MB) | Swap (MB) |")
            report.append("|---------|----------|---------------|---------------|----------|-----------|")
            
            for d in sorted_data:
                time_sec = (d['timestamp'] - first_ts) / 1000.0
                is_peak = d['timestamp'] == self.peak_info['timestamp']
                peak_marker = " ← 峰值" if is_peak else ""
                report.append(
                    f"| {time_sec:.1f} | {d['pss_kb']/1024:.1f} | {d['pss_anon_kb']/1024:.1f} "
                    f"| {d['pss_file_kb']/1024:.1f} | {d['rss_kb']/1024:.1f} "
                    f"| {d['swap_kb']/1024:.1f} |{peak_marker}"
                )
        else:
            report.append("| 时间 (s) | PSS (MB) |")
            report.append("|---------|----------|")
            
            for d in sorted_data:
                time_sec = (d['timestamp'] - first_ts) / 1000.0
                is_peak = d['timestamp'] == self.peak_info['timestamp']
                peak_marker = " ← 峰值" if is_peak else ""
                report.append(f"| {time_sec:.1f} | {d['pss_kb']/1024:.1f} |{peak_marker}")
        
        report.append("\n---\n")
        
        # Section 2: Trace 内存增长曲线
        report.append(f"## 2. Trace 内存增长曲线（{window_sec} 秒窗口）\n")
        report.append("| 时间 (s) | Native Heap | ArkTS Heap | ION | JS Heap | Mmap | 合计(物理) |")
        report.append("|---------|-------------|------------|-----|---------|------|-----------|")
        
        trace_end = min(self.peak_ts_ns, self.trace_range[1])
        window_ns = int(window_sec * 1e9)
        
        timeseries_data = []
        
        # 单次 SQL 查询：按窗口分组聚合所有事件，避免逐窗口全表扫描
        self.cursor.execute("""
            SELECT 
                (start_ts - ?) / ? as window_idx,
                event_type,
                SUM(CASE WHEN event_type LIKE '%Alloc%' OR event_type LIKE '%Open%'
                    OR event_type = 'MmapEvent'
                    THEN heap_size ELSE 0 END) as alloc_size,
                SUM(CASE WHEN event_type LIKE '%Free%' OR event_type LIKE '%Close%'
                    OR event_type = 'MunmapEvent'
                    THEN heap_size ELSE 0 END) as free_size
            FROM native_hook
            WHERE start_ts >= ? AND start_ts < ?
            GROUP BY window_idx, event_type
            ORDER BY window_idx
        """, (trace_start_ns, window_ns, trace_start_ns, trace_end))
        
        windows = {}
        for window_idx, event_type, alloc_size, free_size in self.cursor.fetchall():
            if window_idx not in windows:
                windows[window_idx] = {}
            windows[window_idx][event_type] = {'alloc': alloc_size or 0, 'free': free_size or 0}
        
        # 计算累计值（每个窗口显示的是从开始到该窗口结束的累计净占用）
        cumulative = {}
        max_window = max(windows.keys()) if windows else 0
        
        for w in range(max_window + 1):
            w_types = windows.get(w, {})
            for et, sizes in w_types.items():
                if et not in cumulative:
                    cumulative[et] = {'alloc': 0, 'free': 0}
                cumulative[et]['alloc'] += sizes['alloc']
                cumulative[et]['free'] += sizes['free']
            
            native_net = (cumulative.get('AllocEvent', {}).get('alloc', 0) -
                         cumulative.get('FreeEvent', {}).get('free', 0)) / 1024.0 / 1024.0
            arkts_net = (cumulative.get('ARKTS_HEAP_Alloc_Event', {}).get('alloc', 0) -
                        cumulative.get('ARKTS_HEAP_Free_Event', {}).get('free', 0)) / 1024.0 / 1024.0
            ion_net = (cumulative.get('ION_Alloc_Event', {}).get('alloc', 0) -
                      cumulative.get('ION_Free_Event', {}).get('free', 0)) / 1024.0 / 1024.0
            js_net = (cumulative.get('JS_HEAP_Alloc_Event', {}).get('alloc', 0) -
                     cumulative.get('JS_HEAP_Free_Event', {}).get('free', 0)) / 1024.0 / 1024.0
            mmap_net = (cumulative.get('MmapEvent', {}).get('alloc', 0) -
                       cumulative.get('MunmapEvent', {}).get('free', 0)) / 1024.0 / 1024.0
            
            physical_total = native_net + arkts_net + ion_net + js_net
            time_sec = (w + 1) * window_sec
            
            report.append(
                f"| {time_sec:.0f} | {native_net:.1f} MB | {arkts_net:.1f} MB "
                f"| {ion_net:.1f} MB | {js_net:.1f} MB | {mmap_net:.0f} MB "
                f"| {physical_total:.1f} MB |"
            )
            
            timeseries_data.append({
                'time_sec': time_sec,
                'native_heap_mb': native_net,
                'arkts_heap_mb': arkts_net,
                'ion_mb': ion_net,
                'js_heap_mb': js_net,
                'mmap_mb': mmap_net,
                'physical_total_mb': physical_total,
            })
        
        report.append("\n> **物理内存合计** = 不含 Mmap 的净占用之和\n")
        report.append("---\n")
        
        # Section 3: 增长速率分析
        report.append("## 3. 增长速率分析\n")
        report.append("| 时段 | 时长 | Native Heap 增速 | ArkTS Heap 增速 | 总物理增速 |")
        report.append("|------|------|-----------------|----------------|-----------|")
        
        if len(timeseries_data) >= 2:
            phases_def = [
                ('启动', 0, 10),
                ('加载', 10, 30),
                ('运行', 30, 50),
            ]
            for phase_name, start_sec, end_sec in phases_def:
                start_idx = next((i for i, d in enumerate(timeseries_data)
                                  if d['time_sec'] >= start_sec), None)
                end_idx = next((i for i, d in enumerate(timeseries_data)
                                if d['time_sec'] >= end_sec), len(timeseries_data) - 1)
                
                if start_idx is None:
                    start_idx = 0
                if end_idx <= start_idx:
                    continue
                
                duration = timeseries_data[end_idx]['time_sec'] - timeseries_data[start_idx]['time_sec']
                if duration <= 0:
                    continue
                
                native_delta = timeseries_data[end_idx]['native_heap_mb'] - timeseries_data[start_idx]['native_heap_mb']
                arkts_delta = timeseries_data[end_idx]['arkts_heap_mb'] - timeseries_data[start_idx]['arkts_heap_mb']
                total_delta = timeseries_data[end_idx]['physical_total_mb'] - timeseries_data[start_idx]['physical_total_mb']
                
                actual_start = timeseries_data[start_idx]['time_sec']
                actual_end = timeseries_data[end_idx]['time_sec']
                
                report.append(
                    f"| {actual_start:.0f}-{actual_end:.0f}s ({phase_name}) | {duration:.0f}s "
                    f"| {native_delta/duration:+.1f} MB/s | {arkts_delta/duration:+.1f} MB/s "
                    f"| {total_delta/duration:+.1f} MB/s |"
                )
        
        report.append(f"\n---\n")
        report.append("*报告由 analyze_peak_memory.py 生成（时间序列分析）*")
        
        report_text = "\n".join(report)
        
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            if self.verbose:
                print(f"\n时间序列报告已保存到: {output_path}")
            
            # Generate CSV alongside the markdown report
            csv_path = str(Path(output_path).with_name('time_series_data.csv'))
            with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'time_sec', 'pss_mb', 'pss_anon_mb', 'pss_file_mb',
                    'rss_mb', 'swap_mb', 'native_heap_mb', 'arkts_heap_mb',
                    'ion_mb', 'mmap_mb'
                ])
                
                for d in sorted_data:
                    time_sec = (d['timestamp'] - first_ts) / 1000.0
                    # Find closest trace data point
                    closest_trace = None
                    min_diff = float('inf')
                    for td in timeseries_data:
                        diff = abs(td['time_sec'] - time_sec)
                        if diff < min_diff:
                            min_diff = diff
                            closest_trace = td
                    
                    writer.writerow([
                        f"{time_sec:.1f}",
                        f"{d['pss_kb']/1024:.1f}",
                        f"{d['pss_anon_kb']/1024:.1f}",
                        f"{d['pss_file_kb']/1024:.1f}",
                        f"{d['rss_kb']/1024:.1f}",
                        f"{d['swap_kb']/1024:.1f}",
                        f"{closest_trace['native_heap_mb']:.1f}" if closest_trace else "",
                        f"{closest_trace['arkts_heap_mb']:.1f}" if closest_trace else "",
                        f"{closest_trace['ion_mb']:.1f}" if closest_trace else "",
                        f"{closest_trace['mmap_mb']:.0f}" if closest_trace else "",
                    ])
            
            if self.verbose:
                print(f"时间序列 CSV 已保存到: {csv_path}")
        
        return report_text
    
    def generate_fd_report(self, output_path: str) -> str:
        """生成 FD 泄漏分析报告"""
        report = []
        report.append("# FD 泄漏分析报告")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 1. 按 sub_type 分类统计
        self.cursor.execute("""
            SELECT 
                dd.data as fd_type,
                SUM(CASE WHEN nh.event_type = 'FD_Open_Event' THEN 1 ELSE 0 END) as open_count,
                SUM(CASE WHEN nh.event_type = 'FD_Close_Event' THEN 1 ELSE 0 END) as close_count
            FROM native_hook nh
            JOIN data_dict dd ON nh.sub_type_id = dd.id
            WHERE nh.event_type IN ('FD_Open_Event', 'FD_Close_Event')
              AND nh.start_ts <= ?
            GROUP BY nh.sub_type_id
            ORDER BY open_count DESC
        """, (self.peak_ts_ns,))
        
        fd_types = self.cursor.fetchall()
        
        total_unreleased = sum(max(0, row[1] - row[2]) for row in fd_types)
        report.append(f"峰值时刻未关闭 FD: {total_unreleased} 个")
        
        report.append("\n---\n")
        
        # Section 1: 按 FD 类型分类
        report.append("## 1. 按 FD 类型分类\n")
        report.append("| FD 类型 | 打开数 | 关闭数 | **未关闭** | 未关闭率 | 风险 |")
        report.append("|---------|--------|--------|-----------|---------|------|")
        
        for fd_type, open_count, close_count in fd_types:
            unreleased = max(0, open_count - close_count)
            rate = (unreleased / open_count * 100) if open_count > 0 else 0
            
            if rate > 50:
                risk = "⚠ 高风险"
            elif rate > 20:
                risk = "关注"
            else:
                risk = "正常"
            
            report.append(
                f"| {fd_type} | {open_count:,} | {close_count:,} "
                f"| **{unreleased:,}** | {rate:.1f}% | {risk} |"
            )
        
        report.append("\n> **风险判断**: 未关闭率 > 50% 为高风险，20-50% 为关注，< 20% 为正常\n")
        report.append("---\n")
        
        # Section 2: 按 SO 归属（未关闭 FD Top 10）
        report.append("## 2. 按 SO 归属（未关闭 FD Top 10）\n")
        report.append("| SO 库 | 未关闭 FD 数 | 主要 FD 类型 |")
        report.append("|-------|-------------|-------------|")
        
        # 先建临时表存已关闭 FD addr，避免 NOT IN 子查询重复扫描
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_fd_closed")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_fd_closed AS
            SELECT DISTINCT addr
            FROM native_hook
            WHERE event_type = 'FD_Close_Event'
              AND start_ts <= ?
        """, (self.peak_ts_ns,))
        self.cursor.execute("CREATE INDEX IF NOT EXISTS temp_db.idx_fd_closed_addr ON temp_fd_closed(addr)")
        
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_fd_unreleased")
        self.cursor.execute("""
            CREATE TABLE temp_db.temp_fd_unreleased AS
            SELECT nh.addr, nh.callchain_id, nh.itid, nh.sub_type_id
            FROM native_hook nh
            WHERE nh.event_type = 'FD_Open_Event'
              AND nh.start_ts <= ?
              AND nh.addr NOT IN (SELECT addr FROM temp_db.temp_fd_closed)
        """, (self.peak_ts_ns,))
        
        self.cursor.execute("""
            SELECT 
                dd_file.data as library,
                COUNT(*) as fd_count,
                GROUP_CONCAT(DISTINCT dd_type.data) as fd_types
            FROM temp_db.temp_fd_unreleased ufd
            JOIN native_hook_frame nhf ON ufd.callchain_id = nhf.callchain_id AND nhf.depth = 0
            JOIN data_dict dd_file ON nhf.file_id = dd_file.id
            JOIN data_dict dd_type ON ufd.sub_type_id = dd_type.id
            GROUP BY dd_file.data
            ORDER BY fd_count DESC
            LIMIT 10
        """)
        
        for library, fd_count, fd_types_str in self.cursor.fetchall():
            lib_display = library if len(library) <= 50 else "..." + library[-47:]
            report.append(f"| {lib_display} | {fd_count:,} | {fd_types_str} |")
        
        report.append("\n---\n")
        
        # Section 3: 按线程（未关闭 FD Top 10）
        report.append("## 3. 按线程（未关闭 FD Top 10）\n")
        report.append("| 线程名 | 未关闭 FD 数 | 主要 FD 类型 |")
        report.append("|--------|-------------|-------------|")
        
        self.cursor.execute("""
            SELECT 
                t.name as thread_name,
                COUNT(*) as fd_count,
                GROUP_CONCAT(DISTINCT dd_type.data) as fd_types
            FROM temp_db.temp_fd_unreleased ufd
            JOIN thread t ON ufd.itid = t.itid
            JOIN data_dict dd_type ON ufd.sub_type_id = dd_type.id
            GROUP BY t.name
            ORDER BY fd_count DESC
            LIMIT 10
        """)
        
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_fd_closed")
        self.cursor.execute("DROP TABLE IF EXISTS temp_db.temp_fd_unreleased")
        
        for thread_name, fd_count, fd_types_str in self.cursor.fetchall():
            report.append(f"| {thread_name} | {fd_count:,} | {fd_types_str} |")
        
        report.append(f"\n---\n")
        report.append("*报告由 analyze_peak_memory.py 生成（FD 泄漏分析）*")
        
        report_text = "\n".join(report)
        
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            if self.verbose:
                print(f"\nFD 报告已保存到: {output_path}")
        
        return report_text
    
    def _generate_phase_charts(self, phase_data: Dict, output_dir: str) -> Dict[str, str]:
        """生成阶段对比图表"""
        if not HAS_MATPLOTLIB or not phase_data or phase_data.get('skip_phases'):
            return {}
        
        chart_paths = {}
        
        # 设置中文字体
        plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'SimHei', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False
        
        # 图表 1: 内存时间序列（PSS 趋势 + 分类明细）
        if self.hidumper_detail_data:
            try:
                data = sorted(self.hidumper_detail_data,
                              key=lambda x: x['timestamp'])
                min_ts = data[0]['timestamp']
                times = [(d['timestamp'] - min_ts) / 1000.0
                         for d in data]
                pss_total = [d['pss_total_kb'] / 1024.0
                             for d in data]
                native = [d['native_heap_pss_kb'] / 1024.0
                          for d in data]
                arkts = [d['arkts_heap_kb'] / 1024.0
                         for d in data]
                so = [d['so_size_kb'] / 1024.0 for d in data]
                graph = [d['graph_size_kb'] / 1024.0
                         for d in data]
                gl = [d['gl_size_kb'] / 1024.0 for d in data]
                
                plt.rcParams['font.size'] = 10
                fig, (ax1, ax2) = plt.subplots(
                    2, 1, figsize=(14, 10), sharex=True)
                
                ax1.plot(times, pss_total, 'k-',
                         linewidth=2.5, label='PSS Total',
                         zorder=5)
                ax1.fill_between(times, 0, pss_total,
                                 alpha=0.08, color='black')
                
                peak_idx = pss_total.index(max(pss_total))
                ax1.annotate(
                    f'Peak: {pss_total[peak_idx]:.0f} MB',
                    xy=(times[peak_idx], pss_total[peak_idx]),
                    xytext=(times[peak_idx] + 2,
                            pss_total[peak_idx] + 30),
                    arrowprops=dict(arrowstyle='->',
                                    color='red', lw=1.5),
                    fontsize=10, color='red',
                    fontweight='bold')
                
                ax1.set_ylabel('Memory (MB)')
                ax1.set_title(
                    'Memory Time Series (hidumper)',
                    fontsize=14, fontweight='bold')
                ax1.legend(loc='upper left',
                           framealpha=0.9)
                ax1.grid(True, alpha=0.3)
                ax1.set_ylim(bottom=0)
                
                ax2.plot(times, native, '#e74c3c',
                         linewidth=1.8, label='Native Heap')
                ax2.plot(times, arkts, '#3498db',
                         linewidth=1.8, label='ArkTS Heap')
                ax2.plot(times, so, '#2ecc71',
                         linewidth=1.5, label='SO')
                ax2.plot(times, graph, '#9b59b6',
                         linewidth=1.5, label='Graph/DMA')
                ax2.plot(times, gl, '#f39c12',
                         linewidth=1.5, label='GL')
                
                ax2.set_xlabel('Time (seconds)')
                ax2.set_ylabel('Memory (MB)')
                ax2.set_title(
                    'Memory Breakdown by Type',
                    fontsize=12, fontweight='bold')
                ax2.legend(loc='upper left', ncol=3,
                           framealpha=0.9)
                ax2.grid(True, alpha=0.3)
                ax2.set_ylim(bottom=0)
                
                plt.tight_layout()
                chart_path = os.path.join(
                    output_dir, 'memory_time_series.png')
                plt.savefig(chart_path, dpi=150,
                            bbox_inches='tight')
                plt.close()
                chart_paths['内存时间序列'] = chart_path
            except Exception as e:
                if self.verbose:
                    print(f"  警告: 生成时间序列图表失败: {e}")
        
        # 图表 2: 峰值后回落检测
        if phase_data.get('post_peak_drop') and phase_data.get('peak') and phase_data.get('post_peak'):
            try:
                fig, ax = plt.subplots(figsize=(8, 6))
                
                peak = phase_data['peak']
                post = phase_data['post_peak']
                
                has_smaps_detail = (
                    (peak.get('pss_anon_mb', 0)) > 0 or
                    (post.get('pss_anon_mb', 0)) > 0
                )
                
                if has_smaps_detail:
                    metrics = ['pss_mb', 'pss_anon_mb']
                    metric_labels = ['PSS', 'PSS_Anon']
                else:
                    metrics = ['pss_mb']
                    metric_labels = ['PSS']
                
                peak_values = [peak[m] for m in metrics]
                post_values = [post[m] for m in metrics]
                
                x = np.arange(len(metrics))
                width = 0.35
                
                bars1 = ax.bar(x - width/2, peak_values, width, label='峰值期', color='#F44336')
                bars2 = ax.bar(x + width/2, post_values, width, label='峰值后', color='#2196F3')
                
                ax.set_xlabel('指标')
                ax.set_ylabel('内存 (MB)')
                ax.set_title('峰值后回落检测')
                ax.set_xticks(x)
                ax.set_xticklabels(metric_labels)
                ax.legend()
                ax.grid(axis='y', alpha=0.3)
                
                # 添加数值标签和回落箭头
                for i, (bars, values) in enumerate([(bars1, peak_values), (bars2, post_values)]):
                    for bar in bars:
                        height = bar.get_height()
                        if height > 0:
                            ax.text(bar.get_x() + bar.get_width()/2., height,
                                  f'{height:.0f}', ha='center', va='bottom', fontsize=10)
                
                # 添加回落标注
                for i, metric in enumerate(metrics):
                    drop_info = phase_data['post_peak_drop'][metric]
                    if drop_info['delta'] < 0:
                        mid_x = i
                        mid_y = (peak_values[i] + post_values[i]) / 2
                        ax.annotate(f"{drop_info['delta']:+.0f} MB\n({drop_info['pct']:+.1f}%)",
                                  xy=(mid_x, mid_y), fontsize=9, ha='center',
                                  bbox=dict(boxstyle='round,pad=0.3', facecolor='yellow', alpha=0.7))
                
                plt.tight_layout()
                chart_path = os.path.join(output_dir, 'post_peak_drop.png')
                plt.savefig(chart_path, dpi=150, bbox_inches='tight')
                plt.close()
                chart_paths['峰值后回落检测'] = chart_path
            except Exception as e:
                if self.verbose:
                    print(f"  警告: 生成回落检测图表失败: {e}")
        
        return chart_paths
    
    def generate_gpu_analysis_section(self) -> List[str]:
        """生成 Section 2.5 GPU 显存分析（全面视图）"""
        lines = []
        lines.append("## 2.5 GPU 显存分析\n")
        
        hidumper_detail = self._get_hidumper_detail_at_peak()
        gl_size_mb = 0.0
        graph_size_mb = 0.0
        if hidumper_detail:
            gl_size_mb = hidumper_detail.get('gl_size_kb', 0) / 1024.0
            graph_size_mb = hidumper_detail.get('graph_size_kb', 0) / 1024.0
        
        footprint = self.get_memory_footprint_breakdown()
        gpu_vk_unreleased_mb = 0.0
        gpu_gles_unreleased_mb = 0.0
        for item in footprint:
            if item.get('label') == 'GPU (Vulkan)':
                gpu_vk_unreleased_mb = item.get('net_mb', 0.0)
            elif item.get('label') == 'GPU (OpenGL ES)':
                gpu_gles_unreleased_mb = item.get('net_mb', 0.0)
        
        gpumem_at_peak = self._get_gpumem_at_peak()
        channels_at_peak = self._get_gpumem_channels_at_peak()
        
        has_gpumem = bool(gpumem_at_peak or channels_at_peak)
        has_trace_gpu = (gpu_vk_unreleased_mb > 0.01
                         or gpu_gles_unreleased_mb > 0.01)
        
        if not has_gpumem and not has_trace_gpu and gl_size_mb < 0.01:
            return []
        
        target_pid = None
        try:
            self.cursor.execute(
                "SELECT tid FROM thread "
                "WHERE is_main_thread = 1 AND tid > 0 LIMIT 1")
            row = self.cursor.fetchone()
            if row:
                target_pid = row[0]
        except Exception:
            pass
        
        # 2.5.1 GPU 内存概览
        lines.append("### 2.5.1 GPU 内存概览（峰值时刻）\n")
        lines.append("> hidumper 提供系统级 GPU 内存快照；trace 提供应用级分配事件。\n")
        lines.append("| 指标 | 大小 (MB) | 数据来源 | 说明 |")
        lines.append("|------|----------|---------|------|")
        lines.append(
            f"| **GL** | **{gl_size_mb:.2f}** | hidumper "
            f"| GPU 渲染内存（device-local 显存） |")
        if graph_size_mb > 0.01:
            lines.append(
                f"| **Graph/DMA** | **{graph_size_mb:.2f}** | hidumper "
                f"| DMA 缓冲区（Surface/ION） |")
        if has_trace_gpu:
            trace_gpu_total = gpu_vk_unreleased_mb + gpu_gles_unreleased_mb
            lines.append(
                f"| trace GPU 未释放 | {trace_gpu_total:.2f} | trace "
                f"| VK {gpu_vk_unreleased_mb:.2f} + "
                f"GLES {gpu_gles_unreleased_mb:.2f} |")
        lines.append("")
        
        if gl_size_mb > 0.01 and has_trace_gpu:
            trace_gpu_total = gpu_vk_unreleased_mb + gpu_gles_unreleased_mb
            if gl_size_mb > trace_gpu_total * 1.5:
                lines.append(
                    "> **注**: hidumper GL 包含 device-local 显存"
                    "（GPU 专用物理内存），trace hook 只能捕获 "
                    "`vkAllocateMemory`/`glAlloc*` 等 API 调用，"
                    "部分 GPU 内存在驱动层分配，不可见于 trace。\n")
        
        # 2.5.2 Trace GPU 事件
        if has_trace_gpu:
            lines.append("### 2.5.2 Trace GPU 事件\n")
            lines.append(
                "> 统计峰值时刻各 GPU 事件类型的分配/释放情况。\n")
            
            gpu_event_types = [
                ('GPU_VK_Alloc_Event', 'GPU_VK_Free_Event',
                 'GPU Vulkan'),
                ('GPU_GLES_Alloc_Event', 'GPU_GLES_Free_Event',
                 'GPU OpenGL ES'),
            ]
            
            lines.append(
                "| 事件类型 | 分配次数 | 分配大小 | "
                "释放次数 | **未释放大小** | 未释放率 |")
            lines.append(
                "|---------|---------|---------|---------"
                "|------------|---------|")
            
            for alloc_type, free_type, label in gpu_event_types:
                try:
                    self.cursor.execute(f"""
                        SELECT
                            COUNT(CASE WHEN event_type = '{alloc_type}'
                                  THEN 1 END) as alloc_cnt,
                            COALESCE(SUM(CASE WHEN event_type =
                                  '{alloc_type}' THEN heap_size
                                  ELSE 0 END), 0) as alloc_bytes,
                            COUNT(CASE WHEN event_type = '{free_type}'
                                  THEN 1 END) as free_cnt,
                            COALESCE(SUM(CASE WHEN event_type =
                                  '{free_type}' THEN heap_size
                                  ELSE 0 END), 0) as free_bytes
                        FROM native_hook
                        WHERE event_type IN
                              ('{alloc_type}', '{free_type}')
                    """)
                    row = self.cursor.fetchone()
                    if row and row[1] > 0:
                        alloc_cnt, alloc_bytes, free_cnt, free_bytes = row
                        alloc_mb = alloc_bytes / 1024.0 / 1024.0
                        unreleased_mb = (
                            (alloc_bytes - free_bytes)
                            / 1024.0 / 1024.0)
                        rate = (unreleased_mb / alloc_mb * 100
                                if alloc_mb > 0 else 0)
                        lines.append(
                            f"| {label} | {alloc_cnt:,} "
                            f"| {alloc_mb:.2f} MB "
                            f"| {free_cnt:,} "
                            f"| **{unreleased_mb:.2f} MB** "
                            f"| {rate:.1f}% |")
                except Exception:
                    pass
            lines.append("")
        
        # 2.5.3 gpumem 驱动级统计
        if has_gpumem and gpumem_at_peak:
            lines.append("### 2.5.3 gpumem 驱动级统计\n")
            lines.append(
                "> 数据来源: gpumem_capture.csv，"
                "峰值时刻快照，仅目标进程。\n")
            
            vk_contexts = [
                c for c in gpumem_at_peak
                if 'VK' in c.get('ctx_type', '').upper()]
            glcl_contexts = [
                c for c in gpumem_at_peak
                if ('GL' in c.get('ctx_type', '').upper()
                    or 'CL' in c.get('ctx_type', '').upper())]
            
            if target_pid:
                vk_contexts = [
                    c for c in vk_contexts
                    if c.get('pid') == target_pid]
                glcl_contexts = [
                    c for c in glcl_contexts
                    if c.get('pid') == target_pid]
            
            device_used_mb = (
                sum(c['device_used'] for c in vk_contexts)
                / 1024.0 / 1024.0)
            host_used_mb = (
                sum(c['host_used'] for c in vk_contexts)
                / 1024.0 / 1024.0)
            external_mb = (
                sum(c['external_memory'] for c in vk_contexts)
                / 1024.0 / 1024.0)
            cq_mb = (
                sum(c['cq_memory'] for c in vk_contexts)
                / 1024.0 / 1024.0)
            opengl_mb = (
                sum(c['total_used'] for c in glcl_contexts)
                / 1024.0 / 1024.0)
            device_alloc_mb = (
                sum(c['device_alloc'] for c in vk_contexts)
                / 1024.0 / 1024.0)
            
            vk_total_mb = device_used_mb + host_used_mb + external_mb
            gpu_driver_total = vk_total_mb + opengl_mb
            
            if gpu_driver_total > 0.01:
                lines.append(
                    "| 后端 | 指标 | 大小 (MB) | 说明 |")
                lines.append(
                    "|------|------|----------|------|")
                if vk_total_mb > 0.01:
                    lines.append(
                        f"| Vulkan | device_used "
                        f"| {device_used_mb:.2f} "
                        f"| GPU 专用显存 |")
                    lines.append(
                        f"| Vulkan | host_used "
                        f"| {host_used_mb:.2f} "
                        f"| CPU 可访问（计入 native heap） |")
                    if external_mb > 0.01:
                        lines.append(
                            f"| Vulkan | external "
                            f"| {external_mb:.2f} "
                            f"| 外部导入（计入 Graph/DMA） |")
                    if cq_mb > 0.01:
                        lines.append(
                            f"| Vulkan | command_queue "
                            f"| {cq_mb:.2f} "
                            f"| 命令队列缓冲 |")
                if opengl_mb > 0.01:
                    lines.append(
                        f"| OpenGL/CL | total_used "
                        f"| {opengl_mb:.2f} "
                        f"| OpenGL/OpenCL 内存 |")
                lines.append("")
                
                if host_used_mb > 0.01:
                    lines.append(
                        f"> host_used ({host_used_mb:.2f} MB) "
                        f"是 host-visible Vulkan 内存，"
                        f"物理上在 CPU 侧，"
                        f"被 hidumper 计入 native heap。\n")
                if external_mb > 0.01:
                    lines.append(
                        f"> external ({external_mb:.2f} MB) "
                        f"是从外部导入的 GPU 资源"
                        f"（如 Surface buffer），"
                        f"被 hidumper 计入 Graph/DMA。\n")
            else:
                lines.append("- 目标进程无 gpumem 数据\n")
        
        # 2.5.4 Channel 粒度
        if has_gpumem and channels_at_peak:
            target_channels = channels_at_peak
            if target_pid:
                target_channels = [
                    ch for ch in channels_at_peak
                    if ch.get('pid') == target_pid]
            non_zero = [
                ch for ch in target_channels
                if ch['channel_total'] > 0]
            
            if non_zero:
                ch_agg = {}
                for ch in non_zero:
                    name = ch.get('channel_name', 'Unnamed') or 'Unnamed'
                    if name not in ch_agg:
                        ch_agg[name] = {
                            'total': 0, 'count': 0}
                    ch_agg[name]['total'] += ch['channel_total']
                    ch_agg[name]['count'] += 1
                
                sorted_ch = sorted(
                    ch_agg.items(),
                    key=lambda x: x[1]['total'],
                    reverse=True)
                
                lines.append("### 2.5.4 Channel 粒度\n")
                lines.append(
                    "> GPU 内存按用途分类"
                    "（相同 channel_name 已合并）。\n")
                lines.append(
                    "| channel_name | 大小 (MB) | 数量 |")
                lines.append(
                    "|-------------|----------|------|")
                for name, info in sorted_ch:
                    total_mb = (
                        info['total'] / 1024.0 / 1024.0)
                    lines.append(
                        f"| {name} | {total_mb:.2f} "
                        f"| {info['count']} |")
                lines.append("")
        
        # 2.5.5 GL 时间线
        if (self.hidumper_detail_data
                and any(d.get('gl_size_kb', 0) > 0
                        for d in self.hidumper_detail_data)):
            lines.append("### 2.5.5 GL 时间线\n")
            lines.append(
                "> hidumper GL 随时间变化"
                "（采样间隔 ~2-5 秒）。\n")
            
            gl_data = [
                (d['timestamp'],
                 d.get('gl_size_kb', 0) / 1024.0)
                for d in self.hidumper_detail_data]
            gl_data.sort(key=lambda x: x[0])
            
            if gl_data:
                t0 = gl_data[0][0]
                lines.append(
                    "| 相对时间 (s) | GL (MB) |")
                lines.append(
                    "|-------------|---------|")
                for ts, gl_mb in gl_data:
                    rel_s = (ts - t0) / 1000.0
                    lines.append(
                        f"| {rel_s:.1f} | {gl_mb:.2f} |")
                lines.append("")
                
                peak_gl = max(gl_mb for _, gl_mb in gl_data)
                last_gl = gl_data[-1][1]
                if peak_gl > 0 and last_gl < peak_gl * 0.8:
                    lines.append(
                        f"> GL 从峰值 {peak_gl:.1f} MB "
                        f"回落到 {last_gl:.1f} MB "
                        f"({(1 - last_gl/peak_gl)*100:.0f}%)，"
                        f"说明 GPU 资源有正常释放。\n")
                elif peak_gl > 0 and last_gl >= peak_gl * 0.95:
                    lines.append(
                        f"> ⚠️ GL 峰值 {peak_gl:.1f} MB "
                        f"后未回落（最终 {last_gl:.1f} MB），"
                        f"可能存在 GPU 资源泄漏。\n")
        
        # 2.5.6 优化建议
        lines.append(
            "### 2.5.6 GPU 显存优化建议\n")
        suggestions = []
        
        if channels_at_peak:
            # E027: 必须按 target_pid 过滤，否则会混入其他进程的 GPU 资源
            target_channels = channels_at_peak
            if target_pid:
                target_channels = [
                    ch for ch in channels_at_peak
                    if ch.get('pid') == target_pid]
            vulkan_image_total = sum(
                ch['channel_total']
                for ch in target_channels
                if ch.get('channel_name', '') == 'vulkan image')
            vulkan_image_mb = vulkan_image_total / 1024.0 / 1024.0
            if vulkan_image_mb > 30:
                suggestions.append(
                    f"- **Render target 过大**: "
                    f"vulkan image {vulkan_image_mb:.1f} MB "
                    f"(target PID {target_pid})")
        
        if has_gpumem and gpumem_at_peak:
            # E028: 必须检查所有 GPU 后端（VK + GLCL），不能只看 VK
            vk_contexts_all = [
                c for c in gpumem_at_peak
                if 'VK' in c.get('ctx_type', '').upper()]
            if target_pid:
                vk_contexts_all = [
                    c for c in vk_contexts_all
                    if c.get('pid') == target_pid]
            
            glcl_contexts_all = [
                c for c in gpumem_at_peak
                if 'GLCL' in c.get('ctx_type', '').upper()]
            if target_pid:
                glcl_contexts_all = [
                    c for c in glcl_contexts_all
                    if c.get('pid') == target_pid]
            
            ext_mb = (
                sum(c['external_memory']
                    for c in vk_contexts_all)
                / 1024.0 / 1024.0)
            vk_tot = (
                sum(c['device_used'] + c['host_used']
                    + c['external_memory']
                    for c in vk_contexts_all)
                / 1024.0 / 1024.0)
            if vk_tot > 0 and ext_mb / vk_tot > 0.4:
                suggestions.append(
                    f"- **External 占比高**: "
                    f"{ext_mb:.1f} MB "
                    f"({ext_mb/vk_tot*100:.0f}%), "
                    f"检查 Surface buffer")
            
            # VK: device + host (both contribute to pool)
            vk_dev_alloc = (
                sum(c['device_alloc']
                    for c in vk_contexts_all)
                / 1024.0 / 1024.0)
            vk_dev_used = (
                sum(c['device_used']
                    for c in vk_contexts_all)
                / 1024.0 / 1024.0)
            vk_host_alloc = (
                sum(c.get('host_alloc', 0)
                    for c in vk_contexts_all)
                / 1024.0 / 1024.0)
            vk_host_used = (
                sum(c.get('host_used', 0)
                    for c in vk_contexts_all)
                / 1024.0 / 1024.0)
            
            # GLCL: total_used/total_allocated
            glcl_alloc = (
                sum(c.get('total_allocated', 0)
                    for c in glcl_contexts_all)
                / 1024.0 / 1024.0)
            glcl_used = (
                sum(c.get('total_used', 0)
                    for c in glcl_contexts_all)
                / 1024.0 / 1024.0)
            
            total_alloc = vk_dev_alloc + vk_host_alloc + glcl_alloc
            total_used = vk_dev_used + vk_host_used + glcl_used
            
            if total_alloc > 20 and total_used / total_alloc < 0.67:
                vk_util = ((vk_dev_used + vk_host_used) / (vk_dev_alloc + vk_host_alloc) * 100) if (vk_dev_alloc + vk_host_alloc) > 0 else 0
                glcl_util = (glcl_used / glcl_alloc * 100) if glcl_alloc > 0 else 0
                suggestions.append(
                    f"- **Pool 碎片**: "
                    f"GPU pool 利用率 "
                    f"{total_used/total_alloc*100:.0f}% "
                    f"(VK: {vk_util:.0f}%, GLCL: {glcl_util:.0f}%)")
        
        if not suggestions:
            gpu_total = gl_size_mb + graph_size_mb
            if gpu_total < 20:
                suggestions.append(
                    f"- GPU 内存占用较低"
                    f"（GL {gl_size_mb:.1f} + "
                    f"DMA {graph_size_mb:.1f} = "
                    f"{gpu_total:.1f} MB），"
                    f"非当前瓶颈")
            else:
                suggestions.append("- 无明显优化建议")
        
        for s in suggestions:
            lines.append(s)
        
        lines.append("\n---\n")
        return lines
    
    def generate_report(self, output_path: str = None) -> str:
        """生成分析报告"""
        report = []
        report.append("# 峰值内存分析报告（事件模式）")
        report.append(f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"\n数据库: {self.db_path}")
        report.append(f"\nhidumper: {self.hidumper_path}")
        report.append(f"\n峰值策略: {self.peak_strategy}")
        
        report.append("\n---\n")
        
        # 1. 峰值检测
        report.append("## 1. 峰值检测\n")
        
        # 转换时间戳为人类可读格式
        peak_ts_sec = self.peak_info['timestamp'] / 1000.0
        peak_time_str = datetime.fromtimestamp(peak_ts_sec).strftime('%Y-%m-%d %H:%M:%S')
        
        # 计算相对时间（相对于 trace 开始）
        trace_start_ns = self.trace_range[0]
        relative_sec = (self.peak_ts_ns - trace_start_ns) / 1e9
        relative_min = relative_sec / 60
        
        report.append(f"- **峰值时刻**: {peak_time_str}（绝对时间）")
        report.append(f"- **相对时间**: 第 {relative_sec:.2f} 秒（第 {relative_min:.2f} 分钟）")
        report.append(f"- **Trace 时长**: {self.trace_duration_sec:.2f} 秒\n")
        
        # 峰值来源说明
        report.append("### 峰值数据来源说明\n")
        report.append("> **hidumper** (`hidumper_capture.csv`): 系统级内存分类统计（含 PSS Total），采样间隔 ~2-5 秒")
        report.append("> **注意**: smaps_rollup 高频采样已移除以减少 I/O 竞争，PSS_Anon/PSS_File/RSS 等细粒度字段不可用\n")
        
        # 找到最接近峰值时刻的 smaps 样本
        smaps_at_peak = None
        if self.hidumper_data:
            peak_ts = self.peak_info['timestamp']
            smaps_at_peak = min(self.hidumper_data, key=lambda x: abs(x['timestamp'] - peak_ts))
        
        # Hidumper 峰值
        hidumper_detail = self._get_hidumper_detail_at_peak()
        hidumper_peak_mb = hidumper_detail['pss_total_kb'] / 1024.0 if hidumper_detail else 0
        
        report.append("### 峰值时刻内存详情\n")
        report.append("| 指标 | 数值 (MB) | 数据来源 | 说明 |")
        report.append("|------|----------|---------|------|")
        report.append(f"| **PSS 峰值** | **{hidumper_peak_mb:.2f}** | hidumper | 原始 PSS Total（含 SwapPss） |")
        report.append(f"| PSS (smaps) | {self.peak_info['pss_mb']:.2f} | smaps | smaps 采样时刻的 PSS |")
        
        if smaps_at_peak:
            pss_anon = smaps_at_peak.get('pss_anon_kb', 0) / 1024.0
            pss_file = smaps_at_peak.get('pss_file_kb', 0) / 1024.0
            rss = smaps_at_peak.get('rss_kb', 0) / 1024.0
            swap = smaps_at_peak.get('swap_kb', 0) / 1024.0
        else:
            pss_anon = self.peak_info['pss_anon_mb']
            pss_file = self.peak_info['pss_file_kb'] / 1024.0
            rss = self.peak_info['rss_kb'] / 1024.0
            swap = self.peak_info['swap_kb'] / 1024.0
        
        has_smaps_detail = (pss_anon + pss_file + rss + swap) > 0
        
        if has_smaps_detail:
            report.append(f"| PSS_Anon | {pss_anon:.2f} | smaps | 匿名内存（堆、栈等） |")
            report.append(f"| PSS_File | {pss_file:.2f} | smaps | 文件映射内存 |")
            report.append(f"| RSS | {rss:.2f} | smaps | 常驻内存集 |")
            report.append(f"| Swap | {swap:.2f} | smaps | 交换到磁盘的内存 |")
        
        pss_total = hidumper_peak_mb if hidumper_peak_mb > 0 else self.peak_info['pss_mb']
        
        if has_smaps_detail:
            pss_shmem = smaps_at_peak.get('pss_shmem_kb', 0) / 1024.0 if smaps_at_peak else self.peak_info.get('pss_shmem_kb', 0) / 1024.0
            
            report.append("\n### PSS 组成说明（hidumper 数据）\n")
            report.append("> PSS = PSS_Anon + PSS_File + PSS_Shmem\n")
            report.append("| 组成 | 大小 (MB) | 占比 | 说明 |")
            report.append("|------|----------|------|------|")
            report.append(f"| PSS_Anon | {pss_anon:.2f} | {pss_anon/pss_total*100:.1f}% | 匿名内存（堆、栈等），可通过 Trace 分析 |")
            report.append(f"| PSS_File | {pss_file:.2f} | {pss_file/pss_total*100:.1f}% | 文件映射（SO库、字体、HAP包等），详见 Section 9 |")
            report.append(f"| PSS_Shmem | {pss_shmem:.2f} | {pss_shmem/pss_total*100:.1f}% | 共享内存 |")
            report.append(f"| **PSS 总计** | **{pss_total:.2f}** | **100%** | |")
        
        report.append("\n---\n")
        
        # 1.5 Hidumper 内存分类详情（如果提供了 hidumper_detail_path）
        if hidumper_detail:
            report.append("\n### Hidumper 内存分类详情（峰值时刻）\n")
            report.append("> 数据来源: hidumper_capture.csv，显示各内存类型的 PSS 占用\n")
            
            pss_total_kb = hidumper_detail['pss_total_kb']
            pss_total_mb = pss_total_kb / 1024.0
            
            report.append("| 内存类型 | 大小 (KB) | 大小 (MB) | 占比 |")
            report.append("|---------|----------|----------|------|")
            
            categories = [
                ('native_heap_pss_kb', 'Native Heap'),
                ('arkts_heap_kb', 'ArkTS Heap'),
                ('so_size_kb', 'SO 库'),
                ('gl_size_kb', 'GL'),
                ('graph_size_kb', 'Graph'),
                ('hap_size_kb', 'HAP'),
                ('ttf_size_kb', 'TTF'),
                ('db_size_kb', 'DB'),
                ('stack_size_kb', 'Stack'),
                ('anonpage_other_kb', 'AnonPage other'),
                ('filepage_other_kb', 'FilePage other'),
                ('arkweb_pa_heap_kb', 'ArkWeb PA Heap'),
                ('jsvm_heap_kb', 'JSVM Heap'),
                ('musl_heap_kb', 'Musl Heap'),
            ]
            
            for key, name in categories:
                kb = hidumper_detail.get(key, 0)
                if kb > 0:
                    mb = kb / 1024.0
                    pct = (kb / pss_total_kb * 100) if pss_total_kb > 0 else 0
                    report.append(f"| {name} | {kb:,} | {mb:.2f} | {pct:.1f}% |")
            
            report.append(f"| **PSS Total** | **{pss_total_kb:,}** | **{pss_total_mb:.2f}** | **100%** |")
            
            report.append("\n---\n")
        
        # 1.6 Smaps 详细分析（如果提供了 smaps_detail_path）
        smaps_detail_at_peak = self._get_smaps_detail_at_peak()
        if smaps_detail_at_peak:
            report.append("\n### Smaps 详细分析（峰值时刻）\n")
            report.append("> 数据来源: smaps_detail.csv，显示各内存映射段的详细信息\n")
            
            sorted_smaps = sorted(smaps_detail_at_peak, key=lambda x: x['pss_kb'], reverse=True)[:30]
            
            report.append("| 映射名称 | Size (MB) | RSS (MB) | **PSS (MB)** | Shared (MB) | Private (MB) | Swap (MB) | 段数 |")
            report.append("|---------|----------|---------|-----------|------------|-------------|----------|------|")
            
            for entry in sorted_smaps:
                name = entry['name'] if len(entry['name']) <= 60 else entry['name'][:57] + "..."
                size_mb = entry['size_kb'] / 1024.0
                rss_mb = entry['rss_kb'] / 1024.0
                pss_mb = entry['pss_kb'] / 1024.0
                shared_mb = (entry['shared_clean_kb'] + entry['shared_dirty_kb']) / 1024.0
                private_mb = (entry['private_clean_kb'] + entry['private_dirty_kb']) / 1024.0
                swap_mb = entry['swap_kb'] / 1024.0
                segments = entry['segments']
                
                report.append(f"| {name} | {size_mb:.2f} | {rss_mb:.2f} | **{pss_mb:.2f}** | {shared_mb:.2f} | {private_mb:.2f} | {swap_mb:.2f} | {segments} |")
            
            report.append("\n---\n")
        
        # 2. 各内存类型未释放详情
        event_type_breakdown = self.get_event_type_breakdown()
        report.append("## 2. 各内存类型未释放详情\n")
        report.append("> 统计峰值时刻各内存类型的未释放情况（已分配但未释放的地址）。\n")
        report.append("> **注意**：此表统计的是 Trace 捕获的分配事件，与 PSS 存在差异是正常的：\n")
        report.append("> - PSS 包含文件映射（SO库、字体等），详见 Section 9")
        report.append("> - PSS 包含共享内存的分摊部分")
        report.append("> - PSS 包含分配器开销和内存碎片")
        report.append("> - Trace 只统计本进程的显式分配事件\n")
        if event_type_breakdown:
            report.append("| 事件类型 | 事件数 | 累计大小 | 未释放数 | **未释放大小** | 未释放率 |")
            report.append("|---------|--------|----------|----------|------------|----------|")
            for item in event_type_breakdown:
                if 'Free' in item['event_type'] or 'Close' in item['event_type']:
                    continue
                if item['detail']:
                    unreleased_count = item['detail']['unreleased_count']
                    unreleased_mb = item['detail']['unreleased_mb']
                    unreleased_rate = (unreleased_mb / item['total_mb'] * 100) if item['total_mb'] > 0 else 0
                    report.append(f"| {item['event_type']} | {item['event_count']:,} | {item['total_mb']:.2f} MB | {unreleased_count:,} | **{unreleased_mb:.2f} MB** | {unreleased_rate:.1f}% |")
                else:
                    report.append(f"| {item['event_type']} | {item['event_count']:,} | {item['total_mb']:.2f} MB | - | **-** | - |")
            
            report.append("\n### 各内存类型 Top 10 库（未释放）\n")
            for item in event_type_breakdown:
                if 'Free' in item['event_type'] or 'Close' in item['event_type']:
                    continue
                if item['detail'] and item['detail']['top_libraries']:
                    report.append(f"\n#### {item['event_type']}（未释放 {item['detail']['unreleased_mb']:.2f} MB）\n")
                    report.append("| SO 库 | 地址数 | **未释放内存** |")
                    report.append("|-------|--------|------------|")
                    for lib in item['detail']['top_libraries']:
                        lib_name = lib['library'] if len(lib['library']) <= 60 else '...' + lib['library'][-57:]
                        report.append(f"| {lib_name} | {lib['addr_count']:,} | **{lib['unreleased_mb']:.2f} MB** |")
        else:
            report.append("- 无数据")
        
        report.append("\n---\n")
        
        # 2.5 GPU 显存分析
        gpu_section = self.generate_gpu_analysis_section()
        if gpu_section:
            report.extend(gpu_section)
        
        # 3. 按穿透归属分解
        attribution_breakdown = self.get_attribution_breakdown()
        report.append("## 3. 按穿透归属分解（Top 20）\n")
        report.append("> 如果 depth=0 是基础设施库（如 ld-musl、libc++_shared），则向上查找第一个非基础设施库作为真实归属。\n")
        if attribution_breakdown:
            report.append("| 真实归属 | 地址数 | **未释放内存** |")
            report.append("|----------|--------|------------|")
            for item in attribution_breakdown:
                lib = item['library'] if len(item['library']) <= 60 else '...' + item['library'][-57:]
                report.append(f"| {lib} | {item['addr_count']:,} | **{item['unreleased_mb']:.2f} MB** |")
        else:
            report.append("- 无数据")
        
        report.append("\n---\n")
        
        # 4. 按入口函数分解
        entry_func_breakdown = self.get_entry_function_breakdown()
        report.append("## 4. 按入口函数分解（Top 30）\n")
        if entry_func_breakdown:
            report.append("| 入口函数 | 地址数 | 未释放内存 |")
            report.append("|----------|--------|------------|")
            for item in entry_func_breakdown:
                func = item['entry_func'] if len(item['entry_func']) <= 80 else item['entry_func'][:77] + "..."
                report.append(f"| {func} | {item['addr_count']:,} | {item['unreleased_mb']:.2f} MB |")
        else:
            report.append("- 无数据（可能原因：未捕获 ArkTS 符号或配置不支持）")
        
        report.append("\n---\n")
        
        # 5. 按分配大小分解
        size_breakdown = self.get_size_breakdown()
        report.append("## 5. 按分配大小分解\n")
        report.append("> 按内存分配大小分类统计，帮助识别内存碎片和大对象。\n")
        report.append("> **作用**：识别大量小对象分配（可能需要对象池）和大对象分配（可能需要缓冲区优化）。\n")
        if size_breakdown:
            report.append("| 大小范围 | 地址数 | 未释放内存 |")
            report.append("|----------|--------|------------|")
            for item in size_breakdown:
                report.append(f"| {item['size_range']} | {item['addr_count']:,} | {item['unreleased_mb']:.2f} MB |")
        else:
            report.append("- 无数据")
        
        report.append("\n---\n")
        
        # 6. 按线程分解
        thread_breakdown = self.get_thread_breakdown()
        report.append("## 6. 按线程分解（Top 10）\n")
        if thread_breakdown:
            report.append("| 线程名 | 地址数 | 未释放内存 |")
            report.append("|--------|--------|------------|")
            for item in thread_breakdown:
                report.append(f"| {item['thread_name']} | {item['addr_count']:,} | {item['unreleased_mb']:.2f} MB |")
        else:
            report.append("- 无数据")
        
        report.append("\n---\n")
        
        # 7. 峰值 vs 稳定态对比
        phase_data = self.get_peak_vs_steady_state()
        report.append("## 7. 峰值 vs 稳定态对比\n")
        
        if phase_data and not phase_data.get('skip_phases'):
            first_ts = sorted(self.hidumper_data, key=lambda x: x['timestamp'])[0]['timestamp']
            
            def phase_time_range(stat):
                t0 = (stat['time_range'][0] - first_ts) / 1000.0
                t1 = (stat['time_range'][1] - first_ts) / 1000.0
                return f"{t0:.1f}s ~ {t1:.1f}s"
            
            report.append("### 7.1 各阶段内存均值\n")
            
            phase_labels = [
                ('startup', '启动期'),
                ('steady', '运行期(稳定态)'),
                ('peak', '峰值期'),
                ('post_peak', '峰值后'),
            ]
            
            has_smaps_detail = any(
                (stat.get('pss_anon_mb', 0) + stat.get('pss_file_mb', 0) + 
                 stat.get('rss_mb', 0) + stat.get('swap_mb', 0)) > 0
                for key, label in phase_labels
                if (stat := phase_data.get(key))
            )
            
            if has_smaps_detail:
                report.append("| 阶段 | 采样点数 | 时间范围 | PSS (MB) | PSS_Anon (MB) | PSS_File (MB) | RSS (MB) | Swap (MB) |")
                report.append("|------|---------|---------|----------|---------------|---------------|----------|-----------|")
            else:
                report.append("| 阶段 | 采样点数 | 时间范围 | PSS (MB) |")
                report.append("|------|---------|---------|----------|")
            for key, label in phase_labels:
                stat = phase_data.get(key)
                if stat:
                    if has_smaps_detail:
                        report.append(
                            f"| {label} | {stat['count']} | {phase_time_range(stat)} "
                            f"| {stat['pss_mb']:.1f} | {stat['pss_anon_mb']:.1f} "
                            f"| {stat['pss_file_mb']:.1f} | {stat['rss_mb']:.1f} "
                            f"| {stat['swap_mb']:.1f} |"
                        )
                    else:
                        report.append(
                            f"| {label} | {stat['count']} | {phase_time_range(stat)} "
                            f"| {stat['pss_mb']:.1f} |"
                        )
            
            if phase_data.get('steady_unreliable'):
                report.append("\n> ⚠ 运行期采样点 < 3，数据可能不可靠\n")
            
            if phase_data.get('peak_vs_steady'):
                report.append("\n### 7.2 峰值 vs 稳定态对比\n")
                report.append("| 指标 | 稳定态均值 | 峰值期均值 | 增量 | 增幅 |")
                report.append("|------|-----------|-----------|------|------|")
                
                steady = phase_data['steady']
                peak = phase_data['peak']
                
                has_smaps_detail = (
                    (steady.get('pss_anon_mb', 0) + steady.get('pss_file_mb', 0) + 
                     steady.get('rss_mb', 0) + steady.get('swap_mb', 0)) > 0 or
                    (peak.get('pss_anon_mb', 0) + peak.get('pss_file_mb', 0) + 
                     peak.get('rss_mb', 0) + peak.get('swap_mb', 0)) > 0
                )
                
                if has_smaps_detail:
                    metric_labels = [
                        ('pss_mb', 'PSS'),
                        ('pss_anon_mb', 'PSS_Anon'),
                        ('pss_file_mb', 'PSS_File'),
                        ('rss_mb', 'RSS'),
                        ('swap_mb', 'Swap'),
                    ]
                else:
                    metric_labels = [('pss_mb', 'PSS')]
                
                for key, label in metric_labels:
                    delta_info = phase_data['peak_vs_steady'][key]
                    report.append(
                        f"| {label} | {steady[key]:.1f} MB | {peak[key]:.1f} MB "
                        f"| {delta_info['delta']:+.1f} MB | {delta_info['pct']:+.1f}% |"
                    )
            
            if phase_data.get('post_peak_drop'):
                report.append("\n### 7.3 峰值后回落检测\n")
                report.append("| 指标 | 峰值期均值 | 峰值后均值 | 回落量 | 回落率 | 判断 |")
                report.append("|------|-----------|-----------|--------|--------|------|")
                
                peak = phase_data['peak']
                post = phase_data['post_peak']
                
                has_smaps_detail = (
                    (peak.get('pss_anon_mb', 0)) > 0 or
                    (post.get('pss_anon_mb', 0)) > 0
                )
                
                if has_smaps_detail:
                    metric_labels = [('pss_mb', 'PSS'), ('pss_anon_mb', 'PSS_Anon')]
                else:
                    metric_labels = [('pss_mb', 'PSS')]
                
                for key, label in metric_labels:
                    drop_info = phase_data['post_peak_drop'][key]
                    report.append(
                        f"| {label} | {peak[key]:.1f} MB | {post[key]:.1f} MB "
                        f"| {drop_info['delta']:+.1f} MB | {drop_info['pct']:+.1f}% "
                        f"| {drop_info['label']} |"
                    )
            
            # 生成图表
            if HAS_MATPLOTLIB and output_path:
                output_dir = os.path.dirname(output_path)
                chart_paths = self._generate_phase_charts(phase_data, output_dir)
                if chart_paths:
                    report.append("\n### 7.4 可视化图表\n")
                    for chart_name, chart_path in chart_paths.items():
                        chart_filename = os.path.basename(chart_path)
                        report.append(f"\n**{chart_name}**\n")
                        report.append(f"![{chart_name}]({chart_filename})\n")
        elif phase_data and phase_data.get('skip_phases'):
            report.append("> 采样点 < 10，跳过阶段划分，仅展示峰值 vs 整体均值。\n")
            if phase_data.get('overall') and phase_data.get('peak'):
                overall = phase_data['overall']
                peak = phase_data['peak']
                
                has_smaps_detail = (
                    (overall.get('pss_anon_mb', 0) + overall.get('rss_mb', 0) + overall.get('swap_mb', 0)) > 0 or
                    (peak.get('pss_anon_mb', 0) + peak.get('rss_mb', 0) + peak.get('swap_mb', 0)) > 0
                )
                
                if has_smaps_detail:
                    metric_labels = [
                        ('pss_mb', 'PSS'),
                        ('pss_anon_mb', 'PSS_Anon'),
                        ('rss_mb', 'RSS'),
                        ('swap_mb', 'Swap')
                    ]
                else:
                    metric_labels = [('pss_mb', 'PSS')]
                
                report.append("| 指标 | 整体均值 | 峰值 | 增量 | 增幅 |")
                report.append("|------|---------|------|------|------|")
                for key, label in metric_labels:
                    delta = peak[key] - overall[key]
                    pct = (delta / overall[key] * 100) if overall[key] > 0 else 0
                    report.append(
                        f"| {label} | {overall[key]:.1f} MB | {peak[key]:.1f} MB "
                        f"| {delta:+.1f} MB | {pct:+.1f}% |"
                    )
        else:
            report.append("- 无数据")
        
        report.append("\n---\n")
        
        # 8. Mmap 细分分析
        mmap_breakdown = self.get_mmap_breakdown()
        report.append("## 8. Mmap 细分分析\n")
        
        report.append("> ⚠️ **重要说明**：以下数据来自 trace 的 MmapEvent/MunmapEvent，统计的是**虚拟地址空间映射大小**，")
        report.append("> 而非实际物理内存占用（PSS）。对于共享内存（如字体文件、SO 库），实际 PSS 会远小于映射大小，")
        report.append("> 因为这些内存被多个进程共享。优化时应关注 PSS，而非映射大小。\n")
        
        mmap_breakdown = self.get_mmap_breakdown()
        mmap_net_mb = 0
        for item in self.get_memory_footprint_breakdown():
            if item.get('label') == 'Mmap (内存映射)':
                mmap_net_mb = item['net_mb']
                break
        report.append(f"> Mmap 净占用 {mmap_net_mb:.2f} MB（虚拟地址空间），以下按 sub_type 细分。\n")
        
        # 获取峰值时刻的 PSS 数据用于对比
        peak_pss_file_mb = self.peak_info.get('pss_file_kb', 0) / 1024.0
        peak_pss_anon_mb = self.peak_info.get('pss_anon_kb', 0) / 1024.0
        
        report.append("### 8.1 按类别汇总\n")
        
        has_smaps_detail = (peak_pss_file_mb + peak_pss_anon_mb) > 0
        
        if has_smaps_detail:
            report.append("| 类别 | 映射大小 | **净映射** | 占比 | 说明 | PSS 参考 |")
            report.append("|------|---------|-----------|------|------|---------|")
        else:
            report.append("| 类别 | 映射大小 | **净映射** | 占比 | 说明 |")
            report.append("|------|---------|-----------|------|------|")
        
        total_net_mb = sum(
            max(0, (mmap_breakdown['categories'][cat]['alloc_size'] - mmap_breakdown['categories'][cat]['free_size']) / 1024.0 / 1024.0)
            for cat in mmap_breakdown['category_order']
        )
        
        # 为特定类别添加 PSS 说明
        has_smaps_detail = (peak_pss_file_mb + peak_pss_anon_mb) > 0
        
        if has_smaps_detail:
            pss_notes = {
                '字体/资源': f'~{peak_pss_file_mb:.1f} MB (共享)',
                'SO 库映射': f'~{peak_pss_file_mb:.1f} MB (共享)',
                '应用包映射': f'~{peak_pss_file_mb:.1f} MB (部分共享)',
                '匿名映射': f'~{peak_pss_anon_mb:.1f} MB (私有)',
            }
        else:
            pss_notes = {}
        
        for cat in mmap_breakdown['category_order']:
            cat_data = mmap_breakdown['categories'][cat]
            alloc_mb = cat_data['alloc_size'] / 1024.0 / 1024.0
            free_mb = cat_data['free_size'] / 1024.0 / 1024.0
            net_mb = alloc_mb - free_mb
            pct = (abs(net_mb) / total_net_mb * 100) if total_net_mb > 0 else 0
            desc = mmap_breakdown['category_descriptions'].get(cat, '')
            
            if alloc_mb > 0 or free_mb > 0:
                if has_smaps_detail:
                    pss_note = pss_notes.get(cat, '-')
                    report.append(
                        f"| {cat} | {alloc_mb:.2f} MB "
                        f"| **{net_mb:.2f} MB** | {pct:.1f}% | {desc} | {pss_note} |"
                    )
                else:
                    report.append(
                        f"| {cat} | {alloc_mb:.2f} MB "
                        f"| **{net_mb:.2f} MB** | {pct:.1f}% | {desc} |"
                    )
        
        report.append("\n> **PSS 参考说明**：")
        report.append("> - 字体/SO 库：使用 mmap MAP_SHARED，被多个进程共享，实际 PSS 远小于映射大小")
        report.append("> - 匿名映射：通常是私有内存，PSS 接近映射大小")
        
        has_smaps_detail = (peak_pss_file_mb + peak_pss_anon_mb) > 0
        if has_smaps_detail:
            report.append("> - 峰值时刻 PSS_File: {:.1f} MB, PSS_Anon: {:.1f} MB\n".format(
                peak_pss_file_mb, peak_pss_anon_mb
            ))
        
        report.append("### 8.2 详细 sub_type（Top 15）\n")
        report.append("| sub_type | 分配次数 | 映射大小 | 释放次数 | 释放量 | **净映射** |")
        report.append("|----------|---------|---------|---------|--------|-----------|")
        
        for item in mmap_breakdown['detailed'][:15]:
            alloc_mb = item['alloc_size'] / 1024.0 / 1024.0
            free_mb = item['free_size'] / 1024.0 / 1024.0
            net_mb = item['net_size'] / 1024.0 / 1024.0
            report.append(
                f"| {item['sub_type']} | {item['alloc_count']:,} | {alloc_mb:.2f} MB "
                f"| {item['free_count']:,} | {free_mb:.2f} MB | **{net_mb:.2f} MB** |"
            )
        
        report.append("\n> **注意**：以上映射大小是虚拟地址空间预留，不代表实际物理内存占用。")
        report.append("> 对于共享内存（如 .ttf、.so 文件），实际 PSS 会按共享比例分摊到每个进程。\n")
        
        report.append("\n---\n")
        
        # 9. 内存优化建议
        report.append("## 9. 内存优化建议\n")
        report.append("基于以上分析，以下是内存优化方向：\n")
        
        report.append("### 9.1 总体优化方向\n")
        pss_anon = self.peak_info.get('pss_anon_mb', 0)
        report.append(f"- **PSS 峰值**: {self.peak_info['pss_mb']:.2f} MB，目标降低到 800 MB 以下")
        
        if pss_anon > 0:
            report.append(f"- **PSS_Anon**: {pss_anon:.2f} MB，重点关注匿名内存优化\n")
        else:
            report.append("")
        
        if attribution_breakdown:
            report.append("### 9.2 Top 3 优化目标\n")
            for i, item in enumerate(attribution_breakdown[:3], 1):
                lib = item['library'] if len(item['library']) <= 60 else '...' + item['library'][-57:]
                report.append(f"{i}. **{lib}** ({item['unreleased_mb']:.2f} MB)")
                if 'libace_compatible' in item['library']:
                    report.append("   - ArkUI 兼容层，检查 UI 组件内存泄漏")
                    report.append("   - 优化列表、图片等 UI 组件的内存使用")
                elif 'libbegetutil' in item['library']:
                    report.append("   - 系统工具库，检查是否有不必要的内存分配")
                elif 'appspawn' in item['library']:
                    report.append("   - 应用启动进程，检查启动阶段的内存分配")
                elif 'libtaskpool' in item['library']:
                    report.append("   - 任务池，检查任务对象的内存泄漏")
                elif 'libavutil' in item['library']:
                    report.append("   - FFmpeg 视频库，检查视频播放器的内存使用")
                elif 'libJDSilkTaroNativeOH' in item['library']:
                    report.append("   - Taro Native 库，检查跨语言调用的内存管理")
                elif 'libtaro_native_core' in item['library']:
                    report.append("   - Taro 核心库，检查组件内存使用")
                else:
                    report.append("   - 检查该库的内存分配和释放是否匹配")
            report.append("")
        
        if size_breakdown:
            report.append("### 9.3 分配大小优化\n")
            for item in size_breakdown:
                if item['unreleased_mb'] > 50:
                    report.append(f"- **{item['size_range']}**: {item['unreleased_mb']:.2f} MB（{item['addr_count']:,} 个）")
                    if '< 1KB' in item['size_range']:
                        report.append("  - 大量小对象，考虑使用对象池或内存池")
                    elif '1KB - 10KB' in item['size_range']:
                        report.append("  - 中等大小对象，检查是否有缓存未释放")
                    elif '100KB - 1MB' in item['size_range'] or '> 1MB' in item['size_range']:
                        report.append("  - 大对象，检查是否有大数组或大缓冲区未释放")
            report.append("")
        
        if thread_breakdown:
            report.append("### 9.4 线程优化\n")
            for item in thread_breakdown[:3]:
                report.append(f"- **{item['thread_name']}**: {item['unreleased_mb']:.2f} MB")
                if 'com.jd.hm.mall' in item['thread_name']:
                    report.append("  - 主线程，重点关注 UI 和业务逻辑的内存泄漏")
                elif 'TaskManager' in item['thread_name']:
                    report.append("  - 任务管理线程，检查任务对象的内存管理")
                elif 'ff_read' in item['thread_name']:
                    report.append("  - FFmpeg 读取线程，检查视频读取的内存使用")
            report.append("")
        
        report.append("\n---\n")
        report.append("*报告由 analyze_peak_memory.py 生成（事件模式峰值分析）*")
        
        report_text = "\n".join(report)
        
        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            if self.verbose:
                print(f"\n报告已保存到: {output_path}")
        
        return report_text
    
    def close(self):
        """关闭数据库连接并清理临时文件"""
        try:
            self.cursor.execute("DETACH DATABASE temp_db")
        except:
            pass
        self.conn.close()
        
        # 删除临时数据库文件
        temp_db_path = self.db_path + '.temp'
        try:
            import os
            if os.path.exists(temp_db_path):
                os.remove(temp_db_path)
        except:
            pass


def main():
    parser = argparse.ArgumentParser(description='峰值内存分析（事件模式）')
    parser.add_argument('--db', required=True, help='memory.db 数据库路径')
    parser.add_argument('--hidumper', required=True, help='hidumper_memory.csv 路径')
    parser.add_argument('--hidumper-detail', help='hidumper_capture.csv 路径（详细内存分类）')
    parser.add_argument('--smaps-detail', help='smaps_detail.csv 路径（SO 内存详细分析）')
    parser.add_argument('--gpumem', help='gpumem_capture.csv 路径（GPU 显存摘要）')
    parser.add_argument('--gpumem-channels', help='gpumem_channels.csv 路径（GPU 显存 channel 详情）')
    parser.add_argument('--output', help='输出报告路径')
    parser.add_argument('--peak-strategy', default='pss_max',
                       choices=['pss_max', 'anon_max', 'smoothed'],
                       help='峰值检测策略')
    parser.add_argument('--quiet', action='store_true', help='静默模式')
    parser.add_argument('--deep-dive', choices=['callchain', 'timeseries', 'fd', 'all'],
                        help='生成深度分析报告')
    parser.add_argument('--callchain-top-n', type=int, default=10,
                        help='调用链报告：分析 Top N 未释放 SO（默认 10）')
    parser.add_argument('--callchain-top-m', type=int, default=5,
                        help='调用链报告：每个 SO 展示 Top M 调用链（默认 5）')
    parser.add_argument('--callchain-max-depth', type=int, default=50,
                        help='调用链报告：每条调用链最大展示深度（默认 50）')
    parser.add_argument('--timeseries-window', type=float, default=5.0,
                        help='时间序列报告：聚合窗口大小（秒，默认 5.0）')
    
    args = parser.parse_args()
    
    try:
        analyzer = PeakMemoryAnalyzer(
            db_path=args.db,
            hidumper_path=args.hidumper,
            peak_strategy=args.peak_strategy,
            verbose=not args.quiet,
            hidumper_detail_path=args.hidumper_detail,
            smaps_detail_path=args.smaps_detail,
            gpumem_path=args.gpumem,
            gpumem_channels_path=args.gpumem_channels
        )
        
        analyzer.generate_report(output_path=args.output)
        
        if args.deep_dive and args.output:
            output_dir = os.path.dirname(args.output)
            
            if args.deep_dive in ('callchain', 'all'):
                call_chain_path = os.path.join(output_dir, 'call_chain_report.md')
                analyzer.generate_call_chain_report(
                    call_chain_path,
                    top_n=args.callchain_top_n,
                    top_m=args.callchain_top_m
                )
            
            if args.deep_dive in ('timeseries', 'all'):
                timeseries_path = os.path.join(output_dir, 'time_series_report.md')
                analyzer.generate_time_series_report(
                    timeseries_path,
                    window_sec=args.timeseries_window
                )
            
            if args.deep_dive in ('fd', 'all'):
                fd_path = os.path.join(output_dir, 'fd_report.md')
                analyzer.generate_fd_report(fd_path)
        
        if not args.quiet:
            print("\n" + "=" * 60)
            print("分析完成！")
            print("=" * 60)
        
    finally:
        analyzer.close()


if __name__ == '__main__':
    main()

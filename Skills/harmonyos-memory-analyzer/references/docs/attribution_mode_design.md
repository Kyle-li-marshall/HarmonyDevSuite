# 内存归因模式设计方案

> **版本**: v1.0  
> **创建日期**: 2026-07-01  
> **状态**: 设计完成，待实现  
> **目标脚本**: `scripts/analyze_attribution.py`（新脚本，后续整合到采集流程）

---

## 一、目标

帮助应用开发者看到**应用层面**分配了多少内存，按内存类型独立归因，避免重复统计。

### 核心原则

1. **Native Heap 和 ARKTS Heap 独立归因**：按 event_type 分开处理，不混合统计
2. **穿透到应用层**：穿透所有系统库，只保留应用 SO 和 ArkTS 包
3. **无重复归因**：每个 callchain 只归因到一个目标（离 malloc 最远的应用层）
4. **时间窗口精确**：ARKTS Heap 的 free 按地址全局匹配，带时间窗口约束

---

## 二、数据源

- **模式**: 事件模式 (statistics_interval=0)
- **数据表**: `native_hook`（详细事件）+ `native_hook_frame`（调用栈帧）+ `data_dict`（符号/库名）
- **辅助数据**: `hidumper_capture.csv`（峰值检测）+ `smaps_detail.csv`（filepage other）+ `clock_snapshot`（时间对齐）

---

## 三、内存类型与归因策略

| 内存类型 | event_type | 归因目标 | 穿透规则 | 穿透方向 |
|---------|-----------|---------|---------|---------|
| **Native Heap** | AllocEvent / FreeEvent | 应用 SO | `/system/` = 系统库 | 从 hook 向上，取最顶层应用 SO |
| **ARKTS Heap** | ARKTS_HEAP_Alloc_Event / ARKTS_HEAP_Free_Event | ArkTS 包 + 函数 | 穿透所有非 `[url:]` 帧 | 从 hook 向上，取最顶层 ArkTS 帧 |
| **ION** | ION_Alloc_Event / ION_Free_Event | 应用 SO | 同 Native Heap | 同 Native Heap |
| **GPU (VK)** | GPU_VK_Alloc_Event / GPU_VK_Free_Event | 应用 SO | 同 Native Heap | 同 Native Heap |
| **GPU (GLES)** | GPU_GLES_Alloc_Event / GPU_GLES_Free_Event | 应用 SO | 同 Native Heap | 同 Native Heap |
| **JS Heap** | JS_HEAP_Alloc_Event / JS_HEAP_Free_Event | 应用 SO | 同 Native Heap | 同 Native Heap |
| **filepage other** | — (从 smaps 分析) | 文件名 | 不穿透 | 按文件名聚合 |

---

## 四、应用库 vs 系统库判断

### 规则

| 路径特征 | 分类 | 示例 |
|---------|------|------|
| 包含 `data/storage/el1/bundle/` | **应用库** | `/proc/16786/root/data/storage/el1/bundle/libs/arm64/libapp.so` |
| 包含 `/system/` | **系统库** | `/system/lib64/platformsdk/libark_jsruntime.so` |
| `.hap` / `.hsp` 文件 | **应用包** | `/proc/16786/root/data/storage/el1/bundle/entry.hap` |
| `stub.an` / `stateMgmt.abc` | **系统库** | `/system/lib64/module/arkcompiler/stub.an` |
| 其他路径 | **系统库**（默认） | `/system/bin/appspawn` |

### 实现

```python
def _is_app_library(self, library_path: str) -> bool:
    """判断是否为应用库"""
    if 'data/storage/el1/bundle/' in library_path:
        return True
    if library_path.endswith('.hap') or library_path.endswith('.hsp'):
        return True
    return False
```

---

## 五、穿透方向

### Native Heap / ION / GPU / JS Heap

从 hook 点（depth 最大）向上走（depth 递减），取**最顶层**（depth 最小）的应用 SO。

```
depth=0: entry.hap | manageExecuteTask [url:entry|@jd-oh/base-network|...]
depth=1: stub.an                                          ← 系统，穿透
depth=2: libark_jsruntime.so                              ← 系统，穿透
depth=3: libapp_native.so (bundle/)                       ← 应用 SO ✅ 归这里
depth=4: libthirdparty.so (bundle/)                       ← 应用 SO（不取，不是最顶层）
depth=5: libc++.so (/system/)                             ← 系统，穿透
depth=6: ohos_malloc_hook_malloc                          ← hook 点
```

**归因结果**: `libapp_native.so` (depth=3)

### ARKTS Heap

从 hook 点向上走，取**最顶层**的 ArkTS 帧（包含 `[url:]` 的帧）。

```
depth=0: entry.hap | manageExecuteTask [url:entry|@jd-oh/base-network|...]  ← ✅ 归这里
depth=1: stub.an | BCStub_HandleNewobjrange
depth=2: libark_jsruntime.so | ObjectFactory::New
depth=3: ohos_malloc_hook_restrace                      ← hook 点
```

**归因结果**: `@jd-oh/base-network / manageExecuteTask` (depth=0)

### 回退策略

如果整个调用链都是系统库（没有应用 SO 或 ArkTS 帧），保留 **depth=0**（最顶层帧）作为归因目标。

---

## 六、ARKTS Heap Free 处理

### 难点

ARKTS Heap 的 alloc 和 free 使用不同的调用链：
- **alloc**: 主线程，callchain = manageExecuteTask → stub.an → libark_jsruntime → restrace hook
- **free**: GC 线程，callchain = GC_Scavenge → restrace hook（与分配者无关）

### 正确做法（三要素）

1. **alloc 按 callchain 过滤**（只看目标函数的分配）
2. **free 按地址全局匹配**（GC 线程释放，callchain 不同）
3. **free 必须在时间窗口 [alloc_ts, peak_ts] 内**（排除峰值后的释放）

### SQL 实现

```sql
-- Step 1: 获取目标 callchain 在时间窗口内的所有 ARKTS_HEAP 分配
CREATE TEMP TABLE temp_target_allocs AS
SELECT addr, start_ts AS alloc_ts, heap_size, callchain_id
FROM native_hook
WHERE event_type = 'ARKTS_HEAP_Alloc_Event'
  AND start_ts < {end_ts}
  AND callchain_id IN ({target_callchains});

-- Step 2: 获取所有 ARKTS_HEAP free 事件（全局，不限 callchain）
CREATE TEMP TABLE temp_all_frees AS
SELECT addr, start_ts AS free_ts
FROM native_hook
WHERE event_type = 'ARKTS_HEAP_Free_Event';

-- Step 3: 找出未释放的地址
CREATE TEMP TABLE temp_unreleased_arkts AS
SELECT ta.addr, ta.alloc_ts, ta.heap_size, ta.callchain_id
FROM temp_target_allocs ta
WHERE NOT EXISTS (
    SELECT 1 FROM temp_all_frees f
    WHERE f.addr = ta.addr
      AND f.free_ts > ta.alloc_ts
      AND f.free_ts < {end_ts}
);
```

### 地址复用处理

```
alloc addr=0x123 at ts=5s  by manageExecuteTask (100 bytes)
free  addr=0x123 at ts=8s  by GC
alloc addr=0x123 at ts=15s by otherFunction (200 bytes)
end_ts = 53.84s
```

- alloc at ts=5s：检查 [5s, 53.84s] 内是否有 free → 有（ts=8s）→ **已释放** ✅
- alloc at ts=15s：不在目标 callchain 集合中 → **不计入** ✅

---

## 七、时间范围

### 默认行为

从 trace 开始到 hidumper 检测到的峰值时刻。

### 可配置参数

```bash
python3 analyze_attribution.py \
    --db memory.db \
    --hidumper hidumper_capture.csv \
    --smaps-detail smaps_detail.csv \
    [--start-ts <ns>] \          # 起始时间戳（纳秒，trace boottime）
    [--end-ts <ns>] \            # 结束时间戳（纳秒，trace boottime）
    [--peak-strategy pss_max] \  # 峰值检测策略: pss_max / anon_max / smoothed
    [--top-n 20] \               # Top N 条调用链
    [--output report.md]
```

### 时间对齐

使用 `clock_snapshot` 表将 hidumper 的 realtime 时间戳转换为 trace 的 boottime 时间戳：

```
offset_ns = clock_snapshot.realtime - clock_snapshot.boottime
trace_end_ts = hidumper_peak_ms * 1000000 - offset_ns + clock_snapshot.boottime
```

---

## 八、报告结构

```markdown
# 内存归因分析报告

## 1. 总览

| 内存类型 | 总分配 | 总释放 | 未释放 | 释放率 |
|---------|--------|--------|--------|--------|
| Native Heap | 290 MB | 200 MB | 90 MB | 69% |
| ARKTS Heap | 480 MB | 350 MB | 130 MB | 73% |
| ION | 120 MB | 80 MB | 40 MB | 67% |
| GPU (VK) | 50 MB | 30 MB | 20 MB | 60% |
| GPU (GLES) | 30 MB | 25 MB | 5 MB | 83% |
| JS Heap | 20 MB | 15 MB | 5 MB | 75% |
| filepage other | 170 MB | — | 170 MB | — |
| **合计** | **1160 MB** | **700 MB** | **460 MB** | **60%** |

峰值时刻: 53.84s (PSS: 1231 MB)
时间窗口: 0s ~ 53.84s

## 2. Native Heap 归因

### 2.1 Top SO 库

| 排名 | SO 库 | 未释放 | 占比 | 分配次数 | 释放率 |
|------|-------|--------|------|---------|--------|
| 1 | libapp_native.so | 45 MB | 50% | 12000 | 65% |
| 2 | libthirdparty.so | 20 MB | 22% | 8000 | 70% |
| 3 | libvideo_decoder.so | 15 MB | 17% | 500 | 40% |

### 2.2 Top 调用链

**#1 libapp_native.so | process_data (45 MB, 12000 次, 释放率 65%)**
```
depth=0: entry.hap | onPageShow [url:entry|@jd-oh/home|...]
depth=1: stub.an | BCStub_HandleCallThis
depth=2: libark_jsruntime.so | ArkNativeFunctionCallBack
depth=3: libapp_native.so | process_data          ← 归因目标
depth=4: libthirdparty.so | encode
depth=5: libc++.so | operator new
depth=6: ohos_malloc_hook_malloc
```

## 3. ARKTS Heap 归因

### 3.1 Top 包

| 排名 | 包名 | 未释放 | 占比 | 分配次数 | 释放率 |
|------|------|--------|------|---------|--------|
| 1 | @jd-oh/base-network | 38 MB | 29% | 370000 | 70% |
| 2 | entry | 25 MB | 19% | 200000 | 65% |
| 3 | @jd-oh/jdg | 15 MB | 12% | 120000 | 75% |

### 3.2 Top 包 × 函数

| 排名 | 包名 | 函数 | 文件 | 未释放 | 占比 | 释放率 |
|------|------|------|------|--------|------|--------|
| 1 | @jd-oh/base-network | manageExecuteTask | TaskManager.ts:396 | 26 MB | 20% | 68% |
| 2 | @jd-oh/jdg | readFile | FileService.ts:120 | 14 MB | 11% | 60% |
| 3 | entry | onPageShow | HomePage.ts:45 | 10 MB | 8% | 72% |

### 3.3 Top 调用链

**#1 @jd-oh/base-network | manageExecuteTask (26 MB, 201K 次, 释放率 68%)**
```
depth=0: entry.hap | manageExecuteTask [url:entry|@jd-oh/base-network|1.3.109|TaskManager.ts:396]  ← 归因目标
depth=1: stub.an | BCStub_HandleNewobjrangeImm8Imm8V8StwCopy
depth=2: stub.an | RTStub_PushCallNewAndDispatchNative
depth=3: libace_napi.z.so | ArkNativeFunctionCallBack<true>
depth=4: libtaskpool.z.so | +0x1f52c
depth=5: libark_jsruntime.so | DeserializeValue
depth=6: libark_jsruntime.so | ObjectFactory::NewJSObject
depth=7: ohos_malloc_hook_restrace
```

## 4. ION 归因

### 4.1 Top SO 库
(同 Native Heap 格式)

### 4.2 Top 调用链
(同 Native Heap 格式)

## 5. GPU 归因

### 5.1 GPU Vulkan
(同 Native Heap 格式)

### 5.2 GPU OpenGL ES
(同 Native Heap 格式)

## 6. JS Heap 归因

### 6.1 Top SO 库
(同 Native Heap 格式)

## 7. filepage other (smaps)

| 排名 | 文件/类别 | PSS | 说明 |
|------|----------|-----|------|
| 1 | .db.map (Preferences) | 120 MB | 30+ 个 preferences 文件 |
| 2 | icudt74l.dat | 12 MB | ICU 国际化数据 |
| 3 | UnifiedResource | 12 MB | 系统统一资源 |
| 4 | 其他文件 | 26 MB | 部分 .so、.db-shm 等 |
```

---

## 九、实现计划

### Phase 1: 核心归因引擎

1. **穿透归属表构建** (`_build_attribution_table`)
   - 对每种 event_type，构建 `temp_attr_{type}` 表
   - 使用 materialized temp tables + indexes（参考 analyze_peak_memory.py 的优化经验）
   - 处理 ARKTS Heap 的 free 匹配（时间窗口 + 地址全局匹配）

2. **应用库/系统库分类** (`_is_app_library`)
   - 基于路径判断：`data/storage/el1/bundle/` = 应用库

3. **穿透逻辑** (`_penetrate_to_app_layer`)
   - 从 hook 点向上，取最顶层应用 SO / ArkTS 帧
   - 回退：全系统库时取 depth=0

### Phase 2: 报告生成

4. **总览表** (`generate_overview`)
   - 按 event_type 聚合 alloc/free/unreleased

5. **SO 库归因表** (`generate_so_attribution`)
   - 按归因 SO 聚合，排序

6. **ArkTS 包 × 函数表** (`generate_arkts_attribution`)
   - 按 (包名, 函数名, 文件路径) 聚合

7. **Top 调用链树状展示** (`generate_callchain_trees`)
   - Top N 个调用链的完整层级

8. **filepage other** (`generate_filepage_analysis`)
   - 从 smaps_detail.csv 分析

### Phase 3: 整合

9. **CLI 接口**
   - 支持 `--start-ts` / `--end-ts` / `--peak-strategy` / `--top-n`

10. **整合到采集流程**
    - 在 `memory_analyze.sh` 中自动调用

---

## 十、验证 Checklist

### 数据准确性

- [ ] Native Heap 未释放总量与 `analyze_peak_memory.py` 的 temp_unreleased 一致
- [ ] ARKTS Heap 未释放总量与 `analyze_arkts_packages.py` 的结果一致（使用正确的时间窗口方法）
- [ ] 各内存类型的 alloc/free 总量与 `get_memory_footprint_breakdown()` 一致
- [ ] filepage other 总量与 smaps_detail.csv 的 PSS 汇总一致

### 归因正确性

- [ ] 每个 callchain 只归因到一个目标（无重复归因）
- [ ] Native Heap 归因到应用 SO（不是 ArkTS 包）
- [ ] ARKTS Heap 归因到 ArkTS 包 + 函数（不是 native SO）
- [ ] 穿透方向正确：取离 malloc 最远的应用层
- [ ] 回退策略正确：全系统库时取 depth=0

### ARKTS Heap Free 处理

- [ ] free 按地址全局匹配（不限 callchain）
- [ ] 时间窗口约束：free_ts 在 [alloc_ts, end_ts] 内
- [ ] 地址复用场景正确处理

### 性能

- [ ] 完整模式运行时间 < 5 分钟（京东 60s trace，~16M events）
- [ ] 使用 materialized temp tables + indexes

---

## 十一、已知陷阱

| # | 陷阱 | 后果 | 规避 |
|---|------|------|------|
| 1 | ARKTS Heap free 按 callchain 过滤 | free=0，全部算未释放 | 按地址全局匹配 |
| 2 | 不带时间窗口过滤 | 峰值后的 free 被错误排除 | 时间窗口 [alloc_ts, peak_ts] |
| 3 | GROUP BY (addr, callchain_id) | 地址复用导致重复计算 | GROUP BY addr |
| 4 | CTE 自连接 | 超时 >600s | materialized temp tables + indexes |
| 5 | entry 误判为系统包 | 93% 调用链被丢弃 | entry 是应用包 |
| 6 | [url:] 取 module 而非 package | 72.9% 归到 entry | 始终取第二个字段 |

---

## 十二、与现有脚本的关系

| 现有脚本 | 功能 | 新脚本的关系 |
|---------|------|------------|
| `analyze_peak_memory.py` | 峰值时刻多维度分解 | 新脚本的 Native Heap 归因可复用其穿透逻辑 |
| `analyze_arkts_packages.py` | ArkTS 包聚类 | 新脚本的 ARKTS Heap 归因可复用其时间窗口方法 |
| `analyze_memory_enhanced.py` | 统计模式主报告 | 新脚本独立，后续可整合 |
| `analyze_entry_hap_instant.py` | entry.hap 5D 分析 | 新脚本的 ARKTS Heap 归因是其超集 |

**整合计划**: 新脚本实现后，作为 `memory_analyze.sh` 的标准输出之一，在 trace 采集完成后自动运行。

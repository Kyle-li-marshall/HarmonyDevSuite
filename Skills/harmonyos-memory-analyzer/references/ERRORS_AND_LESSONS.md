# 工具脚本错误与教训记录

本文档记录内存分析工具开发过程中犯过的脚本代码错误。

- 🔴 **未验证** — 仅在一个场景发现，待复现确认
- 🟡 **已复现待修** — 在多个 app 上复现，尚未修复
- 🟢 **已修复到代码** — 已归档到底部，不再占据主文档

> **定位**：本文档只记录**脚本代码层面**的 bug。分析方法论和 SQL 范式见 `analysis_paradigm.md`，应用级内存优化经验见 `expert_patterns.md`。

---

## 活跃条目

| ID | 日期 | 错误 | 影响 | 状态 |
|----|------|------|------|------|
| E013 | 2026-06-30 | deep_analysis 地址数统计口径不一致 | 地址数偏差 3-38x | 🔴 |
| E015 | 2026-06-30 | 穿透逻辑将 libnative_hook 归为非基础设施库 | 所有结果归属到 hook 库 | 🟢 |
| E016 | 2026-06-30 | 窗口分析只统计 Cat A，漏掉 Cat B/C/D | 44 MB vs 78 MB 差异无法解释 | 🟢 |
| E017 | 2026-06-30 | SQL JOIN native_hook_frame 导致数据膨胀 | Top 库数值膨胀 3-10x | 🟢 |
| E018 | 2026-06-30 | 误判所有 StackNode 创建都是泄漏 | 未区分已释放 64.5% vs 未释放 35.5% | 🟢 |
| E019 | 2026-06-30 | 误判 parseRichText 资源释放不完整 | 实际是 HarfBuzz/Skia 系统库缓存问题 | 🟢 |
| E020 | 2026-06-30 | 忽略 DisposeNode 调用次数统计 | 无法判断销毁路径是否被触发 | 🟢 |
| E021 | 2026-06-30 | Trace 文件未完全落盘就拉取 | 文件不完整，差异 84 MB | 🟢 |
| E022 | 2026-06-30 | 报告标题未明确分析范围 | 误导读者以为是完整分析 | 🟢 |
| E023 | 2026-07-02 | parse_smaps_detail_raw.py 跳过 anon_inode 映射 | 丢失 215 MB 数据 | 🟢 |
| E024 | 2026-07-02 | parse_smaps_detail_raw.py 截断含空格的 anon_inode 名称 | 丢失 33 MB PixelMap 数据 | 🟢 |
| E026 | 2026-07-09 | analyze_peak_memory.py 未 fallback hidumper_detail_path | PSS/GL 显示 0.00 MB | 🟢 |
| E027 | 2026-07-13 | analyze_peak_memory.py Section 2.5.6 未按 target_pid 过滤 vulkan image | 混入其他进程 GPU 资源，报告 458 MB（实际仅 0.38 MB） | 🟢 |
| E028 | 2026-07-13 | analyze_peak_memory.py Section 2.5.6 只检查 VK contexts，忽略 GLCL | 误报 Pool 碎片 42%（实际总体利用率 82%） | 🟢 |
| E029 | 2026-07-10 | ARKTS_HEAP_Free_Event callchain_id=-1 导致按 callchain 过滤误判 0 释放 | "0% 释放"错误结论，实际 34.6% 释放 | 🟢 |
| E030 | 2026-07-10 | 从归因报告"Top 调用链"取单条次数当作跨调用链总数 | 分配次数错误（jdg 9→7, security-tool 2→5, base_permission 2→5） | 🟢 |
| E031 | 2026-07-10 | 全 trace 分配量与峰值未释放量混用 | 占比计算错误（33.6% vs 21.3%） | 🟢 |
| E032 | 2026-07-10 | 地址匹配未处理地址复用导致误判释放 | LogUtil ConstantPool 误判 1 次释放（实际是旧对象被回收后地址复用） | 🟢 |
| E033 | 2026-07-14 | _parse_arkts_frame 正则不匹配系统 ArkTS 帧 | 系统帧（ArkUI/ETS Utils）归为 (unknown)，18 MB 无法归因 | 🟢 |
| E034 | 2026-07-14 | trace_streamer 相同调用栈不同分配大小获得不同 callchain_id | 显著调用链重复列出，需人工判断是否合并 | 🟢 |
| E035 | 2026-07-14 | GPU pool 利用率计算缺少 host_alloc/host_used | JD VK pool 利用率 35%（device only）vs 43%（device+host） | 🟢 |
| E036 | 2026-07-18 | freed_addrs 只查 FreeEvent，漏掉 ARKTS_HEAP_Free_Event | 全量分析文档未释放=总分配（0% 释放率），与峰值 23.35 MB 不符 | 🟢 |
| E037 | 2026-07-18 | 模块加载表只按 func_main_0 筛选，未加 HandleDefineclasswithbuffer 过滤 | 混入非模块加载调用链，总量从 54.75 膨胀到 77.23 MB | 🟢 |
| E038 | 2026-07-18 | 模块加载表按前 60 字符分组，截断导致同包拆分 | @jd-oh/jdg 拆成 2 组（11.72 MB），实际 6.30 MB | 🟢 |
| E039 | 2026-07-18 | 只加载 Top 100 帧数据，80% 调用链标"(无帧数据)" | 入口函数聚合不完整，80% 未释放无法归因 | 🟢 |
| E040 | 2026-07-18 | 全量分析文档合计加法错误（49.75 vs 实际 54.75） | 报告数据不一致 | 🟢 |
| E041 | 2026-07-19 | 残留法分类后用样本代表全体，误将 napi_deserialize 中间对象全部归为 Context 开销 | jdma Context 从 3.96 MB 误报为 5.11 MB（过估 29%），base-network 从 3.25 MB 误报为 1.88 MB（低估 42%） | 🟢 |
| E042 | 2026-07-31 | `int()` 无法解析浮点字符串（如 "151308.0"），导致 hidumper CSV 全部被 except 跳过 | 归因分析报告 "hidumper 数据为空"，峰值 PSS=0 | 🟢 |
| E043 | 2026-08-01 | 手动查询用"含某包帧"匹配，与报告"穿透归属（最浅 ArkTS 帧）"口径不一致 | jdg 手动查询 5.5 MB vs 报告 13.69 MB，差异 2.5x | 🔴 |
| E044 | 2026-08-04 | 优化建议基于 Top N 函数外推到全体，放大 1000 倍 | jdg 分析中用 handlePolicy(28 次/896 字节)推断 0-64B 区间 32K 地址/1.12 MB 来源，预期收益 ~1 MB 实际仅 ~1 KB | 🔴 |

### E029: ARKTS_HEAP_Free_Event callchain_id=-1 导致按 callchain 过滤误判 0 释放

**日期**: 2026-07-10 | **状态**: 🟢 已修正 | **影响**: "0% 释放"错误结论，实际 34.6% 释放

**问题**：在分析 func_main_0 的 ARKTS Heap 内存时，按 `callchain_id` 查找 `ARKTS_HEAP_Free_Event` 得到 0 条记录，得出"0% 释放率"的错误结论。

**根因**：`ARKTS_HEAP_Free_Event` 由 GC 线程触发（GC_Scavenge/MarkSweep），GC 线程不记录调用链，所有 Free 事件的 `callchain_id = -1`。分配事件的 `callchain_id` 是分配调用链（func_main_0 → HandleDefineclasswithbuffer → restrace），与释放调用链完全不重叠。按 `callchain_id` 过滤永远找不到匹配的释放事件。

**正确方法**：按**地址匹配**——检查 alloc 事件的 `addr` 是否出现在 free 事件的 `addr` 中（不限定 callchain_id）。

**数据对比**：
| 方法 | func_main_0 释放量 | 释放率 |
|------|-------------------|--------|
| callchain 过滤（错误） | 0 MB | 0% |
| 地址匹配（正确） | 28.91 MB | 34.6% |

**教训**：ARKTS Heap 的 alloc 和 free 使用不同的调用链。Alloc 在业务线程的调用链中，Free 在 GC 线程（callchain_id=-1）。**永远不能用 callchain_id 关联 ARKTS Heap 的 alloc 和 free**。必须用地址匹配。

---

### E032: 地址匹配未处理地址复用导致误判释放

**日期**: 2026-07-10 | **状态**: 🟢 已修正 | **影响**: LogUtil ConstantPool 误判 1 次释放

**问题**：在分析 LogUtil 的 9 次 ConstantPool 分配时，按地址匹配发现 addr=130203255000 出现在 Free 事件中，误判该 ConstantPool 已释放。

**根因**：ArkTS GC 回收对象后地址会被复用。该地址的完整事件：
```
trace 4.4s: Alloc 411,576 bytes (GetRawStringFromStringTable, 字符串表对象)
trace 8.1s: Free  411,576 bytes (GC 回收字符串表对象)
trace 8.1s: Alloc 488,560 bytes (NewConstantPool, ConstantPool)  ← 地址复用
```
Free 事件释放的是 **411KB 字符串表对象**（不同大小、不同函数、不同调用链），不是 **488KB ConstantPool**。简单地址匹配（`addr in free_set`）无法区分。

**正确方法**：地址匹配时需同时验证 alloc 和 free 的大小是否一致，或按时间顺序匹配 alloc-free 对（FIFO）。归因脚本（analyze_attribution.py）可能已处理此问题（其结果显示 4.21 MB 与 9 次 CP 总量一致），但 ad-hoc 查询的简单地址匹配会误判。

**教训**：ARKTS Heap 的地址会被 GC 复用，`addr in free_set` 不等于"该分配已释放"。需要确认 free 事件的大小和时序与 alloc 匹配。

---

### E033: _parse_arkts_frame 正则不匹配系统 ArkTS 帧

**日期**: 2026-07-14 | **状态**: 🟢 已修复到代码 | **影响**: 系统帧（ArkUI/ETS Utils）归为 (unknown)，18 MB 无法归因

**问题**：归因报告中 ARKTS Heap 的 `(unknown)` 类别占 18.09 MB（7.4%），无法定位到具体系统模块。

**根因**：`_parse_arkts_frame` 的正则 `\[url:([^|]+)\|([^|]+)\|([^|]*)\|([^\]]*)\]` 要求 4 个管道符分隔字段，但系统 ArkTS 帧使用文件路径格式（无管道符）：

| 类型 | 格式 | 示例 |
|------|------|------|
| 业务包 | `[url:module\|package\|version\|file:line]` | `[url:entry\|@jd-oh/base-network\|1.3.109\|src/...]` |
| 系统帧 | `[url:/usr1/hmos_for_system/.../file.js:line]` | `[url:/usr1/.../ace_engine/.../stateMgmt.js:1316]` |

系统帧没有管道符，正则永远不匹配，返回 `None` → `(unknown)`。

**影响范围**：96,539 个调用链（占总调用链 9.4%），总分配 261.69 MB，未释放 18.09 MB。主要来自：
- ArkUI (ace_engine): 75,942 调用链，260.31 MB 总分配
- ETS Utils: 4,418 调用链，0.82 MB
- 其他系统: 2,272 调用链，0.55 MB

**修复**：在 `_parse_arkts_frame` 和 `_extract_package`（analyze_attribution.py）中添加系统帧正则 `_SYS_URL_PATTERN`，从路径中提取模块名（ace_engine → ArkUI，ets_utils → ETS Utils 等）。

**教训**：ArkTS 帧有两种 `[url:]` 格式——业务包（管道符分隔）和系统帧（文件路径）。解析时必须同时处理两种格式，否则系统帧全部归为 `(unknown)`。

---

### E030: 从归因报告"Top 调用链"取单条次数当作跨调用链总数

**日期**: 2026-07-10 | **状态**: 🟢 已修正 | **影响**: 分配次数错误

**问题**：在 `arkts_func_main_0_memory_analysis.md` 中，多次从归因报告的"Top 调用链"章节取分配次数，当作该函数跨所有调用链的总次数。

**根因**：归因报告有两个章节容易混淆：
- **"Top 调用链"**：展示 Top 10 **单条**调用链，每条有自己的分配次数（如 `2 次`）
- **"Top 包×函数"**：按包+函数聚合，只显示总内存（如 `2.40 MB`），不显示次数

我错误地把"Top 调用链"中单条的次数当作"Top 包×函数"的总次数。

**错误实例**：
| 模块 | "Top 调用链"单条次数 | 实际总次数（数据库查询） | 偏差 |
|------|---------------------|------------------------|------|
| jdg BuildProfile.ts | 9 | 7 | +2 |
| security-tool BuildProfile.js | 2 | 5 | -3 |
| base_permission PermissionDialog.js | 2 | 5 | -3 |

**教训**：归因报告的"Top 调用链"次数是**单条调用链**的，不能当作跨调用链总数。**总量数据必须查数据库确认**，不能从报告章节直接取数。

---

### E031: 全 trace 分配量与峰值未释放量混用

**日期**: 2026-07-10 | **状态**: 🟢 已修正 | **影响**: 占比计算错误

**问题**：在 `arkts_func_main_0_memory_analysis.md` 中，用全 trace 的分配总量（86.22 MB）与峰值时刻的未释放量（256.57 MB）对比，得出"占 ARKTS Heap 33.6%"的错误比例。

**根因**：
- 分子：func_main_0 全 trace 分配量 = 86.22 MB（含 peak 后分配）
- 分母：ARKTS Heap 峰值未释放 = 256.57 MB（peak 前 alloc - peak 前 free）
- 两者口径不同，不能直接相除

**正确数据**（统一用峰值时刻口径）：
| 指标 | 全 trace | 峰值时刻 |
|------|---------|---------|
| func_main_0 分配 | 86.22 MB | 83.52 MB |
| func_main_0 未释放 | — | 54.60 MB |
| 占 ARKTS Heap | 33.6%（错误） | 21.3%（正确） |

**教训**：内存占比计算时，分子和分母必须用**同一口径**（同时间窗口、同统计方法）。全 trace 分配量 ≠ 峰值未释放量，两者相差 peak 后分配 + 被释放部分。

---

**日期**: 2026-06-30 | **状态**: 🔴 未验证 | **影响**: 地址数偏差 3-38x

**问题**：`arkts_memory_deep_analysis.md` 的"地址数"统计包含该函数的所有调用链的未释放地址总数（允许重复），而按最深入口函数去重统计时数值小很多。MB 值一致。

**根因**：该报告是 AI agent 直接生成的，无可复现脚本，统计口径不透明。

**待办**：将 deep_analysis 的分析逻辑固化为脚本，明确统计口径。

---

### E015: 穿透逻辑将 libnative_hook 归为非基础设施库

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 所有结果归属到 hook 库

**问题**：穿透逻辑在查找"第一个非基础设施库"时，未将 `libnative_hook.z.so` 本身标记为基础设施，导致几乎所有未释放内存都归属到 hook 库。

**症状**：
```
| # | 库名 | 未释放 (MB) |
|---|------|-----------|
| 1 | libnative_hook.z.so | 378.74 |
| 2 | (unknown) | 5.31 |
```

**根因**：`INFRA_KEYWORDS` 列表未包含 `libnative_hook`。

**修复**：
```python
INFRA_KEYWORDS = [
    'libnative_hook',  # ✅ 必须包含
    'ld-musl', 'libc++', ...
]
```

**教训**：穿透逻辑必须将 hook 库本身也标记为基础设施。验证穿透结果时，检查 Top 库名是否合理（不应出现 hook 库）。

---

### E016: 窗口分析只统计 Cat A，漏掉 Cat B/C/D

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 44 MB vs 78 MB 差异无法解释

**问题**：初始分析只统计了"窗口内分配且到 trace 结束从未释放"的地址（Cat A = 44 MB），但实际窗口 Net 是 78 MB，差异 34 MB 无法解释。

**根因**：只分析了 Cat A，漏掉了 Cat B/C/D：
- **Cat B (+25 MB)**: 窗口内分配又释放，但 alloc > free（净余）
- **Cat C (+25 MB)**: 窗口内分配，130s 之后才释放（延迟释放）
- **Cat D (-16 MB)**: 释放 70s 前分配的旧内存（减少 net）

**修复**：
```python
# 分类每个地址
for addr in window_alloc_addrs:
    has_global_free = addr in global_free_set
    has_after_free = addr in after_window_free_set
    
    if not has_global_free:
        cat_a[addr] = alloc_sum  # 从未释放
    elif has_after_free:
        cat_c[addr] = alloc_sum - window_free_sum  # 延迟释放
    else:
        cat_b[addr] = alloc_sum - window_free_sum  # 窗口净余

# Cat D: 窗口内有 free 但 alloc 在窗口外
for addr in window_free_addrs:
    if addr not in window_alloc_addrs:
        cat_d[addr] = free_sum  # 释放旧内存

# 验证
total_net = sum(cat_a) + sum(cat_b) + sum(cat_c) - sum(cat_d)
assert abs(total_net - window_net) < 0.1  # 应该吻合
```

**教训**：窗口分析必须考虑所有四类行为（A/B/C/D）。验证：Cat A + B + C - D 应该等于窗口 Net。

---

### E017: SQL JOIN native_hook_frame 导致数据膨胀

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: Top 库数值膨胀 3-10x

**问题**：在按 SO 聚合时，使用 `JOIN native_hook_frame` 导致数据膨胀。

**根因**：一个 callchain_id 对应多个 frame（depth 0, 1, 2, ...），JOIN 后每个 alloc 事件被重复计算。

**错误代码**：
```sql
SELECT lib, SUM(heap_size)
FROM native_hook nh
JOIN native_hook_frame nhf ON nh.callchain_id = nhf.callchain_id
WHERE nhf.depth = 0
GROUP BY lib
```

**修复**：
```sql
WITH depth0_lib AS (
    SELECT callchain_id, lib
    FROM native_hook_frame
    WHERE depth = 0
)
SELECT lib, SUM(heap_size)
FROM native_hook nh
JOIN depth0_lib d0 ON nh.callchain_id = d0.callchain_id
GROUP BY lib
```

**教训**：JOIN 多对多关系时，必须检查是否会膨胀。使用 `COUNT(*)` 验证 JOIN 前后的行数。优先使用 CTE 预处理。

---

### E018: 误判所有 StackNode 创建都是泄漏

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 未区分已释放 64.5% vs 未释放 35.5%

**问题**：初始分析认为所有 StackNode 创建都是泄漏，建议完全禁止创建。

**根因**：没有区分已释放和未释放的节点。

**正确分析**：
- 全量 StackNode 创建: 97,716 个地址
- 已释放: 63,000 (64.5%) ✅ 列表复用机制正常
- 未释放: 34,716 (35.5%) ⚠️ 部分泄漏

**进一步分析**：
- 64-256B 节点释放率 85.2% — 标准节点，复用正常
- 1-4KB 节点释放率 35.1% — 复杂节点，复用失败

**教训**：不要假设所有创建都是泄漏。先统计已释放 vs 未释放的比例。分析差异因素（大小、时间、callchain）。

---

### E019: 误判 parseRichText 资源释放不完整

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 实际是 HarfBuzz/Skia 系统库缓存问题

**问题**：初始分析认为 `parseRichText()` 的资源释放不完整。

**根因**：代码看起来正确（所有 Destroy 调用都有），但泄漏发生在 Skia/HarfBuzz 内部缓存。

**正确分析**：
- `OH_Drawing_DestroyTypography()` 被正确调用
- 但 HarfBuzz 的 `hb_shape_plan_create_cached2` 全局缓存不随 Typography 销毁
- Skia 的 FontCollection 缓存也不释放

**教训**：如果代码看起来正确但仍泄漏，检查系统库的已知问题。搜索 "HarfBuzz memory leak"、"Skia FontCollection cache" 等关键词。这类问题通常无法在应用层修复，只能缓解（如使用 SharedFontCollection）。

---

### E020: 忽略 DisposeNode 调用次数统计

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 无法判断销毁路径是否被触发

**问题**：初始分析只关注"DisposeNode 是否被调用"，没有统计调用次数。

**正确分析**：
- DisposeNode 出现的 callchain: 10 个
- UnregisterRenderNode 出现的 callchain: 0 个
- vs 创建 callchain: 101,012 个

**结论**：销毁路径几乎没被触发，强烈说明 RemoveRoot/Destroy 命令未实现。

**教训**：统计调用次数，而不仅仅是"是否出现"。对比创建次数和销毁次数的比例。如果比例极低（< 1%），说明销毁路径基本没走。

---

### E021: Trace 文件未完全落盘就拉取

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 文件不完整，差异 84 MB

**问题**：第一次采集 150s trace，脚本在 hiprofiler 进程退出后立即拉取文件，但文件大小仍在增长（从 2.2 GB → 3.0 GB），导致拉取的文件不完整。

**症状**：
- 设备端文件大小: 3,260,953,184 字节
- 本地文件大小: 3,176,420,268 字节
- 差异: 84 MB

**修复**：`memory_analyze.sh` 中增加文件大小稳定性检查：
```bash
# 等待文件大小稳定
while true; do
    SIZE1=$(hdc shell "stat -c %s /data/local/tmp/memory.htrace")
    sleep 2
    SIZE2=$(hdc shell "stat -c %s /data/local/tmp/memory.htrace")
    if [ "$SIZE1" = "$SIZE2" ]; then
        break
    fi
done
```

**教训**：检查设备端文件大小是否稳定（连续两次查询相同）。等待 hiprofiler 进程完全退出后再拉取。拉取后验证本地文件大小与设备端一致。

---

### E022: 报告标题未明确分析范围

**日期**: 2026-06-30 | **状态**: 🟢 已修复 | **影响**: 误导读者以为是完整分析

**问题**：初始报告标题为"内存泄漏分析报告"，但实际只分析了 Native Heap 维度，容易误导读者认为这是完整分析。

**修复**：标题明确标注分析范围：
```markdown
# 京东应用内存泄漏分析报告（Native Heap 维度）
```

并在头部说明：
```markdown
**分析范围**: 本报告仅分析 Native Heap 维度泄漏，其他维度待后续分析
```

**教训**：报告标题必须明确分析范围。列出未分析的维度及待分析状态。避免读者误以为是完整分析。

---

### E023: parse_smaps_detail_raw.py 跳过 anon_inode 映射

**日期**: 2026-07-02 | **状态**: 🟢 已修复 | **影响**: 丢失 215 MB 数据

**问题**：`parse_smaps_detail_raw.py` 的正则无法匹配 `anon_inode:dev/ashmem/xxx` 格式的映射，导致 1247 个段被完全跳过。

**症状**：
- attribution_report 的 filepage other 只有 10.99 MB
- hidumper 的 filepage_other 是 206.2 MB
- 差距 195 MB

**根因**：解析器只有两个正则：
```python
path_match = re.search(r'\s+(/\S+)$', first)      # 要求以 / 开头
anon_match = re.search(r'\[([^\]]+)\]', first)     # 要求 [xxx] 格式
```
`anon_inode:dev/ashmem/unique_stack_table` 既不以 `/` 开头，也没有 `[]`，两个正则都匹配不上。

**丢失的数据**：
| 映射 | PSS | 说明 |
|------|-----|------|
| `anon_inode:dev/ashmem/unique_stack_table` | 128 MB | ArkTS 唯一栈表 |
| `anon_inode:dev/ashmem/Create PixelMap` | 33 MB | 图片 PixelMap 缓冲 |
| `anon_inode:dev/ashmem/EXTRawData` | 12 MB | 原始数据缓冲 |
| 其他 ashmem 映射 | ~42 MB | 共享内存等 |

**修复**：新增第三个正则匹配 `anon_inode:` 格式：
```python
anon_inode_match = re.search(r'\s+(anon_inode:.+?)\s*$', first)
```

**教训**：`/proc/pid/smaps` 的映射名称有多种格式：
- 文件路径：`/system/lib64/xxx.so`
- 匿名映射：`[anon:xxx]`、`[stack]`、`[heap]`
- 设备映射：`anon_inode:dev/ashmem/xxx`
- 无名匿名映射：无任何标识

解析器必须覆盖所有格式，否则会丢失大量数据。验证方法：对比 smaps PSS 总和与 hidumper PSS，差距应 < 15%。

---

### E024: parse_smaps_detail_raw.py 截断含空格的 anon_inode 名称

**日期**: 2026-07-02 | **状态**: 🟢 已修复 | **影响**: 丢失 33 MB PixelMap 数据

**问题**：修复 E023 后，`anon_inode:dev/ashmem/Create PixelMap` 仍被截断为 `anon_inode:dev/ashmem/Create`，导致 PixelMap 数据不可见。

**根因**：正则 `\S+` 只匹配非空白字符，名称中的空格导致截断：
```python
# 错误：\S+ 在空格处截断
anon_inode_match = re.search(r'\s+(anon_inode:\S+)\s*$', first)
# 匹配结果：anon_inode:dev/ashmem/Create  ❌
```

**修复**：改用 `.+?` 匹配完整名称（包括空格）：
```python
# 正确：.+? 匹配到行尾
anon_inode_match = re.search(r'\s+(anon_inode:.+?)\s*$', first)
# 匹配结果：anon_inode:dev/ashmem/Create PixelMap  ✅
```

**影响**：修复后 PixelMap 32.6 MB 正确显示，filepage other 从 151.6 MB 增加到 184.2 MB。

**教训**：`anon_inode:` 名称可能包含空格（如 `Create PixelMap`、`RSSurfaceCapture Data`、`JDZhengHT-EN-Bold[custom font]`）。正则必须用 `.+?` 而非 `\S+`。

---

### E027: analyze_peak_memory.py Section 2.5.6 未按 target_pid 过滤 vulkan image

**日期**：2026-07-13  
**脚本**：`scripts/analyze_peak_memory.py`  
**严重程度**：🔴 高（数据严重失真）

**问题**：Section 2.5.6 "GPU 显存优化建议" 中计算 `vulkan image` 总量时，直接对 `channels_at_peak` 求和，没有按 `target_pid` 过滤，导致混入了系统中所有进程的 GPU 资源。

**表现**：
- 京东应用（PID 37380）的 vulkan image 实际只有 **0.38 MB**（2 个对象）
- 报告却显示 **458.8 MB**，混入了 render_service、sceneboard、formrenderservice 等系统进程的 GPU 资源
- 触发了错误的优化建议："Render target 过大: vulkan image 458.8 MB"

**根因**：
```python
# 错误代码（第 2274-2278 行）
if channels_at_peak:
    vulkan_image_total = sum(
        ch['channel_total']
        for ch in channels_at_peak  # ← 未过滤 target_pid
        if ch.get('channel_name', '') == 'vulkan image')
```

**修复**：
```python
# 修复后（第 2274-2283 行）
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
```

**对比**：
- Section 2.5.4 "Channel 粒度" 已正确按 `target_pid` 过滤（第 2188-2192 行）
- Section 2.5.6 遗漏了这个过滤，导致数据不一致

**教训**：
1. 同一函数中多处使用相同数据源时，必须确保过滤条件一致
2. GPU channel 数据来自 `gpumem_channels.csv`，包含系统中所有进程的 GPU 上下文，必须按 PID 过滤
3. 修复后验证：JD 应用的 vulkan image 从 458.8 MB 降至 0.38 MB，不再触发错误建议

**修复位置**：`analyze_peak_memory.py:2274-2283`

---

### E028: analyze_peak_memory.py Section 2.5.6 只检查 VK contexts，忽略 GLCL

**日期**：2026-07-13  
**脚本**：`scripts/analyze_peak_memory.py`  
**严重程度**：🔴 高（误报优化建议）

**问题**：Section 2.5.6 "GPU 显存优化建议" 中计算 Pool 碎片时，只检查 VK contexts 的 `device_used/device_alloc`，忽略了 GLCL contexts 的 `total_used/total_allocated`，导致误报。

**表现**：
- 京东应用（PID 37380）的 VK context：device_used 1.20 MB / device_alloc 2.88 MB，利用率 41.8%
- GLCL context：total_used 239.35 MB / total_allocated 291.72 MB，利用率 82.0%
- 报告只显示 "Pool 碎片: GPU pool 利用率 42%"，触发了错误的优化建议
- 实际总体利用率：(1.20 + 239.35) / (2.88 + 291.72) = **81.7%**，远高于 67% 阈值

**根因**：
```python
# 错误代码（第 2291-2327 行）
vk_contexts_all = [
    c for c in gpumem_at_peak
    if 'VK' in c.get('ctx_type', '').upper()]
# ... 只计算 VK 的 device_used/device_alloc
dev_alloc = sum(c['device_alloc'] for c in vk_contexts_all) / 1024.0 / 1024.0
dev_used = sum(c['device_used'] for c in vk_contexts_all) / 1024.0 / 1024.0
if dev_alloc > 0 and dev_used / dev_alloc < 0.67:
    suggestions.append(f"- **Pool 碎片**: GPU pool 利用率 {dev_used/dev_alloc*100:.0f}%")
```

**修复**：
```python
# 修复后（第 2291-2355 行）
# E028: 必须检查所有 GPU 后端（VK + GLCL），不能只看 VK
vk_contexts_all = [c for c in gpumem_at_peak if 'VK' in c.get('ctx_type', '').upper()]
glcl_contexts_all = [c for c in gpumem_at_peak if 'GLCL' in c.get('ctx_type', '').upper()]

# VK: device_used/device_alloc
vk_dev_alloc = sum(c['device_alloc'] for c in vk_contexts_all) / 1024.0 / 1024.0
vk_dev_used = sum(c['device_used'] for c in vk_contexts_all) / 1024.0 / 1024.0

# GLCL: total_used/total_allocated
glcl_alloc = sum(c.get('total_allocated', 0) for c in glcl_contexts_all) / 1024.0 / 1024.0
glcl_used = sum(c.get('total_used', 0) for c in glcl_contexts_all) / 1024.0 / 1024.0

total_alloc = vk_dev_alloc + glcl_alloc
total_used = vk_dev_used + glcl_used

if total_alloc > 0 and total_used / total_alloc < 0.67:
    vk_util = (vk_dev_used / vk_dev_alloc * 100) if vk_dev_alloc > 0 else 0
    glcl_util = (glcl_used / glcl_alloc * 100) if glcl_alloc > 0 else 0
    suggestions.append(
        f"- **Pool 碎片**: GPU pool 利用率 {total_used/total_alloc*100:.0f}% "
        f"(VK: {vk_util:.0f}%, GLCL: {glcl_util:.0f}%)")
```

**对比**：
- 修复前：只检查 VK，报告 42% 利用率（误报）
- 修复后：检查 VK + GLCL，报告 81.7% 利用率（正确，不触发建议）

**教训**：
1. GPU 后端有多种类型（VK、GLCL、UNKNOWN），每种使用不同的字段名
2. VK 使用 `device_used/device_alloc`，GLCL 使用 `total_used/total_allocated`
3. 计算总体利用率时必须包含所有后端，不能只看某一种
4. 修复后验证：JD 应用的总体 GPU pool 利用率从 42% 修正为 81.7%，不再触发错误建议

**修复位置**：`analyze_peak_memory.py:2291-2355`

---

### E034: trace_streamer 相同调用栈不同分配大小获得不同 callchain_id

**日期**: 2026-07-14 | **状态**: 🟢 已确认 | **影响**: 显著调用链重复列出

**问题**：在显著调用链分析中，发现 #1（cc=2346356，16 MB）和 #4（cc=2741297，6 MB）的调用栈完全一致（9 帧的 file_id 和 symbol_id 逐一对比无差异），但被列为两个独立条目。

**根因**：trace_streamer 为每次 hook 触发分配 callchain_id，不去重相同调用栈。相同调用栈但不同分配大小（4MB vs 1.5MB）获得不同 ID。这不是 bug——trace_streamer 的设计目标是忠实记录每次 hook 事件。

**验证数据**：
- cc=2346356：184 次 alloc，每次 4MB，4 个地址未释放
- cc=2741297：84 次 alloc，每次 1.5MB，4 个地址未释放
- 帧对比：`file_id` 和 `symbol_id` 在所有 depth 完全一致

**教训**：分析显著调用链时，相同调用栈但不同分配大小不应简单合并——它们可能属于不同使用场景（如高分辨率 vs 低分辨率视频缓冲）。报告应标注说明，由分析者判断是否合并。

---

### E035: GPU pool 利用率计算缺少 host_alloc/host_used

**日期**: 2026-07-14 | **状态**: 🟢 已修正 | **影响**: pool 利用率从 35% 修正为 43%

**问题**：`analyze_peak_memory.py` 的 GPU pool 利用率计算只使用 `device_alloc/device_used`，未包含 `host_alloc/host_used`，导致利用率偏低。

**修正前**（JD at peak）：
- VK device: alloc=2.4MB, used=0.8MB → 利用率 35%
- GLCL: 未计入（E028 已修正）

**修正后**：
- VK device+host: alloc=3.3MB, used=1.4MB → 利用率 43%
- GLCL: alloc=9.4MB, used=9.4MB → 利用率 100%
- 总体: alloc=12.7MB, used=10.8MB → 利用率 85%

**修正**：在 `analyze_peak_memory.py` 中添加 `vk_host_alloc`/`vk_host_used` 到 `total_alloc`/`total_used` 计算。

**教训**：GPU 内存 pool 包含 device（GPU 显存）和 host（CPU 可访问）两部分，利用率计算必须同时包含两者。

---

1. **数据一致性**：不同报告中的相同指标应该一致。不一致时排查：SQL 逻辑 → 筛选条件 → 部分释放 → 直接 SQL 验证
2. **内存释放不是二元的**：净未释放量 = alloc - free，优先使用 `temp_unreleased` 预计算表
3. **验证所有事件类型**：先用 `SELECT DISTINCT event_type FROM native_hook` 检查，不要假设只有 AllocEvent
4. **数据库表关系**：遇到 `xxx_id` 字段，先检查是否关联到其他表的 `id` 字段，不要推断
5. **SQL 性能**：CTE 不物化 → 用 materialized temp tables + indexes。先优化单条查询，再考虑分段
6. **单位转换**：hidumper 通常 KB（`/ 1024.0`），trace 通常 bytes（`/ 1024.0 / 1024.0`）
7. **ArkTS 包名**：`[url:module|package|...]` 中始终取第二个字段（package），module 几乎都是 entry
8. **entry 不是系统包**：只有 `@ohos/*` 是系统包
9. **报告间对齐过滤条件**：峰值时间戳、事件类型、调用链范围要一致
10. **smaps 映射名称格式多样**：文件路径（`/xxx.so`）、匿名（`[anon:xxx]`）、设备（`anon_inode:dev/ashmem/xxx`）、无名匿名。解析器必须覆盖所有格式
11. **正则匹配注意空格**：`anon_inode:` 名称可能包含空格（如 `Create PixelMap`），用 `.+?` 而非 `\S+`
13. **GPU pool 包含 device+host**：利用率计算必须同时包含 `device_alloc/device_used` 和 `host_alloc/host_used`，否则利用率偏低
14. **trace_streamer 不去重调用栈**：相同调用栈但不同分配大小获得不同 callchain_id，分析显著调用链时需注意区分使用场景
15. **FFmpeg worker 线程调用栈极短**：`av_malloc` 在 FFmpeg 内部工作线程中直接调用，无应用层帧（仅 4 帧），穿透归属回退到 depth=0

---

## 已归档（🟢 已修复到代码）

以下条目已修复到代码中，不再需要关注。保留索引供追溯。

| ID | 日期 | 一句话 | 修复位置 |
|----|------|--------|---------|
| E001 | 2026-06-12 | NOT IN 遗漏部分释放地址 | analyze_peak_memory.py |
| E002 | 2026-06-12 | 遗漏 ARKTS/ION/GPU 等事件类型 | analyze_peak_memory.py |
| E003 | 2026-06-12 | hidumper 字段名 pss_file_mb → pss_file_kb | analyze_peak_memory.py |
| E004 | 2026-06-12 | MmapEvent 条件判断遗漏 | analyze_peak_memory.py |
| E005 | 2026-06-12 | file_id 应直接 JOIN data_dict，不要推断 | analyze_peak_memory.py |
| E006 | 2026-06-12 | GROUP BY (addr, callchain_id) → GROUP BY addr | analyze_peak_memory.py |
| E007 | 2026-06-12 | 归属逻辑不统一（穿透 vs 不穿透） | analyze_peak_memory.py |
| E008 | 2026-06-12 | libuv/libffrt 未加入 INFRA_LIBS | analyze_peak_memory.py |
| E009 | 2026-06-30 | ArkTS 包名取错字段（module vs package） | analyze_arkts_packages.py |
| E010 | 2026-06-30 | entry 误判为系统包 | analyze_arkts_packages.py |
| E011 | 2026-06-30 | CTE 自连接超时 → materialized temp tables | analyze_arkts_packages.py |
| E012 | 2026-06-30 | 分段聚类仍超时（应先优化查询） | analyze_arkts_packages.py |
| E014 | 2026-06-30 | 未使用峰值时间戳过滤 | analyze_arkts_packages.py |
| E026 | 2026-07-09 | hidumper_detail_path 未 fallback 到 hidumper_path | analyze_peak_memory.py |
| E027 | 2026-07-13 | Section 2.5.6 vulkan image 未按 target_pid 过滤 | analyze_peak_memory.py |

> 归档日期: 2026-07-13

---

*最后更新: 2026-07-14*
*活跃条目: 3 | 已归档: 19*

### E036: freed_addrs 只查 FreeEvent，漏掉 ARKTS_HEAP_Free_Event

**日期**: 2026-07-18 | **状态**: 🟢 已修正 | **影响**: 全量分析文档未释放=总分配（0% 释放率），与峰值 23.35 MB 不符

**问题**：在生成 base-network/biometric/jdg 全量分析文档时，计算未释放量使用 Method B（地址匹配），但 freed_addrs 集合只查询了 `event_type = 'FreeEvent'`，漏掉了 `ARKTS_HEAP_Free_Event`。

**根因**：ARKTS Heap 的释放事件类型是 `ARKTS_HEAP_Free_Event`（由 GC 线程触发），不是 `FreeEvent`（Native Heap 的释放）。两者是不同的事件类型。

**正确方法**：`SELECT DISTINCT addr FROM native_hook WHERE event_type IN ('FreeEvent', 'ARKTS_HEAP_Free_Event')`。

**教训**：在计算未释放量时，必须同时包含 Native Heap 和 ARKTS Heap 两种释放事件类型。

---

### E037: 模块加载表未加 HandleDefineclasswithbuffer 过滤

**日期**: 2026-07-18 | **状态**: 🟢 已修正 | **影响**: 混入非模块加载调用链，总量从 54.75 膨胀到 77.23 MB

**问题**：4.4 模块加载 Top 15 表格只按 `func_main_0` 筛选调用链，未检查是否经过 `HandleDefineclasswithbuffer`（模块加载路径）。结果混入了有 func_main_0 但不走模块加载路径的调用链（如系统 stateMgmt.abc），导致总量膨胀。

**根因**：`func_main_0` 是模块顶层初始化函数，但不是所有 func_main_0 调用都走 `HandleDefineclasswithbuffer`（ConstantPool 分配）。系统 ArkTS 帧（stateMgmt.abc）的 func_main_0 走不同路径。

**正确方法**：筛选条件必须同时包含 `func_main_0` AND `HandleDefineclasswithbuffer`，验证调用链确实是模块加载路径。

**教训**：func_main_0 是必要条件但非充分条件——只有经过 HandleDefineclasswithbuffer 的才是真正的模块加载（ConstantPool 分配）。

---

### E038: 模块加载表按前 60 字符分组导致同包拆分

**日期**: 2026-07-18 | **状态**: 🟢 已修正 | **影响**: @jd-oh/jdg 拆成 2 组（11.72 MB），实际 6.30 MB

**问题**：模块加载表按 `SUBSTR(fm0_frame, 1, 60)` 分组，60 字符截断导致同一包的不同 func_main_0 帧被拆分成多个组。

**根因**：func_main_0 帧格式为 `func_main_0:[url:module|package|version|file:line:col]`，同一包的不同文件（如 BuildProfile.ts vs src/main/ets/...）在第 60 字符处可能不同，导致拆分。

**正确方法**：从 `[url:]` 格式中提取实际包名（第二个 `|` 后的字段）作为分组键。

**教训**：不要用字符截断作为分组键——应从结构化数据中提取实际字段。

---

### E039: 只加载 Top 100 帧数据，80% 调用链标"(无帧数据)"

**日期**: 2026-07-18 | **状态**: 🟢 已修正 | **影响**: 入口函数聚合不完整，80% 未释放无法归因

**问题**：全量分析文档只加载了 Top 100 调用链的帧数据，其余 68K+ 调用链标为"(无帧数据)"，导致入口函数聚合表中 80% 的未释放量无法归因。

**根因**：偷懒——认为"Top 100 之外的调用链太小，无法分析"，实际上加载全部帧数据只需要批量查询（2000 条/批，约 3 分钟）。

**正确方法**：对所有有未释放的调用链批量加载帧数据，提取入口函数。68K 调用链可在 3 分钟内完成。

**教训**：不要以"数据太小"为借口跳过分析——先加载全部数据，再根据分布决定展示策略。

---

### E040: 全量分析文档合计加法错误

**日期**: 2026-07-18 | **状态**: 🟢 已修正 | **影响**: 报告数据不一致（49.75 vs 实际 54.75）

**问题**：模块加载 Top 15 表格的合计写为 49.75 MB，实际求和为 54.75 MB。

**根因**：手动加法计算错误。

**正确方法**：使用 Python `sum()` 或 SQL `SUM()` 自动计算合计，不手动加。

**教训**：表格合计必须用脚本计算，不手动加——手算容易出错且难以发现。

---

### E041: 残留法分类后用样本代表全体，误将 napi_deserialize 中间对象全部归为 Context 开销

**日期**: 2026-07-19 | **状态**: 🟢 已修正 | **影响**: jdma Context 从 3.96 MB 误报为 5.11 MB（过估 29%），base-network 从 3.25 MB 误报为 1.88 MB（低估 42%）

**问题**：分析 jdma 的 ARKTS Heap 时，用残留法定义了"napi_deserialize 其他"分类——即所有含 `napi_deserialize` 的调用链，减去 ConstantPool、napi_set_named_property、CopyArray、CopyObj 后的剩余。该分类有 53,727 个地址 / 4.02 MB。然后检查 Top 3 样本调用栈，发现都含 `napi_create_function`，就**假设全部 53,727 个地址都是 `napi_create_function`**，得出 Context 深拷贝 = 1.09 + 4.02 = 5.11 MB。

实际用精确查询（直接搜索 `napi_create_function` 或 `napi_define_properties`）只找到 34,816 个地址 / 2.87 MB。差额 1.15 MB（18,911 个地址）是 napi_deserialize 过程中的其他中间对象（JS 引擎环境记录、作用域链、参数对象等），不是 Context 绑定。

同时 base-network 的 Context 开销之前用库级归属（libapp_context_utils.z.so）只查到 1.88 MB，漏掉了 `napi_create_function`（在 libark_jsruntime.so 中），实际 3.25 MB。

**根因**：
1. 残留法（排除法）分类后，用少量样本代表全体——样本不具代表性
2. 库级归属（file_id → library）无法区分同一库内的不同操作（libark_jsruntime.so 同时包含 napi_create_function 和字节码解释器）

**正确方法**：
1. 对每个分类用**正向查询**（直接搜索特定函数名），不用残留法
2. 跨模块对比必须用**相同查询方法**，不能一个用库级归属、另一个用调用链级查询
3. 样本调用栈只能用于理解机制，不能用于量化统计

**教训**：残留法的"其他"分类是异质的，不能从样本推断全部。要量化某个操作的开销，必须直接查询该操作的函数名，而不是用排除法定义剩余后用样本代表。

### E042: int() 无法解析浮点字符串导致 hidumper CSV 全部被跳过

**日期**: 2026-07-31 | **状态**: 🟢 已修正 | **影响**: 归因分析报告 "hidumper 数据为空"，峰值 PSS=0，报告无法生成

**问题**：`analyze_attribution.py:204` 使用 `int(pss_val)` 解析 hidumper CSV 中的 `pss_total` 列。当 CSV 值为浮点字符串（如 `"151308.0"`）时，`int("151308.0")` 抛出 `ValueError: invalid literal for int() with base 10: '151308.0'`。`except (ValueError, KeyError): continue` 静默跳过所有行，导致 `hidumper_data` 为空，后续 `_detect_peak()` 抛出 `ValueError("hidumper 数据为空")`。

**根因**：Python 的 `int()` 不接受浮点字符串。CSV 由 `csv.writer` 写入时，Python float 会输出为 `"151308.0"` 格式（带 `.0`）。`int("151308")` 正常，但 `int("151308.0")` 报错。

**影响范围**：4 个脚本存在相同 bug：
- `analyze_attribution.py`：11 处 `int()` → `int(float())`
- `analyze_peak_memory.py`：20 处
- `analyze_hidumper_only.py`：20 处
- `analyze_data_mode.py`：10 处

**修复**：所有 `int(row.get(...))` 改为 `int(float(row.get(...)))`。`float()` 先解析浮点字符串为 float，再 `int()` 转为整数。

### E043: 手动查询口径与报告穿透归属口径不一致

**日期**: 2026-08-01 | **状态**: 🔴 未验证 | **影响**: jdg 手动查询 5.5 MB vs 报告 13.69 MB，差异 2.5x

**问题**：手动查询 jdg 未释放内存时，用"调用链含 jdg 帧（任意 depth）"匹配。但报告用穿透归属口径——jdg 是最浅 `[url:` 帧（MIN depth）时才归因到 jdg。

**错误示例**：
- cc=874906（3.50 MB）：含 jdg 帧 d47，但 d10 有更浅的 `manageExecuteTask@base-network` → 报告归因到 base-network，手动查询错误计入 jdg
- cc=676374（0.50 MB）：含 jdg 帧 d9，但 d0 有更浅的 `onWindowStageCreate@entry` → 报告归因到 entry，手动查询错误计入 jdg

**正确方法**：手动查询某个包的未释放内存时，必须用穿透归属口径——该包的 `[url:` 帧是调用链中 depth 最小的 `[url:` 帧。SQL 范式：
```sql
-- 1. 找所有含 [url: 的帧
-- 2. 对每个 callchain 取 MIN(depth)
-- 3. 最浅帧含目标包名 → 归因到该包
```

**教训**：手动查询归因数据时，必须与报告的归因逻辑（`_build_arkts_attribution`）保持一致。不能简单用"含某包帧"匹配，这会包含归因到其他包的调用链，导致口径不一致。

**教训**：CSV 解析时不能用 `int()` 直接解析字符串值——CSV 值可能是浮点字符串（`"123.0"`）、空字符串（`""`）、或 None。应始终用 `int(float(value))` 或 `float(value)` 解析。

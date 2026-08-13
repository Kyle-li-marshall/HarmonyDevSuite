# 鸿蒙 Native Memory 分析范式

本文档定义了鸿蒙内存 trace 分析的标准流程和方法论。后续分析应遵循此范式执行。

---

## 一、抓取阶段

### 1.1 配置文件选择

```
configs/
├── hiprofiler_nativehook_0100.txt  # 基础配置
└── hiprofiler_nativehook_0200.txt  # 增强配置（推荐）
```

**增强配置特性（0200）：**
- `js_stack_report: true` - JS 调用栈报告
- `async_stack_enable: true` - 异步栈追踪
- `memtrace_enable: true` - 内存追踪
- `resource_trace_enable: true` - 资源追踪

### 1.2 执行抓取

```bash
hiprofiler_cmd -c configs/hiprofiler_nativehook_0200.txt -o output/nativehook_<时间戳>/
```

### 1.3 输出归档结构

```
output/nativehook_20260331_135150/
├── memory.htrace      # 原始 trace 文件
├── memory.db          # 解析后的数据库
├── memory.db.ohos.ts  # trace_streamer 元数据
├── metadata.json      # 抓取元数据
├── analysis_report.md # 基础分析报告
├── symbolized_report.md     # 符号化报告
├── full_symbolized_report.md # 完整符号化报告
└── app_library_analysis.md  # 应用自有库详细分析
```

---

## 二、解析阶段

### 2.1 trace_streamer 解析

```bash
trace_streamer -e memory.htrace -o memory.db
```

### 2.2 数据库核心表

| 表名 | 说明 | 关键字段 |
|-----|------|---------|
| `native_hook_statistic` | 内存分配统计 | callchain_id, apply_size, apply_count |
| `native_hook_frame` | 调用栈帧 | callchain_id, depth, vaddr, file_id |
| `data_dict` | 字符串字典 | id, data (库名、符号名) |
| `symbols` | 符号表 | id, funcname, addr |
| `data_type` | 内存类型 | id, typeId, desc |

---

## 三、分析阶段

### 3.1 分析脚本调用

```bash
# 基础分析
python3 scripts/analyze_memory_enhanced.py memory.db

# 符号化分析（需提供带符号表的SO）
python3 scripts/analyze_memory_enhanced.py memory.db \
    --so-dir /path/to/symbolized_so \
    --llvm-symbolizer /path/to/llvm-symbolizer \
    --output full_symbolized_report.md
```

### 3.2 系统 SO vs 应用 SO 区分

**判断规则：**
- 系统 SO: 路径以 `/system/`, `/vendor/`开头
- 应用 SO: 其他路径（如 `/proc/xxx/`, `/data/storage/`）

**报告标记：**
- 系统 SO: 无特殊标记
- 应用 SO: 使用 `⚠️` 标记，需要重点关注

---

## 四、符号化流程

### 4.1 原理

```
原始数据: libxxx.so+0x172338
    ↓ llvm-symbolizer -e libxxx.so -f 0x172338
符号化结果: Silk::TNConcurrentTaskQueue::SubThreadLoopAction()
            @ /src/silk/queue.cpp:245
```

### 4.2 符号文件来源

- 编译输出目录的 `unstripped/` 或 `lib64/` 子目录
- HarmonyOS SDK: `/path/to/sdk/openharmony/native/llvm/bin/llvm-symbolizer`

### 4.3 符号化覆盖率统计

报告中应包含符号化覆盖率：
- 高 (>80%): 主要函数已符号化
- 低 (<20%): 需要补充符号文件

---

## 五、关键 SQL 查询范式

### 5.1 最大分配查询

```sql
SELECT callchain_id, apply_size, apply_count, release_size
FROM native_hook_statistic
ORDER BY apply_size DESC
LIMIT 10;
```

### 5.2 调用栈查询

```sql
SELECT nhf.depth, nhf.vaddr, s.funcname, dd.data as file_name
FROM native_hook_frame nhf
LEFT JOIN symbols s ON nhf.symbol_id = s.id
LEFT JOIN data_dict dd ON nhf.file_id = dd.id
WHERE nhf.callchain_id = <callchain_id>
ORDER BY nhf.depth;
```

### 5.3 应用库分配查询

```sql
SELECT nhs.callchain_id, SUM(nhs.apply_size) as total
FROM native_hook_statistic nhs
JOIN native_hook_frame nhf ON nhs.callchain_id = nhf.callchain_id
JOIN data_dict dd ON nhf.file_id = dd.id
WHERE dd.data LIKE '%libkmp.so%'  -- 替换为目标库名
GROUP BY nhs.callchain_id
ORDER BY total DESC;
```

### 5.4 库内存汇总

```sql
SELECT dd.data as library, SUM(apply_size) as total_apply
FROM native_hook_statistic nhs
JOIN native_hook_frame nhf ON nhs.callchain_id = nhf.callchain_id AND nhf.depth = 0
JOIN data_dict dd ON nhf.file_id = dd.id
GROUP BY dd.id
ORDER BY total_apply DESC;
```

### 5.5 待符号化库识别

```sql
SELECT
    dd.data as library_offset,
    COUNT(*) as offset_count,
    SUM(nhs.apply_size) as affected_memory
FROM native_hook_frame nhf
JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
JOIN data_dict dd ON nhf.vaddr LIKE dd.data || '+0x%'
WHERE nhf.vaddr IS NOT NULL AND nhf.vaddr LIKE '%+0x%'
GROUP BY dd.data;
```

---

## 六、报告结构规范

### 6.1 必要章节

```
# 内存分析报告

## 1. 数据概况
- 统计记录数
- 总申请次数/申请量
- 总释放次数/释放量
- 净增量

## 2. 内存类型分布
| 类型 | 数量 | 大小 |

## 3. SO 库内存占用排行
| SO 库 | 分配点数 | 申请量 | 净增量 | 类型 |

## 4. 非 系统 SO（应用自有库）⚠️
| SO 库 | 分配点数 | 申请量 | 净增量 |

## 5. 调用来源分析

## 6. 内存热点函数 Top 10

## 7. 最大分配调用栈 Top 3

## 8. 待符号化库清单
| 库名 | 偏移地址数量 | 影响内存量 | 优先级 | 类型 |
```

### 6.2 应用自有库分析（可选补充）

```
## 应用自有库内存分配详细分析

### 调用链分析
- 最大分配调用链详情
- 符号化后的函数名列表
- 调用路径分析

### 关键发现
- 内存分配热点
- 调用栈特征
```

---

## 七、完整工作流命令

```bash
# === 抓取阶段 ===
# 1. 检查设备连接
hdc list targets

# 2. 执行抓取
hiprofiler_cmd -c configs/hiprofiler_nativehook_0200.txt

# === 解析阶段 ===
# 3. 解析 trace
trace_streamer -e output/nativehook_xxx/memory.htrace -o output/nativehook_xxx/memory.db

# === 分析阶段 ===
# 4. 基础分析
python3 scripts/analyze_memory_enhanced.py output/nativehook_xxx/memory.db

# 5. 符号化分析（如有符号文件）
python3 scripts/analyze_memory_enhanced.py output/nativehook_xxx/memory.db \
    --so-dir /path/to/symbols \
    --output output/nativehook_xxx/full_symbolized_report.md

# === 补充分析（可选）===
# 6. ArkWeb 模块分析（当 ArkWeb 内存占用较大时）
# 判断标准：hidumper 中 GL > 50MB 或 arkweb_pa_heap > 20MB
# 参考文档：references/arkweb_analysis_experience.md
# 分析内容：
#   - 识别 ArkWeb 实例数量（通过 GPU 线程区分）
#   - 分析 GPU GL 分配模式（累计分配 vs 峰值持有）
#   - 分析 partition_alloc 使用情况
#   - 对比轻量/重度场景差异

# 7. 收集缺失的符号文件
python3 scripts/collect_so_files.py --db output/nativehook_xxx/memory.db

# 8. 上传符号文件到设备
hdc file send libxxx.so /data/local/tmp/so/
```

---

## 八、典型问题诊断路径

```
用户报告内存问题
        ↓
    抓取 trace
        ↓
    解析生成 db
        ↓
    运行基础分析
        ↓
   ┌────┴────┬────────┐
   ↓         ↓        ↓
系统SO占用   应用SO占用  ArkWeb占用
(不可优化)   (可优化重点) (GL>50MB时)
              ↓          ↓
         符号化定位    ArkWeb模块分析
         具体函数     (实例识别/GPU/PA)
              ↓          ↓
         源码优化      页面优化/延迟加载
         减少分配      减少实例/纹理优化
```

---

## 九、专家经验

> 本章节积累分析实践中的经验总结，供后续分析参考。

### 9.1 常见内存问题特征

| 触发条件 | 问题说明 | 优化建议 |
|---------|---------|---------|
| 调用栈中出现 `OnSurfaceCreated` 或 `OnSurfaceDestroyed` 且内存占用高 | Surface 相关内存未及时回收 | 使用 `OH_NativeXComponent_RegisterSurfaceHideCallback` 回收 |
| `napi::getPreference` 调用超过 5 次 | Preference 实例占用内存 | 用完释放或合并减少实例数 |
| （待补充） | | |

### 9.2 报告解读指南

#### 9.2.1 重点关注指标

| 指标 | 正常范围 | 异常信号 |
|-----|---------|---------|
| 净增量/总申请量 | < 30% | > 50% 可能存在泄漏 |
| 单次最大分配 | < 100MB | > 500MB 需关注 |
| 应用 SO 占比 | < 20% | > 50% 优化空间大 |
| 释放率 | > 70% | < 50% 可能泄漏 |

#### 9.2.2 系统 SO vs 应用 SO 判断

| SO 类型 | 路径特征 | 优化策略 |
|--------|---------|---------|
| 系统 SO | `/system/*`, `/vendor/*` | 通常不可优化，可反馈系统团队 |
| 应用 SO | `/proc/*/`, `/data/storage/` | 重点优化对象 |
| 框架 SO | Taro、RN 等 | 检查框架配置和用法 |



## 十、ArkTS 内存分析方法论

> 本章节记录 ArkTS 堆内存分析的方法论、数据格式和踩坑经验。

### 10.1 ArkTS 符号格式

ArkTS 调用栈帧的符号数据存储在 `data_dict` 表中，格式为：

```
函数名:[url:module|package|version|file:line:col]
```

**字段说明**:

| 字段 | 含义 | 示例 | 注意事项 |
|------|------|------|---------|
| 函数名 | ArkTS 函数名 | `manageExecuteTask` | 可能是 `func_main_0`（模块入口）、`anonymous`（匿名函数） |
| module | 编译后的模块名 | `entry` | **几乎所有业务代码都是 `entry`**，不能用作包名 |
| package | 实际的包名 | `@jd-oh/base-network` | **这才是真正的包归属** |
| version | 包版本 | `1.3.109` | |
| file | 源文件路径 | `src/main/ets/concurrent/TaskManager/TaskManager.ts` | |
| line | 行号 | `396` | |
| col | 列号 | `1` | |

**正则提取**:
```python
import re

# 完整匹配（7 个捕获组）
TS_PATTERN = re.compile(
    r'([^:]+):\[url:([^:|]+)\|([^|]+)\|([^:|]+)\|([^|\]]*):(\d+):(\d+)\]$'
)
# Group 1: 函数名, Group 2: module, Group 3: package, Group 4: version, Group 5: file, Group 6: line, Group 7: col

# 简化匹配（只提取 package）
match = re.search(r'\[url:([^|]+)\|([^|]+)\|', symbol_data)
if match:
    package = match.group(2)  # ✅ 始终用 group(2) 作为包名
```

**⚠️ 关键规则**: 提取包名时**始终使用 package 字段**（第二个 `|` 分隔的字段），不要使用 module 字段。`module` 字段在编译后几乎总是 `entry`，无法区分不同业务包。

### 10.2 ArkTS 包聚类分析

**目标**: 将每条调用链的内存分配归因到最顶层的 ArkTS 业务包。

**规则**:
1. 从 depth 0 开始往下扫描
2. 找到最顶层的 `[url:...]` 帧（depth 最小的）
3. 提取 package 字段作为包名
4. `@ohos/*` 是系统包：如果是最顶层的就单独统计，如果被其他包调用就归到调用方
5. `entry` 不是系统包，是应用入口模块
6. 纯系统栈（无 `[url:]` 帧）忽略不计

**脚本**: `scripts/analyze_arkts_packages.py`

**两种归因维度对比**:

| 维度 | 脚本/报告 | 方法 | 特点 |
|------|----------|------|------|
| 包维度（最顶层） | `analyze_arkts_packages.py` | 取最顶层 `[url:]` 帧的 package | 不重复计算，适合看包级占比 |
| 函数维度（最深入口） | `arkts_memory_deep_analysis.md` | 取最深的 ArkTS 入口函数 | 有重叠，适合看函数级细节 |

### 10.3 ARKTS_HEAP 峰值未释放统计（重要）

#### 核心难点

ARKTS_HEAP 的 alloc 和 free 使用**不同的调用链**：

```
分配（主线程）:  addr=0x123, ts=10s, callchain=A (manageExecuteTask)
释放（GC 线程）: addr=0x123, ts=30s, callchain=B (GC_Scavenge)
```

GC 线程回收对象时，调用栈是 GC 内部的 scavenger/mark-sweep 路径，跟原始分配者毫无关系。所以**按 callchain_id 过滤永远看不到 ARKTS_HEAP 的 free 事件**。

#### 正确做法

三个要素：
1. **alloc 按 callchain 过滤**（只看目标函数的分配）
2. **free 按地址全局匹配**（GC 线程释放，callchain 不同）
3. **free 必须在时间窗口 [alloc_ts, peak_ts] 内**（排除峰值后的释放）

```sql
-- Step 1: 获取峰值时间戳
-- 从 hidumper/smaps 数据或 clock_snapshot 对齐得到
-- peak_ts = trace_min_ts + (hidumper_peak_sec * 1e9)

-- Step 2: 获取目标 callchain 在峰值前的所有 ARKTS_HEAP 分配
CREATE TEMP TABLE temp_target_allocs AS
SELECT addr, start_ts AS alloc_ts, heap_size, callchain_id
FROM native_hook
WHERE event_type = 'ARKTS_HEAP_Alloc_Event'
  AND start_ts < {peak_ts}
  AND callchain_id IN (
      SELECT DISTINCT callchain_id FROM native_hook_frame
      WHERE symbol_id IN ({target_symbol_ids})
  );

CREATE INDEX idx_ta_addr ON temp_target_allocs(addr);

-- Step 3: 获取所有 ARKTS_HEAP free 事件（全局，不限 callchain）
CREATE TEMP TABLE temp_all_frees AS
SELECT DISTINCT addr, start_ts AS free_ts
FROM native_hook
WHERE event_type = 'ARKTS_HEAP_Free_Event';

CREATE INDEX idx_af_addr_ts ON temp_all_frees(addr, free_ts);

-- Step 4: 找出未释放的地址
-- 对每个 alloc，检查是否存在 [alloc_ts, peak_ts] 区间内的 free
CREATE TEMP TABLE temp_unreleased_arkts AS
SELECT ta.addr, ta.alloc_ts, ta.heap_size, ta.callchain_id
FROM temp_target_allocs ta
WHERE NOT EXISTS (
    SELECT 1 FROM temp_all_frees f
    WHERE f.addr = ta.addr
      AND f.free_ts > ta.alloc_ts    -- free 必须在 alloc 之后
      AND f.free_ts < {peak_ts}       -- free 必须在峰值之前
);
```

#### 常见错误

| 错误做法 | 问题 | 后果 |
|---------|------|------|
| 按 callchain_id 过滤 free | GC 线程的 callchain 不匹配 | free 永远为 0，全部算未释放 |
| 只按地址匹配，不检查时间窗口 | 峰值后的 free 也被算入 | 低估未释放量 |
| 直接 SUM(alloc) 不减 free | 忽略了 GC 回收 | 严重高估 |

#### 地址复用场景

```
alloc addr=0x123 at ts=5s  by manageExecuteTask (100 bytes)
free  addr=0x123 at ts=8s  by GC
alloc addr=0x123 at ts=15s by otherFunction (200 bytes)
peak_ts = 53.84s
```

正确做法的处理：
- alloc at ts=5s：检查 [5s, 53.84s] 内是否有 free → 有（ts=8s）→ **已释放** ✅
- alloc at ts=15s：不在目标 callchain 集合中 → **不计入** ✅

#### 注意事项

- 不带时间戳过滤会统计整个 trace 期间的所有未释放分配，数值会偏大
- ARKTS_HEAP 的 free 事件 callchain 是 GC 线程的，与分配者无关，必须按地址匹配
- 同一地址可能被多次分配和释放，必须用时间窗口精确匹配

### 10.4 SQL 性能优化经验

**问题**: 对 373K 调用链做 ArkTS 帧提取时，CTE 自连接导致 SQLite 超时（>600s）。

**根因**: CTE 在 SQLite 中不会被物化，每次引用都重新计算。373K 调用链 × 100 万帧的自连接代价极高。

**解决方案**: 用 materialized temp tables + indexes 替代 CTE：

```python
# ❌ 慢: CTE 自连接（>600s 超时）
cursor.execute("""
    CREATE TEMP TABLE temp_callchain_top_pkg AS
    WITH arkts_frames AS (
        SELECT nhf.callchain_id, nhf.depth, dd_sym.data
        FROM native_hook_frame nhf
        JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
        WHERE dd_sym.data LIKE '%[url:%'
          AND nhf.callchain_id IN (SELECT DISTINCT callchain_id FROM temp_unreleased_arkts)
    ),
    min_depth AS (
        SELECT callchain_id, MIN(depth) as min_depth
        FROM arkts_frames GROUP BY callchain_id
    )
    SELECT af.* FROM arkts_frames af
    JOIN min_depth md ON af.callchain_id = md.callchain_id AND af.depth = md.min_depth
""")

# ✅ 快: materialized temp tables + indexes（~16s）
# Step 1: 物化 ArkTS 帧
cursor.execute("""
    CREATE TEMP TABLE temp_arkts_frames AS
    SELECT nhf.callchain_id, nhf.depth, dd_sym.data as symbol_data
    FROM native_hook_frame nhf
    JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
    WHERE dd_sym.data LIKE '%[url:%'
      AND nhf.callchain_id IN (SELECT DISTINCT callchain_id FROM temp_unreleased_arkts)
""")

# Step 2: 创建索引
cursor.execute("CREATE INDEX idx_af ON temp_arkts_frames(callchain_id, depth)")

# Step 3: 物化 min depth
cursor.execute("""
    CREATE TEMP TABLE temp_min_depth AS
    SELECT callchain_id, MIN(depth) as min_depth
    FROM temp_arkts_frames GROUP BY callchain_id
""")

# Step 4: Join（有索引，极快）
cursor.execute("""
    CREATE TEMP TABLE temp_callchain_top_pkg AS
    SELECT af.callchain_id, af.depth, af.symbol_data
    FROM temp_arkts_frames af
    JOIN temp_min_depth md ON af.callchain_id = md.callchain_id AND af.depth = md.min_depth
""")
```

**性能对比**:

| 方法 | 耗时 | 说明 |
|------|------|------|
| CTE 自连接 | >600s（超时） | CTE 每次引用都重新计算 |
| Materialized temp tables + indexes | ~16s | 物化后只计算一次，索引加速 join |

**通用规则**: 当 CTE 被引用多次（如自连接场景），或 CTE 结果集较大（>10K 行）时，改用 materialized temp tables + indexes。

### 10.5 smaps 数据解析与验证

#### smaps 映射名称格式

`/proc/pid/smaps` 的映射名称有多种格式，解析器必须覆盖所有格式：

| 格式 | 示例 | 正则匹配 |
|------|------|---------|
| 文件路径 | `/system/lib64/libark_jsruntime.so` | `r'\s+(/\S+)\s*$'` |
| 匿名映射 | `[anon:libc_malloc]`、`[stack]`、`[heap]` | `r'\[([^\]]+)\]'` |
| 设备映射 | `anon_inode:dev/ashmem/unique_stack_table` | `r'\s+(anon_inode:.+?)\s*$'` |
| 无名匿名 | （无任何标识，只有地址范围） | 回退为 `[anon:unnamed]` |

**⚠️ 注意**：`anon_inode:` 名称可能包含空格（如 `Create PixelMap`、`RSSurfaceCapture Data`），正则必须用 `.+?` 而非 `\S+`。

#### filepage other 分类

filepage other 是 smaps 中排除以下类别后的剩余：

```python
exclude_categories = [
    '.so', '.so.N',          # 动态库
    '.hap', '.hsp',          # 应用包
    '.ttf',                  # 字体
    '[anon:*]',              # 匿名映射（归入 anonpage）
    '[stack]', '[heap]',     # 栈和堆
    '[vdso]',                # 虚拟动态共享对象
    '/dev/*',                # 设备文件
]
```

filepage other 典型组成：
- `anon_inode:dev/ashmem/unique_stack_table` — ArkTS 唯一栈表（通常最大，100+ MB）
- `anon_inode:dev/ashmem/Create PixelMap` — 图片 PixelMap 缓冲
- `anon_inode:dev/ashmem/EXTRawData` — 原始数据缓冲
- `.db.map` — Preferences 偏好设置文件
- `icudt74l.dat` — ICU 国际化数据
- `UnifiedResource` — 系统统一资源

#### 验证方法

smaps PSS 总和与 hidumper PSS 对比验证：

```python
# 1. 计算 smaps PSS 总和
smaps_total_pss = sum(entry['pss_kb'] for entry in smaps_data)

# 2. 获取 hidumper PSS
hidumper_pss = hidumper_data['pss_total_kb']

# 3. 计算差距
gap_pct = abs(smaps_total_pss - hidumper_pss) / hidumper_pss * 100

# 4. 验证：差距应 < 15%
assert gap_pct < 15, f"smaps vs hidumper PSS 差距过大: {gap_pct:.1f}%"
```

**差距来源**（10-15% 属正常）：
1. **时间差**：smaps 快照与 hidumper 采样时间不完全对齐
2. **分类差异**：hidumper 的 `filepage_other` 可能包含一些 smaps 归类为 `anon:named` 的映射
3. **测量机制**：hidumper 通过系统 API 查询，smaps 读 `/proc/pid/smaps`，PSS 计算方式略有不同

#### 常见陷阱

| 陷阱 | 后果 | 规避 |
|------|------|------|
| 正则不匹配 `anon_inode:` 格式 | 丢失 100-200 MB 数据 | 覆盖所有 4 种格式 |
| `\S+` 截断含空格的名称 | 丢失 PixelMap 等数据 | 用 `.+?` 匹配完整名称 |
| 不对比 hidumper 验证 | 不知道数据是否完整 | 每次解析后验证差距 < 15% |

---

## 十一、分析经验沉淀

### 11.1 三层沉淀机制

分析过程中积累的经验按成熟度分为三层，逐层升级：

```
ERRORS_AND_LESSONS.md (脚本 bug，修了就标记 🟢)
        │ 反复出现的分析陷阱
        ▼
analysis_paradigm.md (分析方法论 + 分析经验) ← 本文档
        │ 在多个 app 上验证的内存问题模式
        ▼
expert_patterns.md (app 内存优化专家经验)
```

| 层级 | 文档 | 内容 | 门槛 |
|------|------|------|------|
| 第一层 | `ERRORS_AND_LESSONS.md` | 脚本代码 bug，带状态标记（🔴/🟡/🟢） | 低：犯错就记 |
| 第二层 | `analysis_paradigm.md`（本章） | 分析方法论、SQL 范式、数据格式、分析陷阱 | 中：需要在 2+ app 上验证 |
| 第三层 | `expert_patterns.md` | 应用级内存问题场景 | 高：需要 trace 信号 + 根因 + 验证方法 |

### 11.2 分析陷阱速查表

以下陷阱从 `ERRORS_AND_LESSONS.md` 中提炼，在每次分析前作为 checklist 检查：

| # | 陷阱 | 检查方法 | 来源 |
|---|------|---------|------|
| 1 | 部分释放地址被遗漏 | 用 `temp_unreleased` 表而非 `NOT IN` | E001 |
| 2 | 遗漏事件类型 | `SELECT DISTINCT event_type` 先检查 | E002 |
| 3 | GROUP BY (addr, callchain_id) 重复计算 | 只按 addr 分组 | E006 |
| 4 | ArkTS 包名取错字段 | `[url:]` 第二个字段是 package，不是 module | E009 |
| 5 | entry 误判为系统包 | entry 是入口模块，只有 @ohos/* 是系统包 | E010 |
| 6 | CTE 超时 | 大结果集用 materialized temp tables + indexes | E011 |
| 7 | 不同报告过滤条件不对齐 | 峰值时间戳、事件类型、调用链范围要一致 | E014 |
| 8 | 地址数统计口径不明确 | 明确是按调用链去重还是按地址去重 | E013 |
| 9 | smaps 解析遗漏 anon_inode 映射 | 覆盖 4 种格式，对比 hidumper 验证 | E023 |
| 10 | 正则截断含空格的名称 | 用 `.+?` 而非 `\S+` | E024 |
| 11 | 残留法"其他"分类是异质的，样本不代表全体 | 对每个分类用正向查询（直接搜索函数名），不用排除法 | E041 |
| 12 | 库级归属无法区分同一库内的不同操作 | 跨模块对比用相同查询方法，不用库级归属混用调用链级 | E041 |
| 13 | 全量分配与峰值未释放混用 | 峰值口径统一用 Method C，明确标注口径 | E031 |

### 11.3 定期校准 Checklist

**触发时机**：每次完成一个新 app 的完整分析后执行。

```
□ 新增：本次分析中发现了哪些新的脚本 bug？
  → 追加到 ERRORS_AND_LESSONS.md，标记 🔴

□ 验证：ERRORS_AND_LESSONS 中哪些 🔴 经验在本次被复现了？
  → 升级为 🟡

□ 升级：哪些 🟡 已复现经验满足升级条件（2+ app 验证）？
  → 提炼为分析陷阱写入本章 11.2 速查表
  → 如果是应用级内存问题模式，写入 expert_patterns.md

□ 清理：哪些经验已经被修复到代码中？
  → 标记 🟢

□ 冲突检测：新经验和旧规则是否矛盾？
  → 更新或归档旧规则，注明原因

□ 文档一致性：各报告中的相同指标是否一致？
  → 不一致时排查根因，统一口径
```

---

## 十二、范式更新指引

如需修改此范式：

1. **修改位置**: `references/analysis_paradigm.md`
2. **更新流程**:
   - 编辑本文档
   - 更新 `SKILL.md` 中的引用说明
   - 同步更新分析脚本（如有必要）
3. **版本控制**: 使用 git 提交变更

---

*范式版本: 1.3*
*最后更新: 2026-07-02*
*v1.3: 新增 10.5 smaps 数据解析与验证，更新陷阱速查表（+E023/E024）*
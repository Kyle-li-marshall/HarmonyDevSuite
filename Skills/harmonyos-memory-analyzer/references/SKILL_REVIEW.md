# HarmonyOS Memory Analyzer Skill 合理性审视

生成时间: 2026-06-01

---

## 一、Skill 全景

### 1.1 脚本清单

| 脚本 | 行数 | 功能 | 数据源 |
|------|------|------|--------|
| `memory_analyze.sh` | ~250 | 一键编排：抓取→解析→分析 | 设备 |
| `capture_trace.sh` | ~200 | 仅抓取 trace | 设备 |
| `parse_trace.sh` | ~80 | 仅解析 trace → db | htrace 文件 |
| `analyze_memory_enhanced.py` | 2616 | **主分析脚本**：全量内存报告 | memory.db |
| `analyze_entry_hap.py` | 521 | entry.hap 深度分析（函数视角） | memory.db |
| `analyze_entry_hap_cluster.py` | 581 | entry.hap 聚类分析（场景视角） | memory.db |
| `analyze_gpu_memory.py` | 858 | GPU 内存分析 | gpu.db |
| `gpu_analyze.sh` | ~100 | GPU 分析编排 | 设备 |
| `analyze_blocking_rate.py` | 484 | JS 线程阻塞率分析 | memory.db (ftrace) |
| `analyze_taro_js.py` | 529 | Taro JS 线程性能分析 | memory.db (ftrace) |
| `analyze_jsi_calls.py` | 273 | JSI 接口调用分析 | memory.db (ftrace) |
| `analyze_thread_overlap.py` | 383 | 线程状态重叠分析 | memory.db (ftrace) |
| `batch_blocking_analysis.py` | ~300 | 批量阻塞分析 | 多个 db |
| `batch_parse_traces.sh` | ~60 | 批量解析 trace | 多个 htrace |
| `symbolize.py` | 263 | SO 文件符号化 | memory.db |
| `collect_so_files.py` | 266 | 收集 SO 文件上传设备 | 本地目录 |

### 1.2 配置文件

| 配置 | 关键差异 |
|------|---------|
| `hiprofiler_nativehook_0100.txt` | 基础配置，statistics_interval=10 |
| `hiprofiler_nativehook_0200.txt` | 增强：JS 栈、异步栈、资源追踪、startup_mode=false |
| `hiprofiler_nativehook_0300.txt` | 全量：protobuf 序列化、startup_mode=true、sample_interval=1000 |
| `hiprofiler_ftrace_0100.txt` | ftrace 专用 |
| `hiprofiler_gpu_0100.txt` | GPU 专用 |

---

## 二、核心分析方法论

### 2.1 数据流

```
hiprofiler_cmd (设备端抓取)
    ↓
memory.htrace (原始 trace 文件)
    ↓
trace_streamer (解析工具)
    ↓
memory.db (SQLite 数据库)
    ├── native_hook_statistic  ← 内存分配统计（callchain_id, apply_size, release_size, type）
    ├── native_hook_frame      ← 调用栈帧（callchain_id, depth, file_id, symbol_id）
    └── data_dict              ← 字符串字典（库名、符号名）
    ↓
analyze_memory_enhanced.py (分析脚本)
    ↓
analysis_report.md (分析报告)
```

### 2.2 归属规则（核心）

**每条调用链的内存归属到哪个 SO？**

```
调用栈示例：
  depth=0 | entry.hap | execute              ← ArkTS 业务代码
  depth=1 | libark_jsruntime.so | xxx        ← JS 运行时
  depth=2 | libace_compatible.z.so | napi    ← UI 框架
  depth=3 | libc++_shared.so | operator new  ← C++ 标准库
  depth=4 | libnative_hook.z.so | ohos_malloc_hook  ← hook 点

归属规则：
  1. 找到 hook 点（ohos_malloc_hook* 所在帧）→ depth=4
  2. 取 hook 点前一帧 → depth=3 (libc++_shared.so)
  3. C++ 库穿透：libc++_shared.so 是 C++ 标准库 → 继续往上
  4. depth=2 (libace_compatible.z.so) 不是 C++ 库 → 归属到这里
```

**问题**：ArkTS 应用的调用栈天然是 `ArkTS → JS Runtime → NAPI → Native SO → malloc`，归属帧几乎不可能落在 entry.hap 上，导致主报告中 entry.hap 数据严重偏低。

### 2.3 过滤规则

| 过滤项 | 是否过滤 | 原因 |
|--------|---------|------|
| `alloc size(...)` 符号 | ✅ 过滤 | hiprofiler 统计模式元数据，非真实分配 |
| `ld-musl-aarch64.so.1` 库 | ❌ 不过滤 | dlopen/动态链接是真实内存分配 |
| 其他系统库 | ❌ 不过滤 | 全量统计 |

### 2.4 内存类型区分

| 类型 | type 值 | 是否真实物理内存 |
|------|---------|-----------------|
| malloc | 0 | ✅ 是 |
| mmap(file) | 1 | ❌ 虚拟预留（如 GC 堆） |
| mmap(anonymous) | 2 | ⚠️ 按需分配 |
| unknown(9) | 9 | dlopen 加载 |
| unknown(10) | 10 | 资源追踪 |

---

## 三、问题清单

### 3.1 🔴 严重：过滤规则不一致

| 脚本 | alloc size | ld-musl | 其他系统库 |
|------|-----------|---------|-----------|
| `analyze_memory_enhanced.py` | ✅ 过滤 | ❌ 不过滤 | ❌ 不过滤 |
| `analyze_entry_hap.py` | ✅ 过滤 | ✅ **过滤** | ❌ 不过滤 |
| `analyze_entry_hap_cluster.py` | ✅ 过滤 | ✅ **过滤**（指纹） | ✅ **过滤框架层**（指纹） |

**影响**：同一份数据，不同脚本给出不同数字，用户无法交叉验证。

### 3.2 🔴 严重：entry.hap 三套口径

| 脚本 | 统计方式 | 本次数据 |
|------|---------|---------|
| 主报告 `get_entry_hap_stats()` | 归属帧 = entry.hap | 6.69 MB |
| 深度分析 `_get_entry_hap_callchain_ids()` | 全栈任意帧含 entry.hap | 526.25 MB |
| 聚类分析 `get_entry_hap_callchain_ids()` | 全栈匹配 + 采样 Top 10000 | 275.13 MB |

**影响**：三个数字差 78 倍，SKILL.md 没有说明差异原因。

### 3.3 🟡 中等：聚类分析数据采样

`analyze_entry_hap_cluster.py` 的 `cluster_all_callchains()` 默认 `limit=500`，实际取 Top 10,000 调用链（按申请量排序），丢弃了 99% 的数据（总 1,034,214 条）。

**影响**：聚类报告只覆盖部分数据，总量与深度分析报告不一致。

### 3.4 🟡 中等：主报告 entry.hap 检测过于保守

主报告的 `get_entry_hap_stats()` 使用归属帧逻辑，要求 hook 点前一帧恰好是 entry.hap。对于 ArkTS 应用，这几乎不可能发生（中间隔着 JS Runtime、NAPI、框架层）。

**影响**：主报告中 entry.hap 经常显示"未检测到"或数据极小。

### 3.5 🟡 中等：SO 库路径截断显示

报告中 SO 库路径被截断为最后 50-60 字符，导致：
```
age/el1/bundle/libs/arm64/libJDSilkTaroNativeOH.so
ta/storage/el1/bundle/libs/arm64/libdong_worker.so
```
前缀被截断，无法直接识别完整路径。

### 3.6 🟡 中等：unknown 内存类型未解释

报告中出现 `unknown(9)`、`unknown(10)`、`unknown(14)` 等类型，但没有解释含义。

实际对应（来自 `analyze_gpu_memory.py`）：
```
6: gpu_resource   7: memtrace    8: dlopen
9: dlclose        10: resource_trace
```

### 3.7 🟢 轻微：SKILL.md 结构混乱

- 报告格式说明散落在"阶段三"和"分析报告格式"两处
- entry.hap 分析规则在 5 个不同位置提到
- "自动过滤规则"和"entry.hap 过滤规则"描述不一致
- 缺少统一的方法论章节

### 3.8 🟢 轻微：脚本间代码重复

三个 entry.hap 相关脚本各自独立实现了：
- `_get_entry_hap_callchain_ids()` / `get_entry_hap_callchain_ids()`
- `_extract_function_name()` / `extract_function_name()`
- hook 点查找逻辑
- 过滤规则

没有共享基类或公共模块。

### 3.9 🟢 轻微：hiprofiler 停止阶段卡死

多次抓取中 hiprofiler 在 `StopSession` 后 `native_daemon` 进程卡在 99% CPU，导致脚本超时。需要手动 kill 后手动拉取 trace 文件。

---

## 四、脚本关系图

```
memory_analyze.sh (一键编排)
    ├── capture_trace.sh (抓取)
    ├── parse_trace.sh (解析)
    └── analyze_memory_enhanced.py (分析) ← 主报告
            ├── --so libxxx.so (单个 SO 深度分析)
            ├── --so-dir (符号化)
            └── 内置 entry.hap 统计（归属帧逻辑，数据偏小）

独立分析脚本（需手动调用）：
    ├── analyze_entry_hap.py         ← entry.hap 深度分析（全栈匹配，函数视角）
    ├── analyze_entry_hap_cluster.py ← entry.hap 聚类分析（全栈匹配，场景视角）
    ├── analyze_gpu_memory.py        ← GPU 内存分析（不同数据源）
    └── gpu_analyze.sh               ← GPU 分析编排

ftrace 分析脚本（不同数据源，ftrace 解析的 db）：
    ├── analyze_blocking_rate.py     ← JS 线程阻塞率
    ├── analyze_taro_js.py           ← Taro JS 线程性能
    ├── analyze_jsi_calls.py         ← JSI 接口调用
    ├── analyze_thread_overlap.py    ← 线程状态重叠
    ├── batch_blocking_analysis.py   ← 批量阻塞分析
    └── batch_parse_traces.sh        ← 批量解析

辅助工具：
    ├── symbolize.py                 ← SO 符号化
    └── collect_so_files.py          ← SO 文件收集上传
```

---

## 五、同一数据三份报告对比

以 `nativehook_20260601_180305` 为例：

| 指标 | 主报告 | entry.hap 深度分析 | entry.hap 聚类分析 |
|------|--------|-------------------|-------------------|
| 总净增量 | 1227.94 MB | 419.26 MB | 275.13 MB |
| entry.hap 净增量 | 6.69 MB | 419.26 MB | 275.13 MB |
| 调用链数 | 957,035 | 1,034,214 | 10,000 |
| 过滤 ld-musl | ❌ | ✅ | ✅（指纹） |
| 统计口径 | 归属帧 | 全栈匹配 | 全栈匹配+采样 |

**差异根因**：
1. 主报告 vs 深度分析：归属帧 vs 全栈匹配（78 倍差异）
2. 深度分析 vs 聚类分析：全量 vs Top 10,000 采样（1.5 倍差异）
3. 聚类分析还过滤了 ld-musl（指纹生成阶段）

---

## 六、改进建议

### 6.1 统一过滤规则（优先级：高）

所有脚本统一为：
```python
FILTERED_SYMBOL_PATTERNS = ['alloc size(']  # 仅过滤 hiprofiler 元数据
FILTERED_LIBRARIES = []                      # 不过滤任何库
```

涉及修改：
- `analyze_entry_hap.py`：移除 ld-musl 过滤
- `analyze_entry_hap_cluster.py`：指纹生成中的 ld-musl 过滤可保留（仅影响聚类分组，不影响总量）

### 6.2 统一 entry.hap 口径（优先级：高）

两个选择：

**方案 A**：主报告改用全栈匹配（与深度分析一致）
- 优点：数字一致，entry.hap 数据更准确
- 缺点：主报告中 entry.hap 会很大，可能掩盖其他 SO 的数据

**方案 B**：主报告保留归属帧，但增加"穿透归属"选项
- 归属帧逻辑改为：从 hook 点往上穿透所有系统库，归属到第一个应用层帧
- 优点：entry.hap 数据更准确，同时保持每个调用链只归属一个 SO
- 缺点：需要修改归属表逻辑

**推荐方案 B**。

### 6.3 补充 unknown 类型说明（优先级：中）

在报告中将 `unknown(9)` 等映射为可读名称：
```python
MEMORY_TYPE_NAMES = {
    0: 'malloc', 1: 'mmap(file)', 2: 'mmap(anonymous)',
    6: 'gpu_resource', 7: 'memtrace', 8: 'dlopen',
    9: 'dlclose', 10: 'resource_trace',
    11: 'js_heap', 14: 'arkts_heap', 15: 'kmp_heap',
}
```

### 6.4 聚类分析取消采样限制（优先级：中）

`analyze_entry_hap_cluster.py` 的 `limit * 20 = 10,000` 硬编码限制应改为可配置参数，默认处理全量数据。

### 6.5 重构 SKILL.md（优先级：中）

建议结构：
```
1. 概述
2. 快速开始（一键脚本）
3. 分析方法论
   3.1 归属规则（hook 点前一帧 + C++ 穿透）
   3.2 过滤规则（仅 alloc size）
   3.3 内存类型区分
   3.4 entry.hap 分析（穿透归属 vs 全栈匹配）
4. 脚本清单（每个脚本一句话 + 适用场景）
5. 报告格式模板
6. 配置参考
```

### 6.6 提取公共模块（优先级：低）

将三个 entry.hap 脚本的共同逻辑提取为 `hap_analysis_utils.py`：
- entry.hap 调用链 ID 查询
- hook 点查找
- 函数名提取
- 过滤规则

---

## 七、总结

| 维度 | 评价 |
|------|------|
| **功能完整性** | ✅ 好 — 覆盖抓取、解析、分析、符号化全流程 |
| **数据准确性** | ⚠️ 中 — 过滤规则刚修复，但 entry.hap 口径仍不一致 |
| **脚本一致性** | ❌ 差 — 三个 entry.hap 脚本各自定义过滤规则和统计口径 |
| **文档清晰度** | ⚠️ 中 — 信息量大但结构混乱，关键差异未说明 |
| **代码复用** | ⚠️ 中 — 大量重复逻辑未提取公共模块 |
| **易用性** | ✅ 好 — 一键脚本体验流畅，报告格式清晰 |

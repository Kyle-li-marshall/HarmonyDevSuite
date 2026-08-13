---
name: harmonyos-memory-analyzer-enhanced
description: 鸿蒙应用内存分析工具。支持三种模式：事件模式（精确峰值分析、内存泄漏检测、峰值vs稳定态对比、调用链深度分析、FD泄漏检测、时间序列曲线）、统计模式（分配热点分析、ArkTS调用链分析、entry.hap四维分析）和采样模式（仅采集hidumper+smaps内存快照，不采trace，低开销快速查看内存分布）。当用户需要：分析鸿蒙应用内存、抓取hiprofiler数据、分析native memory、定位内存泄漏、分析内存峰值、生成内存报告、分析SO内存占用、分析ArkTS内存、分析FD泄漏、快速查看内存分布时使用此skill。触发词：内存分析、峰值分析、内存泄漏、hiprofiler、native memory、memory.db、htrace、采样模式、hidumper-only、内存快照、不采trace、快速采集。
---

# 鸿蒙应用 Trace 抓取和分析工具

## 概述

本工具提供完整的鸿蒙应用 Trace 抓取和分析流程，支持三种模式：

1. **事件模式（推荐）** - `statistics_interval=0`，逐事件记录每次内存分配/释放，可精确计算峰值和内存持有量
2. **统计模式（辅助）** - `statistics_interval>0`，按时间窗口聚合，适合分配热点分析和调用链路径分析
3. **采样模式（轻量）** - 仅采集 hidumper + smaps 内存快照，不采 trace，低开销快速查看内存分布

## 三种模式对比

| 对比项 | 事件模式 (interval=0) | 统计模式 (interval>0) | 采样模式 (hidumper-only) |
|--------|----------------------|----------------------|-------------------------|
| 数据粒度 | 逐事件（AllocEvent/FreeEvent） | 按时间窗口聚合 | 系统级快照（~1.5s/次） |
| 主表 | `native_hook` | `native_hook_statistic` | CSV 文件 |
| 精确峰值 | ✅ 可计算（配合 hidumper） | ❌ 无法计算 | ⚠️ 仅系统级快照 |
| 内存持有量 | ✅ 准确（累计 alloc - free） | ❌ 高估（只加不减） | ❌ 不支持 |
| .hap 帧 | ✅ 新 trace_streamer 可解析 | ✅ 有 | ❌ 不支持 |
| ArkTS 符号 | ✅ 新 trace_streamer 可解析 | ✅ 有 | ❌ 不支持 |
| 采集开销 | 高（trace 文件大） | 中 | 低（无 trace） |
| 适用场景 | 精确峰值、泄漏检测、内存持有分析 | 分配热点、调用链路径、场景对比 | 快速内存快照、长时间监控 |

## 事件模式（推荐）

### 配置文件

使用 `configs/hiprofiler_nativehook_event.txt` 配置，关键参数：

- `statistics_interval: 0` - 事件模式，逐事件记录
- `sample_interval: 1000` - 采样间隔 1000 μs
- `max_stack_depth: 50` - 最大栈深度
- `js_stack_report: 1` - 启用 JS 栈追踪
- `restrace_tag` - 追踪 DMA/FD/ArkTS/JS/GPU 等资源类型

## 专家经验模板

分析 trace 数据时，应参考 `references/expert_patterns.md` 中的场景识别规则库。该模板采用卡片式结构，包含从实战中提炼的内存问题模式，每种模式都有：

- **Trace 信号识别规则** - 关键函数、分配大小、调用链特征
- **根因分析** - 系统级 vs 应用级问题定位
- **优化方案** - 排查方向 + 常见原因 + 代码示例
- **验证方法** - before/after trace 对比指标

**人工添加新场景**：复制文件底部的空白模板，填入 7 个固定字段，追加到场景列表末尾即可。

**AI 自动匹配**：分析新 trace 时，自动加载并逐场景匹配，给出对应优化建议。

### 经验沉淀与校准（必须执行）

分析过程中积累的经验按三层沉淀（详见 `references/analysis_paradigm.md` 第十一章）：

| 层级 | 文档 | 内容 |
|------|------|------|
| 第一层 | `references/ERRORS_AND_LESSONS.md` | 脚本代码 bug，带状态标记（🔴/🟡/🟢） |
| 第二层 | `references/analysis_paradigm.md` | 分析方法论、SQL 范式、分析陷阱速查表 |
| 第三层 | `references/expert_patterns.md` | 应用级内存优化专家经验 |
| 专项 | `references/arkts_func_main_0_experience.md` | ArkTS func_main_0 / ConstantPool / 缓存机制 / 释放率计算 |
| 专项 | `references/native_leak_analysis_experience.md` | Native 堆泄漏分类 / 口径差异 / 已知泄漏剔除 / 泄漏 SO 模式 |
| 专项 | `references/arkts_heap_leak_patterns.md` | ArkTS 堆快照泄漏 / VC 指纹检测 / 6 条原则 / 5 种泄漏模式 |
| 专项 | `references/so_attribution_classification.md` | SO 可控性 5 级分类 / 归因映射表 / 模块本身 vs 调用方 / 版本回归原则 |

**⚠️ 分析前（必须执行）**：
1. 读取 `references/ERRORS_AND_LESSONS.md` 的索引表，检查是否有 🔴 或 🟡 状态的 bug 可能影响当前分析
2. 读取 `references/analysis_paradigm.md` 的 11.2 分析陷阱速查表，逐项检查当前分析是否可能踩坑
3. 如果涉及 ArkTS 分析，确认 `_extract_package_name()` 取的是 package 字段（第二个 `|` 分隔字段），不是 module 字段
4. 如果涉及 ARKTS Heap 释放率分析，**必须用地址匹配**（E029）。ARKTS_HEAP_Free_Event 的 callchain_id = -1（GC 线程），按 callchain_id 过滤会得到 0 释放的错误结论
5. 如果从归因报告取分配次数，**必须查数据库确认**（E030）。报告"Top 调用链"显示的是单条调用链的次数，不是跨调用链总数
6. 如果计算内存占比，**分子分母必须同一口径**（E031）。全 trace 分配量 ≠ 峰值未释放量，两者不能直接相除
7. **所有分析默认针对峰值场景（Method C 峰值时间窗口）**，不使用 Method B（全局地址匹配）。没有特殊说明时一律用 Method C：alloc_ts <= peak_ts 且峰值前未释放。Method B 会低估未释放量，与归因报告不一致

**分析后（必须执行）**：执行 `references/analysis_paradigm.md` 的 11.3 校准 Checklist：

1. **生成优化建议报告**：读取归因报告和峰值报告数据，结合 `references/expert_patterns.md` 逐场景匹配 trace 信号，生成 `optimization_recommendations.md`。报告要求：
   - 基于实际 trace 数据（未释放 MB、地址数、释放率、大小分布等），不写无数据支撑的通用建议
   - 匹配到 expert_patterns.md 场景时引用场景 ID（如"匹配 P008"）
   - 每条建议包含：现象（数据）→ 根因 → 优化方案 → 预期收益 → 验证方法
   - 按预期收益排序，标注优先级（P0/P1/P2）和难度（低/中/高）
2. 本次发现的新 bug → 追加到 ERRORS_AND_LESSONS.md（标记 🔴）
3. 已复现的旧经验 → 升级为 🟡
4. 满足升级条件的经验（2+ app 验证）→ 写入 analysis_paradigm.md 或 expert_patterns.md
5. 已修复到代码的经验 → 标记 🟢
6. 冲突检测：新经验和旧规则是否矛盾？→ 更新或归档旧规则

## 专家经验沉淀流程

三种路径将经验沉淀到 `references/expert_patterns.md`：

### 路径 1: Q&A 问答（专家驱动）

**触发**: 用户说"沉淀专家经验" / "添加专家经验" / "记录这个经验"

**流程**:
1. AI 依次提问 6 个问题（每题等专家回答后再问下一题）：
   - Q1: 什么场景下会触发内存问题？（示例：调用 image.createImageSource() 后不调用 release()）
   - Q2: 涉及哪个 HarmonyOS API？（示例：image.createImageSource()）
   - Q3: 典型内存开销是多少？（示例：5-10 MB per image）
   - Q4: 根因是什么？（示例：HeifDecoderImpl::init() 分配缓冲区，析构不释放）
   - Q5: 优化建议是什么？（示例：调用 imageSource.release()）
   - Q6: 如何验证优化效果？（示例：smaps EXTRawData PSS 降为 0）
2. 如有可用 trace DB → AI 搜索 Q2 API 关联调用链自动填充 trace 信号
3. 如无 trace DB → trace 信号标"待 trace 验证"
4. 标记状态: ⏳ 待验证
5. 加入 expert_patterns.md

**跟进问题规则**:
- Q3 无具体值 → "能否给一个典型范围？"
- Q4 专家不确定 → "需要我查一下这个 API 的内部实现吗？"
- Q5 无代码 → "能给一个简短的代码示例吗？"
- Q6 无指标 → "检查什么数值的变化？"

**允许跳过**: 专家可说"不清楚"跳过，AI 标"待补充"

### 路径 2: 主动沉淀（AI 驱动）

**触发**: AI 分析中发现满足以下全部条件的明确结论

**4 个条件**（全部满足才建议沉淀）:
1. 根因明确——有源码或 trace 数据支撑，非推测
2. 数据量化——有具体 MB 值、地址数、释放率
3. 可泛化——API 层面模式，非特定业务逻辑
4. 优化方向可操作——有具体方案，非通用建议

**流程**:
1. AI 向用户展示发现：场景 + 数据 + 根因 + 建议
2. 问"要沉淀到 expert_patterns.md 吗？"
3. 用户确认 → AI 生成卡片（trace 信号已有）→ 标记 ✅ 已验证（有 trace 数据）
4. 用户拒绝 → 继续分析

### 路径 3: 优化报告提取（分析后）

**触发**: 生成 optimization_recommendations.md 后

**流程**:
1. AI 从优化报告中提取满足路径 2 的 4 个条件的项
2. 逐项问"这个发现要沉淀为专家经验吗？"
3. 用户确认 → 生成卡片 → 标记 ⏳ 待验证（需 2+ trace 验证）
4. 用户拒绝 → 保留在优化报告中

### 共通规则

- **状态**: ⏳ 待验证 → ✅ 已验证（2+ trace 匹配）→ 🚫 已过时
- **展示**: 沉淀后 AI 展示卡片内容，支持多轮调整
- **索引表**: expert_patterns.md 索引表带状态标记

**定期校准**（每完成一个新 app 的完整分析后）：
- 检查 ERRORS_AND_LESSONS.md 中 🔴 条目是否在本次被复现
- 检查 analysis_paradigm.md 中的陷阱速查表是否需要新增条目
- 检查 expert_patterns.md 中的场景是否与新数据矛盾

当前已收录 7 个场景：
- P001: HEIF 解码器缓冲区泄漏
- P002: 图片解码尺寸过大
- P003: 页面切换资源重叠
- P004: ION DMA Buffer 泄漏
- P005: PixelMap 转 Buffer 中间拷贝
- P006: Worker 线程反序列化大对象
- P007: 图形引擎线程池缓冲

### 数据采集流程

**使用 `memory_analyze.sh` 一键脚本**：

```bash
# 抓取京东应用内存（事件模式）
./scripts/memory_analyze.sh --package com.jd.hm.mall --duration 90 --config hiprofiler_nativehook_event.txt
```

**hiprofiler_cmd 命令**：

```bash
hdc shell "hiprofiler_cmd -c /data/local/tmp/hiprofiler_config.txt -o /data/local/tmp/memory.htrace -t ${DURATION} -s -k" &
```

参数说明：
- `-c` - 配置文件路径
- `-o` - 输出文件路径
- `-t` - 抓取时长（秒）
- `-s` - 立即开始
- `-k` - 完成后保持进程

**并行内存监控**：

在抓取 trace 的同时，使用 `capture_mem_device.sh` 采集系统级内存数据：

```bash
./scripts/capture_mem_device.sh --package com.jd.hm.mall --duration 90
```

输出文件：
- `memory.htrace` - 原始 trace 文件
- `hidumper_memory.csv` - 详细内存分类数据（13 列）
- `smaps_memory.csv` - 高频汇总数据（8 列）
- `gpumem_raw.txt` - GPU 显存原始数据（/proc/gpumem_process_info）
- `gpumem_capture.csv` - GPU 显存 summary（device/host/external 三分）
- `gpumem_channels.csv` - GPU 显存 channel 明细（vulkan image/buffer/external 等）

**DMA buffer 数据（默认开启）**：

```bash
# DMA buffer 数据随采集自动抓取（默认开启，间隔 5 秒）
./memory_analyze.sh -p com.example.app -d 60
```

- `dmabuf_raw.txt` - DMA buffer 原始数据（/proc/process_dmabuf_info，间隔 5 秒）
- `dmabuf_summary.csv` - 按 buf_type 汇总（ino 去重后物理大小）
- `dmabuf_detail.csv` - 每个 buffer 的明细
- `dmabuf_by_process.csv` - 按进程汇总
- `dmabuf_web_components.csv` - Web 组件分析（web-surface-id 分组）
- `dmabuf_analysis.md` - DMA 分析报告（Markdown）

支持单独执行（不需要 trace）：

```bash
# 单独抓取 DMA 数据
hdc shell "cat /proc/process_dmabuf_info" > dmabuf_raw.txt

# 生成分析报告
python3 scripts/analyze_dmabuf.py -i dmabuf_raw.txt -o dmabuf_analysis.md
```

**屏幕截屏同步（可选）**：

在采集内存数据的同时截取设备屏幕，便于关联内存事件与用户操作场景：

```bash
# 采集内存数据 + 同步截屏
./scripts/memory_analyze.sh --package com.tencent.wechat --duration 70 --screen
```

截屏原理：
- 使用 `snapshot_display` 命令定时截屏（约 3 FPS，每帧 ~300ms）
- 每帧记录设备 realtime 时间戳（纳秒级）
- 采集结束后自动对齐时间戳，生成 `rel_sec`（距 trace 开始的秒数）
- 截屏帧与 trace 事件使用同一时间轴，便于关联分析

输出文件：
- `screen_capture/frames/` - 截屏帧（JPEG 格式，按时间顺序编号）
- `screen_capture/raw_timestamps.csv` - 原始时间戳（设备时间）
- `screen_capture/timestamps.csv` - 对齐后的时间戳（rel_sec）

查看特定时间点的截屏：
```bash
# 查找峰值时刻（如 50.5 秒）对应的截屏帧
python3 scripts/align_screen_timestamps.py \
    --db output/nativehook_xxx/memory.db \
    --screen-dir output/nativehook_xxx/screen_capture \
    --lookup 50.5
```

### 截图场景分析流水线

`scripts/analyze_screens.py` 提供完整的截图→场景→内存趋势图自动化流水线：

```bash
# 步骤 1：帧间差异分析 + 场景切换检测 + 滑动事件检测 + 关键帧采样
python3 scripts/analyze_screens.py analyze output/nativehook_xxx

# 步骤 2：生成 vision agent 提示词（输出到终端，复制给 vision agent）
python3 scripts/analyze_screens.py identify output/nativehook_xxx

# 步骤 3：将 vision agent 识别结果写入 JSON，生成场景标注
python3 scripts/analyze_screens.py annotate output/nativehook_xxx vision_results.json

# 步骤 4：生成带场景标注的内存趋势图
python3 scripts/analyze_screens.py plot output/nativehook_xxx
```

**vision agent 调用方式**：使用 opencode 的 `vision` subagent（模型 `qwen3.7-plus`，支持图片输入），将步骤 2 输出的提示词和关键帧文件路径传递给 vision agent。

**vision results JSON 格式**（步骤 3 的输入）：

```json
[
  {"frame_id": 0, "rel_sec": -14.14, "scene": "桌面"},
  {"frame_id": 37, "rel_sec": 0.29, "scene": "启动页"},
  {"frame_id": 70, "rel_sec": 14.64, "scene": "首页"},
  {"frame_id": 105, "rel_sec": 36.15, "scene": "滑动浏览"},
  {"frame_id": 234, "rel_sec": 100.22, "scene": "稳定浏览"}
]
```

**输出文件**：
- `screen_analysis.json` — 帧间差异、场景切换、滑动事件、关键帧列表
- `scene_annotations.json` — 场景时间区间标注（供 plot 使用）
- `memory_trend_with_scenes.png` — 带场景标注的内存趋势图

### 数据库表结构

#### native_hook 表（事件模式）

事件级别的内存分配/释放记录：

```sql
CREATE TABLE native_hook(
  id INT,
  callchain_id INT,      -- 调用链ID，关联 native_hook_frame
  ipid INT,              -- 进程ID
  itid INT,              -- 线程ID
  event_type TEXT,       -- AllocEvent/FreeEvent/MmapEvent/MunmapEvent/FD_Open_Event/FD_Close_Event/ARKTS_HEAP_Alloc_Event 等
  sub_type_id INT,       -- Mmap: FilePage:xxx, FD: RES_FD_xxx
  start_ts INT,          -- 时间戳（boottime ns）
  addr INT,              -- 内存地址
  heap_size INT,         -- 分配/释放大小（字节）
  last_lib_id INT,       -- 最后调用库ID
  last_symbol_id INT     -- 最后调用符号ID
);
```

**event_type 类型**：
- `AllocEvent` - malloc 分配
- `FreeEvent` - free 释放
- `MmapEvent` - mmap 映射
- `MunmapEvent` - munmap 解除映射
- `FD_Open_Event` - FD 打开
- `FD_Close_Event` - FD 关闭
- `ARKTS_HEAP_Alloc_Event` - ArkTS 堆分配

#### native_hook_frame 表

调用栈信息：

| 字段 | 说明 |
|------|------|
| callchain_id | 调用链ID |
| depth | 栈深度 |
| symbol_id | 符号ID |
| file_id | 文件/库ID |

#### data_dict 表

字符串字典表，存储符号名、文件名等。

#### clock_snapshot 表

时间对齐表，用于将 boottime 转换为 realtime：

```sql
SELECT clock_name, ts FROM clock_snapshot WHERE clock_name IN ('boottime', 'realtime')
```

### 分析流程

使用 `analyze_peak_memory.py` 进行峰值分析：

1. **峰值检测** - 从 `hidumper_memory.csv` 找 PSS 最大时刻
2. **时间对齐** - 通过 `clock_snapshot` 表将 realtime 转换为 boottime：`offset = realtime - boottime`，`peak_ts_boottime = peak_ts_realtime_ms * 1e6 - offset`
3. **累计统计** - 从 trace 开始到峰值时刻，按 addr 累计 alloc/free，计算未释放量
4. **多维度分解** - 按 SO、穿透归属、入口函数、分配大小、线程分解

### 主报告结构

`peak_memory_report_v4.md` 包含以下章节：

| Section | 内容 |
|---------|---------|
| 1. 峰值检测 | 峰值时间、PSS/RSS/Swap 数值（来自 hidumper） |
| 2. 各类型分解 | Native/ArkTS/ION/JS/Mmap/FD 的 alloc/free/net |
| 2.5 未释放详情 | 各类型未释放率 + Top 5 库 |
| 2.6 GPU 显存分析 | 三源对账（hidumper GL × gpumem × trace GPU_VK）+ 渲染后端 + channel + 优化建议 |
| 2.7 DMA buffer 分析 | 按 buf_type 汇总（video/web/pixelmap）+ ArkWeb 组件计数 + last_buffer 检测 + 共享去重 |
| 3. SO 库 Top 20 | 按 depth=0 SO 排序 |
| 4. 穿透归属 Top 20 | 穿透基础设施库后的归属 |
| 5. 入口函数 Top 30 | ArkTS 入口函数（需 .hap 帧） |
| 6. 分配大小分布 | <1KB / 1-10KB / 10-100KB / 100KB-1MB / >1MB |
| 7. 线程 Top 10 | 按线程名排序 |
| 8. 峰值 vs 稳定态 | 4 阶段对比（启动/稳定/峰值/峰值后） |
| 9. Mmap 细分 | GPU/app package/SO/ashmem/DMA/anonymous |
| 10. 优化建议 | 数据驱动的优化方向 |

#### Section 8: 峰值 vs 稳定态对比

将 hidumper 采样点分为 4 个阶段：启动期（前 5 个点）、运行期（排除启动+峰值±2）、峰值期（峰值±2 共 5 个点）、峰值后（最后 5 个点）。计算各阶段 PSS/RSS/Swap 均值，对比峰值 vs 稳定态增量和峰值后回落率。回落率 < -5% 为"已回落"，-5%~+5% 为"持平"，> +5% 为"持续增长"。

#### Section 9: Mmap 细分

Mmap 净占用是当前报告最大单项，但没有细分。通过 `sub_type_id` 聚合，区分：

- **虚拟地址预留**（匿名 mmap，不占物理内存）
- **文件映射**（SO 代码段、.hap 包等）
- **共享内存**（ashmem，IPC 用）
- **DMA 缓冲**（多媒体/图形）
- **GPU 显存**（hvgr0, vulkan）

**分类规则**：

| 分类 | patterns | 说明 |
|------|---------|------|
| GPU 显存 | `hvgr0`, `vulkan.` | 图形渲染显存 |
| 应用包映射 | `entry.hap`, `entry_Pandafile`, `ArkWebCore.hap` | ArkTS/Web 应用包 |
| SO 库映射 | `.so` | 动态库代码段映射 |
| 匿名共享内存 | `ashmem` | 进程间共享内存 |
| DMA 缓冲 | `dmabuf` | 多媒体 DMA 缓冲区 |
| 字体/资源 | `.ttf`, `.ams` | 字体和资源文件 |
| 匿名映射 | `NULL/empty sub_type` | 虚拟地址空间预留 |

分类优先级：GPU > 应用包 > DMA > 匿名共享 > 字体 > SO 库 > 匿名映射

### 深度报告

使用 `--deep-dive` 参数生成深度分析报告：

| 参数 | 输出文件 | 内容 |
|------|---------|------|
| `--deep-dive callchain` | `call_chain_report.md` | Top 10 SO × Top 5 调用链 × 20 帧 |
| `--deep-dive timeseries` | `time_series_report.md` + `time_series_data.csv` | hidumper 曲线 + trace 5s 窗口 + 增长率 |
| `--deep-dive fd` | `fd_report.md` | 6 种 FD 类型 + Top 10 SO 归属 + 风险标签 |
| `--deep-dive all` | 以上全部 | 完整深度分析 |

### 命令行用法

```bash
# 基本分析
python3 scripts/analyze_peak_memory.py \
    --db output/nativehook_xxx/memory.db \
    --hidumper output/nativehook_xxx/hidumper_memory.csv \
    --output output/nativehook_xxx/peak_memory_report.md

# 深度分析（加 --deep-dive 参数）
python3 scripts/analyze_peak_memory.py \
    --db memory.db --hidumper hidumper_memory.csv \
    --deep-dive callchain  # 或 timeseries / fd / all
```

## 统计模式（辅助）

统计模式使用 `statistics_interval > 0` 的配置，数据写入 `native_hook_statistic` 表。

**核心局限**：每个 `callchain_id` 只出现一次，记录快照时刻状态。之后即使内存释放也不再记录。

| 分析能力 | 准确性 | 原因 |
|---------|--------|------|
| 分配行为分析 | ✅ 准确 | `apply_size` 是真实分配量 |
| 跨时间释放 | ❌ 不可见 | 释放事件不写入表 |
| 内存持有量 | ❌ 高估 | 只加不减 |
| 精确峰值 | ❌ 无法计算 | 需事件模式或 hidumper |

**去重规则**：同一 `(callchain_id, type)` 可能有 2 条记录（同一次 flush），取 id 最大的。使用 `temp_statistic_latest` 临时表。

**适用场景**：分配热点、ArkTS 栈分析、场景对比、调用链路径分析、多类型内存分布

**不适用场景**：精确峰值、内存持有量排名、泄漏检测（需事件模式）

## 归因聚类分析（推荐用于优化方向分析）

使用 `analyze_attribution.py` 生成聚类归因报告，在峰值归因基础上增加模块组聚类、显著调用链、深度拆解和优化结论。

### 命令行用法

```bash
python3 scripts/analyze_attribution.py \
    --db output/nativehook_xxx/memory.db \
    --hidumper output/nativehook_xxx/hidumper_capture.csv \
    --output output/nativehook_xxx/attribution_cluster_report.md \
    --config configs/module_groups.json \
    --smaps-detail output/nativehook_xxx/smaps_detail.csv  # 可选，用于 filepage/SO/Swap
```

### 报告结构

| Section | 内容 |
|---------|------|
| 1. 总览 | PSS 峰值 + 各类型未释放汇总 |
| 2. 差距分析 | hidumper PSS vs trace 未释放总量差距来源 |
| 3. Native Heap 归因 | Top SO + 显著调用链（仅应用库）+ 联合模块分析（深度拆解+优化结论） |
| 4. ARKTS Heap 归因 | Top 包 + 显著调用链 + func_main_0 分析 |
| 5-8. ION/GPU/JS Heap | Top SO + Top 调用链（完整堆栈） |
| 9-11. filepage/SO/Swap | 从 smaps_detail.csv 按峰值时刻对齐 |
| 12. 优化方向 | Native/ARKTS/跨维度优化建议 |

### 关键特性

- **显著调用链过滤**：仅显示归因到应用库（`/data/storage/el1/bundle/` 或 `entry.hap`）的调用链，排除纯系统库
- **深度拆解**：对 > 5 MB 的 Top 函数自动分析：调用链数→归因帧下方公共路径→分支点表→churn 比→优化结论（现象→原因→建议）
- **优化结论自动生成**：基于函数名模式（render/create/init/uv_）、churn 比、对象大小分布自动推导
- **手动编辑保留**：`<!-- manual-analysis-start/end -->` 标记之间的内容在重新生成报告时自动保留
- **模块组配置**：`configs/module_groups.json` 定义 SO 聚类规则和阈值

### 模块组配置

```json
{
  "native_module_groups": [
    {"name": "TN 框架", "patterns": ["libJDSilkTaroNativeOH", "libtaro_native_core", "libSilkTaroKit", "libdong_worker"]},
    {"name": "Taro 框架", "patterns": ["libTaroHarmonyLibraryV8"]},
    {"name": "IJK 媒体", "patterns": ["libijksdl", "libijkplayer", "libavutil"]}
  ],
  "thresholds": {
    "native_total_large_mb": 5,
    "native_single_large_kb": 512,
    "arkts_total_large_kb": 512
  }
}
```

## 采样模式（轻量）

仅采集 hidumper + smaps 内存快照，不采 trace，适用于快速查看内存分布和长时间监控。

```bash
./scripts/memory_analyze.sh --package com.jd.hm.mall --type hidumper-only --duration 60
```

**采样率**：hidumper ~0.53 次/秒（间隔 ~1.9s），smaps ~1.1 次/秒（间隔 ~0.9s）

**输出**：`hidumper_capture.csv`（13 列分类数据）+ `mem_capture.csv`（19 列 smaps 数据）+ `hidumper_analysis.md`（报告）

**适用场景**：快速内存快照、长时间监控、内存趋势观察、初步诊断

**不适用场景**：精确峰值计算、泄漏检测、调用链归属、FD 泄漏检测（以上需事件模式 trace）

**数据校准**：hidumper PSS Total 和 smaps PSS 差异通常 10-20%。需精确进程 PSS 用 smaps，需分类详情用 hidumper。

## 通用规则（三种模式共享）

### 归属帧策略

主报告使用**归属帧**策略确定每条调用链的内存归属：

1. 找到调用栈中的 hook 点（`ohos_malloc_hook*` 所在帧）
2. 取 hook 点前一帧作为归属帧
3. **基础设施库穿透**：如果归属帧是基础设施库，继续往上找，直到找到非基础设施库
4. 该调用链的内存归属于归属帧对应的 SO

### 穿透规则（必须）

**穿透方式**：向更浅处查找（depth < attr_depth）。depth=0 是最外层（调用者），depth=N 是最内层（被调用者）。归属帧是基础设施库时，真正的调用者在更浅处。

**穿透逻辑**：找到 hook 点（depth=H）→ 取前一帧为归属帧（depth=H-1）→ 如果是基础设施库，查找 depth < H-1 的第一个非基础设施库。

**需要穿透的基础设施库**：
- **C/C++ 标准库**：ld-musl, libc++, libc++_shared, libc++_static, libstdc++, libc-sys
- **ArkTS 运行时**：libark_jsruntime, libark_jsoptimizer, libace_napi, stub.an, stateMgmt.abc
- **Hook/调试**：libnative_hook, libdfmalloc
- **设备 HAL**：libdh-linux, libdh-lnxbase, libdh
- **多媒体/系统**：libhmulibs, libappnative
- **事件循环/协程**：libuv, libffrt, libtaskpool, libipc_single
- **系统目录**：/bin/, /lib/, /liblinux/ 下的库, .elf/.ko 文件, /ark-cache/ 下的 .an 文件
- **穿透的函数**：posix_memalign → aligned_alloc, memalign/valloc/pvalloc → aligned_alloc

**不穿透会导致**：业务代码的内存分配错误归因于基础设施库，掩盖真实调用者，误导优化方向。

> 穿透示例和验证数据详见 `references/analysis_paradigm.md`

### entry.hap 的特殊性

由于 ArkTS 应用的调用栈结构（ArkTS → JS Runtime → NAPI → Native SO → malloc），归属帧几乎不会落在 entry.hap 上。

**统计模式**：可采用四维分析模型（`analyze_entry_hap_4d.py`）：
1. 内存影响面（链级去重）
2. 实际分配者分布
3. ArkTS 入口函数聚类
4. Top 5 入口函数的分配者明细

**事件模式**：新 trace_streamer 可解析 .hap 帧和 .ts 符号，支持入口函数分析（`analyze_entry_hap_instant.py`，八维模型）。

### 内存类型映射

| type 值 | 名称 | 说明 | 物理影响 | 参与泄漏分析 |
|---------|------|------|---------|-------------|
| 0 | native_heap | Native 堆内存（malloc） | ✅ 高 - 立即分配物理内存 | ✅ 是 |
| 1 | mmap | 内存映射（无 sub_type） | ⚠️ 低 - 虚拟预留，按需 fault-in | ❌ 否 |
| 2 | file_page_msg | 文件映射消息 | ⚠️ 中 - 虚拟预留，按需分配物理页 | ❌ 否 |
| 3 | memory_using_msg | 内存使用消息 | — 无 - 统计信息 | ❌ 否 |
| 4 | fd | 文件描述符 | — 无 - 事件追踪，不占用内存 | ❌ 否 |
| 5 | thread | 线程 | — 无 - 事件追踪，不占用内存 | ❌ 否 |
| 6 | gpu_vk | GPU 资源（Vulkan） | ✅ 高 | ❌ 否 |
| 7 | gpu_gles | GPU 资源（OpenGL ES） | ✅ 高 | ❌ 否 |
| 8 | gpu_cl | GPU 资源（OpenCL） | ✅ 高 | ❌ 否 |
| 9 | so_size | SO 库大小 | ✅ 高 - 代码段/数据段占用 | ❌ 否（release 语义不同） |
| 10 | arkts_heap | ArkTS 堆内存 | ✅ 高 - ArkTS 堆对象 | ❌ 否（可能与 native_heap 重叠） |
| 11 | js_heap | JS 堆内存 | ✅ 高 | ❌ 否 |
| 12 | kmp_heap | KMP 堆内存 | ✅ 高 | ❌ 否 |
| 13 | rn_heap | React Native 堆内存 | ✅ 高 | ❌ 否 |
| 14 | ashmem | 匿名共享内存 | ✅ 高 - 计入进程 PSS | ❌ 否 |
| 15 | dma | DMA 缓冲区 | ✅ 高 - GPU/多媒体物理内存 | ❌ 否 |

**关于 mmap(anonymous) (type=2)**：

type=2 内部差异巨大，必须按 `sub_type` 展开：

| sub_type 示例 | 含义 | 物理影响 |
|--------------|------|---------|
| `entry.hap` | ArkTS GC 堆（应用主包堆空间预留） | 高 - 按需分配物理页 |
| `hvgr0` | GPU 驱动（图形渲染管线） | 高 |
| `anon_inode:dmabuf` | DMA 缓冲区（GPU/多媒体共享内存） | 高 |

**关于 type 9 (SO loading)**：

SO 加载时 mmap 的代码段/数据段，release 语义不同（dlclose），净增量 = 申请量是正常的，**不代表泄漏**。

**关于 type 10 (arkts_heap) 与 type 0 (malloc) 的重叠**：

type=10 追踪的是 ArkTS 堆上的对象（通过 `RES_ARKTS_HEAP_MASK`），而 ArkTS 运行时底层用 malloc 分配堆空间。两者可能追踪**同一块内存的不同视角**，不应简单相加。

### 库名显示规则

**禁止**：直接使用 `lib.library[-50:]` 或 `lib.library[-60:]` 截断库名，会导致路径前面被截断，显示不完整。

**正确做法**：使用 `_truncate_library_name(library, max_len=60)` 方法：
- 如果路径太长，从前面截断并加省略号
- 尝试在路径分隔符处截断，使显示更清晰
- 例如：`/data/storage/el1/bundle/libs/arm64/libijksdl.so` → `.../libs/arm64/libijksdl.so`

### 过滤规则

**只过滤以下内容**：
- `alloc size(...)` 符号 - hiprofiler 统计模式元数据，非真实分配

**不过滤任何库**：包括 `ld-musl-aarch64.so.1`（系统动态链接器）在内的所有库均计入统计，因为 dlopen、动态链接等操作是真实的内存分配。

## 快速开始

### 事件模式一键分析（推荐）

```bash
# 抓取京东应用内存（事件模式）
./scripts/memory_analyze.sh --package com.jd.hm.mall --duration 90 --config hiprofiler_nativehook_event.txt

# 分析峰值内存
python3 scripts/analyze_peak_memory.py \
    --db output/nativehook_xxx/memory.db \
    --hidumper output/nativehook_xxx/hidumper_memory.csv \
    --output output/nativehook_xxx/peak_memory_report.md
```

### 统计模式分析（备选）

```bash
# 抓取京东应用内存（统计模式）
./scripts/memory_analyze.sh --package com.jd.hm.mall --duration 90 --config hiprofiler_nativehook_stats_old.txt

# 分析内存分配
python3 scripts/analyze_memory_enhanced.py output/nativehook_xxx/memory.db
```

### 已知应用包名

| 应用 | 包名 |
|------|------|
| 京东 | `com.jd.hm.mall` |
| 小红书 | `com.xingin.xhs_hos` |
| 微信 | `com.tencent.wechat` |
| 微博 | `com.sina.weibo.stage` |

## 关键规则（修改脚本前必读）

### 抓取执行规则（严格执行）

**抓取 trace 时必须在前台运行 `memory_analyze.sh`，严禁在后台运行或通过管道过滤输出。**

- **严禁** 用 `&` 后台运行脚本
- **严禁** 用 `grep` 管道过滤脚本输出（用户看不到抓取进度、落盘等待、文件大小等关键提示）
- **必须** 在前台完整执行脚本，让用户实时看到抓取过程的所有提示和进度
- 如果脚本有 `read -p` 交互提示（如"继续抓取当前运行状态？"），用 `echo "y" |` 传入确认，但**不要**用 `grep`/`tail`/`head` 过滤输出

### 事件模式规则

1. **native_hook 表** - 基于 `event_type` 区分 AllocEvent/FreeEvent/MmapEvent 等
2. **峰值检测** - 需要 `hidumper_memory.csv` 提供物理内存峰值
3. **时间对齐** - 通过 `clock_snapshot` 表将 boottime 转换为 realtime
4. **Mmap sub_type 分类** - 按 `sub_type_id` 区分 GPU/app package/SO/ashmem/DMA/anonymous

### 统计模式规则

1. **去重规则** - 使用 `temp_statistic_latest` 临时表，对每个 `(callchain_id, type)` 只保留 id 最大的记录

   **验证**：运行分析脚本时会输出去重信息：
   ```
   去重统计表: 1,209,649 → 935,294 条记录（去重 274,355 条）
   ```

2. **过滤规则** - 只过滤 `alloc size(...)` 符号，不过滤任何库

   **过滤效果示例**：
   ```
   过滤前（原始数据）：
   - 总申请量: 9993.81 MB
   - 净增量: 7027.62 MB
   - Top 1: 1158617 (alloc size, 4096 MB) ← 元数据

   过滤后（真实数据，仅去除 alloc size 元数据）：
   - 总申请量: 5865.81 MB
   - 净增量: 4127.62 MB
   - Top 1: 1465173 (真实调用链, 94 MB)
   - Top SO: ld-musl-aarch64.so.1 (666 MB) ← 系统库，保留
   ```

3. **DMA 过滤和归一化** - 删除 `WriteFileDescriptor`/`CloneNativeBufferHandle` 符号的 DMA 调用链，对包含 `ExtractFromParcel` 的 DMA 调用链按未释放次数归一化

   **DMA is_valid 过滤**：
   
   某些 DMA 调用链是系统级操作，不应该归到业务内存。删除包含以下符号的 DMA (type=15) 调用链：
   - `WriteFileDescriptor`：Parcel 写 FD 时产生的 DMA 分配，系统级操作
   - `CloneNativeBufferHandle`：Buffer clone 操作，Parcel unmarsh 时多次 clone
   
   ```sql
   DELETE FROM temp_statistic_latest
   WHERE type = 15
     AND callchain_id IN (
         SELECT DISTINCT nhf.callchain_id
         FROM native_hook_frame nhf
         JOIN data_dict dd ON nhf.symbol_id = dd.id
         WHERE dd.data LIKE '%WriteFileDescriptor%'
            OR dd.data LIKE '%CloneNativeBufferHandle%'
     )
   ```

   **DMA 归一化**：
   
   DMA buffer 可能被多次 clone，同一个 callchain 对应多个 buffer 实例。如果不归一化，heap_size 会被重复计算。
   
   ```sql
   UPDATE temp_statistic_latest
   SET 
       apply_size = CAST(apply_size AS REAL) / (apply_count - release_count),
       release_size = CAST(release_size AS REAL) / (apply_count - release_count)
   WHERE type = 15  -- DMA
     AND apply_count > release_count
     AND callchain_id IN (
         SELECT DISTINCT callchain_id
         FROM native_hook_frame
         WHERE symbol_id IN (
             SELECT id FROM data_dict
             WHERE data LIKE '%ExtractFromParcel%'
         )
     )
   ```
   
   **归一化后的含义**：heap_size 表示"每个未释放 buffer 的平均大小"，便于跨 callchain 比较。

### 常见陷阱

#### 不要直接查询 native_hook_statistic（统计模式）

**错误**：
```python
cursor.execute("SELECT SUM(apply_size) FROM native_hook_statistic WHERE type = 0")
```

**正确**：
```python
cursor.execute("SELECT SUM(apply_size) FROM temp_statistic_latest WHERE type = 0")
```

#### 不要过滤 ld-musl

**错误**：
```python
if 'ld-musl-aarch64.so.1' in library_path:
    return True  # 过滤掉
```

**正确**：
```python
# ld-musl 是真实内存分配，不过滤，但需要穿透
if self._should_penetrate(library_path):
    # 穿透到真正的调用者
```

#### 不要硬编码内存类型名称

**错误**：
```python
if type_id == 10:
    type_name = "arkts_heap"
```

**正确**：
```python
type_info = self.MEMORY_TYPE_INFO.get(type_id, {})
type_name = type_info.get('name', f'unknown({type_id})')
```

#### 不要假设净增量就是泄漏

**错误**：
```python
if net_increase > 0:
    report.append("⚠️ 内存泄漏")
```

**正确**：
```python
# 只有 type=0 (native_heap) 的未释放调用链才可能是泄漏
if type_id == 0 and release_rate == 0:
    report.append("⚠️ 可能内存泄漏")
```

#### 不要混合不同语义的内存类型

**问题**：`get_library_memory_stats()` 默认只统计堆内存类型（0, 10-15），避免混合不同语义的内存类型。

**正确**：
```python
# 默认只统计堆内存类型
lib_stats = analyzer.get_library_memory_stats()  # memory_types=[0, 10, 11, 12, 13, 14, 15]

# 如果需要统计所有类型，显式指定
lib_stats = analyzer.get_library_memory_stats(memory_types=list(range(16)))
```

> **AllocEvent 归因分析经验**（最外层帧策略、libc++_shared 处理、trace vs native_heap_pss 对账、大数据量 SQL 性能）详见 `references/native_heap_analysis_experience.md`

> **ArkTS func_main_0 分析经验**（ConstantPool 大小公式、sendable 缓存禁用、TaskPool worker 不共享常量池、释放率必须地址匹配、func_main_0 两种角色）详见 `references/arkts_func_main_0_experience.md`

> **Native 堆泄漏分析经验**（泄漏分类方法论、口径差异排查、已知泄漏剔除、跨模块所有权转移、常见泄漏 SO 模式、NAPI 引用泄漏、高频记录关联性）详见 `references/native_leak_analysis_experience.md`

> **ArkTS 堆快照泄漏分析经验**（VC 指纹检测、6 条泄漏原则、箭头函数捕获 this 反模式、5 种泄漏模式、6 桶分类法、VM Internal 细分、修复指南方法论）详见 `references/arkts_heap_leak_patterns.md`

## 配置文件说明

### 事件模式配置（推荐）

见上文"事件模式 - 配置文件"章节。

### 统计模式配置

`hiprofiler_nativehook_stats_old.txt`：
- 追踪 native_heap + arkts_heap + js_heap + ashmem + dma + mmap
- `statistics_interval: 5`
- `max_stack_depth: 50`
- `js_stack_report: 1`
- `restrace_tag`: SO/ashmem/dma/arkts_heap/js_heap/kmp_heap/fd/thread

### 其他配置文件

- `hiprofiler_ftrace_0100.txt` - ftrace 系统追踪配置

## 脚本功能说明

### Shell 脚本

| 脚本 | 作用 | 使用场景 |
|------|------|----------|
| **`memory_analyze.sh`** | **一键分析脚本** - 抓取 + 解析 + 分析完整流程 | **推荐优先使用** |
| `capture_trace.sh` | 单独抓取 trace 文件 | 仅需抓取，不自动解析 |
| `parse_trace.sh` | 单独解析 htrace 为 SQLite | 已有 trace 文件，只需解析 |
| `capture_mem_device.sh` | 并行内存监控 | 采集 hidumper/smaps 数据 |
| `capture_hidumper.sh` | 单独采集 hidumper 数据 | 仅需 hidumper 数据 |
| `capture_gpumem_device.sh` | 采集 /proc/gpumem_process_info | GPU 显存 device/host/external 三分 |
| `capture_screen.sh` | 屏幕截屏采集 | 采集期间同步截屏（--screen 时使用） |
| `gpu_analyze.sh` | GPU 内存分析流程 | 分析 Vulkan/OpenGL ES 等 GPU 资源 |

### Python 脚本

| 脚本 | 作用 | 输入 | 输出 |
|------|------|------|------|
| **`analyze_peak_memory.py`** | **峰值内存分析（事件模式）** - 峰值检测 + 多维度分解 + 深度报告 | memory.db + hidumper.csv | peak_memory_report.md |
| **`analyze_memory_enhanced.py`** | **内存分析（统计模式）** - 按 SO 聚合、区分内存类型、生成报告 | memory.db | analysis_report.md |
| **`analyze_entry_hap_instant.py`** | **entry.hap 八维分析（事件模式）** - 模块聚合 + 入口函数分配者 + 优化建议 | memory.db | entry_hap_report.md |
| `align_screen_timestamps.py` | 截屏时间戳对齐 | memory.db + screen_capture/ | timestamps.csv |
| `analyze_screens.py` | 截图场景分析流水线（帧差异/场景切换/滑动检测/vision agent/趋势图） | screen_capture/ + hidumper.csv | screen_analysis.json + scene_annotations.json + memory_trend_with_scenes.png |
| `analyze_outer_attribution.py` | AllocEvent 归因分析（最外层帧 + 三方库优先） | memory.db + hidumper.csv | alloc_attribution_app_lib.md |
| **`analyze_attribution.py`** | **归因聚类分析报告** - 模块组聚类 + 显著调用链 + 深度拆解 + 优化结论 + filepage/SO/Swap | memory.db + hidumper.csv + smaps_detail.csv | attribution_cluster_report.md |
| `analyze_entry_hap_4d.py` | entry.hap 四维分析（统计模式） | memory.db | entry_hap_4d_report.md |
| `parse_gpumem_raw.py` | 解析 gpumem 原始数据为 CSV | gpumem_raw.txt | gpumem_capture.csv + gpumem_channels.csv |
| `capture_dmabuf_device.sh` | 采集 /proc/process_dmabuf_info（设备端，间隔 5 秒） | 设备端运行 | dmabuf_raw.txt |
| `parse_dmabuf.py` | 解析 dmabuf 原始数据为 CSV（ino 去重 + ArkWeb 分析） | dmabuf_raw.txt | dmabuf_summary.csv + dmabuf_detail.csv + dmabuf_by_process.csv + dmabuf_web_components.csv |
| `analyze_dmabuf.py` | DMA 分析报告（支持单独执行，不需要 trace） | dmabuf_raw.txt | dmabuf_analysis.md |
| `get_image_info.py` | 图片 dump 抓取工具（开关+拉取+清理） | 设备端 .dat 文件 | dat_files/ 目录 |
| `convert_image_dump.py` | 图片 dump 转换工具（.dat → PNG） | dat_files/ 目录 | preview/ 目录 |
| `analyze_hidumper.py` | hidumper/smaps vs trace 峰值对比 | hidumper.csv + smaps.csv + memory.db | peak_comparison_report.md |
| `analyze_gpu_memory.py` | GPU 内存分析 | gpu.db | gpu_report.md |
| `analyze_taro_js.py` | Taro JS 线程性能分析 | ftrace.db | taro_js_report.md |
| `analyze_thread_overlap.py` | 线程状态重叠分析 | ftrace.db | thread_overlap_report.md |
| `analyze_blocking_rate.py` | 单样本阻塞率分析 | ftrace.db | blocking_rate_report.md |
| `batch_blocking_analysis.py` | 批量阻塞率分析 | parsed_dbs 目录 | batch_blocking_report.md |
| `symbolize.py` | 符号化偏移地址 | memory.db + so | 符号化结果 |
| `collect_so_files.py` | SO 文件收集上传 | 本地目录 | 上传到设备 |

### 脚本调用关系

```
memory_analyze.sh（一键流程，推荐）
    ├── capture_trace.sh（抓取）→ memory.htrace
    ├── capture_mem_device.sh（并行内存监控）→ hidumper_memory.csv + smaps_memory.csv
    ├── parse_trace.sh（解析）→ memory.db
    └── analyze_memory_enhanced.py（统计模式分析）→ analysis_report.md

事件模式分析流程：
    memory_analyze.sh（抓取 + 解析）
    ├── analyze_peak_memory.py（峰值分析）→ peak_memory_report.md
    │   ├── --deep-dive callchain → call_chain_report.md
    │   ├── --deep-dive timeseries → time_series_report.md + time_series_data.csv
    │   └── --deep-dive fd → fd_report.md
    ├── analyze_entry_hap_instant.py（entry.hap 分析）→ entry_hap_report.md
    └── analyze_attribution.py（归因聚类分析）→ attribution_cluster_report.md
        └── --smaps-detail smaps_detail.csv（filepage/SO/Swap 分析）
```

## 目录结构

```
harmonyos-memory-analyzer-enhanced/
├── SKILL.md              # 本文档
├── scripts/              # 分析脚本
│   ├── memory_analyze.sh           # 一键分析脚本（推荐优先使用）
│   ├── capture_trace.sh            # 单独抓取 trace
│   ├── parse_trace.sh              # 单独解析 trace
│   ├── capture_mem_device.sh       # 并行内存监控
│   ├── capture_hidumper.sh         # 单独采集 hidumper
│   ├── capture_screen.sh           # 屏幕截屏采集（--screen 时使用）
│   ├── align_screen_timestamps.py  # 截屏时间戳对齐（设备时间 → rel_sec）
│   ├── analyze_screens.py          # 截图场景分析流水线（帧差异/场景切换/滑动检测/vision agent/趋势图）
│   ├── analyze_peak_memory.py      # 峰值内存分析（事件模式）
│   ├── analyze_memory_enhanced.py  # 内存数据分析（统计模式）
│   ├── analyze_entry_hap_instant.py # entry.hap 八维分析（事件模式）
│   ├── analyze_entry_hap_4d.py     # entry.hap 四维分析（统计模式）
│   ├── analyze_gpu_memory.py       # GPU 内存分析
│   ├── analyze_taro_js.py          # Taro JS 线程性能分析
│   ├── analyze_blocking_rate.py   # 单样本阻塞率分析
│   ├── batch_blocking_analysis.py # 批量阻塞率分析（多组对比）
│   ├── symbolize.py                # 符号化工具
│   └── collect_so_files.py         # SO 文件收集上传
├── configs/              # hiprofiler 配置文件
│   ├── hiprofiler_nativehook_event.txt     # 事件模式配置（推荐）
│   ├── hiprofiler_nativehook_stats_old.txt # 统计模式配置
│   └── hiprofiler_ftrace_0100.txt          # ftrace 系统追踪
├── tools/                # 工具二进制（按平台组织）
│   ├── mac/
│   │   └── trace_streamer          # macOS 版本
│   ├── linux/
│   │   └── trace_streamer          # Linux 版本
│   └── windows/
│       └── trace_streamer.exe      # Windows 版本
├── docs/                 # 详细文档
│   └── JS_BLOCKING_ANALYSIS.md     # JS阻塞分析流程文档
├── output/               # 输出目录（自动创建）
│   └── <type>_<timestamp>/
│       ├── memory.htrace
│       ├── memory.db
│       ├── hidumper_memory.csv
│       ├── smaps_memory.csv
│       ├── gpumem_raw.txt             # GPU 显存原始数据
│       ├── gpumem_capture.csv         # GPU 显存 summary (device/host/external)
│       ├── gpumem_channels.csv        # GPU 显存 channel 明细
│       ├── dmabuf_raw.txt             # DMA buffer 原始数据（--dmabuf 时生成）
│       ├── dmabuf_summary.csv         # DMA 按 buf_type 汇总
│       ├── dmabuf_detail.csv           # DMA buffer 明细
│       ├── dmabuf_by_process.csv      # DMA 按进程汇总
│       ├── dmabuf_web_components.csv   # Web 组件分析
│       ├── dmabuf_analysis.md         # DMA 分析报告
│       ├── screen_capture/            # 屏幕截屏（--screen 时生成）
│       │   ├── frames/                # 截屏帧（JPEG 格式）
│       │   ├── raw_timestamps.csv     # 原始时间戳（设备时间）
│       │   └── timestamps.csv         # 对齐后的时间戳（rel_sec）
│       ├── peak_memory_report.md   # 事件模式报告
│       ├── analysis_report.md      # 统计模式报告
│       ├── attribution_report.md   # 归因报告
│       ├── attribution_cluster_report.md  # 归因聚类报告
│       └── entry_hap_4d_report.md
└── references/           # 参考文档
    ├── memory_queries.sql
    ├── gpu_analysis_template.md    # GPU 内存深度分析报告模板
    ├── dmabuf_analysis_experience.md  # DMA buffer 分析经验
    └── docs/
```

## 单个 SO 深度分析

使用 `--so <库名>` 参数分析特定 SO 时，遵循 `references/so_analysis_guide.md` 中的分析规则和报告格式。

```bash
python3 scripts/analyze_memory_enhanced.py memory.db --so libkmp.so -o libkmp_report.md
```

## 分析报告格式

### 事件模式报告

见上文"事件模式 - 主报告结构"章节。

### 统计模式报告

由 `analyze_memory_enhanced.py` 生成，按用途分层：总览 → 堆内存分析 → 系统资源 → 泄漏检测 → 待符号化库清单。

## 故障排查

### Q: 数据库有数据但分析显示为空？

检查配置中的 `statistics_interval` 参数：
- 设置了统计间隔 → 数据在 `native_hook_statistic` 表
- 未设置统计间隔 → 数据在 `native_hook` 表

### Q: hiprofiler 抓取失败？

1. 检查 hiprofilerd 服务状态
2. 杀掉残留进程：`hdc shell "killall hiprofilerd hiprofiler_cmd"`
3. 重新执行抓取

### Q: 调用栈显示为偏移地址？

说明该 so 缺少符号表，需要：
1. 获取带符号表的 so 文件（通常在编译输出目录的 unstripped/ 目录）
2. 使用 `symbolize.py` 脚本进行符号化

### Q: gpumem 数据为空？

1. 确认设备是 root 版本（`/proc/gpumem_process_info` 需要 root 权限）
2. 确认设备有 GPU 驱动（hvgr），部分模拟器无 GPU 驱动则文件不存在
3. 手动验证：`hdc shell "cat /proc/gpumem_process_info | head -20"`
4. 如果文件存在但解析为空，检查 raw 文件中的 timestamp 格式是否正确（应为 `===SAMPLE_TS:毫秒===`）

### 何时使用 DMA buffer 分析

当出现以下场景时，建议使用 `--dmabuf` 或单独执行 `analyze_dmabuf.py`：

1. **hidumper Graph/Dma 占比高**（>50 MB）→ 需要拆解 DMA 构成
2. **应用包含 WebView** → 需要分析 Web 组件的 DMA 开销（web-surface-id 分组）
3. **视频/直播场景** → hw-video-decoder buffer 可能是最大消耗
4. **页面切换后内存不回落** → 可能是 last_buffer 未释放
5. **多 Web 组件并存** → 检查是否需要设置 Inactive
6. **ION/DMA 与 trace 不一致** → 用 dmabuf_info 做物理 DMA 交叉验证

```bash
# 集成抓取
./memory_analyze.sh -p com.example.app -d 60 --dmabuf

# 单独使用（不采 trace）
hdc shell "cat /proc/process_dmabuf_info" > dmabuf_raw.txt
python3 scripts/analyze_dmabuf.py -i dmabuf_raw.txt -o dmabuf_analysis.md
```

DMA 分析报告包含：总览（ino 去重物理 DMA）、按 buf_type 汇总、ArkWeb 组件计数（多组件告警设置 Inactive）、last_buffer 检测、共享 buffer 分析、趋势分析。

详细方法参考 `references/dmabuf_analysis_experience.md`。

### 图片内存 Dump 分析

当分析中发现 `Create PixelMap` 或 `EXTRawData` 占比较高时（smaps filepage other），可使用图片 dump 工具深入分析图片解码情况。

**不集成到采 trace 脚本中，作为独立工具使用。**

```bash
# 1. 开启图片 dump 开关
python3 scripts/get_image_info.py --package com.example.app --enable-dump

# 2. 操作应用（手动在设备上操作目标场景）

# 3. 拉取 .dat 文件
python3 scripts/get_image_info.py --package com.example.app

# 4. 转换 .dat 为 PNG 预览
python3 scripts/convert_image_dump.py --input output/image_dump_xxx/dat_files

# 5. 分析完后关闭 dump 开关
python3 scripts/get_image_info.py --disable-dump
```

**关键分析点**：
- **重复解码检测**：同一 `imageId` 被多次解码 → 缓存未命中
- **图片大小分布**：哪些图片占用最多内存
- **主线程解码**：`allocator_type=1` 表示主线程解码 → UI 卡顿风险
- **beforeEncode 截图**：全屏截图（13 MB/张），检查是否有不必要的截图
- **.dat 文件是累积的**：不会随 PixelMap 释放而删除，一次拉取即可
- **pixelMap vs data**：pixelMap = 解码后像素数据，data = 压缩源数据（JPEG/PNG）

**触发场景**：当 smaps 中 `Create PixelMap` > 30 MB 或 `EXTRawData` > 10 MB 时，建议执行图片 dump 分析。

## 已知问题

### hiprofiler 抓取阶段卡死

**问题描述**：

多次抓取中，`hiprofiler_cmd` 在 `StopSession` 阶段卡死，`native_daemon` 进程 CPU 占用 99%，导致脚本无限等待。

**根本原因**：

1. 抓取时长结束后，`hiprofiler_cmd` 发送 StopSession 信号
2. 负责收集 trace 数据的 `native_daemon` 进程在停止/清理阶段异常
3. 当前脚本没有超时保护机制

**临时解决方案**：

手动 kill 残留进程后重新抓取：

```bash
hdc shell "killall hiprofilerd hiprofiler_cmd native_daemon"
```

**待改进**：

- 为 `hiprofiler_cmd` 命令添加超时保护
- 实现自动检测卡死并恢复的机制
- 抓取前预清理残留进程

### hiprofiler 落盘阶段无限等待（2026-06-25 复现，已修复）

**问题描述**：

微信事件模式 70s 抓取，trace 文件已生成（1.2G，大小稳定），但 `hiprofiler_cmd` 进程不退出，脚本在「等待 hiprofiler 落盘」阶段无限循环（已等待 384+ 秒），最终超时。

与上面的卡死问题不同：**trace 文件已完整写入且大小稳定**，但 `hiprofiler_cmd` 进程本身不退出。脚本通过 `ps -ef | grep hiprofiler_cmd` 检测进程是否存在，进程一直在，导致死循环。

**根因**：

`hiprofiler_cmd` 在 StopSession/DestroySession 后进程不自动退出（`-k` 参数 keep alive），脚本只在进程消失后继续，但进程永远不消失。

**修复方案**（已实施）：

1. 落盘等待循环中，文件大小连续 3 次稳定后，主动 `killall hiprofiler_cmd` 并继续
2. 增加 120 秒超时兜底，超时后也主动 kill 并继续
3. capture 阶段的落盘等待也增加 180 秒超时

## 线程状态重叠分析

用于分析主线程与 JS 线程的并行执行、等待情况，帮助识别性能瓶颈。

### 使用方法

**查找目标线程 tid**：

```bash
# 查找主线程（is_main_thread=1）
sqlite3 memory.db "SELECT tid, name FROM thread WHERE name LIKE '%应用名%' AND is_main_thread=1"

# 查找 TARO_JS 线程
sqlite3 memory.db "SELECT tid, name FROM thread WHERE name LIKE '%TARO_JS%'"
```

**运行分析脚本**：

```bash
python3 scripts/analyze_thread_overlap.py memory.db \
    --main 52646 \
    --js 1184 \
    --output thread_overlap_report.md
```

### 分析内容

脚本会输出以下分析结果：

1. **线程状态分布** - 各线程 Sleeping、Running、Runnable 状态占比
2. **状态重叠分析** - 主线程与 JS 线程各状态组合的时长
3. **时间分布可视化** - Trace 总时长的组成分解
4. **关键发现** - 自动识别的性能问题
5. **优化建议** - 针对性的性能优化建议

### 状态重叠解读

| 场景 | 含义 | 优化方向 |
|------|------|----------|
| 主线程 Sleeping + JS Running | JS 独占执行，主线程等待 | 减少 JS 函数耗时 |
| 主线程 Running + JS Sleeping | 主线程独占，JS 等待 | 优化 Native 处理 |
| 两者同时 Running | 真正并行执行 | 确保多核 CPU 利用 |
| 两者同时 Sleeping | 整体空闲 | 检查是否有阻塞等待 |
| Runnable 时间长 | 调度竞争 | 减少 CPU 竞争或提高优先级 |

## Taro JS 线程阻塞分析

用于分析 TARO_JS 线程对京东主线程的阻塞情况，支持批量对比分析。

### 分析方法

**阻塞定义**: 主线程 Sleeping 且 JS线程 Running 的重叠时间，即主线程被JS执行阻塞无法处理其他任务。

**锚点**: `DispatchTouchEvent type=1` 点击事件（手指抬起）。

**窗口**: 锚点后指定时长（如1.5秒、2秒）。

### 快速分析

```bash
# 1. 批量解析trace文件
./scripts/batch_parse_traces.sh /path/to/taro_base_trace
./scripts/batch_parse_traces.sh /path/to/taro_dongjs_base_trace

# 2. 批量阻塞分析（1.5秒窗口）
python3 scripts/batch_blocking_analysis.py \
    --base-dir /path/to/taro_base_trace/parsed_dbs \
    --dongjs-dir /path/to/taro_dongjs_base_trace/parsed_dbs \
    --window 1.5 \
    --output batch_blocking_report.md
```

### 输出内容

- 各 trace 详细结果（阻塞率、阻塞时间、各场景占比）
- 统计指标（平均值、标准差、最小值、最大值）
- 两版本对比汇总
- 平均阻塞时间对比

### 详细文档

完整分析流程、SQL模板、已分析数据汇总见 `docs/JS_BLOCKING_ANALYSIS.md`。

## 提示词示例

### 事件模式（全流程）

```
帮我抓取京东应用的内存数据，用事件模式，60秒，然后做峰值分析
```

```
用事件模式抓取 com.example.app 的 Native Memory，时长 30 秒
```

```
抓取并分析鸿蒙应用的内存峰值，生成深度报告
```

### 带屏幕截屏的采集

```
帮我抓取微信的内存数据，用事件模式，70秒，同时截屏
```

```
用事件模式抓取抖音的内存，60秒，开启屏幕截屏同步
```

```
采集京东应用的内存 trace，70秒，带截屏，方便看操作场景
```

### 统计模式

```
用统计模式分析京东应用的内存分配热点
```

```
分析 entry.hap 的四维内存分布
```

### 采样模式（快速内存快照）

```
用采样模式针对京东采集hidumper信息，时长60s
```

```
用hidumper-only模式采集小红书内存数据，60秒
```

```
帮我抓一下微信的内存快照，不采trace，只要hidumper和smaps，30秒
```

```
快速看一下抖音当前内存分布，hidumper模式，20秒
```

### 单个 SO 深度分析

```
深度分析 libJDSilkTaroNativeOH.so 的内存占用和调用链
```

```
分析 libkmp.so 在 output/nativehook_xxx/memory.db 中的内存分配详情
```

## 依赖工具

- `hdc`: 鸿蒙调试工具
- `trace_streamer`: htrace 转换工具
- `sqlite3`: 数据库查询
- `Python 3.x`: 分析脚本运行环境
- `addr2line` / `llvm-symbolizer`: 符号化工具（可选）

## 扩展阅读

详细的分析报告示例见 `references/analysis_report_example.md`。
# 鸿蒙应用 Trace 抓取和分析工具

用于抓取和分析鸿蒙应用的 Native Memory 和 Ftrace 数据，支持精确峰值分析和内存泄漏检测。

## 功能特性

- **事件模式（推荐）** - 逐事件记录内存分配/释放，精确计算峰值和泄漏
- **采样模式** - 仅采集 hidumper + smaps 内存快照，不采 trace，低开销快速查看内存分布
- **数据模式** - 轻量级模式，只采集 hidumper + smaps 数据并生成趋势图，适合快速查看内存趋势
- **峰值分析** - 结合 hidumper 时间序列，定位峰值时刻并多维度分解
- **智能穿透归属** - 自动穿透基础设施库（libc++、ld-musl、libuv、libffrt 等），定位真正的业务调用者
- **归因分析** - 多维度内存归因（Native Heap → 应用 SO，ARKTS Heap → 包+函数），含差距分析
- **深度报告** - 调用链分析、时间序列曲线、FD 泄漏检测
- **屏幕截屏同步** - 采集期间同步截屏（~3FPS），生成时间对齐的截屏帧，便于关联内存事件与用户操作
- **Ftrace 抓取归档** - 抓取 Ftrace 系统追踪数据并归档
- **符号缺失检测** - 自动识别需要符号化的库并提供解决方案
- **单个 SO 深度分析** - 分析指定 SO 的内存分配详情

### 最新改进（2026-07-03）

- **归因分析模式**：新增 `--attribution` 参数，生成 10 章节归因报告（Native/ARKTS/ION/GPU/JS/filepage/SO映射/Swap/差距分析）
- **批量查询优化**：调用链帧查询从 540s 优化到 40s（13.5x 提速）
- **smaps 解析修复**：修复 `anon_inode:` 映射丢失（E023, -215MB）和含空格名称截断（E024, -33MB）
- **Swap 内存分析**：从 smaps 提取 Swap 数据，与 hidumper 对比验证（差距 < 3%）
- **文档重组**：`docs/` 迁移到 `references/`，统一知识库管理

## 快速开始

### 提示词示例

#### 全流程（抓取 + 分析）

```
帮我抓取京东应用的内存数据，用事件模式，60秒，然后做峰值分析
```

```
用事件模式抓取 com.example.app 的 Native Memory，时长 30 秒
```

```
抓取并分析鸿蒙应用的内存峰值，生成深度报告
```

#### 归因分析

```
帮我抓取京东应用的内存数据，用事件模式，60秒，启用归因分析
```

```
用事件模式抓取小红书内存，60秒，--attribution，看看各包分配了多少
```

#### 带屏幕截屏的采集

```
帮我抓取微信的内存数据，用事件模式，70秒，同时截屏
```

#### 单个 SO 深度分析

```
深度分析 libJDSilkTaroNativeOH.so 的内存占用和调用链
```

#### DMA buffer 分析

```
帮我抓取京东应用的内存数据，用事件模式，60秒，同时采集 DMA buffer 信息
```

```
抓取 com.example.app 的内存数据，60秒，--dmabuf，看看 DMA 和 Web 组件的情况
```

单独使用 DMA 分析（不采 trace）：

```
帮我采集当前设备的 DMA buffer 信息，分析 Web 组件和视频解码的内存占用
```

#### 图片内存 Dump 分析

当发现 `Create PixelMap` 或 `EXTRawData` 内存占比较高时，可启用图片 dump 进行深入分析：

```
分析图片内存占用，启用图片 dump 抓取，看看有没有重复解码
```

```
帮我开启图片 dump，操作一下首页滑动，然后拉取 dump 文件分析
```

#### 采样模式（快速内存快照）

```
用采样模式针对京东采集hidumper信息，时长60s
```

```
帮我抓一下微信的内存快照，不采trace，只要hidumper和smaps，30秒
```

#### 数据模式（轻量级趋势图）

```
用数据模式测试小红书30s
```

```
帮我用数据模式抓一下微信的内存趋势，30秒
```

---

### 环境要求

- macOS / Linux / Windows
- Python 3.x
- hdc（鸿蒙调试工具）
- 已连接的鸿蒙设备
- **设备必须是 root 版本**（需要 root 权限才能采集 Native Memory Trace）
- **需要推送 DFX 小包到设备**（用于 hiprofiler 数据采集）

> **限制说明**：  
> - Native Memory Trace 采集需要设备具有 root 权限，普通用户版本设备无法使用  
> - 使用前需确保已将 DFX 小包推送到设备，否则采集的数据偏少

### 安装

```bash
git clone https://gitcode.com/hdcck/harmonyos-memory-analyzer.git
cd harmonyos-memory-analyzer
chmod +x scripts/*.sh scripts/*.py
```

### 一键抓取和分析（事件模式）

```bash
# 使用事件模式配置（statistics_interval=0）
# 注意：脚本会自动将配置文件中的 process_name 替换为 --package 指定的包名
./scripts/memory_analyze.sh --package com.jd.hm.mall --duration 60 --config hiprofiler_nativehook_event.txt

# 或使用默认配置（交互式选择）
./scripts/memory_analyze.sh --package com.jd.hm.mall --duration 60

# 启用归因分析（并行执行峰值分析 + 归因分析）
./scripts/memory_analyze.sh --package com.jd.hm.mall --duration 60 --attribution
```

**说明**：
- 配置文件 `configs/hiprofiler_nativehook_event.txt` 中的 `process_name` 字段会被脚本自动替换为 `--package` 参数指定的包名
- 无需手动编辑配置文件，只需指定 `--package` 参数即可
- 配置文件中的其他参数（如 `statistics_interval: 0`、`max_stack_depth: 50` 等）保持不变

### Windows 用户

`.sh` 脚本无法直接在 PowerShell 中执行，请使用以下方式之一：

**Git Bash（推荐）**：项目目录右键 → Git Bash Here，然后：
```bash
bash scripts/memory_analyze.sh -p com.example.app -d 60
```

**WSL**：
```bash
wsl bash /mnt/c/path/to/harmonyos-memory-analyzer/scripts/memory_analyze.sh -p com.example.app -d 60
```

### 屏幕截屏同步（可选）

```bash
# 采集内存数据的同时截取设备屏幕（约 3 FPS）
./scripts/memory_analyze.sh --package com.tencent.wechat --duration 70 --screen
```

**特点**：
- 采集期间自动截取设备屏幕，生成时间对齐的截屏帧
- 截屏帧的时间戳与 trace 事件使用同一时间轴（rel_sec）
- 便于关联内存事件与用户操作场景
- 输出目录包含 `screen_capture/` 子目录，内含截屏帧和时间戳 CSV

**查看特定时间点的截屏**：
```bash
# 查找峰值时刻（如 50.5 秒）对应的截屏帧
python3 scripts/align_screen_timestamps.py \
    --db output/nativehook_xxx/memory.db \
    --screen-dir output/nativehook_xxx/screen_capture \
    --lookup 50.5
```

### 数据模式（轻量级趋势图）

```bash
# 使用数据模式，只采集 hidumper + smaps，生成趋势图
./scripts/memory_analyze.sh --package com.xingin.xhs_hos --duration 30 --type data
```

**特点**：
- 不采集 trace，不生成 memory.db
- 自动生成 PSS 趋势图（含峰值标记）
- 适合快速查看内存趋势

### 峰值分析

```bash
# 生成主报告（包含穿透归属分析）
python3 scripts/analyze_peak_memory.py \
    --db output/nativehook_xxx/memory.db \
    --hidumper output/nativehook_xxx/mem_capture.csv \
    --output output/nativehook_xxx/peak_memory_report.md

# 生成主报告 + 全部深度报告（调用链、时间序列、FD 泄漏）
python3 scripts/analyze_peak_memory.py \
    --db output/nativehook_xxx/memory.db \
    --hidumper output/nativehook_xxx/mem_capture.csv \
    --output output/nativehook_xxx/peak_memory_report.md \
    --deep-dive all
```

### 单个 SO 深度分析

```bash
# 分析特定 SO 的内存分配详情
python3 scripts/analyze_single_so.py \
    --db output/nativehook_xxx/memory.db \
    --so libace_compatible.z.so \
    --output output/nativehook_xxx/libace_compatible_analysis.md

# 分析多个 SO
python3 scripts/analyze_single_so.py \
    --db output/nativehook_xxx/memory.db \
    --so libhdi.z.so,libace_napi.z.so \
    --output output/nativehook_xxx/so_analysis.md
```

### 命令行参数

```
memory_analyze.sh:
  --package, -p <包名>    目标应用包名（必需）
  --duration, -d <秒>     抓取时长（默认: 20）
  --config, -c <文件名>   配置文件名（推荐: hiprofiler_nativehook_event.txt）
  --type, -t <类型>       抓取类型: nativehook、ftrace、hidumper-only 或 data（默认: nativehook）
  --output, -o <目录名>   输出目录名（可选）
  --screen                采集期间同步截屏（约 3 FPS），生成时间对齐的截屏帧
  --attribution           启用归因分析（仅事件模式，并行生成 attribution_report.md）

analyze_peak_memory.py:
  --db <路径>             memory.db 数据库路径（必需）
  --hidumper <路径>       mem_capture.csv 路径（必需，smaps 数据）
  --hidumper-detail <路径> hidumper_capture.csv 路径（可选，详细内存分类）
  --output <路径>         输出报告路径
  --peak-strategy         峰值策略: pss_max | anon_max | smoothed
  --deep-dive             深度报告: callchain | timeseries | fd | all

align_screen_timestamps.py:
  --db <路径>             memory.db 数据库路径（必需）
  --screen-dir <路径>     screen_capture 目录路径（必需）
  --lookup <rel_sec>      查找指定 rel_sec 对应的截屏帧（可多个）
```

## 穿透归属逻辑

本工具使用智能穿透归属逻辑，自动穿透基础设施库，定位真正的业务调用者：

### 穿透规则

1. **找到 hook 点**：定位 `ohos_malloc_hook` 或 `libnative_hook` 所在的 depth
2. **确定归属帧**：取 hook 点前一帧（depth - 1）作为归属帧
3. **穿透基础设施库**：如果归属帧是基础设施库，查找 **depth < H-1** 的第一个非基础设施库
4. **归属到业务库**：该调用链的内存归属于穿透后的帧

### 基础设施库列表

以下库会被穿透，归属到更上层的业务调用者：

- **系统 C/C++ 标准库**：`ld-musl-aarch64.so`、`libc++.so`、`libc++_shared.so`
- **ArkTS 运行时**：`libark_jsruntime.so`、`libace_napi.z.so`、`stub.an`
- **事件循环和协程框架**：`libuv.so`、`libffrt.so`、`libtaskpool.z.so`
- **Native Hook 和调试**：`libnative_hook.z.so`、`libdfmalloc.z.so`
- **设备硬件抽象层**：`libdh-linux.so`、`libhmulibs.so`
- **系统目录下的基础库**：`/bin/`、`/lib/`、`/liblinux/` 目录下的库

### 穿透示例

```
调用栈：
depth 0: libark_jsruntime.so (ArkTS runtime)
depth 1-12: stub.an / unknown (ArkTS 字节码)
depth 13: libace_napi.z.so (NAPI 回调)
depth 14-15: libtaskpool.z.so (TaskPool)
depth 16-17: ld-musl (基础设施)
depth 18-19: libtaskpool.z.so (TaskPool)
depth 20-22: libuv.so (uv_run, uv__loop_close)
depth 23: libtaskpool.z.so
depth 24: libc++.so (operator new) ← 归属帧（基础设施）
depth 25: libnative_hook (hook 点)

穿透过程：
1. hook 点：depth=25
2. 归属帧：depth=24 (libc++，基础设施)
3. 穿透：查找 depth < 24 的非基础设施库
   - depth 23: libtaskpool.z.so（基础设施）→ 继续穿透
   - depth 22: libuv.so（基础设施）→ 继续穿透
   - depth 13: libace_napi.z.so（基础设施）→ 继续穿透
   - depth 0: libark_jsruntime.so（基础设施）→ 继续穿透
   - 最终归属到更上层的业务调用者
```

## 四种模式

| 对比项 | 事件模式（推荐） | 统计模式 | 采样模式 | 数据模式 |
|--------|-----------------|---------|---------|---------|
| 配置 | `statistics_interval: 0` | `statistics_interval: 10` | 无需配置 | 无需配置 |
| 数据表 | `native_hook` | `native_hook_statistic` | CSV 文件 | CSV 文件 |
| 精确峰值 | ✅ 配合 hidumper | ❌ 无法计算 | ⚠️ 仅系统级快照 | ⚠️ 仅系统级快照 |
| 泄漏检测 | ✅ Free 事件可见 | ❌ 跨时间释放不可见 | ❌ 不支持 | ❌ 不支持 |
| 趋势图 | ❌ 无 | ❌ 无 | ❌ 无 | ✅ 自动生成 |
| .hap 帧 | ✅ 新 trace_streamer 可解析 | ✅ 有 | ❌ 不支持 | ❌ 不支持 |
| 采集开销 | 高（trace 文件大） | 中 | 低（无 trace） | 低（无 trace） |
| 适用场景 | 精确峰值、泄漏检测、内存持有分析 | 分配热点、ArkTS 调用链分析 | 快速内存快照、长时间监控 | 快速查看内存趋势 |

## 输出文件

### 事件模式 / 统计模式

```
output/nativehook_<timestamp>/
├── memory.htrace               # 原始 trace 文件
├── memory.db                   # SQLite 数据库
├── mem_capture.csv             # smaps 数据（19 列，PSS 时间序列）
├── hidumper_capture.csv        # hidumper --mem 数据（20 列，详细内存分类）
├── smaps_detail.csv            # smaps 逐映射明细（按 SO 聚合）
├── analysis_report.md          # 峰值分析主报告
├── hidumper_analysis.md        # hidumper 深度分析报告
├── attribution_report.md       # 归因分析报告（--attribution）
├── screen_capture/             # 屏幕截屏（--screen）
│   ├── frames/                 # 截屏帧（JPEG 格式）
│   ├── raw_timestamps.csv      # 原始时间戳（设备时间）
│   └── timestamps.csv          # 对齐后的时间戳（rel_sec）
└── metadata.json               # 元数据
```

### 采样模式（hidumper-only）

```
output/hidumper-only_<app>_<timestamp>/
├── hidumper_raw.txt            # 设备端原始数据
├── hidumper_capture.csv        # 解析后的 hidumper 数据（13 列）
├── mem_capture.csv             # smaps 数据（19 列）
├── hidumper_analysis.md        # 分析报告
└── metadata.json               # 元数据
```

### 数据模式（data）

```
output/data_<app>_<timestamp>/
├── hidumper_raw.txt            # 设备端原始数据
├── hidumper_capture.csv        # 解析后的 hidumper 数据（13 列）
├── mem_capture.csv             # smaps 数据（19 列）
├── memory_time_series.png      # PSS 趋势图（含峰值标记）
└── metadata.json               # 元数据
```

**特点**：
- 轻量级模式，只采集 hidumper + smaps 数据
- 不采集 trace，不生成 memory.db
- 自动生成 PSS 趋势图，标注峰值时刻
- 适合快速查看内存趋势，不需要深度分析的场景

## 峰值分析报告结构

主报告 `analysis_report.md` 包含多维度内存分解分析。

### 归因分析报告结构（`--attribution`）

归因报告 `attribution_report.md` 包含 10 个章节，从应用层面视角分解内存：

| Section | 内容 |
|---------|------|
| 1. 总览 | 各内存类型分配/释放/未释放汇总 |
| 2. 差距分析 | 归因报告 vs hidumper PSS 差距来源 |
| 3. Native Heap 归因 | Top SO 库 + Top 调用链（穿透到应用 SO） |
| 4. ARKTS Heap 归因 | Top 包 + Top 包×函数 + Top 调用链 |
| 5. ION 归因 | DMA 缓冲区归属到应用 SO |
| 6. GPU 归因 | Vulkan + OpenGL ES 归属到应用 SO |
| 7. JS Heap 归因 | V8 JS 堆归属到应用 SO |
| 8. filepage other | Preferences、ashmem 等（从 smaps） |
| 9. SO 代码段映射 | SO 库代码段 PSS/RSS/Size（从 smaps） |
| 10. Swap 内存 | 已换出页面分布（从 smaps） |

## 配置文件

| 配置 | 模式 | 说明 |
|------|------|------|
| `hiprofiler_nativehook_event.txt` | **事件模式（推荐）** | 逐事件记录，含 GPU/FD/ArkTS/JS/DMA 追踪 |
| `hiprofiler_nativehook_stats_old.txt` | 统计模式 | 按窗口聚合，含 ArkTS/JS/ashmem/DMA 追踪 |
| `hiprofiler_ftrace_0100.txt` | Ftrace | 系统追踪 |
| 无需配置 | **采样模式** | 仅采集 hidumper + smaps，不采 trace |
| 无需配置 | **数据模式** | 仅采集 hidumper + smaps，生成趋势图 |

## 专家经验模板

`references/expert_patterns.md` 包含从实战中提炼的内存问题场景识别规则库。

**AI 自动匹配**：分析 trace 时自动加载，逐场景匹配并给出优化建议。

**人工扩展**：复制文件底部的空白模板，填入 7 个固定字段（ID+名称、优先级、Trace 信号、ArkTS 入口、根因分析、优化方案、验证方法），追加到场景列表末尾即可。

当前已收录 7 个场景：

| ID | 场景 | 优先级 |
|----|------|--------|
| P001 | HEIF 解码器缓冲区泄漏 | P0 |
| P002 | 图片解码尺寸过大 | P0 |
| P003 | 页面切换资源重叠 | P1 |
| P004 | ION DMA Buffer 泄漏 | P0 |
| P005 | PixelMap 转 Buffer 中间拷贝 | P1 |
| P006 | Worker 线程反序列化大对象 | P1 |
| P007 | 图形引擎线程池缓冲 | P2 |

## 目录结构

```
harmonyos-memory-analyzer/
├── SKILL.md                          # 详细使用指南（修改脚本前必读）
├── scripts/
│   ├── memory_analyze.sh             # 一键抓取+解析+分析
│   ├── analyze_peak_memory.py        # 峰值内存分析（事件模式）
│   ├── analyze_attribution.py        # 归因聚类分析（事件模式，模块聚类+深度拆解+优化结论）
│   ├── analyze_arkts_packages.py     # ArkTS 包聚类分析
│   ├── analyze_memory_enhanced.py    # 内存分析（统计模式）
│   ├── analyze_hidumper_only.py      # 纯 hidumper+smaps 分析（采样模式）
│   ├── analyze_entry_hap_4d.py       # entry.hap 四维分析
│   ├── analyze_entry_hap_instant.py  # entry.hap 五维分析（事件模式）
│   ├── capture_mem_device.sh         # 设备端 smaps 采集
│   ├── capture_hidumper_device.sh    # 设备端 hidumper 原始数据采集
│   ├── capture_smaps_detail_device.sh # 设备端 smaps 逐映射采集
│   ├── parse_hidumper_raw.py         # 主机端 hidumper 原始数据解析
│   ├── parse_smaps_detail_raw.py     # 主机端 smaps 逐映射解析
│   └── align_screen_timestamps.py    # 截屏时间戳对齐
├── configs/                          # hiprofiler 配置文件
├── references/                       # 知识库
│   ├── analysis_paradigm.md          # 分析方法论 + 陷阱速查表
│   ├── expert_patterns.md            # 应用内存优化专家经验
│   ├── ERRORS_AND_LESSONS.md         # 脚本 bug 记录（带状态标记）
│   └── docs/                         # 技术文档
├── tools/                            # trace_streamer（按平台: mac/linux/windows）
├── tests/                            # 单元测试
└── output/                           # 输出目录（自动创建）
```

## 故障排查

**hiprofiler 抓取失败？**
```bash
hdc shell "killall hiprofilerd hiprofiler_cmd native_daemon"
```

**调用栈显示为偏移地址？**
获取带符号表的 so 文件（通常在 `unstripped/` 目录），放入 `../so/so/` 目录。

---

**详细使用指南**见 [SKILL.md](SKILL.md)。

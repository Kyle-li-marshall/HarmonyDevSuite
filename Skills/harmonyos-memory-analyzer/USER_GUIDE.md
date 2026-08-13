# 鸿蒙内存分析工具 - 使用指南

## 一、环境准备

### 1. 必需工具

- **hdc** - 鸿蒙调试工具（需安装 HarmonyOS SDK）
- **Python 3.x** - 运行分析脚本
- **trace_streamer** - 解析 trace 文件（已包含在 tools/ 目录）

### 2. 可选工具

- **llvm-symbolizer** - 符号化工具（用于解析偏移地址）
  - 位置：`<HarmonyOS SDK>/native/llvm/bin/llvm-symbolizer`

### 3. 符号文件

如需符号化调用栈，需准备带符号表的 so 文件：
- 通常在编译输出目录的 `unstripped/` 目录
- 放入 `../so/so/` 目录（相对于 skill 目录）

---

## 二、快速使用

### 方式一：一键抓取和分析

```bash
cd harmonyos-memory-analyzer-enhanced

# 抓取京东应用的 Native Memory，时长 60 秒
./scripts/memory_analyze.sh --package com.jingdong.app.mall --duration 60

# 抓取完成后自动解析并生成报告
# 报告位置：output/nativehook_<timestamp>/analysis_report.md
```

### 方式二：分步执行

```bash
# 1. 抓取 trace
./scripts/capture_trace.sh --package com.example.app --duration 30

# 2. 解析 trace 生成数据库
./scripts/parse_trace.sh --trace output/nativehook_xxx/memory.htrace

# 3. 分析内存
python3 scripts/analyze_memory_enhanced.py output/nativehook_xxx/memory.db
```

---

## 三、常用命令

### 抓取 Native Memory

```bash
# 基本抓取（默认 20 秒）
./scripts/memory_analyze.sh --package com.example.app

# 指定时长
./scripts/memory_analyze.sh --package com.example.app --duration 60

# 使用自定义配置
./scripts/memory_analyze.sh --package com.example.app --config hiprofiler_nativehook_0200.txt
```

### 分析单个 SO

```bash
# 分析 libkmp.so 的内存分配
python3 scripts/analyze_memory_enhanced.py memory.db --so libkmp.so

# 带符号化分析
python3 scripts/analyze_memory_enhanced.py memory.db \
    --so libkmp.so \
    --so-dir /path/to/symbols \
    -o libkmp_report.md
```

### 完整分析报告

```bash
# 生成完整报告
python3 scripts/analyze_memory_enhanced.py memory.db -o report.md

# 启用符号化
python3 scripts/analyze_memory_enhanced.py memory.db \
    --so-dir ../so/so \
    -o report.md
```

---

## 四、参数说明

### memory_analyze.sh 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--package, -p` | 目标应用包名（必需） | - |
| `--duration, -d` | 抓取时长（秒） | 20 |
| `--type, -t` | 抓取类型：nativehook / ftrace | nativehook |
| `--config, -c` | 配置文件名 | 自动选择 |
| `--output, -o` | 输出目录名 | 自动生成 |

### analyze_memory_enhanced.py 参数

| 参数 | 说明 |
|------|------|
| `db_file` | 数据库文件路径（必需） |
| `--so <库名>` | 分析指定 SO |
| `--so-dir <目录>` | 符号文件目录 |
| `--llvm-symbolizer <路径>` | llvm-symbolizer 路径 |
| `-o, --output <文件>` | 报告输出路径 |

---

## 五、报告解读

### 1. 总体统计

```
- 总申请量: 340.02 MB  → 应用在 trace 期间申请的总内存
- 总释放量: 243.32 MB  → 已释放的内存
- 净增量: 96.71 MB    → 未释放内存（需关注）
- 释放率: 71.56%      → 释放量/申请量
```

### 2. 净增量分析（核心）

**重点关注：**
- 净增量 TOP 调用链 → 最大未释放内存来源
- 完全未释放调用链（释放率 = 0%）→ 可能存在泄漏

### 3. 偏移地址使用

```
调用链示例：
  depth=0 | libkmp.so+0x13e358 | kfun:kotlin.collections#copyOf...

使用偏移地址手动符号化：
  llvm-symbolizer -e libkmp.so -f 0x13e358
```

---

## 六、常见问题

### Q: hiprofiler 抓取失败？

```bash
# 检查设备连接
hdc shell "echo connected"

# 杀掉残留进程
hdc shell "killall hiprofilerd hiprofiler_cmd"

# 重新执行
```

### Q: 调用栈显示为偏移地址？

需要提供带符号表的 so 文件：
1. 获取 unstripped 目录下的 so 文件
2. 放入 `../so/so/` 目录
3. 使用 `--so-dir` 参数指定目录

### Q: 数据库有数据但分析为空？

检查配置文件的 `statistics_interval` 参数：
- 设置了统计间隔 → 数据在 `native_hook_statistic` 表
- 未设置 → 数据在 `native_hook` 表

---

## 七、目录结构

```
harmonyos-memory-analyzer-enhanced/
├── SKILL.md                    # Skill 定义文档
├── README.md                   # 说明文档
├── USER_GUIDE.md               # 本使用指南
├── scripts/                    # 脚本目录
│   ├── memory_analyze.sh       # 一键分析
│   ├── capture_trace.sh        # 抓取 trace
│   ├── parse_trace.sh          # 解析 trace
│   └── analyze_memory_enhanced.py  # 内存分析
├── configs/                    # 配置文件
│   ├── hiprofiler_nativehook_0100.txt
│   ├── hiprofiler_nativehook_0200.txt
│   └── ...
├── tools/                      # 工具
│   ├── trace_streamer_mac
│   ├── trace_streamer_linux
│   └── trace_streamer_windows.exe
└── output/                     # 输出目录（自动创建）
```

---

## 八、分享给他人的方式

### 方式一：Git 仓库

```bash
# 克隆仓库
git clone <your-repo-url>

# 添加执行权限
chmod +x scripts/*.sh scripts/*.py

# 开始使用
./scripts/memory_analyze.sh --package com.example.app
```

### 方式二：压缩包

```bash
# 打包（排除 output 目录）
tar -czvf harmonyos-memory-analyzer.tar.gz \
    --exclude='output' \
    --exclude='.git' \
    harmonyos-memory-analyzer-enhanced/

# 解压使用
tar -xzvf harmonyos-memory-analyzer.tar.gz
cd harmonyos-memory-analyzer-enhanced
chmod +x scripts/*.sh scripts/*.py
```

### 方式三：作为 Claude Code Skill 使用

将整个目录放入 Claude Code 的 skills 目录：
```
~/.claude/skills/harmonyos-memory-analyzer-enhanced/
```

然后在 Claude Code 中直接使用：
```
使用 harmonyos-memory-analyzer-enhanced skill，抓取京东的 native memory
```
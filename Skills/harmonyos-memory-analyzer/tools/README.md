# Tools 目录说明

本目录存放分析工具的二进制文件，按平台组织。

## 目录结构

```
tools/
├── mac/
│   └── trace_streamer          # macOS 版本
├── linux/
│   └── trace_streamer          # Linux 版本
├── windows/
│   └── trace_streamer.exe      # Windows 版本
└── trace_streamer/             # 源码（可选）
```

## trace_streamer

用于将 htrace 文件转换为 SQLite 数据库的工具。

### 获取方式

从以下渠道获取对应平台的 trace_streamer 工具：

1. **官方渠道**: 从 OpenHarmony 或 HarmonyOS SDK 中获取
2. **编译源码**: 从 OpenHarmony 仓库编译 trace_streamer

获取后，将对应平台的二进制文件放入对应的子目录：
- macOS → `tools/mac/trace_streamer`
- Linux → `tools/linux/trace_streamer`
- Windows → `tools/windows/trace_streamer.exe`

### 使用方法

```bash
# macOS
./tools/mac/trace_streamer memory.htrace -e memory.db

# Linux
./tools/linux/trace_streamer memory.htrace -e memory.db

# Windows
tools\windows\trace_streamer.exe memory.htrace -e memory.db

# 查看帮助
./tools/mac/trace_streamer --help
```

### 自动选择

`memory_analyze.sh` 脚本会自动检测当前操作系统并选择对应平台的 trace_streamer，无需手动指定。

## 其他工具

如果需要进行符号化分析，还需要以下工具：

- `addr2line` - GNU binutils 工具
- `llvm-symbolizer` - LLVM 符号化工具

这些工具通常随开发工具链安装，无需单独放置在本目录。
# AutoTest 指南

## 概述

AutoTest 是一个自动化测试框架，支持执行测试用例、批量测试和用例管理等功能。

## 安装

```bash
pip install .
```

## 命令行工具

### 1. 单例执行：`python -m AutoTest`

用于执行单个测试任务。

**语法：**

```bash
python -m AutoTest --task <任务描述> [选项]
```

**参数说明：**

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `--task` | 是 | - | 测试任务描述 |
| `--device` | 否 | None | 设备序列号 |
| `--ip` | 否 | 127.0.0.1 | 设备 IP 地址 |
| `--port` | 否 | 8710 | 设备端口 |
| `--verbose` | 否 | False | 启用详细输出 |
| `--json-output` | 否 | False | 启用 JSON 输出 |
| `--report-dir` | 否 | None | 报告保存目录 |
| `--task-name` | 否 | None | 测试用例名称 |
| `--config` | 否 | None | 配置文件绝对路径 |
| `--mode` | 否 | None | 代理模式：`layered` 或 `single` |

**示例：**

```bash
# 执行单个测试任务
python -m AutoTest --task "打开应用并点击按钮" --report-dir ./reports

# 指定配置文件
python -m AutoTest --task "测试登录功能" --config ./config/config.yaml --mode single
```

### 2. 批量执行：`python -m AutoTest.batch`

用于批量执行多个测试用例。

**语法：**

```bash
python -m AutoTest.batch --task-dir <任务目录> --testcases <用例文件> --category <分类> --work-dir <工作目录> [选项]
```

**参数说明：**

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `--task-dir` | 是 | - | 任务目录路径 |
| `--testcases` | 是 | - | 测试用例文件路径（JSONL 格式） |
| `--category` | 是 | - | 测试分类名称 |
| `--work-dir` | 是 | - | AutoTest 工作目录路径 |
| `--testset-root` | 否 | '' | 测试集根目录，用于更新原始用例文件 |
| `--config` | 否 | '' | 配置文件路径 |

**示例：**

```bash
# 批量执行测试用例
python -m AutoTest.batch \
    --task-dir ./tasks/my_task \
    --testcases ./testcases/testcases.jsonl \
    --category my_category \
    --work-dir /path/to/AutoTestAgent \
    --config ./config/config.yaml
```

### 3. 用例管理：`python -m AutoTest.case_manager`

用于生成和管理测试用例。

#### 3.1 `sample` 命令

生成示例测试用例文件。

**语法：**

```bash
python -m AutoTest.case_manager sample --output <输出文件> [--count <数量>]
```

**参数说明：**

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `--output` | 是 | - | 输出文件路径 |
| `--count` | 否 | 2 | 生成的用例数量 |

**示例：**

```bash
# 生成默认2个示例用例（一个全量字段，一个最简字段）
python -m AutoTest.case_manager sample --output testcases.jsonl

# 生成5个示例用例
python -m AutoTest.case_manager sample --output testcases.jsonl --count 5
```

#### 3.2 `convert` 命令

将文本步骤转换为用例 JSON 文件。

**语法：**

```bash
python -m AutoTest.case_manager convert --output <输出文件> [选项]
```

**参数说明：**

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `--output` | 是 | - | 输出文件路径 |
| `--steps` | 否 | None | 测试步骤文本 |
| `--steps-file` | 否 | None | 包含测试步骤的 TXT 文件路径 |
| `--case-id` | 否 | 自动生成 | 用例 ID |
| `--case-name` | 否 | '' | 用例名称 |
| `--description` | 否 | '' | 用例描述 |
| `--app-package` | 否 | '' | 被测应用包名 |
| `--app-name` | 否 | '' | 被测应用显示名称 |
| `--setup` | 否 | '' | 预置条件步骤 |
| `--teardown` | 否 | '' | 环境清理步骤 |
| `--timeout` | 否 | 300 | 超时时间（秒） |

**示例：**

```bash
# 通过命令行指定步骤
python -m AutoTest.case_manager convert \
    --output case.jsonl \
    --steps "动作：打开应用 -> 点击按钮 -> 验证结果" \
    --case-name "测试用例名称" \
    --app-package com.example.app

# 通过文件指定步骤
python -m AutoTest.case_manager convert \
    --output case.jsonl \
    --steps-file steps.txt \
    --case-id test-001
```

## 测试用例格式

测试用例采用 JSONL（每行一个 JSON）格式，包含以下字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `case_id` | string | 是 | 用例唯一标识符 |
| `case_name` | string | 否 | 用例名称 |
| `description` | string | 否 | 用例描述 |
| `app_package` | string | 否 | 被测应用包名 |
| `app_name` | string | 否 | 被测应用显示名称 |
| `setup` | string | 否 | 预置条件步骤 |
| `test_steps` | string | 是 | 测试步骤 |
| `teardown` | string | 否 | 环境清理步骤 |
| `timeout` | int | 否 | 超时时间（秒），默认使用全局配置 |

**示例：**

```jsonl
{"case_id": "test-001", "case_name": "打开应用并验证主界面", "description": "测试应用启动", "app_package": "com.example.app", "app_name": "示例应用", "setup": "确保设备已连接", "test_steps": "动作：打开应用 -> 验证界面显示", "teardown": "关闭应用", "timeout": 300}
{"case_id": "test-002", "case_name": "最简用例", "test_steps": "动作：打开应用 -> 点击按钮"}
```

## 配置文件

配置文件为 YAML 格式，用于配置模型参数、代理模式、设备信息等。

**配置文件路径：** `AutoTest/config/config.yaml`

**使用说明：**
- 可以创建 `config.local.yaml` 文件覆盖默认配置
- 通过 `--config` 参数指定自定义配置文件路径

**完整配置项说明：**

```yaml
# AutoTest Configuration
# 使用 config.local.yaml 可覆盖配置
# Agent Mode: "layered" (双层模式) | "single" (单层模式)
agent_mode: "single"

# ===== 双层模式配置 =====
execute_model:
  name: "gui-plus-2026-02-26"
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  api_key: "YOUR_API_KEY_HERE"
  provider: "mai-ui"
  max_steps: 3

decision_model:
  name: "qwen3.5-plus"
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  api_key: "YOUR_API_KEY_HERE"
  provider: "openai"
  temperature: 0.0
  top_p: 0.1
  frequency_penalty: 1.0

# ===== 单层模式配置 =====
unified_model:
  name: "qwen3.5-plus"
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  api_key: "YOUR_API_KEY_HERE"
  provider: "openai"
  temperature: 0.1
  top_p: 0.9
  frequency_penalty: 0.5

# ===== 设备配置 =====
device:
  device_sn: null
  ip: "127.0.0.1"
  port: 8710
  device_log_level: "debug"

# ===== Agent通用配置 =====
agent:
  max_steps: 50
  verbose: true
  lang: "zh"
  enable_preprocess: false
  # Debug 模式配置
  # debug_mode: null - 不启用 debug
  # debug_mode: "memory" - 内存模式（默认，窗口关闭结束）
  # debug_mode: "file" - 文件模式（session 保存在报告目录）
  debug_mode: null

# ===== 自定义适配器配置 =====
# 使用外部 MCP 服务时，指定自定义适配器类路径
# adapter_class: "external.custom_adapter.CustomMCPAdapter"
```

**配置项说明：**

| 配置项 | 说明 |
|--------|------|
| `agent_mode` | 代理模式：`layered`（双层模式）或 `single`（单层模式） |
| `execute_model` | 双层模式下的执行模型配置 |
| `decision_model` | 双层模式下的决策模型配置 |
| `unified_model` | 单层模式下的统一模型配置 |
| `device` | 设备连接配置 |
| `agent` | Agent 通用配置 |

**模型配置参数说明：**

| 参数 | 说明 |
|------|------|
| `name` | 模型名称 |
| `base_url` | 模型 API 地址 |
| `api_key` | API 密钥 |
| `provider` | 模型提供商：`openai`、`mai-ui` 等 |
| `temperature` | 温度参数，控制输出随机性 |
| `top_p` | 核采样参数 |
| `frequency_penalty` | 频率惩罚参数 |
| `max_steps` | 最大执行步骤数 |

## 目录结构

```
AutoTestAgent/
├── AutoTest/                    # 主包目录
│   ├── __main__.py              # CLI 入口
│   ├── batch.py                 # 批量执行模块
│   ├── case_manager.py          # 用例管理模块
│   ├── config/                  # 配置文件目录
│   │   └── config.yaml          # 默认配置
│   ├── converter/               # 转换器模块
│   ├── devices/                 # 设备管理模块
│   ├── layered_agent_cli/       # 分层代理 CLI
│   ├── memory/                  # 记忆模块
│   ├── models/                  # 模型模块
│   ├── preprocessor/            # 预处理模块
│   ├── reporter/                # 报告生成模块
│   ├── single_agent/            # 单代理模块
│   └── utils/                   # 工具函数
├── pyproject.toml               # 打包配置
└── autotest指南.md              # 本指南
```

## 代理模式说明

### Single 模式（单代理模式）

使用单个大模型直接处理测试任务，适用于简单场景。

### Layered 模式（分层代理模式）

使用多个专家模型协同工作：
- **决策层**：负责任务规划和决策
- **执行层**：负责具体操作执行

## 常见问题

### Q1: 如何指定超时时间？

可以在测试用例中通过 `timeout` 字段指定单个用例的超时时间。如果未指定，则使用全局配置的超时时间。

### Q2: 如何生成示例用例？

使用 `case_manager sample` 命令生成示例用例文件：

```bash
python -m AutoTest.case_manager sample --output testcases.jsonl
```

### Q3: 如何批量执行测试？

1. 准备测试用例文件（JSONL 格式）
2. 使用 `batch` 模块批量执行：

```bash
python -m AutoTest.batch \
    --task-dir ./tasks \
    --testcases ./testcases.jsonl \
    --category my_test \
    --work-dir .
```

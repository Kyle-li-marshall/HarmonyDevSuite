# AutoTest 指南

## 概述

AutoTest 是一个自动化测试框架，支持执行测试用例、批量测试和用例管理等功能。

## 安装

```bash
pip install .
```

## 命令行工具

### 1. 单例执行：`python main.py`

用于执行单个测试任务。

**语法：**

```bash
python main.py --task <任务描述> [选项]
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
python main.py --task "打开应用并点击按钮" --report-dir ./reports

# 指定配置文件
python main.py --task "测试登录功能" --config ./config/config.yaml --mode single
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

配置文件为 YAML 格式，用于配置决策模型、执行模型、设备信息和 Agent 参数。

**配置文件路径：** `AutoTest/config/config.yaml`

**使用说明：**
- 可以创建 `config.local.yaml` 文件覆盖默认配置
- 通过 `--config` 参数指定自定义配置文件路径

**完整配置项说明：**

```yaml
# AutoTest Configuration
# 使用 config.local.yaml 可覆盖配置
execute_model:
  name: "gui-plus-2026-02-26"
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  api_key: "YOUR_API_KEY_HERE"
  api_version: "v1"
  provider: "mai-ui"
  mode: "mcp"
  max_steps: 3
  max_history_image: 2

decision_model:
  name: "qwen3.5-plus"
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  api_key: "YOUR_API_KEY_HERE"
  api_version: "v1"
  temperature: 0.0
  top_p: 0.1
  frequency_penalty: 1.0
  max_token: 8192
  max_history_image: 2

# ===== 设备配置 =====
device:
  device_sn: null
  ip: "127.0.0.1"
  port: 8710

# ===== Agent通用配置 =====
agent:
  max_steps: 50
  verbose: true
  lang: "zh"
  task_timeout: 1800
  llm_stream_timeout: 300

# ===== 自定义适配器配置 =====
# 使用外部 MCP 服务时，指定自定义适配器类路径
# adapter_class: "external.custom_adapter.CustomMCPAdapter"
```

**配置项说明：**

| 配置项 | 说明 |
|--------|------|
| `execute_model` | 执行模型配置 |
| `decision_model` | 决策模型配置 |
| `device` | 设备连接配置 |
| `agent` | Agent 通用配置 |

**模型配置参数说明：**

| 参数 | 说明 |
|------|------|
| `name` | 模型名称 |
| `base_url` | 模型 API 地址 |
| `api_key` | API 密钥 |
| `provider` | 执行模型提供商：`openai`、`mai-ui` 等 |
| `mode` | 执行模型调用模式，默认 `mcp` |
| `max_token` | 决策模型最大输出 token 数 |
| `temperature` | 温度参数，控制输出随机性 |
| `top_p` | 核采样参数 |
| `frequency_penalty` | 频率惩罚参数 |
| `max_steps` | 最大执行步骤数 |

## 目录结构

```
AutoTestAgent-master/
├── main.py                      # CLI 装配入口
├── AutoTest/
│   ├── batch.py                 # JSONL 批量执行入口
│   ├── cli.py                   # Markdown 任务文件批量执行辅助
│   ├── report/                  # 报告层
│   ├── execution/               # 执行层：planner/executors/verify/tools/skill/memory/prompts
│   ├── driver/                  # 驱动层：HDCDevice + HDC 协议
│   ├── common/                  # 公共层：config/logger/utils/types/protocols
│   └── config/                  # 运行配置文件
├── dashboard/                   # 前台展示模块
├── testcase-manager/            # 前台用例管理模块
├── tests/                       # 架构与契约测试
├── docs/                        # 架构与分层规范
└── pyproject.toml               # Ruff/pytest 配置；依赖事实源在套件根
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

### Q2: 如何批量执行测试？

1. 准备测试用例文件（JSONL 格式）
2. 使用 `batch` 模块批量执行：

```bash
python -m AutoTest.batch \
    --task-dir ./tasks \
    --testcases ./testcases.jsonl \
    --category my_test \
    --work-dir .
```

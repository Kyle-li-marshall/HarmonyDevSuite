---
name: prompt-comparison
description: 提示词对比测试执行器。触发场景：用户说"对比提示词"、"对比v2.0和v0.0"、提供对比目录路径如"reports/comparison/comparison_XXX"。支持两种模式：执行新测试或基于已有目录生成报告。
---

# 提示词对比测试执行器

## 概述

对比不同提示词版本在相同测试用例下的执行效果，生成对比报告。

支持两种模式：
1. **执行新测试**：后台执行对比测试，监控进度，生成报告
2. **分析已有结果**：基于已有对比目录，直接生成报告

## 触发场景

- "对比提示词" → 执行新测试
- "对比v2.0和v0.0" → 执行新测试
- 提供目录路径如 `reports/comparison/comparison_20260422_121706` → 分析已有结果

## 执行流程

### 模式A：执行新测试

**判断条件**：用户未提供已有对比目录路径

#### A1. 确认对比版本和用例范围

默认配置：
- 对比版本：默认 `v2.0,v0.0`
- 用例数量：默认全部（不指定 `--limit`），全量测试

用户指定时才调整，无需询问确认。

#### A2. 检查环境

执行前检查：
```bash
cat AutoTest/layered_agent_cli/prompts/prompt_config.yaml
```
确认当前版本，测试完成后需恢复到此版本。

#### A3. 执行对比测试

必须后台执行（避免bash超时中断）：

```bash
nohup python tests/prompt_comparison_test.py --cases testcases.json --prompts v2.0,v0.0 --limit N > reports/comparison/comparison_<timestamp>/execution.log 2>&1 &
```

参数说明：
- `--cases`: 测试用例文件路径
- `--prompts`: 对比的版本列表（逗号分隔）
- `--limit`: 限制用例数量（可选，用户指定时才添加）

**记录当前任务时间戳**（用于后续监控）：
```bash
# 查看最新创建的对比目录
ls -lt reports/comparison/ | head -5
```

执行后立即进入步骤4监控进度，不要等待bash命令完成。

#### A4. 监控进度

测试执行时持续监控并汇报：

1. 获取对比目录路径（从执行输出或nohup日志）
2. 每2分钟检查agent.log监控进度：
```bash
# 查看当前正在执行的用例
tail -50 reports/comparison/comparison_<timestamp>/task_v2.0/<case_dir>/agent.log
tail -50 reports/comparison/comparison_<timestamp>/task_v0.0/<case_dir>/agent.log

# 查看已完成的用例列表
ls reports/comparison/comparison_<timestamp>/task_v2.0/
ls reports/comparison/comparison_<timestamp>/task_v0.0/

# 检查是否完成（summary.json存在表示该版本已完成）
cat reports/comparison/comparison_<timestamp>/task_v2.0/summary.json 2>/dev/null
cat reports/comparison/comparison_<timestamp>/task_v0.0/summary.json 2>/dev/null
```

3. agent.log关键信息：
   - 当前执行步骤："Planner is thinking..." / "Tool chat completed"
   - 任务结果判定："任务结果: 通过/不通过"
   - Token消耗："Token Usage: Input=X, Output=Y"

4. 汇报内容：
   - 当前执行版本（v2.0/v1.0）
   - 当前用例名称
   - 当前执行步骤（从agent.log提取）
   - 已完成用例数/总用例数
   - 预估剩余时间

**重要**：
- 必须监控当前启动的测试任务（最新的comparison_<timestamp>）
- 不要去分析旧的已完成测试，除非当前任务也已完成
- 持续监控直到两个版本的summary.json都生成

#### A5. 等待完成并恢复配置

测试完成后：
1. 脚本自动恢复原始提示词版本
2. 验证配置是否恢复：
```bash
cat AutoTest/layered_agent_cli/prompts/prompt_config.yaml
```

#### A6. 生成对比报告

读取执行结果数据：
```bash
cat reports/comparison/comparison_<timestamp>/task_v2.0/task_results.jsonl
cat reports/comparison/comparison_<timestamp>/task_v0.0/task_results.jsonl
cat reports/comparison/comparison_<timestamp>/task_v2.0/summary.json
cat reports/comparison/comparison_<timestamp>/task_v0.0/summary.json
```

读取agent.log分析执行过程：
```bash
# 每个用例的agent.log
tail -100 reports/comparison/comparison_<timestamp>/task_v2.0/<case_dir>/agent.log
tail -100 reports/comparison/comparison_<timestamp>/task_v0.0/<case_dir>/agent.log
```

agent.log关键信息：
- 任务结果判定（"任务结果: 通过/不通过")
- Token消耗
- 失败原因说明
- 执行步骤数

生成报告文件：
- `comparison_report.md`：Markdown格式对比报告，用于总结汇报
- `comparison_report.html`：HTML格式对比报告，可视化展示

#### A7. 分析结果并生成报告

测试完成后：

1. **读取数据**：task_results.jsonl、summary.json、agent.log

2. **生成报告文件**（必须写入文件，不能只输出到控制台）：
   - `comparison_report.md`：Markdown格式对比报告
   - `comparison_report.html`：HTML格式对比报告

使用write工具将报告内容写入文件：
```
reports/comparison/comparison_<timestamp>/comparison_report.md
reports/comparison/comparison_<timestamp>/comparison_report.html
```

3. **输出总结汇报**：生成报告后，输出简要总结到控制台

**报告内容要求**：

1. **总体对比表**（Markdown格式）：
```
| 指标 | v2.0 | v0.0 | 差异 |
|------|------|------|------|
| 通过率 | X% | Y% | 持平/v2.0更好/v0.0更好 |
| 成功数 | X | Y | - |
| 失败数 | X | Y | - |
| 平均耗时 | Xs | Ys | vX更快Ys |
| 总耗时 | Xs | Ys | vX更快Ys |
| Token消耗 | X | Y | vX更少Y |
```

2. **逐用例对比表**（标注状态差异）：
```
| # | 用例 | v2.0状态 | v2.0耗时 | v0.0状态 | v0.0耗时 | 差异分析 |
|---|------|----------|----------|----------|----------|----------|
| 1 | 抖音测试 | ✅ | 129s | ✅ | 128s | 持平 |
| 2 | Scenario 12-1 | ❌ | 307s | ✅ | 112s | v0.0成功，v2.0超步数 |
```

3. **关键差异用例分析**：
   - 版本A成功/版本B失败的用例：失败原因、agent.log关键信息
   - 耗时差异显著的用例：分析原因

4. **结论与推荐**：
   - 推荐版本及理由
   - 各版本优劣分析
   - 优化建议

5. **报告路径**：
```
报告已生成：
- reports/comparison/comparison_<timestamp>/comparison_report.md
- reports/comparison/comparison_<timestamp>/comparison_report.html
```

### 模式B：分析已有结果

**判断条件**：用户提供了已有对比目录路径（如 `reports/comparison/comparison_20260422_121706`）

#### B1. 验证目录完整性

检查目录结构是否完整：
```bash
ls <对比目录>
ls <对比目录>/task_v2.0/
ls <对比目录>/task_v0.0/
cat <对比目录>/task_v2.0/summary.json
cat <对比目录>/task_v0.0/summary.json
```

必须存在：
- `task_v2.0/summary.json`
- `task_v0.0/summary.json`

#### B2. 读取结果数据

```bash
cat <对比目录>/task_v2.0/task_results.jsonl
cat <对比目录>/task_v0.0/task_results.jsonl
cat <对比目录>/task_v2.0/summary.json
cat <对比目录>/task_v0.0/summary.json
```

#### B3. 分析失败用例

对失败用例读取agent.log：
```bash
tail -50 <对比目录>/task_v2.0/<失败用例目录>/agent.log
tail -50 <对比目录>/task_v0.0/<失败用例目录>/agent.log
```

提取：
- 失败原因："任务结果: 不通过"
- Token消耗："Token Usage: Input=X, Output=Y"

#### B4. 生成报告文件

使用write工具生成：
- `<对比目录>/comparison_report.md`
- `<对比目录>/comparison_report.html`

#### B5. 输出总结汇报

输出简要总结到控制台（内容要求同A7）。

## 输出结构

```
reports/comparison/comparison_<timestamp>/
├── task_v2.0/                    # v2.0版本执行结果
│   ├── 001_抖音测试/
│   │   ├── agent.log
│   │   ├── *.html
│   │   ├── *.json
│   │   └── screenPath/
│   ├── 002_.../
│   ├── summary.json              # 汇总统计
│   └── task_results.jsonl        # 用例结果列表
├── task_v0.0/                    # v0.0版本执行结果
│   └── ...（同上）
├── comparison_report.md          # Markdown对比报告（Agent生成，用于总结汇报）
└── comparison_report.html        # HTML对比报告（Agent生成，可视化展示）
```

## 约束

- 执行前记录当前提示词版本
- 必须后台执行测试，禁止直接等待bash完成
- **必须监控当前启动的测试任务**，不要去分析旧的已完成测试
- 持续监控直到两个版本的summary.json都生成
- 测试完成后验证配置已恢复
- 不要因执行时间长而停止或询问用户
- 测试完成后必须输出详细总结汇报，包含总体对比表、逐用例对比表、关键差异分析、结论推荐

## 注意事项

1. **必须后台执行**: 所有测试必须后台执行，禁止直接用bash等待完成
2. **进度汇报**: 每2分钟检查并汇报进度，不要因执行时间长而停止
3. **配置恢复**: 脚本会自动恢复原始版本，但需验证
4. **并发限制**: 每个版本顺序执行，避免设备冲突
5. **日志分析**: 
   - 成功用例：查看agent.log获取Token消耗、判定依据
   - 失败用例：必须查看agent.log分析失败原因、问题归属

## 依赖

- Python 3.10+
- tests/prompt_comparison_test.py
- AutoTest/layered_agent_cli/prompts/ 目录下有对应版本的 planner_v*.md 文件
- prompt_config.yaml 配置文件
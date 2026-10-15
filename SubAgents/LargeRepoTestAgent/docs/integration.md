# 项目接入指南

本指南说明如何将已跑通的示例替换为自己的项目，以及如何在自动化平台中调用 LRTA、读取结果和处理失败。首次安装与示例操作以 [快速上手](quickstart.md) 为准。

## 1. 准备输入与环境

| 输入或环境 | 要求 |
| --- | --- |
| 源码目录 | 可读取的完整目标版本；包含本次测试需要的模块和资源 |
| 手工用例 | 符合 [用例格式](case-format.md)，保留前置条件、步骤、预期和测试点 ID |
| 模型宿主 | 已配置的 Claude Code 或启动器、可用模型及所需工具权限 |
| 运行目录 | 与源码分开，能够写入索引、任务、日志和报告 |

LRTA 提供源码检索、上下文恢复、A2H 绑定调度、缺口补查与完整性检查。原始用例平台的数据导出和字段转换、运行环境准备、人工语义审核以及设备执行按项目需要自行集成。选中的源码片段会交给使用者配置的模型服务，数据访问范围应按使用者环境设置。

## 2. 配置自己的仓库

建议每个项目使用独立配置和运行目录。首次接入可继续使用根目录的 `lrta.yaml`，将以下字段改为自己的值；示例路径需要替换：

```yaml
name: my-project
repo_path: /path/to/source-repository
runtime_dir: /path/to/lrta-runs/my-project-v1
experiment_id: my-project-v1
```

其他字段沿用快速上手中已验证的配置。`experiment_id` 是运行统计标签，同一个 `runtime_dir` 内保持一致，不能每个批次随意更换。`repo_path` 和 `runtime_dir` 不能指向相同目录，运行目录不能包含源码根目录。

YAML 路径相对配置文件所在目录解析；CLI 的 `--cases` 和 `--settings` 等路径相对当前终端目录解析。配置文件换位置后，需要相应调整相对路径。跨项目接入时可使用绝对路径，减少工作目录差异。

已有组织划分可通过 `modules` 映射源码前缀，业务别名可写入 `aliases`。这些是检索线索，不需要在首次接入时构造完整业务知识图。支持的解析能力与局限见 [配置参考](../configs/README.md)。

## 3. 准备用例并启动

将用户用例保存为被忽略的 `cases.local.json`，保持稳定的用例与测试点 ID。多条用例组成一个非空 `cases` 数组。输入使用 `lrta.cases/v1` 或 `normalized_manual_cases/v1`；不支持的业务平台格式先做转换。

确认宿主配置后，使用快速上手中的短命令启动。多项目配置可在 `a2h` 子命令前加 `--config configs/my-project.local.yaml`。首次建库选择空运行目录并使用 `--rebuild`；已有匹配索引时省略该参数。每个新批次使用新 ID。

用例、源码与配置会被固定到任务清单。执行期间不要修改这些输入；宿主认证由外部环境管理。恢复需要更换启动器、模型或权限时，通过 CLI 覆盖参数，不编辑原任务的配置文件。

## 4. 自动化调用与结果判定

CLI 是当前对外调用入口。平台应保存调用的批次 ID、配置版本、进程退出码、标准输出与标准错误，并读取相应的 `report.json`。当前没有 HTTP 服务或承诺稳定的 Python SDK；不建议直接耦合内部模块。

| 结果 | 平台处理 |
| --- | --- |
| 退出码 `0`，`status: completed`，`all_points_complete: true` | 该严格批次的完整性验收通过 |
| 退出码 `2`，报告存在且 `status: partial` 或 `failed` | 读取逐用例状态、错误码和检查点，按任务恢复 |
| 退出码 `2`，报告尚未生成 | 检查标准错误中的 JSON `error.code`；可能在输入或配置检查阶段失败 |
| 其他非零退出码或进程中断 | 按异常处理，检查保存的运行状态，不默认视为成功 |

不要仅检查 `complete > 0`，也不要只看模型最终文字。`--allow-partial` 是显式诊断选项，不能用于需要完整绑定的业务验收。

| 报告字段 | 含义 |
| --- | --- |
| `schema` | 当前批次报告为 `lrta.a2h-batch-report/v1` |
| `case_count`、`test_points` | 原始用例数量与原始测试点分母 |
| `point_counts` | `complete`、`partial`、`blocked`、`unbound` 数量 |
| `all_points_complete` | 原始测试点是否全部完整 |
| `cases[].case_id`、`task_id` | 输入用例 ID 与对应任务 ID |
| `cases[].stages.binding` | 单条执行状态、错误或绑定结果 |
| `completion_required` | 是否按严格完整性策略执行 |
| `binding_scope` | 当前为 `conditional_source_binding`，以原始前置成立为条件 |
| `semantic_correctness_verified`、`runtime_behavior_verified` | 独立语义审核与运行行为的验证状态，当前流程不会自动置为真 |

用例、测试点与源码断言是三个层级。模型可将一个复合测试点拆成多个断言；报告的原始测试点分母不因此缩减，也不等于断言数量。

## 5. 消费单条结果

| 路径（相对 `runtime_dir`） | 用途 |
| --- | --- |
| `a2h-batches/<批次ID>/report.json` | 批次总状态、原始计数和计时 |
| `a2h/<任务ID>/bindings.json` | 逐测试点结果、源码引用、判断与未解决项 |
| `a2h/<任务ID>/source_locator/code_anchor_index.json` | A2H 原始台账脚本写出的锚点 |
| `a2h/<任务ID>/report.json` | 单条验收结果、权限、Skill 调用及计时 |
| `a2h/<任务ID>/checkpoint.json` | 尚未完成时的缺口与恢复线索；按实际文件是否生成读取 |
| `metrics/stages/<运行ID>/stdout.jsonl` | 宿主原始会话日志，用于本地排错 |

完成之前可能没有 `bindings.json` 或最终任务报告，不应将文件缺失当作空的成功结果。单任务恢复完成后，旧批次汇总仍保留当时状态；平台应记录恢复任务的新报告作为后续事件，避免改写历史测量。

## 6. 耗时与 Token

`build_seconds` 是本批的共享建库或索引检查；`shared_build.mode` 区分 `cold_rebuild` 与 `existing_indexes`。`initial_retrieval_seconds` 表示首批材料准备，`binding_with_gap_retrieval_seconds` 包含模型绑定、补查和程序验收。

`e2e_seconds` 是本次批次的实际经过时间，包含本批建库；若此前手动建库，则不含此前时间。并发用例的耗时不能直接相加作为 E2E。Token 来自宿主提供的记录，缺失数据保持未知，不通过额外模型调用估算，也不承诺与提供方账单完全等价。

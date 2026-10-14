# 目录结构与版本管理

仓库记录产品代码、Skill、测试、配置模板、接口和使用文档。本地实验、运行产物与个人配置通过 `.gitignore` 排除，不纳入版本控制。

| 路径 | 职责 | Git |
| --- | --- | --- |
| `src/large_repo_test_agent/` | 索引、后端、检索、上下文、绑定、恢复与统计 | 记录 |
| `.claude/skills/` | 源码检索和手工用例绑定协议 | 记录 |
| `src/large_repo_test_agent/integrations/_vendor/a2h/` | 三个原始文件与来源清单 | 记录，保留上游声明 |
| `lrta.example.yaml`、`configs/*.example.yaml` | 根目录教程模板、通用配置和可选仓库示例 | 记录 |
| `examples/`、`tests/fixtures/` | 小型用例示例和合成测试源码 | 记录 |
| `tests/`、`scripts/` | 产品检查、安装与后端验证 | 记录 |
| `docs/`、依赖锁文件 | 教程、设计、接口与依赖 | 记录 |
| `lrta.yaml`、根目录 `*.local.json`、`*.local.yaml`、宿主 settings | 用户自己的配置、用例与运行设置 | 忽略 |
| `experiments/`、`runtime/`、`outputs/` | 本地实验、索引、源码材料、任务和报告 | 忽略 |
| `.tools/`、`.venv/`、`node_modules/`、`dist/` | 安装依赖、环境与构建产物 | 忽略 |

绑定产物集中在配置的 `runtime_dir`，每条用例的清单、插件、证据、判断、锚点、日志和报告分别保存。原始源码与用例保持只读，任务 ID 不复用覆盖。

wheel 包含运行必需的 Python 模块、绑定适配 Skill、源码协议和 A2H 固定子集；不依赖源码工作目录读取 Skill。第三方安装包和生成索引仍由使用者本地准备。

本地源码快照、审计和实验记录应单独存放，不纳入发行包。第三方来源保留在 [第三方说明](../THIRD_PARTY.md) 和固定包清单中；产品变化通过 Git 提交与 [变更记录](../CHANGELOG.md) 追溯。

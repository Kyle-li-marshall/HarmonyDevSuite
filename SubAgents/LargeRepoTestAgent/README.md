# LargeRepoTestAgent

LargeRepoTestAgent（LRTA）为手工测试用例提供可追溯的源码检索与 A2H 绑定能力。LRTA 根据源码和用例建立索引、检索相关实现，通过用户配置的模型环境处理绑定缺口，并输出逐测试点的结果与耗时报告。

**源码与手工用例 → 建库或复用索引 → 初始检索 → A2H 绑定 → 缺口补查 → 完整性验收 → 结果报告。**

## 使用前准备

| 需要准备 | LRTA 提供 |
| --- | --- |
| 可读取的源码目录 | 版本一致的目录与符号索引、CodeSearch 全文与关系库 |
| 符合约定格式的手工用例 JSON | 原始测试点保留、逐点绑定与未解决缺口 |
| 已配置的 Claude Code、模型服务和认证 | 中文绑定 Skill、A2H 原始源码锚定 Skill 与台账脚本 |
| 独立的运行目录 | 首批检索、定向补查、任务恢复和报告 |

推荐运行环境为 Linux 或 WSL2、Python 3.13、Node.js 22、npm、Git 和 uv。原生 Windows 当前不在支持范围内。模型服务与认证由使用者自行配置。

## 第一次使用

从 [快速上手](docs/quickstart.md) 完成一次性安装、示例配置和权限选择。教程使用两个用例、四个测试点，逐步说明操作目的、成功表现和失败处理。

本目录是 SUITE 的 uv workspace 成员，共用根目录的 `uv.lock` 和 `.venv`。进入 `SubAgents/LargeRepoTestAgent` 后按教程操作；LRTA 是独立 CLI，当前不注册平台场景。

环境激活且工作目录中已有正确的 `lrta.yaml` 与 `cases.local.json` 后，常用操作只需：

```bash
# 首次运行：在空运行目录中建库并绑定
lrta a2h batch --cases cases.local.json --id run-001 --rebuild

# 再次运行：复用匹配的索引，使用新批次 ID
lrta a2h batch --cases cases.local.json --id run-002
```

启动器、模型、权限和源码路径集中配置一次；单次运行保留输入文件与批次 ID。上述命令使用默认并发上限 4，实际并发不超过用例数量。进入新终端后先激活项目环境，继续在配置所在目录运行。

## 如何判断结果

严格批次成功时，进程退出码为 `0`，报告中 `status` 为 `completed` 且 `all_points_complete` 为 `true`。未完成的要求保留真实缺口，不会自动改成完整。报告、引用、恢复与平台接入方式见 [接入指南](docs/integration.md)。

“完整绑定”表示在原始前置条件成立时，测试点所需的源码要求和引用通过完整性检查。模型对源码的业务解释、运行环境和设备行为仍需按实际需求另行验收。LRTA 不要求额外的模型终审，也不执行设备测试或修改业务源码。

## 用例局部关系图谱

已有源码绑定结果可通过 [lrta-case-graph Skill](.claude/skills/lrta-case-graph/SKILL.md) 生成离线交互图谱，查看用例关联的模块、文件、函数、共享单元与静态调用候选。支持模块图和用例图、逐层展开、画布平移、节点拖动、缩放以及完整绑定引文。

在本目录使用根共享环境执行，输入为已有 `lrta.case-lens/v2` 数据，输出必须是尚不存在的新目录：

```bash
../../.venv/bin/python .claude/skills/lrta-case-graph/scripts/build_graph.py \
  --dataset /absolute/path/to/case-lens.json \
  --output /absolute/path/to/new-case-graph
```

也可从固定快照的已验收绑定和导出源码片段构建，参数及输入要求见 Skill。直接打开输出的 `index.html`，交付时保留同目录的 CSS、JS、图标与数据，无需 Web 服务或联网。该能力不重新绑定、不调用模型，也不修改索引或历史结果；指标表示源码关联范围，不表示设备执行覆盖率。

## 文档入口

| 阅读目标 | 文档 |
| --- | --- |
| 安装并跑通第一个示例 | [快速上手](docs/quickstart.md) |
| 换成自己的源码、用例，接入业务平台 | [项目接入指南](docs/integration.md)、[用例格式](docs/case-format.md) |
| 复用索引、观察进度、恢复失败任务 | [运行维护](docs/operations.md) |
| 查看已有用例绑定的局部关系与量化指标 | [用例关系图谱](.claude/skills/lrta-case-graph/SKILL.md) |
| 查询配置或命令参数 | [配置参考](configs/README.md)、[命令参考](docs/cli-reference.md) |
| 理解实现或参与开发 | [架构](docs/design.md)、[贡献说明](CONTRIBUTING.md)、[开发验证](docs/testing.md) |
| 查看依赖来源与目录边界 | [第三方说明](THIRD_PARTY.md)、[仓库管理](docs/repository-layout.md) |

产品代码位于 `src/large_repo_test_agent/`，中文 Skill 位于 `.claude/skills/`。索引、任务、日志和报告集中写入配置的 `runtime_dir`；个人配置、业务用例与运行产物不进入 Git。

LRTA 面向大仓库的检索与上下文恢复需求；目标规模的容量、召回率和运行时间需在实际仓库验证。用例平台、校准修订、应用代码修复和设备执行由调用方在结果之上接入。

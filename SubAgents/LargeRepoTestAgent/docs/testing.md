# 开发验证

产品自动化测试与业务实验记录分别维护。`tests/` 保留检索层的可重复回归，不存放 Telegram 会话、业务绑定报告或耗时记录。

## 产品检查

从 `SubAgents/LargeRepoTestAgent` 目录执行，共用 SUITE 根环境与锁文件：

```bash
bash scripts/check.sh
bash scripts/check.sh --codesearch
uv build --package large-repo-test-agent --out-dir dist
```

普通检查使用临时目录中的合成源码，不扫描 Telegram、不访问模型。真实 CodeSearch 检查要求预先安装固定发行包，在临时合成仓库中建库；未显式启用时相关测试会跳过。真实 Telegram 检查入口 `scripts/check_telegram_codesearch.sh` 只在已授权业务检查时执行。

`tests/unit/` 覆盖契约、配置、版本边界、补丁和指标等局部行为；`tests/integration/` 覆盖索引、检索、上下文、任务恢复、后端和 CLI；`tests/fixtures/` 只包含合成测试数据。产品默认测试不导入实验专用执行器。

批量绑定测试使用本地合成宿主进程，实际覆盖四进程峰值与补位、单条失败隔离、30 测试点总数、usage 并发去重、源码归属、增量断言保留、幂等恢复和预算受阻。宿主只生成测试日志与确定性决策，不请求网关；A2H 台账仍执行固定包的原始脚本。CodeSearch 并发锁通过模拟客户端检查，不声称真实同库四读已经验收。

`test_quickstart.py` 直接读取仓库自带的示例，在临时目录分别使用 native 和 CodeSearch 建库，验证两条用例、四个测试点的调度与报告。确定性宿主用于检查工程路径，不构成独立业务语义审核。

`test_documented_workflow.py` 从快速上手与运维文档中提取带 `lrta:` 标记的 Bash 代码块，直接执行安装后的 `lrta` 命令。它覆盖只读自检后首次建库、再次运行复用索引、单条失败后恢复、旧报告保留、分阶段建库及纯检索不启动模型，并使用含空格的工作目录检查路径处理。复制命令重复执行时还会检查本机配置和用例没有被覆盖。依赖安装和真实认证另行验证，不在该测试中访问模型服务。

## 安装包验证

先执行上面的构建命令，再运行已安装 wheel；`--no-project` 与独立依赖环境避免使用当前可编辑安装，脚本也会检查实际模块来源：

```bash
uv run --no-project --python ../../.venv/bin/python \
  --with ./dist/large_repo_test_agent-0.1.0-py3-none-any.whl \
  python -I scripts/check_distribution.py

uv run --no-project --python ../../.venv/bin/python \
  --with ./dist/large_repo_test_agent-0.1.0-py3-none-any.whl \
  python -I scripts/check_distribution.py \
  --codesearch .tools/codesearch/node_modules/codesearch/dist/cli/index.js
```

检查包含安装包内的 Skill、原始 A2H 文件校验、上述文档命令流程、原始台账、跨目录启动器和源码只读。程序输出 `synthetic_host_only: true`，不会调用真实模型。LRTA 源码发行包包含示例、配置模板、测试与验证脚本；教程中的 workspace 安装步骤需要完整 SUITE 源码仓，独立安装包使用其标准 Python 包元数据安装。

CI 可复用 `scripts/check.sh`、上述包构建与验证命令。普通检查不需要认证；CodeSearch 检查单独准备固定发行包，并保留安装清单。模型 API 密钥不进入普通 CI。托管平台的工作流配置由目标仓库的贡献规范决定。

## 真实模型验证

使用 [快速上手](quickstart.md) 的示例或自己的用例，在本机配置实际启动器、模型和权限后显式执行。记录代码版本或文件哈希、CodeSearch 版本、用例数量、原始测试点数量、宿主身份、绑定状态、缺口、耗时及实际可得的 usage。

真实运行结果存放在 `runtime_dir`，与自动化测试分开；公开仓不包含个人启动器、网关配置、模型日志或运行数据库。没有完成的用例如实标为未完成，不能用合成宿主的通过结果补齐真实成绩。

## 业务记录

本地业务实验可统一放入 `experiments/<实验ID>/`，整个目录默认被 Git 忽略。需要保留的实验定义与结果由使用者单独管理。实验专用测试不参与产品默认测试收集。目录边界见 [仓库管理](repository-layout.md)。

合成测试通过、源码引用校验通过、模型提交完整绑定、独立语义审核和设备执行通过是不同结论。目标规模容量、业务召回与错误关联、A2H 端到端质量需要独立验收，不由测试数量或历史模型自报状态推导。

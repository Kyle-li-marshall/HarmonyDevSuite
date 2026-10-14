# 快速上手

本教程从 HarmonyAINativeSUITE 源码仓安装 LRTA，运行两个手工用例、四个测试点，取得完整绑定报告，然后复用索引运行第二个批次。无需先了解内部状态机，也无需手动开启 Claude Code 交互窗口。

先在 SUITE 根目录执行 `cd SubAgents/LargeRepoTestAgent`，下文所有命令均在该 LRTA 目录执行。建议从新克隆的 SUITE 仓库开始；已有 `lrta.yaml`、`cases.local.json` 或历史运行目录时，先确认它们属于本次示例。教程中的复制命令保留已有本机文件，不覆盖其内容。

## 1. 确认环境

| 依赖 | 本教程使用方式 |
| --- | --- |
| Linux 或 WSL2 的 Bash 终端 | 当前实现使用 POSIX 文件锁和进程组；原生 Windows 不支持 |
| uv、Git、Node.js 22 和 npm | uv 安装锁定的 Python 环境，Git 与 npm 安装固定 CodeSearch |
| Python 3.13 | 开发验证基线；解释器需满足 SUITE 根 `pyproject.toml` 的范围 |
| Claude Code 或兼容启动器 | 真实绑定阶段启动；使用自己的模型服务、账户或网关 |

uv 和 Claude Code 的安装方式分别见 [uv 安装文档](https://docs.astral.sh/uv/getting-started/installation/) 与 [Claude Code 安装文档](https://code.claude.com/docs/en/setup)。模型服务地址和认证留在宿主环境，不写入公共配置。

检查终端中的工具：

```bash
uv --version
git --version
node --version
npm --version
claude --version
```

如果使用自定义启动器，将最后一条中的 `claude` 换成实际命令，并在第 4 步填写同一个启动器。能显示版本表示命令可执行；模型认证和服务可用性由实际绑定验证，不由版本命令判断。

## 2. 安装并激活环境

目的：安装 LRTA 及锁定依赖，并让当前终端可以直接使用短命令 `lrta`。

<!-- lrta:install -->
```bash
uv sync --project ../.. --group lrta --frozen --inexact
source ../../.venv/bin/activate
lrta --help
```

成功表现：最后一条显示 LRTA 子命令列表。本步骤不调用模型。LRTA 作为 workspace 成员安装到 SUITE 根 `.venv`，依赖由根 `uv.lock` 统一固定；本目录不创建环境或锁文件。`--inexact` 保留已安装的其他 SUITE 依赖组。每次打开新终端，在 LRTA 目录执行 `source ../../.venv/bin/activate` 即可；项目依赖没有变化时无需重复安装。

## 3. 安装 CodeSearch

目的：获得实际建库与查询所用的后端，安装包保存在 `.tools/codesearch/`。

<!-- lrta:install-backend -->
```bash
python scripts/install_codesearch.py
```

安装器从上游固定提交取得归档，校验 SHA-256，安装 Node 依赖并应用受控补丁。成功后生成 `.tools/codesearch/installation.json`，其中包含 CLI 路径和补丁身份。首次安装需要访问上游 Git 仓库及 npm，耗时受网络影响；不调用模型，也不处理业务源码。

已有匹配的安装时可跳过。安装失败应先解决网络或依赖错误，不切换成其他后端后继续声称完成了 CodeSearch 验证。

## 4. 准备示例与宿主配置

目的：创建自己的配置和用例文件；后续命令默认读取当前目录的 `lrta.yaml`。

<!-- lrta:inputs -->
```bash
test -e lrta.yaml || cp lrta.example.yaml lrta.yaml
test -e cases.local.json || cp examples/task-board/manual_cases.json cases.local.json
```

模板已填写源码目录 `examples/task-board/repository/` 和输出目录 `runtime/quickstart/`。示例是一个内存任务管理模块，不需要编译 Java 或启动设备。复制的两个本机文件均被 Git 忽略。

打开 `lrta.yaml`，确认启动器、模型和权限。使用已经配置好的标准 Claude Code，且明确允许本次示例的非交互会话使用全权限时，将对应三项设置为：

<!-- lrta:host-settings -->
```yaml
claude_command: claude
model: null
permission_mode: bypassPermissions
```

这里只修改对应字段，其余配置保留。`model: null` 继承宿主模型；自定义启动器和模型应填写实际可用值。全权限通过配置显式选择，不会被 LRTA 自动开启。需要受限权限的环境可保持 `default`，并预先在宿主设置中授权所需的 Read、Write、Bash、Glob、Grep 和 Skill 工具。工具权限、设置文件与路径规则见 [配置参考](../configs/README.md)。

## 5. 执行只读自检

<!-- lrta:doctor -->
```bash
lrta doctor
```

成功表现：JSON 中 `ok: true`、`read_only: true`。此命令检查配置、源码目录、SQLite FTS5 和解析工具链信息，不创建运行目录，不生成索引，也不调用模型。可安全重复执行后再启动首次建库。

`checks_not_run` 明确列出未检查的项目：模型认证、CodeSearch 库健康和全仓源码清点。自检成功后，仍需完成下一步实际运行。

## 6. 首次建库与绑定

前提：`runtime/quickstart/` 不存在或为空，且第 4 步的宿主配置已经可用。批次 ID `run-001` 表示这次独立运行。

<!-- lrta:cold -->
```bash
lrta a2h batch --cases cases.local.json --id run-001 --rebuild
```

程序依次执行：建立 LRTA 索引、建立 CodeSearch 全文与关系库、按用例准备首批源码、启动 Claude Code 绑定、按明确缺口补查、验收并写报告。建库与初始检索不调用模型；绑定及其后续推理会调用用户模型服务。

默认并发上限为 4，本示例只有两条用例，最多同时运行两个会话。需要降低并发时添加 `--concurrency 1`。源码读取与判断会持续一段时间，终端最终输出批次报告；运行中观察方式见 [运行维护](operations.md)。没有固定的通用耗时承诺。

完整成功时进程退出码为 `0`，报告满足：

```json
{
  "status": "completed",
  "case_count": 2,
  "test_points": 4,
  "all_points_complete": true,
  "point_counts": {"complete": 4, "partial": 0, "blocked": 0, "unbound": 0}
}
```

这是报告的关键字段示例，完整文件还包含任务 ID、源码身份和计时。若有错误或缺口，保持真实状态并按 [失败处理](operations.md) 处理，不启用部分结果模式来代替完整验收。

## 7. 查看报告

批次主报告为 `runtime/quickstart/a2h-batches/run-001/report.json`。以下命令显示摘要，不调用模型：

<!-- lrta:summary -->
```bash
python - <<'PY'
import json
from pathlib import Path
report = json.loads(Path("runtime/quickstart/a2h-batches/run-001/report.json").read_text())
print(json.dumps({key: report[key] for key in (
    "status", "case_count", "test_points", "all_points_complete", "point_counts", "e2e_seconds"
)}, ensure_ascii=False, indent=2))
PY
```

每条用例的详细结果位于 `runtime/quickstart/a2h/<任务ID>/`，其中 `bindings.json` 保存测试点与源码的对应关系，`source_locator/code_anchor_index.json` 是原始 A2H 台账。任务 ID 从批次的 `cases[].task_id` 获取，不用猜测目录名称。

报告判定、数据接口和耗时口径见 [接入指南](integration.md)。完整源码绑定仍以声明的前置条件成立为假设，报告不会把未执行的设备测试或独立语义审核标为通过。

## 8. 复用索引再次运行

源码、索引解释配置与工具链兼容时，使用新批次 ID，并省略 `--rebuild`：

<!-- lrta:reuse -->
```bash
lrta a2h batch --cases cases.local.json --id run-002
```

这次重新检索并重新绑定，复用的是已有索引，旧绑定结论不会自动变成本次答案。新报告写入 `runtime/quickstart/a2h-batches/run-002/report.json`，`shared_build.mode` 为 `existing_indexes`；`run-001` 的结果保留。

不要在有历史产物的目录再次使用 `--rebuild`。源码或实现变化需要重新建库时，使用新的 `runtime_dir`。失败任务的原地恢复使用 `a2h run <任务ID> --resume`，详见 [运行维护](operations.md)。

## 下一步

跑通示例后，按 [项目接入指南](integration.md) 替换源码、用例和输出目录。日常只需要维护一次项目配置，运行时填写用例文件和新批次 ID；参数细节见 [命令参考](cli-reference.md)。

# 配置参考

推荐在工作目录保存一个本机 `lrta.yaml`，CLI 默认读取它。第一次使用从根目录的 [lrta.example.yaml](../lrta.example.yaml) 复制；它的路径按最终位于根目录的 `lrta.yaml` 编写，不要将模板移动到别处后继续沿用原相对路径。

`configs/lrta.example.yaml` 是多项目配置示例，适合复制为同目录的 `my-project.local.yaml`，并通过 `lrta --config configs/my-project.local.yaml ...` 使用。`telegram.codesearch.example.yaml` 需要使用者另行提供相应源码。

## 必须理解的字段

| 字段 | 含义与规则 |
| --- | --- |
| `repo_path` | 源码目录，必填，必须存在 |
| `runtime_dir` | 索引、任务与报告目录；建议显式设置并与源码分开 |
| `name` | 源码项目名称，用于报告和任务说明 |
| `retrieval_backend` | 本教程使用 `codesearch`；`native` 是显式可选的本地后端 |
| `codesearch_command` | CodeSearch CLI 的参数数组；使用 CodeSearch 时必填，不拼接 shell 命令 |
| `metrics_enabled` | 批次计时要求 `true` |
| `experiment_id` | 统计标签；同一运行目录中保持稳定，不等于每次的批次 ID |
| `claude_command` | Claude Code 或自定义启动器的单个可执行文件，默认 `claude` |
| `model` | 模型名称；`null` 或省略时使用宿主配置 |
| `permission_mode` | `default`、`acceptEdits`、`dontAsk` 或 `bypassPermissions`；默认 `default` |
| `claude_settings` | 可选的用户宿主设置文件路径 |

## 路径与覆盖关系

YAML 中的源码、运行目录、索引引用、设置文件、含路径的启动器和 CodeSearch JavaScript 入口均相对配置文件解析。PATH 命令名如 `node` 和 `claude` 保留原样。CLI 相对路径按调用目录解析，模型启动前会固定需要的绝对路径。

CLI 的 `--claude`、`--model`、`--settings`、`--permission-mode` 覆盖对应宿主配置；`--config` 必须位于子命令前。认证由用户环境提供，不写入公共模板。

并发数、用例文件和批次 ID 当前由 CLI 的 `--concurrency`、`--cases`、`--id` 指定；不是 YAML 配置项。并发默认为 4，可选 1 至 4。未知 YAML 字段会被拒绝。

## 权限与认证

模型通过非交互 Claude Code 会话运行，需要访问任务插件、指定源码材料并通过 Bash 调用 LRTA CLI。全权限需使用者显式选择 `bypassPermissions`。使用受限模式时，在宿主设置中授权所需工具和路径；LRTA 不会自动提升权限。

`lrta doctor` 不验证模型认证。配置可用的启动器后，实际运行会校验成功的 Skill 调用和请求的权限模式。失败恢复时可用 CLI 覆盖宿主选项；不要改动历史任务已固定的原配置文件。

## 检索与完整性

| 字段 | 建议 |
| --- | --- |
| `build_target` | 对当前源码解释目标做稳定标记；不是编译命令 |
| `modules`、`aliases` | 按项目实际结构提供模块前缀与检索词，可先沿用示例或留空 |
| `backend_fallback` | 保持 `false`，防止后端失败后误认成 CodeSearch 成果 |
| `graph_mode` | 默认 `on_demand`，按任务需要取得局部关系 |
| `require_source_checks` | 正式绑定保持 `true`，要求断言有持久化源码引用 |
| `max_context_rounds`、`max_total_context_tokens` | 模板均为 `0`，不设置累计轮数或 Token 硬上限；无进展保护仍生效 |
| `backend_timeout_seconds` | 后端操作超时，按仓库规模配置；不是模型整体推理时限 |

Java、Kotlin、JavaScript、TypeScript、Python、C/C++ 使用对应解析器；资源与其他文本的处理深度取决于格式。源码语言存在文件扩展名映射不等于拥有完整编译语义，编译变体、动态调用和外部服务行为需要按实际范围判断。

修改索引解释配置或实现可能需要重建索引。仅切换模型和权限不改变源码解释指纹，但任务仍固定原配置文件哈希；新实验使用新任务，恢复使用原配置和 CLI 覆盖。

根目录的 `lrta.yaml`、`*.local.yaml`、`*.local.yml`、`*.local.json`，以及 `configs/` 下的本机配置、`.claude/settings*.json` 均忽略。示例 `cases.local.json` 也不进入 Git。

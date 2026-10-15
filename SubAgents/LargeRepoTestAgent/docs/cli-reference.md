# 命令参考

安装并激活项目环境后使用 `lrta`。默认读取调用目录的 `lrta.yaml`；多配置调用使用 `lrta --config <文件> <子命令>`。各命令的完整参数可通过 `--help` 查看。

## 常用命令

| 命令 | 目的 | 调用模型 |
| --- | --- | --- |
| `doctor` | 只读检查配置、SQLite 和解析工具链信息 | 否 |
| `a2h batch` | 一批用例的检索、绑定、补查、验收和汇总 | 是 |
| `a2h status <任务ID>` | 查看当前缺口与状态材料 | 否 |
| `a2h run <任务ID> --resume` | 继续已存在的失败执行尝试 | 是 |
| `backend status` | 查看已构建后端的实际状态 | 否 |

`a2h batch` 必填 `--cases <JSON>` 和 `--id <批次ID>`。`--rebuild` 只用于空运行目录的首次建库。省略该参数时复用匹配的索引，重新执行本批检索与绑定。

| 可选参数 | 含义 |
| --- | --- |
| `--concurrency 1..4` | 批次并发上限，默认 4 |
| `--claude <可执行文件>` | 覆盖配置中的启动器 |
| `--model <名称>` | 覆盖配置或宿主模型 |
| `--settings <文件>` | 覆盖宿主设置文件 |
| `--permission-mode <模式>` | 覆盖配置中的权限选择 |
| `--timeout <秒>` | 可选宿主进程超时；默认不设置该上限，超时保留失败状态 |
| `--allow-partial` | 允许部分结果的显式诊断模式，不用于完整绑定验收 |

批次 ID 最多 48 个字符，建议使用字母、数字、连字符和下划线组合。每次独立测量使用新 ID。恢复时的任务 ID 从原批次报告读取。

## 分阶段与高级入口

| 命令 | 用途 |
| --- | --- |
| `index build` | 建立 LRTA 本地索引 |
| `backend build --mode single` | 建立 CodeSearch 单仓库索引 |
| `a2h prepare --cases ... --case ... --id ...` | 固定单条用例和运行插件 |
| `a2h retrieve <任务ID>` | 生成首批源码材料，不标记绑定完成 |
| `a2h run <任务ID>` | 启动单条真实绑定；缺少首包时会先检索 |
| `a2h context <任务ID> --section ...` | 按要求、源码片段或变化分页读取材料 |
| `a2h validate <任务ID>` | 对已有绑定草稿做程序检查，不调用模型 |
| `metrics report` | 汇总已有计时与宿主 usage |

`search`、`locate`、`read`、`graph`、`evidence` 是源码访问和上下文恢复接口；`a2h advance`、`a2h finish` 是模型的增量决策接口。常规接入通过批次或单任务入口运行，不需要手工编写这些内部反馈。

`index verify` 会全仓清点，不作为每条用例的常规步骤。`index reuse --revision ...` 需要可核对的 Git 基线；目标版本不兼容时，应在新运行目录重新建库，不能改写哈希绕过检查。

输出字段与退出码见 [接入指南](integration.md)，恢复与重跑方式见 [运行维护](operations.md)。

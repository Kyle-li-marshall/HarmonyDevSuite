# 运行维护与故障处理

运行前激活项目环境，并进入配置所在目录。以下例子沿用 [快速上手](quickstart.md) 的 `lrta.yaml` 和用例文件。原始源码、用例与历史结果保留，不通过删除产物或修改完成状态绕过问题。

## 选择正确的运行方式

| 目的 | 方式 | 保留什么 |
| --- | --- | --- |
| 第一次建立该版本的索引并绑定 | 空 `runtime_dir`，新批次 ID，`a2h batch ... --rebuild` | 新建两层索引和本批全部结果 |
| 对同一兼容版本再次测量 | 新批次 ID，省略 `--rebuild` | 复用索引，重新检索和绑定，旧批次不变 |
| 接着完成某条失败任务 | 原任务 ID，`a2h run ... --resume` | 已保存的源码、增量判断和尝试记录 |
| 源码或实现变化后重新建库 | 新配置与新的 `runtime_dir` | 原版本索引和任务保持可追溯 |

新批次 ID 与恢复任务 ID 不是同一概念。批次 ID 由调用方指定，任务 ID 由报告的 `cases[].task_id` 提供。

## 查看运行进度

批次报告在开始、用例状态变化及结束时更新，不是逐秒心跳。单次模型调用耗时较长时，报告时间可能暂时不变；结合原始日志观察会话是否仍在输出。

```bash
lrta a2h status run-001-c0001
```

使用实际任务 ID；任务尚未准备好时状态材料可能还未生成。示例的宿主日志在 `runtime/quickstart/metrics/stages/<运行ID>/stdout.jsonl`，会话启动后可对实际日志文件使用 `tail -f`。日志可能包含源码及模型输出，留在本地。

`lrta doctor` 可重复执行，只检查配置、SQLite 和工具链信息，不改变运行目录。建库后还可以用 `lrta backend status` 检查实际 CodeSearch 库；该命令不能替代首次建库。

## 失败与恢复

例如，复用索引启动批次 `run-003`：

<!-- lrta:retry-batch -->
```bash
lrta a2h batch --cases cases.local.json --id run-003
```

如果报告显示第二条用例失败，先读取该条错误。下面使用对应任务 `run-003-c0002` 举例；实际接入应从报告取 ID：

<!-- lrta:failed-status -->
```bash
lrta a2h status run-003-c0002
```

解决可执行文件、认证、临时服务错误或权限配置后，用原任务 ID 继续：

<!-- lrta:resume -->
```bash
lrta a2h run run-003-c0002 --resume
```

需要临时更换宿主时可追加 `--claude <启动器>`、`--model <模型>`、`--settings <设置文件>` 或 `--permission-mode <模式>`。保留原配置、源码与用例文件；任务校验完整配置哈希，直接修改已使用的 YAML 会阻止继续执行。

成功恢复会生成该任务的新报告与尝试记录，不改写 `run-003` 的旧批次汇总。平台应同时保留原批次和恢复结果。已经成功的任务要做新测量时使用新 ID，不再使用 `--resume`。

Ctrl+C 会停止新用例补位，并终止当前宿主进程组，保存当时的任务状态。能否立即恢复取决于准备阶段是否已建立任务与尝试记录；没有尝试记录时使用新批次，不伪造恢复状态。

## 错误定位

| 错误或现象 | 检查与下一步 |
| --- | --- |
| `invalid_config` | 检查路径、类型和字段；配置相对其所在目录解析 |
| `experiment_runtime_not_empty` | 冷建库换空运行目录；已有索引的复测省略 `--rebuild` |
| `backend_not_built` | 本地索引之后还需完成 CodeSearch 建库 |
| `stale_index` | 配置或实现不兼容；在新运行目录重新建立两层索引 |
| `task_exists` | 新运行换 ID；已有失败任务使用 `--resume` |
| `a2h_no_attempt` | 任务尚未进入可恢复的执行尝试，检查准备状态并创建新运行 |
| 模型认证失败或工具被拒绝 | 检查实际启动器、服务和权限；需要时用 CLI 覆盖宿主选项恢复 |
| `a2h_skill_not_invoked` | 检查插件是否加载，以及两个指定 Skill 是否成功调用 |
| `a2h_no_binding_progress` | 检查缺失源码、原始要求与模型输出；不能删减测试点换取完整状态 |
| 报告不存在 | 可能在创建批次前失败，先检查进程退出码及标准错误 |

程序性错误通常输出包含 `error.code` 和 `error.message` 的 JSON；模型错误还要结合该任务的 `run.json`、尝试记录和会话日志定位。

## 分阶段建库与检索

需要单独测量或调试时可使用底层入口。对于新运行目录，先建立本地索引，再建立 CodeSearch 库：

<!-- lrta:manual-build -->
```bash
lrta index build
lrta backend build --mode single
lrta backend status
```

随后只准备一条用例的源码材料：

<!-- lrta:retrieve-only -->
```bash
lrta a2h prepare --cases cases.local.json --case TASK-001 --id inspect-001
lrta a2h retrieve inspect-001
lrta a2h context inspect-001 --section overview
```

这些命令不调用模型。首批材料已就绪后，执行 `lrta a2h run inspect-001` 才开始真实绑定，缺口仍可继续补查。整批运行与分阶段操作是不同启动方式，不要在同一历史运行目录重复执行冷建库。

## 版本与产物管理

索引记录源码快照和实现指纹，历史任务记录输入与配置身份。升级 LRTA 或修改源码后，先保留旧配置及运行目录，再用新目录验证；不手改清单哈希绕过兼容性检查。高级索引复用证明见 [CodeSearch 后端](codesearch.md) 和命令帮助。

`runtime_dir` 中的索引、后端库、任务材料、插件、状态和检查点共同支撑恢复。需备份时作为完整集合处理，不只复制最终报告后声称仍可继续执行。删除过期运行由使用者明确决定；工具不会自动覆盖同名批次。

当前为单机、单用户的目录工具，不提供多租户隔离或分布式调度。目标规模上的建库资源、检索表现和模型成本应单独测量；合成用例或源码引用检查通过不等于独立语义审核、运行环境或设备测试通过。

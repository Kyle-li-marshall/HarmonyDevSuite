# 根因分析报告：task-ff09367e ui-generate 节点耗时 3.5 小时

## 0. 结论修正

**之前的分析是错误的。** 之前认为根因是"子代理完成事件未传达到主 Agent 进程，导致 Agent 等待 3 小时"。但提取 SQLite 数据库证据后，事实完全不同：

- **两个子代理与 3 小时卡顿无关。** 它们在 19:54-19:59 之间运行，各耗时约 30 秒，远在 3 小时卡顿开始（20:27）之前就已完成。
- **3 小时卡顿的真正原因是一个 `devecocli build` 工具调用。** Agent 在 20:26:41 调用 `devecocli build`，直到 23:27:15 才输出工具完成事件，间隔 180 分钟。
- **子代理 stale 检测和心跳监控在 20:17 之后已经稳定运行**，从 20:27 起进入纯静默状态。

---

## 1. 任务概况

| 字段 | 值 |
|---|---|
| 任务 ID | task-ff09367e |
| 场景 | d2c-figma-to-arkui |
| 节点 | ui-generate |
| Agent | Sisyphus - ultraworker（OpenCode） |
| 模型 | glm-5.2（阿里云） |
| 节点总耗时 | 12949 秒（约 3 小时 36 分钟） |
| 节点状态 | succeeded（第 2 轮门禁自动修复后通过） |
| 任务整体状态 | interrupted（下游 arkui-capture 节点被服务重启中断） |

---

## 2. 完整时间线（四源交叉比对）

> 时间基准：Asia/Shanghai (UTC+8)
> 数据源：protocol.jsonl（Agent 内部协议记录）、stdout.log（平台侧 stdout 归档）、events.jsonl（平台事件流）、SQLite opencode.db（Agent 会话数据库）

### 2.1 阶段一：项目分析（19:53:52 - 19:57:06，正常）

| 时间 | 事件 | 证据来源 |
|---|---|---|
| 19:53:52 | Agent 会话创建 | SQLite: session.time_created = 1785758031963 |
| 19:53:57 | 协议 step_start | protocol.jsonl 行 1 |
| 19:54:21 | todowrite + 解读任务 | protocol.jsonl 行 2-3 |
| 19:54:40 | **子代理 1 启动**（multimodal-looker，描述 UI） | SQLite: ses_0388621c.time_created = 1785758080574 |
| 19:55:10 | 子代理 1 **完成**（30 秒） | SQLite: ses_0388621c.time_updated = 1785758110477 |
| 19:55:10 | Agent look_at 预览图 | protocol.jsonl 行 9 |
| 19:57:06 | 读取 Skill 知识库完成 | protocol.jsonl 行 44 step_finish |

### 2.2 阶段二：子代理调用与 stale 检测（19:57:14 - 20:05:17，**子代理问题区域**）

| 时间 | 事件 | 证据来源 |
|---|---|---|
| 19:57:14 | Agent 读取 Skill references | protocol.jsonl 行 46 |
| 19:58:53 | Agent 开始 bash 获取预览图尺寸 | protocol.jsonl 行 54 |
| 19:58:50 | 平台第一次心跳（silence=88s） | events.jsonl 行 4 |
| 19:59:01 | **子代理 2 启动**（multimodal-looker，水平构图分析） | SQLite: ses_03882249.time_created = 1785758341985 |
| 19:59:27 | 子代理 2 **完成**（26 秒） | SQLite: ses_03882249.time_updated = 1785758367733 |
| 19:59:27 | Agent look_at 确认构图 | protocol.jsonl 行 56 step_finish |
| 20:04:55 | Agent 读取 knowledge-base/index.md | protocol.jsonl 行 59（与行 56 间隔 328 秒） |
| 20:05:17 | API 文档读取完成 | protocol.jsonl 行 72 step_finish |

**子代理 stale 检测记录（events.jsonl）：**

| 平台事件 | 时间 | 说明 |
|---|---|---|
| subagent_running | 19:54:49 | 子代理 1 被检测到运行中 |
| subagent_completed | 19:57:50 | 子代理 1 被标记 stale 并自动完成（120s 超时） |
| subagent_running | 19:59:50 | 子代理 2 被检测到运行中 |
| subagent_completed | 20:01:50 | 子代理 2 被标记 stale 并自动完成 |
| subagent_running（重复） | 20:16:43 | 两个旧 session 被重新登记为 running |
| subagent_completed（重复） | 20:17:43 | 两个旧 session 再次被 stale 自动完成 |

> **关键发现**：子代理实际在 19:55 和 19:59 就已完成（SQLite 证据），但平台在 120 秒后才检测到 stale。stale 自动完成只影响平台事件流，不影响 Agent 进程本身。Agent 在 19:59:27 就已通过 `look_at` 工具获得了构图分析结果。

### 2.3 阶段三：代码生成（20:05:19 - 20:26:31，正常但慢）

| 时间 | 事件 | 证据 |
|---|---|---|
| 20:05:19 | step_start（推理阶段） | protocol.jsonl 行 73 |
| 20:05:19 - 20:15:43 | **推理 10 分 24 秒**（reasoning 32000 tokens，step_finish reason=length） | protocol.jsonl 行 73-74 |
| 20:15:47 | **用户第二次输入** | SQLite: msg#13 time_created |
| 20:17:00 | 复制 52 个 Figma 资产 | protocol.jsonl 行 76 |
| 20:24:16 | 写入 MusicPage.ets + CaptureTarget.ets + config | protocol.jsonl 行 88-90 |
| 20:24:35 | 检查 devecocli 可用性（版本 1.2.0） | protocol.jsonl 行 95 |
| 20:26:31 | 修复场景网格容器样式 | protocol.jsonl 行 98-100 step_finish |

### 2.4 阶段四：devecocli build 卡顿（20:26:34 - 23:27:15，**3 小时卡顿区域**）

| 时间 | 事件 | 证据 |
|---|---|---|
| **20:26:34** | step_start：构建验证第 1 轮 | protocol.jsonl 行 101 |
| **20:26:36** | Agent 输出："现在开始构建验证（第 1 轮）。正在运行 `devecocli build`。" | protocol.jsonl 行 102 |
| **20:26:41** | `devecocli build` 命令开始执行（time.start） | protocol.jsonl 行 103: time.start=1785760034120 |
| 20:27:43 | 最后一次心跳 silence 重置（67.9s） | events.jsonl 行 31 |
| 20:28:43 | silence 开始单调增长（127.9s） | events.jsonl 行 32 |
| 20:28 - 23:26 | **201 条心跳，silence 从 128s 单调增长至 10811s，无任何重置** | events.jsonl 行 32-210 |
| **23:27:15** | `devecocli build` tool_use 完成事件输出（time.end） | protocol.jsonl 行 103: time.end=1785770835196 |
| 23:27:15 | step_finish | protocol.jsonl 行 104 |

> **3 小时卡顿的核心证据**：protocol.jsonl 行 103 是一条 `tool_use` 记录，其 `time.start=1785760034120`（20:26:41），`time.end=1785770835196`（23:27:15），间隔 **10801 秒（180 分钟）**。SQLite 同步印证：msg#19 time_created=20:26:31，time_updated=23:27:15，间隔 10844 秒。

### 2.5 阶段五：产物验证与完成（23:27:29 - 23:29:39，正常）

| 时间 | 事件 | 证据 |
|---|---|---|
| 23:27:29 | step_start | protocol.jsonl 行 105 |
| 23:28:04 | 验证 HAP 产物（8.4MB） | protocol.jsonl 行 107 |
| 23:28:55 | 写入 result.json | protocol.jsonl 行 111 |
| 23:29:06 | 验证 result.json 有效 JSON | protocol.jsonl 行 115 |
| 23:29:19 | 全部 todo 完成 | protocol.jsonl 行 118 |
| 23:29:38 | 最终总结，step_finish reason=stop | protocol.jsonl 行 122-123 |

---

## 3. 根因分析

### 3.1 卡顿定位

**卡顿精确定位在 protocol.jsonl 行 103 的 `tool_use` 记录上。**

该记录是 `bash` 工具调用，执行 `devecocli build`，其时间字段为：
- `time.start = 1785760034120` → 2026-08-03 20:26:41.120 CST
- `time.end = 1785770835196` → 2026-08-03 23:27:15.196 CST
- **间隔 = 10800.076 秒 = 180 分 0.076 秒**

### 3.2 devecocli build 实际执行时间

从 tool_use 的 output 内容提取的关键信息：
```
BUILD SUCCESSFUL in 14s 990ms
CompileArkTS完成
```

**devecocli build 命令本身只执行了 15 秒就成功了。** 但 tool_use 记录的 time.end 跨越了 3 小时。

### 3.3 3 小时延迟的成因

tool_use 记录中有两个关键证据字段：

**证据 1**：output 中包含：
```
shell tool terminated command after exceeding timeout 600000 ms
```

**证据 2**：output 的 metadata 中 `exit` 字段为 `null`：
```json
"metadata": {
  "output": "...BUILD SUCCESSFUL in 14 s 990 ms...",
  "exit": null,
  "truncated": false
}
```

`exit: null` 是决定性证据：**devecocli build 进程从未向 OpenCode shell 工具返回退出码**。

#### 执行链重建

1. `20:26:41` — OpenCode shell 工具启动 `devecocli build` 子进程（实际通过 PowerShell 执行 `devecocli.ps1` → `node cli.js`）
2. `20:26:56`（约） — hvigor 构建在 15 秒内完成，输出 `BUILD SUCCESSFUL`
3. `devecocli` Node 进程构建完成后**没有退出**，因为 hvigor 启动了一个 **daemon**（守护进程）
4. OpenCode shell 工具在 600 秒（10 分钟）后触发内部超时，输出 "shell tool terminated command after exceeding timeout"
5. 但 shell 工具的 `time.end` 和 `exit` 字段表明：它**仍在等待进程退出**，`exit` 为 null 说明进程从未退出
6. `23:27:15` — 进程最终退出（可能因系统休眠恢复、资源回收或其他外部原因），shell 工具才记录 `time.end` 并输出 tool_use 完成事件

#### 根因：hvigor daemon 阻止进程退出

devecocli 的构建通过 hvigor 执行。从构建输出可以看到：
```
hvigor client: Starting hvigor daemon.
Hvigor Daemon started in 1.53 s
```

hvigor 是一个类似 gradle daemon 的守护进程机制。构建完成后，hvigor daemon **不会自动退出**，它会保持运行以加速后续构建。这导致：

- `devecocli build` 的 Node 进程在构建完成后仍在运行（等待 daemon）
- OpenCode shell 工具等待 `devecocli` 进程退出，但进程因 daemon 不退出而不退出
- OpenCode 的 600 秒超时只关闭了 stdout 管道（产生了 "terminated" 消息），但**没有杀死整个进程树**
- 进程直到 3 小时后才真正退出

#### 本地复现验证

在本地用 `Start-Process -PassThru` 方式运行 `devecocli build`（通过 node 直接调用 cli.js），进程在 **8 秒内退出**。但这是因为本地运行时 hvigor daemon 因 sandbox 锁文件限制直接报错退出（`daemon-sec.json.lock` 冲突），而不是正常完成。

在正常构建场景（task-ff09367e 中），hvigor daemon 成功启动并完成构建，但 daemon 本身不退出，导致 devecocli 进程也不退出。

### 3.4 子代理 stale 检测（次要问题，与 3 小时卡顿无关）

子代理 stale 检测机制存在两个问题，但它们**不是本次 3 小时卡顿的原因**：

1. **误判 stale**：两个子代理各在 30 秒内完成（SQLite time_updated 证据），但平台在 120 秒后才检测到 stale。这是因为平台的 stale 检测基于 `updated_at` 字段两次轮询不变，但 SQLite 的 `time_updated` 在子代理完成时就更新了。stale 检测的轮询间隔（60 秒）+ 判定阈值（120 秒）导致即使子代理已完成，也要等 120 秒才标记完成。

2. **重复 stale 检测**：20:16:43 两个已完成的 session 被重新登记为 running（duration 分别 1322s 和 1061s），60 秒后再次被 stale 自动完成。这说明心跳监控器扫描残留 session 句柄时把它们当成"仍在运行"。

---

## 4. 证据索引

| 证据 | 位置 | 关键值 |
|---|---|---|
| Agent 会话创建时间 | SQLite: session.time_created | 1785758031963 → 19:53:51 CST |
| Agent 会话更新时间 | SQLite: session.time_updated | 1785770979093 → 23:29:39 CST |
| 子代理 1 完成 | SQLite: ses_0388621c.time_updated | 1785758110477 → 19:55:10 CST |
| 子代理 2 完成 | SQLite: ses_03882249.time_updated | 1785758367733 → 19:59:27 CST |
| devecocli build 命令开始 | protocol.jsonl 行 103: time.start | 1785760034120 → 20:26:41 CST |
| devecocli build 命令结束 | protocol.jsonl 行 103: time.end | 1785770835196 → 23:27:15 CST |
| 构建结果 | protocol.jsonl 行 103 output | "BUILD SUCCESSFUL in 14s 990ms" |
| shell 超时 | protocol.jsonl 行 103 output | "shell tool terminated command after exceeding timeout 600000 ms" |
| 最大静默时间 | events.jsonl 行 210: silence_seconds | 10811.3 秒 |
| 心跳总数 | events.jsonl | 201 条 |
| SQLite msg#19 间隔 | SQLite: message 表 | time_created=20:26:31, time_updated=23:27:15, 间隔 10844s |
| SQLite event 最大间隔 | SQLite: event 表 evt#407→408 | 10801.1 秒 |
| stdout 心跳范围 | stdout.log 行 109-288 | 180 条 [RUNNING] 心跳 |
| stdout 恢复首行 | stdout.log 行 289 | "✓ bash · devecocli build" |
| 构建实际耗时 | protocol.jsonl 行 103 output | 14s 990ms |

---

## 5. 修复方向

### 5.1 根因修复：hvigor daemon 阻止 devecocli 进程退出

**根因链：hvigor daemon 不退出 → devecocli (Node) 进程不退出 → OpenCode shell 工具等待进程退出 → Agent 静默 3 小时**

这不是平台代码的 bug，而是 devecocli/hvigor 的进程行为问题。

> **注意**：`devecocli build; exit 0` **不能解决问题**。PowerShell 中 `;` 等待前一个命令的进程退出，而问题恰恰是 devecocli 进程不退出，所以 `exit 0` 永远执行不到。

hvigor 提供了完整的 daemon 管理机制（官方文档：[hvigor-daemon](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-hvigor-daemon)）：

| 方向 | 措施 | 代价 |
|---|---|---|
| **A. 配置文件禁用 daemon（推荐）** | 在工程模板 `hvigor/hvigor-config.json5` 中设置 `"execution": { "daemon": false }`，从源头避免 daemon 启动 | 最简单，从根源解决，不需要改平台代码或 Skill Prompt |
| **B. 构建后停止 daemon** | Skill Prompt 中在 `devecocli build` 后追加 `hvigorw --stop-daemon-all`，主动停止 daemon 让 devecocli 进程退出 | 需要知道 hvigorw.js 路径，但路径可能随 DevEco Studio 版本变化 |
| **C. 直接用 hvigorw --no-daemon** | 绕过 devecocli，直接调用 `hvigorw.js assembleHap --no-daemon` | 最干净，但需要重构构建命令为完整 hvigor 调用 |
| **D. Command 节点替代** | 将 devecocli build 改为 YAML command 节点，CommandRunner 有进程组创建和进程树清理 | 架构最干净，但需要重构流程 |
| **E. 节点级超时** | 在 YAML 中为 ui-generate 节点配置 `timeout` | 只是缩短卡顿时间，不解决根因 |

**推荐方案 A**。工程模板文件已在仓库内：`Skills/android-to-arkts-official/hmos-resources-convert/template/hvigor/hvigor-config.json5`，其中第 7 行已有 `"daemon": true` 注释项。将其改为 `false` 即可。

**补充发现**：hvigor daemon 默认有 **3 小时空闲超时**——这正好解释了为什么进程在 3 小时后自动退出了（不是系统休眠恢复，而是 daemon 的空闲超时触发）。`devecocli build` 不暴露 `--no-daemon` 参数（只有 `--product/--modules/--build-mode`），而 `devecocli clean` 会执行 `--stop-daemon` 但 `devecocli build` 不会。

### 5.2 次要问题：子代理 stale 检测误判

子代理 stale 检测把 30 秒完成的子代理误判为 stale，且重复检测。修复方向：

- stale 判定条件从 `updated_at` 不变改为 `updated_at` 不变 **且** session 状态不是 `completed`
- 已完成 session 不应被重新登记为 running

### 5.3 为什么"加超时没有解决根因"

之前添加的 `AGENT_SILENCE_TIMEOUT_SECONDS = 600.0` 会在 Agent 静默 10 分钟时强制终止进程，触发 session-continue 恢复。这能**缩短卡顿时间**（从 3 小时到 10 分钟），但：

- 每次 session-continue 后 Agent 可能重新调用 `devecocli build`，如果进程仍不退出，会再次触发 10 分钟卡顿
- 根因（devecocli build 进程不退出）未解决
- 这是**症状缓解**，不是**根因修复**

---

## 6. 总结

| 问题 | 根因 | 证据 | 影响 | 修复方向 |
|---|---|---|---|---|
| **3 小时卡顿** | hvigor daemon 不退出 → devecocli 进程不退出 → OpenCode shell 工具等待进程退出 | `exit: null` + `time.end` 跨越 3 小时 + "BUILD SUCCESSFUL in 14s 990ms" | 节点耗时 3.5 小时 | Skill 层加 `exit 0` 或禁用 daemon |
| 子代理 stale 误判 | stale 检测基于 updated_at 不变，未检查 session 完成状态 | SQLite 显示子代理 30s 完成，平台 120s 后才标记 stale | 平台事件流不准确 | stale 判定加 session 状态检查 |
| 子代理重复 stale | 已完成 session 被重新登记为 running | 20:16 旧 session 以 duration=1322s 重新出现 | 平台事件流冗余 | 已完成 session 不重新登记 |

**3 小时卡顿的根因链**：`devecocli build` 通过 hvigor 执行构建 → hvigor 启动 daemon → 构建成功(15s)但 daemon 不退出 → devecocli Node 进程不退出 → OpenCode shell 工具等待进程退出(`exit: null`) → Agent 静默 3 小时。

**这不是平台代码的 bug，而是 devecocli/hvigor 的进程行为与 OpenCode shell 工具的超时处理之间的交互问题。** 推荐修复：在 Skill 层将构建命令改为 `devecocli build; exit 0`。

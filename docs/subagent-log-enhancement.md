# 子 Agent 日志补充方案 — 实施记录

> 日期：2026-08-14
> 状态：已实施，测试通过，待评审合入
> 涉及模块：agent_executor、agent_adapters、pipeline_service、test_execution_service、前端 composables、e2e-test-execution YAML、autotest-agent Skill

## 一、背景

任务执行期间，前端 Log 标签页存在以下问题：

1. `[RUNNING] Agent process is still active` 心跳行刷屏，淹没 Agent 真实输出
2. Agent 思考（reasoning）阶段无任何输出，用户无法判断是否卡死
3. AutoTestAgent REST 直调的 batch.py stdout 不进标准 `stdout_line` 通道
4. e2e-test-execution YAML 中 case-exec 为 agent 节点，batch.py stdout 不流经 Agent stdout 协议
5. subagent 完成后重复触发 stale 完成事件，污染 events.jsonl
6. stdout 日志行无时间戳，无法定位问题发生时间

## 二、方案设计

### 2.1 P0-1：心跳从 stdout 降级为 event-only

**问题**：#1 心跳刷屏

**根因**：[agent_executor.py](../Platform/backend/services/agent_executor.py) `_monitor_agent_progress` 中，心跳同时写 `on_stdout`（Log 标签页）和 `on_event`（Event 标签页）

**改动**：删除心跳的 `on_stdout` 调用，保留 `on_event`

**文件**：`Platform/backend/services/agent_executor.py`

```python
# 改动前
await _call(on_event, {type: "agent_heartbeat", ...})
await _call(on_stdout, f"[RUNNING] {message}")  # ← 删除此行

# 改动后
await _call(on_event, {type: "agent_heartbeat", ...})
```

**效果**：Log 标签页不再被 `[RUNNING]` 刷屏，Event 标签页保留心跳状态追踪

**风险**：低 — 心跳信息在 Event 标签页仍可见

---

### 2.2 P0-2：step_start / step_finish 输出轻量思考指示行

**问题**：#2 Agent 思考期间无输出

**根因**：[agent_adapters.py](../Platform/backend/services/agent_adapters.py) `parse_output` 中 `step_start`/`step_finish` 被完全过滤（`return AgentOutput(raw_protocol=line)`），不生成 `user_line`

**改动**：
- `step_start` → 生成 `user_line="[THINKING] Agent reasoning..."`
- `step_finish` → 生成 `user_line="[THINKING] Done (input: {input}, output: {output}, reasoning: {reasoning} tokens)"`

**文件**：`Platform/backend/services/agent_adapters.py`

```python
# 改动前
# step_start/step_finish and unknown protocol records are useful for
# diagnosis but too noisy for the normal user log.
return AgentOutput(raw_protocol=line)

# 改动后
if event_type == "step_start":
    return AgentOutput(
        user_line="[THINKING] Agent reasoning...",
        raw_protocol=line,
    )

if event_type == "step_finish":
    part = value.get("part") or {}
    if not isinstance(part, Mapping):
        part = {}
    tokens = part.get("tokens") or {}
    if not isinstance(tokens, Mapping):
        tokens = {}
    input_t = tokens.get("input", 0)
    output_t = tokens.get("output", 0)
    reasoning_t = tokens.get("reasoning", 0)
    return AgentOutput(
        user_line=(
            f"[THINKING] Done (input: {input_t}, output: {output_t}, "
            f"reasoning: {reasoning_t} tokens)"
        ),
        raw_protocol=line,
    )

return AgentOutput(raw_protocol=line)
```

**效果**：Log 标签页能看到 Agent 正在思考及 token 消耗量

**限制**：reasoning 内容本身仍不可见（OpenCode 协议不输出 reasoning 文本），只有 token 计数

**风险**：低

---

### 2.3 P0-4：stdout 日志行增加时间戳

**问题**：#6 stdout 日志行无时间戳

**根因**：[pipeline_service.py](../Platform/backend/services/pipeline_service.py) `write_node_stdout` 发送的 WS 消息只包含 `{type, task_id, node_id, line}`，无时间字段

**改动**：

后端（`pipeline_service.py`）：
```python
now = datetime.now()
await self._broadcast_ws(task_id, {
    "type": "stdout_line",
    "task_id": task_id,
    "node_id": node_id,
    "line": line,
    "timestamp": now.isoformat(),  # 新增
})
```

前端（`usePipelineStream.ts`）：
```typescript
if (msg.type === 'stdout_line' && msg.node_id && msg.line) {
  if (!stdoutLines.value[msg.node_id]) stdoutLines.value[msg.node_id] = []
  let lineWithTime = msg.line
  if (msg.timestamp) {
    const time = new Date(msg.timestamp).toLocaleTimeString('zh-CN', { hour12: false })
    lineWithTime = `${time}  ${msg.line}`
  }
  stdoutLines.value[msg.node_id].push(lineWithTime)
}
```

类型（`types/index.ts`）：`WsMessage` 增加 `timestamp?: string` 字段

**设计要点**：
- stdout.log 落盘保持纯文本（不加时间前缀），便于 grep 和工具处理
- WS 消息带 `timestamp` 字段，前端渲染时加时间前缀
- 历史回放（`hydrateHistoricalLogs`）无时间戳时降级为纯文本显示
- 向后兼容：旧消息无 timestamp 时不显示时间

**文件**：
- `Platform/backend/services/pipeline_service.py`
- `Platform/frontend/src/composables/usePipelineStream.ts`
- `Platform/frontend/src/types/index.ts`

**效果**：Log 标签页每行日志前显示 `17:48:18` 格式的时间

**风险**：低

---

### 2.4 P0-3：AutoTestAgent REST 直调补发 stdout_line WS 消息

**问题**：#3 AutoTest REST 直调日志不可见

**根因**：[tasks.py](../Platform/backend/routes/tasks.py) 中 `pipeline_service=None`，[test_execution_service.py](../Platform/backend/services/test_execution_service.py) `_read_stdout` 中 `pipeline_service` 为 None 时不调 `write_node_stdout`，stdout 不进标准 `stdout_line` 通道

**改动**：在 `_read_stdout` 中，无论 `pipeline_service` 是否为 None，都通过 `broadcast_ws` 发送 `stdout_line` WS 消息

```python
# 改动后
if broadcast_ws:
    from datetime import datetime as _dt
    await broadcast_ws(task_id, {
        "type": "stdout_line",
        "task_id": task_id,
        "node_id": node_id,
        "line": text,
        "timestamp": _dt.now().isoformat(),
    })
    await broadcast_ws(task_id, {
        "type": "test_execution_progress",
        "task_id": task_id,
        "line": text,
        "progress": exec_record["progress"],
    })
```

**文件**：`Platform/backend/services/test_execution_service.py`

**效果**：AutoTest batch.py 逐行 stdout 实时通过 `stdout_line` WS 消息推送，前端 `usePipelineStream` 接收后存入 `stdoutLines['test-execution']`

**注意**：REST 直调时 `test-execution` 不在 workflow 节点列表中，前端节点列表不显示该节点。走 workflow YAML 时（如 e2e-test-execution），节点列表中有 `test-execution` 节点，用户点击后可在 StdoutTerminal 中查看日志

**风险**：低 — 不依赖 `pipeline_service.write_node_stdout`，不触碰已移除的 `activate_node_by_id`/`complete_node_by_id`

---

### 2.5 P1-1：轮询排除已完成的 subagent session

**问题**：#5 subagent 完成后重复触发 stale 事件

**根因**：[agent_executor.py](../Platform/backend/services/agent_executor.py) `_monitor_agent_progress` 每 60 秒调 `list_subagent_sessions` 轮询子会话，已完成的 session 仍被返回，`completed_child_sessions` 检查可能因 session_id 格式不一致而漏过，导致同一 session 被反复标记 stale

**改动**：增加 `stale_notified` 集合，确保 stale 事件只发一次

```python
# 新增声明
stale_notified: set[str] = set()

# 轮询检查中增加条件
if (
    not child_session_id
    or child_session_id in completed_child_sessions
    or child_session_id in stale_notified  # 新增
):
    continue

# stale 标记处同步加入
completed_child_sessions.add(child_session_id)
stale_notified.add(child_session_id)  # 新增
```

**文件**：`Platform/backend/services/agent_executor.py`

**效果**：events.jsonl 不再有重复的 stale 完成事件

**风险**：低

---

### 2.6 P2-1：进度文件 tailer（B-A 方案）

**问题**：#4 e2e-test YAML 节点中 batch.py stdout 不可见

**核心约束**：`case-exec` 必须保持 `agent` 节点类型，不能改为 `command`

**根因**：Agent 用 `task` tool 调用 batch.py，batch.py 的 stdout 不流回 Agent 的 stdout 协议，OpenCode task tool 不支持流式输出子进程 stdout

**方案设计**：

```
Agent (OpenCode) bash tool_use → run_autotest_batch.py
  │
  ├── batch.py stdout → progress.log（逐行写入，flush）
  │     │
  │     └── AgentExecutor _tail_progress_file（后台 asyncio task）
  │           ├── 读取新行
  │           └── on_stdout(node_id, line) → 标准通道
  │                 ├── stdout.log 落盘
  │                 └── WS stdout_line → 前端 StdoutTerminal
  │
  └── 脚本退出 → Agent tool_use 完成 → result.json 写入
```

**改动清单**：

#### 2.6.1 YAML 改动：`e2e-test-execution.yaml`

`case-exec` 节点新增 `progress` 输出声明：

```yaml
outputs:
  result:
    path: nodes/case-exec/outputs/result.json
    type: json
    required: true
  progress:                                    # 新增
    path: nodes/case-exec/outputs/progress.log
    type: file
    required: false
```

Prompt 中增加 `Progress file: ${outputs.progress}` 引用。

无需改 schema — `type: file, required: false` 是已有支持。

#### 2.6.2 新增包装脚本：`scripts/run_autotest_batch.py`

包装脚本封装环境变量（PYTHONPATH、HDC_PATH、venv Python）后调 `batch.py`，同时将 stdout tee 到 progress 文件：

```python
with open(progress_path, "w", encoding="utf-8") as progress_file:
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, cwd=str(autotest_dir)
    )
    for line in iter(proc.stdout.readline, b""):
        text = line.decode("utf-8", errors="replace")
        progress_file.write(text)
        progress_file.flush()  # 确保实时写入
    proc.wait()
```

脚本参数：`--task-dir`、`--testcases`、`--work-dir`、`--category`、`--device`、`--config`、`--progress-file`、`--result`

#### 2.6.3 AgentExecutor 通用 tailer：`agent_executor.py`

在 `execute` 方法中，process 启动后检查 `output_paths` 中是否有 `progress` 输出：

```python
progress_tail_task: Optional[asyncio.Task] = None
progress_path_str = output_paths.get("progress", "")
if progress_path_str and on_stdout is not None:
    progress_path = Path(progress_path_str)

    async def _tail_progress_file(path: Path, pid: int) -> None:
        """Tail a progress file and push lines through on_stdout."""
        while not path.exists():
            if process.returncode is not None:
                return
            await asyncio.sleep(1)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            while True:
                line = f.readline()
                if line:
                    text = line.rstrip("\n\r")
                    if text:
                        await _call(on_stdout, text)
                else:
                    if process.returncode is not None:
                        remaining = f.read()
                        for tail_line in remaining.splitlines():
                            if tail_line:
                                await _call(on_stdout, tail_line)
                        return
                    await asyncio.sleep(0.5)

    progress_tail_task = asyncio.create_task(
        _tail_progress_file(progress_path, process.pid)
    )
```

生命周期管理：
- 启动时机：agent process 启动后
- 停止时机：agent process 退出（`process.returncode is not None`）或节点超时/取消
- 清理：`finally` 块和 `TimeoutError`/`CancelledError` except 块中 cancel

#### 2.6.4 SKILL.md 改动：`.skills/autotest-agent/SKILL.md`

新增"Execution method"章节，指导 Agent 在节点声明 `progress` 输出时使用包装脚本：

```markdown
## Execution method

When the node declares a `progress` output (type `file`), use the wrapper
script instead of calling `batch.py` directly:

```bash
python "${workflow.inputs.platform_root}/scripts/run_autotest_batch.py" \
  --task-dir "<reports-dir>" \
  --testcases "<testcases.jsonl>" \
  --work-dir "${workflow.inputs.platform_root}/SubAgents/AutoTestAgent-master" \
  --category "intent-test" \
  --progress-file "${outputs.progress}" \
  --result "${outputs.result}"
```
```

**不变量验证**：

| AGENTS.md 不变量 | 是否违反 |
| --- | --- |
| §4.3 "平台公共层不认识具体流程" | 否 — `progress` 是通用输出声明，任何 agent 节点可用 |
| §4.1 "不新增万能扩展字段" | 否 — 复用已有 `type: file, required: false` |
| §7.2 "输出路径必须是任务目录内相对路径" | 否 — `nodes/case-exec/outputs/progress.log` 符合 |
| §4.2 "Skill 负责业务能力" | 否 — SKILL.md 指导 Agent 调用包装脚本 |

**文件**：
- `Platform/backend/config/scenarios/e2e-test/e2e-test-execution.yaml`
- `scripts/run_autotest_batch.py`（新增）
- `Platform/backend/services/agent_executor.py`
- `.skills/autotest-agent/SKILL.md`

---

## 三、改动文件清单

| 文件 | 改动类型 | 方案 |
| --- | --- | --- |
| `Platform/backend/services/agent_executor.py` | 修改 | P0-1, P1-1, P2-1 |
| `Platform/backend/services/agent_adapters.py` | 修改 | P0-2 |
| `Platform/backend/services/pipeline_service.py` | 修改 | P0-4 |
| `Platform/backend/services/test_execution_service.py` | 修改 | P0-3 |
| `Platform/frontend/src/composables/usePipelineStream.ts` | 修改 | P0-4 |
| `Platform/frontend/src/types/index.ts` | 修改 | P0-4 |
| `Platform/backend/config/scenarios/e2e-test/e2e-test-execution.yaml` | 修改 | P2-1 |
| `scripts/run_autotest_batch.py` | 新增 | P2-1 |
| `.skills/autotest-agent/SKILL.md` | 修改 | P2-1 |
| `Platform/backend/tests/test_execution_boundaries.py` | 修改 | 测试适配 |

## 四、验证结果

### 4.1 后端测试

```
uv run --directory Platform/backend python -m unittest tests.test_execution_boundaries
```

```
Ran 31 tests in 81.882s
OK
```

31/31 通过。

测试适配与新增：
- `test_silent_agent_emits_running_heartbeat`：断言从 `assertTrue(any("[RUNNING]" in line ...))` 改为 `assertFalse(...)`，验证心跳不再写 stdout
- `test_opencode_protocol_text_and_noise_are_normalized`：
  - 断言从 `assertIsNone(step.user_line)` 改为 `assertEquals("[THINKING] Agent reasoning...", step.user_line)`，验证 `step_start` 生成思考指示行
  - 新增 `step_finish` 测试：构造 `{"type": "step_finish", "part": {"tokens": {"input": 100, "output": 20, "reasoning": 50}}}` 协议事件，断言输出 `"[THINKING] Done (input: 100, output: 20, reasoning: 50 tokens)"`，验证 token 从 `part` 字段中正确提取

### 4.1.1 Token 提取修复

**问题**：初始实现中 `step_finish` 的 token 计数全部显示为 0

**根因**：OpenCode 协议的 `step_finish` 事件结构为 `{"type": "step_finish", "part": {"type": "step-finish", "tokens": {...}}}`，`tokens` 嵌套在 `part` 字段内。初始代码用 `value.get("tokens")` 从顶层取值，取到 `None`，导致全部为 0

**修复**：改为从 `value["part"]["tokens"]` 中提取

```python
# 修复前（错误）
tokens = value.get("tokens") or {}

# 修复后（正确）
part = value.get("part") or {}
if not isinstance(part, Mapping):
    part = {}
tokens = part.get("tokens") or {}
```

**验证**：构造 `{"type": "step_finish", "part": {"tokens": {"input": 100, "output": 20, "reasoning": 50}}}` 测试数据，断言输出 `"[THINKING] Done (input: 100, output: 20, reasoning: 50 tokens)"`，通过

**文件**：`Platform/backend/services/agent_adapters.py`、`Platform/backend/tests/test_execution_boundaries.py`

### 4.2 前端测试

```
npm --prefix Platform/frontend test
```

```
Test Files  23 passed (23)
Tests       61 passed (61)
```

61/61 通过。

### 4.3 前端类型检查

```
npm --prefix Platform/frontend run typecheck
```

通过，无错误。

### 4.4 后端核心回归

```
uv run --directory Platform/backend python -m unittest tests.test_workflow_engine tests.test_skill_manager tests.test_task_supervisor
```

3 个失败，均为环境问题，与本次改动无关：
- `test_static_catalog_task_uses_workflow_engine_not_legacy_runner` — Windows 文件锁（PermissionError: `.task-json.lock`）
- `test_static_task_resume_stays_on_workflow_engine` — 场景下架（`full-migration-android-to-kmp-validate-loop is unavailable`）
- `test_production_catalog_is_fully_split_static_and_resolvable` — 场景数量不一致（24 != 27），因部分场景下架

## 五、前端可见效果预期

### 改动前

```
✓ read · FigmaComponent.jsx
✓ glob
我将其理解为 **实现**: 执行完整的 react-to-arkui 流水线...
✓ task · Analyze Figma preview screenshot
[RUNNING] Agent process is still active; waiting for the current tool or subagent to return.
[RUNNING] Agent process is still active; waiting for the current tool or subagent to return.
[RUNNING] Agent process is still active; waiting for the current tool or subagent to return.
[RUNNING] Agent process is still active; waiting for the current tool or subagent to return.
[RUNNING] Agent process is still active; waiting for the current tool or subagent to return.
✓ read · app.json5
```

### 改动后

```
17:47:27  [THINKING] Agent reasoning...
17:47:44  [THINKING] Done (input: 5416, output: 498, reasoning: 1260 tokens)
17:47:44  ✓ read · FigmaComponent.jsx
17:47:44  ✓ glob
17:47:49  我将其理解为 **实现**: 执行完整的 react-to-arkui 流水线...
17:47:49  → task · Analyze Figma preview screenshot
17:48:47  ✓ task · Analyze Figma preview screenshot
17:48:47  [THINKING] Agent reasoning...
17:50:18  [THINKING] Done (input: 20175, output: 773, reasoning: 5352 tokens)
17:50:18  ✓ read · app.json5
```

### e2e-test 场景（P2-1 生效后）

```
18:01:00  → bash · run_autotest_batch.py
18:01:01  [INFO] Starting AutoTestAgent batch.py
18:01:01  [INFO] Python: .../.venv/Scripts/python.exe
18:01:01  [INFO] Command: ... batch.py --task-dir ...
18:01:01  ------------------------------------------------------------
18:01:01  [intent-test][01/05] 执行: 打开抖音首页
18:01:01  目标应用: com.ss.android.ugc.aweme
18:01:01  ------------------------------------------------------------
18:01:24  结果: ✅ PASS | 耗时: 23.45秒
18:01:24  ------------------------------------------------------------
18:01:48  阶段性进度报告 [已执行 3/5]
18:01:48    通过: 2, 失败: 1, 未知: 0
18:01:48    已耗时: 45秒 (0.8分钟)
18:02:00  ✓ bash · run_autotest_batch.py
```

## 六、未实施方案（P1-2，可选）

**P1-2：subagent 部分对话中途加载**

- 在 `_monitor_agent_progress` 的 60 秒轮询中，对 running 状态子 session 调用 `load_subagent_conversation` 加载部分对话
- 写入 `subagents/<session>.json` 并推送 `subagent_progress` 事件
- Agent 标签页在 subagent 执行中可查看部分对话
- 限制：取决于 OpenCode 是否支持读取进行中的 session
- 风险：中

此方案作为后续迭代，不影响本次改动的完整性。

# ETS LSP PostToolUse Hook — 接入指南

在 Coding Agent（Claude Code、Codex 等）中注册此 Hook，可实现：**每次 Edit/Write `.ets` 文件后自动运行 LSP 诊断，将错误详情反馈给 Agent，由 Agent 自动修复本次改动引入的错误，原有问题保持现状并告知用户。**

---

## 1. 前置依赖

```bash
# ETS Language Server（LSP 诊断核心）
npm install -g @arkts/language-server @arkts/language-service

# jq（hook 脚本解析 JSON 输入）
brew install jq   # macOS
# apt install jq  # Linux

# 验证
which ets-language-server && which jq && echo "OK"
```

## 2. 文件清单

Hook 由两个文件组成，需放在同一目录下：

| 文件 | 作用 |
|------|------|
| `ets-lsp-hook.sh` | Hook 入口脚本，接收 Agent 的 JSON 输入，调用诊断，输出结构化反馈 |
| `ets-lsp-diagnose.js` | LSP 诊断核心，启动 ETS Language Server 并收集诊断结果 |

> 本仓库中的路径：`scripts/ets-lsp-hook.sh` 和 `scripts/ets-lsp-diagnose.js`

## 3. Hook 脚本说明

### 输入（stdin）

Agent 通过 stdin 传入 JSON，包含被操作文件的路径：

```json
{
  "tool_name": "Edit",
  "tool_input": { "file_path": "/path/to/file.ets" },
  "tool_response": { "filePath": "/path/to/file.ets" }
}
```

### 处理逻辑

1. 从 JSON 中提取文件路径
2. 仅处理 `.ets` 后缀的文件，其他文件直接跳过
3. 调用 `ets-lsp-diagnose.js` 执行 LSP 诊断
4. 解析输出，提取错误行号和消息
5. 如果有错误，输出结构化 JSON 反馈

### 输出（stdout）

无错误时：无输出（静默通过）。

有错误时输出一行 JSON：

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "additionalContext": "ETS LSP 检查发现 2 个错误:\n文件: /path/to/file.ets\n  16:27 - No overload matches this call.\n  23:5 - Type 'string' is not assignable...\n请只修复你本次改动引入的错误，原有代码的问题保持现状并告诉用户。"
  }
}
```

Agent 收到 `additionalContext` 后会自动：
- 修复本次改动引入的错误
- 对原有错误仅告知用户，不做修改

## 4. 各 Agent 接入方式

### Claude Code

在 `~/.claude/settings.json`（全局）或项目 `.claude/settings.json` 中添加：

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "bash /path/to/ets-lsp-hook.sh",
            "timeout": 120,
            "statusMessage": "ETS LSP 检查中..."
          }
        ]
      }
    ]
  }
}
```

**字段说明：**
- `matcher`: 触发条件，`Edit|Write` 表示在 Edit 或 Write 工具调用后触发
- `timeout`: 超时秒数，LSP 启动较慢建议 ≥ 120
- `statusMessage`: Agent 等待时展示的状态文字

### Codex (OpenAI)

Codex 使用 `codex.json` 或环境变量配置 hook。将以下内容加入项目根目录的 `codex.json`：

```json
{
  "hooks": {
    "post_file_edit": {
      "command": "bash /path/to/ets-lsp-hook.sh",
      "timeout_seconds": 120
    }
  }
}
```

> Codex 的 hook stdin 格式可能不同，需适配 `jq` 提取路径的字段名。参考 Codex 文档确认 `tool_input.file_path` 对应的实际字段。

### 通用 Agent（自定义集成）

任何支持 PostToolUse hook 的 Agent 均可接入，核心协议：

```
┌─────────┐   stdin (JSON)    ┌──────────────┐   stdout (JSON)   ┌─────────┐
│  Agent   │ ───────────────→ │ ets-lsp-hook │ ───────────────→ │  Agent   │
│          │  {file_path:...} │     .sh      │  {additional     │          │
│          │                  │              │   Context:...}   │          │
└─────────┘                   └──────────────┘                   └─────────┘
```

**接入步骤：**

1. 在文件写入/编辑操作完成后，调用 hook 脚本
2. 通过 stdin 传入包含 `file_path` 的 JSON
3. 读取 stdout，如果有输出则解析 `additionalContext`
4. 将 `additionalContext` 内容注入到 Agent 的下一轮 prompt 中

## 5. 自定义配置

通过环境变量调整行为：

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| `HARMONYOS_SDK_PATH` | HarmonyOS SDK 路径 | `/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony` |
| `ETS_LSP_COMMAND` | LSP 服务器命令 | `ets-language-server` |
| `ETS_LSP_BATCH_TIMEOUT` | 批量超时时间(ms) | `60000` |

## 6. 修改提示词

Hook 末尾的提示词决定了 Agent 的修复策略，可按需修改 `ets-lsp-hook.sh` 中的这一行：

```bash
ctx="${ctx}\\n请只修复你本次改动引入的错误，原有代码的问题保持现状并告诉用户。"
```

常见变体：

| 场景 | 提示词 |
|------|--------|
| 默认（推荐） | `请只修复你本次改动引入的错误，原有代码的问题保持现状并告诉用户。` |
| 全部修复 | `请修复以上所有错误。` |
| 仅报告不修复 | `以上为 LSP 诊断结果，仅供参考，无需自动修复。` |

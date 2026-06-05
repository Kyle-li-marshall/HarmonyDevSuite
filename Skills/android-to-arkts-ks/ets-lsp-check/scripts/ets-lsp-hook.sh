#!/bin/bash
# PostToolUse hook: run ETS LSP check on .ets files after Edit/Write
INPUT=$(cat)
f=$(echo "$INPUT" | jq -r '.tool_input.file_path // .tool_response.filePath' 2>/dev/null)
if echo "$f" | grep -qE '\.ets$'; then
  result=$(node /Users/wuxiaoxuan/.claude/skills/ets-lsp-check/scripts/ets-lsp-diagnose.js "$f" 2>&1)
  error_count=$(echo "$result" | grep '❌ 错误:' | grep -oE '[0-9]+')
  if [ -n "$error_count" ] && [ "$error_count" -gt 0 ] 2>/dev/null; then
    # Extract error detail lines (format: "   16:27 - Error message")
    error_details=$(echo "$result" | sed -n '/^❌ 错误/,/^[^[:space:]]/{ /^   [0-9]/p }' | sed 's/^[[:space:]]*//')

    ctx="ETS LSP 检查发现 ${error_count} 个错误:\\n文件: ${f}"
    while IFS= read -r line; do
      [ -z "$line" ] && continue
      ctx="${ctx}\\n  ${line}"
    done <<< "$error_details"
    ctx="${ctx}\\n请只修复你本次改动引入的错误，原有代码的问题保持现状并告诉用户。"
    printf '{"hookSpecificOutput":{"hookEventName":"PostToolUse","additionalContext":"%s"}}\n' "$ctx"
  fi
fi

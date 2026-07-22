# 阶段四：输出类型定义

## 数据流说明

本阶段采用**直接返回模式**：
1. 编排器并行发起 3~4 个 SubAgent
2. 每个 SubAgent 在最终回复中直接输出完整的 path JSON
3. 编排器从返回消息中解析 JSON，放入 `paths` 数组
4. `paths` 数组中的 `model_text` 为**完整原始文本**，编排器不得做任何改写、总结或压缩。阶段四仅输出归因，修复建议由阶段五之后的修复生成步骤统一产出。

## 终态输出格式

编排器解析各 SubAgent 返回的 path JSON，组装为以下 **示例**：

```json
{
  "paths": [
    {
      "path_id": "p_structure",
      "context_label": "动态描述，如：引用链 + 全量源码",
      "model_text": "SubAgent 完整分析文本（markdown 格式，换行用 \\n 转义）。编排器从运行输出文件读取后原样放入，不得总结、改写、压缩或截断。",
      "logprob_stability": 0.85,
      "root_cause_qualified": true,
      "surface_only": false,
      "upstream_holder_identified": true,
      "lifecycle_break_identified": true,
      "cross_layer_attribution_limited": false,
      "root_cause_notes": "已识别更上游 holder / 生命周期断点，归因可作为最终根因候选"
    },
    {
      "path_id": "p_diff",
      "context_label": "动态描述，如：git diff 信息（此工程无可用变更记录）",
      "model_text": "Diff Analyzer 的完整分析输出。",
      "logprob_stability": 0.05,
      "root_cause_qualified": false,
      "surface_only": true,
      "upstream_holder_identified": false,
      "lifecycle_break_identified": false,
      "cross_layer_attribution_limited": false,
      "root_cause_notes": "diff 信息不足以追到根因"
    },
    {
      "path_id": "p_pattern",
      "context_label": "动态描述，如：Step 2 结论（全局变量长期持有, logprob_stability=0.85）+ 源码验证",
      "model_text": "Pattern Verifier 的完整分析输出。",
      "logprob_stability": 0.75,
      "root_cause_qualified": true,
      "surface_only": false,
      "upstream_holder_identified": true,
      "lifecycle_break_identified": false,
      "cross_layer_attribution_limited": false,
      "root_cause_notes": null
    },
    {
      "path_id": "p_explorer",
      "context_label": "动态描述，如：自由探索：全工程扫描 + 泄漏对象 com.example.DataManager",
      "model_text": "Free Explorer 的完整探索输出。",
      "logprob_stability": 0.70,
      "claimed_chain": ["可疑持有者", "泄漏对象"],
      "claimed_file_paths": ["entry/src/main/ets/.../Suspect.ets"],
      "claimed_leak_object": "泄漏对象类名",
      "root_cause_qualified": false,
      "surface_only": false,
      "upstream_holder_identified": false,
      "lifecycle_break_identified": true,
      "cross_layer_attribution_limited": true,
      "root_cause_notes": "持有链上探至 napi 桥接层（源码不可达），无法确认该层是否存在根因"
    }
  ]
}
```

> **根因充分性字段**（`root_cause_qualified`、`surface_only`、`upstream_holder_identified`、`lifecycle_break_identified`、`cross_layer_attribution_limited`、`root_cause_notes`）由**编排器**在回收 path JSON 后校验并写入，SubAgent 不产出这些字段。

### `path_id` 固定映射

- Task A (Structure Analyzer) → `p_structure`
- Task B (Diff Analyzer) → `p_diff`
- Task C (Pattern Verifier) → `p_pattern`
- Task D (Free Explorer) → `p_explorer`

> **可选字段**：仅 `p_explorer` 可额外包含 `claimed_chain`、`claimed_file_paths`、`claimed_leak_object` 三个字段，其余 agent 不需要。

### `logprob_stability` 补填规则

如果某个 subagent 未返回有效 JSON 或 `logprob_stability` 缺失，编排器根据以下规则补填：

- 无有效数据（如"无可提取的Diff信息"）→ `0.02`
- 输出存在但无具体代码证据 → `0.3`
- 输出存在且有代码证据但结论不确定 → `0.55`

## 完成检查清单

- [ ] 收到 4 个 subagent 的返回结果
- [ ] 每个结果都已解析为合法 JSON，字段完整
- [ ] 没有在主对话中自行添加任何分析结论
- [ ] 已组装为 `{ "paths": [...] }`，每项必填字段齐全
- [ ] 已对每条 path 完成根因充分性校验，写入 `root_cause_qualified`、`surface_only` 等字段

# 报告填充规则

本文档供编排器阶段七使用，定义报告模板的选择、占位符填充及输出约束。**本文件内容为编排器内部参考，严禁直接输出给用户。**

## 分支选择逻辑

- 若 `阶段五输出的 adopt_path_id` 为非空字符串，且能在阶段四 `paths[]` 或阶段五 `ranked[]` 中匹配到同 `path_id`，则读取 `references/report-template-normal.md`，走 **正常分支**。
- 若 `adopt_path_id` 为空、阶段五裁定未给出采纳路径、或无法匹配任一 `path_id`，则读取 `references/report-template-degraded.md`，走 **降级分支**。
- **严禁两套分支内容并列输出**。

## 占位符填充规则表

| 占位符 | 数据来源与填充规则 |
|--------|-------------------|
| `{issueId}` | 阶段一 URL 解析的 `issue_id` |
| `{issueType}` | 阶段一 `issue-info-output.json` 的 `issue_type`（或 `processedChains[0].leakType`） |
| `{leakObject}` | `processedChains[0].leakObject` |
| `{memorySize}` | `event-info-output.json` / `issue-info-output.json` 的 retained size 字段 |
| `{impactScope}` | `issue-info-output.json` 的 event_count |
| `{issueDescription}` | `issue-info-output.json` 的 `description` |
| `{rootCauseOneLiner_1}` | 阶段五 `adopt_path_id` 对应阶段四 `paths[]` 项的 `model_text` 中根因摘要句；**严禁改写** `model_text` 原文。若无明确摘要，填 `"{rootCauseType} 导致 {className} 未释放"` |
| `{rootCauseSummary}` | 阶段五 `adopt_path_id` 对应路径的 `model_text` 中的根因总结 |
| `{evidence_1}` | 引用链关键节点及其角色说明，如 `"{nodeName} 持有 {className} 实例，导致无法被 GC 回收"` |
| `{evidence_2}` | 源码级证据，如 `"{file}:{line} 处 {codeRole} 未正确释放/注销"` |
| `{coreProblem}` | 阶段五 `adopt_path_id` 对应路径的 `model_text` 中关键问题定位 |
| `{leakMechanismDetail}` | 导致内存泄漏的直接原因及其完整触发路径的详细说明 |
| `{triggerScenario}` | 触发泄漏的用户操作或系统事件 |
| `{retainingPath}` | 从 GC Root 到泄漏对象的完整引用链路 |
| `{unreleasedReason}` | 对象未被及时释放的原因（生命周期管理缺陷、监听器未注销、静态持有、闭包捕获等） |
| `{finalAttribution}` | 阶段五 `adopt_path_id` 对应路径的最终归因结论，综合 `model_text` 中的根因判定与阶段五裁定结论，用一句话概括泄漏的根本原因与责任主体（如组件、模块或代码位置）。若阶段五未给出采纳路径，则填「未裁定，需人工复核」 |
| `{fixSuggestionText_1}` | `fixOutput.fix_suggestion` 去除所有 Markdown diff 代码块后的剩余文本。**绝对禁止概括、筛选或改写**。若 `fix_suggestion` 整体为空、`null`、或包含"落盘"、"json"、"已写入"、"见上文"等元话语句，视为无效，填入「该路径未生成结构化修复建议，请结合上方根因分析人工处理」 |
| `{fixSuggestionDiff_1}` | `fixOutput.fix_suggestion` 中所有 ` ```diff ... ``` ` 代码块内容的合并（按出现顺序拼接，不含外层 Markdown 代码块标记）。若 `fix_suggestion` 整体无效或不含 diff 代码块，本段填「无」 |
| `{degradation_summary}` | 编排器按阶段顺序扫描 `stage1Output.degradation`、`analysisItem.degradation`、`paths[]` 降级状态及阶段五 `anomaly`，将关键降级原因汇总为一句话，例如：「阶段一 MCP 调用失败，阶段二 Git Diff 获取失败，阶段四 Diff Analyzer / Free Explorer 降级，无高置信度路径通过筛选」。若所有阶段均无降级仅因置信度不足进入降级分支，则写「各阶段数据获取正常，但无 high/medium 置信度路径通过阶段五筛选，建议人工复核」 |
| `{candidateModelText}` | 通过 `ranked[0].path_id` 在阶段四 `paths[]` 中匹配同 `path_id` 的项，取其 `model_text` 原始全文（SubAgent 分析输出），直接复制不做改写。若 `ranked` 为空、`paths[]` 中无匹配项、或 `model_text` 为空/缺失，填「无可用候选分析」 |
| `{candidateFixSuggestion}` | 通过 `ranked[0].path_id` 在阶段四 `paths[]` 中匹配同 `path_id` 的项，取其 `fix_suggestion` 原始全文（文字描述 + diff 部分）。适用与 `{fixSuggestionText_1}` / `{fixSuggestionDiff_1}` 相同的有效性规则：若为空、`null`、或含元话语句，视为无效，填「无」。有效性判断优先级：先检查 `fix_suggestion` 整体，无效则填「无」；有效则整体复制（含 diff 代码块） |

## 渲染约束

### 正常分支渲染约束
- 仅渲染最高可信度的主结论，填充阶段五 `adopt_path_id` 对应数据。
- 若 `fix_suggestion` 内含 diff 格式代码块，保留其 Markdown 代码块结构（语言标记为 `diff`），确保可渲染。
- **`fixSuggestionDiff_1` 条件渲染**：若 `{fixSuggestionDiff_1}` 为「无」或空字符串，**不渲染** `### 3.2 详细代码变更参考` 整节，避免出现空 diff 代码块。

### 降级分支渲染约束
- 仅渲染降级分支内容一次。
- `{degradation_summary}` 须按阶段顺序汇总关键降级原因（如阶段一 MCP 失败、阶段二 Git Diff 获取失败、阶段四某 SubAgent 降级、阶段五无合格路径等），写为一句话。
- **候选分析渲染规则**：
  - 若 `ranked` 为空数组（阶段五无任何路径输出），「候选分析」章节仍须渲染，但所有候选占位符填「无」或「无可用候选分析」。
  - `{candidateModelText}` 为 SubAgent 原始分析文本，可能内含 Markdown 标题（如 `## 分析结果`）。编排器直接复制，**不得**在其前后额外添加标题或改写层级。
  - `{candidateFixSuggestion}` 若有效且内含 diff 代码块，保留其 `diff` 语言标记的代码块结构。
  - 候选分析上方的 `> ⚠️ **提示**...` 引用块为**强制输出**，不得省略，确保用户明确知晓此部分为未裁定参考。

## 输出格式强制约束

- 报告内容必须作为**纯 Markdown 文本**直接输出。
- **绝对禁止**在报告外层包裹 Markdown 代码块标记或任何其他代码块标记。
- 模板中已有的 Markdown 代码块（如 `diff` 代码块）保留不变。


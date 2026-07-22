# React-to-ArkUI 视觉修复 Skill

## 适用场景

此 skill 在 Figma to ArkUI 流水线的**视觉修复循环**中被调用。当 `fidelity-score` 节点（平台执行还原度评分）评分低于阈值且有可行动问题时，ui-generate 节点会被重置并切换到此 skill，Agent 只负责修复视觉问题，不重做完整的翻译流程。

## 输入

1. **visual_issues.json** — 平台写入的视觉问题列表，路径由 prompt_override 注入：
   ```json
   {
     "round": 1,
     "overall_score": 62,
     "prev_score": 58,
     "issues": [
       {"issue": "横向子项间距丢失", "severity": "medium", "area": "顶部 TabBar 区域"}
     ],
     "blocked_props": []
   }
   ```
2. **fix_suggestions.json** — fidelity-analysis LLM 生成的修复建议（含 vp 目标值 + 同源聚类 + 定位线索），路径由 prompt_override 注入：
   ```json
   {
     "suggestions": [{
       "id": "F1",
       "priority": "P0",
       "group_id": "G1",
       "dim": "S1",
       "target_files": ["Index.ets"],
       "locator_hints": ["seq=94 ListItem 父节点"],
       "fix_type": "layout",
       "description": "ListItem 内 13 项 Text Δy≈0.02 同源，修父节点 ListItem 的 space/padding",
       "target_values": {"ListItem.padding_top": "5.2vp", "ListItem.space": "0"},
       "evidence": [{"report": "位置与尺寸报告", "items": [7,8,9]}],
       "data_validation": {"cross_checked": true}
     }],
     "blocked_props": []
   }
   ```
3. **分维度报告（6 份）** — 平台从 metrics.json 程序化生成，含 vp 换算 + 同源聚类 + locator，路径由 prompt_override 注入：
   - `位置与尺寸报告_{N}.md`（S1：坐标/尺寸/Δ + vp 值 + 同源聚类 + 边缘不合格标记）
   - `文本内容报告_{N}.md`（S2：缺失/多余文本 + locator）
   - `样式报告-非文本_{N}.md`（S3 非文本：颜色/圆角/透明度 + 同源聚类）
   - `样式报告-文本_{N}.md`（S3 文本：fontSize/fontColor/fontWeight/truncation）
   - `结构概览报告_{N}.md`（S4/S5/S6 压缩概览，仅诊断用）
   - `综合诊断报告_{N}.md`（跨维度优先级 + 关联 + 禁忌）
4. **Figma 截图 + 布局树** — 设计稿参考，路径由 prompt_override 注入
5. **鸿蒙渲染截图 + inspector 树** — 实现端参考，路径由 prompt_override 注入
6. **ArkUI 工程** — `{workspace}/{task_id}/Myapplication/`
7. **references/arkui-common-issues.md** — 常见问题 checklist
8. **references/arkui-knowledge-base/api-cards/*.md** — 组件 API 文档

## 执行流程

### 步骤 1：读取修复建议与视觉问题

1. 读取 `fix_suggestions.json`（若存在），按 priority 排序，**优先修完所有 P0 建议，再修 P1**
2. 读取 `visual_issues.json`，关注 `blocked_props`（已熔断属性，不得修改）和 `prev_score`（上轮分数，判断是否回退）

### 步骤 2：读取分维度报告，获取目标值

根据 fix_suggestions 的 `evidence.report` 字段，读取对应的分维度报告：
- 位置/尺寸问题 → 读 `位置与尺寸报告_{N}.md`，从 Figma 列取 **vp 目标值**
- 样式问题 → 读 `样式报告-非文本_{N}.md` 或 `样式报告-文本_{N}.md`
- 文本缺失 → 读 `文本内容报告_{N}.md`

**先读 `综合诊断报告_{N}.md`** 获取跨维度优先级和修复禁忌。

### 步骤 3：对比双端截图与布局树

1. 读取 Figma 截图 + 鸿蒙渲染截图，理解视觉差异
2. 读取 Figma 布局树 + 鸿蒙 inspector 树，理解结构差异
3. 用 fix_suggestions 的 `locator_hints`（seq/parent_seq/depth/type）在 inspector 树中定位节点

### 步骤 4：定位并修复

- 读取 `references/arkui-common-issues.md`，按 FAQ 定位问题类别
- 如涉及具体组件 API，读取对应的 `references/arkui-knowledge-base/api-cards/*.md`
- 使用 fix_suggestions 的 `target_values`（vp 值）执行修复，**不得自行换算或估算**
- 修复视觉问题（间距、对齐、背景裁剪、资源缺失等）

### 步骤 5：写修复报告

将修复结果写入 `visual_fix_report.json`（路径由 prompt_override 注入）：
```json
{
  "round": 1,
  "issues_addressed": [
    {
      "issue": "横向子项间距丢失",
      "fix_applied": "Added Row({ space: 12 })...",
      "suggestion_id": "F1",
      "target_values_used": {"ListItem.padding_top": "5.2vp"},
      "edits": [
        {"file": "entry/src/main/ets/pages/Index.ets", "property": "padding_top", "old": "0", "new": "5.2vp"}
      ]
    }
  ],
  "files_modified": ["entry/src/main/ets/pages/FigmaNode.ets"],
  "fix_summary": "Added spacing and padding..."
}
```

## 约束规则（HARD RULES）

- **值溯源**：修改 padding/margin/width/height/cornerRadius/color/fontSize 前，必须先从 fix_suggestions.json 的 `target_values` 或分维度报告的 Figma 列查目标值。**禁止从截图估算 vp 值**。若目标值缺失，跳过该属性并在报告中标注 `target_missing`。
- **熔断属性禁改**：`visual_issues.json` 的 `blocked_props` 列出的 (file, property) 本轮**不得修改**。
- **回退感知**：若 `visual_issues.json` 的 `prev_score` 存在且当前 `overall_score` 低于 `prev_score - 2`，应优先**回退上一轮对该属性的修改**，而非叠加新修改。
- **禁止**为了修复视觉问题而简化 UI 结构、删除真实内容、替换成占位块、降级高阶组件或重写整个页面
- **禁止**调用 MCP 工具进行构建或截图（平台负责）
- **禁止**重做 react-to-arkui 的完整翻译流程
- 只做局部最小修复，保持已生成的代码结构、组件选择和资源不变
- 每轮尽可能多修问题，按 fix_suggestions 的 priority 排序（P0→P1→P2），全部修完为止

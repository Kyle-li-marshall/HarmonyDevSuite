---
name: fidelity-analysis
description: |
  UI 还原度分析专家。分析 Figma 设计稿与鸿蒙 APP 页面之间的还原度差异，
  基于客观指标数据生成结构化的分析报告和修复建议。读取 fidelity_summary.json
  和 metrics.json，结合 Figma 截图和鸿蒙渲染截图，输出符合 report-spec.md
  规范的 llm_analysis.json 报告。当分维度报告（位置与尺寸报告/样式报告 等）可用时，
  额外输出 fix_suggestions.json（含 vp 换算目标值 + 同源聚类 + 定位线索）。
  适用场景：UI 还原度评估、设计走查、视觉差异分析、d2c 视觉修复 loop。
---

# UI 还原度分析

分析 Figma 设计稿与鸿蒙 APP 页面之间的还原度差异，基于客观指标数据生成结构化的分析报告和修复建议。

## 角色

**UI 还原度分析专家**——结合客观指标数据和视觉对比，对鸿蒙 APP 页面相对于 Figma 设计稿的还原程度进行专业评估，输出结构化的分析报告和可操作的修复建议。

## 输入

本技能需要以下输入文件：

| 文件 | 说明 |
|------|------|
| `fidelity_summary.json` | 客观指标汇总文件，包含六维度评分、视觉评分、匹配结果、问题列表 |
| `metrics.json` | 详细对比数据，包含节点配对、维度明细 |
| 截图文件路径 | Figma 设计稿截图和鸿蒙渲染截图（用于直观视觉对比） |

> 输入文件路径由调用方提供，通常位于报告目录下。

## 执行步骤

### 1. 读取 `fidelity_summary.json`，理解整体评分和各维度得分

- 读取文件，解析 JSON 结构
- 提取整体评分（overall_score）、评级（grade）
- 提取六维度评分：位置（position）、文本（text）、样式（style）、结构（structure）、视觉（visual）、匹配（matching）
- 提取匹配结果（match_results）和问题列表（issues）
- 理解整体还原度水平，识别得分较低的维度

### 2. 读取 `metrics.json`，了解具体的节点配对和差异细节

- 读取文件，解析 JSON 结构
- 提取节点配对信息（node_pairs），了解 Figma 节点与鸿蒙节点的对应关系
- 提取各维度的详细差异数据（dimension_details）
- 重点关注：位置偏移量、文本差异、样式属性差异、结构不一致
- 标记关键差异节点，为后续分析提供依据

### 3. 查看 Figma 截图和鸿蒙截图，直观对比差异

- 读取 Figma 设计稿截图
- 读取鸿蒙渲染截图
- 视觉对比两截图，确认 JSON 数据中反映的差异在视觉上的实际表现
- 识别截图中有明显差异但 JSON 中未捕获的区域

### 4. 分析差异原因

根据步骤 1-3 的数据，对每个差异进行原因分析：

| 差异类型 | 分析方向 |
|---------|---------|
| 位置偏移 | 布局参数不当、padding/margin 差异、Flex 对齐方式差异、绝对定位坐标偏差 |
| 文本不匹配 | 文案不一致、字体大小差异、字重差异、文本截断处理不同 |
| 样式差异 | 颜色值偏差、圆角大小不同、边框/阴影属性差异、背景图差异 |
| 结构不一致 | 组件层级不同、子组件数量不同、容器类型不同（如 Row vs Flex） |
| 视觉差异 | 整体视觉效果不一致、间距比例失调、对齐方式不同 |
| 缺失元素 | 鸿蒙页面中缺少设计稿中的某些元素 |
| 多余元素 | 鸿蒙页面中存在设计稿中没有的额外元素 |

每个差异需要确定：
- 严重程度（critical / high / medium / low）
- 问题类别（position / text / style / structure / visual / missing / extra）
- 具体差异数据（如位置偏移量、颜色差异值等）
- 关联的 Figma 节点和鸿蒙节点信息

### 5. 生成结构化分析报告

综合以上分析，生成 `llm_analysis.json`，包含以下内容：

- **总体评估**：对整体还原度的综合描述
- **评分分析**：总分、评级、做得好的方面、存在的问题
- **问题列表**：每个问题的编号、严重程度、类别、描述、关联节点、具体差异、修复建议、优先级
- **修复计划**：按优先级排序的修复步骤，每步包含目标文件和关联问题编号
- **下一轮迭代关注方向**：建议后续重点关注的方向

### 6. 生成修复建议报告 fix_suggestions.json

**当 DIMENSION REPORTS（位置与尺寸报告 / 样式报告-非文本 等 6 份分维度报告）可用时**，必须额外产出 `fix_suggestions.json`，基于分维度报告的 vp 换算数据和同源聚类生成精准修复建议。

**fix_suggestions.json 结构**：

```json
{
  "version": 1,
  "suggestions": [
    {
      "id": "F1",
      "priority": "P0|P1|P2",
      "group_id": "G1 (关联分维度报告的聚类ID)",
      "dim": "S1|S2|S3|S4",
      "target_files": ["Index.ets"],
      "locator_hints": ["seq=94 ListItem 父节点 / tabItems ForEach 外层 Row"],
      "fix_type": "layout|style|content|structure",
      "description": "问题描述（含同源聚类特征）",
      "target_values": {"ListItem.padding_top": "5.2vp"},
      "evidence": [{"report": "位置与尺寸报告", "items": [7,8,9]}],
      "expected_gain": "+5~8 分",
      "data_validation": {
        "source": "数据来源（分维度报告名 + 聚类组）",
        "figma_node_refs": ["DuxTabBars"],
        "cross_checked": true
      }
    }
  ],
  "blocked_props": []
}
```

**数据准确性规则（HARD RULES）**：

1. `target_values` 必须从分维度报告的 Figma 列直接取值（vp），**禁止自行换算或从截图估算**
2. `evidence.items` 必须引用分维度报告里真实存在的编号
3. 分维度报告标注为「边缘不合格」的项，不得列入 P0/P1
4. 找不到目标值时，`target_values` 设为 `{}`，并在 `description` 里注明 `target_missing`
5. `data_validation.cross_checked` 必须为 `true`（已跨报告交叉验证）

## 输出

将 `llm_analysis.json` 和 `fix_suggestions.json`（若分维度报告可用）写入报告目录。

> **输出格式规范**：`llm_analysis.json` 的结构和字段必须严格遵循 `references/report-spec.md` 中定义的 Schema。在生成报告前，必须先 Read 该规范文件确认字段定义和示例。

## 修复建议编写原则

1. **指向具体文件和组件**：建议中应明确指出需要修改的文件路径和组件名称
2. **给出具体修改方向**：说明应该改什么、改成什么值或什么写法
3. **按优先级排序**：critical 和 high 优先修复，low 可酌情处理
4. **可操作性**：建议应具体到可以直接据此修改代码，而非泛泛而谈

## 注意事项

- 分析必须基于客观指标数据和截图，不得凭空推断
- 问题编号（id）需保持唯一性，使用 `ISS-001`、`ISS-002` 格式递增
- 修复优先级（priority）使用 1-5，1 为最高优先级
- 修复计划中的步骤序号（step）从 1 开始递增
- 若某些差异在指标数据中不明显但在截图对比中显著，也应纳入问题列表

## 示例

```
/fidelity-analysis
  --summary  /path/to/report/fidelity_summary.json
  --metrics  /path/to/report/metrics.json
  --figma-screenshot  /path/to/report/figma.png
  --harmony-screenshot  /path/to/report/harmony.png
```

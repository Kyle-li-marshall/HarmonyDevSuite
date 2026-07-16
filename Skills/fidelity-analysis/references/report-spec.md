# llm_analysis.json 格式规范

本文件定义 `llm_analysis.json` 的 JSON Schema、字段说明和示例。生成的分析报告必须严格遵循此规范。

---

## JSON Schema

```json
{
  "overall_assessment": "string - 总体评估描述",
  "score_analysis": {
    "overall_score": "number - 总分",
    "grade": "string - 评级",
    "strengths": ["string - 做得好的方面"],
    "weaknesses": ["string - 存在的问题"]
  },
  "issues": [
    {
      "id": "string - 问题编号，如 ISS-001",
      "severity": "string - 严重程度: critical | high | medium | low",
      "category": "string - 问题类别: position | text | style | structure | visual | missing | extra",
      "description": "string - 问题详细描述",
      "figma_node": {
        "id": "string",
        "name": "string",
        "type": "string"
      },
      "harmony_node": {
        "id": "string",
        "name": "string",
        "type": "string"
      },
      "detail": "string - 具体差异数据，如 '位置偏移: dx=0.05, dy=0.02'",
      "fix_suggestion": "string - 具体修复建议，指向文件和组件",
      "priority": "number - 修复优先级 1-5 (1最高)"
    }
  ],
  "fix_plan": [
    {
      "step": "number - 步骤序号",
      "action": "string - 修复动作描述",
      "target_files": ["string - 需要修改的文件路径"],
      "issue_ids": ["string - 关联的问题编号"],
      "expected_improvement": "string - 预期改善的维度和分数"
    }
  ],
  "next_iteration_focus": "string - 下一轮迭代应重点关注的方向"
}
```

---

## 字段说明

### 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `overall_assessment` | string | 是 | 对整体还原度的综合描述，包含总体评价和关键发现 |
| `score_analysis` | object | 是 | 评分分析对象 |
| `issues` | array | 是 | 问题列表，每个元素为一个问题对象 |
| `fix_plan` | array | 是 | 修复计划，按优先级排序的修复步骤 |
| `next_iteration_focus` | string | 是 | 下一轮迭代应重点关注的方向 |

### score_analysis

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `overall_score` | number | 是 | 总分，取值范围 0-100，来源于 `fidelity_summary.json` |
| `grade` | string | 是 | 评级，如 `A`、`B`、`C`、`D`、`F`，来源于 `fidelity_summary.json` |
| `strengths` | string[] | 是 | 做得好的方面列表，至少包含 1 条 |
| `weaknesses` | string[] | 是 | 存在的问题列表，至少包含 1 条 |

### issues[]

每个问题对象包含以下字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 问题编号，格式 `ISS-XXX`，从 `ISS-001` 开始递增，全局唯一 |
| `severity` | string | 是 | 严重程度，枚举值见下方 |
| `category` | string | 是 | 问题类别，枚举值见下方 |
| `description` | string | 是 | 问题详细描述，说明发现了什么问题 |
| `figma_node` | object | 是 | 关联的 Figma 节点信息 |
| `harmony_node` | object | 是 | 关联的鸿蒙节点信息 |
| `detail` | string | 是 | 具体差异数据，包含量化数值 |
| `fix_suggestion` | string | 是 | 具体修复建议，指向文件和组件 |
| `priority` | number | 是 | 修复优先级 1-5，1 为最高优先级 |

#### severity 枚举值

| 值 | 说明 | 对应优先级范围 |
|------|------|------|
| `critical` | 严重问题，导致功能或布局完全不可用 | 1 |
| `high` | 高优先级，视觉差异明显，影响用户体验 | 1-2 |
| `medium` | 中等优先级，视觉差异可感知但不影响功能 | 2-3 |
| `low` | 低优先级，微小差异，不影响主要体验 | 4-5 |

#### category 枚举值

| 值 | 说明 |
|------|------|
| `position` | 位置偏移，元素坐标差异 |
| `text` | 文本不匹配，文案/字体/字重差异 |
| `style` | 样式差异，颜色/圆角/边框/阴影等 |
| `structure` | 结构不一致，组件层级/数量/容器类型差异 |
| `visual` | 视觉差异，整体视觉效果不一致 |
| `missing` | 缺失元素，鸿蒙页面缺少设计稿中的元素 |
| `extra` | 多余元素，鸿蒙页面存在设计稿中没有的元素 |

#### figma_node / harmony_node

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 否 | 节点 ID，来源于 `metrics.json` 的节点配对。若无法获取则填空字符串 |
| `name` | string | 否 | 节点名称，如 `Card`、`TitleText`。若无法获取则填空字符串 |
| `type` | string | 否 | 节点类型，如 `FRAME`、`TEXT`、`COMPONENT`。若无法获取则填空字符串 |

> 对于 `missing` 类别的问题，`harmony_node` 的字段填空字符串（因为鸿蒙侧不存在对应节点）。对于 `extra` 类别的问题，`figma_node` 的字段填空字符串。

### fix_plan[]

每个修复步骤对象包含以下字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `step` | number | 是 | 步骤序号，从 1 开始递增 |
| `action` | string | 是 | 修复动作描述，说明需要做什么 |
| `target_files` | string[] | 是 | 需要修改的文件路径列表 |
| `issue_ids` | string[] | 是 | 关联的问题编号列表，如 `["ISS-001", "ISS-003"]` |
| `expected_improvement` | string | 是 | 预期改善的维度和分数，如 `位置维度提升 5 分` |

---

## 完整示例

```json
{
  "overall_assessment": "整体还原度较高（88分，A级），布局结构和主要视觉元素与设计稿基本一致。主要问题集中在底部导航栏的图标间距偏小、标题文字字号偏大2px，以及部分按钮圆角值偏差。这些问题均为中低优先级，修复后可达95分以上。",
  "score_analysis": {
    "overall_score": 88,
    "grade": "A",
    "strengths": [
      "页面整体布局结构与设计稿一致，Flex 容器层级正确",
      "配色方案准确，主色调和背景色与设计稿完全匹配",
      "主要文本内容正确，无文案缺失或错误"
    ],
    "weaknesses": [
      "底部导航栏图标间距偏小，导致视觉拥挤",
      "标题文字字号偏大2px，影响视觉层级",
      "部分按钮圆角值偏差（设计稿12px，实际8px）",
      "状态栏区域缺少安全区适配"
    ]
  },
  "issues": [
    {
      "id": "ISS-001",
      "severity": "medium",
      "category": "position",
      "description": "底部导航栏图标间距偏小，4个图标之间的间距为16px，设计稿要求24px，导致底部区域视觉拥挤",
      "figma_node": {
        "id": "frame_42",
        "name": "BottomTabBar",
        "type": "FRAME"
      },
      "harmony_node": {
        "id": "node_88",
        "name": "BottomTabBar",
        "type": "Row"
      },
      "detail": "位置偏移: dx=0, dy=0; 间距差异: 设计稿24px, 实际16px, 差值-8px",
      "fix_suggestion": "在 pages/HomePage.ets 的 BottomTabBar 组件中，将 Row 的 justifyContent 从 SpaceEvenly 改为 SpaceAround，或为每个 TabItem 增加 margin: { left: 4, right: 4 }，使图标间距从16px增至24px",
      "priority": 2
    },
    {
      "id": "ISS-002",
      "severity": "low",
      "category": "text",
      "description": "页面标题文字字号偏大，设计稿为20sp，实际渲染为22sp",
      "figma_node": {
        "id": "text_15",
        "name": "PageTitle",
        "type": "TEXT"
      },
      "harmony_node": {
        "id": "node_102",
        "name": "PageTitle",
        "type": "Text"
      },
      "detail": "字号差异: 设计稿20sp, 实际22sp, 差值+2sp",
      "fix_suggestion": "在 pages/HomePage.ets 中，找到 PageTitle 的 Text 组件，将 .fontSize(22) 修改为 .fontSize(20)",
      "priority": 3
    },
    {
      "id": "ISS-003",
      "severity": "low",
      "category": "style",
      "description": "主操作按钮圆角值偏差，设计稿为12vp，实际为8vp",
      "figma_node": {
        "id": "btn_07",
        "name": "PrimaryButton",
        "type": "COMPONENT"
      },
      "harmony_node": {
        "id": "node_145",
        "name": "SubmitButton",
        "type": "Button"
      },
      "detail": "圆角差异: 设计稿12vp, 实际8vp, 差值-4vp",
      "fix_suggestion": "在 components/SubmitButton.ets 中，将 .borderRadius(8) 修改为 .borderRadius(12)",
      "priority": 4
    },
    {
      "id": "ISS-004",
      "severity": "high",
      "category": "missing",
      "description": "状态栏区域缺少安全区适配，设计稿顶部有44px安全区留白，鸿蒙页面从顶部0px开始绘制内容",
      "figma_node": {
        "id": "frame_01",
        "name": "SafeAreaTop",
        "type": "FRAME"
      },
      "harmony_node": {
        "id": "",
        "name": "",
        "type": ""
      },
      "detail": "缺失元素: 顶部安全区留白44px",
      "fix_suggestion": "在 pages/HomePage.ets 的根 Column 中添加 .expandSafeArea([SafeAreaType.SYSTEM], [SafeAreaEdge.TOP])，或在顶部添加一个高度为 44vp 的占位组件",
      "priority": 1
    }
  ],
  "fix_plan": [
    {
      "step": 1,
      "action": "修复状态栏安全区适配，添加顶部安全区留白",
      "target_files": ["pages/HomePage.ets"],
      "issue_ids": ["ISS-004"],
      "expected_improvement": "结构维度 +3 分，视觉维度 +2 分"
    },
    {
      "step": 2,
      "action": "调整底部导航栏图标间距至设计稿要求的24px",
      "target_files": ["pages/HomePage.ets"],
      "issue_ids": ["ISS-001"],
      "expected_improvement": "位置维度 +4 分，视觉维度 +1 分"
    },
    {
      "step": 3,
      "action": "修正标题文字字号和按钮圆角值",
      "target_files": ["pages/HomePage.ets", "components/SubmitButton.ets"],
      "issue_ids": ["ISS-002", "ISS-003"],
      "expected_improvement": "文本维度 +2 分，样式维度 +2 分"
    }
  ],
  "next_iteration_focus": "下一轮迭代应重点关注：1) 修复后重新运行还原度对比验证分数提升；2) 检查其他页面是否存在类似的圆角值和安全区适配问题；3) 将底部导航栏图标间距的修复方案推广到全局 Tab 组件规范中。"
}
```

---

## 生成规则

1. **问题编号**：从 `ISS-001` 开始，按问题在列表中的顺序递增，不跳号
2. **问题顺序**：按 `priority` 从小到大（即从高优先级到低优先级）排序
3. **修复计划顺序**：按 `priority` 从高到低排列，高优先级问题优先修复
4. **字段完整性**：所有必填字段必须填写，不可留空（空字符串仅允许在 missing/extra 场景的对应节点对象中使用）
5. **量化数据**：`detail` 字段应尽可能包含量化数据（偏移量、差值等），而非定性描述
6. **修复建议可操作性**：`fix_suggestion` 必须指向具体的文件路径和组件，给出具体修改方向
7. **expected_improvement 格式**：应包含维度名称和预期分数变化，如 `位置维度 +4 分`

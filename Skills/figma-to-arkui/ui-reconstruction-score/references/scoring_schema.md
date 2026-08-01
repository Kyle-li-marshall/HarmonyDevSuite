# 评分格式

## 评分 JSON

```json
{
  "script_final_baseline_score": 0,
  "script_raw_baseline_score": 0,
  "script_scale_tolerant_baseline_score": 0,
  "overall": 0,
  "comparability": 1.0,
  "scores": {
    "state_match": 0,
    "region_alignment": 0,
    "fixed_component_layout": 0,
    "text_integrity": 0,
    "visual_style": 0,
    "media_fit": 0,
    "anchor_integrity": 0,
    "overlap_integrity": 0
  },
  "global_scale_assessment": {
    "has_uniform_scale_difference": false,
    "estimated_candidate_scale_vs_reference": 1.0,
    "scale_affects_usability_or_layout": false,
    "notes": ""
  },
  "evidence": {
    "script_report": "report/score.json",
    "notes": []
  }
}
```

所有评分字段为 0-100，`comparability` 除外，范围为 0-1。

`script_final_baseline_score` 应使用缩放容差后的脚本评分。`script_raw_baseline_score` 仅作为证据保留。不要仅因全局分辨率/缩放差异导致的原始分数下降而降低 `overall`。

## 问题 JSON

```json
{
  "issues": [
    {
      "area": "string",
      "problem": "string",
      "likely_code_area": "string",
      "severity": "low|medium|high|critical",
      "evidence": "optional string"
    }
  ]
}
```

约束：

- 仅输出零个、一个或两个问题。
- 不得输出超过两个问题。
- 不要强制输出两个问题。当没有差异明确可见、可在代码中定位且有实际意义时，返回 `[]`。
- 不要将手机状态栏/时间/电池/信号作为问题。
- 不要将纯全局缩放/分辨率差异作为问题，除非它导致具体的 UI 失败。
- `area` 必须命名一个 UI 区域，而非仅坐标描述。
- `problem` 必须以实现术语描述布局/视觉缺陷。
- `likely_code_area` 必须指向合理的代码约束、样式或组件。

## 组合 JSON

当用户同时要求评分和差异时：

```json
{
  "overall": 0,
  "comparability": 1.0,
  "scores": {},
  "issues": []
}
```

问题列表上限为两个。

## 融合评分 JSON（含布局树评测数据）

当上游 layout-eval 节点提供布局树评测数据时，fidelity-score 节点输出融合评分：

```json
{
  "run_success": true,
  "screenshot_success": true,
  "error": null,
  "overall": 80.5,
  "comparability": 0.93,
  "scores": {
    "state_match": 95,
    "region_alignment": 86,
    "fixed_component_layout": 82,
    "text_integrity": 88,
    "visual_style": 80,
    "media_fit": 76,
    "anchor_integrity": 90,
    "overlap_integrity": 96
  },
  "layout_score": 76.5,
  "layout_dims": {
    "S1": 82.3,
    "S2": 75.0,
    "S3": 70.5,
    "S4": 85.0,
    "S5": 90.0,
    "S6": 88.0
  },
  "layout_grade": "良好",
  "issues": [
    {
      "source": "layout",
      "dimension": "S1",
      "area": "底部导航区域",
      "problem": "底部导航容器位置偏差 Δy=0.045(约15vp)",
      "likely_code_area": "检查 BottomNavigation 的 bottom 定位和父容器高度",
      "locator": "seq=42/parent=37/d3/Row",
      "metrics": {"dx": 0.012, "dy": 0.045, "dw": 0.003, "dh": 0.008, "iou": 0.72},
      "severity": "high"
    }
  ]
}
```

字段说明：
- `layout_score`：布局树六维度总分（0-100）
- `layout_dims`：S1-S6 各维度得分
- `layout_grade`：评级（优秀/良好/一般/待改进）
- `issues[].source`：问题来源（`layout` 或 `screenshot`）
- `issues[].dimension`：布局树维度（S1/S3 等，仅 source=layout 时存在）
- `issues[].locator`：鸿蒙节点定位（seq/parent/depth/type，仅 source=layout 时存在）
- `issues[].metrics`：客观偏差值（仅 source=layout 时存在）

约束：
- issues 最多 4 个（截图来源 ≤2，布局树来源 ≤2）
- 不从 S2 缺失文本和 S3 截断风险中选取 issue
- overall = screenshot_overall * 0.4 + layout_overall * 0.6

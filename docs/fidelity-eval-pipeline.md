# Fidelity Eval Pipeline — 多 Agent 协作参考

> 入口脚本：[scripts/run_fidelity_eval.py](file:///d:/code/HarmonyAINativeSUITE/scripts/run_fidelity_eval.py)
> 核心服务包：[Platform/backend/services/fidelity/](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/)
> 调用场景：[eval-ui-fidelity.yaml](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/config/scenarios/evaluation/eval-ui-fidelity.yaml) · [d2c-figma-to-arkui.yaml](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/config/scenarios/d2c/d2c-figma-to-arkui.yaml)

---

## 1. 角色分工速查

| Agent 角色 | 职责范围 | 关键产物/输入 |
| --- | --- | --- |
| **编排 Agent** | 调用 `run_fidelity_eval.py`，传入正确参数，消费产物 | `metrics.json` / `summary.json` / `report.html` |
| **Figma Agent** | 提供 reference 截图 + 布局树（url 或 manual 模式） | `preview.png` + `figma_layout_tree.json` |
| **鸿蒙采集 Agent** | 提供实现截图 + Inspector View Tree JSON | `impl-screenshot-*.png` + `layout-tree-*.json` |
| **评分融合 Agent** | 读 `metrics.json` 做语义推理与评分融合（见 d2c 场景 fidelity-score 节点） | `result.json`（综合评分 + 问题清单） |
| **修复 Agent** | 读诊断报告与问题清单，回边修复 ArkUI 代码 | 修复后的 ArkUI 工程 |

---

## 2. 入口脚本契约

### 2.1 命令行参数

```
python scripts/run_fidelity_eval.py \
  --mode <url|manual> \
  --figma-url <str>              # url 模式参数（脚本不直接使用，仅透传）
  --figma-screenshot <path>      # manual 模式必填；url 模式从 figma-baseline 读取
  --figma-layout-tree <path>     # manual 模式必填；url 模式从 figma-baseline 读取
  --harmony-screenshot <path>   # 必填：鸿蒙渲染图
  --harmony-tree <path>          # 必填：鸿蒙 Inspector View Tree JSON
  --task-dir <abs path>          # 必填：任务目录绝对路径
  --node-id <str>                # 必填：当前节点 ID
  --output-dir <rel path>        # 必填：相对 task_dir 的输出目录
  --reference-mode <figma|react> # 默认 figma；d2c 场景 layout-eval 节点用 react
```

### 2.2 两种 reference 模式

| 模式 | reference 端数据来源 | 提取函数 | 布局树格式 |
| --- | --- | --- | --- |
| `figma`（默认） | Figma API JSON，经 `clean_layout_tree` 清洗 | `extract_figma` / `extract_figma_raw` | `position{x,y} + size{width,height}` |
| `react` | React 截图替代 Figma 截图，布局树格式与鸿蒙一致 | `extract_harmony` | `attributes.bounds = "[x1,y1][x2,y2]"` |

> **manual 参数优先**：当 `--figma-screenshot` 和 `--figma-layout-tree` 同时非空时，无论 `--mode` 为何值都走 manual 分支。

### 2.3 输出产物清单

产物写入 `<task-dir>/<output-dir>/`：

| 产物 | 内容 | 消费方 |
| --- | --- | --- |
| `metrics.json` | 六维度详细对比数据 + 像素级视觉指标 + 对齐信息 | 评分融合 Agent |
| `summary.json` | 汇总评分（总分/评级/六维度分/权重/截图路径） | 评分融合 Agent、前端展示 |
| `report.html` | Tab 壳（iframe 组合三份子报告 + 元素分析 + 视图树） | 前端展示 |
| `report_raw.html` | 原始树 HTML 报告 | 前端展示 |
| `report_denoised.html` | 过滤树 HTML 报告 | 前端展示 |
| `report_leaf.html` | 纯叶子 HTML 报告 | 前端展示 |
| `visual_report.html` | 像素级视觉对比 HTML 报告 | 前端展示 |
| `diagnostic_report.md` | MD 诊断报告（不合格项明细 + 修复优先级） | 修复 Agent、评分融合 Agent |
| `visual/` | 可视化产物目录（覆盖度图、对齐图、匹配结果图、热力图等） | 前端展示 |
| `assets/` | 原始素材归档（figma/harmony 各含 raw.png/raw.json/cleaned.json） | 审计、回溯 |

---

## 3. 核心数据流

```
┌─────────────────────────────────────────────────────────────────────┐
│                     run_fidelity_eval.py (入口)                     │
├─────────────────────────────────────────────────────────────────────┤
│ 1. 解析参数 + 校验文件类型（防截图/布局树传反）                       │
│ 2. _resolve_figma_inputs: 按 mode 选择 reference 截图/布局树路径      │
│ 3. reference_mode 判定 → figma 走 clean_layout_tree，react 直接复制   │
│ 4. simplify_inspector: 鸿蒙 Inspector JSON → attributes/children     │
│ 5. process_pair: 三路对比（denoised / raw / leaf）                   │
│ 6. compare_images: 像素级视觉对比（SSIM/Edge/MAE/色差/高度差）        │
│ 7. 合并 metrics.json + summary.json + HTML/MD 报告 + 素材归档         │
└─────────────────────────────────────────────────────────────────────┘
```

### 3.1 三路对比 `process_pair`

[comparator.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/comparator.py) 的 `process_pair` 编排三路对比：

| 路 | filter_mode | leaf_only | 提取函数 | 用途 |
| --- | --- | --- | --- | --- |
| **denoised** | `denoised` | False | `extract_figma` / `extract_harmony` | 去噪对比（过滤透明+噪声节点） |
| **raw** | `raw` | False | `extract_figma_raw` / `extract_harmony` | 原始对比（保留全树） |
| **leaf** | `leaf` | True | `extract_figma` / `extract_harmony` | 纯叶子对比（仅 visual_leaf） |

> react 模式下三路都使用 `extract_harmony`，cleaned/raw 复用同一份 JSON。

### 3.2 单次对比 `compare` 的 8 个步骤

```
Step 1    读取 JSON
Step 1.5  视觉锚定压平（annotate_visual_role + filter_by_role）
Step 2    节点提取（extract_figma / extract_figma_raw / extract_harmony）
Step 2    计算尺度比 scale_x/scale_y + 宽高比误差 aspect_err
Step 2.5  计算屏幕密度 density（px/vp）
Step 3    坐标归一化（normalize: nx/ny/nw/nh）
Step 3.5  图片归一化（复制原图到 visual/ 目录）
Step 4    多轮对齐（_do_multi_round_align）
Step 5    叶子模式过滤（leaf_only 时过滤 depth < 1）
Step 6    图匹配（match_graph: 候选对构造 + 贪心优化 + 结构正则）
Step 7    生成三流程视觉产物（_generate_mode_visual_products）
Step 8    三流程评测（六维度评分）
```

---

## 4. 模块依赖图

```
run_fidelity_eval.py
├── comparator.process_pair  ← 三路对比编排
│   ├── comparator.compare   ← 单次对比
│   │   ├── extractor.extract_figma / extract_figma_raw / extract_harmony
│   │   ├── normalizer.normalize + align_multi_round
│   │   ├── graph_matcher.match_graph
│   │   ├── visual_cleaner.annotate_visual_role + filter_by_role
│   │   ├── scorer.dim_position_size / dim_text / dim_style
│   │   │   / dim_structure / dim_type_distribution / dim_node_count / grade
│   │   └── comparator._do_multi_round_align / _generate_mode_visual_products
│   │       ├── normalizer.align_by_similarity_transform
│   │       └── comparator._annotate_anchors / _annotate_alignment_comparison
│   │           / _annotate_match_result / _annotate_nodes
│   └── constants.EVAL_MODES / WEIGHTS / LEAF_WEIGHTS
├── figma_cleaner.clean_layout_tree           ← Figma 布局树清洗
├── inspector_simplifier.simplify_inspector   ← 鸿蒙 Inspector 精简
├── visual_scorer.compare_images              ← 像素级视觉对比
├── report_html.write_html_report / build_tab_shell / write_visual_report
└── report_md.write_diagnostic_report
```

---

## 5. 关键数据结构

### 5.1 统一节点格式（extractor 输出）

```python
{
    "seq": int,           # DFS 遍历序号
    "id": str,            # 节点 ID
    "name": str,          # 节点名称
    "type": str,          # 节点类型（FRAME/Text/Row/...）
    "x"/"y"/"w"/"h": float|None,  # 原始坐标和尺寸
    "nx"/"ny"/"nw"/"nh": float|None,  # 归一化坐标（对齐后）
    "ox"/"oy"/"ow"/"oh": float|None,  # 归一化坐标（对齐前）
    "color": str|None,    # hex 颜色
    "text": str,          # 文本内容
    "opacity": float|None,
    "cornerRadius": float|None,
    "depth": int,         # 树深度（根=0）
    "parent_seq": int|None,
    "has_children": bool,
    "fontSize": float|None,       # 字号（Figma:px, Harmony:fp）
    "fontWeight": float|str|None,
    "fontColor": str|None,
    "visual_coverage": float,     # 视觉覆盖度（0-1）
    "node_role": str,             # visual_leaf/visual_container/transparent/noise
    "width_vp": float|None,       # 鸿蒙 width 的 vp 值（用于计算 density）
}
```

### 5.2 metrics.json 结构

```json
{
  "pair_id": "1",
  "figma_name": "页面名",
  "harmony_name": "鸿蒙_1",
  "scale_x": 1.0,
  "scale_y": 1.0,
  "aspect_err": 0.0,
  "align": {
    "dx": 0.0, "dy": 0.0, "n_anchor": 0,
    "residual": 0.0, "failed": false,
    "rounds": 1, "converged": true
  },
  "modes": {
    "aligned": { "total": 85.5, "grade": "良好", "n_pairs": 42, "dims": {...}, ... },
    "original_aligned": { ... },
    "original_raw": { ... }
  },
  "visual": {
    "ssim": 0.85, "edge_ssim": 0.80,
    "mean_abs_error": 12.5, "average_color_distance": 20.0,
    "final_baseline_score": 80.5, ...
  }
}
```

### 5.3 summary.json 结构

```json
{
  "overall_score": 85.5,
  "grade": "良好",
  "scale_x": 1.0, "scale_y": 1.0,
  "n_pairs": 42,
  "dims": { "S1": 82.3, "S2": 75.0, "S3": 70.5, "S4": 85.0, "S5": 90.0, "S6": 88.0 },
  "weights": { "S1": 0.35, "S2": 0.25, ... },
  "figma_screenshot": "/path/to/figma.png",
  "harmony_screenshot": "/path/to/harmony.png"
}
```

---

## 6. 六维度评分详解

| 维度 | 权重(全量/叶子) | 合格判定 | 数据来源 |
| --- | --- | --- | --- |
| **S1 位置与尺寸** | 0.35 / 0.30 | Δx,Δy ≤ 0.015 且 Δw,Δh ≤ 0.02（文本跳过 Δw） | `dim_position_size` |
| **S2 文本内容** | 0.25 / 0.30 | 精确匹配数 / max(两端文本数) × 100 | `dim_text` |
| **S3 样式** | 0.25 / 0.30 | 非文本(色差+透明度+圆角)×0.2 + 文本(字号+字色+字重+截断)×0.8 | `dim_style` |
| **S4 结构与层级** | 0.05 / 0.0 | 深度相似40% + 层级余弦30% + 父子保持30% | `dim_structure` |
| **S5 类型分布** | 0.05 / 0.05 | 五大类占比向量余弦 × 100 | `dim_type_distribution` |
| **S6 节点数量** | 0.05 / 0.05 | (1 - |数量差| / max) × 100 | `dim_node_count` |

### 三流程评测模式

| 模式 | 对齐 | 评测坐标 | 配对来源 | 用途 |
| --- | --- | --- | --- | --- |
| **修正模式** (aligned) | ✓ | nx/ny/nw/nh | ab 配对 | 对齐后评测 |
| **诊断模式** (original_aligned) | ✓ | ox/oy/ow/oh | ab 配对 | 对齐但用原始坐标评测 |
| **基准模式** (original_raw) | ✗ | ox/oy/ow/oh | c 配对（独立） | 不对齐基准 |

> 默认模式 = `original_aligned`（诊断模式）。

---

## 7. 调用场景

### 7.1 eval-ui-fidelity 场景

[eval-ui-fidelity.yaml](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/config/scenarios/evaluation/eval-ui-fidelity.yaml) — 独立还原度评测：

```
figma-baseline (command) → fidelity-eval (command)
```

- `figma-baseline` 调用 `run_figma_baseline.py` 获取 Figma 截图和布局树
- `fidelity-eval` 调用 `run_fidelity_eval.py --mode url --reference-mode figma`

### 7.2 d2c-figma-to-arkui 场景

[d2c-figma-to-arkui.yaml](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/config/scenarios/d2c/d2c-figma-to-arkui.yaml) — Figma 转 ArkUI 并评测：

```
figma-fetch → react-preview → harmony-shell → ui-generate → arkui-capture
  → layout-eval (command) → fidelity-score (agent) → verify (command, remediation 回边)
```

- `layout-eval` 调用 `run_fidelity_eval.py --mode manual --reference-mode react`
  - reference 端 = React 截图 + React 布局树（react-preview 产出）
  - candidate 端 = 鸿蒙截图 + 鸿蒙布局树（arkui-capture 产出）
- `fidelity-score` 是 Agent 节点，融合 `metrics.json` + 像素评分 + 语义推理
- `verify` 判断评分是否达标，不达标回边 `ui-generate` 修复（最多 3 轮）

---

## 8. Agent 协作要点

### 8.1 Figma Agent

**职责**：提供 reference 端截图 + 布局树

- url 模式：产出 `preview.png` + `figma_layout_tree.json` 到 `nodes/figma-baseline/outputs/`
- manual 模式：直接提供本地文件路径
- 布局树必须是 Figma API 原始 JSON（含 `nodes` / `document` / `absoluteBoundingBox`）

### 8.2 鸿蒙采集 Agent

**职责**：提供实现端截图 + Inspector View Tree

- 截图：PNG/JPG，与参考图同尺寸优先
- 布局树：鸿蒙 Inspector 导出的 JSON（`$type` / `$attrs` / `$children` 格式）
- `inspector_simplifier` 会自动精简为 `attributes/children` 格式
- `harmony_parser.clean_layout` 会删除 `WindowScene` 和区域外节点

### 8.3 评分融合 Agent

**职责**：读 `metrics.json` 做语义推理与评分融合

关键输入：
- `summary.json` → 六维度总分和评级
- `metrics.json` → 节点级客观数据：
  - S1 不合格节点的 Δx/Δy/Δw/Δh 和 IoU
  - S3 颜色(ΔE)、圆角差、透明度差
  - S3 文本样式：字号差、字重差、字色差
  - S4 深度相似度、层级余弦、父子保持率
  - S5 各类型节点计数差异
  - S6 缺失/多余节点统计
  - 像素级视觉指标：SSIM、Edge SSIM、MAE、色差、高度差
  - 对齐信息：dx/dy、锚点数、残差、是否对齐失败
- `diagnostic_report.md` → 优质因子摘要（不合格明细 + 修复优先级）

输出契约（d2c 场景 fidelity-score 节点）：
```json
{
  "run_success": true,
  "overall": 80.5,
  "scores": { "state_match": 95, "region_alignment": 86, ... },
  "layout_score": 76.5,
  "layout_dims": { "S1": 82.3, ... },
  "issues": [
    {
      "source": "layout",
      "dimension": "S1",
      "area": "底部导航区域",
      "problem": "位置偏差 Δy=0.045",
      "likely_code_area": "检查 BottomNavigation 的 bottom 定位",
      "locator": "seq=42/parent=37/d3/Row",
      "metrics": {"dx": 0.012, "dy": 0.045, ...},
      "severity": "high"
    }
  ]
}
```

### 8.4 修复 Agent

**职责**：读诊断报告与问题清单，回边修复 ArkUI 代码

- 读 `diagnostic_report.md` 获取不合格项明细（按偏差降序，含 locator）
- 读 fidelity-score 的 `issues` 获取结构化问题清单
- `locator` 格式：`seq=42/parent=37/d3/Row`（节点序号/父序号/深度/类型）
- 修复后触发 `arkui-capture` 重新采集，进入下一轮评测

---

## 9. 坐标归一化详解

### 9.1 为什么要归一化

Figma 设计稿坐标是绝对像素（如 x=200, y=300, w=80），鸿蒙 Inspector bounds 也是绝对像素，但两端：
- 分辨率不同（Figma 常为 2x 图，鸿蒙可能是 1x 或不同屏幕密度）
- 坐标原点不同（Figma 绝对坐标含页面偏移，鸿蒙从屏幕左上角开始）

直接比较绝对坐标无意义，需统一到 `[0,1]` 归一化空间，让"占比"可比较。

### 9.2 归一化公式

[normalizer.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/normalizer.py) 的 `normalize(nodes, root)`：

```python
ox = root["x"] or 0       # 根节点左上角 x（作为坐标原点）
oy = root["y"] or 0       # 根节点左上角 y
rw = root["w"] or 1       # 根节点宽度（作为 x 方向分母）
rh = root["h"] or 1       # 根节点高度（作为 y 方向分母）

for n in nodes:
    n["nx"] = (n["x"] - ox) / rw   # 归一化 x：(节点x - 根x) / 根宽
    n["ny"] = (n["y"] - oy) / rh   # 归一化 y
    n["nw"] = n["w"] / rw           # 归一化宽
    n["nh"] = n["h"] / rh           # 归一化高
```

- 任一坐标/尺寸缺失（None）→ 该节点 `nx/ny/nw/nh = None`，后续匹配跳过
- 归一化后坐标 ∈ [0,1]，可直接做跨分辨率比较

### 9.3 两套坐标字段

归一化后每个节点同时持有两套坐标：

| 字段 | 含义 | 用途 |
| --- | --- | --- |
| `ox/oy/ow/oh` | **original**：对齐前的归一化坐标 | 诊断模式、基准模式评测 |
| `nx/ny/nw/nh` | **normalized**：对齐后的归一化坐标（初始 = ox） | 修正模式评测、图匹配 |

流程：
1. `normalize()` 计算 `nx/ny/nw/nh`
2. 复制到 `ox/oy/ow/oh`（备份对齐前坐标）
3. 对齐操作只修改 `nx/ny`，`ox/oy` 保持不变
4. 评测时按模式选择用哪套坐标

### 9.4 Figma 坐标系的特殊处理

Figma 布局树是绝对坐标（含页面偏移），需先减去根节点偏移再归一化。[visual_cleaner.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/visual_cleaner.py) 在收集 bbox 时：

```python
# Figma 格式：position{x,y} + size{width,height}
if offset:                          # offset = 根节点 position
    x -= offset[0]                 # 减去根节点 x 偏移
    y -= offset[1]                 # 减去根节点 y 偏移
bbox = (x, y, x + w, y + h)        # 转成截图局部坐标
```

支持三种根节点格式：
- `position{x,y}`（Figma 清洗后）
- `absoluteBoundingBox{x,y}`（Figma 原始 API）
- `bounds` 字符串 `[x1,y1][x2,y2]`（鸿蒙/React）

---

## 10. 对齐机制详解

### 10.1 为什么需要对齐

即使归一化后，两端仍可能有系统性偏移：
- 鸿蒙状态栏高度与 Figma 不同（顶部 24-44px 差异）
- 鸿蒙安全区域处理不同
- 滚动区域初始位置不同

这些是**系统性偏移**（所有节点偏移量接近一致），非随机误差，需通过对齐修正。

### 10.2 对齐策略选择

[normalizer.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/normalizer.py) 测试了三种策略：

| 策略 | 实现 | 结论 |
| --- | --- | --- |
| 仿射变换（scale + tx + ty） | `_fit_similarity` / `_ransac_fit` | 过拟合离散 dx，放大误差 |
| 相似变换（x/y 独立 scale） | `_fit_similarity` | y 方向 scale 修正状态栏压缩，但离散 dx 被放大 |
| **纯平移（IQR 中位数）** | `align_by_similarity_transform` | **最优解**：两端归一化后 scale 差异 < 13%，纯平移最稳 |

> 实测：归一化后两端 x/y 方向的 scale 差异 < 13%，仿射变换会过拟合离散的 dx（非系统性偏移），反而放大误差。纯平移（IQR 中位数）是这个场景的最优解。

### 10.3 锚点收集

`_collect_anchors(fnodes, hnodes)` 收集文本锚点对：

```
1. 按 norm_text(text) 分组（去空白+转小写）
2. 对每个文本 key，两端都有该文本的节点列表
3. 同文本多候选：取归一化中心距离最小的那对
   dist = (fcx - hcx)² + (fcy - hcy)²
4. 预筛：距离 > 0.15 的锚点不纳入（防错配拉偏回归）
```

- 锚点 = `(fcx, fcy, hcx, hcy)` 四元组（归一化中心坐标）
- **不用 IoU**：坐标未对齐时 IoU 不可靠
- 最少 3 个锚点（`_MIN_ANCHORS = 3`），否则标记对齐失败

### 10.4 IQR 剔除离群点

`_median_iqr(values)` 用四分位距剔除错配锚点：

```
1. 排序后计算 Q1（下四分位）、Q3（上四分位）
2. IQR = Q3 - Q1
3. 剔除 < Q1 - 1.5×IQR 或 > Q3 + 1.5×IQR 的值
4. 对剩余值取中位数
5. 剔除后为空 → 返回原中位数
```

对 dx 和 dy 分别做 IQR 中位数，得到最终平移量 `(tx, ty)`。

### 10.5 应用平移

```python
for n in hnodes:          # 只修改鸿蒙端
    if n["nx"] is not None:
        n["nx"] -= dx      # dx = hcx - fcx（鸿蒙 - Figma）
        n["ny"] -= dy      # dy = hcy - fcy
```

- `dx > 0` → 鸿蒙偏右 → nx 减小（向左移）
- `dy < 0` → 鸿蒙偏上 → ny 增大（向下移）
- 只修改鸿蒙端 `nx/ny`，Figma 端不动

### 10.6 残差与对齐失败判定

```python
residuals = [((hcx - dx - fcx)² + (hcy - dy - fcy)²)^0.5 for a in anchors]
residual_med = median(residuals)
align_failed = residual_med > 0.05   # 残差中位数 > 5% 屏幕 → 对齐失败
```

- 残差中位数衡量"对齐后锚点对的平均偏差"
- `> 0.05`（5% 屏幕）→ 偏移非线性，纯平移无法修正

### 10.7 多轮对齐（可选）

[comparator.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/comparator.py) 的 `_do_multi_round_align`：

**第1轮**：文本锚点对齐（`align_by_similarity_transform`）
- 收集文本锚点 → IQR 中位数纯平移 → 应用到鸿蒙端

**第2轮**（可选，`MULTI_ALIGN_MAX_ROUNDS >= 2` 时）：
- 用第1轮高置信文本配对（文本相似度 ≥ 0.9）当新锚点
- 新锚点的 `hcx/hcy` 用第1轮对齐后的 `nx/ny`（与当前 hnodes 坐标系一致）
- 算出剩余偏差 `dx2/ty2`，再做一次纯平移

**收敛判定**：
```python
converged = (abs(dx2) + abs(dy2) < 0.005          # 偏移量很小
             or residual_r2 >= result_r1["residual_median"])  # 残差没改善
if converged:
    # 回滚第2轮平移（align_by_similarity_transform 已就地修改 hnodes）
    for n in hnodes:
        n["nx"] += dx2; n["ny"] += dy2
```

> **当前配置**：`MULTI_ALIGN_MAX_ROUNDS = 1`，默认不执行多轮（纯平移单轮即最优）。

### 10.8 对齐的产物

对齐结果写入 metrics.json 的 `align` 字段：

```json
{
  "align": {
    "dx": 0.012,           // 总平移量 x（累计所有轮次）
    "dy": -0.035,          // 总平移量 y
    "n_anchor": 8,         // 锚点数量
    "residual": 0.018,     // 残差中位数
    "failed": false,       // 是否对齐失败
    "rounds": 1,           // 实际执行轮数
    "converged": true      // 多轮是否收敛
  }
}
```

可视化产物（`visual/` 目录）：
- `alignment_anchors.png`：两端锚点位置并排标注（绿色圆点 + 连线）
- `alignment_comparison.png`：对齐前/后对比图（逐轮迭代展示）
  - `_pre_r1.png` / `_post_r1.png`（多轮模式）
  - `_pre.png` / `_post.png`（单轮兼容模式）

---

## 11. 配对机制详解

### 11.1 为什么需要配对

还原度评测不能简单按节点序号一一对应（两端树结构不同），需要先找出"哪个 Figma 节点对应哪个鸿蒙节点"，然后才能比较位置、样式、文本。

### 11.2 候选对构造（Step 5）

[graph_matcher.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/graph_matcher.py) 的 `build_candidates`：

**候选条件**（任一达标即为候选）：

| 条件 | 阈值 | 说明 |
| --- | --- | --- |
| 文本完全一致 | `norm_text(f) == norm_text(h)` | 去空白+转小写后完全相同 |
| 文本模糊相似 | `text_ratio >= 0.8` | difflib 相似度 |
| 位置+类型+宽高比 | 中心距离 ≤ 0.15 且 类型兼容 且 宽高比匹配 ≥ 0.3 | 仅当两端都无文本（避免图片错配文本） |

**文本相似度**：`difflib.SequenceMatcher` 的 ratio（0-1），考虑字符序列相似性

**中心距离**：归一化中心点欧氏距离
```python
fcx, fcy = f["nx"] + f["nw"]/2, f["ny"] + f["nh"]/2
hcx, hcy = h["nx"] + h["nw"]/2, h["ny"] + h["nh"]/2
dist = hypot(fcx - hcx, fcy - hcy)
```

**宽高比匹配度**（对数尺度）：
```python
fr = f["w"] / f["h"]    # Figma 宽高比
hr = h["w"] / h["h"]    # 鸿蒙宽高比
aspect_sim = max(0, 1 - abs(log(max(fr,hr) / min(fr,hr))) / 3.0)
# 比值=1→1.0, 比值=2→0.85, 比值=20→0.25
```

### 11.3 属性相似度 `s_attr`

`_attr_similarity(f, h)` 计算候选对的属性相似度（0-1）：

| 维度 | 权重 | 计算 |
| --- | --- | --- |
| 文本相似度 | 0.25 | `text_ratio`（无文本时为 0） |
| 中心距离 | 0.15 | `1 - dist/1.414`（归一化，sqrt(2) 为最大距离） |
| 尺寸相似度 | 0.25 | 对数尺度面积比（见下） |
| 类型兼容 | 0.10 | `CAN_PAIR` 矩阵查表（1.0 或 0.0） |
| 宽高比 | 0.25 | 对数尺度宽高比匹配度 |

**尺寸相似度**（对数尺度）：
```python
fa = f["nw"] * f["nh"]    # Figma 归一化面积
ha = h["nw"] * h["nh"]    # 鸿蒙归一化面积
ratio = min(fa, ha) / max(fa, ha)
size_sim = max(0, 1 - abs(log(max(fa,ha) / min(fa,ha))) / 4.0)
# ratio=1→1.0, ratio=0.5→0.5, ratio=0.01→接近0
```

**类型兼容矩阵**（[constants.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/constants.py) `CAN_PAIR`）：

| Figma 类别 | 可配的鸿蒙类别 |
| --- | --- |
| Container | Container |
| Text | Text, Image, Shape, Path（图标字体可配图片/形状） |
| Shape | Shape, Path, Blank, Text, Image |
| Image | Image, Shape, Path, Text |
| Icon | Image, Shape, Path（鸿蒙无 Icon 类型，允许跨形态） |
| Divider | Divider, Shape |
| Interactive | Interactive |
| Media | Media, Image |

### 11.4 图匹配优化（Step 6）

`match_graph(fnodes, hnodes)` 执行 1:1 匹配：

**Step 6.1 初始解**：
- 候选对按 `s_attr` 降序排序
- 贪心分配：每个 Figma 节点取 `s_attr` 最高的未占用鸿蒙节点
- 保证 1:1（一个 Figma 节点只配一个鸿蒙节点，反之亦然）

**Step 6.2 迭代优化**（最多 3 轮）：
```python
for _ in range(MAX_ITERATIONS):  # 3 轮
    for f_seq, curr in pairing.items():
        curr_struct = sum(_struct_consistency(curr, other, ...) for other in pairing)
        curr_score = curr["s_attr"] + 0.3 * curr_struct   # 结构正则权重

        # 尝试换一个更好的 h
        for c in candidates:
            if c["f_seq"] == f_seq and c["h_seq"] != curr["h_seq"]:
                new_struct = sum(_struct_consistency(c, other, ...))
                new_score = c["s_attr"] + 0.3 * new_struct
                gain = new_score - curr_score
                if gain > 0.01:  # 最小改善阈值
                    执行交换
    if not improved: break
```

**结构正则** `_struct_consistency`：
- 父子保持（+1.0）：f2 是 f 的子 且 h2 是 h 的子
- 父子断裂（-0.5）：f2 是 f 的子 但 h2 不是 h 的子（或反之）
- 兄弟保持（+0.6）：f2 和 f 是兄弟 且 h2 和 h 是兄弟
- 其他（0.0）

### 11.5 交互组件容器上溯

特殊处理：TextArea/TextInput 已与参考端文本节点配对后，额外生成"容器配对"：

```python
# TextArea/TextInput 的 placeholder 视觉上等同文本
if hn.type in INTERACTIVE_TEXT_TYPES and hn.text:
    # 从参考端文本节点往上找第一个高度跳变的父级容器
    raw_fn = _find_raw_counterpart(fn, raw_fnodes)  # 用 text+bounds 匹配到 raw 路
    ancestor = _find_height_jump_ancestor(raw_fn, raw_fnodes, threshold=2.0)
    # ancestor.h > text_node.h * 2.0 → 视为跳变
    if ancestor:
        results.append((ancestor, hn, "interactive_container", conf))
```

- 用 `raw_fnodes`（原始树）查找，避免 transparent 容器被 denoised 路过滤后链断裂
- 如果 ancestor 已配对给非交互组件（如 Column），替换为 TextArea（更精确）

### 11.6 三流程配对

`compare()` 执行两次图匹配，生成三流程数据：

| 流程 | 对齐 | 配对 | 评测坐标 |
| --- | --- | --- | --- |
| 修正模式 + 诊断模式 | ✓ | ab 配对（用 nx/ny 匹配） | 修正用 nx，诊断用 ox |
| 基准模式 | ✗ | c 配对（临时还原 nx/ny=ox/oy，用 ox/oy 匹配） | ox/oy |

```python
# ab 配对：用对齐后 nx/ny
raw_leaf_ab, raw_cont_ab, unf_ab, unh_ab = match_graph(fnodes_f, hnodes_f)

# c 配对：临时还原 nx/ny = ox/oy，用对齐前坐标匹配
for n in fnodes_f + hnodes_f:
    n["nx"] = n["ox"]; n["ny"] = n["oy"]; ...
raw_leaf_c, raw_cont_c, unf_c, unh_c = match_graph(fnodes_f, hnodes_f)
# 恢复对齐后坐标
for n, nx, ny, nw, nh in saved_nx:
    n["nx"] = nx; n["ny"] = ny; ...
```

### 11.7 配对结果分类

配对结果分为叶子对和容器对：
```python
for fn, hn, method, conf in results:
    if not fn["has_children"] and not hn["has_children"]:
        leaf_pairs.append(...)      # 两端都是叶子
    else:
        container_pairs.append(...)  # 任一端是容器
```

---

## 12. 合格判定详解

### 12.1 S1 位置与尺寸合格判定

[scorer.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/scorer.py) 的 `dim_position_size`：

**容差阈值**（[constants.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/constants.py)）：
```python
POS_TOL = 0.015    # 位置容差：Δx, Δy ≤ 1.5% 屏幕
SIZE_TOL = 0.02    # 尺寸容差：Δw, Δh ≤ 2% 屏幕
```

**判定逻辑**：
```python
for fn, hn, method, v in pairs:
    is_text = method.startswith("text")
    is_interactive_text = is_text and hn.type in ("TextArea", "TextInput", "TextField")

    dx = abs(fn[kx] - hn[kx])    # kx 由评测模式决定（nx 或 ox）
    dy = abs(fn[ky] - hn[ky])
    dw = abs(fn[kw] - hn[kw])
    dh = abs(fn[kh] - hn[kh])

    if is_interactive_text:
        ok = True                          # 交互组件 placeholder 总判合格
    elif is_text:
        ok = dx <= POS_TOL and dy <= POS_TOL and dh <= SIZE_TOL
        # 文本跳过 Δw：两端文本边界框语义不同（Figma 按内容紧致，鸿蒙按布局宽）
    else:
        ok = dx <= POS_TOL and dy <= POS_TOL and dw <= SIZE_TOL and dh <= SIZE_TOL

    if ok: passed += 1
```

**关键细节**：
- 文本对**跳过 Δw**：Figma 文本框按内容紧致包裹，鸿蒙文本框按布局宽，宽度语义不同
- 交互组件文本（placeholder）**总判合格**：placeholder 与渲染文本语义等价，位置差异由组件尺寸决定
- 评测坐标由 `eval_keys` 决定：修正模式用 `nx/ny`（对齐后），诊断/基准模式用 `ox/oy`（对齐前）

**S1 得分**：
```python
score = passed / total * 100
```

### 12.2 S2 文本内容合格判定

`dim_text(fnodes, hnodes, pairs)`：

```python
ftexts = [n for n in fnodes if n.text and n.opacity != 0]   # Figma 文本节点
htexts = [n for n in hnodes if n.text and n.opacity != 0]    # 鸿蒙文本节点
exact_f = {fn.seq for fn, hn, m, _ in pairs if m == "text"}  # 精确匹配的 Figma 节点
exact_h = {hn.seq for fn, hn, m, _ in pairs if m == "text"}  # 精确匹配的鸿蒙节点

matched = len(exact_f)                          # 精确匹配数
total = max(len(ftexts), len(htexts)) or 1
score = matched / total * 100
```

- 精确匹配 = `method == "text"`（文本完全一致）
- 模糊匹配（`method == "text-fuzzy"`）不计入 matched，但记录在 fuzzy 列表
- 缺失文本（Figma 有但鸿蒙没匹配到）→ `missing_nodes`
- 多余文本（鸿蒙有但 Figma 没匹配到）→ `extra_nodes`

### 12.3 S3 样式合格判定

**S3-A 非文本样式** `dim_non_text_style`：

| 子项 | 容差 | 计算 |
| --- | --- | --- |
| 背景色 | ΔE ≤ 3.0 | CIE76 色差 + alpha 差异惩罚（`de + alpha_diff/255 * 10`） |
| 透明度 | 差值 ≤ 0.05 | `abs(fo - ho)`，Figma 缺省视为 1.0 |
| 圆角 | 差值 ≤ 2 | `abs(fcr - hcr)`，Figma 缺省视为 0 |

- 鸿蒙 Image：**跳过**背景色和圆角合格判断（图片内容决定视觉）
- 完全透明色（alpha=0）：色差视为 0（不可见，RGB 无意义）

**S3-B 文本样式** `dim_text_style`：

| 子项 | 容差 | 计算 |
| --- | --- | --- |
| fontSize | 差值 ≤ 1.0 fp | `abs(h_fs - f_fs * scale_x / density)`（Figma px → 鸿蒙 fp 换算） |
| fontColor | ΔE ≤ 3.0 | CIE76 色差 + alpha 惩罚 |
| fontWeight | 差值 ≤ 100 | `abs(f_fw - h_fw)`（鸿蒙枚举映射为数值） |
| 截断风险 | 压缩比 ≥ 0.95 → 无风险 | `width_ratio = (h_w * f_fs) / (f_w * h_fs * density)` |

**fontSize 换算**：
```python
# Figma fontSize 单位是 px，鸿蒙是 fp(=vp)
# scale_x = 鸿蒙根宽 / Figma 根宽（px→px）
# density = 鸿蒙 px / vp（从 width_vp 反推）
figma_fp = f_fs * scale_x / density   # Figma px → 鸿蒙 fp
diff = abs(h_fs - figma_fp)
ok = diff <= FONT_SIZE_TOL   # 1.0 fp
```

**截断风险等级**：

| 压缩比 | 等级 | 得分 |
| --- | --- | --- |
| ≥ 0.95 | 无风险 | 100 |
| ≥ 0.85 | 低风险 | 70 |
| ≥ 0.70 | 中风险 | 40 |
| < 0.70 | 高风险 | 0 |

- 截断风险 ≥ 70 视为合格
- `width_ratio = (h_w * f_fs) / (f_w * h_fs * density)`：鸿蒙宽度 × Figma 字号 / (Figma 宽度 × 鸿蒙字号 × 密度)

**S3 综合得分**：
```python
if has_non_text and has_text:
    score = non_text_score * 0.2 + text_score * 0.8   # 有文本时文本权重高
elif has_text:
    score = text_score                                # 纯文本配对
else:
    score = non_text_score                            # 纯非文本配对
```

### 12.4 S4 结构与层级合格判定

`dim_structure` 三子项加权：

| 子项 | 权重 | 计算 |
| --- | --- | --- |
| 深度相似度 | 40% | `1 - abs(maxf - maxh) / max(maxf, maxh)` |
| 层级余弦 | 30% | 各层级节点数向量的余弦相似度 |
| 父子保持率 | 30% | 已匹配子节点的父节点是否也匹配 |

**父子保持率**：
```python
pair_set = {(fn.seq, hn.seq) for fn, hn, _, _ in all_pairs}
for fn, hn, method, v in all_pairs:
    if fn.parent_seq is not None and hn.parent_seq is not None:
        checked += 1
        kept = (fn.parent_seq, hn.parent_seq) in pair_set  # 父节点也配对了
        if kept: preserved += 1
parent_pres = preserved / checked
```

### 12.5 S5/S6 合格判定

**S5 类型分布**：五大类占比向量余弦 × 100
- Container / Text / Visual / Interactive / Other
- Visual 子类（Shape/Image/Icon/Blank/Divider）归并为 Visual

**S6 节点数量**：`(1 - abs(nh - nf) / max(nh, nf)) * 100`

### 12.6 评级

```python
def grade(s):
    if s >= 90: return "优秀"
    if s >= 80: return "良好"
    if s >= 70: return "一般"
    return "待改进"
```

### 12.7 视觉覆盖度与角色判定（Step 1.5）

[visual_segmenter.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/visual_segmenter.py) 的 `compute_coverage_batch` + `classify_node_role`：

**覆盖度计算**：
```
1. 截图下采样到 480px 宽（加速计算）
2. 转 RGB → 灰度
3. 对每个 bbox：
   a. 从 bbox 四角采样背景色（中位数）
   b. bbox 内与背景色灰度差异 > 15 的像素比例 = 覆盖度
```

- 背景色不固定阈值，用四角中位数适应白底白字和深底白字
- `BG_DIFF_THRESHOLD = 15`：灰度差异 > 15 视为"有内容"

**角色判定**（类型感知 + 覆盖度）：

| 节点类型 | 覆盖度 | 判定 |
| --- | --- | --- |
| 叶子类型（Text/Image/Shape） | ≥ 0.02 | `visual_leaf` |
| 叶子类型 | < 0.02 | `noise` |
| 交互文本（TextArea/TextInput） | ≥ 0.005 | `visual_leaf`（阈值更低，placeholder 像素稀疏） |
| 容器类型（div/Row/Column） | ≥ 0.15 | `visual_container` |
| 容器类型 | [0.10, 0.25) 且绝对面积 ≥ 300 | `visual_container`（边界兜底） |
| 容器类型 | < 0.10 | `transparent` |

**三路对比共用同一棵压平树**：
- raw 路：全树（含 noise 和 transparent）
- denoised 路：`visual_leaf` + `visual_container`
- leaf 路：`visual_leaf`

---

## 10. 常见问题排查

| 问题 | 可能原因 | 排查方法 |
| --- | --- | --- |
| 对齐失败 (`align_failed: true`) | 文本锚点 < 3 或残差 > 0.05 | 检查两端文本节点数量；查看 `visual/alignment_anchors.png` |
| aspect_err 过大 | 两端截图宽高比不一致 | 确认鸿蒙采集时使用了与参考图相同的视口尺寸 |
| S1 大量不合格 | 坐标系未对齐或组件位置偏差 | 查看诊断模式（original_aligned）数据，区分对齐问题 vs 实现偏差 |
| S2 文本匹配率低 | 文本内容差异或提取失败 | 检查 `metrics.json` 的 `missing` / `extra` 列表 |
| 像素评分与布局评分差异大 | 视觉风格差异（颜色/图片/渐变） | 查看 `visual/diff_heatmap.png` 和 `issue_hints` |

---

## 11. 文件索引

| 文件 | 职责 |
| --- | --- |
| [run_fidelity_eval.py](file:///d:/code/HarmonyAINativeSUITE/scripts/run_fidelity_eval.py) | 入口脚本，编排全流程 |
| [comparator.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/comparator.py) | 对比流程编排（compare + process_pair） |
| [extractor.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/extractor.py) | 节点提取（Figma / 鸿蒙统一格式） |
| [normalizer.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/normalizer.py) | 坐标归一化 + 文本锚点对齐 |
| [graph_matcher.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/graph_matcher.py) | 图匹配（候选构造 + 贪心优化 + 结构正则） |
| [scorer.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/scorer.py) | 六维度评分（S1-S6） |
| [visual_scorer.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/visual_scorer.py) | 像素级视觉评分（SSIM/Edge/MAE/色差） |
| [visual_cleaner.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/visual_cleaner.py) | 视觉锚定压平（覆盖度标注 + 角色判定） |
| [visual_segmenter.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/visual_segmenter.py) | 截图视觉覆盖度计算（bbox 内非背景像素比例） |
| [matcher.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/matcher.py) | IoU 和矩形辅助函数 |
| [utils.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/utils.py) | 共享工具（颜色解析/文本归一化/bounds 解析） |
| [figma_cleaner.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/figma_cleaner.py) | Figma API JSON 清洗 |
| [inspector_simplifier.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/inspector_simplifier.py) | 鸿蒙 Inspector JSON 精简 |
| [harmony_parser.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/harmony_parser.py) | 鸿蒙布局树清洗（删 WindowScene + 区域外） |
| [constants.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/constants.py) | 全局常量（权重/阈值/类型映射） |
| [report_html.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/report_html.py) | HTML 报告生成 |
| [report_md.py](file:///d:/code/HarmonyAINativeSUITE/Platform/backend/services/fidelity/report_md.py) | Markdown 诊断报告生成 |

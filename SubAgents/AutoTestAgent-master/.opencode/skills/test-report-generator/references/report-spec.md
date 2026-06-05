# 用例执行分析报告生成需求

## 1. 数据来源

| 文件 | 路径 | 说明 |
|------|------|------|
| 用例数据 | `tests/testset/{项目名}.json` | 每条含 uuid、case_name、manual_result、auto_result、analysis |
| 执行结果 | `tests/testset/{项目名}_reports.json` | 每条含 uuid、status、duration_seconds、report_dir |
| 任务报告 | `reports/batch_task/` 下按 report_dir 分布 | 含 `.html`（可视化报告）、`.md`、`agent.log`、截图等 |

## 2. 归类方式

### 第一层：按人工/自动化 PASS/FAIL 交叉分组

| 组别 | 标签 | 说明 | 关注度 |
|------|------|------|--------|
| 人工PASS & 自动PASS | `badge-mpap` | 双方一致通过 | 低 |
| 人工PASS & 自动FAIL | `badge-mpaf` | **误报**，最需关注 | **最高** |
| 人工FAIL & 自动FAIL | `badge-mfaf` | 双方一致不通过 | 中 |
| 人工FAIL & 自动PASS | `badge-mfap` | **漏报**，需关注 | 高 |

总览区需展示：一致率、通过率（KPI大数字卡片） + 4组数量+占比（summary-card）。

### 第二层：每组内按根因细分

对 **误报(mP,aF)** 和 **双方不通过(mF,aF)** 再细分：

| 根因大类 | 标签 | 说明 |
|----------|------|------|
| A: Agent执行/判定问题 | `tag-agent` 黄 | Agent死循环/过度判定/技术限制 |
| B: 应用真实Bug | `tag-bug` 红 | 应用本身有bug，预期无法达成 |
| C: 用例设计不合理 | `tag-case` 蓝 | 用例预期描述有语病/不合理 |

每组内再按具体场景聚簇（如 A1-过度判定、A2-操作精度、B1-功能未实现、B2-数据不一致、C1-预期描述模糊、C2-时效性要求过高等）。

## 3. 表格列定义

每个用例必须展示以下列：

| 列名 | 格式要求 |
|------|----------|
| UUID | **完整32位**，monospace字体，12px，nowrap，min-width 280px |
| 用例名 | 原始 case_name |
| 耗时(s) | duration_seconds，超时用红色加粗+class=`timeout` |
| 根因分类 | 用 `tag` 标签（bug/case/agent），可叠加多个标签 |
| 详细原因 | max-width 400px，13px |
| 报告链接 | 📄图标+下划线文字链接，**target="_blank"** 新标签打开 |

表格行垂直居中（vertical-align: middle）。

## 4. 跳转链接规则

### 报告备份

将所有不通过/误报/漏报用例的任务报告目录单独 copy 到集中路径：
```
reports_summary/{项目名}/用例报告备份/{uuid}/
```
从原始 `report_dir` 复制整个目录（含子目录、截图、log等）。

### 链接生成逻辑

对每个 uuid，扫描备份目录找到 `.html` 报告文件：

```python
backup_base = f"reports_summary/{项目名}/用例报告备份/{uuid}/"
htmls = glob(backup_base + "**/*.html", recursive=True)
# 排除 _optimize.html
htmls = [h for h in htmls if not h.endswith("_optimize.html")]

if htmls:
    htmls.sort(key=os.path.getmtime, reverse=True)
    link_path = htmls[0]  # 取最新一个
```

链接使用相对路径（相对于HTML报告文件位置），target="_blank"。

### 链接样式

```html
<a class="report-link" href="..." target="_blank">
  <span class="report-icon">📄</span><span class="report-text">查看报告</span>
</a>
```

- 默认无下划线，悬停时 `.report-text` 显示下划线
- 下划线不包裹图标
- 不变色

## 5. HTML样式规格

### 设计语言

紫色渐变风格，白色大背景，报告容器用阴影与背景隔开。核心配色：
- **主色**：#667eea（紫色）— header渐变起点、h2标题、表头、链接
- **辅色**：#764ba2（深紫）— header渐变终点、装饰线
- **文字色**：#2d3748（深灰）— 正文
- **背景色**：white（白色）— body和容器
- **卡片背景**：#e8f0fe（浅蓝）— summary-card
- **高亮色**：#fce8e6（浅红）— 误报高亮卡片

### 基础样式

```css
body: 
  background: white
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif
  padding: 40px 20px
  color: #2d3748
  line-height: 1.6

.container: 
  max-width: 1400px
  margin: 0 auto
  background: white
  border-radius: 16px
  box-shadow: 0 20px 60px rgba(0,0,0,0.12)
  overflow: hidden

.header: 
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%)
  color: white
  padding: 40px
  text-align: center

h1: font-size: 36px, font-weight: 700, text-shadow: 0 2px 4px rgba(0,0,0,0.2)

h2: 
  color: #667eea
  font-size: 24px, font-weight: 700
  border-bottom: 3px solid #e2e8f0
  &::after: width 60px, height 3px, background linear-gradient(90deg, #667eea, #764ba2)

h3: color #555, font-size 20px, font-weight 600
h4: color #666, font-size 18px, font-weight 600

table: 
  width: 100%, border-collapse: separate, border-spacing: 0
  border-radius: 12px, box-shadow: 0 4px 12px rgba(0,0,0,0.08)
  background: white, overflow: hidden

th: 
  background: #667eea（纯色，无渐变）
  color: white, padding: 14px 16px
  text-transform: uppercase, letter-spacing: 0.5px

td: 
  padding: 14px 16px, border-bottom: 1px solid #e2e8f0
  vertical-align: middle

tr:nth-child(even): background #f7fafc
tr:hover: background #f0f4ff
```

### 组件样式

| 组件 | 样式 |
|------|------|
| `.tag-bug` | background: linear-gradient(135deg, #fce8e6, #f8d7da), color: #c5221f, padding: 6px 12px, border-radius: 6px, box-shadow |
| `.tag-case` | background: linear-gradient(135deg, #e8f0fe, #d2e3fc), color: #1a73e8, padding: 6px 12px, border-radius: 6px, box-shadow |
| `.tag-agent` | background: linear-gradient(135deg, #fef7e0, #feefc3), color: #b06000, padding: 6px 12px, border-radius: 6px, box-shadow |
| `.badge-mpaf` | background: #d93025, color: white, padding: 6px 14px, border-radius: 20px, font-weight: 700 |
| `.badge-mfaf` | background: #667eea, color: white, padding: 6px 14px, border-radius: 20px, font-weight: 700 |
| `.badge-mfap` | background: #137333, color: white, padding: 6px 14px, border-radius: 20px, font-weight: 700 |
| `.badge-mpap` | background: #5f6368, color: white, padding: 6px 14px, border-radius: 20px, font-weight: 700 |
| `.uuid` | monospace 12px, color: #666, white-space: nowrap, min-width: 280px |
| `.duration` | font-weight: 600, color: #2d3748 |
| `.duration.timeout` | color: #d93025, font-weight: 700 |
| `.report-link` | inline-flex, gap: 4px, color: #667eea, font-weight: 500, 13px, nowrap. 默认无下划线，hover时 `.report-text` 显示下划线，不变色 |
| `.note` | background: #fff3cd, border-left: 4px solid #ffc107, padding: 16px 20px, border-radius: 8px |
| `.desc` | font-size: 13px, color: #555, max-width: 400px |

### 总览区样式

```css
.summary-box: 
  background: white, border-radius: 12px, padding: 24px
  box-shadow: 0 4px 12px rgba(0,0,0,0.08)

/* KPI大数字卡片（一致率、通过率） */
.kpi-grid: 
  display: grid, grid-template-columns: repeat(2, 1fr), gap: 20px
  margin: 20px 0 28px

.kpi-card: 
  background: #f8fafc, border-radius: 12px, padding: 28px 24px
  text-align: center, border: 1px solid #e2e8f0

.kpi-number: font-size: 56px, font-weight: 800, line-height: 1
.kpi-label: font-size: 18px, font-weight: 700, color: #1e293b
.kpi-desc: font-size: 13px, color: #94a3b8

/* 分类统计卡片 */
.summary-grid: 
  display: grid, grid-template-columns: repeat(5, 1fr), gap: 20px

.summary-card: 
  background: #e8f0fe, border-radius: 12px, padding: 24px, text-align: center
  hover: translateY(-4px), box-shadow

.summary-card.highlight: background: #fce8e6

.number: font-size: 42px, font-weight: 700, color: #667eea
.summary-card.highlight .number: color: #d93025

.label: font-size: 14px, color: #666, font-weight: 600
.pct: font-size: 13px, color: #999
```

### 优先级样式

| 优先级 | 样式 |
|--------|------|
| P0 | color: #c5221f, background: #fce8e6, padding: 6px 14px, border-radius: 6px, font-weight: 700 |
| P1 | color: #e37400, background: #fef7e0, padding: 6px 14px, border-radius: 6px, font-weight: 700 |
| P2 | color: #1a73e8, background: #e8f0fe, padding: 6px 14px, border-radius: 6px, font-weight: 700 |
| P3 | color: #666, background: #f1f3f4, padding: 6px 14px, border-radius: 6px, font-weight: 700 |

### section容器

```css
.section: 
  background: white, border-radius: 12px, padding: 24px
  box-shadow: 0 4px 12px rgba(0,0,0,0.08), margin-bottom: 24px

.recommendation: 
  background: #e8f5e9, border-radius: 12px
  th: background #2e7d32
```

### 响应式设计

```css
@media (max-width: 1200px):
  .summary-grid: grid-template-columns: repeat(3, 1fr)

@media (max-width: 768px):
  .summary-grid: grid-template-columns: repeat(2, 1fr)
  .content: padding: 20px
```

## 6. HTML结构大纲

```
<div class="container">
  <div class="header">
    <h1> {项目名} 用例执行分析报告 </h1>
    <div class="subtitle"> 描述文字 </div>
  </div>

  <div class="content">
    <!-- 总览 -->
    <div class="summary-box">
      <h2>总览</h2>
      <div class="kpi-grid"> 一致率 + 通过率（大数字卡片）</div>
      <div class="summary-grid"> 5个summary-card（总数/双方通过/误报/双方不通过/漏报）</div>
    </div>

    <!-- 误报 section -->
    <div class="section">
      <h2> 一、人工通过 & 自动不通过 — 误报(N个) <badge-mpaf>
      <table> UUID|用例名|耗时|根因|详细原因|报告链接 </table>
      <h3> 误报细分 </h3>
      <table> 子类|数量|根因|改进方向 </table>
    </div>

    <!-- 双方不通过 section -->
    <div class="section">
      <h2> 二、人工不通过 & 自动不通过 — 双方不通过(N个) <badge-mfaf>
      <h3> A类：Agent执行/判定问题(N个)</h3>
      <h4> A1 — ... (N个)</h4>
      <table> ... </table>
      <h3> B类：应用真实Bug(N个)</h3>
      <h4> B1 — ... (N个)</h4>
      <table> ... </table>
      <h3> C类：用例设计不合理(N个)</h3>
      <h4> C1 — ... (N个)</h4>
      <table> ... </table>
    </div>

    <!-- 漏报 section -->
    <div class="section">
      <h2> 三、人工不通过 & 自动通过 — 漏报(N个) <badge-mfap>
    </div>

    <!-- 汇总表 -->
    <div class="section">
      <h2> 四、汇总表 </h2>
      <table> 大类|子类|数量|改进方向 </table>
    </div>

    <!-- 优先改进建议 -->
    <div class="section">
      <h2> 五、优先改进建议 </h2>
      <table class="recommendation"> 优先级|问题|影响范围|建议措施 </table>
    </div>
  </div>
</div>
```

## 7. 输出文件

| 文件 | 路径 | 说明 |
|------|------|------|
| HTML报告 | `reports_summary/{项目名}/用例执行分析报告.html` | 完整可视化报告 |
| 报告备份 | `reports_summary/{项目名}/用例报告备份/{uuid}/` | 每个相关用例的任务报告副本 |

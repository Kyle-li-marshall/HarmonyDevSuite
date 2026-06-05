---
name: test-report-generator
description: |
  生成测试用例执行分析报告。当用户需要分析测试执行结果、生成FAIL聚类分析报告、查看用例通过率/一致率、分析误报/漏报原因时使用此skill。
  
  触发场景：
  - "生成测试报告"
  - "分析执行结果"
  - "查看FAIL用例"
  - "生成聚类分析报告"
  - "分析通过率"
  - "查看误报/漏报"
  - "生成用例执行分析"
  - 提到测试集JSON文件路径和执行结果JSON文件路径
---

# 测试用例执行分析报告生成器

## 概述

本skill用于分析测试用例的执行结果，生成可视化的HTML分析报告。核心功能：

1. **数据读取**：从测试集JSON和执行结果JSON中提取数据
2. **交叉分类**：按人工/自动化 PASS/FAIL 进行四象限分类
3. **根因分析**：对FAIL用例进行根因细分（应用Bug/用例问题/Agent问题）
4. **报告备份**：将FAIL用例的执行报告复制到集中备份目录
5. **HTML生成**：生成美观的可视化报告，包含KPI卡片、分类统计、详细表格

## 脚本工具

本skill提供两个Python脚本，**必须使用脚本完成精确计算，禁止LLM自行计数或分类统计**。

### 脚本列表

| 脚本 | 路径 | 用途 |
|------|------|------|
| 交叉分类统计 | `scripts/classify-cases.py` | 读取测试集和执行结果，输出四象限分类、一致率、通过率、每条用例的详细分类 |
| 报告备份 | `scripts/backup-reports.py` | 将所有非"双方通过"用例的执行报告复制到备份目录，输出报告链接映射 |

### 脚本用法

**交叉分类统计**：
```bash
python .opencode/skills/test-report-generator/scripts/classify-cases.py --project "{项目名}" --limit {N}
python .opencode/skills/test-report-generator/scripts/classify-cases.py --project "{项目名}" --limit {N} --format json
python .opencode/skills/test-report-generator/scripts/classify-cases.py --project "{项目名}" --limit {N} --format csv
```

**报告备份**：
```bash
python .opencode/skills/test-report-generator/scripts/backup-reports.py --project "{项目名}" --limit {N}
```

**报告链接优先级**：优先使用 `_optimize.html` 文件，如不存在则使用普通 `.html` 文件。

### 强制规则

> **绝对禁止**：LLM自行对用例进行计数、分类统计、计算一致率/通过率。
> **必须执行**：先运行 `classify-cases.py` 脚本获取精确统计数据，再基于脚本输出结果进行根因分析和HTML报告生成。
> **必须执行**：先运行 `backup-reports.py` 脚本完成报告备份和链接映射，再在HTML中使用脚本输出的链接路径。

## 工作流程

### 第一步：确认输入文件

需要两个JSON文件：

1. **测试集文件**：`tests/testset/{项目名}.json`
   - 每条记录包含：`uuid`, `case_name`, `manual_result`, `auto_result`, `analysis`
   - `manual_result` 和 `auto_result` 的值为 "PASS" 或 "FAIL"

2. **执行结果文件**：`tests/testset/{项目名}_reports.json`
   - 每条记录包含：`uuid`, `status`, `duration_seconds`, `report_dir`
   - `report_dir` 指向 `reports/batch_task/` 下的具体报告目录

**询问用户**：
- 项目名是什么？
- 分析全部用例还是前N条？
- 是否有特定的用例范围需要筛选？

### 第二步：运行分类脚本（强制）

**必须运行脚本，禁止LLM自行计数。**

```bash
python .opencode/skills/test-report-generator/scripts/classify-cases.py --project "{项目名}" --limit {N}
```

脚本输出包含：
- 四象限分类统计（总数、双方通过、误报、双方不通过、漏报及各自占比）
- 一致率和通过率
- 每条用例的详细分类（uuid前8位、用例名、manual/auto结果、分类标签、耗时）

**直接使用脚本输出的统计数字**填入HTML报告的总览区和各section标题。

四象限分类定义：

| 组别 | 条件 | 标签 | 关注度 |
|------|------|------|--------|
| 双方通过 | manual=PASS & auto=PASS | `badge-mpap` | 低 |
| 误报 | manual=PASS & auto=FAIL | `badge-mpaf` | **最高** |
| 双方不通过 | manual=FAIL & auto=FAIL | `badge-mfaf` | 中 |
| 漏报 | manual=FAIL & auto=PASS | `badge-mfap` | 高 |

### 第三步：根因分析

对 **误报** 和 **双方不通过** 的用例进行根因细分：

| 根因大类 | 标签 | 说明 |
|----------|------|------|
| A: 用例设计不合理 | `tag-case` | 用例预期描述有语病/不合理 |
| B: 应用真实Bug | `tag-bug` | 应用本身有bug，预期无法达成 |
| C: Agent执行/判定问题 | `tag-agent` | Agent死循环/过度判定/技术限制 |

**分析方法**：
1. 读取用例的 `analysis` 字段（如果有）
2. 读取执行报告中的 `agent.log`，分析失败原因
3. 根据以下规则分类：
   - 提到"应用bug"、"功能异常"、"数据不一致" → B类
   - 提到"用例描述"、"预期不合理"、"语病" → A类
   - 提到"超时"、"死循环"、"Agent误判"、"技术限制" → C类
   - 可能同时属于多个类别

**细分聚类**：
- 在每个大类下，按具体场景进一步聚类（如 A1-预期描述模糊、B1-功能未实现、B2-数据不一致、C1-超时、C2-死循环等）
- 为每个子类命名并统计数量

### 第四步：运行备份脚本（强制）

**必须运行脚本，禁止LLM手动逐个复制目录。**

```bash
python .opencode/skills/test-report-generator/scripts/backup-reports.py --project "{项目名}" --limit {N}
```

脚本自动完成：
1. 将所有 **误报、双方不通过、漏报** 用例的执行报告复制到 `reports_summary/{项目名}/用例报告备份/{uuid}/`
2. 扫描每个备份目录中的 `.html` 文件（排除 `_optimize.html`），取最新一个
3. 输出 `uuid|相对路径` 格式的链接映射

**直接使用脚本输出的链接路径**填入HTML报告的报告链接列。

### 第五步：生成HTML报告

按照 `references/report-spec.md` 中的规格生成HTML报告。

**报告结构**：

```
<div class="container">
  <div class="header">
    <h1>{项目名} 用例执行分析报告</h1>
  </div>

  <div class="content">
    <!-- 总览 -->
    <div class="summary-box">
      <h2>📊 总览</h2>
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-number">{一致率}%</div>
          <div class="kpi-label">一致率</div>
          <div class="kpi-desc">(双方通过 + 双方不通过) / 总数 = {一致数}/{总数}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-number">{通过率}%</div>
          <div class="kpi-label">通过率</div>
          <div class="kpi-desc">双方通过 / 总数 = {通过数}/{总数}</div>
        </div>
      </div>
      <div class="summary-grid">
        <!-- 5个summary-card：总数/双方通过/误报/双方不通过/漏报 -->
      </div>
    </div>

    <!-- 误报 section -->
    <div class="section">
      <h2>⚠️ 一、人工通过 & 自动不通过 — 误报({N}个)</h2>
      <table>UUID|用例名|耗时|根因|详细原因|报告链接</table>
      <h3>误报细分</h3>
      <table>子类|数量|根因|改进方向</table>
    </div>

    <!-- 双方不通过 section -->
    <div class="section">
      <h2>❌ 二、人工不通过 & 自动不通过 — 双方不通过({N}个)</h2>
      <h3>A类：用例设计不合理({N}个)</h3>
      <h4>A1 — ... ({N}个)</h4>
      <table>...</table>
      <h3>B类：应用真实Bug({N}个)</h3>
      <h4>B1 — ... ({N}个)</h4>
      <table>...</table>
      <h3>C类：Agent执行/判定问题({N}个)</h3>
      <h4>C1 — ... ({N}个)</h4>
      <table>...</table>
    </div>

    <!-- 漏报 section -->
    <div class="section">
      <h2>🔍 三、人工不通过 & 自动通过 — 漏报({N}个)</h2>
      <table>...</table>
    </div>

    <!-- 汇总表 -->
    <div class="section">
      <h2>📋 四、汇总表</h2>
      <table>大类|子类|数量|改进方向</table>
    </div>

    <!-- 优先改进建议 -->
    <div class="section">
      <h2>💡 五、优先改进建议</h2>
      <table class="recommendation">优先级|问题|影响范围|建议措施</table>
    </div>
  </div>
</div>
```

**样式规格**：详见 `references/report-spec.md`

**关键样式要点**：
- 紫色渐变header：`linear-gradient(135deg, #667eea 0%, #764ba2 100%)`
- 表头纯色：`#667eea`（无渐变）
- KPI大数字：56px，800字重
- 报告链接：📄图标 + 下划线文字，悬停显示下划线
- UUID列：nowrap，min-width 280px
- 表格行垂直居中

**输出文件**（在聊天回复中以 markdown 链接格式输出，确保用户可直接点击跳转）：
```
reports_summary/{项目名}/用例执行分析报告.html
```

## 参考文件

- `references/report-spec.md`：完整的HTML样式规格和组件定义
- `scripts/classify-cases.py`：四象限交叉分类统计脚本
- `scripts/backup-reports.py`：执行报告备份及链接映射脚本

## 注意事项

1. **脚本优先**：分类统计和报告备份必须使用脚本完成，禁止LLM自行计数或手动复制目录
2. **数据一致性**：确保 `manual_result` 和 `auto_result` 字段存在且有效
3. **报告路径**：`report_dir` 可能指向不同时间戳的目录，需要正确解析
4. **根因分析**：优先使用 `analysis` 字段，如果没有则分析 `agent.log`
5. **样式一致性**：严格按照 `report-spec.md` 中的样式规格生成HTML
6. **链接有效性**：生成的报告链接必须可点击，使用相对路径
7. **汇总表排序**：按 A(Agent问题) → B(应用Bug) → C(用例设计) 的顺序排列
8. **禁止重复**：同一用例不得在汇总表中出现多次，每个用例只归入其主要根因大类

## 示例

**输入**：
```
项目名：{项目名}
测试集：tests/testset/{项目名}.json
执行结果：tests/testset/{项目名}_reports.json
范围：全部用例或前N条
```

**输出**：在聊天回复中输出报告的绝对路径。

**报告内容**：
- 总览：一致率、通过率（KPI大数字卡片）
- 四象限分类统计（双方通过/误报/双方不通过/漏报）
- 误报用例详细表格及根因细分
- 双方不通过用例详细表格及根因细分（B类/A类/C类）
- 漏报用例详细表格
- 汇总表和优先改进建议

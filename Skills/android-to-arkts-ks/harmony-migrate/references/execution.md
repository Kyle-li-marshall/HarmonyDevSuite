# 执行、验证与交付

## 阶段 I/O 契约

**核心原则**：每个阶段启动前必须 Read 本阶段的输入文件列表，阶段结束后必须将产出写入本阶段的输出文件列表。上下文窗口只是工作区，文件才是持久化载体。禁止隐式依赖"上阶段产出还在窗口中"。

### 稳定输入（所有阶段共享，S00 一次加载，窗口内始终保留）

| 文件 | 加载时机 |
|------|---------|
| project-profile.yaml | S00 |
| architecture-cognition.md | S00 |
| task-info.md | S00 |

### 各阶段 I/O 定义

| 阶段 | 启动前必读输入 | 产出输出 |
|------|---------------|---------|
| S00 输入就绪 | 无（首次进入） | progress.md |
| S01 C1 需求确认 | task-info.md | resource-map.yaml, progress.md(S01更新) |
| S02 /platform-migration-reference | project-profile.yaml, task-info.md, architecture-cognition.md | reference/全套(architecture.md, constraints.md, view_tree.json, android.md, harmony.md, gap-analysis.md, quality-checklist.md, README.md) |
| S03 C2 参考信息质量验收 | quality-checklist.md | progress.md(S03更新) |
| S04 方案设计 | **architecture.md, constraints.md, view_tree.json, gap-analysis.md, harmony.md, resource-map.yaml, capability-mapping.md** | 技术方案.md(含Q1-Q6+锚点+V1-V8) |
| S05 C3 方案验收 | 技术方案.md | progress.md(S05更新) |
| S06 C4 骨架→完善 | 技术方案.md(Q5项) | 技术方案.md(版本递增,如修订) |
| S07 C5 拆分计划+锚点 | 技术方案.md(Q1-Q6), view_tree.json | 技术方案.md(锚点附录完善版), progress.md(S07更新) |
| S08 加载/arkui-codegen-plus | arkui-codegen-plus references | 无持久化(加载到窗口) |
| S09 Phase1 UI骨架 | **view_tree.json, ui-mapping.md, 技术方案.md(Q2)** | .ets骨架文件, progress.md(S09更新) |
| S10 Phase1→2过渡 | .ets骨架文件清单, 源端代码 | 源端方法对照表, progress.md(S10更新) |
| S11 Phase2 逻辑补全 | **技术方案.md(锚点附录), resource-map.yaml, capability-mapping.md, architecture.md锚点片段, 源码锚点片段** | .ets完整文件, 变更摘要+偏离记录, progress.md(S11更新) |
| S12 /arkts-code-check | .ets文件 | review_report.md |
| S13 /harmony-build+fix | .ets文件, project-profile.yaml(build_defaults) | build logs, .ets修复文件(如有) |
| S14 L2 方案符合性复核 | **技术方案.md(Q1-Q6), 变更摘要+偏离记录** | progress.md(S14更新) |
| S15 L3 人工验证 | .ets文件 | 无(人工操作) |
| S16 E1-E6执行验收 | 变更摘要+偏离记录, build logs, 技术方案.md | progress.md(S16更新) |
| S17 C6 验证补充 | progress.md | progress.md(S17更新) |
| S18 C7 交付确认 | **技术方案.md, resource-map.yaml, 源端方法对照表, 变更摘要+偏离记录汇总, review_report.md, build logs** | 交付报告.md, progress.md(S18更新) |

### 前置加载规则

每个阶段启动前必须执行以下步骤：

1. 读取 progress.md，定位当前阶段
2. 从上方 I/O 表获取本阶段的"启动前必读输入"列表
3. 评估窗口占用率：若加载后将超过 70%，先执行压缩再加载
4. 按顺序逐个 Read 输入文件（**禁止跳过、禁止整文件加载仅锚点指定的文件**）
5. 加载完成后确认：所有输入文件是否已实际 Read 并标注 `[已加载 <文件名>]`
6. 确认完成后开始本阶段执行

**加载顺序**：约束先于现状，现状先于需求。具体排序：constraints.md → harmony.md → gap-analysis.md → architecture.md → view_tree.json → resource-map.yaml → 技术方案.md。

**窗口预算**：单次前置加载总量控制在 < 15% 窗口。超过时优先加载约束类文件，现状类文件按 §段落 精确加载。

**违反即 P0**：跳过前置加载直接执行视为 P0 阻断。

## 生码执行

### 输入

生码的上下文必须包含：
- **已确认的技术方案**：核心依据，尤其是 Q1/Q2/Q3
- **view_tree.json**（D8 产出，android-migration 场景）：UI 骨架的结构化输入
- **相关代码现状**：方案中明确提到的待修改文件
- **约束条件**：方案阶段已加载的硬约束和软约束
- **不确定项状态**：Q5 中未确认项涉及的区域不得生码，先标记跳过

### 两阶段生码（android-migration 场景）

生码拆为两个阶段。整个模块的 UI 骨架一次性生成，用户确认后逐模块补逻辑。

#### Phase 1：UI 骨架生成（整个模块）

输入：view_tree.json + 方案 Q2 UI 描述 + `references/ui-mapping.md`

1. 从 view_tree.json 读取完整视图树
2. 按 `ui-mapping.md` 映射表将 Android View → ArkTS 组件
3. 为每个页面/组件生成独立的 .ets 文件：
   - 组件嵌套结构 + 布局属性 + 外观样式
   - mock 数据填充（硬编码字面量，不连真实数据）
   - 顶层组件加 `@Preview` 装饰器
   - 事件处理器留空（`onClick(() => { /* TODO */ })`）
   - 不导入业务模块（ViewModel/API/Router）
4. `/harmony-build` 编译（确保所有文件可编译通过）
5. 输出可 Preview 文件清单：

```
【UI 骨架已生成，请在 DevEco Studio 中 Preview 以下文件】
| # | 文件 | 对应 Android 源文件 | 区域说明 |
|---|------|-------------------|---------|
| 1 | XxxPage.ets | XxxActivity.kt | 主页面 |
| 2 | XxxHeaderComponent.ets | XxxHeaderView.kt | 头部区域 |
| 3 | XxxListItemComponent.ets | XxxItemViewHolder.kt | 列表项 |
...
用户可逐个文件 Preview，确认或描述调整。
```

**UI 确认检查点**（非正式门控）：
- 用户逐个文件 Preview，可分批反馈调整
- 调整 → AI 修改 → 重新编译 → 再次确认
- 同一文件 UI 调整 > 3 次 → P1 警告，建议检查 view_tree.json 准确性
- 所有文件确认 → **必须进入 Phase 1→2 过渡确认**

#### Phase 1→2 过渡确认（强制）

Phase 1 完成后（UI 骨架编译通过 + 用户确认 UI），**禁止直接进入下一个模块**。必须执行以下步骤：

1. **输出「源端方法对照表」**：

```
模块 X 源端方法对照表：
| 源端方法 | 行数 | 类型（UI/数据/网络/DB/导航） | Phase 2 计划 |
|---------|---:|------|------|
| startLocation() | 18 | 定位 | 待实现 |
| showCityWindow() | 15 | UI | Phase 1 已完成 |
| addCommonlyUsedCity() | 30 | DB | 待实现 |
| fetchWeatherData() | 45 | 网络 | 待实现 |
```

2. **用户逐项确认**每个"待实现"方法的处理计划：
   - 现在补（Phase 2 实现）
   - 后续补（标记为遗留项，C7 交付时说明）
   - 不补（明确说明原因）

3. 用户确认后进入 Phase 2

#### Phase 2：逻辑补全（逐模块）

输入：已确认的 UI 骨架 + 方案 Q1-Q6 + 生码锚点表 + 源端方法对照表

**每个模块开始前强制执行前置加载**：

1. 从方案的「生码锚点」表获取本模块的参考文件锚点列表和源码锚点列表
2. 按参考文件锚点逐个 Read 对应参考文件片段（锚点指定的段落/条目，不是整文件）
3. 按源码锚点 Read 实际源码文件片段（锚点指定的文件:行号范围，不是整文件），获取一手代码细节
4. Read `resource-map.yaml` 中本模块涉及的资源条目（取 hm_ref）
5. 以上信息加载完成后再开始生码

**禁止**：仅凭窗口内方案摘要生码；加载整份参考文件或整份源码文件；跳过前置加载直接生码（视为 P0）

模块完成后：本模块加载的参考片段压缩为摘要，释放窗口空间供下一个模块加载。

逐模块执行：
1. 前置加载（Read 锚点 + resource-map）
2. 移除 `@Preview` 装饰器和 mock 数据
3. 添加 `@State`/`@Prop`/`@Link` 状态管理
4. 添加事件处理（onClick/onChange/onSubmit）
5. 接入数据绑定（ViewModel/API 调用）
6. 添加导航/路由逻辑
7. 执行资源迁移（R.string → $r，查 resource-map.yaml 取 hm_ref）

产出：完整的 .ets 文件（UI + 逻辑）

每个模块 Phase 2 完成后 → 输出变更摘要 → `/arkts-code-check` → `/harmony-build` → 压缩本模块参考片段 → 下一个模块。

**定期全量编译**：每 3 个模块的 Phase 2 完成后，必须执行一次 `/harmony-build`（assembleHap 完整编译），确保整体工程可用。全量编译失败时，优先修复编译错误再继续后续模块。

#### 非 android-migration 场景

pure-harmony / skip_ui_analysis 场景：跳过 Phase 1，直接一步生码（当前流程不变）。

### Phase 1 规则

- 加载 `references/ui-mapping.md` 作为组件映射依据
- 顶层组件加 `@Preview`，所有数据用 mock 字面量
- 事件处理器留空（`onClick(() => { /* TODO */ })`）
- 不导入业务模块（ViewModel/API/Router）
- 样式属性从 view_tree.json 的 `appearance` 字段提取
- 资源迁移在 Phase 2 执行，Phase 1 中字符串/色值可用字面量

### Phase 2 规则

- 移除 `@Preview` 和 mock 数据
- 替换为真实数据绑定和事件处理
- 导入业务模块
- 执行资源迁移规范（见下方）
- **引用图片/图标资源时必须读取 `.harmony_migrate/<模块名>/resource-map.yaml`，按 role 取 hm_ref**，禁止凭文件名猜测用途

### 限制

- 生码是方案的忠实执行，不应自行"优化"设计决策；发现更好做法应回退方案修订
- 变更范围锁定：只改方案中明确的范围，范围外改动即使"顺手能改"也不做
- 增量生码：Phase 2 按模块逐步补逻辑，每完成一个模块进入编译检查后再继续（C5 确认拆分计划）
- 保持代码风格一致性

### 资源依赖分析（C1 需求确认时执行）

每个模块 C1 需求确认时，扫描源端代码中的资源引用，输出**resource-map.yaml**（结构化映射表）。

#### 扫描步骤

1. 用 Glob 扫描 Android 项目 `res/` 目录下的所有资源文件，按类型分类
2. 用 Grep 搜索所有 layout XML 中的 `@drawable/`/`@mipmap/` 引用，提取 XML 属性（background/src/icon/navigationIcon）和容器类型
3. 用 Grep 搜索 Java/Kotlin 代码中的 `R.mipmap.`/`R.drawable.`/`R.string.`/`R.color.` 引用，识别调用模式（IconUtils映射、动态设置、菜单图标等）
4. 获取图片资源尺寸（从 Read 图片元数据或目录密度推断）
5. 按角色推断规则（引用上下文 > 文件尺寸 > 目录位置 > 命名模式）为每个资源分配 role
6. 对 shape/selector XML 提取等效 ArkUI 样式属性
7. 检查文件名合法性（HM 要求 `[a-zA-Z0-9_]`）
8. 生成 resource-map.yaml + excluded 列表

#### 产出文件

**resource-map.yaml**（唯一资源映射源）：
- 位置：`$HARMONY_REPO/.harmony_migrate/<模块名>/resource-map.yaml`
- 格式：YAML，每个资源含 android_path / dimensions / role / hm_ref / hm_path / referenced_in / mapping_key / note
- 模板见 `references/resource-map-sample.yaml`
- YAML 格式同时供机器消费和人工审阅，不再额外生成表格摘要

resource-map.yaml 在 C3 方案验收时作为强制输出项之一，在 C7 交付确认时检查所有可迁移资源的 hm_ref 是否已实际使用。

### 资源迁移规范

Android 模块中引用的资源文件（`R.string.*`、`R.color.*`、`R.drawable.*`、`R.mipmap.*`），迁移到鸿蒙后**必须同步创建为鸿蒙资源文件**，禁止将资源值硬编码为 ArkTS 字符串字面量或色值常量。

**资源引用必须查 resource-map.yaml**：引用任何图片/图标资源时，必须从 `.harmony_migrate/<模块名>/resource-map.yaml` 中按 role 查找 hm_ref，禁止凭文件名猜测用途。详见下方"资源引用防坑规则"。

**字符串**：
1. 从 Android 的 `res/values/strings.xml` 提取 `<string name="xxx">值</string>` 条目
2. 写入鸿蒙 `entry/src/main/resources/base/element/string.json`，格式为 `{ "name": "xxx", "value": "值" }`
3. 代码中通过 `$r('app.string.xxx')` 引用；`@State` 变量和函数参数因 ArkTS 类型约束（Resource 不可赋值给 string）可保留字面量

**颜色**：
1. 从 Android 的 `res/values/colors.xml` 提取色值
2. 写入 `entry/src/main/resources/base/element/color.json`（亮色）和 `.../dark/element/color.json`（暗色）
3. 代码中通过 `$r('app.color.xxx')` 引用；`.fontColor()` 和 `.backgroundColor()` 可直接接受 Resource 类型

**图片/图标**：
1. 从 resource-map.yaml 按 role 查找目标资源的 hm_ref（如 `$r('app.media.bg')`）
2. 背景图 → 查 role=background/page_background，Image + objectFit=Cover 铺满
3. UI图标 → 查 role=ui_icon/detail_icon，Image 固定尺寸，不做背景
4. 天气图标 → 查 role=weather_icon，取 hm_ref + mapping_key 按状态码映射
5. Logo → 查 role=logo，Image 居中展示
6. PNG/JPG → 复制到 `entry/src/main/resources/base/media/`，通过 `$r('app.media.xxx')` 引用
7. XML Vector Drawable → 转为 SVG 或 PNG 后放入 media/ 目录
8. 鸿蒙原生媒体图标（如返回箭头、菜单）优先使用系统资源，不自行导入

**Shape/Selector XML**（不迁移文件，用 ArkUI 样式替代）：
1. 从 resource-map.yaml 的 hm_equivalent 字段取等效 ArkUI 样式属性
2. shape → borderRadius + backgroundColor / gradient
3. selector → stateStyles({ pressed: { ... }, normal: { ... } })

**excluded 资源**（文件名不合规或无引用）：
1. 不引用 excluded 列表中的资源
2. 在代码中标注为遗留项，C7 交付时说明处理方式

**执行时机**：每个模块生码完成后、首次编译前执行。跳过此步骤的产出视为未完成。

#### 资源引用防坑规则

Phase 2 生码时，引用资源必须遵守以下规则（违反视为 P1 警告，累计 3 个升级 P0）：

1. **背景图必须从 resource-map.yaml role=background/page_background 中取 hm_ref**，禁止用 icon_bg 等小图标做背景
2. **UI图标必须从 resource-map.yaml role=ui_icon/detail_icon 中取 hm_ref**，禁止凭文件名猜测用途
3. **天气图标必须从 resource-map.yaml role=weather_icon 中取 hm_ref + mapping_key**，禁止硬编码图标映射
4. **Shape XML 不迁移，用 resource-map.yaml 中的 hm_equivalent 替代**，禁止手动转换而不查映射表
5. **Selector XML 不迁移，用 resource-map.yaml 中的 hm_equivalent (stateStyles) 替代**
6. **excluded 资源不引用**，标注为遗留项并在 C7 说明

**resource-map.yaml 不存在时**：按现有资源迁移规范执行（手动推断用途），每个资源引用标注 `[推断]` + 推断依据。C3 验收时检查标注密度，大量 `[推断]` 建议补充 resource-map.yaml。

### 输出

每轮生码产出必须包含：
- 变更清单：修改了哪些文件、哪些函数/方法
- 与方案的对应关系：每处变更对应方案中的哪个设计决策
- 偏离记录：与方案不一致的地方及原因
- 遗留项：未完成部分 + 原因 + 下一步计划

### 遇到问题时

低级错误就地修复；设计问题回退方案层；范围外问题扩展方案；无法判断时问用户。具体：

- 方案描述有歧义 → 回退方案，要求澄清
- 方案与实际代码结构不符 → 回退方案，报告不符点
- 方案未覆盖的边界 → 简单且不影响整体则就地处理并标注，复杂则回退方案
- 依赖问题 → 范围内调序处理，范围外回退方案扩展

### 生码后流转

Phase 2 每模块完成 → 输出变更摘要 → `/arkts-code-check` 静态检查（Critical 先修复）→ `/harmony-build` 编译检查（无需用户确认）→ 所有模块完成后在 C7 统一确认。

---

## 编译检查

调用 `/harmony-build` 执行编译。编译失败时按根因分类处理：

- **低级错误**（语法/拼写/导入）：就地修复，重编译
- **设计层面**（类型不匹配/接口不兼容）：生码偏离则修正代码，方案问题则回退方案
- **依赖问题**：方案已预见则按策略处理，未预见则评估影响后决定就地修复或回退
- **跨模块/跨端错误**：回退方案重新评估

代码错误自动链式调用 `/harmony-fix`，按文件聚合修复，循环至无进展则上报。

**仅构建错误**（环境/SDK/配置问题，非代码语法/类型/逻辑错误）不归 `/harmony-fix` 处理，须 P0 通知人工排查。

编译通过只是最低门槛，不等于正确。

---

## 验证

| 层次 | 验证内容 | 执行方式 | 失败行为 |
|------|---------|---------|---------|
| L2 方案符合性复核 | 生码是否忠实于方案 | AI 对照 Q1-Q6 逐项检查 | 偏离代码层→回退生码；偏离方案层→回退方案 |
| L3 功能与回归验证 | 功能正确性、验收条件、回归影响 | 人工验证 | 根因分析 → 回退到对应层级 |

验证失败时先做根因分析，判断问题根因在生码层/方案层/需求层，按回退机制执行。**回退层级要准确——根因在方案层时，在代码层打补丁是治标不治本。**

---

## 回退机制

**原则**：
- **最小回退**：只回退到问题根因所在的环节
- **携带信息回退**：必须携带"为什么回退"和"发现了什么新信息"
- **回退次数感知**：同一环节被回退 > 2 次，升级到更上游环节；方案层回退 > 2 次触发 P0
- **回退不是失败**：回退是正常的质量保障机制

**回退路径**：参考信息层 ← 需求层 ← 方案层 ← 生码层 ← 编译层 ← 验证层。问题发生时沿路径回退到根因层，修复后从该层重新向前推进。

**计数规则**：每个环节独立计数，该环节成功通过后清零。升级至 P0 后建议用户介入。

---

## 交付确认

### 交付物

| 交付物 | 内容 |
|--------|------|
| 技术方案终版 | 通过验收的方案 Markdown 文件（位于 `.harmony_migrate/<模块名>/`） |
| 代码变更清单 | 所有轮次变更文件、函数/方法汇总 |
| 偏离记录汇总 | 与方案不一致的偏离项及理由 |
| 编译检查报告 | 各轮编译状态、修复记录 |
| 验证报告 | 验收条件达成状态、方案符合性复核结果 |
| 执行验收结果 | E1-E6 各维度自检结果（达标/不达标） |
| 遗留项清单 | 未解决问题，含影响评估和后续建议 |

### 交付流程

1. 按 E1-E6 执行验收自检（未完成前不得启动交付确认）
2. **完整性检查**（C7 强制输出）：
   - **资源完整性**：C1 阶段的资源依赖清单中，所有"待迁移"项是否已完成。未完成的必须列入遗留项清单
   - **逻辑完整性**：Phase 2 源端方法对照表中，所有"待实现"项是否已处理（实现/标记为遗留）。未处理的必须列入遗留项清单
   - **编译完整性**：是否执行过至少一次 assembleHap 完整编译且通过
3. AI 汇总呈现全部交付物 + 自检结果 + 完整性检查结果 + 风险/遗留项摘要
4. **C7** 用户确认：确认交付 / 有条件交付（标注后续跟进）/ 拒绝交付（回退对应环节）
5. 输出交付报告 Markdown 文件到 `.harmony_migrate/<模块名>/`，命名 `交付报告_<需求简称>_<日期>.md`

交付后发现的问题：已标注遗留项按约定处理；新问题作为新需求启动新流程。

---

## Skill 调度补充

### Skill 不改变流程，流程调度 Skill

Skill 是流程中特定环节的执行手段，不是独立决策主体。调用结果必须回到流程中消化——每次调用后 AI 须判断结果再决定下一步。

### Skill 异常处理

| 异常 | 处理 |
|------|------|
| Skill 不可用 | 直接触发替代方案或 P0 |
| 调用超时 | 重试 1 次，仍失败 P0 |
| 返回结果异常 | 不当正常输入消化，触发替代方案 |

替代方案：优先用户手动提供 → AI 自主处理并标注折损 → 跳过并标注风险项 → P0 用户介入。

### 新 Skill 接入

在 SKILL.md 调度表中补充行即可。接入后此前降级产出不强制全量返工。

---

## 进度追踪

`.harmony_migrate/<模块名>/progress.md` 由 AI 自动维护，确保流程严格串行执行。

### 更新时机

| 事件 | 操作 |
|------|------|
| C1 确认后 | 创建 progress.md，S00 标 ✅，S01 标 ▶ |
| 每步完成 | 当前步骤标 ✅，下一步标 ▶，更新产出和备注 |
| 门控确认 | 备注列记录用户确认结果（通过/补充/修改） |
| 回退发生 | 目标步骤标 ↩，后续步骤标 ⬜，回退记录表追加行 |
| 会话恢复 | 读取 progress.md，从当前 ▶ 或第一个 ⬜ 步骤继续 |
| C7 完成 | 所有步骤标 ✅ |

### Phase 2 模块级追踪

Phase 2 涉及多模块逐步生码，在备注列记录模块进度：

```
| S11 | Phase 2 逻辑补全 | ▶ | | 模块 2/5 进行中 |
```

每个模块的内部循环（生码→check→build→fix）在 S11-S13 之间迭代，不需要单独拆行。模块级别的详细跟踪由「源端方法对照表」和「变更清单」覆盖。

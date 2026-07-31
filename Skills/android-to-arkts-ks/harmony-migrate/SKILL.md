---
name: harmony-migrate
description: >
  Android → HarmonyOS 迁移总控 Skill。
  覆盖需求确认、参考信息召回、方案设计、代码生成、编译验证、交付全链路。
  当用户请求"迁移 Android 功能到鸿蒙""完整迁移到鸿蒙""鸿蒙迁移方案""迁移整个工程"时触发。
  输出：技术方案 + 代码变更 + 编译验证报告 + 交付报告。
---

# harmony-migrate

Android → HarmonyOS 迁移流程编排器。负责场景判断、方案设计、驱动下游 Skill 执行、验证与交付确认。

## 流程约束（最高优先级）

**本 Skill 定义的所有流程步骤、门控节点（C1-C7）、下游 Skill 调用均为强制执行项。**

- **禁止跳过任何步骤**：无论 AI 是否认为"已有足够信息"、"前序分析已覆盖"、"可以优化流程"，都必须严格按照主流程顺序执行每一步
- **禁止替代 Skill 调用**：下游 Skill 调度表中的每个 Skill 必须实际调用，不得用 AI 自主推理、手动代码、或直接编写文件替代
- **禁止合并步骤**：每个门控节点必须独立执行并等待用户确认，不得将多个门控合并或预设用户回答
- **禁止省略产出**：每个步骤要求的产出文件（如 quality-checklist.md、view_tree.json、技术方案.md）必须实际生成，不得以"已在上下文中"为由省略
- **违反即 P0**：任何跳过、替代、合并、省略行为均视为 P0 阻断，必须立即停止并回退到被跳过的步骤重新执行

**执行检查清单**：每个阶段开始前，AI 必须自检：
1. 上一阶段的所有产出文件是否已生成？
2. 上一阶段的所有门控是否已获得用户确认？
3. 本阶段要求调用的 Skill 是否已实际调用并标注 `[已调用 /skill-name]`？

任一答案为"否"，禁止进入下一阶段。

## 适用场景

- Android → HarmonyOS 功能迁移
- Android → HarmonyOS 工程级迁移（多模块按依赖顺序逐个迁移）
- 纯 HarmonyOS 功能开发

## 工程级迁移

当用户请求"迁移整个工程""迁移完整项目""把整个安卓项目迁到鸿蒙"时，触发工程级迁移模式。

### 工程级迁移流程

```
用户请求"迁移整个工程"
→ 读取 Android 仓库的 Gradle 构建配置（settings.gradle / build.gradle）
→ 提取模块列表 + 模块间依赖关系
→ 按依赖拓扑排序（被依赖最多的模块最先迁移，自底向上）
→ 将迁移顺序写入 project-profile.yaml 的 migration_plan 节
→ 输出有序任务列表，每个任务以"使用harmony-migrate迁移"开头
→ 用户确认任务列表
→ 按顺序逐个执行任务
```

### 模块依赖发现

从 Android 仓库的构建配置中提取模块间依赖关系：

1. 读取 `settings.gradle` 或 `settings.gradle.kts`，提取 `include` 的模块列表
2. 读取各模块的 `build.gradle` / `build.gradle.kts`，提取 `implementation project(':xxx')` / `api project(':xxx')` 依赖声明
3. 构建依赖图，计算拓扑排序

**排序规则**：
- 被其他模块依赖最多的模块优先迁移（自底向上）
- 无依赖的独立模块可任意顺序
- 依赖环拆解时询问用户优先级

### 任务列表格式

按迁移顺序输出编号任务列表，**每条必须以"使用harmony-migrate迁移"开头**：

```
迁移任务列表（按依赖顺序，自底向上）：

1. 使用harmony-migrate迁移 annotations 模块（无上游依赖）
2. 使用harmony-migrate迁移 fluxc-store 模块（依赖 annotations）
3. 使用harmony-migrate迁移 editor 模块（依赖 annotations）
...
```

**"使用harmony-migrate迁移"前缀不可省略**——这是发送给 Agent 的待办事项，上下文压缩后模型可能忘记应使用哪个 Skill 执行。每条待办带上 Skill 名称前缀，确保即使上下文被压缩，Agent 仍能识别并调用正确的 Skill。

### 任务列表持久化

任务列表写入 `.harmony_migrate/migration-tasklist.md`，作为持久化载体，防止上下文压缩后丢失。模板见 `references/migration-tasklist-sample.md`。

### 任务执行

每个任务独立执行 harmony-migrate 的完整 C1→C7 流程：
- 前序模块的产出（接口、数据结构）作为后续模块的已知事实
- 每完成一个模块后执行一次 `/harmony-build` assembleHap 全量编译，验证跨模块集成可用性
- 任务列表中的顺序不得跳过或颠倒

## 输入就绪检查

所有持久化文件位于 `$HARMONY_REPO/.harmony_migrate/` 目录下（即鸿蒙工程根目录的 `.harmony_migrate/` 子目录）。

执行前必须确认三类输入就绪。缺失时引导用户从对应 sample 模板创建。

### 1. 项目级配置（必填，工程级）

`.harmony_migrate/project-profile.yaml`：
- 从 `project-profile.sample.yaml` 复制创建
- 填写 Android/HarmonyOS 仓库路径
- **`target_harmony_api`**：必须从鸿蒙工程的 `build-profile.json5` 中提取。读取 `targetSdkVersion` 字段（如 `"6.0.2(22)"`），括号中的数字即为 API 版本。不得使用示例默认值

`.harmony_migrate/architecture-cognition.md`：
- 从 `architecture-cognition-sample.md` 复制创建
- 项目级架构认知（仓库拓扑、模块分层、机制对照、隐式约束）
- 首次接入时构建，后续任务复用，仅在架构变更时更新

### 2. 任务级说明（必填，模块级）

`.harmony_migrate/<模块名>/task-info.md`：
- 从 `task-info-sample.md` 复制创建
- 填写当前分析目标
- 尽量补充入口关键词、业务关键词、排除范围、已知约束
- 不确定的信息标注"未知"，不要编造

### 3. 质量门槛

若 `.harmony_migrate/<模块名>/reference/quality-checklist.md` 尚未生成，或参考信息自检未通过（存在未达标项），先执行 `/platform-migration-reference` 补齐参考信息，再回到 `/harmony-migrate`。

### 4. 进度追踪

`.harmony_migrate/<模块名>/progress.md`：
- C1 确认后由 AI 自动创建（从 `progress-sample.md` 复制）
- 记录流程逐步执行状态，确保严格串行
- 会话恢复时 AI 从此文件定位当前步骤继续执行

## 主流程

每个阶段启动前必须按 I/O 契约（见 `references/execution.md` "阶段 I/O 契约"章节）Read 本阶段的输入文件列表。禁止隐式依赖"上阶段产出还在窗口中"。

```
用户请求
→ 输入就绪检查（创建 progress.md）
→ C1 需求确认
→ /platform-migration-reference 参考信息召回（必执行：产出 quality-checklist.md）
→ C2 参考信息质量验收（AI 自主：quality-checklist.md 不存在则回退执行分析；6 项不达标则补充）
→ 方案设计 Q1-Q6（前置加载：architecture.md + constraints.md + view_tree.json + gap-analysis.md + harmony.md + resource-map.yaml）
→ C3 方案验收确认
→ C4 骨架→完善确认
→ C5 拆分计划确认 + 生码锚点确认
→ 加载 /arkui-codegen-plus（强制：生码前必须加载 ArkUI/ArkTS 编译器约束）
→ 生码 Phase 1：UI 骨架生成（前置加载：view_tree.json + ui-mapping.md + 技术方案.md(Q2)）
→ 编译验证 + 用户 IDE Preview 认（列出所有可 Preview 文件）
→ 生码 Phase 2：每模块前置加载(Read锚点→resource-map→源码锚点) → 逻辑补全 → check → build
→ /arkts-code-check 静态检查
→ /harmony-build 编译 + /harmony-fix 自动修复
→ L2/L3 验证（L2前置加载：技术方案.md + 变更摘要+偏离记录）
→ C6 验证补充
→ C7 交付确认（前置加载：技术方案.md + resource-map.yaml + 源端方法对照表 + review_report.md + build logs）
```

## 进度追踪（progress.md）

`.harmony_migrate/<模块名>/progress.md` 记录流程执行进度，由 AI 自动维护。

**串行执行规则**：
1. 每步前必读 progress.md，定位第一个非 ✅ 步骤
2. 只允许执行该步骤，禁止跳步
3. 步骤完成后立即更新 progress.md（状态 + 产出 + 时间）
4. 门控步骤（C1-C7）必须记录用户确认结果
5. 回退时：将目标步骤标为 ↩，后续步骤标为 ⬜
6. 会话恢复时：读取 progress.md，从当前 ▶ 或第一个 ⬜ 步骤继续

**状态符号**：
- ⬜ pending — 未开始
- ▶ running — 执行中
- ✅ completed — 已完成
- ↩ rolled-back — 已回退，需重新执行

**创建时机**：C1 需求确认后创建，初始化所有步骤为 ⬜，S00 标为 ✅。

**模板**：`references/progress-sample.md`

## 场景识别

| 场景 | 定义 | 参考信息策略 |
|------|------|------------|
| 纯 Harmony 功能 | HarmonyOS 端独立开发 | 最小加载 `constraints.md` |
| Android → Harmony 迁移 | 参考 Android 现有实现迁移 | 加载完整参考信息包 |

识别顺序：关键词匹配 → 语义判断 → 不明确时默认按迁移处理并确认。

## 上下文窗口管理

上下文接近满载时，按以下优先级压缩和淘汰：

**始终保留（不可淘汰）**：
- 硬约束清单
- 当前技术方案 Q1-Q6 核心回答
- 当前流程环节的直接输入
- 待用户确认项的状态记录

**优先压缩（保留摘要，移出原文）**：
- 已完成轮次的生码/编译记录 → 压缩为"变更摘要 + 修复摘要"
- 已确认的参考信息内容 → 保留充分性判断结论摘要
- 历史迭代中被替代的方案版本 → 仅保留变更摘要

**可淘汰（移出窗口，需要时重新加载）**：
- 已通过验收的历史方案细节
- 软约束和参考建议的完整描述
- 间接相关参考信息

**外部持久化载体**：技术方案 Markdown 文件是上下文减压手段——方案内容持久化到文件后，窗口内仅需保留摘要。

**加载顺序**：约束先于现状，现状先于需求——先建立边界和整体认知，再按需下钻细节。

**压缩后恢复流程**：上下文压缩后模型"失忆"，必须按以下顺序恢复认知，禁止凭记忆直接推进：

1. 读 `.harmony_migrate/migration-tasklist.md`（工程级迁移进度）→ 确认当前处于哪个模块
2. 读 `.harmony_migrate/<模块名>/progress.md`（模块内流程进度）→ 确认当前处于模块内的哪一步
3. 读 progress.md 当前步骤对应的 **I/O 契约输入文件列表**（见 `references/execution.md` "阶段 I/O 契约"章节），按前置加载规则逐个 Read
4. 从 progress.md 标记的当前步骤继续执行，不得跳步或回退到已完成的步骤

I/O 契约已取代原有的手工步骤编号（旧4→4a→4b→5），恢复流程只需"定位步骤→按I/O表加载→继续执行"。

**执行时机**：每个流程环节启动前评估；加载新参考信息前，若加载后将超过 70%，先压缩再加载。

**透明告知**：执行压缩或淘汰时，须标注：
```
[上下文管理] 占用率 ≈ X%，已执行：压缩内容类型 → 淘汰内容类型。不可淘汰项保留完整。
```

## 关键原则

1. **方案是唯一依据**：生码必须忠实于已确认方案；偏离须记录原因。
2. **硬约束不可违反**：安全、合规、版本、权限红线不可突破；冲突时 P0 阻断。
3. **不确定就问用户**：AI 无法推断的决策点必须抛出；需求理解、验收标准、约束冲突禁止自主决策；可自主决策时选最保守方案并标注。
4. **证据契约**：关键结论须带 `[已验证]` + `文件:行号`，文档归纳标 `[文档归纳]` 并注明来源文档，推断标 `[推断]` 并写明依据，待查标 `[待查]`，需用户提供标 `[待用户补充]`。不靠模型记忆，不输出无来源结论。消费 `/platform-migration-reference` 输出时，`[文档归纳]` 置信度高于 `[推断]`，`[待用户补充]` 项不可由 AI 自行推断填充。
5. **根因回退**：问题发生时按根因回退到正确层级；同一层回退 > 2 次升级上游；验收不通过 > 3 次 P0 阻断。回退时携带"为什么回退"+"发现了什么"。
6. **资源同步迁移**：Android `R.string.*`/`R.color.*`/`R.drawable.*` 须转为鸿蒙 `element/string.json`/`element/color.json`/`media/` 资源文件，通过 `$r()` 引用。禁止将字符串/色值硬编码为 ArkTS 字面量。**引用图片/图标资源时必须查 `resource-map.yaml` 取 `hm_ref`，禁止凭名称猜用途**。详见 `references/execution.md` 资源迁移规范。
7. **输出诚实**：决策必须有理由；不确定写不确定；推断标推断；禁止复述需求当方案；禁止只列选项不做选择；禁止过度设计。
8. **UI 骨架先行**：android-migration 场景下，生码分两阶段——先整个模块的 UI 骨架（@Preview，用户 IDE 确认）→ 再逐模块逻辑补全。详见 `references/execution.md` 两阶段生码规范。
9. **Skill 调用不可替代**：下游 Skill 调度表中标注为"必执行"或"强制加载"的 Skill，**必须实际调用**，不得以"已有足够信息""前序分析已覆盖""AI 自主推理可替代"等理由跳过。违反此规则视为 P0 阻断。每个 Skill 调用后须在输出中明确标注 `[已调用 /skill-name]`，未标注则视为未执行。

## 下游 Skill 调度

| 阶段 | Skill | 触发条件 | 关键规则 |
|------|-------|---------|---------|
| 参考信息 | `/platform-migration-reference` | C1 需求确认后执行，产出 quality-checklist.md | C2 检查 quality-checklist.md 是否存在及 6 项是否达标；不存在则回退执行本 Skill；`[待用户补充]` 项须进入 Q5 跟踪 |
| API 选型 | `/arkts-code-lookup` | 方案涉及 `@ohos.*`/`@kit.*` API 选型时 | **优先调用**。调用顺序：① `/arkts-code-lookup`（权威）；② Skill 不可用/超时 → 直接读 SDK `.d.ts` 文件（降级，须标注 `[API 降级查询]` + 文件路径）；③ 降级也失败 → P0。禁止未走①就直接读 SDK 文件。输出「所需 ArkTS Public API 清单」含版本、权限、Import 语句 |
| **代码生成** | **`/arkui-codegen-plus`** | **生码 Phase 1（UI 骨架）和 Phase 2（逻辑补全）开始前必须加载** | **强制加载**。该 Skill 提供 ArkUI/ArkTS 编译器约束（build() 规则、装饰器规则、渲染控制语法、禁项清单等）。未加载 `/arkui-codegen-plus` 禁止生码。生码过程中遇到 build() 报错、装饰器用法、渲染控制、组件 API 等问题时，按需加载其 `references/` 子文件获取详细规则和示例 |
| 静态检查 | `/arkts-code-check` | 每轮生码完成后 | Critical 问题先修复再编译 |
| 编译 | `/harmony-build` | 静态检查通过后 | 代码错误自动链式调用 `/harmony-fix` |
| 自动修复 | `/harmony-fix` | 编译检测到代码错误时 | 按文件聚合修复，循环至无进展则上报 |

Skill 调用失败时：重试 1 次 → 仍失败则降级为 AI 自主处理并标注 → 降级也失败则 P0。优先调用 Skill，缺位时 AI 自主推理须标注"建议人工复核"。

## 验收标准速查

| 环节 | 验收方式 | 可用标准 | 鼓励方向 | 标注要求 |
|------|---------|---------|---------|---------|
| 参考信息 | quality-checklist.md 6 项自检 | 全部达标（C2 阻塞门控） | 自由发现（不影响合格判定） | `[已验证]`/`[文档归纳]`/`[推断]`/`[待查]`/`[待用户补充]` 五态 |
| 方案验收 | V1-V8 自检 | 全部达标 | 深度论证与意外发现 | 同上 |
| 执行验收 | E1-E6 自检 | 全部达标 | 回归风险的主动发现 | 同上 |

## 参考文件

| 文件 | 用途 | 何时读取 |
|------|------|---------|
| `references/gates-and-standards.md` | 门控协议、验收标准、方案文件规范 | 触发门控、执行验收、输出方案文件时 |
| `references/requirements-design.md` | 需求理解、场景识别、方案设计、约束注入 | 进入需求确认、方案设计或方案修订时 |
| `references/execution.md` | **阶段 I/O 契约**、前置加载规则、生码、编译、验证、回退、交付细则 | **每阶段启动前**读取 I/O 契约确定本阶段输入文件列表；进入执行和验证阶段时 |
| `references/context-management.md` | 上下文窗口压缩策略（详细版） | 上下文管理需详细策略时按需查阅，核心规则已内嵌于本文件"上下文窗口管理"章节 |
| `.harmony_migrate/<模块名>/reference/view_tree.json` | 结构化 UI 数据（D8 产出）：视图树层级、元素类型、外观属性 | 方案设计阶段，用于 Q1 变更范围精确到 UI 组件、Q2 ArkTS 组件映射、Q6 验收条件 |
| `references/ui-mapping.md` | Android → ArkTS 组件/属性/页面结构/列表映射表 | 生码 Phase 1（UI 骨架生成）时加载 |
| `references/capability-mapping.md` | Android→HarmonyOS非UI能力映射表（架构/路由/存储/网络/并发/状态/权限等） | 方案设计 S04 前置加载 + 生码 Phase 2 前置加载 |
| `references/progress-sample.md` | 执行进度模板（S00-S18） | C1 确认后自动创建 progress.md |
| `references/migration-tasklist-sample.md` | 工程级迁移任务列表模板 | 用户请求迁移整个工程时自动创建 migration-tasklist.md |
| `references/resource-map-sample.yaml` | 资源用途映射表模板 | C1 需求确认时生成 resource-map.yaml 参考模板 |
| `.harmony_migrate/<模块名>/resource-map.yaml` | 资源用途映射表（C1 产出）：每个资源的 role/hm_ref/referenced_in/hm_equivalent | Phase 2 生码时必须读取，按 role 取 hm_ref 引用资源 |
| 方案文件「生码锚点」附录 | 每个 Phase2 模块的参考文件读取范围 + 消费要点 | Phase 2 每模块前置加载时按锚点 Read 对应参考文件片段 |

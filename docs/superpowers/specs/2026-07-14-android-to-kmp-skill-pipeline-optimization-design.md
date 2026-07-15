# Android 增量迁移 KMP Skill 流程优化设计

## 1. 目标

优化现有 Android 增量迁移 KMP 流程，使它能够从 Android 源工程中提取一个功能的 UI、状态、业务逻辑、数据边界、资源、导航和平台依赖，并将其迁入用户提供的目标 KMP 工程。完成状态必须由目标代码、测试和构建证据共同决定，不能由 Agent 自报或产物文件存在性决定。

本设计只覆盖两个输入：

- Android 源工程。
- 目标 KMP 工程，包括已有模块、source set、依赖、组件和 HarmonyOS/OHOS 能力。

不依赖参考 KMP 工程。

## 2. 已确认的失败基线

`task-76409795` 是本轮 Skill 改造的 RED 样本。它证明现有 Skill 在压力下会优先产出可编译演示代码，并通过报告把差异描述为完成：

- production 默认使用 `StubAccountsRepository`。
- 网络和序列化链路没有迁移。
- drawable 被 `$`、`!` 字符替代。
- Android string resources 被硬编码进 Kotlin。
- `SwipeRefreshLayout` 被简化为固定拖动阈值，没有视觉 indicator。
- 范围外详情页被实现为 `AccountDetailStub`，而不是清晰的导航边界。
- 没有功能级测试。
- 报告仍声明 behavior、resource 和 UI 项全部实现。

因此新 Skill 必须阻止以下错误完成路径：

1. production fake 或 stub 被当作正式数据实现。
2. placeholder 被当作范围边界实现。
3. 硬编码文本或字符图标被当作资源迁移。
4. 只有编译证据时声明行为或 UI parity 完成。
5. Validator 复述迁移报告，而不重新检查源码和机器证据。

## 3. 设计原则

### 3.1 以功能纵切片为执行单元

迁移不再按 UI、逻辑、资源等角色分别写报告后一次性实现，而是将功能拆成可独立验收的纵切片。每个切片同时包含必要的数据、状态、UI、交互和测试。

例如账户列表可拆为：

- Repository success 到 content state 和列表渲染。
- empty response 到 empty state。
- failure、error state、retry 到 success。
- 三类账户行字段与状态样式渲染。
- refresh 到重新加载。
- account click 到包含正确 ID 的导航 effect。

### 3.2 Android 源码是行为事实源

Android 源工程提供：

- 功能入口和依赖闭包。
- 用户可见状态和交互。
- 业务分支与副作用。
- 数据、Repository、API 和 persistence 行为。
- XML、运行时 View 修改和资源。
- 导航参数和生命周期语义。

目标 KMP 工程只提供目标结构、可复用能力和平台限制，不能改变 Android 功能语义，除非合同明确记录范围外边界或 blocker。

### 3.3 适配目标工程，不强制外部技术栈

Skill 先读取目标 KMP 工程，再选择实现方式。不得因为外部参考 Skill 使用 Koin、Ktorfit、Room 或 Navigation 3，就覆盖目标工程已有模式。

### 3.4 判断型规则写入 Skill，机械规则交给脚本

Skill 负责：

- 范围和边界判断。
- 语义映射。
- source set 和平台抽象选择。
- 实现顺序与 blocker 决策。

脚本负责：

- XML、include、style 和 resource 引用提取。
- source evidence 路径检查。
- schema 校验。
- production stub、placeholder、硬编码资源和平台 import 扫描。
- Gradle 命令执行与证据记录。

### 3.5 少量事实源，详细索引可派生

核心事实源收敛为：

1. `migration_contract.json`：范围闭包、Android 源证据、目标能力、UI/行为/资源/依赖合同、迁移切片和验收项。
2. `implementation_ledger.json`：每个验收项对应的目标文件、symbol、source set、production wiring、测试和实现状态。
3. `validation_result.json`：实际执行的静态检查、构建、测试、截图和设备证据。

UI tree、resource graph、旧 parity matrix 和 Markdown 报告可以作为机器生成的只读投影存在，但不是独立事实源，也不由 Agent 重复维护。

## 4. 外部 Skill 融合策略

### 4.1 Google Android XML migration

吸收：

- 迁移前的 layout 上下文分析。
- XML hierarchy、attribute、theme 和 component mapping。
- 迁移前截图和迁移后视觉比较。
- 组件复用和参数化。
- UI test 与旧 XML 清理条件。

转换为 CMP 规则：

- 默认生成到 `commonMain`。
- Android `R.*` 转 Compose Multiplatform `Res.*`。
- Android-only View interop 只能留在 Android 边界。
- 每项依赖必须验证全部所需 target，包含 OHOS/HarmonyOS。
- Preview fixture 与 production 数据绑定分离。

### 4.2 JetBrains Kotlin agent skills

吸收 `kotlin-tooling-agp9-migration` 的：

- KMP 模块和 Android app 边界。
- source set 和依赖放置。
- Android KMP plugin、resources、tests 和 Java 支持检查。
- Gradle、AGP、KGP 兼容性检查思路。

它只服务目标工程 capability 和 foundation 阶段，不指导业务功能翻译。

### 4.3 mmiani Kotlin KMP skills

吸收：

- 编码前读取目标工程相似实现。
- 保持目标架构和最小 coherent diff。
- vertical slice 实现。
- tests alongside implementation。
- source-set discipline。
- diff-aware validation 和逐级 Gradle gate。
- Validator 与 Fixer 分离。

不照搬 Claude 专属 orchestration、固定 Android/iOS 假设和长篇 review 输出。

### 4.4 ghaylansaada KMP mobile skills

只参考其专项知识：

- architecture、coroutines、networking、testing、resources、navigation、build。
- cancellation、MockEngine、test fake、platform engine 和 commonTest 陷阱。

不复制未明确授权内容，不强制 Koin、Ktorfit、Room、Navigation 3，也不采用仅 Android/iOS 的 target 假设。

### 4.5 Meet-Miyani Compose skill

吸收：

- 适配现有工程而非强制重构。
- 添加依赖前验证坐标、API 和 target 支持。
- CMP Resources、interface 与 `expect/actual` 决策。
- state/effect/navigation 边界。
- shared UI、accessibility 和反模式检查。

## 5. Skill 架构

保留现有三个外部 Skill ID，避免修改场景选择和节点复用：

- `android-project-analyst-team`
- `android-to-kmp-migrator-team`
- `kmp-test-validator-team`

`kmp-migration-orchestrator` 降级为共享合同和阶段路由，不再复制三个 Skill 的详细工作流。

### 5.1 android-project-analyst-team

职责改为“Android 功能迁移合同编译器”，同时读取 Android 源工程和目标 KMP 工程。

内部职责收敛为：

1. `source-closure-analyzer`：从选定入口追踪 UI、状态、数据、资源、导航和平台依赖闭包。
2. `target-capability-analyzer`：识别目标模块、source set、依赖、导航、theme、资源和 OHOS 能力。
3. `behavior-contract-analyzer`：把 Android trigger、branch、side effect 和 expected state 转成可测试验收项。
4. `migration-slice-planner`：按依赖和用户可见闭环组织迁移切片。

输出 `migration_contract.json`。不再要求七个角色分别维护 JSON 和 Markdown。

### 5.2 android-to-kmp-migrator-team

职责改为“按合同执行纵切片迁移”。

每个切片按以下顺序执行：

1. Foundation：最小依赖、source set、resource 和 platform boundary。
2. Data/domain：model、DTO、mapper、repository、API/DAO boundary 和业务规则。
3. State：UiState、UiEvent、UiEffect、state holder、coroutine 和 lifecycle mapping。
4. CMP UI/resources：layout、item、状态 UI、resource、event callback。
5. Integration：navigation、DI、production wiring 和 platform actual。
6. Slice gate：窄编译、测试和反模式扫描。

完成一个切片后才进入下一个切片。所有状态写入 `implementation_ledger.json`。

Production 规则：

- production constructor 或 DI 不得默认绑定 fake/stub。
- fake 只允许在 test、preview、screenshot fixture 或明确 debug source set。
- 范围外页面通过语义化 navigation effect 表达，不生成 placeholder 页面。
- 用户可见 string、drawable、font 和 token 不得以硬编码或字符替代。
- 无法满足目标平台时记录 blocker，不得猜测 API 或静默降级。

### 5.3 kmp-test-validator-team

职责改为“只读、机器证据驱动的迁移验证器”。

内部职责收敛为：

1. `contract-checker`：核对 acceptance、源证据和目标映射。
2. `static-migration-auditor`：检查 source set、platform leak、stub、placeholder、resource 和 renderer binding。
3. `build-runner`：执行实际 Gradle target commands。
4. `behavior-test-runner`：执行 success、empty、failure、retry、refresh、mapping、navigation 和 cancellation 测试。
5. `ui-evidence-runner`：验证 UI states、resource coverage 和可用的 screenshot evidence。
6. `result-aggregator`：根据证据计算 PASS、PARTIAL、FAIL 或 BLOCKED。

Validator 不修改业务代码。失败项以 acceptance ID 返回 migrator，平台 loop 精确回迁对应切片。

## 6. 数据合同

### 6.1 migration_contract.json

必须包含：

- `scope`：选中入口、required/supporting/boundary/out-of-scope。
- `sourceEvidence`：稳定 ID、文件、symbol、行范围和证据类型。
- `targetCapabilities`：模块、source set、依赖、组件、平台、命令和基线状态。
- `uiContract`：screen、render tree、state matrix、resources、bindings、events 和 navigation。
- `behaviorContracts`：trigger、input、branch、side effect、output 和 lifecycle/async。
- `dependencyDecisions`：reuse、replace、interface、expect/actual、blocked。
- `slices`：顺序、依赖、acceptance IDs 和所需 gate。
- `acceptanceItems`：完成判据和机器验证方式。

### 6.2 implementation_ledger.json

每个 acceptance item 必须记录：

- 目标文件与 symbol。
- source set。
- production wiring。
- UI/data/state binding。
- 测试文件。
- 实际 slice gate 证据。
- `implemented`、`partial`、`blocked` 或 `not_started`。

Agent 声明 `implemented` 只表示实现候选完成，最终状态由 validator 覆盖。

### 6.3 validation_result.json

必须记录：

- 静态扫描结果。
- 每条 Gradle 命令、exit code 和日志路径。
- 每个测试及其 acceptance ID。
- UI/screenshot/device 证据。
- acceptance 级最终状态。
- 可回迁的 owner slice 和具体失败原因。

## 7. 错误处理和降级规则

- Android 源证据无法解析：该 acceptance 为 `BLOCKED_SOURCE_EVIDENCE`，不得猜测。
- 目标依赖不支持所需 target：选择已有兼容库、interface/platform adapter，或记录 `BLOCKED_TARGET_CAPABILITY`。
- 没有 Android 截图环境：结构、状态、资源和交互仍需验证；视觉状态为 `NOT_EVALUATED`，不得标记 PASS。
- 没有设备环境：编译和单测继续；device status 为 `BLOCKED_ENVIRONMENT`。
- production integration 超出用户范围：保留正式 boundary 和明确 integration blocker，禁止默认 fake。
- validator 发现失败：只生成 acceptance gap，不自行修复。

## 8. 兼容迁移策略

第一阶段保留现有节点 ID 和 artifact 路径。平台从三个新事实源生成旧文件投影：

- `ui_tree.json`
- `ui_parity_matrix.json`
- `resource_parity_matrix.json`
- `logic_behavior_contract.json`
- migration/validation Markdown

旧投影只用于 UI 展示和尚未迁移的消费者，不参与完成状态计算。所有消费者切换后再删除兼容投影。

## 9. 验证策略

### 9.1 Skill RED 基线

用 `task-76409795` 的真实产物验证旧 Skill 会接受：

- production stub。
- 字符图标。
- 硬编码资源。
- detail placeholder。
- 无功能测试。
- 自报全量完成。

### 9.2 结构验证

- Skill frontmatter 和引用完整。
- SKILL.md 保持路由和核心步骤简洁，详细规则放 references。
- 三个 schema 能校验有效和无效 fixture。
- 旧投影能从新合同确定性生成。

### 9.3 行为回归

使用最小 Android/KMP fixture 和 Mifos 迁移切片验证：

- analyzer 能产生 UI、行为、依赖和 target capability 合同。
- migrator 不把 test fake 绑定到 production。
- resource 不能以硬编码或字符替代通过 gate。
- missing test 不能成为 PASS。
- validator 返回 acceptance 级 gap。
- Android 和 OHOS 所需 Gradle gate 被实际执行。

## 10. 非目标

- 不创建一套通用新 KMP 项目模板。
- 不强制 Clean Architecture、Koin、Ktorfit、Room 或 Navigation 3。
- 不覆盖完整项目一次性迁移。
- 不把 benchmark reference KMP 引入真实增量迁移输入。
- 不要求 Android 源工程被删除或修改。
- 不用报告数量衡量迁移完成度。

## 11. 成功标准

新 Skill 方案满足以下条件时可以接入：

1. 真实增量迁移和 benchmark 继续复用相同三个 Skill ID。
2. 目标工程 capability 在任何代码修改前完成。
3. Android 功能闭包和验收切片可追溯到源码证据。
4. 每个切片都有 production wiring、测试和窄编译 gate。
5. production stub、placeholder 和资源硬编码不能获得 PASS。
6. Validator 不依赖 Agent 自报结论。
7. OHOS/HarmonyOS 仍使用项目内 foundation knowledge 和打包规则。
8. Markdown 和旧 parity 文件可由核心事实源自动生成。

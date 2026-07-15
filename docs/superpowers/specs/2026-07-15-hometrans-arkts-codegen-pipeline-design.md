# HomeTrans Android-to-ArkTS 生码流水线设计

## 目标

参考现有 Android-to-KMP（ATK）流水线的节点隔离、显式产物交接、状态展示和断点恢复机制，为 HomeTrans 建立 Android-to-ArkTS 全量与增量生码流水线。

首版只覆盖迁移生码及编译验证：资源、UI、业务逻辑、工程配置和构建产物。目标是让 Android 源码中识别出的功能都有对应 ArkTS 实现和静态证据，并产出可构建 HarmonyOS 工程。运行时自动化测试、真机验证、截图采集、像素级 UI 对齐和修复回环不在本期范围内。

## 设计原则

1. HomeTrans 与 KS 是两套独立迁移方案。本期只修改 HomeTrans 场景，只使用 `android-to-arkts-official` 下的 HomeTrans skills。
2. 参考 ATK 的平台编排方式，但不复用 ATK 的迁移 skills 或 KMP artifact。
3. 每个可见节点独立启动 Agent，只执行当前节点；节点间通过任务目录中的明确文件交接，不依赖会话记忆。
4. 分析节点只读 Android 和 HarmonyOS 工程；第一个允许生成或修改 HarmonyOS 代码的节点是 UI/资源迁移节点。
5. 全量与增量首版均为串行流程。验证失败直接结束任务并保留诊断产物，不回到迁移节点重试。
6. `hmos-convert-pipeline` 固定以 `skip_test=true` 运行，不安装或调用 HomeTrans 的自测 agents。

## 能力同步范围

以 HomeTrans main 的 `0.1.17`、提交 `7327a5c` 为本期基线，同步以下非测试能力：

- `hmos-spec-generate`
- `hmos-resources-convert`
- `hmos-batch-ui-align`
- `hmos-convert-pipeline`
- `hmos-fix-build-errors`
- HomeTrans 转换流水线依赖的 `logic-context-builder`、`logic-coder`、`build-fixer`、`code-reviewer`、`review-fixer`
- 上述 agents 使用的 `platform_query.mjs` 和构建预检脚本

不纳入：

- `hmos-integration-test`
- `self-tester`
- `self-test-fixer`
- HomeTrans `tools/test-tools`
- AutoTestAgent
- `hmos-incremental-ui-align` 的设备截图与视觉对齐执行
- `android-to-arkts-ks` 下的全部 skills

平台需要把 HomeTrans agents 与脚本安装到所选执行器可发现的位置。仅链接 `SKILL.md` 所在目录不足以运行当前 `hmos-convert-pipeline`。

## 全量迁移流水线

节点顺序：

```text
analyze -> ui-migrate -> migrate -> validate -> report
```

### `analyze`：需求与源码分析

- Skill：`hmos-spec-generate`
- 输入：Android 工程、迁移需求描述文件、任务 artifact 目录
- 行为：索引 Android 源码，生成需求 SPEC、源码 trace 和功能覆盖清单。
- 写边界：只允许写任务 artifact，禁止修改 HarmonyOS 目标工程。
- 必需产物：
  - `hometrans/spec/`
  - `hometrans/spec/.trace/`
  - `hometrans/migration_scope.json`

`migration_scope.json` 归一化本次需求、页面入口、业务能力、资源引用和 Android 证据位置，供后续节点确定迁移边界。

### `ui-migrate`：工程、资源与 UI 生码

- Skill：`hmos-batch-ui-align`
- 输入：Android 工程、HarmonyOS 输出目录、`migration_scope.json`、可选 APK 或已有页面快照。
- 行为：初始化空的 HarmonyOS 工程；调用 HomeTrans 资源转换能力；生成范围内的 ArkTS 页面、组件、路由与资源。
- 不执行：Android/HarmonyOS 设备截图、视觉比较或截图驱动修复。
- 必需产物：
  - HarmonyOS 工程骨架和 ArkTS UI 源码
  - `hometrans/ui-migration-report.md`
  - `hometrans/resource-mapping.md`
  - `hometrans/ui_implementation_ledger.json`

### `migrate`：业务逻辑生码

- Skill：`hmos-convert-pipeline`
- 输入：Android 工程、HarmonyOS 工程、分析阶段 SPEC、任务 artifact 目录。
- 固定参数：`skip_test=true`。
- 行为：使用 HomeTrans 原生 context builder 和 logic coder 迁移状态、导航、网络、数据库、持久化、权限、后台能力和第三方依赖替代；继续执行 HomeTrans 自带的构建与代码审查修复阶段。
- 不执行：self-test、self-test-fix 或真机操作。
- 必需产物：
  - 修改后的 HarmonyOS 工程
  - `hometrans/plan.md`
  - `hometrans/commit-info.md`
  - `hometrans/pipeline-manifest.md`
  - 构建及代码审查报告
  - `hometrans/logic_implementation_ledger.json`

平台 Prompt 必须声明当前节点边界，避免该节点重新执行 UI 批量迁移或进入测试阶段。

### `validate`：最终编译验证

- Skill：`hmos-fix-build-errors`
- 输入：迁移后的 HarmonyOS 工程和任务 artifact 目录。
- 行为：执行独立的最终构建，修复仍存在的 ArkTS/Hvigor 编译错误，并再次构建。
- 成功条件：构建命令退出码为 0，且产生预期 HAP 或明确的成功构建证据。
- 必需产物：
  - `hometrans/validation_result.json`
  - `hometrans/final-build.log`
  - 构建成功时的 HAP 索引
- 失败处理：节点和任务标记失败；不自动回到 `migrate`。

### `report`：生码结果汇总

- Skill：无；平台确定性执行模式。
- 输入：所有上游 artifact 和 HarmonyOS 工程文件清单。
- 输出：
  - `hometrans/migration-report.md`
  - `hometrans/migration-summary.json`
- 报告内容：需求覆盖、页面/资源/逻辑实现台账、构建结果、HAP 路径、未迁移项、阻塞项和待人工确认项。

## 增量迁移流水线

节点顺序：

```text
scope-bind -> diff-analyze -> ui-migrate -> incremental-migrate -> validate -> report
```

### `scope-bind`：功能范围绑定

复用平台已有的确定性范围绑定能力，选择功能树节点并绑定 Android 源码入口、导航、ViewModel、Repository、资源及目标 HarmonyOS 页面。输出 `scope_binding.json`。该节点不调用迁移 skill，不修改目标工程。

### `diff-analyze`：增量需求与源码分析

- Skill：`hmos-spec-generate`
- 输入：Android 工程、已有 HarmonyOS 工程、增量需求描述和 `scope_binding.json`。
- 行为：只分析绑定范围，生成本次增量 SPEC、trace 和 `migration_scope.json`。
- 写边界：只写任务 artifact。

### `ui-migrate`：资源与 UI 增量生码

- Skill：`hmos-batch-ui-align`
- 输入：两个工程及增量范围。
- 行为：目标工程非空时禁止重新初始化或覆盖工程；只处理绑定页面、组件和资源。调用资源转换时也必须限定范围并保留既有资源。
- 不执行设备截图和视觉对齐。

### `incremental-migrate`：业务逻辑增量生码

- Skill：`hmos-convert-pipeline`
- 固定参数：`skip_test=true`。
- 行为：按增量 SPEC 和绑定范围修改现有 ArkTS 工程，执行 HomeTrans 自带构建与代码审查修复，但不得改动范围外功能。

### `validate` 与 `report`

与全量流水线使用相同 skill 和 artifact schema，但报告额外列出本次修改文件、范围外文件变更和增量未覆盖项。首版串行执行，验证失败不回迁移节点。

## 节点执行与产物契约

任务私有根目录统一使用：

```text
<task-output>/.a2c/hometrans/
```

平台为每个节点生成节点专属 Prompt，至少包含：

- 当前节点 ID、skill 和职责；
- Android、HarmonyOS 和 artifact 的绝对路径；
- 允许读取和写入的目录；
- 必须消费的上游 artifact；
- 必须生成的下游 artifact；
- 明确禁止的后续阶段；
- 完成当前节点后立即返回控制权的要求。

平台在节点前后保存目标工程快照。分析节点修改目标工程时立即失败；增量节点修改 `scope_binding.json` 范围外文件时在报告中列为 blocker，并使节点失败。

## 自动化运行

用户提供 Android 工程、HarmonyOS 输出目录和迁移需求后，平台可顺序运行全部节点。设备不是生码流程的前置条件。可选 APK 或预先采集的页面信息可以提升资源和 UI 生码完整度，但缺失时 HomeTrans 应回退到源码资源和静态 UI 分析。

任务支持：

- 节点级状态、日志和耗时；
- 节点完成后持久化 artifact；
- 任务中断后从首个未完成节点继续；
- 后续节点缺少必需 artifact 时快速失败；
- 验证失败保留工程、日志和诊断报告，不自动重试迁移。

## 验收标准

1. 场景配置中的 HomeTrans 全量与增量流水线使用上述串行节点，且不存在 AutoTestAgent、测试 skill 或迁移验证回环。
2. 所有迁移节点只绑定 HomeTrans official skills，不引用 KS 或 KMP skills。
3. HomeTrans 非测试 skills、agents 和脚本与指定上游基线同步，并能被平台执行器发现。
4. `analyze`/`diff-analyze` 不修改 HarmonyOS 工程；增量迁移不修改绑定范围外源码。
5. 全量流水线可以从 Android 工程和需求生成 HarmonyOS 工程、ArkTS UI/逻辑、构建报告和迁移报告。
6. 增量流水线可以在既有 HarmonyOS 工程中限定范围生成资源、UI 和逻辑修改，不重新初始化工程。
7. `hmos-convert-pipeline` 始终跳过 HomeTrans self-test 阶段。
8. 最终验证成功时提供可追溯的构建成功证据和 HAP 索引；失败时任务终止并保留结构化诊断。
9. 报告能区分已实现、未实现、阻塞和需人工确认的功能，不能把“生成文件”直接等同于“100% 运行时一致”。

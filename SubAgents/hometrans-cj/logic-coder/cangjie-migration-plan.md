# logic-coder Cangjie 改造分析与方案

## 目标定位

`logic-coder` 的改造目标不是照搬 x2cj 的完整翻译编排流程，而是在 HomeTrans 现有流水线中继续承担“执行 `plan.md` 决策契约”的角色：

- 翻译流程、方案收敛、任务边界、提交与问题输出，沿用 HomeTrans 的 `logic-context-builder -> logic-coder -> review-fixer` 方式。
- Cangjie 语言知识、Java 到 Cangjie 规则、OHOS Cangjie API、构建环境与修复知识，复用 `/home/yatoyiki/x2cj-skills`。
- 原 Android 到 ArkTS 的语言约束、平台查询、ArkUI/ArkTS 特定规则不保留，避免新旧目标混用。

当前 `logic-coder` 是 HarmonyOS ArkTS 的窄范围补丁执行 agent。改造后应成为 Cangjie 目标工程的窄范围实现 agent：只执行上游 plan 已经决定的目标、owner/source、访问路径和完成证据，不重新规划整体迁移方案。

## 当前 logic-coder 现状

相关文件：

- `agents/logic-coder.md`
- `agents/logic-coder/scripts/platform_context_query.py`
- `agents/logic-context-builder.md`

当前强绑定 ArkTS 的内容包括：

- 输入名和工程概念：`harmony_project_dir`
- agent 描述：`HarmonyOS ArkTS app contract`
- 平台查询问题模板：`HarmonyOS ArkTS/ArkUI platform fact check`
- ArkTS strict floor：`any/unknown/as const`、ArkTS 类型限制、ArkUI 生命周期等
- 平台范围：ArkUI、ArkTS、AppStorage、permissions、resources、signing、packaging 等
- DeepWiki provider：固定查询 `jjjzzz666/dev_kb_repo`

这些内容应整体删除或替换为 Cangjie 体系。不要保留 ArkTS fallback 或兼容分支。

## x2cj 可复用资产

x2cj 侧适合复用的是知识与环境，不是顶层流程。

可复用 agent / skill / 脚本：

- `/home/yatoyiki/x2cj-skills/skills/x2cj/translate/SKILL.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/translate/CRITERIA.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/rules/SKILL.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/build/SKILL.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/fix/SKILL.md`
- `/home/yatoyiki/x2cj-skills/skills/cangjie-dev/SKILL.md`
- `/home/yatoyiki/x2cj-skills/scripts/rule_recommender.py`
- `/home/yatoyiki/x2cj-skills/scripts/java_ast_analyzer.py`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/rules/docs/`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/rules/tpc-dependency-mapping.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/rules/sdk-dependency-mapping.md`

关键本地能力：

- `rule_recommender.py`: 基于 Java AST 和本地规则触发器，为指定 Java 行区间生成当前片段专属的 rule markdown。
- `java_ast_analyzer.py`: `rule_recommender.py` 底层使用的 AST 分析能力，可用于调试或补充定位。
- `skills/x2cj/rules/docs/`: Java / Android / 三方库到 Cangjie 的本地规则目录。
- `cangjie-dev`: Cangjie 语言、标准库、stdx、OHOS Cangjie API 的最后兜底文档。

这些能力应成为 `logic-coder` 的 Cangjie 证据来源，替代原 `platform_context_query.py` 的 DeepWiki ArkTS 查询。`logic-coder` 不应依赖 MCP 查询规则。

## logic-coder.md 改造方案

### 输入改造

建议输入改为：

```text
- `plan_file` = `{output_path}/plan.md`
- `android_project_dir` 或 `java_project_dir`，源 Java/Android 工程根目录
- `cangjie_project_dir`，目标 Cangjie 工程根目录，包含 `cjpm.toml`
- `output_path`
- `plugin_path`
```

如果 HomeTrans 上游仍统一叫 `harmony_project_dir`，应在整体流水线层同步改名，避免 Cangjie 阶段继续暴露 ArkTS/HarmonyOS 工程语义。

### Contract 保留思想

保留当前 HomeTrans 的核心执行原则：

- 先读 `plan.md`。
- 只执行 plan 已决定的改造，不重新选择架构。
- 只读 plan 命名文件、直接依赖、必要符号定义、同模式局部代码。
- 只改 plan 范围内文件。
- 不把 blocker 写成软性 TODO。
- 成功时写 `commit-info.md`，阻塞时写 `issues.md`。
- git 只 stage plan 范围文件，不使用 `git add -A`。

### 删除 ArkTS floor

删除整个 ArkTS floor 和 ArkUI/ArkTS 平台段落。替换为 Cangjie floor：

- 不发明 Cangjie 语法、标准库、OHOS API、三方库 API。
- 所有 Java API / Android API / OHOS Cangjie API 映射必须来自 `rule_recommender.py` 生成的 targeted rules、本地规则目录或 `cangjie-dev` 文档。
- Java 行为必须完整迁移，不能通过删除逻辑、注释掉逻辑、空实现、弱化异常处理来换取构建通过。
- 保持 Java 注释和声明级语义，尤其是 public API、字段、构造器、异常、同步、IO、集合、泛型、null 语义。
- Cangjie 类型使用遵循 x2cj 规则，例如 `Option<T>` / `?T`、`Array<T>` / `ArrayList<T>`、`Int64` 默认整数策略、异常 `catch (e: Type)` 等。

### 验证链路替换

建议将当前：

```text
Local Check -> Semantic Closure -> Platform Behavior
```

替换为：

```text
Local Check -> Translation Closure -> Cangjie Rule Evidence -> Build Validation
```

含义如下：

- `Local Check`: plan 中的 Java 源文件、目标 `.cj` 文件、符号、调用路径、owner/source 是否真实存在。
- `Translation Closure`: 修改是否完整覆盖 Java 源行为，是否保留异常、null、集合、并发、IO、回调、注释等语义。
- `Cangjie Rule Evidence`: 对涉及的 Java 源行区间运行 x2cj 本地 `rule_recommender.py`，读取 targeted rules 后再编码。
- `Build Validation`: 使用 `cjpm build` 或 x2cj build skill 验证目标 Cangjie 工程。

### 规则查询流程

`logic-coder` 每次需要实现或修复 `.cj` 代码时，应按 plan 范围做规则证据：

1. 定位 plan 指定的 Java 源文件和行区间。
2. 发现源项目 classpath：
   - Android 项目优先找 `$ANDROID_HOME/platforms/android-*/android.jar` 和 `libs/` / `app/libs/`。
   - Maven / Gradle 项目优先找 `libs/`、`lib/` 或本地 jar 目录。
   - 无法确认时可省略 `-cp`，让分析器按 JDK / 源码可见信息退化工作。
3. 运行本地规则推荐脚本：

   ```bash
   python3 /home/yatoyiki/x2cj-skills/scripts/rule_recommender.py \
     -f <java-file> \
     --range <start-line> <end-line> \
     -o {output_path}/rules-<N>.md \
     -cp <optional-classpath>
   ```

4. 读取 `{output_path}/rules-<N>.md` 全文，作为该 Java 片段的首要规则证据。
5. 如果 targeted rules 明显不足，再按 Java 类型 / API 到 `/home/yatoyiki/x2cj-skills/skills/x2cj/rules/docs/` 中读取对应规则文件。
6. 如果仍找不到规则：
   - 对 Cangjie 语言、标准库、stdx、OHOS Cangjie API，查 `skills/cangjie-dev/SKILL.md` 及其引用文档。
   - 对三方库依赖，查 `tpc-dependency-mapping.md` / `sdk-dependency-mapping.md`，没有映射则记录 blocker。
   - 不凭记忆发明 API 或临时 mock。

## 平台上下文查询脚本方案

当前 `platform_context_query.py` 不建议小修，因为它的 provider、prompt、输出语义都服务 ArkTS。

推荐改为一个本地规则上下文脚本，而不是 MCP wrapper。

### 推荐方案：新增 cangjie_context_query.py

保留 HomeTrans 当前“agent 调脚本，脚本产 JSON”的接口，但脚本内部改为调用 x2cj main 分支的本地 `rule_recommender.py`：

```text
agents/logic-coder/scripts/cangjie_context_query.py
```

请求 JSON 示例：

```json
{
  "stage": "coder",
  "focus_point": "translate Java collection usage",
  "task_excerpt": "...",
  "java_file": "/abs/path/UserService.java",
  "java_range": [10, 80],
  "target_cj_file": "/abs/path/user_service.cj",
  "extra_constraints": []
}
```

输出 JSON 示例：

```json
{
  "status": "ok",
  "stage": "coder",
  "focus_point": "translate Java collection usage",
  "rules_file": "/abs/path/output/rules-1.md",
  "command": "python3 /home/yatoyiki/x2cj-skills/scripts/rule_recommender.py ...",
  "structured_evidence": [
    {
      "type": "translation_rules",
      "quality": "verified",
      "response": "Read rules_file before editing."
    }
  ],
  "missing_rule_coverage": [],
  "llm_usage": [
    "Use rules_file as the primary evidence.",
    "Do not invent Cangjie APIs when coverage is missing."
  ]
}
```

脚本职责：

- 校验请求 JSON。
- 计算输出 rule 文件路径。
- 调用 `/home/yatoyiki/x2cj-skills/scripts/rule_recommender.py`。
- 传入 `--range START END`，必要时传 `-cp`。
- 写出 `cangjie-context-result.json`，其中包含 `rules_file`、命令、退出码、stderr 摘要、使用建议。
- 不总结规则、不做 LLM 判断、不访问 DeepWiki、不调用 MCP。

如果不想保留脚本接口，也可以在 `logic-coder.md` 里直接写明运行 `rule_recommender.py` 的命令。但相对当前 HomeTrans agent 设计，保留一个 provider-neutral 的本地脚本接口更平滑。

## 与 logic-context-builder 的关系

虽然本次先分析 `logic-coder`，但 `logic-context-builder.md` 也必须跟着改。否则 builder 仍会产出 ArkTS plan，coder 即使改成 Cangjie 也会收到错误契约。

builder 应继续做 HomeTrans 风格的 plan 收敛，但输出字段要换成 Cangjie：

- `target surface`: 目标 `.cj` 文件 / 包 / public API / 功能入口。
- `truth owner/source`: Java 源逻辑与目标 Cangjie owner。
- `access path`: Java 调用链到 Cangjie 实现链。
- `platform assumptions`: 改为 Cangjie rule assumptions。
- `completion evidence`: Java 行为完整性、Cangjie 构建、必要 review。
- `forbidden`: 不允许删除行为、空实现、绕过异常、伪 mock、随意新增 helper。

## 与 review-fixer 的衔接

后续 `review-fixer` 应改为检查 Java 到 Cangjie 的实现质量，而不是 ArkTS 平台/UI 质量。

建议复用：

- `/home/yatoyiki/x2cj-skills/agents/x2cj-review-agent.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/review/SKILL.md`
- `/home/yatoyiki/x2cj-skills/skills/x2cj/fix/SKILL.md`

review-fixer 的重点应是：

- Java 功能是否完整迁移。
- 声明、字段、构造器、方法、嵌套类型是否遗漏。
- 源 Java 注释是否迁移或适配。
- Cangjie 代码是否遵循 targeted rules。
- 构建失败是否按 x2cj fix 规则修复。
- 不允许通过删逻辑、降级实现、伪 mock 来通过构建。

## 分阶段落地建议

1. 改 `logic-coder.md`
   - 删除 ArkTS/HarmonyOS/ArkUI 绑定。
   - 保留 HomeTrans 的 plan 执行、读写边界、commit/issues 契约。
   - 引入 x2cj translate/rules/build/cangjie-dev 证据链。

2. 处理平台查询脚本
   - 删除或废弃 `platform_context_query.py`。
   - 新增 `cangjie_context_query.py`，内部调用 x2cj main 分支的 `rule_recommender.py`。
   - `logic-coder.md` 的 Tools 章节改为调用新脚本，并读取 `rules_file`。

3. 改 `logic-context-builder.md`
   - 确保生成 Cangjie plan，而不是 ArkTS plan。
   - 继续沿用 HomeTrans 的决策契约形式。

4. 改 `review-fixer.md`
   - 引入 x2cj review/fix/build 规则。
   - 输出 HomeTrans 风格报告，但审查标准换为 Java→Cangjie。

5. 最后清理残留 ArkTS 文案和环境项
   - `env-requirements.json`
   - README / skill 说明
   - build-fixer / code-reviewer 中仍引用 ArkTS 的部分
   - CLI 描述中 Android-to-HarmonyOS / ArkTS 的文案

## 主要风险

- 只替换提示词名词，但保留 ArkTS 查询脚本，会导致 agent 在 Cangjie 阶段拿到 ArkTS 证据。
- 只迁移 x2cj agent，会破坏 HomeTrans 当前“先 plan 再 coder”的流水线结构。
- 不改 `logic-context-builder`，`logic-coder` 会继续收到 ArkTS 决策契约。
- 若误用 x2cj 的 MCP 分支方案，会引入当前 main 分支不需要的 MCP 依赖，增加环境复杂度。
- `rule_recommender.py` 缺少 classpath 时可能漏掉 Android / 三方库类型，需要在 plan 或 context query 中记录 classpath 发现结果。
- 构建修复阶段如果不限制范围，可能会绕过 plan 扩大修改面。

结论：流程和方案应以 HomeTrans 为主，Cangjie 知识和环境以 x2cj 为主。`logic-coder` 的最佳定位是“HomeTrans plan executor for Cangjie”，不是“x2cj translate orchestrator”。

# 输入就绪检查与交互式引导

本文件定义了首次接入项目时的配置文件检查逻辑和交互式引导流程。SKILL.md 在「输入就绪检查」步骤中引用本文件。

所有持久化文件位于 `$HARMONY_REPO/.harmony_migrate/` 目录下（即鸿蒙工程根目录的 `.harmony_migrate/` 子目录）。

---

## 1. 项目级配置

`.harmony_migrate/project-profile.yaml`：

**文件已存在** → 检查2个必填项是否有值：
- `repositories.android.path` — Android 仓库路径
- `repositories.harmony.path` — HarmonyOS 仓库路径
  - 其余字段均有默认值，缺失不影响执行

**文件不存在** → 启动交互式引导（见第4节），不要求用户手动复制 sample 模板。

`.harmony_migrate/architecture-cognition.md`：

**文件已存在** → 检查 A1-A5 各节是否有实质内容：
- 各节均有实质内容 → 标记"架构认知就绪"
- 为空或仅含模板占位符 → 标记"架构认知待构建"（Phase 0.4 自动触发）

**文件不存在** → 启动交互式引导时一并生成初稿（A1-A5 保持模板占位状态，Phase 0.4 自动构建）。

## 2. 任务级说明

`.harmony_migrate/<模块名>/task-info.md`：

**文件已存在** → 检查必填项：
- B1 当前分析目标不为空
- B2 业务关键词至少有1个
- 其余字段允许留空

**文件不存在** → 启动交互式引导（见第4节），不要求用户手动复制 sample 模板。

## 3. 场景参数（可选）

`harmony-migrate` 调用时可能传递场景参数，控制参考信息召回范围。无参数时默认执行完整流程。

`.harmony_migrate/project-profile.yaml` 承载项目级稳定配置（路径、构建参数、SDK 版本等）。`.harmony_migrate/architecture-cognition.md` 承载项目级架构认知（A1-A4，含仓库拓扑、模块分层、机制对照、隐式约束）。`.harmony_migrate/<模块名>/task-info.md` 承载当前任务导航信息（B1-B4）。架构认知在 Phase 1/2 分析中被直接消费，防止"平面"代码搜索；双端模块结构、调用链路、能力缺口和迁移风险必须由本 Skill 通过代码搜索生成，不能把架构认知 / task-info 中的用户填写内容直接当作已验证结论。

---

## 4. 交互式引导（配置文件不存在时自动触发）

当 `project-profile.yaml` 或 `task-info.md` 任一文件不存在时，不引导用户手动复制 sample 模板，而是启动以下交互式问答流程：

### 第1步：收集关键信息（逐个提问，最多4个问题）

```
Q1: "Android 代码仓库的本地路径是什么？"
    → 用户回答后，AI 验证路径目录是否存在

Q2: "HarmonyOS 代码仓库的本地路径是什么？"
    → 用户回答后，AI 验证路径目录是否存在

Q3: "你想迁移哪个功能？（一句话描述即可）"
    → 填入 task-info.md 的"当前分析目标"

Q4: "请提供至少一个能定位到该功能的关键词（类名/页面名/接口名均可）"
    → 填入 task-info.md 的"业务关键词"
    → 如用户无法提供，AI 根据功能描述自行搜索定位
```

### 第2步：自动生成配置文件初稿

AI 根据收集到的信息，自动生成三个文件：

`.harmony_migrate/project-profile.yaml` 初稿：
- 路径字段：填入用户回答
- build_defaults 中 sdk_home / node_bin / hvigor_wrapper：留空（AI 首次执行时自动检测回填）
- 其余字段：使用 sample 中的默认值

`.harmony_migrate/architecture-cognition.md` 初稿：
- A1-A4：全部保持模板占位状态（触发 0.4 节自动构建）

`.harmony_migrate/<模块名>/task-info.md` 初稿：
- B1-B4：填入分析目标和关键词，其余留空

### 第3步：告知用户

```
"已生成配置文件初稿，其中：
 - project-profile.yaml：SDK/Node/Hvigor 路径将在首次编译时自动检测
 - architecture-cognition.md：项目架构认知将在分析开始时自动构建
 - task-info.md：已填入分析目标和关键词
 你可以直接开始使用，也可以先检查配置文件是否需要调整。"
```

用户确认后，进入主流程。

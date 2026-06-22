---
name: app-testcase-design
title: App控件清单生成 + 测试意图自动生成（源码驱动，端到端）
description: 从 Android 源码生成控件清单（功能清单/功能树），并可进一步生成测试意图（JSON 格式）。完整流水线：第零步从源码生成功能清单（控件清单/feature_checklist），第零步可独立执行；第零步之后可继续第一步~第四步生成测试意图，按前置条件持久化特性分流为 independent/setup/dependent/blocked 四组。用户说"生成控件清单""生成功能清单""生成 feature_checklist"时，只需执行第零步；用户说"生成测试意图"时，执行第零步~第四步全流程。
---

## 编排定位

Pipeline 层，负责路由和调度。意图生成按以下步骤执行：
- **第零步**（可选）：生成功能清单（从源码逆向生成功能树 + 转换格式）——自动完成
- **第一步**：解析功能清单，准备域映射——自动完成
- **第二步**：逐 L1 域派发 `feature-intent-generator`，生成 JSON 格式意图——自动完成
- **第三步**：合并 JSON + 全局检查——自动完成
- **第四步**：自动执行验证——自动完成

所有产物保存在 `<输出目录>/source_analysis/` 目录中。

## 输出路径约束（⚠️ 执行前必须确认）

**硬性规则**：源码目录和输出目录必须严格分离，所有输出必须存放在 `test_pipeline_outputs/source_analysis/` 目录中。

| 输出文件 | 路径 |
|----------|------|
| 测试意图 | `<cwd>/test_pipeline_outputs/source_analysis/test_intents.json` |
| 意图清单 | `<cwd>/test_pipeline_outputs/source_analysis/intent-manifest.md` |
| 功能树 | `<cwd>/test_pipeline_outputs/source_analysis/feature_tree.json` |
| 功能清单 | `<cwd>/test_pipeline_outputs/source_analysis/feature_checklist.md` |

**⚠️ 执行前必做**：
1. **先确定 `<输出目录>` 路径**，再开始任何操作。不要在推导过程中随意选择输出路径。
2. **源码目录 ≠ 输出目录**。源码目录是只读的（只读取源码文件），输出目录是写入的（所有产出文件写入此处）。禁止在源码目录内创建任何文件或子目录。
3. 独立调用时，`<输出目录>` = `<cwd>/test_pipeline_outputs/`，所有产物写入 `<输出目录>/source_analysis/`。被编排层调用时，使用编排层传入的路径。

## 强制触发场景
1. 给定源码目录，生成测试意图
2. 给定源码目录 + 已有功能清单，补充生成意图

## 禁用场景
1. 无源码目录 → 无法执行

---

## 脚本调用规则

调用 scripts/ 下的脚本前，先定义 Python 解释器检测变量（只需在首次调用前定义一次）：

```bash
if command -v python3 &>/dev/null; then
    _PY="python3"
elif command -v python &>/dev/null; then
    _PY="python"
elif command -v uv &>/dev/null && uv python find &>/dev/null 2>&1; then
    _PY="uv run python"
else
    echo "ERROR: No Python interpreter found (tried python3/python/uv)" >&2
    exit 1
fi
```

三级优先级：`python3`（系统 Python）→ `python`（Windows/旧环境）→ `uv run python`（uv 兜底）。

调用 scripts/ 下的脚本时，按四级优先级检测：`.exe`（Windows）→ 无扩展名可执行文件（macOS/Linux）→ `${_PY} .py`（开发环境/uv 环境）。以下每处调用均已内联四级检测逻辑。

---

## 执行流程

### 第零步：生成功能清单（可选）

> 从 Android 源码逆向生成功能清单（feature_tree.json），转换为 Markdown 格式。

#### 0a. 检查已有产物

检查 `<输出目录>/source_analysis/feature_tree.json` 是否已存在：
- **已存在** → 跳到 0f（直接转换）
- **不存在** → 继续 0b（从源码生成）

> 从外部提供 feature_tree.json 路径时（如编排层「从功能清单」入口的 `feature_tree_path`），先将其复制到 `<输出目录>/source_analysis/feature_tree.json` 再跳到 0f——下游第一步消费的是 0f 由 tree_to_checklist 转换出的 `feature_checklist.md`（Markdown），而非 feature_tree.json 本身。

#### 0b. 预处理：生成源码索引和字符串资源

先运行源码索引生成脚本：

```bash
ENTRY="Skills/intent-test/android-source-analysis/scripts/source_index_generator"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <源码目录> <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <源码目录> <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <源码目录> <输出目录>/source_analysis/
fi
```

产出：`source_index.json`（其中包含 `strings_xml_paths` 字段，列出所有 strings.xml 位置）

然后从 `source_index.json` 的 `strings_xml_paths` 中找到默认语言的 strings.xml（路径中 `values/strings.xml` 而非 `values-xx/` 的），传给字符串解析脚本：

```bash
ENTRY="Skills/intent-test/android-source-analysis/scripts/strings_resource_parser"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <strings.xml的实际路径> <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <strings.xml的实际路径> <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <strings.xml的实际路径> <输出目录>/source_analysis/
fi

ENTRY="Skills/intent-test/source-code-feature-extraction/scripts/arrays_resource_parser"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <源码目录> <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <源码目录> <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <源码目录> <输出目录>/source_analysis/
fi
```

产出：`strings_catalog.json` + `arrays_catalog.json`

#### 0c. Phase 1-3：推导功能树骨架

派发 `analyze-android-app` agent：

```
Agent(
  subagent_type: "analyze-android-app",
  prompt: """
    源代码根目录路径: <源码目录>
    输出目录路径: <输出目录>/source_analysis/
    domain_skeletons目录路径: <输出目录>/source_analysis/domain_skeletons/
  """
)
```
产出：`source_overview.json` + `L1_domains.json` + `cross_reference_map.json` + `domain_skeletons/*.json`

**⚠️ 0c 完成性检查**（必须全部通过才继续）：
- `source_overview.json` 存在且非空
- `L1_domains.json` 存在且 l1_domains 数组 ≥ 1 个域
- `cross_reference_map.json` 存在
- `domain_skeletons/` 目录下存在与 L1 域数量相同的 `.json` 文件
- 任一检查失败 → 终止，输出缺失文件清单

#### 0d. Phase 4：按域并行深度提取 L5-L6 功能点

读取 `<输出目录>/source_analysis/L1_domains.json`，获取所有域列表。

读取 `<输出目录>/source_analysis/cross_reference_map.json`，筛选每个域涉及的跨域引用条目。

按域并行派发 `extract-deep-features` agent（并发上限：5 个域同时运行）：

```
Agent(
  subagent_type: "extract-deep-features",
  prompt: """
    domain_name: <L1域名>
    domain_skeleton: |
      <该域骨架 JSON 内容>
    cross_references: |
      <涉及该域的 cross_reference_map 条目>
    source_dir: <源码目录>
    output_dir: <输出目录>/source_analysis/
    source_index_path: <输出目录>/source_analysis/source_index.json
    strings_catalog_path: <输出目录>/source_analysis/strings_catalog.json
  """
)
```

**等待后台 agent 完成**：
- 使用后台派发（`background: true`），等待系统自动通知完成
- ⛔ **禁止反复执行相同的 Bash 命令轮询**（如重复 `ls`/`wc`），否则触发 API 400 错误

每个域 agent 产出：`<输出目录>/source_analysis/<domain_name>_fragment.json`

**⚠️ 每个域 fragment 预校验**（域 agent 返回后立即执行）：
```bash
ENTRY="Skills/intent-test/source-code-feature-extraction/scripts/validate_registry_format"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/<domain_name>_fragment.json
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/<domain_name>_fragment.json
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/<domain_name>_fragment.json
fi
```
- 校验通过 → 继续下一个域
- 校验失败 → 要求该域 agent 修正 fragment，重新校验，最多重试 2 轮。仍失败 → 跳过该域，记录日志

**所有域完成后，编排层合并域片段**：

```bash
ENTRY="Skills/intent-test/source-code-feature-extraction/scripts/merge_domain_fragments"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/
fi
```

合并脚本：拼接所有 `*_fragment.json` 的 entries → 按 (feature_path, name) 去重 → 写入 `functional_registry.json` → 跑 validate_registry_format.py 校验。

产出：`functional_registry.json`

**⚠️ 0d 合并完成性检查**（必须通过才继续）：
- `functional_registry.json` 存在
- entries 数组 ≥ 1 条记录
- 任一检查失败 → 终止，输出错误信息

#### 0d-verify. 提取完整性验证（必须执行）

Agent 提取具有随机性，可能跳过某些文件。用脚本机械清点确定性数据源，发现遗漏后补回。

```bash
ENTRY="Skills/intent-test/source-code-feature-extraction/scripts/extraction_verifier"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" \
      <输出目录>/source_analysis/functional_registry.json \
      <源码目录> \
      <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" \
      <输出目录>/source_analysis/functional_registry.json \
      <源码目录> \
      <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" \
      <输出目录>/source_analysis/functional_registry.json \
      <源码目录> \
      <输出目录>/source_analysis/
fi
```

脚本对比 functional_registry.json 与源码中的 Menu XML items、Preference XML items、ListPreference entries，输出 `extraction_gaps.json`。

**检查结果**：
- 如果 `Total deterministic gaps: 0` → 验证通过，继续 0e
- 如果有缺失 → 读取 `extraction_gaps.json`，派发补回 agent，补回后重新验证。最多重试 2 轮。

#### 0e. Phase 5：机械装配 + 层级验证

```bash
ENTRY="Skills/intent-test/android-source-analysis/scripts/mirror_cross_references"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
fi

ENTRY="Skills/intent-test/android-source-analysis/scripts/tree_statistics"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" none <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" none <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" none <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/
fi

ENTRY="Skills/intent-test/assemble-tree-checklist/scripts/assemble_tree"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
fi

ENTRY="Skills/intent-test/assemble-tree-checklist/scripts/depth_verifier"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
fi
```

**⚠️ 0e 脚本完成性检查**（4个脚本全部执行后必须检查）：
- `feature_tree.json` 存在且非空
- `assembly_report.json` 存在
- `depth_anomalies.json` 存在
- `statistics.json` 存在
- 任一检查失败 → 终止，输出缺失文件清单

**以上4个脚本全部执行且检查通过后**，依次派发（严格串行，禁止并行）：

1. `validate-hierarchy` agent 修正层级（等待完成后再继续）：
```
Agent(
  subagent_type: "validate-hierarchy",
  prompt: """
    feature_tree路径: <输出目录>/source_analysis/feature_tree.json
    domain_skeletons目录路径: <输出目录>/source_analysis/domain_skeletons/
    输出目录路径: <输出目录>/source_analysis/
  """
)
```

**validate-hierarchy 返回后，重新生成 path_trace.json**（因为 validate-hierarchy 可能修改了 feature_tree 中的路径，需要同步更新 path_trace）：

```bash
ENTRY="Skills/intent-test/assemble-tree-checklist/scripts/regenerate_path_trace"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
fi
```

2. `assemble-feature-tree` agent 执行质量自检：
```
Agent(
  subagent_type: "assemble-feature-tree",
  prompt: """
    feature_tree路径: <输出目录>/source_analysis/feature_tree.json
    cross_reference_map路径: <输出目录>/source_analysis/cross_reference_map.json
    输出目录路径: <输出目录>/source_analysis/
    应用名称: <app_name>
  """
)
```

⛔ 禁止将 validate-hierarchy 或 assemble-feature-tree 与 extract-deep-features 并行派发——它们依赖 extract-deep-features 的产出文件 functional_registry.json 以及上述4个机械脚本的产出。

**⚠️ 0e agent 完成性检查**（两个 agent 都返回后必须检查）：
- `hierarchy_corrections.json` 存在
- `feature_tree.json` 存在且非空（assemble-feature-tree 可能覆盖了修正后的版本）
- 任一检查失败 → 终止，输出错误信息

**assemble-feature-tree agent 返回后**，编排层调用 write_excel.py 生成 Excel 功能清单：

```bash
ENTRY="Skills/intent-test/assemble-tree-checklist/scripts/write_excel"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/<app_name>_feature_checklist.xlsx
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/<app_name>_feature_checklist.xlsx
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/<app_name>_feature_checklist.xlsx
fi
```

验证产出：`<输出目录>/source_analysis/<app_name>_feature_checklist.xlsx` 存在且列头为中文（一级模块、二级模块...）。

产出：最终 `feature_tree.json` + `<app_name>_feature_checklist.xlsx`

#### 0f. 转换功能清单

```bash
ENTRY="Skills/intent-test/app-testcase-design/scripts/tree_to_checklist"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/ <源码目录>
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/ <源码目录>
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/ <源码目录>
fi
```

产出：`<输出目录>/source_analysis/feature_checklist.md`

**⚠️ 0f 完成性检查**（必须通过才进入意图生成阶段）：
- `feature_checklist.md` 存在且非空
- `feature_checklist.xlsx` 存在
- 任一检查失败 → 终止，输出错误信息

**自动继续**：功能清单生成完成后自动进入第一步，不暂停等待人工确认。

### 第一步：解析功能清单

1. 读取 `<输出目录>/source_analysis/feature_checklist.md`
2. 按 L1 域分组：提取每个域的 Markdown 表格（层级路径、子功能点、源码位置、控件标识符、交互类型、优先级、依赖）
3. 创建 `<输出目录>/source_analysis/` 目录（如不存在）
4. 初始化 `<输出目录>/source_analysis/intent-manifest.md`：按 feature_checklist.md 中实际检测到的 L1 域动态生成，每域一行，初始状态为 pending

### 第二步：流水线并行生成+验证意图（JSON 格式）

**核心原则：每个域的生成和验证形成流水线，域生成完一个就立即启动验证，不等其他域。**

**并发上限：5 个域同时运行流水线**（即最多 5 个 generator + 5 个 verifier 同时运行）。

#### 2a. 大域拆分

若某个 L1 域的叶路径数 > 100 条，需按 L2 子域拆分为多次 agent 调用。

#### 2b. 流水线执行

将所有 L1 域按顺序分成每批最多 5 个，对每批内的每个域执行流水线：

**阶段 A — 生成**：派发 feature-intent-generator，将 JSON 写入 `<输出目录>/source_analysis/<domain_name>_intents.json`。

⚠️ **domain_checklist 必须通过文件传递，禁止内联嵌入 Agent prompt**。大域的 checklist 可达数百 KB，内联嵌入会导致 Agent 工具调用超过 API 200K 字符限制而报 400 错误。

**步骤 1**：编排层将该域的功能清单 Markdown 子树写入临时文件：
```
<输出目录>/source_analysis/_domain_checklists/<domain_name>_checklist.md
```

**步骤 2**：派发 feature-intent-generator，传递文件路径而非内容：
```
Agent(
  subagent_type: "feature-intent-generator",
  prompt: """
    domain_name: <L1域名>
    domain_checklist_path: <输出目录>/source_analysis/_domain_checklists/<domain_name>_checklist.md
    source_dir: <源码目录>
    output_dir: <输出目录>/source_analysis/
    path_trace_path: <输出目录>/source_analysis/path_trace.json
  """
)
```

⚠️ **生成完成后必须检查**：`<输出目录>/source_analysis/<domain_name>_intents.json` 文件存在且非空。文件不存在 → 终止。

**⚠️ 大域分块写入**：若某域意图总数 > 30 条，feature-intent-generator agent 会自动分块写入 `<domain_name>_chunk_N.json`，然后调用合并脚本生成 `<domain_name>_intents.json`。编排层只需检查最终的 `<domain_name>_intents.json` 是否存在。

**阶段 B — 域级立即验证**（该域生成完成后立即启动，不等其他域）：

```
Agent(
  subagent_type: "feature-verifier",
  prompt: """
    domain_name: <L1域名>
    domain_json_path: <输出目录>/source_analysis/<domain_name>_intents.json
    source_dir: <源码目录>
    skip_setup_cross_check: true
  """
)
```

> 域生成完一个就立即验证一个，但此阶段只验证域内意图质量（steps 准确性、覆盖完整性），**不验证 setup 交叉引用**（因为 setup 全局组尚未验证）。setup 交叉检查和级联处理在第四步完成。

#### 2c. 合并结果为完整 JSON

所有域的流水线完成后，调用合并脚本：

```bash
ENTRY="Skills/intent-test/app-testcase-design/scripts/merge_domain_intents"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/ <源码目录>
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/ <源码目录>
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/ <源码目录>
fi
```

合并脚本自动完成：读取所有 `<domain>_intents.json` → 合并 4 个数组 → 分配全局 id → 替换占位符 → 写入 `test_intents.json`。

更新 `<输出目录>/source_analysis/intent-manifest.md`：每域记录意图数、自检状态。

⚠️ **合并完成性检查**：`test_intents.json` 存在且 total > 0。

### 第三步：全局检查（基于 JSON）

1. **域覆盖率**：所有 L1 域是否都处理了？
2. **功能清单覆盖率**：遍历 JSON 中所有 intent 的 feature_path，与功能清单叶路径对比，列出缺失的路径
3. **枚举覆盖率校验**：对于功能清单中每个有枚举选项的控件，检查 JSON 中是否每个值都有对应意图
4. **blocked 汇总**：从 JSON 的 blocked_intents 数组汇总
5. **全局重复检查**：遍历 independent_intents 和 dependent_intents 的 steps 字段，去重
6. **setup 覆盖完整**：每个 dependent_intent 的 depends_on_setup 占位符格式为 `SET_placeholder_序号`（无非法变体）；每个 setup_intent 有至少 1 个 dependent 引用它
7. **总量**：从 JSON 的 statistics 字段取值

若第 2 或第 3 项发现缺失，需回到第二步对缺失的域/枚举值补生成意图。

### 第四步：setup 全局验证 + 交叉检查

域的意图质量验证已在第二步流水线中完成（域内 steps 准确性、覆盖完整性）。此步骤处理：

1. **setup 全局验证**（先执行，域验证依赖其结果）：

⚠️ **setup/dependent 意图通过文件传递，禁止内联嵌入 Agent prompt**。

```
Agent(
  subagent_type: "feature-verifier",
  prompt: """
    domain_name: __setup__
    domain_json_path: <输出目录>/source_analysis/test_intents.json
    source_dir: <源码目录>
    output_dir: <输出目录>/source_analysis/
  """
)
```

feature-verifier 用 Read 工具读取 `test_intents.json`，从中提取 `setup_intents` 和 `dependent_intents` 数组进行验证。

2. **域级 setup 交叉检查**：将第二步域验证结果中涉及 setup 引用的部分，基于已验证的 setup 正确性进行交叉检查
3. **级联删除**：若某个 setup_intent 被删除，遍历所有 dependent_intent，将引用该 setup 的 dependent 标记为 `BLOCKED: setup_deleted`，移入 blocked_intents
4. **合并修复结果**：所有 verifier 返回后，调用合并脚本将修复结果写回 test_intents.json：

```bash
ENTRY="Skills/intent-test/app-testcase-design/scripts/apply_verifier_fixes"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/
fi
```

脚本自动完成：读取所有 `<domain>_verified_intents.json` → 按域匹配替换 test_intents.json 中对应 intents → 重新计算 statistics → 写回。

验证完成后，流程结束。

---

## 意图输出格式（JSON）

输出文件：`<输出目录>/source_analysis/test_intents.json`

JSON 结构包含 4 个意图数组 + 统计信息：

```json
{
  "app_package_name": "org.videolan.vlc",
  "statistics": {
    "total": 120,
    "independent": 80,
    "setup": 5,
    "dependent": 30,
    "blocked": 5,
    "function_points": 71
  },
  "independent_intents": [
    {
      "id": "INT001",
      "steps": "在当前应用内，...，预期结果...",
      "source_file": "app/src/main/java/.../HomeFragment.kt",
      "raw_identifier": "btn_logout",
      "feature_path": "我的>账户>退出登录",
      "domain": "我的"
    }
  ],
  "setup_intents": [ ... ],
  "dependent_intents": [ ... ],
  "blocked_intents": [ ... ]
}
```

**分组逻辑**：
- **independent_intents**：无前置条件，或非持久化前置（内嵌在 steps 中）。每条重启独立执行。
- **setup_intents**：持久化前置条件建立（数据创建/配置设置）。只做一次，重启后数据仍在。
- **dependent_intents**：依赖 setup_intent 的持久化数据/配置。每条重启独立执行，但依赖 setup 已建立的持久化状态。
- **blocked_intents**：无法执行的意图（外部依赖、无法验证的预期结果）。

> 派发 `feature-intent-generator` agent 时，必须在 prompt 中包含 JSON 格式要求和分组逻辑说明。

### 追溯链起点声明

`test_intents.json` 是端到端追溯链的**起点**：每条意图携带 `id`/`source_file`/`raw_identifier`/`feature_path`/`domain` 5 个平铺字段——`id`（INTxxx/SETxxx/BLKxxx）是全局追溯主键，`source_file` 指向该意图关联的 Android 源码相对路径（后续所有阶段透传的源头）。下游阶段3-5 将这 5 个字段聚合为 task 报告顶层 `intent_metadata` 块逐级透传，最终使鸿蒙端报告能反查 Android 源码位置。

**与下游 skill 衔接**：`test_intents.json` 必须保持 .json 格式喂入下游（android-test-execution / a2h 编排层），**禁止转 .txt**——转 .txt 会丢失全部追溯字段，使追溯链从起点断裂。

## 硬性约束规则
1. **完全忠于源码**：Agent 生成的意图必须来源于功能清单 + 源码
2. **功能清单为覆盖目标**：功能清单的每条叶路径都必须有对应意图
3. **步骤顺序**：逐域处理，可分批并行（每批最多 5 个 agent），大域按 L2 子域拆分
4. **前置条件分流**：持久化前置抽到 setup_intent，非持久化内嵌 steps，无法内嵌归入 blocked

## 兜底处理规则
1. 若 `source_analysis/feature_tree.json` 不存在：进入第零步 0b 生成
2. 若 `source_analysis/feature_checklist.md` 不存在但 `feature_tree.json` 存在：运行转换脚本
3. 若 source_analysis/ 目录不存在：自动创建
4. 若某个域的源码文件找不到：标注跳过原因，继续处理其他域
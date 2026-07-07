---
name: testcase-gen
title: 测试意图自动生成（基于功能清单，端到端）
description: 基于已有功能清单（feature_checklist.md）生成测试意图（test_intents.json）。完整流水线：解析功能清单按 L1 域分组 → 逐域并行派发 feature-intent-generator 生成 JSON 意图 → 域级立即验证 → 合并结果 → 全局检查 → setup 全局验证 + 交叉检查 + 级联删除。按前置条件持久化特性分流为 independent/setup/dependent/blocked 四组。用户说"生成测试意图""生成 test_intents"时触发。
---

## 编排定位

Pipeline 层，负责路由和调度。意图生成按以下步骤执行：
- **第一步**：解析功能清单，准备域映射——自动完成
- **第二步**：逐 L1 域派发 `feature-intent-generator`，生成 JSON 格式意图——自动完成
- **第三步**：合并 JSON + 全局检查——自动完成
- **第四步**：自动执行验证——自动完成
- **第五步**：翻译英文产物——test_intents.json → test_intents_en.json

所有产物保存在 `<输出目录>/source_analysis/` 目录中。

## 前置条件

⚠️ **本 skill 依赖功能清单产物**。执行前必须确认以下文件已存在：
- `<输出目录>/source_analysis/feature_checklist.md`（由 `feature-checklist-gen` skill 生成）
- `<输出目录>/source_analysis/feature_tree.json`（由 `feature-checklist-gen` skill 生成）
- `<输出目录>/source_analysis/path_trace.json`（由 `feature-checklist-gen` skill 生成）

**如果前置文件缺失** → 终止，输出明确错误信息："功能清单缺失，请先执行 feature-checklist-gen skill 生成功能清单。缺失文件：XXX"

## 输出路径约束（⚠️ 执行前必须确认）

**硬性规则**：源码目录和输出目录必须严格分离，所有输出必须存放在 `test_pipeline_outputs/source_analysis/` 目录中。

| 输出文件 | 路径 |
|----------|------|
| 测试意图 | `<cwd>/test_pipeline_outputs/source_analysis/test_intents.json` |
| 意图清单 | `<cwd>/test_pipeline_outputs/source_analysis/intent-manifest.md` |

**⚠️ 执行前必做**：
1. **先确定 `<输出目录>` 路径**，再开始任何操作。
2. **源码目录 ≠ 输出目录**。源码目录是只读的，输出目录是写入的。
3. 独立调用时，`<输出目录>` = `<cwd>/test_pipeline_outputs/`，所有产物写入 `<输出目录>/source_analysis/`。被编排层调用时，使用编排层传入的路径。

## 强制触发场景
1. 给定源码目录 + 已有功能清单，生成测试意图
2. 给定功能清单路径，生成测试意图

## 禁用场景
1. 无功能清单 → 无法执行（先运行 `feature-checklist-gen`）
2. 无源码目录 → 无法执行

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

将所有 L1 域按顺序分成每批最多 5 个，对每批内的每个域执行流水线（后端可并行调度，单进程时按顺序串行处理每个域）。

⚠️ **domain_checklist 必须通过文件传递，禁止内联嵌入子任务指令**。大域的 checklist 可达数百 KB，内联嵌入会导致工具调用超过 API 200K 字符限制而报 400 错误。

**步骤 1**：编排层将该域的功能清单 Markdown 子树写入临时文件：
```
<输出目录>/source_analysis/_domain_checklists/<domain_name>_checklist.md
```

<!-- PARALLEL_TASK:{"id":"2b-generate-intents","domains_file":"<输出目录>/source_analysis/L1_domains.json","max_concurrency":5,"output_pattern":"<输出目录>/source_analysis/{{domain_name}}_intents.json"} -->
**阶段 A — 角色：feature-intent-generator（测试意图生成器）**

对每个 L1 域执行以下子任务：

**子任务输入参数**（占位符由后端替换，单进程时由编排层内联填充）：
- `domain_name`: 当前域名称
- `domain_checklist_path`: `<输出目录>/source_analysis/_domain_checklists/<domain_name>_checklist.md`
- `source_dir`: `<源码目录>`
- `output_dir`: `<输出目录>/source_analysis/`
- `path_trace_path`: `<输出目录>/source_analysis/path_trace.json`

**子任务执行步骤**：
1. 用 Read 工具读取 `domain_checklist_path` 文件（该域的功能清单 Markdown 子树）
2. 用 Read 工具读取 `path_trace_path` 文件（功能路径映射）
3. 遍历该域功能清单的每个叶路径，结合源码分析交互类型
4. 为每个功能点生成测试意图 JSON：{feature_path, steps, source_file, raw_identifier, interaction_type, priority, depends_on}
5. 按前置条件分流：independent（无前置/非持久化前置内嵌 steps）、setup（持久化前置建立）、dependent（依赖 setup）、blocked（无法执行）
6. 将该域意图写入 `<输出目录>/source_analysis/<domain_name>_intents.json`

**输出产物**：`<输出目录>/source_analysis/<domain_name>_intents.json`
<!-- /PARALLEL_TASK -->

⚠️ **生成完成后必须检查**：`<输出目录>/source_analysis/<domain_name>_intents.json` 文件存在且非空。文件不存在 → 终止。

**⚠️ 大域分块写入**：若某域意图总数 > 30 条，需自动分块写入 `<domain_name>_chunk_N.json`，然后调用合并脚本生成 `<domain_name>_intents.json`：
```bash
ENTRY="Skills/android-analysis/testcase-gen/scripts/merge_intent_chunks"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/ <domain_name>
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/ <domain_name>
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/ <domain_name>
fi
```
编排层只需检查最终的 `<domain_name>_intents.json` 是否存在。

<!-- PARALLEL_TASK:{"id":"2b-verify-intents","domains_file":"<输出目录>/source_analysis/L1_domains.json","max_concurrency":5,"output_pattern":"<输出目录>/source_analysis/{{domain_name}}_verified_intents.json","depends_on":"2b-generate-intents"} -->
**阶段 B — 角色：feature-verifier（意图质量验证器）** — 域级立即验证（该域生成完成后立即执行，不等其他域）

对每个已生成意图的 L1 域执行以下子任务：

**子任务输入参数**（占位符由后端替换，单进程时由编排层内联填充）：
- `domain_name`: 当前域名称
- `domain_json_path`: `<输出目录>/source_analysis/<domain_name>_intents.json`
- `source_dir`: `<源码目录>`
- `skip_setup_cross_check`: true

**子任务执行步骤**：
1. 用 Read 工具读取 `domain_json_path` 文件（该域的意图 JSON）
2. 逐条验证意图质量：steps 准确性、预期结果可验证性、feature_path 覆盖完整性
3. 对照源码验证 raw_identifier 和 source_file 是否存在
4. 检查枚举选项覆盖（如有枚举控件，每个值是否有对应意图）
5. 修正质量问题，将验证后的意图写入 `<输出目录>/source_analysis/<domain_name>_verified_intents.json`

**输出产物**：`<输出目录>/source_analysis/<domain_name>_verified_intents.json`
<!-- /PARALLEL_TASK -->

**⚠️ 串行兜底**：如果当前 coding agent 不支持并行调度，对 `L1_domains.json` 中的每个域**顺序循环执行**阶段 A → 阶段 B（生成完一个域立即验证一个），再处理下一个域。此阶段只验证域内意图质量，**不验证 setup 交叉引用**（因为 setup 全局组尚未验证）。setup 交叉检查和级联处理在第四步完成。

#### 2c. 合并结果为完整 JSON

所有域的流水线完成后，调用合并脚本：

```bash
ENTRY="Skills/android-analysis/testcase-gen/scripts/merge_domain_intents"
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

⚠️ **setup/dependent 意图通过文件传递，禁止内联嵌入子任务指令**。

**角色：feature-verifier（意图质量验证器）** — setup 全局验证：

你现在作为意图质量验证器，执行 setup 全局验证任务：

**输入参数**：
- `domain_name`: `__setup__`
- `domain_json_path`: `<输出目录>/source_analysis/test_intents.json`
- `source_dir`: `<源码目录>`
- `output_dir`: `<输出目录>/source_analysis/`

**执行步骤**：
1. 用 Read 工具读取 `test_intents.json`，从中提取 `setup_intents` 和 `dependent_intents` 数组
2. 验证每个 setup_intent 的 steps 准确性和持久化特性（数据/配置是否重启后仍存在）
3. 验证每个 dependent_intent 的 `depends_on_setup` 占位符是否指向有效的 setup_intent
4. 检查 setup 覆盖完整性：每个 setup_intent 是否有至少 1 个 dependent 引用它
5. 修正质量问题，将验证结果写入 `<输出目录>/source_analysis/__setup___verified_intents.json`

**输出产物**：`<输出目录>/source_analysis/__setup___verified_intents.json`

2. **域级 setup 交叉检查**：将第二步域验证结果中涉及 setup 引用的部分，基于已验证的 setup 正确性进行交叉检查
3. **级联删除**：若某个 setup_intent 被删除，遍历所有 dependent_intent，将引用该 setup 的 dependent 标记为 `BLOCKED: setup_deleted`，移入 blocked_intents
4. **合并修复结果**：setup 验证完成后，调用合并脚本将修复结果写回 test_intents.json：

```bash
ENTRY="Skills/android-analysis/testcase-gen/scripts/apply_verifier_fixes"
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

### 第五步. 翻译英文产物

⛔ **必须执行**：第四步验证完成后，必须继续执行本阶段。不可跳过。

查找 test_intents.json 的实际位置（可能在 `<输出目录>/source_analysis/` 或 `<输出目录>/testcase_design/`），调用翻译脚本将所有自然语言字段（steps、feature_path、domain、description、reason）翻译为英文，输出 `test_intents_en.json` 到同目录。

```bash
ENTRY="Skills/android-analysis/testcase-gen/scripts/translate_intents"
# 查找 test_intents.json 的实际位置
INTENTS_FILE=""
for d in "<输出目录>/source_analysis" "<输出目录>/testcase_design"; do
    if [ -f "$d/test_intents.json" ]; then
        INTENTS_FILE="$d/test_intents.json"
        break
    fi
done
if [ -z "$INTENTS_FILE" ]; then
    echo "WARNING - test_intents.json not found, skipping translation"
else
    OUT_DIR=$(dirname "$INTENTS_FILE")
    if [ -f "${ENTRY}.exe" ]; then
        "${ENTRY}.exe" "$INTENTS_FILE" "$OUT_DIR"
    elif [ -x "${ENTRY}" ]; then
        "${ENTRY}" "$INTENTS_FILE" "$OUT_DIR"
    else
        "${_PY}" "${ENTRY}.py" "$INTENTS_FILE" "$OUT_DIR"
    fi
fi
```

脚本自动完成：读取 test_intents.json → 收集所有自然语言字段 → 分批调用 LLM API 翻译 → 输出 test_intents_en.json（同目录）。

**⚠️ 第五步完成性检查**：
- `test_intents_en.json` 存在且非空
- 任一检查失败 → 输出警告，但不阻塞流程结束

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

> 执行 feature-intent-generator 子任务时，必须包含 JSON 格式要求和分组逻辑说明。

### 追溯链起点声明

`test_intents.json` 是端到端追溯链的**起点**：每条意图携带 `id`/`source_file`/`raw_identifier`/`feature_path`/`domain` 5 个平铺字段——`id`（INTxxx/SETxxx/BLKxxx）是全局追溯主键，`source_file` 指向该意图关联的 Android 源码相对路径（后续所有阶段透传的源头）。下游阶段3-5 将这 5 个字段聚合为 task 报告顶层 `intent_metadata` 块逐级透传，最终使鸿蒙端报告能反查 Android 源码位置。

**与下游 skill 衔接**：`test_intents.json` 必须保持 .json 格式喂入下游（android-test-execution / a2h 编排层），**禁止转 .txt**——转 .txt 会丢失全部追溯字段，使追溯链从起点断裂。

## 硬性约束规则
1. **完全忠于源码**：Agent 生成的意图必须来源于功能清单 + 源码
2. **功能清单为覆盖目标**：功能清单的每条叶路径都必须有对应意图
3. **步骤顺序**：逐域处理，可分批并行（每批最多 5 个 agent），大域按 L2 子域拆分
4. **前置条件分流**：持久化前置抽到 setup_intent，非持久化内嵌 steps，无法内嵌归入 blocked

---
name: feature-checklist-gen
title: Android 功能清单生成（源码逆向，端到端）
description: 从 Android 源码逆向生成功能树（feature_tree.json），转换为 Markdown 功能清单（feature_checklist.md）和 Excel 功能清单。完整流水线：预处理源码索引和字符串资源 → 推导 L1-L4 功能树骨架 → 深度提取 L5-L6 功能点 → 机械装配 + 层级验证 → 转换为功能清单。用户说"生成功能清单""生成控件清单""生成 feature_checklist"时触发。
---

## 编排定位

Pipeline 层，负责从 Android 源码逆向生成功能清单。按以下阶段执行：
- **阶段 0b**：预处理——生成源码索引和字符串资源
- **阶段 0c**：Phase 1-3——推导 L1-L4 功能树骨架
- **阶段 0d**：Phase 4——按域并行深度提取 L5-L6 功能点
- **阶段 0e**：Phase 5——机械装配 + 层级验证
- **阶段 0f**：转换功能清单——feature_tree.json → feature_checklist.md + Excel
- **阶段 0g**：翻译英文产物——feature_tree.json → feature_tree_en.json

所有产物保存在 `<输出目录>/source_analysis/` 目录中。

## 输出路径约束（⚠️ 执行前必须确认）

**硬性规则**：源码目录和输出目录必须严格分离，所有输出必须存放在 `test_pipeline_outputs/source_analysis/` 目录中。

| 输出文件 | 路径 |
|----------|------|
| 功能树 | `<cwd>/test_pipeline_outputs/source_analysis/feature_tree.json` |
| 功能清单 | `<cwd>/test_pipeline_outputs/source_analysis/feature_checklist.md` |
| Excel 功能清单 | `<cwd>/test_pipeline_outputs/source_analysis/<app_name>_feature_checklist.xlsx` |

**⚠️ 执行前必做**：
1. **先确定 `<输出目录>` 路径**，再开始任何操作。不要在推导过程中随意选择输出路径。
2. **源码目录 ≠ 输出目录**。源码目录是只读的（只读取源码文件），输出目录是写入的（所有产出文件写入此处）。禁止在源码目录内创建任何文件或子目录。
3. 独立调用时，`<输出目录>` = `<cwd>/test_pipeline_outputs/`，所有产物写入 `<输出目录>/source_analysis/`。被编排层调用时，使用编排层传入的路径。

## 强制触发场景
1. 给定源码目录，生成功能清单
2. 给定源码目录 + 已有 feature_tree.json，转换为功能清单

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

### 0a. 检查已有产物

检查 `<输出目录>/source_analysis/feature_tree.json` 是否已存在：
- **已存在** → 跳到 0f（直接转换）
- **不存在** → 继续 0b（从源码生成）

> 从外部提供 feature_tree.json 路径时（如编排层「从功能清单」入口的 `feature_tree_path`），先将其复制到 `<输出目录>/source_analysis/feature_tree.json` 再跳到 0f。

### 0b. 预处理：生成源码索引和字符串资源

先运行源码索引生成脚本：

```bash
ENTRY="Skills/android-analysis/android-source-analysis/scripts/source_index_generator"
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
ENTRY="Skills/android-analysis/android-source-analysis/scripts/strings_resource_parser"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <strings.xml的实际路径> <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <strings.xml的实际路径> <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <strings.xml的实际路径> <输出目录>/source_analysis/
fi

ENTRY="Skills/android-analysis/source-code-feature-extraction/scripts/arrays_resource_parser"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <源码目录> <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <源码目录> <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <源码目录> <输出目录>/source_analysis/
fi
```

产出：`strings_catalog.json` + `arrays_catalog.json`

### 0c. Phase 1-3：推导功能树骨架

**角色：analyze-android-app（Android 工程概览分析器）**

你现在作为 Android 工程概览分析器，执行 Phase 1-3：推导功能树骨架。

**任务**：
1. 扫描源码目录，识别模块结构、入口 Activity、主要功能域
2. 推导 L1 域（顶层功能域）和 L2-L4 骨架（子层级路径）
3. 生成跨域引用映射（cross_reference_map）
4. 为每个 L1 域生成 domain_skeleton JSON

**输入参数**：
- 源代码根目录路径: `<源码目录>`
- 输出目录路径: `<输出目录>/source_analysis/`
- domain_skeletons 目录路径: `<输出目录>/source_analysis/domain_skeletons/`

**输出产物**：
- `source_overview.json`（工程概览：包名、模块、入口、技术栈）
- `L1_domains.json`（L1 域列表数组）
- `cross_reference_map.json`（跨域引用映射）
- `domain_skeletons/*.json`（每个 L1 域一个骨架文件，含 L2-L4 层级路径）

**⚠️ 0c 完成性检查**（必须全部通过才继续）：
- `source_overview.json` 存在且非空
- `L1_domains.json` 存在且 l1_domains 数组 ≥ 1 个域
- `cross_reference_map.json` 存在
- `domain_skeletons/` 目录下存在与 L1 域数量相同的 `.json` 文件
- 任一检查失败 → 终止，输出缺失文件清单

### 0d. Phase 4：按域并行深度提取 L5-L6 功能点

读取 `<输出目录>/source_analysis/L1_domains.json`，获取所有域列表。

读取 `<输出目录>/source_analysis/cross_reference_map.json`，筛选每个域涉及的跨域引用条目。

<!-- PARALLEL_TASK:{"id":"0d-extract-deep-features","domains_file":"<输出目录>/source_analysis/L1_domains.json","max_concurrency":5,"output_pattern":"<输出目录>/source_analysis/{{domain_name}}_fragment.json"} -->
**角色：extract-deep-features（深度功能提取器）**

对每个 L1 域执行以下子任务（后端可并行调度，单进程时按顺序串行处理每个域）：

**子任务输入参数**（占位符由后端替换，单进程时由编排层内联填充）：
- `domain_name`: 当前域名称
- `domain_skeleton`: 该域骨架 JSON 内容（从 `domain_skeletons/<domain_name>.json` 读取）
- `cross_references`: 涉及该域的 cross_reference_map 条目
- `source_dir`: `<源码目录>`
- `output_dir`: `<输出目录>/source_analysis/`
- `source_index_path`: `<输出目录>/source_analysis/source_index.json`
- `strings_catalog_path`: `<输出目录>/source_analysis/strings_catalog.json`

**子任务执行步骤**：
1. 读取该域的 domain_skeleton JSON，理解 L2-L4 层级路径
2. 读取 source_index.json 定位该域涉及的源码文件
3. 读取 strings_catalog.json 获取字符串资源映射
4. 逐个源码文件深度分析，提取 L5-L6 功能点（叶子节点）
5. 为每个功能点生成 entry：{feature_path, name, source_file, raw_identifier, interaction_type, priority}
6. 将所有 entries 写入 `<输出目录>/source_analysis/<domain_name>_fragment.json`

**输出产物**：`<输出目录>/source_analysis/<domain_name>_fragment.json`
<!-- /PARALLEL_TASK -->

**⚠️ 串行兜底**：如果当前 coding agent 不支持并行调度，对 `L1_domains.json` 中的每个域**顺序循环执行**上述子任务。每完成一个域立即校验，再处理下一个域。

每个域产出：`<输出目录>/source_analysis/<domain_name>_fragment.json`

**⚠️ 每个域 fragment 预校验**（每个域子任务完成后立即执行）：
```bash
ENTRY="Skills/android-analysis/source-code-feature-extraction/scripts/validate_registry_format"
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
ENTRY="Skills/android-analysis/source-code-feature-extraction/scripts/merge_domain_fragments"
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

### 0d-verify. 提取完整性验证（必须执行）

Agent 提取具有随机性，可能跳过某些文件。用脚本机械清点确定性数据源，发现遗漏后补回。

```bash
ENTRY="Skills/android-analysis/source-code-feature-extraction/scripts/extraction_verifier"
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
- 如果有缺失 → 读取 `extraction_gaps.json`，对缺失项补回提取，补回后重新验证。最多重试 2 轮。

### 0e. Phase 5：机械装配 + 层级验证

```bash
ENTRY="Skills/android-analysis/android-source-analysis/scripts/mirror_cross_references"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
fi

ENTRY="Skills/android-analysis/android-source-analysis/scripts/tree_statistics"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" none <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" none <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" none <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/
fi

ENTRY="Skills/android-analysis/assemble-tree-checklist/scripts/assemble_tree"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/functional_registry.json <输出目录>/source_analysis/domain_skeletons/ <输出目录>/source_analysis/cross_reference_map.json <输出目录>/source_analysis/
fi

ENTRY="Skills/android-analysis/assemble-tree-checklist/scripts/depth_verifier"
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

**以上4个脚本全部执行且检查通过后**，依次执行以下两个子任务（严格串行，禁止并行）：

1. **角色：validate-hierarchy（层级修正器）** — 修正功能树层级（等待完成后再继续）：

你现在作为层级修正器，执行以下任务：

**输入参数**：
- feature_tree 路径: `<输出目录>/source_analysis/feature_tree.json`
- domain_skeletons 目录路径: `<输出目录>/source_analysis/domain_skeletons/`
- 输出目录路径: `<输出目录>/source_analysis/`

**执行步骤**：
1. 读取 feature_tree.json，检查 L1-L6 层级深度是否符合规范
2. 读取 domain_skeletons/*.json，对比骨架路径与实际功能树路径
3. 检测层级异常：路径断裂、层级跳跃、重复路径、孤儿节点
4. 修正异常：调整路径、补齐缺失中间层级、移除孤儿节点
5. 将修正记录写入 `hierarchy_corrections.json`
6. 更新 `feature_tree.json`（如需修正）

**输出产物**：`<输出目录>/source_analysis/hierarchy_corrections.json` + 更新后的 `feature_tree.json`

**validate-hierarchy 完成后，重新生成 path_trace.json**（因为层级修正可能修改了 feature_tree 中的路径，需要同步更新 path_trace）：

```bash
ENTRY="Skills/android-analysis/assemble-tree-checklist/scripts/regenerate_path_trace"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
fi
```

2. **角色：assemble-feature-tree（功能树质量自检器）** — 执行功能树质量自检：

你现在作为功能树质量自检器，执行以下任务：

**输入参数**：
- feature_tree 路径: `<输出目录>/source_analysis/feature_tree.json`
- cross_reference_map 路径: `<输出目录>/source_analysis/cross_reference_map.json`
- 输出目录路径: `<输出目录>/source_analysis/`
- 应用名称: `<app_name>`

**执行步骤**：
1. 读取 feature_tree.json，检查功能树完整性
2. 读取 cross_reference_map.json，验证跨域引用是否在功能树中正确体现
3. 检查命名规范：功能名称是否语义化（禁止类名/资源ID）
4. 检查路径一致性：feature_path 与 domain_skeleton 是否对齐
5. 检查叶子节点覆盖率：functional_registry entries 是否都在功能树中
6. 如有质量问题，修正 feature_tree.json
7. 将自检报告写入 `quality_report.json`

**输出产物**：`<输出目录>/source_analysis/quality_report.json` + 更新后的 `feature_tree.json`

⛔ 禁止将层级修正或质量自检与 0d 的深度提取并行——它们依赖 extract-deep-features 的产出文件 functional_registry.json 以及上述4个机械脚本的产出。

**⚠️ 0e 子任务完成性检查**（两个子任务都完成后必须检查）：
- `hierarchy_corrections.json` 存在
- `feature_tree.json` 存在且非空（质量自检可能覆盖了修正后的版本）
- 任一检查失败 → 终止，输出错误信息

**质量自检完成后**，编排层调用 write_excel.py 生成 Excel 功能清单：

```bash
ENTRY="Skills/android-analysis/assemble-tree-checklist/scripts/write_excel"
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

### 0f. 转换功能清单

```bash
ENTRY="Skills/android-analysis/feature-checklist-gen/scripts/tree_to_checklist"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/ <源码目录>
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/ <源码目录>
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/ <源码目录>
fi
```

产出：`<输出目录>/source_analysis/feature_checklist.md`

**⚠️ 0f 完成性检查**（必须通过才算功能清单生成完成）：
- `feature_checklist.md` 存在且非空
- `feature_checklist.xlsx` 存在
- 任一检查失败 → 终止，输出错误信息

### 0g. 翻译英文产物

⛔ **必须执行**：0f 完成性检查通过后，必须继续执行本阶段。

读取 `<输出目录>/source_analysis/feature_tree.json`，调用翻译脚本将所有功能名称翻译为英文，输出 `<输出目录>/source_analysis/feature_tree_en.json`。

```bash
ENTRY="Skills/android-analysis/feature-checklist-gen/scripts/translate_tree"
if [ -f "${ENTRY}.exe" ]; then
    "${ENTRY}.exe" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
elif [ -x "${ENTRY}" ]; then
    "${ENTRY}" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
else
    "${_PY}" "${ENTRY}.py" <输出目录>/source_analysis/feature_tree.json <输出目录>/source_analysis/
fi
```

脚本自动完成：读取 feature_tree.json → 收集所有 name 字段 → 分批调用 LLM API 翻译 → 输出 feature_tree_en.json（同目录）。

**⚠️ 0g 完成性检查**（必须通过才算功能清单生成完成）：
- `feature_tree_en.json` 存在且非空
- 任一检查失败 → 输出警告，但不阻塞流程结束

---

## 输出产物

| 文件 | 说明 |
|------|------|
| `<输出目录>/source_analysis/feature_tree.json` | 完整功能树（JSON，中文） |
| `<输出目录>/source_analysis/feature_tree_en.json` | 完整功能树（JSON，英文） |
| `<输出目录>/source_analysis/feature_checklist.md` | Markdown 功能清单 |
| `<输出目录>/source_analysis/<app_name>_feature_checklist.xlsx` | Excel 功能清单 |
| `<输出目录>/source_analysis/functional_registry.json` | 功能注册表（中间产物） |
| `<输出目录>/source_analysis/L1_domains.json` | L1 域列表 |
| `<输出目录>/source_analysis/cross_reference_map.json` | 跨引用映射 |
| `<输出目录>/source_analysis/domain_skeletons/*.json` | 各域骨架 |

## 硬性约束规则
1. **完全忠于源码**：功能树必须来源于源码逆向推导
2. **源码只读**：禁止修改源码目录下的任何文件
3. **渐进式探索**：先概览再深入，不要一次性读完所有文件
4. **功能命名铁律**：使用语义名称，禁止使用代码类名或资源 ID 作为功能名

## 兜底处理规则
1. 若 `source_analysis/feature_tree.json` 不存在：进入 0b 生成
2. 若 `source_analysis/feature_checklist.md` 不存在但 `feature_tree.json` 存在：运行转换脚本
3. 若 source_analysis/ 目录不存在：自动创建
4. 若某个域的源码文件找不到：标注跳过原因，继续处理其他域

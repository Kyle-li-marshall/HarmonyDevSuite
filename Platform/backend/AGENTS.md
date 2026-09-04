# HarmonyAINativeSUITE (Suite) — Agent Instructions

You are working in a project that has **HarmonyAINativeSUITE (Suite)** installed.
Suite is a local tool for HarmonyOS migration, evaluation, and testing.
It provides a CLI (`./suite`) that you can call to perform structured workflows.

## When to Use Suite CLI

Use Suite CLI when the user asks you to:
- Migrate an Android project to HarmonyOS (鸿蒙/KMP)
- Analyze or fix HarmonyOS DFX issues (crash, jscrash, etc.)
- Evaluate or review a HarmonyOS/Android project
- Generate migration reports or compliance checks
- Perform any HarmonyOS development task that has a predefined workflow

Do NOT use Suite CLI for:
- General coding tasks unrelated to HarmonyOS
- Simple file edits or git operations
- Tasks the user asks you to do directly (not via a Suite workflow)

## How to Use Suite CLI

All commands support `--json` for structured output. **Always use `--json`**
when calling programmatically.

### Step 1: Discover Available Scenarios

```bash
./suite --json scenario list
```

This returns a list of scenarios. Each scenario has an `id`, `name`,
`description`, `supported_agents`, and `inputs`.

### Step 2: Inspect a Scenario

```bash
./suite --json scenario show <scenario_id>
```

This returns the full scenario definition: pipeline inputs, nodes, outputs,
and gates. Use this to understand what inputs are required.

### Step 3: Create a Task

```bash
./suite --json task create \
  --scenario <scenario_id> \
  --agent <agent_name> \
  --source <android_project_path> \
  --target <output_path>
```

**Required parameters:**
- `--scenario`: scenario ID from step 1
- `--agent`: your agent name (e.g., `opencode`, `jiuwenswarm`, `deveco-coder`)
- `--source`: path to the source Android/HarmonyOS project
- `--target`: path to the output directory

**Optional parameters:**
- `--device`: device serial number (for device-related scenarios)
- `--nodes`: comma-separated node IDs to run a subset
- `--input key=value`: additional workflow inputs (repeatable)
- `--language`: report language, `zh` (default) or `en`

The response contains `data.task_id` — extract this for the next steps.

### Step 4: Start the Task

```bash
./suite task start <task_id> --timeout 3600
```

This starts the task and blocks until completion (or timeout).
Stdout streams in real-time. Exit code 0 = success, 1 = failure.

Alternatively, start without following and poll status:
```bash
./suite task start <task_id> --no-follow
./suite --json task status <task_id>  # poll until status is terminal
```

### Step 5: Check Results

```bash
# Get task status and node progress
./suite --json task status <task_id>

# List all artifacts (output files)
./suite --json task artifacts <task_id>

# Read a specific node's stdout
./suite --json task stdout <task_id> <node_id> --lines 100
```

Artifacts are returned with relative paths from the task directory.
Read the task directory path from `task status` output.

### Step 6: Resume on Failure (Optional)

```bash
./suite task resume <task_id>
```

This retries from the failed node, skipping successful nodes.

## Available Scenarios

| ID | Name | Description |
| --- | --- | --- |
| `d2c-figma-to-arkui` | Figma to ArkUI | 输入Figma链接，输出ArkUI工程 |
| `d2c-figma-to-composeui` | Figma to ComposeUI | 输入Figma设计稿+壳工程，输出ComposeUI工程 |
| `dfx-cold-start` | 冷启动优化分析 | 输入包名/应用名（Skill自动抓取冷启动trace）或直接提供已抓取的trace文件，自动分析启动各阶段耗时、定位瓶颈... |
| `dfx-memory-peak` | 内存峰值与归因分析 | 输入包名/应用名，Skill自动以事件模式抓取60秒内存数据，分析内存峰值、归因分配热点、检测内存泄漏并输出分析报告 |
| `dfx-trace-convert` | Trace文件转换db格式 | 将鸿蒙 HarmonyOS trace 文件（.htrace、.ftrace）通过 trace_streamer 转换为... |
| `dfx-appfreeze` | AppFreeze问题分析 | 输入AppFreeze冻屏/卡死故障日志文件，自动排除整机异常，分析线程堆栈/Binder/EventHandler，定... |
| `dfx-arkts-oom` | ArkTS OOM问题分析 | 输入内存快照(.rawheap/.heapsnapshot)或快照目录，自动诊断JS内存泄漏并输出报告 |
| `dfx-arkts-oom-source` | ArkTS OOM问题分析（可结合源码） | 输入内存快照(.rawheap/.heapsnapshot)或快照目录，基于引用链分析进行七阶段诊断（含源码AST解析、... |
| `dfx-cppcrash` | CPP Crash问题分析 | 输入CppCrash故障日志文件，自动分析信号/寄存器/调用栈，定位Native层崩溃根因并输出修复建议报告 |
| `dfx-jscrash` | JS Crash问题分析 | 输入JS Crash faultlogger日志文件，自动定位Reason/Error根因、分析调用栈并输出修复建议报告 |
| `dfx-native-oom` | Native OOM问题分析 | 输入Native内存泄漏采样数据目录(sample/smaps/profiler/kernel)，自动定位PSS/DMA... |
| `android-to-kmp-e2e` | 安卓逻辑 → KMP(包含功能E2E测试) | Android到KMP迁移 + 功能E2E集成测试 |
| `e2e-test-design` | 测试设计 | 输入PRD&安卓代码/鸿蒙代码，输出测试用例 |
| `e2e-test-execution` | 测试执行 | 输入测试用例，输出测试报告 |
| `eval-functional-completeness` | 功能完备度评测 | 输入安卓APP&鸿蒙APP，输出完备度评测报告 |
| `eval-quality` | 专项质量评测 | 输入鸿蒙APP，输出质量评估报告 |
| `eval-ui-fidelity` | 页面还原度评测 | 输入Figma&鸿蒙APP，输出还原度评测报告 |
| `kmp-ui-visual-align-debug` | KMP UI视觉对齐调试 | 输入KMP工程、Android参考截图和可选Android源工程，单节点补齐预览截图、生成KMP截图、评分并按最多两个视... |
| `full-migration-android-to-arkts` | 安卓转ArkTS（HomeTrans完整流程） | 使用HomeTrans完成UI、视觉对齐、SPEC、逻辑迁移、审查修复和真机测试闭环 |
| `full-migration-android-to-cangjie` | 安卓转仓颉 | 输入安卓工程，输出仓颉（Cangjie）鸿蒙工程，含UI迁移、规格生成、逻辑编码、构建、审查与自测全流程 |
| `full-migration-android-to-kmp` | 安卓转KMP | 输入安卓工程，输出KMP鸿蒙工程 |
| `incremental-feature-arkts` | 鸿蒙增量生成ArkTS | 输入PRD+设计稿+鸿蒙工程，输出ArkTS鸿蒙工程 |
| `incremental-feature-kmp` | 鸿蒙增量生成KMP | 输入PRD+设计稿+鸿蒙工程，输出KMP鸿蒙工程 |
| `incremental-android-to-arkts` | 安卓增量转ArkTS（HomeTrans完整流程） | 对已有HarmonyOS工程执行范围受控的UI、SPEC、逻辑迁移和真机测试闭环 |
| `incremental-android-to-kmp` | 安卓增量转KMP | 输入安卓工程+鸿蒙工程，输出KMP鸿蒙工程 |

## Scenario Input Requirements

### `d2c-figma-to-arkui`
- **Name**: Figma to ArkUI
- **Description**: 输入Figma链接，输出ArkUI工程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `figma_url`: type=text, required
  - `target_project_path`: type=path, optional
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `figma-fetch_skill`: type=text, required, default=figma-fetch-react
  - `react-preview_skill`: type=text, required, default=react-preview-setup
  - `ui-generate_skill`: type=text, required, default=react-to-arkui
  - `fidelity-score_skill`: type=text, required, default=ui-reconstruction-score
  - `arkui-capture_skill`: type=text, required, default=arkui-capture
- **Nodes**: figma-fetch, react-preview, harmony-shell, ui-generate, arkui-capture, layout-eval, fidelity-score, verify

### `d2c-figma-to-composeui`
- **Name**: Figma to ComposeUI
- **Description**: 输入Figma设计稿+壳工程，输出ComposeUI工程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `figma-parse_skill`: type=text, required, default=workflow-generalist
  - `ui-generate_skill`: type=text, required, default=workflow-generalist
  - `build_skill`: type=text, required, default=workflow-generalist
  - `validate_skill`: type=text, required, default=workflow-generalist
- **Nodes**: figma-parse, ui-generate, build, validate

### `dfx-cold-start`
- **Name**: 冷启动优化分析
- **Description**: 输入包名/应用名（Skill自动抓取冷启动trace）或直接提供已抓取的trace文件，自动分析启动各阶段耗时、定位瓶颈并输出优化建议报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `app_package`: type=text, optional
  - `cold_start_trace_path`: type=text, optional
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `cold-start_skill`: type=text, required, default=hypersnap-stage2
- **Nodes**: cold-start

### `dfx-memory-peak`
- **Name**: 内存峰值与归因分析
- **Description**: 输入包名/应用名，Skill自动以事件模式抓取60秒内存数据，分析内存峰值、归因分配热点、检测内存泄漏并输出分析报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `app_package`: type=text, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `memory-peak_skill`: type=text, required, default=harmonyos-memory-analyzer
- **Nodes**: memory-peak

### `dfx-trace-convert`
- **Name**: Trace文件转换db格式
- **Description**: 将鸿蒙 HarmonyOS trace 文件（.htrace、.ftrace）通过 trace_streamer 转换为可查询的 SQLite .db 格式，便于后续分析
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `trace_file_path`: type=text, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `trace-convert_skill`: type=text, required, default=htrace-converter
- **Nodes**: trace-convert

### `dfx-appfreeze`
- **Name**: AppFreeze问题分析
- **Description**: 输入AppFreeze冻屏/卡死故障日志文件，自动排除整机异常，分析线程堆栈/Binder/EventHandler，定位唯一根因并输出修复建议报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `appfreeze_skill`: type=text, required, default=appfreeze-analysis
- **Nodes**: appfreeze

### `dfx-arkts-oom`
- **Name**: ArkTS OOM问题分析
- **Description**: 输入内存快照(.rawheap/.heapsnapshot)或快照目录，自动诊断JS内存泄漏并输出报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `arkts-oom_skill`: type=text, required, default=jsleak-analysis
- **Nodes**: arkts-oom

### `dfx-arkts-oom-source`
- **Name**: ArkTS OOM问题分析（可结合源码）
- **Description**: 输入内存快照(.rawheap/.heapsnapshot)或快照目录，基于引用链分析进行七阶段诊断（含源码AST解析、并行SubAgent归因、修复建议），输出完整诊断报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `arkts-oom-source_skill`: type=text, required, default=harmonyos-arkts-memory-leak-diagnosis
- **Nodes**: arkts-oom-source

### `dfx-cppcrash`
- **Name**: CPP Crash问题分析
- **Description**: 输入CppCrash故障日志文件，自动分析信号/寄存器/调用栈，定位Native层崩溃根因并输出修复建议报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `cppcrash_skill`: type=text, required, default=cppcrash-analysis
- **Nodes**: cppcrash

### `dfx-jscrash`
- **Name**: JS Crash问题分析
- **Description**: 输入JS Crash faultlogger日志文件，自动定位Reason/Error根因、分析调用栈并输出修复建议报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `jscrash_skill`: type=text, required, default=jscrash-analysis
- **Nodes**: jscrash

### `dfx-native-oom`
- **Name**: Native OOM问题分析
- **Description**: 输入Native内存泄漏采样数据目录(sample/smaps/profiler/kernel)，自动定位PSS/DMA/GPU泄漏根因并输出报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `native-oom_skill`: type=text, required, default=nativeleak-analysis
- **Nodes**: native-oom

### `android-to-kmp-e2e`
- **Name**: 安卓逻辑 → KMP(包含功能E2E测试)
- **Description**: Android到KMP迁移 + 功能E2E集成测试
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `analyze_skill`: type=text, required, default=android-project-analyst-team
  - `migrate_skill`: type=text, required, default=android-to-kmp-migrator-team
  - `validate_skill`: type=text, required, default=kmp-test-validator-team
  - `e2e-source-analysis_skill`: type=text, required, default=android-source-analysis
  - `e2e-testcase-design_skill`: type=text, required, default=testcase-gen
  - `e2e-case-run_skill`: type=text, required, default=autotest-agent
- **Nodes**: analyze, migrate, validate, e2e-source-analysis, e2e-testcase-design, e2e-case-run, e2e-report

### `e2e-test-design`
- **Name**: 测试设计
- **Description**: 输入PRD&安卓代码/鸿蒙代码，输出测试用例
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `feature-checklist-gen_skill`: type=text, required, default=feature-checklist-gen
  - `testcase-gen_skill`: type=text, required, default=testcase-gen
- **Nodes**: feature-checklist-gen, testcase-gen

### `e2e-test-execution`
- **Name**: 测试执行
- **Description**: 输入测试用例，输出测试报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `test_cases`: type=file, optional（可选 JSON/JSONL；未提供时使用任务中的单条或批量用例）
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `device_sn`: type=text, optional
  - `enable_result_review`: type=boolean, optional, default=true
  - `case-exec_skill`: type=text, required, default=autotest-agent
  - `intelligent-attribution_skill`: type=text, required, default=workflow-generalist
- **Nodes**: prepare-cases, case-exec, intelligent-attribution, report

### `eval-functional-completeness`
- **Name**: 功能完备度评测
- **Description**: 输入安卓APP&鸿蒙APP，输出完备度评测报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `feature-extract-android_skill`: type=text, required, default=android-source-analysis
  - `feature-extract-harmony_skill`: type=text, required, default=android-source-analysis
  - `compare_skill`: type=text, required, default=workflow-generalist
- **Nodes**: feature-extract-android, feature-extract-harmony, compare, report

### `eval-quality`
- **Name**: 专项质量评测
- **Description**: 输入鸿蒙APP，输出质量评估报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `static-analysis_skill`: type=text, required, default=workflow-generalist
  - `performance-test_skill`: type=text, required, default=autotest-agent
  - `security-scan_skill`: type=text, required, default=workflow-generalist
- **Nodes**: static-analysis, performance-test, security-scan, report

### `eval-ui-fidelity`
- **Name**: 页面还原度评测
- **Description**: 输入Figma&鸿蒙APP，输出还原度评测报告
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `figma_url`: type=text, optional
  - `figma_screenshot`: type=text, optional
  - `figma_layout_tree`: type=text, optional
  - `harmony_screenshot`: type=text, required
  - `harmony_inspector_tree`: type=text, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
- **Nodes**: figma-baseline, fidelity-eval

### `kmp-ui-visual-align-debug`
- **Name**: KMP UI视觉对齐调试
- **Description**: 输入KMP工程、Android参考截图和可选Android源工程，单节点补齐预览截图、生成KMP截图、评分并按最多两个视觉问题进行源代码支撑的局部修复
- **Supported Agents**: opencode, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `ui-visual-align_skill`: type=text, required, default=kmp-ui-visual-aligner-node
- **Nodes**: ui-visual-align

### `full-migration-android-to-arkts`
- **Name**: 安卓转ArkTS（HomeTrans完整流程）
- **Description**: 使用HomeTrans完成UI、视觉对齐、SPEC、逻辑迁移、审查修复和真机测试闭环
- **Supported Agents**: opencode, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `requirement_description_file`: type=file, required
  - `ui_info_root`: type=directory, optional
  - `apk_path`: type=file, optional
  - `pages`: type=text, optional
  - `android_package`: type=text, optional
  - `test_references_dir`: type=directory, optional
  - `validation_mode`: type=text, required, default=full
  - `max_review_rounds`: type=text, required, default=2
  - `max_test_rounds`: type=text, required, default=2
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `ui-migrate_skill`: type=text, required, default=hmos-batch-ui-align
  - `ui-align_skill`: type=text, required, default=hmos-incremental-ui-align
  - `spec-generate_skill`: type=text, required, default=hmos-spec-generate
  - `testcase-generate_skill`: type=text, required, default=hmos-test-case-generation
  - `migrate_skill`: type=text, required, default=hmos-convert-pipeline
- **Nodes**: ui-migrate, ui-align, spec-generate, assemble-specs, testcase-generate, migrate, report

### `full-migration-android-to-cangjie`
- **Name**: 安卓转仓颉
- **Description**: 输入安卓工程，输出仓颉（Cangjie）鸿蒙工程，含UI迁移、规格生成、逻辑编码、构建、审查与自测全流程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `ui-migrate_skill`: type=text, required, default=hmos-cj-batch-ui-align
  - `spec-generate_skill`: type=text, required, default=hmos-cj-spec-generate
  - `logic-dev_skill`: type=text, required, default=hmos-cj-convert-pipeline
  - `logic-coding_skill`: type=text, required, default=hmos-cj-convert-pipeline
  - `build_skill`: type=text, required, default=hmos-cj-fix-build-errors
  - `review-loop_skill`: type=text, required, default=hmos-cj-integration-test
  - `test-loop_skill`: type=text, required, default=hmos-cj-convert-pipeline
- **Nodes**: ui-migrate, spec-generate, logic-dev, logic-coding, build, review-loop, test-loop

### `full-migration-android-to-kmp`
- **Name**: 安卓转KMP
- **Description**: 输入安卓工程，输出KMP鸿蒙工程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `analyze_skill`: type=text, required, default=android-project-analyst-team
  - `migrate_skill`: type=text, required, default=android-to-kmp-migrator-team
  - `validate_skill`: type=text, required, default=kmp-test-validator-team
  - `test-design_skill`: type=text, required, default=testcase-gen
  - `test-execution_skill`: type=text, required, default=autotest-agent
- **Nodes**: analyze, migrate, validate, test-design, test-execution, report

### `incremental-feature-arkts`
- **Name**: 鸿蒙增量生成ArkTS
- **Description**: 输入PRD+设计稿+鸿蒙工程，输出ArkTS鸿蒙工程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `prd-analyze_skill`: type=text, required, default=android-project-analyst-team
  - `design-parse_skill`: type=text, required, default=workflow-generalist
  - `feature-gen_skill`: type=text, required, default=hmos-convert-pipeline
  - `build_skill`: type=text, required, default=hmos-fix-build-errors
- **Nodes**: prd-analyze, design-parse, feature-gen, build

### `incremental-feature-kmp`
- **Name**: 鸿蒙增量生成KMP
- **Description**: 输入PRD+设计稿+鸿蒙工程，输出KMP鸿蒙工程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `prd-analyze_skill`: type=text, required, default=android-project-analyst-team
  - `design-parse_skill`: type=text, required, default=workflow-generalist
  - `feature-gen_skill`: type=text, required, default=android-to-kmp-migrator-team
  - `validate_skill`: type=text, required, default=kmp-test-validator-team
- **Nodes**: prd-analyze, design-parse, feature-gen, validate

### `incremental-android-to-arkts`
- **Name**: 安卓增量转ArkTS（HomeTrans完整流程）
- **Description**: 对已有HarmonyOS工程执行范围受控的UI、SPEC、逻辑迁移和真机测试闭环
- **Supported Agents**: opencode, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `requirement_description_file`: type=file, required
  - `ui_info_root`: type=directory, optional
  - `apk_path`: type=file, optional
  - `pages`: type=text, optional
  - `android_package`: type=text, optional
  - `test_references_dir`: type=directory, optional
  - `validation_mode`: type=text, required, default=full
  - `max_review_rounds`: type=text, required, default=2
  - `max_test_rounds`: type=text, required, default=2
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `ui-migrate_skill`: type=text, required, default=hmos-batch-ui-align
  - `ui-align_skill`: type=text, required, default=hmos-incremental-ui-align
  - `spec-generate_skill`: type=text, required, default=hmos-spec-generate
  - `testcase-generate_skill`: type=text, required, default=hmos-test-case-generation
  - `migrate_skill`: type=text, required, default=hmos-convert-pipeline
- **Nodes**: ui-migrate, ui-align, spec-generate, assemble-specs, testcase-generate, migrate, report

### `incremental-android-to-kmp`
- **Name**: 安卓增量转KMP
- **Description**: 输入安卓工程+鸿蒙工程，输出KMP鸿蒙工程
- **Supported Agents**: opencode, jiuwenswarm, deveco-coder
- **Pipeline Inputs:**
  - `android_project_path`: type=path, required
  - `target_project_path`: type=path, required
  - `agent_adapter`: type=text, required
  - `custom_prompt`: type=text, optional
  - `python_executable`: type=file, required
  - `platform_root`: type=directory, required
  - `task_dir`: type=directory, required
  - `scope-bind_skill`: type=text, required, default=workflow-generalist
  - `diff-analyze_skill`: type=text, required, default=android-project-analyst-team
  - `incremental-migrate_skill`: type=text, required, default=android-to-kmp-migrator-team
  - `validate_skill`: type=text, required, default=kmp-test-validator-team
  - `test-design_skill`: type=text, required, default=testcase-gen
  - `test-execution_skill`: type=text, required, default=autotest-agent
- **Nodes**: scope-bind, diff-analyze, incremental-migrate, validate, test-design, test-execution, report

## Available Skills

| Name | Path |
| --- | --- |
| `analyze-android-app` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/analyze-android-app` |
| `android-project-analyst-team` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-kmp/android-project-analyst-team` |
| `android-source-analysis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/android-source-analysis` |
| `android-to-kmp-migrator-team` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-kmp/android-to-kmp-migrator-team` |
| `appfreeze-analysis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/appfreeze-analysis` |
| `arkts-code-check` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/arkts-code-check` |
| `arkts-code-lookup` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/arkts-code-lookup` |
| `arkui-capture` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/figma-to-arkui/arkui-capture` |
| `arkui-codegen` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/arkui-codegen` |
| `arkui-codegen-plus` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/arkui-codegen-plus` |
| `assemble-feature-tree` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/assemble-feature-tree` |
| `assemble-tree-checklist` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/assemble-tree-checklist` |
| `autotest-agent` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/autotest-agent` |
| `cppcrash-analysis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/cppcrash-analysis` |
| `deveco-cli` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/deveco-cli` |
| `ets-code-understanding` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/ets-code-understanding` |
| `ets-lsp-check` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/ets-lsp-check` |
| `extract-deep-features` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/extract-deep-features` |
| `feature-checklist-gen` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/feature-checklist-gen` |
| `feature-intent-generator` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/feature-intent-generator` |
| `feature-verifier` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/feature-verifier` |
| `fidelity-eval` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/figma-to-arkui/fidelity-eval` |
| `figma-fetch-react` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/figma-to-arkui/figma-fetch-react` |
| `functional-test-failure-analyzer` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/intent-test/functional-test-failure-analyzer` |
| `harmony-build` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/harmony-build` |
| `harmony-fix` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/harmony-fix` |
| `harmony-migrate` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/harmony-migrate` |
| `harmonyos-arkts-memory-leak-diagnosis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/harmonyos-arkts-memory-leak-diagnosis` |
| `harmonyos-memory-analyzer` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/harmonyos-memory-analyzer` |
| `hmos-batch-ui-align` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-batch-ui-align` |
| `hmos-cj-batch-ui-align` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-batch-ui-align` |
| `hmos-cj-convert-pipeline` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-convert-pipeline` |
| `hmos-cj-fix-build-errors` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-fix-build-errors` |
| `hmos-cj-incremental-ui-align` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-incremental-ui-align` |
| `hmos-cj-integration-test` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-integration-test` |
| `hmos-cj-resources-convert` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-resources-convert` |
| `hmos-cj-spec-generate` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-spec-generate` |
| `hmos-cj-ui-capture-crawl` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-ui-capture-crawl` |
| `hmos-cj-ui-capture-targeted` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-ui-capture-targeted` |
| `hmos-cj-ui-diff` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-cangjie/hmos-cj-ui-diff` |
| `hmos-convert-pipeline` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-convert-pipeline` |
| `hmos-fix-build-errors` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-fix-build-errors` |
| `hmos-incremental-ui-align` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-incremental-ui-align` |
| `hmos-integration-test` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-integration-test` |
| `hmos-resources-convert` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-resources-convert` |
| `hmos-spec-generate` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-spec-generate` |
| `hmos-test-case-generation` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-official/hmos-test-case-generation` |
| `htrace-converter` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/htrace-converter` |
| `huawei-docs-scraper` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/huawei-docs-scraper` |
| `intent-generation-rules` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/intent-generation-rules` |
| `intent-quality-checklist` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/intent-quality-checklist` |
| `jscrash-analysis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/jscrash-analysis` |
| `jsleak-analysis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/jsleak-analysis` |
| `kmp-migration-orchestrator` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-kmp/kmp-migration-orchestrator` |
| `kmp-test-validator-team` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-kmp/kmp-test-validator-team` |
| `kmp-ui-visual-aligner-node` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-kmp/kmp-ui-visual-aligner-node` |
| `nativeleak-analysis` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/nativeleak-analysis` |
| `platform-migration-reference` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-to-arkts-ks/platform-migration-reference` |
| `react-preview-setup` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/figma-to-arkui/react-preview-setup` |
| `react-to-arkui` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/figma-to-arkui/react-to-arkui` |
| `source-code-feature-extraction` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/source-code-feature-extraction` |
| `testcase-gen` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/testcase-gen` |
| `ui-reconstruction-score` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/figma-to-arkui/ui-reconstruction-score` |
| `validate-hierarchy` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/android-analysis/validate-hierarchy` |
| `workflow-generalist` | `/Users/chenxp/MySpace/HarmonyAINativeSUITE/.skills/workflow-generalist` |

## Available Agents

| Name | Capabilities |
| --- | --- |
| `deveco-coder` | companion_agents, skill, structured_events |
| `jiuwenswarm` | skill, structured_events |
| `opencode` | companion_agents, mcp, session_continue, skill, structured_events |

## JSON Output Format

```json
// Success
{"status": "ok", "data": { ... }}

// Error
{"error": {"code": "ERROR_CODE", "message": "..."}}
```

Parse `data.task_id` from `task create` response.
Check `data.status` from `task status` response (created/running/completed/failed/cancelled).

## Decision Guide

- If the user mentions **migration** or **迁移**: use a `full-migration-*` scenario
- If the user mentions **DFX**, **crash**, or **jscrash**: use a `dfx-*` scenario
- If the user mentions **evaluation** or **评估**: use an `assessment-*` scenario
- If unsure which scenario: run `./suite --json scenario list` and match by description
- If the user's request doesn't match any scenario: do the task directly without Suite CLI

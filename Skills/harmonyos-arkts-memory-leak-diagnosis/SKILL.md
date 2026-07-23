---
name: harmonyos-arkts-memory-leak-diagnosis
description: Diagnose memory leak issues in HarmonyOS ArkTS applications. Use when the user mentions memory leak or OOM-related keywords (e.g., "memory leak", "OOM", "out of memory") and provides an input file — which may be a `.heapsnapshot` memory snapshot or a `.rawheap` raw dump. Automatically performs multi-phase analysis and outputs a structured diagnostic report with leak path screening conclusions.
---

<SUBAGENT-STOP>
If you were dispatched as a subagent to execute a specific task (e.g. Stage 2 Pattern Matching, Structure Analyzer, Diff Analyzer, Pattern Verifier, or Free Explorer), skip this skill entirely.
</SUBAGENT-STOP>

<mcp_tool_usage_rules>                                                                                                                                                                                                                          
    CRITICAL RULE:                                                                                                                                                                                                                                  
    - 绝不（NEVER）使用 Bash（如 `command -v`, `ls`, `which`）去探测或执行任何与 `rig_mcp` 相关的命令。                                                                                                                                             
      - `rig_mcp` 是通过 MCP Server 动态注入的 API 工具集，它们不是终端程序！

          HOW TO USE TOOLS (如何调用 rig_mcp 工具):                                                                                                                                                                                                       
          当需要执行与 `rig_mcp` 相关的任务时，你必须直接在已授权的工具列表（Tools）中调用对应名称的 API 工具。所有来自 `rig_mcp` Server 的工具，其名称前缀统一为 `mcp__rig_mcp__`。                                                                      
    
          例如，当需要使用 "ies_universal_quality_get_event_list" 工具时：                                                                                                                                                                                                                
          ❌ 错误做法：试图在 Bash 中执行 `rig_mcp ies_universal_quality_get_event_list`。                                                                                                                                                                                                
          ✅ 正确做法：直接调用名为 `mcp__rig_mcp__ies_universal_quality_get_event_list` 的工具。                                                                                                                                                                                         
    
          请根据任务需求，严格使用带有 `mcp__rig_mcp__` 前缀的相应工具完成诊断或分析工作，不得进行任何前置环境检查。                                                                                                                                      
</mcp_tool_usage_rules>

# 鸿蒙 ArkTS 内存泄漏 AI 诊断技能

本技能基于**引用链分析**对 HarmonyOS ArkTS 应用进行内存泄漏诊断。

从整体上看，分析内存泄漏需按照以下七个阶段执行：

| 阶段 | 名称      | 职责                                                                         |
|------|---------|----------------------------------------------------------------------------|
| **阶段一** | 输入解析与标准化 | 检测输入文件类型，将快照转换为标准化的 `processedChains`；执行数据验证、sourceMap 反解、路径标准化 |
| **阶段二** | 根因匹配 | 将引用链与泄漏模式经验库匹配，识别最可疑根因假设                                                      |
| **阶段三** | 代码预处理   | 编排器 `Write` + `Bash` 调用 `scripts/stage3-preprocessor.mjs` 完成幽灵路径过滤、AST 解析等 |
| **阶段四** | 并行分析    | 并行启动 Structure/Diff/Pattern/Explorer 四个 SubAgent，回收归因后执行根因充分性校验            |
| **阶段五** | 置信度评分   | 对多路径打分，并在本阶段完成"置信度 + 根因充分性"融合排序与采纳路径裁定，输出最终 `ranked`/`discarded`/`adopt_path_id` |
| **阶段六** | 修复生成    | 基于阶段五最终采纳路径，由 Fix Generator SubAgent 生成修复建议                                |
| **阶段七** | 报告输出    | 编排器将填充完毕的报告写入 `diagnostic_report.md` 文件，作为最终诊断产物                                          |

若环境支持待办列表，**必须**将 **7 个顶层阶段（阶段一~七）** 加入待办以确保不会遗漏，不要为子步骤（如阶段二的根因匹配、阶段三的 3.1~3.4）单列。

## 重要

### 路径约束

- `SKILL_DIR_ABS`：包含本 `SKILL.md` 的目录的绝对路径。优先使用运行环境提供的 skill 根目录；若环境仅提供本 `SKILL.md` 的文件路径，则取其 `dirname`。不要假设它是 `process.cwd()` 下的固定相对路径（如 `.claude/skills/...`、`.coco/skills/...`）。

- `RUN_DIR_ABS`：阶段一启动**之前**，取**当前系统时间**格式化为 `YYYY-MM-DD-HHmmss`，在 `SKILL_DIR_ABS/runs/` 下**新建** `YYYY-MM-DD-HHmmss/` 目录，记作 `RUN_DIR_ABS = path.join(SKILL_DIR_ABS, 'runs', YYYY-MM-DD-HHmmss)`。**每次对话调用本 skill 都是一次全新的运行**，必须以当前时刻生成全新的时间戳并创建新目录。**严禁**检查 `runs/` 下是否已有其他 `YYYY-MM-DD-HHmmss` 目录；**严禁**复用或更新任何已有目录中的文件。**一次运行内该值不得重算**——禁止在任何阶段、SubAgent 或重试时重新生成时间戳；阶段一/三的落盘产物（`event-info-output.json`、`issue-info-output.json`、`stage3_input.json`、`stage3_output.json`、`parsed.json`）均须基于同一 `RUN_DIR_ABS` 拼接。

### 落盘规则

**落盘范围**：仅以下产物写入 `RUN_DIR_ABS`——阶段一的 `stage1_output.json`（最终产物，中间文件见 §1.6 清理）、阶段三的 `stage3_input.json`（`stage2Output` 快照，供脚本读入）、`stage3_output.json`（脚本写出的 `analysisItem` + `qualityCheck`）、`parsed.json`（由 `arkts-parser.mjs` 生成）。阶段四的 path JSON 由 SubAgent 在返回消息中直接输出，编排器解析后在内存中组装为 `paths`；git diff 数据由 Diff Analyzer SubAgent 通过 Bash 自行获取，不落盘、不注入编排器。其余阶段在 SubAgent/编排器间**仅内存传递**（阶段三编排器在 Bash 后 **Read** `stage3_output.json` 将结果载入对话）；阶段五通过 `confidence` CLI 的 stdin/stdout 完成 I/O，均不落盘。**阶段七**将最终诊断报告写入 `RUN_DIR_ABS/diagnostic_report.md`。

## 术语：`distance` 字段说明

> `distance` 表示从 GC Root 到该节点的**引用距离**：

| distance 值 | 含义 |
|:-----------:|------|
| `distance=0` | GC Root 本身（如 `SyntheticRoot` 等） |
| `distance=1` | GC Root 的直接引用对象（即 GC Root → 某对象，该对象 distance=1） |
| `distance=2` | GC Root 间接引用对象（GC Root → distance=1 → distance=2） |
| 以此类推 | 数字越大，离 GC Root 越远，离目标泄漏对象越近 |

**关键推论**：目标对象的直接持有者的 `distance` = 目标对象 `distance - 1`。

> 例如：引用链 `SyntheticRoot(distance=0) → LexicalEnv(distance=1) → DataManager(distance=2)` 中，`LexicalEnv` 是 `DataManager` 的直接持有者（2-1=1）。

---

## 编排器状态机

本 skill 的主控流程仅负责**状态传递**和**Agent 调度**，不执行任何分析逻辑。阶段间的数据传递采用**内存直接传递**与**文件读写**结合的方式：阶段一→二、五→六、六→七在内存中直接流转；阶段二→三、三→四、四→五通过 `RUN_DIR_ABS` 下的 JSON 文件传递。这些文件既是**必需的传递介质**，也兼作审计轨迹供人工排查。阶段四尤为特殊：SubAgent 在返回消息中**直接输出 path JSON**，编排器解析后组装为 `paths`。

| 阶段 | 执行方式                                                    | 输入来源 | 输出目标 |
|------|---------------------------------------------------------|----------|----------|
| 一 | 编排器直接执行                                                 | 用户原始输入 | `stage1Output` |
| 二 | 编排器 + PatternAgent                              | 阶段一输出 | 根因匹配 → `stage2Output`                                   |
| 三 | 编排器直接执行 | 阶段一输出（含 `projectPath`）+ 阶段二 `stage2Output` | `analysisItem`（自 `stage3_output.json` 解析） |
| 四 | 4x SubAgents（本批次，始终调度全部 4 个）                 | 阶段三输出 | `paths`（仅含归因，不含修复） |
| 五 | 编排器直接执行                                                 | 阶段一 + 阶段四输出（`paths` 已内嵌根因充分性字段） | 最终 `ranked`/`discarded` + `adopt_path_id` |
| 六 | 1x SubAgent（Fix Generator）                               | 阶段五输出（`adopt_path_id` 对应路径）+ 阶段一/三上下文 | `fixOutput`（含 `fix_suggestion`） |
| 七 | 编排器直接执行                                                 | 阶段五输出（`ranked` + `adopt_path_id`）+ 阶段六 `fixOutput` + 各阶段全量数据 | `diagnostic_report.md`（写入 `RUN_DIR_ABS`） |

**编排器约束**：
1. 启动下一阶段前，编排器必须已持有上一阶段的完整输出。（本条仅适用于阶段二、四、六的 SubAgent 调度；阶段一为起点，阶段三、五、七无 SubAgent，均不适用。）**阶段三例外**：其入口为 **§3.0 projectRoot 确定** 与 **§3.1 `stage3-preprocessor.mjs`**；执行 §3.1 脚本前必须已持有阶段一 JSON、`stage2Output` 与 `projectRoot`，不得缺任一项。
2. 编排器将阶段 N-1 的返回数据直接注入阶段 N SubAgent 的 prompt 输入中。（**阶段一、三、五、七**无 SubAgent prompt 注入，不适用本条。）
3. 阶段四**本批次已发起**的 SubAgent 全部完成后，编排器从各 SubAgent 返回消息中解析 path JSON，组装为 `paths` 后直接注入阶段五。阶段一（`event-info-output.json`、`issue-info-output.json`）、阶段三（`stage3_input.json`、`stage3_output.json`、`parsed.json`）均有中间文件落盘，这些文件既是传递介质，也兼作审计轨迹。
4. 在调度 **阶段二** PatternAgent 时，编排器**只读** `prompts/stage2_pattern_agent.md` 作为完整 prompt 逐字传递。**阶段四** SubAgent 按 §4.2 使用自加载短包装，编排器**不得**在发起前 Read `prompts/*.md` 全文。编排器**不得**自行读取 `references/`、`types/`、`confidence/schemas/` 等仅应由 SubAgent 加载的下游资源（见第 6 条）。
5. 任何 SubAgent 返回内容无法解析为符合对应 `types/step-types-stage{N}.md` 的 JSON 时，视为该阶段失败，在最终报告中注明失败阶段及原因，并尝试用已有数据继续后续阶段。（本条仅适用于阶段二、四、六；阶段一为起点，阶段三、五、七无 SubAgent，不适用。）
6. 编排器**不得**自行读取 `confidence/schemas/*.json`。这些文件由 SubAgent 按需加载；编排器提前读取会污染自身上下文，并可能诱导后续阶段（尤其是阶段六）自行执行分析逻辑。
7. shared 中”必须追到根因”的要求必须在**编排器硬规则**中落实：阶段四回收 `paths` 后，编排器必须先完成一次根因充分性校验，将结果直接写入 `paths` 各项的根因充分性字段（`root_cause_qualified`、`surface_only` 等）；阶段五必须在本阶段内部完成”置信度 + 根因充分性”融合排序；阶段六、七只允许消费阶段五最终结果。

---

## 全局失败恢复策略

当任意阶段失败时：

1. **SubAgent dispatch 不重试超过 1 次**：阶段二、四的 SubAgent 失败时可补充信息后重试一次；第二次失败即终止。MCP 调用与脚本有各自独立的重试策略（如阶段一 MCP 调用）。
2. **状态不回滚**：阶段三落盘文件保留在 `runs/` 目录中，可用于人工排查；阶段五的 ranked 结果仅在内存中传递，不落盘 `runs/`。
3. **部分结果报告**：即使流程中断，也输出已完成的阶段结果给用户。（阶段一 MCP 调用等硬失败导致无可用数据时除外。）
4. **降级不阻塞**：内部降级不构成失败，流程继续。
5. **Malformed output 处理**：若 SubAgent 返回非预期 JSON，记录失败原因到 `degradation`，使用降级占位值填充，尝试继续。

## 阶段一：输入解析与标准化

接收用户输入文件，检测类型（`.rawheap` / `.heapsnapshot`），统一转换为 `processedChains`。本阶段**仅做格式转换与验证**，不执行任何分析逻辑。

### 全局约束

- **失败即终止**：类型无法识别、转换失败、解析失败均直接报错，记入 `degradation.snapshot_parse_error`。
- **不创建中间待办项**。

### 步骤

#### 1.1 类型检测

- `.rawheap` → 1.2 转换 → 1.3
- `.heapsnapshot` → 1.3
- 其他/无法识别 → 终止，提示需提供 `.rawheap` 或 `.heapsnapshot`

#### 1.2 rawheap 转换

| 平台 | 命令 |
|------|------|
| Windows | `"<SKILL_DIR_ABS>/scripts/rawheap_translator.exe" "<RAWHEAP_PATH>" "<RUN_DIR_ABS>/snapshot.heapsnapshot"` |
| macOS/Linux | `"<SKILL_DIR_ABS>/scripts/rawheap_translator/rawheap_translator" "<RAWHEAP_PATH>" "<RUN_DIR_ABS>/snapshot.heapsnapshot"` |

失败（退出码非 0 或未生成文件）→ `degradation.snapshot_parse_error = "rawheap 转换失败"`，终止。

#### 1.3 ark-x 提取引用链

分两次调用 meminsight，配置文件 `ark-x-user-classes.json` 内置 `tags: ["com."]`，仅激活引用链级过滤。

**1.3.1 tags 过滤**

| 平台 | 命令 |
|------|------|
| Windows | `cmd /c "cd /d "<RUN_DIR_ABS>" && "<SKILL_DIR_ABS>/scripts/ByteFun-MemInsight/meminsight.exe" ark-x --no-report --file="<HEAPSNAPSHOT_PATH>" --config="<SKILL_DIR_ABS>/scripts/ark-x-user-classes.json" --top=30 > ark-x-output.txt 2>&1"` |
| macOS/Linux | `cd "<RUN_DIR_ABS>" && "<SKILL_DIR_ABS>/scripts/ByteFun-MemInsight/meminsight" ark-x --no-report --file="<HEAPSNAPSHOT_PATH>" --config="<SKILL_DIR_ABS>/scripts/ark-x-user-classes.json" --top=30 > ark-x-output.txt 2>&1` |

**1.3.2 初步解析**

```bash
node "<SKILL_DIR_ABS>/scripts/stage1-parser.mjs" --step=1 \
  "<RUN_DIR_ABS>/ark-x-output.txt" \
  "<RUN_DIR_ABS>/intermediate.json" \
  "<snapshotFile>"
```

脚本取 top 1 链保留原始节点名数组 `rawNodeNames`（root→leaf 顺序），计算 `commonPrefix`。`<snapshotFile>` 为用户输入的原始快照文件名。

编排器 `Read` 读取 `"<RUN_DIR_ABS>/intermediate.json"`，提取 `rawNodeNames`。若为空 → 终止。

**1.3.3 pathPrefix 过滤（top 20）**

编排器 `Write` 以下 JSON 到 `"<RUN_DIR_ABS>/ark-x-pathprefix-config.json"`（`"pathPrefix"` 值为 `rawNodeNames` 数组）：

```json
{ "top": 20, "sortType": "BY_RETAINED_SIZE", "pathPrefix": <rawNodeNames> }
```

| 平台 | 命令 |
|------|------|
| Windows | `cmd /c "cd /d "<RUN_DIR_ABS>" && "<SKILL_DIR_ABS>/scripts/ByteFun-MemInsight/meminsight.exe" ark-x --no-report --file="<HEAPSNAPSHOT_PATH>" --config="<RUN_DIR_ABS>/ark-x-pathprefix-config.json" --top=20 > ark-x-output-pathprefix.txt 2>&1"` |
| macOS/Linux | `cd "<RUN_DIR_ABS>" && "<SKILL_DIR_ABS>/scripts/ByteFun-MemInsight/meminsight" ark-x --no-report --file="<HEAPSNAPSHOT_PATH>" --config="<RUN_DIR_ABS>/ark-x-pathprefix-config.json" --top=20 > ark-x-output-pathprefix.txt 2>&1` |

pathPrefix 要求**精确字符串相等**（节点名须与 `rawNodeNames` 完全一致），过滤出引用链前缀与 top 1 链完全匹配的 top 20 子链。

#### 1.4 再次解析与 sourceMap 反解

```bash
node "<SKILL_DIR_ABS>/scripts/stage1-parser.mjs" --step=2 \
  "<RUN_DIR_ABS>/intermediate.json" \
  "<RUN_DIR_ABS>/ark-x-output-pathprefix.txt" \
  "<RUN_DIR_ABS>/stage1_output.json" \
  "<projectPath>" \
  "<snapshotFile>" \
  "<sourceMapUrl>"
```

- `<sourceMapUrl>`：用户提供的 sourceMap 文件路径，无可不传（空字符串）。若提供，脚本对最终链的 `LeakObject` 节点和 commonPrefix 中的用户代码节点执行反解，`deobfuscated` 根据实际反解结果自动设置。
- `projectPath` 为空 → 使用当前工作目录。
- 编排器 `Read` 读取 `"<RUN_DIR_ABS>/stage1_output.json"`。

#### 1.5 验证与输出

- 确认 `processedChains` 存在且至少一条记录；结构非法 → 终止。
- 缺失必填字段 → 用占位值填充（`""`、`0` 等），不得编造。

输出须符合 `types/step-types-stage1.md`，`stage1Output` 内存持有并进入阶段二。

#### 1.6 清理中间产物

阶段一完成后，**必须**清理以下中间文件，只保留 `stage1_output.json` 作为最终产物：

- 删除 `output/` 目录（ark-x 工具生成的 HTML 报告，无需保留）
- 删除 `ark-x-output.txt`、`ark-x-output-pathprefix.txt`（ark-x 原始输出，数据已提取）
- 删除 `ark-x-pathprefix-config.json`（临时配置文件）
- 删除 `intermediate.json`（中间解析结果，数据已合并到 `stage1_output.json`）

```bash
rm -rf "<RUN_DIR_ABS>/output" "<RUN_DIR_ABS>/ark-x-output.txt" "<RUN_DIR_ABS>/ark-x-output-pathprefix.txt" "<RUN_DIR_ABS>/ark-x-pathprefix-config.json" "<RUN_DIR_ABS>/intermediate.json"
```

> **产物精简原则**：每个阶段完成后，落盘目录中只保留**一个核心输出文件**（如 `stage1_output.json`），中间产物一律清理。`stage_summary.md` 由编排平台自动生成，无需手动编写。

### 约束

- **不执行分析**：不过滤幽灵路径、不推断分配站点、不查源码。
- **由脚本做确定性解析**：编排器只调用脚本、读取结果、补充 `projectPath`/`sourceMapUrl`。
- **保留原始字段**：`shortestPath` 原文不动，阶段三再处理。
- **公共前缀约束**：`stage1-parser.mjs` 内置的 `extractCommonPrefix` 仅当前缀长度 ≥3 且包含至少一个用户代码节点（`type === 'LeakObject'`）时才产出 `commonPrefix`，否则为 `null`。下游阶段对 `null` 的行为不变。
- **链选择策略**：从 pathPrefix 结果中选择 `retainedSize` 最大的链，确保选中泄漏最多的链。pathPrefix 结果已保证每条链至少包含一个用户代码节点（由步骤 1.3.1 的 tags 过滤保证）。

---

## 阶段二：根因匹配

将阶段一输出的 `processedChains` 与 PatternAgent 自载的泄漏模式经验库进行匹配，识别最可疑的根因假设和引用链上的可疑节点。最终输出 `stage2Output`。

> **`RUN_DIR_ABS` 须在阶段一启动前一次性生成且一次运行内不得重算**。编排器 dispatch PatternAgent 进行根因匹配。进入 **阶段三** 前，必须已收到根因匹配的完整 `stage2Output`。

### 2.1 根因匹配（PatternAgent，引用链分析）

- 用 `Read` 工具读取 `prompts/stage2_pattern_agent.md` 全文
- 追加以下输入数据：

```json
{
  "processedChains": <阶段一返回的 processedChains>,
  "referencesDirAbs": "<SKILL_DIR_ABS>/references",
  "SKILL_DIR_ABS": "<SKILL 目录绝对路径>"
}
```

- Dispatch：
```
Agent({
  description: "Stage 2: Pattern Matching",
  subagent_type: "general-purpose",
  prompt: <stage2_pattern_agent.md 全文> + "\n\n## 输入数据\n" + <JSON>
})
```

- **禁读清单（仅适用于阶段二/阶段四的 SubAgent 分析期）**：`references/` 目录下大部分文件均属各 SubAgent 的经验库/规范资源，由 SubAgent **按需自加载**；编排器在阶段二/阶段四的分析期**不应提前读取**，以免污染上下文、诱导编排器自行做分析推理。
  - **例外（强制允许且必须读取）**：阶段八报告渲染属于纯模板填充（非分析推理），编排器**必须**读取 `references/report-filling-rules.md` 与 `references/report-template-*.md` 来做确定性输出；该行为不属于“提前读取”。

### 2.2 结束条件

编排器须等待 **根因匹配** 达到终态：

- **根因匹配**：PatternAgent 返回可解析的 `stage2Output`（或按 §2.3 降级）。无匹配根因时的兜底由 PatternAgent 自载 `references/leak-unknown-user-node-fallback.md`。

**禁止**在根因匹配完成前启动 **阶段三**。

### 2.3 失败处理

- 根因匹配失败：记录到 `degradation`，使用降级占位 `stage2Output`。

---

## 阶段三：代码信息预处理（Code Preprocessing）

> **待办项约束**：本阶段只应产生 **1 个待办项**（即"阶段三"本身）。编排器**绝对禁止**为阶段三内部的任何子工作（如初始化、过滤、推断、AST 解析、汇总等）创建待办项或子任务。这些工作由 `scripts/stage3-preprocessor.mjs` 一次性完成；编排器只需完成 **projectRoot 确定 + Write → Bash → Bash → Read** 五步。

### 3.0 projectRoot 确定

1. 检查阶段一输出 `processedChains[0].projectPath`。若该字段存在且为**非空字符串**：视为用户已指定本地源码路径，设 `projectRoot = processedChains[0].projectPath`。
2. 若 `projectPath` 不存在或为空字符串：设 `projectRoot` 为当前工程路径（即运行环境的当前工作目录）。编排器可使用 Bash 执行 `pwd` 或等价方式获取当前工作目录的绝对路径。

`projectRoot` 确定后直接注入 §3.1 阶段三脚本的 `--projectRoot` 参数，并作为阶段四 Diff Analyzer 的 `projectRoot` 输入字段（git diff 获取由 Diff Analyzer 通过 Bash 自行执行，见 `prompts/diff_analyzer.md`）。

> **执行时机**：projectRoot 确定必须在 §3.1 脚本执行前完成，因为它是指定源码根目录的前置条件。该步骤仅依赖阶段一数据，不依赖阶段二的根因匹配结果。

### 3.1 运行预处理脚本

1. **Write**：将阶段二合并后的完整 `stage2Output` 序列化为 JSON，写入 `"<RUN_DIR_ABS>/stage3_input.json"`（UTF-8）。

2. **Bash（依赖安装）**：在 shell 中执行：

   ```bash
   cd "<SKILL_DIR_ABS>/scripts" && npm install
   ```

   - 该步骤确保 `arkts-parser.mjs` 所需的 `typescript` 包已安装。`npm install` 只需成功执行一次，后续运行可复用已安装的 `node_modules`。
   - 若失败（如网络不可用），不阻断后续流程（`stage3-preprocessor.mjs` 内部已具备 parser 失败降级逻辑）。

3. **Bash（阶段三脚本）**：在 shell 中执行（参数中的路径均使用实际绝对路径替换占位符）：

    ```bash
    node "<SKILL_DIR_ABS>/scripts/stage3-preprocessor.mjs" \
      --stage2="<RUN_DIR_ABS>/stage3_input.json" \
      --projectRoot="<projectRoot>" \
      --runDir="<RUN_DIR_ABS>" \
      --skillDir="<SKILL_DIR_ABS>" \
      --stackKey="<阶段一返回的 stack_key，若不存在则为空字符串>" \
      --output="<RUN_DIR_ABS>/stage3_output.json"
    ```
    
    其中 `projectRoot` 由 §3.0 确定；`stack_key` 来自阶段一顶层的 `stack_key`。

4. **Read**：读取 `"<RUN_DIR_ABS>/stage3_output.json"`，解析为根对象 `{ "analysisItem": { ... }, "qualityCheck": { ... } }`。须确认 `analysisItem` 含 `degradation` 等完整字段，再将 `analysisItem` 注入阶段四；`qualityCheck` 可用于报告或调试。

### 3.2 失败处理

- 若 Bash 退出码非 0，或 `stage3_output.json` 缺失、无法解析为合法 JSON，或缺少 `analysisItem`：记录失败原因到 `degradation`，使用降级占位 `analysisItem`（见 `types/step-types-stage3.md`）并继续后续阶段（与全局失败恢复策略一致）。

### 3.3 关键约束

> `analysisItem` 的结构定义及完成闸门检查项详见 `types/step-types-stage3.md`。
> 阶段四启动前必须确认 `analysisItem` 已完整产出（含 `degradation` 字段），即使部分数据为降级占位值。

---

## 阶段四：并行分析（SubAgent 并行）

### 4.1 输入与批次构成

阶段四接收阶段三产出的 `analysisItem`（含 `filteredPath`、`chain`、`leakObjectFocus`、`sourceFiles`、`degradation` 等），并据此调度并行分析。

**本批次构成**：
- **始终**：4 个 SubAgent 并行（A Structure / B Diff / C Pattern / D Free）

各 SubAgent 职责简述：
- A：从 stack_key 可疑节点追溯持有路径
- B：判断泄漏是否由近期代码变更引入
- C：验证或修正阶段二的根因假设
- D：从泄漏对象出发自由扫描全工程

> **为什么需要并行分析**：单一视角容易遗漏。四个 SubAgent 从不同的分析维度（结构、变更、模式、探索）独立审视同一泄漏点，阶段五再通过置信度评分筛选最可靠的结论。

### 4.2 发起前：输入构建

在启动任何 SubAgent 之前，完成以下准备（全部在内存中完成，**不**提前 Read prompts/*.md）：

1. **计算 searchScopeHint**（仅 Task D）：从 `analysisItem.leakObjectFocus.filePath` 取相对 `projectRoot` 的 dirname；若无法解析 → `""`

2. **构建输入 JSON**：各 Task 所需字段见下表（`SKILL_DIR_ABS` 为实际值）

| Task | 所需字段                                                                                                                                                                                                   |
|------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| A Structure | `filteredPath, chain, projectRoot, stack_key, leakObjectFocus, sourceFiles, callGraph, parsedJsonPath, allocationSites, sourceFileReachable, degradation, SKILL_DIR_ABS`                               |
| B Diff | `filteredPath, chain, projectRoot, allocationSites, degradation, SKILL_DIR_ABS`                                                                                                                        |
| C Pattern | `step2SelectedResult, step2DiscardedResults, projectRoot, filteredPath, chain, sourceFiles, keyNodeFocus, callGraph, parsedJsonPath, allocationSites, sourceFileReachable, degradation, SKILL_DIR_ABS` |
| D Free | `filteredPath, chain, sourceFiles, leakObjectFocus, projectRoot, searchScopeHint, sourceFileReachable, degradation, SKILL_DIR_ABS`                                                                     |

### 4.3 并行发起 SubAgent

在**同一条回复**中并行发出本批次**全部 4 个** SubAgent 调用。

**包装模板**（每个 SubAgent 的 prompt 统一格式，仅主分析文件不同）：

```
请先 Read <SKILL_DIR_ABS>/prompts/<对应主分析文件> 获取分析指令，
再 Read <SKILL_DIR_ABS>/prompts/shared/subagent-appendix.md 获取输出规则，
然后对「## 输入数据」中的 JSON 执行分析。

## 输入数据
{JSON_A|JSON_B|JSON_C|JSON_D}
```

`{JSON_A|JSON_B|JSON_C|JSON_D}` 为占位符，实际 dispatch 时每个 SubAgent 单独替换为对应输入：
- `JSON_A` → Task A (Structure Analyzer) 在 4.2 构建的输入 JSON
- `JSON_B` → Task B (Diff Analyzer) 在 4.2 构建的输入 JSON
- `JSON_C` → Task C (Pattern Verifier) 在 4.2 构建的输入 JSON
- `JSON_D` → Task D (Free Explorer) 在 4.2 构建的输入 JSON

| Task | 主分析文件 | description |
|------|------------|-------------|
| A | `structure_analyzer.md` | `Task A: Structure Analyzer` |
| B | `diff_analyzer.md` | `Task B: Diff Analyzer` |
| C | `pattern_verifier.md` | `Task C: Pattern Verifier` |
| D | `free_explorer.md` | `Task D: Free Explorer` |

> **为什么编排器不提前 Read prompts/*.md**：这些文件是 SubAgent 的专用分析指令，由 SubAgent 自加载。编排器提前读取会占用自身上下文窗口，且可能诱导编排器在后续阶段自行执行分析逻辑。

### 4.4 等待返回与结果回收

1. **等待本批次全部 4 个 SubAgent 返回**
   - 被调度的 SubAgent 通常在约 10 分钟内完成分析并直接返回 JSON；编排器以 SubAgent 返回消息中的 JSON 为准，无独立超时控制。
2. **从各 SubAgent 返回消息中解析 path JSON**
3. **能解析为合法 path JSON** → 原样放入 `paths`（以 SubAgent 返回的 JSON 为准，即使返回消息中夹杂其他文本）
4. **缺失/空/无法解析** → 对该 `path_id` 填入降级对象：
   ```json
   {
     "path_id": "<p_structure|p_diff|p_pattern|p_explorer>",
     "context_label": "SubAgent 执行失败，使用降级输出",
     "model_text": "## 分析结果\n- 判定: 无法完成\n- 原因: [失败原因简述]\n",
     "logprob_stability": 0.02
   }
   ```
   
组装好 `paths` 后**直接注入阶段五**，不写入审计文件。输出契约详见 `types/step-types-stage4.md`。

> **为什么不能改写 SubAgent 输出**：阶段五的置信度引擎会基于 `model_text` 的完整原文评估证据支撑程度。如果你在这里做总结或改写，置信度评分会认为证据不足，导致高质量路径被误判为低质量。即使输出看起来冗长，也请原样传递。

### 4.4.1 根因充分性校验（编排器硬规则）

在 `paths` 组装完成、进入阶段五之前，编排器必须对每条 path 做一次**根因充分性校验**，并将结果**直接写入 `paths` 各项**的以下字段。该步骤的目的，是把 shared 中”必须追到根因”的要求从 SubAgent 提示提升为编排器硬门槛。

校验完成后，每条 path 将包含以下根因充分性字段（均由编排器写入，SubAgent 不产出）：

```json
{
  “path_id”: “p_structure”,
  “root_cause_qualified”: true,
  “surface_only”: false,
  “upstream_holder_identified”: true,
  “lifecycle_break_identified”: true,
  “cross_layer_attribution_limited”: false,
  “root_cause_notes”: “已识别更上游 holder / 生命周期断点，归因可作为最终根因候选”
}
```

校验时至少回答以下问题：

1. 当前 path 是否只停留在 `closure` / `callback` / `listener` / `anonymous` / `lexical env` 等**最后一跳保活边**？
2. 当前 path 是否明确说明了“**谁在外部持有**该对象/闭包/回调”？
3. 当前 path 是否明确说明了“**哪个生命周期断点或释放链未打通**”？
4. 当前 path 是否已经上探到更上游的 `controller` / `registry` / `container` / `native node` / `holder`？
5. 当前 path 的持有链是否上探到了**不可达源码的上游层**（如 KMP router handler、napi 桥接层、框架内部路由/调度器、平台 SDK 内部容器），且该上游层可能是真正的根因持有者？
6. 若代码里同时存在“正常 cleanup 路径”和“局部 cleanup 缺口”，当前 path 是否已经证明泄漏场景实际走到的是后者，而不是前者被更上游生命周期/路由问题绕过？

判定规则：

- 若 path 仅描述“箭头函数捕获 this”“callback 未清理”“LexicalEnv 持有对象”等现象层信息，但**没有**继续说明外部持有者或生命周期断点，则记为 `surface_only=true`、`root_cause_qualified=false`。
- 若 path 已明确指出更上游 holder、注册表、控制器、NodeContainer / FrameNode / ComponentContent 等持有者，或明确指出缺失的 `aboutToDisappear` / `dispose` / `cleanup` / `off` / `unregister` 释放链，且**不存在“正常 cleanup 路径已存在但未解释为何未触发”的缺口**，则记为 `root_cause_qualified=true`。
- 若 path 只证明了“存在局部 cleanup 缺口”，但**没有**证明这就是泄漏场景实际走到的主退出路径，且**没有**解释正常 cleanup 为什么未触发，则不得标记为 `root_cause_qualified=true`；应在 `root_cause_notes` 中明确说明“仍需确认主退出路径/页面生命周期是否被绕过”。
- 若证据不足以确认已追到根因，可保守标记 `root_cause_qualified=false`，但必须在 `root_cause_notes` 中说明仍缺失哪一跳关键解释。
- **跨层不可达归因限制**：若 path 的持有链上探至不可达源码的上游层（KMP router handler / napi 桥接 / 框架路由等），且 path 将归因终止在 ArkTS 侧而未标注上游不可达层的归因不确定性，则记为 `cross_layer_attribution_limited=true`，并将 `root_cause_qualified` 降为 `false`（因为证据链在不可达源码处中断，无法确认根因是否在更上游）。`root_cause_notes` 中须注明”持有链上探至 [具体上游层]（源码不可达），无法确认该层是否存在根因”。

> 该步骤不要求编排器重写 SubAgent 文本；它只是在进入阶段五前，为每条 path 写入根因充分性字段，供阶段五排序融合直接从路径对象读取。

### 4.5 阶段四关键约束与原因

| 约束 | 原因 |
|------|------|
| 启动任何 SubAgent 前，阶段三必须已完成 | `analysisItem` 是阶段四的唯一输入源；跳过阶段三意味着 SubAgent 没有数据可分析 |
| 编排器不得在发起前 Read prompts/*.md | 这些指令是 SubAgent 的专用资源；编排器读取会占用上下文并可能诱导自行分析 |
| 同一条回复内完成发起前准备并全部发出 | 减少等待时间；串行发出会导致总耗时 = 各 SubAgent 耗时之和 |
| 以 SubAgent 返回的 JSON 为准，不得改写 | 阶段五置信度引擎依赖原始文本；改写会导致评分失真 |
| 组装后 paths 直接注入阶段五，不落盘 | `paths` 是阶段五的实时输入；落盘会增加 I/O 且不带来额外价值 |
| 进入阶段五前必须完成根因充分性校验并写入 `paths` | shared 的”必须追到根因”必须在编排器侧收敛；不能等到阶段六/七再临时选根因 |
| 不得代写任何 path 的正文 | 分析文本必须由专职 SubAgent 生成；编排器代写会绕过专用分析逻辑，降低诊断质量 |

---

## 阶段五：置信度分析（Confidence Synthesis）

> **执行方式**：本阶段由**编排器直接执行**（Bash tool + Read tool），不通过 SubAgent dispatch。因为本阶段只涉及机械的数据组装和 CLI 命令执行，无需 LLM 推理。

### Step 5.1：泄漏路径置信度（`confidence/` 包，推荐）

当已具备 **`processedChains`（至少一条，主链为 `[0]`，由 `chain[].node` 表示有序引用链）** 及与主链 **`leakObject` 对应的泄漏对象标识**（组 batch 时写为顶层 **`leak_object_id`**），且对同一泄漏点存在 **一条或多条** 分析路径（不同上下文、不同推理分支、或并行模型输出）时，应用本步骤对路径打分并排序，避免把低质量叙述当成主结论。

**目录**：`CONFIDENCE_DIR_ABS` = `<SKILL_DIR_ABS>/confidence`（规范见 `confidence/CONFIDENCE_SPEC.md`，输入契约见 `confidence/schemas/batch_eval.schema.json`）。

**组装说明**：`score` 的输入为完整 batch（见 schema）。**`paths`** 取自**阶段四** §4.3；**`processedChains` 与 `stack_key`** 来自**阶段一**输出。**`leak_object_id`** 为 batch 契约字段，**语义**对应阶段一主链的 **`processedChains[0].leakObject`**。`confidence/schemas/batch_eval.schema.json` 要求 **`leak_object_id` 为非空字符串**，故组 batch 时须由编排器从 **`processedChains[0].leakObject`** 按与 `confidence/lib/models.js` 中 `leakObjectIdFromLeakObject` 相同规则生成（取 `className`），**不得**期望阶段一 JSON 已自带该键。以上与 `paths` **并列**于 batch 根对象，结构同 `confidence/examples/batch.example.json`。

**与本 Skill 阶段一数据的对应关系、batch JSON 组装说明及评分输出展示要求**详见 `types/step-types-stage5.md`。

1. **组装 batch JSON**（字段含义与示例一致）：
   - 复制 `confidence/examples/batch.example.json` 为工作文件（或等价结构），填写：
     - `processedChains`：阶段一结构数组，主链为 **`[0]`**（与快照一致的有序节点见 `chain[].node`）
     - `stack_key`：与阶段一输出一致
     - `leak_object_id`：泄漏对象 id（与 **`processedChains[0].leakObject`** 对齐；由编排器自 `leakObject` 生成，须满足 batch schema 非空约束）
     - `processedChains[0].projectPath`：用户工程根目录的 **绝对路径**，或相对于**评分基准目录**的相对路径（与阶段一 `projectPath` 一致；用于阶段2 校验 `*.ets` 等路径是否存在；使用 stdin/stdout 评分时，**基准目录**为下述 `--base` 参数，建议与阶段三确定的 `projectRoot` 的绝对路径一致）
    - `paths`：**填入阶段四** §4.3 产出的 `paths` 数组（含 `p_structure`/`p_diff`/`p_pattern`/`p_explorer` 四条，每条须已为 `model_path`）；若需补写可选字段，仍须符合 schema。

2. **执行评分**（在 shell 中 `cd` 到 `CONFIDENCE_DIR_ABS` 再运行；需 **Node.js ≥ 18**）。**推荐（Skill 主路径）**：通过 stdin/stdout 传递 batch 与 ranked。

   ```bash
   cd "<CONFIDENCE_DIR_ABS>"
   # 将 <BASE_ABS> 设为阶段三/阶段一已确定的 projectRoot 绝对路径（与 batch 中 projectPath 的解析基准一致）
   printf '%s' '<BATCH_JSON_STRING>' | node bin/cli.mjs score --stdin --stdout --base "<BASE_ABS>"
   ```

3. **解析评分输出**：从 stdout 解析完整 JSON（结构见 `confidence/schemas/ranked_output.schema.json`），得到 `ranked` 与 `discarded` 的**原始置信度排序**。随后进入 Step 5.2 执行融合排序。

若当前分析只有 **单条** 路径且无并行候选，可跳过本步骤；若存在 **多种根因假设**，则 **不应跳过**。

### Step 5.2：根因充分性融合排序

评分完成后，编排器须直接读取 `ranked` 各项的根因充分性字段（`root_cause_qualified`、`surface_only`、`cross_layer_attribution_limited` 等，已在阶段四校验时写入 `paths` 并随 batch 流入），在内存中对**Step 5.1 产出的 `ranked`** 执行一次**根因充分性融合排序**。

融合规则：

1. 若存在 `root_cause_qualified=true` 的路径，则 `surface_only=true` 的路径不得仅凭更高 `confidence` 直接排在其前面。
2. 若表层路径与根因路径的 `confidence` 差距 **≤ 0.12**，则阶段五最终 `ranked` **必须**优先根因路径。
3. 若表层路径 `confidence` 更高且差距 **> 0.12**，但根因路径已明确识别更上游 holder / 生命周期断点（`upstream_holder_identified=true` 或 `lifecycle_break_identified=true`），则阶段五应直接在本阶段完成 override，并将该根因路径排在更前位置，同时在内部记录 `root_cause_notes` 说明重排原因。
4. 仅当所有路径均 `root_cause_qualified=false` 时，才允许保留纯 `confidence` 顺序作为阶段五最终 `ranked`。
5. **跨层不可达归因降权**：若某条路径的 `cross_layer_attribution_limited=true`（即持有链上探至不可达源码的上游层，但归因被强行终止在 ArkTS 侧），则该路径在融合排序中应被降权处理——即使其 `confidence` 较高，也不得排在 `root_cause_qualified=true` 且 `cross_layer_attribution_limited=false` 的路径前面。若所有路径均 `cross_layer_attribution_limited=true`，则保留 `confidence` 顺序，但须在最终报告的归因章节中标注”跨层归因受限”。
6. 阶段五结束后，`ranked[0]` 的语义即为：**”已综合置信度与根因充分性后的首选路径”**。

### Step 5.3：评分结果输出

融合排序完成后，阶段五最终 `ranked` 即对外可消费的排序结果。对用户可见报告须在按 `references/report-filling-rules.md` 选择并填充的模板（`report-template-normal.md` 或 `report-template-degraded.md`）中整合呈现阶段五评分（通常以**最终 `ranked` 的前 2 条**作为阶段七裁定输入，并与阶段五 `adopt_path_id` 在「根因分析」的「可信度」字段对齐）。**不单独成章「泄漏路径置信度」，`ranked` / `discarded` 字段含义及与阶段四叙述的对照关系见 `types/step-types-stage5.md`**。

> 阶段五结束后，编排器在内存中持有 `ranked` 与 `discarded`；其中 `ranked` 已完成根因充分性融合，**不**在 `RUN_DIR_ABS` 下写入 batch 或 ranked 文件，直接进入阶段六修复生成。

### Step 5.4：采纳路径裁定（编排器直接执行）

在融合排序完成后，编排器对 `ranked` 执行以下裁定步骤：

1. **排除 diff 不可用的 p_diff**：若 `ranked` 中存在 `path_id == "p_diff"` 且 `logprob_stability <= 0.02`，则该条目不参与后续筛选。记录 `p_diff_excluded = true`，否则 `p_diff_excluded = false`。
2. 从剩余 `ranked` 条目中筛选 `band` 为 `high` 或 `medium` 的，记为 `qualified`。
3. 若 `qualified` 为空：
   - 设 `adopt_path_id = ""`，`secondary_path_id = ""`。
   - 若 `p_diff_excluded` 为 true，设 `anomaly = "p_diff_excluded_and_no_other_qualified"`；
   - 否则设 `anomaly = "no_qualified_paths"`。
   - 阶段七（报告输出）走降级分支。
4. 否则：
   - 设 `adopt_path_id = qualified[0].path_id`。
   - 若 `qualified[1]` 存在，设 `secondary_path_id = qualified[1].path_id`；否则设 `secondary_path_id = ""`。
   - 若 `p_diff_excluded` 为 true，设 `anomaly = "p_diff_excluded"`；否则设 `anomaly = ""`。

裁定结果作为阶段五输出的附加字段（与 `ranked`/`discarded` 并列），直接注入阶段六。

## 阶段六：修复生成（Fix Generation）

> **执行方式**：编排器 dispatch 一个 Fix Generator SubAgent，基于阶段五最终首选归因生成修复建议。
> **为什么单独分阶段**：阶段四的并行 SubAgent 各自独立分析，若每个都输出修复，会导致修复建议质量参差不齐、互相矛盾。将修复生成集中在阶段六，可确保修复基于阶段五已经完成“置信度 + 根因充分性”融合后的最优归因，且由专职 SubAgent 统一输出代码级修复建议。当前可达文件以 diff 为主；若涉及跨仓/不可达文件且源码不可获取，则以文字修改思路补充。

### 6.1 输入构建

阶段六的输入须包含以下信息：

1. **被采纳的归因路径**：取阶段五输出的 `adopt_path_id` 对应路径（不再固定取 `ranked[0]`）。
   - `adopt_path_id`：阶段五 Step 5.4 确定的采纳路径 id
   - `model_text`：按 `adopt_path_id` 从阶段四 `paths[]` 中查找对应项的 `model_text` 完整原文
   - `root_cause_qualified`：来自 `paths[]` 对应项的内嵌字段
2. **引用链与工程上下文**（来自阶段一/三内存数据）：
   - `processedChains`
   - `stack_key`
   - `leak_object_id`
   - `projectRoot`
   - `sourceFiles`
   - `degradation`

### 6.2 发起 Fix Generator SubAgent

编排器构造输入 JSON 后 dispatch：

```
Agent({
  description: "Task E: Fix Generator",
  subagent_type: "general-purpose",
  prompt: "请先 Read <SKILL_DIR_ABS>/prompts/fix_generator.md 获取分析指令，然后对「## 输入数据」中的 JSON 执行分析。\n\n## 输入数据\n" + <输入JSON>
})
```

### 6.3 结果回收

- SubAgent 返回可解析的 fix JSON → 提取 `fix_suggestion` 与 `fix_rationale`，组装为 `fixOutput`
- 无法解析或失败 → `fixOutput = { fix_suggestion: "", fix_rationale: "Fix Generator 执行失败，未生成修复建议。", fix_failed: true }`

`fixOutput` 仅在内存中传递，不写入审计文件。

## 阶段七：报告输出（编排器直接执行）

> **执行方式**：编排器直接执行，不通过 SubAgent dispatch。
> **核心目标**：将阶段五裁定后的最终分析报告写入 `RUN_DIR_ABS/diagnostic_report.md` 文件，作为本次诊断的最终产物。

### 7.1 输出原则

1. 按 `references/report-filling-rules.md` 的分支选择逻辑读取对应模板（`report-template-normal.md` 或 `report-template-degraded.md`），填充后将完整报告写入文件。
2. 使用 `Write` 工具将报告写入 `"<RUN_DIR_ABS>/diagnostic_report.md"`。
3. 报告文件内容只能包含**完整报告正文**。除模板渲染后的报告内容外，不得添加任何前言、说明、总结、复盘、提示、致谢或结束语。

4. **确定性输出硬约束（防止模型自由发挥）**：
   - 报告正文的第一行**必须**严格等于：`# HarmonyOS ArkTS 内存泄漏诊断报告`。
   - 报告正文必须来自模板（`report-template-normal.md` 或 `report-template-degraded.md`）的**逐字填充结果**（仅做占位符替换与条件渲染），**不得**自行改写章节标题、增加/删除章节、调整章节顺序。

### 7.2 绝对禁止

- **MUST DO NOT**在报告中包含"我已经按要求完成""已完成报告""报告已生成""执行完毕""技能执行结束"等空话或流程收尾语。
- **MUST DO NOT**在报告中包含"下面是报告""以下是分析报告""详见下文""见文件"等与报告正文无关的引导语。
- **MUST DO NOT**在报告中输出任何自检、过程描述、规则说明、占位符说明、复盘或附加解释。
- **MUST DO NOT**将报告写入 `diagnostic_report.md` 以外的任何文件。
- **MUST DO NOT**在对话回复中重复输出报告全文（报告已写入文件，无需在对话中重复）。

### 7.3 报告填充与渲染

1. **MUST**按 `references/report-filling-rules.md` 的"占位符填充规则表"逐项替换模板占位符。
2. **MUST**按 `references/report-filling-rules.md` 的"渲染约束"与"输出格式强制约束"填充模板。
3. 关键约束：
   - `fix_suggestion` 须直接复制原始全文，**绝对禁止概括、筛选或改写**
   - 若 `fix_suggestion` 无效（空 / null / 含"落盘""json"等元话语句），优先从同路径 `model_text` 中截取 `## 修复建议` 或 `### 修复` 章节替代
   - 报告作为纯 Markdown 文本写入文件，**严禁外层 Markdown 代码块标记包裹**


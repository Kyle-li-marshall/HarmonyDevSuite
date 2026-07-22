# 阶段三：输出类型定义

## analysisItem 输出结构

阶段三（PreprocessAgent）完成后输出完整的 `analysisItem`。

```jsonc
{
  "step2SelectedResult": {...},
  "step2DiscardedResults": [...],
  "className": "...",
  "retainedSize": "...",
  "retainedSizePercent": "...",
  "filteredPath": "...",
  "allocationSites": [...],
  "chain": [
    { "node": "SyntheticRoot", "distance": 0, "type": "GC_Root" },
    { "node": "LexicalEnv", "distance": 1, "type": "LexicalEnv", "filePath": "...", "line": 1 },
    { "node": "#DataManager(line:42)", "distance": 2, "type": "Object", "filePath": "...", "line": 42 }
  ],
  "leakObjectFocus": {
    "className": "com.example.DataManager",
    "filePath": "src/main/ets/managers/DataManager.ets",
    "line": 42
  },
  "stack_key": "com.example.SomeClass#methodName",
  "keyNodeFocus": {
    "node": "LexicalEnv",
    "distance": 1,
    "filePath": "src/main/ets/managers/DataManager.ets",
    "line": 1
  },
  "sourceFiles": ["path/to/A.ets", "path/to/B.ets"],
  "sourceFileReachable": { "path/to/A.ets": true, "path/to/B.ets": false },
  "callGraph": [
    { "from": { "file": "...", "className": "...", "methodName": "..." }, "to": { "file": "...", "className": "...", "methodName": "..." } }
  ],
  "parsedJsonPath": "<runDirAbs>/parsed.json",
  "degradation": {
    "missing_source_files": [],
    "unreachable_files": ["path/to/B.ets"],
    "no_allocation_sites": false,
    "no_parser": false,
    "parser_error": "",
    "callGraph_truncated": false,
    "callGraph_truncated_from": 0,
    "discarded_truncated": false
  }
}
```

## 新增字段说明

| 字段路径 | 类型 | 含义 |
|---------|------|------|
| `step2SelectedResult` | object | 阶段二 `selectedResult`，字段见 `types/step-types-stage2.md` |
| `step2DiscardedResults` | object[] | 阶段二 `discardedResults`；已按经验库 §12 排序；超过 3 条时截断为 Top 3 |
| `stack_key` | string | 前置分析输出的可疑位置标识。Structure Analyzer 以此为分析起点，通过调用链关系追溯 stack_key 节点与 leakObject 之间的持有路径。若为空字符串表示前置分析未提供。 |
| `leakObjectFocus` | object | 泄漏对象身份标识。Structure Analyzer 用来确认持有路径终点，Free Explorer 用来作为探索锚点。含 className（泄漏对象类名）、filePath（源码文件路径）、line（行号） |
| `keyNodeFocus` | object | Pattern Verifier 的分析起点。含 node（关键节点名）、distance（到泄漏对象的距离）、filePath（对应源码路径，可能为 null）、line（行号） |
| `chain` | array | 结构化调用链数组，与阶段一 `processedChains[0].chain` 一致。每个节点含 node（节点名）、distance（到泄漏对象距离）、type（节点类型：GC_Root/LexicalEnv/Object 等）、filePath（源码路径）、line（行号）。供阶段四 SubAgent 直接使用 |
| `sourceFiles` | string[] | 引用链中所有节点涉及的源文件路径列表（.ets）。**阶段三已对不可达路径执行 Glob 修正**（优先利用原路径后缀精确匹配，命中单条时替换原路径），阶段四应直接使用修正后的路径，不得对非关键文件重复 Glob |
| `retainedSize` | string | 泄漏对象的保留大小格式化字符串，由阶段一的 `leakObject.retainedSize`（字节）拼接 `" bytes"` 得到，如 `"52428800 bytes"`。 |
| `retainedSizePercent` | string | 泄漏对象的占堆百分比格式化字符串，由阶段一的 `leakObject.retainedSizePercent` 拼接 `"%"` 得到，如 `"15.2%"`。 |
| `sourceFileReachable` | object | 各源文件是否**存在且可读**的标记（相对 `projectRoot` 解析后 `fs.accessSync(..., R_OK)` 成功为 `true`），key 为文件路径，value 为 boolean。SubAgent 据此决定是否尝试读取。**阶段三已完成路径修正与可达性校验**，阶段四 Structure/Pattern SubAgent 不得对 `sourceFileReachable === false` 的普通文件重复发起 Glob |
| `callGraph` | array | 结构化调用图数组，由 `arkts-parser.mjs` 解析器输出。每个元素含 `from`/`to` 对象，分别包括 `file`、`className`、`methodName`。阶段四 Structure/Pattern SubAgent 据此追溯跨文件调用关系 |
| `parsedJsonPath` | string | 解析器输出文件路径。阶段四 Structure/Pattern SubAgent 按需读取 |
| `degradation.missing_source_files` | string[] | 无法定位的文件路径列表，包含两类：① `chainFiles` 中传给解析器前已不存在的文件；② Glob 修正后仍无法定位或命中多条歧义结果的原路径（如 `"glob_ambiguous: 命中 3 条"`） |
| `degradation.unreachable_files` | string[] | Direct 层中无法读取的文件路径列表 |
| `degradation.no_parser` | boolean | 解析器运行失败时为 `true`。Structure/Pattern SubAgent 据此回退到 Grep 搜索 |
| `degradation.parser_error` | string | 解析器错误信息（如有） |
| `degradation.no_stack_key` | boolean | 阶段一未提供有效的 `stack_key` 时为 `true`。Structure Analyzer 据此回退到 leakObjectFocus 起点分析模式 |
| `degradation.callGraph_truncated` | boolean | `callGraph` 在链相关过滤后仍超过 50 条边而截断时为 `true` |
| `degradation.callGraph_truncated_from` | number | 截断前的边数；未截断时为 `0` |
| `degradation.discarded_truncated` | boolean | `step2DiscardedResults` 原始条数超过 3 条、已截断为 Top 3 时为 `true` |

## 完成闸门检查项

> **软闸门设计**：所有 5 项必须"已执行"（而非"已通过"）。因源码缺失导致的失败不阻断流水线，但必须记录到 `analysisItem.degradation` 中。
>
> **注意**：以下 Step 3.0~3.4 为脚本内部的子步骤。编排器层面的 §3.0 projectRoot 确定在脚本执行前由编排器完成，不在此检查范围内。

- [ ] Step 3.0 analysisItem 已初始化（含 `projectRoot` 注入）
- [ ] Step 3.1 幽灵路径过滤已执行（filteredPath 已生成，此步不可降级，必须完成）
- [ ] Step 3.2 分配站点推断已执行（如未找到分配站点，记录 `allocationSites: []`）
- [ ] Step 3.3 AST 解析与源码材料构建已执行（解析器运行 + sourceFiles/callGraph/focus 节点构建完成；如源码不可达，记录到 degradation）
- [ ] Step 3.4 汇总与质量验证已执行（`qualityCheck` 已记录 allPassed/warnings/degraded/action）

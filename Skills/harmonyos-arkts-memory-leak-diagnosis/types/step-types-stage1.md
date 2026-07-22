# 阶段一输出类型定义

## 标准化输出格式

**阶段一输出（标准化后）**：

```json
{
  "processedChains": [
    {
      "chainId": "chain-001",
      "leakObject": {
        "className": "DataManager",
        "filePath": "src/main/ets/managers/DataManager.ets",
        "retainedSize": 52428800,
        "retainedSizePercent": 15.2,
        "shallowSize": 1024,
        "instanceCount": 1
      },
      "chain": [
        {"node": "SyntheticRoot", "distance": 0, "type": "GC_Root"},
        {
          "node": "LexicalEnv",
          "distance": 1,
          "type": "LexicalEnv",
          "filePath": "src/main/ets/managers/DataManager.ets",
          "line": 1
        },
        {
          "node": "DataManager",
          "distance": 2,
          "type": "LeakObject",
          "filePath": "src/main/ets/managers/DataManager.ets",
          "line": 42
        }
      ],
      "snapshotFile": "xxx.heapsnapshot",
      "sourceMapUrl": "entry/build/default/outputs/default/mapping/sourceMaps.map",
      "projectPath": "/path/to/project",
      "deobfuscated": false
    }
  ],
  "stack_key": "DataManager@src/main/ets/managers/DataManager.ets:42",
  "commonPrefix": {
    "prefixChain": [
      {"distance": 0, "node": "SyntheticRoot", "type": "GC_Root"},
      {"distance": 1, "node": "LexicalEnv", "type": "LexicalEnv"}
    ],
    "divergenceNode": {"distance": 1, "node": "LexicalEnv", "type": "LexicalEnv"},
    "siblingChains": [
      {
        "shortestPath": "AnotherClass <- LexicalEnv <- SyntheticRoot",
        "retainedSize": 10485760
      }
    ],
    "suspectHolder": {
      "node": "DataManager",
      "distance": 2,
      "type": "LeakObject",
      "filePath": "src/main/ets/managers/DataManager.ets",
      "line": 42
    }
  }
}
```

## 字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `chainId` | String | 是 | 引用链唯一标识 |
| `stack_key` | String | 是 |引用链上的某个节点，问题发生的可疑位置。`leakObject` 标识的是发生泄漏的实例对象本身，而 `stack_key` 是基于引用链分析，猜测可能在这里发生了问题导致泄漏。 |
| `leakObject` | Object | 是 | 泄漏实例对象 |
| `leakObject.className` | String | 是 | 类名 |
| `leakObject.filePath` | String | 否 | 泄漏对象所在文件路径。阶段一若提供了 `sourceMapUrl`，`stage1-parser.mjs` 在解析时即时反解为编译前的原始源文件路径 |
| `leakObject.line` | Number | 否 | 泄漏对象所在行号 |
| `leakObject.retainedSize` | Number | 是 | 保留大小，**单位为字节（bytes）**。必须是**正整数**（> 0），不允许携带单位后缀（如 `"512 KB"`、`"1.5 MB"`）。 |
| `leakObject.retainedSizePercent` | Number | 否 | 占堆百分比 |
| `leakObject.shallowSize` | Number | 否 | 浅层大小，**单位为字节（bytes）**。必须是**非负整数**（≥ 0），不允许携带单位后缀（如 `"512 KB"`、`"1.5 MB"`）。 |
| `leakObject.instanceCount` | Number | 是 | 实例数量 |
| `chain` | Array | 是 | 引用链节点数组 |
| `chain[].node` | String | 是 | 节点名称 |
| `chain[].distance` | Number | 是 | 距离 GC Root 的距离 |
| `chain[].type` | String | 是 | 节点类型 |
| `chain[].filePath` | String | 否 | 节点所在文件路径。阶段一若提供了 `sourceMapUrl`，`stage1-parser.mjs` 在解析节点时即时反解为编译前的原始源文件路径 |
| `chain[].line` | Number | 否 | 节点所在行号 |
| `chain[].functionName` | String | 否 | 函数名（如有） |
| `deobfuscated` | Boolean | 否 | 是否已执行反混淆处理 |
| `snapshotFile` | String | 否 | 来源堆快照文件名。**当输入为 `.heapsnapshot` 或 `.rawheap` 时，由阶段零自动填充。** |
| `sourceMapUrl` | String | 否 | HarmonyOS ArkTS sourceMap 文件路径。**阶段零不会自动推断此字段，需用户在输入 JSON 时提供或在阶段一前补充。** 若提供此字段，`stage1-parser.mjs` 在解析阶段即时完成反解 |
| `projectPath` | String | 否 | 项目根路径。**当输入为快照时，优先从用户输入获取，其次使用当前工作目录。** |
| `commonPrefix` | Object / null | 否 | 公共前缀信息。从 Top 10 引用链中提取的与 Top 1 共享 GC Root 起始段的最长公共前缀。无兄弟链时为 `null` |
| `commonPrefix.prefixChain` | Array | 是 | 从 GC Root 开始的最长公共前缀节点数组，结构与 `chain` 一致 |
| `commonPrefix.divergenceNode` | Object | 是 | 分叉点 = 公共前缀的最后一个节点，嫌疑焦点位置 |
| `commonPrefix.suspectHolder` | Object / null | 是 | 可疑的共同持有者。往 GC Root 方向找到的最近用户代码节点；若分叉点本身即为 LeakObject 则等于 divergenceNode，否则为 prefixChain 中最近的 LeakObject |
| `commonPrefix.siblingChains` | Array | 是 | 共享该前缀的兄弟链列表，至少 1 条 |
| `commonPrefix.siblingChains[].shortestPath` | String | 是 | 该兄弟链的完整 ShortestPath（原始文本） |
| `commonPrefix.siblingChains[].retainedSize` | Number | 是 | 该兄弟链的 retained size（字节） |

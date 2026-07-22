# 阶段二：输出类型定义

> **根因匹配输出**：顶层 `stage2Output` 由 PatternAgent 生成。

## 最可疑场景输出格式

```json
{
  "stage1Output": {
    "processedChains": [
      {
        "chainId": "chain-001",
        "leakObject": {
          "className": "com.example.EntryComponent",
          "retainedSize": 52428800,
          "retainedSizePercent": 15.2,
          "shallowSize": 1024,
          "instanceCount": 5
        },
        "chain": [
          {"node": "SyntheticRoot", "distance": 0, "type": "GC_Root"},
          {"node": "anonymous", "distance": 1, "type": "closure"},
          {
            "node": "lexical_env",
            "distance": 2,
            "type": "LexicalEnv",
            "filePath": "src/main/ets/components/EntryComponent.ets",
            "line": 88
          }
        ],
        "snapshotFile": "xxx.heapsnapshot",
        "harmonySystemVersion": "HarmonyOS 6.0.0",
        "sourceMapUrl": "entry/build/default/outputs/default/mapping/sourceMaps.map",
        "projectPath": "/path/to/project",
        "deobfuscated": true
      }
    ]
  },
  "selectedResult": {
    "modelName": "UI 动态节点泄漏",
    "rootCauseType": "UI 动态节点或 Native 回调未释放",
    "confidence": 0.65,
    "lifecycleBreakpointHints": ["未调 dispose()"],
    "fixDirectionHints": ["aboutToDisappear 调用 dispose"],
    "sourceVerificationRequired": ["是否使用 NodeController"],
    "matchDetails": {
      "evidence": {
        "keyNode": "anonymous",
        "distance": 1,
        "pathPattern": "SyntheticRoot → anonymous → lexical_env → EntryComponent"
      }
    },
    "selectionReason": "链上宏观路由假设，需阶段四 Pattern 验证；UI 动态节点信号明确"
  },
  "discardedResults": [
    {
      "modelName": "外部注册表回调泄漏",
      "rootCauseType": "跨层闭包-外部注册表持有",
      "confidence": 0.66,
      "matchDetails": {
        "evidence": {
          "keyNode": "#onFeedShowChange",
          "distance": 2,
          "pathPattern": "SyntheticRoot → eventHub → #onFeedShowChange → lexical_env → EntryComponent"
        }
      },
      "sourceVerificationRequired": [
        "回调在何处 register？",
        "aboutToDisappear 是否对称解绑？"
      ],
      "discardReason": "eventHub 监听信号存在，但 §11 规则 4 UI 动态节点更明确"
    }
  ],
  "degradation": {}
}
```

## 字段说明
 
| 字段路径 | 类型 | 含义 |
|---------|------|------|
| `stage1Output` | object | 阶段一的输出 JSON，不做修改地原样嵌入。 |
| `stage1Output.processedChains` | object[] | 标准化后的引用链数组。`leakObject.retainedSize` / `shallowSize` 单位为字节。 |
| `selectedResult` | object | 最终选中的最可疑场景（= dominant 模型对应候选）。 |
| `selectedResult.modelName` | string | 宏观模型唯一标识（固定中文字符串，见 `synthetic-root-macro-models.md` §2.4）。 |
| `selectedResult.rootCauseType` | string | 更细的中文标签，可与 `modelName` 相同或更具体。 |
| `selectedResult.confidence` | number | Soft-match 置信度（0~1，五模型建议 0.55~0.75）。 |
| `selectedResult.lifecycleBreakpointHints` | string[] | 生命周期断点可读短句（见经验库各模型 §生命周期断点）；阶段四 Pattern Verifier 推导 Grep 关键词。 |
| `selectedResult.fixDirectionHints` | string[] | 整改方向提示（供阶段六 Fix Generator；阶段四不消费）。 |
| `selectedResult.sourceVerificationRequired` | string[] | 阶段四 Pattern Verifier 主假设逐项验证清单。 |
| `selectedResult.matchDetails` | object | 规则匹配细节。 |
| `selectedResult.matchDetails.evidence.keyNode` | string | 最能代表该模型的链上节点。 |
| `selectedResult.matchDetails.evidence.distance` | number | keyNode 的 distance。 |
| `selectedResult.matchDetails.evidence.pathPattern` | string | 简化的 node 串联路径。 |
| `selectedResult.selectionReason` | string | 选择理由；须含「链上宏观路由假设，需阶段四 Pattern 验证」。 |
| `discardedResults` | object[] | 未入选候选；按经验库 §12 排序序位升序排列；阶段四最多验证第一条。 |
| `discardedResults[].modelName` | string | 未入选宏观模型名。 |
| `discardedResults[].rootCauseType` | string | 更细中文标签。 |
| `discardedResults[].confidence` | number | Soft-match 置信度。 |
| `discardedResults[].matchDetails.evidence.keyNode` | string | 该模型对应的链上关键节点。 |
| `discardedResults[].matchDetails.evidence.distance` | number | keyNode 的 distance。 |
| `discardedResults[].matchDetails.evidence.pathPattern` | string | 简化的 node 串联路径。 |
| `discardedResults[].sourceVerificationRequired` | string[] | 备选验证清单，最多 4 项。 |
| `discardedResults[].discardReason` | string | 一句说明为何未选为 dominant。 |

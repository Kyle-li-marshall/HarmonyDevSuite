# 引用链未分类泄漏 — 兜底策略

## 适用场景

当 `processedChains[0]` 经 **`synthetic-root-macro-models.md` 五模型评估后均未命中**，或 **GC Root 非 `SyntheticRoot`** 时，启用本兜底。

## 判断逻辑

1. 遍历当前引用链 `chain` 中的所有节点
2. 筛选出**包含 `filePath` 字段**的节点（即用户信息节点）
3. 在这些节点中，选取 **`distance` 最大**（离 GC Root 最远）的节点作为可疑对象
4. 将该节点构造为低置信度候选结果

## 兜底结果格式

```json
{
  "modelName": "引用链未分类泄漏",
  "rootCauseType": "未知根因-用户代码节点嫌疑最大",
  "confidence": 0.30,
  "matchDetails": {
    "evidence": {
      "keyNode": "{distance最大且含filePath的节点名称}",
      "distance": 5,
      "pathPattern": "SyntheticRoot → ... → {keyNode} → 泄漏对象",
      "fallbackReason": "该节点是引用链中离 GC Root 最远的用户代码节点，可疑度最高"
    }
  },
  "selectionReason": "五模型均未命中（或 GC Root 非 SyntheticRoot），采用兜底：选取 distance 最大的用户信息节点；链上宏观路由假设，需阶段四 Pattern 验证"
}
```

## 约束

- 本兜底**仅在没有五模型命中时**作为 `selectedResult`
- 若五模型有任一命中，按 `synthetic-root-macro-models.md` §11 选 dominant，不采用兜底覆盖
- 若引用链中不存在任何包含 `filePath` 的节点，仍输出兜底结构，`selectionReason` 说明缺少可定位用户代码节点

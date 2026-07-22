# HarmonyOS ArkTS 内存泄漏诊断报告

## 1. 问题描述

- Issue ID：{issueId}
- 问题类型：{issueType}
- 泄漏对象：{leakObject}
- 内存大小：{memorySize}
- 影响范围：{impactScope}
- 问题描述：{issueDescription}

## 2. 引用链摘要

- 诊断结果：{rootCauseOneLiner_1}

鸿蒙内存泄漏的根本原因是 {rootCauseSummary}。

关键节点证据：

1. {evidence_1}

2. {evidence_2}

## 3. 根因分析

### 3.1 最终判定

{finalAttribution}

### 3.2 关键问题定位

{coreProblem}

### 3.3 泄漏机制分解

{leakMechanismDetail}
- 泄漏触发场景：{triggerScenario}
- 未释放原因：{unreleasedReason}


## 4. 修复建议

{fixSuggestionText_1}

```diff
{fixSuggestionDiff_1}
```

## 6. 验证建议

1. 复现触发场景，确保相关页面/面板退出后 owner 对象生命周期结束。
2. 修复后对比修复前后同类 HmObject 的实例数与 retained size 是否下降。
3. 关注引用链中 `stateMgmt.js#JSObject` / `js_proxy` 是否仍持续保活关键对象。

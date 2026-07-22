# 泄漏分析置信度规范

实现以本目录 **Node.js** 源码为准（`lib/`、`bin/cli.mjs`）；本文为速查。

## 目标与边界

置信度评估**结构合理性、输入一致性、规则匹配、特指性、负证据与多链叙述一致性**，**不判断**归因或修复在语义上是否「真对」。分数**不是**经标注集校准的「正确概率」。`structural_detail.interpretation_hint` 为未校准说明文字；若需要可复现的通过率含义，应用历史复核样本做 **calibration 分桶**（可并行输出 `calibrated_tier` 等字段，与原始 `confidence` 并存）。

本目录 `confidence/` 的职责边界是：**只产出基于输入一致性与结构信号的原始 `confidence` 排序**。诸如”是否已追到真正根因””是否应让根因路径覆盖表层高分路径”之类的**根因充分性业务裁定**，不在本包内完成，而应由 Skill 编排器在**阶段五**直接读取 `paths` 各项内嵌的根因充分性字段（`root_cause_qualified`、`surface_only` 等）做融合排序。因此，`confidence/` 包本身不直接 override 最终名次，但会透传这些字段到 `ScoredPath` 输出中。

## 数据流

1. **输入**：**`processedChains`**（至少一条，主链为 `[0]`，由 `chain[].node` 导出快照有序链；工程根目录见 **`[0].projectPath`**，与阶段一字段同义）、**`stack_key`**（阶段一输出）、**`leak_object_id`**（与上述并列于 batch 根）、**`paths`**（阶段四）；每条路径为模型正文、`logprob_stability`、结构化 `claimed_*`，以及根因充分性字段（`root_cause_qualified`、`surface_only`、`upstream_holder_identified`、`lifecycle_break_identified`、`cross_layer_attribution_limited`、`root_cause_notes`）。
2. **包内**：阶段1 → 阶段2 → Stage4（fidelity、gc proximity、harmony rule、contradiction、specificity、multi-chain、input quality）→ logprob 钳位 → `structural_composite` → `blend_scores`。
3. **输出**：`ranked`（按置信度降序排列的合格路径）与 `discarded`（未通过的路径）。每条路径对外暴露 `path_id`、`confidence`、`band`。

## 与阶段五编排器的职责边界

- `confidence` CLI stdout 中的 `ranked` 表示**原始置信度排序结果**。
- 若业务侧要求”根因优先”，应由 Skill 编排器在**阶段五内部**读取该 `ranked`，再直接从各路径的内嵌根因充分性字段完成一次融合排序。
- 阶段五融合后的最终 `ranked` 才是阶段六、七直接消费的结果；该职责**不在** `confidence/` 包内部实现。

## 阶段1（过程约束）

启发式：围绕泄漏对象（**与输入 `leak_object_id` 或 `stack_key` 可对应之指称/叙述**）或引用链、代码位置描述、鸿蒙泄漏模式、根因逻辑**四项中满足任意一项**即通过；否则丢弃。

## 阶段2（反向校验）

- 模型陈述链与快照链做**有序子序列**模糊匹配；
- 代码/节点存在性（路径或源码树符号）；
- 根因对象相对快照链的合理性。

得分 \(s_2\) = 三项命中数 / 3。

## Stage4（结构化信号）

| 信号 | 含义 |
|------|------|
| `fidelity_to_input` | 模型链、泄漏对象与输入快照的一致性（0–1） |
| `gc_proximity_score` | 指认根因/链节点与快照链及典型根因类关键词的启发式接近度（0–1） |
| `harmony_rule_match` | ArkTS 典型泄漏模式词与叙述匹配度（0–1） |
| `contradiction_harm` | 0–1，**1** 表示未检测到与链特征明显矛盾的叙述 |
| `specificity_score` | 机制是否绑定到链上节点、生命周期、路径等（0–1）；中性锚点 **0.45** |
| `multi_chain_coherence` | 恒为 **1**（竞争链相关逻辑已移除，保留字段以兼容结构分合成） |
| `input_quality_factor` | 依是否解析出工程根（`BatchReference.projectPath`，来自 `processedChains[0].projectPath`），约 0.62–1.0 |
| `consistency_across_paths` | 多路径聚合时用；单路径常为 1.0 |

矛盾惩罚、多链与输入质量通过下节**显式扣分**进入结构分，而非单独宣称「因果正确」。

## 结构分 `structural_composite`

先计算核心项：

\[
\text{core} = 0.4 \times \text{fidelity} + 0.4 \times \text{gc\_proximity} + 0.2 \times \text{harmony\_rule}
\]

特指性微调（中性 specificity = 0.45 时此项为 0）：

\[
\text{mid} = \mathrm{clamp}_{[0,1]}\bigl(\text{core} + (\text{specificity} - 0.45) \times 0.22\bigr)
\]

显式扣分并钳制：

\[
s_{\text{struct}} = \mathrm{clamp}_{[0,1]}\bigl(\text{mid} - D\bigr)
\]

\[
D = (1-\text{contradiction\_harm})\times 0.36 + (1-\text{multi\_chain\_coherence})\times 0.20 + (1-\text{input\_quality\_factor})\times 0.14
\]

## 最终置信度

\[
\text{confidence} = 0.35 \times s_2 + 0.35 \times s_{\text{struct}} + 0.2 \times s_3 + 0.1 \times s_1
\]

- \(s_3\)：logprob 经 `clamp_logprob_stability`；
- \(s_1 = 1.0\)（仅当阶段1 已通过；未通过的路径不进入该公式）。

## 分档

| 区间 | 档位 |
|------|------|
| [0, 0.5) | unreliable |
| [0.5, 0.7) | medium |
| [0.7, 1.0] | high |

分档基于上述 `confidence`。若引入业务侧校准分档，建议用独立字段，避免与原始分数字段混用。

## CLI

需 **Node.js ≥ 18**。在 `confidence` 目录下：

```bash
node bin/cli.mjs score -i examples/batch.example.json -o ranked.json
# 或
npm run score -- -i examples/batch.example.json -o ranked.json
```

**stdin/stdout**（不读写 batch / ranked 文件；`--base` 为相对 `projectPath` 的解析根，未传时默认为当前工作目录）：

```bash
cat examples/batch.example.json | node bin/cli.mjs score --stdin --stdout --base "$(pwd)"
```

全局安装后：`leak-confidence score -i ... -o ...` 或 `leak-confidence score --stdin --stdout`（见 `package.json` 的 `bin`）。

## 单元测试

```bash
npm test
# 等价：node --test tests/test_score.mjs
```

可对 `structuralComposite`、`blendScores` 及 Stage4 各信号用构造的 `BatchReference` / `ModelPathInput` 做断言。

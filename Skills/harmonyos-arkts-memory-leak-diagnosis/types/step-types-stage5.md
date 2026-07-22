# 阶段五：输入输出类型定义

## 阶段五 batch 顶层字段与上游对应关系

| 字段 | 来源 |
|------|------|
| `processedChains` | 阶段一标准化输出中的 **`processedChains`** 数组（至少一条）；**主链**为 **`[0]`**，其有序节点名列表与包内 `snapshot_chain` 等价，由 **`processedChains[0].chain[].node`** 导出。 |
| `stack_key` | 阶段一输出中的 **`stack_key`**：引用链上标识的**可疑问题位置**（字符串）。 |
| `leak_object_id` | 泄漏对象 id，须与 `confidence` 包 batch schema 一致；宜与 **`processedChains[0].leakObject`** 对齐。程序化构造时若缺省，包内仍可从 `leakObject` 推导主链的 id。 **batch JSON 在顶层显式提供本字段，与 `processedChains` 并列。** |
| `paths` | **阶段四** 产出的 **`paths`** 数组（每条为 `model_path`，已内嵌根因充分性字段 `root_cause_qualified`、`surface_only`、`upstream_holder_identified`、`lifecycle_break_identified`、`cross_layer_attribution_limited`、`root_cause_notes`）。 |
| `processedChains[0].projectPath` | 与阶段一 **`projectPath`** 同义，即用户 ArkTS **工程根目录**。可为**绝对路径**；为**相对路径**时，基准取决于输入方式：**stdin 模式**（`score --stdin --stdout`，Skill 主路径）下为 `--base` 所指目录，未传 `--base` 则为进程**当前工作目录**（cwd）；**文件模式**（`score -i <batch.json>`，包内兼容）下为 **batch 文件所在目录**。包内解析为 **`BatchReference.projectPath`**，供阶段 2 校验 `*.ets` 等路径是否存在。 |

## batch JSON 组装说明

`score` 的输入为完整 batch（见 `confidence/schemas/batch_eval.schema.json`）：

- 复制 `confidence/examples/batch.example.json` 为工作文件（或等价结构），在**同一层级**填写：
  - `processedChains`：至少一条阶段一结构，主链为 **`[0]`**
  - `stack_key`：与阶段一输出一致
  - `leak_object_id`：泄漏对象 id（可与 `[0].leakObject` 一致）
  - `processedChains[0].projectPath`：工程根（**绝对路径**或**相对路径**；相对时：stdin/stdout 用 `score --base`（未传则 cwd）为基准，`-i` 文件用 batch 文件所在目录为基准；与阶段一 `projectPath` 一致）
  - `paths`：填入阶段四产出的 `paths` 数组（每条须已为 `model_path`，且已包含根因充分性字段）

## 评分输出（stdout 上的 ranked JSON）展示要求

解析 `node bin/cli.mjs score --stdin --stdout` 的 **stdout** 输出（结构见 `confidence/schemas/ranked_output.schema.json`）：

- **`ranked`**：先由 `confidence` CLI 产出原始排序，再由编排器在**阶段五内部**直接读取各路径上的 `root_cause_qualified` / `surface_only` 等内嵌字段完成一次"根因充分性融合排序"；**阶段五结束后对外可消费的 `ranked` 即最终排序**。对用户可见报告以最终 `ranked` 的前 2 条为主交付，逐条给出 **归因**（根因叙述，结合阶段四同 `path_id` 的 SubAgent 输出）。修复建议由阶段六 Fix Generator 基于最终 `ranked[0]` 统一生成，不在阶段五输出。若 `ranked.length > 2`，对其余项可用表格做可选摘要。
- 每条路径通过 `path_id` 与阶段四 `paths[]` 对应，关键字段为 `confidence`（综合置信度）与 `band`（high/medium/unreliable）。

## 阶段五融合排序说明

为避免 shared 中"必须追到根因"的要求只停留在 SubAgent 内部提示，阶段五在解析 CLI 输出后，须在**本阶段内**直接读取 `ranked` 各项的根因充分性字段（`root_cause_qualified`、`surface_only`、`cross_layer_attribution_limited` 等）对 `ranked` 执行一次根因充分性融合排序。该步骤不新增新的公开排序字段，目标是让：

- **阶段五产出的 `ranked` 就是阶段六、七直接消费的最终排序**；
- 阶段六不得再发明新的排序视图。

推荐融合规则：

1. 若存在 `root_cause_qualified=true` 的路径，则 `surface_only=true` 的路径不得仅凭更高 `confidence` 直接排在其前面。
2. 若表层路径与根因路径的 `confidence` 差距 **≤ 0.12**，则阶段五最终 `ranked` **必须**优先根因路径。
3. 若表层路径 `confidence` 更高且差距 **> 0.12**，但根因路径已明确识别更上游 holder / 生命周期断点（`upstream_holder_identified=true` 或 `lifecycle_break_identified=true`），则阶段五应直接在本阶段完成 override，并将该根因路径排在更前位置，同时在内部记录 `root_cause_notes` 说明重排原因。
4. 仅当所有路径均 `root_cause_qualified=false` 时，才允许保留纯 `confidence` 顺序作为阶段五最终 `ranked`。
5. **跨层不可达归因降权**：若某条路径的 `cross_layer_attribution_limited=true`，则该路径在融合排序中应被降权处理——即使其 `confidence` 较高，也不得排在 `root_cause_qualified=true` 且 `cross_layer_attribution_limited=false` 的路径前面。若所有路径均 `cross_layer_attribution_limited=true`，则保留 `confidence` 顺序，但须在最终报告的归因章节中标注"跨层归因受限"。

> 根因充分性字段已内嵌于 `paths[]` 各项（由编排器在阶段四回收 path JSON 后校验并写入），阶段五融合排序直接从路径对象读取，不再需要独立的 sidecar `rootCauseMeta` 结构。

## Step 5.4 采纳路径裁定输出字段

阶段五在融合排序后追加以下字段（与 `ranked`/`discarded` 并列）：

| 字段 | 类型 | 说明 |
|------|------|------|
| `adopt_path_id` | string | 最终采纳的主结论路径 id，可能为空字符串（无合格路径时） |
| `secondary_path_id` | string | 次结论路径 id，可能为空字符串 |
| `anomaly` | string | 异常标记，无异常时为空字符串 |
| `p_diff_excluded` | boolean | 是否排除了降级的 p_diff |

# 工程地图 A/B 实验报告

> 归档日期：2026-08-14
> 实验场景：full-migration-android-to-kmp（analyze 节点）
> 实验工程：headline-duel-main（Android Compose 应用）

## 1. 实验目的

验证"工程架构地图（arch_map_spec.json）注入到迁移分析节点"是否带来可量化的效率和质量收益。

## 2. 实验设计

| | A 组（有架构地图） | B 组（无架构地图） |
|---|---|---|
| 第一轮 | task-37fb3ea5（原始 Skill 引导） | task-03d5db16 |
| 第二轮 | task-6dc8deca（修正 Skill 引导后） | task-07064872 |

- **自变量**：源工程 `doc/arch/arch_map_spec.json` 是否存在并被注入 `${workflow.inputs.arch_map_path}`
- **因变量**：analyze 节点的操作效率 + migration_contract.json 内容质量
- **控制变量**：同一源工程、同一场景 YAML、同一 Agent（opencode）、同一 Skill（android-project-analyst-team）

## 3. 效率对比

| 指标 | A1（原始） | A2（修正后） | B1 | B2 |
|---|---|---|---|---|
| 总操作数 | 104 | 133 | 135 | 138 |
| read | 77 | 90 | 95 | 105 |
| bash | 7 | 13 | 15 | 20 |
| glob | 10 | 3 | 1 | 0 |
| grep | 2 | 0 | 0 | 0 |
| write | 2 | 1 | 4 | 2 |
| edit | 1 | 19 | 14 | 6 |
| todowrite | 4 | 2 | 3 | 4 |
| RUNNING 心跳 | 11 | 2 | 7 | 4 |

**效率趋势**：
- 第一轮：A 组比 B 组少 23% 操作（104 vs 135），有明显效率优势
- 第二轮：修正 Skill 引导 Agent 多做验证后，A 组操作增至 133，与 B 组 138 基本持平，效率优势消失

## 4. 质量对比

### 4.1 第一轮（A1 vs B1）

| 维度 | 胜出 | 说明 |
|---|---|---|
| sourceEvidence 覆盖 | A1 | 40 vs 32 条，含架构地图证据 |
| behaviorContracts 深度 | B1 | B 有 timeout 路径 + sliceId 关联 + criticalLayoutContracts |
| slices 可执行性 | A1 | A 有完整 gate 命令 + oracle，B 只有 kind 标签 |
| dependencyDecisions | B1 | B 的 navigation bounded_port 更准确；A 声称有库可用（错误） |
| platformCapabilityDecisions | B1 | B 独立拆分 status_bar/edge_to_edge，A 放弃了 statusBarColor 迁移 |
| acceptanceItems | B1 | B 有 static-code + runtime 多层验证，A 大多单 validation |
| uiContract | B1 | B 有 6 transitions（含 init）+ 2 个 criticalLayoutContracts，A 为 5 + 空 |

**第一轮结果**：B 胜 5 维，A 胜 2 维。

### 4.2 第二轮（A2 vs B2）

| 维度 | 胜出 | 说明 |
|---|---|---|
| sourceEvidence 覆盖 | B2 | 43 vs 29 条，B 有行号定位 + 测试文件 |
| behaviorContracts 深度 | B2（微） | B 有 knowledgeTags + 更长 callEdge 链 |
| slices 可执行性 | A2 | A 有完整 gate 命令 + oracle |
| dependencyDecisions | B2 | B 平均 2.7 vs 1.4 替代方案；navigation 更准确 |
| platformCapabilityDecisions | A2 | A 有 9 决策（双目标）vs 6 |
| acceptanceItems | B2（微） | B 有多层 validation |
| uiContract | B2（微） | B 有 6 transitions（含 init）；A 仍为 5 + 空 |

**第二轮结果**：B 胜 4 维，A 胜 2 维，B 微胜 1 维。

## 5. A 组 Skill 修正效果

第一轮后发现 A 组存在质量问题，修正了 SKILL.md 中"Optional architecture map"段的引导策略：从"fast structural overview, reducing broad file-system scanning"改为"routing index — tells you where to look, not what is true"，要求每条结论回溯源码、特别关注平台集成和失败路径。

| 问题 | A1（修正前） | A2（修正后） | 状态 |
|---|---|---|---|
| 放弃 statusBarColor 迁移 | "dropped" | route=arkts_bridge | ✅ 已修正 |
| classify-remote 缺 failure 路径 | 只有 success | 有 oc-classify-fail | ✅ 已修正 |
| navigation 判断不准确 | 声称有库可用 | 仍声称有库可用 | ❌ 未修正 |
| criticalLayoutContracts 为空 | 空 | 仍为空 | ❌ 未修正 |
| 缺少 static-code 验证 | 无 | 仍无 | ❌ 未修正 |

## 6. 关键发现

1. **效率与质量的 trade-off**：架构地图在原始 Skill 下提升效率 23%，但以质量下降为代价。修正 Skill 引导后效率优势消失，质量略有提升但仍不如无地图组。
2. **"过早自信"效应**：架构地图让 Agent 快速建立全局认知（第 7 步读取地图，第 11 步就输出"Koin + Ktor + kotlinx.serialization"），导致它在架构地图覆盖区域做更乐观的判断：
   - network 路线选 kmp_library（直接可用），而 B 组选 arkts_bridge（需桥接）——A 组的乐观判断可能导致 migrate 节点返工
   - navigation 声称 foundation catalog 有库可用，而 B 组正确发现无库需 bounded_port
3. **深层分析缺失**：criticalLayoutContracts（AnimatedContent 状态切换约束）在两轮 A 组中均为空，说明架构地图不包含布局语义信息，Agent 也不会因此去深入分析布局约束
4. **B 组的稳定性**：B 组在两轮中质量维度胜出一致，说明从零探索源码虽然慢，但 Agent 做出的判断更保守、更准确

## 7. 结论

**架构地图当前对迁移分析场景弊大于利。**

- 效率提升（23%）不能弥补质量下降的代价
- 质量问题集中在路线选择判断（navigation、network）和深层布局约束（criticalLayoutContracts）
- Skill 引导修正只能解决表层问题（补 failure 路径、保留 statusBarColor），无法解决 Agent 对架构地图"过早自信"的根因
- navigation 判断错误可能导致下游 migrate 节点返工，代价远超 analyze 节点省下的时间

## 8. 建议

1. **迁移分析场景不注入架构地图**——当前架构地图的组件拓扑粒度不足以支撑迁移决策，反而误导 Agent
2. **架构地图适合的场景**——纯展示类场景（如工程地图列的 HTML 可视化）或轻量级探索场景（非迁移决策）
3. **若未来要重新启用**——需要架构地图包含更多语义信息（如依赖兼容性标注、布局约束声明），而非仅组件拓扑
4. **后续方向**——不依赖架构地图，转而在 Skill 中加入针对 navigation 库可用性、criticalLayoutContracts 必填性等的检查清单，从 Skill 层面提升质量

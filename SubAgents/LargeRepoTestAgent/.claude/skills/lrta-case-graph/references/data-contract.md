# 数据与来源契约

## 输入布局

构建模式只读取固定版本已存在的导出材料：

```text
<runtime_dir>/
├── indexes/<repo_id>/snapshots/<snapshot>/
│   ├── manifest.json
│   └── catalog.sqlite
├── a2h/<task_id>/
│   ├── bindings.json
│   ├── case.json                         # 可选标题与领域
│   ├── report.json                       # 已发布的引用验收结果
│   ├── run.json                          # 存在时必须为 completed
│   └── source_locator/code_anchor_index.json  # 可选调用路径
└── tasks/<task_id>/
    ├── task.json
    ├── evidence_catalog.json
    └── export/source_evidence.json       # 已持久化源码正文，用于引文核验
```

索引清单、底层任务的 `repo_id/snapshot`、绑定与验收报告的 `task_id/case_id/snapshot` 必须匹配。片段目录和导出正文的身份、路径、文件哈希、窗口范围及 UID 一致，文件哈希与索引 files 表匹配；每条 check 的范围和 quote 必须在已有正文内。缺少报告、片段导出、绑定或失败的运行记入 `skipped_tasks`；明确指定的用例没有可交付结果时失败。解析错误、身份冲突、缺失引文和重复用例直接失败。

只读查询索引 `nodes` 表中的 UID、kind、name、path、module、start_line、end_line、qualified_name，使用 `refs` 表的 calls 符号记录构造有限候选；不读取或更新业务源码与任务状态 SQLite。

模块归属优先使用索引 nodes.module。仅索引字段为空时，导出器使用目录约定作回退，并在 index 中写入同一个归属；页面与校验直接读取 index 的 module，不重新推断。辅助目录聚合沿用前三段路径，每模块最多 100 项，超限的文件计入 directory_files_omitted。全仓文件计数不截断。

## v2 展示数据

| 字段 | 内容 |
| --- | --- |
| `schema` | 固定为 `lrta.case-lens/v2` |
| `repo_id / snapshot` | 固定版本身份 |
| `generated_at / source` | 导出时间与运行材料来源 |
| `repo.files` | `nodes.kind='file'` 的全仓总量 |
| `repo.units` | `kind IN ('function','class')` 的全仓总量 |
| `repo.functions / classes` | 两种节点各自的索引分母 |
| `repo.index_coverage` | 原索引的解析范围与缺口统计 |
| `repo.nodes` | 索引节点总量，不作方法分母 |
| `repoMap.modules` | 全仓模块，含 `id/name/files/dirs` |
| `cases` | 本次交付的全部有实际绑定的用例 |
| `index[uid]` | `[name, kind, path, module, start_line, end_line]` |
| `reverse[uid]` | 引用该绑定或锚点单元的用例 ID 列表 |
| `skipped_tasks` | 构建模式跳过任务与具体原因 |
| `graph_scope` | 模块、关系、方法、候选与覆盖语义的来源声明 |
| `display.functions_per_module` | 模块方法初始展开预算，默认 28 |
| `selection_metrics` | 当前交付的所有用例去重并集，不能通过单例指标相加得到 |
| `provenance` | 输入 JSON 的 SHA-256、导出器身份与核验范围，不把离线导出当作新的语义验收 |

用例记录：

| 字段 | 内容 |
| --- | --- |
| `id/title/domain/status/task_id` | 用例身份、标题、领域与原始完成状态；task_id 在重建时补充 |
| `tps / tp_count` | 原测试点列表与数量 |
| `nodes` | `uid/provenance/tps/aspects/chain_order` |
| `chains` | `tp/entry/confidence/steps`，每步含 `o/u/m/f/l` |
| `claims` | `tp/asp/st/c/q/u/us/ls/le/w/evidence_id/file/file_sha256`；us 保存跨多个方法的映射，ls/le 为实际引文范围，w 为完整持久化窗口；c/q 不截断 |
| `expanded / expanded_edges` | 有限一跳候选与 `s/d/k/l/origin` |
| `call_edges` | 现有用例节点间唯一解析出的静态调用候选，保留来源行，不代表动态执行 |
| `anchor_edges` | 原锚点相邻且均成功映射的步骤；不跨越丢失步骤连接 |
| `relation_coverage / diagnostics` | refs 扫描量、扫描预算命中、未解析引用、候选预算和未映射锚点 |
| `files` | 具有 `binding` 来源的单元所在文件并集 |
| `metrics` | 文件、绑定单元、窗口、路径长度、跨模块跳等统计 |

## 归一化与去重

按 check 的实际 start_line/end_line 映射到固定索引。优先选择包含完整引文的最小函数；引文跨多个方法时保留相交函数列表；没有函数时使用包含范围的类或文件。文件与资源引用保留文件计数，但不计函数/类单元分子。相同 UID 合并多测试点和多用例引用，不按显示名称合并。

绑定节点 `provenance` 包含 `binding`；仅由锚点补出的节点含 `anchor`。一个节点可以具有两种来源。只有前者计入文件/单元覆盖分子，后者可显示在路径和高亮中但不能扩大源码绑定覆盖。

`claims` 保留已有判断、摘录和状态，不作新的业务语义判断。部分绑定用例允许显示已有源码关联，但状态保持 `partial`；无法绑定的用例不凭名称或置信度补齐。

## 边来源

- 模块关系从所有交付用例的 `chains.steps` 中相邻跨模块跳聚合，并按无向模块对去重。底图与当前勾选无关，但受本次交付用例范围限制。
- 锚点顺序从相邻 steps 建有向边，原步骤中间未映射时保留缺口，不连接两侧节点。它表示模型记录的路径，不能直接叫作真实函数调用。
- 静态调用从 bounded refs 符号解析得到，包含用例节点之间的边。同一候选被多个来源指向时保留每个来源边，不因目标已存在丢失关系。UI 中实线表示静态候选，虚线表示锚点顺序。
- 模块到方法是所属关系，使用虚线，不能标为真实调用。
- 候选扩展默认隐藏。符号解析优先限定名称/接收者/同文件，歧义、无法解析或高扇出保留为缺口。默认每源最多 2 个目标、每例最多 10 个候选、每源最多扫描 80 条 refs；候选不计覆盖分子。

每源最多扫描 80 条 refs，额外读取一条判断截断。内部调用边不占新增节点的预算；新增邻居每源最多 2 个、每例最多 10 个。未解析与被预算排除的引用逐项保留。当前模块图不自动加载外部候选，独立用例图的候选开关才启用 expanded_edges。不要称为已导出全仓函数调用图。

## 指标

全仓索引分母与所选用例去重分子保持同一节点粒度。`repo.files` 不是磁盘文件清点数，`repo.units` 包括 class，因此 UI 使用“单元”而不能宣称全是 function。不要将索引 manifest 的 inventory 文件数当成图谱 file 节点分母。

用例分母是本次交付的全部绑定用例数量，变化的是当前勾选分子。过滤搜索不改变分母，显式限制导出用例会改变用例分母，但全仓文件/单元分母保持原值。

保留千分位；比例小于 0.1% 时显示 `<0.1%`。取消断言条目和候选扩展指标卡，其数据仍用于源码明细和候选边。共享单元按覆盖单元并集统计，不重复计数。

`windows` 按 evidence_id 去重；`cited_lines` 按文件合并 supported 引用行区间，不是行执行覆盖。`static_call_edges` 和 `anchor_edges` 分别按有向 UID 对去重，不互相相加冒充已验证调用数。functions/classes 分开，units 是两者之和；只有 binding 来源进入这三个分子。

已有 v2 数据可以继续加载；缺失的新指标保留未知，不从锚点补造静态调用。已有数据中的 UID 归属无法在没有原始材料的情况下重新认证，修正旧数据的错误映射应从 runtime 重新构建。

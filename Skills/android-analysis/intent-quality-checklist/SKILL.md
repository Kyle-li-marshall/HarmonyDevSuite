---
name: intent-quality-checklist
title: 意图质量检查规则库
description: App测试意图的 20 项质量检查标准、分类规则、修复模式、交互映射、已知坑点。供 feature-verifier agent 预加载使用。
---

## 20 项质量检查

| # | 检查项 | 判定标准 | 纯意图 | 有源码 |
|---|--------|---------|:--:|:--:|
| 1 | **格式纯净** | independent_intents 和 dependent_intents 的 steps 必须以"在当前应用内，"开头，以"预期结果[...]"结尾。setup_intents 的 steps 必须以"在当前应用内，"开头，以验证步骤结尾（如"确认XX成功"、"确认XX显示"） | ✅ | ✅ |
| 2 | **首页出发** | 有源码：读源码验证导航关系。无源码：检查导航链合理性 | ❌ | ✅ 读源码 |
| 3 | **预期结果存在** | independent_intents 和 dependent_intents 的 steps 必须包含"预期结果"。setup_intents 的 steps 必须包含验证步骤 | ❌ 删 | ✅ 读源码 |
| 4 | **步数 2-20** | independent/dependent_intents："在当前应用内，"到"预期结果"之间的逗号分隔段数。setup_intents："在当前应用内，"到最后一步验证之间的逗号分隔段数。均为 2-20 | ❌ 删 | ✅ 补导航后达标 |
| 5 | **无"进入XX页面"** | 操作步骤中不出现"进入XX页面"字眼 | ⚠️ 推断 | ✅ 源码控件名 |
| 6 | **预期结果可验证** | 不出现"不崩溃"、"正常加载"、"自动加载"、"功能可用" | ❌ 删 | ✅ 读源码 |
| 7 | **操作步骤可执行** | 不出现"等待XX"、"假设已XX" | ❌ 删 | ❌ 删 |
| 8 | **无App名** | 不出现在当前应用以外的具体 App 名 | ✅ | ✅ |
| 9 | **控件命名一致性** | 同一控件在整个文件中名称一致。有源码时统一为源码中的控件名 | ✅ 高频 | ✅ 源码 |
| 10 | **操作步骤重复** | 没有两条意图的操作步骤完全相同 | ✅ 删 | ✅ 删 |
| 11 | **预期结果具体性** | 不是"功能正常"、"操作成功"等纯功能描述 | ❌ 删 | ✅ 读源码 |
| 12 | **意图独立** | 每条意图完整独立，不依赖其他意图的临时状态。dependent_intents 依赖 setup_intent 的持久化数据是允许的 | ❌ 删 | ❌ 删 |
| 13 | **控件真实性+交互能力** | 控件名在源码的 XML layout / Compose / Menu 中存在。同时操作类型必须与该控件在源码中的事件处理代码匹配。详见下方"交互映射" | - | ✅ 读源码 |
| 14 | **预期结果UI来源** | 预期结果中描述的 UI 元素/状态变化在源码中有依据 | - | ✅ 读源码 |
| 15 | **可见性条件** | 控件在执行到该步骤时必须在屏幕上可见、可交互。不可达的控件必须先有让它可达的步骤。**条件可见控件**（依赖设置开关、Preference dependency、运行时状态才出现的控件）必须正确分流：持久化配置依赖 → setup_intent+dependent；非持久化状态依赖 → independent 内嵌前置步骤 | - | ✅ 读源码 |
| 16 | **依赖链完整** | 有前置条件时，意图必须包含前置条件的建立步骤。持久化前置 → setup_intent；非持久化前置 → independent 内嵌 | - | ✅ 读源码 |
| 17 | **前置操作必要性** | 前置操作步骤必须在源码中有依据。读源码确认目标控件是否真的需要该前置状态。不需要就不要写。Toggle 类控件（CheckBox/SwitchPreference/ToggleButton）不需要前置状态检查 | - | ✅ 读源码 |
| 18 | **UI文案匹配源码** | 按钮名、菜单项、标签名必须使用源码中的显示文本（strings.xml 或 strings_catalog.json 中的 value），不得使用代码内部标识（Java 变量名、资源 ID） | - | ✅ 读源码 |
| 19 | **交互模式匹配** | 长按列表项触发的交互模式必须与源码一致。上下文菜单（onCreateContextMenu）的操作步骤写"长按，点击{菜单项}"；多选模式（ActionMode/CAB）的操作步骤写"长按进入多选模式,点击工具栏的{操作按钮}" | - | ✅ 读源码 |
| 20 | **JSON结构完整性** | JSON 必须包含 4 个数组（independent_intents/setup_intents/dependent_intents/blocked_intents）。每条意图有 id/domain/feature_path/source_file/raw_identifier/path_trace/steps。setup_intent 有 description/source_file/raw_identifier/path_trace/setup_type。dependent_intent 有 depends_on_setup（格式必须为 `SET_placeholder_序号`，禁止 `SET_queue_data`/`SET_placeholder_podcast` 等变体；destructive 可省略，默认 false）。blocked_intent 有 reason/source_file/raw_identifier/path_trace。**source_file 和 raw_identifier 是必填字段**（blocked_intents 可为空字符串）。**path_trace 是必填数组字段**（blocked_intents 可为空数组 `[]`），每个元素包含 level/name/source_files。source_file 必须是完整相对路径（包含路径分隔符），禁止只写文件名。setup_intent 的 steps 以验证步骤结尾而非"预期结果"结尾。dependent_intent 的 destructive=true 的意图必须排在同 setup 组最后。每个 setup_intent 必须有至少 1 个 dependent_intent 的 depends_on_setup 引用它（无 dependent 的 setup 是孤儿意图，应删除或将其功能归入 independent/blocked）。**steps 字段必须是 string 类型**（禁止 array 格式如 `["步骤1","步骤2"]`，所有步骤必须合并为逗号分隔的字符串）。**depends_on_setup 字段必须是 array 类型**（禁止 string 格式如 `"SET001"`，即使只依赖一个也必须写成 `["SET001"]`） | ✅ | ✅ |

## 分类处理

| 类别 | 定义 | 处理 |
|------|------|------|
| **A 类：格式级修复** | 检查 1/4/8/9/10 | 直接修复 |
| **B 类：源码修复** | 检查 2/3/5/6/11/13/14/15/16/17/18/19，有源码 | 读源码修复 |
| **C 类：删除** | (1) 纯意图时的内容级问题；(2) B 修复后仍不行；(3) 检查 7 | 删除 |
| **D 类：通过** | 全部通过 | PASS |

## 修复原则

- 源码为唯一真相来源
- 只读问题意图对应的源码文件，不读无关文件
- 修复后仍须符合 20 条规则
- 源码中找不到对应信息 → 降级为 C 类删除
- 同一意图同时有 A 类和 B 类问题时：先修复 A 类，再处理 B/C 类

- dependent_intent 的 steps 不应包含 setup_intent 中已做的数据创建/配置设置步骤，如有重复需修复

## 修复模式

**A 类**（不需要上下文）：检查1补前缀+清除多余内容 / 检查4补导航步骤使步数达标 / 检查8替换App名 / 检查9统一控件名 / 检查10删重复行 / 检查20修复JSON结构完整性（包括 steps 数组→字符串合并、depends_on_setup 字符串→数组包装）

**B 类**（读源码）：
- 检查2：读源码追踪导航链补全
- 检查3：从功能清单叶路径和源码 UI 状态推导预期结果
- 检查5：读源码找控件名替换
- 检查6：从源码 UI 状态变化提取可视觉验证描述
- 检查11：读源码 UI 元素
- 检查15：读源码可见性条件→检查目标控件在执行到该步骤时是否在屏幕上→不可达则补前置步骤（持久化配置→setup_intent+dependent；非持久化→independent内嵌）→步数超20→C类删除
- 检查16：读源码前置条件→补依赖步骤（持久化→setup；非持久化→内嵌）→步数超20→C类删除
- 检查17：读源码确认目标控件是否需要前置状态→不需要则删除多余的前置步骤。**Toggle 类控件例外**：CheckBox、SwitchPreference、ToggleButton 等 toggle 类控件不需要前置状态检查，预期结果应描述状态变化而非写死目标状态

**内容级 13-19**：
- 检查13：定位目标页面→读源码→比对控件名→确认事件处理代码→核对操作类型。可修复则替换，不可修复C类删除
- 检查14：读源码确认控件→不存在→找替代描述→找不到→C类删除
- 检查18：读 strings_catalog.json 或 strings.xml→查找控件对应的显示文本 value→替换意图中的代码内部标识为源码中的实际显示文本
- 检查19：读源码确认长按触发的是上下文菜单还是多选模式→修正操作步骤格式

**JSON 结构级 20**：
- 检查20：验证 JSON 结构完整性→缺少字段则补→setup_intent 的 steps 应以验证步骤结尾→dependent_intent 不应重复 setup 步骤→孤儿setup处理→**steps 类型修复**：如果 steps 是 array，用逗号将数组元素合并为单个字符串（合并时过滤非操作步骤如"观察XX"、"验证XX"，仅保留具体 UI 操作步骤；将 expected_result 字段内容追加为"预期结果[expected_result]"后缀）→**depends_on_setup 类型修复**：如果 depends_on_setup 是 string，包装为单元素数组 `[原值]`

**孤儿 setup 修复策略**（检查20结构级）：

当发现 setup_intent 没有任何 dependent_intent 引用时，按以下策略处理：

1. **读源码确认该 setup 对应的功能是否真的有后续操作**
   - 如果有：为该功能生成对应的 dependent_intent，补充 depends_on_setup 引用
   - 如果没有后续操作（该 setup 只是创建数据，没有"查看/删除/修改"等后续场景）：说明该 setup 不应独立存在

2. **没有后续操作的 setup，按 setup_type 判断归属**
   - `setup_type=data`（创建数据）：该操作本身可独立执行 → 归入 independent_intents，去掉 setup_type 字段，steps 改写为"预期结果..."结尾格式
   - `setup_type=config`（配置开关）：该配置页面可独立访问 → 归入 independent_intents，去掉 setup_type 字段，steps 改写为"预期结果..."结尾格式
   - `setup_type=data_and_config`：归入 independent_intents，去掉 setup_type 字段

3. **级联删除**：如果 setup 被删除（而非归入 independent），所有引用它的 dependent_intent 的 depends_on_setup 移除该引用→如果 depends_on_setup 变为空→该 dependent 重新分流（读源码判断是否需要其他前置→需要则重新引用对应 setup→不需要则归入 independent）

## 操作类型-布局交互映射

与 `intent-generation-rules` 中的"操作类型-布局交互映射"章节相同，此处不再重复。验证时以意图导航链到达的目标页面的源码为准。

## 已知坑点（Confirmed）

由 retrospect 自动维护。Agent 只读 Confirmed 区域，Staged 区域仅给人看。
**feature-intent-generator agent 已在 skills 中预加载本节**， Step 0 必须确认已知坑点内容，确保生成时规避已知坑点。

### 1. 同一控件不同页面交互能力不同（2026-06-01）

同一个数据实体（如"列表条目"）在不同页面使用不同的 item layout 实现。紧凑布局通常仅支持单击；完整布局通常支持长按上下文菜单。生成时必须以意图导航链到达的目标页面的源码为准，确认 layout 支持意图描述的操作类型。

### 2. 导航链中间页缺失（2026-06-01）

生成导航链时，不可从起点页面直接"跳到"终点页面。必须逐跳验证：对导航链中每一对相邻页面，确认源码中存在直接导航边。若中间有过渡页面，必须在操作步骤中包含进入该过渡页面的具体操作。

### 3. "等待XX"禁止词——生成器持续违规（2026-06-01）

规则明确禁止"等待XX"，但生成器仍产生"等待播放进行后"、"等待视频播放结束后"等措辞。**反例**："等待播放进行后返回首页" ❌。**正例**："播放一段时间后返回首页" ✅ 或直接删除时间等待步骤。

### 4. 条件可见陷阱（2026-06-04）

控件在布局中定义 ≠ 运行时可见。Android 控件常在 XML 中定义后，由业务代码根据运行时数据控制显隐。仅检查布局定义会导致"控件存在但实际不可见"的假阳性。生成意图前，必须追查控件的可见性是否受运行时数据影响；若受影响，意图中需写明使控件可见的前置条件，或标注 blocked。

**条件可见控件的常见类型**：
- Preference XML 中 `android:dependency` 属性指定的控件——只在依赖的开关打开后才出现。这是持久化配置依赖，应归入 setup_intent (setup_type=config) + dependent_intent
- 菜单项只在特定模式（如浏览器模式、编辑模式）下才加载。如果是持久化配置控制，归入 setup+dependent；如果是非持久化运行时状态，归入 independent 内嵌前置步骤
- 代码中通过 `setVisible()`/`setEnabled()` 控制显隐的控件

### 5. 交互模式混淆陷阱（2026-06-04）

Android 中长按列表项可能触发两种完全不同的交互模式。混淆这两种模式会导致意图无法执行：

- **上下文菜单（ContextMenu）**：`onCreateContextMenu` 注册，长按弹出浮层菜单，操作项在弹出菜单中
- **多选模式（ActionMode/CAB）**：`setMultiChoiceModeListener` 注册，长按进入多选状态，顶部出现 ActionMode 工具栏，操作项在工具栏中

典型混淆：意图写"长按条目，点击{菜单项}"，但源码用的是 ActionMode，实际操作路径是"长按条目进入多选模式,点击工具栏的{操作按钮}"。判断方法：搜索 `onCreateContextMenu` vs `ActionMode`/`setMultiChoiceModeListener`/`CabController`.

### 6. 前置条件分流陷阱（2026-06-04）

意图生成时，前置条件必须按持久化特性分流处理：

- **非持久化前置**（播放状态、选中状态）→ 必须内嵌在 independent_intent 的 steps 中，每条意图重复执行前置操作
- **持久化前置**（收藏数据、Preference 开关）→ 抽到 setup_intent，同组 dependent_intents 共享，不重复前置步骤

常见错误：把持久化前置条件内嵌在 dependent_intent 的 steps 中，导致每条意图都重复执行数据创建/配置设置步骤。正确做法是 dependent_intent 的 steps 只写导航+操作+预期结果，不重复 setup 的前置步骤。

## Staged

待确认的设计决策。不满足 Confirmed 的 3 个条件（≥2次/修复一致/有改进点）。
下次回顾同类问题再次出现且修复一致 → 升级到 Confirmed。
Agent 不读此区域。

### S1. "进入XX页面"操作步骤（2026-06-01，15次/3 feature）

操作步骤中写"进入详情页"、"进入在线搜索页面"。规则已禁止但生成器仍违反。修复方式不一致。

### S2. 成功/失败场景步骤重复（2026-06-01,5次/3 feature）

生成器为成功场景和错误场景生成完全相同的操作步骤但不同预期结果。验证时因检查 10 被删除。
# 内存泄漏根因匹配规则（已废弃）

> **阶段二已改用** `synthetic-root-macro-models.md` + `leak-unknown-user-node-fallback.md`。本文件保留仅供对照，PatternAgent **不得**再加载。

本文档原用于阶段二 PatternAgent 的规则匹配，输入必须严格来自阶段一 `processedChains[]` 的标准化结果。

## 输入边界

阶段二可使用的数据只有：

- `processedChains[0].leakObject`
  - `className`
  - `retainedSize`
  - `retainedSizePercent`
  - `shallowSize`
- `processedChains[0].chain[]`
  - `node`
  - `distance`
  - `type`
  - `filePath`
  - `line`
  - `functionName`
  - `originalFilePath`
  - `originalLine`

> 约束：
> 1. 阶段二的职责是“匹配最可疑模式”，不是源码终审。除类型 5、6、8 外，其余类型默认按“高怀疑”处理。
> 2. 若多个类型同时命中，**保留所有命中类型作为多根因**，并在每条根因的证据中保留对应的路径模式。

---

## 术语与命名约定

### distance

`distance` 表示从 GC Root 到该节点的引用距离：
- `distance=0`：GC Root 本身（如 SyntheticRoot、LocalHandleRoot 等）
- `distance` 递增表示离 GC Root 越远、离目标对象越近
- 目标对象的直接持有者的 distance = 目标对象 distance - 1

### 框架对象标识

- 以 `_GLOBAL` 开头的对象归属 **ArkUI 框架层**，通常代表系统级全局环境、内置模块或框架自身持有的运行时结构。分析时应优先关注其下游的用户业务对象，而非 `_GLOBAL` 节点本身。

### 对象命名规则解析

引用链应用对象节点的 `node` 字段通常采用以下格式：`BundleName/Module/FilePath#Class(Line)[RefModule]`

#### 示例：

```
com.ss.hm.ugc.aweme/business_modules/mainstructure/entertainment/playlet_feed_impl/src/main/ets/bottom_bar/view_model/FeedPlayletBottomBarVM.ets#getEnterFrom(line: 103)[entry]
```

| 段 | 示例值 | 含义 |
|----|--------|------|
| **Bundle 名** | `com.ss.hm.ugc.aweme` | 应用或模块的唯一标识，对应工程中的 BundleName |
| **模块名称+文件路径** | `business_modules/mainstructure/.../view_model/FeedPlayletBottomBarVM.ets` | 模块名称以及源文件在模块内的相对路径 |
| **方法名或类名** | `getEnterFrom` | 该节点所属的方法名或类名（此处是方法名），以 `#` 与文件路径分隔 |
| **行号** | `line: 103` | 方法定义或对象分配所在的源码行号 |
| **引用模块** | `[entry]` | 用方括号包裹，表示引用者（即指向当前对象的那个对象）所在的模块名 |

---

## 匹配强度定义

### Hard-match

仅依赖 Stage1 字段即可直接下结论。当前仅允许以下类型使用 Hard-match：

- 类型 6：单次大分配
- 类型 5：事件监听未释放
- 类型 8：scope 未成对

### Soft-match

仅依赖 Stage1 字段可以形成高怀疑，但不能在阶段二声称”已确认”。Stage2 结果应通过 `selectionReason` 明确提示需要阶段三继续验证。

适用类型：

- 类型 1：全局/静态持有
- 类型 2：闭包引用
- 类型 3：组件成员未释放
- 类型 4：组件使用不当
- 类型 7：napi_ref 未释放

---

## 证据提取规范

每个候选结果都应从 `processedChains[0].chain` 中提取以下证据：

- `keyNode`：最能代表当前模式的节点名，例如 `LexicalEnv`、`eventHub`、`LocalHandleRoot`
- `distance`：`keyNode` 的 `distance`
- `pathPattern`：将整条链的 `node` 串联为简短路径模式，例如 `SyntheticRoot -> LexicalEnv -> closure -> js_array`

若存在多个候选节点，优先选择最先提供根因语义的节点，而不是最靠近泄漏对象的节点。

---

## 根因分流决策树

对 `processedChains[0]` 的每条引用链，**独立评估是否命中各类型特征，收集所有命中类型作为多根因**。

```text
输入：processedChains[0].leakObject + processedChains[0].chain[]

对每个类型分别判断：

类型 6 — 单次大分配（Hard）
  leakObject.retainedSizePercent >= 80 ? → 命中类型 6

类型 1 — 全局/静态持有（Soft）
  chain 中存在 LexicalEnv，且：
    - 不存在 closure 节点
    - LexicalEnv 靠近 GC Root（通常 distance <= 2）
    - functionName 为空或为 #anonymous
  → 命中类型 1

类型 2 — 闭包引用（Soft）
  chain 中存在 LexicalEnv，且：
    - 路径中存在 closure 节点，或
    - LexicalEnv.functionName 为具名函数/方法
  → 命中类型 2

类型 5 — 事件监听未释放（Hard）
  chain 中存在 eventHub ? → 命中类型 5

类型 3 — 组件成员未释放（Soft）
  chain 中存在形如 #ComponentName(line:N) 的节点，且：
    - 不呈现“重复堆积”特征
    - 不强烈命中闭包模式
  → 命中类型 3

类型 4 — 组件使用不当（Soft）
  chain 中存在形如 #ComponentName(line:N) 的节点，且：
    - 出现多个组件样式节点、重复组件命名，或
    - 组件节点周围伴随集合/列表容器节点
  → 命中类型 4

类型 8 — scope 未成对（Hard）
  根节点或根侧关键节点为 LocalHandleRoot ? → 命中类型 8

类型 7 — napi_ref 未释放（Soft）
  路径靠近根部出现 native / handle / ref / napi 等命名，且：
    - 未命中类型 8（LocalHandleRoot）
  → 命中类型 7

最终输出：所有命中类型的集合，按优先级排序
```

> 使用说明：
> - 阶段二只看单条 `processedChains[0]`，不要假设存在 TopN 排序、Count 聚类或额外上下文。
> - 类型 5、6、8 可以直接作为强结论。
> - 类型 1、2、3、4、7 命中时，必须在结果中写清“这是 Stage1-only 的模式怀疑，需阶段三验证”。
> - **允许同一条引用链同时命中多个类型**（例如：类型 2 闭包 + 类型 5 eventHub + 类型 3 组件），所有命中根因均需保留。

---

## 根因类型定义

### 1. 全局变量或静态变量长期持有导致内存溢出

**特征描述**: 全局作用域（`global_env`）通过词法环境（`LexicalEnv`）长期持有大对象，导致该对象无法被 GC 回收，最终造成 OOM。

**结论等级**：Soft-match

**Stage1 可用特征**：

1. `chain[]` 中存在 `LexicalEnv`
2. 对应 `LexicalEnv` 节点靠近 GC Root（通常 `distance <= 2`）
3. 不存在 `closure` 节点
4. `functionName` 为空或为 `#anonymous`，更接近模块级上下文

**路径模式示例**：

- `SyntheticRoot -> LexicalEnv -> #Object`
- `SyntheticRoot -> LexicalEnv -> js_map -> #Object`
- `SyntheticRoot -> LexicalEnv -> #ClassName -> tagged_array`

**阶段二结论写法**：

- 可写“疑似全局/静态持有”

**阶段三需要验证**：

- 该 `LexicalEnv` 是否对应模块级变量或静态属性
- 泄漏对象是否被长期存活的模块变量、静态属性或全局集合持有

---

### 2. 闭包引用外部变量导致内存泄漏

**结论等级**：Soft-match

**Stage1 可用特征**：

满足以下任一即可怀疑：

1. `chain[].node` 中出现 `closure`
2. `chain[]` 中存在 `LexicalEnv`，且 `functionName` 为具名函数、方法名或非 `#anonymous`
3. 闭包相关节点附近出现 `timer`、`task`、`worker`、`emitter`、`event` 等长期存活语义节点

**与类型 1 的分流**：

- 有 `closure` 或具名函数词法环境：优先判为类型 2
- 仅有靠近根部的 `LexicalEnv` 且更像模块入口：优先判为类型 1

**阶段三需要验证**：

- 闭包是否被长期对象注册或缓存
- 被捕获变量是否正是泄漏对象或其上游容器

---

### 3. 组件成员变量未释放导致 ArkTS 内存泄漏

**结论等级**：Soft-match

**Stage1 可用特征**：

1. `chain[]` 中存在 `#ComponentName(line:N)` 样式节点
2. 组件节点不呈现“重复堆积”特征，而是作为一条相对单一的持有路径出现
3. `leakObject.className` 或邻近节点名呈现大对象/资源语义，例如 `PixelMap`、`ArrayBuffer`、`TypedArray`、`Image`、`Controller`、`Emitter`
4. 路径不强烈命中闭包模式

**阶段二结论写法**：

- 可写“疑似组件成员未释放”
- 不可写“已确认成员字段未清理”

**阶段三需要验证**：

- 组件节点对应的源码是否真为 ArkUI 组件
- 泄漏对象是否通过组件实例成员可达
- 生命周期中是否缺少 `aboutToDisappear`、`onPageHide` 等释放逻辑

---

### 4. ArkUI 组件使用不当导致内存溢出

**结论等级**：Soft-match

**Stage1 可用特征**：

满足以下两类证据中的任一组合即可怀疑：

1. `chain[]` 中出现多个 `#ComponentName(line:N)` 风格节点
2. 相邻节点呈现列表、容器、路由、状态管理语义，例如 `ForEach`、`List`、`Navigation`、`Router`、`state`、`collection`
3. 同一组件风格命名在链中重复出现，暗示实例堆积或重复挂接

**与类型 3 的分流**：

- 更像“组件树/列表/路由堆积”时优先判为类型 4
- 更像“单个组件一路持有一个大对象”时优先判为类型 3

**阶段三需要验证**：

- 是否存在重复创建、重复挂载、列表键错误、页面栈未清理、状态订阅未解除等问题

---

### 5. 监听事件未释放导致内存泄漏

**结论等级**：Hard-match

**Stage1 可用特征**：

1. `chain[].node` 中存在 `eventHub`

**判定结论**：

- 一旦命中 `eventHub`，阶段二可直接判为类型 5

**阶段三重点**：

- 确认 `on`/`subscribe` 与 `off`/`unsubscribe` 是否成对

---

### 6. 单次申请超大内存导致 OOM

**结论等级**：Hard-match

**Stage1 可用特征**：

1. `leakObject.retainedSizePercent >= 80`

**判定结论**：

- 仅基于 Stage1 百分比即可确认“单次大分配”为最优先怀疑方向
- 不需要额外读取堆总大小；`retainedSizePercent` 已是阶段一标准化后的结果

**阶段三重点**：

- 结合源码定位大块分配语句与缓存策略

---

### 7. napi_ref 引用未释放导致内存泄漏

**结论等级**：Soft-match

**特征描述**: ArkTS 对象传入 native 侧后通过 `napi_create_reference` 创建引用，引用不释放导致对象无法回收。

**Stage1 可用特征**：

满足以下条件时可怀疑：

1. 确认**不是组件类** 且 **目标对象的distance=1(即 GC Root 是目标对象的直接持有者)**
2. 路径未明显命中 `LexicalEnv`、`eventHub`、组件节点等更强模式
3. 泄漏对象看起来像业务对象，而不是纯运行时节点

**阶段二结论写法**：

- 可写“疑似 native 引用未释放 / napi_ref 未删除”
- 不可写“已确认存在 `napi_create_reference` 且缺少 `napi_delete_reference`”

**阶段三需要验证**：

- ArkTS 到 native 的调用点
- native 代码中 `napi_create_reference` / `napi_delete_reference` 是否成对

---

### 8. 未使用 scope 或未与 scope 成对使用导致内存泄漏

**结论等级**：Hard-match

**Stage1 可用特征**：

1. `chain[0].node == LocalHandleRoot`，或根部关键节点明确为 `LocalHandleRoot`

**判定结论**：

- 命中 `LocalHandleRoot` 即可直接判为类型 8

**阶段三重点**：

- 核对 scope 生命周期是否与对象生命周期一致

---

## 边界场景与误判控制

### 多根因共存

同一条引用链可能同时命中多个类型，例如：
- 类型 2（闭包） + 类型 5（eventHub）
- 类型 1（全局持有） + 类型 3（组件成员）
- 类型 2（闭包） + 类型 4（组件使用不当）

**处理原则**：
1. **保留所有命中类型**，不再“命中即停”。
2. 对每个命中类型独立提取证据（`keyNode`、`distance`、`pathPattern`）。
3. 按结论强度排序输出：Hard-match（类型 5、6、8）优先于 Soft-match（类型 1、2、3、4、7）。
4. 若 Hard-match 与 Soft-match 同时命中，Hard-match 根因作为优先排查方向，Soft-match 根因作为辅助参考。

### 类型 1 vs 类型 2

- 出现 `closure`，或 `LexicalEnv.functionName` 为具名函数时，**同时保留类型 2 证据**
- 只有靠近根部的 `LexicalEnv` 且更像模块入口时，**保留类型 1 证据**
- 两者特征同时满足时，两个根因都保留

### 类型 3 vs 类型 4

- 组件节点表现为“组件树/列表/路由堆积”时，保留类型 4 证据
- 组件节点表现为“单组件长期持有大对象”时，保留类型 3 证据
- 同一引用链中若同时满足两者特征，两个根因都保留

### 类型 7 vs 类型 8

- 根部命中 `LocalHandleRoot` 时，保留类型 8 证据
- 若同时存在泛化的 native/ref/handle 命名，可**额外保留类型 7 证据**
- 仅出现泛化的 native/ref/handle 命名而未见 `LocalHandleRoot` 时，才单独保留类型 7

### 未匹配任何类型

若 `processedChains[0].chain` 不符合上述任一模式：

1. 标记为未分类
2. 提取最远的用户代码节点作为兜底怀疑对象
3. 在结果中说明“需阶段三或人工继续分析”

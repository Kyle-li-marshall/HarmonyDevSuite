# SyntheticRoot 宏观模型经验库

本文档用于**阶段二 PatternAgent** 的引用链路由匹配，以及**阶段四 Pattern Verifier** 的模型验证。

> **定位**：阶段二仅产出 **Soft-match 宏观路由假设**，不在本阶段声称已确认根因。最终根因须由阶段四结合源码验证。

---

## 1. 输入边界

阶段二可使用的数据**仅**来自阶段一 `processedChains[0]`：

| 字段来源 | 可用字段 |
|---------|---------|
| `leakObject` | `className`、`retainedSize`、`retainedSizePercent`、`shallowSize` |
| `chain[]` | `node`、`distance`、`type`、`filePath`、`line`、`functionName` |

**禁止**在阶段二假设存在：源码内容、Diff、多次快照对比、TopN 聚类。

---

## 2. 术语

### 2.1 distance

- `distance=0`：GC Root（`SyntheticRoot`）
- 数字越大，离 GC Root 越远、离泄漏对象越近
- **direct holder**（直接持有者）的 `distance` = 泄漏对象 `distance - 1`

### 2.2 路径节点 vs 根因 holder

| 概念 | 说明 |
|------|------|
| **路径节点** | 引用链上的运行时对象（`LexicalEnv`、`js_proxy`、`anonymous` 等），可能是传播层 |
| **根因 holder** | 真正长期持有泄漏对象、且生命周期长于预期的容器/注册表/引擎对象 |
| **保活边** | `anonymous`、`closure`、`lexical_env` 等闭包捕获机制，通常是**机制**而非**根因分类** |

分析时先识别 **dominant holder 属于哪一层**，再选宏观模型；不要见闭包就定论。

### 2.3 框架节点读法

| 节点信号 | 通用含义 |
|---------|---------|
| `_GLOBAL` / `stateMgmt.js#JSObject` | 响应式状态体系或模块 global record 的**容器/代理层** |
| `source_text_module_record` | **模块级 binding**，偏向模块单例/静态容器 |
| `js_proxy` | 响应式代理包装层，单独出现不等于泄漏 |
| `LexicalEnv` / `lexical_env` | 词法环境，闭包/global binding 路径节点 |
| 具名回调节点 `#onXxx` / `#methodName` | 已注册的回调实体，偏向外部注册表持有（外部注册表回调泄漏） |

### 2.4 模型一览

宏观模型以 **`modelName`** 为唯一标识（固定字符串，见下表）：

| modelName | 一句话 |
|-----------|--------|
| **定时器任务闭包泄漏** | 定时器 / 后台任务闭包未取消，长生命周期 Client 被任务队列挂住 |
| **外部注册表回调泄漏** | 回调注册到比页面更长的外部注册表，经闭包捕获页面级对象 |
| **全局单例挂载泄漏** | 模块单例、global Map / Registry 在进程级常驻，业务对象未 remove |
| **UI 动态节点泄漏** | ArkUI 动态节点 / Native 回调未 dispose，引擎层持有组件闭包 |
| **响应式代理托管泄漏** | 响应式状态树下的长生命周期 holder 持续缓存大数组与临时数据 |
| **页面生命周期未正常结束泄漏** | 页面级对象本应随页面退出释放，但因生命周期未正常结束而长期存活 |
| **引用链未分类泄漏** | 以上模型均未命中，回退到链上最远用户代码节点 |

---

## 3. 适用边界

### 3.1 GC Root

本经验库仅适用于 GC Root 为 **`SyntheticRoot`** 的引用链，进入 §5 宏观模型判定流程。

### 3.2 结论等级

本经验库各宏观模型在阶段二**全部为 Soft-match**：

- 置信度建议区间：**0.55 ~ 0.75**
- `selectionReason` 必须包含：**「链上宏观路由假设，需阶段四 Pattern 验证」**
- 不得写「已确认根因」「已确认泄漏机制」

---

## 4. 辅助 Overlay（叠加标记，非独立模型）

Overlay 与宏观模型**可并存**，仅用于匹配加权与 `selectionReason` 说明，**不替代 `modelName`，不落盘 JSON 字段**。

### 大量申请内存

| 项 | 内容 |
|----|------|
| **触发** | `leakObject.retainedSizePercent >= 80` |
| **含义** | 泄漏对象占 retained heap 比例极高，优先怀疑单次/少量大块分配 OOM |
| **与宏观模型关系** | 叠加；不阻止宏观模型评估 |
| **阶段四** | 定位大块分配语句与缓存策略 |

### 监听泄露

| 项 | 内容 |
|----|------|
| **触发** | `chain[].node` 含 `eventHub` |
| **含义** | 持有路径经过 ArkUI 事件中心，高度怀疑事件订阅未解除 |
| **与宏观模型关系** | 常叠加外部注册表回调泄漏或 UI 动态节点泄漏；阶段四验证 on/off 成对 |

---

## 5. 判定流程

对 `processedChains[0]` **独立评估**各模型，收集所有命中项，再选 **dominant 模型**。

```text
Step 1: 识别链上叠加信号（不落盘，供 Step 2 与 selectionReason 参考）
  retainedSizePercent >= 80 → 大量申请内存
  链上含 eventHub         → 监听泄露

Step 2: 按优先级独立评估（命中即记录，不互斥停止）
  2.1 定时器任务闭包泄漏
  2.2 外部注册表回调泄漏
  2.3 全局单例挂载泄漏
  2.4 UI 动态节点泄漏
  2.5 响应式代理托管泄漏
  2.6 页面生命周期未正常结束泄漏

Step 3: 若 Step 2 全无命中 → leak-unknown-user-node-fallback.md

Step 4: 按 §11 规则选一个 dominantModelName
Step 5: 其余命中项填入 discardedResults（字段见 types/step-types-stage2.md，按 §12 排序序位升序）
```

**优先级说明**：定时器任务闭包泄漏 / 外部注册表回调泄漏靠前，是因为其 holder 在组件生命周期**之外**，且常被误判为响应式代理托管泄漏（见 js_proxy）或 UI 动态节点泄漏（见 lexical_env）。

---

## 6. 定时器任务闭包泄漏

### 6.1 标识

| 字段 | 值 |
|------|-----|
| `modelName` | 定时器任务闭包泄漏 |
| `rootCauseType` | 定时器或后台任务闭包未清理 |

### 6.2 链上识别信号

**必要条件**（必须同时满足第 1 项 + 第 2/3 项中的至少 1 项）：

1. 链上存在 **timer/task 专属锚点**（如节点名、函数名、类名中出现 `timer`、`task`、`interval`、`timeout`、`worker`、`schedule`、`poll` 语义）
2. 链上出现**业务长生命周期对象**语义节点（如 Client、Manager、Player、Monitor、Service 等，以 `chain[].node` 内类名为准）
3. 链上出现 `js_proxy` 或 `_GLOBAL` / stateMgmt 容器，且泄漏对象在链末端为数据/Model/Config 类
4. **不**以 UI 动态节点信号为主导（无 FrameNode / ComponentContent / NodeController / setOnClickCallback 等强信号）

**辅助信号**（任一加分，非必须）：

- direct holder 或相邻节点呈现任务调度/轮询语义
- 泄漏对象明显是被周期性刷新/后台轮询驱动的数据对象

**排除**：

- dominant 路径清晰指向 Native 动态节点未 dispose → 优先 UI 动态节点泄漏
- dominant 路径为 `source_text_module_record` + 单例 Map → 优先全局单例挂载泄漏
- 仅出现泛化类名（如 `Manager` / `Service`）+ `js_proxy`，但**没有** timer/task 专属锚点 → **不足以命中本模型**

### 6.3 典型路径结构

```text
SyntheticRoot → ClientA/Manager → js_proxy → _GLOBAL(stateMgmt) → … → ModelA/Config
```

### 6.4 底层逻辑

`setInterval` / `setTimeout` / TaskPool / 后台轮询任务创建回调闭包，闭包被运行时任务队列持有；任务未在 `onDestroy` / `release` / `aboutToDisappear` 中 cancel，导致 Client/Manager 及关联 Model 无法 GC。

> 链上的 `js_proxy`、`_GLOBAL` 常为**连带传播**，不一定是根因 holder。

### 6.5 生命周期断点（`lifecycleBreakpointHints` 取值）

从下列可读描述中选取与链上证据相关的 **1～多项**，写入 `lifecycleBreakpointHints`（**禁止** `L1_` / `L2_` 等代号）：

- 缺 `clearInterval` / `clearTimeout` / `cancelTask`
- 仅在 `release()` 清理，`onDestroy()` 遗漏

### 6.6 整改方向（fixDirectionHints）

- 在 `onDestroy` / `release` / `aboutToDisappear` 统一 cancel 所有 timer/task
- 避免 destroy 路径与 release 路径清理不一致
- 闭包内避免捕获整个 Client 实例，必要时改为 WeakRef 或 ID

### 6.7 阶段四验证清单

- [ ] 是否存在 `setInterval` / `setTimeout` / TaskPool / 后台轮询？
- [ ] `onDestroy` 与 `release` 是否都调用了 cancel？
- [ ] 定时器闭包是否捕获了 `this` / Client 实例？
- [ ] 泄漏 Model 是否仅被 timer 闭包链持有？

---

## 7. 外部注册表回调泄漏

### 7.1 标识

| 字段 | 值 |
|------|-----|
| `modelName` | 外部注册表回调泄漏 |
| `rootCauseType` | 跨层闭包-外部注册表持有 |

### 7.2 链上识别信号

**必要条件**（满足 ≥2 项）：

1. 链上出现 **具名回调节点**（`#onXxx`、`#recoverViewArea`、`#onRegionRemovedA` 等，非纯 `anonymous`）
2. 链上出现 `LexicalEnv` / `lexical_env` / `anonymous` 保活边
3. 回调节点 **direct holder** 呈现为 `JSObject`、框架桥接层、或生命周期长于页面的 registry/delegate/Router 语义
4. 泄漏对象可达用户组件、PageParam、ViewModel、FeedContext 等业务对象

**辅助信号**：

- 同一作用域多闭包共享 `lexical_env`（链上无法直接看出，阶段四验证）
- 链上含 `eventHub`（监听泄露叠加信号）

**排除 / 降级**：

- 同时有强 UI 动态节点泄漏信号（ComponentContent/NodeController + anonymous 且 Native 为 direct holder）→ UI 动态节点泄漏为 dominant，外部注册表回调泄漏可为候选
- 仅 `anonymous + lexical_env` 无具名回调、无外部 registry 信号 → **不足以单独命中外部注册表回调泄漏**

### 7.3 典型路径结构

```text
SyntheticRoot → JSObject → #onOpenPageB → lexical_env → PageParam → … → FeedContext
SyntheticRoot → JSObject → #onRegionRemovedA → lexical_env → ComponentWrapper
```

### 7.4 底层逻辑

组件/页面将回调 register 到 **生命周期更长的外部层**（KMP Router、delegate、Native 注册表、ViewModel observer 列表等）；外部层持久保存回调；回调经 `lexical_env` 捕获 `this`、局部变量或 PageParam，导致页面级对象无法释放。

> **外部注册表回调泄漏与 UI 动态节点泄漏**：Native 未 dispose 导致引擎持有 callback，是外部注册表回调泄漏在 Native 场景的子集；此时 UI 动态节点泄漏通常更贴近修复动作（dispose + unbind）。

### 7.5 生命周期断点（`lifecycleBreakpointHints` 取值）

- register 无对称 unregister/off/remove
- 页面销毁未置空 captured 引用（pageParam、controller）
- 局部变量被同作用域多闭包共享捕获

### 7.6 整改方向（fixDirectionHints）

- 生命周期终点 unregister/off/覆盖 delegate 为空实现
- 避免局部变量被同作用域闭包共享捕获；改用 `this.xxx` 并在 destroy 置空
- KMP/Native 侧若无 API，ArkTS 侧至少切断 captured 引用

### 7.7 阶段四验证清单

- [ ] 回调在何处 register？(`setRouterEventsHandler` / `setRegionDelegateA` / `onXxx`)
- [ ] `aboutToDisappear` 是否对称解绑？
- [ ] 闭包捕获的是局部变量还是实例字段？
- [ ] 外部 holder 生命周期是否长于组件？

---

## 8. 全局单例挂载泄漏

### 8.1 标识

| 字段 | 值 |
|------|-----|
| `modelName` | 全局单例挂载泄漏 |
| `rootCauseType` | 模块单例或全局 Map 挂载泄漏 |

### 8.2 链上识别信号

**必要条件**（满足 ≥1 项强信号 + 路径连贯）：

1. 链上出现 `source_text_module_record`（**强信号**）
2. 链上出现单例/全局容器语义节点（类名含 Container、Manager、Registry、Singleton、Global，或 `getInstance` 语义路径）
3. 路径形态：`SyntheticRoot → module_record/单例 → Map/缓存容器 → 业务对象`
4. **主导路径**不是闭包链或响应式代理链（链上可有 closure/js_proxy，但不是 direct holder）

**辅助信号**：

- 字面量 `Global` 节点（非必须，很多链只出现 module_record）
- `js_map` / `tagged_array` 作为缓存容器

**排除**：

- 无 module_record/单例信号，仅 LexicalEnv → 不足以命中全局单例挂载泄漏

### 8.3 典型路径结构

```text
SyntheticRoot → 系统模块记录 → 全局容器/静态单例 → 内部缓存对象
SyntheticRoot → source_text_module_record → GlobalContainerA → containerMap → Handler → PageContext
SyntheticRoot → LexicalEnv → js_map → #SingletonClass → 泄漏对象
```

### 8.4 底层逻辑

模块级单例、static Map、global Registry 与**进程生命周期**绑定；业务对象被 put 进 Map 后，在 Feed/页面销毁时未 remove/clear，导致 PageContext 等重量级对象常驻。

### 8.5 常见触发场景

- 全局容器类静态存储各类业务实例、页面数据
- 模块初始化常驻单例，不断累加缓存不做清理
- 全局工具类常驻持有视图、网络请求、页面实例引用

### 8.6 生命周期断点（`lifecycleBreakpointHints` 取值）

- Map 只 put/get，无 remove/delete
- 单例内缓存未在业务流程终点清空

### 8.7 整改方向（fixDirectionHints）

- 减少全局静态存储，改用页面级临时实例替代全局单例
- 业务流程结束后，清空全局容器内失效缓存数据
- 按需初始化单例，闲置阶段切断无用对象引用绑定
- 补充 `removeGroup` / `map.delete(key)` / `registry.unregister`
- 在 `onFeedAboutToDisappear` / 业务流程终点主动 remove

### 8.8 阶段四验证清单

- [ ] 是否存在单例/getInstance/static Map？
- [ ] 何时 put 进容器？key 是什么？
- [ ] 页面/Feed 销毁时是否 remove？
- [ ] 泄漏对象是否通过 Map entry 可达？

---

## 9. UI 动态节点泄漏

### 9.1 标识

| 字段 | 值 |
|------|-----|
| `modelName` | UI 动态节点泄漏 |
| `rootCauseType` | UI 动态节点或 Native 回调未释放 |

### 9.2 链上识别信号

**必要条件**（满足 ≥2 项）：

1. 链上出现 **UI 动态节点信号**（任一）：`FrameNode`、`ComponentContent`、`NodeController`、`BuilderNode`，或节点/上下文暗示 `setOnClickCallback`、动态渲染回调
2. 链上出现保活边：`anonymous` / `closure` / `LexicalEnv` / `lexical_env`
3. 泄漏对象可达 **ArkUI 组件实例** 或动态节点相关类
4. **direct holder** 靠近 SyntheticRoot 一侧为引擎/Native/回调层，而非 module Map 或纯 state 缓存

**辅助信号**：

- 路径较短：`SyntheticRoot → anonymous → lexical_env → Component`

**排除 / 降级**：

- 仅有 `anonymous + lexical_env`，**无** UI 动态节点信号 → 不足以单独命中 UI 动态节点泄漏；改查外部注册表回调泄漏 / 定时器任务闭包泄漏 / 全局单例挂载泄漏
- 具名回调 + 外部 delegate/Router 且无 Native dispose 信号 → 外部注册表回调泄漏优先

> 链上**可以出现 `js_proxy`**，但多为 UI 节点未释放后的**级联后果**；若 `js_proxy` / `stateMgmt` 是 dominant holder，应优先查响应式代理托管泄漏（§10），而非本模型。

### 9.3 典型路径结构

```text
SyntheticRoot → 回调/匿名函数 → lexical_env → UI组件/自定义节点实例
SyntheticRoot → anonymous → lexical_env → EntryComponentA
SyntheticRoot → anonymous → lexical_env → ComponentA → … → js_proxy → …（级联后果，dominant 仍为本模型）
```

### 9.4 底层逻辑

ArkUI Native 渲染引擎绑定 JS 回调函数，闭包捕获上层组件、实例引用；动态节点未主动销毁，引擎长期持有引用，锁住整条对象链无法 GC 回收。

### 9.5 常见触发场景

- `FrameNode`、`ComponentContent`、`NodeController` 自定义动态节点创建后未销毁
- 画布、原生组件、手势、区域监听回调绑定，未解绑回调
- 页面区域移除、视图销毁时机，未清理挂载的闭包逻辑

### 9.6 生命周期断点（`lifecycleBreakpointHints` 取值）

- 未调 `dispose()`
- setOnClickCallback / lifecycle onXxx 未解绑

### 9.7 整改方向（fixDirectionHints）

- 组件 / 节点生命周期末尾，主动调用销毁接口释放动态渲染节点
- 视图销毁、区域移除时，取消绑定的事件、绘制、区域监听回调
- 切断闭包对组件实例的强引用，避免 `this` 长期被捕获持有
- `aboutToDisappear` 调用 `controller.dispose()` / `content.dispose()` / `rootNode.dispose()`
- 解绑 setOnClickCallback、绘制/手势/区域监听
- 内联 anonymous 改为可 off 的成员回调

### 9.8 阶段四验证清单

- [ ] 是否使用 NodeController / ComponentContent / FrameNode？
- [ ] `aboutToDisappear` 是否调 dispose？
- [ ] 哪个 callback 捕获了 this？（setOnClickCallback / onFeedShowChange 等）
- [ ] 是否还有未 off 的 lifecycle 监听加剧级联？

---

## 10. 响应式代理托管泄漏

### 10.1 标识

| 字段 | 值 |
|------|-----|
| `modelName` | 响应式代理托管泄漏 |
| `rootCauseType` | 响应式代理长生命周期缓存未释放 |

### 10.2 链上识别信号

**必要条件**（满足 ≥2 项）：

1. 链上出现 `js_proxy`，且可达 `stateMgmt` / `_GLOBAL … stateMgmt.js#JSObject`
2. 链上出现**长生命周期业务 holder**（DataCenter、ViewModel、BaseDataCenter、ListComponent、Config、Manager 等）
3. 链末端或中间存在数据载荷：`js_array` / `tagged_array` / `js_shared_object`
4. **主导 holder** 是 state 体系下的业务对象/缓存，而非 module Map（全局单例挂载泄漏）或 timer 闭包（定时器任务闭包泄漏）或 Native 节点（UI 动态节点泄漏）

**辅助信号**：

- `@Observed` / `@State` 语义（链上未必出现，阶段四验证）
- 同一链上 Config/Holder 被 stateMgmt 代理包裹

**排除**：

- 仅有 js_proxy 无长生命周期 holder + 数据载荷 → 可能是正常 state 对象，不足以命中
- timer/Client 闭包是 direct holder → 定时器任务闭包泄漏优先
- source_text_module_record 主导 → 全局单例挂载泄漏优先

### 10.3 典型路径结构

```text
SyntheticRoot → js_proxy → 状态管理包装对象 → DataCenter/ViewModel/业务管理类
SyntheticRoot → js_proxy → DataCenter → js_array → js_proxy → js_shared_object
SyntheticRoot → js_proxy(stateMgmt) → ListComponent.config → Holder → js_array
```

### 10.4 底层逻辑

被 `@Observed` 等装饰的对象生成响应式代理，框架状态体系常驻托管该代理；长生命周期业务实例持续持有数组、历史数据、废弃对象，未主动释放引用，造成堆积泄漏。

### 10.5 常见触发场景

- `DataCenter`、`ViewModel`、上下文管理类常驻缓存列表、旧数据
- 响应式对象频繁更新数据，历史大数组、模型实例未清空
- 跨页面共享状态实例，长期持有已失效页面与业务对象

### 10.6 生命周期断点（`lifecycleBreakpointHints` 取值）

- 计算/刷新后未 `setData([],[])` / 未置空数组
- build 内联创建临时对象，被 config/state 缓存

### 10.7 整改方向（fixDirectionHints）

- 数据使用完毕、页面退出后，将无用数组、对象手动赋值置空
- 缩减长生命周期类的缓存范围，按需创建销毁临时数据实例
- 拆分全局共享状态，避免单一代理对象承载过量废弃引用
- 禁止 build() 内联 `new Holder()` 被下游 config 长期缓存
- 缩小 DataCenter/ViewModel 缓存 scope；页面退出清理

### 10.7 阶段四验证清单

- [ ] 长生命周期 holder 是哪一个类/字段？
- [ ] 缓存的大数组/对象何时写入？何时应释放？
- [ ] 是否在 build 中创建临时对象并传入 ListComponent/Config？
- [ ] 页面销毁后 holder 是否仍引用失效数据？

---

## 11. 页面生命周期未正常结束泄漏

### 11.1 标识

| 字段 | 值 |
|------|-----|
| `modelName` | 页面生命周期未正常结束泄漏 |
| `rootCauseType` | 页面未正常退出导致页面级对象长期存活 |

### 11.2 链上识别信号

**必要条件**（满足 ≥2 项）：

1. 链上存在页面级/场景级对象语义节点（如 `Page`、`Feed`、`Scene`、`Room`、`Context`、`Manager`）
2. 链上同时出现 listener / callback / `LexicalEnv` / `anonymous` 等保活边，但缺少更强的单例 / Native 节点 / timer 主导信号
3. `chain[].filePath` 或 `leakObject.filePath` 指向 page / feed / scene / room / enter 等页面编排相关路径
4. 引用链看起来像“页面级对象未死后，局部 listener/manager 连带存活”，而非单独的外部 registry 常驻

**辅助信号**：

- 命中 `aboutToDisappear`、`onPageHide`、`onLeave`、`deinitialize`、`destroy`，或其他页面退出/切换相关信号
- 同时发现“正常 cleanup 路径存在”和“局部 cleanup 缺口存在”

**排除 / 降级**：

- `source_text_module_record` / 单例 Map 主导 → 优先全局单例挂载泄漏
- Native 节点 / `ComponentContent` / `NodeController` 主导 → 优先 UI 动态节点泄漏
- timer/task 是最强 direct holder → 优先定时器任务闭包泄漏

### 11.3 典型路径结构

```text
SyntheticRoot → callback/listener → lexical_env → Page/Scene/RoomContext
SyntheticRoot → anonymous → lexical_env → FeedPage / RoomManager / SceneManager
```

### 11.4 底层逻辑

页面级对象本应在页面退出、页面切换或房间退出时触发 `aboutToDisappear` / `onPageHide` / `onLeave` / `destroy` 等释放链；但若页面进入/切换/返回链路存在问题，导致旧页面未正常结束生命周期，则页面级 manager、context、listener 不会按预期释放，局部 listener 泄漏只是连带结果。

### 11.5 生命周期断点（`lifecycleBreakpointHints` 取值）

- 页面未正常退出，`aboutToDisappear` / `onPageHide` / `onLeave` 未触发
- 页面进入/切换/返回链路异常，导致旧页面生命周期未结束

### 11.6 整改方向（fixDirectionHints）

- 优先修正页面进入/切换/返回链路，避免旧页面持续存活
- 校验页面退出链路是否能稳定触发 `aboutToDisappear` / `onLeave` / `destroy`
- 不要仅修局部 listener cleanup；应先确保页面生命周期真实结束

### 11.7 阶段四验证清单

- [ ] 页面/房间退出时是否本应触发 `aboutToDisappear` / `onPageHide` / `onLeave` / `destroy`？
- [ ] 泄漏场景的页面进入/切换/返回链路是否可能让旧页面继续存活？
- [ ] 是否存在本应结束旧页面生命周期但实际未发生的页面切换/退出动作？
- [ ] 局部 listener/manager 未释放，是否只是页面未退出后的连带现象？

---

## 11. dominant 模型选择规则

当多个模型同时命中，按下列顺序选 **dominantModelName**（第一个满足的）：

```text
1. 定时器任务闭包泄漏 命中，且存在明确 timer/task 专属锚点，并且 timer/task 是 direct holder 最强解释
2. 外部注册表回调泄漏 命中，且具名回调 + 外部 registry 是 direct holder 最强解释
3. 全局单例挂载泄漏 命中，且 source_text_module_record / 单例 Map 在链上
4. UI 动态节点泄漏 命中，且 UI 动态节点信号明确
5. 响应式代理托管泄漏 命中
6. 页面生命周期未正常结束泄漏 命中，且证据更接近“页面未正常退出”而非局部 listener 自身未解绑
7. 宏观模型均未命中（仅有叠加信号不足以单独成 dominant）→ fallback
```

**级联规则**：若 UI 动态节点泄漏导致下游 js_proxy/js_array 泄漏，dominant 仍为「UI 动态节点泄漏」，「响应式代理托管泄漏」放入 `discardedResults` 并在 `discardReason` 注明「级联后果」。

---

## 12. 多候选排序与默认 confidence

> **排序序位**仅用于阶段二内部整理 `discardedResults` 数组顺序（越小越靠前），**不落盘**为 JSON 字段。

| modelName | 排序序位 | 默认 confidence |
|-----------|---------|-----------------|
| 定时器任务闭包泄漏 | 1 | 0.60 |
| 外部注册表回调泄漏 | 2 | 0.68 |
| 全局单例挂载泄漏 | 3 | 0.65 |
| UI 动态节点泄漏 | 4 | 0.65 |
| 响应式代理托管泄漏 | 5 | 0.62 |
| 页面生命周期未正常结束泄漏 | 6 | 0.61 |
| 引用链未分类泄漏 | 9 | 0.30 |

- 所有候选均写入结果列表；非 dominant 的填入 `discardedResults`（按上表排序序位升序）

---

## 13. 阶段二输出字段

输出 JSON 的字段定义、示例及 `selectedResult` / `discardedResults[]` 填表规则见 **`types/step-types-stage2.md`**（唯一权威来源）。本经验库仅负责匹配逻辑与领域知识。

> 主导模型见 `selectedResult.modelName`。链上叠加信号可在 `selectionReason` 中文字说明，勿单独输出字段。

---

## 14. 快速检索（阶段二手册）

```text
retainedSizePercent >= 80?                → 大量申请内存（叠加信号，可写入 selectionReason）
eventHub in chain?                        → 监听泄露（叠加信号，倾向外部注册表/UI 动态节点）

存在 timer/task 专属锚点 + 长生命周期对象? → 定时器任务闭包泄漏
具名回调 + lexical_env + 外部 registry?    → 外部注册表回调泄漏
source_text_module_record / 单例 Map?      → 全局单例挂载泄漏
UI 动态节点信号 + anonymous/lexical_env?   → UI 动态节点泄漏
js_proxy + stateMgmt + 长生命周期缓存?     → 响应式代理托管泄漏
页面本应退出 + listener 只是连带存活?   → 页面生命周期未正常结束泄漏

仅 anonymous + lexical_env?               → 不定模型，走 fallback 或保留外部注册表回调泄漏/UI 动态节点泄漏低置信候选
```

---

## 15. 未命中任何模型

执行 `references/leak-unknown-user-node-fallback.md`：

- `modelName = "引用链未分类泄漏"`
- 选 `distance` 最大且有 `filePath` 的用户代码节点为 `keyNode`
- `confidence = 0.30`

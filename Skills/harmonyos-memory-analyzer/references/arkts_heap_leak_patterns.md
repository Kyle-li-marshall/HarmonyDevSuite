# ArkTS 堆快照泄漏分析经验

> 来源：snapshot-analyzer 工具（V8 / HarmonyOS hidumper .heapsnapshot 分析）
> 适用场景：ArkTS 堆快照分析、ViewController 泄漏检测、JS 堆内存分类

---

## 1. ViewController 泄漏检测

### 1.1 Detached VC 判定（确认泄漏类）

一个"detached VC"是已确认的泄漏对象，需同时满足：
- `type=object`，name 匹配 App 源码位置模式
- 有 ≥1 个 `__xxx` 属性（状态代理存活，证明曾经是 VC）
- 6 个 VC 指纹方法中少于 2 个（生命周期方法已被剥离）
- `distance > 1`（非 GC root 直接持有）

### 1.2 6 个 VC 指纹方法

ArkTS 编译器为每个 `@Component` / `@Entry` / VC 类生成以下方法。用户类不会同时覆盖 5+ 个：

| # | 方法 | 作用 |
|---|------|------|
| 1 | `setInitiallyProvidedValue` | @State 初始化 |
| 2 | `updateStateVars` | @State 传播 |
| 3 | `purgeVariableDependenciesOnElmtId` | 响应式依赖 GC（per element） |
| 4 | `aboutToBeDeleted` | 卸载钩子 |
| 5 | `initialRender` | 首帧构建 |
| 6 | `rerender` | 状态变更后重建 |

默认阈值：≥ 5 of 6 = 活跃 VC。< 2 of 6 + 有 `__xxx` 属性 = detached VC。

### 1.3 检测意义

- 多实例 VC 类（同一类 > 1 个活跃实例）= 泄漏候选
- 正常情况每类 VC 只有 1 个活跃实例（当前页面）
- detached VC 的"后端已释放但前端泄漏"模式不会是误报

---

## 2. 6 条泄漏分析原则

### 原则 1：GC 只关心强可达

对象存活 ⟺ 某 GC root 通过**强引用**可达。环、弱引用、复杂对象图结构都不影响回收判定。

### 原则 2：Weak 边不持有目标

`weak` 类型边（WeakRef / WeakMap）在追踪泄漏路径时**必须完全跳过**。经过任何一个 weak 边的路径都不是真实保留路径。

### 原则 3：环不阻止回收

如果 A→B→C→A 形成环，但环外无 GC root 引用它们，整个环都是垃圾。环只影响 DevTools 显示，不影响回收。

### 原则 4：distance=1 锚点是唯一修复点

distance = 从 GC root 出发的最短强引用路径长度。distance=1 的节点是 GC root 的直接子节点。对任何 distance=K 的泄漏对象，沿 parent 链走到 distance=1 的节点就是**唯一需要断开引用的地方**。按锚点身份分组，不按 3-5 步路径签名分组。

### 原则 5：锚点类型决定泄漏性质

| 锚点类型 | 判定 | 是否泄漏 |
|---------|------|---------|
| **UI 组件**（有 UI/VC 签名属性） | nativeViewPartialUpdate / activeCount_ 等 | **永远不是泄漏**（回收池可合法保留多个） |
| **闭包回调**（type=closure） | 注册为事件处理器 | **泄漏条件**：LexicalEnv 捕获了已 detached 的对象 |
| **Native Proxy / handler / manager** | @Observed / makeObserved / NAPI 桥接 | 检查 proxy target / handler 闭包捕获 |
| **DTO / Param 对象**（小 self，无 UI 属性） | 纯数据字段 | **泄漏条件**：N 个实例累积（注册未取消） |

### 原则 6：在 ROOT 端闭包修复，不在 LEAF 端

泄漏链（root → ... → VC）中通常经过多个 `type=closure` 节点：
- **Leaf-end 闭包**：最靠近 VC 的闭包，直接捕获 VC
- **Root-end 闭包**：从 GC root 往下走的第一个闭包，挂载在锚点上（如 `.onClick`）

**修复总在 root 端**。取消 root 端注册（`.off()`）会让锚点可回收，整条链在一个 GC 周期内坍塌。修改 leaf 端是脆弱的、局部的、治标的。

---

## 3. 根本反模式

> **箭头函数 class field / 对象 property 捕获 outer `this`，然后传给会被 native / ArkUI runtime / 响应式代理长期持有的对象（BuilderNode、View params、Service registry、`@Observed` proxy）。组件 dispose 时只处理了 native 侧的 `BuilderNode.dispose()` 等，没有断开 field 里箭头函数对 outer `this` 的捕获，导致 VC 无法回收。**

---

## 4. 5 种具体泄漏模式

### 4.1 `.onClick` 闭包捕获 VC

```ets
// VC class field
private buttonClick: () => void = () => {
  this.model?.multiChatListener.forEach(lis => lis.onChatClick?.(true));
};
// 传给 BuilderNode
this.buttonParam = new MultiChatBottomBtnParam(this.buttonClick, ...);
builderNode.build(wrapBuilder(...), this.buttonParam);
```

- `buttonClick` 是箭头函数，捕获 `this`（VC）
- `buttonParam.onClick` 传给 ArkUI BuilderNode，native 侧持有引用 → param 成 GC subroot
- `removeBtn` 做了 `builderNode.dispose()` 但没断 `buttonParam.onClick` 对 `this` 的捕获

**修复**：teardown 中 `this.buttonParam.onClick = () => {};`

### 4.2 追踪回调闭包捕获 VC

```ets
private liveTrackOptions: LiveTrackOptionsType = (...) => {
  return this.liveTracker.getTrackOptions(...);
};
// 传给 7+ 下游对象
this.getLiveRoomInfoService?.setLiveTrackOptions(this.liveTrackOptions);
```

- `liveTrackOptions` 传给多个 Service/Utils/child VC
- 其中一个下游是响应式 Proxy 包装的 Service
- Proxy 活 → `liveTrackOptions` 闭包活 → `this`（VC）活

**修复**：teardown 中 `setLiveTrackOptions(undefined)` + `this.liveTrackOptions = () => undefined;`

### 4.3 Domain 回调闭包捕获 domain

```ets
this.subscribeServiceViewParams.onTrailerCloseClick = (livePreviewId: string) => {
  this.removeSubscribeWidget();  // 捕获 this (domain)
  this.subscribeCloseButtonClickTrack(livePreviewId);
};
```

- params 传给 UI View 组件（alive，distance=1）
- View 活 → params.onTrailerCloseClick 闭包活 → domain `this` 活

**修复**：domain dispose 时 `params.xxx = undefined;`

### 4.4 Service getter 闭包捕获 serviceProvider

```ets
doInjectService(serviceProvider: ServiceProvider): LiveBannerDepend {
  return {
    getLiveRoomInfoService: () => serviceProvider.getService(...),
    // 闭包捕获 serviceProvider
  };
}
```

- depend 对象的 getter 闭包捕获 `serviceProvider`
- depend 对象传给多个 Domain，形成共享

**修复**：释放 serviceProvider 引用，或改用 WeakRef

### 4.5 HashMap 注册表不驱逐

```ets
// vcManager.viewControllersMap 累积 VC 条目
viewControllersMap.set(vcKey, vc);
// VC 销毁时未 delete
```

- VC 进入 map 后从未被 delete
- map 持有 VC 引用 → VC 无法 GC

**修复**：`map.delete(key)` at VC teardown，或改用 `WeakMap`

---

## 5. 堆快照 6 桶分类法

每个堆节点归入 6 个互斥桶之一：

| 桶 | 内容 | 典型占比 |
|----|------|---------|
| **App ArkTS** | 有源码位置的应用对象（`bundle/path#cls(line:N)[hsp]`） | 18% |
| **VM Internal** | 字节码常量池、HiddenClass、模块记录、IC、闭包环境 | 56% |
| **Runtime Builtin** | ECMAScript 标准库类型（Object/Array/Promise/Map 等） | 16% |
| **Literals** | 字符串、数字、symbol | 12% |
| **System Framework** | ArkUI/ace_engine 框架对象（`_GLOBAL` 前缀或 type=framework） | 5% |
| **Native Bindings** | OHOS SDK NAPI 桥接类（JsWindow/AVPlayer/PixelMap 等） | 2% |

### 5.1 分类优先级

按优先级匹配，第一个命中即归类：
1. Literals（type-based）
2. App ArkTS（name 匹配正则 `^[\w.]+/.+?#[^(]+\(line:\d+\)\[[^\]]+\]$`）
3. System Framework（type=framework 或 `_GLOBAL` 前缀）
4. VM Internal（type ∈ {hidden, synthetic, handle, code} 或 name-pattern）
5. Runtime Builtin（(type, name) 在内置表中）
6. Native Bindings（fallback）

### 5.2 关键洞察

- **App retained > 40% of heap** → 应用侧偏重，看 HSP breakdown
- **VM Internal > 30%** → 运行 VM 细分（Pass 2b）
- **放大因子 > 100x** → 小 self 持有大子树，值得深入

---

## 6. VM Internal 细分（VM > 30% 时）

| 子类 | 内容 | 增长信号 |
|------|------|---------|
| **Native-type VM metadata** | HiddenClass / Module system / IC handlers | 对象形状过多（HiddenClass 爆炸） |
| **ArkInternal** | 字节码常量池 + 引擎内部数组 | ~512KB/编译模块，随代码量增长 |
| **Closure environments** | LexicalEnv[N] / SFunctionEnv[N] | 闭包数量多 |
| **Magic accessors** | `$_*` / `%%*` / `__x__` | VM 符号表 |
| **Hidden/synthetic/handle** | VM 内部管理 | — |

### 诊断

- HiddenClass 占大头 → 多种对象形状，检查代码中的一次性对象字面量
- ArkInternalConstantPool > 5% → 字节码占用大，检查包大小/预加载模块
- Closure environments > 1MB → 长生命周期闭包多，结合 App 侧泄漏证据

---

## 7. 6×6 跨桶所有权矩阵

行 = top-bucket（谁的 root-child 拥有子树），列 = sub-bucket（被拥有的节点属于哪个桶）。

- **retained > bucket self**（如 App: 18→33 MB）→ 此桶"拉入"——持有大量其他桶内存
- **retained < bucket self**（如 Literals: 10→3 MB）→ 此桶"推出"——大部分被其他桶持有
- `from out` 列：App with from-out = 20 MB → 20 MB 非 App 内存被 App 代码独占

---

## 8. 修复指南方法论

### 8.1 路径映射

快照中的 `.ts` 文件名 → 源码中的 `.ets` 文件。ArkTS 编译器在快照元数据中使用 `.ts`，但开发者编辑的是 `.ets`。

### 8.2 修复步骤

1. 将快照路径翻译为源码路径（`.ts → .ets`）
2. 读取源码（reported line ±20 行）
3. 识别注册调用（`.on(event, handler)` / `emitter.subscribe(...)` / NAPI 绑定）
4. 检查 teardown（`aboutToBeDeleted` / `aboutToDisappear` / `onDestroy`）是否取消该注册
5. **如果 teardown 存在但未取消该注册 → 这就是 bug**
6. **如果 teardown 不存在 → 添加 teardown 并取消注册**
7. 生成具体代码补丁（不发明代码，用文件中的实际标识符）

### 8.3 批量修复

如果多个 grep 坐标共享相同 bug 模板（如相同的 `.on(...)` 调用模式），发布一个批量修复模板并列出适用的文件。

---

## 9. 常见 ArkTS 泄漏锚点链模式

| 模式 | 含义 |
|------|------|
| `onClick closure → LexicalEnv → context object` | 事件处理器捕获 `this`，handler 从未解绑 |
| `someRegistry HashMap → Key → VC` | 应用侧 VC 缓存从不驱逐条目 |
| `Proxy → target → framework → closure LexicalEnv` | 响应式 proxy 持有框架对象，其回调捕获 VC |
| `SourceTextModule → NameDictionary → framework closure → LexicalEnv` | 模块级状态/单例捕获 VC |
| `GlobalObject → some helper → LexicalEnv → ...` | 全局 helper 闭包捕获 VC（通常系统级） |

# 阶段四 SubAgent 共享：HarmonyOS / ArkUI 生命周期专题提示

本文件不是通用分析纪律，而是 **HarmonyOS / ArkUI 动态节点生命周期专题经验**。

> **按需加载约束**：不要默认加载本文件。只有当主分析过程中命中本文件第 1 节列出的触发信号时，才额外 Read 本文件。

适用对象：

- `structure_analyzer.md`
- `pattern_verifier.md`
- `free_explorer.md`

不适用对象：

- 仅做 diff 溯源、且不需要静态生命周期分析的场景

---

## 1. 何时触发本专题提示

当源码、引用链或搜索结果中出现以下任一信号时，应主动启用本专题视角：

- `NodeContainer`
- `NodeController`
- `FrameNode`
- `ComponentContent`
- `BuilderNode`
- `aboutToDisappear`
- `dispose`
- `cleanup`
- `recycle`
- `unregister`
- `setOnClickCallback`
- `clearLoadListeners`

---

## 2. 专题核心判断

在 HarmonyOS / ArkUI 场景里，callback / closure 很多时候只是**最后一跳保活边**，更值得优先验证的是：

1. **动态节点或控制器是否仍然存活**
2. **组件销毁时是否真正触达对应 cleanup / dispose 路径**
3. **callback 是否只是被更上游的 controller / native node / content 间接保活**

换句话说，若同时看到 callback 和动态节点生命周期对象，默认优先检查后者。

---

## 3. 高频组合模式

出现以下组合时，应优先怀疑“生命周期未打通”而非“单纯忘记清 callback”：

- `NodeContainer + NodeController`
- `NodeController + FrameNode`
- `FrameNode + ComponentContent`
- `aboutToDisappear exists but no dispose path`
- `controller has cleanup method but component did not call it`
- `Native/UI holder survives component disappear`

---

## 4. 建议优先检查的问题

### 4.1 controller 路径
- 组件里是否持有 controller 字段
- `NodeContainer(this.xxxController)` 是否存在
- 组件 `aboutToDisappear()` 是否真的调用了 controller 的 `dispose` / `aboutToDisappear` / `cleanup`

### 4.2 native/content 路径
- controller 内部是否创建 `FrameNode` / `ComponentContent` / `BuilderNode`
- 这些对象是否在 controller 销毁路径中显式释放

### 4.3 callback 路径
- callback 注册在哪里
- callback 是否被 image/player/controller/content 保存
- callback 未清理究竟是根因，还是上游 holder 未释放带来的结果

---

## 5. 输出要求

- 你不需要在最终输出里单独写“这是 Harmony 专题命中”。
- 你应把本专题视角转化成：
  - 一个更有说服力的最终归因
  - 若干关键证据

例如，优先输出：

- “组件销毁时未触达 `MusicCoverController` 的释放链，导致其持有的 `FrameNode/ComponentContent` 持续存活，进而使 callback 对应闭包无法释放。”

而不是停在：

- “callback 捕获了 this，导致泄漏。”

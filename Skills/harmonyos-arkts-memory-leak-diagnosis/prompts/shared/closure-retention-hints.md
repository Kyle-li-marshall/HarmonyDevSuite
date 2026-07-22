# 阶段四 SubAgent 共享：闭包 / 回调保活专题提示

本文件不是通用分析纪律，而是 **closure / callback / lexical env 保活专题经验**。

> **按需加载约束**：不要默认加载本文件。只有当主分析过程中命中本文件第 1 节列出的触发信号时，才额外 Read 本文件。

适用对象：

- `structure_analyzer.md`
- `pattern_verifier.md`
- `free_explorer.md`

---

## 1. 何时触发本专题提示

当引用链、源码窗口或搜索结果中出现以下任一信号时，应主动启用本专题视角：

- `LexicalEnv`
- `anonymous`
- callback / closure / listener / observer / timer
- 箭头函数
- “捕获 this”
- `setOnClickCallback`
- `on(` / `addListener(` / `register`

---

## 2. 专题核心判断

在闭包 / 回调场景里，callback 往往只是**最后一跳保活边**，更关键的是继续验证：

1. **谁在外部持有该 callback / closure / listener**
2. **是谁让它跨过了原本应该结束的生命周期**
3. **是否存在更上游的 holder / registry / singleton / global 容器 / controller / native node**
4. **是否存在 release / dispose / unregister / off / clear 路径缺失**

只有当无法找到更上游解释，且源码证据已足够强时，才可以谨慎把闭包/回调本身收敛为最终归因。

---

## 3. 统一上探清单

若分析过程中发现闭包、回调、listener、lexical env 等信号，必须至少继续完成以下检查中的一项以上，才能结束：

1. **外部持有者检查**
   - 谁保存了该 callback / closure
   - 保存位置在哪里

2. **生命周期断点检查**
   - 哪个对象本该释放但未释放
   - 哪个 `aboutToDisappear` / `dispose` / `cleanup` / `off` / `unregister` 没有触发

3. **更上游容器检查**
   - 是否由 registry / singleton / global map / controller / native node 持有

若三项都未完成，说明仍停留在现象层，不应结束分析。

---

## 4. 输出要求

- 你不需要在最终输出里单独写“这是闭包专题命中”。
- 你应把本专题视角转化成：
  - 一个更有说服力的最终归因
  - 若干关键证据

例如，优先输出：

- “外部 controller / registry 未释放，导致其保存的 callback 对应闭包持续存活。”

而不是停在：

- “箭头函数捕获了 this，导致泄漏。”

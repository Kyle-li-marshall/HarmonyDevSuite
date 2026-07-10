# 行为效果目录

> **领域**:行为效果 | **何时加载**:涉及组件交互行为(滚动、焦点、手势、布局、渲染、动画、状态)时

本目录描述"写了什么代码 → 会产生什么真机效果"的因果关系。与 `component-catalog/`(属性事实库)不同,这里关注的是**组件间交互产生的行为现象**。

## 文件导航

| 行为场景 | 读取文件 | 核心痛点 |
|---|---|---|
| 嵌套滚动 | `nested-scroll.md` | Scroll/List 嵌套导致滚动卡死 |
| 键盘与焦点 | `keyboard.md` | 焦点乱跳、键盘异常弹出、软键盘避让遮挡 |
| 手势(冲突/组合/类型) | `gestures.md` | 蒙层穿透、手势被吞、Sequence/Parallel 选错、参数写错 |
| 溢出(文本/布局) | `overflow.md` | 长文本不省略、圆角失效、子组件超出父容器 |
| 渲染错乱与状态丢失 | `rendering-stale.md` | 列表数据错位、if/else 状态丢失、LazyForEach 不刷新 |
| 动画(属性/转场) | `animation-property.md` | animateTo/animation 混用、TransitionEffect 无效 |
| 动画(模态/共享元素) | `animation-modal.md` | bindSheet 弹出无动画、geometryTransition 跳闪 |
| 状态变更不刷新 + 监听循环 | `state-refresh-stale.md` | 改了数据不刷新、@Monitor 无限循环 |
| 组件嵌套约束 | `component-nesting.md` | List/Tabs/Grid 子组件类型不匹配 |
| 安全区避让 | `safe-area.md` | 状态栏/导航栏遮挡、沉浸式配置 |
| 弹窗层级 | `dialog-layering.md` | 多弹窗叠加混乱、focusable 收键盘 |
| 图片加载 | `image-loading.md` | 白屏、变形、撑爆布局、SVG 不着色 |
| 输入法交互 | `input-interaction.md` | 回车键文案、输入过滤、字符超限 |
| 响应式布局 | `responsive-layout.md` | GridRow 断点不触发、span 不自适应 |
| 导航返回 | `navigation-back.md` | NavPathStack 返回栈混乱、返回键不触发 |

> 列表性能和资源泄漏已归入 `references/stability-performance.md`,V1/V2 混用桥接已归入 `references/state-management.md`。

## 使用规则

1. **写涉及滚动的嵌套组合前**,Read `nested-scroll.md` 确认配置
2. **写含输入框的页面前**,Read `keyboard.md` 确认焦点和避让策略
3. **写浮层/遮罩/手势前**,Read `gestures.md` 确认穿透/拦截/组合/参数
4. **写圆角卡片/长文本前**,Read `overflow.md` 确认 clip 和 textOverflow
5. **写容器子组件前**,Read `component-nesting.md` 确认子组件类型约束
6. **写沉浸式/全屏页面前**,Read `safe-area.md` 确认 expandSafeArea 配置
7. **写列表增删改前**,Read `rendering-stale.md` 确认 key 策略
8. **写动画前**,Read `animation-property.md` 或 `animation-modal.md` 确认选型
9. **遇到改了数据不刷新**,Read `state-refresh-stale.md` 按决策树排查
10. **写多弹窗/搜索联想弹窗前**,Read `dialog-layering.md` 确认 focusable 配置
11. **写 Image 前**,Read `image-loading.md` 确认 objectFit/alt/renderMode
12. 每个文件的结构是:**机制(来源) → 推断现象(逻辑推导) → 正确写法 → 决策树**
13. "推断现象"是从机制逻辑推导出的因果,不是实测数据,但推导链条完整可追溯

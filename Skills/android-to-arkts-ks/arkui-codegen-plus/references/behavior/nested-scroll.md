# 嵌套滚动

> **领域**:行为效果 | **何时加载**:写 Scroll/List/Swiper 等可滚动容器的嵌套组合时,或遇到嵌套滚动卡死问题时

## 场景

Scroll 内放 List、List 内嵌 List、Scroll 内嵌 Swiper 等可滚动容器嵌套组合。常见于详情页(Scroll 包裹内容区 + 评论 List)、商品页(Scroll 包裹 Banner Swiper + 商品 List)等。

---

## 机制(来源:官方 API + scenario-development/gesture-control.md)

### 1. nestedScroll 默认值为 SELF_ONLY

List、Scroll、Swiper 都有 `.nestedScroll(value: NestedScrollOptions)` 属性。未调用此方法时,滚动组件不参与嵌套协调;调用后**默认值为 `{scrollForward: NestedScrollMode.SELF_ONLY, scrollBackward: NestedScrollMode.SELF_ONLY}`**——即只自身滚动,不与父组件联动。

### 2. NestedScrollOptions 结构

```typescript
.nestedScroll({
  scrollForward: NestedScrollMode,   // 正向滑动(向下/向右)时的行为
  scrollBackward: NestedScrollMode   // 反向滑动(向上/向左)时的行为
})
```

NestedScrollMode 控制滚动手势在父子容器之间的流转优先级。

### 3. edgeEffect 默认值因组件而异

各滚动组件 `.edgeEffect()` 默认值不同：**List 默认 `EdgeEffect.Spring`**，**Scroll 默认 `EdgeEffect.None`**。Spring 效果在到边界时产生弹簧回弹动画,这个动画会**消费掉剩余的滚动手势**,阻止手势向父容器传递。因此嵌套场景中内层若为 List(默认 Spring),需特别关注。

---

## 推断现象(从机制逻辑推导)

### 不配置 nestedScroll 时的真机表现

```
Scroll() {                    // 外层
  List() { ... }              // 内层,未设 nestedScroll(默认 SELF_ONLY)
}
```

**推导链:**
1. nestedScroll 默认 SELF_ONLY → 内层 List 只自身滚动,不与父容器联动
2. 用户向下滑动 → 手势给内层 List,List 正常滚动
3. 内层 List 滚到底部 → List 无法再滚动,但因 SELF_ONLY 不上交手势给父容器
4. 外层 Scroll 收不到滚动手势 → 不滚动
5. **真机现象:内层到底后滑动无响应,表现为"卡死"**

反向同理:外层 Scroll 已滚到顶部,用户向下滑想让内层 List 滚动,但手势可能被内层 List 的 Spring 回弹吞掉。

### edgeEffect(Spring) 加剧卡死

```
Scroll() {
  List() { ... }              // 默认 edgeEffect: Spring
    // 未设 nestedScroll
}
```

**推导链:**
1. 内层 List 到边界 → Spring 回弹动画触发
2. Spring 动画消费手势 → 父容器更难接管
3. **真机现象:不仅卡死,还有弹簧回弹抖动,体验更差**

---

## 正确写法

### 场景一:Scroll 包裹 List(详情页 + 评论列表)

内层 List 需要把到边界后的手势交给外层 Scroll:

```typescript
Scroll() {
  Column() {
    // 详情内容...
    List() { ... }
      .nestedScroll({
        scrollForward: NestedScrollMode.PARENT_FIRST,   // 向下滑先让父滚
        scrollBackward: NestedScrollMode.SELF_FIRST      // 向上滑先让自己滚
      })
      .edgeEffect(EdgeEffect.None)   // 嵌套场景关闭弹簧效果,避免吞手势
  }
}
```

**效果:**
- 向下滑:外层 Scroll 先滚,滚不动了再给内层 List → 整体平滑
- 向上滑:内层 List 先滚,滚到顶了再给外层 → 评论滚完才滚详情

### 场景二:List 内嵌 List(同向嵌套)

同向嵌套是**最容易出问题**的组合,建议优先考虑替代方案:

```typescript
// ❌ 同向嵌套 List,容易卡死
List() {
  ListItem() {
    List() { ... }   // 内层 List 同向
  }
}

// ✅ 替代方案:用 ListItemGroup.header 替代内层 List
List() {
  ListItemGroup({ header: this.headerBuilder }) {
    ListItem() { ... }
  }
}
```

如果必须嵌套:

```typescript
List() {
  ListItem() {
    List() { ... }
      .nestedScroll({
        scrollForward: NestedScrollMode.SELF_FIRST,
        scrollBackward: NestedScrollMode.SELF_FIRST
      })
      .edgeEffect(EdgeEffect.None)
  }
}
```

### 场景三:Swiper 嵌套在 Scroll 内

Swiper 有自己的 `.nestedScroll(SwiperNestedScrollMode)` 属性:

```typescript
Scroll() {
  Swiper() { ... }
    .nestedScroll(SwiperNestedScrollMode.SELF_FIRST)  // Swiper 先消费,到边界交给父
}
```

---

## 决策树

```
是否有可滚动容器嵌套?
├─ 否 → 无需配置 nestedScroll
└─ 是 → 内外层方向是否相同?
    ├─ 不同向(如 Scroll 纵向 + Swiper 横向) → 配置 nestedScroll,通常不冲突
    ├─ 同向(如 Scroll + List 都纵向)
    │   ├─ 能否用 ListItemGroup.header 替代内层? → 是:优先替代
    │   └─ 必须嵌套 → 配置 nestedScroll + edgeEffect(None)
    └─ 内层是三方可滚动组件(Flutter/XComponent) → 无法用 nestedScroll,需用手势拦截(shouldBuiltInRecognizerParallelWith + onGestureRecognizerJudgeBegin),见 scenario-development/gesture-control.md SCENE-10
```

---

## 速查清单

| 检查项 | 默认值 | 嵌套时建议值 | 不改的后果 |
|---|---|---|---|
| 内层 `.nestedScroll()` | 未设置 | `{scrollForward: PARENT_FIRST, scrollBackward: SELF_FIRST}` | 滚动卡死 |
| 内层 `.edgeEffect()` | List: Spring / Scroll: None | `EdgeEffect.None` | List 的弹簧吞手势,加剧卡死 |
| 外层 `.edgeEffect()` | Scroll: None | 保持 None 或 Spring | 外层到边界回弹(可接受) |
| 内层 `.cachedCount()` (List) | 0 | 5-10 | 快速滚动白屏(非嵌套问题但常同时出现) |

> 属性签名和完整参数表见 `references/component-catalog/layout.md` 的 List/Scroll 段。

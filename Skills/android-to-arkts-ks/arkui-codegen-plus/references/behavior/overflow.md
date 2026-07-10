# 溢出(文本/布局)

> **领域**:行为效果 | **何时加载**:写 Text 长文本溢出/容器裁剪/圆角失效/Stack 撑爆/margin 负值重叠时,或遇到内容溢出容器边界、省略号不显示、圆角"失效"问题

---

## 一、文本溢出(maxLines + textOverflow)

### 场景

商品标题、消息内容、用户昵称等长文本需要限制行数并显示省略号。常见于列表项标题、卡片描述、标签文本等。

---

### 机制(来源:官方 API + basic.md Text 行为要点)

#### 1. textOverflow 默认 None

`.textOverflow({ overflow: TextOverflow })` 默认值为 `None`——文本超出区域不做任何处理,直接溢出容器边界。

#### 2. maxLines 默认 Infinity

`.maxLines(number)` 默认值为 `Infinity`——不限制行数,文本会一直换行直到全部显示,可能撑爆容器高度。

#### 3. maxLines 与 textOverflow 必须配合

- 只设 `maxLines` 不设 `textOverflow` → 超出行数直接截断,**无省略号**
- 只设 `textOverflow` 不设 `maxLines` → 不限制行数,永远不会触发溢出 → **无效**
- 两者配合 → 超出行数时显示省略号

#### 4. TextOverflow 枚举

| 值 | 效果 |
|---|---|
| `None` | 不处理(默认) |
| `Clip` | 直接截断,无省略号 |
| `Ellipsis` | 截断并显示省略号 `...` |
| `Marquee` | 跑马灯滚动显示 |

#### 5. EllipsisMode 省略位置(API 11+)

| 值 | 省略号位置 |
|---|---|
| `HEAD` | 开头 `...正文` |
| `CENTER` | 中间 `正...文` |
| `TAIL` | 结尾 `正文...`(默认) |

---

### 推断现象(从机制逻辑推导)

#### 现象一:长文本撑爆容器高度

```typescript
Text(this.longText)   // 未设 maxLines
  .width(200)
```

**推导链:**
1. maxLines 默认 Infinity → 不限制行数
2. 长文本不断换行 → 撑满 200 宽度后继续换行
3. Text 高度随内容增长 → 撑爆父容器
4. **真机现象:文本区域异常高大,破坏布局**

#### 现象二:只设 textOverflow 不设 maxLines,无省略号

```typescript
Text(this.longText)
  .textOverflow({ overflow: TextOverflow.Ellipsis })   // 只设了这个
  .width(200)
```

**推导链:**
1. maxLines 默认 Infinity → 文本全部显示,不超行
2. 不超行 → textOverflow 永远不触发
3. **真机现象:长文本全部显示,无省略号,撑爆容器**

#### 现象三:只设 maxLines 不设 textOverflow,直接截断无省略号

```typescript
Text(this.longText)
  .maxLines(1)    // 只设了这个
  .width(200)
```

**推导链:**
1. maxLines(1) → 只显示 1 行
2. textOverflow 默认 None → 超出部分直接截断
3. **真机现象:文本截断但无省略号,用户不知道后面还有内容**

#### 现象四:省略号出现在错误位置

```typescript
Text(this.longText)
  .maxLines(1)
  .textOverflow({ overflow: TextOverflow.Ellipsis })
  .ellipsisMode(EllipsisMode.HEAD)   // 开头省略
```

**推导链:**
1. EllipsisMode.HEAD → 省略号在开头
2. **真机现象:`...智能手机Pro`,开头被省略**(可能不符合预期,通常需要 TAIL)

---

### 正确写法

#### 场景一:单行标题省略

```typescript
Text(this.title)
  .maxLines(1)
  .textOverflow({ overflow: TextOverflow.Ellipsis })
  .width(200)
```

**效果:** 超出 200 宽度时显示 `标题超长...`。

#### 场景二:多行描述省略

```typescript
Text(this.description)
  .maxLines(2)
  .textOverflow({ overflow: TextOverflow.Ellipsis })
  .width('100%')
```

**效果:** 最多 2 行,超出行数显示 `...`。

#### 场景三:跑马灯(滚动显示)

```typescript
Text(this.longText)
  .maxLines(1)
  .textOverflow({ overflow: TextOverflow.Marquee })
  .width(200)
```

**效果:** 文本从右向左滚动显示。

#### 场景四:固定行数 + 行高控制

```typescript
Text(this.content)
  .maxLines(3)
  .textOverflow({ overflow: TextOverflow.Ellipsis })
  .lineHeight(24)          // 控制行高
  .width('100%')
```

---

### 文本溢出决策树

```
文本可能超出容器吗?
│
├─ 不超出 → 无需配置
└─ 可能超出
    ├─ 需要省略号 → maxLines(n) + textOverflow({ overflow: Ellipsis })
    │   ├─ 结尾省略(默认) → ellipsisMode(TAIL) 或不设
    │   ├─ 开头省略 → ellipsisMode(HEAD)
    │   └─ 中间省略 → ellipsisMode(CENTER)
    ├─ 直接截断无省略号 → maxLines(n) + textOverflow({ overflow: Clip })
    ├─ 滚动显示 → maxLines(1) + textOverflow({ overflow: Marquee })
    └─ ⚠️ maxLines 和 textOverflow 必须同时设,单独设无效
```

---

### 文本溢出速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `.maxLines()` | Infinity | 按设计稿设 1/2/3 | 文本撑爆容器高度 |
| `.textOverflow()` | None | 配合 maxLines 用 Ellipsis | 截断无省略号或溢出 |
| `.ellipsisMode()` | TAIL | 按需选 HEAD/CENTER/TAIL | 省略号位置不对 |
| maxLines + textOverflow | — | **必须同时设** | 单独设一个无效 |

---

## 二、布局溢出(clip / borderRadius / Stack / margin)

### 场景

子组件尺寸超过父容器、圆角容器内子组件溢出圆角区域、Stack 层叠内容超出、margin 负值导致组件重叠。常见于卡片圆角内容溢出、头像超出容器边界、长文本撑破布局等。

---

### 机制(来源:官方 API + layout.md 行为要点)

#### 1. 默认不裁剪

ArkUI 容器默认**不裁剪**超出边界的子组件。子组件超出父容器尺寸时,溢出部分仍然可见(除非父容器设了 `.clip(true)`)。

#### 2. clip 属性

```typescript
.clip(value: boolean)   // true = 裁剪超出部分, false = 不裁剪(默认)
```

容器设 `.clip(true)` 后,子组件超出容器边界的内容被裁剪,不可见。

#### 3. borderRadius 与 clip 的关系

`.borderRadius(12)` 只画圆角边框,但**不裁剪子内容**。如果子组件是直角/图片,直角部分会超出圆角边界 → 视觉上圆角"失效"。

必须配合 `.clip(true)` 才能裁剪子内容到圆角范围内。

#### 4. Stack 尺寸跟随最大子组件

Stack 的尺寸由最大的子组件决定。如果某个子组件很大,Stack 会被撑大,可能超出预期布局。

#### 5. margin 负值

margin 设为负值时,组件向反方向偏移,导致与相邻组件**重叠**。这不是 bug 而是机制,但容易被忽略导致视觉混乱。

---

### 推断现象(从机制逻辑推导)

#### 现象一:圆角卡片内图片直角溢出

```
Column() {
  Image('banner').width('100%').height(200)   // 直角图片
}
.borderRadius(12)   // 只画了圆角,未 clip
```

**推导链:**
1. Column 设了 borderRadius(12) → 四个圆角边框画出
2. 未设 clip(true) → 默认不裁剪子内容
3. Image 是直角的,在 Column 的圆角区域,图片的直角部分超出圆角边界
4. **真机现象:卡片四个角看到图片的直角,圆角"失效"**

#### 现象二:子组件超出父容器,溢出部分可见

```
Column() {
  Text('标题')
  Row() {
    Text('内容内容内容内容内容内容内容内容内容内容内容')   // 长文本
  }
  .width('100%')
}
.width(300)
```

**推导链:**
1. Column 宽 300,Row 宽 100% = 300
2. Text 内容过长,超出 Row 的 300 宽度
3. Row 未设 clip → 超出部分仍可见
4. **真机现象:长文本溢出到 Column 边界外,覆盖相邻组件**

#### 现象三:Stack 被大子组件撑爆

```
Stack() {
  Text('标题')
  Image('大图').width(500).height(500)   // 远超预期
}
// Stack 未设尺寸
```

**推导链:**
1. Stack 未设尺寸 → 尺寸跟随最大子组件
2. Image 500×500 → Stack 变成 500×500
3. Stack 撑破父容器布局
4. **真机现象:整个布局被大图撑变形**

#### 现象四:margin 负值导致重叠

```
Row() {
  Image('头像').width(40).margin({ right: -20 })   // 负 margin
  Text('名字')
}
```

**推导链:**
1. Image margin right: -20 → 右边距为负 → 向右偏移 20vp
2. Text 紧跟 Image,但 Image 向右侵占了 20vp
3. **真机现象:Text 与 Image 重叠 20vp**(可能是预期效果,也可能不是)

---

### 正确写法

#### 场景一:圆角卡片裁剪子内容

```typescript
Column() {
  Image('banner').width('100%').height(200)
}
.borderRadius(12)
.clip(true)          // 关键:裁剪子内容到圆角范围内
```

**效果:** 图片四角被裁剪成圆角,与卡片圆角一致。

#### 场景二:防止子组件溢出

```typescript
Column() {
  Text('标题')
  Row() {
    Text('长文本...')
      .maxLines(1)                              // 限制行数
      .textOverflow({ overflow: TextOverflow.Ellipsis })  // 溢出省略
      .layoutWeight(1)                          // 占满剩余空间
  }
  .width('100%')
  .clip(true)     // 兜底:即使内容超出也不可见
}
.width(300)
.clip(true)       // 容器级裁剪兜底
```

#### 场景三:Stack 固定尺寸不被撑爆

```typescript
Stack() {
  Text('标题')
  Image('大图')
    .width('100%').height('100%')    // 跟随 Stack 尺寸,不撑大
    .objectFit(ImageFit.Cover)       // 等比填充裁剪
}
.width(300).height(200)              // Stack 显式固定尺寸
.clip(true)
```

#### 场景四:margin 负值(如头像叠加,预期效果)

```typescript
Row() {
  Image('头像1').width(40).margin({ right: -20 }).zIndex(1)
  Image('头像2').width(40).margin({ right: -20 }).zIndex(2)
  Text('+3')
}
.clip(true)    // 防止负 margin 导致整体溢出
```

---

### 布局溢出决策树

```
子组件是否可能超出父容器?
│
├─ 是 → 父容器加 .clip(true)
│   ├─ 有圆角 → .borderRadius(n) + .clip(true) 必须配合
│   ├─ 长文本 → 子组件加 .maxLines() + .textOverflow() + .layoutWeight(1)
│   └─ 大图/大组件 → 子组件设固定尺寸或 width('100%') + objectFit(Cover)
│
├─ Stack 尺寸异常 → Stack 显式设 .width().height(),子组件用 '100%' 跟随
│
├─ margin 负值重叠
│   ├─ 预期效果(叠加头像) → 加 .zIndex 控制层级 + .clip(true) 兜底
│   └─ 非预期 → 改用正值或 padding
│
└─ 内容溢出覆盖相邻组件 → 父容器 .clip(true) 或子组件 .maxLines + .textOverflow
```

---

### 布局溢出速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `.clip(true)` | false | 圆角容器、可能溢出的容器都应设 | 子内容溢出,圆角失效 |
| `.borderRadius()` + `.clip()` | 只画边框 | 必须配合 clip(true) | 圆角区域露出子组件直角 |
| Stack 尺寸 | 跟随最大子组件 | 显式设 width/height | 被大子组件撑爆布局 |
| Text `.maxLines()` | Infinity | 限制行数 + textOverflow | 长文本溢出容器 |
| margin 负值 | — | 预期重叠才用,加 zIndex | 非预期重叠覆盖 |

> 各容器属性表见 `component-catalog/layout.md`。

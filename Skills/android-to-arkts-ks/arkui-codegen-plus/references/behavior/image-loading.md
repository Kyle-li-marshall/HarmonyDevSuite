# 图片加载

> **领域**:行为效果 | **何时加载**:写 Image 组件遇到图片白屏、变形、撑爆布局、SVG 不着色时

## 场景

网络图片加载期间白屏、图片 objectFit 选错导致变形/裁剪、SVG 图标无法着色、大图撑爆容器、加载失败无占位图。常见于商品图、头像、Banner、列表缩略图等。

---

## 机制(来源:官方 API + media-image-scenario-development.md + basic.md Image 行为要点)

### 1. objectFit 填充方式

| 值 | 效果 | 典型场景 |
|---|---|---|
| `Cover` (默认) | 等比缩放填满容器,可能裁剪 | 商品主图、头像、Banner |
| `Contain` | 等比缩放完整显示,可能留白 | 详情图、长图 |
| `Fill` | 拉伸填满,可能变形 | 背景图(不推荐) |
| `ScaleDown` | 等比缩小(不放大) | 缩略图 |
| `None` | 不缩放,原始尺寸 | 需精确控制尺寸时 |
| `Auto` | 自适应 | 系统决定 |

### 2. 无宽高时尺寸跟随图源

Image 不设 width/height 时,按图片**原始尺寸**渲染。大图(如 4000×3000)会撑爆布局。

### 3. renderMode 渲染模式

| 值 | 效果 |
|---|---|
| `Original` (默认) | 原色渲染 |
| `Template` | 模板模式(可着色),配合 `.fillColor()` 给 SVG 着色 |

### 4. alt 占位图

`.alt(value)` 设置图片加载期间(或加载失败)的占位图。

### 5. 加载事件

| 事件 | 说明 |
|---|---|
| `.onComplete` | 加载成功,返回实际宽高 |
| `.onError` | 加载失败 |
| `.onFinish` | 动图播放完成(API 11+) |

### 6. syncLoad 同步加载

`.syncLoad(true)` 同步加载图片(阻塞 UI),默认 false(异步加载)。

---

## 推断现象(从机制逻辑推导)

### 现象一:网络图加载期间白屏

```typescript
Image('https://example.com/product.jpg')
  .width(200).height(200)
```

**推导链:**
1. 网络图片异步加载 → 加载完成前 Image 区域为空白
2. 未设 alt → 无占位图
3. **真机现象:图片位置白屏,加载完成后突然出现(无过渡)**

### 现象二:图片变形(Fill)

```typescript
Image($r('app.media.photo'))
  .width(200).height(100)   // 宽高比与原图不同
  .objectFit(ImageFit.Fill)  // 拉伸填满
```

**推导链:**
1. Fill → 拉伸填满容器,不保持宽高比
2. 原图宽高比与容器不同 → 图片被拉伸变形
3. **真机现象:图片变形(拉长/压扁)**

### 现象三:大图撑爆布局

```typescript
Image($r('app.media.large_photo'))
  // 未设 width/height
```

**推导链:**
1. 未设宽高 → 尺寸跟随图源
2. 大图原始尺寸 4000×3000 → Image 渲染为 4000×3000
3. 撑破父容器布局
4. **真机现象:整个布局被大图撑变形**

### 现象四:SVG 图标不着色

```typescript
Image($r('app.media.icon_home'))
  .fillColor('#FF2D73FF')   // 想给 SVG 着色
  // 未设 renderMode
```

**推导链:**
1. renderMode 默认 Original → 原色渲染
2. fillColor 只在 Template 模式下生效
3. **真机现象:SVG 图标保持原色,fillColor 无效**

### 现象五:加载失败无反馈

```typescript
Image('https://example.com/broken-url.jpg')
  .width(200).height(200)
  // 未设 alt, 未设 onError
```

**推导链:**
1. URL 无效 → 加载失败
2. 未设 alt → 无占位图
3. 未设 onError → 无失败回调
4. **真机现象:图片区域空白,用户不知道加载失败**

---

## 正确写法

### 场景一:网络图 + 占位图 + 错误处理

```typescript
Image(this.productImageUrl)
  .width(200).height(200)
  .objectFit(ImageFit.Cover)
  .alt($r('app.media.placeholder'))     // ✅ 加载中/失败占位图
  .onError((e) => {
    console.error(`图片加载失败: ${e.message}`)
  })
  .onComplete((result) => {
    // 可获取实际宽高用于布局计算
  })
```

### 场景二:商品主图(Cover,不变形)

```typescript
Image($r('app.media.product'))
  .width('100%').height(200)
  .objectFit(ImageFit.Cover)    // ✅ 等比填充,可能裁剪但不变形
  .borderRadius(8)
```

### 场景三:详情长图(Contain,完整显示)

```typescript
Image($r('app.media.detail'))
  .width('100%')
  .objectFit(ImageFit.Contain)   // ✅ 等比缩小完整显示,可能留白
```

### 场景四:SVG 图标着色

```typescript
Image($r('app.media.icon_home'))
  .width(24).height(24)
  .renderMode(ImageRenderMode.Template)   // ✅ 模板模式
  .fillColor('#FF2D73FF')                 // ✅ 着色生效
```

### 场景五:头像(固定尺寸 + Cover)

```typescript
Image(this.avatarUrl)
  .width(48).height(48)
  .objectFit(ImageFit.Cover)
  .borderRadius(24)          // 圆形头像
  .alt($r('app.media.default_avatar'))
```

### 场景六:列表缩略图(ScaleDown)

```typescript
Image($r('app.media.thumb'))
  .width(80).height(80)
  .objectFit(ImageFit.ScaleDown)   // ✅ 缩小不放大,保持清晰度
```

---

## 决策树

```
图片用途是什么?
│
├─ 商品主图/Banner/头像 → Cover(等比填充,裁剪不变形)
├─ 详情长图/完整展示 → Contain(等比完整,可能留白)
├─ 缩略图 → ScaleDown(缩小不放大)
├─ 背景图 → Fill(拉伸填满,可能变形)
│
├─ 网络图 → 必须设 .alt(占位图) + .onError(失败处理)
├─ SVG 图标着色 → .renderMode(Template) + .fillColor(color)
│
├─ 图片撑爆布局?
│   └─ 必须设 .width().height(),不设则跟随图源原始尺寸
│
└─ 加载失败白屏?
    └─ 设 .alt(占位图) + .onError(回调)
```

---

## 速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `.objectFit()` | Cover | 按用途选 | 变形(Fill)或裁剪不当 |
| `.width()` / `.height()` | 跟随图源 | 必须显式设 | 大图撑爆布局 |
| `.alt()` | null | 网络图必须设 | 加载中/失败白屏 |
| `.renderMode()` | Original | SVG 着色设 Template | fillColor 无效 |
| `.fillColor()` | — | 仅 Template 模式生效 | 原色渲染 |
| `.onError()` | — | 网络图建议设 | 加载失败无反馈 |
| `.syncLoad()` | false | 大图不要设 true | 阻塞 UI 卡顿 |

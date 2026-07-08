# 键盘(焦点行为 / 软键盘避让)

> **领域**:行为效果 | **何时加载**:写含 TextInput/TextArea/Search 等输入组件的页面,或遇到焦点乱跳、键盘异常弹出、软键盘遮挡输入框、页面布局变形问题时

---

## 一、焦点行为(defaultFocus / enableKeyboardOnFocus / requestFocus / Tab)

### 场景

页面包含一个或多个 TextInput/TextArea/Search 输入框时,需要控制:页面进入时哪个输入框获焦、是否自动弹出软键盘、Tab 键焦点跳转顺序、验证码场景的焦点流转等。

---

### 机制(来源:官方 API + scenario-development/focus-event.md)

#### 1. enableKeyboardOnFocus 默认 true

TextInput/TextArea 的 `.enableKeyboardOnFocus()` 默认值为 `true`。这意味着**任何 TextInput 获得焦点时,软键盘自动弹出**。

#### 2. defaultFocus 声明默认焦点

在目标组件上设置 `.defaultFocus(true)`,声明该组件为**所在焦点容器**(页面、弹窗、模态等)的默认焦点组件。容器加载或激活时,系统自动将焦点赋予该组件。

如果页面有多个可获焦组件且**都不设 defaultFocus**:API 11 及之前,系统选层级页面上首个可获焦的非容器组件;API 11 之后,系统选层级页面的根容器。

#### 3. focusControl.requestFocus 主动控制

`this.getUIContext().getFocusControllers().requestFocus(key: string)` 可在运行时按组件 `.id()` 主动迁移焦点。与 `defaultFocus`(被动声明)不同,`requestFocus` 是按业务逻辑**运行时主动调用**。

`clearFocus()` 清除当前页面所有焦点并收起软键盘。

#### 4. Tab 键焦点导航

系统默认支持 Tab 键(或方向键)在可获焦组件间导航,顺序依赖**组件声明顺序**(DOM 顺序)。可通过 `.nextFocus({forward/backward})` 显式指定 Tab 的下一个/上一个焦点目标。

#### 5. focusOnTouch 触摸获焦

`.focusOnTouch(true)` 让组件在**被触摸时自动获焦**。默认情况下部分组件不响应触摸获焦,需要显式开启。

---

### 推断现象(从机制逻辑推导)

#### 现象一:页面刚进入就弹出键盘

```
页面有 3 个 TextInput,都不设 defaultFocus
```

**推导链:**
1. 3 个 TextInput 都不设 defaultFocus → 系统自动选择默认焦点
2. API 11 及之前:选层级页面上首个可获焦的非容器组件(通常是第一个 TextInput)
3. API 11 之后:选层级页面的根容器
4. 第一个 TextInput 获焦 → enableKeyboardOnFocus 默认 true → 软键盘弹出
5. **真机现象:页面刚进入,软键盘自动弹出,可能遮挡页面内容**

#### 现象二:Tab 焦点乱跳

```
页面布局:TextInput A → Button → TextInput B,都不设 nextFocus
```

**推导链:**
1. 焦点在 A → 用户按 Tab → 系统按声明顺序找下一个可获焦组件 → Button
2. 焦点在 Button → 用户按 Tab → 找下一个 → TextInput B
3. 但如果布局用了 Stack/Flex 等,**声明顺序可能与视觉顺序不一致**
4. **真机现象:Tab 跳转顺序与视觉布局不一致,焦点"乱跳"**

#### 现象三:弹窗内输入框不获焦

```
@CustomDialog 弹窗内有 TextInput,不设 defaultFocus
```

**推导链:**
1. 弹窗是一个新的焦点容器
2. 弹窗内 TextInput 不设 defaultFocus → 系统可能选弹窗内第一个可获焦组件,也可能不自动获焦
3. **真机现象:弹窗打开后输入框不自动获焦,用户需手动点击才能输入**

---

### 正确写法

#### 场景一:表单页(指定初始焦点 + Tab 顺序)

```typescript
@Entry
@ComponentV2
struct FormPage {
  build() {
    Column() {
      TextInput({ placeholder: '姓名' })
        .defaultFocus(true)                          // 页面初始焦点
        .enableKeyboardOnFocus(true)                 // 获焦弹键盘(默认值,显式声明更清晰)
        .id('inputName')
        .nextFocus({ forward: 'inputPhone' })        // Tab 下一个 → 电话

      TextInput({ placeholder: '电话' })
        .id('inputPhone')
        .nextFocus({ forward: 'inputSubmit', backward: 'inputName' })  // Tab 下一个 → 提交

      Button('提交')
        .id('inputSubmit')
        .nextFocus({ backward: 'inputPhone' })
    }
  }
}
```

**效果:**
- 页面进入 → 姓名 TextInput 获焦 → 键盘弹出
- Tab → 电话 → 提交,顺序与视觉一致

#### 场景二:详情页(不希望自动弹键盘)

```typescript
@Entry
@ComponentV2
struct DetailPage {
  build() {
    Column() {
      Text('商品详情')
      // 评论输入框在页面底部,不希望页面进入就弹键盘
      TextInput({ placeholder: '写评论...' })
        .enableKeyboardOnFocus(false)    // 获焦不弹键盘,等用户点击
        .focusOnTouch(true)              // 用户触摸时才获焦弹键盘
    }
  }
}
```

**效果:**
- 页面进入 → 不弹键盘
- 用户点击输入框 → 获焦 + 弹键盘

#### 场景三:验证码连续输入(主动控制焦点)

```typescript
@Entry
@ComponentV2
struct OtpInput {
  @Local codes: string[] = ['', '', '', '']

  build() {
    Row() {
      Repeat(this.codes)
        .each((item: string, index: number) => {
          TextInput({ text: item })
            .maxLength(1)
            .id(index.toString())
            .onChange((value: string) => {
              this.codes[index] = value
              if (value.length === 1 && index < 3) {
                // 输入完成,主动跳到下一个
                this.getUIContext().getFocusController()
                  .requestFocus((index + 1).toString())
              }
            })
        })
    }
    .onAppear(() => {
      // 页面加载,聚焦第一个
      this.getUIContext().getFocusController().requestFocus('0')
    })
  }
}
```

**效果:**
- 页面加载 → 第一个框自动获焦
- 每输一个字符 → 自动跳到下一个框

#### 场景四:弹窗内输入框自动获焦

```typescript
@CustomDialog
export struct CommentDialog {
  build() {
    TextInput({ placeholder: '写评论' })
      .defaultFocus(true)    // 弹窗打开后自动获焦
  }
}
```

---

### 焦点行为决策树

```
页面有输入框吗?
├─ 否 → 无需配置焦点
└─ 是 → 页面进入时希望键盘弹出吗?
    ├─ 是 → 在目标 TextInput 上设 .defaultFocus(true)
    │        (enableKeyboardOnFocus 默认 true 会自动弹键盘)
    └─ 否 → 在 TextInput 上设 .enableKeyboardOnFocus(false) + .focusOnTouch(true)
            (等用户点击才弹键盘)

需要 Tab 键按特定顺序跳转吗?
├─ 否 → 系统按声明顺序导航(确保声明顺序与视觉顺序一致即可)
└─ 是 → 用 .nextFocus({forward, backward}) 显式指定

需要运行时按业务逻辑跳焦吗? (如验证码、OTP)
├─ 是 → 用 getUIContext().getFocusController().requestFocus(id)
│        组件必须先设 .id('xxx')
└─ 否 → 用 defaultFocus 被动声明即可
```

---

### 焦点行为速查清单

| 检查项 | 默认值 | 常见场景建议值 | 不改的后果 |
|---|---|---|---|
| `.defaultFocus(true)` | false | 表单首个输入框、弹窗内输入框 | 系统自动选第一个可获焦组件,可能不是期望的 |
| `.enableKeyboardOnFocus()` | true | 详情页底部评论框设 false | 页面进入自动弹键盘,遮挡内容 |
| `.focusOnTouch()` | 组件而异 | 需要点击获焦的组件设 true | 用户需多次点击才能获焦 |
| `.id('xxx')` | 无 | 需 requestFocus 主动跳焦时必设 | requestFocus 找不到目标 |
| `.nextFocus({forward})` | 无 | Tab 顺序与声明顺序不一致时设 | Tab 焦点乱跳 |

> TextInput/TextArea 完整属性表见 `references/component-catalog/basic.md`。
> 焦点场景完整示例见 scenario-development/focus-event.md(非本 skill 内置,仅作机制参考)。

---

## 二、软键盘避让(KeyboardAvoidMode / OFFSET / RESIZE)

### 场景

页面底部有 TextInput/TextArea/Search 等输入框,用户点击后软键盘弹起,如果不做避让处理,键盘会遮挡输入框,用户看不到自己输入的内容。常见于聊天页、评论框、表单底部提交区等。

---

### 机制(来源:官方 API + enums.md)

#### 1. KeyboardAvoidMode 枚举

| 值 | 效果 | 适用场景 |
|---|---|---|
| `OFFSET` | 整个页面上移,键盘推着内容往上走 | 聊天页、评论框(输入框在底部) |
| `RESIZE` | 页面可视区域缩小,布局重新排列 | 表单页(输入框分布在不同位置) |
| `RESIZE_ONLY` | 仅缩小可视区域高度,不重新布局 | 内容区固定、只需避免遮挡 |

#### 2. 默认行为

系统默认启用 `KeyboardAvoidMode.OFFSET`——键盘弹起时整个页面上移。但以下情况默认避让会失效:
- 输入框在 ScrollView/List 等可滚动容器内 → 页面上移后输入框可能仍被遮挡
- 使用了 `expandSafeArea` 扩展到安全区 → 避让逻辑可能被干扰
- 页面布局用了绝对定位/Stack 叠加 → 上移后布局错乱

#### 3. setKeyboardAvoidMode API

```typescript
// 在 UIAbility 的 onWindowStageCreate 中设置
windowStage.getUIContext().setKeyboardAvoidMode(KeyboardAvoidMode.OFFSET)
```

#### 4. SafeAreaType.KEYBOARD

`.expandSafeArea([SafeAreaType.KEYBOARD])` 可让内容区扩展到键盘区域,配合自定义避让逻辑使用。

---

### 推断现象(从机制逻辑推导)

#### 现象一:键盘遮挡底部输入框(默认 OFFSET 失效)

```
Scroll() {
  Column() {
    // 大量内容...
    TextInput({ placeholder: '评论' })   // 在 Scroll 内底部
  }
}
```

**推导链:**
1. 默认 OFFSET 模式 → 页面上移
2. 但输入框在 Scroll 内,页面上移后 Scroll 的可视区域不变
3. Scroll 内容未滚动到输入框位置 → 输入框仍被键盘遮挡
4. **真机现象:键盘弹出后看不到输入框,需要手动滑动才能看到**

#### 现象二:RESIZE 模式导致布局变形

```
Column() {
  Image('banner').height(200)    // 固定高度
  TextInput({ placeholder: '输入' })
}
// 设了 KeyboardAvoidMode.RESIZE
```

**推导链:**
1. RESIZE 模式 → 页面可视高度缩小(减去键盘高度)
2. Column 总高度减小 → Image 仍 200vp 固定,TextInput 被挤压
3. **真机现象:Banner 图片不变但输入框被挤变形或溢出**

#### 现象三:expandSafeArea(KEYBOARD) 导致不避让

```
Column() {
  TextInput({ placeholder: '底部输入' })
}
.expandSafeArea([SafeAreaType.KEYBOARD])   // 扩展到键盘区
```

**推导链:**
1. expandSafeArea(KEYBOARD) → 内容区扩展到键盘区域
2. 系统认为内容区已包含键盘区 → 不再自动上移
3. **真机现象:键盘弹出后输入框被键盘完全覆盖,无避让**

---

### 正确写法

#### 场景一:聊天页(输入框固定在底部)

```typescript
@Entry
@ComponentV2
struct ChatPage {
  build() {
    Column() {
      // 消息列表,占据剩余空间
      List() { /* ... */ }
        .layoutWeight(1)

      // 底部输入栏,固定高度
      Row() {
        TextInput({ placeholder: '发消息' })
          .layoutWeight(1)
        Button('发送')
      }
      .height(56)
    }
    // 默认 OFFSET 模式即可,页面上移会把底部输入栏推到键盘上方
  }
}
```

**效果:** 键盘弹出 → 页面上移 → 底部输入栏被推到键盘正上方,用户可见。

#### 场景二:表单页(输入框在 Scroll 内)

```typescript
@Entry
@ComponentV2
struct FormPage {
  scroller: Scroller = new Scroller()

  build() {
    // 用 Scroll 包裹,键盘弹起时手动滚动到输入框
    Scroll(this.scroller) {
      Column() {
        TextInput({ placeholder: '姓名' }).id('input1')
        TextInput({ placeholder: '电话' }).id('input2')
        TextInput({ placeholder: '地址' }).id('input3')
      }
    }
    // 监听输入框获焦,滚动到可见位置
    // 在 onFocus 回调中调用 scroller.scrollIntoView 或手动计算偏移
  }
}
```

或改用 `RESIZE` 模式让可视区域缩小,Scroll 自动调整:

```typescript
// UIAbility 中
windowStage.getUIContext().setKeyboardAvoidMode(KeyboardAvoidMode.RESIZE)
```

#### 场景三:不需要避让(全屏编辑模式)

```typescript
// 如弹窗内编辑,弹窗本身在键盘上方
windowStage.getUIContext().setKeyboardAvoidMode(KeyboardAvoidMode.RESIZE_ONLY)
```

#### 场景四:自定义避让(精细控制)

```typescript
@Local keyboardHeight: number = 0

build() {
  Column() {
    // 内容区
    List() { /* ... */ }.layoutWeight(1)
    // 底部输入,手动加 keyboardHeight 偏移
    TextInput({ placeholder: '输入' })
      .margin({ bottom: this.keyboardHeight })
  }
  .expandSafeArea([SafeAreaType.KEYBOARD])  // 关闭系统避让
  // 监听键盘高度变化,手动设置 margin
}
```

---

### 软键盘避让决策树

```
输入框在页面什么位置?
│
├─ 固定在底部(聊天/评论框)
│   ├─ 不在 Scroll 内 → 默认 OFFSET 即可
│   └─ 在 Scroll 内 → 改 RESIZE,或 onFocus 时手动 scrollIntoView
│
├─ 分布在页面各处(表单)
│   └─ 用 RESIZE 模式,可视区缩小后 Scroll 自动调整
│
├─ 弹窗内输入框
│   └─ 弹窗通常在键盘上方,用 RESIZE_ONLY 或关闭避让
│
└─ 需要自定义避让逻辑
    └─ expandSafeArea([KEYBOARD]) 关闭系统避让 + 监听键盘高度 + 手动 margin
```

---

### 软键盘避让速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `KeyboardAvoidMode` | OFFSET | 聊天页用 OFFSET,表单页用 RESIZE | 输入框被键盘遮挡 |
| 输入框在 Scroll 内 | — | onFocus 手动滚动或用 RESIZE | 默认 OFFSET 对 Scroll 内无效,输入框被遮挡 |
| `expandSafeArea([KEYBOARD])` | 不扩展 | 需自定义避让时才扩展 | 扩展后系统不再自动避让,输入框被覆盖 |

> KeyboardAvoidMode / SafeAreaType 枚举值查 `component-catalog/enums.md`。

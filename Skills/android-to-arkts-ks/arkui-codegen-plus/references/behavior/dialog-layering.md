# 弹窗层级

> **领域**:行为效果 | **何时加载**:写多弹窗叠加、弹窗内弹窗、或弹窗遮罩/焦点异常时

## 场景

页面上同时存在多个弹窗(AlertDialog + 自定义弹窗 + Toast)、弹窗内再弹弹窗、搜索联想弹窗不收键盘等。常见于表单确认+提示、搜索联想+操作菜单叠加等。

---

## 机制(来源:dialog-menu-scenario-development.md)

### 1. 弹窗类型对比

| 弹窗类型 | 层级 | 焦点行为 | 适用场景 |
|---|---|---|---|
| AlertDialog | 系统级(高) | 模态,夺取焦点 | 删除确认、错误提示 |
| ActionSheet | 系统级(高) | 模态,夺取焦点 | 分享渠道、操作选择 |
| @CustomDialog | 可配置 | 可配 focusable | 自定义内容弹窗 |
| bindSheet | 半模态 | 模态 | 底部面板 |
| bindContentCover | 全屏模态 | 模态 | 全屏覆盖 |
| Toast/Snackbar | 顶层(不夺焦点) | 不影响焦点 | 轻量提示 |
| bindMenu/bindContextMenu | 菜单级 | 不夺焦点 | 操作菜单 |

### 2. focusable 配置

@CustomDialog 的 `focusable` 属性控制弹窗是否获取焦点:
- `focusable: true`(默认)→ 弹窗夺取焦点,键盘收起,弹窗内组件可获焦
- `focusable: false` → 弹窗不夺焦点,键盘不收起 → **搜索联想弹窗必须设 false**

### 3. isModal / autoCancel / maskRect

| 属性 | 默认值 | 效果 |
|---|---|---|
| `isModal` | true | 模态:点击遮罩外区域不关闭,遮罩下方不可交互 |
| `autoCancel` | true | 点击遮罩区域是否自动关闭 |
| `maskRect` | 全屏 | 自定义遮罩区域(可做局部遮罩) |

### 4. 多弹窗层级管理(levelOrder)

多弹窗叠加时,默认按弹出顺序层叠(后弹在上)。可用 `levelOrder` 控制弹窗间覆盖顺序。

---

## 推断现象(从机制逻辑推导)

### 现象一:搜索联想弹窗弹出后键盘收起

```typescript
// 搜索框 + 联想词弹窗
TextInput({ text: this.query })
  .onChange((v) => {
    this.showSuggestion = true   // 显示联想弹窗
  })

// @CustomDialog 联想弹窗
@CustomDialog
struct SuggestionDialog {
  // 未设 focusable
}
```

**推导链:**
1. 用户在 TextInput 中输入 → onChange 触发 → 显示联想弹窗
2. @CustomDialog 默认 focusable: true → 弹窗夺取焦点
3. TextInput 失焦 → 软键盘收起
4. **真机现象:输入第一个字后键盘收起,无法继续输入**

### 现象二:弹窗内再弹弹窗,层级混乱

```typescript
// 弹窗 A 内的按钮触发弹窗 B
@CustomDialog
struct DialogA {
  build() {
    Button('确认').onClick(() => {
      // 弹出 DialogB
      this.controllerB.open()
    })
  }
}
```

**推导链:**
1. DialogA 是模态 → 夺取焦点
2. DialogA 内按钮点击 → 弹出 DialogB
3. DialogB 默认模态 → 又夺取焦点
4. 两个模态弹窗叠加 → 层级和焦点可能冲突
5. **真机现象:弹窗 B 可能被弹窗 A 遮挡,或焦点异常**

### 现象三:非模态弹窗遮罩穿透

```typescript
@CustomDialog
struct GuideDialog {
  // 未设 isModal(默认 true)
}
// 设了 isModal: false
```

**推导链:**
1. isModal: false → 非模态 → 遮罩下方可交互
2. 用户点击弹窗外区域 → 弹窗不关闭 + 下方组件响应点击
3. **真机现象:弹窗未关闭,下方组件被点击触发(可能非预期)**

---

## 正确写法

### 场景一:搜索联想弹窗(focusable: false)

```typescript
@CustomDialog
struct SuggestionDialog {
  build() {
    Column() {
      Repeat(this.suggestions)
        .each((ri) => {
          Text(ri.item).onClick(() => {
            this.query = ri.item
            this.controller.close()
          })
        })
        .key((item) => item)
    }
  }
}

// 使用时
let dialogController = new CustomDialogController({
  builder: SuggestionDialog({ /* ... */ }),
  focusable: false,          // ✅ 不夺焦点,键盘不收起
  autoCancel: false,         // 不自动关闭(联想词需选择)
  maskColor: 'rgba(0,0,0,0)' // 透明遮罩
})
```

### 场景二:弹窗内弹弹窗(管理层级)

```typescript
// 弹窗 A 关闭后再弹 B,避免叠加
Button('确认').onClick(() => {
  this.controllerA.close()           // 先关 A
  setTimeout(() => {
    this.controllerB.open()          // 再弹 B
  }, 100)
})
```

或用 bindSheet/bindContentCover 替代嵌套弹窗。

### 场景三:模态确认弹窗(标准用法)

```typescript
this.getUIContext().showAlertDialog({
  title: '删除确认',
  message: '确定删除?',
  primaryButton: { value: '取消', action: () => {} },
  secondaryButton: { value: '确定', action: () => { /* 删除 */ } }
})
```

### 场景四:轻量提示(不夺焦点)

```typescript
// Toast - 不影响当前焦点和键盘
this.getUIContext().getPromptAction().showToast({
  message: '保存成功',
  duration: 2000
})
```

---

## 决策树

```
弹窗是否需要夺取焦点?
│
├─ 需要夺焦点(确认弹窗、操作菜单)
│   └─ @CustomDialog focusable: true(默认)或 AlertDialog
│
├─ 不需要夺焦点(搜索联想、输入辅助)
│   └─ @CustomDialog focusable: false + 透明遮罩
│
├─ 需要模态(遮罩下方不可交互)?
│   ├─ 是 → isModal: true(默认)
│   └─ 否(新手引导)→ isModal: false
│
├─ 多弹窗叠加
│   ├─ 能避免 → 先关旧弹窗再弹新弹窗
│   └─ 必须叠加 → 用 levelOrder 控制层级
│
└─ 轻量提示(不夺焦点、不模态)
    └─ Toast / Snackbar
```

---

## 速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `focusable` | true | 搜索联想设 false | 键盘收起,无法继续输入 |
| `isModal` | true | 新手引导设 false | 遮罩下方不可交互 |
| `autoCancel` | true | 需强制操作设 false | 点遮罩自动关闭 |
| 多弹窗叠加 | 按弹出顺序 | 先关旧再弹新 | 层级/焦点混乱 |
| Toast | 不夺焦点 | 轻量提示用 Toast | 用 AlertDialog 过重 |

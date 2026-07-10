# 输入法交互

> **领域**:行为效果 | **何时加载**:写 TextInput/TextArea/Search 的输入相关属性,或遇到回车键文案不对、输入过滤不生效、字符超限截断异常时

## 场景

表单输入时需要控制回车键文案("下一步"/"完成"/"搜索")、限制输入内容(只允许数字)、限制最大字符数。常见于注册表单、搜索框、密码输入、验证码等。

---

## 机制(来源:官方 API + basic.md TextInput 属性表)

### 1. enterKeyType 回车键类型

| 值 | 回车键文案 | 典型场景 |
|---|---|---|
| `Go` | 前往 | URL 输入 |
| `Search` | 搜索 | 搜索框 |
| `Send` | 发送 | 聊天消息 |
| `Next` | 下一步 | 表单下一项 |
| `Done` | 完成(默认) | 最后一项 |

### 2. type 输入类型

| 值 | 键盘类型 | 典型场景 |
|---|---|---|
| `Normal`(默认) | 全键盘 | 普通文本 |
| `Password` | 密码键盘(掩码) | 密码 |
| `Number` | 数字键盘 | 数字输入 |
| `PhoneNumber` | 电话键盘 | 手机号 |
| `Email` | 邮箱键盘(含@) | 邮箱 |

### 3. inputFilter 正则过滤

`.inputFilter(value: ResourceStr)` 设置正则表达式,只允许匹配的字符输入。不匹配的字符被拦截。

### 4. maxLength 最大字符数

`.maxLength(number)` 限制最大字符数,默认 Infinity(不限制)。超出部分被截断。

### 5. onSubmit 回车回调

`.onSubmit((enterKey: EnterKeyType) => void)` 用户按回车键时触发,回调参数为当前回车键类型。

### 6. onChange 文本变化回调

`.onChange((value: string) => void)` 文本内容变化时触发,value 为当前完整文本。

---

## 推断现象(从机制逻辑推导)

### 现象一:回车键显示"完成"而非"下一步"

```typescript
TextInput({ placeholder: '姓名' })
// 未设 enterKeyType
```

**推导链:**
1. enterKeyType 默认 Done → 回车键显示"完成"
2. **真机现象:表单中间项回车键显示"完成",用户以为是最后一项**

### 现象二:密码输入不掩码

```typescript
TextInput({ placeholder: '密码' })
// 未设 type
```

**推导链:**
1. type 默认 Normal → 普通文本输入
2. 密码明文显示 → 安全风险
3. **真机现象:密码明文显示,不掩码**

### 现象三:inputFilter 不生效

```typescript
TextInput({ placeholder: '手机号' })
  .inputFilter('[0-9]')   // ❌ 正则只匹配单个数字
```

**推导链:**
1. `[0-9]` 匹配单个数字字符 → 每输入一个数字都匹配 → 应该生效
2. 但如果正则写错(如 `[0-9]` 漏了 `*` 或 `+`)→ 可能行为异常
3. **真机现象:可能正常(单个字符匹配),但多字符正则需注意**

### 现象四:maxLength 超限截断无提示

```typescript
TextInput({ placeholder: '备注' })
  .maxLength(50)
  // 未设 showCounter
```

**推导链:**
1. maxLength: 50 → 超过 50 字符被截断
2. 未设 showCounter → 用户不知道还有多少字符额度
3. **真机现象:输入到 50 字符后无法继续输入,但无字数提示**

---

## 正确写法

### 场景一:多字段表单(回车键递进)

```typescript
Column() {
  TextInput({ placeholder: '姓名' })
    .enterKeyType(EnterKeyType.Next)      // ✅ "下一步"
    .onSubmit(() => { this.focusNext('phone') })

  TextInput({ placeholder: '电话' })
    .type(InputType.PhoneNumber)          // ✅ 电话键盘
    .enterKeyType(EnterKeyType.Next)
    .onSubmit(() => { this.focusNext('email') })

  TextInput({ placeholder: '邮箱' })
    .type(InputType.Email)                // ✅ 邮箱键盘
    .enterKeyType(EnterKeyType.Done)      // ✅ "完成"(最后一项)
    .onSubmit(() => { this.submitForm() })
}
```

### 场景二:密码输入

```typescript
TextInput({ placeholder: '密码' })
  .type(InputType.Password)              // ✅ 密码键盘掩码
  .maxLength(20)
```

### 场景三:手机号输入(只允许数字)

```typescript
TextInput({ placeholder: '手机号' })
  .type(InputType.PhoneNumber)
  .inputFilter('[0-9]')                  // ✅ 只允许数字
  .maxLength(11)                         // ✅ 手机号 11 位
```

### 场景四:带字数统计

```typescript
TextInput({ placeholder: '备注' })
  .maxLength(200)
  .showCounter(true)                     // ✅ 显示字数统计
```

### 场景五:搜索框

```typescript
Search({ placeholder: '搜索' })
  .enterKeyType(EnterKeyType.Search)     // ✅ 回车键"搜索"
  .onSubmit((value: string) => {
    this.doSearch(value)
  })
  .onChange((value: string) => {
    this.query = value
  })
```

---

## 决策树

```
输入框用途是什么?
│
├─ 搜索 → enterKeyType(Search) + type(Normal)
├─ 密码 → type(Password) + showPasswordIcon(true)
├─ 手机号 → type(PhoneNumber) + inputFilter('[0-9]') + maxLength(11)
├─ 邮箱 → type(Email)
├─ 纯数字 → type(Number) 或 inputFilter('[0-9]')
├─ 表单中间项 → enterKeyType(Next)
├─ 表单最后一项 → enterKeyType(Done)
└─ 需要字数限制 → maxLength(n) + showCounter(true)
```

---

## 速查清单

| 检查项 | 默认值 | 常见建议 | 不改的后果 |
|---|---|---|---|
| `.enterKeyType()` | Done | 表单中间项设 Next | 回车键文案不对 |
| `.type()` | Normal | 密码设 Password | 密码明文 |
| `.inputFilter()` | 无 | 限制输入内容 | 可输入任意字符 |
| `.maxLength()` | Infinity | 按业务限制 | 无限输入 |
| `.showCounter()` | false | 长文本设 true | 用户不知字数额度 |
| `.onSubmit()` | — | 回车逻辑 | 回车无反应 |

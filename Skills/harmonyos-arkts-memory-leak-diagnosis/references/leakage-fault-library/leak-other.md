---
title: leak-misc-native-and-json-patterns
summary: 多条**当前收录的**独立 Native/ArkTS 防泄漏对照（持续扩充）；JSON、malloc、OH_Drawing、重复 Init 等仅为示例条目。当用户代码中出现同类 API 或 Create/Init 无对称 Destroy/free 模式时使用；应举一反三检索**任意**成对资源 API。INDEX 根因名：`其他未分类泄漏`。
---

## Fix Generator 怎么用本文件

- 归因根因类型为「其他未分类」或 INDEX 其它类型均对不上时，按 `model_text` 中的 API/关键词对照下方 **1～5** 节改代码。
- **1** JSON 大解析；**2** `strstream`/流误用；**3** `malloc` 未 `free`；**4** `OH_Drawing_CreateFontCollection` 未 Destroy；**5** 重复 `Init` 未释放旧资源。
- 若能归入监听/定时器/napi_ref 等 → 优先读对应专文，勿堆进本文件 diff。

## 已收录参考示例

### 1. JSON 解析：优先系统 JSON 能力

**检索要点**：工程依赖 `json-bigint` 等三方库做 `JSON.parse` 等价逻辑时，评估是否可改用系统/官方推荐解析路径（按项目规范）。

**说明**：大对象或高频解析可能放大堆占用；具体 API 以当前 SDK 文档为准。

---

### 2. Native：`ostream`/流类型误用

**检索要点**：`#include <strstream>`、`std::ostream` 手搓 `str()`/`pcount` 等。

**问题代码**

```cpp
// 不当：strstream/错误流用法易导致资源未按预期释放（示例为问题形态示意）
#include <strstream>
std::string GetXXXThreadId() {
    std::ostream oss;
    oss << std::this_thread::get_id();
    return std::string(oss.str(), oss.pcount);
}
```

**修复方案**

```cpp
#include <sstream>
std::string GetXXXThreadId() {
    std::ostringstream oss;
    oss << std::this_thread::get_id();
    return oss.str();
}
```

---

### 3. `napi_get_value_string_utf8` + `malloc` 未 `free`

**检索要点**：`malloc`/`new[]` 承接 UTF-8 缓冲后，是否在**所有**分支 `free`/`delete[]`。

**问题代码**

```cpp
XXXTool::xxx() {
    // ...
    case napi_valuetype::napi_string: {
        size_t len = 0, copied_len = 0;
        status = napi_get_value_string_utf8(env, mem, nullptr, 0, &len);
        // ...
        char *buf = (char *)malloc(len + 1);
        status = napi_get_value_string_utf8(env, mem, buf, len + 1, &copied_len);
        ret->SetString(key, std::string(buf, copied_len));
        break;
    }
    // ...
}
```

**修复方案**

```cpp
XXXTool::TSObjectToExtJson() {
    // ...
    case napi_valuetype::napi_string: {
        size_t len = 0, copied_len = 0;
        status = napi_get_value_string_utf8(env, mem, nullptr, 0, &len);
        // ...
        std::string str(len, '\0');
        status = napi_get_value_string_utf8(env, mem, &str[0], len + 1, &copied_len);
        str.resize(copied_len);
        ret->SetString(key, str);
        break;
    }
    // ...
}
```

---

### 4. `OH_Drawing_CreateFontCollection` 未 `OH_Drawing_DestroyFontCollection`

**检索要点**：`OH_Drawing_CreateFontCollection` / `CreateSharedFontCollection` 与 `DestroyTypographyHandler` 成对出现时，是否漏掉 **FontCollection** 的 Destroy。

**问题代码**

```cpp
OH_Drawing_FontCollection* fontCollection = useShared ? OH_Drawing_CreateSharedFontCollection()
                                                       : OH_Drawing_CreateFontCollection();
OH_Drawing_TypographyCreate* handler = OH_Drawing_CreateTypographyHandler(xxx, fontCollection);
OH_Drawing_Typography* typography = OH_Drawing_CreateTypography(handler);
// ...
OH_Drawing_DestroyTypographyHandler(handler);
if (sharedTypography && sharedFontCollect) {
    *sharedTypography = typography;
} else {
    OH_Drawing_DestroyTypography(typography);
    // 泄漏点：仅 Destroy handler/typography，未 OH_Drawing_DestroyFontCollection(fontCollection)
}
```

**修复方案**：在非共享、由本函数创建 `fontCollection` 的路径上，与 `typography` 生命周期对齐调用 `OH_Drawing_DestroyFontCollection(fontCollection)`（具体顺序以 DrawingKit 文档为准）。

---

### 5. 可复用对象重复 `Init` 未释放旧资源

**检索要点**：同一成员指针在 `Init` 中被多次赋值，仅最后一次 `Destroy`。

**问题代码**

```cpp
class TextStyle {
public:
    void Init() {
        // 若重复 Init，须先释放旧 typographyStyle
        typographyStyle = OH_Drawing_CreateTypographyStyle();
    }
    void Destroy() {
        if (typographyStyle) {
            OH_Drawing_DestroyTypographyStyle(typographyStyle);
            typographyStyle = nullptr;
        }
    }
private:
    OH_Drawing_TypographyStyle* typographyStyle = nullptr;
};
```

**修复方案**

```cpp
void Init() {
    if (typographyStyle) {
        OH_Drawing_DestroyTypographyStyle(typographyStyle);
        typographyStyle = nullptr;
    }
    typographyStyle = OH_Drawing_CreateTypographyStyle();
}
```

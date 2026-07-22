---
title: leak-native-napi-circular-reference
summary: 以「JS 与 Native 通过 napi_ref、napi_wrap 等形成强引用环导致双方均无法回收」为抽象问题；文内 nativeData 示例为**当前收录样例**（持续扩充）。当用户排查 N-API、napi_wrap、napi_create_reference 与 OOM/对象不释放时使用；应举一反三检索**任意**跨边界双向强引用未断环的路径。INDEX 根因名：`循环引用（native / napi 层）`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方示例改代码（断环：弱引用、及时 delete ref、在 finalizer 中释放 native 等，以 `model_text` 为准）。
- 典型模式：native `napi_ref` 强引用 JS，JS 经 `napi_wrap` 指回 native → 在生命周期出口 delete ref / 提供 finalizer 断开一侧。
- 仅 `napi_wrap` 无 finalizer、无环 → [leak-native-napi-wrap-finalizer-missing.md](leak-native-napi-wrap-finalizer-missing.md)；仅 ref 未 delete → [leak-globalhandle-napi-reference-not-deleted.md](leak-globalhandle-napi-reference-not-deleted.md)。

## 已收录参考示例

### 现象/场景
- native 通过 `napi_ref` 强引用 JS 对象；同时 JS 对象通过 `napi_wrap` 反向引用 native 数据，形成循环引用。

### 代码示例
```cpp
// 模式说明：native 强引用 jsObj，同时 jsObj 经 wrap 指回 user，构成跨语言环（示意，非生产完整错误处理）
struct nativeData {
    napi_ref jsCallback; // 持有 JS 侧对象/函数的持久引用（示意字段名）
};

napi_value SetupLeak(napi_env env, napi_callback_info info) {
    napi_value jsObj;
    napi_create_object(env, &jsObj);
    nativeData* user = new nativeData();
    napi_create_reference(env, jsObj, 1, &user->jsCallback); // 强引用：环的一侧
    // JS 对象经 wrap 持有 native user 指针：环的另一侧
    napi_wrap(env, jsObj, user, nullptr, nullptr, nullptr);
    return jsObj; // 返回后若环不断开，则 JS 与 native 可互相拖住
}
```

### 内存图谱
```
JS Object (reachable)
  ↓
Native nativeData (reachable via wrap)
  ↓
napi_ref (strong reference)
  ↑
JS Object (circular!)
```

### 修复建议
```cpp
// 方法1：使用弱引用
napi_create_reference(env, jsObj, 0, &user->jsCallback); // 0=weak

// 方法2：主动断开循环
void CleanupUserData(napi_env env, nativeData* user) {
    napi_delete_reference(env, user->jsCallback);
    delete user;
}
```

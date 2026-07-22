---
title: leak-native-napi-wrap-finalizer-missing
summary: 以「JS 对象与 native 指针绑定但缺少 GC 时释放 native 的 finalizer，导致 JS 回收后 native 仍泄漏」为抽象问题；文内 napi_wrap+ImageData 为**当前收录样例**（持续扩充）。当用户提到 napi_wrap、native 内存、C++ 包装与 GC 后 RSS 不降时使用；应举一反三检索**任意**将非托管资源绑到 JS 却无对称释放的路径。INDEX 根因名：`napi_wrap finalizer 缺失`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方示例改代码。
- `napi_wrap(..., nullptr, nullptr, nullptr)` 绑非托管资源 → 补 finalizer 回调，在 GC 时 `delete`/释放 native。
- JS↔native 双向强引用成环 → [leak-native-napi-circular-reference.md](leak-native-napi-circular-reference.md)；`napi_create_reference` 未 delete → [leak-globalhandle-napi-reference-not-deleted.md](leak-globalhandle-napi-reference-not-deleted.md)。

## 已收录参考示例

### 现象/场景
- 原生侧分配了内存/资源，把指针通过 `napi_wrap` 绑到 JS 对象上，但没有设置 finalizer；JS 对象回收时原生资源不会释放。

### 代码示例（问题写法）
```cpp
// 模式说明：非托管资源挂到 JS 对象，但 finalizer 为空 → JS 回收时 native 不会自动释放
struct ImageData {
    uint8_t* pixels;
    size_t size;
};

napi_value LoadImage(napi_env env, napi_callback_info info) {
    ImageData* data = new ImageData();
    data->pixels = load_image_file(&data->size); // 分配原生内存（示意 API）
    napi_value result;
    napi_create_object(env, &result);
    // 危险：finalizer 为 nullptr，引擎不会在 GC 时替你 free/delete
    napi_wrap(env, result, data, nullptr, nullptr, nullptr);
    return result; // JS 侧无引用后，若无其它释放路径则 native 泄漏
}
```

### 修复建议（设置 finalizer）
```cpp
void ImageFinalizer(napi_env env, void* data, void* hint) {
    ImageData* img = static_cast<ImageData*>(data);
    free(img->pixels);
    delete img;
}

napi_wrap(env, result, data, ImageFinalizer, nullptr, nullptr);
```

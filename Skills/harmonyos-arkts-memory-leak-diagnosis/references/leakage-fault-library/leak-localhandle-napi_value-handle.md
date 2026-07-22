---
title: leak-localhandle-napi-value-handle
summary: 以「临时 napi_value 未纳入 handle scope 管理，或在循环/异步回调中批量创建导致滞留」为抽象问题；文内 AsyncWorkComplete、FFRT+PixelMap、循环 napi_create_* 等为**当前收录样例**（持续扩充）。当用户排查 N-API、循环内大量 napi_create_*、napi_create_async_work/ffrt 与 JS 堆不降时使用；应举一反三检索**任意**短生命周期句柄未限制作用域的路径。INDEX 根因名：`未使用 scope 或未与 scope 成对使用导致内存泄漏`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方**示例一～三**改代码。
- **示例一**：异步完成回调内创建临时 JS 值，未纳入 handle scope → 见下方示例一。
- **示例二**：线程池/FFRT 回调内创建图像等临时 native 句柄，作用域未收口 → 见下方示例二。
- **示例三**：循环内批量创建 napi 临时值，未分批 open/close scope → 见下方示例三。
- 持久 `napi_ref` 未 delete → [leak-globalhandle-napi-reference-not-deleted.md](leak-globalhandle-napi-reference-not-deleted.md)。

## 已收录参考示例

### 示例一：`AsyncWorkComplete` 内无 scope

**现象/场景**

异步完成回调中创建字符串等临时 `napi_value` 并 `napi_call_function`，若未打开 handle scope，临时句柄与关联 ArkTS 对象可能无法按预期释放，表现为任务完成后堆仍偏高。

**代码示例（问题写法）**

```cpp
#include <thread>
#include <chrono>
#include "napi/native_api.h"
#include "hilog/log.h"

struct AsyncData {
    napi_async_work asyncWork = nullptr;
    napi_deferred deferred = nullptr;
    napi_ref ArrayBufferRef;
    napi_ref CallbackRef;
    std::string data;
};

static void AsyncWorkExecute(napi_env env, void* data) {
    AsyncData* asyncData = static_cast<AsyncData*>(data);
    asyncData->data = "异步操作完成";
}

static void AsyncWorkComplete(napi_env env, napi_status status, void* data) {
    AsyncData* asyncData = static_cast<AsyncData*>(data);

    napi_value jsCallback;
    napi_get_reference_value(env, asyncData->CallbackRef, &jsCallback);

    napi_value undefined;
    napi_get_undefined(env, &undefined);

    napi_value callbackArgs[2];
    napi_create_string_utf8(env, asyncData->data.c_str(), NAPI_AUTO_LENGTH, &callbackArgs[0]);
    napi_get_null(env, &callbackArgs[1]);

    napi_value result;
    napi_call_function(env, undefined, jsCallback, 2, callbackArgs, &result);

    napi_delete_async_work(env, asyncData->asyncWork);
    napi_delete_reference(env, asyncData->CallbackRef);
    delete asyncData;
}

static napi_value StartAsyncWork(napi_env env, napi_callback_info info) {
    size_t argc = 2;
    napi_value args[2];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);

    napi_value promise = nullptr;
    napi_deferred deferred = nullptr;
    napi_create_promise(env, &deferred, &promise);

    napi_valuetype valuetype;
    napi_typeof(env, args[0], &valuetype);
    if (valuetype != napi_function) {
        napi_throw_type_error(env, nullptr, "参数必须是函数");
        return nullptr;
    }

    AsyncData* asyncData = new AsyncData();
    asyncData->deferred = deferred;
    napi_value resourceName = nullptr;
    napi_create_string_utf8(env, "AsyncCallback", NAPI_AUTO_LENGTH, &resourceName);

    napi_create_reference(env, args[0], 1, &asyncData->CallbackRef);
    napi_create_reference(env, args[1], 1, &asyncData->ArrayBufferRef);

    napi_create_async_work(env, nullptr, resourceName,
                          AsyncWorkExecute, AsyncWorkComplete,
                          asyncData, &asyncData->asyncWork);
    napi_queue_async_work(env, asyncData->asyncWork);

    OH_LOG_INFO(LOG_APP, "异步工作已启动");
    return nullptr;
}
```

**修复建议**

在 `AsyncWorkComplete` 内对「取 ref、组参、调 JS」整段包一层 handle scope，并在删除 work/ref 之前关闭 scope。

```cpp
static void AsyncWorkComplete(napi_env env, napi_status status, void* data) {
    AsyncData* asyncData = static_cast<AsyncData*>(data);

    napi_handle_scope scope = nullptr;
    napi_open_handle_scope(env, &scope);

    napi_value jsCallback;
    napi_get_reference_value(env, asyncData->CallbackRef, &jsCallback);

    napi_value undefined;
    napi_get_undefined(env, &undefined);

    napi_value callbackArgs[2];
    napi_create_string_utf8(env, asyncData->data.c_str(), NAPI_AUTO_LENGTH, &callbackArgs[0]);
    napi_get_null(env, &callbackArgs[1]);

    napi_value result;
    napi_call_function(env, undefined, jsCallback, 2, callbackArgs, &result);

    napi_close_handle_scope(env, scope);

    napi_delete_async_work(env, asyncData->asyncWork);
    napi_delete_reference(env, asyncData->CallbackRef);
    delete asyncData;
}
```

---

### 示例二：FFRT 异步任务中创建 PixelMap

**现象/场景**

在线程池/FFRT 队列中执行的函数里调用 `OH_PixelMap_CreatePixelMap` 等产生 `napi_value`，若环境要求临时句柄落在 scope 内，缺少 scope 可能导致 PixelMap 关联的 JS 侧资源与 native 释放节奏不一致，表现为任务密集时内存抬升。

**代码示例（问题写法）**

```cpp
napi_value GetImage(napi_env env, napi_callback_info info) {
    // 省略：创建 queue、包装 crPixelmap 等
    auto p = create_function_wrapper(crPixelmap, ffrt_function_kind_queue);
    ffrt_queue_submit(queue_handle, p, nullptr);
}

static napi_value crPixelmap(napi_env env, uint32_t color) {
    OhosPixelMapCreateOps createOps = {};
    createOps.width = 200;
    createOps.height = 200;
    createOps.pixelFormat = 3;
    const size_t pixelDataLength = 200 * 200 * 4;
    uint32_t* pixelData = (uint32_t*)malloc(pixelDataLength);
    for (int i = 0; i < 200 * 200; i++) {
        pixelData[i] = color;
    }
    napi_value pixelmap = nullptr;
    const auto code = OH_PixelMap_CreatePixelMap(env, createOps, pixelData, pixelDataLength, &pixelmap);
    if (code != IMAGE_RESULT_SUCCESS) {
        free(pixelData);
        OH_LOG_INFO(LOG_APP, "crPixelmap error");
        return nullptr;
    }
    free(pixelData);
    OH_LOG_INFO(LOG_APP, "crPixelmap done");
    return pixelmap;
}
```

**修复建议**

在创建并返回 `napi_value` 的路径上用 handle scope 包裹；**失败分支在 return 前也要 `napi_close_handle_scope`**。

```cpp
static napi_value crPixelmap(napi_env env, uint32_t color) {
    OhosPixelMapCreateOps createOps = {};
    createOps.width = 200;
    createOps.height = 200;
    createOps.pixelFormat = 3;
    const size_t pixelDataLength = 200 * 200 * 4;
    uint32_t* pixelData = (uint32_t*)malloc(pixelDataLength);
    for (int i = 0; i < 200 * 200; i++) {
        pixelData[i] = color;
    }

    napi_handle_scope scope = nullptr;
    napi_open_handle_scope(env, &scope);

    napi_value pixelmap = nullptr;
    const auto code = OH_PixelMap_CreatePixelMap(env, createOps, pixelData, pixelDataLength, &pixelmap);
    free(pixelData);

    if (code != IMAGE_RESULT_SUCCESS) {
        OH_LOG_INFO(LOG_APP, "crPixelmap error");
        napi_close_handle_scope(env, scope);
        return nullptr;
    }

    OH_LOG_INFO(LOG_APP, "crPixelmap done");
    napi_close_handle_scope(env, scope);
    return pixelmap;
}
```

（若返回值须在关闭 scope 之后仍有效，应按平台文档使用 **escapable handle scope** + `napi_escape_handle`，或在上层同步回调内创建并返回；线程池内路径更需对照 OHOS/N-API 说明，避免「先 close 再 return」在未 escape 时产生悬空句柄。长期持有用 `napi_create_reference` 等 escaping 策略，而非省略 close。）

---

### 示例三：循环内大量 `napi_create_*`

**现象/场景**

循环内每次迭代创建临时 NAPI 对象，若整段无 handle scope（或 scope 过宽），临时对象可能堆积到函数结束才释放，次数一大易 OOM。

**代码示例（问题写法）**

```cpp
napi_value ProcessData(napi_env env, napi_callback_info info) {
    for (int i = 0; i < 10000; i++) {
        napi_value num;
        napi_create_int32(env, i, &num);
    }
    // 临时对象可能直到函数结束才批量释放
    napi_value ret = nullptr;
    napi_get_undefined(env, &ret);
    return ret;
}
```

**修复建议 1（函数级 scope，适合中等次数）**

```cpp
napi_value ProcessData(napi_env env, napi_callback_info info) {
    napi_handle_scope scope = nullptr;
    napi_open_handle_scope(env, &scope);
    for (int i = 0; i < 10000; i++) {
        napi_value num;
        napi_create_int32(env, i, &num);
    }
    napi_close_handle_scope(env, scope);
    napi_value ret = nullptr;
    napi_get_undefined(env, &ret);
    return ret;
}
```

**修复建议 2（每轮或每批 scope，适合大对象/超大次数）**

```cpp
napi_value ProcessData(napi_env env, napi_callback_info info) {
    for (int i = 0; i < 10000; i++) {
        napi_handle_scope iterScope = nullptr;
        napi_open_handle_scope(env, &iterScope);
        // 本轮创建的大对象或复杂 napi_value
        napi_value num;
        napi_create_int32(env, i, &num);
        napi_close_handle_scope(env, iterScope);
    }
    napi_value ret = nullptr;
    napi_get_undefined(env, &ret);
    return ret;
}
```

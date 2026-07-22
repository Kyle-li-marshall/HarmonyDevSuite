---
title: leak-globalhandle-napi-reference-not-deleted
summary: 以「napi_create_reference 等持久引用未对称 napi_delete_reference，或 Native 对已传入 JS 闭包/回调建 ref 导致业务对象无法回收」为抽象问题；文内 C++ ref 释放、ArkTS 侧 WeakRef 包装等为**当前收录样例**（持续扩充）。当用户排查 N-API、异步 TaskComplete、nativeCall 多回调与对象无法回收时使用；应举一反三检索**任意** create_ref 无对称 delete 或跨层闭包被 ref 钉住的路径。INDEX 根因名：`napi_ref 引用未释放导致内存泄漏`（含跨层闭包被 Native ref 持有）。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方**示例一～四**改代码（示例一～三多为 C++；示例四为 ArkTS 侧配套）。
- **示例一**：持久 ref 创建后无对称 delete → 在生命周期/完成/错误路径成对释放（见下方示例一）。
- **示例二**：异步任务完成路径未释放回调 ref 与任务体 → 见下方示例二。
- **示例三**：全局/static ref 覆写前未释放旧句柄 → 见下方示例三。
- **示例四**：Native 对传入的多层 JS 回调建 ref，闭包链拖住业务/UI → 见下方示例四（ArkTS 弱引用与 C++ delete ref 常需同时处理）。
- 临时 `napi_value` 无 scope → [leak-localhandle-napi_value-handle.md](leak-localhandle-napi_value-handle.md)；`napi_wrap` 无 finalizer → [leak-native-napi-wrap-finalizer-missing.md](leak-native-napi-wrap-finalizer-missing.md)；JS↔native 双向环 → [leak-native-napi-circular-reference.md](leak-native-napi-circular-reference.md)。

## 已收录参考示例

### 示例一：`napi_create_reference` 未成对释放（global handle / 强引用）

**现象/场景**

- 使用 `napi_create_reference` 为 ArkTS/JS 对象创建强引用（`initial_refcount > 0`），但一直未删除，导致对象无法回收。

**代码示例（问题写法）**

```cpp
// 成对原则：create 与 delete 需在同一套生命周期策略下对称
static napi_value test(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value args[1];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);

    // 持久引用创建后未释放
    napi_ref ref;
    napi_create_reference(env, args[0], 1, &ref); // 泄漏点
    uint32_t num;
//    napi_reference_unref(env, ref, &num);
//    napi_create_reference(env, obj, 0, &ref); // 弱引用
//    napi_delete_reference(env, ref);
    return nullptr;
}
```

**修复示例（成对 delete）**

```cpp
// 做法一：与 create 对称 delete
static napi_value test(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value args[1];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);

    napi_ref ref;
    napi_create_reference(env, args[0], 1, &ref);
    uint32_t num;

   napi_delete_reference(env, ref);
    return nullptr;
}
```

**修复示例（弱引用）**

```cpp
// 做法二：弱引用（initial refcount 0，语义以引擎文档为准）
static napi_value test(napi_env env, napi_callback_info info) {
    size_t argc = 1;
    napi_value args[1];
    napi_get_cb_info(env, info, &argc, args, nullptr, nullptr);

    napi_ref ref;
    napi_create_reference(env, args[0], 0, &ref);
    return nullptr;
}
```

---

### 示例二：异步完成回调中未释放 `napi_ref` 及相关资源

**现象/场景**

- 提交异步任务后，在完成回调里忘记释放 task、回调引用、工作数据等，导致长期泄露。

**代码示例（问题写法）**

```cpp
struct AsyncWork {
    napi_ref jsCallback; // 回调函数引用
    void* taskData;      // 工作数据
};

void TaskComplete(napi_env env, napi_status status, void* data) {
    AsyncWork* task = static_cast<AsyncWork*>(data);
    // Complete 中未释放 task、jsCallback、taskData 等
}

napi_value StartAsyncWork(napi_env env, napi_callback_info info) {
    AsyncWork* task = new AsyncWork();
    napi_value callback;
    // 获取 JS 回调略
    napi_create_reference(env, callback, 1, &task->jsCallback);
    napi_queue_async_work(env, task); // 仅示意：未体现完整 async task 注册与释放路径
    // 缺少在 Complete 或取消路径上成套释放的机制
}
```

**修复示例（智能指针 + 成对释放）**

```cpp
void TaskComplete(napi_env env, napi_status status, void* data) {
    std::unique_ptr<AsyncWork> task(static_cast<AsyncWork*>(data));
    // 离开作用域时释放 AsyncWork 本体
    if (task->jsCallback) {
        napi_delete_reference(env, task->jsCallback);
    }
    free(task->taskData);
    // unique_ptr 析构时 delete 托管指针
}

napi_queue_async_work(env, task.release()); // 所有权交给运行时，Complete 中回收
```

---

### 示例三：全局 `napi_ref` 覆写导致旧引用未释放（幽灵引用）

**现象/场景**

- 多次调用同一 native 入口后，ArkTS 侧「旧」对象数量或内存仍只增不减；或日志显示已注册 Finalizer，但对象仍不释放。
- 全局 `g_ref` 始终指向「最后一次」创建的对象，此前通过 `napi_create_reference` 得到的句柄已丢失，无法再 delete。

**代码示例（问题写法）**

```cpp
static napi_value CreateReference(napi_env env, napi_callback_info info)
{
    napi_value obj = nullptr;
    napi_create_object(env, &obj);
    napi_value value = nullptr;
    napi_create_string_utf8(env, "create refrenece", NAPI_AUTO_LENGTH);
    // 设置对象属性
    napi_set_named_property(env, obj, "key", value);
    // 持久引用写入全局 g_ref，初始 refcount 为 1
    napi_status status = napi_create_reference(env, obj, 1, &g_ref);
    if (status != napi_ok) {
        napi_throw_error(env, nullptr, "napi_create_reference fail")
        return nullptr;
    }
    // 注册 Finalizer
    void *data = {};
    napi_add_finalizer(env, obj, data, Finalizer, nullptr, &g_ref);
    uint32_t result = 0;
    // 额外 ref，易使计数与预期不一致
    napi_reference_ref(env, g_ref, &result);
}
```

**修复示例（Finalizer 与 ref 传入方式）**

```cpp
static napi_value CreateReference(napi_env env, napi_callback_info info) {
    napi_value obj = nullptr;
    napi_create_object(env, &obj);

    napi_value value = nullptr;
    napi_create_string_utf8(env, "create refrenece", NAPI_AUTO_LENGTH, &value);
    napi_set_named_property(env, obj, "key", value);

    // 局部 ref，避免仅依赖全局覆写
    napi_ref ref = nullptr;
    napi_status status = napi_create_reference(env, obj, 1, &ref);
    if (status != napi_ok) {
        napi_throw_error(env, nullptr, "napi_create_reference fail");
        return nullptr;
    }

    // Finalizer：通过 hint 拿到 ref 再 delete
    auto Finalizer = [](napi_env env, void* data, void* hint) {
        napi_ref ref = static_cast<napi_ref>(hint);
        if (ref) {
            napi_delete_reference(env, ref);
            OH_LOG_INFO(LOG_APP, "xxx");
        }
    };

    // hint 传 ref；无需额外 ref 时不要 napi_reference_ref
    napi_add_finalizer(env, obj, nullptr, Finalizer, ref, nullptr);

    OH_LOG_INFO(LOG_APP, "create refrenece success");
    return obj;
}
```

**修复示例（全局单例：赋新前 delete 旧值）**

```cpp
// 全局仅保留一个 ref 时的典型写法
static napi_ref g_ref = nullptr;

static napi_value CreateReference(napi_env env, napi_callback_info info) {
    // 覆写前先释放旧全局 ref
    if (g_ref != nullptr) {
        napi_delete_reference(env, g_ref);
        g_ref = nullptr;
    }

    napi_value obj = nullptr;
    napi_create_object(env, &obj);

    napi_value value = nullptr;
    napi_create_string_utf8(env, "create refrenece", NAPI_AUTO_LENGTH, &value);
    napi_set_named_property(env, obj, "key", value);

    napi_status status = napi_create_reference(env, obj, 1, &g_ref);
    if (status != napi_ok) {
        napi_throw_error(env, nullptr, "napi_create_reference fail");
        return nullptr;
    }

    OH_LOG_INFO(LOG_APP, "create refrenece success, ref count: 1");
    return obj;
}

// 模块卸载等路径再清一次
static void ModuleCleanup(napi_env env) {
    if (g_ref != nullptr) {
        napi_delete_reference(env, g_ref);
        g_ref = nullptr;
    }
}
```

---

### 示例四：多 JS 闭包传入 Native，未弱引用（ArkTS 侧）

**现象 / 场景**

- Native 对传入的多个回调/闭包执行 `napi_create_reference` 后，这些闭包成为 GC root；闭包通过 LexicalEnv 强引用同一 `userCallback`，进而拖住整棵 UI 树。
- 与示例一～三同源：**持久 ref 未释放或不应强引用业务对象**；ArkTS 侧可用 `WeakRef` 降低闭包链对页面的钉住（仍须 Native 侧成对 `napi_delete_reference`）。

**代码示例（问题写法）**

```ts
  struct NativeBridge {
    static asyncOperation(input: Buffer, userCallback: UserCallback) {
      NativeUtils.nativeCall(input, 
        (result: Uint8Array) => {
          userCallback.onStep1(result);
        },
        (result: Uint8Array) => {
          userCallback.onStep2(error);
        },
        (result: Uint8Array) => {
          userCallback.onStep3(error);
        }
      );
    }
  }
```

**修复建议**

```ts
  struct NativeBridge {
    static asyncOperation(input: Buffer, userCallback: UserCallback) {
      // 关键：在传入NAPI前先用WeakRef包装
      const weakCallback = new WeakRef(userCallback);
      NativeUtils.nativeCall(input, 
        (result: Uint8Array) => {
          const cb = weakCallback.deref();
          if (cb) {
            cb.onStep1(result);
          }
        },
        (result: Uint8Array) => {
          const cb = weakCallback.deref();
          if (cb) {
            cb.onStep2(result);
          }
        },
        (result: Uint8Array) => {
          const cb = weakCallback.deref();
          if (cb) {
            cb.onStep3(error);
          }
        }
      );
    });
  }
```

---

### 改进建议（汇总）

- 每一条 `napi_create_reference` 在静态分析表上对应一行「delete 应在何处发生」；**错误 return、取消、Complete、进程退出**都要扫到。
- **全局 / static `napi_ref`**：赋值即问「旧值谁 delete」；无答案则按示例三处理。
- **跨层多回调**：ArkTS 侧 WeakRef（示例四）与 C++ 侧 delete ref（示例一、二）常需**同时**处理，勿只改一端。
- 与 **LocalHandle** 技能区分：本文件管**持久 ref** 的对称释放；临时 `napi_value` 用 handle scope，二者常在同一异步路径上**同时**需要。

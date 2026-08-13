# ArkTS func_main_0 内存分析经验文档

> 基于京东 event 模式 trace（nativehook_jd_20260709_183807_001）
> + ArkTS 运行时源码（~/workspace/code/openharmony/arkcompiler_ets_runtime + arkui_napi）
> 更新时间: 2026-07-10

---

## 一、func_main_0 的定义与角色

### 1.1 什么是 func_main_0

`func_main_0` 是 ArkTS 模块的**顶层代码函数**。每个 `.ts`/`.ets` 文件编译为 ABC 后，模块顶层代码（import、变量声明、类定义、常量初始化）被编译为一个名为 `func_main_0` 的函数。

### 1.2 func_main_0 在调用栈中的两种角色（trace 数据确认）

| 角色 | depth=0 帧 | 含义 | 是否 import |
|------|-----------|------|-------------|
| 正在执行 | `ExecuteModuleBufferSecure` / `Ldsendableexternalmodulevar` | 模块被 import，func_main_0 字节码正在运行 | ✅ |
| 上下文帧 | `ArkNativeFunctionCallBack` | 模块已加载，NAPI 回调调用 func_main_0 定义的函数，func_main_0 作为父帧出现 | ❌ |

**教训**：func_main_0 出现在调用栈中不等于模块正在被 import。需要看 depth=0 帧判断是 import 触发还是 NAPI 回调触发。

---

## 二、HandleDefineclasswithbuffer 与 ConstantPool

### 2.1 ConstantPool 大小公式（源码确认）

```
ConstantPool 大小 = 16 + 8 × (method_idx_size + 9)
                 = 88 + 8 × method_idx_size
```

**源码证据链**：
- `NewConstantPool(capacity)` (object_factory.cpp:3541) → `ConstantPool::ComputeSize(capacity)`
- `ConstantPool::ComputeSize(cacheSize)` (program_object.h:315) = `TaggedArray::ComputeSize(8, cacheSize + EXTEND_DATA_NUM + RESERVED_POOL_LENGTH)`
- `EXTEND_DATA_NUM = 7` (program_object.h:100)，`RESERVED_POOL_LENGTH = 2` (program_object.h:96)
- `TaggedArray::ComputeSize(elemSize, length)` (tagged_array.h:80) = `DATA_OFFSET + elemSize × length`
- `DATA_OFFSET = 16` (tagged_array.h:126-130)：`TaggedObjectSize(8) + Length(4) + ExtraLength(4) = 16`

### 2.2 ConstantPool 大小不由模块 ABC 文件决定，不由类复杂度决定

不同模块的 ConstantPool 大小不同（477-524 KB），因为 `method_idx_size` 来自各自 ABC 文件的索引头。简单类（LogUtil 3 个方法）和复杂类在同一模块中分配的 ConstantPool 大小相同。

> **注意**：`method_idx_size` 的实际含义未完全确认。mobile_config ABC 文件只有 130 KB，但推算 method_idx_size = 61,059，两者不匹配。可能来自合并 ABC 或索引格式，需进一步验证。

### 2.3 ConstantPool 是模块级，不是类级

`NewConstantPool(method_idx_size)` 创建的 TaggedArray 存储整个模块所有方法的索引。一个模块内每个 `export class` 都会触发 `HandleDefineclasswithbuffer → FindOrCreateUnsharedConstpool`，但 ConstantPool 的大小由模块级 method_idx_size 决定，不由单个类决定。

---

## 三、缓存机制

### 3.1 Sendable 模块缓存被禁用（源码确认）

`GetClassLiteralFromCache` (program_object.cpp:20-25) 的源码注释：

```cpp
// Do not use cache when sendable for get wrong obj from cache,
// shall be fix or refactor during shared object implements
```

ArkTS 团队已标注此问题需要修复。Sendable 模块每次访问都重新创建 ConstantPool，导致重复分配。

### 3.2 TaskPool Worker 不共享 ConstantPool 缓存（源码确认）

每次 `CreateRuntimeFunc` (ark_native_engine.cpp:2294) 创建全新 EcmaVM：

```cpp
EcmaVM* vm = JSNApi::CreateJSVM(option);     // 每次创建新 EcmaVM
JSNApi::SynchronizVMInfo(vm, hostVM);         // 只复制模块信息，不复制 unsharedConstpools_
```

- `unsharedConstpools_` 是 EcmaVM 成员（ecma_vm.cpp:1941），每个 VM 独立
- `SynchronizVMInfo` 只复制 bundle name / module name / pkg lists，不复制 ConstantPool 缓存
- 新 EcMaVM 的 `unsharedConstpools_` 为空，首次 `HandleDefineclasswithbuffer` 缓存未命中

### 3.3 两阶段分离（trace 数据确认）

`CreateRuntimeFunc`（VM 创建）和 `HandleDefineclasswithbuffer`（类定义）不在同一条调用链中：

| 指标 | 数值 |
|------|------|
| SynchronizVMInfo 调用链数 | 56 |
| HandleDefineclasswithbuffer 调用链数 | 272,464 |
| 两者同时出现的调用链 | 0 |

restrace 分别捕获两个阶段的调用链。

### 3.4 四种触发路径的缓存表现

| 路径 | 入口字节码 | 缓存情况 | 重复分配原因 |
|------|-----------|---------|------------|
| Sendable 模块加载 | `Ldsendableexternalmodulevar` | ❌ 禁用 | `GetClassLiteralFromCache` 对 sendable 禁用缓存 |
| 反序列化触发 | `napi_deserialize` | ❌ 未命中 | 新 EcMaVM 的 unsharedConstpools_ 为空 |
| 启动模块加载 | `ExecuteModuleBufferSecure` | ✅ 有效 | 首次加载后缓存，后续命中 |
| 正常模块访问 | `Ldexternalmodulevar` | ✅ 有效 | `EvaluateModuleIfNeeded` 检查已 EVALUATED |

---

## 四、释放率：必须用地址匹配（trace 数据确认）

### 4.1 callchain_id 过滤的陷阱

```
ARKTS_HEAP_Alloc_Event: callchain_id = 分配调用链（业务线程）
ARKTS_HEAP_Free_Event:  callchain_id = -1（GC 线程，不记录调用链）
```

按 `callchain_id` 查找 Free_Event 永远返回 0。**必须用地址匹配**：检查 alloc 事件的 `addr` 是否出现在 free 事件中。

### 4.2 实际释放率（地址匹配确认）

| 范围 | 分配 | 释放 | 释放率 |
|------|------|------|--------|
| func_main_0 全部 | 83.52 MB | 28.91 MB | 34.6% |
| func_main_0 ∩ DCB | 53.21 MB | 11.20 MB | 21.1% |
| ConstantPool（func_main_0 内） | 29.38 MB (59 次) | 3.48 MB (7 次) | 11.8% |

ConstantPool 释放率 11.8% 说明少量 EcMaVM 被正确销毁（cleanEnv 被调用），其 ConstantPool 被 GC 回收。剩余 88.2% 未释放。

---

## 五、func_main_0 内存分布（trace 数据确认）

### 5.1 总体

| 指标 | 数值 |
|------|------|
| 分配（peak 前） | 492,067 次, 83.52 MB |
| 释放（地址匹配） | 209,002 次, 28.91 MB (34.6%) |
| 实际未释放 | 54.60 MB (65.4%) |
| 占 ARKTS Heap 未释放 | 21.3% (54.60 / 256.57) |
| 涉及包 | 139 个 |
| entry 自身文件 | 0.13 MB (0.15%) |
| import 外部包 | 54.47 MB (99.85%) |

### 5.2 按字节码

| 字节码 | 占比 | 说明 |
|--------|------|------|
| HandleDefineclasswithbuffer | 63.7% | 类定义（含 ConstantPool） |
| HandleDefinemethod | 3.0% | 方法定义 |
| HandleCreateobjectwithbuffer | 2.9% | 对象创建 |
| HandleDefinefunc | 2.7% | 函数定义 |
| 其他 | 28.9% | 各种小操作 |

### 5.3 按大小

| 类别 | 占比 | 内容 |
|------|------|------|
| 大对象 (>=480KB) | 35.2% | ConstantPool |
| 中等 (1-100KB) | 14.3% | 方法函数、属性表 |
| 小对象 (<1KB) | 50.6% | 变量初始化、绑定、元数据 |

---

## 六、源码关键位置索引

| 文件 | 行号 | 函数 | 作用 |
|------|------|------|------|
| `native_api.cpp` | 3750 | `napi_create_runtime` | NAPI 入口，创建新 runtime |
| `ark_native_engine.cpp` | 2294 | `CreateRuntimeFunc` | 创建新 EcmaVM + 同步信息 |
| `ark_native_engine.cpp` | 2315 | `JSNApi::CreateJSVM` | 创建新 EcmaVM |
| `ark_native_engine.cpp` | 2320 | `JSNApi::SynchronizVMInfo` | 只复制模块信息，不复制缓存 |
| `ark_native_engine.cpp` | 2333 | `cleanEnv` | 清理回调（销毁 EcmaVM） |
| `ecma_vm.cpp` | 221 | `new EcmaVM` | 分配新 EcmaVM 对象 |
| `ecma_vm.cpp` | 1944 | `FindOrCreateUnsharedConstpool` | 常量池缓存查找/创建 |
| `ecma_vm.cpp` | 1941 | `unsharedConstpools_[]` | EcmaVM 级别缓存数组 |
| `jsnapi_expo.cpp` | 5113 | `SynchronizVMInfo` | 复制 bundle/module/pkg 信息 |
| `program_object.h` | 143 | `CreateUnSharedConstPoolBySharedConstpool` | ConstantPool 实际创建 |
| `program_object.h` | 315 | `ConstantPool::ComputeSize` | 大小计算（含 +9 额外槽位） |
| `program_object.cpp` | 20 | `GetClassLiteralFromCache` | 类字面量缓存（sendable 禁用） |
| `runtime_stubs-inl.h` | 1004 | `RuntimeCreateClassWithBuffer` | 类创建入口 |
| `object_factory.cpp` | 3541 | `NewConstantPool` | ConstantPool 分配 |
| `tagged_array.h` | 80 | `ComputeSize` | TaggedArray 大小计算 |
| `tagged_array.h` | 130 | `DATA_OFFSET = 16` | TaggedArray 头部大小 |
| `module_value_accessor.cpp` | 308 | `GetSendableModuleValueOuterInternal` | sendable 模块变量访问 |
| `module_value_accessor.cpp` | 536 | `EvaluateModuleIfNeeded` | 模块评估缓存检查 |
| `class_info_extractor.cpp` | 392 | `DefineClassFromExtractor` | 从提取器定义类 |

---

## 七、分析注意事项

1. **释放率必须用地址匹配**，不能用 callchain_id 过滤（Free 事件 callchain_id = -1）
2. **分配次数必须查数据库确认**，不能从归因报告"Top 调用链"取单条次数当作总数
3. **占比计算分子分母必须同一口径**（同时间窗口、同统计方法）
4. **func_main_0 在调用栈中不一定表示 import**，需要看 depth=0 帧判断
5. **ConstantPool 大小不由类复杂度决定**，由模块 ABC 文件的 method_idx_size 决定
6. **method_idx_size 的实际含义未完全确认**，不等于源码方法数，可能来自合并 ABC

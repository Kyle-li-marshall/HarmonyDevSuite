---
title: leak-member-not-released-hashset-and-nodehandle
summary: 以「生命周期结束或替换实例时，成员或登记容器仍强持有本应释放的子对象/句柄」为抽象问题；文内 HashSet/leakNumber、NodeHandle/ref、大对象延迟加载等分节为**当前收录样例**（持续扩充）。当用户提到集合只增不减、aboutToDisappear 只 destroy、NodeHandle 与 ref 不成对时使用；应举一反三检索**任意**登记簿与销毁路径不对称的成员持有。INDEX 根因名：`组件成员变量未释放导致 ArkTS 内存泄漏`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方**分节一～三**改代码。
- **分节一**：登记容器在销毁时只释放子对象、未从容器移除 → 见下方分节一。
- **分节二**：节点句柄与持久 ref 在替换/析构时未成对释放 → 见下方分节二。
- **分节三**：组件成员大对象在生命周期出口未释放 → 见下方分节三。
- ArkUI 自定义节点挂接/Controller 监听 → [leak-component-not-cleaned.md](leak-component-not-cleaned.md)。

## 已收录参考示例

### 分节一：集合容器未从容器移除导致对象长期被持有

**现象/场景**

- 业务用 `HashSet`/`Map`/数组等**登记**创建出的对象（例如「页级」用 `leakNumber` 追踪所有子卡片容器），但组件/页面销毁时只调用了实例上的 `destroy()`，**没有**走「从集合里删除引用」的路径，导致集合仍强引用这些对象，表现为**集合 size 只增不减**或**已销毁 UI 对应的对象无法被 GC**。根因是**引用仍挂在集合上**，不是 `HashSet` 这个字段本身「丢了」。

**代码示例（HashSet 登记未撤销）**

```ts
export class SilkxxxContainer {
    private leakNumber: HashSet<ISilkPageContainer> = new HashSet();

    createleakNumberContainer(config: Config) {
        let container = new TNCardContainer(xxx,xxx);
        this.leakNumber.add(container);
    }

    releaseCardContainer(container: ISilkPageContainer) {
        if (this.leakNumber.has(container)) {
            container.destroy();
            this.leakNumber.remove(container);
        }
    }
}

class xxContainer {
    aboutToAppear() {
        // ...
        this.xxxxContainer = this.page.createleakNumberContainer(config);
    }
    aboutToDisappear() {
        this.xxxxContainer?.destroy();
        // 未调用 releaseCardContainer：leakNumber 仍强引用该 container
    }
}
```

**修复示例**

```ts
class xxContainer {
    aboutToAppear() {
        // ...
        this.xxxxContainer = this.page.createleakNumberContainer(config);
    }
    aboutToDisappear() {
        if (this.xxxxContainer !== undefined) {
            this.page.releaseCardContainer(this.xxxxContainer);
        }
        this.xxxxContainer = undefined;
    }
}
```

**原因归纳**

- **`destroy()` 与「从 HashSet 移除」是两件不同的事**：前者通常结束容器内部生命周期/子资源；后者切断 `SilkxxxContainer.leakNumber` 对该实例的强引用。只做前者，集合仍认为该卡片「在册」，GC 不能回收该对象。

---

### 分节二：ArkUI_NodeHandle 未调用 disposeNode 导致泄露

**现象/场景**

- Native 侧自定义组件在构建/更新过程中保存了 `ArkUI_NodeHandle`，但未按要求释放，导致 ArkUI 组件/节点相关资源无法回收。

**代码示例（问题写法）**

```ts
// 问题版 — update 路径未与 ref_ 成对处理（仅作模式对照，非完整可编译工程）
class MyNode {
private:
    ArkUI_NodeHandle handle_ = nullptr;
    napi_ref ref_ = nullptr;
public:
    ~MyNode() {
        deleteReference(ref_);
        NativeNodeApi::disposeNode(handle_);
    }
    napi_value CreateNode() {
        const napi_value builderCallback = nativeNodeApi->GetBuilderCallback("xxx_view");
        napi_value xxComponentContent = nullptr;
        napi_call_function(env, global, builderCallback, 6, argv, &xxComponentContent);
        return xxComponentContent;
    }

    void Build() {
        napi_value component = CreateNode();
        ArkUI_NodeHandle handle = nullptr;
        OH_ArkUI_GetNodeHandleFromNapiValue(env, component, &handle);
        setXXX(handle);
        handle_ = handle;
        ref_ = createReference(component);
    }

    void update() {
        deleteReference(ref_);
        napi_value newComponent = CreateNode();
        ArkUI_NodeHandle handle = nullptr;
        OH_ArkUI_GetNodeHandleFromNapiValue(env, newComponent, &handle);
        setXXX(handle);
        // 这个handle需要和ref_一起释放，arkts组件才能被释放
        NativeNodeApi::disposeNode(handle_);
        handle_ = handle;
    }
};
```

**修复示例（成对释放）**

```ts
void ReleaseBindings() {
    deleteReference(ref_);
    ref_ = nullptr;
    if (handle_ != nullptr) {
        NativeNodeApi::disposeNode(handle_);
        handle_ = nullptr;
    }
}

public:
    ~MyNode() { ReleaseBindings(); }

    void Build() {
        ReleaseBindings();
        napi_value component = CreateNode();
        ArkUI_NodeHandle handle = nullptr;
        OH_ArkUI_GetNodeHandleFromNapiValue(env, component, &handle);
        setXXX(handle);
        handle_ = handle;
        ref_ = createReference(component);
    }

    void Update() {
        deleteReference(ref_);
        ref_ = nullptr;
        if (handle_ != nullptr) {
            NativeNodeApi::disposeNode(handle_);
            handle_ = nullptr;
        }
        napi_value newComponent = CreateNode();
        ArkUI_NodeHandle handle = nullptr;
        OH_ArkUI_GetNodeHandleFromNapiValue(env, newComponent, &handle);
        setXXX(handle);
        handle_ = handle;
        ref_ = createReference(newComponent);
    }
```

---

### 分节三：组件级大对象在生命周期出口未释放

**代码示例（问题写法）**

```ts
@Component
struct MyComponent {
  private data = loadHugeData(); // 加载大数据（示意：构造期即持有大对象，且无出口释放）

  build() {
    // UI 渲染
  }
  // 没有 onDestroy 或 aboutToDisappear 清理逻辑
}
```

**修复建议**

```ts
@Component
struct MyComponent {
  private data?: HugeData;

  aboutToAppear() {
    this.data = loadHugeData();
  }

  aboutToDisappear() {
    this.data = undefined; // 手动释放
  }

  build() {
    // UI 渲染
  }
}
```

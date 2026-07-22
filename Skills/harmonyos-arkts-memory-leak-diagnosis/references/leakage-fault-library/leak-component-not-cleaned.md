---
title: leak-component-not-cleaned
summary: 以「组件/UI 被长期持有者拖住、生命周期出口未对称释放」为抽象问题；文中 Native napi_ref+NodeHandle、ArkTS Controller/监听、BuilderNode/removeChild 未 dispose 等为**当前收录的典型样例**（文档会持续扩充）。当用户提到 registerComponentBuilder、disposeNode、NodeContainer、自定义节点、Controller、UI 组件不回收或 OOM 泄漏时使用；应举一反三检索工程中**任意**同类挂接/释放不对称路径。INDEX 根因名：`ArkUI 组件使用不当导致内存溢出`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方**示例 A～C**改代码。
- **示例 A**：Native 持久 ref 与 UI 节点句柄在更新/析构路径未成对释放 → 见下方示例 A。
- **示例 B**：组件 Controller 持有监听/回调，页面销毁出口未断开 → 见下方示例 B。
- **示例 C**：从渲染树移除自定义节点后，未对关联 Builder/根节点对称 dispose → 见下方示例 C。
- Channel/混合引擎/桥接注册表未 dispose → [leak-framework-resource-not-disposed.md](leak-framework-resource-not-disposed.md)。
- 纯 `eventHub.on`/`off` 不成对 → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)；HashSet 只增不减 → [leak-member-not-released-hashset-and-nodehandle.md](leak-member-not-released-hashset-and-nodehandle.md)。

## 已收录参考示例

### 示例 A：Native 持有节点与 ref，未成对释放

**现象/场景**

- Native 侧创建 ArkTS 侧 Builder 得到的组件，并同时持有 `ArkUI_NodeHandle` 与 `napi_ref`；若未在更新/析构路径上**一并**释放，ArkTS 侧对应组件（如 `xxxView`）无法被回收。

**代码片段**

```ts
// AI 阅读说明：以下为跨文件示意（file1/file2/file3 标签仅标明来源角色，非可编译单文件）
file1
export struct xxxView {
    @param @Require params?: SilkComponentParams;
    ...
}

file2
@Builder
function buildxxxPrice(params: SilkComponentParams) {
    xxxView({params})
}

export function getxxxPriceBuilder() {
    return wrapBuilder<[SilkComponentParams]>(buildxxxPrice)
}

file3
native.registerComponentBuilder("price_view", getxxxPriceBuilder());
```

```cpp
// 示意：问题版 — update 路径未与 ref_ 成对处理（仅作模式对照，非完整可编译工程）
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
        //
        OH_ArkUI_GetNodeHandleFromNapiValue(env, component, &handle);
        setXXX(handle);// 设置属性
        handle_ = handle;
        ref_ = createReference(component);
    }

    void update() {
        deleteReference(ref_);
        napi_value newComponent = CreateNode();
        ArkUI_NodeHandle handle = nullptr;
        OH_ArkUI_GetNodeHandleFromNapiValue(env, newComponent, &handle);
        setXXX(handle);// 设置属性
        // 这个handle需要和ref_一起释放，arkts组件才能被释放
        NativeNodeApi::disposeNode(handle_);
        handle_ = handle;
    }
};
```

**修复写法（napi_ref 与 ArkUI_NodeHandle 成对释放）**

下面示意：**析构、Build、Update 任意路径**都要保证「删掉旧 `napi_ref` + `disposeNode` 旧 `handle_`」，再为**新** `napi_value` 重新 `createReference` 并保存新 `handle_`。

```cpp
class MyNode {
private:
    ArkUI_NodeHandle handle_ = nullptr;
    napi_ref ref_ = nullptr;

    napi_value CreateNode() {
        const napi_value builderCallback = nativeNodeApi->GetBuilderCallback("xxx_view");
        napi_value xxComponentContent = nullptr;
        napi_call_function(env, global, builderCallback, 6, argv, &xxComponentContent);
        return xxComponentContent;
    }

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
};
```

---

### 示例 B：Controller 持有回调，缺少明确释放

**现象/场景**

- ArkTS 侧创建 `ChannelFilterController` 并设置监听回调；底层跨语言实现往往依赖**显式释放**才能回收 Native 侧关联内存。组件销毁时若未断开，等同于组件侧仍通过 Controller/回调链间接拖住资源。

**代码示例**

```ts
class FeedsTabView {
    init(){
        if (!this.controller) {
            this.controller = new ChannelFilterController();
        }
        const callback = (params: Params) => {
            this.request();
            ....
        }
        this.controller.setxxxListener(callback);
    }
}
```

**修复建议**

- 在 `aboutToDisappear` 置空/释放 controller（并在合适位置取消监听/清理回调）。

```ts
class FeedsTabView {
    aboutToDisappear(){
        this.controller = undefined;
    }
}
```

---

### 示例 C：RenderNode 仅 removeChild，未 dispose BuilderNode/rootNode

**现象/场景**

- 从渲染树（render tree）上 `removeChild` 移除了子节点，但没有对 `builderNode` / `rootNode` 调用 `dispose()`，FrameNode（及与之关联的 `ComponentContent` 等）生命周期未走完，资源仍被持有。

**代码片段（问题写法，ArkTS）**

```ts
removeBuilderNode() {
  const rootRenderNode = this.rootNode!.getRenderNode()
  if (rootRenderNode !== null && this.builderNode !== null && this.builderNode.getFrameNode() !== null) {
    rootRenderNode.removeChild(this.builderNode!.getFrameNode()!.getRenderNode())
  }
}

@Entry
@Component
struct NodeControllerPage {
  private myNodeController: MyNodeController = new MyNodeController()

  build() {
    Column({ space: 4 }) {
      NodeContainer(this.myNodeController)
      Button("BuilderNode dispose")
        .onClick(() => {
          this.myNodeController.removeBuilderNode()
        })
        .width('100%')
    }
  }
}
```

**修复写法（ArkTS）**

在业务定义的「节点不再需要」时点（例如从容器移除之后、页面 `aboutToDisappear`、或控制器统一销毁函数中）调用 `builderNode?.dispose()`、`rootNode?.dispose()`。

```ts
dispose() {
  this.builderNode?.dispose()
  this.rootNode?.dispose()
}

removeBuilderNode() {
  const rootRenderNode = this.rootNode!.getRenderNode()
  if (rootRenderNode !== null && this.builderNode !== null && this.builderNode.getFrameNode() !== null) {
    rootRenderNode.removeChild(this.builderNode!.getFrameNode()!.getRenderNode())
  }
}

@Entry
@Component
struct NodeControllerPage {
  private myNodeController: MyNodeController = new MyNodeController()

  build() {
    Column({ space: 4 }) {
      NodeContainer(this.myNodeController)
      Button("BuilderNode dispose")
        .onClick(() => {
          this.myNodeController.removeBuilderNode()
          this.myNodeController.dispose()
        })
        .width('100%')
    }
  }
}
```

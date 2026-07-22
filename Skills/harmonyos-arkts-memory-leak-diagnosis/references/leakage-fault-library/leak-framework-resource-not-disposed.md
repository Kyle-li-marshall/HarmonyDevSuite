---
title: leak-framework-resource-not-disposed
summary: 以「向框架/混合引擎/Native 桥注册 handler、context 或 adapter 后，业务销毁路径未调用对称 dispose/destroy，框架侧注册表仍强引用业务对象」为抽象问题；文中 MethodChannel、FlutterContext 等为**当前收录样例**（持续扩充）。当用户提到 Channel 注册、引擎上下文、页面退出后桥接层仍占用内存时使用。INDEX 根因名：`框架/引擎资源未对称释放`。
---

## Fix Generator 怎么用本文件

- 归因命中「register 无 dispose」「引擎注册表」「桥接 handler 残留」时读本文件。
- **实例一**：向框架注册 handler/context，出口未 `dispose`/`destroy` → 先释注册表再置空本地引用（见下方实例一）。
- ArkUI NodeHandle / BuilderNode / Controller → [leak-component-not-cleaned.md](leak-component-not-cleaned.md)；纯 on/off → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)。

## 已收录参考示例

### 实例一：框架注册表未 dispose（Channel / 混合引擎）

**现象 / 场景**

- Flutter Channel、事件引擎、Native 桥等在内部维护注册表，保存业务传入的 handler / context / adapter。若不主动 `dispose` / `destroy`，框架侧对业务侧形成强引用，整条链无法 GC。
- 与 ArkUI 自定义节点（`NodeHandle`、`BuilderNode`）的释放不对称是不同根因，勿混用 [leak-component-not-cleaned.md](leak-component-not-cleaned.md)。

**代码示例（问题写法）**

```ts
  @Component
  struct MyFlutterPage {
    private methodChannelMgr: MethodChannelMgr = new MethodChannelMgr();
    private flutterContext: FlutterContext | null = null;
    private pageParams: FlutterPageParams | null = null;
    aboutToAppear() {
      this.flutterContext = new FlutterContext(this.pageContext);
      this.pageParams = RouterMgr.getCurrentParams() as FlutterPageParams;
      //注册多个channel handler（持有this.pageContext等引用）
      this.methodChannelMgr.register('file', new FileChannelHandler(this.pageContext));
      this.methodChannelMgr.register('net', new ImageChannelHandler(this.pageContext));
    }
    aboutToDisappear() {
      //没有调用dispose，框架内部注册表仍然持有handler，handler持有pageContext等引用
      // flutterContext、pageParams没有置undefined
    }
  }
```

**修复建议**

```ts
  @Component
  struct MyFlutterPage {
    private methodChannelMgr: MethodChannelMgr = new MethodChannelMgr();
    private flutterContext: FlutterContext | null = null;
    private pageParams: FlutterPageParams | null = null;
    aboutToAppear() {
      this.flutterContext = new FlutterContext(this.pageContext);
      this.pageParams = RouterMgr.getCurrentParams() as FlutterPageParams;
      this.methodChannelMgr.register('file', new FileChannelHandler(this.pageContext));
      this.methodChannelMgr.register('net', new ImageChannelHandler(this.pageContext));
    }
    aboutToDisappear() {
      //第一步：调用框架提供的dispose，清空内部注册表
      this.methodChannelMgr.dispose();
      //第二步：销毁重型资源
      this.flutterContext?.destroy()
      //第三步：置空本地引用，使GC可回收
      this.flutterContext = undefined;
      this.pageParams = null;
      
    }
  }
```

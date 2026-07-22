---
title: leak-webattribute-jscallback
summary: 以「高频创建带大量 JS 回调注入的配置对象导致 native 侧回调对象堆积」为抽象问题；文内 WebAttribute 链式调用为**当前收录样例**（持续扩充）。当用户提到 XWebView、WebAttribute、Web 配置链与内存增长时使用；应举一反三检索**任意**在 build/路由内重复 new 并注册大量 native 回调的配置类。INDEX 根因名：`WebAttribute JSCallback 泄漏`。
---

## Fix Generator 怎么用本文件

- 归因命中 Web 配置类、native 侧 JS 回调对象堆积时，读本文件并对照下方示例改代码。
- 避免在 UI 构建/路由切换路径重复创建并重注册大量回调；改为页面级复用配置（见下方示例）。
- 通用 `emitter`/`eventHub` → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)。

## 已收录参考示例

### 现象/场景
- 给 `WebAttribute` 注入了很多回调（链式调用），native 层创建对应的 JSCallback 实例并持有引用，但没有释放，导致泄露。

### 代码示例
```ts
     XWebView({
      // 鸿蒙官方属性名 src / controller / attribute / initCallback 一律不动
      src: 'https://xxx.html',
      controller: this.webViewController, // 自定义变量重命名
      attribute: this.webViewAttribute,   // 自定义变量重命名
      initCallback: () => {
        this.webViewAttribute
          .mixedMode(this.xxx)          // 自定义变量重命名
          .javaScriptAccess(this.xxx)
          .domStorageAccess(this.xxx)
          .multiWindowAccess(this.xxx)
          .allowWindowOpenMethod(this.xxx)
          .onControllerAttached(() => {
            console.log('XWebView 控制器已挂载'); // 仅改日志
          });
      },
    });
  ```

### 原因
- 给 `WebAttribute` 注入了很多的 jscallback，native 层创建并持有对应 jscallback 实例，但没有释放。

### 修复建议

- 在顶层父页面 `new` 一个 `WebAttribute`（或框架要求的配置对象），子页面/多次 `XWebView` **复用同一实例**，避免重复链式注入创建大量 JSCallback。

```ts
// 示意：在更高层创建**一份**链式配置对象，全应用或同会话内复用，避免每个页面 new 一套并重复 .mixedMode/.javaScriptAccess/...
@Entry
@Component
struct ParentShell {
  private webAttribute = new WebAttribute()
    .mixedMode(this.xxx)
    .javaScriptAccess(this.xxx);

  build() {
    XWebView({
      attribute: this.webAttribute,
      controller: this.webviewController,
      initCallback: () => {
        /* 避免在 initCallback 里再次 new WebAttribute 并长链式注入 */
      },
    });
  }
}
```

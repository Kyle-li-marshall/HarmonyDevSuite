---
title: leak-circular-reference-arkts
summary: 以「ArkTS 业务层两对象互相强引用，且环上任一端被 @State、全局变量等外部锚定导致整环无法回收」为抽象问题。当用户提到 Controller/ViewModel 互持、闭包回调形成环、只置空一侧仍泄漏时使用。INDEX 根因名：`循环引用（ArkTS / 业务层）`。
---

## Fix Generator 怎么用本文件

- 归因命中「双向持有」「循环引用」「只 null 了一侧」时读本文件。
- 打破顺序：先断开「含 `this` 的闭包/回调字段」，再置空对端强引用。
- Config 仅缓存闭包、无环 → [leak-closure-hold-large-object.md](leak-closure-hold-large-object.md) 实例二；native/napi 跨语言环 → [leak-native-napi-circular-reference.md](leak-native-napi-circular-reference.md)。

## 已收录参考示例

### 实例一：Controller ↔ ViewModel 双向强引用

**现象 / 场景**

- 两个对象互相强引用；JavaScript/ArkTS 的 GC 具备循环引用回收能力，但前提是整个循环「不可达」。
- 一旦循环中有任意一端被外部强引用锚定（如 `@State`、`@Observed`、全局变量等），整个循环就永久存活。
- 常见误修：仅置空 Controller 持有的 ViewModel，未断开 ViewModel 上闭包（捕获 `this`）的一侧。

**代码示例（问题写法）**

```ts
  class WebController {
    private viewModel: WebViewModel;
    init(vm: WebViewModel) {
      this.viewModel = vm; //Controller持有ViewModel的强引用
      //闭包捕获this(WebController),viewModel持有Controller的强引用
      vm.onBackAction = () => {
        this.handleBack();
      };
      aboutToDisappear() {
        // 没有断开viewModel持有的Controller的强引用
        this.viewModel = null;// 只置空了Controller持有的ViewModel的强引用
        //viewModel持有闭包持有的Controller的强引用仍然存在
      } 
    }
  }
```

**修复建议**

```ts
  class WebController {
    private viewModel: WebViewModel | null = null;
    init(vm: WebViewModel) {
      this.viewModel = vm;
      vm.onBackAction = () => {
        this.handleBack();
      };
    }
    aboutToDisappear() {
        //第一步，先断开ViewModel持有的Controller的强引用
        if (this.viewModel) {
          this.viewModel.onBackAction = undefined;// 置空闭包，断开循环
        }
        //第二步，再断开Controller持有的ViewModel的强引用
        this.viewModel = null;
    }
  }
```

---

### 实例二：ViewModel ↔ Config 双向持有

**现象 / 场景**

- ViewModel 持有 Config，Config 又通过字段或闭包引用 ViewModel；销毁时需在任意一端打断环。

**修复建议**

```ts
  class FilterViewModel {
    private searchConfig: SearchConfig | null = null;
    aboutToDisappear() {
        //打破坏的一端即可
      this.searchConfig?.unbindViewModel();
      this.searchConfig = null;
      super.aboutToDisappear();
    }
  }

  class SearchConfig {
    unbindViewModel() {
      this.FilterViewModel = null;
    }
  }
```

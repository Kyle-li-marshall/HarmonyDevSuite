---
title: leak-event-listener-not-removed
summary: 以「订阅/注册后未对称取消，或取消时回调引用与注册不一致」为抽象问题；文中 emitter、eventHub 等为**当前收录样例**（文档持续扩充）。当用户提到事件监听、aboutToAppear/Disappear、emitter、eventHub、自定义 EventBus 与内存泄漏或回调仍执行时使用；应举一反三检索**任意**成对 subscribe/unsubscribe API。INDEX 根因名：`监听事件未释放导致内存泄漏`。
---

## Fix Generator 怎么用本文件

- 归因根因类型或同义表述（事件监听未注销、监听未解绑、on 无 off、off 未命中）命中上表时，读本文件并对照下方**实例一～三**改代码。
- **实例一**：从未 `off` / 无 `dispose`（含封装类只 `on` 外部 callback）→ 补对称 `off`，保存 callback 引用。
- **实例二**：已有 `aboutToDisappear` + `off` 仍泄漏，且 on/off 各写箭头函数 → 回调提升为成员，`on`/`off` 传同一引用。
- **实例三**：生命周期/全局单例类观察者已注册，页面出口未对称注销 → 保存注册对象引用，在销毁路径成对 remove（见下方实例三）。
- 多子页/Tab 仅激活子页走系统销毁、未激活子项监听残留 → [leak-lifecycle-super-not-called.md](leak-lifecycle-super-not-called.md) 实例二。
- 链上有 `eventHub` 但根因是 Controller / NodeHandle / BuilderNode → 读 [leak-component-not-cleaned.md](leak-component-not-cleaned.md)；定时器 → [leak-timer-not-cleared.md](leak-timer-not-cleared.md)。

## 已收录参考示例

### 实例一：注册监听后未移除（`emitter`）

**现象 / 场景**

- 封装层对调用方传入的 `callback` 直接 `emitter.on`，但从未在封装对象侧执行 `off`；当封装对象或业务不再使用时，事件中心仍持有该回调。

**代码示例（问题写法）**

```ts
class EventDemo {
  onEvent(callback: () => void) {
    emitter.on('onevent', callback); // 未移除
  }
}

const demo = new EventDemo();
demo.onEvent(() => console.log('onevent'));
// demo 不再使用时，callback 仍然被持有
```

**修复建议**

```ts
class EventDemo {
  private callback?: () => void;

  onEvent(callback: () => void) {
    this.callback = callback;
    emitter.on('onevent', this.callback);
  }

  dispose() {
    if (this.callback) {
      emitter.off('onevent', this.callback); // 移除监听
    }
  }
}
```

---

### 实例二：`on` / `off` 回调引用不一致（`eventHub`）

**现象 / 场景**

- 在 `aboutToAppear` 中注册、在 `aboutToDisappear` 中取消，但两处传入的是**两次求值得到的、不同的函数对象**（例如各写一处箭头函数）；事件实现按**引用**保存监听，`off` 无法对上 `on` 时的那条记录。

**代码示例（问题写法）**

```ts
aboutToAppear() {
  // 错误：每次进入组件都会 new 一个不同的函数对象
  this.eventHub.on('eventName', () => this.onEvent());
}

aboutToDisappear() {
  // 与 on 时不是同一引用 → off 无法命中，监听残留
  this.eventHub.off('eventName', () => this.onEvent());
}
```

**原因**

- 注册与销毁路径上若各创建一个新的函数实例，则与「移除时必须传入与注册时相同的引用」这一约定不符；即使业务上「想监听的是同一个 this」，**引用不同**仍会导致取消失败，监听与关联对象无法按预期释放。

**修复建议（同一函数引用）**

- 将用于监听与取消的回调**固定为同一引用**：例如提升为类的**成员方法或成员箭头函数字段**，`on` 与 `off` 均传入该成员；或在使用前赋值给变量/字段，注册与注销都使用该字段。

```ts
// 正确：成员箭头字段，on/off 引用一致
private readonly onHubEvent = (): void => {
  this.doSomething();
};

aboutToAppear(): void {
  this.eventHub.on('eventName', this.onHubEvent);
}

aboutToDisappear(): void {
  this.eventHub.off('eventName', this.onHubEvent);
}
```

---

### 实例三：生命周期 Observer / Callback 未移除（`LifeCycleOwner`）

**现象 / 场景**

- 生命周期框架通过「观察者列表」感知页面状态变化；调用 `addObserver` / `addCallback` 注册回调，但未在 `aboutToDisappear` / `dispose` 中移除，导致回调引用与注册不一致，无法释放。
- 文中 `LifeCycleOwner` 为**当前收录样例**（可为全局单例或其它框架封装）。

**代码示例（问题写法）**

```ts
  @Component
  struct MyPage {
    private viewModel: MyViewModel = new MyViewModel();
    aboutToAppear() {
      LifeCycleOwner.addObserver({
        onForeground: () => {
          this.viewModel.onForeground();//闭包捕获this
        },
        onBackground: () => {
          this.viewModel.onBackground();
        },
      });
    },
    // 没有aboutToDisappear，或有但是没调用removeObserver
  }
```

**修复建议**

```ts
  @Component
  struct MyPage {
    private viewModel: MyViewModel = new MyViewModel();
    private lifeCycleObserver: LifeCycleObserver | null = null;
    aboutToAppear() {
      this.lifeCycleObserver = {
        onForeground: () => {
          this.viewModel.onForeground();
        },
        onBackground: () => {
          this.viewModel.onBackground();
        },
      };
      LifeCycleOwner.addObserver(this.lifeCycleObserver);
    },
    aboutToDisappear() {
        // 对称移除，彻底断掉引用链
        if (this.lifeCycleObserver) {
            LifeCycleOwner.removeObserver(this.lifeCycleObserver);
            this.lifeCycleObserver = null;
        }
        this.viewModel = null;
    }
  }
```

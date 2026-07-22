---
title: leak-lifecycle-super-not-called
summary: 以「生命周期出口清理不完整」为抽象问题；含子类未调 super、多子页容器仅激活子页走系统销毁导致未激活子项未清理等**当前收录样例**（持续扩充）。当用户提到继承销毁、Tab/多子页泄漏、父容器退出后子项仍存活时使用。INDEX 根因名：`生命周期出口清理不完整`。
---

## Fix Generator 怎么用本文件

- 归因命中「销毁出口不完整」「super 未调用」「多子页仅激活页走系统销毁」时读本文件，对照下方**实例一～二**。
- **实例一**：子类重写销毁方法未调用父类实现 → 见下方实例一。
- **实例二**：多子页容器仅激活子页触发系统销毁，未激活子项未清理 → 见下方实例二。
- 成对 on/off、observer 未 remove → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)。

## 已收录参考示例

### 实例一：子类未调用 `super.aboutToDisappear`

**现象 / 场景**

- ArkTS 中子类重写父类的 `aboutToDisappear` 时没有调用 `super.aboutToDisappear`，导致父类注册的监听、子 ViewModel 或 Config 清理未执行。

**代码示例（问题写法）**

```ts
  class MyComponent extends ParentComponent {
    aboutToDisappear() {
      // do something
    }
  }
```

**修复建议**

```ts
  class MyComponent extends ParentComponent {
    aboutToDisappear() {
      // 先处理子类自己的逻辑
      // ...
      super.aboutToDisappear();
      // 再处理父类的逻辑
    }
  }
```

---

### 实例二：子页/Tab 销毁未透传（仅激活子页走系统回调）

**现象 / 场景**

- 父容器内有多个子页或 Tab 时，框架往往只对**当前激活**子页调用 `aboutToDisappear`；未激活子页内已注册的监听、ViewModel 或资源不会随父容器退出而清理。
- 表象可能是「监听未释放」，根因是**生命周期出口未覆盖全部子项**，而非单次 on/off 引用不一致。

**修复建议**

```ts
  aboutToDisappear() {
    this.tabItems.forEach(item => item.aboutToDisappear());
  }
```

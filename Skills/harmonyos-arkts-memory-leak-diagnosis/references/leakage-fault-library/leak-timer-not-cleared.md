---
title: leak-timer-not-cleared
summary: 以「启动定时器后未在生命周期出口对称清理，导致回调与闭包常驻」为抽象问题；文内 setInterval 等为**当前收录样例**（持续扩充）。当用户提到定时器、轮询、tick、requestAnimationFrame 等在页面销毁后仍执行或内存不降时使用；应举一反三检索**任意**需显式 cancel 的调度 API。INDEX 根因名：`定时器未清理`。
---

## Fix Generator 怎么用本文件

- 归因根因类型或同义表述（定时器、setInterval、页面销毁仍 tick）命中上表时，读本文件并对照下方示例改代码。
- 保存 `timer` id，在 `aboutToDisappear` / `stop` 中 `clearInterval`（或对应 cancel API）；`clearInterval` 的是 number 型 id，无需把 id 置 `undefined`。
- `emitter`/`eventHub` 监听未 off → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)；闭包捕获大对象但无定时器 → [leak-closure-hold-large-object.md](leak-closure-hold-large-object.md)。

## 已收录参考示例

### 代码示例（问题写法）
```ts
class TimerDemo {
  start() {
    setInterval(() => {
      console.log('xxxxx'); // 即使组件销毁，仍然执行
    }, 1000);
  }
}
```

### 修复建议
```ts
class TimerDemo {
  private timer?: number;

  start() {
    this.timer = setInterval(() => {
      console.log('xxxxx');
    }, 1000);
  }

  stop() {
    if (this.timer) {
      clearInterval(this.timer); // 清理定时器
    }
  }
}
```

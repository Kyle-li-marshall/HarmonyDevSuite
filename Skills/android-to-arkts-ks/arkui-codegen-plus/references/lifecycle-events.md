# 生命周期事件

> **领域**：生命周期 | **何时加载**：需要查询 UIAbility/页面/组件/NavDestination 生命周期回调或选择生命周期方案时

## UIAbility 生命周期

```typescript
export default class EntryAbility extends UIAbility {
  onCreate(want, launchParam) { }        // Ability创建
  onDestroy() { }                        // Ability销毁
  onWindowStageCreate(windowStage) { }    // 窗口阶段创建（加载页面）
  onWindowStageDestroy() { }              // 窗口阶段销毁
  onForeground() { }                      // 前台
  onBackground() { }                      // 后台
}
```

**流程：onCreate → onWindowStageCreate(加载页面) → onForeground → onBackground → onForeground → onBackground → onWindowStageDestroy → onDestroy**

## 页面生命周期（仅@Entry组件）

| 回调 | 触发时机 |
|------|---------|
| onPageShow | 页面显示 |
| onPageHide | 页面隐藏 |
| onBackPress | 返回键（return true拦截） |

```typescript
@Entry @Component
struct Page {
  onPageShow() { }
  onPageHide() { }
  onBackPress(): boolean { return true; }  // true=已处理
}
```

## 组件生命周期（V1经典版）

| 回调 | 触发时机 | 用途 |
|------|---------|------|
| aboutToAppear | 创建后，build前 | 初始化数据 |
| onDidBuild | 首次build完成后 | 埋点上报 |
| aboutToDisappear | 销毁前 | 清理定时器/订阅 |

**创建流程：aboutToAppear → build → onDidBuild → 子组件aboutToAppear → 子组件build → 子组件onDidBuild**

**销毁流程：父aboutToDisappear → 子aboutToDisappear**

**注意：aboutToDisappear中禁止用async/await，禁止修改@Link变量。最小化应用不触发aboutToDisappear。**

## 组件生命周期（V2推荐版，API 23+）

受状态机约束，避免旧版aboutToAppear/aboutToDisappear误触发问题。

| 装饰器 | 起始API | 说明 | 对应V1 |
|--------|---------|------|--------|
| @ComponentInit | 23 | 组件即将构造完毕，注册监听/修改变量 | 无 |
| @ComponentAppear | 23 | build前，组件即将出现 | aboutToAppear |
| @ComponentBuilt | 23 | 首次build完成后 | onDidBuild |
| @ComponentDisappear | 23 | 销毁前 | aboutToDisappear |
| @ComponentReuse | 23 | @Reusable组件从缓存复用时 | aboutToReuse |
| @ComponentRecycle | 23 | @Reusable组件回收时 | aboutToRecycle |
| @ComponentActive | 26 | 组件从非激活→激活状态 | 无 |
| @ComponentInactive | 26 | 组件从激活→非激活状态 | 无 |

```typescript
import { ComponentInit, ComponentAppear, ComponentBuilt, ComponentDisappear } from '@kit.ArkUI';

@Component
struct MyComponent {
  @ComponentInit myInit() { /* 注册监听 */ }
  @ComponentAppear myAppear() { /* 初始化数据 */ }
  @ComponentBuilt myBuilt() { /* 埋点 */ }
  @ComponentDisappear myDisappear() { /* 清理 */ }
}
```

**创建流程：@ComponentInit → @ComponentAppear → build → @ComponentBuilt**

**关键区别：@ComponentDisappear不会误调用@ComponentAppear（旧版aboutToDisappear可能误调用aboutToAppear）。**

### @ComponentActive / @ComponentInactive（API 26+）

监听组件激活/非激活状态变化，**不受状态机约束**，独立于状态机工作。激活/非激活不等于可见性。

- **@ComponentActive**：组件从非激活→激活（应用切回前台、页面重新显示、Tab切换到此页、LazyForEach/Repeat项进入可视区等）
- **@ComponentInactive**：组件从激活→非激活（应用退后台、页面隐藏、Tab切走、LazyForEach/Repeat项离开可视区等）
- 组件创建后默认为激活状态，不会触发@ComponentActive
- 支持场景：组件回收复用、Router页面、Tabs、LazyForEach、Repeat、Swiper、Navigation、BuilderNode、Scroll+ForEach（ForEach全量构建，子组件初始均为激活，滚动不触发）
- 常配合 `@Component({ freezeWhenInactive: true })` 实现非激活组件冻结，减少刷新开销

```typescript
import { ComponentActive, ComponentInactive } from '@kit.ArkUI';

@Component({ freezeWhenInactive: true })
struct FreezeChild {
  @ComponentActive myActive() { /* 进入激活，恢复刷新 */ }
  @ComponentInactive myInactive() { /* 进入非激活，暂停耗时操作 */ }
}
```

### @Reusable组件复用生命周期

```typescript
@Reusable @Component
struct RecyclableItem {
  @ComponentRecycle myRecycle() { /* 回收清理 */ }
  @ComponentReuse myReuse(params?) { /* 复用时接收新参数 */ }
}
```

**复用流程：@ComponentRecycle → @ComponentReuse（受状态机约束，非RECYCLED状态不触发@ComponentReuse）**

## NavDestination 生命周期

| 回调 | 触发时机 | 用途 |
|------|---------|------|
| aboutToAppear | 组件创建后，build前 | 初始化 |
| onWillAppear | 页面挂载到组件树前 | 准备数据 |
| onShown | 页面显示完成 | 刷新数据 |
| onActive | 页面激活（栈顶可交互） | 可交互操作 |
| onWillHide | 页面即将隐藏 | 暂停 |
| onInactive | 页面非激活 | 降级 |
| onHidden | 页面隐藏后 | 释放资源 |
| onWillDisappear | 页面即将销毁 | 清理 |
| onDisAppear | 从组件树卸载 | 最终清理 |
| aboutToDisappear | 组件销毁前 | 释放 |
| onReady | 页面创建时 | **获取路由参数和NavPathStack** |
| onResult | 收到返回参数 | 处理返回数据 |

```typescript
NavDestination() { }
  .onReady((ctx: NavDestinationContext) => {
    this.pathStack = ctx.pathStack;
    this.param = ctx.pathInfo.param;
  })
  .onShown(() => { /* 页面可见 */ })
  .onHidden(() => { /* 页面隐藏 */ })
  .onResult((param) => { /* 处理返回 */ })
```

## 生命周期注册监听（API 23+）

```typescript
import { UIUtils, CustomComponentLifecycleObserver, CustomComponentLifecycle } from '@kit.ArkUI';

@ComponentInit myInit() {
  const lifecycle: CustomComponentLifecycle = UIUtils.getLifecycle(this);
  lifecycle.addObserver(new MyObserver());
}

class MyObserver implements CustomComponentLifecycleObserver {
  aboutToAppear() { }
  onDidBuild() { }
  aboutToReuse(params?) { }
  aboutToRecycle() { }
  aboutToDisappear() { }
}
```

## 组件冻结

```typescript
@Component('freezeWhenInactive:true')
struct FreezeComponent { }
```

不活跃时冻结，减少刷新开销。配合Tabs/Swiper的offscreen模式使用。

## 生命周期选择决策

```
需要哪个级别的生命周期？
│
├─ Ability级 → UIAbility onCreate/onForeground/onBackground/onDestroy
├─ 页面级 → @Entry的onPageShow/onPageHide/onBackPress
├─ 组件级（V2推荐） → @ComponentAppear/@ComponentBuilt/@ComponentDisappear
├─ 组件级（V1兼容） → aboutToAppear/onDidBuild/aboutToDisappear
├─ 复用组件 → @ComponentReuse/@ComponentRecycle
└─ 导航页 → NavDestination onShown/onHidden/onReady/onResult
```
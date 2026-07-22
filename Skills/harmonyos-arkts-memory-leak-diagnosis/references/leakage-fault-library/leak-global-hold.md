---
title: leak-global-hold
summary: 以「生命周期长于页面/组件的全局或模块级可达引用拖住业务对象」为抽象问题；文中模块顶层 Map、全局缓存等为**当前收录样例**（持续扩充）。当用户提到全局缓存、单例、只增不减的 Map、页面退出后对象仍可达时使用；应举一反三检索**任意**长生命周期注册表、静态容器与未对称清理路径。INDEX 根因名：`全局变量或静态变量长期持有导致内存溢出`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方**事例一～三**改代码。
- **事例一**：模块级/进程级容器仍全局可达，条目应随页面释放 → 收进生命周期或限容，并在出口清理（见下方事例一）。
- **事例二**：长生命周期容器只写入不删除 → 补对称 remove/clear 或 WeakMap（适用时）（见下方事例二）。
- **事例三**：静态容器依赖非常规页面回调移除，正常路径未走到 → 组件销毁出口无条件从容器剔除（见下方事例三）。
- 闭包拖大对象 → [leak-closure-hold-large-object.md](leak-closure-hold-large-object.md)；成员集合只 destroy 未 remove → [leak-member-not-released-hashset-and-nodehandle.md](leak-member-not-released-hashset-and-nodehandle.md)。

## 已收录参考示例

### 事例 1：模块顶层 `Map` 作为全局缓存（示例）

**现象 / 场景**

- `Map` 定义在模块顶层，页面销毁后仍可达；`Map` 内条目随使用累积，无法随页面生命周期释放。

**代码示例（问题写法）**

```ts
// 模块顶层常驻：页面销毁后也仍可达
const imageCache = new Map<string, ImageBitmap>();
function loadImage(url: string) {
  if (imageCache.has(url)) {
    return imageCache.get(url);
  }
  const img = fetchImage(url);
  imageCache.set(url, img); // 全局 Map 持有条目 → 无法随页面回收
  return img;
}
```

**修复方向**

```ts

// 1：使用 LRU 缓存（限制最大数量）

import { LRUCache } from 'xxx';
const imageCache = new LRUCache<string, ImageBitmap>(100); // 最多缓存 100 张

// 2：手动清理
function clearCache() {
  imageCache.clear();
}

// 3：缓存放入受生命周期管理的实例，销毁时 clear
class ImageLoader {
  private imageCache: Map<string, ImageBitmap> = new Map();

  loadImage(url: string) {
    const cached = this.imageCache.get(url);
    if (cached) return cached;
    const img = fetchImage(url);
    this.imageCache.set(url, img);
    return img;
  }

  dispose() {
    this.imageCache.clear();
  }
}
```

### 事例 2：全局变量 `Map` 缓存仅写入不清理（示例）

**现象 / 场景**

- 全局变量或静态变量持有对象引用，导致无法被垃圾回收。

**代码示例（问题写法）**

```ts
// 全局缓存
let globalCache = new Map<string, any>();

function setCache(key: string, value: any) {
  globalCache.set(key, value); // 数据永远存在
}
```

**修复方向**

```ts
// 1. 按需清理
function clearCache(key: string) {
  globalCache.delete(key);
}

// 2. 使用 WeakMap（如果适用）
let weakCache = new WeakMap<object, any>();
```

### 事例 3：全局静态集合依赖非常规路径清理（`Set` / `Map`）

**现象 / 场景**

- 全局静态集合（`Map`、`Set`）生命周期与进程相同；业务依赖 `onPageHide` 等「正常路径」移除元素，但在 Ability 强杀、`onHidden` 未触发即销毁、异常退出等场景下元素永久滞留。

**代码示例（问题写法）**

```ts
  class WaterMarkUtil {
    static displaySet: Set<WaterMarkWrapper> = new Set();
    static setStatus(show: boolean, wrapper: WaterMarkWrapper) {
      if (show) {
        WaterMarkUtil.displaySet.add(wrapper);
      } else {
        WaterMarkUtil.displaySet.delete(wrapper);//依赖此方法被调用
      }
    }
  }
  @Component
  struct MyPage {
    private wrapper: WaterMarkWrapper = new WaterMarkWrapper();
    onPageShow() {
      WaterMarkUtil.setStatus(true, this.wrapper);//注册
    }
    onPageHide() {
      WaterMarkUtil.setStatus(false, this.wrapper);
      //若onPageHide不调用，则WaterMarkUtil.displaySet中残留wrapper引用
    }
    aboutToDisappear() {
      //这里没有兜底清理
    }
  }
```

**修复建议**

```ts
  class WaterMarkUtil {
    static displaySet: Set<WaterMarkWrapper> = new Set();
    // 增加forceRemove方法，不依赖show/hide状态
    static forceRemove(wrapper: WaterMarkWrapper) {
      WaterMarkUtil.displaySet.delete(wrapper);
    }   
  }
  @Component
  struct MyPage {
    aboutToDisappear() {
      //无论前序流程是否正常执行，销毁时强制从静态集合移除
      WaterMarkUtil.forceRemove(this.wrapper);
      this.wrapper = null;
    }
  }
```

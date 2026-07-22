---
title: leak-closure-hold-large-object
summary: 以「闭包存活期长于引用方所需存活期，导致被捕获对象（含页面实例、大对象）无法释放」为抽象问题；文内大数组、路由 PageParams、Helper 缓存、跨组件回调等为**当前收录样例**（持续扩充）。当用户提到闭包、LexicalEnv、路由参数/onBackPressed 字段、页面退出后内存不降时使用；应举一反三检索**任意**长存活容器对回调的持有。INDEX 根因名：`闭包引用外部变量导致内存泄漏`（含路由参数持有页面闭包）。
---

## Fix Generator 怎么用本文件

- 归因根因类型或同义表述（闭包、LexicalEnv、回调捕获大对象/页面实例）命中上表时，读本文件并对照下方**实例一～四**及文首示例改代码。
- **实例一**：长期存活闭包捕获大对象或 SharedArrayBuffer → 缩短闭包生命周期或销毁时断开闭包引用；跨线程见 [leak-sharedarraybuffer-worker-retain.md](leak-sharedarraybuffer-worker-retain.md)。
- **实例二**：长存活 Helper/Config/单例缓存页面回调，闭包捕获局部业务对象 → 见下方实例二。
- **实例三**：回调存于子组件或 `@State` 数据对象，词法捕获父页面实例 → 生命周期出口将回调字段置空（见下方实例三）。
- **实例四**：长存活路由/框架参数对象持有页面箭头回调（捕获 `this`）→ 出口清空参数字段或改用成对事件订阅（见下方实例四）。
- 双向循环强引用 → [leak-circular-reference-arkts.md](leak-circular-reference-arkts.md)；全局 Map/单例 → [leak-global-hold.md](leak-global-hold.md)；纯 on/off → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)。

## 已收录参考示例

### 代码示例（大数组）

**现象/场景**
- 闭包长期存活时，会持续持有其捕获的外部变量（尤其是大对象），导致无法释放。

```ts
function createClosure() {
  const bigData = new Array(1000000).fill(0); // 大数据
  return () => {
    console.log(bigData.length); // 闭包引用 bigData
  };
}

const closure = createClosure();
// bigData 无法被回收
```

**修复建议**
```ts
// 1. 避免不必要的闭包
function processData(data: number[]) {
  console.log(data.length);
}

// 2. 手动解除引用
let closure: (() => void) | null = createClosure();
closure = null; // 解除引用
```

### 代码示例（SharedArrayBuffer 闭包隐式持有）

```ts
function createClosure() {
  const buffer = new SharedArrayBuffer(102400);
  return () => {
    console.log(buffer.byteLength); // 闭包隐式持有buffer
  };
}

// 正确释放方式：
let closure: (() => void) | null = createClosure();
closure?.(); // 执行后手动解除
closure = null; // 打破闭包引用
```

### 改进建议
- 避免在长期存储的结构中保存闭包
- 在组件销毁时（或不再需要时）主动清理存储的闭包
- 如果必须存储回调，考虑使用弱引用（WeakRef）等方式

---

### 实例二：Config / Helper 缓存 ViewModel 闭包

**现象 / 场景**

- 业务将 ViewModel 的方法作为回调注入 Config/Helper；Config 缓存闭包但页面退出时无清理入口，从 Config 到 ViewModel 的引用链无法释放。

**代码示例（问题写法）**

```ts
  class SearchConfig {
    private onDataChange:((data: Result[]) => void) | null = null;
    private onError:((error: Error) => void) | null = null;
    private resultCache:Map<string, Result[]> = new Map();
    //将外部viewModel引用缓存进闭包，且没有提供清理方法
    bindViewModel(viewModel: SearchViewModel) {
      this.onDataChange = (data) => {
        viewModel.refresh(data);//闭包捕获viewModel
      };
      this.onError = (error) => {
        viewModel.handleError(error);//闭包捕获viewModel
      };
    }
    //没有clearClosures / destroy方法
  }

  class SearchViewModel {
   private config: SearchConfig = new SearchConfig();
    aboutToDisappear() {
      //没有通知Config清理，config持有的闭包仍然引用viewModel
    }
  }
```

**修复建议（step1: Config 提供 clearClosures）**

```ts
  class SearchConfig {
    clearClosures() {
      this.onDataChange = null;
      this.onError = null;
      this.resultCache.clear();
    }
  }
```

**修复建议（step2: 闭包经 this 字段访问）**

```ts
  bindViewModel(viewModel: SearchViewModel) {
    this.mViewModel = viewModel;
    this.onDataChange = (data) => {
      this.mViewModel.refresh(data);//通过this字段访问viewModel，clearClosures置空字段后自然时效
    };
    this.onError = (error) => {
      this.mViewModel.handleError(error);//闭包捕获viewModel
    };
  }
```

**修复建议（step3: ViewModel 销毁时通知 Config 清理）**

```ts
  class SearchViewModel {
    private config: SearchConfig = new SearchConfig();
    aboutToDisappear() {
      this.config.clearClosures();//通知Config清理闭包
      this.config = null;
      super.aboutToDisappear();
    }
  }
```

---

### 实例三：箭头函数跨组件捕获父组件 `this`

**现象 / 场景**

- ArkTS struct 的箭头函数字段词法绑定 `this`（父组件实例）；传给子组件或 `@State` CellData 并由其保存时，子对象存活会拖住父组件。

**场景 A：传入子组件**

```ts
  @Component
  struct ParentPage {
    // 箭头函数字段：词法绑定this = ParentPage实例
    createContext = (param: ContextParam): PageContext => {
      return new PageContext(this.pageData, param);
    }
    build() {
     ChildPage({
      context: this.createContext(),
     })
    }
    aboutToDisappear() {
        //aboutToDisappear没有清理工作
    }
  }

  @Component
  struct ChildPage {
    createContext: (param: ContextParam) => PageContext = null;
    aboutToDisappear() {
      //没有将createContext置undefined
      //子组件若未立即GC，ParentPage实例无法被回收
    }
  }
```

**修复建议**

```ts
  @Component
  struct ChildPage {
    createContext?: (param: ContextParam) => PageContext; // 改为可选
    aboutToDisappear() {
      this.createContext = undefined;// 切断对父组件this的引用
    }
  }
```

**场景 B：CellData 的 onClick 回调页面 this（反例）**

```ts
  @Component
  struct CalendarPage {
    @State topBarCellData: TopBarCellData = new TopBarCellData();
    aboutToAppear() {
      this.topBarCellData.onClick = () => {
        this.handleTopBarClick();
      };
      this.topBarCellData.onTitleClick = () => {
        this.showDatePicker();
      };
    }
    aboutToDisappear() {
      //没有清理CellData的闭包字段
      //topBar组件存货期间，topBarCellData持有两个闭包，闭包持有CalendarPage
    }
  }
```

**修复建议**

```ts
  @Component
  struct CalendarPage {
    @State topBarCellData: TopBarCellData = new TopBarCellData();
     aboutToAppear() {
      this.topBarCellData.onClick = () => {
        this.handleTopBarClick();
      };
      this.topBarCellData.onTitleClick = () => {
        this.showDatePicker();
      };
    }
    aboutToDisappear() {
      this.topBarCellData.onClick = undefined;
      this.topBarCellData.onTitleClick = undefined;
      this.topBarCellData = null;
    }
  }
```

---

### 实例四：路由/框架参数对象持有页面闭包

**现象 / 场景**

- 路由/框架在页面退栈后会延迟释放参数对象（`PageParams` 等）；参数对象持有页面箭头函数字段，词法捕获页面 `this`，页面被框架间接延迟释放。
- 文中 `RouterMgr`、`navParam` 为**当前收录样例**。

**代码示例（问题写法）**

```ts
  class MyNavPage {
    private viewModel: NavViewModel = new NavViewModel();
    //箭头函数字段，this捕获了页面
    onBackPressed = () => {
        this.viewModel.handleBack();
        router.back();
    };
    aboutToAppear() {
        const params = RouterMgr.getCurrentParams() as MyNavPageParams;
        //将包含this的闭包传入路由参数对象，有框架管理生命周期
        params.navParam.onBackPressed = this.onBackPressed;
    }
    // aboutToDisappear中没有清空路由参数中的闭包
  }
```

**修复建议（方案一：对称清空）**

```ts
  aboutToDisappear() {
    const params = RouterMgr.getCurrentParams() as MyNavPageParams;
    if (params.navParam) {
        params.navParam.onBackPressed = undefined;
    }
    this.viewModel.destroy();
    this.viewModel = null;
  }
```

**修复建议（方案二：事件总线）**

```ts
  class MyNavPage {
    aboutToAppear() {
        EventBus.on('back', 'MyNavPage', () => {
            this.viewModel.handleBack();
        });
    }
    aboutToDisappear() {
        EventBus.off('back', 'MyNavPage');//对称移除
    }
  }
```

> EventBus 未成对 off → [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)。

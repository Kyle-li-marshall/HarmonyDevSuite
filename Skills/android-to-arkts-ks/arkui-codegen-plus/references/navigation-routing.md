# Navigation 路由与页面架构

> **领域**：导航路由 | **何时加载**：需要配置页面跳转、路由表注册、Tabs 导航或跨包路由时

## 页面架构方案选择

| 架构需求 | 推荐方案 | 说明 |
|---------|---------|------|
| 单页面堆叠（返回上一页） | Navigation + NavPathStack (Stack模式) | 标准页面导航 |
| 侧边栏+内容（平板） | Navigation (Split模式) | 左导航+右详情 |
| 根据设备自适应 | Navigation (Auto模式) | 手机堆叠、平板分栏 |
| 底部Tab导航 | Tabs + TabContent | barPosition(BarPosition.End) |
| 顶部Tab导航 | Tabs + TabContent | barPosition(BarPosition.Start) |
| 弹窗式页面 | NavDestination(DIALOG模式) | 透明背景弹窗 |

**核心原则**：
- 使用 Navigation（组件导航），**禁止** Router（页面路由）
- **禁止**用多个 UIAbility 模拟多 Activity

---

## Navigation 基本结构

```typescript
@Entry
@Component
struct MainPage {
  pageStack: NavPathStack = new NavPathStack();

  build() {
    Navigation(this.pageStack) {
      Column() {
        Button('跳转详情')
          .onClick(() => {
            this.pageStack.pushPathByName('DetailPage', { id: 1 });
          })
      }
    }
    .mode(NavigationMode.Stack)
    .title('主页')
  }
}
```

### NavigationMode

| 模式 | 说明 |
|-----|------|
| Stack | 单页面堆叠 |
| Split | 分栏（左侧导航+右侧内容） |
| Auto | 根据设备宽度自适应 |

## NavPathStack 操作速查

### 跳转

```typescript
// 按名称跳转（推荐）— param 必须用声明过的 interface，不能匿名对象字面量
interface DetailNavParam { id: number }
this.pageStack.pushPathByName('PageOne', new DetailNavParam({ id: 1 }));

// ⚠️ ArkTS 禁止匿名对象字面量（arkts-no-untyped-obj-literals）
// ❌ this.pageStack.pushPathByName('PageOne', { id: 1 });   // 编译报错
// ✅ 先声明 interface，再传实例
```

// 带返回回调
this.pageStack.pushPathByName('PageTwo', 'param', (popInfo) => {
  console.info(`返回: ${popInfo.result}`);
});

// 异步跳转+错误处理
this.pageStack.pushDestinationByName('PageOne', 'param')
  .then(() => console.info('成功'))
  .catch((err) => console.error(`失败: ${err.code}`));

// 单例跳转（已存在则移到栈顶）
this.pageStack.pushPathByName('PageOne', null, false, LaunchMode.MOVE_TO_TOP_SINGLETON);

// 弹出到该页面（移除上方所有页面）
this.pageStack.pushPathByName('PageOne', null, false, LaunchMode.POP_TO_SINGLETON);
```

### 返回

```typescript
this.pageStack.pop();                          // 返回上一页
this.pageStack.pop({ result: '返回数据' });     // 返回+传参
this.pageStack.popToName('PageOne');            // 返回到指定页面
this.pageStack.popToIndex(0);                   // 返回到指定索引
this.pageStack.clear();                         // 清空栈回首页
```

### 替换/删除/移动

```typescript
this.pageStack.replacePathByName('PageTwo', 'param');  // 替换栈顶
this.pageStack.removeByName('PageTwo');                 // 删除指定名称
this.pageStack.removeByIndexes([1, 2]);                 // 删除指定索引
this.pageStack.moveToTop('PageTwo');                     // 移到栈顶
```

### 参数获取

```typescript
this.pageStack.getAllPathName();     // 所有页面名称
this.pageStack.getParamByName('PageOne'); // 指定名称参数
this.pageStack.getIndexByName('PageOne'); // 指定名称索引
this.pageStack.getPathStack();       // 完整路由栈
```

### 路由拦截

```typescript
this.pageStack.setInterception({
  willShow: (from, to, operation, animated) => {
    if (typeof to !== 'string' && to.pathInfo.name === 'pageTwo') {
      to.pathStack.pop();
      to.pathStack.pushPathByName('pageOne', null);
    }
  },
  didShow: (from, to, operation, animated) => { }
});
```

## NavDestination 子页面

### 基本结构

```typescript
@Builder
export function PageOneBuilder(name: string, param: Object) {
  PageOne({ name: name, param: param });
}

@Component
export struct PageOne {
  pathStack: NavPathStack = new NavPathStack();
  name: string = '';
  param: Object = {};

  build() {
    NavDestination() {
      Column() {
        Text(`页面: ${this.name}`)
        Button('返回').onClick(() => this.pathStack.pop())
      }
    }
    .title(this.name)
    .onReady((ctx: NavDestinationContext) => {
      this.pathStack = ctx.pathStack;
      this.param = ctx.pathInfo.param;
    })
  }
}
```

### 页面类型

```typescript
NavDestination() { }.mode(NavDestinationMode.STANDARD)  // 标准（默认）
NavDestination() { }.mode(NavDestinationMode.DIALOG)     // 弹窗（透明背景）
  .hideTitleBar(true).backgroundColor('rgba(0,0,0,0.5)')
```

### 生命周期

NavDestination 生命周期事件详见 `references/lifecycle-events.md`。关键回调：`onReady` 获取路由参数和NavPathStack，`onShown/onHidden` 监听页面显隐，`onResult` 处理返回数据。

### 返回参数

```typescript
NavDestination() { }
  .onResult((param: Object) => { console.info(`返回: ${JSON.stringify(param)}`); })

// 返回时传参
this.pathStack.pop({ result: '返回数据' });
```

## 路由表配置

### router_map.json

路径：`entry/src/main/resources/base/profile/router_map.json`

```json
{
  "routerMap": [
    {
      "name": "PageOne",
      "pageSourceFile": "src/main/ets/pages/PageOne.ets",
      "buildFunction": "PageOneBuilder"
    }
  ]
}
```

### module.json5 注册

```json
{
  "module": {
    "routerMap": "$profile:router_map"
  }
}
```

**必须同时配置 router_map.json 和 module.json5 注册，否则跳转失败。**

### main_pages.json

路径：`entry/src/main/resources/base/profile/main_pages.json`

```json
{
  "src": ["pages/Index"]
}
```

## 跨包导航

```typescript
// Navigation方式
this.pageStack.pushPathByName('ExternalPage', null);

// Router方式（HAR/HSP）
router.pushUrl({ url: '@bundle/com.example.library/ets/pages/Page' });

// 命名路由
@Entry({ routeName: 'myPage' })
@Component
struct MyPage { }

router.pushNamedRoute({ name: 'myPage' });
```

## Tabs 选项卡

```typescript
Tabs() {
  TabContent() { Text('首页') }.tabBar('首页')
  TabContent() { Text('发现') }.tabBar('发现')
}
.barPosition(BarPosition.End)   // 底部导航
.barMode(BarMode.Fixed)         // 固定均分 / BarMode.Scrollable可滚动
.onChange((index) => { })
```

| barPosition | 说明 |
|------------|------|
| BarPosition.Start | 顶部导航 |
| BarPosition.End | 底部导航 |

自定义页签：`.tabBar(this.tabBuilder('首页', 0))` + `@Builder tabBuilder(title, index)`
底部样式：`.tabBar(new BottomTabBarStyle($r('app.media.icon'), '首页'))`
切换页签：`TabsController.changeIndex(2)`

# 状态管理（全局/持久化）

> **领域**：状态管理 | **何时加载**：需要跨组件/跨页面共享状态、持久化数据、或 V1/V2 状态管理桥接时

## 状态管理方案选择决策

先定位数据的作用域，再选择对应方案：

```
数据作用域是？
│
├─ 单个组件内部
│   └─ @Local（V2）/ @State（V1）—— 组件私有状态
│
├─ 父子组件之间
│   ├─ 单向：@Param（V2）/ @Prop（V1）
│   ├─ 双向：@Param + @Event（V2）/ @Link（V1）
│   └─ 嵌套对象深度观测：@ObservedV2 + @Trace（V2）/ @Observed + @ObjectLink（V1）
│
├─ 跨多层组件（无直接父子关系）
│   └─ @Provider / @Consumer（V2）/ @Provide / @Consume（V1）
│
├─ 跨页面全局共享
│   ├─ V2 推荐：AppStorageV2.connect() + @Local
│   └─ V1 兼容：AppStorage + @StorageLink / @StorageProp
│
├─ 页面级局部共享
│   ├─ V2 推荐：@ObservedV2 单例 + @Provider / @Consumer
│   └─ V1 兼容：LocalStorage + @LocalStorageLink / @LocalStorageProp
│
└─ 需要持久化到磁盘
    ├─ V2 推荐：PersistenceV2.connect()
    └─ V1 兼容：PersistentStorage（依赖 AppStorage）
```

---

## 方案选择速查

| 场景 | V1方案 | V2方案（推荐） |
|------|--------|---------------|
| 跨页面/跨Ability共享 | AppStorage + @StorageLink/@StorageProp | AppStorageV2.connect() + @Local |
| 页面内组件共享 | LocalStorage + @LocalStorageLink/@LocalStorageProp | @ObservedV2单例 + @Provider/@Consumer |
| 持久化到磁盘 | PersistentStorage（依赖AppStorage） | PersistenceV2.connect()（独立持久化） |
| 系统环境变量 | Environment → AppStorage | UIAbilityContext.config |
| 不涉及UI的数据 | 用户首选项 | 用户首选项 |

---

## AppStorageV2（V2推荐）

类型安全，配合@ObservedV2/@Trace使用，同一key返回同一实例。

```ts
import { AppStorageV2 } from '@kit.ArkUI';

@ObservedV2
class AppConfig {
  @Trace theme: string = 'light';
  @Trace fontSize: number = 14;
}

@Local config: AppConfig = AppStorageV2.connect(AppConfig, 'app_config', () => new AppConfig())!;
// this.config.theme = 'dark' → 全局同步
```

---

## PersistenceV2（V2持久化推荐）

独立持久化，不依赖AppStorage，数据自动序列化到磁盘。

```ts
import { PersistenceV2 } from '@kit.ArkUI';

// 连接模式（配合ViewModel）
@Local vm: VM = PersistenceV2.connect(VM, 'TaskList', () => new VM())!;

// KV模式
let p = new PersistenceV2('app');
p.set('key', 'value');
p.get<string>('key');
p.delete('key');
```

API：`connect(type, key, defaultCreator)` / `remove(key)` / `keys()`

---

## AppStorage（V1）

应用启动时创建单例，与进程绑定，跨UIAbility共享。

```ts
AppStorage.setOrCreate('token', '');
@StorageLink('token') token: string = '';  // 双向
@StorageProp('token') token: string = '';  // 单向（本地修改不回写）
```

API：`setOrCreate` / `get<T>` / `link<T>` / `delete` / `clear`

---

## LocalStorage（V1页面级）

页面级数据共享，可创建多个实例，不同页面隔离。

```ts
let storage = new LocalStorage();
storage.setOrCreate('title', 'Home');
@Entry(storage) @Component
struct Page {
  @LocalStorageLink('title') title: string = '';   // 双向
  @LocalStorageProp('readOnly') readOnly: boolean = false; // 单向
}
```

V2替代：@ObservedV2单例 + @Provider/@Consumer（见 `references/component-decorator.md` D12）

---

## PersistentStorage（V1持久化）

依赖AppStorage，调用顺序：PersistentStorage → AppStorage → Environment

```ts
PersistentStorage.persistProp('theme', 'light');
@StorageLink('theme') theme: string = 'light';
```

---

## makeObserved——普通对象转可观测

将普通对象转为V2可观测对象，配合@Local使用。

```ts
import { makeObserved } from '@kit.ArkUI';
@Local data: PlainModel = makeObserved(new PlainModel());
```

限制：不支持@ObservedV2类、collections类型、@Sendable类、非object/undefined/null

---

## 手动触发更新 API

非UI线程修改状态后需手动刷新UI：

- `applySyncUpdates(target)` — 同步触发
- `flushUpdates(target)` — 异步触发
- `flushUIUpdates()` — 刷新所有UI状态

---

## V1→V2 迁移对照

| V1 | V2 | 说明 |
|----|----|------|
| LocalStorage | @ObservedV2单例 + @Provider/@Consumer | 页面级共享 |
| @LocalStorageLink | @Local + 单例引用 | 双向同步 |
| @LocalStorageProp | @Local + @Monitor | 单向接收 |
| @StorageLink | AppStorageV2.connect + @Local | 全局双向 |
| @StorageProp | @Local + @Monitor | 全局单向 |
| PersistentStorage | PersistenceV2 | 持久化 |
| Environment | UIAbilityContext.config | 系统环境 |

---

## V1/V2 混用桥接

仅旧代码迁移场景使用，新代码应与目标模块现有版本一致。

| 场景 | API |
|---|---|
| V1变量传给V2组件 | `UIUtils.enableV2Compatibility(v1Obj)` |
| V2组件用V1数据 | `UIUtils.enableV2Compatibility(UIUtils.makeV1Observed(data))` |

常见混用错误（编译报错）：
- @ComponentV2 里用 @State → 编译报错
- @Component 里用 @Local → 编译报错
- @ObservedV2 class 中用 @State 装饰属性 → 编译报错
- 不调用 enableV2Compatibility 跨版本传值 → 运行时异常

---

## 状态分层原则

```
全局(AppStorageV2) → 页面(@Provider/@Consumer) → 组件(@Local)
```

1. 跨页面共享用AppStorageV2，不用emitter
2. 不涉及UI的数据用用户首选项，不放AppStorage
3. 持久化只存简单类型，复杂类型慎重
4. 变量类型应与存储中类型一致

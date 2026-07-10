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

类型安全，配合@ObservedV2/@Trace使用，同一key返回同一实例。API 12+，支持主线程多UIAbility实例间状态共享。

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

**connect签名**：`connect(type, key?, defaultCreator)` — 未指定key时用类型名作key；同一key必须connect同类型，否则应用异常。

**使用限制（易踩坑）**：
- **只支持class类型**，不支持基本类型（string/number/boolean）作connect类型（class内可含基本类型属性）
- 不支持 collections.Set/Map
- 不支持 @Sendable
- 不支持非built-in类型（PixelMap、NativePointer、ArrayList等Native类型）
- 仅UI线程使用，不能在其他线程使用

> API：`connect` / `remove(key)` / `keys()`。remove只从AppStorageV2删除，不影响组件中已创建的数据。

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

将普通对象转为V2可观测对象，配合@Local使用。适用于@Trace无法标记的场景（三方包中的class、@Sendable class、interface/JSON.parse匿名对象）。

```ts
import { makeObserved } from '@kit.ArkUI';
@Local data: PlainModel = makeObserved(new PlainModel());
```

**支持类型**：未被@Observed/@ObservedV2装饰的类、Array/Map/Set/Date、**collections.Array/Set/Map**、JSON.parse返回的Object、**@Sendable装饰的类**。

**限制**：
- 不支持undefined/null（返回自身，不做处理）；非Object类型编译拦截报错
- 不支持@ObservedV2/@Observed装饰的类的实例（返回自身，防双重代理）
- 不支持makeObserved封装过的代理数据（返回自身）
- 不能与V1状态变量装饰器（@State/@Prop等）共用，否则运行时异常
- makeObserved仅对入参对象深度观察；若整体重新赋值为不可观察数据，需再次调用makeObserved

> 注意区分：`makeV1Observed`（API19+，V1→V2桥接用）不支持collections类型和@Sendable类；`makeObserved` 则**支持**这两者。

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

---

## V1/V2 混用桥接（行为卡详解）

存量 V1 代码引入 V2 组件、V2 新代码引用 V1 组件库、V1→V2 渐进迁移过程中。跨版本传值时状态不同步、编译报错。

### 机制(来源:state-management-mixed-scenario-development.md)

#### 1. API 19 前后差异

| 能力 | API 19 前 | API 19+ |
|---|---|---|
| V1→V2 简单类型 | ✅ @Param 直接接收 | ✅ 不变 |
| V1→V2 @Observed class | ❌ 编译报错,需桥接组件 | ✅ `enableV2Compatibility` 直接传递 |
| V1→V2 @ObservedV2+@Trace class | 去掉 V1 装饰器作为普通变量传递 | 不变（普通变量传递，@Trace 提供观察能力） |
| V1→V2 内置类型(Array) | ❌ 编译报错 | `makeV1Observed` + `enableV2Compatibility` |
| 新增接口 | 无 | `enableV2Compatibility`、`makeV1Observed` |

#### 2. V1→V2 数据传递约束(API 19 前)

- **简单类型**(boolean/number/string/null/undefined):V1 `@State` → V2 `@Param` ✅
- **@Observed class**:V1 `@State` → V2 `@Param` ❌(编译报错)→ 需桥接组件
- **@ObservedV2+@Trace class**:V1 中作为**普通变量**(不加 @State)→ V2 `@Param` ✅
- **内置类型(Array/Map/Set)**:V1 `@State` → V2 `@Param` ❌ → 去掉装饰器作为普通变量,V2 无法观测变化

#### 3. V2→V1 数据传递约束

- V2 `@Local` → V1 `@Prop`/`@Link`:简单类型可直接传递
- 复杂类型需桥接组件或迁移为统一版本

#### 4. 桥接组件模式

V1 @Observed class 无法直接传给 V2 @Param,通过**桥接组件**中转:
1. 定义 V2 单例(@ObservedV2 + @Trace)
2. V1 用 @Watch 监听变化,同步到 V2 单例
3. V2 组件使用单例

### 推断现象(从机制逻辑推导)

#### 现象一:V1 传 @Observed class 给 V2 @Param,编译报错

```typescript
// V1
@Observed
class Product { name: string = '' }

@Component
struct V1Parent {
  @State product: Product = new Product()
  build() {
    V2Child({ product: this.product })   // ❌ V1 @State 的 @Observed class 传给 V2
  }
}

// V2
@ComponentV2
struct V2Child {
  @Param product: Product = new Product()   // ❌ 编译报错
}
```

**推导链:**
1. V1 `@State` 装饰的 `@Observed` class → 传给 V2 `@Param`
2. API 19 前:编译报错(V1 装饰器的 class 不能直接传给 V2)
3. **真机现象:编译失败**

#### 现象二:V1 传数组给 V2,数组变化不刷新

```typescript
@Component
struct V1Parent {
  @State ratings: number[] = [1, 2, 3]   // V1 @State 数组
  build() {
    V2Child({ ratings: this.ratings })   // 去掉 @State 作为普通变量传递
  }
}

@ComponentV2
struct V2Child {
  @Param ratings: number[] = []   // 接收到普通数组
  build() {
    Repeat(this.ratings)...
  }
}
```

**推导链:**
1. V1 中 ratings 去掉 @State → 作为普通变量传给 V2 @Param
2. V2 @Param 接收到数组,但数组不是 @Trace → 变化不可观测
3. V1 中 push 新元素 → V2 不知道数组变了 → 不刷新
4. **真机现象:数组变化后 V2 子组件列表不更新**

#### 现象三:V2 @Local 传给 V1 @Link

```typescript
@ComponentV2
struct V2Parent {
  @Local count: number = 0
  build() {
    V1Child({ count: this.count })   // V2 @Local 传给 V1
  }
}

@Component
struct V1Child {
  @Link count: number   // V1 @Link
  build() { Text(`${this.count}`) }
}
```

**推导链:**
1. V2 `@Local` → V1 `@Link`
2. 简单类型(number)可直接传递 ✅
3. V1 修改 count(@Link 允许) → 同步回 V2
4. **真机现象:正常工作(简单类型跨版本传递通常 OK)**

### 正确写法

#### 场景一:API 19+ 用 enableV2Compatibility

```typescript
// API 19+
// V1 父组件
@Observed
class Product { name: string = '' }

@Component
struct V1Parent {
  @State product: Product = new Product()
  build() {
    V2Child({ product: this.product })
  }
}

// V2 子组件
@ComponentV2
struct V2Child {
  @Param product: Product = new Product()
  build() { Text(this.product.name) }
}

// 在 EntryAbility 中启用兼容
enableV2Compatibility(Product)   // ✅ API 19+
```

#### 场景二:API 19 前用桥接组件

```typescript
// V2 单例
@ObservedV2
class ProductV2 {
  @Trace name: string = ''
}
const productV2Singleton = new ProductV2()

// V1 父组件
@Component
struct V1Parent {
  @State @Watch('syncToV2') product: Product = new Product()
  
  syncToV2() {
    productV2Singleton.name = this.product.name   // ✅ 同步到 V2 单例
  }
  
  build() { V2Child() }
}

// V2 子组件(使用单例)
@ComponentV2
struct V2Child {
  product: ProductV2 = productV2Singleton   // ✅ 直接引用单例
  build() { Text(this.product.name) }
}
```

#### 场景三:@ObservedV2 class 作为普通变量传递

```typescript
// V2 数据类(无需 V1 装饰器)
@ObservedV2
class AuthorDetail {
  @Trace name: string = ''
}

// V1 父组件
@Component
struct V1Parent {
  // ✅ 作为普通变量(不加 @State),V1 修改时需手动触发
  authorDetail: AuthorDetail = new AuthorDetail()
  build() {
    V2Child({ authorDetail: this.authorDetail })   // ✅ @Trace 可被 V2 观测
  }
}

// V2 子组件
@ComponentV2
struct V2Child {
  @Param authorDetail: AuthorDetail = new AuthorDetail()
  build() { Text(this.authorDetail.name) }
}
```

#### 场景四:优先迁移而非混用

```typescript
// ✅ 最佳方案:把 V1 组件迁移为 V2,避免混用
@ComponentV2
struct MigratedParent {
  @Local product: Product = new Product()
  build() {
    V2Child({ product: this.product })
  }
}
```

### 决策树

```
V1/V2 需要跨版本传值吗?
│
├─ 能否迁移为统一版本? → 是:优先迁移(最佳方案)
│
├─ V1→V2 简单类型(number/string/boolean)
│   └─ 直接 @Param 接收,无限制
│
├─ V1→V2 @ObservedV2+@Trace class
│   └─ V1 中作为普通变量(不加 @State)→ V2 @Param,@Trace 可观测
│
├─ V1→V2 @Observed class
│   ├─ API 19+ → enableV2Compatibility(class)
│   └─ API 19 前 → 桥接组件(V1 @Watch → V2 单例 → V2 组件)
│
├─ V1→V2 内置类型(Array/Map)
│   ├─ API 19+ → makeV1Observed + enableV2Compatibility
│   └─ API 19 前 → 去掉装饰器,V2 无法观测变化(整体赋值刷新)
│
└─ V2→V1 → 简单类型通常可直接传递,复杂类型建议迁移
```

### 速查清单

| 传递类型 | V1→V2(API19前) | V1→V2(API19+) | 建议 |
|---|---|---|---|
| 简单类型 | ✅ @Param | ✅ @Param | 无限制 |
| @ObservedV2+@Trace | 普通变量→@Param | 普通变量→@Param（@Trace 提供观察） | V1 不加 @State，enableV2Compatibility 不适用 |
| @Observed class | ❌ 需桥接 | ✅ enableV2Compatibility | 桥接或迁移 |
| Array/Map | ❌ 不可观测 | makeV1Observed | 整体赋值刷新 |
| 最佳方案 | — | — | **迁移为统一版本** |

# WeatherApp 逻辑架构设计经验（Design Experience）

> 本文档用于沉淀 WeatherApp（Android → HarmonyOS Cangjie 迁移）在**逻辑层设计**上的经验，供 `logic-context-builder` 及下游 `logic-coder` 在生成/消费 design 上下文时参考。

## 文档定位

- **不是** WeatherApp 的完整需求规格（那是 spec 的职责）
- **不是** 字段级 schema 映射表（那是 schema mapping 附录的职责）
- **是** 一份「架构意图」的经验沉淀：记录 WeatherApp 在逻辑层采用了哪些**抽象边界、聚合边界、状态域划分、稳定转换步骤**

> **阅读顺序建议**：先读《核心设计模式》理解 WeatherApp 采用了哪些架构意图；再读《源端 → 目标端翻译指引》理解每个意图在 Cangjie/HarmonyOS 上应如何落地、哪些是必须守住的不变式、哪些机制交给 coder 自行决定。凡两处冲突，**以翻译指引为准**（正文模式描述基于 Android 源端书写，翻译指引已修正若干源端特有的表述）。

## 核心设计模式

### 1. Source Schema as Domain Contract（源 Schema 即领域契约）

源端的 protobuf 不应被理解为"目标端也要有 protobuf"，而应被理解为一种 **domain contract extraction pattern**：源项目用 schema 文件把业务数据边界固化下来。迁移时要提取的是这个 contract，而不是字段实现技术。

**设计含义：**
- schema 是 WeatherApp 的业务数据契约来源
- protobuf 是源端实现机制，可替换
- 目标端应建立等价的领域契约
- 字段明细放在附录或 schema mapping 表，不作为 design 正文主体

**辅助 DSL：**
```
SourceSchema<Protobuf> -> DomainContract -> TargetContract
```

**参考：** `datastore.proto:9-11`，`days_forecast.proto:9-11`，`day_forecast.proto:14-31`

> ▸ **目标端载体见翻译指引 T1**：契约用 Cangjie `class`（实现 Json 序列化）承   载，**不是** 裸 JSON Schema；JSON 仅作存储格式。proto 的价值一半在生成的强类型 class 参与编译，用 class 才是真正等价。

### 2. Cache Aggregate Pattern（缓存聚合模式）

WeatherApp 的缓存不是任意 key-value，而是一个 **aggregate root**。它把地点状态和天气状态作为一个业务快照保存。这里的设计重点不是有哪些字段，而是"缓存以聚合快照为单位"。

**设计含义：**
- 缓存写入和读取围绕一个根聚合
- 根聚合内部包含多个子状态
- 迁移后仍应保留聚合边界
- 不应把缓存拆成互不相关的零散存储，除非明确重构

**辅助 DSL：**
```
aggregate CacheSnapshot {
    part settings;   // 位置状态（coord + name）
    part forecast;   // 天气快照
}
```

> ▸ 源端聚合根 `DataStoreProto = settings + forecast`。注意 `settings` 实为**位置状态**（`locationCoord` + `locationName`），非"单位偏好"。DSL 命名以源端符号为准，避免与状态域分离（§7）混淆。目标端持久化见翻译指引 **T2**。

**参考：** `datastore.proto:9-11`，`settings_app.proto:8-10`，`ProtoDataStoreRepository.java:38-45`

### 3. External Source Adapter Pattern（外部源适配器模式）

WeatherApp 同时依赖天气数据源、地点数据源、位置数据源。源项目没有让上层直接绑定这些外部来源，而是通过业务能力边界进行隔离。这是典型的 **adapter / port boundary**。

**设计含义：**
- 外部天气服务是一个可替换数据源
- 外部地点服务是一个可替换数据源
- 设备位置能力是一个可替换数据源
- 上层依赖业务能力，不依赖具体外部协议
- 迁移时应为目标端重新实现 adapter，而不是把外部调用散落到页面逻辑里

**辅助 DSL：**
```
port WeatherSource;   // 真实符号：WeatherClient
port PlaceSource;     // 真实符号：GeoLocationClient
port LocationSource;  // 真实符号：LocationProvider

adapter OpenMeteo -> WeatherSource;       // OpenMeteoClient
adapter GeoNames -> PlaceSource;          // GeoNamesClient
adapter DeviceLocation -> LocationSource; // FusedLocationProvider
```

**参考：** `WeatherForecastRepository.java:26-38`，`DataModule.java:28-50`

> ▸ 目标端接口 + 实现见翻译指引 **T3**（`interface` + `class <: I`，无 DI 框架）。

### 4. Repository as Composition Boundary（仓库作为组合边界）

WeatherApp 有一个组合层负责协调天气、地点、位置、缓存。它不是单纯的数据访问对象，而是 **composition boundary**：把多个能力组合成应用可用的业务操作。

**设计含义：**
- 页面层不直接组合多个外部来源
- 外部来源和本地存储在一个业务边界内被编排
- 迁移时应保留"组合层"，即使目标端命名不同

**辅助 DSL：**
```
composition WeatherAppData {
    uses WeatherSource;
    uses PlaceSource;
    uses LocationSource;
    uses CacheStore;   // 源端经全局单例 ProtoDataStoreRepository.INSTANCE 接入，非构造注入
}
```

**参考：** `WeatherForecastRepository.java:26-105`

> ▸ 组合层的**接入机制**（构造注入 vs 全局单例）是实现决策，见翻译指引 **T4**，不进本 design；design 只锁初始化时序不变式（T8）。

### 5. Coordinate as Correlation Key（坐标作为关联键）

WeatherApp 用坐标把多个业务来源关联起来：天气数据、地点名称、搜索选择、当前位置都围绕坐标发生。这不是字段问题，而是一个 **correlation key design**。

**设计含义：**
- 坐标是跨数据源的关联键
- 搜索结果、设备定位、缓存恢复都会汇入同一个位置状态
- 天气获取和地点反查通过同一个坐标关联
- 迁移时应显式保留"坐标作为关联核心"的设计

**辅助 DSL：**
```
correlation_key Coordinate {
    joins weather_forecast;
    joins place_name;
    updated_by device_location;
    updated_by search_selection;
    restored_from cache;
}
```

**参考：** `FusedLocationProvider.java:30-80`，`MainViewModel.java:182-199`，`SearchMenuFragment.java:58-64`

> ▸ 目标端建模为**值对象**见翻译指引 **T7**（用 `struct`，值语义 + 相等性）。

### 6. Normalization Pipeline Pattern（归一化管线模式）

WeatherApp 不让远程时间序列直接进入应用状态，而是先通过归一化管线，把外部原始数据变成应用自己的天气快照。这是 **anti-corruption / normalization pipeline**。

**设计含义：**
- 外部 API 响应不是内部模型
- 时间序列数据需要被裁剪、聚合、派生
- 归一化后才进入缓存和状态传播
- 迁移时应把这条管线作为独立逻辑保留

**辅助 DSL：**
```
pipeline WeatherNormalization {
    input RawWeatherTimeline;
    step select_current_time_window;
    step derive_current_conditions;
    step derive_hourly_forecast;
    step derive_weekly_forecast;
    step derive_change_indicators;
    output ForecastSnapshot;
}
```

**参考：** `OpenMeteoClient.java:161-206`，`OpenMeteoClient.java:216-218`，`OpenMeteoClient.java:390-406`

> ▸ 目标端保持为纯函数步骤、独立于 ArkUI，见翻译指引 **T8**。

### 7. Preference State Separation（偏好状态分离）

WeatherApp 存在多个生命周期不同的状态域，应保持分离。这是 **state domain separation**，不是字段列表。

**设计含义：**
- 用户偏好（单位选择）影响请求参数与归一化转换
- 业务缓存保存当前业务快照（位置 + 天气）
- 不同状态域生命周期不同，不应混成一个存储单元

**辅助 DSL：**
```
state_domain UnitPreferences;   // 温度/风速/气压单位
state_domain LocationState;     // 坐标 + 地点名
state_domain ForecastSnapshot;  // 天气快照

UnitPreferences influences WeatherNormalization;
```

**参考：** `root_preferences.xml:1-35`，`OpenMeteoClient.java:63-65`，`settings_app.proto:8-10`

> ▸ **重要修正**：源端**单位偏好**并未持久化到 DataStore，而是活在 `OpenMeteoClient` 的内存字段（`temperatureUnit/speedUnit/pressureUnit`，`OpenMeteoClient.java:63-65`）——改了重启即丢，这是源端**缺陷**。DataStore 的 `settings` 存的是**位置状态**，不是偏好。因此实际是**三段**状态域，目标端应按访问模式分别落地并**修正单位偏好无持久层**的缺陷。详见翻译指引 **T5**。

### 8. Derived Metric Pattern（派生指标模式）

WeatherApp 的部分天气指标不是单纯外部字段，而是经过"当前值 + 历史比较 + 趋势归类"的派生模型。这是 **derived metric pattern**。

**设计含义：**
- 指标模型包含派生结果
- 趋势不是展示层临时判断，而是数据归一化阶段产物
- 迁移时应保留派生指标的生成位置和数据边界

**辅助 DSL：**
```
derived_metric WeatherMetric {
    from current_value;
    compare previous_value;   // 源端为 index 与 index-24（24 小时前）比较
    classify trend;
}
```

> ▸ 真正的派生比较（cur vs cur-24h）在 `OpenMeteoClient.java:298-328`（`getWindSpeed/getPressure/getUvIndex/getPrecipitationChance`）；`ChangeIndicator` 仅是**符号 → 图标**的最后映射。目标端趋势建模见翻译指引 **T6**（ADT enum）。

**参考：** `OpenMeteoClient.java:298-328`，`ChangeIndicator.java:8-20`

---

# 源端 → 目标端翻译指引（Cangjie / HarmonyOS）

> **本节是本文件的核心可执行部分。** 它把上面每个"架构意图"翻译到目标端，逐概念分析 **Android/Java 源端** 与 **Cangjie/HarmonyOS 目标端** 的机制差异，并明确划分：
> - **不变式（Invariant）**：跨实现稳定、**必须守住**的设计意图，写进 design.md；
> - **自由机制（Free Mechanism）**：可替换的实现选择，**交给 coder** 按上下文（是否测试、是否引框架、访问模式）自行决定，**不写进 design.md**。
>
> 目的：指导 `logic-coder` 写出**符合 HarmonyOS 规范与习惯**的 Cangjie 类，而非把 Android 机制（proto、Hilt、RxJava、`R.drawable`、Java `null`）机械搬运过来。
>
> 下述所有 Cangjie/HarmonyOS API 均来自 CangjieSkills 文档核实（stdx JSON/序列化、`ArkData` 用户首选项、struct/class 语义、enum ADT、Option）。

## 总原则：为什么源端与目标端会"不同"

源端是 **JVM + 注解处理器 + 代码生成 + RxJava** 的组合：proto 生成类、Hilt 生成对象图、DataStore 提供类型化原子存储、RxJava 提供响应式流。这些**都是机制**，Cangjie/HarmonyOS 没有对等物，但它们服务的**意图**（类型安全契约、依赖隔离、聚合原子存储、变更传播）在目标端一样成立，只是要用不同机制实现。翻译的纪律是：**认出意图，换掉机制，守住不变式。**

一个贯穿全篇的语义分水岭是 Cangjie 的 **值类型 vs 引用类型**：

| 维度 | `struct`（值类型） | `class`（引用类型） |
|------|------------------|-------------------|
| 赋值/传参 | **复制副本**，改副本不影响原值 | 传引用，共享同一实例 |
| 可变 | 需 `mut func` 才能原地改；`let` 变量不可调 `mut` | 实例函数即可改成员 |
| 递归/自引用 | **禁止**（编译错误） | 允许 |
| 适用 | 小的、不可变的**值对象**（关联键、坐标、度量值） | **领域契约聚合**、有身份、被跨层共享/传递 |

这条分水岭决定了后面每个概念该用 `class` 还是 `struct`。

---

## T1. 领域契约的载体：proto 生成类 → Cangjie `class`（不是 JSON Schema）

| | 源端（Android/Java） | 目标端（Cangjie/HarmonyOS） |
|---|---|---|
| 机制 | `.proto` → 生成 Java class，契约靠**生成类参与编译** | 手写 Cangjie `class`，实现 JSON 序列化接口 |
| 空值 | Java `null`（proto 可空字段，如 `TemperatureProto` 传 `null`） | `Option<T>` / `?T`，`Some/None` 模式匹配 |
| 序列化 | protobuf 二进制 / FlatBuffers | `JsonSerializable`/`JsonDeserializable<T>`（`stdx.encoding.json.stream`）或 `Serializable<T>` + `DataModel`（`stdx.serialization`） |

**为什么用 `class` 而非 JSON Schema**：proto 的价值一半在 schema 文本、一半在**生成的强类型类参与编译**。JSON Schema 是旁挂文件，改了不报错，契约与代码不联动。Cangjie `class` 让字段改动**编译期报错**，IDE 可导航重构——这才是 proto 的真正等价物。JSON 只是**存储格式**，由序列化接口承载，不承载契约。

**为什么是 `class` 而非 `struct`**：领域契约聚合会被跨层传递、内部嵌套子消息（`DayForecastProto` 含多个 `TemperatureProto`）、可能被共享引用——需要引用语义；且 `struct` **禁止递归/相互引用**，对象图不安全。小的不可变关联键才用 `struct`（见 T7）。

**惯用法（流式 JSON，推荐用于契约对象）：**
```cangjie
import stdx.encoding.json.stream.*

// 领域契约：天气快照聚合根
public class ForecastSnapshot <: JsonSerializable & JsonDeserializable<ForecastSnapshot> {
    public var dayForecast: DayForecast = DayForecast()
    public var weekTempForecast: ArrayList<Temperature> = ArrayList<Temperature>()

    public init() {}

    public func toJson(w: JsonWriter): Unit {
        w.startObject()
        w.writeName("dayForecast").writeValue(dayForecast)
        w.writeName("weekTempForecast").writeValue(weekTempForecast)  // 内置支持 ArrayList<T>
        w.endObject()
    }

    public static func fromJson(r: JsonReader): ForecastSnapshot {
        let s = ForecastSnapshot()
        r.startObject()
        while (let Some(t) <- r.peek()) {
            if (t == EndObject) { break }
            match (r.readName()) {
                case "dayForecast" => s.dayForecast = r.readValue<DayForecast>()
                case "weekTempForecast" => s.weekTempForecast = r.readValue<ArrayList<Temperature>>()
                case _ => r.skip()
            }
        }
        r.endObject()
        return s
    }
}
```
可空字段用 `Option<T>`（`readValue<T>()` 内置支持 `Option<T>`）：`public var iconId: ?Int64 = None`。

- **不变式**：契约字段集合、字段可空性语义、聚合嵌套结构。
- **自由**：序列化实现路线（`json.stream` vs `serialization.DataModel`）、字段命名风格。
- **别搬运**：不要保留 protobuf/FlatBuffers 依赖；不要用裸 `null`。

---

## T2. 聚合快照的持久化：`DataStore<Proto>` → 用户首选项 / KV / RDB（按访问模式选）

| | 源端 | 目标端 |
|---|---|---|
| 机制 | `RxDataStore<DataStoreProto>`：类型化、`updateDataAsync` **整体原子变换**、`data()` 响应式 Flow | HarmonyOS `ArkData`：用户首选项 / 键值库 / 关系库，三选一 |
| 原子性 | 对整个类型对象原子变换 | 用户首选项 = `put`(写内存) + `flush`(落盘) 两步 |
| 变更传播 | RxJava `Flowable`（`getFlowLocationCoord`，`distinctUntilChanged`） | `on(PreferencesEvent.PreferencesChange, cb)` 回调，或 ArkUI `@StorageLink` 绑定 UI |

**选型判据 = 访问模式**（源端强制用 proto 聚合，目标端应择优）：

| 访问模式 | 目标端选择 | 依据 |
|---|---|---|
| 整存整取的快照（forecast、location） | **用户首选项 Preferences**：把聚合序列化为 JSON 字符串，`put(key, StringData(json))` + `flush()` | 全量载入内存、快、适合配置/快照；官方定位"不适合大量数据" |
| 需跨设备/版本兼容、松散 KV | 键值型数据库 KV-Store | 分布式友好 |
| 需按字段查询 / 关系 / SQL | 关系型数据库 RelationalStore | 行列存储、增删改查 |

`ForecastSnapshot` 是**只整存整取的 blob、无查询需求** → 选用户首选项/KV，**不要上 RDB**（过度设计）。

**惯用法（用户首选项存序列化聚合）：**
```cangjie
import kit.ArkData.*

// 写：聚合 → JSON 字符串 → 一个 key 整体存
prefs.put("forecast_snapshot", PreferencesValueType.StringData(snapshot.toJsonString()))
prefs.flush()   // 关键：put 只入内存缓存，flush 才落盘

// 读：取出字符串 → 反序列化 → 恢复聚合
let v = prefs.get("forecast_snapshot", PreferencesValueType.StringData(""))
match (v) {
    case PreferencesValueType.StringData(s) where s != "" => restore(s)
    case _ => ()   // 无缓存，走首次拉取
}
```

- **不变式**：**聚合边界** —— 一个 key 存一份完整快照，读写以快照为单位；写后可持久、读可恢复。
- **自由**：用户首选项 vs KV vs RDB；序列化格式；用回调订阅还是 `@StorageLink`。
- **易错点**：不要把聚合**拆成多个 key** 分散存（破坏聚合原子性）；不要忘记 `flush()`（源端 `updateDataAsync` 自动落盘，目标端需显式 flush）。

---

## T3. 端口/适配器：`interface` + Hilt `@Provides` → `interface` + `class <: I`（手动装配）

| | 源端 | 目标端 |
|---|---|---|
| 抽象 | Java `interface` | Cangjie `interface`（成员隐式 `public`） |
| 实现 | `class X implements I` | `class OpenMeteoClient <: WeatherClient` |
| 装配 | Hilt `@Module/@Provides/@Singleton` 自动生成 | **无 DI 框架**，在入口 Ability 手写装配（或工厂对象集中 `new`） |

CangjieSkills 全库无 `@Inject/@Component/IoC 容器`，源端 `DataModule` 的注解装配在目标端**没有等价物**，必须手写。

**惯用法：**
```cangjie
public interface WeatherSource {
    func fetchForecast(lat: Float64, lon: Float64): ForecastSnapshot
}
public class OpenMeteoAdapter <: WeatherSource {
    public func fetchForecast(lat: Float64, lon: Float64): ForecastSnapshot { /* 归一化管线 */ }
}
```

- **不变式**：上层依赖 port 接口、不依赖具体外部协议；每个外部源一个 port。
- **自由**：装配位置、是否引入工厂对象。

---

## T4. 组合边界 & DI：Hilt 构造注入 → 手动构造注入 **或** 全局单例（coder 定，不进 design）

| | 源端 | 目标端 |
|---|---|---|
| 机制 | Hilt 构造注入，注解自动生成对象图 | 无框架。两条路（下） |

- **路线 A — 构造注入 + 接口多态**（利于测试）：`class Repo { init(let w: WeatherSource, let p: PlaceSource, let l: LocationSource) {} }`，配 `std` mock 框架对接口打桩做解耦单测（mock 框架文档明确支持 "dependency injection patterns"）。装配在入口 Ability 手写。
- **路线 B — 全局单例**：Cangjie 顶层 `let` 或类 `static let` + `private init()` 即进程级单例；对"应用级唯一的缓存/客户端"语义匹配，省掉手写装配。

**选择依据**（是否引测试、是否引框架）属**实现决策**，因目标端无 DI 框架、手动注入有成本，取舍随上下文变化 → **不写进 design.md**。design 只锁 T8 的初始化时序不变式。

> design.md 该写的（机制无关）：
> ```
> invariant Store.initialized_before_access;
> ```

---

## T5. 状态域分离：三段状态域，各按访问模式独立落地

源端状态分布**不统一、且有缺陷**，目标端应重整为清晰的三段：

| 状态域 | 源端现状 | 目标端落地 | 说明 |
|---|---|---|---|
| `UnitPreferences`（温度/风速/气压单位） | 活在 `OpenMeteoClient` 内存字段（`:63-65`），**改了重启即丢** | **用户首选项**：`put` 单位枚举值 + `flush` | 修正源端"无持久层"缺陷。单位用 ADT enum（T6） |
| `LocationState`（坐标 + 地点名） | `DataStore.settings` | 用户首选项存一个序列化对象 | 源端 §2 聚合的 `settings` 部分 |
| `ForecastSnapshot`（天气快照） | `DataStore.forecast` | 用户首选项/KV 存序列化快照（T2） | 整存整取 |

- **不变式**：三域**生命周期不同，不得混为一个存储单元**；`UnitPreferences` 影响请求参数与归一化。
- **自由**：各域具体存储介质。
- **关键修正**：原《模式 7》把 `settings` 当"偏好域"是错的——`settings` 是位置状态；真正的单位偏好在 client 内存、**无持久层**。目标端要主动补上这个持久化，而非照搬源端的将就。

---

## T6. 派生指标/趋势：Java int-enum → Cangjie **ADT enum** + 模式匹配

| | 源端 | 目标端 |
|---|---|---|
| 趋势建模 | `ChangeIndicator` enum，携带 `int iconId`（`R.drawable.*`），静态方法按符号返回图标 | Cangjie `enum` 是**代数数据类型**（可带关联值），趋势建模为纯语义 enum，分类用模式匹配 |
| 派生位置 | 比较逻辑（cur vs cur-24h）在 `OpenMeteoClient`；enum 只做符号→图标映射 | 派生保留在**归一化层**；enum 只表达趋势语义 |

**惯用法：**
```cangjie
public enum Trend { Up | Down | Unchanged }

func classifyTrend(diff: Int64): Trend {
    if (diff > 0) { Trend.Up }
    else if (diff < 0) { Trend.Down }
    else { Trend.Unchanged }
}
```
图标映射是**展示层**关注点，放到 UI 层按目标端资源机制处理，**不要把 `R.drawable` 带进逻辑层 enum**（Cangjie/ArkUI 资源引用机制与 Android 不同）。

- **不变式**：趋势是**归一化阶段产物**、派生位置在数据层而非 UI 层。
- **自由**：enum 是否额外携带展示信息（建议不带，保持逻辑层纯净）。
- **借鉴目标端习惯**：HarmonyOS 用户首选项的 `PreferencesValueType.StringData(x)` 本身就是带关联值的 ADT enum——目标端生态偏好用 enum + 模式匹配表达"带数据的状态/选择"，趋势、单位、模式都应如此。

---

## T7. 关联键（坐标）：值对象 → `struct`（值语义）

| | 源端 | 目标端 |
|---|---|---|
| 类型 | `LocationCoordProto`（生成类，引用类型） | Cangjie `struct Coordinate`（**值类型**） |
| 相等 | `distinctUntilChanged`：`lat==lat && lon==lon`（`ProtoDataStoreRepository.java:97-98`） | struct 值语义 + 显式相等判断 |

坐标是**小的、不可变的关联键**，天生适合值语义：赋值即复制、无身份、按值比较。用 `struct` 而非 `class`。

**惯用法：**
```cangjie
public struct Coordinate {
    public Coordinate(let latitude: Float64, let longitude: Float64) {}

    public func sameAs(o: Coordinate): Bool {
        this.latitude == o.latitude && this.longitude == o.longitude
    }
}
```

- **不变式**：坐标作为**跨数据源关联键**；相等性语义（决定"位置是否变化 → 是否重新拉取"）。
- **自由**：是否引入精度容差比较。
- **对比 T1**：契约聚合用 `class`（引用、可共享、可嵌套），关联键用 `struct`（值、不可变）——这是 Cangjie 值/引用分水岭在本项目的直接体现。

---

## T8. 归一化管线 & 初始化时序不变式

**归一化管线**：保持为一串**纯函数步骤**（裁剪时间窗 → 派生当前 → 逐时 → 周 → 变化指标），是 anti-corruption 层，**独立于 ArkUI**。源端的 RxJava 异步（`Single/Maybe`）在目标端换成 Cangjie 并发/回调即可，但**步骤逻辑与顺序不变**。

**初始化时序不变式**（跨机制、**必须写进 design**）：

| | 源端 | 目标端 |
|---|---|---|
| 现象 | `ProtoDataStoreRepository.dataStore` 可空、`@Setter`；App 启动 `setDataStore`，漏设则**静默 NPE** | `var dataStore: Option<Preferences> = None`；入口 Ability `onWindowStageCreate` 里 `getPreferences` 赋值 |
| 访问保护 | 无（裸调用 `dataStore.updateDataAsync`） | `dataStore.getOrThrow()` —— 未初始化即**显式抛异常** |

目标端反而**更安全**：不变式被**类型（`Option`）+ 运行时（`getOrThrow`）双重标注**，把源端的隐性 NPE 变成显式失败。这正是"守住不变式"在目标端的自然表达。

**design.md 写法（机制无关）：**
```
invariant Store.initialized_before_access;
// 持久化句柄/对象图在首次读写前完成绑定；初始化收敛到入口 Ability 单一位置。
// 接入机制（构造注入 / 全局单例）由实现按测试需求选择。
```

- **不变式**：Store 句柄先初始化后访问；初始化收敛到单一位置（入口 Ability）。
- **自由**：单例 or 构造注入（见 T4）；异步用回调 or 并发原语。

---

## 给 logic-coder 的落地清单（Checklist）

写 HarmonyOS 规范的 Cangjie 类时，逐项对照：

1. **契约用 `class`** 实现 `JsonSerializable`/`JsonDeserializable<T>`；可空字段用 `Option<T>` / `?T`，**杜绝裸 null**。（T1）
2. **关联键/小值对象用 `struct`**（值语义 + 相等判断），区别于契约聚合。（T7）
3. **趋势/单位/模式用 ADT `enum` + 模式匹配**；不把 `R.drawable` 等展示资源带入逻辑层 enum。（T6）
4. **聚合按 key 整存整取**：序列化为 JSON 字符串，`put(...StringData)` + **`flush()`**；选用户首选项/KV，别拆多 key、别滥用 RDB。（T2）
5. **三状态域分开存**（单位偏好 / 位置 / 天气快照），并**补上源端缺失的单位偏好持久化**。（T5）
6. **外部源用 `interface` + `class <: I`**，装配在入口 Ability 手写；无 DI 框架。（T3）
7. **Store 句柄用 `Option` + `getOrThrow()`**，初始化收敛到入口 Ability；这是必须守住的时序不变式。（T8）
8. **归一化管线保持纯函数、独立于 ArkUI**；RxJava → Cangjie 并发，步骤逻辑不变。（T8）
9. **不搬运源端机制**：proto、Hilt 注解、FlatBuffers、RxJava 类型、`R.drawable`、Java `null` 一律换成目标端等价物。

---

## 附录：Schema Mapping（可选）

> design 正文不含字段明细，字段级映射统一放在此附录，供 logic-coder 消费时按需展开。

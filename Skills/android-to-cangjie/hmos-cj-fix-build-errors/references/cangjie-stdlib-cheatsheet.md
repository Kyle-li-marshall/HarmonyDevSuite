# Cangjie Standard Library Cheatsheet

Quick API reference for build-fixer. All content extracted from Cangjie standard library documentation.

---

## Import Path Index

| Symbol | Import |
|--------|--------|
| `ArrayList` | `import std.collection.ArrayList` |
| `HashMap` | `import std.collection.HashMap` |
| `HashSet` | `import std.collection.HashSet` |
| `DateTime`, `Month`, `DayOfWeek`, `TimeZone` | `import std.time.*` |
| `Path`, `File`, `Directory`, `FileInfo` | `import std.fs.*` |
| `Int64.parse`, `Float64.parse`, `Int64.tryParse` | `import std.convert.*` |
| `Parsable` | `import std.convert.Parsable` |
| `println`, `print`, `eprintln` | `import std.stdio.*` (or `std.io.*`) |
| `Random` | `import std.random.Random` |
| `Regex` | `import std.regex.Regex` |
| `Mutex`, `AtomicInt64`, `synchronized` | `import std.sync.*` |
| `JsonObject`, `JsonValue`, `JsonArray`, `JsonInt` | `import stdx.encoding.json.*` |
| `Hilog` | `import kit.PerformanceAnalysisKit.Hilog` |
| `Logger`, `LoggerFactory` | `import stdx.log.*` |

## Common Import Mistakes

When converting Android code to Cangjie, avoid these incorrect imports. The
`ohos.*` namespace is split: platform kits use `kit.*`, but ArkUI decorators,
components, and routing keep `ohos.*`.

| ❌ Wrong Import | ✅ Correct Import | Notes |
|---|---|---|
| `import ohos.abilityAccessCtrl.*` | `import kit.AbilityKit.*` | AbilityKit for permission access, UIAbility, AbilityStage, Want |
| `import ohos.app.ability.*` | `import kit.AbilityKit.*` | Same — abilities live in AbilityKit |
| `import ohos.bundle.*` | `import kit.BundleKit.*` | Bundle management |
| `import ohos.location.*` | `import kit.LocationKit.*` | Location services |
| `import ohos.net.http.*` | `import kit.NetworkKit.*` | HTTP networking |
| `import ohos.data.preferences.*` | `import kit.DataStorageKit.*` | Preferences/DataStore |
| `import ohos.connection.*` | `import kit.ConnectionKit.*` | IPC / remote connection |
| `import ohos.multimedia.*` | `import kit.MultimediaKit.*` | Audio/video/image codec, media player/recorder |
| `import ohos.notification.*` | `import kit.NotificationKit.*` | User notifications |
| `import ohos.data.relationalDatabase.*` | `import kit.ArkDataKit.*` | Relational DB (SQLite-like); distributedData → also ArkDataKit |
| `import ohos.permission.*` | (no import) | Permission **constants** (e.g. `ohos.permission.INTERNET`) are declared in `module.json5` `requestPermissions` — **not an import path**. Runtime permission *checks* (verifyAccessToken) go via `kit.AbilityKit` (abilityAccessCtrl) |
| `import ohos.window.*` | `import kit.WindowKit.*` | Window management (WindowStage, window properties) |
| `import ohos.raf.*` | `import kit.RawFileKit.*` | Rawfile resource access (rawfile/ assets) |
| `import ohos.hilog.*` | `import kit.PerformanceAnalysisKit.Hilog` | Hilog logging — note the kit path, not `ohos.hilog` |
| `import ohos.base.*` | `import ohos.base.*` | **Correct — base primitives stay `ohos.*`** |
| `import ohos.state_macro_manage.*` | `import ohos.state_macro_manage.*` | **Correct — ArkUI decorators stay `ohos.*`** |
| `import ohos.component.*` | `import ohos.component.*` | **Correct — UI components stay `ohos.*`** |
| `import ohos.router.*` | `import ohos.router.*` | **Correct — routing stays `ohos.*`** |

---

## 1. Array\<T\>

Built-in type — no import needed.

| Operation | Signature | Notes |
|-----------|-----------|-------|
| Create empty | `Array<T>()` or `[]` | Literal preferred |
| Create with size | `Array<T>(size: Int64, repeat!: T)` | Fill with same value |
| Create with init fn | `Array<T>(size: Int64, initElement: (Int64) -> T)` | Init by index |
| Size | `size: Int64` | Property |
| Check empty | `isEmpty(): Bool` | |
| First / Last | `first: Option<T>`, `last: Option<T>` | `None` if empty |
| Get at index | `get(index: Int64): Option<T>` | Safe; `None` on OOB |
| Index access | `arr[index]` | Read/write; throws on OOB |
| Slice | `arr[start..end]` or `slice(start, len)` | View, no copy |
| Range assign | `arr[range] = otherArray` | Replace range content |
| Clone / Concat | `clone()`, `concat(other)` | Return new array |
| Fill / Reverse / Swap | `fill(value)`, `reverse()`, `swap(i, j)` | In-place |
| Map | `map<R>((T) -> R): Array<R>` | Transform elements |
| Contains / IndexOf | `contains(x)`, `indexOf(x)` | Requires `T <: Equatable<T>` |
| Iterate | `for (item in arr) { ... }` | |
| Equality | `arr1 == arr2` | Element-wise |
| To string | `toString(): String` | e.g. `"[1, 2, 3]"` |

```cangjie
let arr = [1, 2, 3]
let arr2 = Array<Int64>(3, repeat: 0)
let arr3 = Array<Int64>(3, initElement: {i => i * 2})

println(arr.size)       // 3
println(arr[0])         // 1
arr[1] = 10             // [1, 10, 3]

match (arr.get(5)) {
    case Some(v) => println(v)
    case None => println("out of bounds")
}

let slice = arr[0..2]   // View, no copy
let doubled = arr.map { v => v * 2 }  // .map plus trailing lambda syntax

for (item in arr) {
    println(item)
}

---

## 2. ArrayList\<T\>

`import std.collection.ArrayList`

| Operation | Signature | Notes |
|-----------|-----------|-------|
| Create empty | `ArrayList<T>()` | |
| Create with capacity | `ArrayList<T>(capacity: Int64)` | |
| Add at end | `add(element: T): Unit` | |
| Add at index | `add(element: T, at!: Int64): Unit` | Named param `at:` |
| Get at index | `get(index: Int64): T` | |
| Set at index | `set(index: Int64, element: T): Unit` | |
| Remove at index | `remove(at!: Int64): T` | Named param `at:` |
| Size | `size: Int64` | Property |
| Check empty | `isEmpty(): Bool` | |
| Contains | `contains(element: T): Bool` | Requires `T <: Equatable` |
| Index access | `list[index]` | Read/write via `operator[]` |
| Iterate | `for (item in list) { ... }` | |
| From array | `ArrayList<Int64>([1, 2, 3])` | |

```cangjie
let list = ArrayList<String>()
list.add("Alice")
list.add("Bob", at: 0)      // Insert at index 0
println(list[0])            // "Bob"
println(list.size)          // 2
for (name in list) {
    println(name)
}
```

---

## 3. HashMap\<K, V\>

`import std.collection.HashMap`

| Operation | Signature | Notes |
|-----------|-----------|-------|
| Create empty | `HashMap<K, V>()` | |
| Add entry | `add(key: K, value: V): Unit` | Or `map[key] = value` |
| Add all | `add(all: Collection<(K, V)>): Unit` | Named param `all:` |
| Get value | `get(key: K): ?V` (Option\<V\>) | Returns `Some(v)` or `None` |
| Remove | `remove(key: K): Unit` | |
| Contains key | `containsKey(key: K): Bool` | |
| Contains value | `containsValue(value: V): Bool` | |
| Keys | `keys(): Iterator<K>` | |
| Values | `values(): Iterator<V>` | |
| Iterate entries | `for ((k, v) in map) { ... }` | Tuple destructuring |

```cangjie
var map = HashMap<String, Int64>()
map.add("a", 1)
map["b"] = 2                     // Index syntax

// Safe lookup with match
let val = match (map.get("key")) {
    case Some(v) => v
    case None => 0                // default
}

// Iteration
for ((k, v) in map) {
    println("${k}: ${v}")
}
```

---

## 4. DateTime

`import std.time.*`

### Construction

| Method | Description |
|--------|-------------|
| `DateTime.now(): DateTime` | Current time |
| `DateTime.of(year!: Int64, month!: Month, dayOfMonth!: Int64, hour!: Int64, minute!: Int64, second!: Int64, nanosecond!: Int64, timeZone!: TimeZone): DateTime` | From components |
| `DateTime.parse(str: String, format: String): DateTime` | Parse from string |

### Properties (all Int64 unless noted)

| Property | Type |
|----------|------|
| `year`, `dayOfMonth`, `hour`, `minute`, `second`, `nanosecond`, `dayOfYear` | Int64 |
| `month` | `Month` enum |
| `dayOfWeek` | `DayOfWeek` enum |
| `zoneId`, `zoneOffset` | Timezone info |
| `isoWeek` | `(Int64, Int64)` — (year, week) |

### Methods

| Method | Description |
|--------|-------------|
| `format(fmt: String): String` | Format per pattern |
| `toString(): String` | ISO 8601 |
| `inUTC(): DateTime` | Convert to UTC |
| `inTimeZone(tz: TimeZone): DateTime` | Convert timezone |
| `addYears(n: Int64): DateTime` | Date arithmetic |
| `addMonths(n: Int64): DateTime` | |
| `addDays(n: Int64): DateTime` | |
| `addHours(n: Int64): DateTime` | Time arithmetic |
| `addMinutes(n: Int64): DateTime` | |
| `addSeconds(n: Int64): DateTime` | |
| `addNanoseconds(n: Int64): DateTime` | |
| Comparison | `==`, `!=`, `<`, `>`, `<=`, `>=` |

### Format Patterns

| Symbol | Meaning | Example |
|--------|---------|---------|
| `yyyy` | 4-digit year | 2024 |
| `MM` | 2-digit month | 05 |
| `dd` | 2-digit day | 22 |
| `HH` | 24-hour | 12 |
| `mm` | Minutes | 34 |
| `ss` | Seconds | 56 |

---

## 5. String Common Operations

| Operation | Signature | Notes |
|-----------|-----------|-------|
| Length | `size: Int64` | Property |
| Concat | `s1 + s2` | Operator |
| Repeat | `s * n` | `"ab" * 3` → `"ababab"` |
| Interpolation | `"value: ${x}"` | Built-in |
| Contains | `contains(sub: String): Bool` | |
| Starts with | `startsWith(prefix: String): Bool` | |
| Ends with | `endsWith(suffix: String): Bool` | |
| Substring | `substr(start: Int64, end?: Int64): String` | |
| Index of | `indexOf(s: String): Int64` | |
| Split | `split(sep: String): Array<String>` | |
| Replace | `replace(old: String, new: String): String` | |
| Trim | `trim(): String` | |
| Upper/Lower | `toUpper()`, `toLower(): String` | |
| To bytes | `toArray(): Array<UInt8>` | |
| From bytes | `String.fromArray(arr: Array<UInt8>): String` | |

---

## 6. Path & File (std.fs)

`import std.fs.*`

### Path

| Operation | Notes |
|-----------|-------|
| `Path(path: String)` | Create |
| `path.parent: Path` | Parent directory |
| `path.extensionName: String` | Extension |
| `path.fileName: String` | Filename |
| `path.join(other: String): Path` | Join paths |

### File

| Operation | Notes |
|-----------|-------|
| `File(path: Path)` | Open file |
| `file.read(): String` | Read entire file |
| `file.write(content: String): Unit` | Write entire file |
| `file.append(content: String): Unit` | Append |
| `file.exists(): Bool` | Check existence |

### Directory

| Operation | Notes |
|-----------|-------|
| `Directory.create(path: Path): Unit` | Create directory |
| `dir.readFrom(): Iterator<FileInfo>` | List contents |
| `dir.walk(): Iterator<FileInfo>` | Recursive walk |

---

## 7. JSON (stdx.encoding.json)

`import stdx.encoding.json.*`

```cangjie
// Build JSON
let obj = JsonObject()
obj.add("name", JsonValue.from("Alice"))
obj.add("age", JsonValue.from(30))
obj.add("scores", JsonValue.from(JsonArray([JsonInt(98), JsonInt(95)])))

// Read JSON
let name = obj.getString("name")    // ?String
let age = obj.getInt64("age")       // ?Int64

// Parse string
let parsed = JsonObject.parse("""{"key": "value"}""")

// Serialize
let jsonStr = obj.toString()
```

| Type | Description |
|------|-------------|
| `JsonObject` | Key-value map |
| `JsonValue` | Union type (String/Int64/Float64/Bool/Array/Object/Null) |
| `JsonArray` | Ordered list of JsonValue |
| `JsonInt(n: Int64)` | Integer value |

---

## 8. Logging (stdx.log)

`import stdx.log.*`

```cangjie
let logger = LoggerFactory.getLogger("MyTag")
logger.debug("debug message")
logger.info("info message")
logger.warn("warn message")
logger.error("error message")
```

### Hilog (HarmonyOS logging)

`import kit.PerformanceAnalysisKit.Hilog`

```cangjie
Hilog.info(0, "AppLogCj", "message")
Hilog.error(0, "AppLogCj", "error message")
```

Pattern: `Hilog.info(domain: UInt32, tag: String, content: String)`. Use `0` for default domain, `"AppLogCj"` as standard tag.

---

## See Also

- `cangjie-syntax-reference.md` — Language syntax reference
- `harmonyos-cangjie-project.md` — Project structure, build, ArkUI APIs

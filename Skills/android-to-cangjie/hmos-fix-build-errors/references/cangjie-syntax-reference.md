# Cangjie Language Syntax Reference

Quick reference for fixing `.cj` compile errors. All content extracted from Cangjie language specification.

---

## 1. Package & Import System

### Package Declaration

- Must be **first non-empty, non-comment line** in the file.
- Must match the file's directory relative to `src/` (or `entry/src/main/cangjie/` in HarmonyOS).
- All files in the same directory must have the same package declaration.

```cangjie
// File: entry/src/main/cangjie/model/GetDate.cj
package ohos_app_cangjie_entry.model    // package = root_pkg + directory path
```

| Directory (relative to cangjie src root) | Package |
|------------------------------------------|---------|
| `./` (root) | `ohos_app_cangjie_entry` |
| `./model/` | `ohos_app_cangjie_entry.model` |
| `./pages/` | `ohos_app_cangjie_entry.pages` |

The root package name is defined by `name` field in `entry/cjpm.toml`.

### Import Syntax

```cangjie
import std.collection.ArrayList         // Single symbol
import std.collection.{ArrayList, HashMap}  // Multiple
import std.collection.*                 // Wildcard
import pkg.name as alias                // Rename to avoid conflict
```

- Imports must be **after `package`** and **before other code**.
- Cannot import from current package.
- No circular dependencies.
- `std.core.*` is auto-imported (String, Range, Int64, Bool, Array, Option, etc.).

### Access Modifiers (Top-Level)

| Modifier | Same File | Package & Sub-packages | Module | Global |
|----------|-----------|----------------------|--------|--------|
| `private` | ✓ | | | |
| `internal` (default) | ✓ | ✓ | | |
| `protected` | ✓ | ✓ | ✓ | |
| `public` | ✓ | ✓ | ✓ | ✓ |

- `package` declaration defaults to `public`.
- `import` defaults to `private`.
- A declaration's access level cannot exceed the access level of types used in its signature.

---

## 2. Basic Data Types

### Integer Types

`Int8`, `Int16`, `Int32`, `Int64`, `IntNative` (signed); `UInt8`-`UInt64`, `UIntNative` (unsigned).  
Default integer literal type: **`Int64`**.  
Literals: `0b00011000` (binary), `0o30` (octal), `24` (decimal), `0x18` (hex).  
Suffixes: `100i8`, `0x10u64`, `42i32`, etc.

### Floating Point Types

`Float16`, `Float32`, `Float64`. Default float literal type: **`Float64`**.  
Literals: `3.14`, `2e3`, `0x1.1p0`. Suffixes: `3.14f32`, `3.14f64`. **No `f` suffix.**

### Other Basic Types

| Type | Description | Example |
|------|-------------|---------|
| `Bool` | `true` / `false` | `let b = true` |
| `Rune` | Unicode scalar (UInt32 underlying) | `let r = r'A'`, `let r = Rune(65)` |
| `String` | UTF-8 string | `let s = "hello"` |
| `Unit` | Void/unit type | Returned by functions with no return value |
| `Nothing` | Bottom type, no values | Return type of `return` expression, `throw` |
| `Array<T>` | Fixed-size array | `let a = [1, 2, 3]` |
| `Range<T>` | Range | `0..5`, `0..=5` |
| `Tuple` | `(T1, T2, ...)` | `let t = (1, "hello")` |

### Option Type

```cangjie
let x: ?Int64 = 42       // Option<Int64>, short form ?Int64
let y: ?Int64 = None      // No value
let z = Some(42)          // Wraps a value

// Unwrapping
let v = x ?? 0            // Coalescing: default if None
let v2 = x?.toString()    // Safe call: returns ?String
let v3 = x.getOrThrow()   // Throws if None
```

### Type Conversion (No Implicit Conversion!)

**Cangjie NEVER performs implicit type conversion.** All conversions must be explicit.

```cangjie
// Numeric: T(value) constructor syntax
let n = Int64(a)           // Int32 → Int64
let f = Float64(n)         // Int64 → Float64
let u = UInt32(r'A')       // Rune → UInt32 → 65

// String → Number (requires import std.convert.*)
import std.convert.*
let n = Int64.parse("42")       // Throws Exception on failure
let f = Float64.parse("3.14")   // Throws Exception on failure
let n2 = Int64.tryParse("42")   // Returns ?Int64 (None if failed)

// Number → String: .toString() — always safe
let s = 42.toString()      // "42"

// is / as operators
if (obj is MyClass) { ... }
let c = obj as MyClass     // Throws if type mismatch
```

---

## 3. Class Definition

```cangjie
class ClassName {
    // Instance members (let/var)
    let width: Int64
    var count: Int64 = 0

    // Static members
    static var instanceCount: Int64 = 0

    // Constructor — must initialize ALL uninitialized instance members
    public init(width: Int64, height: Int64) {
        this.width = width
        this.height = height
    }

    // Primary constructor (prefix params with let/var to auto-create members)
    // public ClassName(let width: Int64, let height: Int64) {}

    // Instance method
    public func area(): Int64 {
        width * height
    }
}
```

**Key rules:**
- `class` = **reference type** (shared on assignment).
- Constructor (`init`) **must** initialize all uninitialized instance members.
- Multiple constructors allowed only if they form valid overloads.
- `abstract class` — can have abstract functions (no body), cannot be instantiated.
- `open class` — can be inherited. Without `open`, classes are `final`.
- **Access modifiers in class**: `private`, `internal` (default), `protected`, `public`.
- Static methods and instance methods **cannot share the same name**.
- Destructor: `~init() { ... }` — called by GC, no guarantees on timing.

---

## 4. Struct Definition

```cangjie
struct Rectangle {
    let width: Int64
    let height: Int64

    public init(width: Int64, height: Int64) {
        this.width = width
        this.height = height
    }

    public func area(): Int64 {
        width * height
    }
}
```

**Key differences from class:**
- `struct` = **value type** (copied on assignment).
- Cannot have `~init` (destructor), cannot inherit.

---

## 5. Interface Definition

```cangjie
// Basic interface
public interface Printable {
    func toString(): String
    func print(): Unit {
        println(this.toString())   // default implementation
    }
}

// Class implementing interface (use <:)
class Person <: Printable {
    public var name: String = ""
    public override func toString(): String {
        "Person: ${this.name}"
    }
}

// SAM (single abstract method) interface — can use lambda
public interface ClickListener {
    func onClick(evt: ClickEvent): Unit
}
```

**Key rules:**
- Interfaces can have default method implementations.
- A class/struct can implement multiple interfaces.
- Interface methods with no body are abstract; implementors must provide them.
- SAM interfaces accept lambda expressions directly.
- `sealed interface` restricts implementations to the same package.

---

## 6. Inheritance: `override` and `redef`

```cangjie
open class Base {
    public open func greet(): String { "hello" }
    public func concrete(): Int64 { 42 }    // not open, cannot override
}

class Derived <: Base {
    public override func greet(): String { "hi" }
}
```

- `override` is **required** when overriding an `open` method or implementing an interface method.
- `redef` redefines a method already defined at the same level (for resolving ambiguity from multiple interface inheritance).
- Forgetting `override` → compile error: `'X' conflicts with member from supertype`.

---

## 7. Enum Definition

```cangjie
enum Color {
    | Red | Green | Blue
    | Red(UInt8) | Green(UInt8) | Blue(UInt8)
}

enum Token {
    | Number | Plus | Minus | ...
}
```

**Key rules:**
- Constructor names **cannot be Cangjie keywords** (Bool, String, Int64, etc.) — use `` `Bool` `` escaping or rename.
- Each enum must have at least one named constructor.
- Non-exhaustive enums (`...`) must have `_` wildcard in match.

---

## 8. Function Syntax

```cangjie
// Basic
func add(a: Int64, b: Int64): Int64 { a + b }

// Named parameters (define with !, call with label:)
func format(value: Int64, indent!: Int64 = 2): String {
    " " * indent + value.toString()
}
format(42, indent: 4)

// Return type can be omitted (inferred)
func greet(name: String) { "Hello, ${name}" }
```

**Key rules:**
- Parameters are **immutable**.
- Non-named params before named params.
- Body value = last expression value.
- `return expr` → returns `expr`; `return` alone → returns `()`.

### Lambda / Closure Syntax

```cangjie
// Zero params — MUST have => even with no params
let fn: () -> Int64 = { => 42 }

// Single param
let double: (Int64) -> Int64 = { x => x * 2 }

// Multi param
let add: (Int64, Int64) -> Int64 = { a, b => a + b }

// Trailing lambda (ArkUI event handlers)
Button("Click")
    .onClick { evt => handleClick(evt) }
    .onClick { => increment() }
```

**Key rules:**
- `=>` is **required** even for zero-parameter lambdas. `{ }` is a block, not a lambda.
- Function type: `(Params) -> ReturnType`.
- Lambdas capture enclosing scope (closures).

---

## 9. Generics

```cangjie
// Generic class
class Box<T> {
    public var value: T
    public init(value: T) { this.value = value }
    public func get(): T { this.value }
}

// Generic function
func first<T>(arr: Array<T>): T { arr[0] }

// Bounded generic
func contains<T>(arr: ArrayList<T>, target: T): Bool where T <: Equatable { ... }
```

**Key rules:**
- Angle brackets: `class Name<T1, T2>` / `func name<T>(...)`.
- `where` clause: `T <: SomeInterface`.
- User-defined generics are **invariant** by default.

---

## 10. Option: if-let / while-let

```cangjie
let opt: ?String = getName()

if (let name = opt) {
    println("Hello, ${name}")   // name is String, not ?String
} else {
    println("no name")
}

// Loop while Option has value
while (let item = iterator.next()) {
    process(item)
}
```

`if let` preferred over `match` for simple Option checks — more concise, avoids wildcard.

---

## 11. Error Handling

### Exception Types

- `Error` — system errors. Do **NOT** throw or inherit.
- `Exception` — application errors. Can inherit.

### Throw & Try/Catch

```cangjie
throw IllegalArgumentException("invalid")

try {
    riskyOp()
} catch (e: IOException) {
    println(e.message)
} catch (e: IllegalArgumentException | ArithmeticException) {
    println("other: ${e}")
} catch (_) {
    println("unknown")
} finally {
    cleanup()
}

// try-with-resources
try (let reader = FileReader(path)) { reader.read() }
```

### Exception API

| Member | Description |
|--------|-------------|
| `init()` / `init(message: String)` | Constructors |
| `prop message: String` | Error message |
| `func toString(): String` | Class name + message |
| `func printStackTrace(): Unit` | Print stack trace |

---

## 12. Pattern Matching

```cangjie
// match is an expression
let result = match (x) {
    case 1 => "one"
    case 2 => "two"
    case _ => "other"
}

// Enum matching
match (opt) {
    case Some(v) => println(v)
    case None => println("empty")
}

// Multiple cases: case 1 | 2 => "small"
// Guard: case n if n > 0 => "positive"
```

**Key rules:**
- Must be **exhaustive** — use `_` for wildcard.
- **No fall-through** — first match exits.
- Case bodies use multiple lines, NOT `{}` blocks.

---

## 13. Anti-Patterns (Do NOT do these)

Patterns from Java/Kotlin/TypeScript/ArkTS that do NOT compile in Cangjie:

- **Don't throw strings**: `throw "error"` → must `throw Exception("error")`.
- **Don't rely on implicit conversion**: `let n: Int64 = 3.14` fails → use `Int64(3.14)`.
- **Don't use `var` when `let`** suffices: Cangjie `let`=immutable, `var`=mutable.
- **Don't write ES module syntax**: `import { a } from 'pkg'` doesn't exist → use `import pkg.{a}`.
- **Don't use `any`**: Cangjie has no `any`. Use generics or `Any`.
- **Don't skip `=>` in lambdas**: `.onClick { doThing() }` → must be `.onClick { => doThing() }` for zero args.
- **Don't skip `override`**: Required when overriding parent/interface methods.

---

## 14. Common Compile Error Patterns

| Error Message | Likely Cause | Fix | See |
|--------------|-------------|-----|-----|
| `package declaration does not match file path` | File moved; package line stale | Set package to match directory | §1 |
| `cannot inherit from final class` | Parent not `open` | Add `open` modifier | §3 |
| `mismatched types: expected A, found B` | No implicit conversion | Explicit conversion: `T(value)`, `.toString()`, `parse()` | §2 |
| `cannot find name 'X'` | Missing import / typo | Check import path index in stdlib cheatsheet; verify spelling | §1 |
| `does not initialize member 'X'` | init missed a let/var member | Add `this.X = ...` in init | §3 |
| `non-exhaustive match` | Missing case | Add `case _ =>` wildcard or cover all enum constructors | §12 |
| `redefinition of 'X'` | Duplicate declaration / bad overload | Rename or fix parameter list | §8 |
| `'X' conflicts with member from supertype` | Missing `override` | Add `public override func X(...)` | §6 |
| `'X' is not a subtype of 'Y'` | Type violates generic constraint | Check interface impl / generic bounds | §9 |
| `missing '=>' in lambda expression` | Lambda without arrow for zero params | Add `=>`: `{ => body }` | §8 |
| `too many arguments` / `missing argument for 'X'` | Named/positional param mismatch | Check: named params use `!` in def, `name:` at call | §8 |

---

## See Also

- `cangjie-stdlib-cheatsheet.md` — Standard library API quick reference
- `harmonyos-cangjie-project.md` — Project structure, build config, ArkUI APIs

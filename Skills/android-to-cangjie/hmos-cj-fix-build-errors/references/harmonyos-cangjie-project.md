# HarmonyOS Cangjie Project Reference

Project structure, build configuration, and ArkUI APIs for Cangjie backend.

---

## 1. Directory Structure

```
<project>/
├── build-profile.json5          # Root build config
├── oh-package.json5             # Root dependencies
├── hvigorfile.ts                # Root hvigor script
├── local.properties             # SDK path (auto-generated)
├── AppScope/
│   └── app.json5                # App-level config (bundleName, version, icon)
├── entry/                       # Main module
│   ├── build-profile.json5      # Module build config (cangjieOptions here)
│   ├── hvigorfile.ts            # Module hvigor script
│   ├── oh-package.json5         # Module dependencies
│   ├── cjpm.toml                # Cangjie package manifest (KEY FILE)
│   └── src/main/
│       ├── module.json5         # Module manifest (abilities, permissions)
│       ├── cangjie/             # Cangjie source root
│       │   ├── ability_stage.cj
│       │   ├── index.cj         # @Entry page
│       │   ├── main_ability.cj  # UIAbility subclass
│       │   ├── model/           # Data model sub-package
│       │   ├── constants/       # Constants sub-package
│       │   └── pages/           # Page sub-package
│       └── resources/base/
│           ├── element/
│           │   ├── string.json
│           │   └── color.json
│           ├── media/
│           └── profile/
│               └── main_pages.json
└── hvigor/
    └── hvigor-config.json5
```

---

## 2. Key Configuration Files

### 2.1 Root `build-profile.json5`

```json5
{
  "app": {
    "signingConfigs": [          // Signing config (required for --signed builds)
      {
        "name": "default",
        "type": "HarmonyOS",
        "material": {
          "certpath": "...",
          "storeFile": "...",
          "profile": "..."
        }
      }
    ],
    "products": [
      {
        "name": "default",
        "signingConfig": "default",     // References signingConfigs entry
        "targetSdkVersion": "6.0.2(22)",
        "compatibleSdkVersion": "6.0.2(22)",
        "runtimeOS": "HarmonyOS",
        "buildOption": {
          "strictMode": {
            "caseSensitiveCheck": true,
            "useNormalizedOHMUrl": true
          }
        }
      }
    ]
  },
  "modules": [
    {
      "name": "entry",
      "srcPath": "./entry"
    }
  ]
}
```

### 2.2 Module `entry/build-profile.json5`

```json5
{
  "apiType": "stageMode",
  "buildOption": {
    "cangjieOptions": {         // ← Cangjie signal #1
      "path": "./cjpm.toml"     // Path to cjpm.toml
    }
  },
  "targets": [
    { "name": "default" }
  ]
}
```

**Key field**: `buildOption.cangjieOptions.path` — must point to valid `cjpm.toml`.

### 2.3 `entry/cjpm.toml` (Cangjie Package Manifest)

```toml
[package]
name = "ohos_app_cangjie_entry"   # Root package name for Cangjie sources
version = "1.0.0"
description = "App description"

[dependencies]
# Cangjie dependencies

[profile]
# Build profile settings

[profile.build]
combined = true                    # Enable combined build
```

**Key field**: `[package].name` — determines the root package name. All `.cj` files under `entry/src/main/cangjie/` use this as the root package.

### 2.4 `entry/src/main/module.json5`

```json5
{
  "module": {
    "name": "entry",
    "type": "entry",
    "srcEntry": "./cangjie/ability_stage.cj",   // Cangjie entry point
    "mainElement": "MainAbility",
    "abilities": [
      {
        "name": "MainAbility",
        "srcEntry": "./cangjie/main_ability.cj",
        "exported": true
      }
    ],
    "requestPermissions": [
      { "name": "ohos.permission.INTERNET" }
    ]
  }
}
```

---

## 3. Cangjie Source File Templates

### 3.1 `main_ability.cj` — UIAbility Entry

```cangjie
package ohos_app_cangjie_entry

import kit.AbilityKit.{UIAbility, LaunchParam, Want}
import kit.ArkUI.WindowStage
import kit.PerformanceAnalysisKit.Hilog

public class MainAbility <: UIAbility {
    public init() {}

    public override func onCreate(want: Want, launchParam: LaunchParam): Unit {
        Hilog.info(0, "AppLogCj", "MainAbility onCreate")
    }

    public override func onWindowStageCreate(windowStage: WindowStage): Unit {
        // loadContent takes page class name String, not file path + LocalStorage
        windowStage.loadContent("Index")
    }
}
```

**Key notes:**
- Lifecycle methods (`onCreate`, `onWindowStageCreate`) **must use `override`**.
- `loadContent(url: String)` takes page class name as bare string, single argument.

### 3.2 `index.cj` — @Entry Page

```cangjie
package ohos_app_cangjie_entry

import ohos.state_macro_manage.{Entry, Component, State}
import ohos.component.{Column, Text}
import ohos.component.FontWeight
import kit.PerformanceAnalysisKit.Hilog

@Entry
@Component
public class Index {
    @State var message: String = "Hello Cangjie"

    public init() {}

    public func build() {
        Column() {
            Text(this.message)
                .fontSize(50)
                .fontWeight(FontWeight.Bold)
                .onClick { evt =>
                    this.message = "Clicked!"
                    Hilog.info(0, "AppLogCj", "Text clicked")
                }
        }
        .width(100.percent)
        .height(100.percent)
    }
}
```

**Key notes:**
- @Entry/@Component decorate **`class`**, not `struct`.
- Components/macros imported from `ohos.state_macro_manage.*` and `ohos.component.*`.
- `this.` prefix required to access members inside component bodies.
- Sizes use `.percent`: `.width(100.percent)` / `.height(100.percent)`.
- Lambda **must** have `=>`: zero-arg `{ => ... }`, single-arg `{ evt => ... }`.

### 3.3 `ability_stage.cj` — AbilityStage

```cangjie
package ohos_app_cangjie_entry

import kit.AbilityKit.{AbilityStage}
import kit.PerformanceAnalysisKit.Hilog

public class MyAbilityStage <: AbilityStage {
    public init() {}

    public override func onCreate(): Unit {
        Hilog.info(0, "AppLogCj", "MyAbilityStage onCreate")
    }
}
```

---

## 4. ArkUI Cangjie API Quick Reference

### Decorators

Decorators are imported from `ohos.state_macro_manage.*`.

| Decorator | Meaning |
|-----------|---------|
| `@Entry` | Marks a **class** as a page entry (navigated via `router.pushUrl` or `loadContent`) |
| `@Component` | Marks a **class** as a reusable UI component |
| `@State var x: T` | Reactive state — UI re-renders when value changes |
| `@Prop var x: T` | One-way data binding from parent component |
| `@Link var x: T` | Two-way data binding with parent |
| `@Provide var x: T` | Provide data to descendants |
| `@Consume var x: T` | Consume data from ancestor |
| `@Observed` | Marks a class as observable for nested object state |
| `@ObjectLink var x: T` | Bind to @Observed object properties |
| `@StorageLink(key) var x: T` | Two-way bind to AppStorage |
| `@StorageProp(key) var x: T` | One-way bind to AppStorage |
| `@Builder func` | Builder function for reusable UI fragments |
| `@Styles func` | Style function for reusable styles |
| `@Watch("callback") func` | Callback when @State value changes |

> **Note**: In Cangjie ArkUI, @Entry/@Component decorate `class` (not `struct`). Structs are value types without inheritance.

### Common Components

Imported from `ohos.component.*`.

```cangjie
// Text
Text("Hello")
    .fontSize(50)
    .fontWeight(FontWeight.Bold)
    .onClick { evt =>
        // event handler
    }

// Column — sizes use .percent
Column() {
    Text("Top")
    Text("Bottom")
}
.width(100.percent)
.height(100.percent)
.padding(16)

// Row
Row() {
    Text("Left")
    Text("Right")
}

// Button — lambda requires => (even zero params)
Button("Click Me")
    .onClick { evt => /* handle */ }
    .fontSize(30)
    .width(180)
    .height(50)
Button("Submit", ButtonType.Capsule)

// Image
Image(@r(app.media.startIcon))
    .width(48)
    .height(48)

// List
List() {
    ListItem() {
        Text("Item")
    }
}
```

### Event Handler Lambda Syntax

**`=>` is mandatory**, even for zero parameters:

```cangjie
// With event parameter
.onClick { evt => this.count++ }

// Zero parameters — still need =>
.onClick { => doSomething() }

// Named function reference
let fn: () -> Unit = { => this.counter++ }
Button("add").onClick(fn)
```

### Page Navigation (router)

```cangjie
import ohos.router.*

router.pushUrl({ url: "pages/Second" })
router.back()
router.replaceUrl({ url: "pages/Index" })
```

### Resource References

```cangjie
@r(app.color.xxx)      // Color resource
@r(app.string.xxx)     // String resource
@r(app.media.xxx)      // Media (image) resource
```

Note: `@r(...)` is the standard Cangjie ArkUI resource reference (not `$r(...)` from ArkTS).

---

## 5. Build Commands

### Using build.py (recommended)

```bash
python skills/hmos-fix-build-errors/build.py --project-root <project-dir>
```

Internally runs: `ohpm install --all` → `SyncCangjieResource` → `assembleHap`.

### Direct hvigor (fallback)

```bash
cd <project-dir>
node <deveco>/tools/hvigor/bin/hvigorw.js --mode module -p product=default assembleHap --no-daemon
```

### Build Output

| Artifact | Path |
|----------|------|
| Signed HAP | `entry/build/default/outputs/default/entry-default-signed.hap` |
| Unsigned HAP | `entry/build/default/outputs/default/entry-default-unsigned.hap` |
| Build log | `build.log` (when using build.py) |

---

## See Also

- `cangjie-syntax-reference.md` — Language syntax reference
- `cangjie-stdlib-cheatsheet.md` — Standard library API reference

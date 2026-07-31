# Page Align Instruction (Cangjie)

Based on the diff analysis, flexibly combine editing and creation as needed — a single page may require both aligning existing code and adding new components/files.

> Target language: **Cangjie** (`.cj`). Before writing any code, read `./references/cangjie/dev_pattern.md` (D-001~D-012 架构/路由范式) and `./references/cangjie/syntax_error.md` (S-001~S-017 编译/运行时陷阱). These are MANDATORY — most Cangjie compile failures trace back to these rules.
> For state variables, data binding, and MVVM structure, consult `./references/cangjie/mvvm/` (start from `cj-mvvm.md` and `cj-state-management-overview.md`, then the per-decorator docs `@State/@Prop/@Link/@Provide/@Consume/@Watch`). Cangjie supports state management **V1 only** (no V2).

**For existing files that need alignment:**
- Read the existing `.cj` file(s) for this page
- For each discrepancy identified in the diff, make **targeted edits** using the Edit tool:
  - Fix layout structure mismatches (wrong container type, missing nesting)
  - Add missing components
  - Remove extra components that don't exist in the source (Android/iOS) UI
  - Fix styling (colors, sizes, spacing, shapes)
  - Fix resource references to use correct `@r(app.xxx.yyy)`

**For new files that need to be created** (new pages, new sub-components, new viewmodels/models):
- Generate new `.cj` files following the conventions discovered in Phase 1:
  - Use the same import patterns as existing pages (per-component imports, e.g. `import kit.ArkUI.Column`)
  - Use the same state management patterns
  - Reuse existing shared components from `components/`
  - Reuse or extend existing viewmodels/models
  - Follow the same naming conventions
- Write page files to `{harmony_project_dir}/entry/src/main/cangjie/pages/`
- Write component files to `{harmony_project_dir}/entry/src/main/cangjie/components/`
- Write viewmodel files to `{harmony_project_dir}/entry/src/main/cangjie/viewmodel/`
- Write model files to `{harmony_project_dir}/entry/src/main/cangjie/model/`
- Register any new page in the `pageMap` routing function (see D-001, D-005)

> **Package + directory rules (S-002, S-003)**: every `.cj` file's first line must be a `package` declaration matching its directory path (e.g. file at `cangjie/pages/settings_page.cj` → `package ohos_app_cangjie_entry.pages`). When creating a new subdirectory, ensure every parent directory has at least one `.cj` file — create a placeholder `{dir}.cj` with only the package line if needed.

## Component syntax template

```cangjie
package ohos_app_cangjie_entry.pages

import kit.ArkUI.Column
import kit.ArkUI.Text
import kit.ArkUI.NavDestination
import ohos.arkui.state_macro_manage.Component
import ohos.arkui.state_macro_manage.State

@Component
class XxxPage {
    @State var someVar: String = ""        // S-007: arrays MUST be Array<T>, e.g. @State var items: Array<String> = Array<String>()

    func build() {
        NavDestination() {                 // D-002: detail page root container MUST be NavDestination()
            Column() {
                Text(this.someVar)
            }
        }
        .hideTitleBar(true)
    }
}
```

## For all changes, apply these conversion rules:

> **iOS source note**: the `android-to-cangjie-ui-*` mapping references below apply to **Android sources only**. For an iOS source there is no mapping table yet — use built-in UIKit/SwiftUI→ArkUI knowledge (see SKILL.md Step 3.2). Styling: iOS values are in **points**, which map 1:1 to `vp` (`UIFont` pt → `fp`); XCUI `view.xml` coordinates are points, screenshot pixels = points × `meta.json.scale`. Resources: if a needed image/string/color from `Assets.xcassets`/`Localizable.strings`/color constants has no HarmonyOS counterpart yet, add it directly under `{harmony_project_dir}/entry/src/main/resources` (`hmos-resources-convert` is Android-only). Everything else in this file (component template, router rules, S-/D- rules) is target-side and applies regardless of source platform.

**Resource Conversion:**
- For each resource referenced by the source UI, find the corresponding mapping in `{harmony_project_dir}/entry/src/main/resources`
- If a needed resource does not exist, use the **`hmos-resources-convert`** skill to convert it (Android source only; for iOS add the resource manually as noted above)
- Reference resources with `@r(app.type.name)`: `@r(app.color.xxx)`, `@r(app.string.xxx)`, `@r(app.media.xxx)`

**Layout Conversion:**
- Consult `./references/cangjie/android-to-cangjie-ui-layout-mapping-reference.md` for all layout container mappings and layout attribute mappings
- Apply the layout property mappings (weight, padding, visibility handling, etc.)

**Widget Conversion:**
- Consult `./references/cangjie/android-to-cangjie-ui-component-mapping-reference.md` for all atomic widget mappings
- Apply the detailed attribute-level mappings for each component

**Interaction Conversion:**
- Consult `./references/cangjie/android-to-cangjie-ui-interaction-mapping-reference.md` for all event and gesture mappings
- Apply touch event mappings, click event mappings, gesture mappings, and animation mappings

**Always consult the reference files first** — they contain project-specific and comprehensive mappings that take priority over built-in knowledge.

**Styling Conversion:**
- Android `dp` → HarmonyOS `vp`
- Android `sp` → HarmonyOS `fp`
- Calculate dimensions from `bounds` in the XML: `width = x2 - x1`, `height = y2 - y1`
- Convert absolute pixel values to `vp` using the device density (assume 3x density: `1vp ≈ 3px`)
- **S-006**: integer literals cannot be passed directly to `?Length` params (`.height()` / `.width()` / `.padding()` / `.margin()`). Wrap with `Length.vp(n)`, or use percentage form `n.percent` for relative sizes
- Use `@r(app.color.xxx)` for colors when available in the resource list
- Use `@r(app.string.xxx)` for text strings when available in the resource list
- Use `@r(app.media.xxx)` for images when available in the resource list

**Router Conversion** (see dev_pattern.md D-001~D-005):
- 页面根容器使用 `NavDestination()`（D-002）
- `pageMap` 必须是**顶层** `@Builder` 函数（D-001），签名固定为 `func pageMap(name: String, detailParam: Any)`（D-003）
- `navDestination` 接 `pageMap` 必须用 `bind(pageMap, this)`（D-004）
- 入栈使用 `this.appStack.pushPathByName("pageName", param)`
- `NavPathInfo` 构造必须用命名参数：`NavPathInfo(name: "...", param: "...")`（S-014）
- 共享 `NavPathStack` 用 `@Provide` / `@Consume`（D-009）
- 新增页面必须注册到 `pageMap` 函数中，且必须有 `else` 兜底分支（D-005）
- `onReady` 中读取 `context.pathInfo.param` 必须 `match` 解包 `?String`（D-011）

**Interactive Elements:**
- **Prefer real implementation over mocking**: before mocking any click event, navigation jump, or interaction, first check whether the target component or page already exists in the HarmonyOS project. If the target is already implemented, wire up the real event handler (e.g., actual `this.appStack.pushPathByName("targetPage", param)` with the correct route name). **Only mock when the related component or page has not yet been implemented** — in that case, use a placeholder that still compiles (do NOT use TODO/FIXME code comments as placeholders; implement a no-op handler instead).

## Cangjie-specific Rules (quick reference)

| Rule | Summary |
|------|---------|
| S-001 | In HTTP/timer/FFI callbacks, wrap `@State` writes in `spawn(UIThread) { => ... }`. UI event callbacks (onClick/onChange) are already on UI thread. |
| S-002 | `package` declaration must match directory path exactly. |
| S-003 | Every parent directory must contain at least one `.cj` file; add a placeholder if empty. |
| S-004 | After adding/moving/deleting `.cj` files, clean build cache: `rm -rf {harmony_project_dir}/entry/build/default/intermediates/cj/build/default` |
| S-005 | No `let`/`var` declarations inside `build()` or `@Builder func`. Extract logic to `private func`. |
| S-006 | Use `Length.vp(n)` (or `n.percent`) for `?Length` params, not bare integers. |
| S-007 | `@State` arrays must use explicit `Array<T>` type. |
| S-013 | `@Builder` cannot modify `private func` — drop the `private`. |
| S-014 | `NavPathInfo` construction must use named parameters. |
| D-001 | `pageMap` must be a top-level `@Builder func`, not a class member. |
| D-002 | Detail page `build()` root must be `NavDestination()`. |
| D-004 | `navDestination` binding must use `bind(pageMap, this)`. |

---
name: hmos-resources-convert
description: Convert Android project resources to HarmonyOS project resources. Use this skill when the user wants to migrate, convert, or transfer resource files (strings, colors, dimensions, images, drawables, icons, etc.) from an Android project to a HarmonyOS project. Also trigger when the user mentions Android-to-HarmonyOS migration involving resource files, qualifier directories (like drawable-hdpi, values-zh), or resource format conversion (XML to JSON). Even partial mentions of "Android resources to HarmonyOS" or "migrate Android res" should trigger this skill.
---

# Android to HarmonyOS Resource Converter

This skill converts resource files from an Android project into the resource format used by HarmonyOS projects. It attempts to build the Android APK and decode it with the `a2h-resource` npm package (a pure-Node.js resource decoder) to get the complete merged resource set (including all library dependencies). If the build fails or no APK is available, it falls back to converting directly from the project's source `res/` directory — which may be missing library-provided resources, but still produces a useful conversion with clear reporting of what's missing and why. In addition to the standard conversion report, it also produces a dedicated Android resources ↔ HarmonyOS resources mapping markdown document at the user-provided `resource_mapping_path`.

## Inputs

Declare all inputs up front as explicit `snake_case` variables — do not rely on semantically guessing natural-language phrases:

| Variable | Required | Meaning | Typical Phrases |
|---|---|---|---|
| `android_project_dir` | yes | Root directory of the Android project (contains `build.gradle` or `build.gradle.kts`) | "Android project path", "安卓项目", "source project" |
| `harmony_project_dir` | yes | HarmonyOS project output path — where the new HarmonyOS project will be created, or an existing HarmonyOS project to convert into | "HarmonyOS project output path", "鸿蒙项目", "output project" |
| `resource_mapping_path` | yes | Full output path of the markdown file that records the Android resource inventory and the Android ↔ HarmonyOS mapping details. Write this file in 中文. | "resource mapping path", "资源映射文档" |
| `apk_path` | no | Full path of the APK corresponding to `android_project_dir`. When provided, skip the Gradle build and start the workflow from Step 3 (decode this APK directly). | "APK path", "apk文件", "安卓apk" |

If any required input cannot be determined from the invocation, ask the user — do not guess.

## Workflow

### Step 1: Initialize HarmonyOS Project

**Skip condition**: Before copying, check if `harmony_project_dir` already exists and is non-empty (i.e., it contains files or directories such as `AppScope/`, `entry/`, `build-profile.json5`, etc.). If it does, this is an existing HarmonyOS project — skip template initialization entirely and proceed directly to Step 2. Only copy the template when `harmony_project_dir` doesn't exist or is empty.

When initialization is needed, copy the bundled HarmonyOS project template to `harmony_project_dir`:

```
Template source: <skill_dir>/template/
```

- Copy the entire template directory to the target path
- Preserve the template's directory structure (AppScope, entry, hvigor, etc.)
- The main resource target directory is: `<harmony_project_dir>/entry/src/main/resources/`

### Step 2: Attempt to Build the Android APK

Try to build the Android project to produce an APK containing all merged resources (source + library dependencies + generated resources). The decoded APK is the ideal source because it contains everything — but building is not always possible.

1. Ask the user which Gradle build variant to use (e.g., `assembleDebug`, `assembleRelease`, `assembleFossDebug`). Default to `assembleDebug` if the user has no preference — debug builds include all resources without optimization.

2. Run the build:
```bash
cd <android_project_dir>
./gradlew <variant>
```

3. **If the build succeeds**: locate the APK in `<android_project_dir>/app/build/outputs/apk/`. If multiple APKs exist, prefer the debug variant. Record `build_status = "success"` and proceed to Step 3 (decode).

4. **If the build fails**: record the build error output and `build_status = "failed"`. Also check if a previously-built APK already exists at `<android_project_dir>/app/build/outputs/apk/`. If an existing APK is found, use it and record `build_status = "failed_using_cached_apk"`. If no APK exists at all, skip Step 3 entirely and proceed to Step 4 using the source `res/` directory. Set `resource_source = "source_res"`.

The reason we prefer the decoded APK: it contains all merged resources from source code AND library dependencies (AARs, Maven artifacts). When falling back to source `res/`, library resources are missing, which means some resource references may be unresolvable. The conversion report will clearly flag this.

### Step 3: Decode the APK's resources (skip if no APK)

If an APK is available (from a successful build or a cached previous build), decode its resources into `<decoded_output_path>` with the `a2h-resource` decoder.

First make sure the `a2h-resource` CLI is installed (published to npm). Install it once, globally:

```bash
npm install -g a2h-resource
```

Then run it directly:

```bash
a2h-resource <apk_path> -o <decoded_output_path>
```

Alternatively, if you prefer not to install globally, run it on-demand with `npx` (which fetches the package automatically):

```bash
npx --yes a2h-resource <apk_path> -o <decoded_output_path>
```

`a2h-resource` is a pure-Node.js resource decoder distributed as an npm package and requires only Node.js `>= 20`. It reads the APK's `resources.arsc` — the fully-merged resource table produced at build time — so its output at `<decoded_output_path>/res/` is the **complete merged resource set** (source + all library/AAR resources merged in at build time). It produces:

- `<decoded_output_path>/AndroidManifest.xml` — decoded, id references resolved (`@id/…`, `@string/…`, `@android:…`).
- `<decoded_output_path>/res/` — qualifier directories with **real resource names** and decoded content:
  - `values*/`: `strings`, `colors`, `dimens`, `bools`, `integers`, `ids`, `<string-array>`/`<integer-array>`/`<array>`, `plurals` (plus `styles`/`attrs`, which this skill logs as unmappable).
  - `drawable*/`, `mipmap*/`, `layout*/`, `menu/`, `xml/`, `color/`: binary XML decoded to text — `<vector>`, `<shape>`, `<selector>`, `<layer-list>`, `<adaptive-icon>`, layouts, menus — ready for the Step 4 conversions.
  - `.9.png`: restored to **source form** (1-px border with stretch/padding markers).
  - `raw/`, `font/`, and other file resources placed under their qualifier dirs.
- passthrough directories (`assets/`, `lib/`, `classes.dex`, …) copied as-is.
- `<decoded_output_path>/svg/` — VectorDrawables pre-converted to SVG. **This skill runs its own SVG conversion** per `references/xml-drawable-to-svg-rules.md`, so this directory is supplementary; ignore it and use the decoded XML under `res/drawable*/` as the conversion source.

On success, set `resource_source = "decoded_apk"` and use `<decoded_output_path>/res/` as the conversion source.

**If decoding fails** (the command errors out — e.g. a rare APK `a2h-resource` cannot parse, or a multi-package/split APK where only the first package is decoded): record the error, then fall back to the project's source `res/` directory just as in the no-APK case below. Set `resource_source = "source_res"` and note in the report that decoding failed so the developer knows library-merged resources may be missing.

If no APK is available, skip this step. The conversion source will be the project's source `res/` directory (typically `<android_project_dir>/app/src/main/res/`). Set `resource_source = "source_res"`.

### Step 4: Convert Resources

Read the detailed conversion rules from `references/conversion-rules.md` before performing conversions. Convert all resources found in the resource source directory (either decoded `res/` or source `res/`). Read `references/resource-mapping-rules.md` before conversion as well — every conversion, skip, fallback, and unmappable case must also append structured mapping metadata for the final markdown written to `resource_mapping_path`.

**Determining the source `res/` directory when using source fallback:**
- Check `<android_project_dir>/app/src/main/res/`
- If multi-module, also check other module directories
- If the project uses flavor source sets, include those too (e.g., `app/src/debug/res/`, `app/src/flavor/res/`)

#### 4.1 Resource Type Mapping

| Android Resource Dir | HarmonyOS Target | Notes |
|---|---|---|
| `drawable/` (images: png, jpg, webp, gif) | `base/media/` | Direct file copy |
| `drawable/` (nine-patch: `*.9.png`) | `base/media/` as `*_9.png` | Rename `.9.png` → `_9.png`; HarmonyOS does not allow `.` in resource filenames except for the final extension separator. Nine-patch stretching behavior is lost — log in report. |
| `drawable/` (Android vector drawables: `<vector>`) | `base/media/` as `.svg` | Convert VectorDrawable XML to SVG format |
| `drawable/` (shape drawables: `<shape>`) | `base/media/` as `.svg` | Convert shape XML to SVG |
| `drawable/` (layer-list drawables: `<layer-list>`) | `base/media/` as `.svg` | Convert layered drawable to SVG with nested elements |
| `drawable/` (selector/state-list drawables) | `base/media/` (default state as `.svg`) | Extract default state item and convert to SVG; log state variants in report |
| `drawable/` (ripple, animated-vector, transition) | No direct equivalent | Log as unmappable; note in report |
| `mipmap/` (PNG/WEBP images) | `base/media/` | App launcher icons — direct copy; rename `.9.png` → `_9.png` if nine-patch |
| `mipmap/` (adaptive-icon XML: `<adaptive-icon>`) | `base/media/` as `xxx_layered_image.json` | Convert to layered-image JSON (see below) |
| `mipmap/` (vector XML: `<vector>`) | `base/media/` as `.svg` | Convert VectorDrawable to SVG |
| `values/strings.xml` | `base/element/string.json` | XML → JSON conversion |
| `values/colors.xml` | `base/element/color.json` | XML → JSON; fix color format |
| `values/dimens.xml` | `base/element/float.json` | XML → JSON; convert units |
| `values/integers.xml` | `base/element/integer.json` | XML → JSON |
| `values/bools.xml` | `base/element/boolean.json` | XML → JSON |
| `values/arrays.xml` (string-array) | `base/element/strarray.json` | XML → JSON |
| `values/arrays.xml` (integer-array) | `base/element/intarray.json` | XML → JSON |
| `values/plurals.xml` | `base/element/plural.json` | XML → JSON |
| `values/styles.xml` | No direct equivalent | Log in report |
| `values/attrs.xml` | No direct equivalent | Log in report |
| `raw/` | `rawfile/` | Direct file copy |
| `font/` | `rawfile/fonts/` | Copy fonts to rawfile |
| `xml/` | `base/profile/` | Only config-like XML; rename to .json if possible |
| `anim/`, `animator/` | No direct equivalent | Log in report |
| `layout/` | No direct equivalent | ArkUI uses declarative UI; log in report |
| `menu/` | No direct equivalent | Log in report |
| `color/` (color state lists) | No direct equivalent | Log in report |

#### 4.1.1 Adaptive Icon → Layered-Image JSON Conversion

Android adaptive-icon XML files (root element `<adaptive-icon>`, commonly found in `mipmap-anydpi-v26/`) are converted to HarmonyOS layered-image JSON files.

**Conversion rules:**
1. Parse the `<adaptive-icon>` XML and extract the `<background>` and `<foreground>` elements
2. Only `background` and `foreground` are valid keys in the output JSON. Skip `monochrome` (and any other elements) **from the JSON output** — HarmonyOS has no layered-image equivalent. However, the resource *referenced* by `monochrome` (e.g., `@drawable/ic_launcher_monochrome`) is a real asset that should still be converted as a normal drawable.
3. Convert Android resource references to HarmonyOS format:
   - `@drawable/xxx` → `$media:xxx`
   - `@mipmap/xxx` → `$media:xxx`
   - `@color/xxx` → **generate a solid color PNG** (see rule 4 below)
4. **Critical — color background handling**: HarmonyOS `layered-image` only accepts `$media:xxx` references. It does NOT support `$color:xxx`. When the `background` (or `foreground`) references a color (`@color/xxx`):
   a. Look up the **resolved hex value** of `@color/xxx` from the resource source's `res/values*/colors.xml`. Follow reference chains if the color itself references another color — keep resolving until you reach a concrete hex value.
   b. Generate a solid-color PNG filled entirely with that hex color. A minimal valid PNG of any small size (e.g., 1×1 or 108×108 pixels) is sufficient.
   c. Name the PNG `<color_name>_bg.png` (e.g., `md_orange_700_bg.png`) and place it in `base/media/`.
   d. Reference it as `$media:<color_name>_bg` in the layered-image JSON.
   e. **If the color cannot be resolved** (e.g., it comes from a library and we're using source `res/`), log it as an unsatisfied dependency in the report and use a placeholder reference.
5. Output filename: `<original_name>_layered_image.json` (e.g., `ic_launcher.xml` → `ic_launcher_layered_image.json`)
6. Store in the target `media/` directory (typically `base/media/`)

**Example:**
```xml
<!-- mipmap-anydpi-v26/ic_launcher.xml -->
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/md_orange_700" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />
</adaptive-icon>
```

Suppose `@color/md_orange_700` resolves to `#F57C00`. Generate `base/media/md_orange_700_bg.png` (a solid `#F57C00` filled PNG). Then convert to `base/media/ic_launcher_layered_image.json`:
```json
{
  "layered-image": {
    "background": "$media:md_orange_700_bg",
    "foreground": "$media:ic_launcher_foreground"
  }
}
```

#### 4.2 Qualifier Directory Mapping

Android uses qualifiers as directory suffixes (e.g., `drawable-hdpi`, `values-ar`). HarmonyOS uses a different qualifier directory naming convention. Convert as follows:

**Screen density mapping** (Android DPI names differ from HarmonyOS):

| Android Qualifier | Android DPI | HarmonyOS Qualifier | HarmonyOS DPI Range |
|---|---|---|---|
| `ldpi` | ~120 | `sdpi` | (0, 120] |
| `mdpi` | ~160 | `mdpi` | (120, 160] |
| `hdpi` | ~240 | `ldpi` | (160, 240] |
| `xhdpi` | ~320 | `xldpi` | (240, 320] |
| `xxhdpi` | ~480 | `xxldpi` | (320, 480] |
| `xxxhdpi` | ~640 | `xxxldpi` | (480, 640] |
| `nodpi` | N/A | `base` | No density qualifier; use base |
| `anydpi` | N/A | `base` | No density qualifier; use base |

**Language/region mapping**:
- `values-ar` → `ar/element/`
- `values-zh-rCN` or `values-zh` → `zh_CN/element/` or `zh/element/`
- `values-en-rUS` → `en_US/element/`
- `drawable-ar` → `ar/media/`

The pattern: strip the base type prefix (e.g., `values-`, `drawable-`), convert the qualifier to HarmonyOS format, then place resources under the appropriate resource group directory (`element/`, `media/`, or `profile/`).

**Multi-qualifier directories**: Android directories can combine multiple qualifiers with hyphens (e.g., `mipmap-anydpi-v26`, `drawable-night-v21`). Parse ALL qualifiers individually, map each one, strip unsupported ones, and use whatever valid qualifiers remain. Never reject a directory just because one of its qualifiers is unsupported — strip it and keep going. If all qualifiers are stripped, use `base/`.

**Qualifiers to strip** (only these are silently removed):
- API level `v<N>` (e.g., `v26`, `v21`)

**Qualifiers without a HarmonyOS equivalent** (skip entirely):
- Smallest width `sw<N>dp` (e.g., `sw600dp`)
- Available width `w<N>dp` (e.g., `w480dp`)
- Available height `h<N>dp`
- Screen size (`small`, `normal`, `large`, `xlarge`)

These qualifiers have no HarmonyOS mapping. When a directory's only remaining qualifiers (after stripping API level etc.) are from this list, **skip all resources in that directory** and mark them as "unmapped" in the conversion report with reason "Unsupported qualifier: no HarmonyOS equivalent". Do NOT convert them to `base/` or preserve the qualifier as-is — skipping ensures correct conversion output.

**Common example**: `mipmap-anydpi-v26` → qualifiers: `anydpi` (→ `base`) + `v26` (→ strip) → target: `base/media/`. The files inside (typically `<adaptive-icon>` XML) should be processed normally by reading their XML content to determine the type — adaptive-icon XML gets converted to layered-image JSON.

**HarmonyOS qualifier directory naming rules**:
- Language and region are joined by underscore: `zh_CN`, `en_US`
- Multiple qualifier types are separated by hyphens: `zh_CN-dark-ldpi`
- Order: MCC_MNC-language_script_country/region-orientation-device-colormode-density

**Orientation mapping**:
- `land` → `horizontal`
- `port` → `vertical`

**Night mode mapping**:
- `night` → `dark`
- `notnight` → `light`

**Handling values with non-mappable qualifiers** (e.g., `values-sw600dp`, `values-w480dp`, `values-w600dp`):
These directories contain value resources qualified by screen-size constraints that HarmonyOS does not support. **Skip all resources in these directories** and mark them as "unmapped" in the conversion report with reason "Unsupported qualifier: `sw600dp` / `w480dp` / etc. — no HarmonyOS equivalent". Do NOT convert them to `base/element/` or preserve the qualifier as-is.

#### 4.2.1 Record Resource Mapping Metadata

As each Android resource is processed, maintain two parallel data sets for the final mapping document:

1. **Android resource inventory records** — one record per Android resource item
2. **Android ↔ HarmonyOS mapping records** — one record per conversion or non-conversion outcome

Use the rules in `references/resource-mapping-rules.md`.

**Minimum fields for each Android resource inventory record:**
- Android resource path
- Android resource name
- Function description
- Screen(s)
- Source category
- Type category
- Status
- Notes / evidence

**Minimum fields for each mapping record:**
- Android resource path
- Android screen(s)
- Android source category
- Android type category
- HarmonyOS target path (or `N/A`)
- Mapping kind
- Notes

**Recording granularity:**
- File resources (`drawable`, `mipmap`, `xml`, `font`, `raw`) → record at file level
- `values/*.xml` resources → record at entry level using `file_path#tag/name` notation, e.g. `app/src/main/res/values/strings.xml#string/app_name`
- One-to-many conversions (for example adaptive icon XML producing layered-image JSON plus generated PNG assets) → record each target as its own mapping row
- Many-to-one conversions (for example multiple Android value entries ending up in one HarmonyOS JSON file) → still record each Android source entry separately
- Unmappable resources, system resources, third-party-library-only resources, and runtime remote resources must also be recorded; never silently omit them from the mapping metadata
#### 4.3 Value Format Conversions

When converting `values/*.xml` to HarmonyOS JSON format:

**Colors**:
- Android `#RRGGBB` → HarmonyOS `#ffRRGGBB` (prepend `ff` for full opacity)
- Android `#AARRGGBB` → HarmonyOS `#AARRGGBB` (already in correct format, HarmonyOS uses same order)
- Android `#RGB` → expand to `#ffRRGGBB`
- Android `#ARGB` → expand to `#AARRGGBB`

**Dimensions** (for `dimens.xml` → `float.json`):
- `dp` → `vp` (virtual pixels, similar concept)
- `sp` → `fp` (font pixels)
- `px` → keep as `px`
- Plain numbers → append `vp`

**Strings**:
- XML entities (`&amp;`, `&lt;`, `&gt;`, `&quot;`, `&apos;`) → decoded characters
- `\n`, `\t` → preserved
- CDATA sections → extract text content
- String format placeholders (`%1$s`, `%2$d`) → preserved (HarmonyOS uses same format)

**Booleans**:
- `"true"` / `"false"` → `true` / `false` (as JSON booleans)

**Integers**:
- Integer values from `integers.xml` MUST be stored as JSON number type, NOT as JSON strings
- `<integer name="max_lines">3</integer>` → `{"name": "max_lines", "value": 3}` (JSON number `3`, NOT string `"3"`)
- Integer-array item values must also be JSON numbers: `{"value": 100}` not `{"value": "100"}`
- If the source value contains non-numeric content (e.g., a resource reference), resolve the reference first, then convert the resolved value to a JSON number
- If a value cannot be parsed as a number after resolution, log a warning and use `0` as a fallback

**Plurals**:
- Android quantities: `zero`, `one`, `two`, `few`, `many`, `other`
- HarmonyOS quantities: `zero`, `one`, `two`, `few`, `many`, `other` (same set)

### Step 5: Analyze and Resolve Resource Dependencies

Android resources often reference other resources using `@type/name` syntax (e.g., `@color/primary`, `@drawable/icon`). Dependency analysis runs regardless of whether resources came from a decoded APK or source `res/` — the difference is that source-based conversion may have more unresolvable references because library resources are absent.

Read `references/dependency-analysis-rules.md` for the complete dependency extraction patterns. Also use `references/resource-mapping-rules.md` during this step to infer resource function, screen ownership, source category, and type category for the mapping document.

#### 5.1 Build a Resource Value Lookup Table

Before resolving references, build a complete lookup table from whichever resource source is being used. This table maps every resource name to its concrete value:

- **Value resources** (`colors.xml`, `dimens.xml`, `strings.xml`, etc.): parse all `values*/*.xml` files and build `type → name → value` mappings across all qualifier directories
- **File resources** (`drawable/`, `mipmap/`): record `type → name → file_path` for each image or XML drawable
- **Mapping support metadata**: build and maintain side tables for Android screen candidates, resource usage sites, module ownership, and likely library provenance so these can be attached to inventory and mapping rows later

When working from source `res/`, this table will be **incomplete** — it won't contain resources defined in library dependencies. That's expected. The dependency analysis in Step 5.3 will identify these gaps.

#### 5.2 Resolve References to True Values

Scan all converted HarmonyOS resource files and replace resource references with their resolved concrete values:

**In element JSON files** (`color.json`, `float.json`, `string.json`, etc.):
- If a value field contains a HarmonyOS reference like `$color:name`, `$float:name`, `$string:name`, etc., look up the referenced resource in the lookup table
- Replace the reference with the actual resolved value
- Follow reference chains (resource A → resource B → concrete value) up to 5 levels deep to handle transitive references
- If a reference cannot be resolved (e.g., it points to a library resource not in source `res/`, or to a theme attribute `?attr/name`), keep the reference as-is and log it in the report

**Android system resource references** (`@android:color/*`, `@android:dimen/*`, `@android:string/*`, `@android:integer/*`):

These reference Android framework built-in resources that do NOT exist in HarmonyOS. They MUST be resolved to concrete values — never leave `@android:` references in the output. Use the following built-in lookup table for `@android:color/*`:

| Android System Color | Hex Value |
|---|---|
| `@android:color/white` | `#ffffffff` |
| `@android:color/black` | `#ff000000` |
| `@android:color/transparent` | `#00000000` |
| `@android:color/background_dark` | `#ff000000` |
| `@android:color/background_light` | `#ffffffff` |
| `@android:color/darker_gray` | `#ffaaaaaa` |
| `@android:color/holo_blue_bright` | `#ff00ddff` |
| `@android:color/holo_blue_dark` | `#ff0099cc` |
| `@android:color/holo_blue_light` | `#ff33b5e5` |
| `@android:color/holo_green_dark` | `#ff669900` |
| `@android:color/holo_green_light` | `#ff99cc00` |
| `@android:color/holo_orange_dark` | `#ffff8800` |
| `@android:color/holo_orange_light` | `#ffffbb33` |
| `@android:color/holo_purple` | `#ffaa66cc` |
| `@android:color/holo_red_dark` | `#ffcc0000` |
| `@android:color/holo_red_light` | `#ffff4444` |
| `@android:color/primary_text_dark` | `#ffffffff` |
| `@android:color/primary_text_light` | `#de000000` |
| `@android:color/secondary_text_dark` | `#b3ffffff` |
| `@android:color/secondary_text_light` | `#8a000000` |
| `@android:color/tab_indicator_text` | `#ff808080` |
| `@android:color/tertiary_text_dark` | `#80ffffff` |
| `@android:color/tertiary_text_light` | `#54000000` |
| `@android:color/widget_edittext_dark` | `#ff000000` |

For `@android:color/*` values not in this table: if converting from a decoded APK, look up the color in the decoded framework resources (`res/values/colors.xml` from the APK). Otherwise, log a warning and use `#ff000000` (black) as a safe fallback.

For `@android:dimen/*` system dimensions: use the following common values:

| Android System Dimen | Value |
|---|---|
| `@android:dimen/app_icon_size` | `48vp` |
| `@android:dimen/thumbnail_width` | `96vp` |
| `@android:dimen/thumbnail_height` | `96vp` |
| `@android:dimen/dialog_min_width_major` | `65%` |
| `@android:dimen/dialog_min_width_minor` | `95%` |
| `@android:dimen/notification_large_icon_width` | `64vp` |
| `@android:dimen/notification_large_icon_height` | `64vp` |

For any other `@android:type/*` not covered by the tables above, log a warning in the report and substitute a reasonable default value for the type (colors → `#ff000000`, dimens → `0vp`, integers → `0`, strings → `""`).

**Example — system color resolution:**
```json
// Before resolution:
{"name": "bg_default", "value": "@android:color/white"}

// After resolution:
{"name": "bg_default", "value": "#ffffffff"}
```

**Example — color reference resolution:**
```json
// Before resolution:
{"name": "primary_light", "value": "$color:primary"}

// After resolution (primary resolves to #ff6200EE):
{"name": "primary_light", "value": "#ff6200EE"}
```

**Example — dimension reference resolution:**
```json
// Before resolution:
{"name": "margin_double", "value": "$float:margin_base"}

// After resolution (margin_base resolves to "16vp"):
{"name": "margin_double", "value": "16vp"}
```

**In SVG files** (converted XML drawables):
- If a fill or stroke color was a resource reference, resolve it to the actual hex color during SVG generation
- If a dimension was a resource reference, resolve it to the actual numeric value

**In layered-image JSON files**:
- `@drawable/xxx` and `@mipmap/xxx` references → keep as `$media:xxx` (these are file references, not value references — the files themselves are converted)
- `@color/xxx` references → resolve to hex and generate solid-color PNG (as described in section 4.1.1)

**Fallback strategy for unresolvable references in element JSON files:**

After completing the reference resolution pass, scan all element JSON files for any remaining unresolved `$type:xxx` references. These MUST be replaced with concrete fallback values — leaving unresolved references in the output will cause HarmonyOS compilation errors.

- When the resource source is a **decoded APK** (which contains the complete merged resource set), unresolved references indicate a bug in the resolution logic. Still apply fallbacks, but log prominently as errors.
- When the resource source is **source `res/`**, unresolved references are expected for library resources. Apply fallbacks and log as warnings.

**Fallback values by type:**

| Reference Type | Fallback Value | Notes |
|---|---|---|
| `$color:xxx` | `#ff000000` (black) | Safe default for any missing color |
| `$float:xxx` | `0vp` | Zero-dimension fallback |
| `$string:xxx` | `""` (empty string) | Empty string fallback |
| `$integer:xxx` | `0` | Zero integer fallback |
| `$boolean:xxx` | `false` | False boolean fallback |

**Resolution for cross-file references:**
- When building the lookup table (Step 5.1), ensure ALL qualifier directories are scanned, not just `base/`. Color references may chain across qualifier variants (e.g., `base/` defines `primary`, `dark/` overrides it). Use the `base/` variant as the canonical value for resolution.
- When a reference exists in a non-base qualifier but not in `base/`, include it in the lookup table with its qualifier noted.

**Example — fallback applied:**
```json
// Before fallback (unresolvable library color):
{"name": "design_fab_stroke_top_outer_color", "value": "$color:design_fab_stroke_top_outer_color"}

// After fallback:
{"name": "design_fab_stroke_top_outer_color", "value": "#ff000000"}
// Report logs: "WARNING: Unresolved $color:design_fab_stroke_top_outer_color — replaced with fallback #ff000000. Likely source: com.google.android.material:material"
```

#### 5.3 Verify All Dependencies Are Satisfied

After resolution, scan all converted resources for any remaining unresolved references:

1. **Converted resource dependencies**: check that every `$media:xxx`, `$color:xxx`, `$float:xxx`, etc. reference in converted files points to an existing resource in the HarmonyOS output
2. **Layout and menu file dependencies**: scan all `layout*/` and `menu/` files from the resource source for `@type/name` references. Even though layouts and menus won't be migrated as-is (ArkUI uses declarative UI), the resources they reference — strings, colors, drawables, dimensions — must exist in the converted output so the developer has everything needed when rebuilding the UI
3. Mark each dependency as **satisfied** or **unsatisfied**
4. **When using source `res/`**: unsatisfied dependencies are expected — they likely come from library resources. Parse `build.gradle` / `build.gradle.kts` to identify declared library dependencies (e.g., AndroidX, Material Components, third-party libraries). In the report, correlate unsatisfied references with likely library sources where possible (e.g., `@color/material_xxx` likely comes from Material Components library)
5. Use the dependency graph and reference locations to infer screen ownership for resources whenever possible. If a resource is referenced from multiple screens, record all of them or mark it `Common`; if it is app-wide (launcher icon, theme resource, app name), mark it `Global` or `Launcher` as appropriate.

### Step 6: Verify Completeness

After conversion and dependency resolution, verify the output:

1. Build a list of all resource files found in the resource source directory
2. For each, check if it was converted or marked as unmappable
3. For converted resources, verify the target file exists in the HarmonyOS project
4. For `values/*.xml` entries, verify each individual resource entry (string, color, dimen, etc.) appears in the corresponding JSON file
5. Flag any resources that were missed
6. Verify all dependencies from converted resources are satisfied (all references resolved to true values)
7. Verify all dependencies from layout and menu files are satisfied — any missing resources should appear in the Unsatisfied Dependencies section of the report
8. **Cross-validate with existing HarmonyOS UI code**: If `harmony_project_dir` already contains `.ets` source files (i.e., it's an existing project with UI code already converted), scan ALL `.ets` files for `$r('app.media.xxx')` resource references and cross-check against the converted `media/` resources:
   a. For each `$r('app.media.xxx')` reference found in `.ets` files, verify that a corresponding file `xxx.*` (any extension: .png, .svg, .jpg, etc.) exists in the output `resources/base/media/` directory
   b. For any referenced but missing media resource, **create a placeholder SVG** file: a simple 24x24 SVG with a colored rectangle and the resource name as text, placed in `base/media/`. This ensures the project compiles.
   c. Log all placeholder-created resources prominently in the conversion report under a dedicated "Placeholder Resources Created" section, so the developer knows these need to be replaced with real assets
   d. Also scan for `$r('app.string.xxx')`, `$r('app.color.xxx')`, `$r('app.float.xxx')` references and verify those exist in the corresponding element JSON files
9. Before finishing verification, ensure every Android resource inventory row and every mapping row has the required metadata fields from `references/resource-mapping-rules.md`. If some fields cannot be proven, populate them with the rule-defined fallback labels (`Unknown`, `Common`, `Global`, `N/A`) rather than leaving them blank.

**Placeholder SVG template** (for missing media resources):
```svg
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <rect width="24" height="24" fill="#CCCCCC"/>
  <text x="12" y="16" font-size="4" text-anchor="middle" fill="#666666">RESOURCE_NAME</text>
</svg>
```
Replace `RESOURCE_NAME` with the actual resource name (truncated if too long).

### Step 7: Generate Report

Output the standard conversion report with these sections:

```
# Android to HarmonyOS Resource Conversion Report

## Build Status
- Build attempted: Yes/No
- Build result: Success / Failed / Skipped
- Build error (if failed): <error summary>
- APK source: <"freshly built" / "cached previous build" / "none — using source res/">
- Resource source: <"decoded APK (complete)" / "source res/ (may be missing library resources)">
- Resource source path: <path>

⚠️ **Note** (if source res/ was used): Resources were converted from the project's source `res/` directory because no APK was available. Library-provided resources (from Maven dependencies, AARs) are NOT included. References to library resources will appear as unsatisfied dependencies below. To get a complete conversion with all library resources, fix the build and re-run.

## Library Dependencies (from build.gradle)
Libraries declared in the project's build.gradle that may provide resources:
| Library | Group:Artifact | Likely Resource Prefixes |
|---|---|---|
| Material Components | com.google.android.material:material | @color/material_*, @dimen/material_*, @style/Widget.Material* |
| AndroidX AppCompat | androidx.appcompat:appcompat | @color/abc_*, @drawable/abc_* |
| ... | ... | ... |

(This section helps identify which unsatisfied dependencies come from which libraries.)

## Summary
- Resource source: <decoded APK / source res/>
- Total Android resource files found: <count>
- Successfully converted: <count>
- Unmappable (no HarmonyOS equivalent): <count>
- Failed: <count>
- Resource references resolved: <count>
- Unresolved references (library resources missing): <count>
- Unresolved references (other reasons): <count>

## Conversion Details

### Successfully Converted Resources
| Android Source | HarmonyOS Target | Type | Notes |
|---|---|---|---|
| res/values/strings.xml | resources/base/element/string.json | values→element | 25 strings converted |
| res/drawable/icon.png | resources/base/media/icon.png | media copy | Direct copy |
| res/drawable-hdpi/bg.png | resources/ldpi/media/bg.png | qualified media | hdpi→ldpi |
| ... | ... | ... | ... |

### Qualifier Mappings Applied
| Android Qualifier Dir | HarmonyOS Qualifier Dir | Files Converted |
|---|---|---|
| drawable-hdpi | ldpi/media | 5 |
| values-ar | ar/element | 3 |
| ... | ... | ... |

### Resource Reference Resolution
References in converted resources that were resolved to their actual values.

| Resource File | Reference | Resolved Value | Resolution Chain |
|---|---|---|---|
| base/element/color.json → primary_light | $color:primary | #ff6200EE | @color/primary → @color/md_blue_500 → #6200EE |
| base/element/float.json → margin_double | $float:margin_base | 16vp | @dimen/margin_base → 16dp → 16vp |
| ... | ... | ... | ... |

### Layout & Menu Resource Dependencies
Dependencies from layout/menu files (not converted to HarmonyOS, but needed when rebuilding the UI in ArkUI).

| Source File (not converted) | Dependencies | All Satisfied? |
|---|---|---|
| layout/activity_main.xml | @string/app_name ✅, @drawable/bg_header ✅, @color/primary ✅ | Yes |
| layout/fragment_settings.xml | @string/settings_title ✅, @drawable/ic_back ❌ (library) | No |
| menu/main_menu.xml | @string/menu_share ✅, @drawable/ic_share ❌ (library) | No |
| ... | ... | ... |

### Unmappable Resources
| Android Source | Reason |
|---|---|
| res/layout/activity_main.xml | Layout XML has no HarmonyOS equivalent (use ArkUI) |
| res/drawable/ripple_effect.xml | XML drawable not supported |
| ... | ... |

### Unmapped Resources (Unsupported Qualifiers)
| Android Source Dir | Qualifier | Reason |
|---|---|---|
| res/values-sw600dp/ | sw600dp | No HarmonyOS equivalent — skipped |
| res/values-w480dp/ | w480dp | No HarmonyOS equivalent — skipped |
| ... | ... | ... |

### Unresolved References (Fallback Applied)
| Resource File | Original Reference | Fallback Value | Reason | Likely Source |
|---|---|---|---|---|
| drawable/bg_themed.xml | ?attr/colorSurface | N/A (kept as-is) | Theme attribute — cannot resolve statically | N/A |
| element/color.json → material_blue | @color/design_default_color_primary | #ff000000 | Library resource not in source res/ | com.google.android.material:material |
| ... | ... | ... | ... | ... |

### System Resources Resolved
| Resource File | System Reference | Resolved Value |
|---|---|---|
| element/color.json → bg_white | @android:color/white | #ffffffff |
| element/color.json → divider | @android:color/darker_gray | #ffaaaaaa |
| ... | ... | ... |

### Nine-Patch Files Renamed
| Original Name | Renamed To | Source Directory |
|---|---|---|
| abc_btn_default.9.png | abc_btn_default_9.png | drawable-mdpi |
| ... | ... | ... |

### Placeholder Resources Created
Media resources referenced in `.ets` UI code but not found in converted resources. Placeholder SVGs were created to allow compilation — these MUST be replaced with real assets.
| Resource Name | Referenced In | Placeholder File |
|---|---|---|
| ic_tab_home | pages/MainPage.ets | base/media/ic_tab_home.svg |
| ic_tab_profile | pages/MainPage.ets | base/media/ic_tab_profile.svg |
| ... | ... | ... |

### Failed Conversions
| Android Source | Error |
|---|---|
| ... | ... |

### Verification Results
- All resources accounted for: Yes/No
- Missing resources: <list if any>
- All references resolved: Yes/No
- Unresolved references: <count> (<count> due to missing library resources, <count> other)
```

### Step 8: Generate Resource Mapping Document

After the standard conversion report is written, generate a second markdown document at `resource_mapping_path`.

Read `references/resource-mapping-rules.md` and write the mapping markdown with these required sections:

1. **Metadata**
   - `android_project_dir`
   - `harmony_project_dir`
   - Resource source
   - Resource source path
   - Build result
   - Generation timestamp

2. **Android Resource Inventory**
   - One row per Android resource item
   - Required columns: Android Resource Path, Resource Name, Function, Screen(s), Source Category, Type Category, Status, Notes

3. **Android → HarmonyOS Mapping Details**
   - One row per mapping record
   - Required columns: Android Resource Path, Android Screen(s), Android Source Category, Android Type Category, HarmonyOS Target, Mapping Kind, Notes

4. **Unmapped / Unmappable / System / Remote Summary**
   - Explicitly list resources with no direct HarmonyOS target, Android framework resources, library-only resources inferred from the APK or dependency graph, and runtime remote resources

5. **Quick Findings**
   - Summarize important review findings such as launcher icons from `mipmap`, probable third-party library assets (`abc_*`, `mtrl_*`, `design_*`), and resources present only in the decoded APK but not in source `res/`

**Hard requirements for the mapping markdown:**
- Never omit an Android resource silently
- For `values/*.xml`, inventory and mapping rows must be at entry granularity using `file_path#tag/name`
- Every mapping row must include the Android-side Screen(s), Source Category, and Type Category columns
- If one Android resource maps to multiple HarmonyOS outputs, emit multiple mapping rows
- If no HarmonyOS target exists, write `N/A` in the HarmonyOS Target column and explain why in Notes


## Important Notes

- Always read `references/conversion-rules.md` for the complete, detailed conversion rules before starting conversions. The tables above are summaries.
- Always read `references/resource-mapping-rules.md` before producing `resource_mapping_path`. It defines the inventory schema, mapping schema, screen attribution rules, source categorization rules, type categorization rules, and markdown output format.
- **Build is best-effort**: The APK build + decoding is attempted first because the decoded APK is the most complete resource source (it includes library dependencies). But if the build fails, conversion proceeds from source `res/` — a partial conversion with clear reporting is far more useful than no conversion at all.
- **XML drawable conversion is critical**: Android XML drawables (`<vector>`, `<shape>`, `<layer-list>`, `<selector>`) must be converted to SVG format, not skipped. HarmonyOS supports SVG in `media/`. Read `references/xml-drawable-to-svg-rules.md` for the detailed conversion rules for each drawable type.
- **Dependency analysis always runs**: Read `references/dependency-analysis-rules.md` for the complete dependency extraction patterns and reference formats. Even when converting from source `res/` with missing library resources, dependency analysis is essential — it tells the developer exactly which references are broken and why, so they can address them manually or fix the build.
- **APK decoding**: The decoder is `a2h-resource`, a pure-Node.js resource decoder published to npm (requires Node.js `>= 20`; no other runtime). Install it with `npm install -g a2h-resource` and run `a2h-resource <apk> -o <out>`, or run it on-demand with `npx --yes a2h-resource <apk> -o <out>`. It covers resource extraction only — it does not disassemble `classes.dex` or repackage APKs, neither of which this skill needs. It decodes a single resource package (the app's); if it errors out or the APK is a rare multi-package/split APK, fall back to converting from the project's source `res/` directory (as in Step 3).
- When parsing Android XML resource files, handle XML namespaces, comments, and attributes correctly.
- For `values/` XML files, each `<resources>` element can contain multiple resource entries — extract ALL of them.
- When multiple Android value files contribute to the same HarmonyOS JSON file (e.g., both `strings.xml` and custom `app_strings.xml` both contain `<string>` entries), merge them into a single JSON file.
- Preserve resource names exactly as they appear in Android (they serve as identifiers).
- If an element JSON file (like `string.json`) already exists from the template, merge new entries into it rather than overwriting — but template defaults can be replaced if they conflict.

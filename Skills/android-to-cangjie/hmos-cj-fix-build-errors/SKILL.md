---
name: hmos-cj-fix-build-errors
description: Build a HarmonyOS Cangjie project via CLI and automatically fix compile errors in a loop until the build succeeds.
argument-hint: <harmony_project_dir> [--unsigned]
allowed-tools: Agent, Read, Write, Edit, Glob, Grep, Bash
type: tool
domain: engineering
---

# HarmonyOS Cangjie Auto Build & Fix

Automatically build a HarmonyOS NEXT Cangjie project from the command line, parse `.cj` compile errors, fix them, and retry — repeating until the build succeeds.

- **HarmonyOS Project**: `$ARGUMENTS[0]` (the project root, e.g. `D:/MyHmosApp`)
- **--unsigned** (optional): if any argument equals `--unsigned`, build an unsigned HAP. **Default is signed.** This flag is passed straight through to `build.py` (which accepts `--project-root` and `--unsigned`). No signing config is pre-checked; signing problems are handled reactively by the build-fix loop (see Step 1.2). `build.py` always builds the configured `default` product; in unsigned mode it temporarily strips `signingConfig` from `build-profile.json5` and restores it afterward.

Expected outputs:

- `build-fix-report.md`
- `build-fix-commit-info.md`
- A copied HAP after a successful build as `entry-default-signed.hap` or `entry-default-unsigned.hap`
- `<project-dir>/build.log`

Output directory means the caller-provided `<output_path>` when this skill is invoked by another agent, otherwise the current working directory.

---

## Knowledge Architecture

Error fixes powered by three-layer Cangjie knowledge base. Query in order; stop at the first layer that yields a deterministic fix.

### Layer 1 — Embedded Reference Files (local, always available)

**定位**：确定性速查。覆盖最常见的语法规则、API 签名、项目结构，答案可直接从表格/示例中读出，无需推理。

| File | Covers | Route to this file when... |
|------|--------|---------------------------|
| `references/cangjie-syntax-reference.md` | Package/import, basic types, class/struct/enum, functions, error handling, pattern matching, type conversion, anti-patterns, common compile error table | Error is about syntax, type rules, "what does this keyword/construct do", or appears in the common error table |
| `references/cangjie-stdlib-cheatsheet.md` | Import path index, ArrayList/HashMap/DateTime/String/File/JSON/logging API signatures, ArkUI core imports | Error is about a missing symbol/import, or "does method X exist on type Y / what is its signature" |
| `references/harmonyos-cangjie-project.md` | Directory layout, build config (build-profile.json5, cjpm.toml, module.json5), ArkUI decorators/components, resource references, build commands | Error is about project configuration, build pipeline, ArkUI component/decorator usage, or resource resolution |

**升级条件**：读完相关 section 后仍无法确定修复方式；或错误涉及的 API/construct 在三个文件中均无记载。

> **@State/@Builder 宏展开报错专项**：遇 `@State`/`@Prop`/`@Link`/`@Builder` 宏展开报错（`undeclared identifier 'ObservedProperty'` / `None` 多构造函数歧义 / 行号对不上源码 / 跨包引用失败），根因 90% 是缺 import 或通配符 import 符号冲突，解法见 `../hmos-batch-ui-align/references/gotchas/cangjie-ui-gotchas.md` §A2/A2b。**严禁直接弃用宏改 `var`/内联绕过编译错误**——那会产出 UI 不响应数据变化的静态死页面（@State）或丢失组件复用（@Builder），属无效产物。修复时优先补 import + Context7 验证（UI 库 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`）。

### Layer 2 — context7 MCP Knowledge Base (remote, semantic search)

**定位**：语义搜索与深度查询。覆盖 Layer 1 未收录的 API 用法、组合场景、迁移模式。

- **Primary**: `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb` (22k snippets — X2CJ migration patterns, Cangjie+HarmonyOS API)
- **Secondary**: `/cangjielanguage/cangjie_docs` (3275+ snippets — official Cangjie language reference)

Query procedure:
1. Resolve library ID via `resolve-library-id`
2. Call `query-docs` with concise query (error message key terms + symbol/API name)
3. Apply fix only if the returned documentation makes the fix deterministic
4. If both libraries return no relevant result, proceed to Layer 3

**升级条件**：Layer 1 无相关内容；或返回结果不足以给出确定性修复。

### Layer 3 — Evolution.md (project understanding + Cangjie knowledge gaps)

**定位**：学习沉淀。不是 bug 修复记录，而是通过构建修复过程**补全对项目的理解**、**修正对 Cangjie 的认知盲区**。每次 build-fix 结束后，只写"我之前不知道/理解错了什么"。

- Path: `<project-dir>/Evolution.md` (project root)
- **Read**: **Before starting the build-fix loop** (Step 1), read Evolution.md end-to-end once. It contains project-specific conventions and known Cangjie pitfalls that Layer 1/2 don't cover. Do NOT re-read per-error; use it to establish context before fixing.
- **Write**: After build succeeds, append entries **only** when the fix cycle revealed something new — either about this project or about Cangjie.

#### Two kinds of entries

**A. Project Understanding** — 本项目的特殊约定、隐式依赖、非标准结构：
- 特殊的目录组织（非 `model/` `pages/` 结构）
- 自定义 package 命名规则（不是默认 `ohos_app_cangjie_entry`）
- 项目依赖的特殊第三方库 / 内部 cjpm 依赖
- module.json5 中自定义的 ability 命名、权限组合
- 资源文件的组织约定（不是标准 base/element/media 结构）
- build-profile.json5 中特殊的构建配置（非默认 abiFilters、特殊 signingConfig）
- 项目对某个 API 的封装/包装类（项目自己封装了 HttpUtil 代替直接用 stdx，导致缺 import 时应找项目封装而非 std）

**B. Cangjie Knowledge Gaps** — Cangjie 语言/API 层面我之前理解错了的：
- 误以为某 API 签名是 X，实际是 Y（例如 ArrayList.add 的参数顺序、match 的语法细节）
- 某类型/语法在 Cangjie 中不存在（误以为有 throw string，实际只能 throw Exception）
- 类型转换的陷阱（如 Int64.parse 的行为与预期不同、Option 的 `?` 用法细节）
- ArkUI Cangjie 与 ArkTS 的 API 差异（同名组件参数不同、装饰器行为不同）
- 构建系统/编译器的特殊行为（如某错误码的真实含义不是字面意思）

**Do NOT write**:
- 纯拼写错误 / 标识符打错
- 缺 import（std/kit 常见包，Layer 1 已覆盖）
- package 路径与目录不匹配（机械问题）
- 缺分号/括号等 trivial syntax 错误
- "修复了 X 错误"这种过程记录——沉淀的是认知，不是流水账
- 首次构建即成功，没有学到新东西

#### Entry Format

```markdown
## [学到什么的简洁标题]

- **日期**：YYYY-MM-DD
- **类别**：[项目理解 / Cangjie认知]
- **之前的错误认知**：[我之前以为是怎样的]
- **实际情况**：[实际上是怎样的]
- **证据/示例**：
  ```cangjie
  // 能说明问题的代码片段或报错
  ```
- **影响**：[以后遇到什么情况要注意这个]
- **关键词**：[检索用关键词]
```

Rules: append-only; never modify existing entries (add correction note below if an entry turns out wrong); entries should be short, factual, and re-readable before the next build-fix run.

---

## Step 0: Validate Inputs & Setup Environment

1. **Verify project exists** — Check that `$ARGUMENTS[0]` contains `build-profile.json5`, `entry/src` directory, `oh-package.json5`.

2. **Required environment** — `build.py` reads the variables below. When absent, it falls back to the OS-specific defaults below and validates each resolved path exists on disk.

   | Variable | build.py fallback (when env var absent) | Purpose |
   |---|---|---|
   | `DEVECO_HOME` | `C:/Soft/DevEco Studio` (Win) / `/opt/DevEco-Studio` (Linux) / `/Applications/DevEco-Studio.app/Contents` (macOS) | DevEco Studio install root (build.py derives `DEVECO_SDK_HOME`, `JAVA_HOME` from it) |
   | `DEVECO_CANGJIE_PATH` | `~/.cangjie-sdk/6.1/cangjie` | Cangjie SDK path |

   Do NOT preflight these manually in this skill; let `build.py` fail with `错误: <label> 不存在: <path>` if any required path is missing.

   `build.py` does not read `DEVECO_SDK_HOME` or accept a DevEco Studio path argument. It derives `DEVECO_SDK_HOME` from `DEVECO_HOME`.

   `build.py` does not read `CANGJIE_STDX_PATH` directly. If a project's `cjpm.toml` references it, hvigor/cjpm resolves it during the build and reports the resulting path error.

   `DEVECO_CANGJIE_PLUGIN_ENABLED=true` is hardcoded inside `build.py`.

3. **Build Mode** — Default is **signed**; `--unsigned` in arguments switches to unsigned. Do NOT pre-check signing config in either mode — let `build.py` run and handle any signing failure reactively (Step 1.2).
   - **Default (no `--unsigned`)**: run `build.py` without `--unsigned`. It keeps `signingConfig` and produces a signed HAP. Record the actual HAP type.
   - **`--unsigned`**: pass `--unsigned` through to `build.py`. It strips `signingConfig` for the build and restores `build-profile.json5` afterward, producing an unsigned HAP.

---

## Step 1: Build-Fix Loop

Maximum **20 iterations**.

### 1.1 Run CLI Build

Use the bundled `build.py`. Default builds a **signed** HAP; append `--unsigned` only when the skill was invoked with `--unsigned`, or when falling back per Step 1.2:

```bash
python "<skill_dir>/build.py" --project-root "<project-dir>"
# unsigned mode / signing fallback:
python "<skill_dir>/build.py" --project-root "<project-dir>" --unsigned
```

`build.py` internally runs `ohpm install --all` → `SyncCangjieResource` → `assembleHap`. Handles all platform differences. Writes `<project-dir>/build.log`. Timeout: 300000ms (5 minutes).

### 1.2 Check Build Result

**assembleHap completion standard**: the build output contains `BUILD SUCCESSFUL` (build.py also prints `构建完成` on success). Presence = assembleHap completed; absence = not completed. Use this single标准 to route between the signing branches below.

- **assembleHap completed** (`BUILD SUCCESSFUL` / `构建完成`, or exit 0):
  - If the output also contains a **signing-related** message (see keyword list below) → record it as a **signing blocker** in the report, but treat the build as **successful**: go to Step 1.6 and Step 2. (Do NOT fall back to `--unsigned`; the HAP was produced.)
  - Otherwise → normal success: exit loop, go to Step 1.6 and Step 2.

- **Environment blocker** — stop immediately, do not enter fix loop:
  
  | Trigger | Fix |
  |---|---|
  | `错误: DevEco Studio 不存在` or `错误: DevEco Cangjie SDK 不存在` | `ht init` — user-facing path variable points to wrong location |
  | `错误: DevEco SDK/Java Runtime/ohpm/Node/hvigorw 不存在` | Report the missing path to the user: "`<path>` does not exist. These are directories/files bundled with DevEco Studio — would you check if it's present on your machine? If not, please check your DevEco Studio installation integrity." |

- **assembleHap NOT completed** (no `BUILD SUCCESSFUL`) **and error is signing-related** → **fall back to unsigned**: do NOT enter the source-fix loop for this. Re-run `build.py` once with `--unsigned` (Step 1.1) and re-check this step. If the unsigned build also fails for a non-signing reason, proceed to parse errors (1.3). Note the fallback in the final report (Build Type = Unsigned, reason = signing failure fallback).

- **assembleHap NOT completed** and error is NOT signing-related (`ERROR` / `BUILD FAILED`) → parse errors, continue to 1.3.

**Signing-related keywords** (case-insensitive, match any): `signingConfig`, `SigningConfigs`, `Init keystore failed`, `keystore password`, `key store file`, `bundleName ... does not match ... SigningConfigs`, `sign`/`signature` task failures under `:default@SignHap`. When unsigned mode is already active and signing config has been stripped, signing errors should not recur; if one still does, treat it as a normal build error.

### 1.3 Parse Errors

Extract error information from build output. Cangjie error formats:

```
<file-path>.cj:<line>:<col>: error: <message>
ERROR: <file-path>.cj:<line>:<col> - <message>
File: <file-path>.cj:<line>:<col>
error: <message>
 ==> <file-path>.cj:<line>:<col>:
  |
N |     <source-line>
  |     ~~~~~^ <detail>
```

Each parsed Cangjie source error must include `file`, `line`, `column` (when present), non-empty `message`, and `category` (`cangjie-source-error` or `unsupported-source-error`).

Keep schema/config/toolchain errors separate from source compile errors. Group errors by file. Focus on **errors**, not warnings.

### 1.4 Fix Errors

Fix strategy:

**Before the loop starts**: Read `<project-dir>/Evolution.md` end-to-end once if it exists. Absorb project conventions (custom package structure, internal utility classes, non-standard config) and known Cangjie pitfalls from previous runs.

**Per error**: query layers in order; stop at the first that yields a deterministic fix:

1. **Layer 1** — Route error to the right reference (see routing table above), read the relevant section, apply fix if obvious.
2. **Layer 2** — If Layer 1 has no answer, query context7. Apply fix only if documentation makes it deterministic.
Context7 Query Rules: 
   - `query-docs` with library-id = `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`, question = "your question"
   - a good question should include the *relevant type* in Cangjie type system. For example: "convert String to Rune", "@Component examples", ...
3. **Layer 3** — If Layer 1+2 both fail, search Evolution.md again for anything matching this specific error.
4. **Unsupported** — If all three layers fail, record as `unsupported-source-error` (file, line, message, category, analysis). If no file was changed this iteration, stop the loop.

**After the loop succeeds**: Write Evolution.md entries for any project understanding or Cangjie knowledge gaps discovered during the fix cycle (per Layer 3 write-back rules).

**Rules for Cangjie fixes**:
- Only consider parsed `.cj` source errors for source repair.
- Do NOT apply ArkTS fix patterns to `.cj` files.
- Unknown Cangjie errors that survive Layer 1 + Layer 2 are report-only: `unsupported-source-error`.
- Apply a Cangjie source edit only when deterministic. If no file was changed in the iteration, stop the loop and write remaining errors.

### 1.5 Log Progress

After each iteration, report: iteration number, error count, fixes applied, whether re-building. Go back to **1.1**.

---

### 1.6 Copy HAP to Output Directory

1. Locate the HAP:
   - Signed: `entry/build/default/outputs/default/*-signed.hap`, fallback to newest `*-signed.hap` under `entry/build/**/outputs/**`.
   - Unsigned: same pattern for `*-unsigned.hap`.
2. Copy to the output directory using the canonical filename:
   - Signed: `entry-default-signed.hap`
   - Unsigned: `entry-default-unsigned.hap`
3. Verify source/destination size match.

---

## Step 2: Build Success — Write Reports and Evolution

If build succeeded, review what you learned during the fix cycle. Append Evolution.md entries **only** if you discovered new project conventions or corrected a Cangjie misunderstanding (per Layer 3 entry categories above). Do not write trivial process records. Then write `build-fix-report.md` with:

1. **Build Status**: SUCCESS / FAILED / BLOCKED
2. **Build Type**: Signed HAP or Unsigned HAP (note if it resulted from a signing-failure fallback to `--unsigned`)
3. **Signing**: for signed builds, confirm signing config used; if a signing blocker was recorded while assembleHap still completed (Step 1.2), report it here as a blocker without downgrading Build Status
4. **Iterations**: Build-fix cycles completed
5. **Total Errors Fixed**: Count across all iterations
6. **Summary of Changes**: Files modified and what was fixed
7. **Output HAP Path**: Source and copied paths
8. **Cangjie Environment**: `DEVECO_HOME`, `CANGJIE_SDK_HOME`, and any blocker code
9. **Remaining Errors**: file, line, message, category, analysis for each unhandled error
10. **Commit Info**: Write `build-fix-commit-info.md` (commit the changes if build succeeded AND errors were fixed > 0; otherwise `commit_id: none`)

---

## Important Notes

- **Timeout**: Build commands may take up to 5 minutes. Use 300000ms timeout.
- **Max iterations**: 20. Report remaining errors if still failing.
- **Don't over-fix**: Only fix errors reported by the compiler.
- **Read before edit**: Always read a file before modifying it.
- **One error can cause many**: A root-cause fix may resolve multiple errors. Rebuild to verify.
- **Quote all paths**: Paths may contain spaces.
- **Run from project root**: Build commands execute with cwd set to the HarmonyOS project path.

---

## References

### Layer 1 — Embedded Reference Files

- `references/cangjie-syntax-reference.md` — Language syntax, type system, control flow, error handling, anti-patterns, common error table
- `references/cangjie-stdlib-cheatsheet.md` — Import path index, std collection/time/fs/json/logging API signatures
- `references/harmonyos-cangjie-project.md` — Project layout, build config, ArkUI decorators/components, build error table

### Layer 2 — context7 MCP

- `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb` (primary — X2CJ migration patterns)
- `/cangjielanguage/cangjie_docs` (secondary — official Cangjie language reference)

### Layer 3 — Project Evolution Log

- `<project-dir>/Evolution.md` — per-project accumulated learning: project-specific conventions + Cangjie knowledge gaps discovered during build-fix sessions

## Common Error Patterns

note: `quoted` part may differ in real scenarios.

### let binding does not meet UI component.

error message:
let `data` = `getWeatherData()` does not meet UI component.

explanation:
@Builder functions (like build()) can only contain UI component syntax in Cangjie ArkUI — no let variable declarations. 

suggestion:
1. if the binded variable is used only once, or the statement is very short: inline the variable assignment.
2. if is used multiple times: extract the variable as the return value of a plain function (without @Builder) outside of the @Builder function.
after inlinement and function extraction, consider:
if the @builder function has too deep nesting, extract part of the function as another @Builder function to reduce the nesting level.

### cjpm bin-dependencies path not found

**configuration error — not a code error**

error message:
Error: can not find path `'/windows_x86_64/dynamic/stdx'` which is listed in `'target.x86_64-w64-mingw32.bin-dependencies'` field at `.\cjpm.toml`

explanation:
`cjpm.toml`'s `bin-dependencies.path-option` declares a path that, after resolution, does not exist on this machine. The error message shows the fully resolved absolute path, but the original `path-option` in `cjpm.toml` may be:
- an absolute path → breaks when the project is built on a different device with a different directory layout.
- a relative path → likewise breaks across devices where the working directory differs.
- an environment variable reference (e.g. `${CANGJIE_STDX_PATH}/...`) → breaks when the variable is unset or misconfigured.

In all cases, `build.py` → `hvigor` → `cjpm build` resolves the path and fails when it doesn't exist.

suggestion:
1. read the `path-option` in `cjpm.toml` to see the original form (absolute, relative, or env-var-based).
2. if it uses an env var, check the variable's current value and tell the user: "`${VAR}` is currently `<value>`, but the resolved path `<resolved>` does not exist"; if it's one that `ht init` manages, add: " — hint: you may fix it via `ht init`".
3. if it's an absolute or relative path, check whether the directory exists at a different location on this machine and tell the user what doesn't match — the path likely needs updating for this device.

### signing config bundleName mismatch

**configuration error — not a code error**

> hvigor ERROR: 00303074 Configuration Error
Error Message: The bundleName in app.json5/hvigorfile.ts does not match the bundleName in the generated SigningConfigs. At file: C:\w\MyApplication6\build-profile.json5

explanation:
when human created the signing config, the bundleName in the signing config must match the bundleName in app.json5 or hvigorfile.ts. If not, the error message will be shown.

suggestion:
1. check the bundleName in app.json5 or hvigorfile.ts.
2. suggest humans to re-create the signing config in DevEco Studio, using the correct bundleName, or
3. askUserQuestion: "What is the bundleName used in the signing config? Please check Project Structure > Signing Config in DevEco Studio.", then update the bundleName in app.json5 or hvigorfile.ts accordingly.

### other errors

Error: root package 'ohos_app_cangjie_entry' imports package 'stdx.encoding.json' in its source code, but it is not added as a dependency in cjpm.toml

cyclic dependency:
ohos_app_cangjie_entry -> ohos_app_cangjie_entry

ERROR: 11014003 Init keystore failed
Error Message: keystore password was incorrect

explanation:
* Try the following: 
 > The key store file does not exist, please check the key store file path.
 > Incorrect keystore password, please input the correct plaintext password.
 > The keystore was created by a newer JDK version, please use the same JDK version
	 Detail: Please check the message from tools.

suggestion:
1. ask human to re-sign the project via Project Structure > Signing Config in DevEco Studio.
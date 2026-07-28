# 仓颉转换 Gotchas（陷阱集）

本目录集中收录 Android → 仓颉（Cangjie / ArkUI-CJ）迁移过程中已踩过的坑，**转换前必读**。每条均给出：错误写法 ❌、正确写法 ✅、报错信息、根因。

## 目录结构

| 文件 | 范围 | 何时查 |
|---|---|---|
| [cangjie-language-gotchas.md](./cangjie-language-gotchas.md) | 仓颉**语言语法**陷阱（枚举/Option/match/导入/函数签名/默认参数/构造调用等） | 写任何 `.cj` 代码、把 Java/Kotlin 语法翻成仓颉时 |
| [cangjie-ui-gotchas.md](./cangjie-ui-gotchas.md) | 仓颉 **ArkUI** 陷阱（宏/资源/组件方法签名/对齐枚举/ForEach/padding/布局容器/映射表可信度等） | 转换 UI 组件、布局、状态管理、资源引用时 |

## 与其他文档的关系

- **本目录是陷阱的唯一权威源**（带报错信息和根因解释），**单点维护**。
- `../conversion-procedure.md` 不内联陷阱，只有 **Phase 0 指令**指明子代理转换前用 Read 读本目录两文件。
- `../../SKILL.md` 不内联陷阱表，只有一个指引段落指向本目录。
- **新增/修改陷阱只改本目录**，conversion-procedure.md 的 Phase 0 指令和 SKILL.md 的指引段落保持不动。

## 陷阱来源

1. 2026-06-24 实战修编译错误（项目 `root/MyApplication6/entry/src/main/cangjie/`，7 类错误）。
2. 历次转换中反复触发的签名/枚举不匹配。
3. 2026-06-25 用 Context7 核对 `mappings/android-to-harmonyOS-ui-atomic-component-mapping-reference.md` 发现的映射表错误——见 UI gotchas 末节「映射表可信度」。

> Context7 UI 库用 `/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`（仓颉原生迁移库）；语言库用 `/cangjielanguage/cangjie_docs`。⚠️ UI 库第 3 段是**连字符** `cangjie-x2cj`，下划线写法会报 `Library not found`（曾因此误判库失效，实为库 ID 拼写错误）。详见 UI gotchas H 节。

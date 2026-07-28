# MVVM / 状态管理参考文档 — 说明

本目录是仓颉（Cangjie）状态管理 / MVVM 的官方开发文档，供 Step 3 改码时查阅。

- **导入约定（重要）**：示例代码使用
  - `import kit.ArkUI.*`
  - `import ohos.arkui.state_macro_manage.*`

  与本项目真实仓颉工程及本 skill 的 `dev_pattern.md` / `syntax_error.md` 一致，能通过本项目 Cangjie SDK 的 `cjpm build`。
- **文件集**：16 篇（`cj-mvvm.md` + 各装饰器 `cj-macro-*.md` + 应用级存储 `cj-appstorage/localstorage/persiststorage/environment.md` + 概述/最佳实践）。
- **状态管理版本**：仓颉仅支持**状态管理 V1**，不支持 V2（生成代码时不要使用 V2 写法）。

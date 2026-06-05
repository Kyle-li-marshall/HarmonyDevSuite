# 应用框架 Kit 索引 (二级 TOC)

共 681 份文档，14 个 Kit。

> **用法**：先读本文件确定 Kit，再加载对应的 `INDEX_应用框架_{Kit}.md`，获取精确文件路径。

---

## Kit → 索引文件映射

| Kit | 文档数 | 关键词/范围 | 索引文件 |
|-----|--------|------------|----------|
| ArkUI（方舟UI框架） | 356 | UI组件（Button/Text/List/Grid/Navigation等）、动画、手势、窗口、屏幕管理 | `INDEX_应用框架_ArkUI.md` |
| Ability Kit（程序框架服务） | 118 | UIAbility、ExtensionAbility、Want、Context、Bundle管理 | `INDEX_应用框架_AbilityKit.md` |
| ArkWeb（方舟Web） | 67 | Web组件、WebviewController、Cookie/Storage管理 | `INDEX_应用框架_ArkWeb.md` |
| ArkTS（方舟编程语言） | 48 | collections容器、taskpool、worker、util工具、buffer、XML/JSON解析 | `INDEX_应用框架_ArkTS.md` |
| ArkData（方舟数据管理） | 25 | relationalStore、preferences、distributedKVStore、dataShare、UDMF | `INDEX_应用框架_ArkData.md` |
| UI Design Kit（UI设计套件） | 14 | HDS设计组件（HdsNavigation/HdsTabs等）、符号注册 | `INDEX_应用框架_UIDesignKit.md` |
| Core File Kit（文件基础服务） | 13 | 文件读写(fs)、picker选择器、文件分享、端云同步 | `INDEX_应用框架_CoreFileKit.md` |
| Form Kit（卡片开发服务） | 9 | FormExtensionAbility、卡片数据绑定、卡片管理 | `INDEX_应用框架_FormKit.md` |
| IME Kit（输入法开发服务） | 8 | 输入法框架、输入法服务、输入法面板 | `INDEX_应用框架_IMEKit.md` |
| Localization Kit（本地化开发服务） | 7 | i18n国际化、intl、resourceManager资源管理 | `INDEX_应用框架_LocalizationKit.md` |
| Background Tasks Kit（后台任务开发服务） | 6 | 后台任务管理、延迟调度、代理提醒 | `INDEX_应用框架_BackgroundTasksKit.md` |
| Accessibility Kit（无障碍服务） | 5 | 辅助功能扩展能力 | `INDEX_应用框架_AccessibilityKit.md` |
| Data Augmentation Kit（数据增强服务） | 4 | 知识加工、RAG检索增强生成、端侧问答模型 | `INDEX_应用框架_DataAugmentationKit.md` |
| IPC Kit（进程间通信服务） | 1 | RPC进程间通信 | `INDEX_应用框架_IPCKit.md` |

---

## 快速路由规则

遇到以下关键词时，可直接跳过本 TOC 加载对应索引：

| 关键词 / API名称 | 直接加载 |
|-----------------|----------|
| `@Component`、`@Builder`、`@State`、`Text`、`Button`、`List`、`Grid`、`Navigation`、`Column`、`Row`、`Stack`、`Flex`、`animateTo`、`Tabs`、`Swiper`、`Image`、`Dialog`、窗口、屏幕、手势 | `INDEX_应用框架_ArkUI.md` |
| `UIAbility`、`Want`、`AbilityStage`、`startAbility`、`Context`、`ExtensionAbility`、`bundleManager` | `INDEX_应用框架_AbilityKit.md` |
| Web组件、`WebviewController`、`WebCookieManager`、`webview` | `INDEX_应用框架_ArkWeb.md` |
| `relationalStore`、`preferences`、`distributedKVStore`、`dataShare`、`unifiedDataChannel` | `INDEX_应用框架_ArkData.md` |
| `taskpool`、`worker`、`collections`、`util`、`@arkts` | `INDEX_应用框架_ArkTS.md` |
| `i18n`、`intl`、`resourceManager`、国际化、本地化 | `INDEX_应用框架_LocalizationKit.md` |
| `FormExtensionAbility`、卡片 | `INDEX_应用框架_FormKit.md` |
| `inputMethod`、输入法 | `INDEX_应用框架_IMEKit.md` |
| `backgroundTaskManager`、`workScheduler`、后台任务 | `INDEX_应用框架_BackgroundTasksKit.md` |
| `file.fs`、`file.picker`、文件读写 | `INDEX_应用框架_CoreFileKit.md` |
| `HdsNavigation`、`HdsTabs`、`symbolRegister`、HDS | `INDEX_应用框架_UIDesignKit.md` |
| RAG、`localChatModel`、`knowledgeProcessor` | `INDEX_应用框架_DataAugmentationKit.md` |
| `accessibility`、辅助功能 | `INDEX_应用框架_AccessibilityKit.md` |
| `@ohos.rpc`、IPC、RPC | `INDEX_应用框架_IPCKit.md` |

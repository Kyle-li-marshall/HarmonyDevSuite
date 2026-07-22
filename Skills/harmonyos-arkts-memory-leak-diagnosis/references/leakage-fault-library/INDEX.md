# 根因类型与参考文件索引

本文档提供快速查找映射，便于根据根因类型定位对应的详细修复参考文件。

---

## 根因类型

| 根因名称          | 参考文件                                                                                                     |
|---------------|----------------------------------------------------------------------------------------------------------|
| 全局变量或静态变量长期持有导致内存溢出 | [leak-global-hold.md](leak-global-hold.md)                                                               |
| 闭包引用外部变量导致内存泄漏（含路由参数持有页面闭包） | [leak-closure-hold-large-object.md](leak-closure-hold-large-object.md)                     |
| 循环引用（ArkTS / 业务层） | [leak-circular-reference-arkts.md](leak-circular-reference-arkts.md)                                     |
| 组件成员变量未释放导致 ArkTS 内存泄漏 | [leak-member-not-released-hashset-and-nodehandle.md](leak-member-not-released-hashset-and-nodehandle.md) |
| ArkUI 组件使用不当导致内存溢出 | [leak-component-not-cleaned.md](leak-component-not-cleaned.md)                                           |
| 框架/引擎资源未对称释放 | [leak-framework-resource-not-disposed.md](leak-framework-resource-not-disposed.md)                       |
| 监听事件未释放导致内存泄漏 | [leak-event-listener-not-removed.md](leak-event-listener-not-removed.md)                                 |
| 生命周期出口清理不完整（含 super 未调用、子页未透传） | [leak-lifecycle-super-not-called.md](leak-lifecycle-super-not-called.md)                     |
| 单次申请超大内存导致 OOM | 无                                                                                                        |
| napi_ref 引用未释放导致内存泄漏（含跨层闭包被 Native ref 持有） | [leak-globalhandle-napi-reference-not-deleted.md](leak-globalhandle-napi-reference-not-deleted.md) |
| 未使用 scope 或未与 scope 成对使用导致内存泄漏 | [leak-localhandle-napi_value-handle.md](leak-localhandle-napi_value-handle.md)                           |
| 循环引用（native / napi 层） | [leak-native-napi-circular-reference.md](leak-native-napi-circular-reference.md)                         |
| napi_wrap finalizer 缺失 | [leak-native-napi-wrap-finalizer-missing.md](leak-native-napi-wrap-finalizer-missing.md)                 |
| SharedArrayBuffer / Worker 持有 | [leak-sharedarraybuffer-worker-retain.md](leak-sharedarraybuffer-worker-retain.md)                       |
| 定时器未清理 | [leak-timer-not-cleared.md](leak-timer-not-cleared.md)                                                   |
| TaskPool 积压 OOM | [leak-taskpool-backlog-oom.md](leak-taskpool-backlog-oom.md)                                             |
| WebAttribute JSCallback 泄漏 | [leak-webattribute-jscallback.md](leak-webattribute-jscallback.md)                                       |                               |
| 其他未分类泄漏 | [leak-other.md](leak-other.md)                                                                           |
---

# KMP 增量迁移 HAP 自动安装设计

## 背景

`incremental-android-to-kmp` 已在代码验证结束时执行 HarmonyOS HAP 打包 gate。当目标工程包含 `harmonyApp` 且本次任务尚无新 HAP 时，平台会自动执行 KMP publish、`ohpm install`、hvigor sync 和 `assembleHap`。当前流程只保证生成 HAP，没有保证把本次 HAP 安装到测试设备，因此后续自动化测试可能运行旧版本应用。

## 目标

- HAP 打包 gate 通过后，将本次任务生成的最新 HAP 自动安装到目标 HarmonyOS 设备。
- 未连接设备、HDC 不可用、设备选择不明确或安装失败时，使任务失败，不进入自动化测试。
- 在环境配置页新增 DevEco 路径配置；未显式配置可用 HDC 时，从 DevEco 安装目录推导 HDC。
- 设备查询、自动化测试和 HAP 安装共用一致的 HDC 路径解析规则。

## 非目标

- 不新增 pipeline 节点，不改变现有节点 ID 和流程图布局。
- 不负责启动应用、清理应用数据或卸载旧包。
- 不支持同时向多台设备批量安装。
- 不改变 HAP 的签名、构建类型和产物选择策略。

## 总体方案

安装动作属于现有 HAP packaging gate，发生在 HAP 已确认是本次任务产物之后、自动化测试之前。gate 只有在 HAP 已成功安装到明确的在线设备后才通过。

处理顺序如下：

1. 查找本次任务开始后生成的 HAP；如果不存在，执行现有自动打包流程。
2. 按统一规则解析 HDC 可执行文件。
3. 查询在线设备，并确定唯一目标设备。
4. 执行覆盖安装。
5. 安装成功后允许 pipeline 继续；任何一步失败都将 `validate` 节点和任务标记为失败。

## 配置设计

在 `platform.tools` 下增加：

```yaml
tools:
  hdc_path: ""
  deveco_path: /Applications/DevEco-Studio.app
```

环境配置页在现有“HDC 路径”字段旁增加“DevEco 路径”。两个字段都允许用户编辑。

HDC 解析优先级：

1. `platform.tools.hdc_path` 指向的可执行文件；
2. 从 `platform.tools.deveco_path` 推导的 HDC；
3. 系统 `PATH` 中的 `hdc`。

macOS DevEco 默认推导位置为：

```text
<deveco_path>/Contents/sdk/default/openharmony/toolchains/hdc
```

如果用户填写的 DevEco 路径已经指向 `.app/Contents`，解析逻辑也应避免重复拼接 `Contents`。配置的相对路径继续按当前运行时配置规则解析为项目根目录下的绝对路径。

## 后端组件边界

新增一个聚焦的 HDC 工具模块，负责：

- 根据平台配置解析 HDC 路径；
- 执行 `hdc list targets` 并返回有效在线设备编号；
- 根据可选的任务设备编号选择安装目标；
- 执行 HAP 覆盖安装并返回结构化结果。

设备路由、自动化测试服务和 pipeline 安装 gate 使用该模块，避免各自维护不同的 HDC 查找逻辑。

pipeline service 仍负责业务编排：选择本次最新 HAP、写节点日志、调用 HDC 工具模块，并在失败时复用现有 gate 失败处理。

## 设备选择规则

- 如果任务上下文已有设备编号且该设备在线，使用该设备。
- 如果没有指定设备且仅有一台在线设备，自动使用该设备。
- 如果没有在线设备，失败。
- 如果有多台在线设备但没有指定设备，失败，避免安装到错误设备。
- 如果指定设备不在线，失败，不回退到其他设备。

`hdc list targets` 输出中的空行、`[Empty]` 和明显的离线状态不视为可用设备。

## 安装命令与产物选择

从本次任务开始时间之后生成的 HAP 中选择修改时间最新的文件，执行：

```text
hdc -t <device-sn> install -r <absolute-hap-path>
```

安装命令设置有限超时。退出码为零才视为成功；非零退出、超时、启动失败均视为安装失败。安装不负责启动应用，后续仍由自动化测试框架控制应用生命周期。

## 日志与错误处理

HDC 解析、设备选择和安装输出追加到现有 `hap-packaging.log`，同时在 `validate` 节点输出简短状态：

- 使用的 HDC 来源；
- 目标设备编号；
- 安装的 HAP 相对路径；
- 安装成功或失败摘要。

以下情况属于阻断错误：

- 无法解析可执行的 HDC；
- HDC 查询命令失败或超时；
- 没有在线设备；
- 多设备且无明确选择；
- 指定设备不在线；
- 找不到本次任务的 HAP；
- HAP 安装失败或超时。

失败继续沿用现有 HAP gate 机制，将 `validate` 节点和整个任务标记为失败并广播任务失败事件。

## 前端设计

环境配置页面的“平台工具”区域新增 DevEco 路径输入框，提供 macOS 默认安装目录作为占位提示。中英文文案说明：当 HDC 路径为空或不可用时，平台会尝试从 DevEco 路径查找 HDC。

`EnvironmentConfig` 类型增加 `deveco_path: string`，初始化、加载和保存逻辑沿用现有 `platform.tools` 的对象合并方式。

## 测试策略

后端采用测试驱动覆盖：

- 显式 HDC 路径优先；
- HDC 为空或不可用时从 DevEco 路径推导；
- DevEco `.app` 和 `Contents` 两种输入形式；
- 最后回退到系统 `PATH`；
- 单设备自动选择；
- 无设备、多设备无选择、指定设备离线时失败；
- 安装成功执行正确的 `install -r` 命令；
- 安装失败或超时时返回阻断错误；
- HAP gate 对已有本次 HAP和新生成 HAP都执行安装；
- 安装失败时节点和任务均失败。

前端测试覆盖 DevEco 字段存在、初始化值正确，并随环境配置请求提交。

## 验收标准

- 配置页可以保存和重新加载 DevEco 路径。
- 未配置 HDC、但配置有效 DevEco 路径时，可使用其 SDK 内的 HDC。
- KMP 增量迁移生成 HAP 后，会在自动化测试前覆盖安装到唯一或指定在线设备。
- 未连接设备、HDC 不可用或安装失败时，任务明确失败且日志可定位原因。
- 现有 HAP 打包、设备列表和自动化测试相关测试继续通过。

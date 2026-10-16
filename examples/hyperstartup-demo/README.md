# HyperStartup 验收工程

这是一个独立的 HarmonyOS Stage 应用，用于在 HarmonyAINativeSUITE 中验收 `HyperStartup快启适配` 场景。包名为 `com.example.hyperstartupdemo`，主 Ability 为 `EntryAbility`。已注册的主 Ability 在 `onCreate` 中执行可观察的启动计算，页面也可反复进入。

## 使用前

1. 用 DevEco Studio 打开 `harmony-project` 目录。工程默认要求 HarmonyOS SDK `6.0.0(20)`；请在 SDK Manager 中安装该版本，或把 `build-profile.json5` 的 `targetSdkVersion` 和 `compatibleSdkVersion` 调整为本机已安装且目标设备支持的版本。同步工程后完成调试签名。
2. 在 DevEco Studio 中先构建、安装、启动一次，确认页面显示“HyperStartup 验收工程”，计数按钮可以点击。
3. 确认 `hdc list targets` 能识别测试设备。完整验收需要设备支持 HyperStartup Skill 使用的 HiTrace、快启状态和稳定性测试能力；普通模拟器未必具备这些能力。
4. 使用本工程的副本做适配验收。Skill 会修改输入工程的源码，并在工程内写入 `result_<timestamp>` 过程文件。

## SUITE 页面输入

- 场景：**DFX智能定位&修复（性能） → HyperStartup快启适配**
- 鸿蒙应用工程：选择本目录下的 `harmony-project`
- 测试设备 ID：填写 `hdc list targets` 显示的设备 ID
- Agent：`OpenCode`
- Skill：`hmos-hyperstartup-adaptation`

## 验收范围

这个样例提供真实工程结构和可重复的启动入口；它本身不是预先采集的性能证据。成功验收需要任务完成基线与适配后采集、构建安装、应用遍历，并在任务目录中产出 HTML 报告、JSON 摘要和过程日志。快启收益取决于设备、系统版本和实际采集结果，不能预设为正值。

本机已安装 DevEco Studio 及 HarmonyOS 26 SDK，但未安装此工程默认使用的 SDK `6.0.0(20)`；命令行构建提示找不到对应 SDK 版本。本样例目前没有完成可复现的构建验收。请按上述版本要求配置 SDK 后，先完成构建和安装，再用于快启场景验收。

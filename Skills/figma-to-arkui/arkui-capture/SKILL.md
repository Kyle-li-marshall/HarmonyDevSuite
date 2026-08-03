---
name: arkui-capture
description: 在鸿蒙 ArkUI 壳工程中采集实现截图与架构格式布局树。负责自动检测或启动鸿蒙模拟器（优先手机类型）、采集与参考图同尺寸的截图和布局树、采集后关闭本节点启动的模拟器，并在 remediation 循环中隔离每轮产物、把各轮截图水平拼接成标注轮次和分辨率的 contact_sheet。
---

# ArkUI 截图采集

## 目的

在 `ui-generate` 产出的 ArkUI 壳工程里，按 `CAPTURE_GUIDE.md` 的采集机制，采集与 Figma 参考图同尺寸（像素一致）的实现截图和架构格式布局树，供下游 `fidelity-score` 评分使用。

本 Skill 承担三类职责：

1. **模拟器生命周期**：截图前若无在线手机，自动检测并启动鸿蒙模拟器，优先选择正常手机类型；采集完成后关闭由本节点启动的模拟器。
2. **截图与布局树采集**：修改 `capture.config.json` 保证采集宽高像素与参考图一致，调用 `scripts/capture.mjs` 采集 PNG 和组件树 JSON。
3. **多轮产物隔离与拼接**：remediation 循环里每轮产物写入 `attempts/<N>/`，不覆盖历史轮次；把各轮截图水平拼接成 contact_sheet，每张顶部标注“第 N 轮  (宽×高)”。

## 输入

- `shell_project`（directory, required）：鸿蒙壳工程根目录，`CaptureTarget.ets` 和 `capture.config.json` 所在工程。
- `ui_generate_result`（json, required）：`ui-generate` 节点的结果 JSON，用于定位生成产物和入口。
- `reference_preview`（file, required）：Figma 参考截图，用于对齐采集宽高像素。
- `remediation_feedback`（json, optional）：remediation 回边时由 Engine 注入的反馈文档，按反馈调整采集配置。

## 工作流

### 1. 确定当前轮次

- 读取 `nodes/arkui-capture/outputs/rounds-manifest.json`（若存在）确定已完成轮次。
- 当前轮 `N = 已存在轮次数 + 1`。
- 创建 `nodes/arkui-capture/attempts/<N>/` 目录。

### 2. 模拟器检测与启动

**检测在线设备**：用 HDC 列出在线设备（`tools/hdc.py` 的 `list_targets`）。

- 若已有在线手机类型设备，直接使用，**不启动也不关闭**。
- 若无在线设备，按以下流程启动模拟器：

  1. 用 `tools/emulator.py` 的 `resolve_emulator` 定位模拟器 CLI（已有 `tools/deveco.py.resolve_emulator`）。
  2. 调用 `tools/emulator.py` 的 `accept_license` 接受许可证（首次启动前必须执行，安全幂等）。
  3. 调用 `tools/emulator.py` 的 `list_available_configs` 列出可用模拟器配置（DevEco CLI 使用 `-list -details`），**优先选择 `deviceType=phone`**（排除 `tablet`/`tv`/`wearable`/`car`）。
  4. 调用 `tools/emulator.py` 的 `start_emulator` 启动模拟器（DevEco CLI 使用 `-start <name>`，后台进程登记到 TaskSupervisor，owner 标记为 `arkui-capture`）。
  5. 轮询 HDC `list_targets` 直到设备在线（默认超时 120s）。
  6. 记录 `started_by_self = true`。

**设备类型判定**：DevEco 模拟器配置文件中 `deviceType` 字段为 `phone` 即正常手机类型。若无法从配置读取，回退按设备名/默认模拟器启动，并在 `result.json` 中记录 warning。

### 3. 采集截图与布局树

**对齐采集宽高像素**：

- 用 `tools/image_compose.py` 的 `read_image_info` 读取参考图像素宽高（直接解析 PNG/JPEG 文件头，不依赖视觉模型）。
- **不要用 `look_at` 子代理或 `multimodal-looker` 读取图片尺寸** — 视觉模型会返回错误尺寸（如 390×844 而非实际的 786×1704）。始终用 `read_image_info` 做确定性读取。
- 修改 `entry/src/main/resources/rawfile/capture.config.json` 的 `viewportWidthVp`/`viewportHeightVp`/`density`，使 `widthPx = viewportWidthVp × density` 等于参考图像素宽（高度同理）。
  - 优先调整 `viewportWidthVp`/`viewportHeightVp`，`density` 默认保持 2；若参考图宽非偶数或过大，微调 density 使 vp 尺寸合理（如 360/390/393）。

**接入业务组件**：

- 按 `CAPTURE_GUIDE.md` 第 2 节，修改 `entry/src/main/ets/capture/CaptureTarget.ets`，导入 `ui-generate` 产出的目标组件并实例化。
- 不修改 `EntryAbility`、`CaptureAbility`、`CapturePage.ets` 或采集脚本。

**执行采集**：

- 在壳工程根目录执行 `node ./scripts/capture.mjs`（脚本自动完成构建、安装、启动 CaptureAbility、挂载 CaptureTarget、采集 PNG 和组件树、拉取到本地）。
- 采集产出默认在工程 `output/capture.png` 和 `output/component-tree.json`。

**采集后处理**：

- 把 `output/capture.png` 复制到 `nodes/arkui-capture/attempts/<N>/screenshot.png`。
- 把 `output/component-tree.json` 复制到 `nodes/arkui-capture/attempts/<N>/layout-tree.json`。
- 把 `output/component-tree-fixed.json` 复制到 `nodes/arkui-capture/attempts/<N>/layout-tree-fixed.json`（capture.mjs 已自动生成修正版，root width/height 从屏幕物理像素修正为组件区域）。
- 校验 PNG 像素尺寸与参考图一致（`capture.mjs` 已做尺寸校验，此处再核对一次）。

### 4. 关闭模拟器（仅当本节点启动）

- 若 `started_by_self == true`，用 `tools/emulator.py` 的 `stop_emulator` 关闭模拟器（DevEco CLI 使用 `-stop <name>`）。
- 关闭顺序：先发 CLI `-stop` 命令，超时（默认 15s）升级强杀进程树（符合 AGENTS.md 6.3）。
- 在 `result.json` 中记录关闭结果（`emulator_stopped: true/false`）。
- **若 `started_by_self == false`（使用已有在线设备），不关闭。**

### 5. 更新轮次清单与拼接图

**更新 `rounds-manifest.json`**：

```json
{
  "rounds": [
    {
      "round": 1,
      "screenshot": "nodes/arkui-capture/attempts/1/screenshot.png",
      "layout_tree": "nodes/arkui-capture/attempts/1/layout-tree.json",
      "timestamp": "2026-07-31T10:00:00",
      "device": "emulator-5554",
      "device_type": "phone",
      "started_by_self": true,
      "success": true
    }
  ]
}
```

**生成 contact_sheet**：

- 用 `tools/image_compose.py` 的 `compose_contact_sheet`，把各轮 `attempts/<N>/screenshot.png` 水平拼接（从左到右）。
- 每张截图顶部标注"第 N 轮  (宽×高)"（白底黑字，居中，函数已自动追加分辨率）。
- 输出到 `nodes/arkui-capture/outputs/capture-contact-sheet.png`。

### 6. 投影当前轮产物到 outputs

- `attempts/<N>/screenshot.png` → `outputs/impl-screenshot-mobile.png`
- `attempts/<N>/layout-tree.json` → `outputs/layout-tree-arch-mobile.json`
- `attempts/<N>/layout-tree-fixed.json` → `outputs/layout-tree-fixed.json`
- `outputs/rounds-manifest.json` 和 `outputs/capture-contact-sheet.png` 按上述生成。

### 7. 写结果 JSON

将采集信息汇总写入 `${outputs.result}`：

```json
{
  "run_success": true,
  "screenshot_success": true,
  "error": null,
  "round": 2,
  "device": "emulator-5554",
  "device_type": "phone",
  "started_by_self": true,
  "emulator_stopped": true,
  "screenshot": "nodes/arkui-capture/outputs/impl-screenshot-mobile.png",
  "layout_tree": "nodes/arkui-capture/outputs/layout-tree-arch-mobile.json",
  "contact_sheet": "nodes/arkui-capture/outputs/capture-contact-sheet.png",
  "rounds_manifest": "nodes/arkui-capture/outputs/rounds-manifest.json",
  "capture_config": {
    "viewportWidthVp": 360,
    "viewportHeightVp": 780,
    "density": 2
  },
  "warnings": []
}
```

采集失败时：

```json
{
  "run_success": false,
  "screenshot_success": false,
  "error": "采集失败原因",
  "round": 2,
  "device": null,
  "started_by_self": true,
  "emulator_stopped": true,
  "warnings": []
}
```

## 模拟器进程生命周期约束

- 模拟器子进程必须登记到 TaskSupervisor，登记 `task_id`、`node_id`、名称、创建时间和 owner=`arkui-capture`。
- 采集完成、失败、取消、超时路径都要回收关闭模拟器（符合 AGENTS.md 6.3）。
- 禁止维护第二张进程表；模拟器句柄只存在于当前调用，不能脱离父调用存活。
- “仅关闭由本节点启动的模拟器”是硬约束：使用已有在线设备时不得关闭。

## 多轮产物隔离约束

- 每轮产物必须写入 `attempts/<N>/`，**不得覆盖**历史轮次。
- `outputs/` 下的 `impl-screenshot-mobile.png`、`layout-tree-arch-mobile.json` 是当前轮投影，每轮更新为最新轮内容。
- `rounds-manifest.json` 是节点级聚合视图，不是持久化轮次事实源；`task.json` 中 `remediation_states[verify]` 才是唯一持久化轮次事实（AGENTS.md 7.4）。
- `contact_sheet` 必须包含截至当前轮的所有成功采集轮次，标注轮次序号。

## 结构化过程事件

采集过程通过 JSONL 事件上报进度（Adapter 解析后写入 `events.jsonl`）：

```json
{"type": "phase", "phase": "emulator_detect", "message": "未发现在线设备，准备启动模拟器", "round": 2}
{"type": "phase", "phase": "emulator_start", "message": "已启动 phone 类型模拟器 emulator-5554", "round": 2, "progress": 20}
{"type": "phase", "phase": "capture", "message": "采集完成，像素 720x1560", "round": 2, "progress": 80}
{"type": "phase", "phase": "emulator_stop", "message": "模拟器已关闭", "round": 2, "progress": 100}
```

## 参考

- 阅读 `CAPTURE_GUIDE.md`（壳工程根目录）了解组件接入、配置和采集脚本用法。
- `CapturePage.ets`、`CaptureService.ets`、`CaptureConfig.ets` 是采集实现细节，采集脚本 `scripts/capture.mjs` 是采集入口。
- 公共工具 `tools/hdc.py`、`tools/deveco.py`、`tools/emulator.py`、`tools/image_compose.py` 提供底层能力。

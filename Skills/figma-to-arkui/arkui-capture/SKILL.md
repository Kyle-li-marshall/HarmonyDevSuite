---
name: arkui-capture
description: 在鸿蒙 ArkUI 壳工程中采集实现截图与架构格式布局树。通过 Skill 脚本 `scripts/capture_pipeline.py` 编排模拟器生命周期、采集配置对齐、capture.mjs 调用和产物隔离，Agent 只负责轮次判定、模拟器选择决策和视觉验证。
---

# ArkUI 截图采集

## 目的

在 `ui-generate` 产出的 ArkUI 壳工程里，按 `CAPTURE_GUIDE.md` 的采集机制，采集与 Figma 参考图同尺寸（像素一致）的实现截图和架构格式布局树，供下游 `fidelity-score` 评分使用。

本 Skill 通过 `scripts/capture_pipeline.py` 脚本固化编排逻辑，Agent 只负责决策和视觉验证，不再每轮临时编写 Python 脚本。

## 输入

- `shell_project`（directory, required）：鸿蒙壳工程根目录，`CaptureTarget.ets` 和 `capture.config.json` 所在工程。
- `ui_generate_result`（json, required）：`ui-generate` 节点的结果 JSON，用于定位生成产物和入口。
- `reference_preview`（file, required）：Figma 参考截图，用于对齐采集宽高像素。
- `remediation_feedback`（json, optional）：remediation 回边时由 Engine 注入的反馈文档，按反馈调整采集配置。

## Skill 脚本

所有编排逻辑固化在 `scripts/capture_pipeline.py`，提供四个子命令。**不需要阅读脚本源码** — 下方已给出每个子命令的完整 CLI 契约（参数、输出 JSON、退出码）。

| 子命令 | 职责 |
|---|---|
| `prepare` | 读参考图尺寸、更新 capture.config.json、环境检查、查询在线设备和可用模拟器 |
| `start-emulator` | 通过 Emulator.exe 启动模拟器并等待设备上线 |
| `capture` | 调用 capture.mjs 采集 + 产物隔离 + manifest 重建 + contact_sheet 拼接 |
| `stop-emulator` | 通过 Emulator.exe 关闭模拟器 |

脚本路径：`Skills/figma-to-arkui/arkui-capture/scripts/capture_pipeline.py`

**自包含**：脚本零 `tools.*` 依赖，不 import `Platform/backend/tools/` 下任何模块。唯一外部依赖是 Pillow（`pip install Pillow`，contact_sheet 拼接用）。可直接复制到任意工程使用。

## 工作流

### 1. 确定当前轮次

- 读取 `nodes/arkui-capture/outputs/rounds-manifest.json`（若存在）确定已完成轮次。
- 当前轮 `N = 已存在轮数 + 1`。
- 创建 `nodes/arkui-capture/attempts/<N>/` 目录。

### 2. 接入业务组件

- 按 `CAPTURE_GUIDE.md` 第 2 节，修改 `entry/src/main/ets/capture/CaptureTarget.ets`，导入 `ui-generate` 产出的目标组件并实例化。
- 不修改 `EntryAbility`、`CaptureAbility`、`CapturePage.ets` 或采集脚本。

### 3. 执行 prepare（读图 + 配置 + 环境检查 + 查询设备）

```bash
uv run python Skills/figma-to-arkui/arkui-capture/scripts/capture_pipeline.py prepare \
  --shell-project <壳工程路径> \
  --reference-preview <参考图路径>
```

**不需要单独探测 node/devecocli/hdc/Pillow/DevEco 路径** — 脚本会一次性检查并返回 `env_check`。

脚本输出 JSON：

```json
{
  "ref_dimensions": [750, 1624],
  "config_updated": true,
  "capture_config": {"viewportWidthVp": 375, "viewportHeightVp": 812, "density": 2},
  "expected_px": [750, 1624],
  "env_check": {"node": true, "devecocli": true, "pillow": true, "deveco_path": "D:\\Program Files\\Huawei\\DevEco Studio"},
  "online_devices": [{"name": "Pura 90", "serial": "127.0.0.1:5555", "kind": "emulator", "device_type": "phone"}],
  "available_emulators": [{"name": "Pura 90", "device_type": "phone", "status": "stopped"}],
  "elapsed_seconds": 4.5
}
```

**无设备无模拟器**：脚本退出码 1，流程终止。
**环境检查失败**（如 `env_check.node=false`）：相应子命令将失败，Agent 应先修复环境。

### 4. 决策（Agent）

读取 prepare 输出，决策：

- **有在线设备** → 直接用 `online_devices[0].serial`，跳到步骤 6，`started_by_self = false`。
- **无在线设备** → 从 `available_emulators` 选 `device_type=phone` 的模拟器，执行步骤 5，`started_by_self = true`。
- **无在线设备且无可用模拟器** → 流程终止，报错。

**设备类型判定**：`device_type` 为 `phone` 即正常手机类型，排除 `tablet`/`foldable`/`2in1`/`wearable`/`car`。

### 5. 执行 start-emulator（仅当无在线设备）

```bash
uv run python Skills/figma-to-arkui/arkui-capture/scripts/capture_pipeline.py start-emulator \
  --emulator-name <Agent选定的模拟器名> \
  --timeout 300180
```

脚本通过 `Emulator.exe` 启动模拟器（不走 devecocli，避免镜像查找 bug），用 `devecocli device list` 轮询设备上线。输出 JSON：

```json
{
  "emulator_name": "Pura 90",
  "emulator_pid": 19380,
  "started_by_self": true,
  "device": "127.0.0.1:5555",
  "elapsed_seconds": 30.7
}
```

### 6. 执行 capture（采集 + 后处理）

```bash
uv run python Skills/figma-to-arkui/arkui-capture/scripts/capture_pipeline.py capture \
  --shell-project <壳工程路径> \
  --task-dir <任务目录> \
  --node-dir nodes/arkui-capture \
  --round <N> \
  --device <设备序列号> \
  --emulator-name <模拟器名> \
  --started-by-self <true|false>
```

脚本自动完成：
1. 在壳工程目录执行 `node ./scripts/capture.mjs`（构建+安装+启动 CaptureAbility + 采集 PNG + 组件树 + 尺寸校验）
2. 复制产物到 `attempts/<N>/`（screenshot.png、layout-tree.json、layout-tree-fixed.json ← 源: component-tree-fixed-debugline.json）
3. 投影当前轮到 `outputs/`（impl-screenshot-mobile.png、layout-tree-arch-mobile.json、layout-tree-fixed.json）
4. 扫描 `attempts/` 重建 `rounds-manifest.json`（不依赖可能被 Engine 清空的 outputs/manifest）
5. 用内联 Pillow 拼接生成 contact_sheet（水平拼接所有轮次，标注"第 N 轮"）
6. 写 `result.json` 和 `capture-state.json`

### 7. 执行 stop-emulator（仅当 started_by_self=true）

```bash
uv run python Skills/figma-to-arkui/arkui-capture/scripts/capture_pipeline.py stop-emulator \
  --emulator-name <模拟器名> \
  --emulator-pid <PID>
```

脚本通过 `Emulator.exe -stop` 关闭模拟器，失败时降级 taskkill。

### 8. 视觉验证（Agent）

- 调用 `multimodal-looker` 子代理解读 `outputs/impl-screenshot-mobile.png`，验证 UI 渲染是否正常。
- 将发现追加到 `outputs/result.json` 的 `visual_verification` 字段。
- **注意**：使用 `multimodal-looker` 子代理名称，不要使用 `ui_verification`（未注册）。

## result.json 结构

```json
{
  "run_success": true,
  "screenshot_success": true,
  "error": null,
  "round": 2,
  "device": "127.0.0.1:5555",
  "device_type": "phone",
  "started_by_self": true,
  "emulator_stopped": null,
  "screenshot": "nodes/arkui-capture/outputs/impl-screenshot-mobile.png",
  "layout_tree": "nodes/arkui-capture/outputs/layout-tree-arch-mobile.json",
  "contact_sheet": "nodes/arkui-capture/outputs/capture-contact-sheet.png",
  "rounds_manifest": "nodes/arkui-capture/outputs/rounds-manifest.json",
  "capture_config": {"viewportWidthVp": 375, "viewportHeightVp": 812, "density": 2},
  "actual_px": [750, 1624],
  "warnings": [],
  "visual_verification": "Agent 在步骤 8 中写入"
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

- 模拟器启动通过 `Emulator.exe`（非 devecocli），因为 devecocli 的镜像查找路径与 Emulator.exe 不同，可能报 "system image file cannot be found"。
- Emulator.exe 通过 `.emu_config` 的 `imagePath` 正确定位镜像，devecocli 用版本号映射可能不匹配。
- 设备上线轮询用 `devecocli device list`（只查询已在线设备，不需要镜像，可靠）。
- 采集完成、失败、取消、超时路径都要回收关闭模拟器（符合 AGENTS.md 6.3）。
- "仅关闭由本节点启动的模拟器"是硬约束：使用已有在线设备时不得关闭。

## 多轮产物隔离约束

- 每轮产物必须写入 `attempts/<N>/`，**不得覆盖**历史轮次。
- `outputs/` 下的 `impl-screenshot-mobile.png`、`layout-tree-arch-mobile.json` 是当前轮投影，每轮更新为最新轮内容。
- `rounds-manifest.json` 在每次 capture 后从 `attempts/` 目录重建，不依赖可能被 Engine 清空的旧 manifest。
- `task.json` 中 `remediation_states[verify]` 是唯一持久化轮次事实（AGENTS.md 7.4）。
- `contact_sheet` 必须包含截至当前轮的所有成功采集轮次，标注轮次序号。

## 结构化过程事件

采集过程通过 JSONL 事件上报进度（Adapter 解析后写入 `events.jsonl`）：

```json
{"type": "phase", "phase": "prepare", "message": "参考图尺寸 750x1624，配置已更新", "round": 2}
{"type": "phase", "phase": "emulator_start", "message": "已启动 phone 类型模拟器 Pura 90", "round": 2, "progress": 20}
{"type": "phase", "phase": "capture", "message": "采集完成，像素 750x1624", "round": 2, "progress": 80}
{"type": "phase", "phase": "emulator_stop", "message": "模拟器已关闭", "round": 2, "progress": 100}
```

## 参考

- `scripts/capture_pipeline.py`：编排脚本（prepare + start-emulator + capture + stop-emulator）。
- `CAPTURE_GUIDE.md`（壳工程根目录）：组件接入、配置和采集脚本用法。
- `scripts/capture.mjs`（壳工程）：采集入口（devecocli run + 文件拉取 + 尺寸校验 + 组件树修正）。
- 公共工具 `tools/emulator.py`、`tools/deveco.py`、`tools/image_compose.py` 提供底层能力。

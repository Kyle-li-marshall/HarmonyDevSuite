# iOS/Android MCP适配器开发总结

> 创建时间：2026-05-13  
> 状态：完成并通过真实设备测试  
> 最后更新：2026-05-13

---

## 一、项目目标

将mobile-next/mobile-mcp集成到AutoTestAgent项目，实现Android/iOS设备自动化测试能力，与现有HarmonyOS（hypium_mcp）形成跨平台支持。

---

## 二、核心问题与解决

### 2.1 根本问题

**MCP协议版本不匹配**：
- mobile-mcp使用**HTTP+SSE协议**（MCP 2024-11-05）
- hypium_mcp使用**Streamable HTTP协议**（MCP 2025-03-26）
- 两者不兼容，导致Python SDK连接失败

### 2.2 解决方案

使用`MCPServerSse`替代`MCPServerStreamableHttp`：
```python
# 旧版（错误）
from agents.mcp import MCPServerStreamableHttp

# 新版（正确）
from agents.mcp import MCPServerSse, MCPServerSseParams
```

### 2.3 协议差异对比

| 特性 | hypium_mcp (HarmonyOS) | mobile-mcp (Android/iOS) |
|------|----------------------|------------------------|
| 协议版本 | Streamable HTTP (2025-03-26) | HTTP+SSE (2024-11-05) |
| Python类 | `MCPServerStreamableHttp` | `MCPServerSse` |
| 启动命令 | `--service-mode streamable-http` | `--listen [host:]port` |
| 连接流程 | POST → Response | GET → endpoint event → POST with sessionId |
| 设备配置 | 环境变量启动时配置 | 工具参数动态传递 |

### 2.4 平台检测逻辑修复

**问题**：设备ID `A92GUT5925016072`（Android设备）被误判为harmony平台

**原因**：
- HDC检测只要能列出设备就返回"harmony"，不验证device_sn是否匹配
- ADB不在系统PATH中，导致检测失败

**修复**：
```python
# adapter_factory.py

# HDC检测 - 验证device_sn是否匹配
if device_sn:
    if device_sn in devices:
        return "harmony"
    else:
        return None  # 跳过HDC检测

# ADB检测 - 直接使用系统命令（不硬编码路径）
result = subprocess.run(
    ["adb", "-s", device_sn, "shell", "getprop", ...],
    capture_output=True,
    timeout=5
)
```

---

## 三、文件修改汇总

### 3.1 核心文件

| 文件 | 修改内容 | 行数 |
|------|---------|------|
| `base_adapter.py` | 添加`use_sse_transport()`, `_create_mcp_server()` | +60行 |
| `android_adapter.py` | SSE协议 + device参数注入 + reset方法 | 269行 |
| `ios_adapter.py` | SSE协议 + device参数注入 + reset方法 | 246行 |
| `adapter_factory.py` | 平台检测逻辑修复（device_sn匹配验证） | +20行 |

### 3.2 关键实现

#### base_adapter.py
```python
def use_sse_transport(self) -> bool:
    """是否使用SSE传输协议"""
    return False  # hypium_mcp返回False，mobile-mcp返回True

def _create_mcp_server(self, server_url: str):
    """根据平台创建MCPServer实例"""
    if self.use_sse_transport():
        return MCPServerSse(...)
    else:
        return MCPServerStreamableHttp(...)
```

#### android_adapter.py
```python
# 工具调用自动注入device参数
async def call_mcp_tool(self, tool_name, args=None, ...):
    if args is None:
        args = {}
    if "device" not in args and self._device_sn:
        args["device"] = self._device_sn
    return await super().call_mcp_tool(tool_name, args, ...)

# reset方法 - 按HOME键返回桌面
async def reset(self) -> None:
    await self.call_mcp_tool("mobile_press_button", args={"button": "HOME"})
```

#### adapter_factory.py
```python
# HDC检测 - 验证device_sn是否在设备列表中
if device_sn:
    if device_sn in devices:
        return "harmony"
    else:
        return None  # 不匹配则跳过

# ADB检测 - 使用系统命令，捕获FileNotFoundError
try:
    result = subprocess.run(["adb", "-s", device_sn, ...])
except FileNotFoundError:
    return None
```

---

## 四、测试验证

### 4.1 Android真实设备测试

**设备信息**：
- 型号：MTN-AN00（荣耀设备）
- ID：A92GUT5925016072
- 屏幕尺寸：1200x2640 pixels

**测试结果**：

| 功能 | 结果 | 数据 |
|------|------|------|
| 平台检测 | ✅ | 正确识别为android |
| MCP连接 | ✅ | MCPServerSse连接成功 |
| 截图 | ✅ | 188KB PNG文件 |
| 屏幕尺寸 | ✅ | `1200x2640 pixels` |
| 应用列表 | ✅ | 多个应用包名 |
| 屏幕方向 | ✅ | `portrait` |
| UI元素 | ✅ | 6346 bytes数据 |
| reset方法 | ✅ | HOME键返回桌面成功 |
| main.py执行 | ✅ | Agent任务执行成功 |

### 4.2 mobile-mcp工具列表（23个）

**设备管理（3个）**：
- `mobile_list_available_devices` - 列出可用设备
- `mobile_get_screen_size` - 获取屏幕尺寸
- `mobile_get_orientation` / `mobile_set_orientation` - 屏幕方向

**应用管理（5个）**：
- `mobile_list_apps` / `mobile_launch_app` / `mobile_terminate_app`
- `mobile_install_app` / `mobile_uninstall_app`

**屏幕交互（7个）**：
- `mobile_take_screenshot` / `mobile_save_screenshot`
- `mobile_click_on_screen_at_coordinates` / `mobile_double_tap_on_screen`
- `mobile_long_press_on_screen_at_coordinates` / `mobile_swipe_on_screen`
- `mobile_list_elements_on_screen`

**输入操作（3个）**：
- `mobile_type_keys` - 输入文字
- `mobile_press_button` - 按键（HOME/BACK/VOLUME）
- `mobile_open_url` - 打开URL

**录屏调试（5个）**：
- `mobile_start_screen_recording` / `mobile_stop_screen_recording`
- `mobile_list_crashes` / `mobile_get_crash`

### 4.3 关键发现

**device参数要求**：

| 工具 | device参数 |
|------|----------|
| `mobile_list_available_devices` | ❌ 不需要 |
| `mobile_get_screen_size` | ✅ 必需 |
| `mobile_take_screenshot` | ✅ 必需 |
| `mobile_press_button` | ✅ 必需 |
| 其他大部分工具 | ✅ 必需 |

**ANDROID_SERIAL环境变量**：❌ 无效（工具调用仍需传递device参数）

---

## 五、技术要点

### 5.1 MCP连接流程对比

**Streamable HTTP（hypium_mcp）**：
```
Client → POST /mcp → Server返回Response（JSON或SSE）
Client → GET /mcp → Server返回SSE stream（可选）
```

**HTTP+SSE（mobile-mcp）**：
```
Client → GET /mcp → Server返回endpoint event（sessionId）
Client → POST /mcp?sessionId=xxx → Server返回202 Accepted
Client → 等待SSE stream中的message event
```

### 5.2 环境配置要点

**Android**：
- ADB必须在系统PATH中（不硬编码路径）
- 设备ID通过工具参数传递
- 使用`mobile_press_button`的HOME键实现reset

**iOS**：
- 无需ADB
- 需要Xcode和iOS SDK
- WebDriverAgent（真机需要）

### 5.3 工具调用流程

```python
# 自动注入device参数（推荐）
adapter = AndroidMCPAdapter(device_sn="A92GUT5925016072", ...)
result = await adapter.call_mcp_tool("mobile_get_screen_size", {})
# adapter自动注入: args = {"device": "A92GUT5925016072"}

# reset方法 - 按HOME键
await adapter.reset()  # 调用mobile_press_button(button="HOME")
```

---

## 六、Midscene MCP对比

| 特性 | midscene MCP | mobile-mcp |
|------|-------------|-----------|
| 工具数量 | 较少（连接+截图+断言+动作） | 23个具体工具 |
| 操作方式 | 自然语言描述 | 原子工具调用 |
| 平台支持 | Web+iOS+Android+Desktop | Android+iOS |
| 模型依赖 | 内置视觉模型 | 无内置模型 |
| reset方式 | 自然语言指令 | mobile_press_button(HOME) |

---

## 七、已知限制

### 7.1 mobile-mcp限制

1. **device参数必需**：大部分工具需要device参数
2. **协议版本旧**：HTTP+SSE（2024-11-05），非Streamable HTTP
3. **单设备操作**：每次调用需指定device

### 7.2 与hypium_mcp差异

| 特性 | hypium_mcp | mobile-mcp |
|------|-----------|-----------|
| 设备配置 | 启动时环境变量 | 工具调用参数 |
| 协议版本 | Streamable HTTP | HTTP+SSE |
| reset方式 | stop_all_app工具 | HOME键 |
| 平台支持 | HarmonyOS | Android + iOS |

---

## 八、文件结构

```
AutoTest/single_agent/mcp/
├── __init__.py          # 导出适配器类
├── base_adapter.py      # 抽象基类（支持双协议）
├── harmony_adapter.py   # HarmonyOS适配器（hypium_mcp）
├── android_adapter.py   # Android适配器（mobile-mcp）
├── ios_adapter.py       # iOS适配器（mobile-mcp）
└── adapter_factory.py   # 工厂函数create_adapter()

tests/
├── test_execute_agent.py
├── test_script_convertor.py
└── （临时测试文件已清理）
```

---

## 九、环境要求

### 9.1 Android环境

- Node.js 22+（npx命令）
- **ADB在系统PATH中**（不硬编码路径）
- Android设备或模拟器
- USB调试已授权

### 9.2 iOS环境

- Node.js 22+（npx命令）
- Xcode和iOS SDK
- iOS模拟器或真机
- WebDriverAgent（真机需要）

---

## 十、使用示例

### 10.1 main.py执行Android任务

```bash
# 确保ADB在PATH中
set PATH=%PATH%;C:\Users\p_fsTest\platform-tools

# 执行任务
python AutoTest/main.py --device A92GUT5925016072 --task "截图并描述屏幕内容" --verbose --mode single
```

### 10.2 Python脚本调用

```python
from AutoTest.single_agent.mcp import create_adapter

# Android示例
async def test_android():
    adapter = create_adapter(
        platform="android",
        device_sn="A92GUT5925016072",
        ip="127.0.0.1",
        port=5555
    )
    
    async with adapter:
        # reset（按HOME键）
        await adapter.reset()
        
        # 截图
        screenshot = await adapter.get_screenshot()
        
        # 获取屏幕尺寸
        size = await adapter.call_mcp_tool("mobile_get_screen_size")

# iOS示例
async def test_ios():
    adapter = create_adapter(
        platform="ios",
        device_sn="iPhone-UDID",
        ip="127.0.0.1",
        port=8710
    )
    
    async with adapter:
        await adapter.reset()  # HOME键返回桌面
        screenshot = await adapter.get_screenshot()
```

---

## 十一、参考文档

1. [mobile-mcp官方文档](https://github.com/mobile-next/mobile-mcp)
2. [mobile-mcp Wiki - SSE Transport](https://github.com/mobile-next/mobile-mcp/wiki/Using-SSE-Transport)
3. [MCP协议规范 - Transports](https://modelcontextprotocol.io/docs/concepts/transports)
4. [Midscene MCP文档](https://midscenejs.com/mcp)

---

## 十二、修改历史

| 时间 | 修改内容 |
|------|---------|
| 2026-05-13 | 完成iOS/Android适配器开发 |
| 2026-05-13 | 修复平台检测逻辑（device_sn匹配验证） |
| 2026-05-13 | 移除硬编码ADB路径，依赖系统PATH |
| 2026-05-13 | 实现reset方法（HOME键返回桌面） |
| 2026-05-13 | 清理临时测试文件 |
| 2026-05-13 | main.py通过真实设备测试验证 |

---

*最后更新：2026-05-13*
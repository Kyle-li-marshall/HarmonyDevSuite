#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
应用页面导航工具 —— 使用 PhoneAgent 按指定路径操作设备，导航到目标页面。

支持 Android (ADB)、HarmonyOS (HDC)、iOS (WDA) 三种设备类型。

依赖: pip install openpyxl phone-agent
运行前需确保: 设备已连接 (HDC/ADB) 或 WDA 已就绪 (iOS)、模型 API 可用

用法:
  # 自由 prompt 导航
  python3 app_feature_verify.py --device adb --app Gallery --package com.example.gallery --prompt "打开相册，进入设置页面"

  # 按功能路径导航
  python3 app_feature_verify.py --app 简单图库 --package com.simplemobiletools.gallery.pro --task "L1相册详情L2更多L3筛选媒体文件"

  # iOS（--package 传 bundleId；前置：WDA 已启动，GET $WDA_URL/status 就绪）
  python3 app_feature_verify.py --device ios --app 设置 --package com.apple.Preferences --prompt "进入通用页面"

iOS 说明（phone_agent 库的三端结构不对称，但对外入口一致）:
  - Android/鸿蒙共用 PhoneAgent 类 + DeviceFactory(ADB/HDC) 切设备；iOS 走库内平行的
    IOSPhoneAgent 类（agent_ios.py → IOSActionHandler → xctest/，WDA HTTP 驱动）。
    本脚本把分叉封在 --device ios 分支里，adb/hdc 代码路径零改动。
  - iOS 拉起 App 靠 Launch 动作查 config/apps_ios.APP_PACKAGES_IOS 表，本脚本会把
    --app/--package 运行时注入该表（同 register_app 的 adb/hdc 先例）。
  - 库的 xctest/device.py 硬编码 SCALE_FACTOR=3（模型输出像素坐标 ÷3 得 points）。
    2x 设备/模拟器上会点错位 —— 用 --ios-scale 2 校正（运行时改模块变量，不改库文件）。
  - 导航质量待实测标定（需 GLM_API_KEY + WDA 设备）；失败时的兜底流程见
    ios-navigation-capture.md 的 fallback 一节（主 Agent 直驱 WDA）。
"""

import argparse
import re
import sys
import os
from pathlib import Path

# 强制设置 UTF-8 编码以避免 Windows GBK 编码问题
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


# ---------------------------------------------------------------------------
# Excel 功能清单解析
# ---------------------------------------------------------------------------

def parse_app_feature(
    file_path: str | Path | None = None,
    sheet_name: str | int = 0,
) -> list[dict]:
    """解析功能清单 Excel，返回功能清单列表。"""
    import openpyxl

    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)

    if isinstance(sheet_name, int):
        sheet = wb.worksheets[sheet_name]
    else:
        sheet = wb[sheet_name]

    rows = list(sheet.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return []

    headers = [str(h) if h is not None else f"col_{i}" for i, h in enumerate(rows[0])]

    result = []
    for row in rows[1:]:
        row_dict = {}
        for i, val in enumerate(row):
            key = headers[i] if i < len(headers) else f"col_{i}"
            row_dict[key] = val
        result.append(row_dict)

    return result


# ---------------------------------------------------------------------------
# Markdown 功能清单解析
# ---------------------------------------------------------------------------

def parse_app_feature_md(file_path: str | Path) -> list[dict]:
    """解析 Markdown 测试用例文件，返回场景列表。"""
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    text = file_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    results: list[dict] = []
    current_feature = ""
    current_scenario: dict | None = None
    collecting_sub_items: str | None = None

    for line in lines:
        stripped = line.strip()

        feat_match = re.match(r"^##\s+Feature:\s*(.+)$", stripped)
        if feat_match:
            if current_scenario is not None:
                results.append(current_scenario)
                current_scenario = None
            current_feature = feat_match.group(1).strip()
            collecting_sub_items = None
            continue

        scen_match = re.match(r"^###\s+Scenario:\s*(.+)$", stripped)
        if scen_match:
            if current_scenario is not None:
                results.append(current_scenario)
            scenario_name = scen_match.group(1).strip()
            feature_name = re.sub(r"^FEA-\d+\s*", "", current_feature)
            current_scenario = {
                "feature": current_feature,
                "scenario": scenario_name,
                "preconditions": [],
                "actions": [],
                "expectations": [],
                "L1": feature_name,
                "L2": scenario_name,
                "L3": "",
            }
            collecting_sub_items = None
            continue

        if current_scenario is None:
            continue

        if re.match(r"^-\s*前置条件[：:]", stripped):
            collecting_sub_items = "preconditions"
            continue

        action_match = re.match(r"^-\s*动作[：:]\s*(.+)$", stripped)
        if action_match:
            collecting_sub_items = None
            current_scenario["actions"].append(action_match.group(1).strip())
            continue

        expect_match = re.match(r"^-\s*预期结果[：:]\s*(.+)$", stripped)
        if expect_match:
            collecting_sub_items = None
            current_scenario["expectations"].append(expect_match.group(1).strip())
            continue

        sub_match = re.match(r"^\s+-\s+(.+)$", line)
        if sub_match and collecting_sub_items == "preconditions":
            current_scenario["preconditions"].append(sub_match.group(1).strip())
            continue

        if stripped and not stripped.startswith("-"):
            collecting_sub_items = None

    if current_scenario is not None:
        results.append(current_scenario)

    return results


# ---------------------------------------------------------------------------
# 应用注册
# ---------------------------------------------------------------------------

def register_app(app_name: str, package: str, device_type: str, ability: str = "EntryAbility") -> None:
    """将应用注册到 phone-agent 的配置中。"""
    if device_type == "hdc":
        from phone_agent.config import apps_harmonyos
        apps_harmonyos.APP_PACKAGES[app_name] = package
        apps_harmonyos.APP_ABILITIES[package] = ability
    elif device_type == "ios":
        # iOS 的 Launch 动作按 App 名查表取 bundleId（xctest/device.py 以别名共享同一 dict，
        # 原地 mutate 即对 launch_app 生效）
        from phone_agent.config import apps_ios
        apps_ios.APP_PACKAGES_IOS[app_name] = package
    else:
        from phone_agent.config import apps
        apps.APP_PACKAGES[app_name] = package


# ---------------------------------------------------------------------------
# iOS (WDA) 前置检查
# ---------------------------------------------------------------------------

def check_wda_ready(wda_url: str) -> bool:
    """校验 WDA 可达且就绪（GET /status 返回 ready）。失败打印指引并返回 False。"""
    import json
    import urllib.request

    try:
        with urllib.request.urlopen(f"{wda_url.rstrip('/')}/status", timeout=10) as resp:
            status = json.loads(resp.read().decode("utf-8", "replace"))
        val = status.get("value", {}) if isinstance(status, dict) else {}
        if isinstance(val, dict) and val.get("ready") is False:
            print(f"[ERR] WDA 未就绪: {val}")
            return False
        return True
    except Exception as e:
        print(f"[ERR] 无法连接 WebDriverAgent（{wda_url}）: {e}")
        print("      请先启动 WDA 并确认 GET /status 就绪；真机还需 iproxy/usbmux 端口转发。")
        print("      启动方法见 ios-navigation-capture.md 的 Prerequisites 一节。")
        return False


# ---------------------------------------------------------------------------
# 功能路径提取
# ---------------------------------------------------------------------------

def _get_feature_path(item: dict) -> tuple[str, str]:
    """从功能项提取层级路径和叶子节点名称。"""
    keys = [k for k in ("L1", "L2", "L3") if k in item]
    if not keys:
        keys = [k for k in ("一级", "二级", "三级") if k in item]
    if not keys:
        keys = list(item.keys())[:3]

    parts = []
    for k in keys:
        v = item.get(k)
        if v is not None and str(v).strip():
            parts.append(str(v).strip())

    if not parts:
        return "", ""
    return " > ".join(parts), parts[-1]


# ---------------------------------------------------------------------------
# 构建导航 prompt
# ---------------------------------------------------------------------------

def _build_navigate_prompt(app_name: str, path_str: str, leaf: str, app_hints: str | None = None) -> str:
    """构建导航到目标页面的 prompt。"""
    prompt = (
        f"打开{app_name}，按照以下路径依次点击导航到目标页面：{path_str}。"
        f"最终目标是到达「{leaf}」所在的页面。"
        "注意："
        "1. 鸿蒙手机浅色/深色模式切换路径：设置->显示与亮度"
        "2. '更多'组件可能表示为 三横 或者 三点。"
        "3. '设置'组件可能表示为 齿轮。"
        "到达目标页面后请回复'已到达'，无法到达请回复'未找到'。"
    )
    if app_hints:
        prompt += f"\n补充提示: {app_hints}"
    return prompt


# ---------------------------------------------------------------------------
# 判断是否到达目标页面
# ---------------------------------------------------------------------------

def _judge_reached(msg: str) -> bool:
    """根据 agent 回复判断是否到达了目标页面。"""
    if not msg:
        return False
    reached_keywords = ("已到达", "到达", "存在", "找到", "完成", "成功", "已确认", "已进入", "已打开")
    failed_keywords = ("未找到", "不存在", "无法找到", "无法到达", "没有", "失败", "未到达")
    first_line = msg.split('\n')[0]
    if any(kw in first_line for kw in failed_keywords):
        return False
    if any(kw in first_line for kw in reached_keywords):
        return True
    return False


# ---------------------------------------------------------------------------
# phone-agent runtime patches (idempotent)
# ---------------------------------------------------------------------------

def _apply_phone_agent_patches():
    """Monkey-patch phone_agent bugs so the skill works on an unpatched install."""
    if getattr(_apply_phone_agent_patches, '_done', False):
        return
    _apply_phone_agent_patches._done = True

    import math
    import time as _time

    # Patch 1: HarmonyOS swipe — last arg should be velocity (pps), not duration (ms)
    import phone_agent.hdc.device as _hdc
    if not getattr(_hdc.swipe, '_patched', False):
        def _swipe(start_x, start_y, end_x, end_y,
                   duration_ms=None, device_id=None, delay=None):
            if delay is None:
                delay = _hdc.TIMING_CONFIG.device.default_swipe_delay
            hdc_prefix = _hdc._get_hdc_prefix(device_id)
            distance = math.sqrt((start_x - end_x) ** 2 + (start_y - end_y) ** 2)
            if duration_ms is None:
                duration_ms = int(distance ** 2 / 1000)
            duration_ms = max(500, min(duration_ms, 1000))
            velocity = int((distance / duration_ms) * 4000)
            velocity = max(500, min(velocity, 40000))
            _hdc._run_hdc_command(
                hdc_prefix + [
                    "shell", "uitest", "uiInput", "swipe",
                    str(start_x), str(start_y), str(end_x), str(end_y),
                    str(velocity),
                ],
                capture_output=True,
            )
            _time.sleep(delay)
        _swipe._patched = True
        _hdc.swipe = _swipe

    # Patch 2: parse_action — regex fallback when do() contains unescaped quotes
    import phone_agent.actions.handler as _handler
    if not getattr(_handler.parse_action, '_patched', False):
        _orig_parse = _handler.parse_action
        def _parse_action(response):
            try:
                return _orig_parse(response)
            except ValueError as e:
                if 'Failed to parse do() action' in str(e):
                    m = re.search(
                        r'do\s*\(\s*action\s*=\s*"([^"]*)"\s*,\s*message\s*="(.*)"\s*\)\s*$',
                        response.strip(), re.DOTALL,
                    )
                    if m:
                        msg = m.group(2)
                        msg = msg.replace("\\n", "\x0a").replace("\\t", "\x09").replace("\\r", "\x0d")
                        msg = msg.replace('\\"', '"')
                        return {"_metadata": "do", "action": m.group(1), "message": msg}
                raise
        _parse_action._patched = True
        _handler.parse_action = _parse_action

    # Patch 2b (iOS-only rebind): phone_agent/__init__ 在包加载时已 import agent_ios，
    # 其模块顶部 `from ...handler import parse_action` 按名绑定了原函数 —— 上面替换
    # handler.parse_action 不会传播过去，需重绑 agent_ios 的模块级引用。
    # 仅影响 iOS 路径：adb/hdc 走 phone_agent.agent，不经 agent_ios。
    # （注：phone_agent.agent 存在同样的绑定时序问题，为不改变 adb/hdc 现状此处刻意不动。）
    import phone_agent.agent_ios as _agent_ios
    _agent_ios.parse_action = _handler.parse_action


# ---------------------------------------------------------------------------
# 核心导航逻辑
# ---------------------------------------------------------------------------

def navigate(
    model_config,
    app_name: str,
    package: str,
    device_type: str = "hdc",
    prompt: str | None = None,
    single_task: str | None = None,
    feature_file: str | Path = "",
    sheet_name: int = 0,
    offset: int = 1,
    limit: int | None = None,
    max_steps: int = 30,
    verbose: bool = True,
    app_hints: str | None = None,
    wda_url: str = "http://127.0.0.1:8100",
    udid: str | None = None,
    ios_scale: float | None = None,
) -> None:
    """按指定路径操作设备导航到目标页面，输出是否到达。"""
    _apply_phone_agent_patches()
    register_app(app_name, package, device_type)

    if device_type == "ios":
        # iOS 走库内平行的 IOSPhoneAgent（不经 DeviceFactory，不触碰 adb/hdc 路径）。
        # 注意 patches 必须先于本 import：agent_ios 在 import 时绑定 actions.handler.parse_action。
        from phone_agent.agent_ios import IOSPhoneAgent, IOSAgentConfig

        if ios_scale is not None:
            # 库硬编码 SCALE_FACTOR=3（像素→points），2x 设备用 --ios-scale 2 校正
            import phone_agent.xctest.device as _xdev
            _xdev.SCALE_FACTOR = ios_scale

        agent_config = IOSAgentConfig(
            max_steps=max_steps, verbose=verbose, wda_url=wda_url, device_id=udid,
        )
        agent = IOSPhoneAgent(model_config=model_config, agent_config=agent_config)
    else:
        from phone_agent import PhoneAgent
        from phone_agent.agent import AgentConfig
        from phone_agent.device_factory import set_device_type, DeviceType

        agent_config = AgentConfig(max_steps=max_steps, verbose=verbose)
        set_device_type(DeviceType.HDC if device_type == "hdc" else DeviceType.ADB)
        agent = PhoneAgent(model_config=model_config, agent_config=agent_config)

    # 收集要导航的目标列表: [(prompt_text, display_label), ...]
    tasks: list[tuple[str, str]] = []

    if prompt:
        full_prompt = f"打开{app_name}，{prompt}"
        tasks.append((full_prompt, prompt))
    elif single_task:
        level_parts = re.split(r'(L[123])', single_task)
        item = {}
        for j in range(1, len(level_parts) - 1, 2):
            key = level_parts[j]
            val = level_parts[j + 1].strip()
            if val:
                item[key] = val
        path_str, leaf = _get_feature_path(item)
        if path_str:
            tasks.append((_build_navigate_prompt(app_name, path_str, leaf, app_hints), path_str))
    else:
        feature_path = Path(feature_file)
        if feature_path.suffix.lower() == ".md":
            features = parse_app_feature_md(file_path=feature_file)
        else:
            features = parse_app_feature(file_path=feature_file, sheet_name=sheet_name)
        if offset > 1:
            features = features[offset - 1:]
        if limit is not None:
            features = features[:limit]
        for item in features:
            path_str, leaf = _get_feature_path(item)
            if path_str:
                tasks.append((_build_navigate_prompt(app_name, path_str, leaf, app_hints), path_str))

    for i, (task_prompt, label) in enumerate(tasks):
        if len(tasks) > 1:
            print(f"\n[{i + 1}/{len(tasks)}] 导航: {label}")
        else:
            print(f"导航: {label}")

        try:
            result_msg = agent.run(task_prompt)
            reached = _judge_reached(result_msg)
        except Exception:
            reached = False

        if reached:
            print("到达目标页面")
        else:
            print("未找到目标页面")

        if i < len(tasks) - 1:
            agent.reset()


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="按指定路径操作设备导航到目标页面（支持 Android / HarmonyOS / iOS）"
    )
    parser.add_argument("--device", choices=["hdc", "adb", "ios"], default="hdc",
                        help="设备类型: hdc=HarmonyOS, adb=Android, ios=iOS via WDA（默认 hdc）")
    parser.add_argument("--app", type=str, required=True, help="应用名称")
    parser.add_argument("--package", type=str, required=True, help="应用包名（iOS 传 bundleId）")
    parser.add_argument("--task", type=str, default=None,
                        help="功能路径，格式: 'L1xxxL2xxxL3xxx'")
    parser.add_argument("--prompt", type=str, default=None,
                        help="直接注入给 Agent 的自然语言导航指令")
    parser.add_argument("--feature", type=str, default=None,
                        help="功能清单文件路径（.xlsx / .md）")
    parser.add_argument("--limit", type=int, default=None, help="仅导航前 N 条")
    parser.add_argument("--offset", type=int, default=1, help="从第几条开始（1-based）")
    parser.add_argument("--sheet", type=int, default=0, help="Excel 工作表索引")
    parser.add_argument("--api-key", type=str, default="", help="智谱 API Key（默认取环境变量 GLM_API_KEY）")
    parser.add_argument("--base-url", type=str,
                        default=os.environ.get("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4"),
                        help="模型服务地址（OpenAI 兼容；默认取环境变量 GLM_BASE_URL，"
                             "否则智谱官方 https://open.bigmodel.cn/api/paas/v4；"
                             "自托管/代理端点形如 http://host:8080/v1）")
    parser.add_argument("--model", type=str,
                        default=os.environ.get("GLM_MODEL_NAME", "autoglm-phone"),
                        help="模型名（默认取环境变量 GLM_MODEL_NAME，否则 autoglm-phone；"
                             "自托管端点请按其 /v1/models 实际暴露的名称传入，如 autoglm-phone-9b）")
    parser.add_argument("--max-steps", type=int, default=30, help="Agent 最大步数")
    parser.add_argument("--app-hints", type=str, default=None, help="应用上下文提示")
    parser.add_argument("--wda-url", type=str,
                        default=os.environ.get("WDA_URL", "http://127.0.0.1:8100"),
                        help="[ios] WDA 地址（默认取环境变量 WDA_URL，否则 http://127.0.0.1:8100）")
    parser.add_argument("--udid", type=str, default=None,
                        help="[ios] 设备/模拟器 udid（单台 booted 模拟器可省略）")
    parser.add_argument("--ios-scale", type=float, default=None,
                        help="[ios] 屏幕像素/points 倍率校正（库默认 3；2x 设备/模拟器传 2）")
    parser.add_argument("-q", "--quiet", action="store_true", help="减少输出")
    args = parser.parse_args()

    if not args.prompt and not args.task and not args.feature:
        parser.error("必须指定 --feature、--task 或 --prompt 之一")

    api_key = args.api_key or os.environ.get("GLM_API_KEY", "")
    if not api_key and not args.quiet:
        print("提示: 未设置 API Key，请通过 --api-key 或环境变量 GLM_API_KEY 配置")
        print("继续运行可能因鉴权失败而报错\n")

    from phone_agent.model import ModelConfig

    model_config = ModelConfig(
        base_url=args.base_url,
        api_key=api_key,
        model_name=args.model,
        temperature=0.1,
    )

    device_label = {"adb": "ADB (Android)", "hdc": "HDC (HarmonyOS)", "ios": "WDA (iOS)"}[args.device]
    print(f"设备: {device_label}, 应用: {args.app} ({args.package})")
    print(f"模型: {args.model} @ {args.base_url}")
    print("-" * 50)

    if args.device == "ios" and not check_wda_ready(args.wda_url):
        return 1

    navigate(
        model_config=model_config,
        app_name=args.app,
        package=args.package,
        device_type=args.device,
        prompt=args.prompt,
        single_task=args.task,
        feature_file=args.feature or "",
        sheet_name=args.sheet,
        offset=args.offset,
        limit=args.limit,
        max_steps=args.max_steps,
        verbose=not args.quiet,
        app_hints=args.app_hints,
        wda_url=args.wda_url,
        udid=args.udid,
        ios_scale=args.ios_scale,
    )


if __name__ == "__main__":
    sys.exit(main())

"""执行层 DOM-first 感知编排（供 HypiumMCPAgent 复用，降低 agent 单文件行数）。"""

from dataclasses import dataclass
import json
from typing import Any

from openai import OpenAI

from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import measure_model_call
from AutoTest.common.utils import parse_tool_arguments
from AutoTest.execution.executors.message_builder import MessageBuilder
from AutoTest.execution.memory.compressed_session import DOM_MARKER, is_dom_message
from AutoTest.execution.perception.dom_observation import build_observation
from AutoTest.execution.perception.media_logger import log_model_input_media
from AutoTest.execution.perception.perception_router import is_self_declared_fail, should_use_dom

# 完成态单行标记（纯文本，风格与 planner 的 `无法决策：` 一致）
DOM_COMPLETED_MARKER = "任务完成"

# 像素坐标参数映射：值为 [x, y] 数组的参数，x/y 分别按宽/高归一化
_PIXEL_COORD_ARRAY_PARAMS = ("pos", "start", "end")

# 像素坐标标量参数 → 所属轴向（pinch_in/pinch_out 的矩形）
_PIXEL_COORD_SCALAR_PARAMS = {"left": "x", "right": "x", "top": "y", "bottom": "y"}

# run_skill_script 的结构化坐标参数：值为 [[x, y], ...] 嵌套坐标对
_COORDS_PARAM = "coords"


def _is_coord_pair(value: Any) -> bool:
    """判定值是否为 [x, y] 数字对。"""
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)


def _is_valid_coords(value: Any) -> bool:
    """判定 coords 是否为非空的坐标对数组。"""
    return isinstance(value, (list, tuple)) and bool(value) and all(_is_coord_pair(p) for p in value)


def _normalize_pixel(value: float, total: int) -> int:
    """单个像素坐标 → 0-1000 归一化整数，越界钳制到 [0, 1000]。"""
    return max(0, min(1000, int(round(value / total * 1000))))


def _convert_pixel_args(args: dict, width: int, height: int) -> dict | None:
    """把工具参数中的像素坐标转换为 0-1000 归一化坐标。

    仅转换坐标类参数；畸形值（非数字、数组长度不足）跳过，交由下游既有容错处理。
    未发生任何转换时返回 None（调用方保持原 arguments 不动）。
    """
    if width <= 0 or height <= 0:
        return None
    converted: dict = {}
    changed = False
    for key, value in args.items():
        if key == _COORDS_PARAM:
            # coords 为 [[x, y], ...] 嵌套坐标对，逐对转换；整体畸形则跳过，
            # 交由工具层结构校验反馈模型自纠
            if _is_valid_coords(value):
                converted[key] = [[_normalize_pixel(p[0], width), _normalize_pixel(p[1], height)] for p in value]
                changed = True
                continue
        elif key in _PIXEL_COORD_ARRAY_PARAMS:
            if _is_coord_pair(value):
                converted[key] = [_normalize_pixel(value[0], width), _normalize_pixel(value[1], height)]
                changed = True
                continue
        elif key in _PIXEL_COORD_SCALAR_PARAMS:
            if isinstance(value, (int, float)):
                total = width if _PIXEL_COORD_SCALAR_PARAMS[key] == "x" else height
                converted[key] = _normalize_pixel(value, total)
                changed = True
                continue
        converted[key] = value
    return converted if changed else None


def _restore_pixel_coord(value: float, total: int) -> int:
    """0-1000 归一化坐标 → 像素坐标（_normalize_pixel 的逆变换）。"""
    return int(round(value / 1000 * total))


def _restore_pixel_args(args: dict, width: int, height: int) -> dict | None:
    """把工具参数中的 0-1000 归一化坐标还原为像素坐标（_convert_pixel_args 的逆变换）。

    DOM 模型按像素坐标推理（与 DOM bounds 同域），而执行历史里记录的是
    下发设备的归一化坐标；直接回灌会让模型把归一化坐标误读为像素坐标，
    判定"上次点错位置"而反复重试。还原后再回灌，保证历史坐标与当前
    DOM 布局同坐标系。畸形值跳过；未发生还原时返回 None（保持原文）。
    """
    if width <= 0 or height <= 0:
        return None
    restored: dict = {}
    changed = False
    for key, value in args.items():
        if key == _COORDS_PARAM:
            if _is_valid_coords(value):
                restored[key] = [[_restore_pixel_coord(p[0], width), _restore_pixel_coord(p[1], height)] for p in value]
                changed = True
                continue
        elif key in _PIXEL_COORD_ARRAY_PARAMS:
            if _is_coord_pair(value):
                restored[key] = [_restore_pixel_coord(value[0], width), _restore_pixel_coord(value[1], height)]
                changed = True
                continue
        elif key in _PIXEL_COORD_SCALAR_PARAMS:
            if isinstance(value, (int, float)):
                total = width if _PIXEL_COORD_SCALAR_PARAMS[key] == "x" else height
                restored[key] = _restore_pixel_coord(value, total)
                changed = True
                continue
        restored[key] = value
    return restored if changed else None


def _convert_tool_calls_to_normalized(tool_calls: list[dict], width: int, height: int) -> list[dict]:
    """把 DOM 模型输出的像素坐标 tool_calls 统一转换为 0-1000 归一化坐标。

    arguments 解析失败或无坐标参数时保持原样（engine 既有失败反馈回路兜底），
    任何单条异常不中断整体转换。
    """
    out = []
    for tc in tool_calls:
        new_tc = tc
        func = tc.get("function") or {}
        raw_args = func.get("arguments")
        parsed = parse_tool_arguments(raw_args) if isinstance(raw_args, str) else None
        if parsed is not None:
            converted = _convert_pixel_args(parsed, width, height)
            if converted is not None:
                new_func = dict(func)
                new_func["arguments"] = json.dumps(converted, ensure_ascii=False)
                new_tc = dict(tc)
                new_tc["function"] = new_func
        out.append(new_tc)
    return out


@dataclass
class DomExecResult:
    """DOM 感知单步结果，区分三种态。

    Attributes:
        state: `action`（有 tool_call 待执行）／`finished`（任务完成/受阻，直接结项）／
            `fallback`（无 tool_call 且未声明完成，回退视觉）。
        tool_calls: state=action 时的 MCP tool_call 列表。
        message: state=finished 时 DOM 模型的汇报文本。
    """

    state: str
    tool_calls: list[dict[str, Any]] | None = None
    message: str = ""


def _resolve_call_screen_size(
    tc: dict,
    width: int,
    height: int,
    screen_sizes: dict[str, tuple[int, int]] | None,
) -> tuple[int, int]:
    """解析单条工具调用坐标的还原基准：优先记录时屏幕尺寸快照，无则当前尺寸。

    历史归一化坐标按"记录时"的屏幕尺寸换算而来；若屏幕已旋转（如小屏→全屏），
    用当前尺寸还原会产生幻影坐标（模型误判"上次点错位置"）。快照由引擎在
    写入 tool_call 消息时按 tool_call_id 记录。
    """
    if screen_sizes:
        snapshot = screen_sizes.get((tc or {}).get("id") or "")
        if snapshot and snapshot[0] > 0 and snapshot[1] > 0:
            return snapshot
    return width, height


def _tool_call_to_text(
    tc: dict,
    width: int = 0,
    height: int = 0,
    screen_sizes: dict[str, tuple[int, int]] | None = None,
) -> str:
    """序列化单条工具调用为文本；坐标按记录时屏幕尺寸还原为像素。

    快照尺寸与当前尺寸不一致（屏幕已旋转）时，在文本尾部追加提示，
    避免模型把旧坐标系下的坐标误用于当前布局。
    """
    func = tc.get("function", {})
    raw_args = func.get("arguments", "{}")
    parsed = parse_tool_arguments(raw_args) if isinstance(raw_args, str) else None
    rotation_note = ""
    if parsed is not None:
        call_width, call_height = _resolve_call_screen_size(tc, width, height, screen_sizes)
        restored = _restore_pixel_args(parsed, call_width, call_height)
        if restored is not None:
            raw_args = json.dumps(restored, ensure_ascii=False)
            if width > 0 and height > 0 and (call_width, call_height) != (width, height):
                rotation_note = (
                    f"（该坐标基于当时屏幕 {call_width}x{call_height}，与当前屏幕 {width}x{height} 不同，仅供历史参考）"
                )
    return f"[调用工具 {func.get('name', 'unknown')}: {raw_args}]{rotation_note}"


def _message_to_text(
    msg: dict,
    width: int = 0,
    height: int = 0,
    screen_sizes: dict[str, tuple[int, int]] | None = None,
) -> str | None:
    """把单条执行历史消息转为纯文本；返回 None 表示无可读文本。

    规则：
    - content 为 list 时仅提取 text part（去图）；
    - assistant 的 tool_call（content 为 None）序列化为文本保留操作信息，
      坐标按记录时屏幕尺寸快照还原为像素（无快照回退当前尺寸）。
    """
    content = msg.get("content")
    if isinstance(content, str):
        return content if content.strip() else None

    parts = []
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text" and item.get("text"):
                parts.append(item["text"])

    text = "".join(parts)
    if msg.get("role") == "assistant" and not text:
        call_texts = [_tool_call_to_text(tc, width, height, screen_sizes) for tc in msg.get("tool_calls") or []]
        return "\n".join(call_texts) or None
    return text or None


def _textify_history(
    history: list[dict] | None,
    width: int = 0,
    height: int = 0,
    screen_sizes: dict[str, tuple[int, int]] | None = None,
) -> list[dict]:
    """把执行历史（MessageBuilder 结构）转为纯文本消息列表。

    - 去图：只保留 text part；
    - 去旧 DOM：剔除含 DOM_MARKER 的历史观察，保证仅当前一条 DOM 树生效；
    - 跳过 system 指令消息；tool 结果转为 user 文本（避免缺 tool_call_id 触发网关 400）；
    - 历史工具调用坐标按记录时屏幕尺寸快照还原为像素后回灌（见 _resolve_call_screen_size），
      无快照时回退当前尺寸。
    """
    out = []
    for msg in history or []:
        if msg.get("role") == "system":
            continue
        # tool 结果消息若保留 role="tool" 会因缺少 tool_call_id 触发网关 400
        # （chat-completions 要求 tool 消息必须带 tool_call_id 且有对应 assistant tool_calls）。
        # 转成 role="user" 可读文本，避免结构非法，DOM 模型仍能看到工具调用结果。
        if msg.get("role") == "tool":
            result_text = _message_to_text(msg, width, height, screen_sizes)
            if result_text is not None:
                out.append({"role": "user", "content": f"[工具执行结果]\n{result_text}"})
            continue
        if is_dom_message(msg):
            continue
        text = _message_to_text(msg, width, height, screen_sizes)
        if text is not None:
            out.append({"role": msg["role"], "content": text})
    return out


class DomExecutor:
    """封装 DOM-first 感知：构造 client、以 MCP 函数调用方式调用 dom_model、返回 tool_call 列表。

    DOM 模型输出像素坐标（与 DOM bounds 同域）的 tool_call；本类在返回前用代码
    统一转换为 0-1000 归一化坐标，消除 LLM 心算换算的漏转问题。
    失败/回退返回 fallback，由调用方（agent）回退视觉感知。
    """

    def __init__(
        self,
        dom_models: list[dict[str, Any]],
        dom_node_min_count: int,
        model_name: str,
        base_url: str,
        api_key: str,
        device,
        system_prompt: str,
        report_generator=None,
        tools: list[dict[str, Any]] | None = None,
        log_tag: str = "DomExecutor",
    ) -> None:
        self._dom_models = dom_models
        self._dom_node_min_count = dom_node_min_count
        self._model_name = model_name
        self._device = device
        self._system_prompt = system_prompt
        self._report_generator = report_generator
        self._tools = tools or []
        # 日志前缀的 agent 标识：由引擎注入（HypiumMCPAgent / SkillSubAgent），区分两 agent 的 DOM 感知日志
        self._log_tag = log_tag
        self._client = self._build_client(base_url, api_key)

    def _build_client(self, base_url: str, api_key: str) -> OpenAI | None:
        """按 dom_models[0] 或 execute 配置构造 DOM 同步 client；无配置返回 None。"""
        if not self._dom_models:
            return None
        conf = self._dom_models[0]
        return OpenAI(
            base_url=conf.get("base_url", base_url),
            api_key=conf.get("api_key", api_key),
            timeout=120,
            max_retries=3,
        )

    def _report_dom_token_usage(self, response) -> None:
        """上报 DOM 模型单次 LLM 调用的 token 消耗（与视觉路径对齐）。"""
        if self._report_generator is None or response is None or not response.usage:
            return
        self._report_generator.token_usage(
            usage={
                "input_tokens": getattr(response.usage, "prompt_tokens", 0),
                "output_tokens": getattr(response.usage, "completion_tokens", 0),
                "total_tokens": getattr(response.usage, "total_tokens", 0),
            },
            source="DomModel",
        )

    def try_action(
        self,
        layout_data: str,
        screenshot,
        step_count: int,
        task: str | None = None,
        history: list[dict] | None = None,
        screen_sizes: dict[str, tuple[int, int]] | None = None,
    ) -> DomExecResult:
        """尝试 DOM-first 感知，返回三态结果（action / finished / fallback）。

        Args:
            layout_data: 屏幕布局 JSON 字符串。
            screenshot: Screenshot 对象（含 width/height）。
            step_count: 当前步骤数（仅供日志/工具调用 id 使用）。
            task: 当前步骤的任务指令（如 planner 的 execute message），供模型知道要做什么。
            history: 执行历史消息（如 agent 的 self._context），转为纯文本携带给 DOM 模型；
                历史中的图片被剔除、旧 DOM 观察被移除，仅保留最近一次 DOM 树；
                工具调用坐标还原为像素坐标（与 DOM bounds 同域）。
            screen_sizes: tool_call_id → 记录时屏幕尺寸 (width, height) 快照；
                历史坐标优先按快照还原（屏幕旋转后不失真），无快照回退当前尺寸。

        Returns:
            - state=`action`：有 tool_call（已转为归一化坐标），交给调用方执行。
            - state=`finished`：DOM 模型判定任务完成/受阻（输出 `任务完成：` 报告），
                直接结项，不回退视觉、不执行工具。
            - state=`fallback`：DOM 不足、模型未声明完成或任何异常，回退视觉。
        """
        try:
            if not layout_data:
                return DomExecResult(state="fallback")
            obs = build_observation(layout_data)
            if not should_use_dom(obs, self._dom_node_min_count):
                logger.info(f"[{self._log_tag}] DOM layout insufficient ({obs.node_count} nodes), fallback to visual")
                return DomExecResult(state="fallback")
            if self._client is None:
                return DomExecResult(state="fallback")

            current_app = self._device.get_current_app()
            # 注入屏幕分辨率：供 DOM 模型感知屏幕边界；像素坐标到 0-1000 的换算由本类代码完成
            screen_info = MessageBuilder.build_screen_info(
                current_app, width=screenshot.width, height=screenshot.height
            )
            text = f"{screen_info}\n\n** DOM 布局 **\n\n{obs.text}"
            if task:
                text = f"** 当前任务 **\n{task}\n\n{text}"
            # 历史工具调用坐标按记录时屏幕尺寸快照还原为像素后回灌，与当前 DOM bounds 同坐标系；
            # 屏幕旋转时仍按记录时基准还原，避免产生幻影坐标诱导模型误判"上次点错位置"
            history_texts = _textify_history(history, screenshot.width, screenshot.height, screen_sizes)
            messages = [MessageBuilder.create_system_message(self._system_prompt), *history_texts]
            text = f"{DOM_MARKER}\n{text}"
            messages.append(MessageBuilder.create_user_message(text=text))

            dom_config = self._dom_models[0] if self._dom_models else {}
            dom_model_name = dom_config.get("name") or self._model_name
            logger.info(f"[{self._log_tag}] DOM model call: {dom_model_name}")
            log_model_input_media(screenshot, self._report_generator)  # 打印本次传入的最新截图/布局树文件名
            with measure_model_call():
                response = self._client.chat.completions.create(
                    messages=messages,
                    model=dom_model_name,
                    temperature=0.1,
                    max_tokens=8192,
                    tools=self._tools or None,
                )
            self._report_dom_token_usage(response)

            reasoning = ""
            if response.choices:
                reasoning = getattr(response.choices[0].message, "reasoning_content", None) or ""
            logger.info(f"[{self._log_tag}] DOM reasoning: {reasoning}")

            tool_calls = self._extract_tool_calls(response)
            if tool_calls:
                # DOM 模型输出像素坐标，统一转换为 0-1000 归一化后再交给下游（与视觉路径同构）
                tool_calls = _convert_tool_calls_to_normalized(tool_calls, screenshot.width, screenshot.height)
                logger.info(f"[{self._log_tag}] DOM tool_calls: {tool_calls}")
                return DomExecResult(state="action", tool_calls=tool_calls)

            # 无 tool_call：区分「任务完成（汇报）」与「无法决策（回退视觉）」
            content = self._content_to_text(response)
            if content and not is_self_declared_fail(content) and DOM_COMPLETED_MARKER in content:
                logger.info(f"[{self._log_tag}] DOM finished: {content}")
                return DomExecResult(state="finished", message=content)
            logger.info(f"[{self._log_tag}] DOM returned no actionable result, fallback to visual")
            return DomExecResult(state="fallback")
        except Exception as e:  # noqa: BLE001 - 任何失败均回退视觉，不中断单步
            logger.warning(f"[{self._log_tag}] DOM perception failed: {e}, fallback to visual")
            return DomExecResult(state="fallback")

    @staticmethod
    def _content_to_text(response) -> str:
        """提取 DOM 模型回复的纯文本消息。"""
        if not response.choices:
            return ""
        content = getattr(response.choices[0].message, "content", None)
        if isinstance(content, str):
            return content or ""
        parts = []
        for item in content or []:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text") or "")
        return "".join(parts)

    @staticmethod
    def _extract_tool_calls(response) -> list[dict] | None:
        """从 chat.completions 响应中解析 tool_call 条目列表（与视觉路径同构）。

        返回 `[{"id", "type", "function": {"name", "arguments"}}]`；无 tool_call 返回 None。
        """
        if not response.choices:
            return None
        message = response.choices[0].message
        raw_calls = getattr(message, "tool_calls", None) or []
        if not raw_calls:
            return None
        calls = []
        for tc in raw_calls:
            func = getattr(tc, "function", None)
            if func is None:
                continue
            calls.append(
                {
                    "id": getattr(tc, "id", None) or "",
                    "type": "function",
                    "function": {
                        "name": func.name or "",
                        "arguments": func.arguments or "{}",
                    },
                }
            )
        return calls or None

import datetime
import json
from pathlib import Path
import time
from typing import Any

from openai import AzureOpenAI, OpenAI

from AutoTest.common.config import AppConfig
from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import LAYER_VERIFY, measure_model_call
from AutoTest.common.model_usage import report_chat_completion_usage
from AutoTest.common.protocols.reporter_abs import ReporterAbs
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.common.utils import retry_on_exception
from AutoTest.driver.hdc_device import HDCDevice
from AutoTest.execution.perception.screen_analyzer import is_full_black_screen
from AutoTest.execution.prompts.loader import load_prompt_by_key
from AutoTest.execution.tools.mcp_tools import collect_function_tool

from .assert_common import _load_image_base64
from .image_asserts import (
    cross_step_image_assert,
    dom_assert,
    multi_image_assert,
    one_image_assert,
    refer_image_assert,
)
from .video_asserts import video_assert_tool
from .video_tools.merger import find_video_and_merge
from .video_tools.recorder import record_segment_start

# 断言失败时附加给决策层的指令：断言结果不可翻转，阻断"关闭广告/弹窗后重验"的恢复性行为
VERIFY_FAIL_DIRECTIVE = (
    "本断言结果已记录且不可翻转：禁止为使本断言通过而执行任何恢复操作（如关闭广告/弹窗后重试），"
    "禁止重复验证同一预期结果。若该预期结果之后还有未执行的步骤或其他预期结果，"
    "请继续执行后续步骤并完成其verify；若这是最后一个预期结果，必须立即按任务结项规则输出最终结论。"
)


def build_verify_output(result: bool, msg: str) -> str:
    """构造 verify 工具的 JSON 返回值：失败时附带决策层行为指令。"""
    json_msg: dict[str, Any] = {"result": result, "reason": msg}
    if not result:
        json_msg["directive"] = VERIFY_FAIL_DIRECTIVE
    return json.dumps(json_msg, ensure_ascii=False)


@collect_function_tool
def verify(description: str):
    """
    通用验证接口 - 调用验证代理执行验证逻辑

    Args:
        description: 验证描述，包含验证的具体要求和预期结果

    Returns:
        JSON格式的字符串，包含验证结果:
        {
            "result": bool,   # True表示验证通过，False表示验证失败
            "reason": str,    # 验证结果说明或失败原因
            "directive": str  # 仅验证失败时存在，决策层后续行为指令（断言不可翻转，禁止恢复性重验）
        }
    """
    verify_agent = agent_registry.get_verify_agent()
    result, msg = verify_agent.verify(description)
    return build_verify_output(result, msg)


class VerifyAgent:
    def __init__(self, report: ReporterAbs, config: AppConfig, device: HDCDevice) -> None:
        self.report = report
        self.config = config
        self.device = device

        # 根据配置生成系统提示词
        if self.config.verify_video_enable:
            video_tool_section = '6. video_assert(description, start_time, end_time): 视频验证，适用于需要验证一段时间内的操作变化或时效性控件变化，例如"滑动现象（滑动中亮度条变化、滑动或拖动中进度条变化）"、"toast验证"、"弹出提示"、"倒数"，使用Unix时间戳指定开始和结束时间\n'
            video_priority_section = (
                '- 动态元素最高优先级：如果验证描述属于以下情况之一，无论是否包含"点击后"等前后对比字眼，**必须且只能**使用 `video_assert`，严禁使用图片对比。\n'
                '   - （1）验证描述中包含"toast"、"提示"、"弹出"、"消失"、"闪动"、"倒数"等短暂出现的动态元素\n'
                '   - （2）验证描述中包含"滑动"、"拖动"、"长按"等需要一段时间的操作\n'
                '   - （3）验证描述中包含播控控件校验如"播控展示"、"进度条展示"（播控具有时效性，唤起播控后控件才短暂出现）\n'
                "   - （4）验证描述中涉及播放器展示，例如：播放器暂停播放中间出现xxx、播放器全屏左上角展示xxx"
            )
            video_field_section = (
                "- start_step_index（仅 video_assert 需要）：视频开始时间对应的步骤 index\n"
                "- end_step_index（仅 video_assert 需要）：视频结束时间对应的步骤 index\n"
                "- 注意start_step_index与end_step_index的选择，遵从以下要求：\n"
                "   - （1）start_step_index必须小于end_step_index\n"
                "   - （2）尽量缩小end_step_index，聚焦验证动作与结果。start_step_index与end_step_index步骤差一般不会超过10，如果超过，核对end_step_index相邻步骤是否存在重复，可以减少重复将end_step_index往前选择\n"
                "   - （3）如果start_step_index选择“调用run_skill_script工具”对应步骤，需要选择开始tool_start，而不是结束tool_end\n"
            )
            allowed_tools = "one_image_assert, multi_image_assert, cross_step_image_assert, refer_image_assert, dom_assert, video_assert"
        else:
            video_tool_section = ""
            video_priority_section = ""
            video_field_section = ""
            allowed_tools = (
                "one_image_assert, multi_image_assert, cross_step_image_assert, refer_image_assert, dom_assert"
            )

        self.SYSTEM_PROMPT = load_prompt_by_key(
            "verifier_base",
            category="verify",
            video_tool_section=video_tool_section,
            video_priority_section=video_priority_section,
            video_field_section=video_field_section,
            allowed_tools=allowed_tools,
        )
        # 步骤截图黑屏判定缓存（screenshot_path → bool），避免同图重复像素检测
        self._black_screen_cache: dict[str, bool] = {}

    def _is_step_black(self, step) -> bool:
        """判断步骤截图是否全屏黑屏。

        双保险：优先读感知层预检标记（Step.is_black_screen），
        缺失时（planner/tool 步骤等）对截图做像素级检测并缓存。
        """
        if getattr(step, "is_black_screen", False):
            return True
        screenshot_path = getattr(step, "screenshot_path", "") or ""
        if not screenshot_path:
            return False
        if screenshot_path not in self._black_screen_cache:
            image_base64 = _load_image_base64(screenshot_path)
            self._black_screen_cache[screenshot_path] = bool(image_base64) and is_full_black_screen(image_base64)
        return self._black_screen_cache[screenshot_path]

    def _get_layout_path(self, step) -> str:
        """步骤截图对应的 DOM 布局文件路径；无截图或未记录返回空字符串。"""
        screenshot_path = getattr(step, "screenshot_path", "") or ""
        if not screenshot_path:
            return ""
        return self.report.get_layout_path(screenshot_path)

    def _collect_select_step_indexes(self, select_result: dict[str, Any]) -> list[int]:
        """收集所选验证工具涉及的步骤 index。

        - 图片类工具：current + prev/refer/cross 关联步骤；
        - video_assert：仅末尾步骤（区间中间的黑屏如启动闪屏不影响视频验证）。
        """
        tool = select_result.get("tool", "one_image_assert")
        if tool == "video_assert":
            end_index = select_result.get("end_step_index")
            return [end_index] if end_index is not None else []
        indexes = []
        current = select_result.get("current_step_index")
        if current is not None:
            indexes.append(current)
        for key in ("prev_step_index", "refer_step_index", "cross_step_index"):
            value = select_result.get(key)
            if value is not None:
                indexes.append(value)
        return indexes

    def _degrade_for_black_screen(self, select_result: dict[str, Any]) -> dict[str, Any]:
        """黑屏守卫：所选工具涉及步骤的截图为全屏黑屏时，整体降级为 dom_assert。

        视觉（图片/视频）断言对黑屏截图无信息量，确定性降级为 DOM 布局验证，
        不依赖 prompt 约束；降级原因记录在 reason 中供报告追溯。
        """
        tool = select_result.get("tool", "one_image_assert")
        if tool == "dom_assert":
            return select_result
        step_map = {step.index: step for step in self.report.step_content}
        involved_steps = [step_map[idx] for idx in self._collect_select_step_indexes(select_result) if idx in step_map]
        if not any(self._is_step_black(step) for step in involved_steps):
            return select_result

        degraded = dict(select_result)
        degraded["tool"] = "dom_assert"
        degraded["dom_step_indexes"] = [step.index for step in involved_steps]
        degraded["reason"] = f"涉及步骤截图为全屏黑屏（原选工具: {tool}），视觉验证不可用，降级为DOM布局验证"
        logger.info(f"[VerifyAgent] {degraded['reason']}")
        return degraded

    def _resolve_dom_paths(self, step_indexes: list[int]) -> list[str]:
        """步骤 index 列表 → 可用的 DOM 布局文件路径列表（按时间顺序）。

        含动作后取证布局（瞬时反馈证据，toast 等 1-2 秒即逝，步末快照常已消失）：
        取证布局在时间上早于步骤主布局，置于其前。
        """
        step_map = {step.index: step for step in self.report.step_content}
        paths = []
        for idx in step_indexes:
            step = step_map.get(idx)
            if step is None:
                continue
            probe_shot = getattr(step, "post_action_screenshot_path", "") or ""
            if probe_shot:
                probe_path = self.report.get_layout_path(probe_shot)
                if probe_path:
                    paths.append(probe_path)
            path = self._get_layout_path(step)
            if path:
                paths.append(path)
        return paths

    @staticmethod
    def _should_skip_verify_timeline_step(step) -> bool:
        title = (getattr(step, "title", "") or "").strip()
        if not title:
            return False
        # delegate_skill 的包装步骤（"调用delegate_skill工具"）不含"execute工具"子串，需单独列出
        return any(tool_name in title for tool_name in ("execute工具", "delegate_skill工具", "summary工具", "wait工具"))

    def _get_verify_timeline_steps(self):
        return [step for step in self.report.step_content if not self._should_skip_verify_timeline_step(step)]

    def _get_current_verify_step_index(self) -> int:
        steps = self._get_verify_timeline_steps()
        if steps:
            return steps[-1].index
        return self.report.step_content[-1].index if self.report.step_content else 0

    @retry_on_exception(max_retries=2)
    def get_respond(self, user_prompt):
        if self.config.verify_api_version:
            client = AzureOpenAI(
                azure_endpoint=self.config.verify_base_url,
                api_key=self.config.verify_api_key,
                api_version=self.config.verify_api_version,
                timeout=300,
                max_retries=2,
            )
        else:
            client = OpenAI(
                base_url=self.config.verify_base_url, api_key=self.config.verify_api_key, timeout=300, max_retries=2
            )

        with measure_model_call(LAYER_VERIFY):
            response = client.chat.completions.create(
                model=self.config.verify_model_name,
                messages=[{"role": "system", "content": self.SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}],
                temperature=self.config.verify_temperature,
                top_p=self.config.verify_top_p,
                frequency_penalty=self.config.verify_frequency_penalty,
                max_tokens=4096,
            )
        self._report_token_usage(response.usage)
        content = response.choices[0].message.content.strip()
        return content

    def _report_token_usage(self, usage) -> None:
        """上报 Verify Agent 单次 LLM 调用的 token 消耗。"""
        report_chat_completion_usage(self.report, usage, "Verify")

    def _get_image_path(self, step_index: int) -> str:
        for step in self.report.step_content:
            if step.index == step_index and step.screenshot_path:
                return step.screenshot_path
        return ""

    def _get_video_path(self, task_start_timestamp: float = None) -> str:
        # 生成时间戳作为文件名
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        # 停止幕录制并保存视频
        output_path = Path(self.report.video_dir) / f"screen_record_{timestamp}.mp4"
        try:
            self.device.stop_screen_record(str(output_path))
            logger.info(f"[VerifyAgent] 停止屏幕录制，视频已保存到: {output_path}")
            self.device.start_screen_record()

            # 记录片段元数据：当前片段的开始时间戳 + 新片段的开始时间戳
            new_segment_start = time.time()
            record_segment_start(
                dir_path=str(self.report.video_dir),
                segment_file=output_path.name,
                default_start_timestamp=task_start_timestamp if task_start_timestamp else 0.0,
                next_segment_start=new_segment_start,
            )
        except Exception as e:
            logger.warning(f"[VerifyAgent] 停止屏幕录制失败: {str(e)}")

        return find_video_and_merge(
            str(self.report.video_dir), keep_raw=self.config.keep_raw_video, task_start_timestamp=task_start_timestamp
        )

    def _select_tool_and_steps(self, description: str) -> dict[str, Any]:
        logger.info(f"[VerifyAgent] 开始选择验证工具和步骤，描述: {description}")

        try:
            timeline_steps = self._get_verify_timeline_steps()
            if len(timeline_steps) > 50:
                timeline_steps = timeline_steps[-50:]
            timeline_str = "时间线：\n"
            for step in timeline_steps:
                black_flag = "true" if self._is_step_black(step) else "false"
                line = f"- index: {step.index}, step_type: {step.step_type}, title: {step.title}, black_screen: {black_flag}"
                # 动作后取证结论：瞬时反馈（toast 等）的 diff 证据，供工具选择参考
                post_check = getattr(step, "post_action_check", "") or ""
                if post_check:
                    line += f", post_action_check: {post_check}"
                timeline_str += f"{line}\n"

            user_prompt = f"{timeline_str}\n验证描述：{description}"

            logger.info(f"verify: {user_prompt}")

            content = self.get_respond(user_prompt)

            logger.info(f"select content: {content}")
            try:
                content = content.strip()
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()
                result = json.loads(content)
                result = self._degrade_for_black_screen(result)
                logger.info(f"[VerifyAgent] 选择结果: {result}")
                self.report.verify_start(description=description, content=result, mode="llm")
                return result
            except json.JSONDecodeError:
                result = self._degrade_for_black_screen(self._fallback_select(description))
                logger.info("[VerifyAgent] LLM返回解析失败，使用降级方案")
                self.report.verify_start(description=description, content=result, mode="rule")
                return result
        except Exception as e:
            logger.info(f"[VerifyAgent] LLM调用失败: {str(e)}，使用降级方案")
            return self._degrade_for_black_screen(self._fallback_select(description))

    def _fallback_select(self, description: str) -> dict[str, Any]:
        description_lower = description.lower()
        current_step_index = self._get_current_verify_step_index()

        if self.config.verify_video_enable and any(
            keyword in description_lower
            for keyword in ["视频", "录像", "video", "record", "一段时间", "全程", "过程", "toast", "提示", "弹出"]
        ):
            return {
                "tool": "video_assert",
                "current_step_index": current_step_index,
                "start_step_index": current_step_index - 10 if current_step_index > 10 else 0,
                "end_step_index": current_step_index,
                "reason": "关键词匹配，视频验证",
            }

        if any(
            keyword in description_lower
            for keyword in ["前后", "变化", "对比", "是否改变", "before", "after", "change", "compare"]
        ):
            return {
                "tool": "multi_image_assert",
                "current_step_index": current_step_index,
                "prev_step_index": current_step_index - 1 if current_step_index > 0 else 0,
                "reason": "关键词匹配，需要对比前后变化",
            }

        if any(keyword in description_lower for keyword in ["跨步骤", "跨场景", "cross_step", "cross_scene"]):
            return {
                "tool": "cross_step_image_assert",
                "current_step_index": current_step_index,
                "cross_step_index": 0,
                "cross_step_scene_name": "初始场景",
                "reason": "关键词匹配，跨步骤验证",
            }

        if any(keyword in description_lower for keyword in ["参考", "参照", "reference", "refer"]):
            return {
                "tool": "refer_image_assert",
                "current_step_index": current_step_index,
                "refer_step_index": 0,
                "reason": "关键词匹配，参考图片验证",
            }

        return {"tool": "one_image_assert", "current_step_index": current_step_index, "reason": "关键词匹配，单图验证"}

    def _verify(self, description: str) -> tuple[bool, str, str, list[str]]:
        logger.info(f"[VerifyAgent] 开始验证: {description}")

        select_result = self._select_tool_and_steps(description)
        tool_name = select_result.get("tool", "one_image_assert")
        logger.info(f"[VerifyAgent] 调用工具: {tool_name}")

        try:
            if tool_name == "video_assert":
                start_step_index = select_result.get("start_step_index", 0)
                end_step_index = select_result.get(
                    "end_step_index", self.report.step_content[-1].index if self.report.step_content else 0
                )

                start_time = None
                end_time = None

                for step in self.report.step_content:
                    if step.index == start_step_index:
                        start_time = step.timestamp
                    if step.index == end_step_index:
                        end_time = step.timestamp

                if start_time is None or end_time is None:
                    error_msg = (
                        f"无法找到视频时间戳，start_step_index: {start_step_index}, end_step_index: {end_step_index}"
                    )
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                task_start_timestamp = self.report.step_content[0].timestamp if self.report.step_content else start_time

                video_path = self._get_video_path(task_start_timestamp=task_start_timestamp)
                if not video_path:
                    error_msg = "没有视频文件"
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                conclusion, summary = video_assert_tool(
                    description=description,
                    start_time=start_time,
                    end_time=end_time,
                    video_path=video_path,
                    task_start_timestamp=task_start_timestamp,
                    report=self.report,
                )
                logger.info(f"[VerifyAgent] 验证完成，结论: {conclusion}, 摘要: {summary}")
                return conclusion, summary, tool_name, [video_path]

            if tool_name == "dom_assert":
                # 黑屏降级验证：不依赖截图，直接读涉及步骤的 DOM 布局文件
                dom_indexes = select_result.get("dom_step_indexes") or [
                    select_result.get(
                        "current_step_index", self.report.step_content[-1].index if self.report.step_content else 0
                    )
                ]
                dom_paths = self._resolve_dom_paths(dom_indexes)
                if not dom_paths:
                    error_msg = f"黑屏步骤无可用DOM布局文件: {description}"
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                conclusion, summary = dom_assert(description, dom_paths, report=self.report)
                logger.info(f"[VerifyAgent] 验证完成，结论: {conclusion}, 摘要: {summary}")
                return conclusion, summary, tool_name, dom_paths

            current_step_index = select_result.get(
                "current_step_index", self.report.step_content[-1].index if self.report.step_content else 0
            )
            current_image_path = self._get_image_path(current_step_index)

            if not current_image_path:
                error_msg = "无法获取当前图片路径"
                logger.error(f"[VerifyAgent] {error_msg}")
                return False, error_msg, tool_name, []

            if tool_name == "one_image_assert":
                conclusion, summary = one_image_assert(description, current_image_path, report=self.report)
                logger.info(f"[VerifyAgent] 验证完成，结论: {conclusion}, 摘要: {summary}")
                return conclusion, summary, tool_name, [current_image_path]

            elif tool_name == "multi_image_assert":
                prev_step_index = select_result.get(
                    "prev_step_index", current_step_index - 1 if current_step_index > 0 else 0
                )
                prev_image_path = self._get_image_path(prev_step_index)

                if not prev_image_path:
                    error_msg = f"无法找到上一个截图用于对比: {description}"
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                conclusion, summary = multi_image_assert(
                    description, current_image_path, prev_image_path, report=self.report
                )
                logger.info(f"[VerifyAgent] 验证完成，结论: {conclusion}, 摘要: {summary}")
                return conclusion, summary, tool_name, [prev_image_path, current_image_path]

            elif tool_name == "cross_step_image_assert":
                cross_step_index = select_result.get("cross_step_index")
                cross_step_scene_name = select_result.get("cross_step_scene_name")

                if cross_step_index is None or not cross_step_scene_name:
                    error_msg = f"跨步骤验证需要提供 cross_step_index 和 cross_step_scene_name: {description}"
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                cross_step_image_path = self._get_image_path(cross_step_index)
                if not cross_step_image_path:
                    error_msg = f"无法获取跨步骤图片路径: {description}"
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                conclusion, summary = cross_step_image_assert(
                    description,
                    current_image_path,
                    cross_step_image_path,
                    cross_step_scene_name,
                    report=self.report,
                )
                logger.info(f"[VerifyAgent] 验证完成，结论: {conclusion}, 摘要: {summary}")
                return conclusion, summary, tool_name, [cross_step_image_path, current_image_path]

            elif tool_name == "refer_image_assert":
                refer_step_index = select_result.get("refer_step_index", 0)
                refer_image_path = self._get_image_path(refer_step_index)

                if not refer_image_path:
                    error_msg = f"参考图片验证需要提供 refer_image_path: {description}"
                    logger.error(f"[VerifyAgent] {error_msg}")
                    return False, error_msg, tool_name, []

                conclusion, summary = refer_image_assert(
                    description, current_image_path, refer_image_path, report=self.report
                )
                logger.info(f"[VerifyAgent] 验证完成，结论: {conclusion}, 摘要: {summary}")
                return conclusion, summary, tool_name, [refer_image_path, current_image_path]

            error_msg = f"未知的验证工具: {tool_name}"
            logger.error(f"[VerifyAgent] {error_msg}")
            return False, error_msg, tool_name, []

        except Exception as e:
            error_msg = f"验证执行异常: {str(e)}"
            logger.exception(f"[VerifyAgent] Verification error: {e}")
            return False, error_msg, tool_name, []

    def verify(self, description: str) -> tuple[bool, str]:
        """执行验证任务

        根据用户的验证描述和历史执行记录，智能选择合适的验证工具和对应的步骤图片，
        然后调用验证工具执行验证并返回结果。

        支持的验证工具：
        - one_image_assert: 验证单个图片，适用于描述中只涉及当前页面
        - multi_image_assert: 验证两张图片的变化，适用于描述中涉及前后对比
        - cross_step_image_assert: 跨步骤验证，适用于描述中涉及跨步骤或跨场景的对比
        - refer_image_assert: 参考图片验证，适用于描述中需要与指定参考图片对比
        - dom_assert: DOM 布局验证，涉及步骤截图为全屏黑屏时降级使用（基于布局文本判断页面状态）
        - video_assert: 视频验证，适用于描述中需要验证一段时间内的操作或场景变化

        Args:
            description: 验证描述，例如"页面展示正常"、"点击后页面有变化吗"

        Returns:
            Tuple[bool, str]: (是否通过, 验证摘要)
        """
        result, msg, tool_name, image_paths = self._verify(description)
        return result, msg

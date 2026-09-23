"""perception.dom_executor 历史携带、DOM 去重、像素坐标转换与 MCP 工具调用契约测试。"""

from types import SimpleNamespace

from AutoTest.execution.perception.dom_executor import (
    DomExecutor,
    _convert_pixel_args,
    _convert_tool_calls_to_normalized,
    _message_to_text,
    _restore_pixel_args,
    _textify_history,
)


class TestMessageToText:
    def test_string_content_kept(self):
        assert _message_to_text({"role": "user", "content": "你好"}) == "你好"

    def test_empty_string_dropped(self):
        assert _message_to_text({"role": "user", "content": "   "}) is None

    def test_list_content_extracts_text_only(self):
        msg = {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,xxx"}},
                {"type": "text", "text": "当前应用"},
            ],
        }
        assert _message_to_text(msg) == "当前应用"

    def test_tool_call_serialized_for_assistant(self):
        msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"function": {"name": "click", "arguments": '{"pos": [1, 2]}'}},
            ],
        }
        assert _message_to_text(msg) == '[调用工具 click: {"pos": [1, 2]}]'

    def test_tool_call_coords_restored_to_pixel(self):
        # DOM 模型按像素推理，历史工具调用坐标需还原为像素回灌，
        # 避免模型把归一化坐标误读为像素、误判"上次点错位置"而反复重试
        msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"function": {"name": "click", "arguments": '{"pos": [500, 500], "target_text": "下载"}'}},
            ],
        }
        assert (
            _message_to_text(msg, width=400, height=800)
            == '[调用工具 click: {"pos": [200, 400], "target_text": "下载"}]'
        )

    def test_tool_call_kept_without_screen_size(self):
        # 未提供屏幕尺寸 → 不还原，保持原坐标文本
        msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"function": {"name": "click", "arguments": '{"pos": [500, 500]}'}},
            ],
        }
        assert _message_to_text(msg) == '[调用工具 click: {"pos": [500, 500]}]'

    def test_tool_call_invalid_arguments_kept_as_is(self):
        # arguments 非法 JSON → 原样保留，不做坐标还原
        msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"function": {"name": "click", "arguments": "{bad json"}}],
        }
        assert _message_to_text(msg, width=400, height=800) == "[调用工具 click: {bad json]"


class TestTextifyHistory:
    def test_skips_system_messages(self):
        history = [
            {"role": "system", "content": "你是助手"},
            {"role": "user", "content": "任务内容"},
        ]
        assert _textify_history(history) == [{"role": "user", "content": "任务内容"}]

    def test_removes_image_parts(self):
        history = [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,img"}},
                    {"type": "text", "text": "屏幕信息"},
                ],
            },
        ]
        assert _textify_history(history) == [{"role": "user", "content": "屏幕信息"}]

    def test_removes_old_dom_observations(self):
        history = [
            {"role": "user", "content": [{"type": "text", "text": "<!--DOM_OBSERVATION-->\n旧 DOM 树"}]},
            {"role": "user", "content": "普通历史"},
        ]
        assert _textify_history(history) == [{"role": "user", "content": "普通历史"}]

    def test_returns_empty_for_none(self):
        assert _textify_history(None) == []
        assert _textify_history([]) == []

    def test_tool_result_converted_to_user_text(self):
        # tool 消息若保留 role="tool" 会因缺 tool_call_id 触发网关 400，
        # 应转为 role="user" 可读文本。
        history = [
            {"role": "user", "content": "任务内容"},
            {
                "role": "tool",
                "tool_call_id": "call_1",
                "name": "click",
                "content": "点击成功",
            },
        ]
        assert _textify_history(history) == [
            {"role": "user", "content": "任务内容"},
            {"role": "user", "content": "[工具执行结果]\n点击成功"},
        ]

    def test_tool_result_empty_content_skipped(self):
        history = [
            {"role": "user", "content": "任务内容"},
            {"role": "tool", "tool_call_id": "call_1", "name": "click", "content": None},
        ]
        assert _textify_history(history) == [{"role": "user", "content": "任务内容"}]

    def test_tool_call_history_coords_restored_to_pixel(self):
        # 传入屏幕尺寸时，历史工具调用坐标整体还原为像素
        history = [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{"function": {"name": "click", "arguments": '{"pos": [500, 500]}'}}],
            },
        ]
        assert _textify_history(history, width=400, height=800) == [
            {"role": "assistant", "content": '[调用工具 click: {"pos": [200, 400]}]'}
        ]


class TestScreenSizeSnapshot:
    """历史坐标按记录时屏幕尺寸快照还原：屏幕旋转后不失真。"""

    def _click_msg(self, args_json: str, call_id: str | None = "call_1") -> dict:
        tool_call = {"function": {"name": "click", "arguments": args_json}}
        if call_id is not None:
            tool_call["id"] = call_id
        return {"role": "assistant", "content": None, "tool_calls": [tool_call]}

    def test_rotated_screen_restores_with_snapshot(self):
        # 复现小屏→全屏场景：记录时竖屏 1280x2832，当前已旋转为横屏 2832x1280。
        # 归一化 [921, 272] 应按竖屏还原为 [1179, 770]（全屏按钮中心），
        # 而非按当前横屏还原出幻影坐标 [2608, 348]
        msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "function": {"name": "run_skill_script", "arguments": '{"coords": [[921, 272]]}'},
                }
            ],
        }
        text = _message_to_text(msg, width=2832, height=1280, screen_sizes={"call_1": (1280, 2832)})
        assert '"coords": [[1179, 770]]' in text
        assert "2608" not in text
        # 快照与当前尺寸不同 → 追加旋转提示，供模型识别屏幕已旋转
        assert "当时屏幕 1280x2832" in text
        assert "当前屏幕 2832x1280" in text

    def test_snapshot_same_as_current_no_note(self):
        # 快照与当前尺寸一致 → 正常还原，不追加旋转提示
        msg = self._click_msg('{"pos": [500, 500]}')
        text = _message_to_text(msg, width=400, height=800, screen_sizes={"call_1": (400, 800)})
        assert text == '[调用工具 click: {"pos": [200, 400]}]'

    def test_no_snapshot_falls_back_to_current_size(self):
        # 无快照（screen_sizes=None）→ 按当前尺寸还原，保持旧行为
        msg = self._click_msg('{"pos": [500, 500]}')
        text = _message_to_text(msg, width=400, height=800, screen_sizes=None)
        assert text == '[调用工具 click: {"pos": [200, 400]}]'

    def test_unknown_call_id_falls_back_to_current_size(self):
        # id 在快照中查不到（如历史来自其他会话）→ 回退当前尺寸
        msg = self._click_msg('{"pos": [500, 500]}', call_id="call_other")
        text = _message_to_text(msg, width=400, height=800, screen_sizes={"call_1": (100, 200)})
        assert text == '[调用工具 click: {"pos": [200, 400]}]'

    def test_missing_id_falls_back_to_current_size(self):
        # tool_call 无 id（快照无法关联）→ 按当前尺寸还原
        msg = self._click_msg('{"pos": [500, 500]}', call_id=None)
        text = _message_to_text(msg, width=400, height=800, screen_sizes={"call_1": (100, 200)})
        assert text == '[调用工具 click: {"pos": [200, 400]}]'

    def test_textify_history_carries_snapshot(self):
        # _textify_history 全链路携带快照：旋转后历史 click 坐标按竖屏基准还原为
        # [640, 498]，而非按当前横屏还原出幻影 [1416, 225]
        history = [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{"id": "call_1", "function": {"name": "click", "arguments": '{"pos": [500, 176]}'}}],
            },
        ]
        result = _textify_history(history, width=2832, height=1280, screen_sizes={"call_1": (1280, 2832)})
        text = result[0]["content"]
        assert '"pos": [640, 498]' in text
        assert "1416" not in text


def _make_executor(dom_models=None, device=None, tools=None):
    return DomExecutor(
        dom_models=dom_models or [{"name": "dom-1"}],
        dom_node_min_count=1,
        model_name="model",
        base_url="http://x",
        api_key="k",
        device=device or SimpleNamespace(get_current_app=lambda: "app"),
        system_prompt="DOM 指令",
        tools=tools,
    )


def test_try_action_carries_history_and_current_dom():
    layout = '{"type": "root", "children": [{"attributes": {"text": "登录"}, "children": []}]}'
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="已定位", reasoning_content=None))],
                usage=None,
            )

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    execr = _make_executor()
    execr._client = FakeClient()
    screenshot = SimpleNamespace(width=400, height=800)
    history = [
        {"role": "user", "content": "第一步历史"},
        {"role": "assistant", "content": None, "tool_calls": [{"function": {"name": "click", "arguments": "{}"}}]},
    ]

    action = execr.try_action(layout, screenshot, 1, task="点击登录", history=history)

    assert action.state == "fallback"  # 无 tool_call 且未声明完成 → 回退视觉
    msgs = captured["messages"]
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == "DOM 指令"
    assert msgs[1]["content"] == "第一步历史"
    assert msgs[2]["content"] == "[调用工具 click: {}]"
    assert msgs[3]["role"] == "user"
    assert "<!--DOM_OBSERVATION-->" in msgs[3]["content"][0]["text"]
    assert "当前任务" in msgs[3]["content"][0]["text"]
    assert "登录" in msgs[3]["content"][0]["text"]
    assert "DOM 布局" in msgs[3]["content"][0]["text"]
    # 屏幕分辨率已注入，供 DOM 模型感知屏幕边界（坐标换算由 DomExecutor 代码完成）
    assert '"width": 400' in msgs[3]["content"][0]["text"]
    assert '"height": 800' in msgs[3]["content"][0]["text"]


def test_try_action_full_history_no_tool_role_to_gateway():
    # 历史含 assistant tool_call + tool 结果时，发往网关的 messages 不得出现 role="tool"，
    # 避免因缺 tool_call_id 触发网关 400。
    layout = '{"type": "root", "children": [{"attributes": {"text": "登录"}, "children": []}]}'
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="已定位", reasoning_content=None))],
                usage=None,
            )

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    execr = _make_executor()
    execr._client = FakeClient()
    screenshot = SimpleNamespace(width=400, height=800)
    history = [
        {"role": "user", "content": "第一步历史"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "click", "arguments": "{}"}}],
        },
        {"role": "tool", "tool_call_id": "call_1", "name": "click", "content": "点击成功"},
    ]

    execr.try_action(layout, screenshot, 1, task="点击登录", history=history)

    msgs = captured["messages"]
    roles = [m["role"] for m in msgs]
    assert "tool" not in roles
    assert {"role": "user", "content": "[工具执行结果]\n点击成功"} in msgs


def test_try_action_without_history_only_has_current_dom():
    layout = '{"type": "root", "children": []}'
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="已定位", reasoning_content=None))],
                usage=None,
            )

    class FakeClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    execr = _make_executor()
    execr._client = FakeClient()
    screenshot = SimpleNamespace(width=400, height=800)

    execr.try_action(layout, screenshot, 1)

    msgs = captured["messages"]
    assert len(msgs) == 2
    assert msgs[1]["role"] == "user"
    assert "<!--DOM_OBSERVATION-->" in msgs[1]["content"][0]["text"]


class TestExtractToolCalls:
    def test_returns_tool_call_list(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        tool_calls=[
                            SimpleNamespace(
                                id="call_1",
                                type="function",
                                function=SimpleNamespace(name="click", arguments='{"pos": [500, 500]}'),
                            )
                        ]
                    )
                )
            ]
        )
        assert DomExecutor._extract_tool_calls(response) == [
            {"id": "call_1", "type": "function", "function": {"name": "click", "arguments": '{"pos": [500, 500]}'}}
        ]

    def test_returns_none_when_no_tool_calls(self):
        assert (
            DomExecutor._extract_tool_calls(
                SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=None))])
            )
            is None
        )
        assert (
            DomExecutor._extract_tool_calls(
                SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[]))])
            )
            is None
        )

    def test_returns_none_when_no_choices(self):
        assert DomExecutor._extract_tool_calls(SimpleNamespace(choices=[])) is None

    def test_skips_call_without_function(self):
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(tool_calls=[SimpleNamespace(id="x", type="function", function=None)])
                )
            ]
        )
        assert DomExecutor._extract_tool_calls(response) is None


class TestTryActionToolCalls:
    def test_returns_tool_calls_from_function_calling(self):
        # DOM 模型输出像素坐标（400x800 屏幕），返回前应转换为 0-1000 归一化坐标
        layout = '{"type": "root", "children": [{"attributes": {"text": "登录"}, "children": []}]}'
        captured = {}

        class FakeCompletions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                reasoning_content="思考",
                                tool_calls=[
                                    SimpleNamespace(
                                        id="call_1",
                                        type="function",
                                        function=SimpleNamespace(name="click", arguments='{"pos": [200, 400]}'),
                                    )
                                ],
                            )
                        )
                    ],
                    usage=None,
                )

        class FakeClient:
            chat = SimpleNamespace(completions=FakeCompletions())

        execr = _make_executor(tools=[{"type": "function", "function": {"name": "click"}}])
        execr._client = FakeClient()
        screenshot = SimpleNamespace(width=400, height=800)

        result = execr.try_action(layout, screenshot, 1, task="点击登录")

        assert captured["tools"] is not None
        assert result.state == "action"
        assert result.tool_calls == [
            {"id": "call_1", "type": "function", "function": {"name": "click", "arguments": '{"pos": [500, 500]}'}}
        ]

    def test_swipe_start_end_converted_before_return(self):
        # swipe 的 start/end 像素坐标同样在返回前转换
        layout = '{"type": "root", "children": []}'

        class FakeCompletions:
            def create(self, **kwargs):
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                reasoning_content=None,
                                tool_calls=[
                                    SimpleNamespace(
                                        id="call_1",
                                        type="function",
                                        function=SimpleNamespace(
                                            name="swipe",
                                            arguments='{"start": [200, 600], "end": [200, 200], "log": "上滑"}',
                                        ),
                                    )
                                ],
                            )
                        )
                    ],
                    usage=None,
                )

        class FakeClient:
            chat = SimpleNamespace(completions=FakeCompletions())

        execr = _make_executor(tools=[{"type": "function", "function": {"name": "swipe"}}])
        execr._client = FakeClient()
        screenshot = SimpleNamespace(width=400, height=800)

        result = execr.try_action(layout, screenshot, 1)

        assert result.state == "action"
        assert '"start": [500, 750]' in result.tool_calls[0]["function"]["arguments"]
        assert '"end": [500, 250]' in result.tool_calls[0]["function"]["arguments"]
        assert '"log": "上滑"' in result.tool_calls[0]["function"]["arguments"]

    def test_returns_none_on_exception(self):
        layout = '{"type": "root", "children": []}'

        class FakeCompletions:
            def create(self, **kwargs):
                raise RuntimeError("boom")

        class FakeClient:
            chat = SimpleNamespace(completions=FakeCompletions())

        execr = _make_executor()
        execr._client = FakeClient()
        screenshot = SimpleNamespace(width=400, height=800)

        assert execr.try_action(layout, screenshot, 1).state == "fallback"


class TestTryActionFinishedAndFallback:
    def _run(self, content: str) -> SimpleNamespace:
        layout = '{"type": "root", "children": [{"attributes": {"text": "登录"}, "children": []}]}'

        class FakeCompletions:
            def create(self, **kwargs):
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=content, reasoning_content=None))],
                    usage=None,
                )

        class FakeClient:
            chat = SimpleNamespace(completions=FakeCompletions())

        execr = _make_executor()
        execr._client = FakeClient()
        return execr.try_action(layout, SimpleNamespace(width=400, height=800), 1)

    def test_finished_when_completion_marker(self):
        # 无 tool_call，但模型声明任务完成 → 直接结项，不回退视觉
        result = self._run('任务完成：已成功点击"更多"按钮。')
        assert result.state == "finished"
        assert "已成功点击" in result.message

    def test_finished_marker_in_english_body(self):
        # 完成标记+英文汇报体 → 仍判 finished
        result = self._run("任务完成：I'll report the click operation completed successfully.")
        assert result.state == "finished"

    def test_fallback_when_cannot_decide_marker(self):
        # 模型声明无法决策 → 回退视觉
        result = self._run("无法决策：目标控件未出现在布局中。")
        assert result.state == "fallback"

    def test_fallback_when_no_actionable_text(self):
        # 非完成、非无法决策的含糊输出 → 回退视觉（防御）
        result = self._run("已定位")
        assert result.state == "fallback"


class TestPixelToNormalizedConversion:
    # 以下转换基准均为 400x800 屏幕
    WIDTH, HEIGHT = 400, 800

    def test_array_params_pos_start_end(self):
        args = {"pos": [200, 400], "start": [100, 200], "end": [300, 600]}
        converted = _convert_pixel_args(args, self.WIDTH, self.HEIGHT)
        assert converted["pos"] == [500, 500]
        assert converted["start"] == [250, 250]
        assert converted["end"] == [750, 750]

    def test_float_pixel_rounded(self):
        converted = _convert_pixel_args({"pos": [100.4, 100.6]}, self.WIDTH, self.HEIGHT)
        assert converted["pos"] == [251, 126]

    def test_pinch_scalar_params_by_axis(self):
        args = {"left": 100, "top": 200, "right": 300, "bottom": 600, "scale": 0.5}
        converted = _convert_pixel_args(args, self.WIDTH, self.HEIGHT)
        # left/right 按 width 轴，top/bottom 按 height 轴；scale 非坐标保持原样
        assert converted["left"] == 250
        assert converted["right"] == 750
        assert converted["top"] == 250
        assert converted["bottom"] == 750
        assert converted["scale"] == 0.5

    def test_out_of_range_clamped(self):
        converted = _convert_pixel_args({"pos": [-50, 1000]}, self.WIDTH, self.HEIGHT)
        assert converted["pos"] == [0, 1000]

    def test_non_coord_params_untouched_and_returns_none(self):
        # 无任何坐标参数时返回 None，调用方保持原 arguments 不动
        args = {"text": "你好", "log": "输入", "target_text": "登录"}
        assert _convert_pixel_args(args, self.WIDTH, self.HEIGHT) is None

    def test_malformed_pos_skipped(self):
        # pos 非法（长度不足/非数字）时该参数原样保留，其余坐标仍转换
        args = {"pos": [200], "end": [200, 400]}
        converted = _convert_pixel_args(args, self.WIDTH, self.HEIGHT)
        assert converted["pos"] == [200]
        assert converted["end"] == [500, 500]

    def test_coords_nested_pairs_converted(self):
        # run_skill_script 的 coords 为 [[x, y], ...] 嵌套坐标对，逐对转换
        converted = _convert_pixel_args({"coords": [[200, 400], [300, 600]]}, self.WIDTH, self.HEIGHT)
        assert converted["coords"] == [[500, 500], [750, 750]]

    def test_malformed_coords_skipped(self):
        # coords 畸形（扁平数组/非坐标对元素）时整体跳过：仅 coords 时返回 None
        assert _convert_pixel_args({"coords": [500, 400]}, self.WIDTH, self.HEIGHT) is None
        assert _convert_pixel_args({"coords": [[200, 400], 3]}, self.WIDTH, self.HEIGHT) is None
        # 与合法坐标混用时 coords 原样保留，其余参数仍转换
        converted = _convert_pixel_args({"coords": [500, 400], "pos": [200, 400]}, self.WIDTH, self.HEIGHT)
        assert converted["coords"] == [500, 400]
        assert converted["pos"] == [500, 500]

    def test_zero_screen_size_skips_conversion(self):
        assert _convert_pixel_args({"pos": [200, 400]}, 0, self.HEIGHT) is None
        assert _convert_pixel_args({"pos": [200, 400]}, self.WIDTH, 0) is None

    def test_tool_calls_invalid_arguments_kept_as_is(self):
        # arguments 非法 JSON → 保持原样，交由 engine 既有失败反馈兜底
        tool_calls = [{"id": "1", "type": "function", "function": {"name": "click", "arguments": "{bad json"}}]
        assert _convert_tool_calls_to_normalized(tool_calls, self.WIDTH, self.HEIGHT) == tool_calls

    def test_tool_calls_without_coord_args_kept_as_is(self):
        tool_calls = [
            {"id": "1", "type": "function", "function": {"name": "input_text", "arguments": '{"text": "hi"}'}}
        ]
        assert _convert_tool_calls_to_normalized(tool_calls, self.WIDTH, self.HEIGHT) == tool_calls

    def test_tool_calls_converted_and_reserialized(self):
        tool_calls = [
            {"id": "1", "type": "function", "function": {"name": "click", "arguments": '{"pos": [200, 400]}'}}
        ]
        result = _convert_tool_calls_to_normalized(tool_calls, self.WIDTH, self.HEIGHT)
        assert result[0]["function"]["arguments"] == '{"pos": [500, 500]}'
        # 原 dict 不被原地修改
        assert tool_calls[0]["function"]["arguments"] == '{"pos": [200, 400]}'

    def test_malformed_arguments_no_crash(self):
        # arguments 为 None 或非字符串 → 保持原样不抛错
        tool_calls = [
            {"id": "1", "type": "function", "function": {"name": "click", "arguments": None}},
        ]
        assert _convert_tool_calls_to_normalized(tool_calls, self.WIDTH, self.HEIGHT) == tool_calls


class TestNormalizedToPixelRestore:
    # 与 TestPixelToNormalizedConversion 对称：0-1000 归一化 → 像素（400x800 屏幕）
    WIDTH, HEIGHT = 400, 800

    def test_array_params_restore(self):
        restored = _restore_pixel_args({"pos": [500, 500], "end": [750, 250]}, self.WIDTH, self.HEIGHT)
        assert restored["pos"] == [200, 400]
        assert restored["end"] == [300, 200]

    def test_pinch_scalar_params_restore(self):
        args = {"left": 250, "top": 250, "right": 750, "bottom": 750, "scale": 0.5}
        restored = _restore_pixel_args(args, self.WIDTH, self.HEIGHT)
        # left/right 按 width 轴，top/bottom 按 height 轴；scale 非坐标保持原样
        assert restored["left"] == 100
        assert restored["right"] == 300
        assert restored["top"] == 200
        assert restored["bottom"] == 600
        assert restored["scale"] == 0.5

    def test_no_coord_params_returns_none(self):
        # 无坐标参数时返回 None，调用方保持原文本不动
        assert _restore_pixel_args({"text": "hi"}, self.WIDTH, self.HEIGHT) is None

    def test_zero_screen_size_skips_restore(self):
        assert _restore_pixel_args({"pos": [500, 500]}, 0, self.HEIGHT) is None
        assert _restore_pixel_args({"pos": [500, 500]}, self.WIDTH, 0) is None

    def test_malformed_pos_skipped(self):
        # pos 非法（长度不足）时原样保留，其余坐标仍还原
        restored = _restore_pixel_args({"pos": [500], "end": [750, 750]}, self.WIDTH, self.HEIGHT)
        assert restored["pos"] == [500]
        assert restored["end"] == [300, 600]

    def test_round_trip_with_convert(self):
        converted = _convert_pixel_args({"pos": [200, 400]}, self.WIDTH, self.HEIGHT)
        restored = _restore_pixel_args(converted, self.WIDTH, self.HEIGHT)
        assert restored["pos"] == [200, 400]

    def test_real_case_download_button(self):
        # 复现 agent.log 场景：屏幕 1280x2832，归一化 [386, 573]
        # 应还原到下载按钮中心（约 [494, 1622]）附近
        restored = _restore_pixel_args({"pos": [386, 573], "target_text": "下载"}, 1280, 2832)
        assert restored["pos"] == [494, 1623]

    def test_coords_nested_pairs_restore(self):
        # run_skill_script 的 coords 为 [[x, y], ...] 嵌套坐标对，逐对还原
        restored = _restore_pixel_args({"coords": [[500, 500], [750, 750]]}, self.WIDTH, self.HEIGHT)
        assert restored["coords"] == [[200, 400], [300, 600]]

    def test_malformed_coords_skipped_restore(self):
        # coords 畸形时整体跳过：仅 coords 时返回 None
        assert _restore_pixel_args({"coords": [500, 400]}, self.WIDTH, self.HEIGHT) is None
        # 与合法坐标混用时 coords 原样保留，其余参数仍还原
        restored = _restore_pixel_args({"coords": [500, 400], "pos": [500, 500]}, self.WIDTH, self.HEIGHT)
        assert restored["coords"] == [500, 400]
        assert restored["pos"] == [200, 400]

    def test_coords_round_trip_with_convert(self):
        converted = _convert_pixel_args({"coords": [[200, 400], [300, 600]]}, self.WIDTH, self.HEIGHT)
        restored = _restore_pixel_args(converted, self.WIDTH, self.HEIGHT)
        assert restored["coords"] == [[200, 400], [300, 600]]

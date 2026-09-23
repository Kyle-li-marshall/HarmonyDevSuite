"""delegate_skill 录制→回放端到端 mock 验证。

模拟「视频进度条拖动」技能场景，走通完整链路：

录制（真实组件 + mock 模型/设备）：
  Planner 的 delegate_skill → SkillSubAgent 引擎执行 →
  子代理调用 click（唤起进度条）+ run_skill_script（swipe 脚本）→
  save_click_info 记入 click_caches → ToolRecorder 落盘

回放（真实组件 + mock 进度条坐标获取）：
  ToolPlayer.play_async → delegate_skill 多步缓存回放 →
  进度条坐标刷新（新坐标替换脚本参数）→ 直接执行脚本，不重跑子代理
"""

import json
from types import SimpleNamespace

import pytest

from AutoTest.common.config import AgentConfig
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors import skill_sub_agent  # noqa: F401  import 触发 delegate_skill 注册
from AutoTest.execution.executors.engine import MCPExecutionEngine
from AutoTest.execution.executors.engine.tool_executors import CompositeToolExecutor, FunctionToolExecutor
from AutoTest.execution.executors.skill_sub_agent.skill_tools import get_skill_tools
from AutoTest.execution.memory import progress_bar as progress_bar_module
from AutoTest.execution.memory.tool_player import ToolPlayer
from AutoTest.execution.memory.tool_recorder import ToolRecorder
from AutoTest.execution.tools.mcp_tools.registry import skill_manager

SKILL_NAME = "video_player"
SCRIPT_NAME = "swipe_video_progress_bar.py"
RECORDED_ARGS = "100 55 800 60"  # 录制时：当前进度(x3) -> 终点(x2)
FRESH_COORDS_TEXT = "起点坐标 (x1, y1)：(90, 48)\n终点坐标 (x2, y2)：(810, 58)\n当前进度坐标 (x3, y3)：(120, 50)"
EXPECTED_REPLAY_ARGS = "120 50 810 58"  # 回放时用最新坐标替换

# 最小可解析 layout：Video 元素覆盖点击区域（pos [500,500] -> 像素 (608,1344) 命中）
LAYOUT_DATA = json.dumps(
    {
        "attributes": {"type": "orgRoot"},
        "children": [
            {
                "attributes": {
                    "type": "Video",
                    "bounds": "[0,800][1216,2688]",
                    "hierarchy": "orgRoot/root/Video",
                    "id": "video_area",
                },
                "children": [],
            }
        ],
    }
)

SCRIPT_CONTENT = '''"""模拟 swipe_video_progress_bar 脚本：把收到的拖动参数写入结果文件。"""
import json
import os


def run(context):
    result_file = os.path.join(context.skill_dir, "swipe_result.json")
    with open(result_file, "w", encoding="utf-8") as f:
        json.dump({"args": context.args, "argv": context.argv}, f, ensure_ascii=False)
    print(f"[mock-swipe] drag args: {context.args}")
    return f"swipe done: {context.args}"
'''


class _MockScreenshot:
    width = 1216
    height = 2688
    base64_data = "bW9jaw=="
    screenshot_path = "mock_screenshot.png"
    layout_data = LAYOUT_DATA


class _MockDevice:
    def get_screenshot(self, *args, **kwargs):
        return _MockScreenshot()

    def get_current_app(self):
        return "com.mock.video"


def _mock_click(pos=None, log=None, **kwargs):
    return "OK"


def _build_ui_tools():
    return [
        {
            "name": "click",
            "description": "点击指定坐标",
            "params_schema": {
                "type": "object",
                "properties": {
                    "pos": {"type": "array", "items": {"type": "number"}},
                    "log": {"type": "string"},
                },
            },
            "func": _mock_click,
        }
    ]


class TestDelegateSkillRecordAndReplayE2E:
    @pytest.fixture()
    def env(self, tmp_path, monkeypatch):
        """装配录制/回放所需的全部 mock 环境。"""
        # 1. 注册技能 + 写入真实脚本文件（进程内 run(context) 入口）
        skill_dir = tmp_path / SKILL_NAME
        scripts_dir = skill_dir / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / SCRIPT_NAME).write_text(SCRIPT_CONTENT, encoding="utf-8")
        saved_skills = skill_manager.skills
        skill_manager.skills = {
            SKILL_NAME: {
                "metadata": {"name": SKILL_NAME, "description": "视频进度条拖动"},
                "content": (
                    "1. 调用 execute 工具执行 [点击视频画面唤起进度条]\n"
                    f"2. 调用 run_skill_script({SKILL_NAME}, {SCRIPT_NAME}, {RECORDED_ARGS}) 拖动进度条到终点"
                ),
                "file_path": str(skill_dir),
                "scripts_dir": str(scripts_dir),
                "references_dir": None,
                "assets_dir": None,
            }
        }

        # 2. mock 感知模式为纯视觉（避免依赖 DOM 模型配置）
        from AutoTest.common.config import config_manager

        monkeypatch.setattr(
            config_manager,
            "get_effective_config",
            lambda: SimpleNamespace(perception_mode="visual", skill_max_steps=0),
        )

        # 3. mock 执行模型：按预设序列返回 tool_calls（click -> run_skill_script -> finish）
        #    调用计数同时用于断言「回放阶段零模型调用」
        state = {"step": 0}
        tool_call_sequence = [
            {
                "id": "call_click",
                "type": "function",
                "function": {
                    "name": "click",
                    "arguments": json.dumps({"pos": [500, 500], "log": "点击视频画面唤起进度条"}),
                },
            },
            {
                "id": "call_script",
                "type": "function",
                "function": {
                    "name": "run_skill_script",
                    "arguments": json.dumps(
                        {
                            "skill_name": SKILL_NAME,
                            "script_name": SCRIPT_NAME,
                            "args": RECORDED_ARGS,
                        }
                    ),
                },
            },
        ]

        def fake_stream_request(self, messages, on_thinking_chunk=None):
            step = state["step"]
            state["step"] += 1
            if step < len(tool_call_sequence):
                self._pending_tool_calls = [tool_call_sequence[step]]
                return "", f"调用工具 {tool_call_sequence[step]['function']['name']}"
            self._pending_tool_calls = None
            return (
                "",
                "任务已完成：进度条已拖动到终点。\n"
                "起点坐标 (x1, y1)：(80, 50)\n终点坐标 (x2, y2)：(800, 60)\n当前进度坐标 (x3, y3)：(100, 55)",
            )

        monkeypatch.setattr(MCPExecutionEngine, "_stream_request", fake_stream_request)

        # 4. 注册 mock executor agent（SkillSubAgent 复用其底层工具与连接配置）
        device = _MockDevice()
        model_config = SimpleNamespace(
            model_name="mock-model",
            max_tokens=4096,
            temperature=0.1,
            top_p=1.0,
            frequency_penalty=0.0,
            extra_body={},
            base_url="http://localhost:8000/v1",
            api_key="mock-key",
        )
        # agent_config 必须是真实 dataclass：delegate_skill 内会对其 dataclasses.replace 派生
        agent_config = AgentConfig(
            max_steps=10,
            execute_models=[],
            dom_models=[],
        )
        executor_agent = SimpleNamespace(
            tool_executor=CompositeToolExecutor(
                FunctionToolExecutor(_build_ui_tools()),
                FunctionToolExecutor(get_skill_tools()),
            ),
            model_config=model_config,
            agent_config=agent_config,
            device=device,
            report_generator=None,
        )
        saved_executor = agent_registry.get_executor_agent()
        agent_registry.set_executor_agent(executor_agent)
        agent_registry.clear_last_click_cache()

        yield SimpleNamespace(
            device=device,
            scripts_dir=scripts_dir,
            # 脚本进程内执行时 cwd 为技能根目录，结果文件写入技能根目录
            result_file=skill_dir / "swipe_result.json",
            memory_dir=tmp_path / "memory",
            state=state,
        )

        # 5. 恢复全局单例状态
        agent_registry.clear_last_click_cache()
        agent_registry.set_executor_agent(saved_executor)
        skill_manager.skills = saved_skills

    async def test_record_and_replay_delegate_skill(self, env, monkeypatch):
        # ========== 录制阶段 ==========
        # 通过工具框架调用 delegate_skill（与 Planner 实际调用方式一致）
        from agents.tool import ToolContext
        from agents.usage import Usage

        from AutoTest.execution.tools.mcp_tools.registry import TOOL_REGISTRY

        skill_args = json.dumps({"skill_name": SKILL_NAME, "task": "拖动视频进度条到终点"}, ensure_ascii=False)
        ctx = ToolContext(
            context={},
            usage=Usage(),
            tool_name="delegate_skill",
            tool_call_id="call_delegate_skill_e2e",
            tool_arguments=skill_args,
        )
        result = await TOOL_REGISTRY["delegate_skill"].on_invoke_tool(ctx, skill_args)
        result_data = json.loads(result)
        assert result_data["success"] is True
        assert result_data["steps"] == 3  # click + run_skill_script + finish
        assert env.state["step"] == 3  # 模型被调用 3 次

        # 脚本在录制阶段真实执行过一次（录制时坐标）
        recorded_script_result = json.loads(env.result_file.read_text(encoding="utf-8"))
        assert recorded_script_result["args"] == RECORDED_ARGS

        # 模拟 decision_hooks.on_tool_end 的 click_caches 收集（真实录制链路）
        click_caches = agent_registry.get_last_click_caches()
        assert len(click_caches) == 2, "子代理的 click + run_skill_script 应全部记入 click_caches"
        assert click_caches[0]["action"] == "click"
        assert click_caches[0]["xpath"], "命中 Video 元素后应生成 xpath 缓存"
        assert click_caches[1]["action"] == "run_skill_script"
        assert click_caches[1]["script_name"] == SCRIPT_NAME
        assert click_caches[1]["args"] == RECORDED_ARGS

        recorder = ToolRecorder(task="拖动视频进度条到终点", memory_dir=str(env.memory_dir))
        recorder.record_tool_call(
            "delegate_skill",
            {"skill_name": SKILL_NAME, "task": "拖动视频进度条到终点"},
            result,
            click_caches=click_caches,
        )
        agent_registry.clear_last_click_cache()
        record_file = recorder.save_to_file()

        # ========== 回放阶段 ==========
        # 删除录制阶段的脚本产物，验证回放时重新执行脚本且使用新坐标
        env.result_file.unlink()

        # mock 进度条坐标获取（模拟 execute 工具重新唤起进度条并读出最新坐标）
        capture_calls: list[dict] = []

        async def fake_capture(player, arguments):
            capture_calls.append(arguments)
            return FRESH_COORDS_TEXT

        monkeypatch.setattr(progress_bar_module, "replay_progress_bar_capture", fake_capture)

        player = ToolPlayer(device=env.device, report_generator=None, config=None)
        assert player.load_record(record_file)

        playback = await player.play_async()

        # 回放结果：delegate_skill 多步回放成功，未触发 replan
        assert playback.get("success") is True
        assert not playback.get("replan_triggered")

        # 进度条坐标刷新触发一次（execute 重新获取最新坐标）
        assert len(capture_calls) == 1
        assert "唤起进度条" in capture_calls[0]["message"]

        # 脚本在回放阶段被直接执行（不重跑子代理），且使用刷新后的最新坐标
        replay_script_result = json.loads(env.result_file.read_text(encoding="utf-8"))
        assert replay_script_result["args"] == EXPECTED_REPLAY_ARGS

        # 回放全程零模型调用：模型调用计数保持录制阶段的 3 次
        assert env.state["step"] == 3

"""memory.tool_recorder 工具调用录制/序列化/脱敏/冗余清理测试。"""

from pathlib import Path

from AutoTest.execution.memory.tool_recorder import ToolRecorder, _desensitize_search_box_message


class TestDesensitizeSearchBoxMessage:
    def test_search_box_desensitizes(self):
        assert _desensitize_search_box_message('在搜索框搜索"华为"') == "在搜索框搜索文字"

    def test_input_action_keeps_text(self):
        assert _desensitize_search_box_message('在输入框输入"华为"') == '在输入框输入"华为"'

    def test_no_keyword_unchanged(self):
        assert _desensitize_search_box_message("点击播放按钮") == "点击播放按钮"

    def test_empty_message(self):
        assert _desensitize_search_box_message("") == ""

    def test_non_string_returns_as_is(self):
        assert _desensitize_search_box_message(None) is None


class TestToolRecorder:
    def test_record_and_get(self, tmp_path: Path):
        recorder = ToolRecorder("task", memory_dir=str(tmp_path))
        recorder.record_tool_call("click", {"x": 1}, "ok")
        recorder.record_tool_call("execute", {"message": "打开设置"}, '{"success": true}')
        records = recorder.get_recordings()
        assert len(records) == 2
        assert records[0].order == 1
        assert records[0].tool_name == "click"

    def test_hash_deterministic(self, tmp_path: Path):
        r1 = ToolRecorder("same task", memory_dir=str(tmp_path))
        r2 = ToolRecorder("same task", memory_dir=str(tmp_path))
        assert r1.task_hash == r2.task_hash

    def test_save_and_load_roundtrip(self, tmp_path: Path):
        recorder = ToolRecorder("task", memory_dir=str(tmp_path))
        recorder.record_tool_call("click", {"pos": [1, 2]}, "ok", click_caches=[{"use_xpath": True}])
        path = recorder.save_to_file()
        loaded = ToolRecorder.load_from_file(path)
        assert loaded is not None
        assert loaded.task == "task"
        assert len(loaded.recordings) == 1
        assert loaded.recordings[0]["tool_name"] == "click"
        assert loaded.recordings[0]["click_caches"] == [{"use_xpath": True}]

    def test_load_missing_file_returns_none(self, tmp_path: Path):
        assert ToolRecorder.load_from_file(str(tmp_path / "nope.json")) is None

    def test_load_by_task(self, tmp_path: Path):
        recorder = ToolRecorder("task", memory_dir=str(tmp_path))
        recorder.record_tool_call("click", {}, "ok")
        recorder.save_to_file()
        loaded = ToolRecorder.load_by_task("task", memory_dir=str(tmp_path))
        assert loaded is not None

    def test_record_execute_desensitizes(self, tmp_path: Path):
        recorder = ToolRecorder("task", memory_dir=str(tmp_path))
        recorder.record_tool_call("execute", {"message": '在搜索框搜索"抖音"'}, "ok")
        assert recorder.get_recordings()[0].arguments["message"] == "在搜索框搜索文字"

    def test_clear(self, tmp_path: Path):
        recorder = ToolRecorder("task", memory_dir=str(tmp_path))
        recorder.record_tool_call("click", {}, "ok")
        recorder.clear()
        assert recorder.get_recordings() == []


class TestCleanupRedundantSteps:
    def test_keeps_last_of_redundant_group(self):
        recordings = [
            {"order": 1, "tool_name": "execute", "arguments": {"message": "点击视频画面中央唤出播控层"}},
            {"order": 2, "tool_name": "execute", "arguments": {"message": "点击视频画面中央，唤出播控层查看详情"}},
            {"order": 3, "tool_name": "click", "arguments": {"message": "普通点击"}},
        ]
        cleaned = ToolRecorder._cleanup_redundant_steps(recordings)
        assert len(cleaned) == 2
        assert all(r["order"] != 1 for r in cleaned)

    def test_single_video_click_kept(self):
        recordings = [{"order": 1, "tool_name": "execute", "arguments": {"message": "点击视频画面中央唤出播控层"}}]
        assert len(ToolRecorder._cleanup_redundant_steps(recordings)) == 1

    def test_non_video_steps_unchanged(self):
        recordings = [
            {"order": 1, "tool_name": "click", "arguments": {"message": "a"}},
            {"order": 2, "tool_name": "execute", "arguments": {"message": "打开设置"}},
        ]
        assert ToolRecorder._cleanup_redundant_steps(recordings) == recordings

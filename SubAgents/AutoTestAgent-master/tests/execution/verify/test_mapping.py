"""video_tools.mapping 时间戳映射测试。"""

from pathlib import Path

from AutoTest.execution.verify.video_tools import mapping


def _mapping():
    return {
        "task_start_timestamp": 1000,
        "segments": [
            {"start_timestamp": 1000, "duration": 5, "merged_start": 0, "merged_end": 5},
            {"start_timestamp": 1010, "duration": 3, "merged_start": 5, "merged_end": 8},
        ],
    }


class TestMapTimestampToPosition:
    def test_inside_first_segment(self):
        assert mapping.map_timestamp_to_position(1002, _mapping()) == 2

    def test_inside_second_segment(self):
        assert mapping.map_timestamp_to_position(1011, _mapping()) == 6

    def test_in_gap_returns_prev_end(self):
        assert mapping.map_timestamp_to_position(1007, _mapping()) == 5

    def test_before_first_returns_zero(self):
        assert mapping.map_timestamp_to_position(500, _mapping()) == 0

    def test_after_last_returns_end(self):
        assert mapping.map_timestamp_to_position(2000, _mapping()) == 8

    def test_no_segments_fallback(self):
        m = {"task_start_timestamp": 1000, "segments": []}
        assert mapping.map_timestamp_to_position(1003, m) == 3
        assert mapping.map_timestamp_to_position(500, m) == 0


class TestBuildTimeMapping:
    def test_build_with_mocked_duration(self, monkeypatch):
        monkeypatch.setattr(mapping, "get_video_duration", lambda p: 4)
        segs = [Path("a.mp4"), Path("b.mp4")]
        starts = {"a.mp4": 100, "b.mp4": 110}
        m = mapping.build_time_mapping(segs, starts, 100)
        assert m["task_start_timestamp"] == 100
        assert len(m["segments"]) == 2
        assert m["segments"][0]["merged_start"] == 0
        assert m["segments"][0]["merged_end"] == 4
        assert m["segments"][1]["merged_start"] == 4
        assert m["segments"][1]["merged_end"] == 8

    def test_missing_start_falls_back_to_task_start(self, monkeypatch):
        monkeypatch.setattr(mapping, "get_video_duration", lambda p: 2)
        m = mapping.build_time_mapping([Path("x.mp4")], {}, 200)
        assert m["segments"][0]["start_timestamp"] == 200

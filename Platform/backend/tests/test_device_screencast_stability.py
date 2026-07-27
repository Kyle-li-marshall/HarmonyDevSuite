from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from routes import devices
from services.task_runtime_registry import TaskRuntimeRegistry


class DeviceScreencastStabilityTests(unittest.TestCase):
    def test_same_device_connections_share_one_lock(self):
        websocket = MagicMock()
        websocket.app.state.container.runtime_registry = TaskRuntimeRegistry()

        first = devices._get_screencast_lock(websocket, "device-a")
        second = devices._get_screencast_lock(websocket, "device-a")
        other = devices._get_screencast_lock(websocket, "device-b")

        self.assertIs(first, second)
        self.assertIsNot(first, other)

    def test_length_prefixed_h264_is_normalized_to_annex_b(self):
        session = devices.SdkScreencastSession("device-a")
        nal = b"\x65\x01\x02\x03"
        chunk = len(nal).to_bytes(4, "big") + nal

        self.assertEqual(b"\x00\x00\x00\x01" + nal, session._normalize_h264_chunk(chunk))

    def test_sdk_session_keeps_a_bounded_raw_chunk_queue(self):
        session = devices.SdkScreencastSession("device-a")

        self.assertEqual(300, session._raw_queue.maxlen)

    def test_sdk_defaults_to_native_scale(self):
        self.assertEqual(1, devices.SdkScreencastSession("device-a")._scale)

    def test_jpeg_encoding_only_converts_latest_decoded_frame(self):
        session = devices.SdkScreencastSession("device-a")
        stale = MagicMock()
        latest = MagicMock()
        latest.to_image.return_value.save.side_effect = lambda buffer, **_kwargs: buffer.write(b"jpeg")

        result = session._frames_to_jpeg([stale, latest])

        stale.to_image.assert_not_called()
        latest.to_image.assert_called_once()
        self.assertEqual(b"jpeg", result)

    def test_stream_mode_only_accepts_h264_or_jpeg(self):
        self.assertEqual("h264", devices._normalize_stream_mode("h264"))
        self.assertEqual("jpeg", devices._normalize_stream_mode("jpeg"))
        self.assertEqual("jpeg", devices._normalize_stream_mode("other"))

    def test_sdk_exposes_bounded_raw_history_to_multiple_readers(self):
        session = devices.SdkScreencastSession("device-a")
        session._append_raw_chunk(b"first")
        session._append_raw_chunk(b"second")

        self.assertEqual([(1, b"first"), (2, b"second")], session.get_raw_chunks_since(0))
        self.assertEqual([(2, b"second")], session.get_raw_chunks_since(1))

    def test_sdk_records_each_packet_from_a_batched_callback(self):
        session = devices.SdkScreencastSession("device-a")
        session._packetize_h264 = MagicMock(return_value=[b"frame-a", b"frame-b"])

        session._append_raw_chunk(b"batch")

        self.assertEqual([(1, b"frame-a"), (2, b"frame-b")], session.get_raw_chunks_since(0))

    def test_registry_reuses_one_sdk_session_per_device(self):
        registry = devices.ScreencastSessionRegistry(cleanup_delay=15)
        factory = MagicMock(return_value=MagicMock())

        first = registry.acquire("device-a", factory)
        second = registry.acquire("device-a", factory)

        self.assertIs(first, second)
        factory.assert_called_once_with("device-a")
        self.assertEqual(2, registry.subscriber_count("device-a"))


if __name__ == "__main__":
    unittest.main()

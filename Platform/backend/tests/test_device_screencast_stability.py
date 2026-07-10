from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from routes import devices


class DeviceScreencastStabilityTests(unittest.TestCase):
    def test_same_device_connections_share_one_lock(self):
        first = devices._get_screencast_lock("device-a")
        second = devices._get_screencast_lock("device-a")
        other = devices._get_screencast_lock("device-b")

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


if __name__ == "__main__":
    unittest.main()

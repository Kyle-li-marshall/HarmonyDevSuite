"""Contract tests for the scenario-agnostic emulator control helpers."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from tools.emulator import (  # noqa: E402
    EmulatorConfig,
    EmulatorError,
    EmulatorHandle,
    list_available_configs,
    select_phone_config,
    start_emulator,
    stop_emulator,
    wait_for_device,
)


def _fake_completed(stdout: str = "", stderr: str = "", returncode: int = 0):
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )


class SelectPhoneConfigTests(unittest.TestCase):
    def test_prefers_phone_type(self):
        tablet = EmulatorConfig(name="tab", device_type="tablet")
        phone = EmulatorConfig(name="p50", device_type="phone")
        watch = EmulatorConfig(name="watch", device_type="wearable")
        selected = select_phone_config([tablet, phone, watch])
        self.assertEqual(selected, phone)

    def test_falls_back_to_first_when_no_phone(self):
        tablet = EmulatorConfig(name="tab", device_type="tablet")
        selected = select_phone_config([tablet])
        self.assertEqual(selected, tablet)

    def test_returns_none_for_empty_list(self):
        self.assertIsNone(select_phone_config([]))


class ListAvailableConfigsTests(unittest.TestCase):
    @patch("tools.emulator.resolve_emulator")
    def test_parses_avd_lines(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        # Inject a fake runner so no real subprocess is spawned.
        def fake_runner(*args, **kwargs):
            return _fake_completed(stdout="phone-avd\ntablet-avd\n")

        configs = list_available_configs(runner=fake_runner)
        self.assertEqual([c.name for c in configs], ["phone-avd", "tablet-avd"])
        # Without a resolvable configs root, type defaults to phone so common
        # flows are not blocked.
        self.assertTrue(all(c.device_type == "phone" for c in configs))

    @patch("tools.emulator.resolve_emulator")
    def test_raises_when_emulator_missing(self, resolve):
        resolve.return_value = None
        with self.assertRaises(EmulatorError):
            list_available_configs()

    @patch("tools.emulator.resolve_emulator")
    def test_propagates_list_failure(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        with patch("subprocess.run") as run:
            run.return_value = _fake_completed(
                stderr="boom", returncode=1
            )
            with self.assertRaisesRegex(EmulatorError, "emulator config list"):
                list_available_configs()


class WaitForDeviceTests(unittest.TestCase):
    @patch("tools.emulator.list_targets")
    @patch("tools.emulator.time.sleep")
    def test_returns_first_online_target(self, _sleep, list_targets):
        list_targets.return_value = ["emulator-5554"]
        serial = wait_for_device(
            hdc_path=Path("/fake/hdc"), timeout=5, interval=0.1
        )
        self.assertEqual(serial, "emulator-5554")

    @patch("tools.emulator.list_targets")
    @patch("tools.emulator.time.monotonic")
    @patch("tools.emulator.time.sleep")
    def test_raises_on_timeout(self, _sleep, monotonic, list_targets):
        # Simulate elapsed time exceeding timeout
        monotonic.side_effect = [0, 10]
        list_targets.return_value = []
        with self.assertRaisesRegex(EmulatorError, "did not come online"):
            wait_for_device(
                hdc_path=Path("/fake/hdc"), timeout=1, interval=0.1
            )


class StopEmulatorTests(unittest.TestCase):
    def test_terminated_process_is_reported_stopped(self):
        handle = EmulatorHandle(
            name="avd",
            process=patch("subprocess.Popen").start(),
        )
        # Already exited
        handle.process.poll.return_value = 0
        handle.process.terminate = lambda: None
        handle.process.wait = lambda timeout=None: 0
        self.assertTrue(stop_emulator(handle, grace_seconds=0.1))
        patch.stopall()

    def test_escalates_to_kill_tree_on_timeout(self):
        handle = EmulatorHandle(
            name="avd",
            process=patch("subprocess.Popen").start(),
        )
        handle.process.poll.return_value = None
        handle.process.terminate = lambda: None
        handle.process.kill = lambda: None
        call_count = {"n": 0}

        def fake_wait(timeout=None):
            call_count["n"] += 1
            # First wait (grace) times out, second wait (after kill) returns 0
            if call_count["n"] == 1:
                raise subprocess.TimeoutExpired(cmd="x", timeout=1)
            return 0

        handle.process.wait = fake_wait
        with patch("tools.emulator._kill_process_tree") as kill_tree:
            self.assertTrue(stop_emulator(handle, grace_seconds=0.1))
            kill_tree.assert_called_once()
        patch.stopall()


if __name__ == "__main__":
    unittest.main()

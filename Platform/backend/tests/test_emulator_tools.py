"""Contract tests for the scenario-agnostic emulator control helpers."""
from __future__ import annotations

import json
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
    accept_license,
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
    def test_parses_json_output(self, resolve):
        """DevEco v4+ returns a JSON array from -list -details."""
        resolve.return_value = Path("/fake/emulator")
        json_output = json.dumps([
            {"name": "Pura 90", "deviceType": "phone"},
            {"name": "MatePad Pro", "deviceType": "tablet"},
        ])
        configs = list_available_configs(runner=lambda *a, **k: _fake_completed(stdout=json_output))
        self.assertEqual(len(configs), 2)
        self.assertEqual(configs[0].name, "Pura 90")
        self.assertEqual(configs[0].device_type, "phone")
        self.assertTrue(configs[0].is_phone)
        self.assertEqual(configs[1].name, "MatePad Pro")
        self.assertEqual(configs[1].device_type, "tablet")
        self.assertFalse(configs[1].is_phone)

    @patch("tools.emulator.resolve_emulator")
    def test_parses_json_extracts_device_type(self, resolve):
        """JSON config entries should provide deviceType directly."""
        resolve.return_value = Path("/fake/emulator")
        json_output = json.dumps([
            {"name": "watch1", "deviceType": "wearable"},
        ])
        configs = list_available_configs(runner=lambda *a, **k: _fake_completed(stdout=json_output))
        self.assertEqual(configs[0].device_type, "wearable")

    @patch("tools.emulator.resolve_emulator")
    def test_parses_legacy_line_output(self, resolve):
        """Older DevEco versions output one config name per line."""
        resolve.return_value = Path("/fake/emulator")
        configs = list_available_configs(runner=lambda *a, **k: _fake_completed(stdout="phone-avd\ntablet-avd\n"))
        self.assertEqual([c.name for c in configs], ["phone-avd", "tablet-avd"])
        # Without a resolvable configs root, type defaults to phone so common
        # flows are not blocked.
        self.assertTrue(all(c.device_type == "phone" for c in configs))

    @patch("tools.emulator.resolve_emulator")
    def test_parses_empty_output(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        configs = list_available_configs(runner=lambda *a, **k: _fake_completed(stdout=""))
        self.assertEqual(configs, [])

    @patch("tools.emulator.resolve_emulator")
    def test_uses_list_details_flags(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        captured_args = []

        def fake_runner(*args, **kwargs):
            captured_args.append(args[0])
            return _fake_completed(stdout="phone-avd\n")

        list_available_configs(runner=fake_runner)
        self.assertTrue(len(captured_args) == 1)
        args = captured_args[0]
        self.assertIn("-list", args)
        self.assertIn("-details", args)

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


class AcceptLicenseTests(unittest.TestCase):
    @patch("tools.emulator.resolve_emulator")
    def test_accept_license_success(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        result = accept_license(runner=lambda *a, **k: _fake_completed(returncode=0))
        self.assertTrue(result)

    @patch("tools.emulator.resolve_emulator")
    def test_accept_license_failure_returns_false(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        result = accept_license(runner=lambda *a, **k: _fake_completed(returncode=1))
        self.assertFalse(result)

    @patch("tools.emulator.resolve_emulator")
    def test_accept_license_raises_when_missing(self, resolve):
        resolve.return_value = None
        with self.assertRaises(EmulatorError):
            accept_license()

    @patch("tools.emulator.resolve_emulator")
    def test_accept_license_uses_correct_flags(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        captured_args = []

        def fake_runner(*args, **kwargs):
            captured_args.append(args[0])
            return _fake_completed(returncode=0)

        accept_license(runner=fake_runner)
        self.assertTrue(len(captured_args) == 1)
        args = captured_args[0]
        self.assertIn("-license", args)
        self.assertIn("accept", args)


class StartEmulatorTests(unittest.TestCase):
    @patch("tools.emulator.resolve_emulator")
    @patch("subprocess.Popen")
    def test_uses_start_flag(self, popen, resolve):
        resolve.return_value = Path("/fake/emulator")
        popen.return_value.poll.return_value = None
        popen.return_value.pid = 12345
        handle = start_emulator("Pura90")
        self.assertEqual(handle.name, "Pura90")
        args = popen.call_args[0][0]
        self.assertIn("-start", args)
        self.assertIn("Pura90", args)

    @patch("tools.emulator.resolve_emulator")
    @patch("subprocess.Popen")
    def test_does_not_set_create_no_window(self, popen, resolve):
        resolve.return_value = Path("/fake/emulator")
        popen.return_value.poll.return_value = None
        popen.return_value.pid = 12345
        start_emulator("Pura90")
        kwargs = popen.call_args[1]
        flags = kwargs.get("creationflags", 0)
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.assertEqual(flags & create_no_window, 0)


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
        self.assertTrue(
            stop_emulator(handle, grace_seconds=0.1, runner=lambda *a, **k: _fake_completed())
        )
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
            with patch("tools.emulator.resolve_emulator") as resolve:
                resolve.return_value = Path("/fake/emulator")
                self.assertTrue(
                    stop_emulator(
                        handle,
                        grace_seconds=0.1,
                        runner=lambda *a, **k: _fake_completed(),
                    )
                )
                kill_tree.assert_called_once()
        patch.stopall()

    @patch("tools.emulator.resolve_emulator")
    def test_stop_calls_cli_stop_flag(self, resolve):
        resolve.return_value = Path("/fake/emulator")
        handle = EmulatorHandle(
            name="Pura90",
            process=patch("subprocess.Popen").start(),
        )
        # Process still running → should call CLI -stop
        handle.process.poll.return_value = None
        handle.process.wait = lambda timeout=None: 0
        captured_args = []

        def fake_runner(*args, **kwargs):
            captured_args.append(args[0])
            return _fake_completed(returncode=0)

        stop_emulator(handle, runner=fake_runner)
        self.assertTrue(len(captured_args) == 1)
        args = captured_args[0]
        self.assertIn("-stop", args)
        self.assertIn("Pura90", args)
        patch.stopall()


if __name__ == "__main__":
    unittest.main()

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

from services.hdc_service import (
    HdcError,
    get_device_udid,
    install_hap,
    parse_hdc_targets,
    resolve_hdc,
    select_device,
)


class HdcResolutionTests(unittest.TestCase):
    def test_prefers_valid_configured_hdc(self):
        with tempfile.TemporaryDirectory() as tmp:
            explicit = Path(tmp) / "custom-hdc"
            explicit.touch()
            resolution = resolve_hdc({"hdc_path": str(explicit), "deveco_path": ""})
        self.assertEqual(explicit, resolution.path)
        self.assertEqual("configured_hdc", resolution.source)

    def test_falls_back_to_hdc_under_deveco_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            deveco = Path(tmp) / "DevEco-Studio.app"
            hdc = deveco / "Contents" / "sdk" / "default" / "openharmony" / "toolchains" / "hdc"
            hdc.parent.mkdir(parents=True)
            hdc.touch()
            resolution = resolve_hdc({"hdc_path": str(Path(tmp) / "missing"), "deveco_path": str(deveco)})
        self.assertEqual(hdc, resolution.path)
        self.assertEqual("deveco", resolution.source)

    def test_accepts_deveco_contents_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            contents = Path(tmp) / "DevEco-Studio.app" / "Contents"
            hdc = contents / "sdk" / "default" / "openharmony" / "toolchains" / "hdc"
            hdc.parent.mkdir(parents=True)
            hdc.touch()
            resolution = resolve_hdc({"hdc_path": "", "deveco_path": str(contents)})
        self.assertEqual(hdc, resolution.path)

    @patch("services.hdc_service.shutil.which")
    def test_falls_back_to_path(self, which):
        with tempfile.TemporaryDirectory() as tmp:
            path_hdc = Path(tmp) / "hdc"
            path_hdc.touch()
            which.return_value = str(path_hdc)
            resolution = resolve_hdc({"hdc_path": "", "deveco_path": ""})
        self.assertEqual(path_hdc, resolution.path)
        self.assertEqual("path", resolution.source)


class HdcDeviceTests(unittest.TestCase):
    @patch("services.hdc_service.subprocess.run")
    def test_queries_profile_udid_instead_of_using_hdc_target_serial(self, run):
        run.return_value = subprocess.CompletedProcess(
            [], 0, "udid of current device is :\nABCDEF0123456789\n", ""
        )

        udid = get_device_udid(Path("/sdk/hdc"), "connection-serial")

        self.assertEqual("ABCDEF0123456789", udid)
        self.assertEqual(
            ["/sdk/hdc", "-t", "connection-serial", "shell", "bm", "get", "--udid"],
            run.call_args.args[0],
        )

    @patch("services.hdc_service.subprocess.run")
    def test_rejects_udid_query_without_a_udid_value(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "udid of current device is :", "")

        with self.assertRaisesRegex(HdcError, "did not return a UDID"):
            get_device_udid(Path("/sdk/hdc"), "connection-serial")

    def test_parses_only_online_targets(self):
        self.assertEqual(
            ["device-a", "device-c"],
            parse_hdc_targets("device-a\n[Empty]\ndevice-b offline\ndevice-c connected\n"),
        )

    def test_selects_only_device(self):
        self.assertEqual("device-a", select_device(["device-a"]))

    def test_rejects_no_device(self):
        with self.assertRaisesRegex(HdcError, "no online HarmonyOS device"):
            select_device([])

    def test_rejects_ambiguous_devices(self):
        with self.assertRaisesRegex(HdcError, "multiple online devices"):
            select_device(["device-a", "device-b"])

    def test_honors_explicit_online_device(self):
        self.assertEqual("device-b", select_device(["device-a", "device-b"], "device-b"))

    def test_rejects_explicit_offline_device(self):
        with self.assertRaisesRegex(HdcError, "is not online"):
            select_device(["device-a"], "device-b")


class HdcInstallTests(unittest.TestCase):
    @patch("services.hdc_service.subprocess.run")
    def test_installs_hap_with_replace(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "success", "")
        result = install_hap(Path("/sdk/hdc"), "device-a", Path("/tmp/app.hap"))
        self.assertEqual(
            ["/sdk/hdc", "-t", "device-a", "install", "-r", "/tmp/app.hap"],
            run.call_args.args[0],
        )
        self.assertEqual("success", result.stdout)

    @patch("services.hdc_service.subprocess.run")
    def test_nonzero_install_is_error(self, run):
        run.return_value = subprocess.CompletedProcess([], 1, "", "install failed")
        with self.assertRaisesRegex(HdcError, "device-a.*app.hap"):
            install_hap(Path("/sdk/hdc"), "device-a", Path("/tmp/app.hap"))

    @patch("services.hdc_service.subprocess.run")
    def test_zero_exit_with_install_error_output_is_error(self, run):
        run.return_value = subprocess.CompletedProcess(
            [],
            0,
            "error: failed to install bundle. code:9568423 error: Failed to install the HAP "
            "because the device is unauthorized, make sure the UDID of your device is "
            "configured in the signing profile.",
            "",
        )

        with self.assertRaisesRegex(
            HdcError,
            "9568423.*device-a.*signing profile",
        ):
            install_hap(Path("/sdk/hdc"), "device-a", Path("/tmp/app.hap"))

    @patch("services.hdc_service.subprocess.run", side_effect=subprocess.TimeoutExpired("hdc", 120))
    def test_install_timeout_is_error(self, _run):
        with self.assertRaisesRegex(HdcError, "timed out.*device-a"):
            install_hap(Path("/sdk/hdc"), "device-a", Path("/tmp/app.hap"))


if __name__ == "__main__":
    unittest.main()

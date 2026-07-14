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

from services.harmony_signing_service import HarmonySigningService


def write_harmony_project(root: Path, *, bundle_name: str, signing_config: dict | None = None) -> None:
    (root / "AppScope").mkdir(parents=True)
    (root / "AppScope/app.json5").write_text(
        json.dumps({"app": {"bundleName": bundle_name}}, indent=2),
        encoding="utf-8",
    )
    profile = {
        "app": {
            "signingConfigs": [signing_config] if signing_config else [],
            "products": [
                {
                    "name": "default",
                    "signingConfig": "default",
                    "targetSdkVersion": "6.0.0(20)",
                }
            ],
        },
        "modules": [{"name": "entry", "srcPath": "./entry"}],
    }
    (root / "build-profile.json5").write_text(json.dumps(profile, indent=2), encoding="utf-8")


def signing_config(material_root: Path) -> dict:
    material_root.mkdir(parents=True, exist_ok=True)
    cert = material_root / "debug.cer"
    profile = material_root / "debug.p7b"
    store = material_root / "debug.p12"
    for path in (cert, profile, store):
        path.write_bytes(b"material")
    return {
        "name": "default",
        "type": "HarmonyOS",
        "material": {
            "certpath": str(cert),
            "keyAlias": "debugKey",
            "keyPassword": "encrypted-key-password",
            "profile": str(profile),
            "signAlg": "SHA256withECDSA",
            "storeFile": str(store),
            "storePassword": "encrypted-store-password",
        },
    }


def valid_profile(bundle_name: str) -> dict:
    return {
        "verifiedPassed": True,
        "content": {
            "type": "debug",
            "validity": {"not-before": 1, "not-after": 4102444800},
            "bundle-info": {"bundle-name": bundle_name},
            "debug-info": {"device-ids": ["device-a"]},
        },
    }


class HarmonySigningServiceTests(unittest.TestCase):
    def test_device_authorization_accepts_udid_from_verified_debug_profile(self):
        service = HarmonySigningService(Path("/deveco"))

        with patch.object(service, "_verify_profile", return_value=valid_profile("com.example.app")):
            result = service.authorize_device(Path("debug.p7b"), "DEVICE-A")

        self.assertTrue(result.ok, result.detail)
        self.assertEqual("profile", result.source)

    def test_device_authorization_rejects_udid_missing_from_verified_debug_profile(self):
        service = HarmonySigningService(Path("/deveco"))

        with patch.object(service, "_verify_profile", return_value=valid_profile("com.example.app")):
            result = service.authorize_device(Path("debug.p7b"), "device-b")

        self.assertFalse(result.ok)
        self.assertIn("device-b", result.detail)
        self.assertIn("not authorized", result.detail)

    def test_keeps_existing_valid_debug_signing_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            harmony_root = root / "target"
            config = signing_config(root / "materials")
            write_harmony_project(harmony_root, bundle_name="com.example.app", signing_config=config)
            before = (harmony_root / "build-profile.json5").read_text(encoding="utf-8")
            service = HarmonySigningService(root / "deveco")

            with patch.object(service, "_verify_profile", return_value=valid_profile("com.example.app")):
                result = service.prepare_debug_signing(harmony_root)

            self.assertTrue(result.ok, result.detail)
            self.assertEqual("existing", result.source)
            self.assertEqual(before, (harmony_root / "build-profile.json5").read_text(encoding="utf-8"))

    def test_injects_explicit_debug_signing_source_without_replacing_target_build_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source"
            target_root = root / "target"
            config = signing_config(root / "materials")
            write_harmony_project(source_root, bundle_name="com.example.app", signing_config=config)
            write_harmony_project(target_root, bundle_name="com.example.app")
            service = HarmonySigningService(root / "deveco", signing_source=source_root)

            with patch.object(service, "_verify_profile", return_value=valid_profile("com.example.app")):
                result = service.prepare_debug_signing(target_root)

            written = json.loads((target_root / "build-profile.json5").read_text(encoding="utf-8"))
            self.assertTrue(result.ok, result.detail)
            self.assertEqual("injected", result.source)
            self.assertEqual("6.0.0(20)", written["app"]["products"][0]["targetSdkVersion"])
            self.assertEqual(config, written["app"]["signingConfigs"][0])

    def test_rejects_signing_profile_for_another_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source"
            target_root = root / "target"
            config = signing_config(root / "materials")
            write_harmony_project(source_root, bundle_name="com.other.app", signing_config=config)
            write_harmony_project(target_root, bundle_name="com.example.app")
            service = HarmonySigningService(root / "deveco", signing_source=source_root)

            with patch.object(service, "_verify_profile", return_value=valid_profile("com.other.app")):
                result = service.prepare_debug_signing(target_root)

            self.assertFalse(result.ok)
            self.assertIn("bundle", result.detail.lower())

    def test_missing_signing_source_is_an_explicit_blocker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            harmony_root = root / "target"
            write_harmony_project(harmony_root, bundle_name="com.example.app")

            result = HarmonySigningService(root / "deveco").prepare_debug_signing(harmony_root)

            self.assertFalse(result.ok)
            self.assertIn("HARMONY_DEBUG_SIGNING_SOURCE", result.detail)

    def test_verify_signed_hap_uses_deveco_sign_tool_and_requires_extracted_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            deveco = root / "deveco"
            java = deveco / "jbr/Contents/Home/bin/java"
            jar = deveco / "sdk/default/openharmony/toolchains/lib/hap-sign-tool.jar"
            java.parent.mkdir(parents=True)
            jar.parent.mkdir(parents=True)
            java.write_bytes(b"java")
            jar.write_bytes(b"jar")
            hap = root / "entry-default-signed.hap"
            hap.write_bytes(b"signed")
            evidence = root / "evidence"
            service = HarmonySigningService(deveco)

            def run(command, **_kwargs):
                cert = Path(command[command.index("-outCertChain") + 1])
                profile = Path(command[command.index("-outProfile") + 1])
                cert.write_bytes(b"cert")
                profile.write_bytes(b"profile")
                return subprocess.CompletedProcess(command, 0, "verify-app success", "")

            with patch("services.harmony_signing_service.subprocess.run", side_effect=run) as runner:
                result = service.verify_signed_hap(hap, evidence)

            self.assertTrue(result.ok, result.detail)
            self.assertTrue((evidence / "entry-default-signed.cert.cer").is_file())
            self.assertTrue((evidence / "entry-default-signed.profile.p7b").is_file())
            command = runner.call_args.args[0]
            self.assertEqual(str(java), command[0])
            self.assertIn(str(jar), command)


if __name__ == "__main__":
    unittest.main()

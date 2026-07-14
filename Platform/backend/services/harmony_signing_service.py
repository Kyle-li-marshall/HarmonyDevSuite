from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Optional


MATERIAL_FILE_FIELDS = ("certpath", "profile", "storeFile")
MATERIAL_VALUE_FIELDS = (
    "certpath",
    "keyAlias",
    "keyPassword",
    "profile",
    "signAlg",
    "storeFile",
    "storePassword",
)


@dataclass(frozen=True)
class HarmonySigningResult:
    ok: bool
    source: str
    detail: str


def _strip_json5_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    result: list[str] = []
    in_string = False
    escaped = False
    index = 0
    while index < len(text):
        char = text[index]
        if escaped:
            result.append(char)
            escaped = False
            index += 1
            continue
        if char == "\\" and in_string:
            result.append(char)
            escaped = True
            index += 1
            continue
        if char == '"':
            in_string = not in_string
            result.append(char)
            index += 1
            continue
        if not in_string and char == "/" and index + 1 < len(text) and text[index + 1] == "/":
            while index < len(text) and text[index] != "\n":
                index += 1
            continue
        result.append(char)
        index += 1
    return "".join(result)


def _read_json5(path: Path) -> dict[str, Any]:
    cleaned = _strip_json5_comments(path.read_text(encoding="utf-8"))
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    value = json.loads(cleaned)
    if not isinstance(value, dict):
        raise ValueError(f"expected an object: {path}")
    return value


class HarmonySigningService:
    """Prepare and verify local HarmonyOS debug signing without exposing secrets."""

    def __init__(self, deveco_home: Path, signing_source: Optional[Path] = None):
        self.deveco_home = Path(deveco_home).expanduser()
        self.signing_source = Path(signing_source).expanduser() if signing_source else None

    @property
    def java_path(self) -> Path:
        bundled = self.deveco_home / "jbr/Contents/Home/bin/java"
        return bundled if bundled.is_file() else Path("java")

    @property
    def sign_tool_path(self) -> Path:
        return self.deveco_home / "sdk/default/openharmony/toolchains/lib/hap-sign-tool.jar"

    def prepare_debug_signing(self, harmony_root: Path) -> HarmonySigningResult:
        harmony_root = Path(harmony_root)
        build_profile_path = harmony_root / "build-profile.json5"
        app_profile_path = harmony_root / "AppScope/app.json5"
        try:
            target_profile = _read_json5(build_profile_path)
            bundle_name = self._bundle_name(app_profile_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return HarmonySigningResult(False, "blocked", f"cannot read Harmony signing inputs: {exc}")

        existing = self._active_signing_config(target_profile)
        if existing:
            valid, detail = self._validate_config_for_bundle(existing, bundle_name)
            if valid:
                return HarmonySigningResult(True, "existing", "existing debug signing config is valid")

        if self.signing_source is None:
            return HarmonySigningResult(
                False,
                "blocked",
                "valid debug signing config is missing; set HARMONY_DEBUG_SIGNING_SOURCE to a "
                "signed Harmony project or its build-profile.json5",
            )

        source_path = self.signing_source
        if source_path.is_dir():
            source_path = source_path / "build-profile.json5"
        try:
            source_profile = _read_json5(source_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return HarmonySigningResult(False, "blocked", f"cannot read debug signing source {source_path}: {exc}")
        source_config = self._active_signing_config(source_profile)
        if not source_config:
            return HarmonySigningResult(False, "blocked", f"debug signing source has no active config: {source_path}")
        valid, detail = self._validate_config_for_bundle(source_config, bundle_name)
        if not valid:
            return HarmonySigningResult(False, "blocked", detail)

        app = target_profile.get("app")
        if not isinstance(app, dict):
            return HarmonySigningResult(False, "blocked", "target build-profile.json5 app section is missing")
        products = app.get("products")
        if not isinstance(products, list):
            return HarmonySigningResult(False, "blocked", "target build-profile.json5 products are missing")
        config_name = source_config.get("name")
        default_product = next(
            (product for product in products if isinstance(product, dict) and product.get("name") == "default"),
            None,
        )
        if default_product is None:
            return HarmonySigningResult(False, "blocked", "target default Harmony product is missing")

        app["signingConfigs"] = [deepcopy(source_config)]
        default_product["signingConfig"] = config_name
        try:
            self._write_json_atomic(build_profile_path, target_profile)
        except OSError as exc:
            return HarmonySigningResult(False, "blocked", f"cannot inject debug signing config: {exc}")
        return HarmonySigningResult(True, "injected", f"injected debug signing config from {source_path}")

    def verify_signed_hap(self, hap_path: Path, evidence_dir: Path) -> HarmonySigningResult:
        hap_path = Path(hap_path)
        evidence_dir = Path(evidence_dir)
        if not hap_path.is_file() or "signed" not in hap_path.name.lower() or "unsigned" in hap_path.name.lower():
            return HarmonySigningResult(False, "blocked", f"not a signed HAP candidate: {hap_path}")
        if not self.sign_tool_path.is_file():
            return HarmonySigningResult(False, "blocked", f"DevEco hap-sign-tool.jar not found: {self.sign_tool_path}")
        evidence_dir.mkdir(parents=True, exist_ok=True)
        cert_path = evidence_dir / f"{hap_path.stem}.cert.cer"
        profile_path = evidence_dir / f"{hap_path.stem}.profile.p7b"
        command = [
            str(self.java_path),
            "-jar",
            str(self.sign_tool_path),
            "verify-app",
            "-inFile",
            str(hap_path),
            "-outCertChain",
            str(cert_path),
            "-outProfile",
            str(profile_path),
        ]
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return HarmonySigningResult(False, "blocked", f"HAP signature verification could not run: {exc}")
        if completed.returncode != 0 or not cert_path.is_file() or not profile_path.is_file():
            output = "\n".join((completed.stdout or "", completed.stderr or "")).strip()
            tail = "\n".join(output.splitlines()[-10:])
            return HarmonySigningResult(False, "blocked", f"HAP signature verification failed: {tail}")
        return HarmonySigningResult(True, "verified", f"verified signed HAP: {hap_path.name}")

    def authorize_device(self, profile_path: Path, device_udid: str) -> HarmonySigningResult:
        """Verify that a signed HAP's debug profile authorizes the target device."""
        try:
            verification = self._verify_profile(Path(profile_path))
        except (OSError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            return HarmonySigningResult(False, "blocked", f"debug signing profile verification failed: {exc}")

        content = verification.get("content")
        if verification.get("verifiedPassed") is not True or not isinstance(content, dict):
            return HarmonySigningResult(False, "blocked", "debug signing profile signature is invalid")
        if content.get("type") != "debug":
            return HarmonySigningResult(False, "blocked", "device installation requires a debug signing profile")

        debug_info = content.get("debug-info")
        device_ids = debug_info.get("device-ids") if isinstance(debug_info, dict) else None
        if not isinstance(device_ids, list):
            return HarmonySigningResult(False, "blocked", "debug signing profile has no authorized device list")
        normalized_udid = device_udid.strip().casefold()
        authorized = {
            value.strip().casefold()
            for value in device_ids
            if isinstance(value, str) and value.strip()
        }
        if not normalized_udid or normalized_udid not in authorized:
            return HarmonySigningResult(
                False,
                "blocked",
                f"device {device_udid or '<empty>'} is not authorized by the debug signing profile",
            )
        return HarmonySigningResult(True, "profile", f"device {device_udid} is authorized by the debug signing profile")

    @staticmethod
    def _bundle_name(app_profile_path: Path) -> str:
        app_profile = _read_json5(app_profile_path)
        app = app_profile.get("app")
        bundle_name = app.get("bundleName") if isinstance(app, dict) else None
        if not isinstance(bundle_name, str) or not bundle_name:
            raise ValueError(f"bundleName is missing: {app_profile_path}")
        return bundle_name

    @staticmethod
    def _active_signing_config(build_profile: dict[str, Any]) -> Optional[dict[str, Any]]:
        app = build_profile.get("app")
        if not isinstance(app, dict):
            return None
        configs = app.get("signingConfigs")
        products = app.get("products")
        if not isinstance(configs, list) or not isinstance(products, list):
            return None
        default_product = next(
            (product for product in products if isinstance(product, dict) and product.get("name") == "default"),
            None,
        )
        active_name = default_product.get("signingConfig") if isinstance(default_product, dict) else None
        return next(
            (config for config in configs if isinstance(config, dict) and config.get("name") == active_name),
            None,
        )

    def _validate_config_for_bundle(self, config: dict[str, Any], bundle_name: str) -> tuple[bool, str]:
        material = config.get("material")
        if not isinstance(material, dict):
            return False, "debug signing material is missing"
        missing_values = [field for field in MATERIAL_VALUE_FIELDS if not material.get(field)]
        if missing_values:
            return False, f"debug signing material is incomplete: {', '.join(missing_values)}"
        missing_files = [field for field in MATERIAL_FILE_FIELDS if not Path(str(material[field])).expanduser().is_file()]
        if missing_files:
            return False, f"debug signing material files are missing: {', '.join(missing_files)}"
        try:
            verification = self._verify_profile(Path(str(material["profile"])).expanduser())
        except (OSError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            return False, f"debug signing profile verification failed: {exc}"
        content = verification.get("content")
        if verification.get("verifiedPassed") is not True or not isinstance(content, dict):
            return False, "debug signing profile signature is invalid"
        if content.get("type") != "debug":
            return False, "automatic signing accepts debug profiles only"
        profile_bundle = (content.get("bundle-info") or {}).get("bundle-name")
        if profile_bundle != bundle_name:
            return False, f"debug signing profile bundle {profile_bundle!r} does not match target bundle {bundle_name!r}"
        validity = content.get("validity") or {}
        now = int(time.time())
        if not isinstance(validity, dict) or not (validity.get("not-before", now + 1) <= now < validity.get("not-after", 0)):
            return False, "debug signing profile is not currently valid"
        return True, "valid"

    def _verify_profile(self, profile_path: Path) -> dict[str, Any]:
        if not self.sign_tool_path.is_file():
            raise OSError(f"DevEco hap-sign-tool.jar not found: {self.sign_tool_path}")
        with tempfile.TemporaryDirectory() as tmp:
            output_path = Path(tmp) / "profile-verification.json"
            command = [
                str(self.java_path),
                "-jar",
                str(self.sign_tool_path),
                "verify-profile",
                "-inFile",
                str(profile_path),
                "-outFile",
                str(output_path),
            ]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
            if completed.returncode != 0 or not output_path.is_file():
                output = "\n".join((completed.stdout or "", completed.stderr or "")).strip()
                raise ValueError("\n".join(output.splitlines()[-10:]))
            value = json.loads(output_path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("profile verification did not return an object")
            return value

    @staticmethod
    def _write_json_atomic(path: Path, document: dict[str, Any]) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)

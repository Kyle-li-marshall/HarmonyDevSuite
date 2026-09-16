from pathlib import Path

import yaml


SENSITIVE_KEYWORDS = ("api_key", "token", "secret", "password")
CONFIG_FILE = Path(__file__).resolve().parents[2] / "AutoTest" / "config" / "config.yaml"


def test_tracked_config_contains_no_real_secret():
    data = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8"))
    violations = []

    def visit(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str) and any(word in str(key).lower() for word in SENSITIVE_KEYWORDS):
                    if value and not value.startswith("$"):
                        violations.append(f"{key}: {value}")
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(data)
    assert not violations, "受跟踪配置中存在疑似真实秘密: " + "; ".join(violations)

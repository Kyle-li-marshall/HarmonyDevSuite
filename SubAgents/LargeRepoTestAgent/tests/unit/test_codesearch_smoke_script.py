import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("failure", ["backend", "search"])
def test_telegram_smoke_stops_before_parsing_failed_search(tmp_path, failure):
    fake = tmp_path / "uv"
    log = tmp_path / "calls.txt"
    fake.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$LRTA_FAKE_CALL_LOG"\n'
        'case "$*" in\n'
        '*"backend status") [ "$LRTA_FAKE_FAILURE" != backend ] || exit 2 ;;\n'
        '*"route "*) ;;\n'
        '*"search "*) printf "backend_not_built\\n" >&2; exit 2 ;;\n'
        '*) printf "Unexpected follow-up\\n" >&2; exit 90 ;;\n'
        "esac\n"
        "printf '{}\\n'\n"
    )
    fake.chmod(0o755)
    script = Path(__file__).resolve().parents[2] / "scripts/check_telegram_codesearch.sh"
    result = subprocess.run(
        ["bash", str(script)],
        env={
            **os.environ,
            "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
            "LRTA_FAKE_CALL_LOG": str(log),
            "LRTA_FAKE_FAILURE": failure,
        },
        text=True,
        capture_output=True,
        timeout=10,
    )
    calls = log.read_text().splitlines()
    assert result.returncode == 2
    assert len(calls) == (1 if failure == "backend" else 3)
    assert not any("python" in call or "graph" in call or "read" in call for call in calls)
    assert "JSONDecodeError" not in result.stderr

import os
from pathlib import Path

import pytest
from documented_workflow import run_documented_workflow


@pytest.mark.parametrize("backend", ["native", "codesearch"])
def test_partner_guide_commands(tmp_path, backend):
    codesearch = os.environ.get("LRTA_CODESEARCH_BIN") if backend == "codesearch" else None
    if backend == "codesearch" and not codesearch:
        pytest.skip("Explicit installed CodeSearch integration test")
    result = run_documented_workflow(Path(__file__).resolve().parents[2], tmp_path, codesearch)
    assert result["status"] == "passed"

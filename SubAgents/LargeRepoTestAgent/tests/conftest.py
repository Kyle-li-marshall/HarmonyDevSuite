import copy
import shutil
from pathlib import Path

import pytest

from large_repo_test_agent.config import Config
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.util import read_json

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def config(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(ROOT / "tests" / "fixtures" / "repository", source)
    return Config(
        repo_path=source,
        runtime_dir=tmp_path / "runtime",
        shard_count=3,
        context_tokens=12000,
        aliases={"置顶": ["pinMessage", "didLoadPinnedMessages"]},
        graph_mode="materialized",
    )


@pytest.fixture
def indexed(config):
    build_index(config)
    return config


@pytest.fixture
def cases_doc():
    return copy.deepcopy(read_json(ROOT / "tests" / "fixtures" / "cases.json"))


@pytest.fixture
def cases_path(tmp_path, cases_doc):
    import json

    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases_doc), encoding="utf-8")
    return path

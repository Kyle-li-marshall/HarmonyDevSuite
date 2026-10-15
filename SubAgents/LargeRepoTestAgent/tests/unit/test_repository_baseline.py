from pathlib import Path

import pytest
import yaml

from large_repo_test_agent.cli import parser
from large_repo_test_agent.config import load_config
from large_repo_test_agent.util import AgentError


@pytest.mark.parametrize(
    "args",
    [
        ["run", "create"],
        ["schema", "binding"],
        ["schema", "repair"],
        ["schema", "a2h-calibration"],
        ["schema", "a2h-repair"],
        ["a2h", "calibrate", "case"],
        ["a2h", "repair", "case"],
        ["a2h", "run", "case", "--calibrate"],
        ["a2h", "run", "case", "--repair"],
        ["schema", "needs-context"],
        ["search", "pinMessage", "--external-hits", "hits.json"],
    ],
)
def test_retired_commands_are_not_exposed(args):
    with pytest.raises(SystemExit) as exc:
        parser().parse_args(args)
    assert exc.value.code == 2


def test_default_cli_uses_user_configuration():
    assert parser().parse_args(["doctor"]).config == Path("lrta.yaml")


@pytest.mark.parametrize(
    "key,value",
    [
        ("batch_size", 4),
        ("max_workers", 3),
        ("a2h_root", "../A2H"),
        ("executor_instructions", {}),
    ],
)
def test_retired_configuration_is_rejected(config, tmp_path, key, value):
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "repo_path": str(config.repo_path),
                "runtime_dir": str(config.runtime_dir),
                key: value,
            }
        )
    )
    with pytest.raises(AgentError, match="Unknown settings"):
        load_config(path)


def test_business_workflows_are_not_shipped():
    root = Path(__file__).resolve().parents[2]
    for path in (
        "src/large_repo_test_agent/orchestration",
        "src/large_repo_test_agent/adapters",
        "src/large_repo_test_agent/contracts/results.py",
        "src/large_repo_test_agent/integrations/a2h_followup.py",
        "src/large_repo_test_agent/integrations/a2h_repair.py",
        "src/large_repo_test_agent/integrations/a2h_observer.py",
        ".claude/skills/a2h-anchor-calibration",
        ".claude/skills/a2h-case-repair",
        ".claude/agents/large-repo-binding.md",
        ".claude/agents/large-repo-repair.md",
        ".claude/skills/large-repo-test/references/tool_contract.md",
        "configs/newpipe.yaml",
        "configs/demo.yaml",
        "configs/telegram.example.yaml",
        "examples/newpipe",
        "examples/demo-repo",
    ):
        assert not (root / path).exists(), path
    assert (root / "tests/fixtures/repository").is_dir()

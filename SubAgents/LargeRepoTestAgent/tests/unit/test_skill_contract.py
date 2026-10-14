import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from large_repo_test_agent.cli import execute, parser
from large_repo_test_agent.evidence.contracts import FEEDBACK, REQUEST


def test_evidence_documented_contracts():
    root = Path(__file__).resolve().parents[2]
    text = (root / ".claude/skills/large-repo-test/references/evidence_contract.md").read_text()
    schemas = {"lrta.evidence-request/v1": REQUEST, "lrta.evidence-feedback/v1": FEEDBACK}
    examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", text, re.S)]
    assert {example["schema"] for example in examples} == set(schemas)
    for example in examples:
        Draft202012Validator(schemas[example["schema"]]).validate(example)
    for kind in ("evidence-request", "evidence-feedback"):
        assert (
            execute(parser().parse_args(["schema", kind]))["properties"]["schema"]["const"]
            == f"lrta.{kind}/v1"
        )

from __future__ import annotations

import re


_CASE_HEADER = re.compile(r"^\s*##\s*用例描述\s*[：:]\s*(.*?)\s*$")
_CASE_SEPARATOR = re.compile(r"^\s*-{3,}\s*$")


def parse_batch_test_cases(content: str) -> list[str]:
    """Parse batch test cases from line input or Markdown case blocks.

    Plain text keeps the legacy one-case-per-line contract. Markdown input is
    detected by ``## 用例描述：`` headers and split on horizontal rules while
    preserving the complete multi-line body as one case.
    """
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not any(_CASE_HEADER.match(line) for line in lines):
        return [line.strip() for line in lines if line.strip()]

    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if _CASE_SEPARATOR.match(line):
            if current:
                blocks.append(current)
                current = []
            continue
        current.append(line)
    if current:
        blocks.append(current)

    cases: list[str] = []
    for block in blocks:
        case = "\n".join(block).strip()
        if case and _CASE_HEADER.match(case.splitlines()[0]):
            cases.append(case)
    return cases


def extract_case_name(case: str) -> str:
    match = _CASE_HEADER.match(case.splitlines()[0]) if case else None
    return match.group(1).strip() if match and match.group(1).strip() else ""

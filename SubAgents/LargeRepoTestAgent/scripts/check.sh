#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ $# -gt 1 || ($# -eq 1 && "$1" != --codesearch) ]]; then
    printf 'Usage: bash scripts/check.sh [--codesearch]\n' >&2
    exit 2
fi
if [[ ${1:-} == --codesearch ]]; then
    export LRTA_CODESEARCH_BIN="${LRTA_CODESEARCH_BIN:-$PWD/.tools/codesearch/node_modules/codesearch/dist/cli/index.js}"
    if [[ ! -f $LRTA_CODESEARCH_BIN ]]; then
        printf 'Install the pinned CodeSearch package before backend checks.\n' >&2
        exit 2
    fi
fi
uv sync --project ../.. --group lrta --frozen --inexact
../../.venv/bin/ruff check .
../../.venv/bin/ruff format --check .
../../.venv/bin/python -m pytest

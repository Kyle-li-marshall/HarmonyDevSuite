#!/usr/bin/env bash
# 在 confidence 目录下调用 Node CLI（需 Node.js >= 18）
# 用法: ./run_score.sh <batch.json> <ranked.json>
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
node "$HERE/bin/cli.mjs" score -i "$1" -o "$2"

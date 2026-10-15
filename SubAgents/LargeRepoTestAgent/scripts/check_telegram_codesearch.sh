#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

lrta() {
    uv run --project ../.. --group lrta --frozen lrta --config configs/telegram.codesearch.example.yaml "$@"
}

lrta backend status
lrta route '置顶消息'
search_result="$(lrta search pinMessage --purpose behavior --limit 20)"
printf '%s\n' "$search_result"
pin_uid="$(uv run --project ../.. --group lrta --frozen python -c '
import json, sys
data = json.load(sys.stdin)
matches = [hit["entity"]["uid"] for hit in data["hits"]
           if hit["entity"]["name"] == "pinMessage"
           and hit["entity"]["path"].endswith("/MessagesController.java")]
if len(matches) != 1:
    sys.exit("Expected one MessagesController.pinMessage candidate; inspect search output.")
print(matches[0])
' <<< "$search_result")"
lrta graph "$pin_uid" --depth 2 --max-nodes 24 --max-edges 40
lrta read "$pin_uid" --max-lines 60

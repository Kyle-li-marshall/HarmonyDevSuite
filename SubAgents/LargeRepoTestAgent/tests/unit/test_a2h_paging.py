import json

import pytest

from large_repo_test_agent.integrations.a2h_context import MAX_RESPONSE_BYTES, page
from large_repo_test_agent.util import AgentError


def test_utf8_escaping_and_long_lines_are_paged_losslessly():
    text = ('源码\\"\t\n' * 9000) + "end"
    metadata = {"task_id": "task", "section": "source", "revision": 4, "evidence": "source:123"}
    response = page(text, metadata)
    pieces = []
    while True:
        assert (
            len((json.dumps(response, ensure_ascii=False, indent=2) + "\n").encode())
            <= MAX_RESPONSE_BYTES
        )
        assert response["content"]
        pieces.append(response["content"])
        if response["next"] is None:
            break
        continuation = response["next"]
        response = page(text, metadata, continuation["offset"], continuation["content_digest"])
    assert len(pieces) > 3 and "".join(pieces) == text
    with pytest.raises(AgentError, match="Material changed"):
        page(text + "changed", metadata, continuation["offset"], continuation["content_digest"])
    with pytest.raises(AgentError, match="valid offset"):
        page(text, metadata, 1)

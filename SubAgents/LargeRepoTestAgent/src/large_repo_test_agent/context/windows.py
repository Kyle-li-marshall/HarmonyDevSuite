"""Choose bounded syntax windows while keeping explicit continuation cursors."""

from __future__ import annotations

from ..indexing.parsers import FUNCTIONS, parser_for
from ..util import safe_child

BLOCKS = FUNCTIONS | {
    "block",
    "if_statement",
    "else_clause",
    "switch_block_statement_group",
    "switch_rule",
    "catch_clause",
    "for_statement",
    "while_statement",
    "when_entry",
    "case_clause",
    "statement_block",
    "lambda_expression",
}


def read_window(
    repo, uid, start_line=None, start_column=None, max_lines=160, max_chars=12000, mode="block"
):
    entity = repo.entity(uid)
    anchor = start_line if start_line is not None else entity["start_line"]
    if mode == "lines" or start_column:
        return repo.read(uid, start_line, max_lines, max_chars, start_column)
    # Validate the requested location and source hash before parsing its enclosing block.
    repo.read(uid, anchor, 1, 64, 0)
    start, end, kind = anchor, min(entity["end_line"], anchor + max_lines - 1), "window"
    if entity["end_line"] - entity["start_line"] + 1 <= max_lines:
        start, end, kind = entity["start_line"], entity["end_line"], entity["kind"]
    else:
        row = repo.db.execute(
            "SELECT language,sha256 FROM files WHERE path=?", (entity["path"],)
        ).fetchone()
        parser = parser_for(row["language"])
        if parser:
            cache = getattr(repo, "_syntax_windows", None)
            if cache is None:
                cache = repo._syntax_windows = {}
            key = (entity["path"], row["sha256"])
            if key not in cache:
                source = safe_child(repo.config.repo_path, entity["path"]).read_bytes()
                cache[key] = (parser.parse(source), source.splitlines())
            tree, lines = cache[key]
            line = lines[anchor - 1] if anchor <= len(lines) else b""
            column = len(line) - len(line.lstrip())
            node = tree.root_node.named_descendant_for_point_range(
                (anchor - 1, column), (anchor - 1, column)
            )
            candidates = []
            while node is not None:
                first, last = node.start_point.row + 1, node.end_point.row + 1
                if (
                    node.type in BLOCKS
                    and not node.has_error
                    and entity["start_line"] <= first <= anchor <= last <= entity["end_line"]
                    and last - first + 1 <= max_lines
                ):
                    candidates.append((last - first, first, last, node.type))
                node = node.parent
            if candidates:
                _, start, end, kind = max(candidates)
    result = repo.read(uid, start, end - start + 1, max_chars, 0)
    result["window"] = {
        "mode": "block",
        "kind": kind,
        "anchor_line": anchor,
        "start_line": start,
        "end_line": end,
        "complete": result["end_line"] >= end
        and (result["next"] is None or result["next"]["start_line"] > end),
        "entity_start_line": entity["start_line"],
        "entity_end_line": entity["end_line"],
        "qualified_name": entity["qualified_name"],
        "module": entity["module"],
    }
    return result

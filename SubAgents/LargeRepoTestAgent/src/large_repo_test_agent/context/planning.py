from __future__ import annotations

import re


def business_text(value: str) -> str:
    # Single uppercase case labels are test data, not source identifiers. Explicit queries stay literal.
    return re.sub(r"(?<![A-Za-z_])[A-Z](?![A-Za-z_0-9])", " ", value).strip()


def plan_queries(case: dict) -> list[dict]:
    header = " ".join(
        [business_text(case.get("domain", "") + " " + case["title"]), *case.get("query_hints", [])]
    )[:700]
    return [
        {
            "purpose": point.get("purpose", "behavior"),
            "requirement_ids": [point["id"]] if point.get("id") else [],
            "query": " ".join(
                [header, business_text(point["description"]), business_text(str(point["expected"]))]
            )[:4096],
        }
        for point in case["test_points"][:4]
    ]

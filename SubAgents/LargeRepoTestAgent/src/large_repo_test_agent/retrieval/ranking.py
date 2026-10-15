from __future__ import annotations

import re
from collections import defaultdict

from ..util import AgentError, tokens

PURPOSES = ("behavior", "entry", "state", "observation", "resource")


def check_purpose(purpose: str) -> None:
    if purpose not in PURPOSES:
        raise AgentError("invalid_query", "Unknown retrieval purpose", allowed=list(PURPOSES))


def identifiers(expanded: list[str]) -> list[str]:
    names = []
    for query in expanded:
        for match in re.findall(r"[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*", query):
            names.extend([match, *match.split(".")])
    return list(dict.fromkeys(names))[:80]


def resource_group(entity: dict) -> tuple | None:
    if entity["kind"] != "resource_definition":
        return None
    path = entity.get("path") or ""
    root = path.split("/res/", 1)[0] if "/res/" in path else entity["module"]
    _, qualifiers = resource_variant(entity)
    return (root, entity["name"], qualifiers)


def resource_variant(entity: dict) -> tuple[str, str]:
    match = re.search(r"(?:^|/)values(?:-([^/]+))?/", entity.get("path") or "")
    qualifiers = (match.group(1) or "") if match else ""
    parts = qualifiers.split("-") if qualifiers else []
    if parts and (re.fullmatch(r"[a-z]{2}", parts[0]) or parts[0].startswith("b+")):
        language = parts.pop(0)
        if parts and re.fullmatch(r"r(?:[A-Z]{2}|[0-9]{3})", parts[0]):
            language += "-" + parts.pop(0)
        return language, "-".join(parts)
    # Unknown qualifiers are preserved, not misclassified as translation duplicates.
    return "default", qualifiers


def locale(entity: dict) -> str:
    return resource_variant(entity)[0]


def kind_weight(entity: dict, purpose: str) -> float:
    resource = entity["kind"] in ("resource", "resource_definition")
    if purpose == "resource":
        return 2.5 if resource else 0.8
    if resource:
        return 0.3
    if entity["kind"] == "function":
        return 1.6
    if entity["kind"] == "class":
        return 1.1
    return 0.65


def contextual_weight(entity: dict, names: list[str]) -> float:
    # Class/receiver hints disambiguate equally named methods without repository-specific rules.
    anchors = {name.lower() for name in names if any(c.isupper() for c in name[1:]) or "_" in name}
    location = set(tokens(" ".join([entity["qualified_name"], entity.get("path") or ""])))
    qualifiers = {name.lower() for name in names if name[0].isupper() and name.lower() in anchors}
    return (1 + 0.3 * len(anchors & location)) * (1 + 1.5 * len(qualifiers & location))


def select_variants(hits: list[dict], locales: list[str], all_locales: bool) -> list[dict]:
    if all_locales:
        return hits
    groups = defaultdict(list)
    for hit in hits:
        group = resource_group(hit["entity"])
        if group:
            groups[group].append(hit)
    chosen = set()
    for variants in groups.values():
        preferred = [hit for hit in variants if locale(hit["entity"]) in locales]
        for hit in preferred or variants[:1]:
            chosen.add(hit["entity"]["uid"])
    return [
        hit for hit in hits if not resource_group(hit["entity"]) or hit["entity"]["uid"] in chosen
    ]

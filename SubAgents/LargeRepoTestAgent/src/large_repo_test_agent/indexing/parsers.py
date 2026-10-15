from __future__ import annotations

import importlib
import json
import re
import sqlite3
import xml.etree.ElementTree as ET

from tree_sitter import Language, Parser

from ..config import Config
from ..graph.model import add_edge, add_node, add_ref
from ..util import uid

CLASSES = {
    "class_declaration",
    "interface_declaration",
    "enum_declaration",
    "record_declaration",
    "object_declaration",
    "class_definition",
    "class_specifier",
    "struct_specifier",
}
FUNCTIONS = {
    "method_declaration",
    "constructor_declaration",
    "function_declaration",
    "function_definition",
    "method_definition",
    "function_expression",
    "arrow_function",
}
CALLS = {
    "method_invocation",
    "call_expression",
    "call",
    "object_creation_expression",
    "new_expression",
}
IDENTIFIERS = {"identifier", "type_identifier", "simple_identifier", "field_identifier"}
PARSERS: dict[str, Parser] = {}


def parser_for(language: str) -> Parser | None:
    effective = "typescript" if language == "arkts" else language
    if effective not in ("java", "kotlin", "typescript", "tsx", "javascript", "python", "c", "cpp"):
        return None
    if effective not in PARSERS:
        package = "typescript" if effective == "tsx" else effective
        module = importlib.import_module("tree_sitter_" + package)
        factory = (
            module.language_tsx
            if effective == "tsx"
            else module.language_typescript
            if effective == "typescript"
            else module.language
        )
        PARSERS[effective] = Parser(Language(factory()))
    return PARSERS[effective]


def text(node, source: bytes, limit: int = 1000) -> str:
    if node is None:
        return ""
    return source[node.start_byte : min(node.end_byte, node.start_byte + limit)].decode(
        "utf-8", "replace"
    )


def field(node, *names):
    for name in names:
        result = node.child_by_field_name(name)
        if result is not None:
            return result
    return None


def identifier(node, source: bytes) -> str:
    candidate = field(node, "name")
    if candidate is not None:
        return text(candidate, source, 300)
    if node.type in ("function_definition",):
        candidate = field(node, "declarator")
        for _ in range(8):
            if candidate is None:
                break
            if candidate.type in IDENTIFIERS:
                return text(candidate, source, 300)
            candidate = field(candidate, "declarator", "name")
    for child in node.named_children:
        if child.type in IDENTIFIERS:
            return text(child, source, 300)
    return ""


def receiver_declaration(call, receiver: str, source: bytes) -> str | None:
    if not receiver or not re.fullmatch(r"(?:this\.)?[A-Za-z_]\w*", receiver):
        return None
    name = receiver.removeprefix("this.")
    current = call.parent
    while current is not None:
        if current.type in FUNCTIONS and not receiver.startswith("this."):
            parameters = field(current, "parameters")
            if parameters:
                for parameter in parameters.named_children:
                    if text(field(parameter, "name"), source) == name:
                        declared = text(field(parameter, "type"), source)
                        return declared if re.fullmatch(r"[\w.]+", declared) else None
            # A local binding can shadow a field; leave scope-sensitive resolution to a compiler backend.
            pending = list(current.named_children)
            while pending:
                child = pending.pop()
                if child.type in (
                    "variable_declarator",
                    "catch_formal_parameter",
                    "enhanced_for_statement",
                ):
                    if text(field(child, "name"), source) == name:
                        return None
                if child.type not in CLASSES | FUNCTIONS:
                    pending.extend(child.named_children)
        if current.type in CLASSES:
            body = field(current, "body")
            for declaration in body.named_children if body else []:
                if declaration.type != "field_declaration":
                    continue
                for variable in declaration.named_children:
                    if (
                        variable.type == "variable_declarator"
                        and text(field(variable, "name"), source) == name
                    ):
                        declared = text(field(declaration, "type"), source)
                        return declared if re.fullmatch(r"[\w.]+", declared) else None
        current = current.parent
    return None


def virtual(db, kind: str, name: str) -> str:
    return add_node(
        db,
        kind=kind,
        name=name,
        qualified=name,
        path=None,
        module="@shared",
        node_id=uid(kind, name),
        metadata={"symbolic": True},
    )


def framework_facts(db, node, source: bytes, owner: str, path: str):
    kind = node.type
    if kind not in CALLS | {
        "field_access",
        "member_expression",
        "navigation_expression",
        "attribute",
        "binary_expression",
        "equality_expression",
        "switch_label",
        "when_entry",
    }:
        return
    line = node.start_point.row + 1
    snippet = text(node, source, 1000)
    if kind in ("field_access", "member_expression", "navigation_expression", "attribute"):
        match = re.fullmatch(r"R\.(string|id|layout|drawable|menu)\.([A-Za-z_0-9]+)", snippet)
        if match:
            resource = virtual(db, "resource", ".".join(match.groups()))
            add_edge(
                db,
                owner,
                resource,
                "uses_resource",
                path,
                line,
                snippet,
                extractor="android-resource",
            )
    if kind in ("binary_expression", "equality_expression", "switch_label", "when_entry"):
        # Event-name matches are navigation hints; account/dialog predicates remain source evidence.
        for event in re.findall(r"NotificationCenter\.([A-Za-z_0-9]+)", snippet):
            event_id = virtual(db, "event", "NotificationCenter." + event)
            add_edge(
                db,
                owner,
                event_id,
                "handles",
                path,
                line,
                snippet,
                "candidate",
                "telegram-events",
                {"scope": "unresolved_account_and_dialog", "requires_source_confirmation": True},
            )
    if kind not in CALLS:
        return
    callee = field(node, "name", "function", "constructor", "type")
    if callee is None and node.named_children:
        callee = node.named_children[0]
    callee_text = text(callee, source, 300)
    short = re.split(r"\.|::|->", callee_text)[-1]
    if short in ("postNotificationName", "addObserver", "removeObserver"):
        events = re.findall(r"NotificationCenter\.([A-Za-z_0-9]+)", snippet)
        if short != "removeObserver":
            for event in events[:4]:
                add_edge(
                    db,
                    owner,
                    virtual(db, "event", "NotificationCenter." + event),
                    "publishes" if short == "postNotificationName" else "subscribes",
                    path,
                    line,
                    snippet,
                    "candidate",
                    "telegram-events",
                    {
                        "scope": "unresolved_account_and_dialog",
                        "requires_source_confirmation": True,
                    },
                )
    if short in ("setOnClickListener", "setOnLongClickListener", "onClick", "onLongClick"):
        hook = virtual(db, "handler", path + ":" + str(line) + ":" + short)
        add_edge(db, owner, hook, "binds_handler", path, line, snippet, "candidate", "ui-callback")
    if short in (
        "pushUrl",
        "replaceUrl",
        "navigate",
        "navigateTo",
        "startActivity",
        "presentFragment",
    ):
        for route in re.findall(r"['\"]([^'\"\n]{1,180})['\"]", snippet)[:4]:
            add_edge(
                db,
                owner,
                virtual(db, "route", route),
                "navigates",
                path,
                line,
                snippet,
                "candidate",
                "ui-route",
            )
    if short == "$r":
        match = re.search(r"['\"]app\.([A-Za-z_0-9]+\.[A-Za-z_0-9]+)['\"]", snippet)
        if match:
            add_edge(
                db,
                owner,
                virtual(db, "resource", match[1]),
                "uses_resource",
                path,
                line,
                snippet,
                extractor="arkts-resource",
            )


def extract_ast(
    db: sqlite3.Connection, row: dict, source: bytes, config: Config, file_id: str
) -> tuple[str, str]:
    parser = parser_for(row["language"])
    if parser is None:
        return "lexical_only", "No AST extractor for this language"
    tree = parser.parse(source)
    namespace = ""
    for child in tree.root_node.named_children:
        if child.type in ("package_declaration", "package_header"):
            namespace = re.sub(r"^package\s+|;\s*$", "", text(child, source)).strip()
    stack = [(tree.root_node, file_id, namespace)]
    count = 0
    receiver_types = {}
    while stack:
        node, owner, scope = stack.pop()
        count += 1
        if count > config.max_ast_nodes:
            return (
                "partial_ast",
                "AST traversal reached max_ast_nodes; lexical chunks remain available",
            )
        line, end = node.start_point.row + 1, node.end_point.row + 1
        if node.type in CLASSES | FUNCTIONS:
            name = identifier(node, source)
            if not name:
                name = "<anonymous@" + str(line) + ">"
            qualified = scope + "." + name if scope else name
            body = field(node, "body")
            signature = source[
                node.start_byte : min(
                    body.start_byte if body else node.end_byte, node.start_byte + 500
                )
            ].decode("utf-8", "replace")
            entity = add_node(
                db,
                kind="class" if node.type in CLASSES else "function",
                name=name,
                path=row["path"],
                module=row["module"],
                start=line,
                end=end,
                qualified=qualified,
                signature=signature,
                node_id=uid("symbol", row["path"], node.start_byte, qualified),
                metadata={
                    "language": row["language"],
                    "parser": "tree-sitter",
                    "file_sha256": row["sha256"],
                    "parse_has_errors": tree.root_node.has_error,
                },
            )
            add_edge(db, owner, entity, "contains", row["path"], line, signature, "syntax")
            owner, scope = entity, qualified
            if node.type in CLASSES:
                for child in node.named_children:
                    if child.type in (
                        "superclass",
                        "super_interfaces",
                        "extends_clause",
                        "implements_clause",
                        "delegation_specifiers",
                        "base_class_clause",
                    ):
                        relation = (
                            "implements"
                            if "interface" in child.type or "implements" in child.type
                            else "inherits"
                        )
                        for base in re.findall(r"[A-Za-z_][\w.]*", text(child, source)):
                            if base not in (
                                "extends",
                                "implements",
                                "public",
                                "private",
                                "protected",
                            ):
                                add_ref(
                                    db,
                                    owner,
                                    base,
                                    relation,
                                    row["path"],
                                    line,
                                    text(child, source),
                                )
        if node.type in (
            "import_declaration",
            "import_header",
            "import_statement",
            "import_from_statement",
            "preproc_include",
        ):
            target = re.sub(r"^(?:import|from|#include)\s+|;\s*$", "", text(node, source)).strip()
            add_ref(db, owner, target, "imports", row["path"], line, text(node, source))
        if node.type in CALLS:
            callee = field(node, "name", "function", "constructor", "type")
            if callee is None and node.named_children:
                callee = node.named_children[0]
            target = text(callee, source, 300)
            receiver = text(field(node, "object"), source, 100)
            if re.fullmatch(r"[\w.$:>\-]+", target):
                receiver_key = (owner, receiver)
                if row["language"] == "java" and receiver_key not in receiver_types:
                    receiver_types[receiver_key] = receiver_declaration(node, receiver, source)
                add_ref(
                    db,
                    owner,
                    target.replace("->", "."),
                    "calls",
                    row["path"],
                    line,
                    text(node, source),
                    {
                        "receiver": receiver,
                        "language": row["language"],
                        "receiver_type": receiver_types.get(receiver_key),
                    },
                )
                if (
                    node.type in ("object_creation_expression", "new_expression")
                    and node.parent
                    and node.parent.parent
                ):
                    outer = node.parent.parent
                    outer_name = text(field(outer, "name", "function"), source, 100).split(".")[-1]
                    if outer_name in ("presentFragment", "startActivity", "navigate"):
                        add_ref(
                            db,
                            owner,
                            target,
                            "navigates",
                            row["path"],
                            line,
                            text(outer, source),
                            {"requires_source_confirmation": True},
                        )
        framework_facts(db, node, source, owner, row["path"])
        stack.extend((child, owner, scope) for child in reversed(node.named_children))
    if row["language"] == "arkts":
        return (
            "partial_ast",
            "TypeScript grammar fallback; ArkUI/ArkTS-specific constructs are not fully parsed",
        )
    return (
        ("partial_ast", "Tree-sitter reported syntax errors")
        if tree.root_node.has_error
        else ("indexed", "")
    )


def extract_resources(
    db: sqlite3.Connection, row: dict, source: bytes, file_id: str
) -> tuple[str, str]:
    try:
        resources = []
        if row["language"] == "xml":
            if b"<!DOCTYPE" in source or b"<!ENTITY" in source:
                return "lexical_only", "XML entities/DOCTYPE are not evaluated"
            root = ET.fromstring(source)
            if root.tag == "resources":
                for element in root:
                    if "name" in element.attrib:
                        kind = (
                            "string" if element.tag in ("plurals", "string-array") else element.tag
                        )
                        resources.append(
                            (kind + "." + element.attrib["name"], " ".join(element.itertext()))
                        )
            else:
                resources.append(
                    (
                        row["path"].split("/")[-2].split("-")[0]
                        + "."
                        + row["path"].rsplit("/", 1)[-1].split(".")[0],
                        root.tag,
                    )
                )
        elif row["language"] == "json":
            data = json.loads(source)
            if isinstance(data, dict):
                for kind in ("string", "color", "float", "integer", "boolean"):
                    if isinstance(data.get(kind), list):
                        for item in data[kind]:
                            if isinstance(item, dict) and isinstance(item.get("name"), str):
                                resources.append(
                                    (kind + "." + item["name"], str(item.get("value", "")))
                                )
        else:
            return "lexical_only", "Configuration/text indexed without structural claims"
        lines = source.decode("utf-8", "replace").splitlines()
        for name, value in resources:
            key = name.split(".", 1)[-1]
            line = next((i + 1 for i, value_line in enumerate(lines) if key in value_line), 1)
            definition = add_node(
                db,
                kind="resource_definition",
                name=name,
                path=row["path"],
                module=row["module"],
                start=line,
                end=line,
                signature=value,
                metadata={"file_sha256": row["sha256"], "line_hint_only": True},
            )
            add_edge(
                db,
                file_id,
                definition,
                "contains",
                row["path"],
                line,
                value,
                extractor="resource-parser",
            )
            add_edge(
                db,
                definition,
                virtual(db, "resource", name),
                "uses_resource",
                row["path"],
                line,
                value,
                extractor="resource-parser",
            )
        return "indexed_resources", "" if resources else "No supported resource declarations"
    except (ValueError, ET.ParseError) as exc:
        return "lexical_only", "Resource parse failed: " + str(exc)[:200]


def extract(db: sqlite3.Connection, row: dict, source: bytes, config: Config, file_id: str):
    if row["language"] in ("xml", "json", "text"):
        return extract_resources(db, row, source, file_id)
    return extract_ast(db, row, source, config, file_id)

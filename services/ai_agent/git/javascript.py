"""Bounded Tree-sitter observations. Resolve only against supplied, authorized files."""

import posixpath
import re
from collections import defaultdict
from pathlib import PurePosixPath
from time import monotonic

from . import parser

IDENTIFIERS = {
    "identifier",
    "property_identifier",
    "type_identifier",
    "shorthand_property_identifier",
}
MODULE = re.compile(r"[a-zA-Z0-9_./@-]{1,240}")


def span(node):
    return {
        "line_start": node.start_point.row + 1,
        "line_end": node.end_point.row + 1,
        "byte_start": node.start_byte,
        "byte_end": node.end_byte,
    }


def identifier(node):
    if node and node.type in IDENTIFIERS and node.end_byte - node.start_byte <= 160:
        return node.text.decode()
    return None


def bindings(node, type_only=False):
    for clause in node.named_children:
        if clause.type not in ("import_clause", "export_clause"):
            continue
        for part in clause.named_children:
            if part.type in ("identifier", "namespace_import"):
                yield {
                    "name": "default" if part.type == "identifier" else "*",
                    "alias": identifier(
                        part if part.type == "identifier" else part.named_children[-1]
                    ),
                    "type_only": type_only,
                }
            for spec in part.named_children if part.type == "named_imports" else [part]:
                if spec.type in ("import_specifier", "export_specifier"):
                    yield {
                        "name": identifier(spec.child_by_field_name("name")),
                        "alias": identifier(spec.child_by_field_name("alias")),
                        "type_only": type_only or spec.children[0].type == "type",
                    }


def link(node):
    if node.type in ("import_statement", "export_statement"):
        source = node.child_by_field_name("source")
        if not source:
            return None
        kind = "import" if node.type == "import_statement" else "reexport"
    elif node.type == "call_expression":
        fn = node.child_by_field_name("function")
        if (
            not fn
            or fn.type not in ("import", "identifier")
            or fn.text not in (b"require", b"import")
        ):
            return None
        kind = "require" if fn.text == b"require" else "dynamic"
        args = node.child_by_field_name("arguments")
        source = args.named_child(0) if args and args.named_child_count else None
    else:
        return None
    value = source.text.decode()[1:-1] if source and source.type == "string" else ""
    type_only = node.children[1].type == "type"
    names = list(bindings(node, type_only))
    return {
        **span(node),
        "kind": kind,
        "specifier": value if MODULE.fullmatch(value) else None,
        "type_only": type_only or bool(names and all(n["type_only"] for n in names)),
        "bindings": names,
    }


def relate(nodes, links):
    """Record unique lexical candidates, keeping property and dynamic dispatch unknown."""
    targets = defaultdict(list)
    for node in nodes:
        if node["kind"] == "declaration":
            targets[node["qualified"]].append(node["byte_start"])
    for edge in links:
        if edge["kind"] == "import":
            for binding in edge["bindings"]:
                targets[binding["alias"] or binding["name"]].append(edge["byte_start"])
    for node in nodes:
        if node["kind"] not in ("reference", "call"):
            continue
        scope = node["scope"]
        name = node["name"]
        matches = []
        if not node.pop("property", False) and name:
            while True:
                key = scope + "." + name if scope else name
                matches = targets.get(key, [])
                if matches or not scope:
                    break
                scope = scope.rpartition(".")[0]
        node["target_byte"] = matches[0] if len(matches) == 1 else None
        node["confidence"] = "lexical" if len(matches) == 1 else "unresolved"


def inspect(path, raw, deadline, *, details=True, include_tree=False):
    if len(raw) > 262144:
        return {"error": "oversized"}
    grammar = parser.GRAMMARS[PurePosixPath(path).suffix.lower()][1]
    root = parser.syntax_tree(raw, grammar, min(0.25, deadline - monotonic()))
    if root.has_error:
        return {"error": "syntax"}
    nodes, links = [], []
    stack = [(root, "")]
    visited = 0
    while stack:
        node, scope = stack.pop()
        visited += 1
        if monotonic() > deadline:
            raise TimeoutError
        if visited > 30000 or len(scope) > 512 or len(nodes) + len(links) >= 2000:
            return {"error": "complexity"}
        edge = link(node)
        if edge:
            links.append(edge)
        kind = node.type
        if details:
            if kind == "import_statement" and edge:
                nodes.append({**span(node), "kind": "import", "bindings": edge["bindings"]})
            elif kind in parser.DEFINITIONS:
                name = identifier(node.child_by_field_name("name"))
                if name:
                    scope += name
                    parent = node.parent
                    if parent.type in ("lexical_declaration", "variable_declaration"):
                        parent = parent.parent
                    nodes.append(
                        {
                            **span(node),
                            "kind": "declaration",
                            "syntax": kind,
                            "name": name,
                            "qualified": scope,
                            "exported": parent.type == "export_statement",
                        }
                    )
                    scope += "."
            elif kind == "export_statement":
                nodes.append(
                    {
                        **span(node),
                        "kind": "export",
                        "default": node.children[1].type == "default",
                        "bindings": list(bindings(node)),
                    }
                )
            elif kind == "assignment_expression":
                left = node.child_by_field_name("left")
                if (
                    left
                    and left.end_byte - left.start_byte <= 160
                    and re.fullmatch(rb"(?:module\.exports|exports)(?:\.\w+)*", left.text)
                ):
                    nodes.append({**span(node), "kind": "export", "name": left.text.decode()})
            elif kind in ("call_expression", "new_expression") and not edge:
                fn = node.child_by_field_name("function") or node.child_by_field_name("constructor")
                if fn:
                    name = identifier(fn) or identifier(fn.child_by_field_name("property"))
                    nodes.append(
                        {
                            **span(node),
                            "kind": "call",
                            "name": name,
                            "property": fn.type == "member_expression",
                            "scope": scope.rstrip("."),
                        }
                    )
            elif (
                kind in IDENTIFIERS
                and (
                    node.parent.type.startswith("jsx_")
                    or node.parent.child_by_field_name("name") != node
                )
                and node.parent.type
                not in ("import_specifier", "namespace_import", "import_clause")
            ):
                if name := identifier(node):
                    nodes.append(
                        {
                            **span(node),
                            "kind": "reference",
                            "property": kind == "property_identifier",
                            "name": name,
                            "scope": scope.rstrip("."),
                        }
                    )
        stack.extend((child, scope) for child in reversed(node.named_children))
    if details:
        relate(nodes, links)
    result = {"nodes": nodes, "links": links}
    if include_tree:
        result["tree"] = root
    return result


def candidates(directory, name):
    stem = posixpath.normpath(posixpath.join(directory, name))
    if stem == ".." or stem.startswith(("../", "/")):
        return []
    paths = [stem]
    if stem.endswith(".js"):
        paths.extend([stem[:-3] + ext for ext in (".ts", ".tsx")])
    for ext in parser.WEB:
        paths.extend([stem + ext, posixpath.normpath(stem + "/index" + ext)])
    return paths

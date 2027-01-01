"""Tree-sitter helpers shared by JavaScript and TypeScript reports."""

from .javascript import identifier

FUNCTIONS = {"function_declaration", "function_expression", "arrow_function"}


def field(node, key):
    return node.child_by_field_name(key) if node else None


def name(node):
    return identifier(node) or identifier(field(node, "property"))


def function_name(node):
    if node.type not in FUNCTIONS:
        return None
    if node.parent.type == "variable_declarator":
        return name(field(node.parent, "name"))
    return name(field(node, "name"))


def children(node):
    return node.named_children if node else []


def descend(root):
    stack = [root] if root else []
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def inside(node, container):
    return container.start_byte <= node.start_byte and node.end_byte <= container.end_byte


def arguments(call):
    return [a for a in children(field(call, "arguments")) if a.type != "comment"]

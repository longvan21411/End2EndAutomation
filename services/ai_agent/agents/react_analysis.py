"""Static React evidence only. Tree nodes and untrusted source stay inside the analyzer."""

import re
from time import monotonic

from ..git.javascript import identifier, span
from ..git.js_ast import FUNCTIONS, arguments, descend, field, function_name, inside, name

COMPONENT = "react_component_analysis"
HOOKS = "react_hooks_review"
STATE = "react_state_analysis"
RENDER = "react_render_debug"
UI = "react_ui_review"
ERROR = "react_error_handling"
TAGS = {"jsx_opening_element", "jsx_self_closing_element"}
EFFECTS = {"useEffect", "useLayoutEffect", "useInsertionEffect"}
KNOWN = EFFECTS | {
    "useState",
    "useReducer",
    "useRef",
    "useContext",
    "useMemo",
    "useCallback",
    "useId",
    "useTransition",
    "useDeferredValue",
    "useSyncExternalStore",
    "useImperativeHandle",
    "useDebugValue",
    "useSelector",
    "useDispatch",
}
NULLISH = {"null", "undefined"}
HIDDEN = re.compile(
    rb"""(?:display\s*:\s*['"]none|visibility\s*:\s*['"]hidden|opacity\s*:\s*0\b(?!\.))"""
)


def ids(node):
    return {
        n.text.decode()
        for n in descend(node)
        if n.type
        in ("identifier", "shorthand_property_identifier_pattern", "shorthand_property_identifier")
        and n.end_byte - n.start_byte <= 160
    }


def attributes(node):
    return {
        identifier(a.named_child(0)): a for a in node.named_children if a.type == "jsx_attribute"
    }


def value(attr):
    if not attr or attr.named_child_count < 2:
        return None
    val = attr.named_child(1)
    return val.named_child(0) if val.type == "jsx_expression" else val


def literal(attr):
    val = value(attr)
    if val and val.type == "string":
        return val.text[1:-1]
    return None


def phase(state, arg):
    if not arg:
        return "unknown"
    if "loading" in state.lower() or "pending" in state.lower():
        return {"true": "loading", "false": "settled"}.get(arg.type, "unknown")
    if "error" in state.lower():
        return "cleared" if arg.type in NULLISH else "error"
    if arg.type in NULLISH or (arg.type == "array" and not arg.named_child_count):
        return "empty"
    if arg.type in ("array", "object", "await_expression"):
        return "success_candidate"
    return "update"


class Component:
    def __init__(self, fn, component, skill, aliases, lazy, deadline):
        self.fn = fn
        self.skill = skill
        self.deadline = deadline
        self.aliases = aliases
        self.lazy = lazy
        self.warnings = set()
        self.nodes = []
        self.handlers = {}
        self.calls = []
        self.tags = []
        self.hooks = []
        self.states = {}
        self.writes = []
        self.reads = []
        self.props = ids(field(fn, "parameters") or field(fn, "parameter"))
        self.result = {"name": component, **span(fn), "observations": [], "findings": []}

    def record(self, node, kind, **data):
        self.result["observations"].append({**span(node), "kind": kind, **data})

    def finding(self, node, code, severity, reason, regression, confidence="possible"):
        self.result["findings"].append(
            {
                **span(node),
                "code": code,
                "severity": severity,
                "confidence": confidence,
                "reason": reason,
                "regression": regression,
            }
        )

    def collect(self):
        stack = [field(self.fn, "body")]
        while stack:
            node = stack.pop()
            if monotonic() > self.deadline:
                raise TimeoutError
            if not node:
                continue
            if handler := function_name(node):
                if handler[0].isupper():
                    continue
                self.handlers[handler] = node if handler not in self.handlers else None
            self.nodes.append(node)
            if node.type in TAGS:
                tag = name(field(node, "name"))
                if tag:
                    self.tags.append((node, tag, attributes(node)))
            if node.type == "call_expression":
                called = name(field(node, "function"))
                self.calls.append((node, called))
                hook = self.aliases.get(called, called)
                if hook and re.match(r"use[A-Z]", hook):
                    target = (
                        field(node.parent, "name")
                        if node.parent.type == "variable_declarator"
                        else None
                    )
                    self.hooks.append((node, hook, target))
                    if (
                        hook in ("useState", "useReducer")
                        and target
                        and target.type == "array_pattern"
                    ):
                        pair = [identifier(n) for n in target.named_children]
                        if len(pair) == 2 and all(pair):
                            self.states[pair[1]] = pair[0]
            stack.extend(reversed(node.named_children))

    def review_hooks(self):
        tracked = self.props | set(self.states.values())
        for node, hook, target in self.hooks:
            args = arguments(node)
            if hook not in KNOWN:
                self.warnings.add("opaque_hook")
                self.finding(
                    node,
                    "opaque_hook",
                    "info",
                    "Custom hook behavior is unknown.",
                    "Inspect the hook implementation and test its updates.",
                    "unknown",
                )
            if hook not in EFFECTS | {"useMemo", "useCallback"}:
                self.record(node, "hook", hook=hook, bindings=sorted(ids(target)))
                continue
            callback = args[0] if args else None
            deps = args[1] if len(args) > 1 else None
            explicit = deps and deps.type == "array"
            dependencies = ids(deps) if explicit else set()
            body = field(callback, "body")
            cleanup = bool(
                body
                and (
                    body.type in FUNCTIONS
                    or any(
                        n.type == "return_statement"
                        and n.named_child_count
                        and n.named_child(0).type in FUNCTIONS
                        for n in descend(body)
                    )
                )
            )
            self.record(
                node,
                "hook",
                hook=hook,
                dependencies=sorted(dependencies) if explicit else None,
                cleanup_candidate=cleanup,
            )
            if not body or (deps and not explicit):
                self.warnings.add("opaque_dependencies")
                continue
            used = ids(body)
            missing = sorted((tracked & used) - dependencies - ids(field(callback, "parameters")))
            if explicit and missing:
                self.finding(
                    node,
                    "stale_closure",
                    "medium",
                    "Captured reactive values absent from dependencies: " + ", ".join(missing),
                    "Change the input and check the effect sees the latest value.",
                )
            if hook in EFFECTS:
                for call, setter in self.calls:
                    if (
                        setter in self.states
                        and inside(call, body)
                        and (not deps or self.states[setter] in dependencies)
                    ):
                        self.finding(
                            call,
                            "update_loop",
                            "high",
                            "An effect writes state that can retrigger it.",
                            "Mount and update once, then assert the render count settles.",
                        )
                if not cleanup and used.intersection(
                    {"fetch", "setTimeout", "setInterval", "addEventListener", "subscribe"}
                ):
                    self.finding(
                        node,
                        "cleanup_missing",
                        "medium",
                        "No inline cleanup found for an effect with external work.",
                        "Unmount and check for leftover requests or subscriptions.",
                    )

    def review_ui(self):
        for node, tag, attrs in self.tags:
            if (
                "onClick" in attrs
                and tag in ("div", "span", "li")
                and not (
                    {"role", "tabIndex"} <= attrs.keys()
                    and ("onKeyDown" in attrs or "onKeyUp" in attrs)
                )
            ):
                self.finding(
                    node,
                    "keyboard_access",
                    "high",
                    "Clickable non-native element lacks keyboard support.",
                    "Tab to the action and activate it with Enter and Space.",
                )
            if tag == "img" and "alt" not in attrs:
                self.finding(
                    node,
                    "image_alt",
                    "medium",
                    "Image has no explicit text alternative.",
                    "Check the accessible name or mark the image decorative.",
                )
            if (
                "hidden" in attrs
                and (not value(attrs["hidden"]) or value(attrs["hidden"]).type == "true")
                or ("style" in attrs and HIDDEN.search(attrs["style"].text))
            ):
                self.finding(
                    node,
                    "hidden_content",
                    "medium",
                    "Inline markup may hide content.",
                    "Verify visibility at mobile and desktop widths during submission.",
                )
            if "key" in attrs:
                key = value(attrs["key"])
                if identifier(key) in {"i", "index", "idx"} or any(
                    n.type == "call_expression"
                    and name(field(n, "function")) in ("random", "now", "randomUUID")
                    for n in descend(key)
                ):
                    self.finding(
                        attrs["key"],
                        "unstable_key",
                        "medium",
                        "List identity may change across renders.",
                        "Reorder items and verify a focused input keeps its value.",
                    )
            if "aria-live" in attrs or literal(attrs.get("role")) in (b"alert", b"status"):
                self.record(node, "accessible_feedback", element=tag)
            elif (
                tag in ("div", "span", "p")
                and node.type == "jsx_opening_element"
                and any(
                    n.type == "jsx_expression" and ids(n) & {"error", "loading", "status"}
                    for n in node.parent.named_children
                )
            ):
                self.finding(
                    node,
                    "feedback_announcement",
                    "medium",
                    "Changing feedback lacks a local live region.",
                    "Verify a screen reader announces loading and error updates.",
                )

    def state_flow(self):
        for node, hook, target in self.hooks:
            if self.skill == STATE and (
                hook
                in (
                    "useContext",
                    "useReducer",
                    "useState",
                    "useSyncExternalStore",
                    "useSelector",
                    "useDispatch",
                )
                or hook.endswith("Store")
            ):
                args = arguments(node)
                self.record(
                    node,
                    "state_source",
                    hook=hook,
                    bindings=sorted(ids(target)),
                    source=name(args[0]) if args else None,
                )
        for node, tag, attrs in self.tags:
            if (
                self.skill == STATE
                and tag in ("input", "textarea", "select")
                and ("value" in attrs or "checked" in attrs)
            ):
                self.record(
                    node,
                    "controlled_input",
                    bindings=sorted(ids(attrs.get("value") or attrs.get("checked"))),
                    change_handler="onChange" in attrs,
                )
        for node, called in self.calls:
            if called in self.states and identifier(field(node, "function")):
                args = arguments(node)
                arg = args[0] if args else None
                state = self.states[called]
                self.writes.append((node, state, arg))
                if self.skill == STATE:
                    self.record(
                        node, "transition", state=state, setter=called, phase=phase(state, arg)
                    )
        for node in self.nodes:
            if (
                node.type == "member_expression"
                and (state := identifier(field(node, "object"))) in self.states.values()
            ):
                if field(node, "optional_chain") or any(
                    c.type == "optional_chain" for c in node.children
                ):
                    continue
                parent = node.parent
                while (
                    parent
                    and parent != self.fn
                    and parent.type
                    not in FUNCTIONS
                    | {
                        "jsx_expression",
                        "return_statement",
                        "ternary_expression",
                        "binary_expression",
                    }
                ):
                    parent = parent.parent
                if (
                    parent
                    and parent.type in ("jsx_expression", "return_statement")
                    and not any(h and inside(node, h) for h in self.handlers.values())
                ):
                    self.reads.append((node, state))
        if self.skill == STATE:
            for node in self.nodes:
                if node.type == "await_expression":
                    self.record(node, "await")
            self.result["observations"].sort(key=lambda item: item["byte_start"])
        if self.skill in (RENDER, ERROR):
            for read, state in self.reads:
                if any(s == state and arg and arg.type in NULLISH for _, s, arg in self.writes):
                    self.finding(
                        read,
                        "null_render",
                        "high",
                        f"{state} can be cleared before an unguarded property read.",
                        "Delay the reply. Submit by Enter and click. Check the view stays mounted.",
                    )
                    if self.skill == ERROR:
                        self.finding(
                            read,
                            "boundary_unknown",
                            "medium",
                            "No parent error boundary verified for this render.",
                            "Force a render failure and verify fallback and retry behavior.",
                            "unknown",
                        )
        if self.skill in (STATE, ERROR):
            for handler in self.handlers.values():
                if not handler or not any(n.type == "await_expression" for n in descend(handler)):
                    continue
                if not any(inside(w, handler) for w, _, _ in self.writes):
                    continue
                refs = ids(handler)
                if self.skill == STATE and not refs.intersection(
                    {
                        "AbortController",
                        "signal",
                        "cancelled",
                        "ignore",
                        "requestId",
                        "pending",
                        "loading",
                    }
                ):
                    self.finding(
                        handler,
                        "async_race",
                        "medium",
                        "Async state writes have no recognized ordering guard.",
                        "Resolve in reverse order and verify the newest result wins.",
                    )
                if self.skill == ERROR and not any(
                    n.type == "catch_clause"
                    or (n.type == "property_identifier" and n.text == b"catch")
                    for n in descend(handler)
                ):
                    self.finding(
                        handler,
                        "missing_recovery",
                        "high",
                        "No local rejection handler found for an async update.",
                        "Reject the request and verify an accessible error and retry.",
                    )

    def trace(self, direct_reads=False):
        if direct_reads:
            for node in self.nodes:
                if (
                    node.parent.type == "jsx_expression"
                    and identifier(node) in self.states.values()
                ):
                    self.reads.append((node, identifier(node)))
        for node, tag, attrs in self.tags:
            if monotonic() > self.deadline:
                raise TimeoutError
            for event in ("onSubmit", "onClick", "onKeyDown", "onKeyUp", "onKeyPress"):
                expression = value(attrs.get(event))
                if not expression:
                    continue
                handler = self.handlers.get(identifier(expression)) or expression
                if event == "onSubmit" and tag == "form":
                    controls = [
                        (t, a)
                        for element, t, a in self.tags
                        if inside(element, node.parent) and "disabled" not in a
                    ]
                    triggers = []
                    if any(
                        t == "input"
                        and literal(a.get("type"))
                        in (None, b"text", b"search", b"email", b"password")
                        for t, a in controls
                    ):
                        triggers.append("Enter")
                    if any(
                        (t == "button" and literal(a.get("type")) in (None, b"submit"))
                        or (t == "input" and literal(a.get("type")) == b"submit")
                        for t, a in controls
                    ):
                        triggers.append("click")
                    if not triggers:
                        triggers.append("submit")
                elif event.startswith("onKey"):
                    if not any(
                        n.type == "string" and n.text[1:-1] == b"Enter" for n in descend(handler)
                    ):
                        continue
                    triggers = ["Enter"]
                else:
                    triggers = [event[2:].lower()]
                queue = [(handler, [])]
                seen = set()
                while queue and len(seen) < 16:
                    fn, chain = queue.pop()
                    if fn.id in seen:
                        continue
                    seen.add(fn.id)
                    chain = [*chain, span(fn)]
                    for call, called in self.calls:
                        if (
                            inside(call, fn)
                            and identifier(field(call, "function"))
                            and self.handlers.get(called)
                        ):
                            queue.append((self.handlers[called], chain))
                    for write, state, arg in self.writes:
                        if monotonic() > self.deadline:
                            raise TimeoutError
                        if not inside(write, fn):
                            continue
                        for read, target in self.reads:
                            if state != target:
                                continue
                            for trigger in triggers:
                                self.record(
                                    attrs[event],
                                    "render_path",
                                    trigger=trigger,
                                    event=event,
                                    handlers=chain,
                                    state=state,
                                    write=span(write),
                                    render=span(read),
                                    phase=phase(state, arg),
                                    confidence="possible",
                                )
                                if len(self.result["observations"]) >= 128:
                                    self.warnings.add("trace_limit")
                                    return

    def run(self, direct_reads=False):
        self.collect()
        if max(len(self.calls), len(self.handlers), len(self.tags)) > 512:
            self.warnings.add("component_complexity")
            return None
        if not self.tags and not self.hooks:
            return None
        if self.skill == COMPONENT:
            self.result["props"] = sorted(self.props)
            for node, tag, attrs in self.tags:
                if tag[0].isupper():
                    self.record(
                        node,
                        "child",
                        component=tag,
                        props=sorted(k for k in attrs if k),
                        lazy=tag in self.lazy,
                    )
                    if tag in self.lazy:
                        self.warnings.add("lazy_component")
                        self.finding(
                            node,
                            "lazy_component",
                            "info",
                            "Lazy component resolution is deferred.",
                            "Delay the import and verify loading and rejection fallbacks.",
                            "unknown",
                        )
        elif self.skill == HOOKS:
            self.review_hooks()
        elif self.skill == UI:
            self.review_ui()
        else:
            self.state_flow()
            if self.skill == RENDER:
                self.trace(direct_reads)
        if monotonic() > self.deadline:
            raise TimeoutError
        return self.result


def inspect(parsed, skill, deadline, *, direct_reads=False):
    aliases = {
        b["alias"]: b["name"]
        for edge in parsed["links"]
        if edge["specifier"] == "react"
        for b in edge["bindings"]
        if b["alias"]
    }
    lazy = set()
    functions = []
    for node in descend(parsed["tree"]):
        if node.type == "variable_declarator":
            val = field(node, "value")
            if val and val.type == "call_expression" and name(field(val, "function")) == "lazy":
                lazy.add(identifier(field(node, "name")))
        if (component := function_name(node)) and (
            component[0].isupper() or re.match(r"use[A-Z]", component)
        ):
            functions.append((node, component))
    results = []
    warnings = set()
    for fn, component in functions[:64]:
        review = Component(fn, component, skill, aliases, lazy, deadline)
        if result := review.run(direct_reads):
            results.append(result)
        warnings.update(review.warnings)
    if len(functions) > 64:
        warnings.add("component_limit")
    return results, warnings

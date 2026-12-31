"""Join static browser and server evidence within one authorized Git snapshot."""

import re
from collections import defaultdict
from time import monotonic

from ..git.javascript import identifier, span
from ..git.js_ast import FUNCTIONS, arguments, children, descend, field, name
from . import node_analysis as node
from . import react_analysis as react

PATH = r"/[a-zA-Z0-9_./:~-]*"
KEY = r"[a-zA-Z_$][a-zA-Z0-9_$-]{0,63}"
METHODS = {"GET", "PUT", "PATCH", "POST", "DELETE", "HEAD", "OPTIONS"}
TYPES = {
    "string": "string",
    "template_string": "string",
    "number": "number",
    "true": "boolean",
    "false": "boolean",
    "array": "array",
    "null": "null",
    "object": "object",
}


def properties(obj):
    if not obj or obj.type != "object":
        return {}
    result = {}
    for item in children(obj):
        key = field(item, "key")
        label = identifier(key) or node.literal(key, KEY)
        if item.type == "shorthand_property_identifier":
            label = identifier(item)
        if label:
            result[label] = field(item, "value") or item
    return result


def shape(obj, depth=0):
    """Retain bounded field names and types, never values."""
    if not obj:
        return "unknown"
    if obj.type == "object" and depth < 3:
        if obj.named_child_count > 24 or any(c.type == "spread_element" for c in children(obj)):
            return "unknown"
        return {key: shape(value, depth + 1) for key, value in properties(obj).items()}
    return TYPES.get(obj.type, "unknown")


def route_path(arg):
    if (
        not arg
        or arg.type not in {"string", "template_string"}
        or arg.end_byte - arg.start_byte > 256
    ):
        return "dynamic", None
    value = arg.text.decode()[1:-1]
    if re.match(r"^(?:[a-zA-Z]+:|//)", value):
        return "external", None
    value = re.split(r"[?#]", value, 1)[0]
    if arg.type == "template_string":
        value = re.sub(r"\$\{[^{}]+\}", ":param", value)
    if not re.fullmatch(PATH, value) or ".." in value.split("/"):
        return "dynamic", None
    return "local", value.rstrip("/") or "/"


def matches(url, route):
    left = url.strip("/").split("/")
    right = route.strip("/").split("/")
    return len(left) == len(right) and all(
        a == b or a.startswith(":") or b.startswith(":") for a, b in zip(left, right)
    )


def response(call, receiver):
    _, method = node.operation(call)
    if method not in node.SEND:
        return None
    args = arguments(call)
    payload = args[0] if args else None
    status = 302 if method == "redirect" else 200
    mime = "application/json" if method == "json" else None
    parent = field(field(call, "function"), "object")
    for _ in range(5):
        if not parent or parent.type != "call_expression":
            break
        _, op = node.operation(parent)
        values = arguments(parent)
        if op == "status":
            status = number(values[0] if values else None)
        if op == "type" and values:
            mime = node.literal(values[0], r"application/json|text/html|text/plain|html|json")
        parent = field(field(parent, "function"), "object")
    if not receiver or identifier(parent) != receiver:
        return None
    if method == "sendStatus":
        status = number(payload)
    if method == "redirect" and len(args) > 1:
        status = number(payload)
        payload = args[1]
    if method == "send" and not mime and payload:
        mime = {
            "string": "text/html",
            "object": "application/json",
            "array": "application/json",
        }.get(payload.type)
    mime = {"html": "text/html", "json": "application/json"}.get(mime, mime)
    result = {**span(call), "status": status, "content_type": mime, "shape": shape(payload)}
    if method == "redirect":
        boundary, url = route_path(payload)
        result["redirect"] = {"boundary": boundary, "path": url}
    return result


def number(value):
    if (
        value
        and value.type == "number"
        and value.end_byte - value.start_byte == 3
        and value.text.isdigit()
    ):
        return int(value.text)
    return None


def backend_graph(trees, metadata, target, limits, deadline):
    server = node.Server(trees, metadata, target, node.CONTRACT, limits, deadline)
    try:
        server.run()
        scopes = {
            (path, fn.start_byte): (fn, calls)
            for (path, fn), calls in server.scopes.items()
            if fn.type in FUNCTIONS
        }
        for route in server.routes:
            route["responses"] = []
            route["body_keys"] = []
            for index, handler in enumerate(route["handlers"]):
                ref = handler.get("definition")
                if not ref:
                    continue
                path = ref["path"]
                fn, calls = scopes.get((path, ref["byte_start"]), (None, []))
                if not fn:
                    continue
                params = node.parameters(fn)
                req, res = (params[int(len(params) == 4) :] + [None, None])[:2]
                server.check(1 + fn.descendant_count // 64)
                for call in calls:
                    server.check()
                    if item := response(call, res):
                        route["responses"].append({"path": path, "handler": index, **item})
                for expr in descend(field(fn, "body")):
                    if (
                        expr.type == "member_expression"
                        and req
                        and identifier(field(expr, "object")) == req
                        and name(expr) == "body"
                        and expr.parent.type == "member_expression"
                    ):
                        server.check()
                        route["body_keys"].append(
                            {"path": path, **span(expr.parent), "key": name(expr.parent)}
                        )
    except node.ReportLimit:
        pass
    return server.routes


def owner(expr):
    while expr.parent and expr.type not in FUNCTIONS:
        expr = expr.parent
    return expr


def unwrap(expr):
    while expr and expr.type in {
        "await_expression",
        "parenthesized_expression",
        "as_expression",
        "non_null_expression",
    }:
        expr = expr.named_child(0) if expr.named_child_count else None
    return expr


def origin(expr, variables, depth=0):
    """Follow local immutable-style bindings back to one browser call."""
    expr = unwrap(expr)
    if not expr or depth >= 12:
        return None
    if expr.type == "identifier":
        return origin(variables.get(identifier(expr)), variables, depth + 1)
    if expr.type == "member_expression":
        result = origin(field(expr, "object"), variables, depth + 1)
        if result and name(expr):
            result["keys"].append(name(expr))
        return result
    if expr.type == "call_expression":
        obj, method = node.operation(expr)
        if method in {"json", "text"}:
            result = origin(field(field(expr, "function"), "object"), variables, depth + 1)
            if result:
                result.update(decode=span(expr), format=method)
            return result
        return {"request": expr.start_byte, "keys": []}
    return None


def proxy_rules(path, tree):
    if not re.search(r"(^|/)vite\.config\.[cm]?[jt]s$", path):
        return []
    rules = []
    for pair in descend(tree):
        if pair.type != "pair" or name(field(pair, "key")) != "proxy":
            continue
        for prefix, config in properties_with_paths(field(pair, "value")):
            options = properties(config)
            dest = options.get("target") or config
            local = dest.type == "string" and re.fullmatch(
                rb"https?://(?:localhost|127\.0\.0\.1)(?::\d+)?/?", dest.text[1:-1]
            )
            rewrite = options.get("rewrite")
            strip = False
            if rewrite:
                # Only recognize a literal anchored prefix removal.
                pattern = (
                    rb"""\w+\s*=>\s*\w+\.replace\(\s*/\^"""
                    + re.escape(prefix.replace("/", "\\/").encode())
                    + rb"""/\s*,\s*['"]['"]\s*\)"""
                )
                strip = bool(re.fullmatch(pattern, rewrite.text))
            rules.append(
                {
                    "path": path,
                    **span(config),
                    "prefix": prefix,
                    "strip": strip,
                    "boundary": "external"
                    if not local
                    else "dynamic"
                    if rewrite and not strip
                    else "local",
                }
            )
    return rules


def properties_with_paths(obj):
    for pair in children(obj):
        key = node.literal(field(pair, "key"), PATH)
        if key and field(pair, "value"):
            yield key, field(pair, "value")


def request(call, clients, rules):
    obj, method = node.operation(call)
    args = arguments(call)
    if not args:
        return None
    options = properties(args[1] if len(args) > 1 else None)
    axios = obj in clients and method and method.upper() in METHODS
    if method == "fetch" and not obj:
        verb = node.literal(options.get("method"), r"[A-Za-z]+")
        if len(args) == 1 or (
            args[1].type == "object"
            and "method" not in options
            and all(c.type == "pair" for c in children(args[1]))
        ):
            verb = "GET"
        payload = options.get("body")
        if (
            payload
            and payload.type == "call_expression"
            and node.operation(payload) == ("JSON", "stringify")
        ):
            payload = next(iter(arguments(payload)), None)
    elif axios:
        verb = method.upper()
        payload = args[1] if verb in {"POST", "PATCH", "PUT"} and len(args) > 1 else None
        if payload:
            options = properties(args[2] if len(args) > 2 else None)
    else:
        return None
    boundary, url = route_path(args[0])
    mime = None
    for label, value in properties(options.get("headers")).items():
        if label.lower() == "content-type":
            mime = node.literal(
                value,
                r"application/json|text/plain|application/x-www-form-urlencoded|multipart/form-data",
            )
    if not mime and axios and payload and payload.type == "object":
        mime = "application/json"
    row = {
        **span(call),
        "transport": "axios" if axios else "fetch",
        "method": verb.upper() if verb and verb.upper() in METHODS else None,
        "payload": shape(payload),
        "content_type": mime,
        "cancellation": "signal" in options or "cancelToken" in options,
        "retry": "retry" in options or node.repeated(call),
    }
    if axios and ("baseURL" in options or obj != "axios"):
        if "baseURL" in options:
            base_node = options["baseURL"]
            kind, base_url = route_path(base_node)
            base = {**span(base_node), "boundary": kind, "url": base_url}
        else:
            base = clients[obj]
        row["base"] = base
        if boundary == "local" and base["boundary"] != "local":
            boundary, url = base["boundary"], None
        elif url:
            url = base["url"].rstrip("/") + url
    if url:
        proxies = [r for r in rules if url == r["prefix"] or url.startswith(r["prefix"] + "/")]
        if len(proxies) == 1:
            proxy = proxies[0]
            row["proxy"] = proxy
            boundary = proxy["boundary"]
            if proxy["strip"]:
                url = url[len(proxy["prefix"]) :] or "/"
        elif proxies:
            boundary = "dynamic"
        if boundary == "local" and (url == "/api/ai-agent" or url.startswith("/api/ai-agent/")):
            boundary = "flask"
    row.update(boundary=boundary, url=url)
    return row


def redirect_candidates(routes, selected, limits, deadline):
    """Keep local redirects navigable. Never follow a network location."""
    pending = list(selected)
    visited = set()
    budget = 128
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        route = selected[key]
        for response_item in route.get("responses", []):
            redirect = response_item.get("redirect")
            if not redirect:
                continue
            url = redirect["path"]
            if not url or url == "/api/ai-agent" or url.startswith("/api/ai-agent/"):
                if url:
                    redirect["boundary"] = "flask"
                limits.add("redirect_boundary")
                continue
            method = route["method"]
            status = response_item["status"]
            if status == 303 and method != "HEAD" or status in {301, 302} and method == "POST":
                method = "GET"
            redirect.update(method=method, candidates=[])
            for index, candidate in enumerate(routes):
                if monotonic() > deadline:
                    raise TimeoutError
                if candidate["method"] in {"ALL", method} and matches(url, candidate["route"]):
                    if not budget:
                        limits.add("redirect_limit")
                        return
                    budget -= 1
                    next_key = str(index)
                    redirect["candidates"].append(next_key)
                    selected[next_key] = candidate
                    pending.append(next_key)
            if len(redirect["candidates"]) != 1:
                limits.add("unresolved_redirect")


def compare(request, route, expected):
    issues = set()
    payload = request["payload"]
    if isinstance(payload, dict) and any(
        k["key"] and k["key"] not in payload for k in route.get("body_keys", [])
    ):
        issues.add("payload_field_missing")
    for item in route.get("responses", []):
        status = item["status"]
        if status in {401, 403}:
            issues.add("authentication_or_permission_failure")
        if "redirect" in item:
            issues.add("redirect_boundary")
            continue
        if expected.get("format") == "json" and item["content_type"] in {"text/html", "text/plain"}:
            issues.add("expected_json")
        if status and status >= 400:
            continue
        if status == 204 and expected.get("format") == "json":
            issues.add("empty_json_response")
        value = item["shape"]
        for key in expected["keys"]:
            if not isinstance(value, dict):
                break
            if key not in value:
                issues.add("response_field_missing")
                break
            value = value[key]
    return sorted(issues)


def render_links(path, parsed, variables, calls, limits, deadline):
    components, warnings = react.inspect(parsed, react.RENDER, deadline, direct_reads=True)
    limits.update(warnings)
    for component in components:
        for event in component["observations"]:
            if event["kind"] != "render_path":
                continue
            write = calls.get(event["write"]["byte_start"])
            if not write:
                continue
            arg = next(iter(arguments(write)), None)
            result = origin(arg, variables[owner(write)])
            if result:
                yield (
                    result.pop("request"),
                    {"component": component["name"], "path": path, **event, "consumer": result},
                )


def client(path, tree, imports, rules, limits, deadline):
    clients = {"axios": None}
    calls = {}
    variables = defaultdict(dict)
    for expr in descend(tree):
        if monotonic() > deadline:
            raise TimeoutError
        if expr.type == "variable_declarator":
            label = identifier(field(expr, "name"))
            value = field(expr, "value")
            if not label or not value:
                continue
            scope = variables[owner(expr)]
            scope[label] = value if label not in scope else None
            if value.type == "call_expression" and node.operation(value) == ("axios", "create"):
                config = properties(next(iter(arguments(value)), None))
                boundary, url = route_path(config.get("baseURL"))
                clients[label] = {**span(value), "boundary": boundary, "url": url}
        elif expr.type == "call_expression":
            calls[expr.start_byte] = expr
    requests = {}
    for start, call in calls.items():
        if monotonic() > deadline:
            raise TimeoutError
        if len(requests) >= 128:
            limits.add("contract_limit")
            break
        if row := request(call, clients, rules):
            requests[start] = {"path": path, **row, "renders": []}
    if requests:
        parsed = {"tree": tree, "links": imports}
        for start, link in render_links(path, parsed, variables, calls, limits, deadline):
            if start not in requests:
                continue
            row = requests[start]
            consumer = link["consumer"]
            if row["transport"] == "axios" and consumer["keys"][:1] == ["data"]:
                consumer["keys"].pop(0)
                consumer["format"] = "json"
            if len(row["renders"]) >= 32:
                limits.add("render_limit")
                continue
            row["renders"].append(link)
    return requests.values()


def sockets(trees, limits, deadline):
    events = []
    for path, tree in trees.items():
        for call in descend(tree):
            if monotonic() > deadline:
                raise TimeoutError
            if call.type != "call_expression":
                continue
            obj, method = node.operation(call)
            if obj not in {"io", "socket", "ws", "wss"} or method not in {"on", "once", "emit"}:
                continue
            args = arguments(call)
            event = node.literal(args[0], r"[\w:.-]{1,80}") if args else None
            if not event:
                limits.add("dynamic_socket_event")
                continue
            events.append({"path": path, **span(call), "method": method, "event": event})
            if len(events) >= 128:
                limits.add("socket_limit")
                break
        if len(events) >= 128:
            break
    for i, event in enumerate(events):
        event["id"] = i
        event["candidates"] = [
            j
            for j, other in enumerate(events)
            if other["event"] == event["event"]
            and (other["method"] == "emit") != (event["method"] == "emit")
        ]
    return events


def analyze(trees, imports, metadata, target, limits, deadline, backend, *, include_routes=False):
    rules = [rule for path, tree in trees.items() for rule in proxy_rules(path, tree)]
    routes = backend_graph(trees, metadata, target, limits, deadline) if backend else []
    if not backend:
        limits.add("backend_grant_missing")
    traces = []
    paths = set()
    selected = {}
    remaining = 512
    for path, tree in trees.items():
        if len(traces) >= 128 or remaining <= 0:
            limits.add("contract_limit")
            break
        for row in client(path, tree, imports[path], rules, limits, deadline):
            if monotonic() > deadline:
                raise TimeoutError
            if len(traces) >= 128 or remaining <= 0:
                limits.add("contract_limit")
                break
            paths.add(path)
            row["id"] = len(traces)
            row["candidates"] = []
            if row["boundary"] != "local":
                limits.add(row["boundary"] + "_boundary")
            elif not row["method"]:
                limits.add("dynamic_method")
            elif backend:
                for i, route in enumerate(routes):
                    if route["method"] not in {row["method"], "ALL"} or not matches(
                        row["url"], route["route"]
                    ):
                        continue
                    if remaining <= 0:
                        limits.add("contract_limit")
                        break
                    selected[str(i)] = route
                    remaining -= 1
                    if not route.get("responses"):
                        limits.add("unresolved_response")
                    row["candidates"].append(str(i))
                if not row["candidates"]:
                    limits.add("unmatched_request")
                elif len(row["candidates"]) > 1:
                    limits.add("ambiguous_route")
            if not row["renders"]:
                limits.add("unresolved_render")
            for render in row["renders"] or [None]:
                consumer = render["consumer"] if render else {"keys": []}
                findings = {}
                for key in row["candidates"]:
                    if monotonic() > deadline:
                        raise TimeoutError
                    if remaining <= 0:
                        limits.add("contract_limit")
                        break
                    remaining -= 1
                    findings[key] = compare(row, selected[key], consumer)
                (render or row)["findings"] = findings
            traces.append(row)
    redirect_candidates(routes, selected, limits, deadline)
    events = sockets(trees, limits, deadline) if backend else []
    if not traces and not events:
        limits.add("no_client_calls")
    return {
        "mode": "static",
        "confidence": "candidate",
        "runtime_observed": False,
        "client_paths": sorted(paths),
        "traces": traces,
        "routes": selected,
        **({"mounted_routes": routes} if include_routes and backend else {}),
        "socket_events": events,
    }

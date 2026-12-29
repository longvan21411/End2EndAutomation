"""Bounded, static server evidence. No module loading, SQL evaluation or runtime probes."""

import re
from collections import defaultdict
from time import monotonic

from ..git.javascript import identifier, link, span
from ..git.js_ast import FUNCTIONS, arguments, children, descend, field, function_name, name
from .system.react_express import CONTRACT
from .web_profile import RANGE, mapping

RUNTIME = "node_runtime_analysis"
ASYNC = "node_async_analysis"
MEMORY = "node_memory_analysis"
ROUTES = "express_route_analysis"
MIDDLEWARE = "express_middleware_review"
DATABASE = "database_query_review"
METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "all", "use"}
SEND = {"send", "json", "end", "redirect", "sendStatus", "download", "sendFile"}
LOOPS = {"for_statement", "for_in_statement", "while_statement", "do_statement"}
QUERY = {
    "query",
    "execute",
    "find",
    "findOne",
    "findMany",
    "findUnique",
    "findById",
    "findAll",
    "update",
    "insert",
    "save",
    "deleteMany",
    "create",
    "select",
    "upsert",
}
TRANSACTION = {
    "begin",
    "beginTransaction",
    "commit",
    "rollback",
    "transaction",
    "$transaction",
    "release",
}
BLOCKING = {
    "readFileSync",
    "writeFileSync",
    "readdirSync",
    "statSync",
    "execSync",
    "execFileSync",
    "spawnSync",
    "pbkdf2Sync",
    "scryptSync",
    "appendFileSync",
}
STREAM = {
    "pipe",
    "pipeline",
    "createReadStream",
    "createWriteStream",
    "destroy",
    "close",
    "unpipe",
    "resume",
    "pause",
}
LISTEN = {"on", "addListener", "addEventListener", "once"}
REMOVE = {"off", "removeListener", "removeEventListener", "removeAllListeners"}
CHECKS = {
    RUNTIME: "Compare the deployed Node version and profile event-loop delay under load.",
    ASYNC: "Inject rejected promises and stream errors and verify one error per failure.",
    MEMORY: "Repeat requests and disconnects and compare listeners, timers and heap.",
    ROUTES: "Exercise success and failure branches and verify exactly one response per request.",
    MIDDLEWARE: "Test malformed and unauthorized requests and verify handler order.",
    DATABASE: "Count queries and test rollback and cache freshness after failed writes.",
}


def literal(node, pattern):
    if node and node.type == "string" and node.end_byte - node.start_byte <= 202:
        value = node.text.decode()[1:-1]
        if re.fullmatch(pattern, value):
            return value
    return None


def versions(data):
    def safe(value):
        return value if isinstance(value, str) and RANGE.fullmatch(value) else None

    express = safe(mapping(data.get("dependencies")).get("express"))
    match = re.fullmatch(r"[~^v]?([45])(?:\.(?:\d+|x|\*)){0,2}", express or "")
    return {
        "node": safe(mapping(data.get("engines")).get("node")),
        "express": express,
        "express_major": int(match[1]) if match else None,
    }


def operation(call):
    fn = field(call, "function")
    return name(field(fn, "object")), name(fn)


def ancestors(node):
    current = node.parent
    while current and current.type not in FUNCTIONS:
        yield current
        current = current.parent


def repeated(node):
    current = node.parent
    for _ in range(64):
        if not current:
            return False
        if current.type in LOOPS or (
            current.type == "call_expression"
            and operation(current)[1] in {"map", "forEach", "flatMap"}
        ):
            return True
        current = current.parent
    return False


def control(label):
    key = (label or "").lower()
    if re.search("auth|permission|requireuser|requirelogin|verifytoken|guard", key):
        return "authorization_candidate"
    if re.search("validat|schema|sanitize|parsebody", key):
        return "validation_candidate"
    return "handler"


def parameters(fn):
    params = children(field(fn, "parameters")) or [field(fn, "parameter")]
    return [identifier(field(p, "pattern") or p) for p in params if p]


def response_paths(fn, response, emit, warn, limits):
    """Propagate possible send counts through sequential statements and if/else branches."""
    body = field(fn, "body")

    def walk(node, states, depth):
        if not node or not states:
            return states
        if depth > 48:
            limits.add("control_depth")
            return states
        if node.type in {"statement_block", "else_clause"}:
            for part in children(node):
                states = walk(part, states, depth + 1)
            return states
        if node.type == "if_statement":
            return walk(field(node, "consequence"), states, depth + 1) | walk(
                field(node, "alternative"), states, depth + 1
            )
        if node.type in LOOPS | {"try_statement", "switch_statement"}:
            limits.add("complex_response_flow")
            return states
        if node.type in {"expression_statement", "return_statement", "throw_statement"}:
            expr = node.named_child(0) if node.named_child_count else None
        elif node == body:
            expr = node
        else:
            return states
        if expr and expr.type == "await_expression":
            expr = expr.named_child(0)
        if expr and expr.type == "call_expression":
            receiver, method = operation(expr)
            obj = field(field(expr, "function"), "object")
            if obj and obj.type == "call_expression":
                receiver = operation(obj)[0]
            if method in SEND and receiver == response:
                emit("response", expr, method=method)
                if 1 in states:
                    warn("possible_duplicate_send", expr)
                states = {1}
            elif method == "next":
                emit("next_error" if arguments(expr) else "next", expr)
                states = {1}
        if node.type in {"return_statement", "throw_statement"}:
            emit("return" if node.type == "return_statement" else "throw", node)
            if node.type == "return_statement" and 0 in states and not expr:
                warn("return_without_response", node)
            return set()
        return states

    walk(body, {0}, 0)


class ReportLimit(Exception):
    """Stop expanding repeated mounts or call chains."""


class Server:
    def __init__(self, trees, metadata, target, skill, limits, deadline):
        self.trees = trees
        self.versions = {p: versions(data) for p, data in metadata.items()}
        self.target = target
        self.skill = skill
        self.limits = limits
        self.deadline = deadline
        self.bindings = {}
        self.functions = {}
        self.routers = {}
        self.calls = defaultdict(list)
        self.scopes = defaultdict(list)
        self.routes = []
        self.observations = []
        self.findings = []
        self.remaining = 5000

    def check(self, cost=1):
        if monotonic() > self.deadline:
            raise TimeoutError
        self.remaining -= cost
        if self.remaining < 0:
            self.limits.add("server_limit")
            raise ReportLimit

    def record(self, path, node, kind, *, finding=False, **data):
        self.check()
        rows = self.findings if finding else self.observations
        rows.append({"path": path, **span(node), "kind": kind, **data})

    def resolve(self, key):
        for _ in range(8):
            if key not in self.bindings:
                return key
            key = self.bindings[key]
        self.limits.add("binding_depth")
        return None, None

    def index(self, path, root):
        stack = [(root, root, 0)]
        while stack:
            node, scope, depth = stack.pop()
            if depth > 100:
                self.limits.add("syntax_depth")
                continue
            if monotonic() > self.deadline:
                raise TimeoutError
            kind = node.type
            if kind in FUNCTIONS:
                scope = node
                label = function_name(node)
                if label:
                    key = path, label
                    if key in self.functions:
                        self.limits.add("ambiguous_function")
                        self.functions[key] = None
                    else:
                        self.functions[key] = node
            if kind == "import_statement":
                edge = link(node)
                if edge and not edge["type_only"]:
                    for item in edge["bindings"]:
                        if not item["type_only"]:
                            self.bindings[path, item["alias"] or item["name"]] = (
                                self.target(path, edge["specifier"]),
                                item["name"],
                            )
            elif kind == "export_statement" and node.children[1].type == "default":
                self.bindings[path, "default"] = (
                    path,
                    name(node.named_child(0)) or name(field(node.named_child(0), "name")),
                )
            elif kind == "assignment_expression":
                left = field(node, "left")
                if (
                    left
                    and left.end_byte - left.start_byte == 14
                    and left.text == b"module.exports"
                ):
                    self.bindings[path, "default"] = (path, name(field(node, "right")))
            elif kind == "variable_declarator":
                label = identifier(field(node, "name"))
                value = field(node, "value")
                if label and value and value.type == "call_expression":
                    _, factory = operation(value)
                    if factory in {"Router", "express", "createServer"}:
                        self.routers[path, label] = factory
                    elif factory == "require":
                        edge = link(value)
                        if edge:
                            self.bindings[path, label] = (
                                self.target(path, edge["specifier"]),
                                "default",
                            )
            elif kind == "call_expression":
                self.check()
                receiver, method = operation(node)
                if receiver and method in METHODS:
                    self.calls[path, receiver].append(node)
                self.scopes[path, scope].append(node)
            stack.extend((child, scope, depth + 1) for child in reversed(node.named_children))

    def inspect_scope(self, path, scope, calls):
        skill = self.skill
        context = function_name(scope) or ("module" if scope.type == "program" else "callback")

        def emit(kind, node, **data):
            self.record(path, node, kind, scope=context, **data)

        def warn(kind, node):
            self.record(path, node, kind, scope=context, finding=True)

        if skill in {MIDDLEWARE, CONTRACT}:
            return
        events = set()
        methods = set()
        for call in calls:
            obj, method = operation(call)
            methods.add(method)
            if method in REMOVE | LISTEN:
                args = arguments(call)
                event = literal(args[0], r"[\w:.-]+") if args else None
                events.add((obj, method, event))
        for call in calls:
            self.check()
            obj, method = operation(call)
            args = arguments(call)
            event = literal(args[0], r"[\w:.-]+") if args else None
            if skill == RUNTIME:
                if method in {
                    "listen",
                    "createServer",
                    "setImmediate",
                    "nextTick",
                    "queueMicrotask",
                }:
                    emit(
                        "entry" if method in {"listen", "createServer"} else "schedule",
                        call,
                        method=method,
                    )
                if method in BLOCKING:
                    emit("synchronous", call, method=method)
                    warn("possible_event_loop_block", call)
                if method == "fetch" and not obj:
                    emit("global_fetch", call, baseline_node=18)
                    engine = self.versions[path]["node"] or ""
                    if re.fullmatch(r"[~^v]?(?:1[0-7]|\d)(?:\.(?:\d+|x)){0,2}", engine):
                        warn("check_fetch_support", call)
            if skill in {ASYNC, MEMORY}:
                if method in STREAM:
                    emit("stream", call, method=method, receiver=obj)
                if method in LISTEN | REMOVE:
                    emit("listener", call, method=method, event=event, receiver=obj)
            if skill == ASYNC:
                if (
                    method
                    in {"then", "catch", "finally", "all", "allSettled", "race", "reject", "next"}
                    or call.parent.type == "await_expression"
                ):
                    emit(
                        "promise" if method != "next" else "forward",
                        call,
                        method=method,
                        awaited=call.parent.type == "await_expression",
                    )
                if (
                    method in {"then", "all", "race", "reject"}
                    and call.parent.type == "expression_statement"
                    and not (method == "then" and len(args) > 1)
                ):
                    warn("unobserved_rejection", call)
                if method == "pipe" and not any((obj, m, "error") in events for m in LISTEN):
                    warn("check_stream_error", call)
                if (
                    method == "forEach"
                    and args
                    and args[0].children
                    and args[0].children[0].type == "async"
                ):
                    warn("async_for_each", call)
            if skill == MEMORY:
                if method in {
                    "setInterval",
                    "clearInterval",
                    "clearTimeout",
                    "setTimeout",
                    "push",
                    "add",
                }:
                    emit("lifetime", call, method=method, receiver=obj)
                if method == "setInterval" and "clearInterval" not in methods:
                    warn("interval_cleanup_unseen", call)
                if (
                    method in LISTEN - {"once"}
                    and (scope.type != "program" or repeated(call))
                    and not any(
                        (obj, m, event) in events or (obj, "removeAllListeners", None) in events
                        for m in REMOVE
                    )
                ):
                    warn("possible_listener_accumulation", call)
                if (
                    method in {"push", "add"}
                    and repeated(call)
                    and not methods.intersection({"clear", "delete", "shift", "pop", "splice"})
                ):
                    warn("check_collection_growth", call)
            if skill == DATABASE:
                if (
                    obj
                    and re.search("cache|redis", obj, re.I)
                    and method in {"get", "set", "delete", "del", "invalidate", "clear", "expire"}
                ):
                    emit("cache", call, method=method, receiver=obj)
                elif method in TRANSACTION:
                    emit("transaction", call, method=method, receiver=obj)
                    if method in {"begin", "beginTransaction"} and "rollback" not in methods:
                        warn("rollback_unseen", call)
                elif method in QUERY and obj:
                    emit("query_candidate", call, method=method, receiver=obj)
                    if repeated(call):
                        warn("possible_query_fanout", call)
            if (
                skill == ROUTES
                and method in {"on", "once", "emit"}
                and obj in {"io", "socket", "ws", "wss", "client"}
            ):
                emit("socket_event", call, event=event, method=method, receiver=obj)

    def handler(self, path, arg, version):
        self.check()
        label = name(arg)
        owner, local = self.resolve((path, label))
        fn = self.functions.get((owner, local))
        if arg.type in FUNCTIONS:
            owner, fn = path, arg
        elif arg.type == "call_expression":
            label = name(field(arg, "function"))
            fn = None
        row = {"name": label, "kind": control(label), "at": {"path": path, **span(arg)}}
        if not fn:
            self.limits.add("unresolved_handler")
            return row
        params = parameters(fn)
        error = len(params) == 4
        if error:
            row["kind"] = "error_handler"
        row["definition"] = {"path": owner, **span(fn)}
        row["async"] = fn.children[0].type == "async"
        calls = self.scopes[owner, fn]
        self.check(1 + fn.descendant_count // 64)
        if self.skill in {ASYNC, MIDDLEWARE} and row["async"]:
            forwarded = any(
                operation(call)[1] == "next"
                and arguments(call)
                and any(a.type == "catch_clause" for a in ancestors(call))
                for call in calls
            )
            row["rejection"] = (
                "catch_next_candidate"
                if forwarded
                else {4: "manual", 5: "automatic"}.get(version, "unknown")
            )
            if row["rejection"] == "manual":
                self.record(owner, fn, "check_async_forwarding", finding=True)
        if self.skill == ROUTES:

            def emit(kind, node, **data):
                self.record(owner, node, kind, **data)

            def warn(kind, node):
                self.record(owner, node, kind, finding=True)

            request, response = (params[int(error) :] + [None, None])[:2]
            if response:
                response_paths(fn, response, emit, warn, self.limits)
            if request:
                for node in descend(field(fn, "body")):
                    if (
                        node.type == "member_expression"
                        and identifier(field(node, "object")) == request
                        and name(node) in {"params", "query", "body", "headers", "files"}
                    ):
                        emit(
                            "input",
                            node,
                            source=name(node),
                            key=name(node.parent)
                            if node.parent.type == "member_expression"
                            else None,
                        )
        if self.skill == DATABASE:
            row["data_flow"] = self.flow(owner, fn, set())
        return row

    def flow(self, path, fn, seen):
        key = path, fn
        if key in seen or len(seen) >= 16:
            self.limits.add("data_depth")
            return []
        seen.add(key)
        rows = []
        for call in self.scopes[key]:
            self.check()
            obj, method = operation(call)
            if method in QUERY | TRANSACTION or obj and re.search("cache|redis", obj, re.I):
                rows.append({"path": path, **span(call), "method": method})
            elif not obj and method:
                owner, local = self.resolve((path, method))
                target = self.functions.get((owner, local))
                if target:
                    rows.extend(self.flow(owner, target, seen))
            for arg in arguments(call):
                if arg.type in FUNCTIONS:
                    rows.extend(self.flow(path, arg, seen))
        return rows

    def mount(self, key, prefix, prior, visited, version, mounts=()):
        self.check()
        if key in visited or len(visited) >= 8:
            self.limits.add("mount_depth")
            return
        path, _ = key
        local_version = self.versions[path]["express_major"]
        if local_version and version and local_version != version:
            self.limits.add("conflicting_express_versions")
            version = None
        chain = list(prior)
        for call in self.calls[key]:
            self.check()
            method = operation(call)[1]
            args = arguments(call)
            if not args:
                continue
            suffix = literal(args[0], r"/[A-Za-z0-9_/:.*-]*")
            if suffix:
                args = args[1:]
            elif (
                method != "use"
                or args[0].type
                in {"template_string", "string", "regex", "array", "binary_expression"}
                or (
                    len(args) > 1
                    and args[0].type == "identifier"
                    and (path, name(args[0])) not in self.functions
                    and (path, name(args[0])) not in self.bindings
                )
            ):
                self.limits.add("dynamic_route")
                continue
            url = prefix.rstrip("/") + (suffix or "/")
            if len(args) > 32:
                self.limits.add("middleware_limit")
                return
            if method == "use":
                for arg in args:
                    if len(chain) >= 64:
                        self.limits.add("middleware_limit")
                        return
                    child = self.resolve((path, identifier(arg)))
                    if child in self.routers:
                        mount = {"path": path, **span(call), "prefix": url}
                        self.mount(child, url, chain, visited | {key}, version, (*mounts, mount))
                    else:
                        item = self.handler(path, arg, version)
                        chain.append((url, item))
                        if self.skill == MIDDLEWARE:
                            self.record(path, arg, "middleware", prefix=url, handler=item)
                continue
            pipeline = [
                item
                for base, item in chain
                if url == base or url.startswith(base.rstrip("/") + "/")
            ]
            # Inherited middleware can appear in many routes. Bound serialized evidence too.
            self.check(sum(1 + len(item.get("data_flow", [])) for item in pipeline))
            pipeline.extend(self.handler(path, arg, version) for arg in args)
            self.routes.append(
                {
                    "path": path,
                    **span(call),
                    "method": method.upper(),
                    **({"mounts": list(mounts)} if self.skill == CONTRACT else {}),
                    "route": url,
                    "handlers": pipeline,
                    "express_major": version,
                }
            )

    def run(self):
        for path, tree in self.trees.items():
            self.index(path, tree)
            if self.skill == RUNTIME and not self.versions[path]["node"]:
                self.limits.add("unknown_node_version")
        for (path, scope), calls in self.scopes.items():
            self.inspect_scope(path, scope, calls)
        if self.skill in {ROUTES, MIDDLEWARE, ASYNC, DATABASE, CONTRACT}:
            roots = [k for k, v in self.routers.items() if v == "express"]
            if not roots and self.routers:
                self.limits.add("unknown_mount")
                roots = list(self.routers)
            for key in roots:
                version = self.versions[key[0]]["express_major"]
                if not version:
                    self.limits.add("unknown_express_version")
                self.mount(key, "", [], set(), version)
            if self.skill in {ROUTES, MIDDLEWARE} and not self.routes:
                self.limits.add("no_resolved_routes")


def analyze(trees, metadata, target, skill, limits, deadline):
    server = Server(trees, metadata, target, skill, limits, deadline)
    try:
        server.run()
    except ReportLimit:
        pass  # Return completed observations with the explicit limit flag.
    return {
        "mode": "static",
        "runtime_observed": False,
        "recommended_check": CHECKS[skill],
        "declared_versions": server.versions,
        "routes": server.routes,
        "observations": server.observations,
        "findings": server.findings,
    }

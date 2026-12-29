"""Static, scoped dependency evidence. No external package lookups or execution."""

import json
import posixpath
import re
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import PurePosixPath
from time import monotonic

from . import parser
from .comparison import compare
from .policy import permits
from .providers import Unavailable
from .search import Stale, generation

IMPACT = {
    "git_dependency_analysis": "Trace static imports and consumers of an indexed path.",
    "git_impact_analysis": "Estimate release impact and candidate tests from changed files.",
}
TEST = re.compile(r"(^|[./_])(tests?|spec)([./_]|$)", re.I)


def sources(db, p, job):
    rows = db.execute(
        """SELECT path,content_hash,string_agg(content,'' ORDER BY ordinal) body,
    (SELECT array_agg(name ORDER BY line_start,name) FROM ai_git_symbols s
     WHERE s.file_id=f.file_id) names
    FROM ai_git_files f JOIN ai_git_chunks USING(file_id) WHERE job_id=%s
    GROUP BY f.file_id ORDER BY path""",
        (job,),
    )
    files = {}
    for r in rows:
        if not permits(p, r["path"]) or sha256(r["body"].encode()).hexdigest() != r["content_hash"]:
            raise Stale
        files[r["path"]] = r
    return files


def imports(path, body):
    ext = PurePosixPath(path).suffix
    if ext not in (".py", ".ts", ".tsx"):
        return
    root = parser.Parser(parser.Language(parser.GRAMMARS[ext][1]())).parse(body.encode()).root_node
    if root.has_error:
        yield 1, "unresolved syntax", []
        return
    stack = [root]
    for _ in range(30000):
        if not stack:
            return
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        line = node.start_point.row + 1
        if node.type in ("call", "call_expression"):
            fun = node.child_by_field_name("function")
            if fun and fun.text in (
                b"__import__",
                b"importlib.import_module",
                b"import",
                b"require",
            ):
                yield line, "dynamic", []
        elif node.type in parser.IMPORTS:
            if ext == ".py":
                module = node.child_by_field_name("module_name")
                names = [module] if module else node.children_by_field_name("name")
                for name in names:
                    target = (name.child_by_field_name("name") or name).text.decode()
                    dots = len(target) - len(target.lstrip("."))
                    base = posixpath.dirname(path) if dots else ""
                    stem = posixpath.normpath(
                        posixpath.join(
                            base, "../" * max(0, dots - 1), target[dots:].replace(".", "/")
                        )
                    )
                    yield line, "import", [stem + ".py", stem + "/__init__.py"]
            else:
                source = node.child_by_field_name("source")
                if not source:
                    continue
                name = source.text.decode()[1:-1]
                if not name.startswith("."):
                    yield line, "package", [name]
                    continue
                stem = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
                yield (
                    line,
                    "import",
                    [stem + x for x in ("", ".ts", ".tsx", "/index.ts", "/index.tsx")],
                )
    yield 1, "complexity limit", []


def dependencies(files, deadline):
    packages = defaultdict(list)
    manifests = {}
    for path, r in files.items():
        if PurePosixPath(path).name == "package.json":
            try:
                data = json.loads(r["body"])
                if not isinstance(data, dict):
                    raise ValueError
                manifests[path] = data
                if isinstance(data.get("name"), str):
                    packages[data["name"]].append(path)
            except (ValueError, RecursionError):
                yield path, 1, "unresolved manifest", None
    for path, r in files.items():
        if monotonic() > deadline:
            raise Unavailable
        for line, kind, targets in imports(path, r["body"]):
            candidates = (
                packages[targets[0]] if kind == "package" else [x for x in targets if x in files]
            )
            yield path, line, kind, candidates[0] if len(candidates) == 1 else None
        if path not in manifests:
            continue
        locations = defaultdict(list)
        for match in re.finditer(r'"([^"\\]+)"\s*:', r["body"]):
            locations[match[1]].append(match.start())
        for section in (
            "dependencies",
            "devDependencies",
            "peerDependencies",
            "optionalDependencies",
        ):
            deps = manifests[path].get(section, {})
            if not isinstance(deps, dict):
                continue
            for name, version in deps.items():
                if len(locations[name]) != 1:
                    yield path, 1, "ambiguous manifest location", None
                    continue
                line = r["body"].count("\n", 0, locations[name][0]) + 1
                if isinstance(version, str) and version.startswith("file:"):
                    target = posixpath.normpath(
                        posixpath.join(posixpath.dirname(path), version[5:], "package.json")
                    )
                    yield path, line, "project", target if target in files else None
                else:
                    matches = packages[name]
                    yield path, line, "package", matches[0] if len(matches) == 1 else None


def analyze(db, adapter, p, q, commit, *, authorize, config):
    if q.query or q.matches or q.offset or q.commit or (q.path and not permits(p, q.path)):
        raise Unavailable
    ref = q.ref or p.branch
    job = generation(db, p, ref, commit)
    files = sources(db, p, job)
    result = {}
    warnings = []
    if q.skill == "git_impact_analysis":
        result = compare(db, adapter, p, q, commit, authorize=authorize, config=config)
        if result["warning"]:
            warnings.append(result["warning"])
        changes = result.pop("items")
        result["changes"] = changes
        roots = [c["path"] for c in changes if c["path"] in files]
        if len(roots) < len(changes):
            warnings.append("Deleted or unindexed files lack head dependency evidence.")
        if any(c["kind"] in ("renamed", "deleted") for c in changes):
            warnings.append("Check old imports and release compatibility.")
    else:
        if q.path not in files:
            raise Unavailable
        roots = [q.path]
    reverse = defaultdict(list)
    items = []
    unknown = []
    limited = False
    for i, (src, line, kind, dst) in enumerate(dependencies(files, adapter.deadline)):
        if i >= 5000:
            limited = True
            break
        edge = {"path": src, "line": line, "kind": kind}
        if not dst:
            unknown.append({**edge, "summary": kind + " · unresolved"})
            continue
        reverse[dst].append(edge)
        if src in roots and len(items) < 100:
            items.append({**edge, "summary": kind + " → " + dst, "target": dst})
    queue = deque((r, []) for r in roots)
    seen = set(roots)
    consumers = []
    tests = []
    while queue:
        path, chain = queue.popleft()
        for edge in reverse[path]:
            source = edge["path"]
            if source in seen:
                continue
            if len(chain) >= 8 or len(seen) >= 100:
                limited = True
                continue
            seen.add(source)
            evidence = [{**edge, "target": path}] + chain
            consumers.append(
                {
                    **edge,
                    "chain": evidence,
                    "summary": " → ".join(
                        [f"{e['path']}:{e['line']}" for e in evidence] + [evidence[-1]["target"]]
                    ),
                }
            )
            queue.append((source, evidence))
            if TEST.search(source):
                tests.append(source)
    if any(path.endswith(".cs") for path in files):
        warnings.append(
            "C# resolution unavailable. Only Python, TypeScript and npm edges are traced."
        )
    if any(len(files[r]["names"] or []) > 20 for r in roots):
        warnings.append("Showing the first 20 definitions per component.")
    if unknown:
        warnings.append(
            f"{len(unknown)} unresolved or dynamic edges in scope. Showing up to 20 locations."
        )
    if limited or len(items) >= 100:
        warnings.append("Traversal or output limit reached.")
    if not tests:
        warnings.append("No linked tests identified. Check integration coverage manually.")
    if authorize() != p or adapter.resolve(ref) != commit or generation(db, p, ref, commit) != job:
        raise Stale
    if result:
        result["risk"] = (
            "Shared component changes may break consumers. Verify the listed paths and tests."
            if consumers
            else "Static coverage cannot rule out runtime or external consumers."
        )
    return {
        **result,
        "items": consumers,
        "dependencies": items,
        "unknown": unknown[:20],
        "tests": tests,
        "components": [{"path": r, "definitions": (files[r]["names"] or [])[:20]} for r in roots],
        "summary": f"Static estimate · {len(roots)} indexed components, "
        f"{len(consumers)} consumers, {len(tests)} candidate tests. "
        "Verify runtime behavior before release.",
        "warning": " ".join(warnings),
        "incomplete": bool(warnings),
    }

"""Read-only web analysis over a single authorized Git revision."""

import json
import posixpath
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import PurePosixPath
from time import monotonic

from ..git import browse, javascript, parser
from ..git.providers import Unavailable
from ..git.snapshots import Snapshot
from . import api_contract, node_analysis, react_analysis
from .system import react_express
from .web_profile import RANGE, inventory, mapping


def nearest(path, manifests):
    for parent in PurePosixPath(path).parents:
        candidate = str(parent / "package.json")
        if candidate in manifests:
            return candidate
    return None


def resolve(path, spec, files, packages, manifests):
    if not spec:
        return None
    if spec.startswith("."):
        directory, name = posixpath.dirname(path), spec
    else:
        parts = spec.split("/")
        size = 2 if spec.startswith("@") else 1
        package = "/".join(parts[:size])
        matches = packages.get(package, [])
        if len(matches) != 1:
            return None
        manifest = matches[0]
        directory = posixpath.dirname(manifest)
        data = manifests[manifest]
        name = "/".join(parts[size:]) or data.get("module") or data.get("main") or "index"
        if (
            not isinstance(name, str)
            or not javascript.MODULE.fullmatch(name)
            or ".." in name.split("/")
        ):
            return None
    available = {f for f in javascript.candidates(directory, name) if f in files}
    return available.pop() if len(available) == 1 else None


def consumers(files, edges, limitations):
    reverse = defaultdict(set)
    for e in edges:
        if e["target"]:
            reverse[e["target"]].add(e["path"])
    result = {}
    for root in files:
        seen = {root}
        queue = deque([(root, 0)])
        rows = []
        while queue:
            path, depth = queue.popleft()
            for src in sorted(reverse[path] - seen):
                if depth >= 8:
                    limitations.add("depth_limit")
                    break
                seen.add(src)
                queue.append((src, depth + 1))
                rows.append({"path": src, "depth": depth + 1})
        result[root] = rows
    return result


def connect_components(files, links, limits):
    """Resolve local and relative JSX references without exporting the dependency graph."""
    bindings = defaultdict(list)
    for link in links:
        spec = link["specifier"]
        target = (
            resolve(link["path"], spec, files, {}, {}) if spec and spec.startswith(".") else None
        )
        for item in link["bindings"]:
            if not item["type_only"]:
                bindings[link["path"], item["alias"] or item["name"]].append((target, item["name"]))
    definitions = defaultdict(list)
    for path, file in files.items():
        for component in file.get("components", []):
            definitions[path, component["name"]].append(component)
    for path, file in files.items():
        for component in file.get("components", []):
            for edge in component["observations"]:
                tag = edge["component"]
                targets = bindings.get((path, tag), [(path, tag)])
                candidates = []
                if len(targets) == 1 and not edge["lazy"]:
                    target, symbol = targets[0]
                    if symbol == "default":
                        candidates = files.get(target, {}).get("components", [])
                    else:
                        candidates = definitions.get((target, symbol), [])
                if len(candidates) == 1:
                    child = candidates[0]
                    edge.update(
                        target={
                            "path": target,
                            "name": child["name"],
                            "byte_start": child["byte_start"],
                        },
                        confidence="candidate",
                    )
                else:
                    edge.update(target=None, confidence="unknown")
                    limits.add("unresolved_component")


def build(snapshot, skill, *, include_routes=False):
    contract = skill == react_express.CONTRACT
    server = skill in react_express.NODE or contract
    trees = {}
    react = skill in react_express.REACT
    details = skill == "typescript_analysis" or react
    paths, limits = inventory(snapshot)
    deadline = snapshot.adapter.deadline
    files = {}
    manifests = {}
    packages = defaultdict(list)
    links = []
    total = 0
    count = 0
    candidates = sorted(
        (
            p
            for p in paths
            if not parser.GENERATED.search(p)
            and (
                PurePosixPath(p).suffix.lower() in parser.WEB
                or (not details and PurePosixPath(p).name == "package.json")
            )
        ),
        key=lambda p: (PurePosixPath(p).name != "package.json", p),
    )
    for i, path in enumerate(candidates):
        if i >= 64:
            limits.add("read_limit")
            break
        if monotonic() > deadline:
            raise TimeoutError
        try:
            raw = browse.file_text(snapshot.adapter, snapshot.policy, snapshot.sha, path).encode()
            total += len(raw)
            if total > 2_097_152:
                limits.add("byte_limit")
                break
            if PurePosixPath(path).name == "package.json":
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError
                manifests[path] = data
                name = data.get("name")
                if isinstance(name, str) and javascript.MODULE.fullmatch(name):
                    packages[name].append(path)
                continue
            parsed = javascript.inspect(
                path, raw, deadline, details=details, include_tree=react or server
            )
        except (ValueError, RecursionError, Unavailable):
            limits.add("unreadable_or_invalid")
            continue
        if "error" in parsed:
            limits.add(parsed["error"])
            files[path] = {"error": parsed["error"]}
            continue
        count += len(parsed["nodes"]) + len(parsed["links"])
        if count > 5000:
            limits.add("graph_limit")
            break
        files[path] = {"sha256": sha256(raw).hexdigest()}
        if server:
            trees[path] = parsed["tree"]
            if contract:
                files[path]["imports"] = parsed["links"]
        elif react:
            observations, warnings = react_analysis.inspect(parsed, skill, deadline)
            files[path]["components"] = observations
            if skill == react_analysis.COMPONENT:
                links.extend(
                    {"path": path, **edge} for edge in parsed["links"] if edge["kind"] == "import"
                )
            limits.update(warnings)
            count += sum(len(c["findings"]) + len(c["observations"]) for c in observations)
        elif details:
            files[path]["nodes"] = parsed["nodes"]
        else:
            files[path]["manifest"] = nearest(path, manifests)
            links.extend({"path": path, **edge} for edge in parsed["links"])
    result = {"files": files, "parser": parser.VERSION}
    if skill == react_analysis.COMPONENT:
        connect_components(files, links, limits)
    if react:
        result.update(mode="static", browser_reproduced=False)
        if not any(f.get("components") for f in files.values()):
            limits.add("no_visible_components")
    if server:

        def target(path, spec):
            return resolve(path, spec, trees, packages, manifests)

        metadata = {path: manifests.get(nearest(path, manifests), {}) for path in trees}
        if contract:
            imports = {path: files[path].pop("imports") for path in trees}
            backend = snapshot.agent.can("react_express", node_analysis.ROUTES)
            report = api_contract.analyze(
                trees,
                imports,
                metadata,
                target,
                limits,
                deadline,
                backend,
                include_routes=include_routes,
            )
            result.update(report)
            if not backend:
                result["files"] = {path: files[path] for path in report["client_paths"]}
        else:
            result.update(node_analysis.analyze(trees, metadata, target, skill, limits, deadline))
    elif not details:
        for edge in links:
            spec = edge.pop("specifier")
            target = resolve(edge["path"], spec, files, packages, manifests)
            edge.update(target=target, confidence="static" if target else "unresolved")
            # Never expose an unresolved path or distinguish denied from absent targets.
            if spec and not spec.startswith("."):
                data = manifests.get(files[edge["path"]]["manifest"], {})
                for section in (
                    "dependencies",
                    "devDependencies",
                    "peerDependencies",
                    "optionalDependencies",
                ):
                    version = mapping(data.get(section)).get(spec)
                    if isinstance(version, str) and RANGE.fullmatch(version):
                        edge.update(package=spec, declared_version=version)
                        break
        unknown = sum(e["target"] is None for e in links)
        if unknown:
            limits.add("unresolved")
        result.update(edges=links, unresolved=unknown, consumers=consumers(files, links, limits))
    if not files:
        limits.add("no_visible_source")
    result["limitations"] = sorted(limits)
    return result


def analyze(db, owner, subject, agent, request, config, skill):
    if skill not in react_express.ANALYSIS or not agent.can("react_express", skill):
        raise Unavailable
    snapshot = Snapshot(db, owner, subject, agent, request, config)
    if "source" not in snapshot.policy.options:
        raise Unavailable
    analyzer = f"react_express/{skill}/v1/{parser.VERSION}"
    return snapshot.inspect(analyzer, lambda s: build(s, skill), request.evidence)

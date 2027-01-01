"""Collect bounded, static React and Node.js observations without loading project code."""

import json
import re
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..git import browse
from ..git.policy import permits
from ..git.providers import Unavailable, valid_path
from ..git.snapshots import Snapshot

ANALYZER = "react_express/profile-v1"
PACKAGES = {
    "react",
    "react-dom",
    "express",
    "typescript",
    "vite",
    "vitest",
    "jest",
    "@playwright/test",
    "playwright",
    "next",
    "fastify",
    "@nestjs/core",
}
EXACT = re.compile(r"v?\d+\.\d+\.\d+(?:[-+][\w.-]+)?")
RANGE = re.compile(r"[v0-9~^<>=*][0-9xX.*~^<>=| +a-zA-Z-]{0,79}")
SKIP = {"node_modules", "dist", "build", "vendor", "coverage", ".next", ".cache", "generated"}
LOCKS = {"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock"}
ENTRY = re.compile(r"(?:main|server|index|app|bootstrap)\.[cm]?[jt]sx?$", re.I)
ROUTE = re.compile(r"(?:^|/)(?:routes?|routers?|pages|controllers)(?:/|\.)|\.routes?\.", re.I)
TEST = re.compile(r"(?:^|/)(?:tests?|__tests__|e2e)(?:/|\.)|\.(?:spec|test)\.", re.I)
CONFIG = re.compile(
    r"(?:vite|vitest|jest|playwright|cypress|eslint|prettier|babel|webpack)\.config\."
)
ROUTE_LITERAL = re.compile(
    r"""^\s*(?:app|router)\.(get|post|put|patch|delete|use)\(\s*(['"])(/[a-zA-Z0-9_/:.*-]{0,120})\2\s*[,)]"""
)
EVIDENCE = {"git_commit_history", *browse.SEARCH, *browse.IMPACT}


class ProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo: UUID
    ref: str = Field(default="", max_length=240)
    revision: str = Field(default="", pattern="^([a-f0-9]{40})?$")
    evidence: list[browse.Read] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def pinned(self):
        for q in self.evidence:
            if (
                q.skill not in EVIDENCE
                or q.repo
                or q.ref
                or q.revision
                or q.matches
                or q.commit
                or q.offset
                or q.snapshot
                or q.number
            ):
                raise ValueError("Invalid profile evidence")
        return self


def category(path):
    name = PurePosixPath(path).name
    if name == "package.json":
        return "manifest"
    if name in LOCKS:
        return "lockfile"
    if name in {".nvmrc", ".node-version"}:
        return "runtime"
    if name in {"pnpm-workspace.yaml", "lerna.json", "nx.json", "turbo.json"}:
        return "workspace"
    if CONFIG.match(name):
        return (
            "test_config"
            if name.startswith(("vitest", "jest", "playwright", "cypress"))
            else "config"
        )
    if name.startswith(("tsconfig", ".prettier", ".eslint", ".editorconfig")) or name.lower() in {
        "contributing.md",
        "readme.md",
        "architecture.md",
        "agents.md",
    }:
        return "convention"
    if re.search(r"\.[cm]?[jt]sx?$", name):
        if TEST.search(path):
            return "test"
        if ROUTE.search(path):
            return "route_candidate"
        if ENTRY.fullmatch(name):
            return "entry_candidate"
    return None


def mapping(value):
    return value if isinstance(value, dict) else {}


def inspect_file(item, text, files):
    path = item["path"]
    item.update(
        sha256=sha256(text.encode()).hexdigest(), line_start=1, line_end=len(text.splitlines())
    )
    facts = []

    def record(package, value, field, resolved=False):
        if isinstance(value, str) and RANGE.fullmatch(value):
            kind = "exact" if EXACT.fullmatch(value) else "range"
            if resolved and kind != "exact":
                return
            facts.append(
                {
                    "package": package,
                    "value": value,
                    "kind": "resolved" if resolved else kind,
                    "field": field,
                }
            )

    if item["kind"] in ("entry_candidate", "route_candidate"):
        item["route_candidates"] = [
            {"method": match[1].upper(), "path": match[3], "line": line}
            for line, source in enumerate(text.splitlines(), 1)
            if (match := ROUTE_LITERAL.match(source))
        ][:50]
        return
    if item["kind"] == "runtime":
        record("node", text.strip(), "runtime file")
    else:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError
        if item["kind"] == "manifest":
            for field in (
                "dependencies",
                "devDependencies",
                "peerDependencies",
                "optionalDependencies",
            ):
                for name, value in mapping(data.get(field)).items():
                    if name in PACKAGES:
                        record(name, value, field + "." + name)
            record("node", mapping(data.get("engines")).get("node"), "engines.node")
            record("node", mapping(data.get("volta")).get("node"), "volta.node")
            name = data.get("name")
            if isinstance(name, str) and re.fullmatch(
                r"(?:@[a-z0-9._-]+/)?[a-z0-9._-]{1,128}", name
            ):
                item["package"] = name
            base = PurePosixPath(path).parent
            item["entries"] = []
            for field in ("main", "module", "browser", "types"):
                value = data.get(field)
                if isinstance(value, str) and (candidate := str(base / value)) in files:
                    item["entries"].append({"field": field, "path": candidate})
            workspaces = data.get("workspaces", [])
            if isinstance(workspaces, dict):
                workspaces = workspaces.get("packages", [])
            if isinstance(workspaces, list):
                patterns = [
                    p.split("/")
                    for p in workspaces[:64]
                    if isinstance(p, str)
                    and re.fullmatch(r"[a-zA-Z0-9_./*-]{1,120}", p)
                    and not p.startswith("/")
                    and ".." not in p
                    and "**" not in p
                ]
                if len(patterns) != len(workspaces):
                    item["omitted"] = "unsupported_workspace_pattern"
                members = []
                for f in sorted(files):
                    member = PurePosixPath(f)
                    if (
                        f == path
                        or member.name != "package.json"
                        or not member.is_relative_to(base)
                    ):
                        continue
                    parts = member.relative_to(base).parent.parts
                    if any(
                        len(parts) == len(pattern)
                        and all(
                            fnmatchcase(part, glob)
                            for part, glob in zip(parts, pattern, strict=True)
                        )
                        for pattern in patterns
                    ):
                        if len(members) >= 128:
                            item["omitted"] = "workspace_limit"
                            break
                        members.append(f)
                item["workspaces"] = members
            item["test_scripts"] = sorted(
                k
                for k in mapping(data.get("scripts"))
                if re.fullmatch(r"test(?::[a-zA-Z0-9_-]{1,32})?", k)
            )[:12]
        else:
            for key, entry in mapping(data.get("packages")).items():
                prefix, sep, name = key.rpartition("node_modules/")
                if (
                    sep
                    and name in PACKAGES
                    and (not prefix or prefix.endswith("/"))
                    and valid_path(key.replace("@", "_"))
                ):
                    record(
                        name, mapping(entry).get("version"), "packages." + key + ".version", True
                    )
            if "packages" not in data:
                for name, entry in mapping(data.get("dependencies")).items():
                    if name in PACKAGES:
                        record(
                            name,
                            mapping(entry).get("version"),
                            "dependencies." + name + ".version",
                            True,
                        )
    if len(facts) > 128:
        raise ValueError
    item["versions"] = facts


def inventory(snapshot):
    policy = snapshot.policy
    limitations = set()
    if "*" not in policy.paths or not {"source", "configuration", "documentation"} <= set(
        policy.options
    ):
        limitations.add("restricted_scope")
    files = set()

    def directory(path):
        return permits(policy, path, True) and not SKIP.intersection(path.split("/"))

    for index, (path, _) in enumerate(snapshot.adapter.files(snapshot.sha, directory)):
        if index >= 10000:
            limitations.add("tree_limit")
            break
        if permits(policy, path) and not SKIP.intersection(path.split("/")):
            files.add(path)
    return files, limitations


def build(snapshot):
    policy = snapshot.policy
    files, limitations = inventory(snapshot)
    items = []
    reads = 0
    priority = {"manifest": 0, "runtime": 1, "lockfile": 2, "workspace": 3}
    candidates = [(path, kind) for path in files if (kind := category(path))]
    for path, kind in sorted(candidates, key=lambda pair: (priority.get(pair[1], 4), pair[0])):
        if len(items) >= 256:
            limitations.add("inventory_limit")
            break
        item = {"path": path, "kind": kind}
        items.append(item)
        if kind == "lockfile" and not path.endswith(".json"):
            item["omitted"] = "unsupported_lock_format"
        elif kind in ("manifest", "lockfile", "runtime", "entry_candidate", "route_candidate"):
            if reads >= 32:
                item["omitted"] = "read_limit"
            else:
                reads += 1
                try:
                    text = browse.file_text(snapshot.adapter, policy, snapshot.sha, path)
                    inspect_file(item, text, files)
                except (ValueError, RecursionError, Unavailable):
                    item["omitted"] = "unreadable_or_invalid"
        if "omitted" in item:
            limitations.add(item["omitted"])
    if not any(i["kind"] == "manifest" and "omitted" not in i for i in items):
        limitations.add("no_visible_manifest")
    return {"files": items, "limitations": sorted(limitations)}


def profile(db, owner, subject, agent, request, config):
    if not agent.can("react_express", "web_review"):
        raise Unavailable
    try:
        snapshot = Snapshot(db, owner, subject, agent, request, config)
        return snapshot.inspect(ANALYZER, build, request.evidence)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise Unavailable from None

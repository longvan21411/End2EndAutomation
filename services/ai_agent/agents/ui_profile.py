"""Static design evidence bound to live Git permissions and one immutable commit."""

import json
import re
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from ..git import browse
from ..git.providers import Unavailable
from ..git.snapshots import Snapshot
from ..runner import broker, browser
from . import web_profile


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo: UUID
    ref: str = Field(default="", max_length=240)
    revision: str = Field(default="", pattern="^([a-f0-9]{40})?$")
    profile_id: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")

    @property
    def evidence(self):
        return ()


def category(path):
    name = PurePosixPath(path).name
    if name.endswith((".min.css", ".generated.css", ".generated.tsx")):
        return None
    if name == "package.json":
        return "manifest"
    if ".storybook/" in path or ".stories." in name:
        return "storybook"
    if name.endswith(".css"):
        return "module" if name.endswith(".module.css") else "stylesheet"
    if re.fullmatch(r"(brand|design-system|style-guide).*\.md", name, re.I):
        return "brand"
    if name.endswith((".tsx", ".jsx")) or re.fullmatch(r"(theme|tailwind.config)\.[jt]s", name):
        return "component"


def sources(snapshot):
    files, limits = web_profile.inventory(snapshot)
    items = []
    contents = {}
    remaining = 1_000_000
    for path in sorted(files):
        kind = category(path)
        if not kind:
            continue
        if len(items) >= 64:
            limits.add("file_limit")
            break
        item = {"path": path, "kind": kind, "confidence": "path"}
        items.append(item)
        try:
            text = browse.file_text(snapshot.adapter, snapshot.policy, snapshot.sha, path)
            raw = text.encode()
            if len(raw) > remaining:
                limits.add("byte_limit")
                break
            remaining -= len(raw)
            item.update(sha256=sha256(raw).hexdigest(), confidence="static")
            if kind == "manifest":
                data = json.loads(text)
                for field in ("dependencies", "devDependencies", "peerDependencies"):
                    libs = web_profile.mapping(data.get(field))
                    item.setdefault("libraries", []).extend(
                        sorted(
                            k
                            for k in libs
                            if re.fullmatch(r"[a-z@0-9./_-]{1,80}", k)
                            and (
                                k.startswith(("@mui/", "@chakra-ui/", "@radix-ui/", "@storybook/"))
                                or k
                                in {
                                    "antd",
                                    "react",
                                    "bootstrap",
                                    "tailwindcss",
                                    "styled-components",
                                }
                            )
                        )[:32]
                    )
            elif kind in {"component", "stylesheet", "module"}:
                contents[path] = text
                item["providers"] = sorted(set(re.findall(r"<(\w{0,40}ThemeProvider)\b", text)))
                item["themes"] = sorted(
                    set(
                        re.findall(
                            r"""(?:data-theme\s*=\s*['"]?|prefers-color-scheme:\s*|\.(?=dark\b|light\b))([\w-]{1,32})""",
                            text,
                        )
                    )
                )
                item["breakpoints"] = sorted(
                    set(
                        re.findall(
                            r"(?:min|max)-width:\s*(\d{1,5}(?:\.\d{1,3})?(?:px|rem|em))", text
                        )
                    )
                )
                if re.search(
                    r"(?:theme|data-theme)\s*=\s*\{|\$\{|createTheme\(", text
                ) or path.endswith(
                    ("theme.js", "theme.ts", "tailwind.config.js", "tailwind.config.ts")
                ):
                    limits.add("dynamic_configuration")
                for key in ("themes", "breakpoints", "providers"):
                    if len(item[key]) > 32:
                        limits.add("fact_limit")
                        item[key] = item[key][:32]
        except (ValueError, AttributeError, RecursionError, Unavailable):
            item["confidence"] = "unresolved"
            limits.add("unreadable_or_invalid")
    if not any(p.endswith(".css") for p in contents):
        limits.add("no_visible_css")
    themes = {t for i in items for t in i.get("themes", [])}
    if len(themes) > 1:
        limits.add("multiple_themes_unresolved")
    elif not themes:
        limits.add("unknown_theme")
    return items, sorted(limits), contents


def profile(db, owner, subject, agent, request, config):
    if not agent.can("ui_ux", "ui_review"):
        raise Unavailable
    snapshot = Snapshot(db, owner, subject, agent, request, config)
    items, limits, contents = sources(snapshot)
    react = (
        snapshot.cached(web_profile.ANALYZER) if agent.can("react_express", "web_review") else None
    )
    try:
        targets = TypeAdapter(list[browser.Target]).validate_json(
            config.get("AI_BROWSER_TARGETS", "[]")
        )
    except ValueError:
        targets = []
    builds = [
        t.app
        for t in targets
        if (t.project, t.repo, t.revision) == (agent.id, snapshot.rid, snapshot.sha)
        and t.client in contents
    ]
    data = {
        "analyzer": "ui_ux/profile-v1",
        "project": agent.id,
        "repo": str(snapshot.rid),
        "ref": snapshot.ref,
        "revision": snapshot.sha,
        "scope": snapshot.scope,
        "configuration": agent.configuration_version,
        "policy_revision": snapshot.policy.revision,
        "paths": snapshot.policy.paths,
        "files": items,
        "limitations": limits,
        "build": builds[0] if len(builds) == 1 else None,
    }
    identifier = broker.digest([str(owner), data])
    if request.profile_id and request.profile_id != identifier:
        raise Unavailable
    snapshot.check()
    db.execute(
        """INSERT INTO ai_ui_project_profiles(profile_id,project,repository_id,owner_id,profile)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (identifier, agent.id, snapshot.rid, owner, Jsonb(data)),
    )
    return (
        dict(
            data,
            profile_id=identifier,
            react_manifests=[i for i in react["profile"]["files"] if i["kind"] == "manifest"]
            if react
            else [],
        ),
        contents,
        snapshot,
    )

"""Bounded, deterministic Git reads. Git output never becomes model input."""

import shlex
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from . import telemetry
from .comparison import COMPARE
from .connections import assigned
from .history import HISTORY
from .impact import IMPACT
from .policy import SECRET, page, permits
from .providers import Unavailable, valid_path, valid_ref
from .pull_requests import REQUESTS
from .search import MAX_RESULTS, SEARCH, Stale

BROWSE = {
    **SEARCH,
    **COMPARE,
    **REQUESTS,
    **HISTORY,
    **IMPACT,
    "git_repository_info": "Identify the approved repository and resolved branch.",
    "git_repository_tree": "List permitted entries at a pinned revision.",
    "git_file_read": "Read bounded UTF-8 lines from a committed file.",
    "git_remote_list": "List sanitized remote names.",
    "git_status": "Inspect local staged and unstaged paths.",
}


class Read(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    skill: str
    number: int = Field(default=0, ge=0, le=2147483647)
    query: str = Field(default="", max_length=500)
    matches: list[Annotated[str, Field(pattern="^[a-f0-9]{64}$")]] = Field(
        default_factory=list, max_length=MAX_RESULTS
    )
    repo: str = ""
    ref: str = ""
    path: str = ""
    start: int = Field(default=1, ge=1, le=262144)
    limit: int = Field(default=30, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=100000)
    base: str = ""
    base_revision: str = Field(default="", pattern="^([a-f0-9]{40})?$")
    snapshot: str = Field(default="", pattern="^([a-f0-9]{64})?$")
    commit: str = Field(default="", pattern="^([a-f0-9]{40})?$")
    revision: str = Field(default="", pattern="^([a-f0-9]{40})?$")


class Clarify(Exception):
    pass


class Unsupported(Exception):
    pass


def file_text(adapter, p, commit, path):
    """Shared content boundary for line previews and static snapshot analyzers."""
    if not permits(p, path):
        raise Unavailable
    raw = adapter.file(commit, path)
    if len(raw) > 262144 or b"\0" in raw:
        raise Unavailable
    text = raw.decode("utf-8")
    if SECRET.search(text) or any(ord(c) < 32 and c not in "\t\n\r" for c in text):
        raise Unavailable
    return text


def browse(db, adapter, p, q, commit):
    if q.skill == "git_repository_info":
        return {
            "provider": p.provider,
            "default_branch": p.branch,
            "operations": adapter.operations,
        }
    if q.skill == "git_remote_list":
        return {"remotes": adapter.remotes()}
    if q.skill == "git_status":
        return page([r for r in adapter.status(commit) if permits(p, r["path"])], q)
    if q.skill == "git_repository_tree":
        if q.path and not permits(p, q.path, True):
            raise Unavailable
        return page(
            [
                {"path": path, "kind": "directory" if directory else "file"}
                for path, directory in adapter.tree(commit, q.path)
                if permits(p, path, directory)
            ],
            q,
        )
    if q.skill != "git_file_read":
        raise Unavailable
    text = file_text(adapter, p, commit, q.path)
    lines = text.splitlines(keepends=True)
    if q.start > max(1, len(lines)):
        raise Unavailable
    excerpt = "".join(lines[q.start - 1 : q.start - 1 + q.limit])
    visible = excerpt[:12000]
    end = q.start - 1 + len(visible.splitlines())
    return {
        "text": visible,
        "line_start": q.start if visible else 0,
        "line_end": end,
        "truncated": q.start > 1 or end < len(lines) or visible != excerpt,
    }


def execute(db, agent, subject, q, config=None):
    from ..agents.skills import SKILLS

    skill = SKILLS.get(("git", q.skill))
    if not skill or not skill.read_handler or not agent.can("git", q.skill):
        raise Unavailable
    choices = [
        r
        for r in assigned(db, agent.id, subject)
        if not q.repo or q.repo in (r["name"], r["repository_id"])
    ]
    if len(choices) > 1:
        raise Clarify
    if not choices:
        raise Unavailable
    rid = UUID(choices[0]["repository_id"])
    item = next(assigned(db, agent.id, subject, identifier=rid), None)
    if not item or q.skill not in item[2]:
        raise Unavailable
    p, adapter, _ = item
    ref = q.ref or p.branch
    if ref not in p.refs or not valid_ref(ref) or (q.offset and not q.revision):
        raise Unavailable
    if q.path and not valid_path(q.path) or q.base and not valid_ref(q.base):
        raise Unavailable
    if q.skill not in adapter.operations:
        raise Unsupported
    try:
        commit = adapter.resolve(ref)
        if q.revision and q.revision != commit:
            raise Unavailable
        if q.skill in SEARCH or q.skill in COMPARE or q.skill in REQUESTS or q.skill in IMPACT:
            from ..storage import management

            def authorize():
                current = management.available(
                    management.directory(db, config.get("AI_USER_AGENTS")), subject
                )
                profile = current.get(agent.id)
                latest = next(assigned(db, agent.id, subject, identifier=rid), None)
                if (
                    not profile
                    or not profile.can("git", q.skill)
                    or not latest
                    or q.skill not in latest[2]
                ):
                    raise Unavailable
                return latest[0]

            if authorize() != p:
                raise Unavailable
            data = skill.read_handler(db, adapter, p, q, commit, config=config, authorize=authorize)
        else:
            data = skill.read_handler(db, adapter, p, q, commit)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise Unavailable from None
    return dict(
        repository=p.name, repository_id=str(rid), ref=ref, revision=commit, path=q.path, **data
    )


def command(message):
    prefix, action, *args = shlex.split(message)
    if prefix != "/git" or len(dict(x.split("=", 1) for x in args)) != len(args):
        raise ValueError
    return Read(skill="git_" + action, **dict(x.split("=", 1) for x in args))


def draft(db, agent, owner, message, config=None):
    subject = db.execute(
        "SELECT subject FROM ai_principals WHERE owner_id=%s", (owner,)
    ).fetchone()["subject"]
    result = {
        "model": None,
        "usage": None,
        "tools_used": [],
        "retrieval": {"source": "git", "searches": []},
    }
    try:
        telemetry.note(skill="unknown", result="invalid")
        q = command(message)
        telemetry.note(skill=q.skill if q.skill in BROWSE else "unknown", result="denied")
        if q.matches:
            raise Unavailable
        data = execute(db, agent, subject, q, config)
        telemetry.note(
            result="partial"
            if data.get("incomplete")
            or data.get("warning")
            or (q.skill in SEARCH and not data["items"])
            else "ok"
        )
        pin = q.model_copy(
            update={
                "snapshot": data.get("snapshot", ""),
                "base_revision": data.get("base_revision", ""),
                "revision": data["revision"],
                "repo": data["repository_id"],
                "ref": data["ref"],
            }
        )
        loc = f"{data['repository']} · {data['ref']} · {data['revision']}"
        if q.path:
            loc += " · " + q.path
        if "range" in data and q.skill not in COMPARE:
            loc += " · " + data["range"]
        if data.get("incomplete"):
            loc += " · " + data["warning"]
        if "line_start" in data:
            loc += f" · lines {data['line_start']}–{data['line_end']}"
            if data["truncated"]:
                loc += " (truncated)"
        result["answer"] = loc + "\n\nOpen the result below to view authorized Git data."
        if q.skill in REQUESTS or q.skill in IMPACT:
            result["answer"] = loc + "\n\n" + data["summary"]
        if q.skill in COMPARE:
            result["answer"] = (
                loc
                + "\n\nEndpoint base · "
                + q.base
                + " · "
                + data["base_revision"]
                + "\n\n"
                + data["summary"]
            )
        if q.skill in SEARCH:
            pin.matches = [item["vector_id"] for item in data["items"]]
            result["retrieval"]["searches"] = [
                {
                    "query": q.query,
                    "references": [],
                    "matches": len(pin.matches),
                    "degraded": bool(data["warning"]),
                }
            ]
            parts = [loc, data["summary"]]
            if data["warning"]:
                parts.append(data["warning"])
            if not pin.matches:
                result["answer"] = "\n\n".join(parts)
                return result
            count = len(pin.matches)
            label = "citation" if count == 1 else "citations"
            parts.append(f"Open the result below to inspect {count} source {label}.")
            result["answer"] = "\n\n".join(parts)
        result["tools_used"] = [
            {
                "name": q.skill,
                "call_id": str(uuid4()),
                "status": "ok",
                "result": {"agent": agent.id, "query": pin.model_dump()},
            }
        ]
    except Stale:
        telemetry.note(result="stale")
        result["answer"] = (
            "No current source snapshot for this ref. Ask an administrator to index it."
        )
    except Clarify:
        telemetry.note(result="ambiguous")
        result["answer"] = "Which repository? Add repo=<name or repository ID>."
    except Unsupported:
        telemetry.note(result="unsupported")
        result["answer"] = "This Git operation is unsupported by the selected provider."
    except TimeoutError:
        telemetry.note(result="timeout")
        result["answer"] = "Git provider timed out. Retry the read."
    except (Unavailable, ValueError, TypeError):
        result["answer"] = (
            "Git read unavailable. Check the skill, assignment, path, ref and size limits."
        )
    return result

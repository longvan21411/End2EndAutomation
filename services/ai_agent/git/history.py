"""Live reads with sanitized observations. Never use cached rows to authorize or answer."""

import json
from datetime import datetime
from hashlib import sha256

from .policy import SECRET, SENSITIVE, page, permits
from .providers import Unavailable, sha

HISTORY = {
    "git_branch_list": "Observe permitted branches and current heads.",
    "git_tag_list": "Resolve permitted tags including annotated tags.",
    "git_commit_history": "Page through commits reachable from an assigned ref.",
    "git_commit_detail": "Inspect an authorized commit and its parents.",
    "git_blame": "Attribute permitted file lines to commits in a local repository.",
    "git_release_analysis": "Compare explicit local release refs and list included commits.",
}


def safe(value):
    if (
        not isinstance(value, str)
        or not value.isprintable()
        or "@" in value
        or SECRET.search(value)
        or SENSITIVE.search(value)
        or "://" in value
    ):
        return None
    return value[:160]


def observe(db, p, refs, commits):
    with db.transaction():
        if not db.execute(
            """SELECT 1 FROM ai_git_repositories WHERE repository_id=%s
             AND revision=%s FOR SHARE""",
            (p.repository_id, p.revision),
        ).fetchone():
            raise Unavailable
        for r in refs:
            db.execute(
                """INSERT INTO ai_git_branches(repository_id,ref,kind,sha,annotated,protected)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(repository_id,ref) DO UPDATE SET
                sha=excluded.sha,annotated=excluded.annotated,protected=excluded.protected,
                observed_at=now()""",
                (p.repository_id, r["ref"], r["kind"], r["sha"], r["annotated"], r["protected"]),
            )
        for c in commits:
            db.execute(
                """INSERT INTO ai_git_commits
                (repository_id,sha,parents,author,committed_at,summary)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(repository_id,sha) DO UPDATE SET
                parents=excluded.parents,author=excluded.author,summary=excluded.summary,
                observed_at=now()""",
                (
                    p.repository_id,
                    c["sha"],
                    c["parents"],
                    c["author"],
                    c["committed_at"],
                    c["summary"],
                ),
            )


def history(db, adapter, p, q, commit):
    if "history" not in p.options or (q.path and not permits(p, q.path)):
        raise Unavailable
    if q.skill in ("git_branch_list", "git_tag_list"):
        refs = adapter.references(p.refs, q.skill == "git_tag_list")
        snapshot = sha256(json.dumps(refs, sort_keys=True).encode()).hexdigest()
        if (q.snapshot or q.offset) and q.snapshot != snapshot:
            raise Unavailable
        for item in refs:
            if item["protected"] is not None and type(item["protected"]) is not bool:
                raise Unavailable
        observe(db, p, refs, [])
        return dict(source="live", snapshot=snapshot, **page(refs, q))

    full = "*" in p.paths and {"source", "configuration", "documentation"} <= set(p.options)
    shallow = adapter.shallow()
    result = {"source": "live", "incomplete": shallow}
    if shallow:
        result["warning"] = "Shallow repository. Earlier history may be missing."
    if q.skill == "git_blame":
        if not q.path:
            raise Unavailable
        raw = adapter.file(commit, q.path)
        if len(raw) > 262144 or b"\0" in raw or SECRET.search(raw.decode()):
            raise Unavailable
        count = raw.count(b"\n") + int(not raw.endswith(b"\n") and bool(raw))
        end = min(count, q.start + q.limit - 1)
        if end < q.start:
            raise Unavailable
        return dict(
            **result,
            line_start=q.start,
            line_end=end,
            truncated=q.start > 1 or end < count,
            items=adapter.blame(commit, q.path, q.start, end),
        )
    if q.skill == "git_commit_detail":
        record, paths = adapter.detail(commit, q.commit)
        visible = [path for path in paths if permits(p, path)]
        if not full and not visible:
            raise Unavailable
        if q.path and q.path not in visible:
            raise Unavailable
        if p.provider != "local":
            result["paths_available"] = False
        result["paths"] = visible[:100]
        result["paths_truncated"] = len(visible) > 100
        full = full and len(visible) == len(paths)
        records = [record]
    else:
        if not full:
            # A directory path could include files in a disallowed content category.
            if not q.path:
                raise Unavailable
            parent = q.path.rpartition("/")[0]
            if not any(
                path == q.path and not directory for path, directory in adapter.tree(commit, parent)
            ):
                raise Unavailable
        base = ""
        if q.skill == "git_release_analysis":
            if not q.ref or q.base not in p.refs:
                raise Unavailable
            base = adapter.resolve(q.base)
            if (q.offset or q.base_revision) and q.base_revision != base:
                raise Unavailable
            result.update(base=q.base, base_revision=base, range=base + ".." + commit)
        records = adapter.commits(commit, base, q.path, q.offset, q.limit + 1, full and not base)
        result["next_offset"] = q.offset + q.limit if len(records) > q.limit else None
        records = records[: q.limit]
    for c in records:
        sha(c["sha"])
        c["parents"] = [sha(parent) for parent in c["parents"]]
        date = datetime.fromisoformat(c["committed_at"])
        if not date.tzinfo:
            raise Unavailable
        c["committed_at"] = date.isoformat()
        c["author"] = safe(c["author"]) if full else None
        c["summary"] = safe(c["summary"]) if full else None
    observe(db, p, [], records)
    return dict(**result, items=records)

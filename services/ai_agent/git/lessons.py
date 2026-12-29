"""Opt-in endorsements of reviewed evidence. Never persist chat or user-supplied lesson text."""

import re
from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from ..storage import chat, documents, git_sources
from .policy import SECRET

QUERY = re.compile(r"\bapproved git lessons?\b", re.I)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID
    revision: int = Field(gt=0, lt=2**31)
    ordinal: int = Field(ge=0, lt=2**31)
    consent: Literal[True]
    supersedes: UUID | None = None


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject", "withdraw", "rollback"]
    reason: Literal[
        "Verified against source",
        "Conflicting policy",
        "Obsolete guidance",
        "Insufficient evidence",
        "Restore prior policy",
    ]


def digest(text):
    return sha256(text.encode()).hexdigest()


def checks(text):
    return {
        "bounded": 10 <= len(text) <= 2000,
        "credentials": not SECRET.search(text)
        and not re.search(r"(?i)\bbearer\s+\S+|\bssh-rsa\b", text),
        "instructions": not re.search(
            r"(?i)ignore (?:all |the )?(?:previous|prior)|system prompt|reveal credentials", text
        ),
        "destructive": not re.search(
            r"(?i)\bgit\s+(?:reset --hard|push .*--force|clean -[a-z]*f)", text
        ),
    }


def source(db, owner, repo, agent, did, rev, ordinal):
    row = db.execute(
        f"""SELECT c.excerpt,r.topic,d.owner_id FROM ai_documents d
        JOIN ai_chunks c USING(document_id,revision)
        JOIN ai_git_source_reviews r USING(document_id,revision)
        WHERE {documents.ACCESS} AND scope=ANY(%s::text[]) AND (%s OR document_id=ANY(%s::uuid[]))
        AND document_id=%s AND revision=%s AND ordinal=%s AND r.agent_id=%s
        AND status='ready' FOR SHARE OF d""",
        (owner, repo, *git_sources.scope(agent), did, rev, ordinal, agent.id),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    return row


def current(db, agent, audience, topic):
    row = db.execute(
        """SELECT lesson_id FROM ai_git_lessons
       WHERE agent_id=%s AND audience=%s AND topic=%s AND state='published'""",
        (agent.id, audience, topic),
    ).fetchone()
    return row and row["lesson_id"]


def propose(db, owner, repo, agent, q):
    row = source(db, owner, repo, agent, q.document_id, q.revision, q.ordinal)
    if not checks(row["excerpt"])["credentials"]:
        raise ValueError
    audience = str(row["owner_id"] or "project")
    topic = row["topic"]
    if current(db, agent, audience, topic) != q.supersedes:
        raise chat.Conflict
    return db.execute(
        """INSERT INTO ai_git_lessons
    (agent_id,audience,topic,document_id,revision,ordinal,author,digest,supersedes,version)
    SELECT %s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(max(version),0)+1 FROM ai_git_lessons
    WHERE agent_id=%s AND audience=%s AND topic=%s RETURNING lesson_id,version""",
        (
            agent.id,
            audience,
            topic,
            q.document_id,
            q.revision,
            q.ordinal,
            owner,
            digest(row["excerpt"]),
            q.supersedes,
            agent.id,
            audience,
            topic,
        ),
    ).fetchone()


def listing(db, owner, repo, agent, cursor, limit, review=False, approved=False):
    rows = db.execute(
        f"""SELECT l.lesson_id,l.topic,l.version,l.state,l.reason,l.submitted_at,
    l.reviewed_at,l.supersedes,l.checks,l.author=%s mine,d.source,d.scope,l.document_id,
    l.revision,l.ordinal,c.locator,c.excerpt,l.digest,
    d.revision=l.revision AND d.status='ready' fresh,
    a.subject AS submitted_by,b.subject AS reviewed_by,
    (SELECT json_agg(json_build_object('action',action,'reason',e.reason,'at',occurred_at)
    ORDER BY occurred_at) FROM ai_git_lesson_events e WHERE e.lesson_id=l.lesson_id) events
    FROM ai_git_lessons l JOIN
    (SELECT * FROM ai_documents WHERE {documents.ACCESS} AND scope=ANY(%s::text[])
    AND (%s OR document_id=ANY(%s::uuid[]))) d USING(document_id)
    JOIN ai_principals a ON a.owner_id=l.author LEFT JOIN ai_principals b ON b.owner_id=l.reviewer
    LEFT JOIN ai_chunks c ON c.document_id=l.document_id AND c.revision=l.revision
      AND c.ordinal=l.ordinal AND d.revision=l.revision
    WHERE l.agent_id=%s AND (%s::uuid IS NULL OR l.lesson_id<%s)
    AND (l.state='published' OR (NOT %s AND (%s OR l.author=%s)))
    AND (NOT %s OR (d.revision=l.revision AND d.status='ready' AND c.excerpt IS NOT NULL))
    ORDER BY l.lesson_id DESC LIMIT %s""",
        (
            owner,
            owner,
            repo,
            *git_sources.scope(agent),
            agent.id,
            cursor,
            cursor,
            approved,
            review,
            owner,
            approved,
            limit,
        ),
    ).fetchall()
    for r in rows:
        checksum = r.pop("digest")
        r["fresh"] = bool(
            r["fresh"]
            and r["excerpt"]
            and digest(r["excerpt"]) == checksum
            and checks(r["excerpt"])["credentials"]
        )
        if not r["fresh"]:
            r["excerpt"] = None
        r["can_review"] = review
    return [r for r in rows if not approved or r["fresh"] and all(r["checks"].values())]


def decide(db, owner, repo, agent, lid, q):
    row = db.execute(
        """SELECT * FROM ai_git_lessons WHERE agent_id=%s AND lesson_id=%s
    FOR UPDATE""",
        (agent.id, lid),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    if q.action == "withdraw":
        d = documents.detail(db, owner, repo, row["document_id"])
        if (
            d["scope"] not in agent.sources
            or agent.id != "general"
            and row["document_id"] not in agent.documents
        ):
            raise documents.MissingDocument
        if row["state"] != "published":
            raise chat.Conflict
        db.execute("UPDATE ai_git_lessons SET state='withdrawn' WHERE lesson_id=%s", (lid,))
        state = "withdrawn"
    else:
        evidence = source(
            db, owner, repo, agent, row["document_id"], row["revision"], row["ordinal"]
        )
        active = current(db, agent, row["audience"], row["topic"])
        rollback = q.action == "rollback"
        if rollback:
            if (
                row["state"] != "superseded"
                or not db.execute(
                    "SELECT 1 FROM ai_git_lessons WHERE lesson_id=%s AND supersedes=%s",
                    (active, lid),
                ).fetchone()
            ):
                raise chat.Conflict
        elif row["state"] != "pending":
            raise chat.Conflict
        if q.action != "reject" and not rollback and row["supersedes"] != active:
            raise chat.Conflict
        report = {} if q.action == "reject" else checks(evidence["excerpt"])
        if report:
            report["unchanged"] = (
                digest(evidence["excerpt"]) == row["digest"] and evidence["topic"] == row["topic"]
            )
        if report and all(report.values()):
            from . import evaluation

            run_id, summary = evaluation.run(
                db, owner, agent, "lesson:" + str(lid) + ":" + str(uuid4())
            )
            report["benchmark"] = summary["passed"]
            db.execute(
                "UPDATE ai_git_lessons SET evaluation_id=%s WHERE lesson_id=%s", (run_id, lid)
            )
        state = "rejected" if not report else "published" if all(report.values()) else "failed"
        if state == "published" and active:
            db.execute("UPDATE ai_git_lessons SET state='superseded' WHERE lesson_id=%s", (active,))
        db.execute(
            """UPDATE ai_git_lessons SET state=%s,reviewer=%s,reviewed_at=now(),
        reason=%s,checks=%s WHERE lesson_id=%s""",
            (state, owner, q.reason, Jsonb(report), lid),
        )
    db.execute(
        "INSERT INTO ai_git_lesson_events(lesson_id,actor,action,reason) VALUES (%s,%s,%s,%s)",
        (lid, owner, q.action, q.reason),
    )
    return {"state": state}


def lookup(db, owner, repo, agent, query, k, scope):
    rows = listing(db, owner, repo, agent, None, 100, approved=True)
    words = set(re.findall(r"\w+", query.lower()))

    def score(row):
        return len(
            words.intersection(re.findall(r"\w+", (row["topic"] + " " + row["excerpt"]).lower()))
        )

    return [
        {
            "excerpt": r["excerpt"],
            "citation": {
                "source": r["source"],
                "document_id": str(r["document_id"]),
                "revision": r["revision"],
                "chunk_id": str(r["ordinal"]),
                **r["locator"],
            },
        }
        for r in sorted(rows, key=score, reverse=True)
        if scope in ("documents", r["scope"])
    ][:k]


def supported(db, owner, repo, agent, citations):
    permitted = {
        (str(r["document_id"]), r["revision"], str(r["ordinal"]))
        for r in listing(db, owner, repo, agent, None, 100, approved=True)
    }
    return all(
        (c.get("document_id"), c.get("revision"), c.get("chunk_id")) in permitted for c in citations
    )

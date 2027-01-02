"""Deployment-wide public URL policy. Explicit cutover, no network validation."""

from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from . import chat
from . import research_urls as urls


class Proposal(BaseModel, extra="forbid"):
    kind: Literal["directory", "index"]
    url: str = Field(max_length=1024)
    reason: str = Field(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f]+$")


class Decision(BaseModel, extra="forbid"):
    action: Literal["approve", "reject", "disable", "enable", "remove", "edit"]
    expected_revision: StrictInt
    reason: str = Field(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f]+$")
    url: str | None = Field(default=None, max_length=1024)


def entries(value):
    return {s.strip() for s in value.split(",") if s.strip()}


def admin(config, subject):
    return subject in entries(config.get("AI_KB_POLICY_ADMINS", ""))


def allowed(config, url, kind):
    if not urls.valid(url) or urlsplit(url).hostname.endswith(
        (".local", ".localhost", ".internal")
    ):
        return False
    if kind == "index":
        return url.endswith(("/llms.txt", ".xml")) and url in entries(
            config.get("AI_KB_INDEX_URLS", "")
        )
    return url.endswith("/") and any(
        url.startswith(root)
        for root in entries(config.get("AI_RESEARCH_URL_ROOTS", ""))
        if urls.valid(root) and root.endswith("/")
    )


def effective(db, config):
    mode = config.get("AI_KB_POLICY", "")
    generation = db.execute("SELECT generation FROM ai_kb_policy_generation").fetchone()[
        "generation"
    ]
    if not mode and not generation:
        return config
    effective = dict(
        config, AI_RESEARCH_URL_ROOTS="", AI_KB_INDEX_URLS="", KB_GENERATION=generation
    )
    if mode != "managed":
        return effective
    rows = db.execute("SELECT url,kind FROM ai_kb_rules WHERE state='approved'").fetchall()
    for kind, key in [("directory", "AI_RESEARCH_URL_ROOTS"), ("index", "AI_KB_INDEX_URLS")]:
        effective[key] = ",".join(
            sorted(r["url"] for r in rows if r["kind"] == kind and allowed(config, r["url"], kind))
        )
    current(db, effective)
    return effective


def compare(db, config):
    managed = effective(db, {**config, "AI_KB_POLICY": "managed"})
    old = entries(config.get("AI_RESEARCH_URL_ROOTS", ""))
    new = entries(managed["AI_RESEARCH_URL_ROOTS"])
    return {
        "unchanged": sorted(old & new),
        "omitted": sorted(old - new),
        "added": sorted(new - old),
    }


def generation(db):
    return db.execute("SELECT generation FROM ai_kb_policy_generation").fetchone()["generation"]


def current(db, config):
    if "KB_GENERATION" in config and generation(db) != config["KB_GENERATION"]:
        raise urls.Denied


def listing(db, actor, reviewer, cursor, limit, audit=False):
    if audit:
        if not reviewer:
            raise urls.Denied
        return db.execute(
            """SELECT id,rule_id,actor,action,url,reason,revision,generation,created_at
            FROM ai_kb_rule_events WHERE (%s::uuid IS NULL OR id>%s) ORDER BY id LIMIT %s""",
            (cursor, cursor, limit + 1),
        ).fetchall()
    return db.execute(
        """SELECT id,url,kind,reason,state,revision,created_at,owner_id=%s AS mine,
        CASE WHEN %s THEN (SELECT count(*) FROM ai_kb_url_sources s WHERE s.provider='url'
        AND starts_with(s.url,r.url) AND archived_at IS NULL) END AS affected,
        EXISTS(SELECT FROM ai_kb_rules other WHERE other.id<>r.id AND other.kind=r.kind
        AND other.state NOT IN ('rejected','pending') AND
        (starts_with(other.url,r.url) OR starts_with(r.url,other.url))) AND %s AS overlaps
        FROM ai_kb_rules r WHERE (owner_id=%s OR %s) AND (%s::uuid IS NULL OR id>%s)
        ORDER BY id LIMIT %s""",
        (actor, reviewer, reviewer, actor, reviewer, cursor, cursor, limit + 1),
    ).fetchall()


def change(db, actor, reviewer, config, payload, key, rid=None):
    if config.get("AI_KB_POLICY") != "managed" or (rid and not reviewer):
        raise urls.Denied
    try:
        request_key = UUID(key)
    except ValueError:
        raise chat.Conflict from None
    action = payload.action if rid else "request"
    with db.transaction():
        version = db.execute(
            "SELECT generation FROM ai_kb_policy_generation FOR UPDATE"
        ).fetchone()["generation"]
        prior = db.execute(
            "SELECT * FROM ai_kb_rule_events WHERE actor=%s AND request_key=%s",
            (actor, request_key),
        ).fetchone()
        if prior:
            if (
                prior["action"] != action
                or prior["reason"] != payload.reason
                or (
                    rid
                    and (
                        prior["rule_id"] != rid
                        or prior["revision"] != payload.expected_revision + 1
                    )
                )
                or payload.url
                and prior["url"] != payload.url
            ):
                raise chat.Conflict
            return {"id": prior["rule_id"], "revision": prior["revision"]}
        if not rid:
            if not allowed(config, payload.url, payload.kind):
                raise urls.Denied
            row = db.execute(
                """INSERT INTO ai_kb_rules(owner_id,url,kind,reason)
                VALUES(%s,%s,%s,%s) RETURNING *""",
                (actor, payload.url, payload.kind, payload.reason),
            ).fetchone()
        else:
            old = db.execute("SELECT * FROM ai_kb_rules WHERE id=%s FOR UPDATE", (rid,)).fetchone()
            if not old or old["revision"] != payload.expected_revision:
                raise chat.Conflict
            if old["owner_id"] == actor:
                raise urls.Denied
            transitions = {
                "pending": {"approve": "approved", "reject": "rejected", "edit": "pending"},
                "approved": {"disable": "disabled", "remove": "removed"},
                "disabled": {"enable": "approved", "remove": "removed"},
                "removed": {"enable": "approved"},
            }
            state = transitions.get(old["state"], {}).get(action)
            if not state or (action == "edit") != (payload.url is not None):
                raise chat.Conflict
            url = payload.url or old["url"]
            if action in ("approve", "enable", "edit"):
                if not allowed(config, url, old["kind"]):
                    raise urls.Denied
                if db.execute(
                    """SELECT 1 FROM ai_kb_rules WHERE id<>%s AND kind=%s
                    AND state NOT IN ('pending','rejected') AND
                    (starts_with(url,%s) OR starts_with(%s,url))""",
                    (rid, old["kind"], url, url),
                ).fetchone():
                    raise chat.Conflict
            row = db.execute(
                """UPDATE ai_kb_rules SET state=%s,url=%s,revision=revision+1
                WHERE id=%s RETURNING *""",
                (state, url, rid),
            ).fetchone()
            if action in ("approve", "disable", "enable", "remove"):
                version = db.execute(
                    """UPDATE ai_kb_policy_generation SET generation=generation+1
                    RETURNING generation"""
                ).fetchone()["generation"]
                db.execute(
                    """DELETE FROM ai_research_url_previews p WHERE EXISTS
                    (SELECT FROM ai_kb_url_sources s WHERE s.id=p.source_id AND s.provider='url')
                    OR (p.purpose='research' AND starts_with(p.source,%s))""",
                    (row["url"],),
                )
                db.execute("""UPDATE ai_kb_url_jobs j SET state='cancelled',stage='policy_changed',
                    lease=NULL,lease_until=NULL,updated_at=now() FROM ai_kb_url_sources s
                    WHERE s.id=j.source_id AND s.provider='url'
                    AND j.state IN ('running','queued')""")
        db.execute(
            """INSERT INTO ai_kb_rule_events(rule_id,actor,request_key,action,url,
            reason,revision,generation)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                row["id"],
                actor,
                request_key,
                action,
                row["url"],
                payload.reason,
                row["revision"],
                version,
            ),
        )
        return {"id": row["id"], "revision": row["revision"]}

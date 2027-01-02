"""Schedule explicit website scopes and reconcile against complete inventories."""

from uuid import UUID, uuid4

import psycopg
from pydantic import BaseModel, Field

from . import chat, documents, kb_policy, kb_sync, kb_website, website_crawl
from . import research_urls as urls


class Schedule(BaseModel, extra="forbid"):
    inventory_id: UUID
    generation: int = Field(strict=True, ge=0)
    enabled: bool = Field(strict=True)
    interval_minutes: int = Field(strict=True, gt=0)
    add_pages: bool = Field(strict=True, default=False)
    replace_pages: bool = Field(strict=True, default=False)


def configure(db, owner, sid, payload, config):
    with db.transaction():
        source = website_crawl.get(db, owner, sid, lock=True)
        row = db.execute(
            "SELECT * FROM ai_kb_website_sync WHERE source_id=%s FOR UPDATE", (sid,)
        ).fetchone()
        if (row["generation"] if row else 0) != payload.generation:
            raise chat.Conflict
        if not payload.enabled:
            db.execute(
                """UPDATE ai_kb_website_sync SET generation=generation+1,next_due=NULL
                WHERE source_id=%s""",
                (sid,),
            )
            db.execute(
                """UPDATE ai_kb_url_jobs SET state='cancelled',stage='disabled',
                lease=NULL,lease_until=NULL,updated_at=now() WHERE source_id=%s
                AND schedule_generation IS NOT NULL AND state IN ('queued','running')""",
                (sid,),
            )
            return {"enabled": False}
        run = kb_website.load(db, owner, payload.inventory_id, config)
        if (
            run["source_id"] != sid
            or run["inventory_id"]
            or run["stage"] != "ready"
            or run["state"] != "succeeded"
            or source["active_job"]
            or payload.interval_minutes not in kb_sync.intervals(config)
        ):
            raise chat.Conflict
        if db.execute(
            "SELECT 1 FROM ai_kb_url_sources WHERE id=%s AND sync_interval IS NOT NULL", (sid,)
        ).fetchone():
            raise chat.Conflict
        db.execute(
            """INSERT INTO ai_kb_website_sync(source_id,owner_id,generation,template,
            interval_minutes,add_pages,replace_pages,next_due,last_complete)
            VALUES(%s,%s,%s,%s,%s,%s,%s,now()+%s*interval '1 minute',%s)
            ON CONFLICT(source_id) DO UPDATE SET generation=excluded.generation,
            interval_minutes=excluded.interval_minutes,add_pages=excluded.add_pages,
            replace_pages=excluded.replace_pages,template=excluded.template,
            next_due=excluded.next_due,last_complete=excluded.last_complete,last_attempt=NULL""",
            (
                sid,
                owner,
                payload.generation + 1,
                payload.inventory_id,
                payload.interval_minutes,
                payload.add_pages,
                payload.replace_pages,
                payload.interval_minutes,
                payload.inventory_id,
            ),
        )
        return {"enabled": True}


def dispatch(db, config, users):
    if config.get("AI_KB_WEBSITE") != "1":
        return False
    with db.transaction():
        schedule = db.execute("""SELECT w.*,p.subject FROM ai_kb_website_sync w
            JOIN ai_principals p USING(owner_id) WHERE next_due<=now()
            AND NOT EXISTS(SELECT FROM ai_kb_url_jobs j WHERE j.owner_id=w.owner_id
            AND j.state IN ('queued','running')) ORDER BY next_due,source_id
            LIMIT 1 FOR UPDATE OF w SKIP LOCKED""").fetchone()
        if not schedule:
            return False
        sid, owner = schedule["source_id"], schedule["owner_id"]
        db.execute(
            """UPDATE ai_kb_website_sync SET last_attempt=now(),
            next_due=now()+interval_minutes*interval '1 minute' WHERE source_id=%s""",
            (sid,),
        )
        try:
            with db.transaction():
                config = kb_policy.effective(db, config)
                if schedule["subject"] not in users or schedule[
                    "interval_minutes"
                ] not in kb_sync.intervals(config):
                    raise urls.Denied
                run = kb_website.load(db, owner, schedule["template"], config)
                scope = website_crawl.scope(owner, website_crawl.get(db, owner, sid))
                settings = run["website"].copy()
                settings.pop("policy")
                jid = kb_website.discover(
                    db, scope, kb_website.Discover(**settings), uuid4().hex, config
                )
                db.execute(
                    """UPDATE ai_kb_url_jobs SET schedule_generation=%s,occurrence=%s,
                    baseline_id=%s WHERE job_id=%s""",
                    (schedule["generation"], schedule["next_due"], schedule["last_complete"], jid),
                )
        except (chat.Conflict, urls.Denied, website_crawl.Missing):
            db.execute("UPDATE ai_kb_website_sync SET next_due=NULL WHERE source_id=%s", (sid,))
            return False
        except psycopg.errors.UniqueViolation:
            return False
        return True


def completed(db, action):
    """Called in the final checkpoint transaction after releasing the active job slot."""
    j = action.job
    sid = j["source_id"]
    schedule = db.execute(
        """UPDATE ai_kb_website_sync SET last_complete=%s WHERE source_id=%s
        AND generation=%s AND next_due IS NOT NULL RETURNING *""",
        (action.jid, sid, j["schedule_generation"]),
    ).fetchone()
    if not schedule:
        raise chat.Conflict
    if not schedule["add_pages"] and not schedule["replace_pages"]:
        return
    candidates = db.execute(
        """SELECT i.* FROM ai_kb_inventory i
        JOIN ai_kb_url_jobs j ON j.job_id=i.job_id
        LEFT JOIN ai_kb_url_pages p ON p.source_id=j.source_id AND p.url=i.url
        WHERE i.job_id=%s AND i.outcome='eligible'
        AND ((%s AND i.observation='changed' AND p.access_state='ready')
          OR (%s AND i.observation='new' AND p.document_id IS NULL
            AND NOT EXISTS(SELECT FROM ai_kb_inventory t WHERE t.job_id=%s
                AND t.outcome='eligible' AND t.url=i.url)))""",
        (action.jid, schedule["replace_pages"], schedule["add_pages"], schedule["template"]),
    ).fetchall()
    if not candidates:
        return
    jid, _ = kb_website.submit(db, action.scope, action.p, uuid4().hex, parent=action.jid)
    db.execute(
        "UPDATE ai_kb_url_jobs SET schedule_generation=%s WHERE job_id=%s",
        (schedule["generation"], jid),
    )
    for item in candidates:
        kb_website.add(db, jid, item["url"], "links", item["depth"], item["parent"])


def report(db, owner, sid, options, config):
    scope = website_crawl.scope(owner, website_crawl.get(db, owner, sid))
    kb_website.capabilities(scope, config)
    schedule = db.execute(
        """SELECT generation,interval_minutes,add_pages,replace_pages,
        next_due,last_attempt,last_complete FROM ai_kb_website_sync WHERE source_id=%s""",
        (sid,),
    ).fetchone()
    latest = db.execute(
        """SELECT * FROM ai_kb_url_jobs WHERE source_id=%s AND website IS NOT NULL
        AND inventory_id IS NULL AND source_revision=%s ORDER BY created_at DESC LIMIT 1""",
        (sid, scope.revision),
    ).fetchone()
    result = {
        "schedule": schedule,
        "intervals": kb_sync.intervals(config),
        "eligible": 0,
        "searchable": 0,
        "percent": None,
        "items": [],
    }
    if not latest:
        return result
    result["latest"] = latest["stage"]
    if kb_website.policy(scope, config, latest["website"]) != latest["website"]["policy"]:
        return result
    run = db.execute(
        """SELECT job_id,updated_at,baseline_id FROM ai_kb_url_jobs WHERE source_id=%s
        AND website=%s AND inventory_id IS NULL AND state='succeeded' AND stage='ready'
        ORDER BY created_at DESC LIMIT 1""",
        (sid, kb_website.Jsonb(latest["website"])),
    ).fetchone()
    if not run:
        return result
    result.update(
        inventory_id=run["job_id"],
        as_of=run["updated_at"],
        directory=latest["website"]["directory"],
    )
    items = db.execute(
        """SELECT i.url,i.observation,i.position,p.page_id,d.document_id,
        d.revision,d.chunk_count,ai_kb_visible(d.document_id) AS visible
        FROM ai_kb_inventory i LEFT JOIN ai_kb_url_pages p ON p.url=i.url AND p.source_id=%s
        LEFT JOIN ai_documents d ON d.document_id=p.document_id
        WHERE i.job_id=%s AND i.outcome='eligible' ORDER BY position""",
        (sid, run["job_id"]),
    ).fetchall()
    for item in items:
        item["searchable"] = bool(
            item.pop("visible")
            and documents.intact(
                db, options, documents.owned_document(db, owner, item["document_id"])
            )
        )
    result["eligible"] = len(items)
    result["searchable"] = sum(i["searchable"] for i in items)
    if items:
        result["percent"] = round(result["searchable"] * 100 / len(items), 2)
    result["absent"] = absent(db, sid, run["job_id"])
    result["items"] = items
    return result


def knowledge_pages(db, owner, jid, config, options, after, limit):
    run = kb_website.load(db, owner, jid, config)
    if run["inventory_id"]:
        raise website_crawl.Missing
    rows = db.execute(
        """SELECT i.position,i.url,i.title,i.outcome,i.observation,i.attempts,
        p.checked_at,d.revision,d.chunk_count,d.document_id,
        ai_kb_visible(d.document_id) AS visible, last_import.outcome AS indexing
        FROM ai_kb_inventory i
        LEFT JOIN ai_kb_url_pages p ON p.source_id=%s AND p.url=i.url AND p.owner_id=%s
        LEFT JOIN ai_documents d ON d.document_id=p.document_id AND d.owner_id=p.owner_id
        LEFT JOIN LATERAL (
            SELECT a.outcome FROM ai_kb_url_jobs j JOIN ai_kb_inventory a ON a.job_id=j.job_id
            WHERE j.inventory_id=i.job_id AND a.url=i.url AND j.owner_id=%s
            ORDER BY j.created_at DESC LIMIT 1
        ) last_import ON true
        WHERE i.job_id=%s AND i.via='links' AND i.position>%s
        ORDER BY i.position LIMIT %s""",
        (run["source_id"], owner, owner, jid, after, limit + 1),
    ).fetchall()
    for item in rows[:limit]:
        did = item.pop("document_id")
        item["saved"] = bool(did)
        item["searchable"] = False
        if item.pop("visible"):
            doc = documents.owned_document(db, owner, did)
            if documents.intact(db, options, doc):
                item["searchable"] = True
                item["preview"] = " ".join(
                    chunk["excerpt"] for chunk in documents.with_preview(db, doc)["preview"]
                )[:600]
    return rows


class Retirement(BaseModel, extra="forbid"):
    inventory_id: UUID
    page_id: UUID
    expected_revision: int = Field(strict=True, gt=0)


def absent(db, sid, jid):
    return db.execute(
        """SELECT p.page_id,p.url,p.document_revision AS revision,p.access_state
        FROM ai_kb_url_jobs j JOIN ai_kb_inventory prior ON prior.job_id=j.baseline_id
        JOIN ai_kb_url_pages p ON p.source_id=j.source_id AND p.url=prior.url
        WHERE j.source_id=%s AND j.job_id=%s AND j.state='succeeded' AND j.stage='ready'
        AND prior.outcome='eligible' AND p.document_id IS NOT NULL
        AND NOT EXISTS(SELECT FROM ai_kb_inventory i WHERE i.job_id=j.job_id AND i.url=p.url)
        AND NOT EXISTS(SELECT FROM ai_kb_url_jobs later WHERE later.source_id=j.source_id
            AND later.website IS NOT NULL AND later.inventory_id IS NULL
            AND later.created_at>j.created_at)""",
        (sid, jid),
    ).fetchall()


def retire(db, owner, sid, payload, key, config):
    with db.transaction():
        j = kb_website.load(db, owner, payload.inventory_id, config)
        s = website_crawl.scope(owner, website_crawl.get(db, owner, sid, lock=True))
        candidate = next(
            (
                p
                for p in absent(db, sid, payload.inventory_id)
                if p["page_id"] == payload.page_id
                and p["revision"] == payload.expected_revision
                and p["access_state"] == "ready"
            ),
            None,
        )
        if not candidate:
            raise chat.Conflict
        p = {
            **j["website"],
            "retire": str(payload.page_id),
            "retire_revision": payload.expected_revision,
        }
        jid, new = kb_website.submit(db, s, p, key, parent=payload.inventory_id)
        if new:
            kb_website.add(db, jid, candidate["url"], "links")
        return jid

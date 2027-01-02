"""Durable one-page imports. Completion shares the document activation transaction."""

from threading import Event, Thread

import psycopg
from psycopg.types.json import Jsonb

from ..rag import ingest
from . import chat, database, kb_policy, research_urls, website_crawl

FIELDS = """job_id,source_id,state,stage,attempts,error_code,document_id,revision,
 chunk_count,created_at,updated_at,crawl,reads,charged_bytes,exclusions,
snapshot,inventory_id,website IS NOT NULL AS website"""
ACTIVE = "state IN ('queued','running')"
CURRENT = "job_id=%s AND lease=%s AND state='running' AND lease_until>clock_timestamp()"


def enqueue(db, owner, sid, payload, key, config):
    with db.transaction():
        # Serialize submissions so a simultaneous replay returns the original receipt.
        db.execute("SELECT 1 FROM ai_principals WHERE owner_id=%s FOR UPDATE", (owner,))
        prior = db.execute(
            """SELECT job_id,source_id,source_revision,preview_id,crawl
               FROM ai_kb_url_jobs WHERE owner_id=%s AND request_key=%s""",
            (owner, key),
        ).fetchone()
        if prior:
            if prior["crawl"] != (payload.crawl.model_dump() if payload.crawl else None):
                raise chat.Conflict
            if (sid, payload.expected_revision, payload.preview_id) != (
                prior["source_id"],
                prior["source_revision"],
                prior["preview_id"],
            ):
                raise chat.Conflict
            current = website_crawl.acquisition(db, owner, sid, payload, config)
            current.authorize_source(db)
            return prior["job_id"]
        action = website_crawl.acquisition(db, owner, sid, payload, config)
        row = action.pending(db)
        action.check(db, row["document_id"], lock=True)
        jid = db.execute(
            """INSERT INTO ai_kb_url_jobs
            (owner_id,source_id,source_revision,preview_id,request_key,crawl)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING job_id""",
            (
                owner,
                sid,
                payload.expected_revision,
                payload.preview_id,
                key,
                Jsonb(action.crawl) if action.crawl else None,
            ),
        ).fetchone()["job_id"]
        if action.crawl:
            db.execute(
                "INSERT INTO ai_kb_crawl(job_id,url,depth) VALUES (%s,%s,0)",
                (jid, action.scope.url),
            )
        return jid


def history(db, owner, sid, cursor, limit):
    website_crawl.get(db, owner, sid)
    return db.execute(
        f"""SELECT {FIELDS} FROM ai_kb_url_jobs WHERE owner_id=%s AND source_id=%s
        AND (%s::uuid IS NULL OR (created_at,job_id)<(
            SELECT created_at,job_id FROM ai_kb_url_jobs
            WHERE owner_id=%s AND source_id=%s AND job_id=%s))
        ORDER BY created_at DESC,job_id DESC LIMIT %s""",
        (owner, sid, cursor, owner, sid, cursor, limit + 1),
    ).fetchall()


def detail(db, owner, jid):
    row = db.execute(
        f"""SELECT {FIELDS},
        (SELECT jsonb_object_agg(outcome,n) FROM
            (SELECT outcome,count(*) n FROM ai_kb_inventory WHERE job_id=j.job_id
             GROUP BY outcome) counts) AS counts
        FROM ai_kb_url_jobs j WHERE owner_id=%s AND job_id=%s""",
        (owner, jid),
    ).fetchone()
    if not row:
        raise website_crawl.Missing
    if row["website"]:
        row["actions"] = (
            ["resume" if row["stage"] == "paused" else "pause", "cancel"]
            if row["state"] in ("queued", "running")
            else []
        )
        counts = row["counts"] or {}
        running = int(row["state"] == "running" and bool(counts.get("pending")))
        row["progress"] = {
            "selected": sum(counts.values()) if row["inventory_id"] else 0,
            "discovered": 0
            if row["inventory_id"]
            else sum(counts.values()) - counts.get("metadata", 0),
            "running": running,
            "pending": counts.get("pending", 0) - running,
            "failed": sum(
                counts.get(k, 0)
                for k in (
                    "failed",
                    "invalid",
                    "interrupted",
                    "fetch_failed",
                    "conflict",
                    "timeout",
                    "dns_failed",
                    "tls_failed",
                    "connection_failed",
                )
            ),
            "skipped": counts.get("budget", 0),
            "duplicate": counts.get("duplicate_content", 0),
            "excluded": row["exclusions"].get("excluded", 0),
        }
    else:
        row.pop("counts")
    if row["crawl"]:
        row["pages"] = db.execute(
            """SELECT url,depth,outcome FROM ai_kb_crawl
          WHERE job_id=%s ORDER BY position""",
            (jid,),
        ).fetchall()
    row["events"] = db.execute(
        """SELECT state,stage,attempt,recorded_at,error_code
        FROM ai_kb_url_job_events WHERE job_id=%s ORDER BY sequence""",
        (jid,),
    ).fetchall()
    return row


def cancel(db, owner, jid):
    db.execute(
        f"""UPDATE ai_kb_url_jobs SET state='cancelled',stage='cancelled',
        lease=NULL,lease_until=NULL,updated_at=now()
        WHERE owner_id=%s AND job_id=%s AND {ACTIVE}""",
        (owner, jid),
    )
    return detail(db, owner, jid)


def claim(db):
    # Final-attempt crashes have no remaining lease budget.
    db.execute("""UPDATE ai_kb_url_jobs SET state='failed',stage='failed',error_code='interrupted',
        lease=NULL,lease_until=NULL,updated_at=now()
        WHERE state='running' AND lease_until<=now() AND attempts>=3""")
    return db.execute("""WITH candidate AS (
        SELECT job_id FROM ai_kb_url_jobs WHERE attempts<3 AND
        ((state='queued' AND stage!='paused' AND due_at<=now()) OR
        (state='running' AND lease_until<=now()))
        ORDER BY due_at,job_id FOR UPDATE SKIP LOCKED LIMIT 1)
        UPDATE ai_kb_url_jobs j SET state='running',stage='checking',attempts=attempts+1,
        error_code=NULL,lease=gen_random_uuid(),lease_until=now()+interval '60 seconds',
        updated_at=now() FROM candidate WHERE j.job_id=candidate.job_id RETURNING j.*""").fetchone()


def fence(job):
    return job["job_id"], job["lease"]


def renew(config, job, stop):
    while not stop.wait(15):
        try:
            with database.connect(config["AI_DATABASE"]) as db:
                if not db.execute(
                    f"""UPDATE ai_kb_url_jobs SET lease_until=now()+interval '60 seconds'
                    WHERE {CURRENT} AND created_at>now()-interval '10 minutes'""",
                    fence(job),
                ).rowcount:
                    return
        except psycopg.Error:
            return  # Losing renewal never grants permission to commit.


class Job(website_crawl.Acquisition):
    def authorize(self, db):
        from ..routes import configured_users

        users = configured_users(self.config.get("AI_AGENT_TOKEN") or "")
        row = db.execute(
            """SELECT subject FROM ai_principals
          WHERE owner_id=%s AND issuer='configured-token'""",
            (self.scope.owner,),
        ).fetchone()
        if not row or row["subject"] not in users:
            raise research_urls.Denied

    def progress(self, db, stage):
        self.authorize(db)
        if not db.execute(
            f"""UPDATE ai_kb_url_jobs SET stage=%s,updated_at=now()
            WHERE {CURRENT}""",
            (stage, *fence(self.job)),
        ).rowcount:
            raise chat.Conflict

    def publish(self, db, doc):
        self.authorize(db)
        super().publish(db, doc)
        if not db.execute(
            f"""UPDATE ai_kb_url_jobs SET state='succeeded',stage='ready',
            document_id=%s,revision=%s,chunk_count=%s,updated_at=now(),lease=NULL,lease_until=NULL
            WHERE {CURRENT}""",
            (doc["document_id"], doc["revision"], doc["chunk_count"], *fence(self.job)),
        ).rowcount:
            raise chat.Conflict


def execute(db, config, job):
    config = kb_policy.effective(db, config)
    s = website_crawl.scope(
        job["owner_id"], website_crawl.get(db, job["owner_id"], job["source_id"])
    )
    if s.revision != job["source_revision"]:
        raise chat.Conflict
    if job["website"]:
        from .kb_website import Website

        action = Website(s, config)
    elif job["crawl"]:
        from .kb_crawl import Traversal

        action = Traversal(s, config, job["preview_id"], job["crawl"])
    else:
        action = Job(s, config, job["preview_id"])
    action.job = job
    action.confirm(db, ingest.Options.model_validate(config["AI_RAG"]))


def fail(db, job, code, retry=False):
    state = "queued" if retry and job["attempts"] < 3 else "failed"
    db.execute(
        f"""UPDATE ai_kb_url_jobs SET state=%s,stage=%s,error_code=%s,
        lease=NULL,lease_until=NULL,due_at=now()+%s*interval '1 second',updated_at=now()
        WHERE {CURRENT}""",
        (
            state,
            "retry" if state == "queued" else "failed",
            code,
            2 ** job["attempts"],
            *fence(job),
        ),
    )


def run_one(config, *, on_claim=None):
    with database.connect(config["AI_DATABASE"]) as db:
        job = claim(db)
        if not job:
            return False
        if on_claim:
            on_claim()
        stop = Event()
        thread = Thread(target=renew, args=(config, job, stop), daemon=True)
        thread.start()
        try:
            execute(db, config, job)
        except research_urls.FetchTimeout:
            fail(db, job, "fetch_timeout", True)
        except research_urls.FetchError:
            fail(db, job, "fetch_failed", True)
        except (website_crawl.Missing, research_urls.Denied):
            fail(db, job, "access_denied")
        except website_crawl.PreviewExpired:
            fail(db, job, "preview_expired")
        except website_crawl.Duplicate:
            fail(db, job, "duplicate_content")
        except chat.Conflict:
            fail(db, job, "preview_changed")
        except ingest.InvalidDocument:
            fail(db, job, "invalid_document")
        except (ingest.Unavailable, OSError):
            fail(db, job, "storage_unavailable", True)
        except ValueError:
            fail(db, job, "configuration")
        finally:
            stop.set()
            thread.join(timeout=5)
    return True

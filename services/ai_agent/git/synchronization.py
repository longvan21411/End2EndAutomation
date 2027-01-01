"""Opt-in repository refresh. Lease ownership is tied to a PostgreSQL session."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from . import indexing, parser
from .providers import Unavailable

SKILL = "git_repository_sync"


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ref: str
    action: Literal["run", "schedule", "disable", "cancel", "status"]
    minutes: int = Field(default=60, ge=15, le=1440)
    sync_id: UUID | None = None


def status(db, p, adapter, ref):
    scope = (p.repository_id, ref, p.revision)
    schedule = db.execute(
        """SELECT minutes,next_run,failures FROM ai_git_sync_schedules
        WHERE repository_id=%s AND ref=%s AND revision=%s""",
        scope,
    ).fetchone()
    last = db.execute(
        """SELECT sync_id,state,started_at,finished_at,trigger_kind,attempt,
        cursor_chunks,previous_sha,target_sha,error,cancel_requested,job_id,lease_until,
        lease_until<now() AND state='running' AS expired FROM ai_git_sync_jobs
        WHERE repository_id=%s AND ref=%s AND revision=%s
        ORDER BY started_at DESC LIMIT 1""",
        scope,
    ).fetchone()
    success = db.execute(
        """SELECT max(finished_at) AS at FROM ai_git_sync_jobs
        WHERE repository_id=%s AND ref=%s AND revision=%s AND state='completed'""",
        scope,
    ).fetchone()
    ready = db.execute(
        """SELECT sha,finished_at FROM ai_git_index_jobs WHERE repository_id=%s
        AND ref=%s AND revision=%s AND state='ready' AND parser=%s AND embedding=%s""",
        (*scope, parser.VERSION, indexing.EMBEDDING),
    ).fetchone()
    try:
        target = adapter.resolve(ref)
    except Unavailable:
        target = None
    return {
        "schedule": schedule,
        "last": last,
        "last_success": success["at"],
        "published": ready,
        "target": target,
        "freshness": "unavailable"
        if not target
        else "current"
        if ready and ready["sha"] == target
        else "stale",
    }


def configure(db, project, p, owner, q):
    args = (p.repository_id, q.ref, p.revision)
    if q.action == "cancel":
        return {
            "requested": bool(
                db.execute(
                    """UPDATE ai_git_sync_jobs SET cancel_requested=true
          WHERE repository_id=%s AND ref=%s AND revision=%s AND sync_id=%s AND state='running'
          RETURNING sync_id""",
                    (*args, q.sync_id),
                ).fetchone()
            )
        }
    if q.action == "disable":
        db.execute(
            """DELETE FROM ai_git_sync_schedules WHERE repository_id=%s AND ref=%s
          AND revision=%s""",
            args,
        )
    else:
        with db.transaction():
            if not db.execute(
                """SELECT 1 FROM ai_git_repositories WHERE repository_id=%s
              AND revision=%s FOR SHARE""",
                (p.repository_id, p.revision),
            ).fetchone():
                raise Unavailable
            db.execute(
                """INSERT INTO ai_git_sync_schedules
            (project,repository_id,ref,revision,actor,minutes)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(repository_id,ref) DO UPDATE SET
            minutes=excluded.minutes,actor=excluded.actor,revision=excluded.revision,
            next_run=now(),failures=0""",
                (project, *args, owner, q.minutes),
            )
    return {"scheduled": q.action == "schedule"}


class Lease:
    def __init__(self, db, key, refresh):
        self.refresh = refresh
        self.db = db
        self.key = key

    def checkpoint(self, job, cursor, complete=False):
        if complete and self.refresh:
            self.refresh()
        row = self.db.execute(
            """UPDATE ai_git_sync_jobs SET job_id=%s,cursor_chunks=%s,
        lease_until=now()+interval '3 minutes',state=CASE WHEN %s THEN 'completed'
        ELSE 'running' END,finished_at=CASE WHEN %s THEN now() END
        WHERE sync_id=%s AND state='running' AND NOT cancel_requested AND lease_until>=now()
        RETURNING sync_id""",
            (job, cursor, complete, complete, self.key),
        ).fetchone()
        if not row:
            raise Unavailable


def run(
    db, options, project, rid, ref, owner, request_id, authorize, scheduled=False, refresh=None
):
    lock = f"{rid}:{ref}"
    if not db.execute(
        "SELECT pg_try_advisory_lock(hashtextextended(%s,8)) held", (lock,)
    ).fetchone()["held"]:
        raise indexing.Busy
    try:
        p, adapter = authorize()
        args = (rid, ref, p.revision)
        attempt = 1
        if scheduled:
            due = db.execute(
                """SELECT failures FROM ai_git_sync_schedules WHERE repository_id=%s
              AND ref=%s AND revision=%s AND actor=%s AND next_run<=now()""",
                (*args, owner),
            ).fetchone()
            if not due:
                return None
            attempt = due["failures"] + 1
        db.execute(
            """UPDATE ai_git_sync_jobs SET state='failed',error='Interrupted',
          finished_at=now() WHERE repository_id=%s AND ref=%s AND state='running'""",
            (rid, ref),
        )
        key = db.execute(
            """INSERT INTO ai_git_sync_jobs
          (project,repository_id,ref,revision,actor,trigger_kind,attempt,previous_sha)
          VALUES (%s,%s,%s,%s,%s,%s,%s,(SELECT sha FROM ai_git_index_jobs WHERE repository_id=%s
          AND ref=%s AND revision=%s AND state='ready')) RETURNING sync_id""",
            (project, *args, owner, "scheduled" if scheduled else "manual", attempt, *args),
        ).fetchone()["sync_id"]
        ok = False
        try:
            target = adapter.resolve(ref)
            db.execute("UPDATE ai_git_sync_jobs SET target_sha=%s WHERE sync_id=%s", (target, key))

            def checked():
                current, provider = authorize()
                if current != p or provider.resolve(ref) != target:
                    raise Unavailable
                return current, provider

            result = indexing.build(
                db,
                options,
                project,
                owner,
                request_id,
                ref,
                checked,
                lease=Lease(db, key, (lambda: refresh(target)) if refresh else None),
            )
            ok = True
            return {**result, "sync_id": key}
        except Exception as exc:
            db.execute(
                """UPDATE ai_git_sync_jobs SET finished_at=now(),
            state=CASE WHEN cancel_requested THEN 'cancelled' ELSE 'failed' END,
            error=CASE WHEN cancel_requested THEN 'Cancelled' WHEN target_sha IS NULL
            THEN 'Ref or provider unavailable' ELSE 'Refresh interrupted or access changed' END
            WHERE sync_id=%s AND state='running'""",
                (key,),
            )
            if isinstance(exc, indexing.Busy):
                raise
            raise Unavailable from None
        finally:
            if scheduled:
                db.execute(
                    """UPDATE ai_git_sync_schedules SET failures=%s,
                next_run=now()+make_interval(mins=>CASE WHEN %s THEN minutes ELSE %s END)
                WHERE repository_id=%s AND ref=%s AND revision=%s AND actor=%s""",
                    (
                        0 if ok else attempt,
                        ok,
                        min(240, 5 * 2 ** min(attempt - 1, 6)),
                        *args,
                        owner,
                    ),
                )
    finally:
        db.execute("SELECT pg_advisory_unlock(hashtextextended(%s,8))", (lock,))

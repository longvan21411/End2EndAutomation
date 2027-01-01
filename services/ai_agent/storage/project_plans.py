"""Short transactions. No row locks held across specialist reads."""

from uuid import uuid4

from psycopg.types.json import Jsonb

from ..agents.project_policy import digest
from .chat import Conflict, MissingSession


def preview(db, owner, project, revision, spec, key):
    pid = uuid4()
    checksum = digest([str(pid), str(owner), project, revision, spec])
    with db.transaction():
        row = db.execute(
            """INSERT INTO ai_project_plans(id,owner_id,project,revision,spec,digest,preview_key)
            VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(owner_id,project,preview_key)
            DO UPDATE SET preview_key=excluded.preview_key RETURNING
            *,expires>clock_timestamp() AS live""",
            (pid, owner, project, revision, Jsonb(spec), checksum, key),
        ).fetchone()
        if not row["live"] or row["spec"] != spec or row["revision"] != revision:
            raise Conflict
        if row["id"] == pid:
            for role in spec["roles"]:
                db.execute("INSERT INTO ai_project_tasks(plan,role) VALUES (%s,%s)", (pid, role))
        return row["id"]


def load(db, pid, owner, project):
    row = db.execute(
        """SELECT *,expires>clock_timestamp() AS live,deadline<=clock_timestamp() AS elapsed
        FROM ai_project_plans WHERE id=%s AND owner_id=%s AND project=%s FOR UPDATE""",
        (pid, owner, project),
    ).fetchone()
    if not row:
        raise MissingSession
    return row


def fence(db, pid, status):
    db.execute(
        """UPDATE ai_project_tasks SET status=%s
            WHERE plan=%s AND status IN ('queued','running')""",
        (status, pid),
    )
    db.execute(
        "UPDATE ai_project_attempts SET status=%s WHERE plan=%s AND status='running'", (status, pid)
    )


def start(db, p, key, checksum):
    if (
        not p["live"]
        or p["elapsed"]
        or p["cancel_key"]
        or p["digest"] != checksum
        or p["execute_key"] not in (None, key)
    ):
        raise Conflict
    if not p["execute_key"]:
        db.execute(
            """UPDATE ai_project_plans SET execute_key=%s,
            deadline=least(expires,clock_timestamp()+interval '30 seconds')
            WHERE id=%s""",
            (key, p["id"]),
        )


def cancel(db, p, key):
    if p["cancel_key"] not in (None, key):
        raise Conflict
    if not p["cancel_key"]:
        db.execute(
            "UPDATE ai_project_plans SET generation=generation+1,cancel_key=%s WHERE id=%s",
            (key, p["id"]),
        )
        fence(db, p["id"], "cancelled")


def tasks(db, pid):
    return {
        t["role"]: t for t in db.execute("SELECT * FROM ai_project_tasks WHERE plan=%s", (pid,))
    }


def claim(db, pid, role, request_id):
    with db.transaction():
        p = db.execute(
            """SELECT generation FROM ai_project_plans WHERE id=%s AND cancel_key IS NULL
            AND deadline>clock_timestamp() FOR UPDATE""",
            (pid,),
        ).fetchone()
        if not p:
            return
        if role != "requirements":
            parent = tasks(db, pid)["requirements"]["status"]
            if parent != "complete":
                if parent not in ("queued", "running"):
                    db.execute(
                        "UPDATE ai_project_tasks SET status='skipped' WHERE "
                        "plan=%s AND role=%s AND status='queued'",
                        (pid, role),
                    )
                return
        expired = db.execute(
            """UPDATE ai_project_tasks SET status=CASE WHEN attempt<2
            THEN 'queued' ELSE 'timed_out' END
            WHERE plan=%s AND role=%s AND status='running' AND lease<=clock_timestamp()""",
            (pid, role),
        )
        if expired.rowcount:
            db.execute(
                "UPDATE ai_project_attempts SET status='abandoned' WHERE "
                "plan=%s AND role=%s AND status='running'",
                (pid, role),
            )
        t = db.execute(
            """UPDATE ai_project_tasks SET
            status='running',attempt=attempt+1,lease=clock_timestamp()+interval '12 seconds'
            WHERE plan=%s AND role=%s AND status='queued' AND attempt<2 RETURNING attempt""",
            (pid, role),
        ).fetchone()
        if t:
            db.execute(
                "INSERT INTO ai_project_attempts(plan,role,attempt,request_id,generation) "
                "VALUES (%s,%s,%s,%s,%s)",
                (pid, role, t["attempt"], request_id, p["generation"]),
            )
            return t["attempt"]


def active(db, pid, role, attempt):
    return db.execute(
        """SELECT 1 FROM ai_project_tasks t JOIN ai_project_plans p ON p.id=t.plan
        WHERE t.plan=%s AND t.role=%s AND t.attempt=%s AND t.status='running'
        AND p.cancel_key IS NULL AND least(p.deadline,t.lease)>clock_timestamp()""",
        (pid, role, attempt),
    ).fetchone()


def finish(db, pid, role, attempt, status, checksum):
    with db.transaction():
        if not db.execute(
            """SELECT 1 FROM ai_project_plans WHERE id=%s AND generation=0
            AND deadline>clock_timestamp() FOR UPDATE""",
            (pid,),
        ).fetchone():
            return False
        updated = db.execute(
            """UPDATE ai_project_tasks SET status=%s,result_digest=%s
            WHERE plan=%s AND role=%s AND attempt=%s AND
            status='running' AND lease>clock_timestamp()""",
            (status, checksum, pid, role, attempt),
        )
        if updated.rowcount:
            db.execute(
                "UPDATE ai_project_attempts SET status=%s WHERE plan=%s AND role=%s AND attempt=%s",
                ("unavailable" if status == "queued" else status, pid, role, attempt),
            )
            return True
        return False

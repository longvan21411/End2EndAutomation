"""All decision and execution paths run under the owning chat session lock."""

from psycopg.types.json import Jsonb

from ..storage.chat import Conflict


def propose(db, row, action):
    db.execute(
        """INSERT INTO ai_actions(workflow_id,owner_id,operation,arguments)
        VALUES (%s,%s,%s,%s)""",
        (
            row["workflow_id"],
            row["owner_id"],
            action.operation,
            Jsonb(action.arguments.model_dump()),
        ),
    )


def action(db, wid):
    return db.execute("SELECT * FROM ai_actions WHERE workflow_id=%s", (wid,)).fetchone()


def public(item):
    return {name: item[name] for name in ("action_id", "operation", "arguments")}


def decide(db, row, payload, choice, key):
    wid, owner = row["workflow_id"], row["owner_id"]
    item = action(db, wid)
    if not item or item["action_id"] != payload.action_id:
        raise Conflict
    if item["decision"]:
        if (
            not key
            or item["request_key"] != key
            or item["decision"] != choice
            or item["comment"] != payload.comment
        ):
            raise Conflict
        return
    if row["status"] != "awaiting_approval":
        raise Conflict
    with db.transaction():
        updated = db.execute(
            """UPDATE ai_actions SET decision=%s,decided_by=%s,comment=%s,
            request_key=%s,decided_at=now() WHERE workflow_id=%s AND owner_id=%s
            AND action_id=%s AND decision IS NULL""",
            (choice, owner, payload.comment, key, wid, owner, payload.action_id),
        )
        if not updated.rowcount:
            raise Conflict
        db.execute(
            """UPDATE ai_workflows SET status='running',attempts=0,updated_at=now()
            WHERE workflow_id=%s""",
            (wid,),
        )

    return True


def execute(db, row, aid):
    # A crash between this commit and the next checkpoint must never repeat the mutation.
    with db.transaction():
        item = db.execute(
            """SELECT * FROM ai_actions WHERE workflow_id=%s AND owner_id=%s
          AND action_id=%s AND decision='approve' AND decided_by=owner_id FOR UPDATE""",
            (row["workflow_id"], row["owner_id"], aid),
        ).fetchone()
        if not item or item["operation"] != "rename_session":
            raise Conflict
        if not item["executed_at"]:
            db.execute(
                "UPDATE ai_sessions SET title=%s WHERE session_id=%s AND owner_id=%s",
                (item["arguments"]["title"], row["session_id"], row["owner_id"]),
            )
            db.execute("UPDATE ai_actions SET executed_at=now() WHERE action_id=%s", (aid,))

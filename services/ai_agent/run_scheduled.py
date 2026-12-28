"""Process a bounded batch of due, read-only specialist prompts under session locks."""

from uuid import uuid4

from flask import g

from . import routes
from .storage import chat
from .storage.database import connect
from .workflows import store


def run_due(app):
    options = app.config["AI_DATABASE"]
    with connect(options) as db:
        jobs = db.execute(
            """SELECT w.workflow_id,w.owner_id,p.subject FROM ai_workflows w
            JOIN ai_principals p USING(owner_id)
            WHERE scheduled_for<=now() AND status='running' AND p.issuer='configured-token'
            ORDER BY scheduled_for,workflow_id LIMIT 10"""
        ).fetchall()
    for job in jobs:
        with app.app_context(), connect(options) as db:
            try:
                row = store.locked(db, job["owner_id"], job["workflow_id"])
                if row["status"] != "running":
                    continue
                g.ai_subject = job["subject"]
                g.request_id = "scheduled-" + str(uuid4())
                users = routes.configured_users(app.config["AI_AGENT_TOKEN"] or "")
                if g.ai_subject not in users:
                    raise routes.AgentDenied
                routes.advance(db, row, background=True)
            except routes.AgentDenied:
                store.stop_scheduled(db, row, "revoked")
            except (chat.Conflict, chat.MissingSession, store.Missing):
                # Another worker owns the session or the user deleted it.
                continue


if __name__ == "__main__":
    from app import app

    run_due(app)

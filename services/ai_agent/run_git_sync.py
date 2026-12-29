"""Process at most ten due Git refreshes per invocation."""

from functools import partial
from uuid import uuid4

from flask import g

from . import routes
from .git import indexing, synchronization
from .git.providers import Unavailable
from .storage.database import connect


def run_due(app):
    with connect(app.config["AI_DATABASE"]) as db:
        jobs = db.execute("""SELECT s.*,p.subject FROM ai_git_sync_schedules s
           JOIN ai_principals p ON p.owner_id=s.actor WHERE next_run<=now()
           AND p.issuer='configured-token' ORDER BY next_run LIMIT 10""").fetchall()
        for job in jobs:
            with app.app_context():
                g.ai_subject = job["subject"]
                g.request_id = "git-sync-" + str(uuid4())
                project, rid, ref = job["project"], job["repository_id"], job["ref"]
                try:
                    synchronization.run(
                        db,
                        routes.rag_options(),
                        project,
                        rid,
                        ref,
                        job["actor"],
                        g.request_id,
                        lambda project=project, rid=rid, ref=ref: routes.sync_access(
                            db, project, rid, ref, scheduled=True
                        ),
                        scheduled=True,
                        refresh=partial(routes.web_refresh, db, job["actor"], project, rid, ref),
                    )
                except routes.AgentDenied:
                    db.execute(
                        """DELETE FROM ai_git_sync_schedules WHERE repository_id=%s
                    AND ref=%s AND revision=%s AND actor=%s""",
                        (rid, ref, job["revision"], job["actor"]),
                    )
                except (indexing.Busy, Unavailable):
                    continue


if __name__ == "__main__":
    from app import app

    run_due(app)

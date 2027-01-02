"""Run one bounded batch from an external scheduler."""

from collections import Counter

from . import routes
from .storage import chat, kb_coverage, research_sync
from .storage.database import connect


def run_due(app):
    config = app.config
    with app.app_context(), connect(config["AI_DATABASE"]) as db:
        users = routes.configured_users(config["AI_AGENT_TOKEN"] or "")
        if not users:
            raise ValueError("Configure individual accounts before synchronization")
        options = routes.rag_options()
        website = kb_coverage.dispatch(db, config, users)
        jobs = db.execute(
            """SELECT document_id FROM ai_research_sync s
            JOIN ai_documents USING(document_id) WHERE next_check<=now()
            AND (managed_source IS NULL OR EXISTS (
                SELECT FROM ai_kb_url_pages p WHERE p.document_id=s.document_id
                AND p.source_id=s.managed_source AND p.access_state!='withdrawn'
                AND status='ready'))
            AND status!='deleting' ORDER BY next_check,document_id LIMIT %s""",
            (9 if website else 10,),
        ).fetchall()
    counts = Counter()
    if website:
        counts["website_queued"] += 1
    for job in jobs:
        with connect(config["AI_DATABASE"]) as db:
            try:
                outcome = research_sync.check(db, config, options, users, job["document_id"])
            except chat.Conflict:
                outcome = "busy"
            counts[outcome] += 1
    return counts


if __name__ == "__main__":
    from app import app

    print(dict(run_due(app)))

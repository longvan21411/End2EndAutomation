from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from observability import ai


@ai.observed("postgresql")
def connect(options):
    if not options.get("password"):
        raise psycopg.OperationalError("Missing database password")
    return psycopg.connect(
        **options,
        connect_timeout=4,
        autocommit=True,
        options="-c timezone=UTC -c statement_timeout=10000",
        row_factory=dict_row,
    )


def migrate(options):
    with connect(options) as db, db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(45573001)")
        db.execute("""CREATE TABLE IF NOT EXISTS ai_migrations (
            version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if not db.execute(
                "SELECT 1 FROM ai_migrations WHERE version=%s", (path.name,)
            ).fetchone():
                db.execute(path.read_text())
                db.execute("INSERT INTO ai_migrations(version) VALUES (%s)", (path.name,))

    # The saver creates concurrent indexes and requires autocommit.
    from langgraph.checkpoint.postgres import PostgresSaver

    with connect(options) as db:
        db.execute("SELECT pg_advisory_lock(45573001)")
        PostgresSaver(db).setup()

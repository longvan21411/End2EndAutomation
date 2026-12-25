"""Retry pending memory writes and deletions after Chroma recovery."""

import psycopg

from .config import load_config
from .rag.ingest import Options
from .storage import memory
from .storage.chat import Conflict
from .storage.database import connect


def reconcile(database, options):
    with connect(database) as db:
        pending = db.execute("""SELECT DISTINCT owner_id FROM ai_memory_entries
            WHERE NOT ready OR message_id IS NULL""").fetchall()
    failures = 0
    for row in pending:
        try:
            with connect(database) as db:
                failures += int(not memory.sync(db, options, row["owner_id"]))
        except (Conflict, psycopg.Error):
            failures += 1
    return failures


if __name__ == "__main__":
    config = load_config()
    try:
        if reconcile(config["AI_DATABASE"], Options.model_validate(config["AI_RAG"])):
            raise SystemExit("Memory operations still pending.")
    except (psycopg.Error, ValueError):
        raise SystemExit("Check memory storage configuration.") from None
    print("Memory synchronization complete")

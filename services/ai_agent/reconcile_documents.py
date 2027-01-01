"""Retry document cleanup and recover interrupted builds using the same writer locks."""

import psycopg

from .config import load_config
from .rag.ingest import InvalidDocument, Options, Unavailable
from .storage import documents, requirement_sources
from .storage.chat import Conflict, lock
from .storage.database import connect


def reconcile(database, options):
    with connect(database) as db:
        pending = db.execute("""SELECT document_id,owner_id FROM ai_documents d
            WHERE status IN ('indexing','deleting') OR kb_source_id IS NOT NULL OR EXISTS (
                SELECT FROM ai_revision_cleanup c WHERE c.document_id=d.document_id)""").fetchall()
        sources = db.execute("SELECT DISTINCT owner_id,project FROM ai_req_file_cleanup").fetchall()
    failures = 0
    for source in sources:
        try:
            with connect(database) as db:
                failures += int(
                    not requirement_sources.cleanup(
                        db, options, source["owner_id"], source["project"]
                    )
                )
        except (Conflict, psycopg.Error):
            failures += 1
    for entry in pending:
        owner, did = entry["owner_id"], entry["document_id"]
        try:
            with connect(database) as db:
                lock(db, f"documents:{owner}")
                row = documents.owned_document(db, owner, did)
                if row["status"] == "deleting":
                    done = documents.remove(db, options, owner, did)
                elif row["kb_source_id"] and not row["revision"]:
                    # Never rebuild unconfirmed bytes outside the managed approval path.
                    done = documents.remove(db, options, owner, did)
                elif not row["revision"]:
                    # An initial upload may have been interrupted before the file was durable.
                    documents.reindex(db, options, owner, did)
                    done = True
                else:
                    if (
                        row["kb_source_id"]
                        and row["status"] == "ready"
                        and not documents.intact(db, options, row)
                    ):
                        db.execute(
                            """UPDATE ai_documents SET status='failed',error='Refresh required'
                                    WHERE document_id=%s""",
                            (did,),
                        )
                        failures += 1
                    if row["status"] == "indexing":
                        db.execute(
                            """UPDATE ai_documents SET status='failed',
                            error='Indexing interrupted' WHERE document_id=%s""",
                            (did,),
                        )
                    done = documents.cleanup(db, options, row)
                failures += int(not done)
        except documents.MissingDocument:
            continue
        except (Unavailable, Conflict, InvalidDocument, psycopg.Error, OSError):
            failures += 1
    return failures


if __name__ == "__main__":
    config = load_config()
    try:
        pending = reconcile(config["AI_DATABASE"], Options.model_validate(config["AI_RAG"]))
    except (psycopg.Error, ValueError):
        raise SystemExit("Check document storage configuration.") from None
    if pending:
        raise SystemExit(f"Documents still requiring attention: {pending}")
    print("Document cleanup complete")

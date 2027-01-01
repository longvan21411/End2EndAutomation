"""Operator-only ingestion of approved repository paths."""

import argparse

import psycopg

from .config import load_config
from .rag.ingest import APPROVED, InvalidDocument, Options, Unavailable, repository_file
from .storage import documents
from .storage.chat import Conflict, lock
from .storage.database import connect


def run(db, options, source, action):
    if source not in APPROVED:
        raise InvalidDocument
    if action == "delete":
        lock(db, "documents:None")
        row = db.execute(
            "SELECT document_id FROM ai_documents WHERE scope='repository' AND source=%s", (source,)
        ).fetchone()
        if row and not documents.remove(db, options, None, row["document_id"]):
            raise Unavailable
        return "deleted"
    row, _ = documents.index(
        db, options, None, source, repository_file(source), force=action == "reindex"
    )
    return f"{row['status']} revision {row['revision']} ({row['chunk_count']} chunks)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", choices=APPROVED, nargs="+")
    parser.add_argument("--action", choices=("index", "reindex", "delete"), default="index")
    args = parser.parse_args()
    config = load_config()
    try:
        options = Options.model_validate(config["AI_RAG"])
        for source in args.sources:
            with connect(config["AI_DATABASE"]) as db:
                print(source, run(db, options, source, args.action))
    except (psycopg.Error, OSError, ValueError, Unavailable, Conflict) as exc:
        raise SystemExit(f"Repository operation failed ({type(exc).__name__})") from None


if __name__ == "__main__":
    main()

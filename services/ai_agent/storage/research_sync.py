"""Owner-scoped schedules for imported documents."""

import json

from pydantic import BaseModel, ConfigDict, Field

from ..rag import ingest
from . import chat, confluence, documents, kb_policy, research_urls, sharepoint


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auto_update: bool = Field(strict=True)
    revision: int = Field(strict=True, ge=1)


def schedule(db, owner, did, payload):
    chat.lock(db, f"documents:{owner}")
    row = documents.owned_document(db, owner, did)
    if row["kb_source_id"] or row["revision"] != payload.revision or row["status"] != "ready":
        raise chat.Conflict
    result = db.execute(
        """UPDATE ai_research_sync SET auto_update=%s,next_check=now()
        WHERE document_id=%s RETURNING auto_update,next_check,outcome""",
        (payload.auto_update, did),
    ).fetchone()
    if not result:
        raise documents.MissingDocument
    return result


def read(config, job):
    source = job["source"]
    if job["provider"] == "url":
        if not config.get("AI_RESEARCH_URL_ROOTS"):
            raise research_urls.FetchError
        return research_urls.download(source, config.get("AI_RESEARCH_URL_ROOTS") or "")
    wiki = job["provider"] == "confluence"
    provider = confluence if wiki else sharepoint
    connector = provider.grant(config, job["subject"])
    if not connector:
        key = "AI_CONFLUENCE_TOKENS" if wiki else "AI_SHAREPOINT_TOKENS"
        try:
            grants = json.loads(config.get(key) or "null")
        except ValueError as exc:
            raise provider.Unavailable from exc
        if isinstance(grants, dict) and job["subject"] not in grants:
            raise provider.Denied
        raise provider.Unavailable
    return connector.load(source) if wiki else connector.read(source)


def check(db, config, options, users, did):
    config = kb_policy.effective(db, config)
    chat.lock(db, f"research-sync:{did}")
    if db.execute(
        "SELECT 1 FROM ai_research_sync WHERE document_id=%s AND managed_source IS NOT NULL",
        (did,),
    ).fetchone():
        from . import kb_sync

        return kb_sync.check(db, config, options, users, did)
    job = db.execute(
        """SELECT s.*,d.owner_id,d.source,d.revision,d.content_hash,p.subject
        FROM ai_research_sync s JOIN ai_documents d USING(document_id)
        JOIN ai_principals p USING(owner_id)
        WHERE document_id=%s AND s.next_check<=now() AND d.status!='deleting'
        AND d.kb_source_id IS NULL AND d.scope='knowledge' AND p.issuer='configured-token'""",
        (did,),
    ).fetchone()
    if not job:
        return "skipped"
    owner = job["owner_id"]
    try:
        if job["subject"] not in users:
            raise research_urls.Denied
        data = read(config, job)
        if job["provider"] == "url":
            kb_policy.current(db, config)
        outcome = "current" if ingest.digest(data) == job["content_hash"] else "changed"
    except (research_urls.Denied, confluence.Denied, sharepoint.Denied):
        outcome = "withdrawn"
    except (
        research_urls.FetchError,
        confluence.Unavailable,
        sharepoint.Unavailable,
        ingest.InvalidDocument,
    ):
        outcome = "retry"

    chat.lock(db, f"documents:{owner}")
    if not db.execute(
        """SELECT 1 FROM ai_research_sync JOIN ai_documents USING(document_id)
        WHERE document_id=%s AND owner_id=%s AND revision=%s AND next_check=%s
        AND status!='deleting'""",
        (did, owner, job["revision"], job["next_check"]),
    ).fetchone():
        return "skipped"
    if outcome == "withdrawn" and job["provider"] == "url" and "KB_GENERATION" in config:
        # Administrative changes must not erase personal Research snapshots.
        db.execute(
            """UPDATE ai_research_sync SET outcome='retry',next_check=now()+interval '1 hour'
            WHERE document_id=%s""",
            (did,),
        )
        return "retry"
    if outcome == "withdrawn":
        documents.remove(db, options, owner, did)
        return outcome
    if outcome == "changed" and job["auto_update"]:
        try:
            doc, _ = documents.index(
                db, options, owner, job["source"], data, expected_revision=job["revision"]
            )
            outcome = "duplicate" if doc.get("duplicate") else "updated"
        except (ingest.InvalidDocument, ingest.Unavailable):
            outcome = "retry"
    db.execute(
        """UPDATE ai_research_sync SET checked_at=now(), outcome=%s,
        next_check=now()+%s*interval '1 minute' WHERE document_id=%s""",
        (outcome, 10 if outcome == "retry" else 60, did),
    )
    return outcome

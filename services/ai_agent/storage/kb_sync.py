"""Schedule previously approved pages through the existing research batch."""

from pydantic import BaseModel, ConfigDict, Field

from ..rag import ingest
from . import chat, confluence, documents, research_urls, sharepoint, website_crawl


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_revision: int = Field(ge=1)
    enabled: bool
    interval_minutes: int = Field(ge=1, le=525600)
    auto_update: bool


def intervals(config):
    values = config.get("AI_KB_SYNC_INTERVALS", "60").split(",")
    return sorted(
        {
            int(v)
            for raw in values
            if (v := raw.strip()).isdecimal() and len(v) <= 6 and 0 < int(v) <= 525600
        }
    )


def status(db, owner, sid, config):
    website_crawl.get(db, owner, sid)
    row = db.execute(
        """SELECT revision,sync_interval AS interval_minutes,
        sync_interval IS NOT NULL AS enabled,auto_update
        FROM ai_kb_url_sources WHERE id=%s AND owner_id=%s""",
        (sid, owner),
    ).fetchone()
    row["intervals"] = intervals(config)
    row["pages"] = db.execute(
        """SELECT d.source AS url,s.checked_at AS last_attempt,
        s.last_success,CASE WHEN b.access_state!='withdrawn' THEN s.next_check END AS next_check,
        CASE WHEN b.access_state='withdrawn' THEN 'withdrawn' ELSE s.outcome END AS outcome,
        EXISTS (
            SELECT FROM ai_research_members m WHERE m.document_id=d.document_id
            AND m.document_revision<>d.revision) AS repin
        FROM ai_research_sync s JOIN ai_documents d USING(document_id)
        JOIN ai_kb_url_pages b ON b.document_id=d.document_id AND b.source_id=s.managed_source
        WHERE s.managed_source=%s AND d.owner_id=%s ORDER BY d.source""",
        (sid, owner),
    ).fetchall()
    row["next_check"] = min(
        (p["next_check"] for p in row["pages"] if p["next_check"]), default=None
    )
    return row


def configure(db, owner, sid, payload, config):
    chat.lock(db, f"documents:{owner}")
    with db.transaction():
        source = website_crawl.get(db, owner, sid, lock=True)
        if source["revision"] != payload.expected_revision or source["active_job"]:
            raise chat.Conflict
        if payload.enabled:
            if db.execute(
                """SELECT 1 FROM ai_kb_website_sync WHERE source_id=%s
                AND next_due IS NOT NULL""",
                (sid,),
            ).fetchone():
                raise chat.Conflict
            if payload.interval_minutes not in intervals(config):
                raise ValueError
            website_crawl.Acquisition(website_crawl.scope(owner, source), config).authorize_source(
                db
            )
        db.execute(
            """UPDATE ai_kb_url_sources SET sync_interval=%s,auto_update=%s,
            revision=revision+1,updated_at=now() WHERE id=%s""",
            (
                payload.interval_minutes if payload.enabled else None,
                payload.enabled and payload.auto_update,
                sid,
            ),
        )
        db.execute("DELETE FROM ai_research_url_previews WHERE source_id=%s", (sid,))
        if not payload.enabled:
            db.execute("DELETE FROM ai_research_sync WHERE managed_source=%s", (sid,))
        else:
            pages = db.execute(
                """SELECT document_id FROM ai_kb_url_pages
                WHERE source_id=%s AND document_id IS NOT NULL""",
                (sid,),
            ).fetchall()
            if not pages:
                raise chat.Conflict
            for page in pages:
                if not db.execute(
                    """INSERT INTO ai_research_sync
                    (document_id,provider,managed_source,auto_update,replacement_due)
                    VALUES (%s,%s,%s,%s,now()) ON CONFLICT(document_id) DO UPDATE
                    SET auto_update=excluded.auto_update,next_check=now(),replacement_due=now(),
                    retries=0 WHERE ai_research_sync.managed_source=excluded.managed_source""",
                    (page["document_id"], source["provider"], sid, payload.auto_update),
                ).rowcount:
                    raise chat.Conflict
        return status(db, owner, sid, config)


def due(db, did):
    return db.execute(
        """SELECT s.*,d.owner_id,d.source,d.revision,d.content_hash,p.subject,
        k.revision AS settings_version,k.sync_interval,b.crawl_directory,
        s.replacement_due<=now() AS replace_due
        FROM ai_research_sync s JOIN ai_documents d USING(document_id)
        JOIN ai_principals p ON p.owner_id=d.owner_id
        JOIN ai_kb_url_sources k ON k.id=s.managed_source AND k.id=d.kb_source_id
        JOIN ai_kb_url_pages b ON b.document_id=d.document_id AND b.source_id=k.id
        WHERE d.document_id=%s AND k.archived_at IS NULL AND k.sync_interval IS NOT NULL
        AND k.auto_update=s.auto_update AND k.provider=s.provider AND b.url=d.source
        AND b.access_state!='withdrawn' AND b.document_revision=d.revision
        AND d.status='ready' AND s.next_check<=now()
        AND p.issuer='configured-token'""",
        (did,),
    ).fetchone()


class Replacement(website_crawl.Acquisition):
    def guard(self, db, lock=False):
        j = self.job
        try:
            source = website_crawl.get(db, self.scope.owner, self.scope.source, lock=lock)
        except website_crawl.Missing as exc:
            raise chat.Conflict from exc
        if source["active_job"] or source["revision"] != j["settings_version"]:
            raise chat.Conflict
        current = due(db, j["document_id"])
        if (
            not current
            or current["next_check"] != j["next_check"]
            or current["revision"] != j["revision"]
        ):
            raise chat.Conflict

    def progress(self, db, stage):
        self.guard(db)
        self.authorize_source(db)

    def publish(self, db, doc):
        # Activation already holds the document lock. The revision has advanced here.
        j = self.job
        self.check(db, doc["document_id"], lock=True)
        if doc["document_id"] != j["document_id"] or doc["source"] != j["source"]:
            raise chat.Conflict
        if website_crawl.get(db, self.scope.owner, self.scope.source)["active_job"]:
            raise chat.Conflict
        self.bind(db, doc, j["source"], j["crawl_directory"])
        finish(db, j, "updated")


def finish(db, j, outcome):
    retry = outcome == "retry"
    period = j["sync_interval"]
    delay = min(10, period) if j["provider"] != "url" else period
    if retry:
        delay = min(10 * (2 ** min(j["retries"], 2)), 60)
    db.execute(
        """UPDATE ai_research_sync SET checked_at=now(),outcome=%s,
        last_success=CASE WHEN %s THEN last_success ELSE now() END,
        retries=CASE WHEN %s THEN least(retries+1,3) ELSE 0 END,
        replacement_due=CASE WHEN %s THEN now()+%s*interval '1 minute' ELSE replacement_due END,
        next_check=least(now()+%s*interval '1 minute',
            CASE WHEN replacement_due>now() THEN replacement_due END)
        WHERE document_id=%s""",
        (
            outcome,
            outcome in ("retry", "withdrawn"),
            retry,
            j["replace_due"] and not retry,
            period,
            delay,
            j["document_id"],
        ),
    )
    return outcome


def check(db, config, options, users, did):
    j = due(db, did)
    if not j:
        return "skipped"
    owner, sid, url = j["owner_id"], j["managed_source"], j["source"]
    try:
        action = Replacement(website_crawl.scope(owner, website_crawl.get(db, owner, sid)), config)
    except website_crawl.Missing:
        return "skipped"
    action.job = j
    action.guard(db)
    try:
        if j["subject"] not in users or j["sync_interval"] not in intervals(config):
            raise research_urls.Denied
        adapter = action.authorize_source(db)
        if adapter:
            data = adapter.read(url)
        else:
            if url != action.scope.url and not (
                j["crawl_directory"] and url.startswith(j["crawl_directory"])
            ):
                raise research_urls.Denied
            data = research_urls.download(url, action.roots)
        action.authorize_source(db)
        outcome = "current" if ingest.digest(data) == j["content_hash"] else "changed"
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
    action.guard(db)
    if outcome == "changed" and j["auto_update"] and j["replace_due"]:
        try:
            match, _ = research_urls.import_plan(db, owner, url, data, action.namespace())
            action.check_content(db, url, data, did, match)
            documents.index(
                db, options, owner, url, data, expected_revision=j["revision"], managed=action
            )
            return "updated"
        except website_crawl.Duplicate:
            outcome = "duplicate"
        except research_urls.Denied:
            outcome = "withdrawn"
        except (ingest.InvalidDocument, ingest.Unavailable, OSError):
            outcome = "retry"
    with db.transaction():
        action.guard(db, lock=True)
        if outcome == "withdrawn" or (outcome == "retry" and j["provider"] != "url"):
            db.execute(
                """UPDATE ai_kb_url_pages SET access_state=%s,checked_at=NULL
                WHERE document_id=%s""",
                ("withdrawn" if outcome == "withdrawn" else "pending", did),
            )
        elif outcome != "retry":
            db.execute(
                """UPDATE ai_kb_url_pages SET checked_at=now(),grant_id=%s,
                access_state='ready' WHERE document_id=%s""",
                (action.grant_id, did),
            )
        return finish(db, j, outcome)

"""Opt-in anonymous website inventories and immutable selections."""

import hashlib
import re
from typing import Literal
from urllib.parse import urljoin, urlsplit
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StrictInt

from ..rag import ingest, url_fetch
from . import chat, kb_jobs, website_crawl
from . import research_urls as urls
from .kb_crawl import Traversal


class Discover(BaseModel, extra="forbid"):
    expected_revision: StrictInt
    authorize: Literal[True]
    directory: website_crawl.Url
    include: list[website_crawl.Url] = Field(default_factory=list, max_length=20)
    exclude: list[website_crawl.Url] = Field(default_factory=list, max_length=20)
    method: Literal["auto", "links", "llms", "sitemap"] = "auto"
    indexes: list[website_crawl.Url] = Field(default_factory=list, max_length=20)
    max_pages: StrictInt = Field(default=50, ge=1, le=1500)
    max_depth: StrictInt = Field(default=4, ge=0, le=10)
    max_bytes: StrictInt = Field(default=67108864, ge=url_fetch.LIMIT, le=3221225472)
    seconds: StrictInt = Field(default=300, ge=15, le=7200)
    interval: StrictInt = Field(default=1, ge=1, le=60)


class ValidateSource(BaseModel, extra="forbid"):
    expected_revision: StrictInt
    index: website_crawl.Url | None = None


def validate_source(scope, payload, config):
    """Read one saved seed or exact approved metadata URL without staging an import."""
    caps = capabilities(scope, config)
    if scope.revision != payload.expected_revision:
        raise chat.Conflict
    if payload.index is not None:
        if payload.index not in caps["indexes"]:
            raise urls.Denied
        kind = "llms" if payload.index.endswith("/llms.txt") else "sitemap"
        data = urls.fetch(payload.index, "txt" if kind == "llms" else kind)
    else:
        if urls.file_kind(scope.url) != "html":
            raise ingest.InvalidDocument
        kind = "links"
        data = urls.download(scope.url, config["AI_RESEARCH_URL_ROOTS"])
    parsed = ingest.run_parser(kind, data)
    if parsed.get("restricted") or parsed.get("refresh"):
        raise ingest.InvalidDocument
    return {
        "kind": kind,
        "count": len(parsed["links"]),
        "limited": parsed["limited"],
        "nested": parsed.get("nested", False),
    }


class Selection(BaseModel, extra="forbid"):
    positions: list[StrictInt] = Field(min_length=1, max_length=1500)


class Confirmation(Selection):
    token: UUID


class Control(BaseModel, extra="forbid"):
    action: Literal["pause", "resume"]


def capabilities(s, config):
    roots = config.get("AI_RESEARCH_URL_ROOTS", "")
    if config.get("AI_KB_WEBSITE") != "1" or s.provider != "url":
        raise urls.Denied
    root = urls.approved_root(s.url, roots)
    indexes = [
        u.strip()
        for u in config.get("AI_KB_INDEX_URLS", "").split(",")
        if urls.valid(u.strip()) and urlsplit(u.strip()).netloc == urlsplit(s.url).netloc
    ]
    methods = ["auto", "links"]
    if any(u.endswith("/llms.txt") for u in indexes):
        methods.append("llms")
    if any(u.endswith(".xml") for u in indexes):
        methods.append("sitemap")
    return {
        "root": root,
        "generation": config.get("KB_GENERATION", 0),
        "indexes": indexes,
        "methods": methods,
        "limits": {
            k: v["maximum"]
            for k, v in Discover.model_json_schema()["properties"].items()
            if "maximum" in v
        },
    }


def policy(s, config, p):
    caps = capabilities(s, config)
    directory = p["directory"]
    if not (
        directory.startswith(caps["root"])
        and directory.endswith("/")
        and s.url.startswith(directory)
        and urls.valid(directory)
    ):
        raise urls.Denied
    for prefix in p["include"] + p["exclude"]:
        if not urls.valid(prefix) or not prefix.startswith(directory):
            raise urls.Denied
    if not set(p["indexes"]) <= set(caps["indexes"]) or p["method"] not in caps["methods"]:
        raise urls.Denied
    if p["expected_revision"] != s.revision:
        raise chat.Conflict
    return fingerprint(caps)


def fingerprint(caps):
    return hashlib.sha256(repr(caps).encode()).hexdigest()


def load(db, owner, jid, config):
    j = db.execute(
        "SELECT * FROM ai_kb_url_jobs WHERE owner_id=%s AND job_id=%s AND website IS NOT NULL",
        (owner, jid),
    ).fetchone()
    if not j:
        raise website_crawl.Missing
    s = website_crawl.scope(owner, website_crawl.get(db, owner, j["source_id"]))
    if policy(s, config, j["website"]) != j["website"]["policy"]:
        raise chat.Conflict
    return j


def submit(db, s, p, key, token=None, parent=None):
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,128}", key):
        raise chat.Conflict
    db.execute("SELECT 1 FROM ai_principals WHERE owner_id=%s FOR UPDATE", (s.owner,))
    if website_crawl.get(db, s.owner, s.source, lock=True)["revision"] != p["expected_revision"]:
        raise chat.Conflict
    old = db.execute(
        "SELECT * FROM ai_kb_url_jobs WHERE owner_id=%s AND request_key=%s", (s.owner, key)
    ).fetchone()
    if old:
        if (
            old["source_id"] != s.source
            or old["website"] != p
            or old["inventory_id"] != parent
            or token
            and token != old["preview_id"]
        ):
            raise chat.Conflict
        return old["job_id"], False
    if (
        token
        and not db.execute(
            "SELECT 1 FROM ai_kb_selection WHERE token=%s AND expires_at>clock_timestamp()",
            (token,),
        ).fetchone()
    ):
        raise website_crawl.PreviewExpired
    jid = db.execute(
        """INSERT INTO ai_kb_url_jobs(owner_id,source_id,source_revision,
        preview_id,request_key,website,inventory_id)
    VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING job_id""",
        (s.owner, s.source, s.revision, token or uuid4(), key, Jsonb(p), parent),
    ).fetchone()["job_id"]
    return jid, True


def add(db, jid, url, via, depth=0, parent=None, outcome="pending"):
    return db.execute(
        """INSERT INTO ai_kb_inventory(job_id,url,via,depth,parent,outcome)
    VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (jid, url, via, depth, parent, outcome),
    ).rowcount


def discover(db, s, payload, key, config):
    p = payload.model_dump()
    p["policy"] = policy(s, config, p)
    with db.transaction():
        jid, new = submit(db, s, p, key)
        if new:
            count = 0
            for method, suffix in [("llms", "/llms.txt"), ("sitemap", ".xml")]:
                if p["method"] in ("auto", method):
                    for u in p["indexes"]:
                        if u.endswith(suffix):
                            count += add(db, jid, u, method)
            if p["method"] in ("links", "auto"):
                if s.url.startswith(tuple(p["exclude"])):
                    raise urls.Denied
                count += add(db, jid, s.url, "links")
            if not count:
                raise urls.Denied
        return jid


def select(db, owner, jid, payload, config, key=None):
    with db.transaction():
        j = load(db, owner, jid, config)
        if j["state"] != "succeeded" or j["inventory_id"]:
            raise chat.Conflict
        ids = sorted(payload.positions)
        if (
            len(ids)
            != db.execute(
                """SELECT count(*) n FROM ai_kb_inventory WHERE job_id=%s
            AND position=ANY(%s) AND outcome='eligible'""",
                (jid, ids),
            ).fetchone()["n"]
        ):
            raise chat.Conflict
        if key is None:
            row = db.execute(
                """INSERT INTO ai_kb_selection(owner_id,source_id,inventory_id,positions)
                VALUES (%s,%s,%s,%s) RETURNING token,expires_at""",
                (owner, j["source_id"], jid, ids),
            ).fetchone()
            return {
                "token": row["token"],
                "expires_at": row["expires_at"].isoformat(),
                "positions": ids,
            }
        if not db.execute(
            """SELECT 1 FROM ai_kb_selection WHERE inventory_id=%s AND token=%s
            AND positions=%s::bigint[]""",
            (jid, payload.token, ids),
        ).fetchone():
            raise chat.Conflict
        s = website_crawl.scope(owner, website_crawl.get(db, owner, j["source_id"]))
        result, new = submit(db, s, j["website"], key, payload.token, jid)
        if new:
            db.execute(
                """INSERT INTO ai_kb_inventory(job_id,url,via,depth,parent,outcome)
            SELECT %s,url,via,depth,parent,'pending' FROM ai_kb_inventory WHERE job_id=%s
            AND position=ANY(%s) ORDER BY position""",
                (result, jid, ids),
            )
        return result


def control(db, owner, jid, action, config):
    resume = action == "resume"
    if resume:
        load(db, owner, jid, config)
    if not db.execute(
        """UPDATE ai_kb_url_jobs SET state='queued',stage=%s,lease=NULL,lease_until=NULL,
        attempts=least(attempts,2),due_at=now(),updated_at=now()
        WHERE owner_id=%s AND job_id=%s AND website IS NOT NULL
        AND state IN ('queued','running') AND (stage='paused')=%s""",
        ("queued" if resume else "paused", owner, jid, resume),
    ).rowcount:
        raise chat.Conflict
    return kb_jobs.detail(db, owner, jid)


class Website(Traversal):
    """One reserved response per lease. All writes after I/O require the lease."""

    def guard(self, db):
        self.authorize(db)
        self.check(db, None)
        if (
            self.job["schedule_generation"]
            and not db.execute(
                """SELECT 1 FROM ai_kb_website_sync WHERE source_id=%s AND generation=%s
            AND next_due IS NOT NULL""",
                (self.scope.source, self.job["schedule_generation"]),
            ).fetchone()
        ):
            raise urls.Denied
        if policy(self.scope, self.config, self.p) != self.p["policy"]:
            raise urls.Denied
        if not db.execute(
            f"SELECT 1 FROM ai_kb_url_jobs WHERE {kb_jobs.CURRENT}", kb_jobs.fence(self.job)
        ).fetchone():
            raise chat.Conflict

    def publish(self, db, doc):
        self.check(db, doc["document_id"], lock=True)
        self.guard(db)
        if doc["source"] != self.url:
            raise chat.Conflict
        self.bind(db, doc, self.url, self.directory)
        db.execute(
            "UPDATE ai_kb_url_pages SET website_job=%s WHERE source_id=%s AND url=%s",
            (self.jid, self.scope.source, self.url),
        )
        self.finish(db, "unchanged" if doc["revision"] == self.previous else "imported")

    def finish(self, db, outcome, refund=0):
        self.progress(db, "checkpoint")
        db.execute(
            "UPDATE ai_kb_inventory SET outcome=%s WHERE position=%s",
            (outcome, self.page["position"]),
        )
        pending = db.execute(
            "SELECT 1 FROM ai_kb_inventory WHERE job_id=%s AND outcome='pending' LIMIT 1",
            (self.jid,),
        ).fetchone()
        if (
            not pending
            and not self.job["inventory_id"]
            and not db.execute(
                "SELECT 1 FROM ai_kb_inventory WHERE job_id=%s AND outcome='eligible' LIMIT 1",
                (self.jid,),
            ).fetchone()
        ):
            self.exclude("no_eligible_pages")
        stage = (
            "queued"
            if pending
            else ("partial" if set(self.excluded) - {"duplicate", "excluded"} else "ready")
        )
        if not db.execute(
            f"""UPDATE ai_kb_url_jobs SET state=%s,stage=%s,attempts=0,
            lease=NULL,lease_until=NULL,updated_at=now(),due_at=clock_timestamp(),
            charged_bytes=charged_bytes-%s,exclusions=%s WHERE {kb_jobs.CURRENT}""",
            (
                "queued" if pending else "succeeded",
                stage,
                refund,
                Jsonb(self.excluded),
                *kb_jobs.fence(self.job),
            ),
        ).rowcount:
            raise chat.Conflict

        if stage == "ready" and self.job["schedule_generation"] and not self.job["inventory_id"]:
            from . import kb_coverage

            kb_coverage.completed(db, self)

    def reserve(self, db):
        from time import sleep

        host = urlsplit(self.url).netloc
        try:
            chat.lock(db, "website:" + host)
        except chat.Conflict:
            db.execute(
                f"""UPDATE ai_kb_url_jobs SET state='queued',stage='waiting',
                attempts=attempts-1,due_at=now()+interval '1 second',
                lease=NULL,lease_until=NULL WHERE {kb_jobs.CURRENT}""",
                kb_jobs.fence(self.job),
            )
            return False
        with db.transaction():
            db.execute(
                "INSERT INTO ai_kb_host_clock VALUES (%s,now()) ON CONFLICT DO NOTHING", (host,)
            )
            delay = db.execute(
                """SELECT extract(epoch FROM next_read-clock_timestamp()) d
                FROM ai_kb_host_clock WHERE host=%s FOR UPDATE""",
                (host,),
            ).fetchone()["d"]
            if delay > 0:
                if delay > 1:
                    db.execute(
                        f"""UPDATE ai_kb_url_jobs SET state='queued',stage='waiting',
                        due_at=now()+%s*interval '1 second',
                        attempts=attempts-1,lease=NULL,lease_until=NULL WHERE {kb_jobs.CURRENT}""",
                        (delay, *kb_jobs.fence(self.job)),
                    )
                    return False
                sleep(float(delay))
            self.guard(db)
            if not db.execute(
                f"""UPDATE ai_kb_url_jobs SET reads=reads+1,last_read=clock_timestamp(),
                charged_bytes=charged_bytes+%s
                WHERE {kb_jobs.CURRENT} AND charged_bytes+%s<=%s AND reads<%s
                AND created_at+%s*interval '1 second'>clock_timestamp()+interval '12 seconds'""",
                (
                    url_fetch.LIMIT,
                    *kb_jobs.fence(self.job),
                    url_fetch.LIMIT,
                    self.p["max_bytes"],
                    3 * (self.p["max_pages"] + 20),
                    self.p["seconds"],
                ),
            ).rowcount:
                self.exclude("budget")
                self.progress(db, "budget")
                db.execute(
                    """UPDATE ai_kb_inventory SET outcome='budget'
                    WHERE job_id=%s AND outcome='pending'""",
                    (self.jid,),
                )
                self.finish(db, "budget")
                return False
            db.execute(
                """UPDATE ai_kb_host_clock SET next_read=clock_timestamp()
                +%s*interval '1 second' WHERE host=%s""",
                (self.p["interval"], host),
            )
            db.execute(
                "UPDATE ai_kb_inventory SET attempts=attempts+1 WHERE position=%s",
                (self.page["position"],),
            )
            return True

    def expand(self, db, found):
        p = self.p
        self.exclude("links_truncated", int(found["limited"]))
        existing = db.execute(
            "SELECT url,via FROM ai_kb_inventory WHERE job_id=%s", (self.jid,)
        ).fetchall()
        seen = {r["url"] for r in existing}
        total = sum(r["via"] == "links" for r in existing)
        depth = self.page["depth"] + 1
        for raw in found["links"]:
            path = raw.strip().split("#", 1)[0]
            if not re.fullmatch(r"[a-zA-Z0-9._~:/-]+", path) or path.startswith("//"):
                self.exclude("excluded")
                continue
            link = urljoin(self.url, path)
            # Normalize only configured directory-style links before all scope checks.
            if not found.get("nested") and link not in p["indexes"] and not link.endswith("/"):
                if "." not in link.rsplit("/", 1)[-1] and any(
                    root.endswith("/") and urls.valid(root) and link.startswith(root)
                    for root in map(str.strip, self.config.get("AI_KB_SLASH_ROOTS", "").split(","))
                ):
                    link += "/"
            if link in seen:
                self.exclude("duplicate")
                continue
            if found.get("nested"):
                if depth <= 3 and link in p["indexes"] and link.endswith(".xml"):
                    add(db, self.jid, link, "sitemap", depth, self.url)
                    seen.add(link)
                else:
                    self.exclude("index_limit")
                continue
            if (
                not urls.valid(link)
                or len(link) > 1024
                or not link.startswith(self.directory)
                or link in p["indexes"]
            ):
                self.exclude("excluded")
                continue
            try:
                kind = urls.file_kind(link)
            except ingest.InvalidDocument:
                self.exclude("excluded")
                continue
            if link.startswith(tuple(p["exclude"])) or not link.startswith(
                tuple(p["include"] or [self.directory])
            ):
                self.exclude("excluded")
                continue
            if total >= p["max_pages"] or depth > p["max_depth"]:
                self.exclude("page_limit" if total >= p["max_pages"] else "depth_limit")
                continue
            follow = bool(self.job["schedule_generation"]) or (
                kind == "html" and p["method"] in ("links", "auto")
            )
            add(db, self.jid, link, "links", depth, self.url, "pending" if follow else "eligible")
            seen.add(link)
            total += 1

    def confirm(self, db, options):
        self.jid = self.job["job_id"]
        self.p = self.job["website"]
        self.directory = self.p["directory"]
        self.excluded = self.job["exclusions"].copy()
        self.page = db.execute(
            """SELECT * FROM ai_kb_inventory WHERE job_id=%s AND outcome='pending'
            ORDER BY depth,position LIMIT 1""",
            (self.jid,),
        ).fetchone()
        self.url = self.page["url"]
        self.depth = 1
        via = self.page["via"]
        self.progress(db, "fetching")
        if self.page["attempts"] >= 3:
            self.exclude("interrupted")
            with db.transaction():
                self.finish(db, "interrupted")
            return
        if not self.reserve(db):
            return
        self.guard(db)
        refund = 0
        try:
            if via == "links":
                if "retire" in self.p:
                    try:
                        content = urls.download(self.url, self.roots)
                    except urls.Removed:
                        with db.transaction():
                            self.guard(db)
                            if not db.execute(
                                """UPDATE ai_kb_url_pages SET access_state='withdrawn'
                                WHERE page_id=%s AND source_id=%s AND url=%s
                                AND document_revision=%s AND access_state='ready'""",
                                (
                                    self.p["retire"],
                                    self.scope.source,
                                    self.url,
                                    self.p["retire_revision"],
                                ),
                            ).rowcount:
                                raise chat.Conflict
                            self.finish(db, "removed")
                    else:
                        with db.transaction():
                            self.guard(db)
                            self.finish(db, "retained", url_fetch.LIMIT - len(content))
                    return
                data = urls.download(self.url, self.roots)
                parser = "links" if urls.file_kind(self.url) == "html" else None
            else:
                if self.url not in self.p["indexes"]:
                    raise urls.Denied
                data = urls.fetch(self.url, "txt" if via == "llms" else "sitemap")
                parser = via
            refund = url_fetch.LIMIT - len(data)
            self.guard(db)
            found = ingest.run_parser(parser, data) if parser else None
            if found and found.get("restricted"):
                raise urls.Denied
            if self.job["inventory_id"]:
                if found and found.get("refresh"):
                    raise ingest.InvalidDocument
                self.previous = urls.current(db, self.scope.owner, self.url)[1]
                if (
                    self.job["schedule_generation"]
                    and not db.execute(
                        """SELECT 1 FROM ai_kb_inventory i WHERE job_id=%s AND url=%s
                    AND digest=%s AND (observation='changed')=%s""",
                        (
                            self.job["inventory_id"],
                            self.url,
                            ingest.digest(data),
                            bool(self.previous),
                        ),
                    ).fetchone()
                ):
                    raise chat.Conflict
                db.execute(
                    f"""UPDATE ai_kb_url_jobs SET charged_bytes=charged_bytes-%s
                    WHERE {kb_jobs.CURRENT}""",
                    (refund, *kb_jobs.fence(self.job)),
                )
                refund = 0
                self.index_page(db, options, None, data)
                return
            with db.transaction():
                self.progress(db, "discovering")
                transition = via == "links" and found and found.get("refresh")
                if found and (via != "links" or self.p["method"] in ("links", "auto")):
                    # Queue each target independently through the normal scope checks.
                    if via == "links":
                        found["links"] = (
                            ([transition] if transition else [])
                            + found.get("navigation", [])
                            + found["links"]
                        )
                    self.expand(db, found)
                if transition:
                    self.finish(db, "redirect", refund)
                    return
                if via == "links":
                    digest = ingest.digest(data)
                    db.execute(
                        """UPDATE ai_kb_inventory SET title=%s,digest=%s,observation=COALESCE((
                        SELECT CASE WHEN d.content_hash=%s THEN 'unchanged' ELSE 'changed' END
                        FROM ai_kb_url_pages p JOIN ai_documents d USING(document_id)
                        WHERE p.source_id=%s AND p.url=%s),'new') WHERE position=%s""",
                        (
                            (found or {}).get("title"),
                            digest,
                            digest,
                            self.scope.source,
                            self.url,
                            self.page["position"],
                        ),
                    )
                outcome = "metadata" if via != "links" else "eligible"
                if (
                    via == "links"
                    and self.p["include"]
                    and not self.url.startswith(tuple(self.p["include"]))
                ):
                    outcome = "excluded"
                self.finish(db, outcome, refund)
            return
        except urls.FetchError as exc:
            if self.page["attempts"] < 2:
                raise
            reason = exc.reason
        except website_crawl.Duplicate:
            reason = "duplicate_content"
        except ingest.InvalidDocument:
            reason = "invalid"
        except chat.Conflict:
            self.guard(db)
            reason = "conflict"
        self.exclude(reason)
        with db.transaction():
            self.finish(db, reason, refund)

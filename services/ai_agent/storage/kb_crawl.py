"""One confirmed directory traversal, resumed from committed page boundaries."""

from time import sleep

from psycopg.types.json import Jsonb

from ..rag import ingest, url_fetch
from . import chat, database, documents, research_urls
from .kb_jobs import CURRENT, Job, fence


class Traversal(Job):
    def guard(self, db):
        self.authorize(db)
        self.check(db, None)
        if not self.url.startswith(self.directory):
            raise research_urls.Denied
        research_urls.approved_root(self.url, self.roots)
        return self.pending(db)

    def reserve(self, db):
        wait = db.execute(
            f"""SELECT extract(epoch FROM
                last_read + interval '1 second' - clock_timestamp()) AS delay
            FROM ai_kb_url_jobs WHERE {CURRENT}""",
            fence(self.job),
        ).fetchone()
        if not wait:
            raise chat.Conflict
        if wait["delay"] and wait["delay"] > 0:
            sleep(min(1, float(wait["delay"])))
        self.guard(db)
        return db.execute(
            f"""UPDATE ai_kb_url_jobs SET reads=reads+1,
            charged_bytes=charged_bytes+%s,last_read=clock_timestamp()
            WHERE {CURRENT} AND reads<%s AND charged_bytes+%s<=%s
            AND (last_read IS NULL OR last_read<=clock_timestamp()-interval '1 second')
            AND created_at>clock_timestamp()-interval '108 seconds'""",
            (
                url_fetch.LIMIT,
                *fence(self.job),
                self.crawl["max_pages"],
                url_fetch.LIMIT,
                self.crawl["max_pages"] * url_fetch.LIMIT,
            ),
        ).rowcount

    def checkpoint(self, db, outcome):
        self.progress(db, "crawling")
        db.execute(
            "UPDATE ai_kb_crawl SET outcome=%s WHERE job_id=%s AND url=%s",
            (outcome, self.jid, self.url),
        )
        db.execute(
            "UPDATE ai_kb_url_jobs SET exclusions=%s WHERE job_id=%s",
            (Jsonb(self.excluded), self.jid),
        )

    def exclude(self, reason, n=1):
        if n:
            self.excluded[reason] = self.excluded.get(reason, 0) + n

    def publish(self, db, doc):
        self.check(db, doc["document_id"], lock=True)
        self.guard(db)
        if doc["source"] != self.url:
            raise chat.Conflict
        self.bind(db, doc, self.url, self.directory)
        for link in self.links:
            if link in self.seen:
                self.exclude("duplicate")
            elif len(self.seen) >= self.crawl["max_pages"]:
                self.exclude("page_limit")
            else:
                self.seen.add(link)
                db.execute(
                    """INSERT INTO ai_kb_crawl(job_id,url,depth,parent)
                  VALUES (%s,%s,%s,%s)""",
                    (self.jid, link, self.depth + 1, self.url),
                )
        self.checkpoint(db, "ready")

    def process(self, db, options):
        self.progress(db, "fetching")
        if not self.reserve(db):
            return False
        row = self.guard(db)
        data = research_urls.download(self.url, self.roots)
        self.guard(db)
        if not db.execute(
            f"""UPDATE ai_kb_url_jobs SET charged_bytes=charged_bytes-%s
            WHERE {CURRENT} AND created_at>clock_timestamp()-interval '120 seconds'""",
            (url_fetch.LIMIT - len(data), *fence(self.job)),
        ).rowcount:
            raise chat.Conflict
        self.links = []
        if research_urls.file_kind(self.url) == "html":
            found = research_urls.candidates(self.url, self.directory, data, crawl=True)
            self.exclude("filtered_or_duplicate", found["skipped"])
            self.exclude("links_truncated", int(found["limited"]))
            if self.depth < self.crawl["max_depth"]:
                self.links = [i["url"] for i in found["items"]]
            else:
                self.exclude("depth_limit", len(found["items"]))
        # Document locks are session scoped. Release them before the next network read.
        with database.connect(self.config["AI_DATABASE"]) as writer:
            return self.index_page(writer, options, row, data)

    def index_page(self, db, options, row, data):
        chat.lock(db, f"documents:{self.scope.owner}")
        did, rev = research_urls.current(db, self.scope.owner, self.url)
        match, checksum = research_urls.import_plan(
            db, self.scope.owner, self.url, data, self.namespace()
        )
        self.check_content(db, self.url, data, did, match)
        if self.depth == 0 and (
            checksum != row["checksum"]
            or rev != row["revision"]
            or (rev and did != row["document_id"])
        ):
            raise chat.Conflict
        self.progress(db, "indexing")
        documents.index(
            db,
            options,
            self.scope.owner,
            self.url,
            data,
            expected_revision=rev,
            managed=self,
            force=self.needs_reindex(db, options, match),
        )
        return True

    def confirm(self, db, options):
        self.jid = self.job["job_id"]
        self.directory = self.scope.url.rsplit("/", 1)[0] + "/"
        self.excluded = self.job["exclusions"].copy()
        while True:
            rows = db.execute(
                """SELECT url,depth,outcome FROM ai_kb_crawl
              WHERE job_id=%s ORDER BY depth,position""",
                (self.jid,),
            ).fetchall()
            self.seen = {r["url"] for r in rows}
            page = next((r for r in rows if r["outcome"] == "pending"), None)
            if not page:
                break
            self.url, self.depth = page["url"], page["depth"]
            try:
                if self.process(db, options):
                    continue
                reason = "budget"
            except (research_urls.Denied, ingest.InvalidDocument, chat.Conflict) as exc:
                if not self.depth:
                    raise
                self.guard(db)
                reason = "conflict" if isinstance(exc, chat.Conflict) else "restricted_or_invalid"
            except research_urls.FetchError:
                if not self.depth or self.job["attempts"] < 3:
                    raise
                reason = "fetch_failed"
            self.exclude(reason)
            with db.transaction():
                self.checkpoint(db, reason)
                if reason == "budget":
                    db.execute(
                        """UPDATE ai_kb_crawl SET outcome='budget'
                        WHERE job_id=%s AND outcome='pending'""",
                        (self.jid,),
                    )
                    break
        with db.transaction():
            self.check(db, None, lock=True)
            self.guard(db)
            root = db.execute(
                """SELECT d.document_id,d.revision,d.chunk_count FROM ai_documents d
                JOIN ai_kb_crawl c ON c.url=d.source WHERE c.job_id=%s AND c.depth=0
                AND c.outcome='ready' AND d.kb_source_id=%s AND d.status='ready'""",
                (self.jid, self.scope.source),
            ).fetchone()
            if not root:
                raise chat.Conflict
            self.url = self.scope.url
            super().publish(db, root)
            if any(
                k in self.excluded
                for k in (
                    "budget",
                    "conflict",
                    "restricted_or_invalid",
                    "fetch_failed",
                    "page_limit",
                    "links_truncated",
                )
            ):
                db.execute("UPDATE ai_kb_url_jobs SET stage='partial' WHERE job_id=%s", (self.jid,))

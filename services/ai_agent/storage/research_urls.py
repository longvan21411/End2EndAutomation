"""Review one public document before indexing it in the caller's private library."""

import os
import re
import subprocess
import sys
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..rag import ingest, url_fetch
from . import chat, documents


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=1024, min_length=1)


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_id: UUID


class Denied(Exception):
    pass


class Removed(Denied):
    pass


class FetchError(Exception):
    reason = "fetch_failed"
    message = "Check the HTTP response, document format and 2 MiB size limit."


class FetchTimeout(FetchError):
    reason = "timeout"
    message = "The publisher request timed out. Check network access and retry."


class ResolutionError(FetchError):
    reason = "dns_failed"
    message = "Cannot resolve the publisher hostname. Check server DNS or proxy settings."


class TLSError(FetchError):
    reason = "tls_failed"
    message = "Secure connection failed. Check the publisher certificate and server trust store."


class ConnectionFailed(FetchError):
    reason = "connection_failed"
    message = "Cannot reach the publisher. Check server network and proxy access."


def valid(url):
    if not re.fullmatch(r"https://(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,63}/[A-Za-z0-9._~/-]*", url):
        return False
    path = urlsplit(url).path
    return "//" not in path and not {".", ".."}.intersection(path.split("/"))


def approved_root(url, roots):
    allowed = [r.strip() for r in roots.split(",")]
    matches = [r for r in allowed if valid(r) and r.endswith("/") and url.startswith(r)]
    if not valid(url) or not matches:
        raise Denied
    return max(matches, key=len)


def file_kind(url):
    suffix = PurePosixPath(urlsplit(url).path).suffix.lower()
    kind = suffix[1:] if suffix in ingest.FORMATS else "html"
    if suffix and suffix not in (*ingest.FORMATS, ".htm", ".html"):
        raise ingest.InvalidDocument
    return kind


def download(url, roots):
    approved_root(url, roots)
    return fetch(url, file_kind(url))


def discover(url, roots):
    root = approved_root(url, roots)
    if file_kind(url) != "html":
        raise ingest.InvalidDocument
    return candidates(url, root, fetch(url, "html"))


def candidates(url, root, data, *, crawl=False):
    page = ingest.run_parser("links", data)
    if crawl and page.get("restricted"):
        raise Denied
    seen = {url}
    items = []
    limited = page["limited"]
    for href in page["links"]:
        path = href.strip().split("#", 1)[0]
        if not path or not re.fullmatch(r"[a-zA-Z0-9._~:/-]+", path):
            continue
        try:
            link = urljoin(url, path)
            if link in seen or len(link) > 1024 or not link.startswith(root) or not valid(link):
                continue
            kind = file_kind(link)
        except (ValueError, ingest.InvalidDocument):
            continue
        if len(items) == 50:
            limited = True
            break
        seen.add(link)
        items.append({"url": link, "kind": kind})
    result = {"items": items, "limited": limited}
    if crawl:
        result["skipped"] = len(page["links"]) - len(items)
    return result


def fetch(url, kind):
    env = {}
    hosts = os.getenv("AI_URL_PROXY_HOSTS", "").split(",")
    if valid(url) and urlsplit(url).hostname in {h.strip() for h in hosts}:
        if not os.getenv("AI_URL_PROXY"):
            raise ConnectionFailed
        env["AI_URL_PROXY"] = os.environ["AI_URL_PROXY"]
    try:
        result = subprocess.run(
            [sys.executable, "-I", url_fetch.__file__, kind],
            input=url.encode("ascii"),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise FetchTimeout from exc
    except OSError as exc:
        raise FetchError from exc
    failure = {5: ResolutionError, 6: TLSError, 7: FetchTimeout, 8: ConnectionFailed}
    if result.returncode in failure:
        raise failure[result.returncode]
    if result.returncode == 4:
        raise Removed
    if result.returncode == 3:
        raise Denied
    if result.returncode or not 0 < len(result.stdout) <= url_fetch.LIMIT:
        raise FetchError
    return result.stdout


def current(db, owner, url):
    row = db.execute(
        "SELECT document_id, revision, status FROM ai_documents WHERE owner_id=%s AND source=%s",
        (owner, url),
    ).fetchone()
    if row and row["status"] == "deleting":
        raise chat.Conflict
    return (row["document_id"], row["revision"]) if row else (None, 0)


def preview(db, options, owner, url, roots):
    data = download(url, roots)
    return stage(db, options, owner, url, data)


def import_plan(db, owner, url, data, namespace):
    match = db.execute(
        """SELECT document_id,source,revision,status FROM ai_documents
        WHERE owner_id=%s AND content_hash=%s AND revision>0 AND status!='deleting'""",
        (owner, ingest.digest(data)),
    ).fetchone()
    if (
        match
        and match["status"] != "ready"
        and not (namespace.startswith(b"kb_url:") and match["source"] == url)
    ):
        raise chat.Conflict
    # Bind the duplicate decision as well as the fetched bytes to the preview.
    identity = f"{match['document_id']}:{match['revision']}" if match else "new"
    checksum = ingest.digest(namespace + identity.encode() + b"\0" + data)
    return match, checksum


def stage(db, options, owner, url, data, namespace=b"", *, managed=None):
    from psycopg.types.json import Jsonb

    chunks = ingest.split(url, data, options)
    chat.lock(db, f"documents:{owner}")
    did, revision = current(db, owner, url)
    match, checksum = import_plan(db, owner, url, data, namespace)
    if managed:
        managed.check_content(db, url, data, did, match)
    elif (
        match
        and db.execute(
            "SELECT kb_source_id FROM ai_documents WHERE document_id=%s", (match["document_id"],)
        ).fetchone()["kb_source_id"]
    ):
        raise chat.Conflict
    result = db.execute(
        """INSERT INTO ai_research_url_previews
        (owner_id, source, checksum, document_id, revision, expires_at,
         purpose,source_id,source_revision,crawl,grant_id)
        VALUES (%s,%s,%s,%s,%s,now()+interval '10 minutes',%s,%s,%s,%s,%s)
        ON CONFLICT (owner_id) DO UPDATE SET preview_id=excluded.preview_id,
        source=excluded.source, checksum=excluded.checksum, document_id=excluded.document_id,
        revision=excluded.revision, expires_at=excluded.expires_at,
        purpose=excluded.purpose,source_id=excluded.source_id,source_revision=excluded.source_revision,
        crawl=excluded.crawl,grant_id=excluded.grant_id
        RETURNING preview_id,source,revision,expires_at""",
        (
            owner,
            url,
            checksum,
            did,
            revision,
            "kb_url" if managed else "research",
            managed.scope.source if managed else None,
            managed.scope.revision if managed else None,
            Jsonb(managed.crawl) if managed and managed.crawl else None,
            managed.grant_id if managed else None,
        ),
    ).fetchone()
    return {
        **result,
        "action": ("unchanged" if match["source"] == url else "reuse")
        if match
        else ("replace" if revision else "create"),
        "duplicate": match,
        "bytes": len(data),
        "chunk_count": len(chunks),
        "excerpt": "\n".join(chunk for chunk, _ in chunks[:3])[:1000],
    }


def confirm(db, options, owner, token, roots):
    return commit_preview(db, options, owner, token, lambda url: download(url, roots))


def commit_preview(db, options, owner, token, fetch_page, namespace=b""):
    row = db.execute(
        """SELECT source,checksum,document_id,revision FROM ai_research_url_previews
        WHERE owner_id=%s AND preview_id=%s AND purpose='research' AND expires_at>now()""",
        (owner, token),
    ).fetchone()
    if not row:
        raise chat.Conflict
    url = row["source"]
    data = fetch_page(url)
    chat.lock(db, f"documents:{owner}")
    _, checksum = import_plan(db, owner, url, data, namespace)
    if (
        not db.execute(
            """DELETE FROM ai_research_url_previews
        WHERE owner_id=%s AND preview_id=%s AND purpose='research' AND expires_at>now()
        RETURNING 1""",
            (owner, token),
        ).fetchone()
        or checksum != row["checksum"]
        or current(db, owner, url) != (row["document_id"], row["revision"])
    ):
        raise chat.Conflict
    provider = namespace.split(b":", 1)[0].decode() if namespace else "url"
    doc, status = documents.index(
        db, options, owner, url, data, expected_revision=row["revision"], provider=provider
    )
    sync = db.execute(
        "SELECT auto_update,next_check,outcome FROM ai_research_sync WHERE document_id=%s",
        (doc["document_id"],),
    ).fetchone()
    if sync:
        doc["sync"] = sync
    return documents.with_preview(db, doc), status

"""Read one file from a configured SharePoint Online document library."""

import json
import re
from http.client import HTTPException
from urllib.parse import quote, unquote

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..rag import ingest, url_fetch
from . import research_urls as urls


class File(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=400)


class Denied(Exception):
    pass


class Unavailable(Exception):
    pass


def segment(value):
    return bool(
        value
        and value == value.strip()
        and not value.endswith(".")
        and value.isprintable()
        and not re.search(r"""[/\\%?#:'"*<>|]""", value)
    )


def grant(config, subject):
    library = (config.get("AI_SHAREPOINT_LIBRARY") or "").rstrip("/")
    match = re.fullmatch(
        r"https://([a-z0-9][a-z0-9-]{0,62}\.sharepoint\.com)(/(?:sites|teams)/([^/]+))/([^/]+)",
        library,
    )
    if not match:
        return None
    host, site, name, folder = match.groups()
    if not all(segment(unquote(s)) for s in (name, folder)):
        return None
    try:
        tokens = json.loads(config.get("AI_SHAREPOINT_TOKENS") or "{}")
        token = tokens[subject]
        if (
            not isinstance(token, str)
            or not re.fullmatch(r"[!-~]+", token)
            or list(tokens.values()).count(token) != 1
        ):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return Connector(host, quote(unquote(site)), quote(unquote(folder)), SecretStr(token))


def download(host, endpoint, token):
    conn = url_fetch.PublicHTTPS(host, timeout=5)
    try:
        conn.request(
            "GET",
            endpoint,
            headers={
                "Authorization": "Bearer " + token.get_secret_value(),
                "Accept-Encoding": "identity",
            },
        )
        with conn.getresponse() as response:
            if response.status in (403, 404, 410):
                raise Denied
            if (
                response.status != 200
                or response.headers.get_content_type()
                in {"text/html", "application/xhtml+xml", "application/xml"}
                or response.getheader("Content-Encoding", "identity").lower() != "identity"
            ):
                raise Unavailable
            size = response.getheader("Content-Length")
            if size is not None and not 0 < int(size) <= url_fetch.LIMIT:
                raise Unavailable
            data = response.read(url_fetch.LIMIT + 1)
            if (
                not data
                or len(data) > url_fetch.LIMIT
                or (size is not None and len(data) != int(size))
            ):
                raise Unavailable
            return data
    except (OSError, ValueError, HTTPException) as exc:
        raise Unavailable from exc
    finally:
        conn.close()


class Connector:
    def __init__(self, host, site, folder, token):
        self.host = host
        self.site = site
        self.directory = f"{site}/{folder}/"
        self.base = f"https://{host}{self.directory}"
        self.token = token
        self.namespace = ("sharepoint:" + self.base + "\n").encode()

    def read(self, url):
        if not url.startswith(self.base):
            raise Denied
        path = unquote(url[len(self.base) :])
        if not all(segment(s) for s in path.split("/")) or self.base + quote(path) != url:
            raise Denied
        if not path.lower().endswith(ingest.FORMATS):
            raise ingest.InvalidDocument
        target = self.directory + quote(path)
        endpoint = f"{self.site}/_api/web/GetFileByServerRelativePath(decodedUrl='{target}')/$value"
        return download(self.host, endpoint, self.token)

    def preview(self, db, options, owner, path):
        url = self.base + quote(path)
        return urls.stage(db, options, owner, url, self.read(url), self.namespace)

    def confirm(self, db, options, owner, token):
        return urls.commit_preview(db, options, owner, token, self.read, self.namespace)

"""Private Confluence Cloud snapshots using an individual delegated grant."""

import json
import re
from html import escape
from http.client import HTTPException
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..rag import url_fetch
from . import research_urls as urls


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")


class Denied(Exception):
    pass


class Unavailable(Exception):
    pass


def grant(config, subject):
    site = config.get("AI_CONFLUENCE_SITE") or ""
    spaces = {s.strip() for s in (config.get("AI_CONFLUENCE_SPACES") or "").split(",")}
    try:
        cloud = UUID(config.get("AI_CONFLUENCE_CLOUD_ID") or "")
        tokens = json.loads(config.get("AI_CONFLUENCE_TOKENS") or "{}")
        token = tokens[subject]
        if (
            not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,62}\.atlassian\.net", site)
            or not all(re.fullmatch(r"[1-9][0-9]{0,18}", s) for s in spaces)
            or not isinstance(token, str)
            or not re.fullmatch(r"[!-~]+", token)
            or list(tokens.values()).count(token) != 1
        ):
            return None
        return Connector(site, cloud, spaces, SecretStr(token))
    except (ValueError, KeyError, TypeError):
        return None


def request_page(cloud, page_id, token):
    conn = url_fetch.PublicHTTPS("api.atlassian.com", timeout=5)
    try:
        conn.request(
            "GET",
            f"/ex/confluence/{cloud}/wiki/api/v2/pages/{page_id}?body-format=storage",
            headers={
                "Accept": "application/json",
                "Authorization": "Bearer " + token.get_secret_value(),
            },
        )
        with conn.getresponse() as response:
            if response.status in (403, 404, 410):
                raise Denied
            if response.status != 200 or response.headers.get_content_type() != "application/json":
                raise Unavailable
            raw = response.read(url_fetch.LIMIT + 1)
            if len(raw) > url_fetch.LIMIT:
                raise Unavailable
            return json.loads(raw)
    except (ValueError, OSError, HTTPException, RecursionError) as exc:
        raise Unavailable from exc
    finally:
        conn.close()


class Connector:
    def __init__(self, site, cloud, spaces, token):
        self.base = site + "/wiki"
        self.cloud = cloud
        self.spaces = spaces
        self.token = token
        self.namespace = f"confluence:{cloud}:".encode()

    def read(self, page_id):
        page = request_page(self.cloud, page_id, self.token)
        try:
            space = page["spaceId"]
            if (
                page["id"] != page_id
                or page["status"] != "current"
                or space not in self.spaces
                or page["_links"]["base"].rstrip("/") != self.base
            ):
                raise Denied
            version = page["version"]["number"]
            title = page["title"]
            body = page["body"]["storage"]["value"]
            if (
                type(version) is not int
                or version < 1
                or not isinstance(body, str)
                or not body.strip()
            ):
                raise Unavailable
            data = (
                f"<h1>{escape(title)}</h1><p>Space {space} · Version {version}</p>{body}".encode()
            )
            if len(data) > url_fetch.LIMIT:
                raise Unavailable
            return data
        except (AttributeError, TypeError, KeyError, UnicodeError) as exc:
            raise Unavailable from exc

    def preview(self, db, options, owner, page_id):
        url = f"{self.base}/pages/viewpage.action?pageId={page_id}"
        return urls.stage(db, options, owner, url, self.read(page_id), self.namespace)

    def load(self, url):
        match = re.fullmatch(
            re.escape(self.base + "/pages/viewpage.action?pageId=") + r"([1-9][0-9]{0,18})", url
        )
        if not match:
            raise Denied
        return self.read(match[1])

    def confirm(self, db, options, owner, token):
        return urls.commit_preview(db, options, owner, token, self.load, self.namespace)

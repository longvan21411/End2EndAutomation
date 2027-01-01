"""Account-bound adapters for explicitly configured enterprise sources."""

import hashlib
import json
import re
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

from ..rag import ingest
from . import confluence, research_urls, sharepoint

PROVIDERS = {"confluence": confluence, "sharepoint": sharepoint}


@dataclass(frozen=True)
class Adapter:
    reader: confluence.Connector | sharepoint.Connector
    grant_id: str

    def resource(self, url):
        if isinstance(self.reader, confluence.Connector):
            prefix = self.reader.base + "/pages/viewpage.action?pageId="
            if url.startswith(prefix) and re.fullmatch("[1-9][0-9]{0,18}", url[len(prefix) :]):
                return url[len(prefix) :]
        else:
            path = unquote(url[len(self.reader.base) :])
            if (
                len(path) <= 400
                and self.reader.base + quote(path) == url
                and all(sharepoint.segment(s) for s in path.split("/"))
                and path.lower().endswith(ingest.FORMATS)
            ):
                return path
        raise research_urls.Denied

    def read(self, url):
        resource = self.resource(url)
        if isinstance(self.reader, confluence.Connector):
            return self.reader.read(resource)
        return self.reader.read(self.reader.base + quote(resource))


def resolve(config, subject, provider):
    module = PROVIDERS.get(provider)
    reader = module.grant(config, subject) if module else None
    if not reader:
        raise research_urls.Denied
    # Bind rotation and allowlist changes without sending credentials to the database.
    scope = [
        subject,
        provider,
        reader.base,
        reader.namespace.decode(),
        sorted(getattr(reader, "spaces", ())),
        reader.token.get_secret_value(),
    ]
    return Adapter(reader, hashlib.sha256(json.dumps(scope).encode()).hexdigest())


def request_grants(db, config, subject):
    grants = {}
    for provider in PROVIDERS:
        try:
            grants[provider] = resolve(config, subject, provider)
        except research_urls.Denied:
            continue
        db.execute(
            "SELECT set_config(%s,%s,false)", (f"ai.{provider}_grant", grants[provider].grant_id)
        )
    return grants


def resource(provider, url, grants):
    if provider == "url":
        if (urlsplit(url).hostname or "").endswith((".atlassian.net", ".sharepoint.com")):
            raise research_urls.Denied
        return None
    if not grants or provider not in grants:
        raise research_urls.Denied
    return grants[provider].resource(url)

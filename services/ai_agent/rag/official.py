"""Reviewed, immutable upstream Markdown sections. No caller-provided fetch URLs."""

import re
from time import monotonic

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ingest import InvalidDocument, Unavailable, digest

# Publisher -> upstream repository, documentation subtree, explicit question vocabulary.
SOURCES = {
    "react": ("reactjs/react.dev", "src/content/", r"react(?:\.js|js)?|jsx|tsx"),
    "node": ("nodejs/node", "doc/api/", r"node(?:\.js|js|\s+js)"),
    "express": ("expressjs/expressjs.com", "en/", r"express(?:\.js|js)?"),
    "typescript": ("microsoft/TypeScript-Website", "packages/documentation/", r"typescript"),
    "mdn": ("mdn/content", "files/en-us/", r"mdn"),
    "vite": ("vitejs/vite", "docs/", r"vite"),
    "playwright": ("microsoft/playwright", "docs/src/", r"playwright"),
    "vitest": ("vitest-dev/vitest", "docs/", r"vitest"),
}
VERSION = r"[0-9]{1,4}(?:\.[0-9]{1,4}){0,2}"
MAX_FILE = 2_000_000


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    publisher: str
    version: str = Field(pattern=rf"^{VERSION}$")
    commit: str = Field(pattern="^[0-9a-f]{40}$")
    path: str = Field(max_length=300, pattern=r"^[A-Za-z0-9_./ -]+\.mdx?$")
    section: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f\x7f]+$")
    rights: str = Field(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f\x7f]+$")
    file_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    approved: bool

    @model_validator(mode="after")
    def validate_source(self):
        if (
            not self.approved
            or self.publisher not in SOURCES
            or not self.path.startswith(SOURCES[self.publisher][1])
            or any(p in ("", ".", "..") for p in self.path.split("/"))
        ):
            raise ValueError("Unapproved source")
        return self

    @property
    def url(self):
        repository = SOURCES[self.publisher][0]
        path = self.path.replace(" ", "%20")
        return f"https://raw.githubusercontent.com/{repository}/{self.commit}/{path}"

    @property
    def source(self):
        key = digest(f"{self.path}\n{self.section}".encode())[:20]
        return f"official/{self.publisher}/{self.version}/{key}.md"

    def metadata(self):
        return {
            "publisher": self.publisher,
            "version": self.version,
            "url": self.url,
            "section": self.section,
            "rights": self.rights,
            "file_sha256": self.file_sha256,
        }


class Retirement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(gt=0, le=2147483647)


def fetch(publication):
    start = monotonic()
    data = bytearray()
    try:
        with httpx.stream(
            "GET",
            publication.url,
            timeout=10,
            follow_redirects=False,
            trust_env=False,
            headers={"Accept-Encoding": "identity"},
        ) as response:
            if response.is_redirect:
                raise InvalidDocument
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity") != "identity":
                raise InvalidDocument
            for block in response.iter_bytes():
                if len(data) + len(block) > MAX_FILE or monotonic() - start > 20:
                    raise InvalidDocument
                data.extend(block)
    except httpx.HTTPError as exc:
        raise Unavailable from exc
    if digest(data) != publication.file_sha256:
        raise InvalidDocument
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeError as exc:
        raise InvalidDocument from exc
    # Accept a single exact ATX heading, never infer a section from arbitrary text.
    headings = []
    fence = None
    for match in re.finditer(r"^ {0,3}(?:(#{1,6})[ \t]+(.+)|(`{3,}|~{3,})(.*))$", text, re.M):
        marker = match[3]
        if marker:
            if not fence:
                fence = marker
            elif marker.startswith(fence) and not match[4].strip():
                fence = None
        elif not fence:
            headings.append(match)
    hits = [h for h in headings if h[2].strip() == publication.section]
    if len(hits) != 1:
        raise InvalidDocument
    heading = hits[0]
    end = next(
        (
            h.start()
            for h in headings
            if h.start() > heading.start() and len(h[1]) <= len(heading[1])
        ),
        len(text),
    )
    if not text[heading.end() : end].strip():
        raise InvalidDocument
    return text[heading.start() : end].strip().encode()


def select(question, rows):
    """Use the original question across all search refinements. Never guess latest."""
    targets = []
    for publisher, (_, _, pattern) in SOURCES.items():
        matches = list(
            re.finditer(
                rf"\b(?:{pattern})\b(?:[ \t@]*(?:version\s*)?v?({VERSION})\b)?", question, re.I
            )
        )
        versions = {m[1] for m in matches if m[1]}
        if matches and (versions or any(r["publisher"] == publisher for r in rows)):
            targets.append((publisher, versions))
    if not targets:
        return None, None
    explicit = [t for t in targets if t[1]]
    if len(explicit or targets) != 1:
        return [], "Specify one documentation publisher and version per question."
    publisher, versions = (explicit or targets)[0]
    if len(versions) > 1:
        return [], f"Conflicting {publisher} versions. Specify one version."
    version = next(iter(versions), None)
    candidates = [r for r in rows if r["publisher"] == publisher]
    if version:
        # Prefer the most specific approved prefix. Never infer a narrower release.
        candidates = [
            r
            for r in candidates
            if r["version"] == version or version.startswith(r["version"] + ".")
        ]
        if candidates:
            length = max(len(r["version"]) for r in candidates)
            candidates = [r for r in candidates if len(r["version"]) == length]
    if not candidates:
        return [], f"No approved {publisher} documentation matches version {version}."
    if len({r["version"] for r in candidates}) != 1:
        return (
            [],
            f"Conflicting {publisher} documentation versions. Specify a more precise version.",
        )
    return candidates, None

"""Operator-reviewed Markdown sections. Source URLs are citation data, never fetched."""

import re
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ingest import digest

SKILL = "ui_knowledge_search"
HOSTS = {
    "wcag": "www.w3.org",
    "apg": "www.w3.org",
    "mdn": "developer.mozilla.org",
    "heuristics": "www.nngroup.com",
    "responsive": "web.dev",
    "inclusive": "inclusivedesign.microsoft.com",
    "material": "m3.material.io",
    "apple": "developer.apple.com",
    "fluent": "fluent2.microsoft.design",
    "carbon": "carbondesignsystem.com",
}
CONFLICT = (
    "Conflicting design guidance. Review the approved rules with the project owner. "
    "Project preferences cannot waive accessibility requirements."
)
STALE = "Design guidance is expired or its index is stale. Refresh the approved section."


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00]+$")
    top_k: int = Field(default=5, ge=1, le=20)
    namespace: Literal["global", "project", "both"] = "both"


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    namespace: Literal["global", "project"]
    authority: str = Field(pattern=r"^[a-z]{2,20}$")
    version: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,40}$")
    language: str = Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$", max_length=35)
    rights: str = Field(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f]+$")
    approved: bool
    normative: bool = False
    url: str = Field(max_length=500, pattern=r"^https://[A-Za-z0-9./_~-]+#[A-Za-z0-9._:-]+$")
    markdown: str = Field(min_length=5, max_length=50000)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    valid_days: int = Field(ge=1, le=365)
    rule: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")
    value: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")

    @model_validator(mode="after")
    def validate_section(self):
        url = urlsplit(self.url)
        heading, _, body = self.markdown.partition("\n")
        if (
            not self.approved
            or (self.normative and self.authority != "wcag")
            or digest(self.markdown.encode()) != self.sha256
            or not re.fullmatch(r"#{1,6} [^\x00-\x1f]{1,160}", heading)
            or not body.strip()
            or re.search(r"^ {0,3}#{1,6}\s", body, re.M)
            or not url.hostname
            or ".." in url.path.split("/")
            or (self.namespace == "project") != (self.authority == "project")
            or (self.namespace == "global" and HOSTS.get(self.authority) != url.hostname)
            or (
                self.authority == "wcag"
                and (self.version != "2.2" or not url.path.startswith("/TR/WCAG22/"))
            )
            or (self.authority == "apg" and not url.path.startswith("/WAI/ARIA/apg/"))
        ):
            raise ValueError("Unapproved design source")
        return self

    def publication(self, project):
        policy = self.model_dump(include={"namespace", "language", "valid_days", "rule", "value"})
        policy.update(
            project=project if self.namespace == "project" else None,
            kind="normative" if self.normative else "convention",
        )
        key = digest(f"{policy['project']}\n{self.language}\n{self.url}".encode())
        return f"official/design/{key}.md", {
            "publisher": "design-" + self.authority,
            "version": self.version,
            "url": self.url,
            "section": self.markdown.split("\n", 1)[0].lstrip("# ").strip(),
            "rights": self.rights,
            "file_sha256": self.sha256,
            "design": policy,
        }


def permitted(agent):
    return bool(agent and agent.can("ui_ux", SKILL) and agent.can("research", "knowledge"))


def allowed(row, agent):
    policy = row["design"]
    return bool(
        policy
        and (
            agent is None
            or (
                permitted(agent)
                and row["document_id"] in agent.documents
                and (policy["namespace"] == "global" or policy["project"] == agent.id)
            )
        )
    )


def fresh(row):
    return (datetime.now(UTC) - row["retrieved_at"]).days < row["design"]["valid_days"]


def select(rows, agent, namespace, question):
    candidates = [
        r
        for r in rows
        if not r["retired_at"]
        and allowed(r, agent)
        and namespace in ("both", r["design"]["namespace"])
    ]
    wcag = re.search(r"\bWCAG\b", question, re.I)
    if wcag:
        versions = set(re.findall(r"\bWCAG\s*(?:v|version\s*)?(\d+(?:\.\d+)*)", question, re.I))
        if (
            versions
            and versions != {"2.2"}
            or not any(r["publisher"] == "design-wcag" for r in candidates)
        ):
            return [], "No approved matching WCAG guidance. Only WCAG 2.2 is supported."
    if any(not fresh(r) or not r["indexed"] for r in candidates):
        return [], STALE
    rules = {}
    for row in candidates:
        rule = row["design"]
        value = rule["value"].casefold()
        if rules.setdefault(rule["rule"], value) != value:
            return [], CONFLICT + " Rule: " + rule["rule"]
    if wcag:
        candidates = [r for r in candidates if r["publisher"] == "design-wcag"]
    return candidates, None

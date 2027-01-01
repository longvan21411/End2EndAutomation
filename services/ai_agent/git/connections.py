"""A User Agent ID is the project boundary, as for assigned documents."""

import json
import os
import re
from typing import Literal
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .indexing import retire
from .providers import GitHub, GitLab, Local, Unavailable, valid_path, valid_ref
from .write_catalog import WRITES


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    provider: Literal["local", "github", "gitlab"]
    name: str = Field(pattern=r"^[\w .-]{1,64}$")
    locator: str = Field(min_length=1, max_length=300)
    credential: str = Field(default="", pattern=r"^[A-Z0-9_]{0,48}$")
    branch: str
    refs: list[str] = Field(min_length=1, max_length=50)
    paths: list[str] = Field(min_length=1, max_length=50)
    subjects: list[str] = Field(min_length=1, max_length=50)
    options: list[Literal["documentation", "source", "configuration", "history", "pull_requests"]]
    writes: list[str] = Field(default_factory=list, max_length=8)
    repository_id: UUID | None = None
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_scope(self):
        if (
            not set(self.writes) <= WRITES.keys()
            or (self.writes and self.provider != "local")
            or not all(valid_ref(r) for r in self.refs)
            or self.branch.startswith("refs/")
            or self.branch not in self.refs
            or not all(p == "*" or valid_path(p) for p in self.paths)
            or len(set(self.subjects)) != len(self.subjects)
            or bool(self.repository_id) != bool(self.revision)
            or (
                self.provider == "local"
                and (self.credential or not re.fullmatch(r"[\w-]+", self.locator))
            )
            or (self.provider != "local" and not self.credential)
        ):
            raise ValueError
        return self


def provider(project, subject, p):
    try:
        entries = json.loads(os.getenv("AI_GIT_TARGETS", "[]"))
        for t in entries:
            if (
                t["project"] == project
                and t["provider"] == p.provider
                and t["locator"] == p.locator
                and t.get("credential", "") == p.credential
                and subject in p.subjects
                and isinstance(t["subjects"], list)
                and isinstance(t["paths"], list)
                and isinstance(t["refs"], list)
                and set(p.subjects) <= set(t["subjects"])
                and set(p.refs) <= set(t["refs"])
                and set(p.paths) <= set(t["paths"])
            ):
                if p.provider == "local":
                    adapter = Local(t["root"])
                    adapter.target = (
                        t
                        if all(
                            isinstance(t.get(key, []), list)
                            and all(isinstance(v, str) for v in t.get(key, []))
                            for key in (
                                "writes",
                                "writers",
                                "writable_refs",
                                "protected",
                                "mirror_refs",
                            )
                        )
                        else {}
                    )
                    return adapter
                return (GitHub if p.provider == "github" else GitLab)(p.locator, p.credential)
    except (KeyError, TypeError, ValueError, OSError, RuntimeError):
        pass
    raise Unavailable


def assigned(db, project, subject, admin=False, identifier=None):
    rows = db.execute(
        """SELECT r.*, a.refs,a.paths,a.skills,a.mode,
        ARRAY(SELECT subject FROM ai_git_repository_access
              WHERE repository_id=r.repository_id ORDER BY subject) subjects
        FROM ai_git_repositories r JOIN ai_git_repository_access a
          USING(project,repository_id,revision)
        WHERE project=%s AND a.agent_id=%s AND a.subject=%s AND r.status='connected'
        AND (%s::uuid IS NULL OR r.repository_id=%s) ORDER BY r.repository_id DESC""",
        (project, project, subject, identifier, identifier),
    ).fetchall()
    for row in rows:
        p = Policy(**{k: row[k] for k in Policy.model_fields})
        try:
            adapter = provider(project, subject, p)
        except Unavailable:
            continue
        if row["mode"] != "approval":
            row["skills"] = [s for s in row["skills"] if s not in WRITES]
        if identifier:
            yield p, adapter, row["skills"]
        else:
            item = p.model_dump(
                mode="json", exclude=set() if admin else {"credential", "subjects", "locator"}
            )
            if admin:
                item["changes"] = db.execute(
                    """SELECT revision,changed_at,actor,policy FROM ai_git_repository_changes
                WHERE repository_id=%s ORDER BY revision DESC LIMIT 20""",
                    (p.repository_id,),
                ).fetchall()
            yield dict(
                item,
                staging_branches=[
                    ref
                    for ref in p.refs
                    if ref.startswith("agent/")
                    and ref != p.branch
                    and ref in adapter.target.get("writable_refs", [])
                    and ref not in adapter.target.get("protected", [])
                ]
                if getattr(adapter, "target", {}).get("web_patch_stage") is True
                and p.paths == ["*"]
                and "history" in p.options
                else [],
                operations=adapter.operations,
                write_grants=sorted(
                    set(p.writes)
                    & set(row["skills"])
                    & set(getattr(adapter, "target", {}).get("writes", []))
                )
                if subject in getattr(adapter, "target", {}).get("writers", [])
                else [],
                grants=sorted(set(row["skills"]) & set(adapter.operations)),
            )


def save(db, project, owner, p, skills, adapter):
    target = getattr(adapter, "target", {})
    if not set(p.writes) <= set(target.get("writes", [])):
        raise Unavailable
    if not set(p.writes) <= set(skills):
        raise Unavailable
    skills = [s for s in skills if s not in WRITES or s in p.writes]
    with db.transaction():
        if p.repository_id:
            row = db.execute(
                """UPDATE ai_git_repositories SET name=%s,branch=%s,options=%s,
              revision=revision+1, updated_at=now() WHERE project=%s
               AND repository_id=%s AND revision=%s
              AND provider=%s AND locator=%s AND credential=%s RETURNING repository_id,revision""",
                (
                    p.name,
                    p.branch,
                    p.options,
                    project,
                    p.repository_id,
                    p.revision,
                    p.provider,
                    p.locator,
                    p.credential,
                ),
            ).fetchone()
            if not row:
                raise Unavailable
            # Immediately remove derived data when a policy is replaced.
            retire(db, p.repository_id)
            db.execute(
                "DELETE FROM ai_agent_project_profiles WHERE repository_id=%s", (p.repository_id,)
            )
            db.execute(
                "DELETE FROM ai_ui_project_profiles WHERE repository_id=%s", (p.repository_id,)
            )
            db.execute(
                "DELETE FROM ai_git_sync_schedules WHERE repository_id=%s", (p.repository_id,)
            )
            db.execute("DELETE FROM ai_git_branches WHERE repository_id=%s", (p.repository_id,))
            db.execute("DELETE FROM ai_git_commits WHERE repository_id=%s", (p.repository_id,))
            db.execute(
                "DELETE FROM ai_git_repository_access WHERE repository_id=%s", (p.repository_id,)
            )
        else:
            row = db.execute(
                """INSERT INTO ai_git_repositories
             (project,name,provider,locator,credential,branch,options)
             VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING repository_id,revision""",
                (project, p.name, p.provider, p.locator, p.credential, p.branch, p.options),
            ).fetchone()
        db.execute(
            "UPDATE ai_git_repositories SET writes=%s WHERE repository_id=%s",
            (p.writes, row["repository_id"]),
        )
        for subject in p.subjects:
            writer = bool(p.writes and subject in target.get("writers", []))
            db.execute(
                """INSERT INTO ai_git_repository_access
            (project,repository_id,agent_id,subject,refs,paths,skills,revision,mode)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    project,
                    row["repository_id"],
                    project,
                    subject,
                    p.refs,
                    p.paths,
                    skills if writer else [s for s in skills if s not in WRITES],
                    row["revision"],
                    "approval" if writer else "read",
                ),
            )
        audit = p.model_dump(exclude={"repository_id", "revision", "credential", "locator"})
        db.execute(
            """INSERT INTO ai_git_repository_changes(repository_id,revision,actor,policy)
          VALUES (%s,%s,%s,%s)""",
            (row["repository_id"], row["revision"], owner, Jsonb(dict(audit, skills=skills))),
        )
        return row

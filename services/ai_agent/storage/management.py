"""Managed profile selection, optimistic edits and owner-scoped execution summaries."""

from pydantic import BaseModel, ConfigDict, Field

from ..agents import registry
from . import agent_versions, chat, documents, git_sources
from .research import CollectionPin


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: registry.Assistant
    enabled: bool = Field(strict=True)
    revision: int = Field(ge=0, strict=True)


def directory(db, raw):
    # Explicit deployment configuration always wins, including subject restrictions.
    configured = registry.configured(raw)
    entries = {
        key: (agent, True, 0, "environment" if raw and key != "general" else "builtin")
        for key, agent in configured.items()
    }
    for row in db.execute(
        """SELECT agent_id,configuration->'profile' AS profile,enabled,revision
        FROM ai_user_agents JOIN ai_agent_versions USING(agent_id,version) ORDER BY agent_id"""
    ).fetchall():
        key = row["agent_id"]
        if key == "general" or (raw and key in configured):
            continue
        agent = registry.Assistant.model_validate(row["profile"])
        if agent.id != key:
            raise ValueError("Invalid profile binding")
        entries[key] = (agent, row["enabled"], row["revision"], "database")
    return entries


def available(entries, subject):
    return {
        key: agent
        for key, (agent, enabled, _, _) in entries.items()
        if enabled and (agent.subjects is None or subject in agent.subjects)
    }


def chat_catalog(db, owner, repo, agents):
    result = registry.catalog(agents)
    ids = {doc for agent in agents.values() for doc in agent.retrieval_documents}
    accessible = {}
    if ids:
        rows = db.execute(
            f"""SELECT document_id,scope FROM ai_documents WHERE {documents.ACCESS}
            AND source NOT LIKE 'official/requirements/%%'
            AND revision>0 AND document_id=ANY(%s::uuid[])""",
            (owner, repo, list(ids)),
        )
        accessible = {r["document_id"]: r["scope"] for r in rows}
    for item in result["user"]:
        agent = agents[item["id"]]
        if agent.id != "general":
            item["available_sources"] = sorted(
                {accessible.get(doc) for doc in agent.retrieval_documents} & agent.sources
            )
    return result


class Playground(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    agent_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    prompt: str = Field(min_length=1, max_length=8000, pattern=r"^[^\x00]+$")
    draft: Change | None = None
    collection: CollectionPin | None = None
    creating: bool = Field(default=False, strict=True)


def validate_change(db, raw, owner, repo, change, creating):
    """Hold the profile lock through validation and snapshot creation."""
    agent = change.profile
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("profile:" + agent.id,))
    current = directory(db, raw).get(agent.id)
    if creating != (current is None) or change.revision != (current[2] if current else 0):
        raise chat.Conflict
    if current and (agent.id == "general" or current[3] == "environment"):
        raise PermissionError
    if not agent.subjects and agent.subjects is not None:
        raise ValueError("Empty access list")
    # A manager may keep existing assignments but cannot add inaccessible sources.
    added = set(agent.documents) - (set(current[0].documents) if current else set())
    if agent.documents:
        rows = db.execute(
            f"""SELECT document_id,scope FROM ai_documents
            LEFT JOIN ai_official_sources s USING(document_id,revision)
            WHERE {documents.ACCESS}
            AND (source NOT LIKE 'official/requirements/%%' OR
                 (s.requirement->>'project'=%s AND s.retired_at IS NULL AND status='ready'))
            AND revision>0 AND document_id=ANY(%s::uuid[])""",
            (owner, repo, agent.id, agent.documents),
        ).fetchall()
        if added - {r["document_id"] for r in rows}:
            raise PermissionError
        if any(r["scope"] not in agent.sources for r in rows):
            raise ValueError("Document requires matching research skill")
    return current


class Restore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1, strict=True, le=2**63 - 1)
    target: int = Field(ge=0, strict=True, le=2**63 - 1)


def editable(db, raw, identifier):
    entry = directory(db, raw).get(identifier)
    if not entry or identifier == "general" or entry[3] == "environment":
        raise PermissionError
    return entry


def revisions(db, identifier, cursor, limit):
    rows = db.execute(
        """SELECT entry_id,revision,version,enabled,operation,restored_from,
            p.subject AS editor,r.changed_at
        FROM ai_agent_revisions r LEFT JOIN ai_principals p ON p.owner_id=r.changed_by
        WHERE r.agent_id=%s AND (%s::uuid IS NULL OR r.revision < (
            SELECT revision FROM ai_agent_revisions WHERE agent_id=%s AND entry_id=%s))
        ORDER BY r.revision DESC LIMIT %s""",
        (identifier, cursor, identifier, cursor, limit),
    ).fetchall()
    for row in rows:
        if row["changed_at"]:
            row["changed_at"] = row["changed_at"].isoformat()
    return rows


def snapshot(db, identifier, revision):
    return db.execute(
        """SELECT enabled,configuration->'profile' AS profile,
            configuration->'system_versions' AS system_versions
        FROM ai_agent_revisions JOIN ai_agent_versions USING(agent_id,version)
        WHERE agent_id=%s AND revision=%s""",
        (identifier, revision),
    ).fetchone()


def restore(db, raw, owner, repo, identifier, payload):
    editable(db, raw, identifier)
    if payload.target >= payload.revision:
        raise ValueError
    source = snapshot(db, identifier, payload.target)
    if not source:
        raise ValueError
    change = Change(profile=source["profile"], enabled=source["enabled"], revision=payload.revision)
    if change.profile.id != identifier:
        raise ValueError
    return save(db, raw, owner, repo, change, False, restored_from=payload.target)


def save(db, raw, owner, repo, change, creating, *, restored_from=None):
    agent = change.profile
    with db.transaction():
        current = validate_change(db, raw, owner, repo, change, creating)
        if current and current[3] == "builtin":
            baseline = agent_versions.record(db, current[0])
            db.execute(
                """INSERT INTO ai_agent_revisions(agent_id,revision,version,enabled,operation)
                VALUES (%s,0,%s,%s,'default')""",
                (agent.id, baseline, current[1]),
            )
        version = agent_versions.record(db, agent)
        saved = db.execute(
            """INSERT INTO ai_user_agents(agent_id,version,enabled,updated_by)
            VALUES (%s,%s,%s,%s) ON CONFLICT (agent_id) DO UPDATE SET
            version=excluded.version, enabled=excluded.enabled,updated_by=excluded.updated_by,
            revision=ai_user_agents.revision+1,updated_at=now()
            RETURNING revision,updated_at""",
            (agent.id, version, change.enabled, owner),
        ).fetchone()
        operation = "restore" if restored_from is not None else "create" if creating else "edit"
        db.execute(
            """INSERT INTO ai_agent_revisions
                (agent_id,revision,version,enabled,operation,changed_by,changed_at,restored_from)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                agent.id,
                saved["revision"],
                version,
                change.enabled,
                operation,
                owner,
                saved["updated_at"],
                restored_from,
            ),
        )
        return saved["revision"]


def activity(db, owner):
    # Count each workflow once per assistant and each step once per system role.
    rows = db.execute(
        """WITH owned AS (
            SELECT w.workflow_id,w.status,w.created_at,s.agent_id,s.title
            FROM ai_workflows w JOIN ai_sessions s USING(session_id,owner_id)
            WHERE w.owner_id=%s AND NOT s.playground
        ), usage AS (
            SELECT event_id,sum(total_tokens) AS tokens
            FROM ai_agent_token_usage WHERE owner_id=%s AND event_id IS NOT NULL
            GROUP BY event_id
        ), steps AS (
            SELECT e.workflow_id,e.role,e.created_at,e.outcome,e.step,e.duration_ms,u.tokens
            FROM ai_workflow_events e JOIN owned USING(workflow_id)
            LEFT JOIN usage u USING(event_id)
        ), executions AS (
            SELECT role AS id,workflow_id,created_at,outcome,step,duration_ms,tokens FROM steps
            WHERE role=ANY(%s)
            UNION ALL
            SELECT w.agent_id,w.workflow_id,w.created_at,w.status,'workflow',
                sum(s.duration_ms),sum(s.tokens)
            FROM owned w LEFT JOIN steps s USING(workflow_id)
            GROUP BY w.agent_id,w.workflow_id,w.created_at,w.status
        ), ranked AS (
            SELECT *,count(*) OVER by_agent AS runs,
                count(*) FILTER(WHERE outcome IN ('failed','error')) OVER by_agent AS failures,
                sum(tokens) OVER by_agent AS total_tokens,
                row_number() OVER (PARTITION BY id ORDER BY created_at DESC,workflow_id DESC) AS n
            FROM executions WINDOW by_agent AS (PARTITION BY id)
        )
        SELECT r.*,w.title FROM ranked r JOIN owned w USING(workflow_id)
        WHERE n<=10 ORDER BY id,n""",
        (owner, owner, list(registry.SYSTEM)),
    )
    result = {}
    for row in rows:
        item = result.setdefault(
            row["id"],
            {
                "runs": row["runs"],
                "failures": row["failures"],
                "tokens": int(row["total_tokens"]) if row["total_tokens"] is not None else None,
                "history": [],
            },
        )
        item["history"].append(
            {
                "workflow_id": str(row["workflow_id"]),
                "title": row["title"],
                "step": row["step"],
                "outcome": row["outcome"],
                "created_at": row["created_at"].isoformat(),
                "duration_ms": int(row["duration_ms"] or 0),
            }
        )
    return result


def effective_skills(agent, repo, allowed):
    """Grants usable in a new session. Resource checks still apply at execution."""
    effective = {}
    for role, names in agent.skills.items():
        skills = set(names)
        if role in ("api", "tool"):
            skills &= allowed | {"chat", "rename_session"}
        if role == "research" and not repo:
            skills.discard("repository")
        if skills:
            effective[role] = sorted(skills)
    return effective


def describe(db, owner, entries, subject, admin, repo, allowed, pins=None):
    selectable = available(entries, subject)
    visible = {key: entry[0] for key, entry in entries.items() if admin or key in selectable}
    if pins:
        visible = {k: a.bind_collection(pins.get(k, {})) for k, a in visible.items()}
    catalog = chat_catalog(db, owner, repo, visible)
    stats = activity(db, owner)
    sessions = {
        row["agent_id"]: row["total"]
        for row in db.execute(
            "SELECT agent_id,count(*) total FROM ai_sessions "
            "WHERE owner_id=%s AND NOT playground GROUP BY agent_id",
            (owner,),
        ).fetchall()
    }
    for system in catalog["system"]:
        module = registry.SYSTEM[system["id"]]
        system.update(
            source=module.__name__.replace(".", "/") + ".py",
            dependencies=module.DEPENDENCIES,
            required_skills=registry.CORE.get(system["id"], []),
            project_skills=[
                skill for skill in system["skills"] if skill not in registry.GENERAL_ONLY
            ],
            activity=stats.get(system["id"]),
        )
    for user in catalog["user"]:
        key = user["id"]
        agent, enabled, revision, origin = entries[key]
        user.update(
            session_count=sessions.get(key, 0),
            enabled=enabled,
            selectable=key in selectable,
            git_topics=git_sources.topics(agent)
            if key in selectable and agent.can("git", "git_review")
            else [],
            effective_skills=effective_skills(agent, repo, allowed) if key in selectable else {},
            source={
                "environment": "AI_USER_AGENTS",
                "builtin": "services/ai_agent/agents/registry.py",
                "database": "PostgreSQL / ai_user_agents / " + key,
            }[origin],
            activity=stats.get(key),
        )
        if admin and key != "general" and origin != "environment":
            user.update(profile=agent.model_dump(mode="json"), revision=revision)
    return {**catalog, "can_manage": admin, "subject": subject if admin else None}

"""Authorized snapshot reads for System Agent analyzers. Cache data never grants access."""

import json
from datetime import UTC, datetime
from hashlib import sha256

from psycopg.types.json import Jsonb

from . import browse, connections
from .policy import permits
from .providers import Unavailable, valid_ref

READS = {"git_repository_tree", "git_file_read"}


class Snapshot:
    def __init__(self, db, owner, subject, agent, request, config):
        self.db = db
        self.owner = owner
        self.agent = agent
        self.subject = subject
        self.config = config
        self.rid = request.repo
        self.required = READS | {q.skill for q in request.evidence}
        self.policy, self.adapter = self.authorize(agent)
        self.ref = request.ref or self.policy.branch
        if self.ref not in self.policy.refs or not valid_ref(self.ref):
            raise Unavailable
        self.sha = self.adapter.resolve(self.ref)
        if request.revision and request.revision != self.sha:
            raise browse.Stale
        self.key = (agent.id, self.rid, owner, self.ref)
        self.scope = sha256(
            json.dumps(self.policy.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest()

    def authorize(self, current):
        if not current or current.configuration_version != self.agent.configuration_version:
            raise Unavailable
        item = next(
            connections.assigned(self.db, self.agent.id, self.subject, identifier=self.rid), None
        )
        if not item:
            raise Unavailable
        policy, adapter, grants = item
        available = set(grants) & set(adapter.operations) & set(current.skills.get("git", []))
        if not self.required <= available or not {"source", "configuration"}.intersection(
            policy.options
        ):
            raise Unavailable
        return policy, adapter

    def check(self):
        from ..storage import management

        current = management.available(
            management.directory(self.db, self.config.get("AI_USER_AGENTS")), self.subject
        ).get(self.agent.id)
        policy, adapter = self.authorize(current)
        if policy != self.policy:
            raise Unavailable
        if adapter.resolve(self.ref) != self.sha:
            raise browse.Stale

    def cached(self, analyzer):
        return self.db.execute(
            """SELECT profile,captured_at FROM ai_agent_project_profiles
               WHERE project=%s AND repository_id=%s AND owner_id=%s AND ref=%s AND analyzer=%s
               AND policy_revision=%s AND configuration_version=%s AND sha=%s AND scope_hash=%s""",
            (
                *self.key,
                analyzer,
                self.policy.revision,
                self.agent.configuration_version,
                self.sha,
                self.scope,
            ),
        ).fetchone()

    def store(self, analyzer, profile):
        with self.db.transaction():
            if not self.db.execute(
                """SELECT 1 FROM ai_git_repositories WHERE repository_id=%s AND revision=%s
                   AND status='connected' FOR SHARE""",
                (self.rid, self.policy.revision),
            ).fetchone():
                raise Unavailable
            return self.db.execute(
                """INSERT INTO ai_agent_project_profiles
                   (project,repository_id,owner_id,ref,analyzer,policy_revision,
                    configuration_version,sha,scope_hash,profile)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (repository_id,owner_id,ref,analyzer) DO UPDATE SET
                   policy_revision=excluded.policy_revision,
                   configuration_version=excluded.configuration_version,sha=excluded.sha,
                   scope_hash=excluded.scope_hash,
                   profile=excluded.profile,captured_at=now() RETURNING captured_at""",
                (
                    *self.key,
                    analyzer,
                    self.policy.revision,
                    self.agent.configuration_version,
                    self.sha,
                    self.scope,
                    Jsonb(profile),
                ),
            ).fetchone()["captured_at"]

    def inspect(self, analyzer, build, requests):
        cached = self.cached(analyzer)
        profile = cached["profile"] if cached else build(self)
        evidence = []
        for q in requests:
            if q.path and not permits(self.policy, q.path):
                raise Unavailable
            pinned = q.model_copy(
                update={"repo": str(self.rid), "ref": self.ref, "revision": self.sha}
            )
            try:
                data = browse.execute(self.db, self.agent, self.subject, pinned, self.config)
            except browse.Stale:
                evidence.append({"skill": q.skill, "status": "stale"})
            else:
                evidence.append({"skill": q.skill, "status": "ok", "result": data})
        self.check()
        if cached:
            captured = cached["captured_at"]
        elif "unreadable_or_invalid" in profile["limitations"]:
            captured = datetime.now(UTC)
        else:
            captured = self.store(analyzer, profile)
        return {
            "project": self.agent.id,
            "repository_id": str(self.rid),
            "repository": self.policy.name,
            "provider": self.policy.provider,
            "ref": self.ref,
            "revision": self.sha,
            "policy_revision": self.policy.revision,
            "analyzer": analyzer,
            "cached": bool(cached),
            "captured_at": captured.isoformat(),
            "checked_at": datetime.now(UTC).isoformat(),
            "profile": profile,
            "evidence": evidence,
            "partial": bool(profile["limitations"])
            or any(r["status"] != "ok" or r["result"].get("warning") for r in evidence),
        }

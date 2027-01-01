"""Pin sessions to server-approved configuration. Stored profiles never grant access."""

from psycopg.types.json import Jsonb

from ..agents import project_policy
from . import chat


def record(db, agent):
    version = agent.configuration_version
    db.execute(
        """INSERT INTO ai_agent_versions(agent_id,version,configuration)
        VALUES (%s,%s,%s) ON CONFLICT (agent_id,version) DO NOTHING""",
        (agent.id, version, Jsonb(agent.snapshot())),
    )
    return version


def create_session(db, owner, title, agent):
    with db.transaction():
        version = record(db, agent)
        session = chat.create(db, owner, title, agent.id, agent.version, version)
        revision, _ = project_policy.head(db, agent)
        if revision:
            db.execute(
                "UPDATE ai_sessions SET project_revision=%s WHERE session_id=%s",
                (revision, session["session_id"]),
            )
        if agent.can("requirement", "requirement_review"):
            db.execute(
                """INSERT INTO ai_req_session_profiles(session_id,project,revision)
                   SELECT %s,project,revision FROM ai_req_profiles
                   WHERE project=%s ORDER BY revision DESC LIMIT 1""",
                (session["session_id"], agent.id),
            )
        return session

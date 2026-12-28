"""Pin sessions to server-approved configuration. Stored profiles never grant access."""

from psycopg.types.json import Jsonb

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
        return chat.create(db, owner, title, agent.id, agent.version, version)

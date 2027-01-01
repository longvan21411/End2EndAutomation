"""Git document inventory. The selected profile and document ACL bound every read."""

from pydantic import BaseModel, ConfigDict, Field

from . import chat, documents

GENERAL = (
    "Fundamentals",
    "Branches",
    "Merge",
    "Rebase",
    "Conflicts",
    "Recovery",
    "Collaboration and pull requests",
    "Worktrees",
    "Submodules",
    "Bisect",
    "Cherry-pick",
    "Git internals",
    "GitFlow",
    "Trunk-based development",
    "Troubleshooting",
    "Security",
    "Large repository performance",
    "Git LFS",
)
PROJECT = (
    "Branch policy",
    "Commit conventions",
    "Coding conventions",
    "Pull requests",
    "Code review",
    "Protected refs",
    "Releases",
    "Versioning",
    "Resolved issues",
)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    revision: int = Field(gt=0, le=2147483647)
    topic: str = Field(min_length=1, max_length=100)
    steward: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")


def topics(agent):
    return GENERAL if agent.id == "general" else PROJECT


def scope(agent):
    return list(agent.sources & {"knowledge", "repository"}), agent.id == "general", agent.documents


def inventory(db, owner, repo, agent, cursor, limit):
    return db.execute(
        f"""WITH visible AS (
          SELECT {documents.FIELDS} FROM ai_documents
          WHERE {documents.ACCESS} AND source NOT LIKE 'official/%%' AND scope=ANY(%s::text[])
          AND (%s OR document_id=ANY(%s::uuid[]))
        )
        SELECT d.*,r.revision AS reviewed_revision,r.topic,r.steward,r.reviewed_at,
               (SELECT locator FROM ai_chunks c WHERE c.document_id=d.document_id
                AND c.revision=d.revision AND ordinal=0) AS locator
        FROM visible d LEFT JOIN LATERAL (
           SELECT revision,topic,steward,reviewed_at FROM ai_git_source_reviews
           WHERE document_id=d.document_id AND agent_id=%s ORDER BY revision DESC LIMIT 1
        ) r ON true
        WHERE (%s::uuid IS NULL OR (d.updated_at,d.document_id) <
            (SELECT updated_at,document_id FROM visible WHERE document_id=%s))
        ORDER BY d.updated_at DESC,d.document_id DESC LIMIT %s""",
        (owner, repo, *scope(agent), agent.id, cursor, cursor, limit),
    ).fetchall()


def review(db, owner, repo, agent, did, payload):
    if payload.topic not in topics(agent):
        raise ValueError("Invalid review topic")
    row = db.execute(
        f"""SELECT revision,status FROM ai_documents WHERE {documents.ACCESS}
        AND scope=ANY(%s::text[]) AND (%s OR document_id=ANY(%s::uuid[]))
        AND source NOT LIKE 'official/%%' AND document_id=%s FOR UPDATE""",
        (owner, repo, *scope(agent), did),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    if row["revision"] != payload.revision or row["status"] != "ready":
        raise chat.Conflict
    db.execute(
        """INSERT INTO ai_git_source_reviews
        (agent_id,document_id,revision,topic,steward,reviewed_by)
        VALUES (%s,%s,%s,%s,%s,%s)""",
        (agent.id, did, payload.revision, payload.topic, payload.steward, owner),
    )

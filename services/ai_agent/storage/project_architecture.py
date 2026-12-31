"""Append-only declared architecture maps. Each edition inherits one document ACL."""

from psycopg.types.json import Jsonb

from .chat import Conflict


def heads(db, project, docs):
    rows = db.execute(
        """SELECT DISTINCT ON(document_id) document_id,revision,binding_revision,created_at
        FROM ai_project_maps WHERE project=%s AND document_id=ANY(%s::uuid[])
        ORDER BY document_id,revision DESC""",
        (project, list(docs)),
    ).fetchall()
    return {str(r["document_id"]): r for r in rows}


def save(db, project, payload, decision):
    did = payload.document_id
    previous = heads(db, project, [did]).get(did)
    if payload.expected_revision != (previous["revision"] if previous else 0):
        raise Conflict
    key = (project, did, payload.expected_revision + 1)
    db.execute(
        """INSERT INTO ai_project_maps
        (project,document_id,revision,binding_revision,decision_id) VALUES(%s,%s,%s,%s,%s)""",
        (*key, payload.binding_revision, decision),
    )
    with db.cursor() as cur:
        cur.executemany(
            "INSERT INTO ai_project_components VALUES(%s,%s,%s,%s,%s)",
            [(*key, n.id, Jsonb(n.model_dump())) for n in payload.nodes],
        )
        cur.executemany(
            "INSERT INTO ai_project_relationships VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
            [(*key, e.origin, e.target, e.relation, e.rationale, e.ordinal) for e in payload.edges],
        )


def nodes(db, project, current):
    if not current:
        return []
    return db.execute(
        """SELECT document_id,revision,description FROM ai_project_components
        JOIN unnest(%s::uuid[],%s::integer[]) AS active(document_id,revision)
        USING(document_id,revision) WHERE project=%s ORDER BY component,document_id""",
        (list(current), [r["revision"] for r in current.values()], project),
    ).fetchall()


def edges(db, project, did, revision):
    return db.execute(
        """SELECT origin,target,relation,rationale,ordinal FROM ai_project_relationships
        WHERE project=%s AND document_id=%s AND revision=%s ORDER BY origin,target,relation""",
        (project, did, revision),
    ).fetchall()

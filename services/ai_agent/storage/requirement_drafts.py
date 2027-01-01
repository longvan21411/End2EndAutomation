"""Atomic block batches and append-only wording revisions for private project sources."""

import json
from time import monotonic

from psycopg.types.json import Jsonb

from ..agents import requirement_extraction as rules
from ..rag.ingest import digest
from . import chat, documents


class Interrupted(Exception):
    pass


def fingerprint(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def next_key(db, project, pattern):
    prefix = pattern.rstrip("#")
    width = len(pattern) - len(prefix)
    number = db.execute(
        """INSERT INTO ai_req_key_counters VALUES (%s,%s,1)
        ON CONFLICT(project,prefix) DO UPDATE SET last_key=ai_req_key_counters.last_key+1
        RETURNING last_key""",
        (project, prefix),
    ).fetchone()["last_key"]
    if number >= 10**width:
        raise chat.Conflict
    return prefix + str(number).zfill(width)


def append(db, owner, rid, revision, wording):
    db.execute(
        """INSERT INTO ai_req_versions
        (requirement_id,revision,parent,wording,sha256,origin,created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (
            rid,
            revision,
            revision - 1 or None,
            wording,
            digest(wording.encode()),
            "extraction" if revision == 1 else "manual",
            owner,
        ),
    )


def create(db, identity, pattern, draft):
    key = next_key(db, identity[1], pattern)
    rid = db.execute(
        """INSERT INTO ai_req_requirements
        (owner_id,project,source_id,source_revision,ordinal,extractor,requirement_key,
        sentence_start,sentence_end,sentence_sha256,span_digest,fields,flags)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING requirement_id""",
        (
            *identity,
            key,
            draft["sentence_start"],
            draft["sentence_end"],
            draft["sentence_sha256"],
            fingerprint(draft["spans"]),
            Jsonb(draft["fields"]),
            Jsonb(draft["flags"]),
        ),
    ).fetchone()["requirement_id"]
    for i, span in enumerate(draft["spans"]):
        db.execute(
            "INSERT INTO ai_req_spans VALUES (%s,%s,%s,%s,%s,%s)",
            (rid, i, span["role"], span["start"], span["end"], span["sha256"]),
        )
    append(db, identity[0], rid, 1, draft["wording"])
    return str(rid)


def source(db, scope, did, revision, profile):
    row = db.execute(
        """SELECT revision,profile_revision,block_count,status FROM ai_req_sources
        WHERE owner_id=%s AND project=%s AND source_id=%s ORDER BY revision DESC LIMIT 1""",
        (*scope, did),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    if row["revision"] != revision or (row["profile_revision"] or 0) != profile:
        raise chat.Conflict
    return row


def batch(db, scope, did, payload, profile):
    source_row = source(db, scope, did, payload.source_revision, payload.profile_revision)
    base = (*scope, did, payload.source_revision)
    start = 0
    if payload.after_block:
        prior = db.execute(
            """SELECT b.ordinal FROM ai_req_source_blocks b
            JOIN ai_req_extraction_blocks e ON e.owner_id=b.owner_id AND e.project=b.project
            AND e.source_id=b.source_id AND e.source_revision=b.revision AND e.ordinal=b.ordinal
            WHERE b.owner_id=%s AND b.project=%s AND b.source_id=%s AND b.revision=%s
            AND b.block_id=%s AND e.extractor=%s""",
            (*base, payload.after_block, rules.VERSION),
        ).fetchone()
        if not prior or prior["ordinal"] + 1 >= source_row["block_count"]:
            raise chat.Conflict
        start = prior["ordinal"] + 1
    rows = db.execute(
        """SELECT ordinal,block_id,wording,locator,status,sha256 FROM ai_req_source_blocks
        WHERE owner_id=%s AND project=%s AND source_id=%s AND revision=%s AND ordinal>=%s
        ORDER BY ordinal LIMIT %s""",
        (*base, start, payload.limit),
    ).fetchall()
    pattern = profile["policy"]["id_format"] if profile else "REQ-######"
    result = []
    total = 0
    deadline = monotonic() + 8
    for block in rows:
        if total >= 128 or monotonic() > deadline:
            break
        if (
            block["ordinal"] != start + len(result)
            or digest(block["wording"].encode()) != block["sha256"]
        ):
            raise Interrupted
        identity = (*base, block["ordinal"], rules.VERSION)
        saved = db.execute(
            """SELECT outcome FROM ai_req_extraction_blocks
            WHERE (owner_id,project,source_id,source_revision,ordinal,extractor)
            =(%s,%s,%s,%s,%s,%s)""",
            identity,
        ).fetchone()
        if saved:
            outcome = saved["outcome"]
            ids = [
                str(r["requirement_id"])
                for r in db.execute(
                    """SELECT requirement_id
                FROM ai_req_requirements
                WHERE (owner_id,project,source_id,source_revision,ordinal,extractor)
                =(%s,%s,%s,%s,%s,%s) ORDER BY requirement_key""",
                    identity,
                )
            ]
        else:
            try:
                outcome, drafts = rules.extract(block)
            except (ValueError, RuntimeError) as exc:
                raise Interrupted from exc
            db.execute(
                "INSERT INTO ai_req_extraction_blocks VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (*identity, outcome),
            )
            ids = [create(db, identity, pattern, d) for d in drafts]
        total += len(ids)
        result.append(
            {
                "block_id": str(block["block_id"]),
                "ordinal": block["ordinal"],
                "locator": block["locator"],
                "outcome": outcome,
                "requirement_ids": ids,
            }
        )
    if not result:
        raise Interrupted
    more = start + len(result) < source_row["block_count"]
    gaps = db.execute(
        """SELECT count(*) AS n FROM ai_req_extraction_blocks
        WHERE owner_id=%s AND project=%s AND source_id=%s AND source_revision=%s AND extractor=%s
        AND outcome NOT IN ('candidate','example','context')""",
        (*base, rules.VERSION),
    ).fetchone()["n"]
    return {
        "source_id": str(did),
        "source_revision": payload.source_revision,
        "extractor": rules.VERSION,
        "status": "partial" if more or gaps or source_row["status"] == "partial" else "complete",
        "blocks": result,
        "next_block": result[-1]["block_id"] if more else None,
        "skipped": gaps,
    }


def edit(db, scope, rid, payload, profile):
    row = db.execute(
        """SELECT source_id,source_revision,revision,extractor FROM ai_req_requirements
        WHERE owner_id=%s AND project=%s AND requirement_id=%s FOR UPDATE""",
        (*scope, rid),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    if row["revision"] != payload.expected_revision or row["extractor"] != rules.VERSION:
        raise chat.Conflict
    source(db, scope, row["source_id"], row["source_revision"], payload.profile_revision)
    revision = row["revision"] + 1
    append(db, scope[0], rid, revision, payload.wording)
    db.execute(
        "UPDATE ai_req_requirements SET revision=%s WHERE requirement_id=%s", (revision, rid)
    )
    return {
        "requirement_id": str(rid),
        "revision": revision,
        "source_id": str(row["source_id"]),
        "source_revision": row["source_revision"],
        "status": "draft",
    }


def write(db, scope, target, payload, key, request_id, authorize):
    action = batch if isinstance(payload, rules.Batch) else edit
    checksum = fingerprint(
        [action.__name__, str(target), payload.model_dump(mode="json"), rules.VERSION]
    )
    chat.lock(db, f"requirement-sources:{scope[0]}:{scope[1]}")
    with db.transaction():
        profile = authorize()
        prior = db.execute(
            """SELECT input_digest,receipt FROM ai_req_draft_operations
            WHERE owner_id=%s AND project=%s AND operation_key=%s""",
            (*scope, key),
        ).fetchone()
        if prior:
            if prior["input_digest"] != checksum:
                raise chat.Conflict
            return prior["receipt"]
        result = action(db, scope, target, payload, profile)
        authorize()
        result.update(request_id=request_id, profile_revision=payload.profile_revision)
        db.execute(
            """INSERT INTO ai_req_draft_operations
            (owner_id,project,operation_key,input_digest,source_id,source_revision,receipt)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (*scope, key, checksum, result["source_id"], result["source_revision"], Jsonb(result)),
        )
        return result


def listing(db, scope, cursor, limit, review, active):
    return db.execute(
        """WITH candidates AS (
        SELECT r.requirement_id,r.requirement_key,r.revision,r.source_id,r.source_revision,
          r.flags,r.extractor,s.profile_revision,
          s.profile_revision IS DISTINCT FROM %s::int AS profile_changed,
          EXISTS (SELECT 1 FROM ai_req_sources n WHERE n.owner_id=r.owner_id AND n.project=r.project
              AND n.source_id=r.source_id AND n.revision>r.source_revision) AS source_changed
        FROM ai_req_requirements r JOIN ai_req_sources s ON
          (s.owner_id,s.project,s.source_id,s.revision)=(r.owner_id,r.project,r.source_id,r.source_revision)
        WHERE r.owner_id=%s AND r.project=%s AND (%s::uuid IS NULL OR r.requirement_id>%s))
        SELECT *, 'draft' AS status FROM candidates
        WHERE NOT %s OR source_changed OR profile_changed OR flags!='[]'::jsonb OR extractor!=%s
        ORDER BY requirement_id LIMIT %s""",
        (active, *scope, cursor, cursor, review, rules.VERSION, limit),
    ).fetchall()


def detail(db, scope, rid, revision, active):
    row = db.execute(
        """SELECT r.requirement_id,r.requirement_key,r.revision AS current_revision,
        r.source_id,r.source_revision,r.ordinal,r.extractor,r.sentence_start,r.sentence_end,
        r.sentence_sha256,r.fields,r.flags,v.revision,v.parent,v.origin,v.wording,v.sha256,
        v.created_at,b.block_id,b.locator,b.wording AS original,b.sha256 AS block_sha256,
        s.content_sha256,s.parser_version,s.profile_revision,
        EXISTS (SELECT 1 FROM ai_req_sources n WHERE n.owner_id=r.owner_id AND n.project=r.project
            AND n.source_id=r.source_id AND n.revision>r.source_revision) AS source_changed
        FROM ai_req_requirements r JOIN ai_req_versions v USING(requirement_id)
        JOIN ai_req_source_blocks b ON (b.owner_id,b.project,b.source_id,b.revision,b.ordinal)
            =(r.owner_id,r.project,r.source_id,r.source_revision,r.ordinal)
        JOIN ai_req_sources s ON (s.owner_id,s.project,s.source_id,s.revision)
            =(b.owner_id,b.project,b.source_id,b.revision)
        WHERE r.owner_id=%s AND r.project=%s AND r.requirement_id=%s
          AND v.revision=coalesce(%s,r.revision)""",
        (*scope, rid, revision),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    text = row.pop("original")
    sentence = text[row["sentence_start"] : row["sentence_end"]]
    if (
        digest(text.encode()) != row["block_sha256"]
        or digest(sentence.encode()) != row["sentence_sha256"]
    ):
        raise chat.Conflict
    spans = db.execute(
        """SELECT role,start_offset AS start,end_offset AS "end",sha256
        FROM ai_req_spans WHERE requirement_id=%s ORDER BY position""",
        (rid,),
    ).fetchall()
    for span in spans:
        span["text"] = text[span["start"] : span["end"]]
        if digest(span["text"].encode()) != span["sha256"]:
            raise chat.Conflict
    siblings = db.execute(
        """SELECT requirement_id FROM ai_req_requirements
        WHERE owner_id=%s AND project=%s AND source_id=%s AND source_revision=%s AND ordinal=%s
        AND extractor=%s AND sentence_start=%s AND requirement_id!=%s ORDER BY requirement_key""",
        (
            *scope,
            row["source_id"],
            row["source_revision"],
            row["ordinal"],
            row["extractor"],
            row["sentence_start"],
            rid,
        ),
    )
    return {
        **row,
        "status": "draft",
        "profile_changed": row["profile_revision"] != active,
        "sentence": sentence,
        "spans": spans,
        "related": [r["requirement_id"] for r in siblings],
    }

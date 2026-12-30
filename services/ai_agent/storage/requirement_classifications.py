"""Versioned requirement classification, normalization and reviewer override storage."""

import json

from psycopg.types.json import Jsonb

from ..agents import requirement_classification as rules
from ..rag.ingest import digest
from . import chat, documents


def _digest(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def _target_version(db, scope, rid, expected_revision=None):
    row = db.execute(
        """SELECT r.requirement_id,r.requirement_key,r.source_id,r.source_revision,
        r.revision AS current_revision,v.revision,v.wording,v.sha256,
        s.revision AS latest_source_revision,s.profile_revision AS source_profile_revision
        FROM ai_req_requirements r
        JOIN ai_req_versions v ON v.requirement_id=r.requirement_id
        JOIN (
            SELECT owner_id,project,source_id,max(revision) AS revision
            FROM ai_req_sources GROUP BY 1,2,3
        ) ls ON ls.owner_id=r.owner_id AND ls.project=r.project AND ls.source_id=r.source_id
        JOIN ai_req_sources s ON s.owner_id=ls.owner_id AND s.project=ls.project
            AND s.source_id=ls.source_id AND s.revision=ls.revision
        WHERE r.owner_id=%s AND r.project=%s AND r.requirement_id=%s
        AND v.revision=COALESCE(%s, r.revision)""",
        (*scope, rid, expected_revision),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    return row


def _check_currency(row, active_profile):
    latest_profile = active_profile["revision"] if active_profile else 0
    if row["latest_source_revision"] != row["source_revision"]:
        raise chat.Conflict
    if (row["source_profile_revision"] or 0) != latest_profile:
        raise chat.Conflict


def _load_categories(db, rid, revision):
    rows = db.execute(
        """SELECT axis,label,method,rule_version,rationale,
        overridden_by,overridden_at,override_reason
        FROM ai_req_categories
        WHERE requirement_id=%s AND revision=%s
        ORDER BY axis,label""",
        (rid, revision),
    ).fetchall()
    result = {"level": [], "attribute": []}
    for row in rows:
        result[row["axis"]].append(
            {
                "label": row["label"],
                "method": row["method"],
                "rule_version": row["rule_version"],
                "rationale": row["rationale"],
                "overridden_by": str(row["overridden_by"]) if row["overridden_by"] else None,
                "overridden_at": row["overridden_at"].isoformat() if row["overridden_at"] else None,
                "override_reason": row["override_reason"],
            }
        )
    return result


def _load_normalization(db, rid, revision):
    row = db.execute(
        """SELECT rule_version,method,constraints,flags,rationale,
        overridden_by,overridden_at,override_reason,updated_at
        FROM ai_req_normalizations WHERE requirement_id=%s AND revision=%s""",
        (rid, revision),
    ).fetchone()
    if not row:
        return None
    return {
        "rule_version": row["rule_version"],
        "method": row["method"],
        "constraints": row["constraints"],
        "flags": row["flags"],
        "rationale": row["rationale"],
        "overridden_by": str(row["overridden_by"]) if row["overridden_by"] else None,
        "overridden_at": row["overridden_at"].isoformat() if row["overridden_at"] else None,
        "override_reason": row["override_reason"],
        "updated_at": row["updated_at"].isoformat(),
    }


def _receipt(db, row):
    categories = _load_categories(db, row["requirement_id"], row["revision"])
    normalization = _load_normalization(db, row["requirement_id"], row["revision"])
    return {
        "requirement_id": str(row["requirement_id"]),
        "requirement_key": row["requirement_key"],
        "revision": row["revision"],
        "wording": row["wording"],
        "wording_sha256": row["sha256"],
        "levels": categories["level"],
        "attributes": categories["attribute"],
        "normalization": normalization,
        "rule_version": rules.VERSION,
    }


def _record_operation(db, scope, key, input_digest, rid, revision, receipt):
    db.execute(
        """INSERT INTO ai_req_classification_operations
        (owner_id,project,operation_key,input_digest,requirement_id,revision,receipt)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (*scope, key, input_digest, rid, revision, Jsonb(receipt)),
    )


def _check_operation(db, scope, key, input_digest):
    prior = db.execute(
        """SELECT input_digest,receipt FROM ai_req_classification_operations
        WHERE owner_id=%s AND project=%s AND operation_key=%s""",
        (*scope, key),
    ).fetchone()
    if not prior:
        return None
    if prior["input_digest"] != input_digest:
        raise chat.Conflict
    return prior["receipt"]


def run_action(db, scope, rid, action, payload, key, request_id, authorize):
    owner, project = scope
    input_digest = _digest({"action": action, "rid": str(rid), **payload.model_dump(mode="json")})
    with db.transaction():
        chat.lock(db, f"requirement-sources:{owner}:{project}")
        profile = authorize()
        cached = _check_operation(db, scope, key, input_digest)
        if cached is not None:
            return {**cached, "request_id": request_id}, 200
        row = _target_version(db, scope, rid, payload.revision)
        if row["revision"] != row["current_revision"]:
            raise chat.Conflict
        _check_currency(row, profile)
        rev = row["revision"]
        if action == "classify":
            classified = rules.classify(row["wording"])
            for axis, labels in (
                ("level", classified["levels"]),
                ("attribute", classified["attributes"]),
            ):
                manual = db.execute(
                    """SELECT 1 FROM ai_req_categories
                    WHERE requirement_id=%s AND revision=%s AND axis=%s
                    AND method='manual' LIMIT 1""",
                    (rid, rev, axis),
                ).fetchone()
                if manual:
                    continue
                db.execute(
                    """DELETE FROM ai_req_categories
                    WHERE requirement_id=%s AND revision=%s AND axis=%s AND method='rule'""",
                    (rid, rev, axis),
                )
                for label in labels:
                    db.execute(
                        """INSERT INTO ai_req_categories
                        (requirement_id,revision,axis,label,method,rule_version,rationale)
                        VALUES (%s,%s,%s,%s,'rule',%s,%s)""",
                        (
                            rid,
                            rev,
                            axis,
                            label,
                            classified["rule_version"],
                            classified["rationale"][axis],
                        ),
                    )
        else:
            norm = rules.normalize(row["wording"])
            manual = db.execute(
                """SELECT 1 FROM ai_req_normalizations
                WHERE requirement_id=%s AND revision=%s AND method='manual'""",
                (rid, rev),
            ).fetchone()
            if not manual:
                db.execute(
                    """INSERT INTO ai_req_normalizations
                    (requirement_id,revision,rule_version,method,constraints,flags,rationale)
                    VALUES (%s,%s,%s,'rule',%s,%s,%s)
                    ON CONFLICT (requirement_id,revision) DO UPDATE
                    SET rule_version=EXCLUDED.rule_version,
                        constraints=EXCLUDED.constraints,
                        flags=EXCLUDED.flags,
                        rationale=EXCLUDED.rationale,
                        updated_at=now()""",
                    (
                        rid,
                        rev,
                        norm["rule_version"],
                        Jsonb(norm["constraints"]),
                        Jsonb(norm["flags"]),
                        norm["rationale"],
                    ),
                )
        receipt = _receipt(db, row)
        _record_operation(db, scope, key, input_digest, rid, rev, receipt)
        return {**receipt, "request_id": request_id}, 200


def override(db, scope, rid, payload, key, request_id, authorize):
    owner, project = scope
    input_digest = _digest(
        {"action": "override", "rid": str(rid), **payload.model_dump(mode="json")}
    )
    with db.transaction():
        chat.lock(db, f"requirement-sources:{owner}:{project}")
        profile = authorize()
        cached = _check_operation(db, scope, key, input_digest)
        if cached is not None:
            return {**cached, "request_id": request_id}, 200
        row = _target_version(db, scope, rid)
        if row["revision"] != payload.expected_revision:
            raise chat.Conflict
        _check_currency(row, profile)
        rev = row["revision"]
        for axis, labels in (("level", payload.levels), ("attribute", payload.attributes)):
            if labels is None:
                continue
            db.execute(
                "DELETE FROM ai_req_categories WHERE requirement_id=%s AND revision=%s AND axis=%s",
                (rid, rev, axis),
            )
            for label in labels:
                db.execute(
                    """INSERT INTO ai_req_categories
                    (requirement_id,revision,axis,label,method,rule_version,rationale,
                    overridden_by,overridden_at,override_reason)
                    VALUES (%s,%s,%s,%s,'manual',%s,%s,%s,now(),%s)""",
                    (
                        rid,
                        rev,
                        axis,
                        label,
                        rules.VERSION,
                        payload.reason,
                        owner,
                        payload.reason,
                    ),
                )
        if payload.constraints is not None:
            constraints = [item.model_dump(mode="json") for item in payload.constraints]
            flags = (
                ["unsupported_unit"]
                if any(c["status"] == "unsupported_unit" for c in constraints)
                else []
            )
            db.execute(
                """INSERT INTO ai_req_normalizations
                (requirement_id,revision,rule_version,method,constraints,flags,rationale,
                overridden_by,overridden_at,override_reason)
                VALUES (%s,%s,%s,'manual',%s,%s,%s,%s,now(),%s)
                ON CONFLICT (requirement_id,revision) DO UPDATE
                SET rule_version=EXCLUDED.rule_version,
                    method='manual',
                    constraints=EXCLUDED.constraints,
                    flags=EXCLUDED.flags,
                    rationale=EXCLUDED.rationale,
                    overridden_by=EXCLUDED.overridden_by,
                    overridden_at=now(),
                    override_reason=EXCLUDED.override_reason,
                    updated_at=now()""",
                (
                    rid,
                    rev,
                    rules.VERSION,
                    Jsonb(constraints),
                    Jsonb(flags),
                    payload.reason,
                    owner,
                    payload.reason,
                ),
            )
        receipt = _receipt(db, row)
        _record_operation(db, scope, key, input_digest, rid, rev, receipt)
        return {**receipt, "request_id": request_id}, 200


def detail(db, scope, rid, revision=None, active_profile=None):
    row = _target_version(db, scope, rid, revision)
    outdated = row["latest_source_revision"] != row["source_revision"] or (
        active_profile is not None and (row["source_profile_revision"] or 0) != active_profile
    )
    return {
        **_receipt(db, row),
        "outdated": outdated,
    }

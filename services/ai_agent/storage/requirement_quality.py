"""Versioned quality findings, idempotent analysis receipts and attributed dismissals."""

import json

from psycopg.types.json import Jsonb

from ..agents import requirement_quality as rules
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


def _serialize_finding(row):
    return {
        "finding_id": str(row["finding_id"]),
        "skill": row["skill"],
        "rule_id": row["rule_id"],
        "rule_version": row["rule_version"],
        "span_start": row["span_start"],
        "span_end": row["span_end"],
        "span_text": row["span_text"],
        "missing_field": row["missing_field"],
        "related_requirement_id": (
            str(row["related_requirement_id"]) if row["related_requirement_id"] else None
        ),
        "related_revision": row["related_revision"],
        "severity": row["severity"],
        "rationale": row["rationale"],
        "suggested_fix": row["suggested_fix"],
        "state": row["state"],
        "dismissed_by": str(row["dismissed_by"]) if row["dismissed_by"] else None,
        "dismissed_at": row["dismissed_at"].isoformat() if row["dismissed_at"] else None,
        "dismissal_reason": row["dismissal_reason"],
    }


def _load_findings(db, rid, revision):
    rows = db.execute(
        """SELECT finding_id,skill,rule_id,rule_version,span_start,span_end,span_text,
        missing_field,related_requirement_id,related_revision,severity,rationale,
        suggested_fix,state,dismissed_by,dismissed_at,dismissal_reason
        FROM ai_req_current_findings
        WHERE requirement_id=%s AND revision=%s
        ORDER BY created_at,fingerprint""",
        (rid, revision),
    ).fetchall()
    return [_serialize_finding(r) for r in rows]


def analyze(db, scope, rid, checks, payload, key, request_id, authorize):
    owner, project = scope
    input_digest = _digest(
        {"rid": str(rid), "checks": sorted(checks), **payload.model_dump(mode="json")}
    )
    with db.transaction():
        chat.lock(db, f"requirement-sources:{owner}:{project}")
        profile = authorize()
        prior = db.execute(
            """SELECT input_digest,receipt FROM ai_req_quality_operations
            WHERE owner_id=%s AND project=%s AND operation_key=%s""",
            (*scope, key),
        ).fetchone()
        if prior:
            if prior["input_digest"] != input_digest:
                raise chat.Conflict
            return prior["receipt"], 200

        row = _target_version(db, scope, rid)
        _check_currency(row, profile)
        rev = row["revision"]

        findings = rules.analyze_single(str(rid), rev, row["wording"], set(checks))
        peers = []
        if rules.DUPLICATE_SKILL in checks:
            peers = db.execute(
                """SELECT r.requirement_id,r.requirement_key,r.revision,v.wording
                FROM ai_req_quality_peers r
                JOIN ai_req_versions v USING (requirement_id,revision)
                WHERE r.owner_id=%s AND r.project=%s AND r.requirement_id<>%s
                AND r.profile_revision=%s ORDER BY r.requirement_key LIMIT 501""",
                (*scope, rid, payload.profile_revision),
            ).fetchall()
            findings.extend(rules.detect_duplicates(row, peers[:500]))

        # Preserve prior dispositions when evidence is unchanged; reopen if evidence changed.
        for item in findings:
            db.execute(
                """INSERT INTO ai_req_findings
                (owner_id,project,requirement_id,revision,skill,rule_id,rule_version,
                fingerprint,span_start,span_end,span_text,missing_field,
                related_requirement_id,related_revision,severity,rationale,suggested_fix,
                state,evidence_sha256)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'open',%s)
                ON CONFLICT (requirement_id,revision,fingerprint) DO UPDATE
                SET rule_version=EXCLUDED.rule_version,
                    related_revision=EXCLUDED.related_revision,
                    severity=EXCLUDED.severity,
                    rationale=EXCLUDED.rationale,
                    suggested_fix=EXCLUDED.suggested_fix,
                    state=CASE
                        WHEN ai_req_findings.state='dismissed'
                             AND ai_req_findings.evidence_sha256<>EXCLUDED.evidence_sha256
                        THEN 'reopened'
                        ELSE ai_req_findings.state
                    END,
                    evidence_sha256=EXCLUDED.evidence_sha256,
                    updated_at=now()""",
                (
                    owner,
                    project,
                    rid,
                    rev,
                    item["skill"],
                    item["rule_id"],
                    item["rule_version"],
                    item["fingerprint"],
                    item["span_start"],
                    item["span_end"],
                    item["span_text"],
                    item["missing_field"],
                    item["related_requirement_id"],
                    item["related_revision"],
                    item["severity"],
                    item["rationale"],
                    item["suggested_fix"],
                    item["evidence_sha256"],
                ),
            )

        authorize()
        receipt = {
            "requirement_id": str(rid),
            "requirement_key": row["requirement_key"],
            "revision": rev,
            "rule_version": rules.VERSION,
            "checks": sorted(checks),
            "gaps": ["peer_limit"] if len(peers) > 500 else [],
            "findings": _load_findings(db, rid, rev),
        }
        receipt.update(request_id=request_id, profile_revision=payload.profile_revision)
        db.execute(
            """INSERT INTO ai_req_quality_operations
            (owner_id,project,operation_key,input_digest,requirement_id,revision,receipt)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (*scope, key, input_digest, rid, rev, Jsonb(receipt)),
        )
        return receipt, 200


def dismiss(db, scope, rid, fid, payload, key, request_id, authorize):
    owner, project = scope
    input_digest = _digest(
        {"action": "dismiss", "rid": str(rid), "fid": str(fid), **payload.model_dump(mode="json")}
    )
    with db.transaction():
        chat.lock(db, f"requirement-sources:{owner}:{project}")
        profile = authorize()
        prior = db.execute(
            """SELECT input_digest,receipt FROM ai_req_quality_operations
            WHERE owner_id=%s AND project=%s AND operation_key=%s""",
            (*scope, key),
        ).fetchone()
        if prior:
            if prior["input_digest"] != input_digest:
                raise chat.Conflict
            authorize((prior["receipt"]["skill"],))
            return prior["receipt"], 200

        row = _target_version(db, scope, rid)
        if row["revision"] != payload.expected_revision:
            raise chat.Conflict
        _check_currency(row, profile)
        finding = db.execute(
            """SELECT skill,state,related_revision FROM ai_req_current_findings
            WHERE requirement_id=%s AND revision=%s AND finding_id=%s""",
            (rid, row["revision"], fid),
        ).fetchone()
        if not finding:
            raise documents.MissingDocument
        authorize((finding["skill"],))
        if (
            finding["state"] == "dismissed"
            or finding["related_revision"] != payload.expected_related_revision
        ):
            raise chat.Conflict
        updated = db.execute(
            """UPDATE ai_req_findings
            SET state='dismissed',dismissed_by=%s,dismissed_at=now(),
                dismissal_reason=%s,updated_at=now()
            WHERE owner_id=%s AND project=%s AND requirement_id=%s
            AND revision=%s AND finding_id=%s
            RETURNING finding_id,skill,rule_id,rule_version,span_start,span_end,span_text,
            missing_field,related_requirement_id,related_revision,severity,rationale,
            suggested_fix,state,dismissed_by,dismissed_at,dismissal_reason""",
            (owner, payload.reason, owner, project, rid, row["revision"], fid),
        ).fetchone()
        if not updated:
            raise documents.MissingDocument
        authorize((updated["skill"],))
        receipt = _serialize_finding(updated)
        receipt.update(request_id=request_id, profile_revision=payload.profile_revision)
        db.execute(
            """INSERT INTO ai_req_quality_operations
            (owner_id,project,operation_key,input_digest,requirement_id,revision,receipt)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (*scope, key, input_digest, rid, row["revision"], Jsonb(receipt)),
        )
        return receipt, 200


def listing(db, scope, rid, revision=None, active_profile=None):
    row = _target_version(db, scope, rid, revision)
    outdated = (
        row["current_revision"] != row["revision"]
        or row["latest_source_revision"] != row["source_revision"]
        or (active_profile is not None and (row["source_profile_revision"] or 0) != active_profile)
    )
    return {
        "requirement_id": str(row["requirement_id"]),
        "requirement_key": row["requirement_key"],
        "revision": row["revision"],
        "outdated": outdated,
        "findings": _load_findings(db, row["requirement_id"], row["revision"]),
    }

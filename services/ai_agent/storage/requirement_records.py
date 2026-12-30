"""Private, append-only Requirement workspace results and their pinned evidence."""

from uuid import uuid4

from psycopg.types.json import Jsonb

from ..agents import requirement_conflicts as rules
from . import chat, documents, requirement_drafts


def selection(db, scope, pins, profile_revision):
    rows = []
    for pin in sorted(pins, key=lambda p: str(p.requirement_id)):
        row = db.execute(
            """SELECT p.requirement_id::text,p.requirement_key,p.revision,
            p.profile_revision,v.wording,v.sha256,r.source_id::text,r.source_revision,
            b.locator,s.status='partial' AS partial
            FROM ai_req_quality_peers p JOIN ai_req_versions v USING(requirement_id,revision)
            JOIN ai_req_requirements r USING(requirement_id,revision,owner_id,project)
            JOIN ai_req_sources s ON (s.owner_id,s.project,s.source_id,s.revision)=
            (r.owner_id,r.project,r.source_id,r.source_revision)
            JOIN ai_req_source_blocks b ON (b.owner_id,b.project,b.source_id,b.revision,b.ordinal)=
            (r.owner_id,r.project,r.source_id,r.source_revision,r.ordinal)
            WHERE p.owner_id=%s AND p.project=%s AND p.requirement_id=%s""",
            (*scope, pin.requirement_id),
        ).fetchone()
        if not row:
            raise documents.MissingDocument
        if pin.revision != row["revision"] or row["profile_revision"] != profile_revision:
            raise chat.Conflict
        rows.append(row)
    return rows


def read(db, scope, kind, record_id):
    row = db.execute(
        """SELECT receipt FROM ai_req_records
        WHERE owner_id=%s AND project=%s AND kind=%s AND record_id=%s""",
        (*scope, kind, record_id),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    return row["receipt"]


def write(db, scope, actor, kind, payload, key, request_id, authorize, build, verify=None):
    checksum = requirement_drafts.fingerprint([kind, payload.model_dump(mode="json")])
    chat.lock(db, f"requirement-sources:{scope[0]}:{scope[1]}")
    with db.transaction():
        profile = authorize()
        prior = db.execute(
            """SELECT owner_id,input_digest,receipt FROM ai_req_records
            WHERE actor=%s AND project=%s AND operation_key=%s""",
            (actor, scope[1], key),
        ).fetchone()
        if prior:
            if prior["owner_id"] != scope[0] or prior["input_digest"] != checksum:
                raise chat.Conflict
            if verify:
                verify(prior["receipt"], replay=True)
            return prior["receipt"]
        record_id = str(uuid4())
        result = build(db, scope, payload, profile, record_id)
        result.update(
            record_id=record_id,
            request_id=request_id,
            profile_revision=payload.profile_revision,
            actor=str(actor),
            profile_digest=profile["digest"] if profile else None,
        )
        db.execute(
            """INSERT INTO ai_req_records
            (record_id,owner_id,project,actor,kind,operation_key,input_digest,receipt)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (record_id, *scope, actor, kind, key, checksum, Jsonb(result)),
        )
        for row in result["members"] + result.get("removed", []):
            db.execute(
                "INSERT INTO ai_req_record_members VALUES (%s,%s,%s)",
                (record_id, row["requirement_id"], row["revision"]),
            )
        authorize()
        if verify:
            verify(result, replay=False)
        return result


def analyze(db, scope, payload, profile, record_id):
    rows = selection(db, scope, payload.members, payload.profile_revision)
    return dict(members=rows, **rules.report(rows, profile["policy"] if profile else {}, payload))


def pins(rows):
    return [rules.Pin(requirement_id=r["requirement_id"], revision=r["revision"]) for r in rows]


def quality_checks(db, scope, rows, profile, request_id):
    from ..agents import requirement_quality as quality
    from . import requirement_quality as checks

    payload = quality.AnalyzeRequest(profile_revision=profile["revision"])
    result = {}
    for row in rows:
        rid = row["requirement_id"]
        receipt, _ = checks.analyze(
            db,
            scope,
            rid,
            sorted(quality.SKILLS),
            payload,
            str(uuid4()),
            request_id,
            lambda: profile,
        )
        result[rid] = receipt["findings"]
    return result


def ask(db, scope, payload, profile, record_id, *, request_id):
    from ..agents import requirement_clarifications as clarification

    report = analyze(db, scope, payload, profile, record_id)
    rows = report["members"]
    issues = quality_checks(db, scope, rows, profile, request_id)
    groups = clarification.questions(rows, issues, report, profile["policy"]["decision_owner"])
    return {**report, "questions": groups, "unconfirmed_proposal": payload.proposal}


def conversation(db, scope, thread):
    original = read(db, scope, "clarifications", thread)
    decisions = db.execute(
        """SELECT receipt - 'members' - 'findings' - 'recheck' AS receipt,created_at
        FROM ai_req_records
        WHERE owner_id=%s AND project=%s AND kind='answers' AND receipt->>'thread'=%s
        ORDER BY created_at,record_id LIMIT 101""",
        (*scope, str(thread)),
    ).fetchall()
    latest = {d["receipt"]["question"]: d["receipt"] for d in decisions}
    for group in ("blocking", "advisory"):
        for question in original["questions"][group]:
            decision = latest.get(question["question"])
            question["head"] = decision["record_id"] if decision else original["record_id"]
            if decision:
                question["state"] = {
                    "accept": "resolved",
                    "defer": "deferred",
                    "reject": "rejected_proposal",
                }[decision["decision"]]
    return {
        **original,
        "history": [{**d["receipt"], "time": d["created_at"].isoformat()} for d in decisions],
    }


def answer(db, scope, payload, profile, record_id, *, request_id):
    from ..agents.requirement_extraction import Edit

    thread = conversation(db, scope, payload.thread)
    qid = str(payload.question)
    target = str(payload.target)
    question = next(
        (
            q
            for k in ("blocking", "advisory")
            for q in thread["questions"][k]
            if q["question"] == qid and target in q["targets"]
        ),
        None,
    )
    if not question:
        raise documents.MissingDocument
    history = [d for d in thread["history"] if d["question"] == qid]
    head = history[-1] if history else thread
    if (
        head["record_id"] != str(payload.expected_head)
        or head.get("decision") == "accept"
        or len(thread["history"]) >= 100
    ):
        raise chat.Conflict
    rows = selection(db, scope, pins(thread["members"]), payload.profile_revision)
    result = payload.model_dump(mode="json")
    if payload.decision == "accept":
        row = next(r for r in rows if r["requirement_id"] == target)
        if row["wording"] == payload.wording:
            raise chat.Conflict
        edit = Edit(
            expected_revision=row["revision"],
            profile_revision=payload.profile_revision,
            wording=payload.wording,
        )
        result["draft"] = requirement_drafts.edit(db, scope, payload.target, edit, profile)
        row["revision"] += 1
        rows = selection(db, scope, pins(rows), payload.profile_revision)
        analysis = rules.Analysis(members=pins(rows), edges=thread["edges"])
        result["recheck"] = rules.report(rows, profile["policy"], analysis)
        result["findings"] = quality_checks(db, scope, rows, profile, request_id)
    result["members"] = rows
    return result


def outstanding(db, scope, rows):
    """Return only selected evidence. Other thread members must remain private."""
    result = {"blocking": [], "advisory": []}
    ids = [r["requirement_id"] for r in rows]
    for row in rows:
        rid = row["requirement_id"]
        from ..agents import requirement_quality as quality

        for finding in quality.analyze_single(rid, row["revision"], row["wording"], quality.SKILLS):
            dismissed = db.execute(
                """SELECT 1 FROM ai_req_findings
                WHERE requirement_id=%s AND revision=%s AND fingerprint=%s AND state='dismissed'
                AND rule_version=%s""",
                (rid, row["revision"], finding["fingerprint"], finding["rule_version"]),
            ).fetchone()
            if not dismissed:
                group = "blocking" if finding["severity"] == "blocking" else "advisory"
                result[group].append({"target": rid, "question": finding["suggested_fix"]})
    # Only expose the existence of outstanding decisions, never unrelated text.
    for group in result:
        pending = db.execute(
            """SELECT 1 FROM ai_req_records t
            CROSS JOIN LATERAL jsonb_array_elements(t.receipt->'questions'->%s::text) AS q
            WHERE t.owner_id=%s AND t.project=%s AND t.kind='clarifications'
            AND q->'targets' ?| %s::text[]
            AND NOT EXISTS (SELECT 1 FROM ai_req_records d
                WHERE d.owner_id=t.owner_id AND d.project=t.project AND d.kind='answers'
                AND d.receipt->>'thread'=t.record_id::text
                AND d.receipt->>'question'=q->>'question' AND d.receipt->>'decision'='accept')
            AND NOT EXISTS (SELECT 1 FROM ai_req_record_members m
                JOIN ai_req_requirements r USING(requirement_id)
                WHERE m.record_id=t.record_id AND m.revision<>r.revision
                  AND m.requirement_id::text=ANY(%s))
            LIMIT 1""",
            (group, *scope, ids, ids),
        ).fetchone()
        if pending:
            result[group].append({"question": "Review pending stakeholder decisions."})
    return result


def generate(db, scope, payload, profile, record_id):
    from ..agents import requirement_specifications as specs

    policy = profile["policy"]
    reviewer = policy["stakeholders"].get(payload.reviewer)
    if not reviewer or reviewer["role"] not in policy["review_roles"]:
        raise chat.Conflict
    rows = selection(db, scope, payload.members, payload.profile_revision)
    content = specs.render(rows, profile, payload, outstanding(db, scope, rows))
    return {**content, "digest": requirement_drafts.fingerprint(content)}


def packet_owner(db, project, packet, subject, actor):
    row = db.execute(
        """SELECT owner_id FROM ai_req_records WHERE project=%s
        AND record_id=%s AND kind='specifications'
        AND (receipt->>'reviewer'=%s OR owner_id=%s)""",
        (project, packet, subject, actor),
    ).fetchone()
    if not row:
        raise documents.MissingDocument
    return row["owner_id"]


def validate_packet(db, scope, payload, profile):
    from ..agents import requirement_specifications as specs

    packet = read(db, scope, "specifications", payload.packet)
    selection_input = specs.Generate(members=pins(packet["members"]), **packet["selection"])
    current = generate(db, scope, selection_input, profile, None)
    if packet["digest"] != payload.digest or current["digest"] != payload.digest:
        raise chat.Conflict
    return current


def review(db, scope, payload, profile, record_id):
    packet = validate_packet(db, scope, payload, profile)
    if packet["blocked"] and payload.outcome == "approve":
        raise chat.Conflict
    if db.execute(
        """SELECT 1 FROM ai_req_records WHERE owner_id=%s AND project=%s
        AND kind='reviews' AND receipt->>'packet'=%s""",
        (*scope, str(payload.packet)),
    ).fetchone():
        raise chat.Conflict
    return {
        **payload.model_dump(mode="json"),
        "members": packet["members"],
        "reviewer": packet["reviewer"],
    }


def freeze(db, scope, payload, profile, record_id):
    packet = validate_packet(db, scope, payload, profile)
    decision = read(db, scope, "reviews", payload.approval)
    if (
        packet["blocked"]
        or decision["packet"] != str(payload.packet)
        or decision["digest"] != payload.digest
        or decision["outcome"] != "approve"
        or decision["actor"] == str(scope[0])
    ):
        raise chat.Conflict
    if db.execute(
        """SELECT 1 FROM ai_req_records WHERE owner_id=%s AND project=%s
        AND kind='baselines' AND (receipt->>'name'=%s OR receipt->>'packet'=%s)""",
        (*scope, payload.name, str(payload.packet)),
    ).fetchone():
        raise chat.Conflict
    return {
        **packet,
        **payload.model_dump(mode="json"),
        "reviewed_by": decision["actor"],
        "rationale": decision["rationale"],
    }


def newer_story(db, scope, record_id):
    return db.execute(
        """SELECT 1 FROM ai_req_records WHERE owner_id=%s AND project=%s
        AND kind='stories' AND receipt->>'previous'=%s""",
        (*scope, str(record_id)),
    ).fetchone()


def story(db, scope, payload, profile, record_id):
    from ..agents import requirement_stories as stories

    rows = selection(db, scope, payload.members, payload.profile_revision)
    sid = record_id
    revision = 1
    if payload.previous:
        parent = read(db, scope, "stories", payload.previous)
        if newer_story(db, scope, payload.previous):
            raise chat.Conflict
        sid = parent["story_id"]
        revision = parent["revision"] + 1
    content = stories.generate(payload, rows, sid, revision, profile["policy"])
    return {**content, "digest": requirement_drafts.fingerprint(content), "state": "draft"}


def story_status(db, scope, record_id, profile_revision):
    version = read(db, scope, "stories", record_id)
    try:
        selection(db, scope, pins(version["members"]), profile_revision)
    except (chat.Conflict, documents.MissingDocument):
        return "review_required"
    if newer_story(db, scope, record_id):
        return "superseded"
    review = db.execute(
        """SELECT 1 FROM ai_req_records WHERE owner_id=%s AND project=%s
        AND kind='readiness' AND receipt->>'story'=%s""",
        (*scope, str(record_id)),
    ).fetchone()
    return "ready" if review else "draft"


def ready(db, scope, payload, profile, record_id):
    version = read(db, scope, "stories", payload.story)
    if (
        version["digest"] != payload.digest
        or version["unknown"]
        or story_status(db, scope, payload.story, payload.profile_revision) != "draft"
        or outstanding(db, scope, version["members"])["blocking"]
    ):
        raise chat.Conflict
    return {**payload.model_dump(mode="json"), "members": version["members"], "state": "ready"}

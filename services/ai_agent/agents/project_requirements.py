"""Read-only projections of native Requirement records. Never grant packet readers author access."""

from typing import Annotated

from pydantic import Field, model_validator

from ..storage import chat, documents, requirement_classifications, requirement_drafts
from ..storage import requirement_records as records
from . import project_policy as policy
from . import requirement_classification as classification
from . import requirement_workspace as workspace
from .requirement_conflicts import Selection

Identifier = Annotated[str, Field(pattern=r"^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$")]


class Options(policy.Query):
    page: str = Field(default="0", pattern=r"^(0|[1-9][0-9]{0,3})$")


class Evidence(policy.Query):
    profile_revision: int = Field(ge=1, le=2147483647)
    baseline_id: Identifier | None = None
    packet_id: Identifier | None = None
    members: list[dict] | None = Field(default=None, min_length=1, max_length=32)

    @model_validator(mode="after")
    def selection(self):
        if bool(self.baseline_id) == bool(self.packet_id):
            raise ValueError
        if self.members:
            self.members = Selection(members=self.members).model_dump(mode="json")["members"]
        return self


def options(ctx, subject, profile, payload):
    items = []
    more = False
    for kind in ("baselines", "specifications"):
        query = workspace.Search(
            kind=kind, profile_revision=profile["revision"], page=int(payload.page)
        )
        page = workspace.search(ctx.db, (ctx.owner, ctx.agent.id), subject, query)
        more = more or page["more"]
        for row in page["items"]:
            items.append(
                {
                    "kind": kind,
                    "record_id": row["record_id"],
                    "title": row["title"],
                    "scope": "owner" if row["owned"] else "reviewer",
                }
            )
    return {
        "profile_revision": profile["revision"],
        "items": items,
        "more": more,
        "gaps": [] if items else ["No accessible baselines or review packets."],
    }


def approval(packet, review, baseline):
    if not review:
        if baseline:
            raise chat.Conflict
        return "draft"
    if (
        review["packet"] != packet["record_id"]
        or review["digest"] != packet["digest"]
        or review["profile_revision"] != packet["profile_revision"]
        or review["reviewer"] != packet["reviewer"]
        or review["members"] != packet["members"]
        or review["actor"] == packet["actor"]
        or review["outcome"] not in ("approve", "reject")
    ):
        raise chat.Conflict
    if baseline and (
        baseline["packet"] != packet["record_id"]
        or baseline["approval"] != review["record_id"]
        or baseline["reviewed_by"] != review["actor"]
        or baseline["digest"] != packet["digest"]
        or baseline["members"] != packet["members"]
        or review["outcome"] != "approve"
    ):
        raise chat.Conflict
    return "approved" if review["outcome"] == "approve" else "rejected"


def levels(ctx, scope, member, owned):
    if owned:
        native = requirement_classifications.detail(
            ctx.db, scope, member["requirement_id"], member["revision"], member["profile_revision"]
        )
        if native["levels"]:
            return [r["label"] for r in native["levels"]], "recorded"
    if ctx.agent.can("requirement", classification.CLASSIFY_SKILL):
        return classification.classify(member["wording"])["levels"], "suggested"
    return ["unknown"], "unclassified"


def projection(ctx, subject, profile, payload):
    db, project = ctx.db, ctx.agent.id
    baseline = None
    if payload.baseline_id:
        baseline = records.read(db, (ctx.owner, project), "baselines", payload.baseline_id)
        packet_id = baseline["packet"]
    else:
        packet_id = payload.packet_id
    author = records.packet_owner(db, project, packet_id, subject, ctx.owner)
    scope = (author, project)
    owned = ctx.owner == author
    packet = records.read(db, scope, "specifications", packet_id)
    row = db.execute(
        """SELECT record_id FROM ai_req_records WHERE owner_id=%s AND project=%s
        AND kind='reviews' AND receipt->>'packet'=%s""",
        (*scope, packet_id),
    ).fetchone()
    review = records.read(db, scope, "reviews", row["record_id"]) if row else None
    for record in (baseline, packet, review):
        if record and (
            record["profile_revision"] != profile["revision"]
            or record["profile_digest"] != profile["digest"]
        ):
            raise chat.Conflict
    decision = approval(packet, review, baseline)
    members = {m["requirement_id"]: m for m in packet["members"]}
    if payload.members:
        for pin in payload.members:
            member = members.get(pin["requirement_id"])
            if not member:
                raise documents.MissingDocument
            if member["revision"] != pin["revision"]:
                raise chat.Conflict
        members = {pin["requirement_id"]: members[pin["requirement_id"]] for pin in payload.members}
    root = f"/agents/{project}/requirements"
    packet_link = f"{root}/specifications/{packet_id}"
    items, gaps, pins = [], [], []
    for rid, member in members.items():
        revision = member["revision"]
        # Reviewer access stops at the exact shared wording. Only check whether its pin is current.
        current = db.execute(
            """SELECT r.revision,v.sha256,v.wording,
            EXISTS(SELECT 1 FROM ai_req_sources s WHERE s.project=r.project
              AND s.owner_id=r.owner_id
              AND s.source_id=r.source_id AND s.revision>r.source_revision) AS source_changed
            FROM ai_req_requirements r JOIN ai_req_versions v USING(requirement_id)
            WHERE r.owner_id=%s AND r.project=%s AND r.requirement_id=%s AND v.revision=%s""",
            (*scope, rid, revision),
        ).fetchone()
        if not current:
            raise documents.MissingDocument
        if current["sha256"] != member["sha256"] or current["wording"] != member["wording"]:
            raise chat.Conflict
        stale = current["revision"] != revision or current["source_changed"]
        labels, method = levels(ctx, scope, member, owned)
        key = member["requirement_key"]
        if stale:
            gaps.append(f"{key} has changed. Decision applies only to the pinned revision.")
        if len(labels) != 1 or "unknown" in labels:
            gaps.append(f"{key} needs level clarification.")
        pin = {
            "requirement_id": rid,
            "revision": revision,
            "sha256": member["sha256"],
            "packet_id": packet_id,
            "packet_digest": packet["digest"],
            "link": packet_link,
        }
        item = {
            "key": key,
            "wording": member["wording"],
            "levels": labels,
            "level_basis": method,
            "approval": decision,
            "stale": stale,
            "pin": pin,
        }
        if owned:
            pin.update(
                link=f"{root}/drafts/{rid}/{revision}",
                source_id=member["source_id"],
                source_revision=member["source_revision"],
                locator=member["locator"],
            )
            if current["revision"] != revision:
                latest = requirement_drafts.detail(
                    db, scope, rid, current["revision"], profile["revision"]
                )
                item["newer"] = {
                    "wording": latest["wording"],
                    "revision": latest["revision"],
                    "sha256": latest["sha256"],
                    "status": "outside this decision",
                }
        pins.append(pin)
        items.append(item)
    return {
        "items": items,
        "evidence": pins,
        "gaps": gaps,
        "scope": "owner" if owned else "reviewer",
        "profile_revision": profile["revision"],
        "baseline_id": payload.baseline_id,
        "packet_id": packet_id,
        "packet_link": packet_link,
        "decision": decision,
        "review_id": review["record_id"] if review else None,
        "outcome": review["outcome"] if review else None,
        "business_goal": packet["business"]["proposed_goal"],
        "software_scope": packet["srs"]["proposed_scope"],
    }


def read(ctx, subject, payload, authorize):
    ctx.require("requirements.read")
    profile = authorize()
    if not profile:
        raise policy.Denied
    if isinstance(payload, Options):
        result = options(ctx, subject, profile, payload)
    else:
        result = projection(ctx, subject, profile, payload)
        if projection(ctx, subject, profile, payload) != result:
            raise chat.Conflict
    if authorize() != profile:
        raise policy.Denied
    return result

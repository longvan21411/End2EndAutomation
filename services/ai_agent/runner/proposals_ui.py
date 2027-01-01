"""Deterministic chat design alternatives. No model, executable markup or repository actions."""

from hashlib import sha256
from html import escape
from pathlib import Path
from typing import Literal
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from ..git.providers import Unavailable
from . import broker, browser, inspection, media

SKILLS = {
    "ui_wireframe": "Generate a low fidelity, annotated chat layout.",
    "ui_mockup": "Preview proposed color, type and spacing decisions.",
    "ui_prototype": "Explore the four proposed chat states with keyboard controls.",
    "ui_design_handoff": "Export a reviewed, evidence-bound specification.",
}
TEMPLATE = Path(__file__).with_name("preview.html").read_text()
CSP = (
    "sandbox; default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; "
    "base-uri 'none'; frame-ancestors 'self'"
)
STATES = {
    "empty": "No messages yet. Write a message to begin.",
    "loading": "Sending your message…",
    "success": "A reply is ready. Your conversation is up to date.",
    "error": "No reply arrived. Your draft is safe. Retry when ready.",
}
LAYOUTS = {
    "inline": "Keep Send beside the draft on wide screens to reduce pointer travel.",
    "stacked": "Place Send below the draft to preserve the full line width at large text sizes.",
}


class Conflict(Exception):
    pass


class Request(browser.Strict):
    action: Literal["create", "revise", "review", "preview", "approve", "reject", "export"]
    operation_id: UUID | None = None
    proposal_id: UUID | None = None
    digest: media.Digest | None = None
    kind: Literal["wireframe", "mockup", "prototype"] | None = None
    layout: Literal["inline", "stacked"] | None = None
    findings: list[media.Digest] = Field(default_factory=list, max_length=8)
    rationale: str | None = Field(
        default=None, min_length=5, max_length=300, pattern=r"^[^<>\x00-\x1f]+$"
    )

    @model_validator(mode="after")
    def validate_action(self):
        generate = self.action in ("create", "revise")
        if self.action == "create":
            if self.proposal_id or self.digest:
                raise ValueError
        elif not self.proposal_id or not self.digest:
            raise ValueError
        if generate:
            if not (self.operation_id and self.findings and self.kind and self.layout) or len(
                set(self.findings)
            ) != len(self.findings):
                raise ValueError
        elif self.operation_id or self.kind or self.layout or self.findings:
            raise ValueError
        if (self.action in ("approve", "reject")) != bool(
            self.rationale and self.rationale.strip()
        ):
            raise ValueError
        return self


def evidence(artifact, selected):
    entries = artifact.get("findings", artifact.get("checks", []))
    by_id = {item["fingerprint"]: item for item in entries if item.get("fingerprint")}
    if any(key not in by_id for key in selected):
        raise Unavailable
    return [by_id[key] for key in selected]


def specification(job, request):
    source = job["artifact"]
    findings = evidence(source, request.findings)
    notes = []
    for f in findings:
        rule = f["rule"]
        fix = f.get("fix")
        if not fix:
            if rule in (
                "clipped",
                "clipping",
                "overflow",
                "overlap",
                "spacing",
                "small-target",
                "sticky-overlay",
            ):
                fix = "Wrap controls below 640px. Reserve room for text and separate 44px targets."
            elif rule in ("hidden", "focus", "obscured-focus", "navigation", "forward", "back"):
                fix = "Keep controls visible in DOM order with a clear focus ring."
            else:
                fix = "Retain the draft, report progress and provide an explicit recovery path."
        notes.append(
            {
                "finding": f["fingerprint"],
                "rule": rule,
                "change": fix,
                "retest": f.get(
                    "retest", "Repeat the original check on the same component and viewport."
                ),
            }
        )
    return {
        "schema": 1,
        "label": "Proposed design",
        "kind": request.kind,
        "layout": request.layout,
        "alternatives": LAYOUTS,
        "rationale": LAYOUTS[request.layout],
        "notes": notes,
        "source": {
            "run_id": str(job["run_id"]),
            "revision": job["sha"],
            "artifact": job["artifact_digest"],
            "scenario": source["scenario"],
        },
        "tokens": {"proposed": True, "--space": "16px", "--accent": "#184e47", "--ink": "#152236"},
        "states": STATES,
        "breakpoints": {"below_640": "stacked", "from_640": request.layout},
        "components": ["conversation", "status", "message", "send"],
        "focus_order": ["Message", "Send", "Retry on error"],
        "accessibility": [
            "Label the input",
            "Announce progress politely",
            "Associate errors with the draft",
            "Keep focus visible",
        ],
        "acceptance": [
            "At 320 and 1440 CSS pixels no controls overlap.",
            "Retain text on failure. Retry once without duplicating the message.",
            "Disable submission while pending. Announce the result once.",
        ],
        "image_generation": "unavailable",
        "code_authority": False,
    }


def render(spec):
    behavior = 'popovertarget="result"' if spec["kind"] == "prototype" else 'aria-disabled="true"'
    switches = []
    states = []
    for i, (key, text) in enumerate(STATES.items()):
        checked = "checked" if not i else ""
        switches.append(
            f'<input id="{key}" type="radio" name="state" {checked}>'
            f'<label for="{key}">{key.title()}</label>'
        )
        retry = f'<button type="button" {behavior}>Retry</button>' if key == "error" else ""
        states.append(f'<article class="{key}">{escape(text)}{retry}</article>')
    notes = "".join(
        f"<p><strong>{escape(n['rule'])}</strong> · {escape(n['change'])}</p>"
        for n in spec["notes"]
    )
    result = TEMPLATE.replace('data-action="send"', behavior)
    for key, value in {
        "layout": escape(spec["layout"]),
        "kind": escape(spec["kind"]),
        "switches": "".join(switches),
        "states": "".join(states),
        "notes": notes,
    }.items():
        result = result.replace("{{" + key + "}}", value)
    return result.encode()


def verify(row, request_digest):
    spec = row["specification"]
    if (
        row["digest"] != request_digest
        or broker.digest(spec) != row["digest"]
        or sha256(render(spec)).hexdigest() != row["preview_digest"]
    ):
        raise Conflict


def run(db, owner, subject, agent, config, run_id, request, approver):
    action = request.action
    with db.transaction():
        job = db.execute(
            """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND owner_id=%s
            AND project=%s AND skill=%s AND expires_at>now()
            AND status IN ('passed','failed','blocked')
            FOR UPDATE""",
            (run_id, owner, agent.id, inspection.SKILL),
        ).fetchone()
        if not job:
            raise Unavailable
        snapshot, _ = inspection.recheck(db, job, subject, agent, config)
        if (
            job["artifact"].get("screenshot")
            and not db.execute(
                """SELECT 1 FROM ai_ui_screenshots
            WHERE run_id=%s AND handle=%s FOR SHARE""",
                (run_id, job["artifact"]["screenshot"]),
            ).fetchone()
        ):
            raise Unavailable

        def get(identifier):
            row = db.execute(
                """SELECT p.*,d.decision,d.rationale,d.reviewer,
                EXISTS (SELECT 1 FROM ai_ui_design_proposals c
                    WHERE c.parent_id=p.proposal_id) AS superseded
                FROM ai_ui_design_proposals p LEFT JOIN ai_ui_design_decisions d USING(proposal_id)
                WHERE p.run_id=%s AND p.proposal_id=%s AND p.expires_at>now()""",
                (run_id, identifier),
            ).fetchone()
            if not row or not agent.can("ui_ux", "ui_" + row["specification"]["kind"]):
                raise Unavailable
            return row

        if request.proposal_id:
            row = get(request.proposal_id)
            verify(row, request.digest)
        if action in ("create", "revise"):
            if not agent.can("ui_ux", "ui_" + request.kind):
                raise Unavailable
            op = broker.digest(request.model_dump(mode="json"))
            previous = db.execute(
                """SELECT proposal_id,operation_digest FROM ai_ui_design_proposals
                WHERE run_id=%s AND operation_id=%s""",
                (run_id, request.operation_id),
            ).fetchone()
            if previous:
                if previous["operation_digest"] != op:
                    raise Conflict
                row = get(previous["proposal_id"])
            else:
                if request.proposal_id and row["superseded"]:
                    raise Conflict
                spec = specification(job, request)
                version = row["version"] + 1 if request.proposal_id else 1
                spec.update(version=version, parent_digest=request.digest)
                saved = db.execute(
                    """INSERT INTO ai_ui_design_proposals
                    (run_id,operation_id,operation_digest,parent_id,version,author,
                     specification,digest,preview_digest,expires_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING proposal_id""",
                    (
                        run_id,
                        request.operation_id,
                        op,
                        request.proposal_id,
                        version,
                        subject,
                        Jsonb(spec),
                        broker.digest(spec),
                        sha256(render(spec)).hexdigest(),
                        job["expires_at"],
                    ),
                ).fetchone()
                row = get(saved["proposal_id"])
            verify(row, row["digest"])
        if action in ("approve", "reject"):
            if not approver:
                raise Unavailable
            if row["superseded"] or row["decision"]:
                raise Conflict
            db.execute(
                """INSERT INTO ai_ui_design_decisions
                (proposal_id,reviewer,decision,digest,rationale)
                VALUES (%s,%s,%s,%s,%s)""",
                (request.proposal_id, subject, action, row["digest"], request.rationale),
            )
            row = get(request.proposal_id)
        snapshot.check()
        if action == "preview":
            return render(row["specification"])
        if action == "export":
            if not agent.can("ui_ux", "ui_design_handoff"):
                raise Unavailable
            if row["superseded"] or row["decision"] != "approve":
                raise Conflict
            return {
                "specification": row["specification"],
                "digest": row["digest"],
                "preview_digest": row["preview_digest"],
            }
        result = {
            k: row[k]
            for k in (
                "proposal_id",
                "parent_id",
                "version",
                "digest",
                "preview_digest",
                "specification",
                "expires_at",
                "decision",
                "reviewer",
                "rationale",
                "superseded",
            )
        }
        result["current_evidence"] = evidence(
            job["artifact"], [n["finding"] for n in row["specification"]["notes"]]
        )
        return result

"""Explicit, operator-allowlisted UI jobs on the existing isolated broker."""

import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from ..agents import ui_profile
from ..git.providers import Unavailable
from . import accessibility, broker, browser, journey, media, responsive

SKILL = "ui_inspection"


class Grant(browser.Target):
    subject: str


class Submit(ui_profile.Request):
    operation_id: UUID
    revision: browser.SHA
    scenario: Literal["inspect-v1", "capture-v1", "accessibility-v1", "responsive-v1", "journey-v1"]


Color = Annotated[str, Field(pattern=r"^rgba?\([0-9., ]{1,40}\)$")]
Coord = Annotated[int, Field(ge=-16384, le=16384)]


class Element(browser.Strict):
    id: Literal["composer", "send", "heading"]
    visible: bool
    focused: bool
    role: Literal["textbox", "button", "unknown", "heading"]
    name: Literal["Send", "Message", "Prompt", "masked", "missing"]
    box: list[Coord] = Field(min_length=4, max_length=4)
    font: int = Field(ge=0, le=512)
    color: Color
    background: Color
    clipped: bool


class Report(browser.Strict):
    browser: str = Field(pattern=r"^[0-9.]{1,40}$")
    elements: list[Element] = Field(min_length=2, max_length=3)
    image: media.Capture | None = None


def authorized_target(subject, agent, request, config):
    if not agent or not agent.can("ui_ux", "ui_review"):
        raise Unavailable
    try:
        grants = TypeAdapter(list[Grant]).validate_json(config.get("AI_UI_INSPECTION_GRANTS", "[]"))
        targets = TypeAdapter(list[browser.Target]).validate_json(
            config.get("AI_BROWSER_TARGETS", "[]")
        )
    except ValueError:
        raise Unavailable from None
    matches = [
        t
        for t in targets
        if (t.project, t.repo, t.revision) == (agent.id, request.repo, request.revision)
    ]
    if len(matches) != 1 or Grant(**matches[0].model_dump(), subject=subject) not in grants:
        raise Unavailable
    return matches[0]


def authorize(db, owner, subject, agent, request, config):
    target = authorized_target(subject, agent, request, config)
    profile, _, snapshot = ui_profile.profile(db, owner, subject, agent, request, config)
    binding, scenario = bind(profile, target, subject, agent, request.scenario, config)
    return snapshot, target, binding, scenario


def bind(profile, target, subject, agent, scenario_name, config):
    if profile["build"] != target.app:
        raise Unavailable
    binding = {
        "profile_id": profile["profile_id"],
        "build": target.app,
        "scenario": scenario_name,
    }
    if scenario_name == journey.SCENARIO:
        if not agent.can("ui_ux", journey.SKILL):
            raise Unavailable
        binding["ux_skills"] = sorted(k for k in journey.SKILLS if agent.can("ui_ux", k))
    if scenario_name == responsive.SCENARIO:
        if not agent.can("ui_ux", responsive.SKILL):
            raise Unavailable
        binding["matrix"] = responsive.matrix(profile)
    if scenario_name == accessibility.SCENARIO and not agent.can("ui_ux", accessibility.SKILL):
        raise Unavailable
    if scenario_name == "capture-v1":
        policy, _ = media.authorize(config, target, subject, agent)
        if not policy.capture:
            raise Unavailable
        binding["media_policy"] = broker.digest(policy.model_dump(mode="json"))
    scenario = broker.digest([binding, target.model_dump(mode="json")])
    return binding, scenario


def submit(db, owner, subject, agent, request, config, request_id):
    snapshot, _, binding, scenario = authorize(db, owner, subject, agent, request, config)
    row = broker.enqueue(
        snapshot, SKILL, request.operation_id, scenario, 0, {**binding, "request_id": request_id}
    )
    return browser.summary(row)


def recheck(db, row, subject, agent, config):
    if not row["artifact"] or broker.digest(row["artifact"]) != row["artifact_digest"]:
        raise Unavailable
    request = Submit(
        repo=row["repository_id"],
        ref=row["ref"],
        revision=row["sha"],
        operation_id=row["operation_id"],
        scenario=row["artifact"]["scenario"],
    )
    snapshot, target, binding, scenario = authorize(
        db, row["owner_id"], subject, agent, request, config
    )
    if scenario != row["scenario_digest"] or any(
        row["artifact"].get(k) != v for k, v in binding.items()
    ):
        raise Unavailable
    return snapshot, target


def control(db, owner, subject, agent, run, action, config, review=None):
    row = db.execute(
        """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND project=%s
        AND owner_id=%s AND skill=%s AND expires_at>now()""",
        (run, agent.id, owner, SKILL),
    ).fetchone()
    if not row:
        raise Unavailable
    if action == "cancel":
        return browser.summary(broker.cancel(db, run) or row)
    recheck(db, row, subject, agent, config)
    if review:
        return accessibility.manual(db, row, subject, review)
    result = browser.summary(row)
    if action == "artifact":
        result["artifact"] = row["artifact"]
        from . import ui_memory, ui_workspace

        result["design_lessons"] = ui_memory.current(db, row, agent)
        result.update(ui_workspace.details(db, run, agent))
        if row["artifact"]["scenario"] == accessibility.SCENARIO and row["artifact"].get("checks"):
            result["manual"] = accessibility.manual(db, row, subject)
    return result


def execute_job(db, job, subject, agent, config, cancelled):
    snapshot, target = recheck(db, job, subject, agent, config)
    capture = job["artifact"]["scenario"] == "capture-v1"
    args = ["/inspect-v1", "ui_ux", snapshot.sha]
    scenario = job["artifact"]["scenario"]
    if scenario != "inspect-v1":
        args.append(scenario)
    if scenario == responsive.SCENARIO:
        args.append(json.dumps(job["artifact"]["matrix"]["cases"]))
    output = broker.execute(job["run_id"], target.app, target.runner, args, cancelled)
    if scenario == journey.SCENARIO:
        result = journey.evidence(output, job["artifact"]["ux_skills"], job["scenario_digest"])
        recheck(db, job, subject, agent, config)
        return result
    if scenario == responsive.SCENARIO:
        result = responsive.evidence(output, job["artifact"]["matrix"], job["scenario_digest"])
        recheck(db, job, subject, agent, config)
        return result
    if scenario == accessibility.SCENARIO:
        result = accessibility.evidence(output, job["scenario_digest"])
        recheck(db, job, subject, agent, config)
        return result
    report = Report.model_validate_json(output, strict=True)
    if bool(report.image) != capture or [el.id for el in report.elements] not in (
        ["composer", "send"],
        ["composer", "send", "heading"],
    ):
        raise ValueError
    data = report.model_dump(exclude={"image"})
    findings = []
    for el in report.elements:
        for check, failed in (
            ("hidden", not el.visible),
            ("focus", el.visible and not el.focused),
            ("missing_name", el.name == "missing"),
            ("clipped", el.clipped),
        ):
            if failed:
                findings.append(
                    {
                        "element": el.id,
                        "rule": check,
                        "version": 1,
                        "fingerprint": broker.digest([job["scenario_digest"], el.id, check]),
                    }
                )
    recheck(db, job, subject, agent, config)
    if capture:
        policy, cipher = media.authorize(config, target, subject, agent)
        saved = media.save(db, job, policy, cipher, report.image.png, report.image, report.elements)
        data["screenshot"] = saved["handle"]
    return ("failed" if findings else "passed"), dict(data, findings=findings, viewport=[1024, 768])


def work(db, config):
    return broker.work(db, config, SKILL, execute_job)


def screenshot(db, owner, subject, agent, run, payload, config, request_id):
    row = db.execute(
        """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND project=%s
        AND owner_id=%s AND skill=%s AND expires_at>now() AND status IN ('failed','passed')""",
        (run, agent.id, owner, SKILL),
    ).fetchone()
    if not row:
        raise Unavailable
    _, target = recheck(db, row, subject, agent, config)
    result = media.access(db, owner, subject, agent, config, row, target, payload, request_id)
    if payload.action != "purge":
        recheck(db, row, subject, agent, config)
        if not db.execute(
            """SELECT 1 FROM ai_ui_screenshots s JOIN ai_agent_jobs j USING(run_id)
            WHERE s.handle=%s AND j.run_id=%s AND j.expires_at>now()""",
            (payload.handle or result["handle"], run),
        ).fetchone():
            raise Unavailable
    return result

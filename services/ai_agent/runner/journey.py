"""Synthetic journey evidence. Never accept user-supplied actions or participant data."""

from pydantic import Field

from . import broker, browser

SCENARIO = "journey-v1"
SKILL = "ux_user_journey"
SKILLS = {
    SKILL: "Trace the fixed chat task with disposable browser state.",
    "ux_review": "Prioritize friction and recovery for the observed task.",
    "ux_navigation_analysis": "Trace keyboard navigation and backtracking.",
    "ux_form_analysis": "Check draft retention, validation and duplicate submission.",
    "ux_feedback_analysis": "Compare loading, empty, error and recovery states.",
    "ux_persona_analysis": "Explain persona assumptions and user goals as hypotheses.",
    "ux_usability_test": "Prepare a moderated retest script from observed issues.",
}
EXPECT = {
    "open": ("Composer ready", "Cannot start a conversation"),
    "draft": ("Draft editable", "Cannot enter a message"),
    "forward": ("Tab reaches Send", "Keyboard navigation blocked"),
    "back": ("Shift+Tab returns to draft", "Cannot backtrack to edit"),
    "abandon": ("Leaving a draft sends nothing", "Unintended submission"),
    "restore": ("Refresh retains draft without submitting", "Draft lost or submitted unexpectedly"),
    "validation": (
        "Blank submission prevented with feedback",
        "Unclear how to correct an empty message",
    ),
    "confirmation": ("Confirmation precedes submission", "Consent step occurs too late"),
    "loading": ("Pending indication or disabled Send", "Unclear whether submission started"),
    "single": ("Exactly one attempted send", "Duplicate or missing submission"),
    "recovery": (
        "Blank or interrupted reply has visible feedback",
        "User left without a next step",
    ),
    "retry": ("Retry issues exactly one new attempt", "Cannot recover or duplicate retry"),
    "reply": ("Expected reply visible", "No usable response"),
    "incomplete": ("Finish the planned steps", "Insufficient evidence"),
}
SEND = ["open", "draft", "loading", "single", "reply"]
RETRY = SEND[:-1] + ["recovery", "retry", "reply"]
TASKS = {
    "enter": SEND,
    "click": SEND,
    "blank": RETRY,
    "interrupt": RETRY,
    "duplicate": SEND,
    "validation": ["open", "draft", "validation"],
    "abandon": ["open", "draft", "abandon"],
    "refresh": ["open", "draft", "restore"],
    "navigation": ["open", "forward", "back"],
}


class Step(browser.Strict):
    name: str = Field(max_length=24)
    observed: bool
    ms: int = Field(ge=0, le=40000)


class Journey(browser.Strict):
    task: str = Field(max_length=20)
    steps: list[Step] = Field(max_length=9)


class Report(browser.Strict):
    browser: str = Field(pattern=r"^[0-9.]{1,40}$")
    journeys: list[Journey] = Field(max_length=9)


def evidence(output, skills, binding):
    report = Report.model_validate_json(output, strict=True)
    if [j.task for j in report.journeys] != list(TASKS):
        raise ValueError
    findings = []
    journeys = []
    incomplete = False
    for case in report.journeys:
        names = [s.name for s in case.steps]
        expected = TASKS[case.task].copy()
        if "confirmation" in names and "loading" in expected:
            expected.insert(2, "confirmation")
        if names != expected:
            if (
                not names
                or names[-1] != "incomplete"
                or names[:-1] != expected[: len(names) - 1]
                or case.steps[-1].observed
            ):
                raise ValueError
            incomplete = True
        steps = []
        for index, s in enumerate(case.steps):
            expectation, impact = EXPECT[s.name]
            steps.append({**s.model_dump(), "expected": expectation})
            if not s.observed:
                findings.append(
                    {
                        "task": case.task,
                        "step": index,
                        "rule": s.name,
                        "impact": impact,
                        "confidence": "limited"
                        if s.name == "incomplete"
                        else "observed in fixture",
                        "retest": case.task + " — " + expectation,
                        "fingerprint": broker.digest([binding, case.task, s.name]),
                    }
                )
        journeys.append(
            {
                "task": case.task,
                "steps": steps,
                "expected_order": expected,
                "outcome": "incomplete"
                if "incomplete" in names
                else "failed"
                if not all(s.observed for s in case.steps)
                else "abandoned"
                if case.task == "abandon"
                else "completed",
            }
        )
    views = {}
    for skill, tasks in {
        "ux_navigation_analysis": ["navigation", "refresh"],
        "ux_form_analysis": ["validation", "duplicate", "abandon", "refresh"],
        "ux_feedback_analysis": ["enter", "click", "interrupt", "blank"],
    }.items():
        if skill in skills:
            views[skill] = [
                {
                    "task": j["task"],
                    "outcome": j["outcome"],
                    "friction": [f["rule"] for f in findings if f["task"] == j["task"]],
                }
                for j in journeys
                if j["task"] in tasks
            ]
    if "ux_review" in skills:
        views["ux_review"] = {
            "completed": sum(j["outcome"] == "completed" for j in journeys),
            "failed_expectations": len(findings),
            "priority": sorted(
                {
                    f["task"]
                    for f in findings
                    if f["rule"] in ("reply", "single", "retry", "validation")
                }
            ),
        }
    if "ux_persona_analysis" in skills:
        views["ux_persona_analysis"] = {
            "hypothesis": "Keyboard users need to resume drafts without sending twice.",
            "assumptions": ["Knows Enter and Send", "Can recognize retry feedback"],
            "validate_with": ["navigation", "refresh", "interrupt"],
        }
    if "ux_usability_test" in skills:
        views["ux_usability_test"] = [
            "Obtain consent. Use disposable data and allow withdrawal.",
            "Ask the participant to send a draft and explain what happened.",
            "Ask them to refresh an unsent draft and recover from an interruption.",
            "Ask about confusion. Record only minimized, consented observations.",
            *[f["retest"] for f in findings[:6]],
        ]
    return ("blocked" if incomplete else "failed" if findings else "passed"), {
        "browser": report.browser,
        "study": "Synthetic fetch. Step ms include probe waits. No human time or feedback.",
        "story": "As a chat user I want to send once and recover a missing response.",
        "prerequisites": [
            "Approved disposable app",
            "Guest composer and Send",
            "Same-origin fetch POST /api/chat",
        ],
        "choices": ["Enter", "Send", "Back", "Retry", "Leave draft"],
        "success": "One visible matching reply without duplicate submission",
        "journeys": journeys,
        "views": views,
        "findings": findings,
    }

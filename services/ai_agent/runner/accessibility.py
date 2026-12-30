"""Scoped accessibility checks and attributed manual observations."""

from typing import Literal

from psycopg.types.json import Jsonb
from pydantic import Field

from ..git.providers import Unavailable
from . import broker, browser

SKILL = "ui_accessibility_audit"
SCENARIO = "accessibility-v1"
# Criterion, level, impact, remediation. Version with the reviewed scenario.
RULES = {
    "button-name": (
        "4.1.2 A",
        "Unidentified action",
        "Give the button a descriptive accessible name.",
    ),
    "label": ("1.3.1 A", "Unknown input purpose", "Associate the visible label with its field."),
    "aria-roles": (
        "4.1.2 A",
        "Incorrect control semantics",
        "Prefer a native element or a supported role.",
    ),
    "aria-valid-attr-value": (
        "4.1.2 A",
        "Incorrect state",
        "Use an allowed ARIA value and a valid target.",
    ),
    "aria-required-attr": (
        "4.1.2 A",
        "Missing state",
        "Supply the required properties of the role.",
    ),
    "aria-dialog-name": (
        "4.1.2 A",
        "Unidentified dialog",
        "Associate a visible title with the dialog.",
    ),
    "color-contrast": (
        "1.4.3 AA",
        "Hard to read text",
        "Reach 4.5:1 for normal text or 3:1 for large text.",
    ),
    "image-alt": (
        "1.1.1 A",
        "Visual information lost",
        "Provide equivalent text or empty alt for decoration.",
    ),
    "html-has-lang": ("3.1.1 A", "Incorrect pronunciation", "Specify the document language."),
    "document-title": ("2.4.2 A", "Page hard to identify", "Set a meaningful page title."),
    "list": ("1.3.1 A", "List structure lost", "Use list items for list content."),
    "listitem": ("1.3.1 A", "Orphaned list item", "Place items inside a list."),
    "link-name": ("2.4.4 A", "Destination unclear", "Give the link a meaningful name in context."),
    "tab-order": ("2.4.3 A", "Unexpected navigation", "Place controls in a logical DOM order."),
    "escape-focus": (
        "2.1.2 A",
        "Keyboard user stuck",
        "Allow Tab and Shift+Tab to leave the input.",
    ),
    "focus-visible": (
        "2.4.7 AA",
        "Focus hard to locate",
        "Provide a visible keyboard focus indicator.",
    ),
    "dialog-focus": (
        "2.4.3 A",
        "Focus outside modal",
        "Move focus inside and restore it on dismissal.",
    ),
    "live-feedback": (
        "4.1.3 AA",
        "Update may be silent",
        "Use a persistent status or alert region.",
    ),
    "error-association": (
        "3.3.1 A",
        "Error hard to locate",
        "Describe the error and associate it with the field.",
    ),
    "scope": (None, "Unexamined content", "Inspect frames and shadow roots separately."),
}
MANUAL = {
    "keyboard": "Tab forward and backward. Check visibility, logical order and escape routes.",
    "screen_reader": "Read names, roles and states. Check errors and delayed updates.",
    "focus_return": "Open the dialog, dismiss with Escape and verify return to its trigger.",
    "alternatives": "Compare text alternatives and check decorative silence.",
    "comprehension": "Explain the next action, error recovery and outcome in your own words.",
}


class Check(browser.Strict):
    rule: str = Field(max_length=40)
    status: Literal["pass", "fail", "needs_review", "unavailable", "inapplicable"]
    element: str = Field(
        pattern=r"^(document|element-[1-9][0-9]{0,4}|composer|send|dialog|feedback)$"
    )


class Report(browser.Strict):
    browser: str = Field(pattern=r"^[0-9.]{1,40}$")
    engine: Literal["4.10.3"]
    checks: list[Check] = Field(max_length=180)


def evidence(output, binding):
    report = Report.model_validate_json(output, strict=True)
    seen = {c.rule for c in report.checks}
    if seen - RULES.keys():
        raise ValueError("Unexpected accessibility rule")
    for rule in sorted(RULES.keys() - seen):
        report.checks.append(Check(rule=rule, status="unavailable", element="document"))
    checks = []
    for item in report.checks:
        criterion, impact, fix = RULES[item.rule]
        entry = item.model_dump()
        entry.update(criterion=criterion, version=1)
        if item.status in ("fail", "needs_review", "unavailable"):
            entry.update(
                impact=impact,
                fix=fix,
                fingerprint=broker.digest([binding, item.rule, item.element]),
            )
        checks.append(entry)
    counts = {
        status: sum(c.status == status for c in report.checks)
        for status in ("pass", "fail", "needs_review", "unavailable", "inapplicable")
    }
    status = "failed" if counts["fail"] else "blocked" if counts["unavailable"] else "passed"
    return status, {
        "engine": "axe-core " + report.engine,
        "browser": report.browser,
        "checks": checks,
        "counts": counts,
        "viewport": [1024, 768],
        "coverage": "partial" if counts["unavailable"] else "selected_rules",
        "manual_tasks": MANUAL,
        "scope": "Automated observations only. Manual review required.",
    }


class Review(browser.Strict):
    task: Literal["keyboard", "screen_reader", "focus_return", "alternatives", "comprehension"]
    browser: str = Field(pattern=r"^[A-Za-z0-9 .()_-]{2,80}$")
    technology: str = Field(pattern=r"^[A-Za-z0-9 .()_-]{2,80}$")
    observation: str = Field(min_length=5, max_length=600, pattern=r"^[^<>\x00-\x1f]+$")
    outcome: Literal["pass", "fail", "needs_review", "unavailable", "inapplicable"]


def manual(db, row, subject, review=None):
    if row["artifact"]["scenario"] != SCENARIO or not row["artifact"].get("checks"):
        raise Unavailable
    if review:
        if (
            not review.observation.strip()
            or not review.browser.strip()
            or not review.technology.strip()
        ):
            raise Unavailable
        db.execute(
            """INSERT INTO ai_ui_accessibility_reviews(run_id,reviewer,observation)
            SELECT run_id,%s,%s FROM ai_agent_jobs WHERE run_id=%s AND expires_at>now()
            ON CONFLICT DO NOTHING""",
            (subject, Jsonb(review.model_dump()), row["run_id"]),
        )
    rows = db.execute(
        """WITH ranked AS (
        SELECT reviewer,observation,created_at,review_id,
        row_number() OVER (PARTITION BY observation->>'task'
            ORDER BY created_at DESC,review_id DESC) AS position
        FROM ai_ui_accessibility_reviews WHERE run_id=%s)
        SELECT reviewer,observation,created_at FROM ranked WHERE position<=10
        ORDER BY created_at DESC,review_id DESC""",
        (row["run_id"],),
    ).fetchall()
    latest = {}
    for entry in rows:
        latest.setdefault(entry["observation"]["task"], entry["observation"]["outcome"])
    return {
        "reviews": rows,
        "outstanding": [
            key for key in MANUAL if latest.get(key) not in ("pass", "fail", "inapplicable")
        ],
    }

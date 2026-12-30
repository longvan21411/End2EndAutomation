"""Bounded CSS viewport probes over authorized project breakpoints."""

import re
from typing import Literal

from pydantic import Field

from . import broker, browser

SKILL = "ui_responsive_analysis"
SCENARIO = "responsive-v1"


def matrix(profile):
    widths = {320, 768, 1440}
    points = set()
    for item in profile["files"]:
        for value in item.get("breakpoints", []):
            m = re.fullmatch(r"(\d+(?:\.\d+)?)(px|rem|em)", value)
            if m:
                points.add(round(float(m[1]) * (1 if m[2] == "px" else 16)))
    chosen = sorted(p for p in points if 241 <= p <= 2047)[:3]
    for p in chosen:
        widths.update((p - 1, p, p + 1))
    cases = [[w, 900, "default"] for w in sorted(widths)]
    cases.extend(
        [
            [768, 320, "landscape"],
            [320, 640, "portrait"],
            [320, 640, "rtl"],
            [768, 900, "text"],
            [768, 900, "zoom"],
            [320, 640, "translation"],
            [768, 900, "reduced"],
        ]
    )
    return {"cases": cases, "omitted": sorted(points - set(chosen))}


class Finding(browser.Strict):
    rule: Literal[
        "overflow",
        "clipping",
        "overlap",
        "obscured-focus",
        "spacing",
        "sticky-overlay",
        "navigation",
        "small-target",
    ]
    element: Literal["page", "sidebar", "modal", "table", "composer", "send", "navigation"]


class Sample(browser.Strict):
    index: int = Field(ge=0, lt=19)
    available: bool
    findings: list[Finding] = Field(max_length=32)
    scroll_regions: int = Field(ge=0, le=100)


class Report(browser.Strict):
    browser: str = Field(pattern=r"^[0-9.]{1,40}$")
    results: list[Sample] = Field(max_length=19)


def evidence(output, plan, binding):
    report = Report.model_validate_json(output, strict=True)
    samples = {s.index: s for s in report.results}
    if len(samples) != len(report.results) or any(i >= len(plan["cases"]) for i in samples):
        raise ValueError
    environments = []
    groups = {}
    for i, (width, height, mode) in enumerate(plan["cases"]):
        sample = samples.get(i)
        available = bool(sample and sample.available)
        environments.append(
            {
                "id": i,
                "width": width,
                "height": height,
                "mode": mode,
                "status": "unavailable" if not available else "fail" if sample.findings else "pass",
                "permitted_scrollers": sample.scroll_regions if available else None,
            }
        )
        if available:
            for finding in sample.findings:
                key = broker.digest([binding, finding.rule, finding.element])
                group = groups.setdefault(
                    key, {**finding.model_dump(), "fingerprint": key, "environments": []}
                )
                if i not in group["environments"]:
                    group["environments"].append(i)
    missing = sum(e["status"] == "unavailable" for e in environments)
    partial = bool(missing or plan["omitted"])
    return ("blocked" if partial else "failed" if groups else "passed"), {
        "engine": "Chromium",
        "browser": report.browser,
        "matrix_version": 1,
        "limitations": "CSS emulation, 16px media units, synthetic text. No devices.",
        "environments": environments,
        "findings": list(groups.values()),
        "coverage": "partial" if partial else "complete",
        "missing": missing,
        "omitted_breakpoints": plan["omitted"],
    }

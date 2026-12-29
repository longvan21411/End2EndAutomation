"""Generate and run the operator-approved reply helper contract in a disposable build."""

import json
import re
from pathlib import Path, PurePosixPath
from tempfile import TemporaryFile
from time import monotonic
from typing import Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from ..git import browse
from ..git.policy import permits
from ..git.providers import Unavailable
from ..git.snapshots import Snapshot
from . import broker, browser, proposals
from .browser import SHA, Image, Strict

PROFILE = "reply-v1"
TEMPLATE = Path(__file__).with_name("contract.template.cjs").read_text()
CASES = re.findall(r'test\("([a-z0-9_]+)"', TEMPLATE)
# A closed grammar keeps project imports, statements and scripts out of the harness.
UNSAFE = "data.reply.trim()"
SAFE = 'typeof data.reply === "string" ? data.reply.trim() : ""'
MODULE = re.compile(
    r"\s*export function ([A-Za-z][a-zA-Z0-9_]{0,48})\(data\)\s*\{\s*return ("
    + re.escape(UNSAFE)
    + "|"
    + re.escape(SAFE)
    + r");?\s*\}\s*"
)


class Target(Strict):
    project: str
    repo: UUID
    revision: SHA
    path: str = Field(pattern=r"^[A-Za-z0-9_/-]+\.mjs$", max_length=200)
    runner: Image
    profile: Literal["reply-v1"]


class Request(Strict):
    repo: UUID
    ref: str = Field(default="", max_length=240)
    revision: SHA
    profile: Literal["reply-v1"]

    @property
    def evidence(self):
        return ()


class Submit(Request):
    operation_id: UUID
    test_digest: str = Field(pattern="^[a-f0-9]{64}$")


class PatchRequest(Request):
    regression_run: UUID


class PatchSubmit(Submit):
    regression_run: UUID
    proposal_digest: str = Field(pattern="^[a-f0-9]{64}$")


def generate(source):
    match = MODULE.fullmatch(source)
    if not match:
        raise Unavailable
    tests = TEMPLATE.replace("__EXPORT__", match[1])
    return {
        "files": {"generated.test.cjs": tests},
        "test_digest": broker.digest(tests),
        "cases": CASES,
        "command_profile": PROFILE,
        "command": "node --test --test-reporter=tap generated.test.cjs",
    }


def prepare(db, owner, subject, agent, request, config, skill, *, replay=False):
    if skill.startswith("patch_") and (
        not agent
        or not all(agent.can("react_express", k) for k in ("patch_generation", "test_execution"))
    ):
        raise Unavailable
    if not agent or not all(agent.can("react_express", k) for k in {"test_generation", skill}):
        raise Unavailable
    try:
        targets = TypeAdapter(list[Target]).validate_json(config["AI_TEST_TARGETS"])
        (target,) = [
            t
            for t in targets
            if (t.repo, t.project, t.revision) == (request.repo, agent.id, request.revision)
        ]
    except ValueError:
        raise Unavailable from None
    s = Snapshot(db, owner, subject, agent, request, config)
    if not permits(s.policy, target.path):
        raise Unavailable
    try:
        manifest = str(PurePosixPath(target.path).with_name("package.json"))
        data = json.loads(browse.file_text(s.adapter, s.policy, s.sha, manifest))
        if data["scripts"]["test"] != "node --test":
            raise Unavailable
        source = browse.file_text(s.adapter, s.policy, s.sha, target.path)
    except (KeyError, TypeError, ValueError, RecursionError):
        raise Unavailable from None
    report = generate(source)
    report.update(revision=s.sha, path=target.path, runner=target.runner)
    if skill.startswith("patch_"):
        if not replay:
            proposals.confirm(s, request.regression_run, fingerprint(s, report))
        report["proposal"] = proposals.proposal(source, report, request.regression_run)
    s.check()
    return s, source, report


def preview(db, owner, subject, agent, request, config, skill):
    return prepare(db, owner, subject, agent, request, config, skill)[2]


def fingerprint(s, report):
    return broker.digest([report, s.scope, s.ref, s.agent.configuration_version])


def submit(db, owner, subject, agent, request, config, skill):
    s, _, report = prepare(db, owner, subject, agent, request, config, skill)
    if request.test_digest != report["test_digest"]:
        raise Unavailable
    initial = None
    if skill == "patch_verification":
        if request.proposal_digest != report["proposal"]["proposal_digest"]:
            raise Unavailable
        initial = report
    row = broker.enqueue(s, skill, request.operation_id, fingerprint(s, report), 0, initial)
    return browser.summary(row)


def recheck(db, row, subject, agent, config):
    request = Request(
        repo=row["repository_id"], revision=row["sha"], ref=row["ref"], profile=PROFILE
    )
    if row["skill"] == "patch_verification":
        if not row["artifact"] or broker.digest(row["artifact"]) != row["artifact_digest"]:
            raise Unavailable
        request = PatchRequest(
            **request.model_dump(), regression_run=row["artifact"]["proposal"]["regression_run"]
        )
    s, source, report = prepare(
        db, row["owner_id"], subject, agent, request, config, row["skill"], replay=True
    )
    if fingerprint(s, report) != row["scenario_digest"]:
        raise Unavailable
    return source, report


def control(db, owner, subject, agent, run, action, config, skill):
    row = db.execute(
        """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND project=%s AND owner_id=%s
      AND skill=%s AND expires_at>now()""",
        (run, agent.id, owner, skill),
    ).fetchone()
    if not row:
        raise Unavailable
    if action == "cancel":
        return browser.summary(broker.cancel(db, run) or row)
    recheck(db, row, subject, agent, config)
    result = browser.summary(row)
    if action == "artifact":
        if not row["artifact"] or broker.digest(row["artifact"]) != row["artifact_digest"]:
            raise Unavailable
        result["artifact"] = row["artifact"]
    return result


def evaluate(output):
    data = json.loads(output)
    if not isinstance(data, dict):
        raise ValueError
    if data.get("failure") in ("setup", "build", "infrastructure", "patch"):
        return {"status": "blocked", "failure": data["failure"]}
    rows = data.get("results")
    if (
        not isinstance(rows, list)
        or not all(
            isinstance(r, list) and len(r) == 2 and r[1] in ("passed", "failed", "skipped")
            for r in rows
        )
        or [r[0] for r in rows] != CASES
        or not CASES
        or not re.fullmatch(r"v24\.\d{1,4}\.\d{1,4}", str(data.get("version", "")))
    ):
        return {"status": "blocked", "failure": "incomplete"}
    counts = {}
    for name, state in rows:
        suite = name.split("_")[0]
        group = counts.setdefault(suite, {"passed": 0, "failed": 0, "skipped": 0})
        group[state] += 1
    failed = any(state == "failed" for _, state in rows)
    if (
        any(state == "skipped" for _, state in rows)
        or type(data.get("exit")) is not int
        or data["exit"] != int(failed)
    ):
        return {"status": "blocked", "failure": "incomplete", "counts": counts}
    return {
        "status": "failed" if failed else "passed",
        "failure": "assertions" if failed else None,
        "version": data["version"],
        "exit": data["exit"],
        "counts": counts,
        "results": dict(rows),
        "build": "passed",
        "type_check": "passed",
    }


def execute(run, source, report, cancelled, edit=None):
    if cancelled():
        raise InterruptedError
    start = monotonic()
    command = broker.container(broker.names(run)[1], "none", report["runner"])
    with TemporaryFile() as stream:
        stream.write(
            json.dumps(
                {"source": source, "edit": edit, "tests": report["files"]["generated.test.cjs"]}
            ).encode()
        )
        stream.seek(0)
        output = broker.bounded(
            [*command, "-i", "--entrypoint", "/node", report["runner"], "/runner/suite.cjs"],
            cancelled,
            start + 30,
            stream,
        )
    result = evaluate(output)
    result["elapsed_ms"] = round(1000 * (monotonic() - start))
    return result


def execute_job(db, job, subject, agent, config, cancelled):
    source, report = recheck(db, job, subject, agent, config)
    before = execute(job["run_id"], source, report, cancelled)
    recheck(db, job, subject, agent, config)
    if job["skill"] == "test_execution":
        return before["status"], {**report, "run": before}
    after = execute(job["run_id"], source, report, cancelled, report["proposal"]["edit"])
    recheck(db, job, subject, agent, config)
    status, reason = proposals.verdict(before, after)
    return status, {"before": before, "after": after, "reason": reason}


def work(db, config):
    for skill in ("patch_verification", "test_execution"):
        run = broker.work(db, config, skill, execute_job)
        if run:
            return run

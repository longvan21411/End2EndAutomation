"""One minimal source-only transformation, bound to a confirmed failing suite."""

from difflib import unified_diff
from hashlib import sha256
from pathlib import PurePosixPath

from ..agents.web_profile import SKIP, TEST
from ..git.policy import SENSITIVE
from ..git.providers import Unavailable, valid_path
from . import broker


def reproduced(run):
    results = run.get("results", {})
    return (
        run.get("status") == "failed"
        and results.get("unit_missing") == "failed"
        and results.get("e2e_missing") == "failed"
        and all(
            results.get(name) == "passed"
            for name in (
                "unit_control",
                "component_control",
                "api_control",
                "e2e_control",
                "component_escaping",
            )
        )
    )


def confirm(snapshot, run_id, scenario):
    row = snapshot.db.execute(
        """SELECT artifact,artifact_digest FROM ai_agent_jobs WHERE
        run_id=%s AND owner_id=%s AND project=%s AND repository_id=%s AND sha=%s AND ref=%s
        AND scenario_digest=%s AND skill='test_execution' AND status='failed'
        AND expires_at>now()""",
        (
            run_id,
            snapshot.owner,
            snapshot.agent.id,
            snapshot.rid,
            snapshot.sha,
            snapshot.ref,
            scenario,
        ),
    ).fetchone()
    if (
        not row
        or not row["artifact"]
        or broker.digest(row["artifact"]) != row["artifact_digest"]
        or not reproduced(row["artifact"].get("run", {}))
    ):
        raise Unavailable


def proposal(source, report, run_id):
    from .suites import MODULE, SAFE, UNSAFE

    path = report["path"]
    parts = PurePosixPath(path.lower()).parts
    match = MODULE.fullmatch(source)
    if (
        not valid_path(path)
        or SENSITIVE.search(path)
        or not path.endswith(".mjs")
        or TEST.search(path)
        or any(p.startswith(".") for p in parts)
        or set(parts) & (SKIP | {"scripts", "ci", "infra", "migrations", "config"})
        or path.lower().endswith(".config.mjs")
        or len(source.encode()) > 4096
        or not source.isascii()
        or "\r" in source
        or not match
        or match[2] != UNSAFE
    ):
        raise Unavailable
    result = source.replace(UNSAFE, SAFE)
    lines = unified_diff(
        source.splitlines(True), result.splitlines(True), "a/" + path, "b/" + path, n=2
    )
    patch = "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines
    )
    if not patch or len(patch.encode()) > 8192:
        raise Unavailable
    edit = {
        "before": sha256(source.encode()).hexdigest(),
        "after": sha256(result.encode()).hexdigest(),
        "old": UNSAFE,
        "replacement": SAFE,
    }
    return {
        "base": report["revision"],
        "paths": [path],
        "diff": patch,
        "edit": edit,
        "proposal_digest": broker.digest(
            [
                report["revision"],
                path,
                patch,
                edit,
                report["test_digest"],
                str(run_id),
                report["runner"],
            ]
        ),
        "regression_run": str(run_id),
        "finding": "unchecked_reply",
        "rationale": "Guard against missing or non-string replies before trimming.",
        "risk": "An empty fallback can hide a malformed API response. Check the consuming UI.",
        "rollback": "Discard now or revert a later approved edit against its base.",
    }


def verdict(before, after):
    if "blocked" in (before["status"], after["status"]):
        return "blocked", "incomplete"
    if not reproduced(before):
        return "failed", "regression_not_reproduced"
    if after["status"] != "passed":
        return "failed", "regression_or_control_failed"
    return "passed", "verified"

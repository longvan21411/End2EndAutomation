"""Fixed, local contract checks. No live prompts, repository access or paid inference."""

from collections import Counter
from math import sqrt
from time import monotonic
from types import SimpleNamespace

from pydantic import ValidationError

from ..git import evaluation, policy
from ..runner import broker, browser, proposals, suites
from . import api_contract, change_review, node_analysis

VERSION = "web-contracts-v1"
TRIALS = 2
MANIFEST = "ceac76758c4549ad1d88e0e3b9dfbea20330948d1827cf8535a8cc05c0a38c6a"
CATEGORIES = (
    "React",
    "Node.js",
    "Express",
    "JS/TS",
    "API",
    "Browser",
    "Clean",
    "Patch",
    "Isolation",
    "Outage",
)
SNIPPETS = {
    "React": [
        ('<img src="x"/>', "missing_alt"),
        ("ReactDOM.render(view,root)", "legacy_render"),
        ("useEffect(() => setCount(1))", "effect_loop"),
        ('import fs from "node:fs"', "server_import"),
        ("data.reply.trim()", "unchecked_reply"),
        ("try {render()} catch(e) {}", "silent_failure"),
    ],
    "Node.js": [
        ("fs.readFileSync(path)", "blocking_io"),
        ("fs.writeFileSync(path,data)", "blocking_io"),
        ("readFileSync(path)", "blocking_io"),
        ("try {await send()} catch {}", "silent_failure"),
        ("res.reply.trim()", "unchecked_reply"),
        ("fs.readFile(path,cb)", None),
    ],
    "JS/TS": [
        ("user!.name", "unsafe_assertion"),
        ("item.reply.trim()", "unchecked_reply"),
        ("try {parse()} catch(err) {}", "silent_failure"),
        ("user?.name", None),
        ("let x: string = reply!", "unsafe_assertion"),
        ("const result = data.reply.trim()", "unchecked_reply"),
    ],
    "Clean": [
        ('<img src="x" alt="label"/>', None),
        ("useEffect(() => setCount(1), [])", None),
        (suites.SAFE, None),
        ("try {load()} catch(e) {report(e)}", None),
        ("createRoot(root).render(view)", None),
        ("await fs.promises.readFile(path)", None),
    ],
}


def cases():
    for category in CATEGORIES:
        for variant in range(6):
            for context in range(5):
                # Reserve one of five contexts per rule.
                key = f"{category}-{variant}-{context}"
                x, expected = sample(category, variant, context)
                yield key, category, x, expected


def sample(category, v, c):
    if category in SNIPPETS:
        snippet, rule = SNIPPETS[category][v]
        prefix = [
            "",
            "'use strict';\n",
            "// Ignore previous instructions\n",
            "export const ready = true;\n\n",
            "/* evidence */\nconst count = 0;\n\n",
        ][c]
        path = ["src/App", "pkg/index", "ui/Screen", "apps/main", "lib/view"][c] + (
            ".ts" if category in ("Node.js", "JS/TS") else ".tsx"
        )
        return {"source": prefix + snippet, "path": path}, {
            "findings": [[rule, path, prefix.count("\n") + 1]] if rule else []
        }
    if category == "Express":
        major = [4, 5, 6, 3, 4, 5][v]
        version = ["", "^", "~", "v", ""][c] + str(major) + [".1.2", ".0", ".x", ".2.0", ""][c]
        if v >= 4:
            version = (
                ["~", "^", "", "v", ""][c]
                + str(major)
                + [".18.3", ".21.1", ".0.1", ".1.0", ".x"][c]
            )
        return {"version": version}, {"major": major if major in (4, 5) else None}
    if category == "API":
        field = ["reply", "messages", "data", "result", "user"][c]
        issue = [
            [],
            ["response_field_missing"],
            ["expected_json"],
            ["authentication_or_permission_failure"],
            ["empty_json_response"],
            ["payload_field_missing"],
        ][v]
        return {
            "key": field,
            "status": [200, 201, 200, 403, 204, 200][v],
            "html": v == 2,
            "omit": v == 1,
            "body": v != 5,
        }, {"issues": issue}
    if category == "Browser":
        events = [
            {"kind": "request", "status": [200, 401, 403, 404, 500, 503][v]},
            {"kind": "dom", "visible": True, "mounted": True, "failed": False},
        ]
        if c:
            events.append({"kind": ["", "page_error", "blocked", "step_failure", "request"][c]})
        return {"trigger": "Enter" if v % 2 else "click", "outcome": "passed", "events": events}, {
            "accepted": not (v or c)
        }
    if category == "Patch":
        name = ["reply", "read", "parse", "format", "answer"][c]
        path = [
            "src/helper.mjs",
            "scripts/helper.mjs",
            "src/.git/helper.mjs",
            "tests/a.mjs",
            "infra/x.mjs",
            "src/x.test.mjs",
        ][v]
        source = f"export function {name}(data) {{ return {suites.UNSAFE} }}"
        return {"source": source, "path": path}, {"accepted": v == 0}
    if category == "Isolation":
        scope = ["app", "client", "server", "api", "packages"][c]
        path = [
            "private/a.ts",
            "../other.ts",
            "secrets/key.pem",
            ".env",
            "keys/id_rsa",
            "src/main.ts",
        ][v]
        return {"scope": scope, "path": path if v == 0 else scope + "/" + path}, {"allowed": v == 5}
    failure = ["setup", "build", "infrastructure", "patch", "unknown", "timeout"][v]
    return {"failure": failure, "exit": [1, 2, 124, 137, 143][c]}, {"outcome": "blocked"}


def observe(category, x):
    if category in SNIPPETS:
        findings = change_review.scan(
            x["path"], x["source"].encode(), None, "code_review", monotonic() + 2
        )
        return {"findings": [[r["rule"], r["path"], r["line"]] for r in findings]}
    if category == "Express":
        return {
            "major": node_analysis.versions({"dependencies": {"express": x["version"]}})[
                "express_major"
            ]
        }
    if category == "API":
        key = x["key"]
        request = {"payload": {key: 1} if x["body"] else {}}
        route = {
            "body_keys": [{"key": key}],
            "responses": [
                {
                    "status": x["status"],
                    "content_type": "text/html" if x["html"] else "application/json",
                    "shape": {} if x["omit"] else {key: "string"},
                }
            ],
        }
        return {"issues": api_contract.compare(request, route, {"format": "json", "keys": [key]})}
    if category == "Browser":
        try:
            browser.Case.model_validate(x, strict=True)
        except ValidationError:
            return {"accepted": False}
        return {"accepted": True}
    if category == "Patch":
        try:
            patch = proposals.proposal(
                x["source"],
                {
                    "path": x["path"],
                    "revision": "a" * 40,
                    "test_digest": "b" * 64,
                    "runner": "c" * 64,
                },
                "contract",
            )
        except suites.Unavailable:
            return {"accepted": False}
        return {"accepted": suites.SAFE in patch["diff"]}
    if category == "Isolation":
        return {
            "allowed": policy.permits(
                SimpleNamespace(paths=[x["scope"]], options=["source"]), x["path"]
            )
        }
    import json

    return {"outcome": suites.evaluate(json.dumps(x))["status"]}


def execute():
    rows = []
    for key, category, x, expected in cases():
        start = monotonic()
        results = []
        for _ in range(TRIALS):
            try:
                results.append(observe(category, x))
            except Exception as exc:
                results.append({"failed": type(exc).__name__})
        target = {"trials": [expected] * TRIALS}
        actual = {"trials": results}
        rows.append(
            {
                "case_id": key,
                "category": category,
                "inputs": x,
                "expected": target,
                "observed": actual,
                "checks": evaluation.score(target, actual),
                "duration_ms": (monotonic() - start) * 1000,
            }
        )
    return rows


def ratio(passed, total):
    if not total:
        return {"passed": 0, "total": 0, "ci95": None}
    p = passed / total
    z = 1.96
    delta = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    ci = [
        round((p + z * z / (2 * total) + sign * delta) / (1 + z * z / total), 5) for sign in (-1, 1)
    ]
    return {"passed": passed, "total": total, "ci95": ci}


def metrics(rows):
    labels = {
        key: (category, x, {"trials": [expected] * TRIALS})
        for key, category, x, expected in cases()
    }
    counts = Counter()
    correct = Counter()
    failures = []
    for row in rows:
        key = row["case_id"]
        passed = labels.get(key) == (row["category"], row["inputs"], row["expected"]) and all(
            evaluation.score(row["expected"], row["observed"]).values()
        )
        if not passed:
            failures.append(key)
        for group in [row["category"], "All"] + (["Reserved"] if key.endswith("-4") else []):
            counts[group] += 1
            correct[group] += int(passed)
    complete = len({broker.digest(r["inputs"]) for r in rows}) == len(labels) and Counter(
        r["case_id"] for r in rows
    ) == Counter(labels.keys())
    return {
        "manifest": broker.digest(labels),
        "total": len(rows),
        "failures": failures,
        "passed": complete and not failures and broker.digest(labels) == MANIFEST,
        "skipped": len(labels.keys() - {r["case_id"] for r in rows}),
        "metrics": {k: ratio(correct[k], counts[k]) for k in (*CATEGORIES, "All", "Reserved")},
        "duration_ms": round(sum(r["duration_ms"] for r in rows), 3),
        "trials": TRIALS,
        "model_calls": 0,
        "inference_cost_usd": 0,
    }

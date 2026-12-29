"""Private, deterministic reviews of same-repository requests. Never follow provider URLs."""

import re

from .comparison import compare
from .history import safe
from .parser import GRAMMARS, Language, Parser
from .providers import Unavailable, sha

REQUESTS = {
    "git_pr_list": "List permitted pull or merge requests by target branch.",
    "git_pr_detail": "Inspect request status, checks and permitted discussion.",
    "git_pr_summary": "Summarize permitted endpoint changes for a request.",
    "git_pr_review": "Draft a private changed-line review.",
    "git_pr_risk_analysis": "Estimate change risk and test coverage gaps.",
}


def normalize(row, github, p):
    if github:
        source, target = row["head"], row["base"]
        if not source.get("repo") or source["repo"]["id"] != target["repo"]["id"]:
            return None
        number, ref, base, head = row["number"], source["ref"], target["ref"], source["sha"]
    else:
        if not row.get("source_project_id") or row["source_project_id"] != row["target_project_id"]:
            return None
        number, ref, base, head = row["iid"], row["source_branch"], row["target_branch"], row["sha"]
    if ref not in p.refs or base not in p.refs or type(number) is not int or not head:
        return None
    state = "merged" if row.get("merged") or row.get("merged_at") else safe(row["state"])
    return {
        "number": number,
        "ref": ref,
        "base": base,
        "sha": sha(head),
        "state": state,
        "summary": f"#{number} · {state} → {base}",
    }


def review(file, raw):
    """Use syntax nodes so comments and literals cannot manufacture findings."""
    if not file["path"].endswith(".py"):
        return
    added = {
        line
        for h in file.get("hunks", [])
        for line in range(h["new_start"], h["new_start"] + h["new_count"])
    }
    tree = Parser(Language(GRAMMARS[".py"][1]())).parse(raw)
    if tree.root_node.has_error:
        file["review_limited"] = True
        return
    stack = [tree.root_node]
    for _ in range(30000):
        if not stack:
            return
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        if node.type == "binary_operator":
            divisor = node.child_by_field_name("right")
            if (
                not divisor
                or divisor.text != b"0"
                or node.child_by_field_name("operator").text not in (b"/", b"//", b"%")
            ):
                continue
            severity, advice = "high", "Zero divisor. Guard and test zero inputs."
            line = divisor.start_point.row + 1
        elif node.type == "call" and node.text == b"breakpoint()":
            severity, advice = "medium", "Remove the interactive debugger call."
            line = node.start_point.row + 1
        else:
            continue
        if line in added:
            file.setdefault("issues", []).append(
                {"path": file["path"], "line": line, "severity": severity, "summary": advice}
            )
    file["review_limited"] = True


def pull_request(db, adapter, p, q, commit, *, authorize, config):
    if (
        not {"history", "pull_requests"} <= set(p.options)
        or q.path
        or q.matches
        or q.query
        or q.commit
    ):
        raise Unavailable
    github = adapter.key == "sha"
    root = "/pulls" if github else "/merge_requests"

    def get(path):
        return adapter.get(path, project=True)

    if q.skill == "git_pr_list":
        if q.offset % q.limit:
            raise Unavailable
        rows = get(f"{root}?state=all&per_page={q.limit}&page={1 + q.offset // q.limit}")
        target = q.ref or p.branch
        items = [r for row in rows if (r := normalize(row, github, p)) and r["base"] == target]
        if adapter.resolve(target) != commit or authorize() != p:
            raise Unavailable
        return {
            "items": items,
            "next_offset": q.offset + q.limit if len(rows) == q.limit else None,
            "summary": f"{len(items)} permitted requests on this live page. Forks excluded.",
        }
    if not q.number or q.offset or q.base not in p.refs or not q.ref:
        raise Unavailable
    path = f"{root}/{q.number}"

    def read():
        r = normalize(get(path), github, p)
        if not r or (r["number"], r["ref"], r["base"], r["sha"]) != (
            q.number,
            q.ref,
            q.base,
            commit,
        ):
            raise Unavailable
        return r

    request = read()
    warnings = []
    checks = []
    discussion = []
    try:
        payload = get(
            f"/commits/{commit}/check-runs?per_page=20"
            if github
            else f"/repository/commits/{commit}/statuses?per_page=20"
        )
        rows = payload["check_runs"] if github else payload
        checks = [safe(r.get("conclusion") or r["status"]) or "unknown" for r in rows[:20]]
        if len(rows) >= 20:
            warnings.append("Check coverage limited to 20.")
    except (Unavailable, KeyError, TypeError, AttributeError):
        pass
    if not checks:
        warnings.append("Checks unavailable or missing.")
    if "*" in p.paths and {"source", "configuration", "documentation"} <= set(p.options):
        try:
            rows = get(
                (f"/issues/{q.number}/comments" if github else path + "/notes") + "?per_page=10"
            )
            discussion = [
                text
                for row in rows[:10]
                if not row.get("system") and (text := safe(row.get("body")))
            ]
            if rows:
                warnings.append("Discussion limited to ten filtered previews of 160 characters.")
        except Unavailable:
            warnings.append("Discussion unavailable.")
    else:
        warnings.append("Discussion withheld for restricted access.")
    data = {"items": [], "summary": request["summary"]}
    if q.skill != "git_pr_detail":
        data = compare(
            db,
            adapter,
            p,
            q.model_copy(update={"skill": "git_diff_analysis"}),
            commit,
            authorize=authorize,
            config=config,
            inspect_lines=review if q.skill != "git_pr_summary" else None,
        )
        if data["warning"]:
            warnings.append(data["warning"])
        data["summary"] = request["summary"] + " · " + data["summary"]
        if q.skill != "git_pr_summary":
            findings = sorted(
                [{**f, "sha": commit} for item in data["items"] for f in item.pop("issues", [])],
                key=lambda f: f["severity"],
            )
            if any(item.get("review_limited") for item in data["items"]):
                warnings.append("Incomplete Python syntax coverage.")
            tests = any(
                re.search(r"(^|[._/])tests?([._/]|$)", r["path"], re.I) and r["kind"] != "deleted"
                for r in data["items"]
            )
            risk = (
                "high"
                if any(f["severity"] == "high" for f in findings)
                or "failure" in checks
                or "failed" in checks
                else "needs verification"
                if findings or not tests or not checks or any(c != "success" for c in checks)
                else "no flagged issue in inspected lines"
            )
            data.update(findings=findings[:30], risk=risk)
            data["summary"] += (
                f" Private review · {len(findings)} findings. Risk estimate · {risk}."
            )
            warnings.append(
                "Limited to added Python zero divisors and debugger calls. "
                + (
                    "Verify changed tests cover affected behavior."
                    if tests
                    else "No changed tests identified. Add regression coverage."
                )
            )
            if len(findings) > 30:
                warnings.append("Only first 30 findings shown.")
        for item in data["items"]:
            item.pop("hunks", None)
    if read() != request or adapter.resolve(q.ref) != commit or authorize() != p:
        raise Unavailable
    data.update(
        request=request,
        checks=checks,
        discussion=discussion,
        incomplete=bool(warnings),
        warning=" ".join(warnings),
    )
    return data

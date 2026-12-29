"""Endpoint comparisons and isolated, per-file three-way checks on committed blobs."""

import os
import re
import subprocess
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from . import parser
from .policy import SECRET, permits
from .providers import Oversized, Unavailable

COMPARE = {
    "git_branch_compare": "Summarize permitted endpoint changes and affected definitions.",
    "git_diff_analysis": "Inspect bounded, cited patch hunks between two approved refs.",
    "git_conflict_analysis": "Check local three-way text conflicts in isolation.",
}
MAX_FILES = 40
MAX_PATCH = 12000
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def changes(left, right):
    """Match identical moves only inside the authorized projection."""
    deleted = left.keys() - right.keys()
    by_blob = defaultdict(list)
    for path in sorted(deleted, reverse=True):
        by_blob[left[path][0]].append(path)
    for path in sorted(right.keys() - left.keys()):
        candidates = by_blob[right[path][0]]
        if candidates:
            old = candidates.pop()
            deleted.remove(old)
            yield "renamed", old, path
        else:
            yield "added", None, path
    for path in sorted(deleted):
        yield "deleted", path, None
    for path in sorted(left.keys() & right.keys()):
        if left[path] != right[path]:
            yield "modified", path, path


def isolated(directory, deadline, *args):
    timeout = min(3, deadline - monotonic())
    if timeout <= 0:
        raise Unavailable
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", *args],
            cwd=directory,
            env={
                "PATH": os.defpath,
                "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CEILING_DIRECTORIES": str(directory.parent),
            },
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise Unavailable from None


def classify(raw):
    try:
        text = raw.decode()
    except UnicodeError:
        return "binary"
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
        return "binary"
    if SECRET.search(text):
        return "sensitive"
    return None


def diff(directory, deadline, item, remaining, show):
    result = isolated(
        directory,
        deadline,
        "diff",
        "--no-index",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        "--unified=0",
        "--",
        "before",
        "after",
    )
    if result.returncode != 1:
        raise Unavailable
    patch = result.stdout.decode()
    starts = list(re.finditer("^@@ ", patch, re.M))
    if not starts:
        raise Unavailable
    ranges = [[], []]
    item.update(additions=0, deletions=0, hunks=[])
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(patch)
        hunk = patch[match.start() : end]
        header = HUNK.match(hunk)
        if not header:
            raise Unavailable
        a, n, b, m = header.groups()
        old, new = int(n or 1), int(m or 1)
        item["deletions"] += old
        item["additions"] += new
        if old:
            ranges[0].append((int(a), int(a) + old - 1))
        if new:
            ranges[1].append((int(b), int(b) + new - 1))
        if show:
            if len(hunk) > remaining or len(item["hunks"]) >= 20:
                item["patch_omitted"] = True
            else:
                item["hunks"].append(
                    {
                        "old_start": int(a),
                        "old_count": old,
                        "new_start": int(b),
                        "new_count": new,
                        "patch": hunk,
                    }
                )
                remaining -= len(hunk)
    return ranges, remaining


def symbols(path, raw, ranges):
    if not path or Path(path).suffix.lower() not in parser.GRAMMARS:
        return [], False
    file, _ = parser.parse(path, raw)
    if not file or file["mode"] != "syntax":
        return [], True
    names = []
    starts = [a for a, _ in ranges]
    for name, _, start, end in file["symbols"]:
        i = bisect_right(starts, end) - 1
        if i >= 0 and ranges[i][1] >= start:
            names.append(name)
    return names[:12], len(names) > 12


def conflict(adapter, ancestor, original, left, right, item, directory):
    path = item["path"]
    if not ancestor or item["kind"] == "renamed":
        return "uncertain"
    if left.get(path) == original.get(path) or right.get(path) == original.get(path):
        return "one-sided"
    if path not in left or path not in right or path not in original:
        return "uncertain"
    raw = adapter.file(ancestor, path)
    if len(raw) > 262144 or classify(raw):
        return "uncertain"
    (directory / "ancestor").write_bytes(raw)
    result = isolated(
        directory, adapter.deadline, "merge-file", "-p", "-q", "before", "ancestor", "after"
    )
    if result.returncode == 0:
        return "no text conflict"
    return "confirmed text conflict" if 1 <= result.returncode <= 127 else "uncertain"


def inspect(adapter, base, head, change, remaining, show, context, inspect_lines=None):
    kind, old, new = change
    item = {"kind": kind, "path": new or old, "old_path": old}
    if context:
        item["conflict"] = "uncertain"
    try:
        before = adapter.file(base, old) if old else b""
        after = adapter.file(head, new) if new else b""
        if max(len(before), len(after)) > 262144:
            raise Oversized
        reason = classify(before) or classify(after)
        if reason:
            item["omitted"] = reason
            return item, remaining
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "before").write_bytes(before)
            (directory / "after").write_bytes(after)
            if before != after:
                ranges, remaining = diff(directory, adapter.deadline, item, remaining, show)
                if inspect_lines and new:
                    inspect_lines(item, after)
                for key, path, raw, spans in zip(
                    ("before", "after"), (old, new), (before, after), ranges, strict=True
                ):
                    names, limited = symbols(path, raw, spans)
                    item[key + "_symbols"] = names
                    if limited:
                        item["symbols_limited"] = True
            else:
                item.update(additions=0, deletions=0)
            if context:
                item["conflict"] = conflict(adapter, *context, item, directory)
    except Oversized:
        item["omitted"] = "oversized"
    except OSError:
        raise Unavailable from None
    return item, remaining


def compare(db, adapter, p, q, commit, *, authorize, config, inspect_lines=None):
    if (
        "history" not in p.options
        or not q.ref
        or q.base not in p.refs
        or not set(p.options) & {"documentation", "source", "configuration"}
        or q.path
        and not permits(p, q.path)
        or q.offset
        or q.commit
        or q.matches
        or q.query
    ):
        raise Unavailable
    base = adapter.resolve(q.base)
    if q.base_revision and base != q.base_revision:
        raise Unavailable

    pin = sha256(f"{p.repository_id}:{p.revision}:{base}:{commit}".encode()).hexdigest()
    if q.snapshot and q.snapshot != pin:
        raise Unavailable

    def snapshot(revision):
        return {
            path: entry
            for path, entry in adapter.files(revision, lambda d: permits(p, d, True))
            if permits(p, path)
        }

    left = snapshot(base)
    right = left if base == commit else snapshot(commit)
    delta = sorted(
        (c for c in changes(left, right) if not q.path or q.path in c[1:]),
        key=lambda c: c[2] or c[1],
    )
    result = {
        "base": q.base,
        "base_revision": base,
        "comparison": "endpoints",
        "snapshot": pin,
        "range": base + ".." + commit,
    }
    context = None
    if q.skill == "git_conflict_analysis":
        ancestor, reason = adapter.common_base(base, commit)
        result.update(merge_base=ancestor, ancestry_warning=reason)
        context = (ancestor, snapshot(ancestor) if ancestor else {}, left, right)
    items = []
    remaining = MAX_PATCH
    for change in delta[: min(q.limit, MAX_FILES)]:
        item, remaining = inspect(
            adapter,
            base,
            commit,
            change,
            remaining,
            q.skill == "git_diff_analysis",
            context,
            inspect_lines,
        )
        if change[1] and change[2] and left[change[1]][1] != right[change[2]][1]:
            item["mode_change"] = left[change[1]][1] + " → " + right[change[2]][1]
        items.append(item)
    counts = Counter(added=0, deleted=0, modified=0, renamed=0)
    counts.update(c[0] for c in delta)
    counts.update(
        files=len(delta),
        inspected=len(items),
        binary=sum(r.get("omitted") == "binary" for r in items),
        additions=sum(r.get("additions", 0) for r in items),
        deletions=sum(r.get("deletions", 0) for r in items),
    )
    summary = (
        f"Permitted files · {counts['added']} added, {counts['deleted']} deleted, "
        f"{counts['modified']} modified, {counts['renamed']} exact renames. "
        f"Inspected {len(items)} of {len(delta)} · {counts['binary']} binary, "
        f"text +{counts['additions']} −{counts['deletions']}."
    )
    warnings = []
    if len(items) < len(delta):
        warnings.append("File limit reached. Narrow with path= or increase limit up to 40.")
    if any(r.get("omitted") for r in items):
        warnings.append("Line totals exclude binary, oversized or sensitive files.")
    if any(r.get("patch_omitted") for r in items):
        warnings.append("Large patch hunks omitted.")
    if any(r.get("symbols_limited") for r in items):
        warnings.append("Some definitions could not be listed.")
    if context:
        confirmed = sum(r["conflict"] == "confirmed text conflict" for r in items)
        uncertain = sum(r["conflict"] == "uncertain" for r in items)
        if result["ancestry_warning"]:
            warnings.append("Three-way check unavailable: " + result["ancestry_warning"] + ".")
        result.update(
            confirmed=confirmed,
            uncertain=uncertain,
            risk="Per-file text checks cannot rule out rename, mode or semantic conflicts.",
            suggestion=(
                "Review conflicting lines against their ancestor and test the resolution."
                if confirmed
                else "Check uncertain files manually and run the relevant tests."
                if uncertain or not ancestor
                else "Run integration tests to check behavior."
            ),
        )
        summary += f" {confirmed} confirmed text conflicts, {uncertain} uncertain files."
    if authorize() != p or adapter.resolve(q.base) != base or adapter.resolve(q.ref) != commit:
        raise Unavailable
    return dict(
        **result,
        items=items,
        counts=dict(counts),
        summary=summary,
        incomplete=bool(warnings),
        warning=" ".join(warnings),
    )

"""Managed local branches only. No checkout, working-tree filters or shared index writes."""

import hashlib
import json
import re
from time import time

from .policy import SECRET, permits
from .providers import Local, Unavailable, sha, valid_ref

ZERO = "0" * 40


def require(ok):
    if not ok:
        raise Unavailable


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def ref(name):
    require(valid_ref(name) and not name.startswith("refs/"))
    return "refs/heads/" + name


def current(repo, branch):
    return sha(repo.run("rev-parse", "--verify", ref(branch)).decode().strip())


def guard(repo, branch):
    # Managed stores use plain Git configuration and no linked worktrees.
    meta = repo.root / ".git"
    require(not (meta / "worktrees").exists() and not (meta / "info/grafts").exists())
    keys = repo.run("config", "--local", "--no-includes", "--name-only", "--list").splitlines()
    require(
        set(keys)
        <= {
            b"core.repositoryformatversion",
            b"core.filemode",
            b"core.bare",
            b"core.logallrefupdates",
            b"user.name",
            b"user.email",
        }
    )
    require(repo.run("symbolic-ref", "-q", "HEAD", accepted=(0, 1)).strip() != ref(branch).encode())
    require(not repo.run("symbolic-ref", "-q", ref(branch), accepted=(0, 1)))
    index = meta / "index"
    if not index.exists():
        return None
    require(index.is_file() and not index.is_symlink() and index.stat().st_size <= 2097152)
    return hashlib.sha256(index.read_bytes()).hexdigest()


def preview(repo, policy, before, after):
    # No external diff helpers. Bound both the number and size of changed files.
    names = (
        repo.run(
            "diff-tree", "--no-commit-id", "-r", "--no-renames", "--name-only", "-z", before, after
        )
        .decode()
        .strip("\0")
        .split("\0")
    )
    require(0 < len(names) <= 20)
    for name in names:
        require(permits(policy, name) and not SECRET.search(name))
        for revision in (before, after):
            if repo.run("--literal-pathspecs", "ls-tree", revision, "--", name):
                data = repo.file(revision, name).decode()
                require("\0" not in data and not SECRET.search(data))
    patch = repo.run(
        "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", before, after
    ).decode()
    require(0 < len(patch) <= 24000 and "Binary files" not in patch and not SECRET.search(patch))
    require(all(c in "\r\n\t" or c.isprintable() for c in patch))
    return patch


def commit_bytes(state, message):
    identity = f"Git Agent <agent@localhost> {state['timestamp']} +0000"
    return (
        f"tree {state['tree']}\nparent {state['head']}\nauthor {identity}\n"
        f"committer {identity}\n\n{message}\n"
    ).encode()


def inspect(repo, p, q, stage, prior=None):
    skill, branch = q.skill, q.branch
    target = repo.target
    require(
        branch in p.refs
        and re.fullmatch(r"agent/[a-zA-Z0-9_/-]+", branch)
        and branch != p.branch
        and branch in target["writable_refs"]
        and branch not in target.get("protected", [])
    )
    state = {
        "index": guard(repo, branch),
        "deployment": digest(target),
        "policy": p.revision,
        "stage": stage and str(stage["action_id"]),
    }
    source = q.source
    if skill == "git_commit_create":
        require(stage and stage["status"] == "verified")
        source = stage["request"]["source"]
    if source:
        require(source in p.refs and source != branch)
        state["source"] = source
        state["revision"] = current(repo, source)
    if skill == "git_branch_create":
        require(not repo.run("show-ref", "--verify", "--hash", ref(branch), accepted=(0, 1, 128)))
        state.update(head=ZERO, result=state["revision"])
        return state, "", repo
    head = state["head"] = current(repo, branch)
    dest = repo
    before, after = head, state.get("revision")
    if skill == "git_push":
        dest = Local(target["mirror"])
        require(dest.root != repo.root and branch in target["mirror_refs"])
        state["mirror_index"] = guard(dest, branch)
        before, after = current(dest, branch), head
        state.update(mirror_head=before, result=head, mirror=target["mirror_name"])
        require(re.fullmatch(r"[\w.-]{1,60}", state["mirror"]))
    if skill == "git_revert":
        after = sha(repo.run("rev-parse", head + "^").decode().strip())
    if skill in {"git_merge", "git_push", "git_revert"}:
        # One reviewed change only, including the history published by push.
        child, parent = (before, after) if skill == "git_revert" else (after, before)
        require(repo.run("rev-list", "--parents", "-1", child).decode().split() == [child, parent])
        if skill == "git_merge":
            state["result"] = after
        if skill == "git_push":
            require(not SECRET.search(repo.run("cat-file", "commit", child).decode()))
    if skill == "git_commit_create":
        old = stage["snapshot"]
        require(
            old["head"] == head
            and old["revision"] == after
            and old["policy"] == p.revision
            and old["deployment"] == state["deployment"]
        )
    patch = preview(repo, p, before, after)
    if skill in {"git_stage", "git_commit_create", "git_revert"}:
        state["tree"] = sha(repo.run("rev-parse", after + "^{tree}").decode().strip())
    if skill in {"git_commit_create", "git_revert"}:
        state["timestamp"] = prior["timestamp"] if prior else int(time())
        state["result"] = sha(
            repo.run(
                "hash-object", "-t", "commit", "--stdin", input_bytes=commit_bytes(state, q.message)
            )
            .decode()
            .strip()
        )
    return state, patch, dest


def publish(repo, dest, q, state):
    old = state["head"]
    if q.skill in {"git_commit_create", "git_revert"}:
        oid = repo.run(
            "hash-object",
            "-w",
            "-t",
            "commit",
            "--stdin",
            input_bytes=commit_bytes(state, q.message),
        )
        require(oid.decode().strip() == state["result"])
    if q.skill == "git_push":
        old = state["mirror_head"]
        # Transfer objects without updating any reference. Publish with CAS below.
        dest.run(
            "-c",
            "protocol.file.allow=always",
            "fetch-pack",
            "--no-progress",
            str(repo.root),
            ref(q.branch),
        )
        require(current(repo, q.branch) == state["head"])
    commands = f"update {ref(q.branch)} {state['result']} {old}\n"
    if state.get("source"):
        commands += f"verify {ref(state['source'])} {state['revision']}\n"
    dest.run("update-ref", "--no-deref", "--stdin", input_bytes=commands.encode())

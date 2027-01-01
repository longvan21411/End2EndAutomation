"""Stage a verified module as an immutable private tree. No checkout or commit."""

from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..git import actions
from ..git.managed import current, digest, guard, ref, require
from ..git.providers import sha
from . import proposals, suites

SKILL = "web_patch_stage"


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository_id: UUID
    run_id: UUID
    branch: str = Field(pattern=r"^agent/[a-zA-Z0-9_/-]+$", max_length=128)
    skill: Literal["web_patch_stage"] = SKILL


def tree(repo, head, path, content, write=False):
    """Rebuild only ancestors of one regular file, preserving sibling bytes and modes."""

    def oid(kind, data):
        require(len(data) <= 262144)
        return sha(
            repo.run(
                "hash-object", *(["-w"] if write else []), "-t", kind, "--stdin", input_bytes=data
            )
            .decode()
            .strip()
        )

    parts = path.encode().split(b"/")
    require(0 < len(parts) <= 12)
    parent = head
    ancestors = []
    for i, name in enumerate(parts):
        entries = []
        found = False
        for row in repo.run("ls-tree", "-z", parent).split(b"\0")[:-1]:
            meta, key = row.split(b"\t", 1)
            mode, kind, obj = meta.split()
            if key == name:
                require(not found)
                found = True
                require(
                    (mode, kind)
                    == ((b"100644", b"blob") if i == len(parts) - 1 else (b"040000", b"tree"))
                )
                parent = sha(obj.decode())
                slot = len(entries)
            entries.append(mode.lstrip(b"0") + b" " + key + b"\0" + bytes.fromhex(obj.decode()))
        require(found)
        ancestors.append((entries, slot))
    child = oid("blob", content)
    for entries, slot in reversed(ancestors):
        entries[slot] = entries[slot][:-20] + bytes.fromhex(child)
        child = oid("tree", b"".join(entries))
    return child


def access(db, agent, subject, q):
    policy, repo = actions.access(db, agent, subject, q.repository_id, "git_stage")
    require(
        repo.target.get("web_patch_stage") is True
        and q.branch in policy.refs
        and q.branch != policy.branch
        and q.branch in repo.target["writable_refs"]
        and q.branch not in repo.target.get("protected", [])
        and all(
            agent.can("react_express", k)
            for k in ("patch_generation", "patch_verification", "test_generation", "test_execution")
        )
    )
    return policy, repo


def inspect(db, agent, subject, owner, q, config):
    policy, repo = access(db, agent, subject, q)
    row = db.execute(
        """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND project=%s
       AND repository_id=%s AND owner_id=%s AND skill='patch_verification'
       AND status='passed' AND NOT cleanup_pending AND expires_at>clock_timestamp() FOR SHARE""",
        (q.run_id, agent.id, q.repository_id, owner),
    ).fetchone()
    require(row)
    source, report = suites.recheck(db, row, subject, agent, config)
    artifact = row["artifact"]
    patch = report["proposal"]
    require(
        all(artifact[k] == v for k, v in report.items())
        and proposals.verdict(artifact["before"], artifact["after"]) == ("passed", "verified")
        and artifact["reason"] == "verified"
    )
    content = source.replace(suites.UNSAFE, suites.SAFE).encode()
    require(sha256(content).hexdigest() == patch["edit"]["after"])
    head = current(repo, q.branch)
    require(head == row["sha"])
    state = {
        "configuration": agent.configuration_version,
        "policy": policy.revision,
        "deployment": digest(repo.target),
        "head": head,
        "index": guard(repo, q.branch),
        "tree": tree(repo, head, report["path"], content),
        "path": report["path"],
        "artifact": row["artifact_digest"],
        "proposal": patch["proposal_digest"],
        "tests": report["test_digest"],
        "runner": report["runner"],
        "valid_until": row["expires_at"].isoformat(),
    }
    evidence = {
        "diff": patch["diff"],
        "before": artifact["before"],
        "after": artifact["after"],
        "risk": patch["risk"],
    }
    return state, repo, content, evidence


def propose(db, agent, subject, owner, q, config):
    with db.transaction():
        db.execute(
            "SELECT 1 FROM ai_git_repositories WHERE repository_id=%s FOR UPDATE",
            (q.repository_id,),
        )
        _, repo = access(db, agent, subject, q)
        prior = db.execute(
            """SELECT * FROM ai_git_actions WHERE repository_id=%s AND project=%s
            AND owner_id=%s AND skill=%s AND request->>'run_id'=%s
            AND status IN ('dispatching','uncertain','verified')""",
            (q.repository_id, agent.id, owner, SKILL, str(q.run_id)),
        ).fetchone()
        if prior:
            require(
                prior["request"] == q.model_dump(mode="json")
                and prior["snapshot"]["deployment"] == digest(repo.target)
            )
            return {k: prior[k] for k in ("status", "action_id", "digest", "snapshot", "request")}
        state, _, _, evidence = inspect(db, agent, subject, owner, q, config)
        return actions.register(db, agent, owner, q, state, evidence)


def observe(db, aid, repo, state):
    try:
        name = "refs/bmf/patches/" + str(aid)
        require(
            repo.run("rev-parse", "--verify", name + "^{tree}").strip().decode() == state["tree"]
        )
        require(
            repo.run(
                "diff-tree",
                "--no-commit-id",
                "-r",
                "--name-only",
                "-z",
                state["head"],
                state["tree"],
            )
            == state["path"].encode() + b"\0"
        )
    except actions.INVALID:
        return actions.finish(db, aid, "uncertain")
    return actions.finish(db, aid, "verified")


def decide(db, agent, subject, owner, aid, decision, config, reload_agent):
    with db.transaction():
        row = db.execute(
            """SELECT a.* FROM ai_git_actions a JOIN ai_git_repositories r
        USING(repository_id,project) WHERE action_id=%s AND project=%s AND owner_id=%s
        AND skill=%s FOR UPDATE OF r,a""",
            (aid, agent.id, owner, SKILL),
        ).fetchone()
        require(row)
        q = Request.model_validate(row["request"])
        state = row["snapshot"]
        require(row["repository_id"] == q.repository_id)
        if (
            decision.digest != row["digest"]
            or actions.seal(aid, agent.id, owner, q, state) != decision.digest
        ):
            actions.event(db, aid, "mismatch")
            return {"status": "denied"}
        if decision.choice == "reconcile":
            require(row["status"] in ("dispatching", "uncertain"))
            _, repo = access(db, agent, subject, q)
            require(digest(repo.target) == state["deployment"])
            return observe(db, aid, repo, state)
        if row["status"] != "awaiting_approval":
            actions.event(db, aid, "replay")
            return {"status": "denied"}
        db.execute(
            "UPDATE ai_git_actions SET approver=%s,decided_at=clock_timestamp() WHERE action_id=%s",
            (owner, aid),
        )
        if decision.choice == "reject":
            return actions.finish(db, aid, "rejected")
        if db.execute(
            """SELECT 1 FROM ai_git_actions WHERE repository_id=%s AND
        (status IN ('dispatching','uncertain') OR
        (skill=%s AND request->>'run_id'=%s AND status='verified'))""",
            (q.repository_id, SKILL, str(q.run_id)),
        ).fetchone():
            return actions.finish(db, aid, "stale")
        actions.finish(db, aid, "dispatching")
    with db.transaction():
        db.execute(
            "SELECT 1 FROM ai_git_repositories WHERE repository_id=%s FOR UPDATE",
            (q.repository_id,),
        )
        live = db.execute(
            "SELECT status,expires_at FROM ai_git_actions WHERE action_id=%s FOR UPDATE", (aid,)
        ).fetchone()
        require(live["status"] == "dispatching")
        try:
            db.execute("SELECT 1 FROM ai_user_agents WHERE agent_id=%s FOR SHARE", (agent.id,))
            active = reload_agent()
            require(active and active.configuration_version == state["configuration"])
            fresh, repo, content, _ = inspect(db, active, subject, owner, q, config)
            require(dict(fresh, expires=state["expires"]) == state)
        except actions.INVALID:
            return actions.finish(db, aid, "stale")
        if db.execute(
            "SELECT least(%s,%s::timestamptz,%s::timestamptz)<=clock_timestamp() expired",
            (live["expires_at"], state["expires"], state["valid_until"]),
        ).fetchone()["expired"]:
            return actions.finish(db, aid, "expired")
        try:
            require(tree(repo, state["head"], state["path"], content, True) == state["tree"])
            require(guard(repo, q.branch) == state["index"])
            commands = (
                f"verify {ref(q.branch)} {state['head']}\n"
                f"create refs/bmf/patches/{aid} {state['tree']}\n"
            )
            repo.run("update-ref", "--no-deref", "--stdin", input_bytes=commands.encode())
        except actions.INVALID:
            actions.event(db, aid, "provider_error")
        return observe(db, aid, repo, state)

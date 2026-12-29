"""Single-use approvals for the managed Git provider. Payloads never enter model context."""

from typing import Literal
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .connections import assigned
from .managed import Local, Unavailable, current, digest, inspect, publish, require
from .policy import SECRET
from .write_catalog import WRITES

DATABASE = {"git_stage", "git_pr_create", "git_pr_comment"}
INVALID = (Unavailable, KeyError, TypeError, ValueError, OSError)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository_id: UUID
    skill: str
    branch: str
    source: str = ""
    message: str = Field(default="", max_length=180, pattern=r"^[a-zA-Z0-9 .,!?()_/-]*$")
    request_id: UUID | None = None

    @model_validator(mode="after")
    def valid(self):
        if (
            self.skill not in WRITES
            or SECRET.search(self.message)
            or bool(self.source)
            != (
                self.skill
                in {
                    "git_branch_create",
                    "git_merge",
                    "git_stage",
                    "git_pr_create",
                    "git_pr_comment",
                }
            )
            or bool(self.message.strip())
            != (
                self.skill in {"git_commit_create", "git_revert", "git_pr_create", "git_pr_comment"}
            )
            or bool(self.request_id) != (self.skill == "git_pr_comment")
        ):
            raise ValueError
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: str = Field(pattern="^[0-9a-f]{64}$")
    choice: Literal["approve", "reject", "reconcile"]


def access(db, agent, subject, rid, skill):
    assignment = next(assigned(db, agent.id, subject, False, rid), None)
    require(assignment)
    p, repo, skills = assignment
    require(
        isinstance(repo, Local)
        and skill in WRITES
        and agent.can("git", skill)
        and skill in skills
        and skill in p.writes
        and skill in repo.target["writes"]
        and subject in repo.target["writers"]
        and p.paths == ["*"]
        and "history" in p.options
        and (not skill.startswith("git_pr_") or "pull_requests" in p.options)
    )
    return p, repo


def prepare(db, agent, subject, owner, q, prior=None):
    p, repo = access(db, agent, subject, q.repository_id, q.skill)
    stage = db.execute(
        """SELECT a.* FROM ai_git_staging s JOIN ai_git_actions a USING(action_id)
        WHERE s.repository_id=%s AND s.owner_id=%s AND s.branch=%s""",
        (q.repository_id, owner, q.branch),
    ).fetchone()
    state, patch, dest = inspect(repo, p, q, stage, prior)
    state.update(configuration=agent.configuration_version, patch_digest=digest(patch))
    if q.skill == "git_pr_comment":
        require(
            db.execute(
                """SELECT 1 FROM ai_git_requests WHERE repository_id=%s AND request_id=%s
             AND branch=%s AND head=%s AND source=%s AND revision=%s""",
                (
                    q.repository_id,
                    q.request_id,
                    q.branch,
                    state["head"],
                    q.source,
                    state["revision"],
                ),
            ).fetchone()
        )
    return state, patch, repo, dest


def seal(aid, project, owner, q, state):
    return digest([str(aid), project, str(owner), q.model_dump(mode="json"), state])


def event(db, aid, outcome):
    db.execute("INSERT INTO ai_git_action_events(action_id,outcome) VALUES (%s,%s)", (aid, outcome))


def propose(db, agent, subject, owner, q):
    state, patch, _, _ = prepare(db, agent, subject, owner, q)
    return register(db, agent, owner, q, state, patch)


def register(db, agent, owner, q, state, patch):
    state["expires"] = db.execute("SELECT (now()+interval '5 minutes')::text deadline").fetchone()[
        "deadline"
    ]
    aid = uuid4()
    signature = seal(aid, agent.id, owner, q, state)
    with db.transaction():
        row = db.execute(
            """INSERT INTO ai_git_actions
              (action_id,project,repository_id,owner_id,skill,request,snapshot,digest,expires_at)
              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING action_id,expires_at,status,digest""",
            (
                aid,
                agent.id,
                q.repository_id,
                owner,
                q.skill,
                Jsonb(q.model_dump(mode="json")),
                Jsonb(state),
                signature,
                state["expires"],
            ),
        ).fetchone()
        event(db, aid, "proposed")
    return dict(row, request=q.model_dump(mode="json"), snapshot=state, patch=patch)


def store(db, owner, aid, q, state):
    if q.skill == "git_stage":
        db.execute(
            """INSERT INTO ai_git_staging VALUES (%s,%s,%s,%s)
           ON CONFLICT(repository_id,owner_id,branch) DO UPDATE SET action_id=excluded.action_id""",
            (q.repository_id, owner, q.branch, aid),
        )
    elif q.skill == "git_pr_create":
        db.execute(
            "INSERT INTO ai_git_requests VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (aid, q.repository_id, q.branch, state["head"], q.source, state["revision"], q.message),
        )
    else:
        db.execute("INSERT INTO ai_git_comments VALUES (%s,%s,%s)", (aid, q.request_id, q.message))


def observed(db, aid, q, state, dest):
    if q.skill == "git_stage":
        return db.execute("SELECT 1 FROM ai_git_staging WHERE action_id=%s", (aid,)).fetchone()
    if q.skill == "git_pr_create":
        return db.execute("SELECT 1 FROM ai_git_requests WHERE request_id=%s", (aid,)).fetchone()
    if q.skill == "git_pr_comment":
        return db.execute("SELECT 1 FROM ai_git_comments WHERE action_id=%s", (aid,)).fetchone()
    return current(dest, q.branch) == state["result"]


def finish(db, aid, status):
    db.execute("UPDATE ai_git_actions SET status=%s WHERE action_id=%s", (status, aid))
    event(db, aid, status)
    return {"status": status, "action_id": aid}


def decide(db, agent, subject, owner, aid, decision, reload_agent):
    # Commit intent before any external effects. Serialise claims per repository.
    with db.transaction():
        row = db.execute(
            """SELECT a.* FROM ai_git_actions a
           JOIN ai_git_repositories r USING(repository_id,project)
           WHERE action_id=%s AND owner_id=%s AND project=%s FOR UPDATE OF r,a""",
            (aid, owner, agent.id),
        ).fetchone()
        require(row)
        q = Proposal.model_validate(row["request"])
        state = row["snapshot"]
        if (
            row["digest"] != decision.digest
            or seal(aid, agent.id, owner, q, state) != decision.digest
        ):
            event(db, aid, "mismatch")
            return {"status": "denied"}
        if decision.choice == "reconcile":
            require(row["status"] in {"dispatching", "uncertain"})
            _, repo = access(db, agent, subject, q.repository_id, q.skill)
            require(state["deployment"] == digest(repo.target))
            dest = Local(repo.target["mirror"]) if q.skill == "git_push" else repo
            return finish(db, aid, "verified" if observed(db, aid, q, state, dest) else "uncertain")
        if row["status"] != "awaiting_approval":
            event(db, aid, "replay")
            return {"status": "denied"}
        if db.execute(
            """SELECT 1 FROM ai_git_actions WHERE repository_id=%s
             AND status IN ('dispatching','uncertain')""",
            (q.repository_id,),
        ).fetchone():
            event(db, aid, "blocked")
            return {"status": "blocked"}
        db.execute(
            "UPDATE ai_git_actions SET approver=%s,decided_at=clock_timestamp() WHERE action_id=%s",
            (owner, aid),
        )
        if decision.choice == "reject":
            return finish(db, aid, "rejected")
        finish(db, aid, "dispatching")
    with db.transaction():
        db.execute(
            "SELECT 1 FROM ai_git_repositories WHERE repository_id=%s FOR UPDATE",
            (q.repository_id,),
        )
        live = db.execute(
            "SELECT status FROM ai_git_actions WHERE action_id=%s FOR UPDATE", (aid,)
        ).fetchone()
        require(live["status"] == "dispatching")
        try:
            db.execute("SELECT 1 FROM ai_user_agents WHERE agent_id=%s FOR SHARE", (agent.id,))
            active = reload_agent()
            require(active and active.configuration_version == state["configuration"])
            fresh, _, repo, dest = prepare(db, active, subject, owner, q, state)
            require(dict(fresh, expires=state["expires"]) == state)
        except INVALID:
            return finish(db, aid, "stale")
        if db.execute(
            """SELECT 1 FROM ai_git_actions WHERE action_id=%s
               AND least(expires_at,%s::timestamptz)<=clock_timestamp()""",
            (aid, state["expires"]),
        ).fetchone():
            return finish(db, aid, "expired")
        try:
            if q.skill in DATABASE:
                store(db, owner, aid, q, state)
            else:
                publish(repo, dest, q, state)
        except INVALID:
            event(db, aid, "provider_error")
        try:
            if observed(db, aid, q, state, dest):
                return finish(db, aid, "verified")
        except INVALID:
            pass
        return finish(db, aid, "uncertain")


def history(db, agent, subject, owner, rid):
    rows = db.execute(
        """SELECT action_id,skill,request,snapshot,digest,created_at,
        CASE WHEN status='awaiting_approval' AND expires_at<=now() THEN 'expired'
        ELSE status END AS status
        FROM ai_git_actions WHERE repository_id=%s AND project=%s AND owner_id=%s
        ORDER BY status IN ('dispatching','uncertain') DESC, created_at DESC LIMIT 25""",
        (rid, agent.id, owner),
    ).fetchall()
    items = []
    for row in rows:
        try:
            p, repo = access(db, agent, subject, rid, row["skill"])
            q = Proposal.model_validate(row["request"])
            require(q.branch in p.refs and (not q.source or q.source in p.refs))
            require(row["snapshot"]["deployment"] == digest(repo.target))
            row.pop("snapshot")
            items.append(row)
        except INVALID:
            continue
    reviews = []
    for skill in ("git_pr_comment", "git_pr_create"):
        try:
            policy, _ = access(db, agent, subject, rid, skill)
        except INVALID:
            continue
        reviews = db.execute(
            """SELECT request_id,branch,head,source,revision,title,
            ARRAY(SELECT body FROM ai_git_comments c JOIN ai_git_actions a USING(action_id)
                  WHERE c.request_id=r.request_id AND a.status='verified'
                  ORDER BY decided_at DESC LIMIT 20) AS comments
            FROM ai_git_requests r JOIN ai_git_actions a ON a.action_id=r.request_id
            WHERE r.repository_id=%s AND a.status='verified'
              AND branch=ANY(%s) AND source=ANY(%s)
            ORDER BY decided_at DESC LIMIT 20""",
            (rid, policy.refs, policy.refs),
        ).fetchall()
        break
    return {"items": items, "reviews": reviews}

"""Durable dispatch for bounded, unmetered project reads."""

from time import sleep
from uuid import UUID

from flask import current_app, g
from psycopg import OperationalError

from ..agents import (
    project_git,
    project_requirements,
    project_tests,
    requirement_cases,
    requirement_specifications,
)
from ..agents import (
    project_plan as plans,
)
from ..agents import (
    project_policy as policy,
)
from ..git.providers import Unavailable
from ..storage import chat, documents, meter, requirement_records
from ..storage import project_plans as store
from ..storage.database import connect
from . import graph


def workspace(db, owner, project, q, revision=None):
    from .. import routes

    agent = routes.session_agent(db, owner, UUID(q.session_id))
    if agent.id != project or agent.configuration_version != q.configuration_version:
        raise policy.Denied
    rev, actions = policy.head(db, agent)
    if revision is not None and rev != revision:
        raise chat.Conflict
    ctx = routes.project_knowledge.Workspace(
        db,
        agent,
        owner,
        routes.repository_access(),
        routes.rag_options(),
        rev,
        actions,
        False,
        False,
        set(),
        None,
    )
    ctx.require("plan.preview")
    return ctx


def access(ctx, q, role):
    from .. import routes

    args = (ctx.db, ctx.owner, ctx.agent.id, q.profile_revision)
    if role == "tests":
        ctx.require("tests.read")
        routes.requirement_access(*args, extract=True, skills=requirement_cases.ACCESS)
        return routes.trace_resolver(*args[:3])
    ctx.require("requirements.read")
    return routes.requirement_access(*args, extract=True, skills=requirement_specifications.ACCESS)[
        1
    ]


def preflight(ctx, q):
    access(ctx, q, "requirements")
    baseline = requirement_records.read(ctx.db, (ctx.owner, ctx.agent.id), "baselines", q.baseline)
    if baseline["profile_revision"] != q.profile_revision:
        raise chat.Conflict
    if q.coverage:
        access(ctx, q, "tests")
    if q.source:
        ctx.require("repository.read")
        return project_git.authorized(ctx, g.ai_subject, q.source)[0].revision


def native(ctx, q, role):
    subject = g.ai_subject
    target = q.tasks()[role]

    def authorize():
        return access(ctx, q, role)

    if role == "requirements":
        result = project_requirements.read(ctx, subject, target, authorize)
        return {
            "decision": result["decision"],
            "evidence": result["evidence"],
            "gaps": result["gaps"],
        }
    if role == "git":
        result = project_git.read(ctx, target, subject, current_app.config)
        return {"evidence": result["evidence"], "gaps": result["gaps"]}
    return project_tests.read(ctx, target, subject, current_app.config, authorize)


def checked(ctx, q, role, connection):
    from .. import routes

    try:
        ctx.require("plan.execute")
        if role == "git":
            if project_git.authorized(ctx, g.ai_subject, q.source)[0].revision != connection:
                raise chat.Conflict
        result = native(ctx, q, role)
        if role == "git" and any(
            pin["connection_revision"] != connection for pin in result["evidence"]
        ):
            raise chat.Conflict
        return "complete", result
    except (
        routes.AgentDenied,
        routes.requirement_profile.Denied,
        policy.Denied,
        documents.MissingDocument,
        chat.MissingSession,
    ):
        return "denied", None
    except (chat.Conflict, routes.requirement_profile.Refresh):
        return "stale", None
    except (Unavailable, OperationalError, TimeoutError):
        return "unavailable", None


def dispatch(p, q, subject, request_id, app):
    pid = p["id"]
    owner = p["owner_id"]

    def worker(role):
        with app.app_context(), connect(app.config["AI_DATABASE"]) as db:
            g.ai_subject = subject
            g.request_id = request_id
            while attempt := store.claim(db, pid, role, request_id):
                try:
                    ctx = workspace(db, owner, p["project"], q, p["revision"])
                    if not store.active(db, pid, role, attempt):
                        return
                    with meter.collect(db, owner, request_id, "expert"):
                        status, result = checked(ctx, q, role, p["spec"]["connection"])
                except (policy.Denied, chat.Conflict, chat.MissingSession):
                    status, result = "denied", None
                except Exception as exc:
                    app.logger.warning("Project read failed (%s)", type(exc).__name__)
                    status, result = "failed", None
                retry = status == "unavailable" and attempt == 1
                if (
                    not store.finish(
                        db,
                        pid,
                        role,
                        attempt,
                        "queued" if retry else status,
                        policy.digest(result) if result else None,
                    )
                    or not retry
                ):
                    return
                sleep(0.05)

    graph.run_project_reads(list(q.tasks()), worker)


def handle(db, owner, project, operation, payload, key):
    preview = isinstance(payload, plans.Preview)
    if preview:
        ctx = workspace(db, owner, project, payload)
        connection = preflight(ctx, payload)
        pid = store.preview(
            db,
            owner,
            project,
            ctx.revision,
            plans.specification(payload, connection),
            policy.digest(key),
        )
    else:
        pid = UUID(operation.split("/")[1])
    with db.transaction():
        p = store.load(db, pid, owner, project)
        q = plans.Preview.model_validate(p["spec"]["request"])
        if (
            q.configuration_version != payload.configuration_version
            or plans.specification(q, p["spec"]["connection"]) != p["spec"]
        ):
            raise chat.Conflict
        ctx = workspace(db, owner, project, q, p["revision"])
        if isinstance(payload, plans.Execute):
            ctx.require("plan.execute")
            store.start(db, p, policy.digest(key), payload.digest)
        elif isinstance(payload, plans.Cancel):
            ctx.require("plan.cancel")
            store.cancel(db, p, policy.digest(key))
    if isinstance(payload, plans.Execute):
        dispatch(p, q, g.ai_subject, g.request_id, current_app._get_current_object())
    with db.transaction():
        p = store.load(db, pid, owner, project)
        if p["elapsed"] or not p["live"]:
            store.fence(db, pid, "timed_out")
        tasks = store.tasks(db, pid)
    items = []
    gaps = []
    evidence = []
    for role in q.tasks():
        t = tasks[role]
        status = t["status"]
        item = {"role": role, "receipt": str(t["receipt"]), "attempt": t["attempt"]}
        if status == "complete":
            status, result = checked(ctx, q, role, p["spec"]["connection"])
            if result and policy.digest(result) != t["result_digest"]:
                status, result = "stale", None
            if result:
                item["finding"] = result
                evidence.extend(result["evidence"])
                gaps.extend(result["gaps"])
        if status not in ("complete", "queued", "running"):
            gaps.append(f"{role}: {status}")
        items.append({**item, "status": status})
    workspace(db, owner, project, q, p["revision"])
    return {
        "plan_id": pid.hex,
        "digest": p["digest"],
        "expires": p["expires"].isoformat(),
        "deadline": p["deadline"].isoformat() if p["deadline"] else None,
        "confirmed": bool(p["execute_key"]),
        "cancelled": bool(p["cancel_key"]),
        "limits": {
            k: v for k, v in p["spec"].items() if k not in ("roles", "request", "connection")
        },
        "items": items,
        "gaps": gaps,
        "evidence": evidence,
    }

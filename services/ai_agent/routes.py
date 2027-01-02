import base64
import hmac
import json
import re
from datetime import UTC, datetime, timedelta
from functools import partial, wraps
from time import monotonic
from uuid import UUID

import psycopg
from flask import Blueprint, current_app, g, request
from itsdangerous import BadSignature, TimestampSigner
from pydantic import ValidationError
from werkzeug.exceptions import RequestEntityTooLarge

from observability import ai

from . import monitoring
from .agents import (
    change_review,
    project_builds,
    project_code,
    project_evaluation,
    project_experience,
    project_git,
    project_impact,
    project_incidents,
    project_interfaces,
    project_lessons,
    project_plan,
    project_policy,
    project_report,
    project_requirements,
    project_tests,
    project_trace,
    project_workspace,
    registry,
    requirement_cases,
    requirement_changes,
    requirement_clarifications,
    requirement_classification,
    requirement_compliance,
    requirement_conflicts,
    requirement_extraction,
    requirement_handoffs,
    requirement_profile,
    requirement_quality,
    requirement_report,
    requirement_specifications,
    requirement_stories,
    requirement_traceability,
    requirement_workspace,
    ui_monitor,
    ui_profile,
    ui_system,
    web_dashboard,
    web_evaluation,
    web_memory,
    web_monitor,
    web_profile,
)
from .agents.system import planner, react_express
from .config import BMFSettings, load_config
from .core.llm import build_client, infer
from .git import actions, browse, connections, evaluation, indexing, lessons, synchronization
from .git import monitor as git_metrics
from .limits import RateLimit
from .rag import decision, design, ingest, official, project_knowledge, requirements, retrieve
from .runner import (
    accessibility,
    browser,
    inspection,
    media,
    proposals_ui,
    staging,
    suites,
    ui_memory,
    ui_workspace,
    visual,
)
from .schemas import (
    ChatRequest,
    DecisionRequest,
    InferenceRequest,
    MemoryEntry,
    MemorySettings,
    SearchRequest,
    SessionRequest,
)
from .storage import (
    agent_versions,
    chat,
    confluence,
    documents,
    explorer,
    git_sources,
    kb_connectors,
    kb_coverage,
    kb_jobs,
    kb_policy,
    kb_sync,
    kb_website,
    management,
    memory,
    meter,
    requirement_classifications,
    requirement_drafts,
    requirement_records,
    requirement_sources,
    research,
    research_sync,
    research_urls,
    sharepoint,
    token_report,
    traces,
    website_crawl,
)
from .storage import (
    requirement_quality as requirement_quality_store,
)
from .storage.database import connect
from .workflows import graph, review, store

ai_agent_bp = Blueprint("ai_agent", __name__, url_prefix="/api/ai-agent")


@ai_agent_bp.record_once
def configure(state):
    for key, value in load_config().items():
        state.app.config.setdefault(key, value)
    state.app.extensions["ai_limit"] = RateLimit(state.app.config["AI_REQUESTS_PER_MINUTE"])


def error(status, code, message, retryable=False):
    g.ai_error_code = code
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": g.request_id,
            "retryable": retryable,
        }
    }, status


WEB_SESSION_SECONDS = 8 * 60 * 60


def web_signer(subject, token):
    return TimestampSigner(token, salt=f"ai-web-session-v1:{subject}")


@ai_agent_bp.route("/web-session", methods=["POST", "DELETE"])
def web_session():
    if not g.web_tab or not g.get("ai_subject"):
        return error(403, "forbidden", "An individual connection is required.")
    response = current_app.response_class(status=204)
    options = {
        "path": "/api/ai-agent",
        "httponly": True,
        "samesite": "Strict",
        "secure": request.is_secure,
    }
    name = "ai_session_" + g.web_tab
    if request.method == "DELETE":
        response.delete_cookie(name, **options)
    else:
        # Only an individual bearer token can start a session or reset its lifetime.
        if not request.authorization:
            return error(403, "forbidden", "Connect with your individual token.")
        signer = web_signer(g.ai_subject, request.authorization.token)
        response.set_cookie(name, signer.sign(g.web_tab).decode(), **options)
    return response


def configured_users(shared):
    users = json.loads(current_app.config["AI_AGENT_USER_TOKENS"])
    if (
        not isinstance(users, dict)
        or any(
            not name.strip()
            or "\x00" in name
            or not isinstance(token, str)
            or not token.strip()
            or token == shared
            for name, token in users.items()
        )
        or len(set(users.values())) != len(users)
    ):
        raise ValueError
    return users


@ai_agent_bp.before_request
def authenticate():
    shared = current_app.config["AI_AGENT_TOKEN"] or ""
    try:
        users = configured_users(shared)
    except (ValueError, TypeError):
        return error(503, "auth_unconfigured", "Check AI user credentials.")
    if not shared.strip() and not users:
        return error(503, "auth_unconfigured", "AI service access is not configured.")
    # Require a custom header on every cookie-authenticated request, including reads.
    tab = request.headers.get("X-AI-Tab", "")
    g.web_tab = tab if re.fullmatch(r"[a-f0-9]{32}", tab) else None
    auth = request.authorization
    if auth and auth.type == "bearer" and auth.token:
        supplied = auth.token.encode()
        for subject, token in users.items():
            if hmac.compare_digest(supplied, token.encode()):
                g.ai_subject = subject
                return
        if shared.strip() and hmac.compare_digest(supplied, shared.encode()):
            return
    elif "Authorization" not in request.headers and g.web_tab:
        cookie = request.cookies.get("ai_session_" + g.web_tab)
        if cookie:
            for subject, token in users.items():
                try:
                    value = web_signer(subject, token).unsign(cookie, max_age=WEB_SESSION_SECONDS)
                except BadSignature:
                    continue
                if value == g.web_tab.encode():
                    g.ai_subject = subject
                    return
    body, status = error(401, "unauthorized", "A valid bearer token is required.")
    return body, status, {"WWW-Authenticate": "Bearer"}


@ai_agent_bp.before_request
def limits():
    if g.get("ai_subject") and request.endpoint not in {
        "ai_agent.request_traces",
        "ai_agent.system_logs",
        "ai_agent.explore",
        "ai_agent.token_dashboard",
        "ai_agent.token_detail",
    }:
        g.ai_access_log = traces.record
    if request.endpoint not in {"ai_agent.upload_document", "ai_agent.upload_requirement_source"}:
        request.max_content_length = 128 * 1024
    if request.method in {"POST", "DELETE", "PUT", "PATCH"} or request.endpoint in {
        "ai_agent.mcp_listing",
        "ai_agent.monitor",
    }:
        wait = current_app.extensions["ai_limit"].check(g.get("ai_subject"))
        if wait:
            body, status = error(429, "rate_limit", "Too many requests. Retry later.", True)
            return body, status, {"Retry-After": str(wait)}


@ai_agent_bp.teardown_request
def close_database(exc):
    db = g.pop("trace_db", None)
    if db is not None:
        db.close()


@ai_agent_bp.errorhandler(RequestEntityTooLarge)
def too_large(exc):
    return error(413, "too_large", "Request body exceeds the size limit.")


@ai_agent_bp.after_request
def private_response(response):
    response.headers["Cache-Control"] = "no-store"
    return response


def settings():
    try:
        return BMFSettings.model_validate(current_app.config["BMF_OPTIONS"])
    except ValidationError:
        return None


@ai_agent_bp.get("/status")
def status():
    configured = settings() is not None
    return {
        "status": "configured" if configured else "degraded",
        "components": {
            "bmf": "unchecked" if configured else "unconfigured",
            "postgresql": "unchecked"
            if current_app.config["AI_DATABASE"]["password"]
            else "unconfigured",
            "chroma": "unchecked",
            "mcp": "unchecked",
        },
    }


@ai_agent_bp.get("/monitor")
def monitor():
    if not g.get("ai_subject"):
        return error(403, "user_required", "An individual credential is required.")
    if request.args:
        return error(400, "invalid_request", "Unexpected query parameters.")
    # Don't retry a failed database connection in the access log hook.
    g.trace_db = None

    def postgres():
        options = current_app.config["AI_DATABASE"]
        if not options.get("password"):
            return "unconfigured"
        g.trace_db = connect(options)
        row = g.trace_db.execute("SELECT 1 AS ok").fetchone()
        return "healthy" if row["ok"] == 1 else "failed"

    result = monitoring.snapshot(postgres, current_app.config["AI_RAG"], settings() is not None)
    if result["checks"]["postgresql"]["state"] == "healthy":
        try:
            result["agents"] = {
                "registered": len(registry.SYSTEM),
                "available": len(assistants(g.trace_db)),
            }
        except (AgentConfigError, psycopg.Error):
            result["agents"] = None
    return result


@ai_agent_bp.get("/mcp/servers")
@ai_agent_bp.get("/mcp/tools")
def mcp_listing():
    from .mcp.client import CONTRACTS, connect
    from .tools.registry import definitions, permissions

    if not g.get("ai_subject"):
        return error(403, "user_required", "An individual credential is required.")
    if request.args:
        return error(400, "invalid_request", "Unexpected query parameters.")
    allowed = (
        permissions(current_app.config["AI_AGENT_TOOL_PERMISSIONS"], g.ai_subject)
        & CONTRACTS.keys()
    )
    if not allowed:
        return {"items": []}
    with connect(allowed, current_app.config["AI_CATALOG_ORIGIN"]) as catalog:
        if request.path.endswith("/servers"):
            available = bool(catalog and catalog.names)
            return {"items": [{"name": "catalog", "available": available}]}
        return {"items": [spec["function"] for spec in definitions(allowed, catalog)]}


@ai_agent_bp.post("/infer")
def inference():
    if not request.is_json:
        return error(415, "unsupported_media_type", "Send application/json.")
    try:
        payload = InferenceRequest.model_validate(request.get_json(silent=True))
    except ValidationError:
        return error(400, "invalid_request", "Provide only a prompt of 1 to 8000 characters.")

    return invoke(payload.prompt)


def invoke(
    prompt,
    history=(),
    *,
    allowed=None,
    grounded=False,
    instructions="",
    timeout_cap=120,
    scheduled=False,
):
    config = settings()
    if config is None:
        # A persistent chat can resume after an operator restores the provider settings.
        return error(503, "bmf_unconfigured", "Check the BMF configuration.", allowed is not None)

    config = config.model_copy(update={"timeout_seconds": min(config.timeout_seconds, timeout_cap)})
    if scheduled:
        config = config.model_copy(
            update={"max_tokens": min(1024, config.max_tokens or 1024), "max_retries": 0}
        )
    import openai

    factory = current_app.config.get("BMF_CLIENT_FACTORY", build_client)
    try:
        result = infer(
            prompt,
            config,
            factory,
            history,
            allowed=allowed,
            grounded=grounded,
            instructions=instructions,
            origin=current_app.config["AI_CATALOG_ORIGIN"],
        ).model_dump()
        if result["usage"]:
            for direction in ("input", "output"):
                ai.TOKENS.labels(direction).inc(result["usage"][direction + "_tokens"])
        return result
    except (openai.APITimeoutError, TimeoutError):
        return error(504, "bmf_timeout", "BMF timed out.", True)
    except openai.RateLimitError:
        return error(429, "rate_limited", "BMF rate limit reached.", True)
    except (openai.APIConnectionError, openai.InternalServerError):
        return error(503, "bmf_unavailable", "BMF is unavailable.", True)
    except (openai.AuthenticationError, openai.PermissionDeniedError):
        return error(503, "bmf_access_denied", "Check BMF service access.")
    except (openai.APIError, ValueError):
        return error(502, "bmf_response", "BMF returned an unusable response.")
    except Exception as exc:
        current_app.logger.error("AI inference failed (%s)", type(exc).__name__)
        return error(500, "internal_error", "Inference failed.")


def owned(view=None, *, schema=None):
    if view is None:
        return partial(owned, schema=schema)

    @wraps(view)
    def wrapped(**kwargs):
        if not g.get("ai_subject"):
            return error(403, "user_required", "An individual credential is required.")
        if view.__name__.startswith("website_") and current_app.config.get("AI_KB_WEBSITE") != "1":
            return error(404, "not_found", "Website discovery unavailable.")
        try:
            if schema:
                if not request.is_json:
                    return error(415, "unsupported_media_type", "Send application/json.")
                kwargs["payload"] = schema.model_validate(request.get_json(silent=True))
            if request.method == "GET":
                kwargs.update(page())
            elif request.args:
                raise ValueError
        except ValueError:
            return error(400, "invalid_request", "Check the request fields and pagination.")
        try:
            # Keep this request's connection through the access-log hook.
            g.trace_db = None
            db = g.trace_db = connect(current_app.config["AI_DATABASE"])
            owner = g.trace_owner = chat.principal(db, g.ai_subject)
            g.kb_config = kb_policy.effective(db, current_app.config)
            db.execute(
                "SELECT set_config('ai.kb_generation',%s,false)",
                (str(g.kb_config.get("KB_GENERATION", 0)),),
            )
            roots = [r.strip() for r in kb_roots().split(",")]
            approved = ",".join(r for r in roots if research_urls.valid(r) and r.endswith("/"))
            db.execute("SELECT set_config('ai.url_roots',%s,false)", (approved,))
            g.kb_grants = kb_connectors.request_grants(db, current_app.config, g.ai_subject)
            with meter.collect(db, owner, g.request_id, request.endpoint.split(".")[-1]):
                result = view(db, owner, **kwargs)
                if not view.__name__.startswith("policy_"):
                    kb_policy.current(db, g.kb_config)
                return result
        except requirement_profile.Refresh:
            return error(
                409, "profile_changed", "Reload the requirement profile or start a new chat."
            )
        except (AgentDenied, requirement_profile.Denied, project_policy.Denied):
            return error(
                403,
                "agent_denied",
                "Agent, source or action unavailable. Start a new chat with an available agent.",
            )
        except AgentConfigError:
            return error(503, "agent_configuration", "Check AI_USER_AGENTS configuration.")
        except store.Missing:
            return error(404, "not_found", "Workflow not found.")
        except memory.Ineligible:
            return error(
                400,
                "ineligible_memory",
                "Enable memory and select a completed user message up to 500 characters.",
            )
        except sharepoint.Denied:
            return error(403, "agent_denied", "SharePoint file unavailable for this account.")
        except sharepoint.Unavailable:
            return error(
                502, "sharepoint_unavailable", "Could not read the SharePoint file (2 MiB maximum)."
            )
        except confluence.Denied:
            return error(403, "agent_denied", "Confluence page unavailable for this account.")
        except confluence.Unavailable:
            return error(502, "confluence_unavailable", "Could not read the Confluence page.")
        except research_urls.Denied:
            return error(403, "agent_denied", "Use a URL under an approved HTTPS directory.")
        except research_urls.FetchError as exc:
            return error(502, exc.reason, exc.message)
        except website_crawl.Missing:
            return error(404, "not_found", "URL source unavailable.")
        except website_crawl.Duplicate:
            return error(
                409,
                "duplicate_content",
                "Duplicate content at a different source. No revision published.",
            )
        except research.Missing:
            return error(404, "not_found", "Collection unavailable.")
        except documents.MissingDocument:
            return error(404, "not_found", "Document not found.")
        except ingest.InvalidDocument as exc:
            return error(400, "invalid_document", exc.message)
        except ingest.ModelUnavailable:
            return error(
                503,
                "minilm_unavailable",
                "MiniLM embedding model unavailable. Check System status.",
                True,
            )
        except ingest.Unavailable:
            return error(503, "rag_unavailable", "Document storage or indexing unavailable.", True)
        except chat.MissingSession:
            return error(404, "not_found", "Session not found.")
        except (chat.Conflict, psycopg.errors.UniqueViolation):
            return error(409, "conflict", "Resource busy or idempotency key conflict.")
        except psycopg.Error as exc:
            current_app.logger.error("Chat storage failed (%s)", type(exc).__name__)
            return error(503, "storage_unavailable", "Chat storage is unavailable.", True)

    return wrapped


def page():
    args = request.args
    if request.endpoint == "ai_agent.expert":
        if any(len(args.getlist(k)) != 1 for k in args):
            raise ValueError
        return {}
    allowed = {"limit", "cursor"}
    if request.endpoint == "ai_agent.request_traces":
        allowed = {"selected"}
    if request.endpoint == "ai_agent.list_workflows":
        allowed.add("status")
    if set(args) - allowed or any(len(args.getlist(k)) != 1 for k in args):
        raise ValueError
    raw = args.get("limit", "20")
    if not raw.isdecimal() or not 1 <= int(raw) <= 100:
        raise ValueError
    cursor = None
    if "cursor" in args:
        cursor = UUID(bytes=base64.b64decode(args["cursor"], altchars=b"-_", validate=True))
    return {"limit": int(raw), "cursor": cursor}


def serialize(row):
    for name in ("created_at", "updated_at"):
        if name in row:
            row[name] = row[name].isoformat()
    return row


def collection(rows, limit, field):
    cursor = None
    if len(rows) > limit:
        cursor = base64.urlsafe_b64encode(rows[limit - 1][field].bytes).decode()
    return {"items": [serialize(row) for row in rows[:limit]], "next_cursor": cursor}


class AgentDenied(Exception):
    pass


class AgentConfigError(Exception):
    pass


def agent_directory(db):
    try:
        return management.directory(db, current_app.config.get("AI_USER_AGENTS"))
    except ValueError as exc:
        raise AgentConfigError from exc


def assistants(db):
    return management.available(agent_directory(db), g.ai_subject)


def agent_admin():
    return g.ai_subject in {
        s.strip() for s in current_app.config["AI_AGENT_ADMINS"].split(",") if s.strip()
    }


@ai_agent_bp.route(
    "/agents/<identifier>/expert/<path:operation>", methods=["GET", "POST", "PUT", "DELETE"]
)
@owned
def expert(db, owner, identifier, operation):
    from .tools.registry import permissions

    if identifier == "general":
        raise AgentDenied
    schema = (
        {
            ("GET", "policy"): project_policy.Query,
            ("GET", "overview"): project_workspace.Overview,
            ("POST", "evaluations/feedback"): project_evaluation.Feedback,
            ("POST", "reports/query"): project_report.Query,
            ("POST", "reports/export"): project_report.Export,
            ("GET", "requirements/options"): project_requirements.Options,
            ("POST", "requirements/evidence"): project_requirements.Evidence,
            ("POST", "code/explain"): project_code.Explain,
            ("POST", "experience/trace"): project_experience.Trace,
            ("POST", "trace/export"): project_trace.Query,
            ("POST", "trace/decisions"): project_trace.Decision,
            ("POST", "trace/preview"): project_trace.Pair,
            ("POST", "trace/query"): project_trace.Query,
            ("POST", "impact/compare"): project_impact.Compare,
            ("POST", "incidents/analyze"): project_incidents.Analyze,
            ("POST", "tests/coverage"): project_tests.Coverage,
            ("POST", "builds/inspect"): project_builds.Inspect,
            ("POST", "interfaces/compare"): project_interfaces.Compare,
            ("POST", "repository/evidence"): project_git.Evidence,
            ("PUT", "policy"): project_policy.Policy,
        }.get((request.method, operation))
        or (
            project_evaluation.Read
            if request.method == "GET" and re.fullmatch(r"evaluations/[a-f0-9]{32}", operation)
            else None
        )
        or project_plan.schema(request.method, operation)
        or project_lessons.schema(request.method, operation)
        or project_knowledge.schema(request.method, operation)
    )
    if not schema:
        return error(404, "not_found", "Operation unavailable.")
    key = request.headers.get("Idempotency-Key")
    if request.method != "GET":
        if not request.is_json:
            return error(415, "unsupported_media_type", "Send application/json.")
        request.max_content_length = 65536
    try:
        payload = schema.model_validate(
            request.args.to_dict() if request.method == "GET" else request.get_json(silent=True)
        )
        mutation = isinstance(
            payload, (project_policy.Change, project_lessons.Proposal, project_lessons.Decision)
        )
        if isinstance(payload, (project_plan.Preview, project_plan.Execute, project_plan.Cancel)):
            mutation = True
        if mutation and (not key or invalid_key(key)):
            raise ValueError
    except ValueError:
        return error(400, "invalid_request", "Check project request and operation key.")
    if isinstance(payload, (project_plan.Preview, project_plan.Progress)):
        from .workflows import project_tasks

        result = project_tasks.handle(db, owner, identifier, operation, payload, key)
        gaps = result.pop("gaps")
        evidence = result.pop("evidence")
        state = (
            "cancelled"
            if result["cancelled"]
            else ("partial" if evidence else "insufficient")
            if gaps
            else "complete"
        )
        return {
            "schema_version": 1,
            "request_id": g.request_id,
            "as_of": datetime.now(UTC).isoformat(),
            "state": state,
            "result": result,
            "evidence": evidence,
            "gaps": gaps,
        }, 201 if isinstance(payload, project_plan.Preview) else 200
    with db.transaction():
        if mutation:
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("profile:" + identifier,)
            )
            db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("expert:" + identifier,))
        agent = assistants(db).get(identifier)
        if not agent:
            raise AgentDenied
        if agent.configuration_version != payload.configuration_version:
            raise chat.Conflict
        reviewers = {
            s.strip() for s in current_app.config["AI_AGENT_APPROVERS"].split(",") if s.strip()
        }
        skills = management.effective_skills(
            agent,
            repository_access(),
            permissions(current_app.config["AI_AGENT_TOOL_PERMISSIONS"], g.ai_subject),
        )
        if operation == "policy":
            result = project_policy.policy(
                db, agent, owner, payload, key, agent_admin(), approver(), reviewers, skills
            )
        else:
            revision, actions = project_policy.head(db, agent)
            ctx = project_knowledge.Workspace(
                db,
                agent,
                owner,
                repository_access(),
                rag_options(),
                revision,
                actions,
                agent_admin(),
                approver(),
                reviewers,
                key,
            )
            if isinstance(
                payload,
                (
                    project_requirements.Options,
                    project_requirements.Evidence,
                    project_workspace.Overview,
                ),
            ):

                def authorize():
                    return requirement_access(
                        db,
                        owner,
                        identifier,
                        getattr(payload, "profile_revision", None),
                        extract=True,
                        skills=requirement_specifications.ACCESS,
                    )[1]

                if isinstance(payload, project_workspace.Overview):
                    result = project_workspace.read(
                        ctx, payload, g.ai_subject, authorize, (AgentDenied,)
                    )
                else:
                    result = project_requirements.read(ctx, g.ai_subject, payload, authorize)
            elif isinstance(payload, project_evaluation.Read):
                result = project_evaluation.read(ctx, operation.split("/")[1], current_app.config)
            elif isinstance(payload, project_evaluation.Feedback):
                result = project_evaluation.feedback(ctx, payload)
            elif isinstance(payload, project_report.Query):

                def report_access():
                    ctx.require("requirements.read")
                    return requirement_access(
                        db,
                        owner,
                        identifier,
                        payload.profile_revision,
                        extract=True,
                        skills=requirement_report.ACCESS,
                    )

                result = project_report.report(ctx, payload, report_access)
            elif isinstance(payload, project_interfaces.Compare):
                result = project_interfaces.read(ctx, payload, g.ai_subject, current_app.config)
            elif isinstance(payload, project_experience.Trace):
                result = project_experience.read(ctx, payload, g.ai_subject, current_app.config)
            elif isinstance(
                payload, (project_trace.Query, project_trace.Decision, project_trace.Pair)
            ):

                def trace_access():
                    if isinstance(payload, project_trace.Query):
                        requirement_access(
                            db,
                            owner,
                            identifier,
                            payload.profile_revision,
                            extract=True,
                            skills=requirement_cases.ACCESS,
                        )
                    return trace_resolver(db, owner, identifier)

                result = project_trace.read(
                    ctx,
                    payload,
                    g.ai_subject,
                    current_app.config,
                    trace_access,
                    operation == "trace/export",
                )
            elif isinstance(payload, project_impact.Compare):

                def impact_access():
                    requirement_access(
                        db,
                        owner,
                        identifier,
                        payload.profile_revision,
                        extract=True,
                        skills=requirement_changes.ACCESS,
                    )
                    return trace_resolver(db, owner, identifier)

                result = project_impact.read(
                    ctx, payload, g.ai_subject, current_app.config, impact_access
                )
            elif isinstance(payload, project_lessons.Read):
                result = project_lessons.read(ctx, operation, payload)
            elif isinstance(payload, (project_lessons.Proposal, project_lessons.Decision)):
                result = project_lessons.change(ctx, operation, payload)
            elif isinstance(payload, project_incidents.Analyze):
                result = project_incidents.read(ctx, payload, g.ai_subject, current_app.config)
            elif isinstance(payload, project_tests.Coverage):

                def case_access():
                    requirement_access(
                        db,
                        owner,
                        identifier,
                        payload.profile_revision,
                        extract=True,
                        skills=requirement_cases.ACCESS,
                    )
                    return trace_resolver(db, owner, identifier)

                result = project_tests.read(
                    ctx, payload, g.ai_subject, current_app.config, case_access
                )
            elif isinstance(payload, project_builds.Inspect):
                result = project_builds.read(ctx, payload, g.ai_subject, current_app.config)
            elif isinstance(payload, project_code.Explain):
                result = project_code.explain(ctx, payload, g.ai_subject)
            elif isinstance(payload, project_git.Evidence):
                result = project_git.read(ctx, payload, g.ai_subject, current_app.config)
            else:
                result = project_knowledge.dispatch(ctx, operation, payload)
            if (
                project_policy.head(db, agent) != (revision, actions)
                or ctx.admin != agent_admin()
                or ctx.approver != approver()
                or ctx.repo != repository_access()
            ):
                raise AgentDenied
        gaps = result.pop("gaps", [])
        if assistants(db).get(identifier) != agent:
            raise AgentDenied
        return {
            "schema_version": 1,
            "request_id": g.request_id,
            "as_of": datetime.now(UTC).isoformat(),
            "state": ("partial" if result.get("items") else "insufficient") if gaps else "complete",
            "result": result,
            "evidence": result.pop("evidence", []),
            "gaps": gaps,
        }, 201 if isinstance(payload, project_lessons.Proposal) else 200


@ai_agent_bp.get("/agents/management")
@owned
def manage_agents(db, owner, **kwargs):
    from .tools.registry import permissions

    entries = agent_directory(db)
    targets = collection_targets(db, entries)
    return management.describe(
        db,
        owner,
        entries,
        g.ai_subject,
        agent_admin(),
        repository_access(),
        permissions(current_app.config["AI_AGENT_TOOL_PERMISSIONS"], g.ai_subject),
        research.resolve(db, owner, repository_access(), targets),
    )


@ai_agent_bp.get("/agents/<identifier>/monitor/<any(sessions,workflows,tokens):section>")
@owned
def agent_monitor(db, owner, identifier, section, cursor, limit):
    if identifier not in assistants(db):
        raise AgentDenied
    if section == "sessions":
        rows = chat.sessions(db, owner, cursor, limit + 1, agent_id=identifier)
        return collection(rows, limit, "session_id")
    if section == "workflows":
        rows = store.listing(db, owner, None, cursor, limit + 1, agent_id=identifier)
        return collection(rows, limit, "workflow_id")
    return {"items": token_report.agent_usage(db, owner, identifier), "next_cursor": None}


def git_profile(db, identifier):
    agent = assistants(db).get(identifier)
    if not agent or not agent.can("git", "git_review"):
        raise AgentDenied
    return agent


@ai_agent_bp.get("/agents/<identifier>/git/sources")
@owned
def git_inventory(db, owner, identifier, cursor, limit):
    agent = git_profile(db, identifier)
    rows = git_sources.inventory(db, owner, repository_access(), agent, cursor, limit + 1)
    for row in rows:
        if row["reviewed_at"]:
            row["reviewed_at"] = row["reviewed_at"].isoformat()
    return collection(rows, limit, "document_id")


@ai_agent_bp.post("/agents/<identifier>/git/sources/<uuid:did>/review")
@owned(schema=git_sources.Review)
def review_git_source(db, owner, identifier, did, payload):
    if not agent_admin():
        raise AgentDenied
    try:
        with db.transaction():
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("profile:" + identifier,)
            )
            agent = git_profile(db, identifier)
            git_sources.review(db, owner, repository_access(), agent, did, payload)
    except ValueError:
        return error(400, "invalid_topic", "Select a topic for this User Agent.")
    except (chat.Conflict, psycopg.errors.UniqueViolation):
        return error(
            409, "review_conflict", "Source changed or already reviewed. Refresh the inventory."
        )
    return "", 204


@ai_agent_bp.get("/agents/<identifier>/versions")
@ai_agent_bp.get("/agents/<identifier>/versions/<int:revision>")
@owned
def agent_versions_view(db, owner, identifier, cursor, limit, revision=None):
    if not agent_admin():
        raise AgentDenied
    try:
        current = management.editable(db, current_app.config.get("AI_USER_AGENTS"), identifier)
    except PermissionError:
        raise AgentDenied from None
    if revision is None:
        rows = management.revisions(db, identifier, cursor, limit + 1)
        return collection(rows, limit, "entry_id")
    if revision <= current[2]:
        entry = management.snapshot(db, identifier, revision)
        if entry:
            return entry
    return error(404, "revision_missing", "Saved revision not found.")


@ai_agent_bp.post("/agents/<identifier>/restore")
@owned(schema=management.Restore)
def restore_agent(db, owner, identifier, payload):
    if not agent_admin():
        raise AgentDenied
    try:
        revision = management.restore(
            db,
            current_app.config.get("AI_USER_AGENTS"),
            owner,
            repository_access(),
            identifier,
            payload,
        )
    except PermissionError:
        return error(403, "agent_denied", "This agent or a required document is unavailable.")
    except chat.Conflict:
        return error(
            409, "agent_conflict", "Agent changed. Refresh Agent Management and compare again."
        )
    except ValueError:
        return error(
            400,
            "invalid_revision",
            "Choose an earlier saved revision compatible with current skills and sources.",
        )
    return {"id": identifier, "revision": revision, "restored_from": payload.target}


@ai_agent_bp.post("/agents")
@ai_agent_bp.put("/agents/<identifier>")
@owned(schema=management.Change)
def save_agent(db, owner, payload, identifier=None):
    if not agent_admin():
        return error(403, "forbidden", "Agent administrator permission is required.")
    if identifier is not None and identifier != payload.profile.id:
        return error(400, "invalid_request", "Agent IDs cannot be renamed.")
    try:
        management.save(
            db,
            current_app.config.get("AI_USER_AGENTS"),
            owner,
            repository_access(),
            payload,
            identifier is None,
        )
    except PermissionError:
        return error(403, "forbidden", "This profile or source cannot be assigned.")
    except chat.Conflict:
        return error(
            409, "agent_conflict", "Agent already exists or changed. Refresh and try again."
        )
    except ValueError:
        return error(400, "invalid_request", "Check the agent configuration and access list.")
    return {"id": payload.profile.id}, 201 if identifier is None else 200


def collection_targets(db, entries=None):
    if not agent_admin():
        return {}
    return research.targets(db, entries or agent_directory(db), g.ai_subject, repository_access())


def collection_pins(db, owner, agent):
    if agent.id == "general" or not agent_admin():
        return {}
    targets = collection_targets(db)
    if agent.id not in targets or targets[agent.id]["version"] != agent.configuration_version:
        return {}
    return research.resolve(db, owner, repository_access(), {agent.id: targets[agent.id]}).get(
        agent.id, {}
    )


def session_agent(db, owner, sid):
    row = db.execute(
        "SELECT agent_id,agent_version,configuration_version,project_revision,"
        "project_corpus,research_corpus,playground "
        "FROM ai_sessions "
        "WHERE owner_id=%s AND session_id=%s",
        (owner, sid),
    ).fetchone()
    if not row:
        raise chat.MissingSession
    if row["playground"]:
        raise AgentDenied
    agent = assistants(db).get(row["agent_id"])
    if (
        agent
        and agent.id == "general"
        and row["configuration_version"] == registry.ORIGINAL_GENERAL.configuration_version
    ):
        agent = registry.ORIGINAL_GENERAL
    if (
        not agent
        or project_policy.head(db, agent)[0] != row["project_revision"]
        or agent.version != row["agent_version"]
        or (
            row["configuration_version"]
            and row["configuration_version"] != agent.configuration_version
        )
    ):
        raise AgentDenied
    if row["project_corpus"] is not None and row["project_corpus"] != project_knowledge.fingerprint(
        project_knowledge.visible(db, agent, owner, repository_access())
    ):
        raise AgentDenied
    pins = collection_pins(db, owner, agent)
    if row["research_corpus"] != research.fingerprint(pins):
        raise AgentDenied
    return agent.bind_collection(pins)


@ai_agent_bp.get("/agents")
@owned
def agent_catalog(db, owner, **kwargs):
    return management.chat_catalog(db, owner, repository_access(), research_agents(db, owner))


def research_agents(db, owner):
    entries = agent_directory(db)
    agents = management.available(entries, g.ai_subject)
    pins = research.resolve(db, owner, repository_access(), collection_targets(db, entries))
    return {k: a.bind_collection(pins.get(k, {})) for k, a in agents.items()}


@ai_agent_bp.post("/sessions")
@owned(schema=SessionRequest)
def create_session(db, owner, payload):
    agent = assistants(db).get(payload.agent_id)
    if not agent:
        raise AgentDenied
    with db.transaction():
        row = agent_versions.create_session(db, owner, payload.title, agent)
        corpus = research.fingerprint(collection_pins(db, owner, agent))
        if corpus:
            db.execute(
                "UPDATE ai_sessions SET research_corpus=%s WHERE session_id=%s",
                (corpus, row["session_id"]),
            )
        if "sources.search" in project_policy.head(db, agent)[1]:
            corpus = project_knowledge.fingerprint(
                project_knowledge.visible(db, agent, owner, repository_access())
            )
            db.execute(
                "UPDATE ai_sessions SET project_corpus=%s WHERE session_id=%s",
                (corpus, row["session_id"]),
            )
    g.trace_session = row["session_id"]
    return serialize(row), 201


@ai_agent_bp.get("/sessions")
@owned
def list_sessions(db, owner, cursor, limit):
    return collection(chat.sessions(db, owner, cursor, limit + 1), limit, "session_id")


def check_project_history(db, owner, sid):
    chat.check_history(db, owner, sid)
    # Retain legacy history semantics for projects that never opted in.
    if db.execute(
        """SELECT 1 FROM ai_sessions s WHERE owner_id=%s AND session_id=%s
        AND NOT playground AND (research_corpus IS NOT NULL OR EXISTS (
            SELECT 1 FROM ai_project_policy WHERE project=s.agent_id))""",
        (owner, sid),
    ).fetchone():
        session_agent(db, owner, sid)


@ai_agent_bp.get("/sessions/<uuid:sid>")
@owned
def get_session(db, owner, sid, cursor, limit):
    check_project_history(db, owner, sid)
    result = serialize(chat.session(db, owner, sid))
    g.trace_session = sid
    rows = chat.messages(db, owner, sid, cursor, limit + 1)
    for row in rows:
        filter_references(db, owner, row)
    return {**result, **collection(rows, limit, "message_id")}


@ai_agent_bp.delete("/sessions/<uuid:sid>")
@owned
def delete_session(db, owner, sid):
    chat.lock(db, f"memory:{owner}")
    store.delete_session(db, owner, sid)
    if memory.sync(db, rag_options(), owner):
        return "", 204
    return {"resource_id": sid, "status": "deleting"}, 202


@ai_agent_bp.get("/memory")
@owned
def memory_status(db, owner, **kwargs):
    return {"enabled": memory.enabled(db, owner)}


@ai_agent_bp.put("/memory")
@owned(schema=MemorySettings)
def memory_settings(db, owner, payload):
    done = memory.configure(db, rag_options(), owner, payload.enabled)
    return {"enabled": payload.enabled, "pending": not done}, 200 if done else 202


@ai_agent_bp.post("/memory/entries")
@owned(schema=MemoryEntry)
def save_memory(db, owner, payload):
    if not payload.approved:
        raise memory.Ineligible
    done = memory.save(db, rag_options(), owner, payload.message_id, payload.kind)
    return {
        "message_id": payload.message_id,
        "kind": payload.kind,
        "pending": not done,
    }, 200 if done else 202


def filter_references(db, owner, row):
    repo = repository_access()
    row["citations"] = retrieve.visible(db, owner, repo, row["citations"])
    trace = row["retrieval"]
    pin = trace.get("requirement_profile")
    if pin:
        agent = assistants(db).get(pin["project"])
        if not agent or not agent.can("requirement", "requirement_review"):
            raise AgentDenied
        profile = requirement_profile.read(
            db, rag_options(), owner, g.ai_subject, agent, revision=pin["revision"]
        )
        trace["requirement_profile"] = requirement_profile.analysis(profile, pin["terms"])
    source = trace.get("source")
    if source in decision.PERSONAL:
        ids = {str(r["message_id"]) for r in memory.active(db, owner, source)}
        for attempt in trace["searches"]:
            attempt["references"] = [r for r in attempt["references"] if r["message_id"] in ids]
    else:
        for attempt in trace.get("searches", []):
            attempt["references"] = retrieve.visible(db, owner, repo, attempt["references"])


def schedule_allowed(subject):
    return subject in {
        s.strip() for s in current_app.config["AI_SCHEDULED_SUBJECTS"].split(",") if s.strip()
    }


def effective_payload(agent, payload):
    if agent.id != "general":
        if not agent.sources:
            return payload.model_copy(update={"use_documents": False})
        if not agent.can("tool", "chat"):
            return payload.model_copy(update={"use_documents": True})
    return payload


def require_specialist(agent, payload, history):
    if (
        not schedule_allowed(g.ai_subject)
        or payload.action
        or planner.route(effective_payload(agent, payload), history, agent)["plan"] != "specialist"
    ):
        raise AgentDenied


def playground_profile(db, owner, payload):
    if not payload.draft:
        agent = assistants(db).get(payload.agent_id)
        if not agent or payload.creating:
            raise AgentDenied
        return agent

    agent = payload.draft.profile
    if agent.id != payload.agent_id:
        raise ValueError
    current = management.validate_change(
        db,
        current_app.config.get("AI_USER_AGENTS"),
        owner,
        repository_access(),
        payload.draft,
        payload.creating,
    )
    # Editing an access list cannot confer access to a restricted project's data.
    for profile in [agent, current[0]] if current else [agent]:
        if profile.subjects is not None and g.ai_subject not in profile.subjects:
            raise AgentDenied
    return agent


def git_pin(db, agent, rid, ref, skill):
    current = repository_profile(db, agent.id)
    item = next(connections.assigned(db, agent.id, g.ai_subject, identifier=rid), None)
    if (
        not item
        or skill not in browse.BROWSE
        or skill not in item[2]
        or skill not in item[1].operations
        or not current.can("git", skill)
        or not agent.can("git", skill)
        or ref not in item[0].refs
    ):
        raise AgentDenied
    try:
        return item[0].revision, item[1].resolve(ref)
    except connections.Unavailable:
        raise AgentDenied from None


@ai_agent_bp.post("/agents/<identifier>/git/pin")
@owned(schema=browse.Read)
def git_revision(db, owner, identifier, payload):
    if not agent_admin():
        raise AgentDenied
    try:
        _, sha = git_pin(
            db, repository_profile(db, identifier), UUID(payload.repo), payload.ref, payload.skill
        )
    except ValueError:
        raise AgentDenied from None
    return {"revision": sha}


@ai_agent_bp.route("/agents/<identifier>/react-node/evaluations", methods=["GET", "POST"])
@owned
def web_evaluations(db, owner, identifier, **kwargs):
    agent = assistants(db).get(identifier)
    if not agent_admin() or not agent or not agent.can("react_express", "web_review"):
        raise AgentDenied
    options = {"suite": web_evaluation.VERSION, "summarize": web_evaluation.metrics}
    if request.method == "POST":
        key = request.headers.get("Idempotency-Key")
        if not key or invalid_key(key):
            return error(400, "invalid_request", "Supply an evaluation key.")
        evaluation.run_suite(
            db, owner, agent, "web:" + key, execute_cases=web_evaluation.execute, **options
        )
    return evaluation.report(db, owner, agent, **options)


@ai_agent_bp.route("/agents/<identifier>/git/evaluations", methods=["GET", "POST"])
@owned
def git_evaluations(db, owner, identifier, **kwargs):
    if not agent_admin():
        raise AgentDenied
    agent = repository_profile(db, identifier)
    if request.method == "POST":
        key = request.headers.get("Idempotency-Key")
        if not key or invalid_key(key):
            return error(400, "invalid_request", "Supply an evaluation key.")
        evaluation.run(db, owner, agent, "manual:" + key)
    return evaluation.report(db, owner, agent)


@ai_agent_bp.post("/agents/playground")
@owned(schema=management.Playground)
def playground(db, owner, payload):
    if not agent_admin():
        raise AgentDenied
    if payload.collection and (not payload.draft or payload.prompt.startswith("/git ")):
        raise AgentDenied

    def scope():
        return research.playground_scope(
            db, owner, repository_access(), g.ai_subject, agent, payload.collection
        )

    def recheck():
        if scope() != (pins, diagnostics):
            raise chat.Conflict

    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply a unique idempotency key for the test.")
    started = monotonic()
    with db.transaction():
        try:
            agent = playground_profile(db, owner, payload)
        except PermissionError:
            raise AgentDenied from None
        except ValueError:
            return error(
                400, "invalid_request", "Check the agent, access list and document skills."
            )
        git_read = None
        if payload.prompt.startswith("/git "):
            try:
                git_read = browse.command(payload.prompt)
                rid = UUID(git_read.repo)
                policy_revision, sha = git_pin(db, agent, rid, git_read.ref, git_read.skill)
                if (
                    git_read.revision != sha
                    or git_read.matches
                    or browse.SECRET.search(payload.prompt)
                ):
                    raise AgentDenied
            except (ValueError, TypeError):
                raise AgentDenied from None
        if payload.collection:
            pins, diagnostics = scope()
            agent = agent.bind_collection(pins)
        session = agent_versions.create_session(db, owner, "Playground · " + agent.name, agent)
        sid = session["session_id"]
        db.execute("UPDATE ai_sessions SET playground=true WHERE session_id=%s", (sid,))
        turn = ChatRequest(session_id=sid, message=payload.prompt)
        if payload.collection:
            turn = turn.model_copy(update={"use_documents": True})
        row, _ = store.begin(db, owner, turn, key)
        if git_read:
            db.execute(
                """INSERT INTO ai_git_playground
            (workflow_id,repository_id,revision,ref,sha,skill,configuration)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (
                    row["workflow_id"],
                    rid,
                    policy_revision,
                    git_read.ref,
                    sha,
                    git_read.skill,
                    agent.configuration_version,
                ),
            )

    # Only this authenticated request may execute the validated draft. No action,
    # scheduling, follow-up turn or background retry can use a stored snapshot.
    evidence = {}
    response = advance(
        db,
        row,
        turn,
        playground_agent=agent,
        evidence=evidence,
        check_collection=recheck if payload.collection else None,
    )
    result = {
        "workflow_id": row["workflow_id"],
        "session_id": sid,
        "configuration_version": agent.configuration_version,
        "elapsed_ms": round((monotonic() - started) * 1000),
        "evidence": list(evidence.values()),
    }
    if payload.collection:
        recheck()
        refs = [hit["citation"] for hit in evidence.values()]
        if retrieve.visible(db, owner, repository_access(), refs, agent) != refs:
            raise chat.Conflict
        if isinstance(response, dict) and response.get("status") == "completed":
            result.update(answer=response["answer"], citations=response["citations"])
        result["collection"] = {**diagnostics, "matched": len({key[0] for key in evidence})}
    if isinstance(response, tuple) and "error" in response[0]:
        db.execute(
            "UPDATE ai_workflows SET status='failed',draft=NULL,updated_at=now() "
            "WHERE workflow_id=%s AND status='running'",
            (row["workflow_id"],),
        )
        result["failure"] = response[0]["error"]["message"]
    if isinstance(response, dict) and response.get("retrieval", {}).get("requirement_profile"):
        result["requirement_profile"] = response["retrieval"]["requirement_profile"]
    if git_read and isinstance(response, dict):
        result["git_references"] = [
            t["result"] for t in response.get("tools_used", []) if t["name"] == git_read.skill
        ]
        result["git_answer"] = response.get("answer")
    finished = store.get(db, owner, row["workflow_id"])
    result.update(
        status=finished["status"],
        step=finished["step"],
        created_at=finished["created_at"].isoformat(),
    )
    result["usage"] = db.execute(
        """SELECT provider,sum(total_tokens)::bigint AS total,
            count(*) FILTER (WHERE total_tokens IS NULL) AS missing
            FROM ai_agent_token_usage WHERE owner_id=%s AND workflow_id=%s
            AND usage_source <> 'step' GROUP BY provider ORDER BY provider""",
        (owner, row["workflow_id"]),
    ).fetchall()
    return result


@ai_agent_bp.post("/chat")
@owned(schema=ChatRequest)
def submit_chat(db, owner, payload):
    key = request.headers.get("Idempotency-Key")
    if invalid_key(key):
        return error(400, "invalid_request", "Invalid idempotency key.")
    if payload.source != "auto" and (
        payload.use_documents is False
        or (payload.use_documents and payload.source in decision.PERSONAL)
    ):
        return error(400, "invalid_request", "Conflicting retrieval options.")
    agent = session_agent(db, owner, payload.session_id)
    if not agent.permits(payload):
        raise AgentDenied
    if lessons.QUERY.search(payload.message) and (
        not agent.can("git", "git_review")
        or not agent.sources
        or payload.use_documents is False
        or payload.source in decision.PERSONAL
    ):
        raise AgentDenied
    if payload.message.startswith("/git ") and (payload.scheduled_for or "git" not in agent.skills):
        raise AgentDenied
    if payload.scheduled_for:
        if not key or payload.scheduled_for > datetime.now(UTC) + timedelta(days=7):
            return error(
                400, "invalid_schedule", "Supply an idempotency key and a time within seven days."
            )
        require_specialist(agent, payload, chat.history(db, owner, payload.session_id))
    if agent.can("requirement", "requirement_review"):
        with db.transaction():
            row, reply = store.begin(db, owner, payload, key)
            if row and row["status"] == "running":
                bind_requirement(
                    db, owner, agent, payload, row, chat.history(db, owner, payload.session_id)
                )
    else:
        row, reply = store.begin(db, owner, payload, key)
    if row is None:
        return completed(db, owner, payload.session_id, reply, None)
    if row["scheduled_for"] and row["status"] == "running":
        traces.started(row)
        return {
            **{k: row[k] for k in ("workflow_id", "session_id", "status", "step")},
            "scheduled_for": row["scheduled_for"].isoformat(),
        }, 202
    return advance(db, row, payload)


def completed(db, owner, sid, reply, wid):
    chat.check_history(db, owner, sid)
    filter_references(db, owner, reply)
    return {
        "session_id": sid,
        "message_id": reply["message_id"],
        "workflow_id": wid,
        "status": "completed",
        "answer": reply["content"],
        "retrieval": reply["retrieval"],
        "citations": reply["citations"],
        "tools_used": reply["tools_used"],
        "issues": reply["retrieval"].get("issues", [])
        + [
            {"call_id": call["call_id"], "code": call["status"]}
            for call in reply["tools_used"]
            if call["status"] != "ok"
        ],
        "model": reply["model"],
        "usage": reply["usage"],
    }


def approver():
    return g.ai_subject in {s.strip() for s in current_app.config["AI_AGENT_APPROVERS"].split(",")}


def workflow_result(db, row):
    wid = row["workflow_id"]
    summary = {k: row[k] for k in ("workflow_id", "session_id", "status")}
    if row["status"] == "awaiting_approval":
        return {**summary, "pending_action": review.public(review.action(db, wid))}, 202
    if row["status"] == "rejected":
        return summary
    if row["status"] != "completed":
        raise chat.Conflict
    return completed(db, row["owner_id"], row["session_id"], store.response(db, row), wid)


def bind_requirement(db, owner, agent, payload, row, history):
    if not agent.can("requirement", "requirement_review") or payload.action:
        return
    plan = planner.route(effective_payload(agent, payload), history, agent)
    if plan.get("specialist") != "requirement":
        return
    profile = requirement_profile.session_policy(
        db, rag_options(), owner, g.ai_subject, agent, payload.session_id
    )
    if profile:
        row["requirement_profile"] = requirement_profile.binding(profile, payload.message)


def advance(
    db,
    row,
    payload=None,
    *,
    background=False,
    playground_agent=None,
    evidence=None,
    check_collection=None,
):
    from .tools.registry import permissions

    if not background:
        traces.started(row)

    if row["status"] != "running":
        if not playground_agent:
            session_agent(db, row["owner_id"], row["session_id"])
        return workflow_result(db, row)
    owner, sid = row["owner_id"], row["session_id"]
    if payload is None:
        message = db.execute(
            """SELECT content,retrieval_options FROM ai_messages
            WHERE session_id=%s AND owner_id=%s AND sequence=%s""",
            (sid, owner, row["sequence"]),
        ).fetchone()
        payload = ChatRequest(
            session_id=sid, message=message["content"], **message["retrieval_options"]
        )
    item = review.action(db, row["workflow_id"])
    if item and item["decision"] and not approver():
        return error(403, "forbidden", "Approver permission is required.")
    allowed = permissions(current_app.config["AI_AGENT_TOOL_PERMISSIONS"], g.ai_subject)

    agent = playground_agent or session_agent(db, owner, sid)
    if background and payload.message.startswith("/git "):
        raise AgentDenied
    if not agent.permits(payload):
        raise AgentDenied
    repo = agent.can("research", "repository") and repository_access()
    history = chat.history(db, owner, sid)
    if "requirement_profile" not in row:
        try:
            bind_requirement(db, owner, agent, payload, row, history)
        except (requirement_profile.Refresh, requirement_profile.Denied):
            if background:
                raise AgentDenied from None
            raise
    if background:
        if not row["scheduled_for"] or item:
            raise AgentDenied
        require_specialist(agent, payload, history)
    payload = effective_payload(agent, payload)

    collection_only = bool(check_collection) or planner.collection_request(payload, agent)
    if collection_only:
        payload = payload.model_copy(update={"use_documents": True})

    lesson_query = not collection_only and lessons.QUERY.search(payload.message)
    if lesson_query:
        if (
            playground_agent
            or not agent.can("git", "git_review")
            or payload.use_documents is False
            or not agent.sources
        ):
            raise AgentDenied
        payload = payload.model_copy(update={"use_documents": True})

    governed = "sources.search" in project_policy.head(db, agent)[1]

    def revalidate():
        if check_collection:
            check_collection()
        elif agent._collection_pins:
            session_agent(db, owner, sid)

    def lookup(source, query, *, official_question=None, design_question=None):
        if collection_only:
            revalidate()
            if not agent._collection_pins:
                return []
            if governed:
                raise AgentDenied
            design_question = official_question = None
        if governed:
            matches, gaps = project_knowledge.rank(
                db, agent, owner, repo, rag_options(), query, payload.top_k, scope=source
            )
            if not playground_agent:
                session_agent(db, owner, sid)
            if not matches:
                return retrieve.SearchResults(notice=" ".join(gaps))
            return [{**hit, "local_project": True} for hit in matches]
        use_design = (
            design_question and source in ("documents", "knowledge") and design.permitted(agent)
        )
        if source != "documents" and source not in agent.sources:
            return []
        if source == "documents" and "knowledge" not in agent.sources:
            source = "repository"
        if agent.id != "general" and not agent.retrieval_documents and not use_design:
            return []
        if source in decision.PERSONAL:
            return memory.recall(db, rag_options(), owner, source, query, payload.top_k)
        if lesson_query:
            return lessons.lookup(
                db, owner, repo, git_profile(db, agent.id), query, payload.top_k, source
            )
        matches = retrieve.search(
            db,
            rag_options(),
            owner,
            repo,
            query,
            payload.top_k,
            source,
            documents=agent._collection_pins
            if collection_only
            else (None if agent.id == "general" else agent.retrieval_documents),
            official_question=official_question if source != "repository" else None,
            design_agent=agent if use_design else None,
            design_question=design_question,
        )
        if collection_only:
            revalidate()
            for hit in matches:
                ref = hit["citation"]
                if agent._collection_pins.get(UUID(ref["document_id"])) != ref["revision"]:
                    raise chat.Conflict
        elif agent._collection_pins:
            session_agent(db, owner, sid)
        elif use_design and not playground_agent and assistants(db).get(agent.id) != agent:
            raise AgentDenied
        if evidence is not None:
            for match in matches:
                ref = match["citation"]
                evidence[(ref["document_id"], ref["revision"], ref["chunk_id"])] = {
                    "citation": ref,
                    "excerpt": match["excerpt"],
                }
        return matches

    try:
        row["request_id"] = g.request_id
        row = graph.run(
            db,
            row,
            payload,
            history,
            lookup,
            partial(
                invoke,
                instructions=agent.instructions,
                timeout_cap=agent.model_timeout_seconds,
                scheduled=background,
            ),
            allowed,
            repo,
            agent,
            current_app._get_current_object(),
            revalidate=revalidate,
        )
    except graph.ContractFailure:
        body, status = error(502, "agent_contract", "Invalid agent data. The workflow stopped.")
        body["error"]["workflow_id"] = row["workflow_id"]
        return body, status
    except (TimeoutError, ingest.Unavailable) as exc:
        timed_out = isinstance(exc, TimeoutError)
        body, status = error(
            504 if timed_out else 503,
            "agent_timeout" if timed_out else "rag_unavailable",
            "Agent timed out." if timed_out else "Document storage or indexing unavailable.",
            row["attempts"] + 1 < agent.max_attempts,
        )
        body["error"]["workflow_id"] = row["workflow_id"]
        return body, status
    except graph.InferenceFailure as exc:
        body, status = exc.response
        body["error"]["workflow_id"] = row["workflow_id"]
        if row["attempts"] + 1 >= agent.max_attempts:
            body["error"]["retryable"] = False
        return body, status
    if not playground_agent:
        session_agent(db, owner, sid)
    return workflow_result(db, row)


@ai_agent_bp.get("/system-logs/<uuid:wid>")
@owned
def system_logs(db, owner, wid, **kwargs):
    from .storage.system_logs import timeline

    row = store.get(db, owner, wid)
    return {
        "workflow_id": wid,
        "status": row["status"],
        "items": [serialize(item) for item in timeline(db, row)],
    }


@ai_agent_bp.get("/traces")
@owned
def request_traces(db, owner, cursor, limit):
    rows = traces.recent(db, owner)
    selected = request.args.get("selected")
    if selected:
        focus = next((r for r in rows if r["request_id"] == selected), None)
    else:
        focus = next(
            (r for r in rows if r["workflow_id"] and r["method"] == "POST"),
            rows[0] if rows else None,
        )
    events = []
    if focus and focus["workflow_id"]:
        events = store.history(db, owner, focus["workflow_id"], None, 100)
    return {
        "items": [serialize(row) for row in rows],
        "selected": focus["request_id"] if focus else None,
        "events": [serialize(event) for event in events],
    }


@ai_agent_bp.get("/workflows")
@owned
def list_workflows(db, owner, cursor, limit):
    status = request.args.get("status")
    if status is not None and status not in {
        "running",
        "awaiting_approval",
        "completed",
        "failed",
        "rejected",
    }:
        return error(400, "invalid_request", "Unknown workflow status.")
    rows = store.listing(db, owner, status, cursor, limit + 1)
    return collection(rows, limit, "workflow_id")


@ai_agent_bp.get("/workflows/<uuid:wid>")
@owned
def workflow_detail(db, owner, wid, **kwargs):
    row = store.get(db, owner, wid)
    check_project_history(db, owner, row["session_id"])
    g.trace_session, g.trace_workflow = row["session_id"], wid
    result = {k: row[k] for k in ("workflow_id", "session_id", "status", "step", "attempts")}
    if row["scheduled_for"]:
        result["scheduled_for"] = row["scheduled_for"].isoformat()
    result["issues"] = []
    if row["status"] == "awaiting_approval":
        result["pending_action"] = review.public(review.action(db, wid))
    elif row["status"] == "completed":
        result["result"] = workflow_result(db, row)
        result["issues"] = result["result"]["issues"]
    elif row["status"] == "failed":
        result["issues"] = [
            {"code": row["step"] if row["step"] in ("cancelled", "revoked") else "retry_limit"}
        ]
    return result


@ai_agent_bp.get("/workflows/<uuid:wid>/history")
@owned
def workflow_history(db, owner, wid, cursor, limit):
    rows = store.history(db, owner, wid, cursor, limit + 1)
    g.trace_session, g.trace_workflow = store.get(db, owner, wid)["session_id"], wid
    check_project_history(db, owner, g.trace_session)
    return collection(rows, limit, "event_id")


@ai_agent_bp.delete("/workflows/<uuid:wid>/schedule")
@owned
def cancel_schedule(db, owner, wid):
    row = store.locked(db, owner, wid)
    if not row["scheduled_for"] or row["status"] != "running":
        raise chat.Conflict
    store.stop_scheduled(db, row, "cancelled")
    return "", 204


@ai_agent_bp.post("/workflows/<uuid:wid>/retry")
@owned
def retry_workflow(db, owner, wid):
    row = store.locked(db, owner, wid)
    if row["scheduled_for"] or row["status"] != "running" or request.content_length:
        raise chat.Conflict
    return advance(db, row)


@ai_agent_bp.post("/workflows/<uuid:wid>/approve", defaults={"choice": "approve"})
@ai_agent_bp.post("/workflows/<uuid:wid>/reject", defaults={"choice": "reject"})
@owned(schema=DecisionRequest)
def decide_workflow(db, owner, wid, choice, payload):
    if not approver():
        return error(403, "forbidden", "Approver permission is required.")
    row = store.locked(db, owner, wid)
    if not session_agent(db, owner, row["session_id"]).can("tool", "rename_session"):
        raise AgentDenied
    key = request.headers.get("Idempotency-Key")
    if invalid_key(key):
        return error(400, "invalid_request", "Invalid idempotency key.")
    with db.transaction():
        changed = review.decide(db, row, payload, choice, key)
        if row["status"] == "awaiting_approval":
            store.event(db, wid, "approval", choice, monotonic(), "approver")
    if changed:
        ai.APPROVALS.labels(choice).inc()
    return advance(db, store.get(db, owner, wid))


def invalid_key(key):
    return key is not None and (not key.strip() or len(key) > 128 or "\x00" in key)


def rag_options():
    try:
        return ingest.Options.model_validate(current_app.config["AI_RAG"])
    except ValidationError as exc:
        raise ingest.Unavailable from exc


def repository_access():
    return g.ai_subject in rag_options().readers


@ai_agent_bp.post("/agents/<identifier>/ui-ux/profiles")
@ai_agent_bp.post(
    f"/agents/<identifier>/ui-ux/design-system/<any({','.join(ui_system.SKILLS)}):skill>"
)
@owned(schema=ui_profile.Request)
def inspect_design(db, owner, identifier, payload, skill=None):
    agent = repository_profile(db, identifier)
    try:
        if skill:
            return ui_system.inspect(
                db,
                owner,
                g.ai_subject,
                agent,
                payload,
                current_app.config,
                skill,
                rag_options().version,
            )
        result, _, _ = ui_profile.profile(
            db, owner, g.ai_subject, agent, payload, current_app.config
        )
        return result
    except browse.Stale:
        return error(409, "git_stale", "The repository revision changed.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Design inspection timed out.", True)


@ai_agent_bp.put("/agents/<identifier>/requirements/profile")
@owned(schema=requirement_profile.Change)
def save_requirement_profile(db, owner, identifier, payload):
    agent = assistants(db).get(identifier)
    if (
        not agent_admin()
        or not agent
        or identifier == "general"
        or not agent.can("requirement", "requirement_review")
    ):
        raise AgentDenied
    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply an idempotency key.")
    users = configured_users(current_app.config["AI_AGENT_TOKEN"] or "")
    members = payload.policy.stakeholders
    if g.ai_subject not in members or any(
        s not in users or (agent.subjects is not None and s not in agent.subjects) for s in members
    ):
        return error(400, "invalid_request", "Check project stakeholder assignments.")
    with db.transaction():
        # Serialize the grant check with managed User Agent edits.
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("profile:" + identifier,)
        )
        if assistants(db).get(identifier) != agent:
            raise AgentDenied
        return requirement_profile.save(db, rag_options(), owner, g.ai_subject, agent, payload, key)


@ai_agent_bp.get("/agents/<identifier>/requirements/profile")
@ai_agent_bp.get("/agents/<identifier>/requirements/profile/<int:revision>")
@owned
def get_requirement_profile(db, owner, identifier, revision=None, **kwargs):
    if revision is not None and not 1 <= revision <= 2147483647:
        raise AgentDenied
    profile = requirement_profile.read(
        db, rag_options(), owner, g.ai_subject, assistants(db).get(identifier), revision=revision
    )
    return serialize(profile) if profile else {"revision": 0}


@ai_agent_bp.post("/agents/<identifier>/requirements/profile/resolve")
@owned(schema=requirement_profile.Resolve)
def resolve_requirement_terms(db, owner, identifier, payload):
    profile = requirement_profile.read(
        db,
        rag_options(),
        owner,
        g.ai_subject,
        assistants(db).get(identifier),
        expected=payload.profile_revision,
    )
    return requirement_profile.analysis(profile, payload.terms)


@ai_agent_bp.post("/agents/<identifier>/requirements/knowledge")
@owned(schema=requirements.Reference)
def import_requirement(db, owner, identifier, payload):
    agent = assistants(db).get(identifier)
    if not agent_admin() or not requirements.permitted(agent, requirements.SEARCH):
        raise AgentDenied
    source, metadata = payload.publication(identifier)
    row, code = documents.index(
        db,
        rag_options(),
        owner,
        source,
        payload.markdown.encode(),
        publication=metadata,
        expected_revision=payload.expected_revision,
    )
    if assistants(db).get(identifier) != agent:
        raise AgentDenied
    return serialize(row), code


@ai_agent_bp.post("/agents/<identifier>/requirements/knowledge/<any(search,summary):action>")
@owned(schema=requirements.Query)
def requirement_knowledge(db, owner, identifier, action, payload):
    agent = assistants(db).get(identifier)
    skill = requirements.SEARCH if action == "search" else requirements.SUMMARY
    if not requirements.permitted(agent, skill):
        raise AgentDenied
    options = rag_options()
    expected = payload.profile_revision or 0
    profile = requirement_profile.read(db, options, owner, g.ai_subject, agent, expected=expected)
    hits = requirements.search(
        db, options, owner, agent, payload, profile["policy"] if profile else None
    )
    if assistants(db).get(identifier) != agent:
        raise AgentDenied
    result = {"notice": None if hits else retrieve.MISSING, "request_id": g.request_id}
    requirement_profile.read(db, options, owner, g.ai_subject, agent, expected=expected)
    if profile:
        result["requirement_profile"] = requirement_profile.identity(profile)
        result["precedence"] = profile["policy"]["precedence"]
    if action == "summary":
        result.update(summary=requirements.summary(hits), citations=[h["citation"] for h in hits])
    else:
        result.update(matches=hits)
    return result


@ai_agent_bp.post("/agents/<identifier>/ui-ux/knowledge")
@owned(schema=design.Section)
def import_design(db, owner, identifier, payload):
    if not agent_admin() or not design.permitted(assistants(db).get(identifier)):
        raise AgentDenied
    source, metadata = payload.publication(identifier)
    row, code = documents.index(
        db, rag_options(), owner, source, payload.markdown.encode(), publication=metadata
    )
    return serialize(documents.with_preview(db, row)), code


@ai_agent_bp.post("/agents/<identifier>/ui-ux/knowledge/search")
@owned(schema=design.Search)
def search_design(db, owner, identifier, payload):
    agent = assistants(db).get(identifier)
    if not design.permitted(agent):
        raise AgentDenied
    result = retrieve.search(
        db,
        rag_options(),
        owner,
        False,
        payload.query,
        payload.top_k,
        design_agent=agent,
        namespace=payload.namespace,
    )
    if assistants(db).get(identifier) != agent:
        raise AgentDenied
    return {"matches": list(result), "notice": result.notice, "evidence": result.evidence}


@ai_agent_bp.post("/documents/official")
@owned(schema=official.Publication)
def import_official(db, owner, payload):
    if not agent_admin():
        raise AgentDenied
    data = official.fetch(payload)
    row, code = documents.index(
        db, rag_options(), owner, payload.source, data, publication=payload.metadata()
    )
    return serialize(documents.with_preview(db, row)), code


@ai_agent_bp.post("/documents/<uuid:did>/retire")
@owned(schema=official.Retirement)
def retire_official(db, owner, did, payload):
    if not agent_admin():
        raise AgentDenied
    documents.retire(db, owner, did, payload.revision)
    return "", 204


def read_upload(*, project_source=False):
    if request.mimetype != "multipart/form-data":
        return error(415, "unsupported_media_type", "Send a multipart file.")
    request.max_form_parts = 4
    request.max_content_length = ingest.MAX_BYTES + 65536
    try:
        if (
            (request.form and not project_source)
            or list(request.files) != ["file"]
            or len(request.files.getlist("file")) != 1
        ):
            raise ingest.InvalidDocument
        upload = request.files["file"]
        source = (upload.filename or "").strip()
        if (
            not source
            or len(source) > 200
            or not source.isprintable()
            or "/" in source
            or "\\" in source
        ):
            raise ingest.InvalidDocument
        if not source.lower().endswith(ingest.FORMATS):
            return error(
                415, "unsupported_media_type", "Use TXT, Markdown, PDF, DOCX, XLSX or JSON."
            )
        data = upload.read(ingest.MAX_BYTES + 1)
    except RequestEntityTooLarge:
        return error(413, "too_large", "Maximum file size is 20 MiB.")
    if len(data) > ingest.MAX_BYTES:
        return error(413, "too_large", "Maximum file size is 20 MiB.")
    return source, data


def requirement_access(db, owner, identifier, expected, *, extract=False, skills=()):
    agent = assistants(db).get(identifier)
    if (
        not agent
        or not agent.can("requirement", "requirement_review")
        or not agent.can("research", "knowledge")
        or (extract and not agent.can("requirement", requirement_extraction.SKILL))
        or any(not agent.can("requirement", skill) for skill in skills)
    ):
        raise AgentDenied
    profile = requirement_profile.read(
        db, rag_options(), owner, g.ai_subject, agent, expected=expected
    )
    return agent, profile


def source_access(db, owner, identifier, expected=None):
    return requirement_access(db, owner, identifier, expected)[0]


def draft_access(db, owner, identifier, expected=None):
    return requirement_access(db, owner, identifier, expected, extract=True)[1]


def write_drafts(db, owner, identifier, target, payload):
    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply an idempotency key.")

    def authorize():
        for prefix in ("profile:", "requirement:"):
            db.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
                (prefix + identifier,),
            )
        profile = draft_access(db, owner, identifier, payload.profile_revision)
        if profile and isinstance(payload, requirement_extraction.Edit):
            policy = profile["policy"]
            if (
                policy["decision_owner"] != g.ai_subject
                and policy["stakeholders"][g.ai_subject]["role"] not in policy["review_roles"]
            ):
                raise AgentDenied
        return profile

    try:
        return requirement_drafts.write(
            db, (owner, identifier), target, payload, key, g.request_id, authorize
        )
    except requirement_drafts.Interrupted:
        body, code = error(503, "extraction_interrupted", "Retry the same source batch.", True)
        return {**body, "status": "failed"}, code


@ai_agent_bp.post("/agents/<identifier>/requirements/sources/<uuid:did>/extract")
@owned(schema=requirement_extraction.Batch)
def extract_requirements(db, owner, identifier, did, payload):
    return write_drafts(db, owner, identifier, did, payload)


@ai_agent_bp.put("/agents/<identifier>/requirements/drafts/<uuid:rid>")
@owned(schema=requirement_extraction.Edit)
def edit_requirement(db, owner, identifier, rid, payload):
    return write_drafts(db, owner, identifier, rid, payload)


@ai_agent_bp.get("/agents/<identifier>/requirements/drafts", defaults={"review": False})
@ai_agent_bp.get("/agents/<identifier>/requirements/review-queue", defaults={"review": True})
@owned
def list_requirement_drafts(db, owner, identifier, review, cursor, limit):
    profile = draft_access(db, owner, identifier)
    rows = requirement_drafts.listing(
        db, (owner, identifier), cursor, limit + 1, review, profile["revision"] if profile else None
    )
    draft_access(db, owner, identifier, profile["revision"] if profile else 0)
    return collection(rows, limit, "requirement_id")


@ai_agent_bp.get("/agents/<identifier>/requirements/drafts/<uuid:rid>")
@ai_agent_bp.get("/agents/<identifier>/requirements/drafts/<uuid:rid>/<int:revision>")
@owned
def get_requirement_draft(db, owner, identifier, rid, revision=None, **kwargs):
    profile = draft_access(db, owner, identifier)
    if revision is not None and not 1 <= revision <= 2147483647:
        raise documents.MissingDocument
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    row = requirement_drafts.detail(
        db, (owner, identifier), rid, revision, profile["revision"] if profile else None
    )
    draft_access(db, owner, identifier, profile["revision"] if profile else 0)
    return serialize(row)


def _classification_write(db, owner, identifier, rid, payload, skills, fn):
    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply an idempotency key.")

    def authorize():
        for prefix in ("profile:", "requirement:"):
            db.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
                (prefix + identifier,),
            )
        profile = requirement_access(
            db, owner, identifier, payload.profile_revision, extract=True, skills=skills
        )[1]
        if profile and isinstance(payload, requirement_classification.OverrideRequest):
            policy = profile["policy"]
            if (
                policy["decision_owner"] != g.ai_subject
                and policy["stakeholders"][g.ai_subject]["role"] not in policy["review_roles"]
            ):
                raise AgentDenied
        return profile

    return fn(authorize)


@ai_agent_bp.post(
    "/agents/<identifier>/requirements/drafts/<uuid:rid>/<any(classify,normalize):action>"
)
@owned(schema=requirement_classification.ActionRequest)
def classify_or_normalize_requirement(db, owner, identifier, rid, action, payload):
    skill = (
        requirement_classification.CLASSIFY_SKILL
        if action == "classify"
        else requirement_classification.NORMALIZE_SKILL
    )
    return _classification_write(
        db,
        owner,
        identifier,
        rid,
        payload,
        (skill,),
        lambda auth: requirement_classifications.run_action(
            db,
            (owner, identifier),
            rid,
            action,
            payload,
            request.headers["Idempotency-Key"],
            g.request_id,
            auth,
        ),
    )


@ai_agent_bp.put("/agents/<identifier>/requirements/drafts/<uuid:rid>/classification")
@owned(schema=requirement_classification.OverrideRequest)
def override_requirement_classification(db, owner, identifier, rid, payload):
    skills = []
    if payload.levels is not None or payload.attributes is not None:
        skills.append(requirement_classification.CLASSIFY_SKILL)
    if payload.constraints is not None:
        skills.append(requirement_classification.NORMALIZE_SKILL)
    return _classification_write(
        db,
        owner,
        identifier,
        rid,
        payload,
        tuple(skills),
        lambda auth: requirement_classifications.override(
            db,
            (owner, identifier),
            rid,
            payload,
            request.headers["Idempotency-Key"],
            g.request_id,
            auth,
        ),
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/drafts/<uuid:rid>/classification")
@ai_agent_bp.get(
    "/agents/<identifier>/requirements/drafts/<uuid:rid>/classification/<int:revision>"
)
@owned
def get_requirement_classification(db, owner, identifier, rid, revision=None, **kwargs):
    profile = draft_access(db, owner, identifier)
    if revision is not None and not 1 <= revision <= 2147483647:
        raise documents.MissingDocument
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    row = requirement_classifications.detail(
        db, (owner, identifier), rid, revision, profile["revision"] if profile else None
    )
    draft_access(db, owner, identifier, profile["revision"] if profile else 0)
    return serialize(row)


def _quality_write(db, owner, identifier, payload, skills, fn):
    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply an idempotency key.")

    def authorize(required=skills):
        for prefix in ("profile:", "requirement:"):
            db.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
                (prefix + identifier,),
            )
        profile = requirement_access(
            db, owner, identifier, payload.profile_revision, extract=True, skills=required
        )[1]
        if profile and isinstance(payload, requirement_quality.DismissRequest):
            policy = profile["policy"]
            if (
                policy["decision_owner"] != g.ai_subject
                and policy["stakeholders"][g.ai_subject]["role"] not in policy["review_roles"]
            ):
                raise AgentDenied
        return profile

    return fn(authorize)


@ai_agent_bp.post("/agents/<identifier>/requirements/drafts/<uuid:rid>/quality")
@owned(schema=requirement_quality.AnalyzeRequest)
def analyze_requirement_quality(db, owner, identifier, rid, payload):
    if payload.checks is not None:
        invalid = [c for c in payload.checks if c not in requirement_quality.SKILLS]
        if invalid:
            return error(400, "invalid_request", "Unsupported quality check.")
        checks = tuple(dict.fromkeys(payload.checks))
    else:
        checks = tuple(sorted(requirement_quality.SKILLS))
    return _quality_write(
        db,
        owner,
        identifier,
        payload,
        checks,
        lambda auth: requirement_quality_store.analyze(
            db,
            (owner, identifier),
            rid,
            checks,
            payload,
            request.headers["Idempotency-Key"],
            g.request_id,
            auth,
        ),
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/drafts/<uuid:rid>/findings")
@ai_agent_bp.get("/agents/<identifier>/requirements/drafts/<uuid:rid>/findings/<int:revision>")
@owned
def get_requirement_findings(db, owner, identifier, rid, revision=None, **kwargs):
    profile = draft_access(db, owner, identifier)
    if revision is not None and not 1 <= revision <= 2147483647:
        raise documents.MissingDocument
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    row = requirement_quality_store.listing(
        db, (owner, identifier), rid, revision, profile["revision"] if profile else None
    )
    draft_access(db, owner, identifier, profile["revision"] if profile else 0)
    return serialize(row)


@ai_agent_bp.post("/agents/<identifier>/requirements/drafts/<uuid:rid>/findings/<uuid:fid>/dismiss")
@owned(schema=requirement_quality.DismissRequest)
def dismiss_requirement_finding(db, owner, identifier, rid, fid, payload):
    return _quality_write(
        db,
        owner,
        identifier,
        payload,
        (),
        lambda auth: requirement_quality_store.dismiss(
            db,
            (owner, identifier),
            rid,
            fid,
            payload,
            request.headers["Idempotency-Key"],
            g.request_id,
            auth,
        ),
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/sources")
@owned
def upload_requirement_source(db, owner, identifier):
    agent = source_access(db, owner, identifier)
    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply an idempotency key.")
    source, data = read_upload(project_source=True)
    if not isinstance(source, str):
        return source, data
    try:
        if any(len(request.form.getlist(k)) != 1 for k in request.form):
            raise ValueError
        meta = requirement_sources.Upload.model_validate(request.form.to_dict())
    except ValueError:
        return error(400, "invalid_request", "Check approval and revision fields.")
    expected = int(meta.profile_revision)
    source_access(db, owner, identifier, expected)

    def authorize():
        for prefix in ("profile:", "requirement:"):
            db.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
                (prefix + identifier,),
            )
        if source_access(db, owner, identifier, expected) != agent:
            raise AgentDenied

    try:
        row, code = requirement_sources.publish(
            db, rag_options(), owner, identifier, source, data, meta, key, authorize
        )
    except requirement_sources.Failed as exc:
        body, status = error(
            422, "source_unreadable", "Invalid, protected, unsupported or unreadable source."
        )
        return {**body, "status": "failed", "gaps": exc.gaps}, status
    except (OSError, ingest.Unavailable):
        body, status = error(
            503, "source_unavailable", "Source processing failed. Retry the upload.", True
        )
        return {**body, "status": "failed"}, status
    return serialize(row), code


@ai_agent_bp.get("/agents/<identifier>/requirements/sources")
@owned
def list_requirement_sources(db, owner, identifier, cursor, limit):
    agent = source_access(db, owner, identifier)
    rows = requirement_sources.listing(db, owner, identifier, cursor, limit + 1)
    if source_access(db, owner, identifier) != agent:
        raise AgentDenied
    return collection(rows, limit, "source_id")


@ai_agent_bp.get("/agents/<identifier>/requirements/sources/<uuid:did>")
@ai_agent_bp.get("/agents/<identifier>/requirements/sources/<uuid:did>/<int:revision>")
@owned
def requirement_source(db, owner, identifier, did, cursor, limit, revision=None):
    agent = source_access(db, owner, identifier)
    if revision is not None and not 1 <= revision <= 2147483647:
        raise documents.MissingDocument
    row, blocks = requirement_sources.detail(db, owner, identifier, did, revision, cursor, limit)
    if source_access(db, owner, identifier) != agent:
        raise AgentDenied
    return {**serialize(row), **collection(blocks, limit, "block_id")}


@ai_agent_bp.delete("/agents/<identifier>/requirements/sources/<uuid:did>")
@owned
def delete_requirement_source(db, owner, identifier, did):
    source_access(db, owner, identifier)
    if requirement_sources.remove(db, rag_options(), owner, identifier, did):
        return "", 204
    return {"status": "deleting"}, 202


def sharepoint_connector():
    connector = sharepoint.grant(current_app.config, g.ai_subject)
    if not connector:
        raise sharepoint.Denied
    return connector


@ai_agent_bp.post("/research/sharepoint/preview")
@owned(schema=sharepoint.File)
def preview_sharepoint(db, owner, payload):
    return serialize(sharepoint_connector().preview(db, rag_options(), owner, payload.path))


@ai_agent_bp.post("/research/sharepoint/import")
@owned(schema=research_urls.Confirm)
def import_sharepoint(db, owner, payload):
    try:
        row, code = sharepoint_connector().confirm(db, rag_options(), owner, payload.preview_id)
    except chat.Conflict:
        return error(409, "preview_changed", "Preview expired or file changed. Preview again.")
    return serialize(row), code


def confluence_connector():
    connector = confluence.grant(current_app.config, g.ai_subject)
    if not connector:
        raise confluence.Denied
    return connector


@ai_agent_bp.post("/research/confluence/preview")
@owned(schema=confluence.Page)
def preview_confluence(db, owner, payload):
    return serialize(confluence_connector().preview(db, rag_options(), owner, payload.page_id))


@ai_agent_bp.post("/research/confluence/import")
@owned(schema=research_urls.Confirm)
def import_confluence(db, owner, payload):
    try:
        row, code = confluence_connector().confirm(db, rag_options(), owner, payload.preview_id)
    except chat.Conflict:
        return error(409, "preview_changed", "Preview expired or page changed. Preview again.")
    return serialize(row), code


def kb_roots():
    return g.kb_config.get("AI_RESEARCH_URL_ROOTS", "")


def website_flag(row):
    if g.kb_config.get("AI_KB_WEBSITE") == "1" and row["provider"] == "url" and row["allowed"]:
        row["website_enabled"] = True
    return row


def crawl_route(method, path):
    """Keep existing clients and saved job links on the same authenticated handlers."""

    def register(view):
        for prefix in ("/website-crawl", "/kb-url"):
            ai_agent_bp.add_url_rule(prefix + path, view_func=view, methods=[method])
        return view

    return register


@crawl_route("GET", "/sources")
@owned
def kb_sources(db, owner, cursor, limit):
    rows = website_crawl.listing(db, owner, cursor, limit)
    return collection(
        [website_flag(website_crawl.settings(owner, row, kb_roots(), g.kb_grants)) for row in rows],
        limit,
        "id",
    )


@crawl_route("POST", "/sources")
@owned(schema=website_crawl.Create)
def create_kb_source(db, owner, payload):
    row = website_crawl.create(
        db,
        owner,
        payload.name,
        payload.url,
        roots=kb_roots(),
        provider=payload.provider,
        grants=g.kb_grants,
    )
    return serialize(website_flag({**row, "allowed": True})), 201


@crawl_route("GET", "/sources/<uuid:sid>")
@owned
def kb_source(db, owner, sid, **kwargs):
    return serialize(
        website_crawl.settings(owner, website_crawl.get(db, owner, sid), kb_roots(), g.kb_grants)
    )


@crawl_route("PATCH", "/sources/<uuid:sid>")
@owned(schema=website_crawl.Update)
def update_kb_source(db, owner, sid, payload):
    row = website_crawl.change(
        db,
        owner,
        sid,
        payload.expected_revision,
        roots=kb_roots(),
        grants=g.kb_grants,
        name=payload.name,
        url=payload.url,
    )
    return serialize(website_flag({**row, "allowed": True}))


@crawl_route("POST", "/sources/<uuid:sid>/preview")
@crawl_route("POST", "/sources/<uuid:sid>/refresh")
@owned(schema=website_crawl.Preview)
def preview_kb_source(db, owner, sid, payload):
    action = website_crawl.acquisition(db, owner, sid, payload, g.kb_config)
    return action.preview(db, rag_options())


@crawl_route("POST", "/sources/<uuid:sid>/import")
@owned(schema=website_crawl.Confirm)
def import_kb_source(db, owner, sid, payload):
    key = request.headers.get("Idempotency-Key", "")
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,128}", key):
        return error(400, "invalid_request", "Provide an import request key.")
    jid = kb_jobs.enqueue(db, owner, sid, payload, key, g.kb_config)
    return {"job_id": jid, "status_url": f"/api/ai-agent/website-crawl/jobs/{jid}"}, 202


@crawl_route("GET", "/sources/<uuid:sid>/schedule")
@owned
def kb_schedule(db, owner, sid, **kwargs):
    return kb_sync.status(db, owner, sid, g.kb_config)


@crawl_route("PUT", "/sources/<uuid:sid>/schedule")
@owned(schema=kb_sync.Schedule)
def set_kb_schedule(db, owner, sid, payload):
    if payload.enabled and payload.interval_minutes not in kb_sync.intervals(g.kb_config):
        return error(400, "invalid_interval", "Choose an approved refresh interval.")
    return kb_sync.configure(db, owner, sid, payload, g.kb_config)


@crawl_route("GET", "/sources/<uuid:sid>/knowledge")
@owned
def kb_knowledge(db, owner, sid, cursor, limit):
    source = website_crawl.get(db, owner, sid)
    website_crawl.scope(owner, source).require(owner, kb_roots(), "configure", g.kb_grants)
    limit = min(limit, 10)
    return collection(website_crawl.knowledge(db, owner, sid, cursor, limit), limit, "page_id")


@crawl_route("GET", "/sources/<uuid:sid>/pages")
@owned
def kb_pages(db, owner, sid, cursor, limit):
    website_crawl.get(db, owner, sid)
    rows = db.execute(
        """SELECT page_id,url,checked_at,document_revision AS revision,
        CASE WHEN ai_kb_visible(document_id) THEN document_id END AS document_id,
        CASE WHEN ai_kb_visible(document_id) THEN 'ready' ELSE 'excluded' END AS state,
        CASE WHEN ai_kb_visible(document_id) THEN NULL
             WHEN (SELECT outcome FROM ai_kb_revisions r WHERE r.page_id=p.page_id
                   ORDER BY sequence DESC LIMIT 1)='duplicate' THEN 'duplicate'
             ELSE 'unavailable' END AS reason
        FROM ai_kb_url_pages p WHERE owner_id=%s AND source_id=%s AND
        (%s::uuid IS NULL OR page_id>%s) ORDER BY page_id LIMIT %s""",
        (owner, sid, cursor, cursor, limit + 1),
    ).fetchall()
    return collection(rows, limit, "page_id")


@crawl_route("GET", "/sources/<uuid:sid>/pages/<uuid:pid>/revisions")
@owned
def kb_revisions(db, owner, sid, pid, cursor, limit):
    source = website_crawl.get(db, owner, sid)
    website_crawl.scope(owner, source).require(owner, kb_roots(), "configure", g.kb_grants)
    if not db.execute(
        "SELECT 1 FROM ai_kb_url_pages WHERE owner_id=%s AND source_id=%s AND page_id=%s",
        (owner, sid, pid),
    ).fetchone():
        raise website_crawl.Missing
    rows = db.execute(
        """SELECT event_id,revision,parser_version,retrieved_at,retired_at,outcome
           FROM ai_kb_revisions WHERE page_id=%s AND (%s::uuid IS NULL OR sequence <
               (SELECT sequence FROM ai_kb_revisions WHERE page_id=%s AND event_id=%s))
           ORDER BY sequence DESC LIMIT %s""",
        (pid, cursor, pid, cursor, limit + 1),
    ).fetchall()
    return collection(rows, limit, "event_id")


@crawl_route("GET", "/sources/<uuid:sid>/jobs")
@owned
def kb_history(db, owner, sid, cursor, limit):
    return collection(kb_jobs.history(db, owner, sid, cursor, limit), limit, "job_id")


@crawl_route("GET", "/jobs/<uuid:jid>")
@owned
def kb_job(db, owner, jid, **kwargs):
    return serialize(kb_jobs.detail(db, owner, jid))


@crawl_route("POST", "/jobs/<uuid:jid>/cancel")
@owned
def cancel_kb_job(db, owner, jid):
    if request.get_data():
        return error(400, "invalid_request", "Cancel does not accept a body.")
    return serialize(kb_jobs.cancel(db, owner, jid))


@crawl_route("DELETE", "/sources/<uuid:sid>")
@owned
def archive_kb_source(db, owner, sid):
    match = re.fullmatch(r'"([1-9][0-9]{0,9})"', request.headers.get("If-Match", ""))
    if not match or int(match[1]) > 2147483647 or request.get_data():
        return error(400, "invalid_request", "Send the quoted source revision in If-Match.")
    website_crawl.change(db, owner, sid, int(match[1]), archive=True)
    return {"archived": True, "documents_retained": True}


@ai_agent_bp.post("/research/urls/discover")
@owned(schema=research_urls.Preview)
def discover_research_urls(db, owner, payload):
    return research_urls.discover(payload.url, g.kb_config.get("AI_RESEARCH_URL_ROOTS", ""))


@ai_agent_bp.post("/research/urls/preview")
@owned(schema=research_urls.Preview)
def preview_research_url(db, owner, payload):
    return serialize(
        research_urls.preview(
            db,
            rag_options(),
            owner,
            payload.url,
            g.kb_config.get("AI_RESEARCH_URL_ROOTS", ""),
        )
    )


@ai_agent_bp.post("/research/urls/import")
@owned(schema=research_urls.Confirm)
def import_research_url(db, owner, payload):
    try:
        row, code = research_urls.confirm(
            db,
            rag_options(),
            owner,
            payload.preview_id,
            g.kb_config.get("AI_RESEARCH_URL_ROOTS", ""),
        )
    except chat.Conflict:
        return error(409, "preview_changed", "Preview expired or source changed. Preview again.")
    return serialize(row), code


@ai_agent_bp.get("/research/monitoring")
@owned
def research_monitoring(db, owner, **kwargs):
    return research.monitoring(db, owner, repository_access())


@ai_agent_bp.get("/research/targets")
@owned
def research_targets(db, owner, **kwargs):
    library = sharepoint.grant(g.kb_config, g.ai_subject)
    connector = confluence.grant(g.kb_config, g.ai_subject)
    return {
        "confluence": connector.base if connector else None,
        "sharepoint": library.base if library else None,
        "targets": collection_targets(db),
        "can_assign": agent_admin(),
        "url_policy": current_app.config.get("AI_KB_POLICY") == "managed",
        "policy_admin": kb_policy.admin(current_app.config, g.ai_subject),
        "url_imports": bool(g.kb_config.get("AI_RESEARCH_URL_ROOTS", "").strip()),
    }


@ai_agent_bp.get("/research/collections")
@owned
def research_collections(db, owner, cursor, limit):
    return collection(
        research.listing(db, owner, cursor, limit + 1, repository_access(), collection_targets(db)),
        limit,
        "collection_id",
    )


@ai_agent_bp.post("/research/collections")
@owned(schema=research.Metadata)
def create_collection(db, owner, payload):
    return serialize(research.create(db, owner, payload)), 201


@ai_agent_bp.post("/research/synthesis")
@owned(schema=research.Synthesis)
def synthesize_collections(db, owner, payload):
    return research.synthesize(db, rag_options(), owner, payload, repository_access())


@ai_agent_bp.post("/research/collections/<uuid:cid>/search")
@owned(schema=research.Search)
def search_collection(db, owner, cid, payload):
    return research.search(db, rag_options(), owner, cid, payload, repository_access())


@ai_agent_bp.put("/research/collections/<uuid:cid>")
@owned(schema=research.Change)
def update_collection(db, owner, cid, payload):
    return serialize(
        research.update(db, owner, cid, payload, repository_access(), collection_targets(db))
    )


@ai_agent_bp.post("/documents")
@owned
def upload_document(db, owner):
    source, data = read_upload()
    if not isinstance(source, str):
        return source, data
    row, code = documents.index(db, rag_options(), owner, source, data)
    return serialize(documents.with_preview(db, row)), code


@ai_agent_bp.put("/research/sync/<uuid:did>")
@owned(schema=research_sync.Schedule)
def schedule_research(db, owner, did, payload):
    return research_sync.schedule(db, owner, did, payload)


@ai_agent_bp.get("/documents")
@owned
def list_documents(db, owner, cursor, limit):
    rows = documents.listing(db, owner, repository_access(), cursor, limit + 1)
    profiles = research_agents(db, owner)
    schedules = {
        s.pop("document_id"): s
        for s in db.execute(
            """SELECT document_id,auto_update,outcome,next_check FROM ai_research_sync
        JOIN ai_documents USING(document_id) WHERE owner_id=%s AND kb_source_id IS NULL
        AND document_id=ANY(%s::uuid[])""",
            (owner, [row["document_id"] for row in rows]),
        )
    }
    for row in rows:
        if row["document_id"] in schedules:
            row["sync"] = schedules[row["document_id"]]
        assigned = [
            a
            for a in profiles.values()
            if row["document_id"] in a.retrieval_documents and row["scope"] in a.sources
        ]
        row["projects"] = [a.name for a in assigned]
        row["project_ids"] = [a.id for a in assigned]
    return collection(rows, limit, "document_id")


@ai_agent_bp.get("/documents/<uuid:did>")
@owned
def document_detail(db, owner, did, **kwargs):
    row = documents.detail(db, owner, repository_access(), did)
    return serialize(documents.with_preview(db, row))


@ai_agent_bp.post("/documents/<uuid:did>/reindex")
@owned
def reindex_document(db, owner, did):
    if request.content_length:
        raise ingest.InvalidDocument
    row = documents.reindex(db, rag_options(), owner, did)
    return serialize(documents.with_preview(db, row))


@ai_agent_bp.delete("/documents/<uuid:did>")
@owned
def delete_document(db, owner, did):
    if documents.remove(db, rag_options(), owner, did):
        return "", 204
    return {"resource_id": did, "status": "deleting"}, 202


@ai_agent_bp.post("/search")
@owned(schema=SearchRequest)
def search_documents(db, owner, payload):
    return {
        "matches": retrieve.search(
            db, rag_options(), owner, repository_access(), payload.query, payload.top_k
        )
    }


@ai_agent_bp.post("/data/explore")
@owned(schema=explorer.Query)
def explore(db, owner, payload):
    admin = g.ai_subject in {s.strip() for s in current_app.config["AI_EXPLORER_ADMINS"].split(",")}
    q = payload
    options = rag_options()
    repo = g.ai_subject in options.readers
    try:
        with db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            if q.mode == "catalog":
                return explorer.catalog(db, options, owner, repo, admin)
            if q.mode == "flow":
                return explorer.flow(db, q, owner, admin, filter_references)
            if q.mode == "integrity":
                return explorer.integrity(db, q, options, owner, repo, admin)
            if q.database == "chroma":
                return explorer.vectors(db, q, options, owner, repo, admin)
            if q.mode == "rows":
                return explorer.table(db, q, owner, repo, admin)
            raise ValueError
    except PermissionError:
        return error(403, "restricted", "This record is unavailable or restricted.")
    except ValueError:
        return error(400, "invalid_query", "Check the selected fields and filters.")
    except (ingest.Unavailable, IndexError, KeyError):
        return error(
            503,
            "chroma_unavailable",
            "Could not read ChromaDB. Refresh the catalog and retry.",
            True,
        )


@ai_agent_bp.post("/tokens/report")
@owned(schema=token_report.Query)
def token_dashboard(db, owner, payload):
    if payload.start and payload.end and payload.start > payload.end:
        return error(400, "invalid_request", "Start date must precede the end date.")
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        return token_report.report(db, owner, payload)


@ai_agent_bp.get("/tokens/workflows/<uuid:identifier>")
@owned
def token_detail(db, owner, identifier, **kwargs):
    return token_report.detail(db, owner, identifier)


def repository_profile(db, identifier):
    agent = assistants(db).get(identifier)
    if not agent or not agent.skills.get("git"):
        raise AgentDenied
    return agent


@ai_agent_bp.post("/ui-ux/monitor")
@owned(schema=web_monitor.Query)
def monitor_ui(db, owner, payload):
    try:
        profiles = assistants(db)
        result = ui_monitor.report(
            db, owner, g.ai_subject, profiles, current_app.config, payload, rag_options().version
        )
        if assistants(db) != profiles:
            raise AgentDenied
        return result, 200, {"Cache-Control": "private, no-store"}
    except connections.Unavailable:
        raise AgentDenied from None


@ai_agent_bp.post("/react-node/monitor")
@owned(schema=web_monitor.Query)
def monitor_web(db, owner, payload):
    try:
        return web_monitor.report(
            db,
            owner,
            g.ai_subject,
            assistants(db),
            current_app.config,
            payload,
            repository_access(),
        )
    except connections.Unavailable:
        raise AgentDenied from None


def observe_web(default):
    def decorate(view):
        @wraps(view)
        def observed(db, owner, identifier, payload, **kwargs):
            start = monotonic()
            agent = repository_profile(db, identifier)
            try:
                wid = web_monitor.link(db, owner, agent, request.headers.get("X-AI-Workflow"))
            except connections.Unavailable:
                raise AgentDenied from None
            response = view(db, owner, identifier, payload=payload, **kwargs)
            try:
                with db.transaction():
                    web_monitor.record(
                        db,
                        owner,
                        g.request_id,
                        agent,
                        kwargs.get("skill", default),
                        payload,
                        wid,
                        start,
                        response,
                    )
            except psycopg.Error:
                current_app.logger.warning("React/Node.js operation telemetry unavailable")
            return response

        return observed

    return decorate


@ai_agent_bp.post("/agents/<identifier>/react-node/dashboard")
@owned(schema=web_dashboard.Query)
def web_reports(db, owner, identifier, payload):
    try:
        return web_dashboard.read(
            db,
            owner,
            g.ai_subject,
            assistants(db).get(identifier),
            current_app.config,
            payload,
            repository_access(),
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None


def web_refresh(db, owner, identifier, rid, ref, sha):
    web_memory.refresh(
        db,
        owner,
        g.ai_subject,
        repository_profile(db, identifier),
        current_app.config,
        rid,
        ref,
        sha,
    )


@ai_agent_bp.get(
    "/agents/<identifier>/react-node/<uuid:rid>/<any(lessons,approved):view>/<path:ref>"
)
@owned
def web_lessons(db, owner, identifier, rid, view, ref, cursor, limit):
    try:
        rows = web_memory.listing(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            current_app.config,
            rid,
            ref,
            agent_admin(),
            view == "approved",
            cursor,
            limit + 1,
        )
        return collection(rows, limit, "lesson_id")
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None


@ai_agent_bp.post("/agents/<identifier>/react-node/lessons")
@owned(schema=web_memory.Candidate)
def propose_web_lesson(db, owner, identifier, payload):
    try:
        return web_memory.propose(
            db, owner, g.ai_subject, repository_profile(db, identifier), current_app.config, payload
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None


@ai_agent_bp.post("/agents/<identifier>/react-node/lessons/<uuid:lid>")
@owned(schema=lessons.Decision)
def review_web_lesson(db, owner, identifier, lid, payload):
    if not agent_admin():
        raise AgentDenied
    try:
        return web_memory.decide(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            current_app.config,
            lid,
            payload,
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None


@ai_agent_bp.post("/agents/<identifier>/react-node/test_generation")
@owned(schema=suites.Request)
@observe_web("test_generation")
def preview_suite(db, owner, identifier, payload):
    return inspect_web(db, owner, identifier, payload, "test_generation")


@ai_agent_bp.post("/agents/<identifier>/react-node/patch_generation")
@owned(schema=suites.PatchRequest)
@observe_web("patch_generation")
def preview_patch(db, owner, identifier, payload):
    return inspect_web(db, owner, identifier, payload, "patch_generation")


@ai_agent_bp.post("/agents/<identifier>/react-node/test_execution")
@owned(schema=suites.Submit)
@observe_web("test_execution")
def submit_suite(db, owner, identifier, payload):
    return suite_operation(db, owner, identifier, payload, "test_execution")


@ai_agent_bp.post("/agents/<identifier>/react-node/patch_verification")
@owned(schema=suites.PatchSubmit)
@observe_web("patch_verification")
def submit_patch(db, owner, identifier, payload):
    return suite_operation(db, owner, identifier, payload, "patch_verification")


@ai_agent_bp.post(
    f"/agents/<identifier>/react-node/<any({','.join(react_express.JOBS)}):skill>/<uuid:run>"
)
@owned(schema=browser.Control)
def control_suite(db, owner, identifier, payload, skill, run):
    return suite_operation(db, owner, identifier, payload, skill, run)


def suite_operation(db, owner, identifier, payload, skill, run=None):
    agent = repository_profile(db, identifier)
    try:
        if run:
            return suites.control(
                db, owner, g.ai_subject, agent, run, payload.action, current_app.config, skill
            )
        handler = registry.SKILLS["react_express", skill].job_handler
        return handler(db, owner, g.ai_subject, agent, payload, current_app.config, skill), 202
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/workspace")
@owned(schema=ui_workspace.Query)
def ui_dashboard(db, owner, identifier, payload):
    return workspace_request(db, owner, identifier, payload)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections/<uuid:run>/triage")
@owned(schema=ui_workspace.Triage)
def ui_triage(db, owner, identifier, payload, run):
    return workspace_request(db, owner, identifier, payload, run)


def workspace_request(db, owner, identifier, payload, run=None):
    try:
        args = (db, owner, g.ai_subject, repository_profile(db, identifier), current_app.config)
        result = (
            ui_workspace.triage(*args, run, payload)
            if run
            else ui_workspace.workspace(*args, payload, approver())
        )
        return result, 200, {"Cache-Control": "private, no-store"}
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections/<uuid:run>/lessons")
@owned(schema=ui_memory.Request)
def design_lesson(db, owner, identifier, run, payload):
    try:
        return (
            ui_memory.run(
                db,
                owner,
                g.ai_subject,
                repository_profile(db, identifier),
                current_app.config,
                run,
                payload,
                approver(),
            ),
            200,
            {"Cache-Control": "private, no-store"},
        )
    except proposals_ui.Conflict:
        return error(
            409, "lesson_conflict", "Refresh the decision and confirm conflicting guidance."
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections/<uuid:run>/designs")
@owned(schema=proposals_ui.Request)
def design_proposal(db, owner, identifier, run, payload):
    try:
        result = proposals_ui.run(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            current_app.config,
            run,
            payload,
            approver(),
        )
        headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
        if payload.action == "preview":
            headers.update(
                {
                    "Content-Type": "text/html; charset=utf-8",
                    "Content-Security-Policy": proposals_ui.CSP,
                    "Referrer-Policy": "no-referrer",
                }
            )
        elif payload.action == "export":
            headers["Content-Disposition"] = 'attachment; filename="design-handoff.json"'
        return result, 200, headers
    except proposals_ui.Conflict:
        return error(
            409, "design_conflict", "Refresh the design and check the approval and digest."
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/visual")
@owned(schema=visual.Request)
def visual_review(db, owner, identifier, payload):
    try:
        result = visual.run(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            current_app.config,
            payload,
            approver(),
        )
        return result, 200, {"Cache-Control": "private, no-store"}
    except visual.Conflict:
        return error(409, "baseline_conflict", "Refresh the baseline and check candidate results.")
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections/<uuid:run>/screenshots")
@owned(schema=media.Request)
def screenshot(db, owner, identifier, run, payload):
    try:
        result = inspection.screenshot(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            run,
            payload,
            current_app.config,
            g.request_id,
        )
        headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
        if isinstance(result, bytes):
            headers["Content-Type"] = "image/png"
        return result, 200, headers
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections")
@owned(schema=inspection.Submit)
def submit_inspection(db, owner, identifier, payload):
    try:
        value = request.headers.get("X-AI-Workflow")
        try:
            wid = UUID(value) if value else None
        except ValueError:
            raise AgentDenied from None
        with db.transaction():
            if wid:
                linked = ui_monitor.workflow(db, owner, wid)
                if not linked or linked["agent_id"] != identifier:
                    raise AgentDenied
                g.trace_session = linked["session_id"]
                g.trace_workflow = wid
            result = inspection.submit(
                db,
                owner,
                g.ai_subject,
                repository_profile(db, identifier),
                payload,
                current_app.config,
                g.request_id,
            )
            job = db.execute(
                """SELECT ui_workflow_id,artifact->>'request_id' original
                FROM ai_agent_jobs WHERE run_id=%s FOR UPDATE""",
                (result["run_id"],),
            ).fetchone()
            if job["original"] == g.request_id and wid:
                db.execute(
                    "UPDATE ai_agent_jobs SET ui_workflow_id=%s WHERE run_id=%s",
                    (wid, result["run_id"]),
                )
            elif job["ui_workflow_id"] != wid:
                raise AgentDenied
            return result, 202
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections/<uuid:run>/reviews")
@owned(schema=accessibility.Review)
def review_inspection(db, owner, identifier, run, payload):
    return inspection_action(db, owner, identifier, run, "review", payload)


@ai_agent_bp.post("/agents/<identifier>/ui-ux/inspections/<uuid:run>")
@owned(schema=browser.Control)
def control_inspection(db, owner, identifier, run, payload):
    return inspection_action(db, owner, identifier, run, payload.action)


def inspection_action(db, owner, identifier, run, action, review=None):
    try:
        return inspection.control(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            run,
            action,
            current_app.config,
            review,
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/react-node/browser_debug")
@owned(schema=browser.Submit)
@observe_web("browser_debug")
def submit_browser(db, owner, identifier, payload):
    handler = registry.SKILLS["react_express", browser.SKILL].job_handler
    try:
        return handler(
            db, owner, g.ai_subject, repository_profile(db, identifier), payload, current_app.config
        ), 202
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post("/agents/<identifier>/react-node/browser_debug/<uuid:run>")
@owned(schema=browser.Control)
def control_browser(db, owner, identifier, run, payload):
    try:
        return browser.control(
            db,
            owner,
            g.ai_subject,
            repository_profile(db, identifier),
            run,
            payload.action,
            current_app.config,
        )
    except browse.Stale:
        return error(409, "git_stale", "Refresh the project revision.")
    except connections.Unavailable:
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.post(f"/agents/<identifier>/react-node/<any({','.join(react_express.CHANGES)}):skill>")
@owned(schema=change_review.Request)
@observe_web("code_review")
def react_node_changes(db, owner, identifier, payload, skill):
    return inspect_web(db, owner, identifier, payload, skill)


@ai_agent_bp.post("/agents/<identifier>/react-node/profile")
@ai_agent_bp.post(
    f"/agents/<identifier>/react-node/<any({','.join(react_express.ANALYSIS)}):skill>"
)
@owned(schema=web_profile.ProfileRequest)
@observe_web("profile")
def react_node_profile(db, owner, identifier, payload, skill=None):
    return inspect_web(db, owner, identifier, payload, skill)


def inspect_web(db, owner, identifier, payload, skill):
    agent = repository_profile(db, identifier)
    try:
        if skill:
            handler = registry.SKILLS["react_express", skill].analysis_handler
            if not handler:
                raise AgentDenied
            return handler(db, owner, g.ai_subject, agent, payload, current_app.config, skill)
        return web_profile.profile(db, owner, g.ai_subject, agent, payload, current_app.config)
    except browse.Stale:
        return error(409, "git_stale", "The repository revision changed. Refresh the profile.")
    except (connections.Unavailable, browse.Unsupported, browse.Clarify):
        raise AgentDenied from None
    except TimeoutError:
        return error(504, "git_timeout", "Repository inspection timed out.", True)


@ai_agent_bp.get("/agents/<identifier>/git/repositories")
@owned
def git_repositories(db, owner, identifier, cursor, limit):
    agent = repository_profile(db, identifier)
    rows = [
        r
        for r in connections.assigned(db, identifier, g.ai_subject, agent_admin())
        if not cursor or UUID(r["repository_id"]) < cursor
    ][: limit + 1]
    for row in rows:
        row["write_grants"] = [
            skill for skill in row["write_grants"] if approver() and agent.can("git", skill)
        ]
        if "git_stage" not in row["write_grants"]:
            row["staging_branches"] = []
        row["grants"] = [skill for skill in row["grants"] if agent.can("git", skill)]
        row["repository_id"] = UUID(row["repository_id"])
    return collection(rows, limit, "repository_id")


@ai_agent_bp.post("/agents/<identifier>/git/repositories/<any(test,save):operation>")
@owned(schema=connections.Policy)
def configure_repository(db, owner, identifier, operation, payload):
    if not agent_admin():
        raise AgentDenied
    try:
        agent = repository_profile(db, identifier)
        if payload.repository_id and not next(
            connections.assigned(db, identifier, g.ai_subject, True, payload.repository_id), None
        ):
            raise AgentDenied
        adapter = connections.provider(identifier, g.ai_subject, payload)
        result = {"sha": adapter.resolve(payload.branch), "operations": adapter.operations}
        if operation == "save":
            result.update(
                connections.save(db, identifier, owner, payload, agent.skills["git"], adapter)
            )
        return result
    except connections.Unavailable:
        return error(
            400,
            "git_unavailable",
            "Check the approved target, credentials, revision and access policy.",
        )


@ai_agent_bp.post("/agents/<identifier>/git/repositories/read")
@owned(schema=browse.Read)
def git_read(db, owner, identifier, payload):
    agent = repository_profile(db, identifier)
    try:
        return browse.execute(db, agent, g.ai_subject, payload, current_app.config)
    except browse.Stale:
        return error(
            409,
            "git_stale",
            "Snapshot unavailable or changed. Index this ref and repeat the search.",
        )
    except browse.Clarify:
        return error(400, "ambiguous_repository", "Select one repository by ID.")
    except browse.Unsupported:
        return error(400, "unsupported_operation", "Unsupported by this provider.")
    except connections.Unavailable:
        return error(403, "git_unavailable", "Check access, path, revision and read limits.")


def index_access(db, identifier, rid, ref=None, *, sync=False):
    agent = repository_profile(db, identifier)
    item = next(connections.assigned(db, identifier, g.ai_subject, identifier=rid), None)
    required = [indexing.SKILL]
    if sync:
        required.append(synchronization.SKILL)
    if not item or any(not agent.can("git", skill) or skill not in item[2] for skill in required):
        raise AgentDenied
    p, adapter, _ = item
    if (
        ref is not None
        and ref not in p.refs
        or not {"source", "configuration"}.intersection(p.options)
    ):
        raise AgentDenied
    return p, adapter


@ai_agent_bp.get("/agents/<identifier>/git/repositories/<uuid:rid>/index")
@owned
def git_index_status(db, owner, identifier, rid, cursor, limit):
    p, _ = index_access(db, identifier, rid)
    return {"jobs": indexing.status(db, p)}


@ai_agent_bp.post("/agents/<identifier>/git/repositories/<uuid:rid>/index")
@owned(schema=indexing.IndexRequest)
def git_repository_index(db, owner, identifier, rid, payload):
    if not agent_admin():
        raise AgentDenied
    try:
        return indexing.build(
            db,
            rag_options(),
            identifier,
            owner,
            g.request_id,
            payload.ref,
            lambda: index_access(db, identifier, rid, payload.ref),
        )
    except indexing.Busy:
        return error(409, "index_busy", "Repository indexing is already running.")
    except connections.Unavailable:
        return error(
            503, "index_failed", "Index unavailable. Check repository access and job status."
        )


def sync_access(db, identifier, rid, ref, *, scheduled=False):
    if (
        not agent_admin()
        or scheduled
        and not schedule_allowed(g.ai_subject)
        or g.ai_subject not in configured_users(current_app.config["AI_AGENT_TOKEN"] or "")
    ):
        raise AgentDenied
    return index_access(db, identifier, rid, ref, sync=True)


@ai_agent_bp.post("/agents/<identifier>/git/repositories/<uuid:rid>/sync")
@owned(schema=synchronization.Request)
def git_repository_sync(db, owner, identifier, rid, payload):
    def authorize():
        return sync_access(db, identifier, rid, payload.ref, scheduled=payload.action == "schedule")

    p, adapter = authorize()
    try:
        if payload.action == "status":
            result = synchronization.status(db, p, adapter, payload.ref)
            if authorize()[0] != p:
                raise AgentDenied
            return {**result, "can_schedule": schedule_allowed(g.ai_subject)}
        if payload.action == "run":
            return synchronization.run(
                db,
                rag_options(),
                identifier,
                rid,
                payload.ref,
                owner,
                g.request_id,
                authorize,
                refresh=partial(web_refresh, db, owner, identifier, rid, payload.ref),
            )
        return synchronization.configure(db, identifier, p, owner, payload)
    except indexing.Busy:
        return error(409, "sync_busy", "Repository refresh already running.")
    except connections.Unavailable:
        return error(503, "sync_failed", "Refresh incomplete. Check access and sync status.")


@ai_agent_bp.get("/agents/<identifier>/git/<any(lessons,approved):view>")
@owned
def git_lessons(db, owner, identifier, view, cursor, limit):
    agent = git_profile(db, identifier)
    rows = lessons.listing(
        db,
        owner,
        repository_access(),
        agent,
        cursor,
        limit + 1,
        agent_admin() and approver(),
        view == "approved",
    )
    return collection(rows, limit, "lesson_id")


@ai_agent_bp.post("/agents/<identifier>/git/lessons", defaults={"lid": None})
@ai_agent_bp.post("/agents/<identifier>/git/lessons/<uuid:lid>")
@owned
def git_lesson_change(db, owner, identifier, lid, **kwargs):
    if lid and not (agent_admin() and approver()):
        raise AgentDenied
    try:
        payload = (lessons.Decision if lid else lessons.Proposal).model_validate(
            request.get_json(silent=True)
        )
        with db.transaction():
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("profile:" + identifier,)
            )
            agent = git_profile(db, identifier)
            if lid:
                return lessons.decide(db, owner, repository_access(), agent, lid, payload)
            return lessons.propose(db, owner, repository_access(), agent, payload)
    except ValueError:
        return error(
            400, "invalid_lesson", "Choose reviewed, safe evidence and confirm the action."
        )


@ai_agent_bp.post("/git/monitor")
@owned(schema=git_metrics.Query)
def git_monitor(db, owner, payload):
    profiles = [
        a
        for a in assistants(db).values()
        if a.skills.get("git") and (not payload.project or a.id == payload.project)
    ]
    if (payload.project and not profiles) or (payload.view == "overview" and not payload.project):
        raise AgentDenied
    data = git_metrics.report(db, owner, g.ai_subject, profiles, payload, rag_options())
    current = assistants(db)
    if any(current.get(a.id) != a for a in profiles):
        raise AgentDenied
    return data


@ai_agent_bp.post("/agents/<identifier>/react-node/stage")
@owned(schema=staging.Request)
def web_stage(db, owner, identifier, payload):
    if not approver():
        raise AgentDenied
    try:
        return staging.propose(
            db, repository_profile(db, identifier), g.ai_subject, owner, payload, current_app.config
        )
    except actions.INVALID:
        raise AgentDenied from None


@ai_agent_bp.post("/agents/<identifier>/react-node/stage/<uuid:aid>")
@owned(schema=actions.Decision)
def web_stage_decide(db, owner, identifier, aid, payload):
    if not approver():
        raise AgentDenied
    try:
        return staging.decide(
            db,
            repository_profile(db, identifier),
            g.ai_subject,
            owner,
            aid,
            payload,
            current_app.config,
            lambda: assistants(db).get(identifier),
        )
    except actions.INVALID:
        raise AgentDenied from None


@ai_agent_bp.post("/agents/<identifier>/git/actions")
@owned(schema=actions.Proposal)
def git_propose(db, owner, identifier, payload):
    if not approver():
        raise AgentDenied
    try:
        return actions.propose(db, repository_profile(db, identifier), g.ai_subject, owner, payload)
    except actions.INVALID:
        return error(
            409, "git_action_denied", "Check grants, managed branch, source and pending changes."
        )


@ai_agent_bp.post("/agents/<identifier>/git/actions/<uuid:aid>")
@owned(schema=actions.Decision)
def git_decide(db, owner, identifier, aid, payload):
    if not approver():
        raise AgentDenied
    try:
        result = actions.decide(
            db,
            repository_profile(db, identifier),
            g.ai_subject,
            owner,
            aid,
            payload,
            lambda: assistants(db).get(identifier),
        )
        if result["status"] in {"denied", "blocked"}:
            return error(409, "git_action_denied", "Invalid, consumed or blocked action.")
        return result
    except actions.INVALID:
        raise AgentDenied from None


@ai_agent_bp.get("/agents/<identifier>/git/repositories/<uuid:rid>/actions")
@owned
def git_action_history(db, owner, identifier, rid, **kwargs):
    if not approver():
        raise AgentDenied
    return actions.history(db, repository_profile(db, identifier), g.ai_subject, owner, rid)


def record_action(db, owner, identifier, payload, kind, skills, build, *, actor=None):
    key = request.headers.get("Idempotency-Key")
    if not key or invalid_key(key):
        return error(400, "invalid_request", "Supply an idempotency key.")

    def authorize():
        for prefix in ("profile:", "requirement:"):
            db.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
                (prefix + identifier,),
            )
        profile = requirement_access(
            db, actor or owner, identifier, payload.profile_revision, extract=True, skills=skills
        )[1]
        if kind in {
            "answers",
            "readiness",
            "links",
            "change-decisions",
            "case-reviews",
            "verification",
            "handoffs",
        }:
            decision_access(profile)
        if kind == "links":
            trace_resolver(db, owner, identifier).endpoint(payload.model_dump(mode="json"))
        if kind == "reviews":
            decision_access(profile)
            if (
                actor == owner
                or requirement_records.packet_owner(
                    db, identifier, payload.packet, g.ai_subject, actor
                )
                != owner
            ):
                raise AgentDenied
        if kind == "specifications" and payload.reviewer == g.ai_subject:
            raise AgentDenied
        if (
            kind in {"specifications", "baselines", "clarifications", "stories", "changes"}
            and not profile
        ):
            raise AgentDenied
        return profile

    def verify(result, *, replay):
        if kind == "handoffs":
            requirement_handoffs.verify(
                db,
                (owner, identifier),
                payload,
                result,
                partial(trace_resolver, db, owner, identifier),
                current_app.config,
                replay=replay,
            )
            authorize()
        if kind == "verification":
            report, _ = requirement_compliance.compute(
                db, (owner, identifier), payload, trace_resolver(db, owner, identifier)
            )
            if report["digest"] != payload.digest:
                raise chat.Conflict
        if kind == "changes":
            resolver = trace_resolver(db, owner, identifier)
            for node in result["impact"]:
                category, _, key = node.partition("/")
                if category in {"case", "run", "design", "commit"}:
                    resolver.resolve(key)

    return requirement_records.write(
        db,
        (owner, identifier),
        actor or owner,
        kind,
        payload,
        key,
        g.request_id,
        authorize,
        build,
        verify,
    )


def record_read(db, owner, identifier, kind, record_id, skills, *, author=None):
    requirement_access(db, owner, identifier, None, extract=True, skills=skills)
    result = requirement_records.read(db, (author or owner, identifier), kind, record_id)
    requirement_access(
        db, owner, identifier, result["profile_revision"], extract=True, skills=skills
    )
    return result


@ai_agent_bp.post("/agents/<identifier>/requirements/conflicts")
@owned(schema=requirement_conflicts.Analysis)
def analyze_conflicts(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "conflicts",
        requirement_conflicts.SKILLS,
        requirement_records.analyze,
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/conflicts/<uuid:record_id>")
@owned
def conflict_report(db, owner, identifier, record_id, **kwargs):
    return record_read(db, owner, identifier, "conflicts", record_id, requirement_conflicts.SKILLS)


def decision_access(profile):
    if not profile:
        raise AgentDenied
    policy = profile["policy"]
    if (
        policy["decision_owner"] != g.ai_subject
        and policy["stakeholders"][g.ai_subject]["role"] not in policy["review_roles"]
    ):
        raise AgentDenied


@ai_agent_bp.post("/agents/<identifier>/requirements/clarifications")
@owned(schema=requirement_clarifications.Ask)
def ask_requirements(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "clarifications",
        requirement_clarifications.ACCESS,
        partial(requirement_records.ask, request_id=g.request_id),
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/answers")
@owned(schema=requirement_clarifications.Answer)
def answer_requirements(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "answers",
        requirement_clarifications.ACCESS,
        partial(requirement_records.answer, request_id=g.request_id),
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/clarifications/<uuid:record_id>")
@owned
def clarification_history(db, owner, identifier, record_id, **kwargs):
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    record_read(
        db, owner, identifier, "clarifications", record_id, requirement_clarifications.ACCESS
    )
    result = requirement_records.conversation(db, (owner, identifier), record_id)
    requirement_access(
        db,
        owner,
        identifier,
        result["profile_revision"],
        extract=True,
        skills=requirement_clarifications.ACCESS,
    )
    return result


@ai_agent_bp.post("/agents/<identifier>/requirements/specifications")
@owned(schema=requirement_specifications.Generate)
def generate_specification(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "specifications",
        requirement_specifications.ACCESS,
        requirement_records.generate,
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/specifications/<uuid:record_id>")
@owned
def read_specification(db, owner, identifier, record_id, **kwargs):
    skills = requirement_specifications.ACCESS
    requirement_access(db, owner, identifier, None, extract=True, skills=skills)
    author = requirement_records.packet_owner(db, identifier, record_id, g.ai_subject, owner)
    chat.lock(db, f"requirement-sources:{author}:{identifier}")
    return record_read(db, owner, identifier, "specifications", record_id, skills, author=author)


@ai_agent_bp.post("/agents/<identifier>/requirements/reviews")
@owned(schema=requirement_specifications.Review)
def review_specification(db, owner, identifier, payload):
    skills = requirement_specifications.ACCESS
    requirement_access(db, owner, identifier, payload.profile_revision, extract=True, skills=skills)
    author = requirement_records.packet_owner(db, identifier, payload.packet, g.ai_subject, owner)
    return record_action(
        db, author, identifier, payload, "reviews", skills, requirement_records.review, actor=owner
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/baselines")
@owned(schema=requirement_specifications.Freeze)
def freeze_baseline(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "baselines",
        requirement_specifications.ACCESS,
        requirement_records.freeze,
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/<any(baselines,reviews):kind>/<uuid:record_id>")
@owned
def read_requirement_decision(db, owner, identifier, kind, record_id, **kwargs):
    return record_read(db, owner, identifier, kind, record_id, requirement_specifications.ACCESS)


@ai_agent_bp.get("/agents/<identifier>/requirements/specifications/<uuid:packet>/review")
@owned
def specification_decision(db, owner, identifier, packet, **kwargs):
    skills = requirement_specifications.ACCESS
    requirement_access(db, owner, identifier, None, extract=True, skills=skills)
    author = requirement_records.packet_owner(db, identifier, packet, g.ai_subject, owner)
    chat.lock(db, f"requirement-sources:{author}:{identifier}")
    decision = db.execute(
        """SELECT record_id,created_at FROM ai_req_records WHERE owner_id=%s
        AND project=%s AND kind='reviews' AND receipt->>'packet'=%s""",
        (author, identifier, str(packet)),
    ).fetchone()
    if not decision:
        raise documents.MissingDocument
    result = record_read(
        db, owner, identifier, "reviews", decision["record_id"], skills, author=author
    )
    return {**result, "reviewed_at": decision["created_at"].isoformat()}


@ai_agent_bp.post("/agents/<identifier>/requirements/stories")
@owned(schema=requirement_stories.Generate)
def generate_story(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "stories",
        requirement_stories.ACCESS,
        requirement_records.story,
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/readiness")
@owned(schema=requirement_stories.Ready)
def review_story(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "readiness",
        requirement_stories.ACCESS,
        requirement_records.ready,
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/stories/<uuid:record_id>")
@owned
def get_story(db, owner, identifier, record_id, **kwargs):
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    result = record_read(db, owner, identifier, "stories", record_id, requirement_stories.ACCESS)
    state = requirement_records.story_status(
        db, (owner, identifier), record_id, result["profile_revision"]
    )
    return {**result, "state": state}


def trace_resolver(db, owner, identifier):
    agent = requirement_access(
        db, owner, identifier, None, extract=True, skills=requirement_traceability.SKILLS
    )[0]
    return requirement_traceability.Resolver(
        db, (owner, identifier), g.ai_subject, agent, current_app.config
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/links")
@owned(schema=requirement_traceability.Link)
def confirm_requirement_link(db, owner, identifier, payload):
    resolver = trace_resolver(db, owner, identifier)
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "links",
        requirement_traceability.SKILLS,
        partial(requirement_traceability.confirm, resolver=resolver),
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/traceability")
@owned(schema=requirement_traceability.Query)
def trace_requirements(db, owner, identifier, payload):
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    requirement_access(
        db,
        owner,
        identifier,
        payload.profile_revision,
        extract=True,
        skills=requirement_traceability.SKILLS,
    )
    view = requirement_traceability.graph(
        db, (owner, identifier), payload, trace_resolver(db, owner, identifier)
    )
    if view != requirement_traceability.graph(
        db, (owner, identifier), payload, trace_resolver(db, owner, identifier)
    ):
        raise chat.Conflict
    headers = {"Cache-Control": "private, no-store"}
    if payload.export:
        headers["Content-Disposition"] = 'attachment; filename="traceability.json"'
    return {**view, "request_id": g.request_id}, 200, headers


@ai_agent_bp.post("/agents/<identifier>/requirements/changes")
@owned(schema=requirement_changes.Proposal)
def propose_requirement_change(db, owner, identifier, payload):
    resolver = trace_resolver(db, owner, identifier)
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "changes",
        requirement_changes.ACCESS,
        partial(requirement_changes.propose, resolver=resolver),
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/change-decisions")
@owned(schema=requirement_changes.Decision)
def decide_requirement_change(db, owner, identifier, payload):
    resolver = trace_resolver(db, owner, identifier)
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "change-decisions",
        requirement_changes.ACCESS,
        partial(requirement_changes.decide, resolver=resolver),
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/cases")
@owned(schema=requirement_cases.Generate)
def requirement_test_cases(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "cases",
        requirement_cases.ACCESS,
        requirement_cases.generate,
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/case-reviews")
@owned(schema=requirement_cases.Review)
def review_requirement_cases(db, owner, identifier, payload):
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "case-reviews",
        requirement_cases.ACCESS,
        requirement_cases.review,
    )


@ai_agent_bp.get("/agents/<identifier>/requirements/cases/<uuid:record_id>")
@owned
def get_requirement_cases(db, owner, identifier, record_id, **kwargs):
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    plan = record_read(db, owner, identifier, "cases", record_id, requirement_cases.ACCESS)
    status = requirement_records.story_status(
        db, (owner, identifier), plan["story"], plan["profile_revision"]
    )
    if status in {"review_required", "superseded"}:
        return {**plan, "status": "stale"}
    review = db.execute(
        """SELECT receipt FROM ai_req_records WHERE owner_id=%s AND project=%s
        AND kind='case-reviews' AND receipt->>'digest'=%s""",
        (owner, identifier, plan["digest"]),
    ).fetchone()
    if review:
        return {
            **plan,
            "status": "reviewed",
            "planned": review["receipt"]["planned"],
            "review": review["receipt"]["record_id"],
        }
    return plan


@ai_agent_bp.post("/agents/<identifier>/requirements/compliance")
@owned(schema=requirement_compliance.Query)
def requirement_assessment(db, owner, identifier, payload):
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")

    def evaluate():
        requirement_access(
            db,
            owner,
            identifier,
            payload.profile_revision,
            extract=True,
            skills=requirement_compliance.ACCESS,
        )
        return requirement_compliance.compute(
            db, (owner, identifier), payload, trace_resolver(db, owner, identifier)
        )[0]

    report = evaluate()
    decisions = db.execute(
        """SELECT receipt-'members' AS decision,created_at FROM ai_req_records
        WHERE owner_id=%s AND project=%s AND kind='verification' AND receipt->>'digest'=%s
        ORDER BY created_at DESC LIMIT 25""",
        (owner, identifier, report["digest"]),
    ).fetchall()
    if report != evaluate():
        raise chat.Conflict
    return (
        {
            **report,
            "request_id": g.request_id,
            "reviews": [
                {**row["decision"], "time": row["created_at"].isoformat()} for row in decisions
            ],
        },
        200,
        {"Cache-Control": "private, no-store"},
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/verification")
@owned(schema=requirement_compliance.Decision)
def requirement_verification(db, owner, identifier, payload):
    resolver = trace_resolver(db, owner, identifier)
    return record_action(
        db,
        owner,
        identifier,
        payload,
        "verification",
        requirement_compliance.ACCESS,
        partial(requirement_compliance.sign, resolver=resolver),
    )


REQUIREMENT_VIEWS = {
    "drafts": (),
    "specifications": requirement_specifications.ACCESS,
    "baselines": requirement_specifications.ACCESS,
    "reviews": requirement_specifications.ACCESS,
    "clarifications": requirement_clarifications.ACCESS,
    "answers": requirement_clarifications.ACCESS,
    "stories": requirement_stories.ACCESS,
    "cases": requirement_cases.ACCESS,
    "changes": requirement_changes.ACCESS,
    "change-decisions": requirement_changes.ACCESS,
    "conflicts": requirement_conflicts.SKILLS,
}


@ai_agent_bp.post("/agents/<identifier>/requirements/workspace")
@owned(schema=requirement_workspace.Search)
def search_requirement_workspace(db, owner, identifier, payload):
    def authorize():
        return requirement_access(
            db,
            owner,
            identifier,
            payload.profile_revision,
            extract=True,
            skills=REQUIREMENT_VIEWS[payload.kind],
        )

    grant = authorize()
    result = requirement_workspace.search(db, (owner, identifier), g.ai_subject, payload)
    if grant != authorize():
        raise AgentDenied
    return {**result, "request_id": g.request_id}, 200, {"Cache-Control": "private, no-store"}


@ai_agent_bp.get("/agents/<identifier>/requirements/records/<kind>/<uuid:record_id>")
@owned
def requirement_record_detail(db, owner, identifier, kind, record_id, **kwargs):
    if kind not in {"changes", "change-decisions", "answers"}:
        raise documents.MissingDocument
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    row = record_read(db, owner, identifier, kind, record_id, REQUIREMENT_VIEWS[kind])
    if kind == "changes":
        resolver = trace_resolver(db, owner, identifier)
        for node in row["impact"]:
            category, _, key = node.partition("/")
            if category in {"case", "run", "design", "commit"}:
                resolver.resolve(key)
    return row, 200, {"Cache-Control": "private, no-store"}


@ai_agent_bp.post("/agents/<identifier>/requirements/export")
@owned(schema=requirement_workspace.Export)
def export_requirement_workspace(db, owner, identifier, payload):
    chat.lock(db, f"requirement-sources:{owner}:{identifier}")

    def authorize():
        return requirement_access(db, owner, identifier, payload.profile_revision, extract=True)

    grant = authorize()
    snapshot = requirement_workspace.snapshot(
        db, (owner, identifier), payload, grant[1], g.request_id
    )
    content, mime = requirement_workspace.render(snapshot, payload.format)
    if grant != authorize():
        raise AgentDenied
    return (
        content,
        200,
        {
            "Cache-Control": "private, no-store",
            "Content-Type": mime,
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="requirements.{payload.format}"',
        },
    )


@ai_agent_bp.post("/agents/<identifier>/requirements/report")
@owned(schema=requirement_conflicts.Request)
def requirement_report_view(db, owner, identifier, payload):
    def authorize():
        return requirement_access(
            db,
            owner,
            identifier,
            payload.profile_revision,
            extract=True,
            skills=requirement_report.ACCESS,
        )

    chat.lock(db, f"requirement-sources:{owner}:{identifier}")
    grant = authorize()
    deadline = monotonic() + 10
    try:
        result = requirement_report.compute(db, (owner, identifier), payload.profile_revision)
    except TimeoutError:
        return error(504, "report_interrupted", "Retry the report.")
    if monotonic() >= deadline:
        return error(504, "report_expired", "Retry the report.")
    if grant != authorize():
        raise AgentDenied
    return {**result, "request_id": g.request_id}, 200, {"Cache-Control": "private, no-store"}


@ai_agent_bp.post("/agents/<identifier>/requirements/handoffs")
@owned(schema=requirement_handoffs.Review)
def requirement_handoff_view(db, owner, identifier, payload):
    if payload.deadline > datetime.now(UTC) + timedelta(minutes=5):
        return error(400, "invalid_request", "Use a deadline within five minutes.")
    result = record_action(
        db,
        owner,
        identifier,
        payload,
        "handoffs",
        requirement_traceability.SKILLS,
        partial(
            requirement_handoffs.collect,
            resolve=partial(trace_resolver, db, owner, identifier),
            config=current_app.config,
        ),
    )
    if not isinstance(result, dict):
        return result
    return result, 200, {"Cache-Control": "private, no-store"}


@crawl_route("GET", "/sources/<uuid:sid>/website")
@owned
def website_settings(db, owner, sid, **kwargs):
    scope = website_crawl.scope(owner, website_crawl.get(db, owner, sid))
    settings = kb_website.capabilities(scope, g.kb_config)
    previous = db.execute(
        """SELECT website FROM ai_kb_url_jobs WHERE owner_id=%s AND source_id=%s
        AND source_revision=%s AND website IS NOT NULL AND inventory_id IS NULL
        AND schedule_generation IS NULL AND state='succeeded'
        ORDER BY created_at DESC,job_id DESC LIMIT 1""",
        (owner, sid, scope.revision),
    ).fetchone()
    if previous:
        saved = previous["website"]
        if saved["policy"] == kb_website.fingerprint(settings):
            settings["saved"] = {k: v for k, v in saved.items() if k != "policy"}
    return settings


@crawl_route("POST", "/sources/<uuid:sid>/validate")
@owned(schema=kb_website.ValidateSource)
def website_validate(db, owner, sid, payload):
    source = website_crawl.scope(owner, website_crawl.get(db, owner, sid))
    return kb_website.validate_source(source, payload, g.kb_config)


def website_receipt(jid):
    return {"job_id": jid, "status_url": f"/api/ai-agent/website-crawl/jobs/{jid}"}, 202


@crawl_route("POST", "/sources/<uuid:sid>/discover")
@owned(schema=kb_website.Discover)
def website_discover(db, owner, sid, payload):
    s = website_crawl.scope(owner, website_crawl.get(db, owner, sid))
    return website_receipt(
        kb_website.discover(db, s, payload, request.headers.get("Idempotency-Key", ""), g.kb_config)
    )


@crawl_route("GET", "/jobs/<uuid:jid>/inventory")
@owned
def website_inventory(db, owner, jid, cursor, limit):
    kb_website.load(db, owner, jid, g.kb_config)
    rows = db.execute(
        """SELECT position,url,via,parent,depth,outcome,attempts FROM ai_kb_inventory
        WHERE job_id=%s AND position>%s ORDER BY position LIMIT %s""",
        (jid, cursor.int if cursor else 0, limit + 1),
    ).fetchall()
    token = (
        base64.urlsafe_b64encode(UUID(int=rows[limit - 1]["position"]).bytes).decode()
        if len(rows) > limit
        else None
    )
    return {"items": rows[:limit], "next_cursor": token}


@crawl_route("GET", "/jobs/<uuid:jid>/knowledge-pages")
@owned
def website_knowledge_pages(db, owner, jid, cursor, limit):
    rows = kb_coverage.knowledge_pages(
        db, owner, jid, g.kb_config, rag_options(), cursor.int if cursor else 0, limit
    )
    token = (
        base64.urlsafe_b64encode(UUID(int=rows[limit - 1]["position"]).bytes).decode()
        if len(rows) > limit
        else None
    )
    return {"items": rows[:limit], "next_cursor": token}


@crawl_route("POST", "/jobs/<uuid:jid>/selection")
@owned(schema=kb_website.Selection)
def website_preview(db, owner, jid, payload):
    return kb_website.select(db, owner, jid, payload, g.kb_config)


@crawl_route("POST", "/jobs/<uuid:jid>/confirm")
@owned(schema=kb_website.Confirmation)
def website_import(db, owner, jid, payload):
    return website_receipt(
        kb_website.select(
            db, owner, jid, payload, g.kb_config, request.headers.get("Idempotency-Key", "")
        )
    )


@crawl_route("POST", "/jobs/<uuid:jid>/control")
@owned(schema=kb_website.Control)
def website_control(db, owner, jid, payload):
    return serialize(kb_website.control(db, owner, jid, payload.action, g.kb_config))


@crawl_route("GET", "/policy")
@crawl_route("GET", "/policy/audit")
@owned
def policy_list(db, owner, cursor, limit):
    if current_app.config.get("AI_KB_POLICY") != "managed":
        raise research_urls.Denied
    reviewer = kb_policy.admin(current_app.config, g.ai_subject)
    return collection(
        kb_policy.listing(db, owner, reviewer, cursor, limit, request.path.endswith("/audit")),
        limit,
        "id",
    )


@crawl_route("POST", "/policy")
@owned(schema=kb_policy.Proposal)
def policy_request(db, owner, payload):
    return kb_policy.change(
        db, owner, False, current_app.config, payload, request.headers.get("Idempotency-Key", "")
    )


@crawl_route("POST", "/policy/<uuid:rid>")
@owned(schema=kb_policy.Decision)
def policy_decide(db, owner, payload, rid):
    return kb_policy.change(
        db,
        owner,
        kb_policy.admin(current_app.config, g.ai_subject),
        current_app.config,
        payload,
        request.headers.get("Idempotency-Key", ""),
        rid,
    )


@crawl_route("GET", "/sources/<uuid:sid>/coverage")
@owned
def website_coverage(db, owner, sid, cursor, limit):
    result = kb_coverage.report(db, owner, sid, rag_options(), g.kb_config)
    items = [r for r in result["items"] if not cursor or r["position"] > cursor.int]
    result["items"] = items[:limit]
    result["next_cursor"] = (
        base64.urlsafe_b64encode(UUID(int=items[limit - 1]["position"]).bytes).decode()
        if len(items) > limit
        else None
    )
    return result


@crawl_route("PUT", "/sources/<uuid:sid>/website-schedule")
@owned(schema=kb_coverage.Schedule)
def website_schedule(db, owner, sid, payload):
    return kb_coverage.configure(db, owner, sid, payload, g.kb_config)


@crawl_route("POST", "/sources/<uuid:sid>/retire")
@owned(schema=kb_coverage.Retirement)
def website_retire(db, owner, sid, payload):
    return website_receipt(
        kb_coverage.retire(
            db, owner, sid, payload, request.headers.get("Idempotency-Key", ""), g.kb_config
        )
    )

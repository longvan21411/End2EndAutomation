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
from .agents import registry
from .agents.system import planner
from .config import BMFSettings, load_config
from .core.llm import build_client, infer
from .limits import RateLimit
from .rag import decision, ingest, retrieve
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
    documents,
    explorer,
    management,
    memory,
    meter,
    token_report,
    traces,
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
    if request.endpoint != "ai_agent.upload_document":
        request.max_content_length = 128 * 1024
    if request.method in {"POST", "DELETE", "PUT"} or request.endpoint in {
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
            with meter.collect(db, owner, g.request_id, request.endpoint.split(".")[-1]):
                return view(db, owner, **kwargs)
        except AgentDenied:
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
        except documents.MissingDocument:
            return error(404, "not_found", "Document not found.")
        except ingest.InvalidDocument:
            return error(
                400, "invalid_document", "Check file content, format and extraction limits."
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


@ai_agent_bp.get("/agents/management")
@owned
def manage_agents(db, owner, **kwargs):
    return management.describe(
        db, owner, agent_directory(db), g.ai_subject, agent_admin(), repository_access()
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


def session_agent(db, owner, sid):
    row = db.execute(
        "SELECT agent_id,agent_version,configuration_version,playground FROM ai_sessions "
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
        or agent.version != row["agent_version"]
        or (
            row["configuration_version"]
            and row["configuration_version"] != agent.configuration_version
        )
    ):
        raise AgentDenied
    return agent


@ai_agent_bp.get("/agents")
@owned
def agent_catalog(db, owner, **kwargs):
    return management.chat_catalog(db, owner, repository_access(), assistants(db))


@ai_agent_bp.post("/sessions")
@owned(schema=SessionRequest)
def create_session(db, owner, payload):
    agent = assistants(db).get(payload.agent_id)
    if not agent:
        raise AgentDenied
    row = agent_versions.create_session(db, owner, payload.title, agent)
    g.trace_session = row["session_id"]
    return serialize(row), 201


@ai_agent_bp.get("/sessions")
@owned
def list_sessions(db, owner, cursor, limit):
    return collection(chat.sessions(db, owner, cursor, limit + 1), limit, "session_id")


@ai_agent_bp.get("/sessions/<uuid:sid>")
@owned
def get_session(db, owner, sid, cursor, limit):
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


@ai_agent_bp.post("/agents/playground")
@owned(schema=management.Playground)
def playground(db, owner, payload):
    if not agent_admin():
        raise AgentDenied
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
        session = agent_versions.create_session(db, owner, "Playground · " + agent.name, agent)
        sid = session["session_id"]
        db.execute("UPDATE ai_sessions SET playground=true WHERE session_id=%s", (sid,))
        turn = ChatRequest(session_id=sid, message=payload.prompt)
        row, _ = store.begin(db, owner, turn, key)

    # Only this authenticated request may execute the validated draft. No action,
    # scheduling, follow-up turn or background retry can use a stored snapshot.
    evidence = {}
    response = advance(db, row, turn, playground_agent=agent, evidence=evidence)
    result = {
        "workflow_id": row["workflow_id"],
        "session_id": sid,
        "configuration_version": agent.configuration_version,
        "elapsed_ms": round((monotonic() - started) * 1000),
        "evidence": list(evidence.values()),
    }
    if isinstance(response, tuple) and "error" in response[0]:
        db.execute(
            "UPDATE ai_workflows SET status='failed',draft=NULL,updated_at=now() "
            "WHERE workflow_id=%s AND status='running'",
            (row["workflow_id"],),
        )
        result["failure"] = response[0]["error"]["message"]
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
    if payload.scheduled_for:
        if not key or payload.scheduled_for > datetime.now(UTC) + timedelta(days=7):
            return error(
                400, "invalid_schedule", "Supply an idempotency key and a time within seven days."
            )
        require_specialist(agent, payload, chat.history(db, owner, payload.session_id))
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


def advance(db, row, payload=None, *, background=False, playground_agent=None, evidence=None):
    from .tools.registry import permissions

    if not background:
        traces.started(row)

    if row["status"] != "running":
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
    if not agent.permits(payload):
        raise AgentDenied
    repo = agent.can("research", "repository") and repository_access()
    history = chat.history(db, owner, sid)
    if background:
        if not row["scheduled_for"] or item:
            raise AgentDenied
        require_specialist(agent, payload, history)
    payload = effective_payload(agent, payload)

    def lookup(source, query):
        if source != "documents" and source not in agent.sources:
            return []
        if source == "documents" and "knowledge" not in agent.sources:
            source = "repository"
        if agent.id != "general" and not agent.documents:
            return []
        if source in decision.PERSONAL:
            return memory.recall(db, rag_options(), owner, source, query, payload.top_k)
        matches = retrieve.search(
            db,
            rag_options(),
            owner,
            repo,
            query,
            payload.top_k,
            source,
            documents=None if agent.id == "general" else set(agent.documents),
        )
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


@ai_agent_bp.post("/documents")
@owned
def upload_document(db, owner):
    if request.mimetype != "multipart/form-data":
        return error(415, "unsupported_media_type", "Send a multipart file.")
    request.max_form_parts = 4
    request.max_content_length = ingest.MAX_BYTES + 65536
    try:
        if (
            request.form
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
        if not source.lower().endswith((".md", ".txt", ".pdf")):
            return error(415, "unsupported_media_type", "Use PDF, Markdown or text.")
        data = upload.read(ingest.MAX_BYTES + 1)
    except RequestEntityTooLarge:
        return error(413, "too_large", "Maximum file size is 20 MiB.")
    if len(data) > ingest.MAX_BYTES:
        return error(413, "too_large", "Maximum file size is 20 MiB.")
    row, code = documents.index(db, rag_options(), owner, source, data)
    return serialize(documents.with_preview(db, row)), code


@ai_agent_bp.get("/documents")
@owned
def list_documents(db, owner, cursor, limit):
    rows = documents.listing(db, owner, repository_access(), cursor, limit + 1)
    profiles = assistants(db)
    for row in rows:
        assigned = [
            a
            for a in profiles.values()
            if row["document_id"] in a.documents and row["scope"] in a.sources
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

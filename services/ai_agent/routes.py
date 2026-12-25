import base64
import hmac
import json
from functools import partial, wraps
from uuid import UUID

import psycopg
from flask import Blueprint, current_app, g, request
from pydantic import ValidationError
from werkzeug.exceptions import RequestEntityTooLarge

from observability import ai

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
from .storage import chat, documents, memory
from .storage.database import connect
from .workflows import graph, review, store

ai_agent_bp = Blueprint("ai_agent", __name__, url_prefix="/api/ai-agent")


@ai_agent_bp.record_once
def configure(state):
    for key, value in load_config().items():
        state.app.config.setdefault(key, value)
    state.app.extensions["ai_limit"] = RateLimit(state.app.config["AI_REQUESTS_PER_MINUTE"])


def error(status, code, message, retryable=False):
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": g.request_id,
            "retryable": retryable,
        }
    }, status


@ai_agent_bp.before_request
def authenticate():
    shared = current_app.config["AI_AGENT_TOKEN"] or ""
    try:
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
    except (ValueError, TypeError):
        return error(503, "auth_unconfigured", "Check AI user credentials.")
    if not shared.strip() and not users:
        return error(503, "auth_unconfigured", "AI service access is not configured.")
    auth = request.authorization
    if auth and auth.type == "bearer" and auth.token:
        supplied = auth.token.encode()
        for subject, token in users.items():
            if hmac.compare_digest(supplied, token.encode()):
                g.ai_subject = subject
                return
        if shared.strip() and hmac.compare_digest(supplied, shared.encode()):
            return
    body, status = error(401, "unauthorized", "A valid bearer token is required.")
    return body, status, {"WWW-Authenticate": "Bearer"}


@ai_agent_bp.before_request
def limits():
    if request.endpoint != "ai_agent.upload_document":
        request.max_content_length = 128 * 1024
    if request.method in {"POST", "DELETE", "PUT"} or request.endpoint == "ai_agent.mcp_listing":
        wait = current_app.extensions["ai_limit"].check(g.get("ai_subject"))
        if wait:
            body, status = error(429, "rate_limit", "Too many requests. Retry later.", True)
            return body, status, {"Retry-After": str(wait)}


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


def invoke(prompt, history=(), *, allowed=None, grounded=False):
    config = settings()
    if config is None:
        return error(503, "bmf_unconfigured", "Check the BMF configuration.")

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
            with connect(current_app.config["AI_DATABASE"]) as db:
                return view(db, chat.principal(db, g.ai_subject), **kwargs)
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


@ai_agent_bp.post("/sessions")
@owned(schema=SessionRequest)
def create_session(db, owner, payload):
    return serialize(chat.create(db, owner, payload.title)), 201


@ai_agent_bp.get("/sessions")
@owned
def list_sessions(db, owner, cursor, limit):
    return collection(chat.sessions(db, owner, cursor, limit + 1), limit, "session_id")


@ai_agent_bp.get("/sessions/<uuid:sid>")
@owned
def get_session(db, owner, sid, cursor, limit):
    result = serialize(chat.session(db, owner, sid))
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
    row, reply = store.begin(db, owner, payload, key)
    if row is None:
        return completed(db, owner, payload.session_id, reply, None)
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


def advance(db, row, payload=None):
    from .tools.registry import permissions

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

    def lookup(source, query):
        if source in decision.PERSONAL:
            return memory.recall(db, rag_options(), owner, source, query, payload.top_k)
        return retrieve.search(
            db, rag_options(), owner, repository_access(), query, payload.top_k, source
        )

    try:
        row = graph.run(
            db,
            row,
            payload,
            chat.history(db, owner, sid),
            lookup,
            invoke,
            allowed,
            repository_access(),
            current_app._get_current_object(),
        )
    except graph.InferenceFailure as exc:
        body, status = exc.response
        body["error"]["workflow_id"] = row["workflow_id"]
        if row["attempts"] + 1 >= graph.MAX_ATTEMPTS:
            body["error"]["retryable"] = False
        return body, status
    return workflow_result(db, row)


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
    result = {k: row[k] for k in ("workflow_id", "session_id", "status", "step", "attempts")}
    result["issues"] = []
    if row["status"] == "awaiting_approval":
        result["pending_action"] = review.public(review.action(db, wid))
    elif row["status"] == "completed":
        result["result"] = workflow_result(db, row)
        result["issues"] = result["result"]["issues"]
    elif row["status"] == "failed":
        result["issues"] = [{"code": "retry_limit"}]
    return result


@ai_agent_bp.get("/workflows/<uuid:wid>/history")
@owned
def workflow_history(db, owner, wid, cursor, limit):
    return collection(store.history(db, owner, wid, cursor, limit + 1), limit, "event_id")


@ai_agent_bp.post("/workflows/<uuid:wid>/retry")
@owned
def retry_workflow(db, owner, wid):
    row = store.locked(db, owner, wid)
    if row["status"] != "running" or request.content_length:
        raise chat.Conflict
    return advance(db, row)


@ai_agent_bp.post("/workflows/<uuid:wid>/approve", defaults={"choice": "approve"})
@ai_agent_bp.post("/workflows/<uuid:wid>/reject", defaults={"choice": "reject"})
@owned(schema=DecisionRequest)
def decide_workflow(db, owner, wid, choice, payload):
    from time import monotonic

    if not approver():
        return error(403, "forbidden", "Approver permission is required.")
    row = store.locked(db, owner, wid)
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
    return serialize(row), code


@ai_agent_bp.get("/documents")
@owned
def list_documents(db, owner, cursor, limit):
    rows = documents.listing(db, owner, repository_access(), cursor, limit + 1)
    return collection(rows, limit, "document_id")


@ai_agent_bp.get("/documents/<uuid:did>")
@owned
def document_detail(db, owner, did, **kwargs):
    return serialize(documents.detail(db, owner, repository_access(), did))


@ai_agent_bp.post("/documents/<uuid:did>/reindex")
@owned
def reindex_document(db, owner, did):
    if request.content_length:
        raise ingest.InvalidDocument
    return serialize(documents.reindex(db, rag_options(), owner, did))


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

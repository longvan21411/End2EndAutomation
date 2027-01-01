"""An owner-scoped timeline of actual access records, saved messages and graph events."""

from ..workflows import store


def event_level(event):
    outcome = event["outcome"]
    if outcome == "error":
        return "ERROR"
    if outcome in {"pending", "approve", "reject"}:
        return "INFO"
    if outcome in {"ok", "partial"}:
        return "INFO" if event["step"] == "respond" else "DEBUG"
    return "UNKNOWN"


def timeline(db, workflow):
    owner, wid = workflow["owner_id"], workflow["workflow_id"]
    records = db.execute(
        """SELECT created_at,level,message,request_id,status_code,duration_ms,error_code
        FROM ai_prompt_logs WHERE owner_id=%s AND workflow_id=%s
        ORDER BY created_at DESC LIMIT 200""",
        (owner, wid),
    ).fetchall()
    for record in records:
        record["source"] = "Flask"
    # The rolling feed also contains pending requests and pre-migration metadata.
    previous = db.execute(
        """SELECT t.created_at,t.request_id,t.path,t.status_code,t.duration_ms
           FROM ai_request_traces t
           WHERE t.owner_id=%s AND t.workflow_id=%s AND t.method='POST'
           AND NOT EXISTS (SELECT 1 FROM ai_prompt_logs l WHERE l.request_id=t.request_id)""",
        (owner, wid),
    ).fetchall()
    for trace in previous:
        status = trace["status_code"]
        records.append(
            {
                **trace,
                "level": "UNKNOWN" if status is not None else "INFO",
                "source": "Request trace",
                "message": f"POST {trace['path']} · {status if status is not None else 'Started'}",
            }
        )
    messages = db.execute(
        """SELECT created_at,role FROM ai_messages
           WHERE owner_id=%s AND session_id=%s AND sequence IN (%s,%s)""",
        (owner, workflow["session_id"], workflow["sequence"], workflow["sequence"] + 1),
    ).fetchall()
    for msg in messages:
        records.append(
            {
                "created_at": msg["created_at"],
                "level": "INFO",
                "source": "PostgreSQL",
                "message": "Prompt saved" if msg["role"] == "user" else "Reply saved",
            }
        )
    for event in store.history(db, owner, wid, None, 100):
        output = (event.get("agent_io") or {}).get("output", {})
        detail = ""
        if event["role"] in ("git", "react_express") or output.get("provider_calls"):
            detail = f" · {output.get('skill', 'verification')}"
            detail += f" · attempt {output.get('attempt', '—')}"
            detail += f" · {output.get('result', event['outcome'])}"
            if output.get("provider_calls"):
                detail += f" · {output['provider']} calls {output['provider_calls']}"
                detail += f" · {output['provider_ms']} ms"
            if output.get("index_job"):
                detail += " · index " + output["index_job"]
        records.append(
            {
                **event,
                "level": event_level(event),
                "source": "LangGraph",
                "message": f"{event['role']} · {event['step']} · {event['outcome']}" + detail,
            }
        )
    return sorted(records, key=lambda record: record["created_at"])

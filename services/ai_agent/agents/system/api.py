"""Check Flask service probes."""

from uuid import uuid4

import httpx

from observability import ai

from ...tools import registry
from .reviewer import review_calls

PROBES = {
    "health": ("/healthz", "healthy"),
    "liveness": ("/livez", "alive"),
    "readiness": ("/readyz", "ready"),
}


def read_probe(app, path):
    # Dispatch a fresh, credential-free WSGI request to the running application.
    with httpx.Client(transport=httpx.WSGITransport(app=app), trust_env=False) as http:
        response = http.get("http://localhost" + path)
        body = response.json()
        return response.status_code, body.get("status") if isinstance(body, dict) else None


def api(app, probes, allowed):
    calls = []
    for name in probes:
        path, expected = PROBES[name]
        call = {"name": name, "call_id": str(uuid4()), "status": "denied", "result": None}
        if name in allowed:
            try:
                code, status = registry.run_bounded(read_probe, {"app": app, "path": path})
                call.update(
                    status="ok",
                    result={"code": code, "status": status if status == expected else None},
                )
            except TimeoutError:
                call["status"] = "timeout"
            except Exception:
                call["status"] = "failed"
        checked = review_calls([call], allowed)[0]
        ai.TOOLS.labels(name, checked["status"]).inc()
        calls.append(checked)
    return calls


DEPENDENCIES = ["Flask health routes", "Tool registry", "Reviewer"]
VERSION = 1
SKILLS = set(PROBES)

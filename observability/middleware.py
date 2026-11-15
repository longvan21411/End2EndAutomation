import logging
import time
import uuid

from flask import g, request

from observability.metrics import (
    HTTP_ACTIVE_REQUESTS,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
)

logger = logging.getLogger("observability.access")


def init_middleware(app):
    """Registers correlation ID and metrics collection hooks on Flask app."""

    @app.before_request
    def before_request_hook():
        # 1. Resolve or generate correlation request ID
        request_id = request.headers.get("X-Request-ID")
        if not request_id:
            request_id = f"req-{uuid.uuid4().hex[:16]}"

        g.request_id = request_id
        g.start_time = time.time()

        # 2. Track active request gauge
        HTTP_ACTIVE_REQUESTS.inc()

    @app.after_request
    def after_request_hook(response):
        # 1. Inject correlation header in response
        request_id = getattr(g, "request_id", "-")
        response.headers["X-Request-ID"] = request_id

        # 2. Calculate duration
        start_time = getattr(g, "start_time", None)
        duration_sec = (time.time() - start_time) if start_time else 0.0

        # Decrement active requests
        HTTP_ACTIVE_REQUESTS.dec()

        # 3. Normalize endpoint name for metric labeling
        endpoint = request.endpoint or request.path
        status_code = str(response.status_code)

        # 4. Record Prometheus metrics (skip /metrics itself to avoid recursion)
        if request.path != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                endpoint=endpoint,
                status=status_code,
            ).inc()

            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                endpoint=endpoint,
            ).observe(duration_sec)

        # 5. Emit structured access log
        extra = {
            "extra_fields": {
                "event": "http_request",
                "method": request.method,
                "path": request.path,
                "status_code": response.status_code,
                "duration_ms": round(duration_sec * 1000, 2),
                "remote_addr": request.remote_addr,
            }
        }
        ms = round(duration_sec * 1000, 2)
        logger.info(
            f"{request.method} {request.path} {response.status_code} ({ms}ms)",
            extra=extra,
        )

        return response

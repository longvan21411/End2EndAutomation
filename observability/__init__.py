import os
import platform
import time
from datetime import UTC, datetime

from flask import Blueprint, jsonify

from observability.logging import configure_logging
from observability.metrics import (
    FINQ_ANALYSES_TOTAL,
    NEWT_AI_INFERENCES_TOTAL,
    metrics_endpoint_response,
)
from observability.middleware import init_middleware

observability_bp = Blueprint("observability", __name__)
START_TIME = time.time()


@observability_bp.route("/metrics", methods=["GET"])
def metrics():
    """Prometheus telemetry scraping endpoint."""
    return metrics_endpoint_response()


@observability_bp.route("/health", methods=["GET"])
@observability_bp.route("/healthz", methods=["GET"])
def health_composite():
    """Operational health probe reporting uptime, microservice status & diagnostics."""
    uptime = round(time.time() - START_TIME, 2)
    return (
        jsonify(
            {
                "status": "healthy",
                "service": "end2end-automation",
                "timestamp": datetime.now(UTC).isoformat(),
                "uptime_seconds": uptime,
                "version": "1.0.0",
                "services": {
                    "newt_ai": "healthy",
                    "finq": "healthy",
                    "items": "healthy",
                },
                "diagnostics": {
                    "pid": os.getpid(),
                    "python_version": platform.python_version(),
                    "system": platform.system(),
                    "architecture": platform.machine(),
                },
            }
        ),
        200,
    )


@observability_bp.route("/livez", methods=["GET"])
def liveness_probe():
    """Kubernetes / Container liveness probe."""
    return jsonify({"status": "alive"}), 200


@observability_bp.route("/readyz", methods=["GET"])
def readiness_probe():
    """Kubernetes / Container readiness probe."""
    return jsonify({"status": "ready", "ready": True}), 200


def setup_observability(app):
    """Initializes full Operations & Observability stack on Flask application."""
    configure_logging()
    init_middleware(app)
    app.register_blueprint(observability_bp)
    return app


__all__ = [
    "setup_observability",
    "NEWT_AI_INFERENCES_TOTAL",
    "FINQ_ANALYSES_TOTAL",
]

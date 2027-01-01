import os

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
    multiprocess,
)

# Application metadata info
APP_INFO = Info("app", "End2EndAutomation application metadata")
APP_INFO.info({"version": "1.0.0", "service": "End2EndAutomation Platform"})

# HTTP request counters and duration histograms
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total count of HTTP requests handled by the platform",
    ["method", "endpoint", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

HTTP_ACTIVE_REQUESTS = Gauge(
    "http_requests_in_progress",
    "Current number of concurrent active HTTP requests",
    multiprocess_mode="livesum",
)

# Microservice business metrics
NEWT_AI_INFERENCES_TOTAL = Counter(
    "newt_ai_inferences_total",
    "Total count of model inferences requested from Newt AI",
    ["model"],
)

FINQ_ANALYSES_TOTAL = Counter(
    "finq_analyses_total",
    "Total count of financial analyses executed by FinQ",
    ["asset", "recommendation"],
)


def metrics_endpoint_response():
    """Generates Prometheus text format response for /metrics endpoint."""
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        registry.register(APP_INFO)
        content = generate_latest(registry)
    else:
        content = generate_latest()
    return content, 200, {"Content-Type": CONTENT_TYPE_LATEST}

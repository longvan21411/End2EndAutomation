import json
import logging
import sys
from datetime import UTC, datetime


class JSONFormatter(logging.Formatter):
    """Custom logging formatter outputting standard JSON for operations & observability."""

    def format(self, record):
        from flask import g, has_request_context

        log_data = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Inject request_id if within request context
        if has_request_context() and hasattr(g, "request_id"):
            log_data["request_id"] = g.request_id
        else:
            log_data["request_id"] = "-"

        # Inject exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Merge extra structured attributes if provided
        if hasattr(record, "extra_fields") and isinstance(record.extra_fields, dict):
            log_data.update(record.extra_fields)

        return json.dumps(log_data)


def configure_logging(level=logging.INFO):
    """Configures structured JSON logging on root logger."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Remove existing handlers to avoid duplicate output
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    root_logger.addHandler(handler)

    # Silence noisy werkzeug logs in debug mode
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    for name in ("httpx", "httpx2", "httpcore", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    return root_logger

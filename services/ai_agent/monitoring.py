"""Independent, authenticated workspace checks. Never return dependency exceptions."""

from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic

import httpx2 as httpx
import psycopg
from pydantic import ValidationError

from .rag import embeddings, ingest


def measure(check):
    start = monotonic()
    try:
        state = check()
    except (httpx.TimeoutException, TimeoutError):
        state = "timeout"
    except ValidationError:
        state = "unconfigured"
    except (OSError, ValueError, httpx.HTTPError, psycopg.Error):
        state = "failed"
    return {"state": state, "ms": round((monotonic() - start) * 1000, 1)}


def heartbeat(options):
    response = httpx.get(
        f"http://{options.host}:{options.port}/api/v2/heartbeat", timeout=3, trust_env=False
    )
    response.raise_for_status()
    body = response.json()
    if isinstance(body, dict) and type(body.get("nanosecond heartbeat")) is int:
        return "healthy"
    return "failed"


@lru_cache(maxsize=1)
def valid_archive(path, signature):
    # Avoid hashing the same large file on every poll. Recheck after replacement or edits.
    return embeddings.verified(path)


def minilm():
    path = embeddings.archive_path()
    try:
        info = path.stat()
    except FileNotFoundError:
        return "missing"
    signature = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return "verified" if valid_archive(path, signature) else "invalid"


def documents(directory):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryFile(dir=directory) as probe:
        probe.write(b"ok")
        probe.seek(0)
        return "healthy" if probe.read() == b"ok" else "failed"


def snapshot(postgres, rag, configured):
    checks = {
        "postgresql": measure(postgres),
        "chroma": measure(lambda: heartbeat(ingest.Options.model_validate(rag))),
        "documents": measure(lambda: documents(Path(rag["directory"]))),
        "minilm": measure(minilm),
        "bmf": {"state": "untested" if configured else "unconfigured", "ms": None},
    }
    return {"checks": checks, "checked_at": datetime.now(UTC).isoformat()}

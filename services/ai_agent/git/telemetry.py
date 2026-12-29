"""Bounded per-node counters. Never retain paths, URLs, credentials or source text."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import monotonic

_current = ContextVar("git_attempt", default=None)


@contextmanager
def capture(attempt):
    data = {"attempt": attempt, "provider_calls": 0, "provider_errors": 0, "provider_ms": 0}
    token = _current.set(data)
    try:
        yield data
    finally:
        _current.reset(token)


def note(**fields):
    current = _current.get()
    if current is not None:
        current.update(fields)


def provider_call(fn):
    @wraps(fn)
    def wrapper(self, *args, **kwargs):
        data = _current.get()
        if data is None:
            return fn(self, *args, **kwargs)
        start = monotonic()
        data["provider"] = type(self).__name__
        data["provider_calls"] += 1
        try:
            return fn(self, *args, **kwargs)
        except Exception:
            data["provider_errors"] += 1
            raise
        finally:
            data["provider_ms"] += round((monotonic() - start) * 1000)

    return wrapper

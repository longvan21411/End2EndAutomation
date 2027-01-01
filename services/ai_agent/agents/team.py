"""Compatibility exports for callers using the original team API."""

from .system.api import PROBES, api
from .system.planner import plan
from .system.research import digest, research
from .system.response import CLARIFY, respond
from .system.reviewer import review_calls, verify
from .system.tool import lookup_tool

__all__ = [
    "PROBES",
    "api",
    "plan",
    "digest",
    "research",
    "CLARIFY",
    "respond",
    "review_calls",
    "verify",
    "lookup_tool",
]

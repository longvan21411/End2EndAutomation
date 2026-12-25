"""Bound memory and expensive authenticated calls within each application worker."""

from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class RateLimit:
    def __init__(self, limit):
        if not 1 <= limit <= 10000:
            raise ValueError("AI_REQUESTS_PER_MINUTE must be between 1 and 10000")
        self.limit = limit
        self.windows = {}
        self.lock = Lock()

    def check(self, subject):
        # Only configured subjects (or the shared identity) become keys.
        with self.lock:
            now = monotonic()
            window = self.windows.setdefault(subject, deque())
            while window and window[0] <= now - 60:
                window.popleft()
            if len(window) >= self.limit:
                return ceil(window[0] + 60 - now)
            window.append(now)
            return 0

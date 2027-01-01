"""Container-local worker heartbeat with a standard-library probe."""

from pathlib import Path
from time import monotonic

PULSE = Path("/tmp/kb-worker-heartbeat")


def pulse(busy=False):
    # Ten minutes of lease renewal plus one final lease.
    PULSE.write_text(str(monotonic() + (660 if busy else 30)))


def healthy():
    try:
        return monotonic() < float(PULSE.read_text())
    except (OSError, ValueError):
        return False


if __name__ == "__main__":
    raise SystemExit(0 if healthy() else 1)

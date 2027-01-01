"""Supervised single-consumer import worker. Stop claiming work on SIGTERM."""

import logging
import signal
from threading import Event

import psycopg

from .kb_worker_health import PULSE, pulse
from .storage.kb_jobs import run_one


def serve(app, stop):
    PULSE.unlink(missing_ok=True)
    with app.app_context():
        while not stop.is_set():
            try:
                worked = run_one(app.config, on_claim=lambda: pulse(busy=True))
                pulse()
                if not worked:
                    stop.wait(1)
            except psycopg.Error:
                PULSE.unlink(missing_ok=True)
                logging.warning("URL import store unavailable, retrying")
                stop.wait(5)


if __name__ == "__main__":
    from app import app

    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    serve(app, stop)

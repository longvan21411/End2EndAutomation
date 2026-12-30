"""Reap expired jobs and claim at most one approved browser run."""

from .config import load_config
from .runner import browser, inspection
from .storage.database import connect

if __name__ == "__main__":
    config = load_config()
    with connect(config["AI_DATABASE"]) as db:
        if not inspection.work(db, config):
            browser.work(db, config)

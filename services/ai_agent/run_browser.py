"""Reap expired jobs and claim at most one approved browser run."""

from .config import load_config
from .runner.browser import work
from .storage.database import connect

if __name__ == "__main__":
    config = load_config()
    with connect(config["AI_DATABASE"]) as db:
        work(db, config)

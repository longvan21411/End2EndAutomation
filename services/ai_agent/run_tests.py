"""Reap expired jobs and claim one isolated verification job."""

from .config import load_config
from .runner.suites import work
from .storage.database import connect

if __name__ == "__main__":
    config = load_config()
    with connect(config["AI_DATABASE"]) as db:
        work(db, config)

"""Report directory differences without changing approvals or contacting a publisher."""

from .storage import database, kb_policy

if __name__ == "__main__":
    from app import app

    with database.connect(app.config["AI_DATABASE"]) as db:
        print(kb_policy.compare(db, app.config))

"""Run via stdin inside the isolated candidate, with the external worker stopped."""

import json
import sys
from unittest.mock import patch

from app import app
from services.ai_agent import sync_research
from services.ai_agent.rag import ingest
from services.ai_agent.storage import database, documents, kb_jobs, research_urls

ROOT = "https://release.example.org/docs/"
API = "/api/ai-agent/website-crawl/sources"
PAGES = {
    ROOT + "allowed": b"<h1>Azure compass alignment manual</h1>",
    ROOT + "revoked": b"<h1>Violet tulip field manual</h1>",
}


def seed(client):
    def post(path, payload):
        r = client.post(
            path,
            json=payload,
            headers={"Idempotency-Key": payload.get("name", "release-" + path.split("/")[-2])},
        )
        assert r.status_code in (200, 201, 202), r.status_code
        return r.json

    for name in ("allowed", "revoked"):
        path = API + "/" + post(API, {"name": name, "url": ROOT + name})["id"]
        token = post(path + "/preview", {"expected_revision": 1})
        receipt = post(
            path + "/import", {"expected_revision": 1, "preview_id": token["preview_id"]}
        )
        assert kb_jobs.run_one(app.config)
        assert client.get(receipt["status_url"]).json["state"] == "succeeded"
        if name == "revoked":
            assert client.delete(path, headers={"If-Match": '"1"'}).status_code == 200
        else:
            settings = {
                "enabled": True,
                "auto_update": False,
                "expected_revision": 1,
                "interval_minutes": 60,
            }
            assert client.put(path + "/schedule", json=settings).status_code == 200


def exercise(mode):
    assert app.config["AI_RESEARCH_URL_ROOTS"] == ROOT
    client = app.test_client()
    token = json.loads(app.config["AI_AGENT_USER_TOKENS"])["tester"]
    client.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + token
    with (
        app.app_context(),
        patch.object(research_urls, "fetch", side_effect=lambda url, kind: PAGES[url]) as fetch,
    ):
        if mode == "seed":
            seed(client)
        options = ingest.Options.model_validate(app.config["AI_RAG"])
        with database.connect(app.config["AI_DATABASE"]) as db:
            rows = db.execute(
                "SELECT * FROM ai_documents WHERE kb_source_id IS NOT NULL"
            ).fetchall()
            assert len(rows) == 2
            for row in rows:
                assert row["revision"] == 1
                assert row["content_hash"] == ingest.digest(PAGES[row["source"]])
                assert documents.intact(db, options, row)
            assert (
                db.execute("""UPDATE ai_research_sync SET next_check=now()
                WHERE managed_source IS NOT NULL""").rowcount
                == 1
            )
        fetch.reset_mock()
        assert sync_research.run_due(app)["current"] == 1
        fetch.assert_called_once_with(ROOT + "allowed", "html")
    print("PASS managed originals, vectors and scheduled read", mode)


if __name__ == "__main__":
    exercise(sys.argv[1])

import json
import os
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from app import app
from services.ai_agent.agents import project_builds as builds
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_code import IndexedFixture
from tests.test_cfw_knowledge import Corpus

ACTIONS = ["repository.read", "sources.search", "sources.publish", "builds.read"]
ART = "sha256:" + "b" * 64
TIME = "2026-01-01T00:00:00Z"
END = "2099-01-01T00:00:00Z"


def manifest(snapshot):
    observation = {
        "environment": "qa",
        "commit": snapshot["commit"],
        "artifact": ART,
        "status": "passed",
        "approval": "ops",
        "observed_at": TIME,
    }
    run = {
        "run_id": "first",
        "version": "1",
        "status": "passed",
        "built_at": TIME,
        "artifact": ART,
        "stages": [
            {"name": "compile", "status": "passed", "inputs": ["src"], "outputs": ["image"]},
            {"name": "optional", "status": "skipped", "inputs": [], "outputs": []},
        ],
        "promotions": [observation],
        "deployments": [observation],
    }
    return dict(
        **snapshot,
        pipeline="release",
        issuer="fixture",
        verified_at=TIME,
        expires_at=END,
        runs=[run, {**run, "run_id": "retry", "artifact": "sha256:" + "c" * 64}],
    )


class Checks(unittest.TestCase):
    def test_matching(self):
        snap = {"repository_id": str(uuid4()), "ref": "main", "commit": "a" * 40}
        data = manifest(snap)
        q = builds.Inspect(
            configuration_version="d" * 64,
            snapshot=snap,
            pipeline={"document_id": str(uuid4()), "binding_revision": 1},
            run_id="first",
            environment="qa",
        )

        def result():
            return builds.project(builds.Inventory.model_validate_json(json.dumps(data)), q, {})

        self.assertEqual(result()["items"][1]["status"], "skipped")
        self.assertEqual(result()["deployment"]["approval"], "ops")
        for status in ["cancelled", "missing", "failed"]:
            data["runs"][0]["deployments"][0]["status"] = status
            self.assertEqual(result()["deployment"]["status"], status)
        q.environment = "prod"
        self.assertIsNone(result()["deployment"])
        data["runs"][0]["logs"] = "private"
        with self.assertRaises(ValueError):
            result()


class BuildFixture(IndexedFixture):
    extra_git_skills = ("git_repository_tree",)
    upload = Corpus.upload
    withdraw = Corpus.withdraw

    def publish(self, data, actions=ACTIONS, category="build"):
        doc = self.upload(json.dumps(data).encode(), uuid4().hex + ".md")
        self.did = doc["document_id"]
        self.addCleanup(self.client.delete, BASE + "/documents/" + self.did, headers=ALICE)
        skills = {**self.agent.skills, "cicd": ["pipeline_review"]}
        docs = [*(self.agent.documents or []), UUID(self.did)]
        self.agent = self.agent.model_copy(update={"skills": skills, "documents": docs})
        self.version = self.agent.configuration_version
        from services.ai_agent.agents.registry import FLEAT

        app.config["AI_USER_AGENTS"] = json.dumps(
            [self.agent.model_dump(mode="json"), FLEAT.model_dump(mode="json")]
        )
        self.activate(actions, len(docs))
        self.reviewed(
            "sources",
            {
                "document_id": self.did,
                "document_revision": 1,
                "expected_revision": 0,
                "category": category,
                "authority": "Synthetic owner",
                "audience": "owner",
                "expires_at": END,
            },
        )
        return {"document_id": self.did, "binding_revision": 1}


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable Git and documents")
class Builds(BuildFixture, unittest.TestCase):
    def test_inventory(self):
        snap = {"repository_id": self.rid, "ref": "main", "commit": self.head}
        pin = self.publish(manifest(snap))

        def inspect(status=200, actor=ALICE, **kw):
            return self.call(
                "builds/inspect",
                {"pipeline": pin, "snapshot": snap, "run_id": "first", "environment": "qa", **kw},
                actor,
                status=status,
            )

        first = inspect()
        self.assertEqual(first["deployment"]["artifact"], ART)
        self.assertIsNone(inspect(run_id="retry")["deployment"])
        inspect(403, BOB)
        inspect(404, run_id="unknown")
        inspect(409, pipeline={**pin, "binding_revision": 2})
        self.activate(ACTIONS[:-1], 2)
        inspect(403)
        self.activate(ACTIONS, 3)
        self.assertEqual(inspect(), first)
        original = builds.project

        def revoke(*args):
            result = original(*args)
            self.withdraw()
            return result

        with patch.object(builds, "project", revoke):
            inspect(403)
        self.assertEqual(self.command("rev-parse", "HEAD"), self.head)
        self.foreign(ACTIONS)
        inspect(403)
        self.factory.assert_not_called()

    def test_expired_and_moved(self):
        snap = {"repository_id": self.rid, "ref": "main", "commit": self.head}
        pin = self.publish({**manifest(snap), "expires_at": TIME})
        body = {"pipeline": pin, "snapshot": snap, "run_id": "first", "environment": "qa"}
        self.call("builds/inspect", body, status=409)
        self.command("commit", "--allow-empty", "-qm", "advance")
        with patch.object(builds, "project", side_effect=AssertionError):
            self.call("builds/inspect", body, status=409)

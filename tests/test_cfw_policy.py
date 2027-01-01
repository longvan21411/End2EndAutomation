import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import project_policy as policy
from services.ai_agent.agents import registry
from services.ai_agent.workflows import graph
from tests.test_ai_chat import ALICE, BASE, BOB


class Validation(unittest.TestCase):
    def test_catalog(self):
        for actions in [["invented"], ["policy.read"] * 2]:
            with self.assertRaises(ValueError):
                policy.Policy(
                    intent="propose",
                    expected_revision=0,
                    configuration_version=registry.CFW.configuration_version,
                    actions=actions,
                )
        self.assertEqual(policy.digest({"b": 1, "a": 2}), policy.digest({"a": 2, "b": 1}))
        with self.assertRaises(ValueError):
            registry.Assistant.model_validate(
                {
                    **registry.CFW.model_dump(),
                    "skills": {**registry.CORE, "research": ["knowledge"] * 2},
                }
            )


class Fixture:
    def setUp(self):
        from tests.test_ai_chat import ChatTests

        ChatTests.setUp(self)
        app.config.update(AI_AGENT_APPROVERS="alice,bob", AI_AGENT_ADMINS="alice")
        self.project = "project_" + uuid4().hex
        self.configure([])
        self.base = BASE + "/agents/" + self.project + "/expert/"

    def configure(self, docs):
        self.agent = registry.CFW.model_copy(update={"id": self.project, "documents": docs})
        self.version = self.agent.configuration_version
        app.config["AI_USER_AGENTS"] = json.dumps(
            [self.agent.model_dump(mode="json"), registry.FLEAT.model_dump(mode="json")]
        )

    def call(self, path, body, actor=ALICE, method="POST", status=200, key=None):
        response = app.test_client().open(
            self.base + path,
            method=method,
            json={"configuration_version": self.version, **body},
            headers={**actor, "Idempotency-Key": key or uuid4().hex},
        )
        self.assertEqual(response.status_code, status, response.text)
        return response.json.get("result")

    def reviewed(self, path, body, method="POST", apply=True):
        proposal = {**body, "intent": "propose"}
        decision = self.call(path, proposal, method=method)["decision_id"]
        approve = {**body, "intent": "approve", "decision_id": decision}
        self.call(path, approve, BOB, method)
        final = {**approve, "intent": "apply"}
        return self.call(path, final, method=method) if apply else final

    def activate(self, actions, revision=0):
        self.reviewed("policy", {"expected_revision": revision, "actions": actions}, "PUT")


@unittest.skipUnless(os.getenv("RUN_CHAT_POSTGRES") == "1", "disposable chat database")
class Governance(Fixture, unittest.TestCase):
    def session(self, project=None):
        return self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": project or self.project}
        ).json["session_id"]

    def send(self, sid):
        return self.client.post(
            BASE + "/chat", headers=ALICE, json={"session_id": sid, "message": "Project status"}
        )

    def test_race_restore(self):
        old = self.session()
        other = self.session("fleat")
        body = {"actions": ["policy.read"], "expected_revision": 0}
        changes = [self.reviewed("policy", body, "PUT", False) for _ in range(2)]
        wrong = {**changes[0], "actions": []}
        self.call("policy", wrong, method="PUT", status=409)
        self.call("policy", {**changes[0], "intent": "approve"}, method="PUT", status=403)

        def save(change):
            return (
                app.test_client()
                .put(
                    self.base + "policy",
                    headers={**ALICE, "Idempotency-Key": change["decision_id"]},
                    json=dict(configuration_version=self.version, **change),
                )
                .status_code
            )

        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(save, changes))
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(save(changes[codes.index(200)]), 200)
        self.assertEqual(self.send(old).status_code, 403)
        self.assertEqual(self.send(other).status_code, 200)
        active = self.session()
        self.assertEqual(self.send(active).status_code, 200)
        self.activate([], 1)
        self.assertEqual(self.send(active).status_code, 403)
        self.assertEqual(self.send(self.session()).status_code, 200)
        self.assertEqual(
            self.client.get(
                self.base + "policy?configuration_version=" + self.version, headers=ALICE
            ).json["result"]["actions"],
            [],
        )

    def test_revocation(self):
        self.activate(["policy.read"])
        sid = self.session()
        run = graph.run

        def revoke(*args, **kwargs):
            result = run(*args, **kwargs)
            app.config["AI_USER_AGENTS"] = "[]"
            return result

        with patch.object(graph, "run", revoke):
            self.assertEqual(self.send(sid).status_code, 403)
        self.assertEqual(self.send(sid).status_code, 403)
        self.assertEqual(self.client.get(BASE + "/sessions/" + sid, headers=ALICE).status_code, 403)

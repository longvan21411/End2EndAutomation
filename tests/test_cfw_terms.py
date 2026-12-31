import json
import os
import unittest

from app import app
from services.ai_agent.agents import project_terms as terms
from services.ai_agent.agents import registry
from services.ai_agent.agents.requirement_profile import canonical_name
from tests.test_ai_chat import BASE, BOB
from tests.test_cfw_knowledge import Corpus


class Validation(unittest.TestCase):
    def test_units_and_aliases(self):
        self.assertEqual(terms.convert(2, "s", "ms"), 2000)
        with self.assertRaises(ValueError):
            terms.convert(1, "ms", "B")
        with self.assertRaises(ValueError):
            canonical_name([], {"a": "b", "b": "a"}, "a")
        with self.assertRaises(ValueError):
            terms.Definition(
                configuration_version="a" * 64,
                intent="propose",
                expected_revision=0,
                namespace="one",
                canonical="Straße",
                aliases=["STRASSE"],
                definition="Time",
                source={
                    "document_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12,
                    "binding_revision": 1,
                    "ordinal": 0,
                },
            )


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use check-ai-rag")
class Glossary(Corpus, unittest.TestCase):
    def test_domains(self):
        self.seed("glossary", "Transport time. Approval time.")
        pin = {"document_id": self.did, "binding_revision": 1, "ordinal": 0}
        data = {
            "expected_revision": 0,
            "canonical": "Transport",
            "definition": "Transport time.",
            "unit": "s",
            "namespace": "network",
            "aliases": ["SYN"],
            "source": pin,
        }
        self.reviewed("terms/travel", data, "PUT")

        def resolve(**extra):
            return self.call("terms/resolve", {"terms": ["ＳＹＮ"], **extra})["items"][0]

        self.assertEqual(resolve(value=1, target_unit="ms")["candidates"][0]["converted"], 1000)
        self.assertFalse(
            self.call("terms/resolve", {"terms": ["SYN"]}, BOB)["items"][0]["candidates"]
        )
        self.assertTrue(self.call("search", {"query": "SYN"})["items"])
        other = {
            **data,
            "namespace": "review",
            "canonical": "Approval",
            "definition": "Approval time.",
        }
        self.reviewed("terms/review", other, "PUT")
        self.assertEqual(resolve()["status"], "clarify")
        self.assertFalse(self.call("search", {"query": "SYN"})["items"])
        selected = self.call("search", {"query": "SYN", "namespace": "review"})["items"]
        self.assertEqual(selected[0]["expansions"][0]["canonical"], "Approval")
        self.assertEqual(resolve(namespace="review")["candidates"][0]["canonical"], "Approval")
        self.assertEqual(resolve(namespace="absent")["status"], "unknown")
        conflict = self.reviewed("terms/collision", data, "PUT", False)
        self.call("terms/collision", conflict, method="PUT", status=409)
        fleet = registry.FLEAT.model_copy(
            update={"id": "fleat_terms", "documents": self.agent.documents}
        )
        app.config["AI_USER_AGENTS"] = json.dumps(
            [a.model_dump(mode="json") for a in (self.agent, fleet)]
        )
        base, version = self.base, self.version
        self.base = BASE + "/agents/fleat_terms/expert/"
        self.version = fleet.configuration_version
        self.activate(sorted(terms.policy.ACTIONS))
        self.reviewed("sources", self.body)
        self.reviewed("terms/travel", other, "PUT")
        self.assertEqual(resolve()["candidates"][0]["canonical"], "Approval")
        self.base, self.version = base, version
        self.withdraw()
        self.assertEqual(resolve()["status"], "unknown")
        self.assertFalse(self.call("search", {"query": "SYN"})["items"])

    def test_revision_rollback_and_revocation(self):
        from unittest.mock import patch

        self.seed("glossary", "Synthetic latency.")
        body = {
            "expected_revision": 0,
            "canonical": "Latency",
            "definition": "Synthetic latency.",
            "unit": "ms",
            "namespace": "network",
            "aliases": ["LAG"],
            "source": {"document_id": self.did, "binding_revision": 1, "ordinal": 0},
        }
        path = "terms/latency"
        self.reviewed(path, body, "PUT")
        query = {"terms": ["LAG"]}
        invalid = self.reviewed(path, {**body, "expected_revision": 1, "unit": "KiB"}, "PUT", False)
        self.call(path, invalid, method="PUT", status=409)
        self.reviewed(path, {**body, "expected_revision": 1, "aliases": []}, "PUT")
        self.assertEqual(self.call("terms/resolve", query)["items"][0]["status"], "unknown")
        self.reviewed(path, {**body, "expected_revision": 2}, "PUT")
        latest = self.call("terms/resolve", query)["items"][0]["candidates"][0]
        self.assertEqual(latest["revision"], 3)
        withdraw = self.reviewed("sources/" + self.did, {"expected_revision": 1}, "DELETE", False)
        scan = terms.candidates

        def interrupted(*args):
            yield from scan(*args)
            self.call("sources/" + self.did, withdraw, method="DELETE")

        with patch.object(terms, "candidates", interrupted):
            self.call("terms/resolve", query, status=409)
        self.assertEqual(self.call("terms/resolve", query)["items"][0]["status"], "unknown")
        self.activate(["sources.search"], 1)
        self.call("terms/resolve", query, status=403)

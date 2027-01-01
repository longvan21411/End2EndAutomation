import os
import unittest
from unittest.mock import patch

from services.ai_agent.agents import project_workspace as workspace
from tests.test_ai_chat import ALICE, BOB
from tests.test_cfw_knowledge import Corpus


class Validation(unittest.TestCase):
    def test_bounds(self):
        for invalid in [{"panel": "fleat"}, {"cursor": "1"}, {"limit": "101"}, {"owner": "x"}]:
            with self.assertRaises(ValueError):
                workspace.Overview(configuration_version="a" * 64, **invalid)


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "isolated dashboard")
class Dashboard(Corpus, unittest.TestCase):
    def fetch(self, actor=ALICE, status=200, project=None, **filters):
        path = self.base if not project else self.base.replace(self.project, project)
        response = self.client.get(
            path + "overview",
            headers=actor,
            query_string={"configuration_version": self.version, **filters},
        )
        self.assertEqual(response.status_code, status, response.text)
        return response.json.get("result")

    def test_partition_and_policy(self):
        self.seed("architecture")
        first = self.fetch(limit="1")
        self.assertEqual(first["items"][0]["count"], 1)
        cursor = first["next_cursor"]
        self.assertEqual(self.fetch(limit="1", cursor=cursor)["items"][0]["panel"], "terms")
        self.fetch(BOB, 409, limit="1", cursor=cursor)
        self.fetch(status=409, project="fleat")
        for actor in (ALICE, BOB):
            result = self.fetch(actor)
            source = self.client.get(
                self.base + "sources",
                headers=actor,
                query_string={"configuration_version": self.version},
            ).json["result"]
            visible = [d for d in source["items"] if d["active"]]
            cards = {i["panel"]: i for i in result["items"]}
            for panel, category in (
                ("knowledge", None),
                ("architecture", "architecture"),
                ("terms", "glossary"),
                ("interfaces", "api"),
            ):
                self.assertEqual(
                    cards[panel]["count"],
                    sum(category is None or d["category"] == category for d in visible),
                )
            self.assertEqual(cards["knowledge"]["count"], int(actor == ALICE))
            self.assertEqual(result["capabilities"]["admin"], actor == ALICE)
            self.assertNotIn(self.did, str(result))
        self.activate(["dashboard.read"], 1)
        self.assertEqual(self.fetch()["items"], [])
        self.activate(["sources.search"], 2)
        self.fetch(status=403)

    def test_failure_and_changed_authorization(self):
        self.seed()
        original = workspace.summary

        def offline(ctx, panel, *args):
            if panel == "terms":
                raise workspace.Unavailable
            return original(ctx, panel, *args)

        with patch.object(workspace, "summary", offline):
            cards = self.fetch()["items"]
            self.assertEqual(cards[0]["count"], 1)
            self.assertEqual(cards[1]["state"], "unavailable")
            self.assertNotIn("count", cards[1])
        with patch.object(workspace, "summary", side_effect=[(1, [], False), (0, [], False)]):
            self.assertEqual(self.fetch(panel="knowledge")["items"][0]["state"], "unavailable")
        with patch.object(workspace.policy, "head", side_effect=[(1, ["dashboard.read"]), (2, [])]):
            self.fetch(status=403)

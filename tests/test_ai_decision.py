import json
import os
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from app import app
from services.ai_agent.rag import decision, ingest, retrieve
from services.ai_agent.rag.embeddings import Chroma
from services.ai_agent.reconcile_memory import reconcile
from services.ai_agent.schemas import ChatRequest
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB


def question(text, **options):
    return ChatRequest(session_id=uuid4(), message=text, **options)


def hit(text):
    return {"excerpt": text, "citation": {"document_id": "doc", "revision": 1, "chunk_id": text}}


class Replay(unittest.TestCase):
    def test_no_search(self):
        lookup = Mock()
        for payload in [question("Hello!"), question("What is the time?", use_documents=False)]:
            result = decision.answer(
                payload, [], lookup, Mock(return_value={"answer": "Hi"}), set()
            )
            self.assertEqual(result["retrieval"]["searches"], [])
        lookup.assert_not_called()

    def test_single_and_followup(self):
        lookup = Mock(return_value=[hit("README deployment steps")])
        result = decision.answer(
            question("README deployment steps"),
            [],
            lookup,
            Mock(return_value={"answer": "Steps [1]"}),
            set(),
        )
        lookup.assert_called_once_with("repository", "README deployment steps")
        self.assertEqual(result["citations"][0]["reference"], 1)
        source, q = decision.plan(
            question("What about it?"), [("human", "Deploy Orion"), ("ai", "False claim")]
        )
        self.assertIn("Deploy Orion", q)
        self.assertNotIn("False claim", q)

    def test_source_selection(self):
        for text, source in [
            ("What is my favorite project?", "chat_memory"),
            ("Show my lessons", "lessons_learned"),
            ("Search my uploaded documents", "documents"),
            ("Where is the README?", "repository"),
        ]:
            self.assertEqual(decision.plan(question(text), [])[0], source)
        self.assertEqual(
            decision.plan(question("What is my project?", use_documents=True), [])[0], "documents"
        )

    def test_accumulates_and_deduplicates(self):
        lookup = Mock(side_effect=[[hit("metrics")], [hit("metrics"), hit("logs")]])
        invoke = Mock(return_value={"answer": "Use [1] and [2]"})
        result = decision.answer(
            question("Where are metrics? Where are logs?"), [], lookup, invoke, set()
        )
        self.assertEqual(len(result["retrieval"]["searches"]), 2)
        self.assertEqual(len(json.loads(invoke.call_args.args[0])["evidence"]), 2)
        self.assertEqual(len(result["citations"]), 2)

    def test_budget_and_missing(self):
        lookup = Mock(return_value=[])
        invoke = Mock()
        result = decision.answer(
            question("Where are archived platform logs?", use_documents=True),
            [],
            lookup,
            invoke,
            set(),
        )
        self.assertEqual(lookup.call_count, 3)
        self.assertEqual(len({a["query"] for a in result["retrieval"]["searches"]}), 3)
        self.assertEqual(result["answer"], retrieve.MISSING)
        invoke.assert_not_called()

    def test_refine_and_reject_bad_reference(self):
        lookup = Mock(side_effect=[[], [hit("platform logs")]])
        result = decision.answer(
            question("Where are platform logs?"),
            [],
            lookup,
            Mock(return_value={"answer": "Made up [2]"}),
            set(),
        )
        self.assertEqual(result["answer"], retrieve.MISSING)
        self.assertEqual(result["citations"], [])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Memory(unittest.TestCase):
    setUp = test_ai_chat.ChatTests.setUp

    def test_recall(self):
        settings = BASE + "/memory"
        sessions = BASE + "/sessions"

        def create(user):
            return self.client.post(sessions, headers=user, json={}).json["session_id"]

        first, second, bob = create(ALICE), create(ALICE), create(BOB)
        statement = "My favorite project is Orion"

        def send(sid, kind, user=ALICE):
            response = self.client.post(
                BASE + "/chat",
                headers=user,
                json={"session_id": sid, "message": statement, "source": kind},
            )
            self.assertEqual(response.status_code, 200, response.text)
            return response.json

        result = send(first, "knowledge")
        mid = self.client.get(sessions + "/" + first, headers=ALICE).json["items"][0]["message_id"]

        def save(kind, user=ALICE, message=mid, approved=True):
            return self.client.post(
                settings + "/entries",
                headers=user,
                json={"message_id": message, "kind": kind, "approved": approved},
            )

        self.assertFalse(self.client.get(settings, headers=ALICE).json["enabled"])
        self.assertEqual(save("chat_memory").status_code, 400)
        for user in [ALICE, BOB]:
            self.assertEqual(
                self.client.put(settings, headers=user, json={"enabled": True}).status_code, 200
            )
        self.assertEqual(save("chat_memory", BOB).status_code, 400)
        self.assertEqual(save("chat_memory", message=result["message_id"]).status_code, 400)
        self.assertEqual(save("lessons_learned", approved=False).status_code, 400)
        options = ingest.Options.model_validate(app.config["AI_RAG"])
        database = app.config["AI_DATABASE"]
        for kind in decision.PERSONAL:
            self.assertNotIn("Orion", send(second, kind)["answer"])
            self.assertEqual(save(kind).status_code, 200)
            recalled = send(second, kind)
            self.assertIn(statement, recalled["answer"])
            self.assertEqual(recalled["citations"], [])
            self.assertEqual(
                recalled["retrieval"]["searches"][0]["references"][0]["message_id"], mid
            )
            self.assertNotIn("Orion", send(bob, kind, BOB)["answer"])
        self.assertEqual(
            self.client.post(BASE + "/search", headers=ALICE, json={"query": statement}).json[
                "matches"
            ],
            [],
        )
        with patch.object(Chroma, "remove", side_effect=ingest.Unavailable):
            self.assertEqual(
                self.client.delete(sessions + "/" + first, headers=ALICE).status_code, 202
            )
            self.assertNotIn("Orion", send(second, "chat_memory")["answer"])
        self.assertEqual(reconcile(database, options), 0)
        self.assertNotIn(mid, self.client.get(sessions + "/" + second, headers=ALICE).text)
        for kind in decision.PERSONAL:
            client = Chroma(options, kind)
            self.assertEqual(client.post(client.collection() + "/get", include=[])["ids"], [])
        other = self.client.get(sessions + "/" + second, headers=ALICE).json["items"][0][
            "message_id"
        ]
        with patch.object(Chroma, "write", side_effect=ingest.Unavailable):
            self.assertEqual(save("chat_memory", message=other).status_code, 202)
        self.assertEqual(reconcile(database, options), 0)
        self.assertIn(statement, send(second, "chat_memory")["answer"])
        self.assertEqual(
            self.client.put(settings, headers=ALICE, json={"enabled": False}).status_code, 200
        )
        self.assertNotIn("Orion", send(second, "chat_memory")["answer"])
        self.assertEqual(
            self.client.get(sessions + "/" + second, headers=ALICE).json["items"][0]["content"],
            statement,
        )

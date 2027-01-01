import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.runner import inspection
from tests import test_ui_proposals as source
from tests.test_ai_chat import ALICE, BOB


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Lessons(unittest.TestCase):
    command = source.Proposals.command
    approve = source.Proposals.approve
    grant = source.Proposals.grant
    url = source.Proposals.url
    call = source.Proposals.call
    setUp = source.Proposals.setUp
    post = source.Proposals.post

    def test_memory(self):
        first = self.post(
            "create",
            kind="wireframe",
            operation_id=str(uuid4()),
            findings=[self.finding],
            layout="inline",
        ).json
        pointer = {k: first[k] for k in ("proposal_id", "digest")}

        def lesson(action, code=200, user=ALICE, **fields):
            res = self.client.post(
                self.url + "/" + self.run_id + "/lessons",
                headers=user,
                json=dict(pointer, action=action, **fields),
            )
            self.assertEqual(res.status_code, code, res.data[:300])
            return res.json

        args = {
            "consent": True,
            "kind": "exception",
            "finding": self.finding,
            "guidance": "Permit narrow controls",
            "rationale": "Only on preview layout",
        }
        lesson("suggest", 403, **args)
        self.post("approve", rationale="Reviewed design", **pointer)
        lesson("suggest", 403, BOB, **args)
        lesson("suggest", 400, **dict(args, consent=False))
        one = lesson("suggest", **args)["lesson_id"]
        self.assertEqual(lesson("suggest", **args)["lesson_id"], one)
        with patch.dict(app.config, AI_AGENT_APPROVERS=""):
            lesson("approve", 403, lesson_id=one)
        self.assertEqual(lesson("approve", lesson_id=one), lesson("approve", lesson_id=one))
        later = self.call()["run_id"]
        inspection.work(self.db, app.config)

        def citations():
            return self.call(later, "artifact")["design_lessons"]

        self.assertEqual(citations()[0]["lesson_id"], one)
        other = lesson("suggest", **dict(args, guidance="Keep all controls visible"))
        self.assertEqual(other["conflicts"], [one])
        two = other["lesson_id"]
        lesson("approve", 409, lesson_id=two)
        self.db.execute(
            "CREATE UNIQUE INDEX failed_publication ON ai_ui_lessons(proposal_id)"
            " WHERE state IN ('published','superseded')"
        )
        lesson("approve", 409, lesson_id=two, supersedes=one)
        self.db.execute("DROP INDEX failed_publication")
        self.assertEqual(citations()[0]["lesson_id"], one)
        lesson("approve", lesson_id=two, supersedes=one)
        self.assertEqual(citations()[0]["lesson_id"], two)
        lesson("withdraw", lesson_id=two)
        lesson("approve", 409, lesson_id=two)
        self.assertEqual(citations(), [])
        lesson("delete", lesson_id=two)
        three = lesson("suggest", **dict(args, kind="preference"))["lesson_id"]
        lesson("approve", lesson_id=three)
        self.db.execute("UPDATE ai_ui_lessons SET expires_at=now() WHERE lesson_id=%s", (three,))
        self.assertEqual(citations(), [])
        four = lesson("suggest", **dict(args, kind="rule"))["lesson_id"]
        lesson("approve", lesson_id=four)
        self.db.execute("REINDEX INDEX ai_ui_published")
        self.assertEqual(citations()[0]["lesson_id"], four)
        from services.ai_agent.agents import registry
        from services.ai_agent.runner import ui_memory

        job = self.db.execute("SELECT * FROM ai_agent_jobs WHERE run_id=%s", (later,)).fetchone()
        agent = type(registry.CFW).model_validate(self.profiles[0])
        for changes in ({"project": "fleat"}, {"sha": "b" * 40}):
            self.assertEqual(ui_memory.current(self.db, job | changes, agent), [])
        self.assertEqual(str(ui_memory.current(self.db, job, agent)[0]["lesson_id"]), four)
        self.db.execute(
            "DELETE FROM ai_ui_design_proposals WHERE proposal_id=%s", (pointer["proposal_id"],)
        )
        self.assertEqual(citations(), [])

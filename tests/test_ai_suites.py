"""Contract generation, broker and real isolated Node/React/Chromium execution."""

import json
import os
import subprocess
import sys
import unittest
from time import monotonic
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.git.providers import Unavailable
from services.ai_agent.runner import broker, suites
from services.ai_agent.storage.database import connect
from tests import test_ai_web_profile as profiles
from tests.test_ai_chat import ALICE, BASE, BOB

ROOT = BASE + "/agents/cfw/react-node/"
BROKEN = "export function reply(data) { return data.reply.trim() }"
FIXED = BROKEN.replace(suites.UNSAFE, suites.SAFE)


class Validation(unittest.TestCase):
    def test_counts(self):
        rows = [[name, "passed"] for name in suites.CASES]
        self.assertEqual(len(rows), 10)

        def evaluate(items, code=0):
            return suites.evaluate(
                json.dumps({"version": "v24.22.2", "exit": code, "results": items})
            )["status"]

        self.assertEqual(evaluate(rows), "passed")
        self.assertEqual(evaluate(rows, 1), "blocked")
        self.assertEqual(evaluate([]), "blocked")
        rows[0][1] = "skipped"
        self.assertEqual(evaluate(rows), "blocked")
        self.assertEqual(suites.evaluate('{"failure":"setup"}')["status"], "blocked")
        with self.assertRaises(Unavailable):
            suites.generate(BROKEN + ";process.exit(0)")
        with self.assertRaises(RuntimeError):
            broker.bounded(
                [sys.executable, "-c", "print('x'*35000)"], lambda: False, monotonic() + 5
            )


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS"), "disposable Docker fixtures required")
class Jobs(unittest.TestCase):
    command = profiles.Projects.command

    def setUp(self):
        profiles.Projects.setUp(self)
        self.db = self.enterContext(connect(app.config["AI_DATABASE"]))
        self.skills = self.profiles[0]["skills"]["react_express"] = [
            "test_generation",
            "test_execution",
        ]
        self.enterContext(patch.dict(app.config, AI_TEST_TARGETS="[]"))
        self.path = "apps/reply.mjs"
        self.runner = os.environ["BROWSER_TEST_IMAGE"]
        self.pin(BROKEN)

    def pin(self, source, script="node --test"):
        (self.root / self.path).write_text(source)
        (self.root / "apps/package.json").write_text(json.dumps({"scripts": {"test": script}}))
        self.command("add", ".")
        self.command("commit", "-qm", "pin source")
        self.sha = self.command("rev-parse", "HEAD")
        self.request = {"revision": self.sha, "repo": self.ids["cfw"], "profile": "reply-v1"}
        self.target = {**self.request, "project": "cfw", "runner": self.runner, "path": self.path}
        app.config["AI_TEST_TARGETS"] = json.dumps([self.target])

    def post(self, skill, code=200, user=ALICE, **kwargs):
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        res = self.client.post(
            ROOT + skill, headers=user, json=kwargs if "/" in skill else {**self.request, **kwargs}
        )
        self.assertEqual(res.status_code, code, res.text[:400])
        return res.json

    def submit(self, skill="test_execution", preview="test_generation"):
        generated = self.post(preview)
        data = {"operation_id": str(uuid4()), "test_digest": generated["test_digest"]}
        first = self.post(skill, 202, **data)
        self.assertEqual(first, self.post(skill, 202, **data))
        return skill + "/" + first["run_id"], generated

    def run_one(self, path, status):
        run = path.split("/")[1]
        self.assertEqual(str(suites.work(self.db, app.config)), run)
        result = self.post(path, action="artifact")
        self.assertEqual(result["status"], status, str(result["artifact"])[-800:])
        self.assertFalse(result["cleanup_pending"])
        self.assertEqual(self.command("rev-parse", "HEAD"), self.sha)
        self.assertFalse(self.command("status", "--porcelain"))
        self.assertNotEqual(
            subprocess.run(
                ["docker", "inspect", broker.names(run)[1]], capture_output=True
            ).returncode,
            0,
        )
        return result["artifact"]

    def test_regression(self):
        for source, status in [(BROKEN, "failed"), (FIXED, "passed")]:
            if source == FIXED:
                self.pin(source)
            path, generated = self.submit()
            artifact = self.run_one(path, status)
            self.assertEqual(artifact["files"], generated["files"])
            self.assertEqual(artifact["test_digest"], generated["test_digest"])
            run = artifact["run"]
            print(status, artifact["test_digest"], run["counts"], run["elapsed_ms"])
            self.assertEqual(run["results"]["e2e_control"], "passed")
            self.assertEqual(run["results"]["unit_missing"], status)
            self.post(path, 403, user=BOB, action="artifact")
            self.skills.remove("test_execution")
            self.post(path, 403, action="artifact")
            self.skills.append("test_execution")

    def test_denials(self):
        self.post("test_generation", 400, command="npm install")
        self.post("test_execution", 403, test_digest="a" * 64, operation_id=str(uuid4()))
        path, _ = self.submit()
        self.assertEqual(self.post(path, action="cancel")["status"], "cancelled")
        self.assertIsNone(suites.work(self.db, app.config))
        for view in ("activity", "status", "logs"):
            response = self.client.post(
                BASE + "/react-node/monitor", headers=ALICE, json={"project": "cfw", "view": view}
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json["items"][0]["outcome"], "cancelled")
            if view == "status":
                self.assertTrue(response.json["workers"][0]["recent"])
        self.pin(FIXED, "node --test && echo arbitrary")
        self.post("test_generation", 403)
        self.pin(FIXED)
        self.target["runner"] = "sha256:" + "0" * 64
        app.config["AI_TEST_TARGETS"] = json.dumps([self.target])
        path, _ = self.submit()
        self.assertIn("failure", self.run_one(path, "blocked"))

    def test_worker_limits(self):
        name = broker.names(uuid4())[1]
        args = broker.container(name, "none", self.runner)
        check = """const fs=require('fs');
        console.log(fs.readFileSync('/sys/fs/cgroup/pids.max','utf8').trim(),
            Object.keys(require('os').networkInterfaces()).join(','))"""
        out = broker.bounded(
            [*args, "--entrypoint", "/node", self.runner, "-e", check],
            lambda: False,
            monotonic() + 8,
        )
        self.assertEqual(out.strip(), b"96 lo")

    def test_staging(self):
        from concurrent.futures import ThreadPoolExecutor

        from psycopg import OperationalError

        from services.ai_agent.limits import RateLimit
        from services.ai_agent.runner import staging

        app.extensions["ai_limit"] = RateLimit(1000)
        branch = "agent/review"
        self.command("branch", branch)
        self.skills.extend(["patch_generation", "patch_verification"])
        self.profiles[0]["skills"]["git"].append("git_stage")
        app.config.update(AI_AGENT_APPROVERS="alice", AI_USER_AGENTS=json.dumps(self.profiles))
        grants = {"refs": ["main", branch], "paths": ["*"], "writes": ["git_stage"]}
        target = self.targets[0]
        target.update(**grants, writers=["alice"], writable_refs=[branch])
        target["paths"] = ["*", *self.payload["paths"]]

        def deploy():
            os.environ["AI_GIT_TARGETS"] = json.dumps(self.targets)

        deploy()
        saved = self.client.post(
            BASE + "/agents/cfw/git/repositories/save",
            headers=ALICE,
            json={**self.payload, **grants, "revision": 1, "repository_id": self.ids["cfw"]},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        path, generated = self.submit()
        self.run_one(path, "failed")
        regression = path.split("/")[1]
        preview = self.post("patch_generation", regression_run=regression)
        job = self.post(
            "patch_verification",
            202,
            regression_run=regression,
            proposal_digest=preview["proposal"]["proposal_digest"],
            test_digest=generated["test_digest"],
            operation_id=str(uuid4()),
        )
        self.run_one("patch_verification/" + job["run_id"], "passed")

        def review(code=200, **updates):
            res = self.client.post(
                ROOT + "stage",
                headers=ALICE,
                json={
                    "run_id": job["run_id"],
                    "repository_id": self.ids["cfw"],
                    "branch": branch,
                    **updates,
                },
            )
            self.assertEqual(res.status_code, code, res.text[:300])
            return res.json

        def decide(item, choice="approve"):
            with app.test_client() as client:
                res = client.post(
                    ROOT + "stage/" + item["action_id"],
                    headers=ALICE,
                    json={"choice": choice, "digest": item["digest"]},
                )
                if res.status_code == 503:
                    return res.json["error"]["code"]
                self.assertEqual(res.status_code, 200, res.text)
                return res.json["status"]

        review(403)
        target.update(web_patch_stage=True, protected=[branch])
        deploy()
        review(403)
        target.update(protected=[])
        deploy()
        with patch.dict(app.config, AI_AGENT_APPROVERS="bob"):
            review(403)
        self.assertEqual(
            self.client.get(BASE + "/agents/cfw/git/repositories", headers=ALICE).json["items"][0][
                "staging_branches"
            ],
            [branch],
        )
        review(400, diff="altered")
        review(400, branch="main")
        review(403, run_id=regression)
        item = review()
        self.assertEqual(item["patch"]["diff"], preview["proposal"]["diff"])
        self.assertEqual(decide(dict(item, digest="0" * 64)), "denied")
        self.assertEqual(decide(item, "reject"), "rejected")
        self.assertFalse(self.command("for-each-ref", "refs/bmf"))
        self.assertFalse(self.command("status", "--porcelain"))
        item = review()
        self.db.execute(
            "UPDATE ai_git_actions SET expires_at=now() WHERE action_id=%s", (item["action_id"],)
        )
        self.assertEqual(decide(item), "expired")
        item = review()
        self.command("branch", "-f", branch, "HEAD^")
        self.assertEqual(decide(item), "stale")
        self.command("branch", "-f", branch, "HEAD")
        item = review()
        self.command("update-index", "--assume-unchanged", "README.md")
        self.assertEqual(decide(item), "stale")
        self.command("update-index", "--no-assume-unchanged", "README.md")
        item = review()
        target.update(writers=[])
        deploy()
        self.assertEqual(decide(item), "stale")
        target.update(writers=["alice"])
        deploy()
        item = review()
        with patch.object(staging, "observe", side_effect=OperationalError("lost reply")):
            with ThreadPoolExecutor(2) as pool:
                futures = [pool.submit(decide, item) for _ in range(2)]
                outcomes = [f.result() for f in futures]
        self.assertIn("denied", outcomes)
        self.assertIn("storage_unavailable", outcomes)
        self.assertEqual(review()["status"], "dispatching")
        self.assertEqual(decide(item, "reconcile"), "verified")
        self.assertEqual(decide(item), "denied")
        self.assertEqual(review()["status"], "verified")
        name = "refs/bmf/patches/" + item["action_id"]
        self.assertEqual(self.command("show", name + ":" + self.path), FIXED)
        self.assertEqual(self.command("diff", "--name-only", "HEAD", name), self.path)
        self.assertEqual(self.command("rev-parse", branch), self.sha)
        events = self.db.execute(
            "SELECT outcome FROM ai_git_action_events WHERE action_id=%s", (item["action_id"],)
        ).fetchall()
        self.assertEqual(sum(r["outcome"] == "verified" for r in events), 1)
        print("stage", item["action_id"], item["snapshot"]["tree"], events)
        self.command("update-ref", "-d", name, item["snapshot"]["tree"])
        self.assertFalse(self.command("for-each-ref", "refs/bmf"))
        self.assertFalse(self.command("status", "--porcelain"))

    def test_proposal(self):
        self.skills.extend(["patch_generation", "patch_verification", "web_review"])
        self.targets[0]["subjects"] = ["alice", "bob"]
        os.environ["AI_GIT_TARGETS"] = json.dumps(self.targets)
        saved = self.client.post(
            BASE + "/agents/cfw/git/repositories/save",
            headers=ALICE,
            json={
                **self.payload,
                "revision": 1,
                "repository_id": self.ids["cfw"],
                "subjects": ["alice", "bob"],
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        app.config["AI_AGENT_ADMINS"] = "alice,bob"
        self.post("patch_generation", 403, regression_run=str(uuid4()))
        path, generated = self.submit()
        original = self.run_one(path, "failed")
        regression = path.split("/")[1]
        preview = self.post("patch_generation", regression_run=regression)
        proposal = preview["proposal"]
        self.assertIn("+export function reply", proposal["diff"])
        self.assertEqual(proposal["paths"], [self.path])
        self.assertEqual(proposal["base"], self.sha)
        self.assertEqual(preview["test_digest"], generated["test_digest"])
        args = {
            "proposal_digest": proposal["proposal_digest"],
            "test_digest": preview["test_digest"],
            "operation_id": str(uuid4()),
            "regression_run": regression,
        }
        for key in ("proposal_digest", "test_digest"):
            self.post("patch_verification", 403, **{**args, key: "0" * 64})
        for key in ("diff", "path", "tests"):
            self.post("patch_verification", 400, **args, **{key: "unrelated"})
        job = self.post("patch_verification", 202, **args)
        self.assertEqual(job, self.post("patch_verification", 202, **args))
        url = "patch_verification/" + job["run_id"]
        self.assertEqual(self.post(url, action="artifact")["artifact"]["proposal"], proposal)
        result = self.run_one(url, "passed")
        self.assertEqual(result["reason"], "verified")
        self.assertEqual(result["before"]["results"], original["run"]["results"])
        self.assertEqual(result["proposal"], proposal)
        self.assertEqual(result["after"]["results"]["e2e_missing"], "passed")
        print("proposal", proposal["proposal_digest"], result["test_digest"])
        for side in ("before", "after"):
            self.assertEqual(result[side]["type_check"], "passed")
            self.assertEqual(result[side]["results"]["component_escaping"], "passed")
            print(side, result[side]["counts"], result[side]["elapsed_ms"])
        self.assertEqual((self.root / self.path).read_text(), BROKEN)

        def candidate(run):
            res = self.client.post(
                ROOT + "lessons", headers=ALICE, json={"run_id": run, "consent": True}
            )
            self.assertEqual(res.status_code, 200, res.text)
            return res.json["lesson_id"]

        def approved():
            res = self.client.get(ROOT + self.ids["cfw"] + "/approved/main", headers=BOB)
            self.assertEqual(res.status_code, 200, res.text)
            return [r["lesson_id"] for r in res.json["items"]]

        def decide(lid, action, user=BOB, code=200):
            self.post("lessons/" + lid, code, user, action=action, reason="Verified against source")

        self.assertEqual(
            self.client.post(ROOT + "lessons", headers=ALICE, json={"text": "chat"}).status_code,
            400,
        )
        first = candidate(job["run_id"])
        self.assertFalse(approved())
        decide(first, "approve", ALICE, 403)
        decide(first, "approve")
        self.assertEqual(approved(), [first])
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            self.assertEqual(
                self.client.get(ROOT + self.ids["cfw"] + "/approved/main", headers=BOB).status_code,
                403,
            )
        self.assertEqual(
            self.client.get(
                ROOT.replace("cfw", "fleat") + self.ids["cfw"] + "/approved/main", headers=ALICE
            ).status_code,
            403,
        )
        for action in ("reject", "approve"):
            other = self.post("patch_verification", 202, **{**args, "operation_id": str(uuid4())})[
                "run_id"
            ]
            self.run_one("patch_verification/" + other, "passed")
            second = candidate(other)
            decide(second, action)
        self.assertEqual(approved(), [second])
        decide(first, "rollback")
        self.assertEqual(approved(), [first])
        self.db.execute(
            """UPDATE ai_web_lessons SET submitted_at=now()-interval '2 days',
          expires_at=now()-interval '1 day' WHERE lesson_id=%s""",
            (first,),
        )
        self.assertFalse(approved())
        decide(first, "withdraw")
        self.skills.remove("patch_generation")
        self.post(url, 403, action="artifact")
        self.skills.append("patch_generation")
        self.command("commit", "--allow-empty", "-qm", "advance")
        self.post(url, 409, action="artifact")
        self.post("patch_verification", 409, **args)

    def test_ineffective(self):
        from hashlib import sha256

        from services.ai_agent.runner.proposals import verdict

        run = uuid4()
        report = {**suites.generate(BROKEN), "runner": self.runner}
        before = suites.execute(run, BROKEN, report, lambda: False)
        digest = sha256(BROKEN.encode()).hexdigest()
        noop = {
            "before": digest,
            "after": digest,
            "old": suites.UNSAFE,
            "replacement": suites.UNSAFE,
        }
        after = suites.execute(run, BROKEN, report, lambda: False, noop)
        self.assertEqual(verdict(before, after), ("failed", "regression_or_control_failed"))
        invalid = suites.execute(run, BROKEN, report, lambda: False, {**noop, "before": "0" * 64})
        self.assertEqual(verdict(before, invalid), ("blocked", "incomplete"))


class PatchValidation(unittest.TestCase):
    def test_review_after_guard(self):
        from services.ai_agent.agents.change_review import scan

        for source, count in ((BROKEN, 1), (FIXED, 0)):
            findings = list(scan("reply.mjs", source.encode(), {1}, "code_review", monotonic() + 2))
            self.assertEqual(len(findings), count)

    def test_protected(self):
        from services.ai_agent.runner.proposals import proposal

        report = {
            "revision": "a" * 40,
            "path": "src/a.mjs",
            "test_digest": "b" * 64,
            "runner": "c" * 64,
        }
        for path in (
            "../other.mjs",
            "src/.git/a.mjs",
            "src/a.test.mjs",
            "node_modules/a.mjs",
            "src/secrets/token.mjs",
            "src/x.config.mjs",
            "src/a.bin",
            "tests/file.mjs",
        ):
            with self.subTest(path=path), self.assertRaises(Unavailable):
                proposal(BROKEN, {**report, "path": path}, uuid4())
        for source in (BROKEN + "\x00", FIXED, BROKEN + " " * 4096, BROKEN + ";console.log(1)"):
            with self.assertRaises(Unavailable):
                proposal(source, report, uuid4())

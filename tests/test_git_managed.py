"""Managed checkouts are disposable. No user repository is involved."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from services.ai_agent.git import managed
from services.ai_agent.git.connections import Policy
from tests.test_git_agent import fixture


class Managed(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = fixture(self.root, "test")
        self.repo = managed.Local(self.root)
        self.policy = Policy(
            name="local",
            branch="main",
            options=["source", "documentation", "history"],
            **{k: target[k] for k in ("provider", "locator", "subjects", "paths", "refs")},
        )

    def git(self, *args):
        return (
            subprocess.check_output(
                ["git", "-c", "user.name=Tester", "-c", "user.email=t@example.org", *args],
                cwd=self.root,
            )
            .decode()
            .strip()
        )

    def test_sensitive_and_oversize_changes_withheld(self):
        for name, data in [
            (".env", b"hidden"),
            ("README.md", b"password=test"),
            ("binary", b"a\x00b"),
            ("large", b"x" * 25000),
        ]:
            with self.subTest(name=name):
                before = self.git("rev-parse", "HEAD")
                (self.root / name).write_bytes(data)
                self.git("add", name)
                self.git("commit", "-qm", "fixture")
                after = self.git("rev-parse", "HEAD")
                with self.assertRaises(managed.Unavailable):
                    managed.preview(self.repo, self.policy, before, after)

    def test_checked_out_symbolic_and_custom_configuration(self):
        self.git("symbolic-ref", "refs/heads/agent/alias", "refs/heads/main")
        for branch in ("main", "agent/alias"):
            with self.assertRaises(managed.Unavailable):
                managed.guard(self.repo, branch)
        self.git("config", "core.hooksPath", "local-hooks")
        with self.assertRaises(managed.Unavailable):
            managed.guard(self.repo, "agent/proposed")

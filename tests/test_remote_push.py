import os
import shutil
import subprocess
import tempfile
import unittest


class RemotePushTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_root = tempfile.mkdtemp()
        self.repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        # 1. Create a bare remote repo simulating remote repository
        self.remote_dir = os.path.join(self.temp_root, "remote.git")
        subprocess.run(["git", "init", "--bare", self.remote_dir], check=True, capture_output=True)

        # 2. Create local repo
        self.local_dir = os.path.join(self.temp_root, "local")
        subprocess.run(["git", "init", self.local_dir], check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "dev@example.com"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Developer"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        # 3. Add remote
        subprocess.run(
            ["git", "remote", "add", "enterprise", self.remote_dir],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        # 4. Copy githooks and gitleaks to local repo
        os.makedirs(os.path.join(self.local_dir, ".githooks"), exist_ok=True)
        shutil.copy(
            os.path.join(self.repo_root, ".githooks", "pre-commit"),
            os.path.join(self.local_dir, ".githooks", "pre-commit"),
        )
        shutil.copy(
            os.path.join(self.repo_root, ".githooks", "pre-push"),
            os.path.join(self.local_dir, ".githooks", "pre-push"),
        )
        shutil.copy(
            os.path.join(self.repo_root, ".gitleaks.toml"),
            os.path.join(self.local_dir, ".gitleaks.toml"),
        )
        subprocess.run(
            ["git", "config", "core.hooksPath", ".githooks"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        # 5. Create initial clean commit on feature branch
        subprocess.run(
            ["git", "checkout", "-b", "feature/remote-test"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )
        dummy_file = os.path.join(self.local_dir, "init.txt")
        with open(dummy_file, "w", encoding="utf-8") as f:
            f.write("Initial clean file\n")
        os.mkdir(os.path.join(self.local_dir, "tests"))
        dummy_test = os.path.join(self.local_dir, "tests", "test_dummy.py")
        with open(dummy_test, "w", encoding="utf-8") as f:
            f.write(
                "import unittest\n\nclass DummyTest(unittest.TestCase):\n"
                "    def test_ok(self):\n        self.assertTrue(True)\n"
            )
        subprocess.run(["git", "add", "."], cwd=self.local_dir, check=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=self.local_dir,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            check=True,
            capture_output=True,
        )

    def tearDown(self):
        shutil.rmtree(self.temp_root)

    def test_clean_code_push_succeeds(self):
        """Ensure clean code passes pre-push checks and pushes successfully."""
        result = subprocess.run(
            ["git", "push", "-u", "enterprise", "feature/remote-test"],
            cwd=self.local_dir,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"Push should succeed for clean code, output: {result.stdout} {result.stderr}",
        )
        self.assertIn("Clean code verified", result.stdout + result.stderr)

    def test_pre_push_blocks_active_jwt_token(self):
        """Ensure pre-push hook aborts remote push if an active JWT token is pushed."""
        # First push clean base
        subprocess.run(
            ["git", "push", "-u", "enterprise", "feature/remote-test"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        # Bypass pre-commit to simulate a commit created with --no-verify or pulled from elsewhere
        jwt_token = "".join(
            [
                "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.",
                "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.",
                "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
            ]
        )
        leak_file = os.path.join(self.local_dir, "auth.py")
        with open(leak_file, "w", encoding="utf-8") as f:
            f.write(f'TOKEN = "{jwt_token}"\n')
        subprocess.run(["git", "add", "auth.py"], cwd=self.local_dir, check=True)
        subprocess.run(
            ["git", "commit", "--no-verify", "-m", "Commit with leaked JWT"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        # Attempt remote push
        result = subprocess.run(
            ["git", "push", "enterprise", "feature/remote-test"],
            cwd=self.local_dir,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0, "Remote push must be aborted due to JWT token")
        output = result.stdout + result.stderr
        self.assertIn("Pre-Push Security Blocking", output)

    def test_pre_push_blocks_hardcoded_credentials(self):
        """Ensure pre-push hook aborts remote push if hardcoded credentials exist in commits."""
        subprocess.run(
            ["git", "push", "-u", "enterprise", "feature/remote-test"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        test_cred = "".join(["sk_", "live_", "5101234567890abcdefghijklm"])
        leak_file = os.path.join(self.local_dir, "secrets.py")
        with open(leak_file, "w", encoding="utf-8") as f:
            f.write(f'STRIPE_KEY = "{test_cred}"\n')
        subprocess.run(["git", "add", "secrets.py"], cwd=self.local_dir, check=True)
        subprocess.run(
            ["git", "commit", "--no-verify", "-m", "Commit with leaked API key"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        result = subprocess.run(
            ["git", "push", "enterprise", "feature/remote-test"],
            cwd=self.local_dir,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0, "Remote push must be aborted due to credentials")
        output = result.stdout + result.stderr
        self.assertIn("Pre-Push Security Blocking", output)

    def test_credential_helper_security(self):
        """Ensure git config uses credential helper referencing environment variable securely."""
        token = "dummy-enterprise-token"
        subprocess.run(
            ["bash", os.path.join(self.repo_root, "scripts", "remote-push.sh"), "enterprise"],
            cwd=self.local_dir,
            env={
                **os.environ,
                "GITHUB_ENTERPRISE_TOKEN": token,
                "GITHUB_ENTERPRISE_TEST_TOKEN": "",
                "GIT_ALLOW_PROTOCOL": "file",
            },
            check=True,
            capture_output=True,
        )
        result = subprocess.run(
            [
                "git",
                "config",
                "--local",
                "--get",
                "credential.https://github.boschdevcloud.com.helper",
            ],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        helper_val = result.stdout.strip()
        self.assertIn("$GITHUB_ENTERPRISE_TOKEN", helper_val)
        self.assertNotIn(token, helper_val)
        self.assertNotIn("ghp_", helper_val)

    def test_pre_push_fallback_blocks_credentials_without_gitleaks(self):
        """Ensure fallback regex scanner aborts push when gitleaks is not available."""
        subprocess.run(
            ["git", "push", "-u", "enterprise", "feature/remote-test"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        test_cred = "".join(["AKIA", "IOSFODNN7EXAMPLE"])
        leak_file = os.path.join(self.local_dir, "aws_creds.py")
        with open(leak_file, "w", encoding="utf-8") as f:
            f.write(f'AWS_KEY = "{test_cred}"\n')
        subprocess.run(["git", "add", "aws_creds.py"], cwd=self.local_dir, check=True)
        subprocess.run(
            ["git", "commit", "--no-verify", "-m", "Commit with AWS key"],
            cwd=self.local_dir,
            check=True,
            capture_output=True,
        )

        fake_home = tempfile.mkdtemp()
        try:
            env = os.environ.copy()
            env["PATH"] = "/usr/bin:/bin"
            env["HOME"] = fake_home

            result = subprocess.run(
                ["git", "push", "enterprise", "feature/remote-test"],
                cwd=self.local_dir,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0, "Fallback scanner must abort remote push")
            output = result.stdout + result.stderr
            self.assertIn("Pre-Push Security Blocking", output)
        finally:
            shutil.rmtree(fake_home)


if __name__ == "__main__":
    unittest.main()

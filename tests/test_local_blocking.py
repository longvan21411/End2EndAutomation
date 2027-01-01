import os
import shutil
import subprocess
import tempfile
import unittest


class LocalBlockingTestCase(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        os.mkdir(os.path.join(self.test_dir, "tests"))
        self.repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        # Initialize test git repository
        subprocess.run(["git", "init"], cwd=self.test_dir, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "dev@example.com"],
            cwd=self.test_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Developer"],
            cwd=self.test_dir,
            check=True,
            capture_output=True,
        )

        # Create an initial commit on main first so HEAD exists
        readme = os.path.join(self.test_dir, "README.md")
        with open(readme, "w", encoding="utf-8") as f:
            f.write("# Test Repo\n")
        subprocess.run(["git", "add", "README.md"], cwd=self.test_dir, check=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=self.test_dir,
            check=True,
            capture_output=True,
        )

        # Switch to a feature branch for feature work
        subprocess.run(
            ["git", "checkout", "-b", "feature/security-test"],
            cwd=self.test_dir,
            check=True,
            capture_output=True,
        )

        # Copy .githooks and .gitleaks.toml to test repo
        os.makedirs(os.path.join(self.test_dir, ".githooks"), exist_ok=True)
        shutil.copy(
            os.path.join(self.repo_root, ".githooks", "pre-commit"),
            os.path.join(self.test_dir, ".githooks", "pre-commit"),
        )
        shutil.copy(
            os.path.join(self.repo_root, ".gitleaks.toml"),
            os.path.join(self.test_dir, ".gitleaks.toml"),
        )

        # Set hooks path
        subprocess.run(
            ["git", "config", "core.hooksPath", ".githooks"],
            cwd=self.test_dir,
            check=True,
            capture_output=True,
        )

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_gitleaks_blocks_active_jwt_token(self):
        """Ensure Gitleaks detects an active JWT token and aborts the commit."""
        jwt_token = "".join(
            [
                "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.",
                "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.",
                "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
            ]
        )
        file_path = os.path.join(self.test_dir, "auth_service.py")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(f'ACTIVE_TOKEN = "{jwt_token}"\n')

        subprocess.run(["git", "add", "auth_service.py"], cwd=self.test_dir, check=True)

        # Attempt commit
        result = subprocess.run(
            ["git", "commit", "-m", "Add auth service with token"],
            cwd=self.test_dir,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(result.returncode, 0, "Commit should be aborted due to JWT token")
        output = result.stdout + result.stderr
        self.assertIn("Local Blocking", output)
        self.assertIn("sanitize", output.lower())

    def test_gitleaks_blocks_hardcoded_credentials(self):
        """Ensure Gitleaks detects hardcoded credentials and aborts the commit."""
        file_path = os.path.join(self.test_dir, "payment.py")
        test_cred = "".join(["sk_", "live_", "5101234567890abcdefghijklm"])
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(f'STRIPE_API_KEY = "{test_cred}"\n')

        subprocess.run(["git", "add", "payment.py"], cwd=self.test_dir, check=True)

        result = subprocess.run(
            ["git", "commit", "-m", "Add payment service"],
            cwd=self.test_dir,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(result.returncode, 0, "Commit should be aborted due to credentials")
        output = result.stdout + result.stderr
        self.assertIn("Local Blocking", output)
        self.assertIn("sanitize", output.lower())

        with tempfile.TemporaryDirectory() as home:
            fallback = subprocess.run(
                ["git", "commit", "-m", "Retry without Gitleaks"],
                cwd=self.test_dir,
                env=dict(os.environ, PATH="/usr/bin:/bin", HOME=home),
                capture_output=True,
                text=True,
            )
        self.assertNotEqual(fallback.returncode, 0)
        self.assertIn(
            "Hardcoded credential/private key detected", fallback.stdout + fallback.stderr
        )

    def test_sanitizing_code_allows_commit(self):
        """Ensure sanitizing the code (using environment variables) allows commit to proceed."""
        file_path = os.path.join(self.test_dir, "service.py")
        # Step 1: Write code with secret -> fails
        test_cred = "".join(["sk_", "live_", "5101234567890abcdefghijklm"])
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(f'API_KEY = "{test_cred}"\n')
        subprocess.run(["git", "add", "service.py"], cwd=self.test_dir, check=True)

        res_blocked = subprocess.run(
            ["git", "commit", "-m", "Commit with secret"],
            cwd=self.test_dir,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res_blocked.returncode, 0)

        # Step 2: Developer sanitizes the code
        with open(file_path, "w", encoding="utf-8") as f:
            f.write('import os\n\nAPI_KEY = os.getenv("API_KEY")\n')
        subprocess.run(["git", "add", "service.py"], cwd=self.test_dir, check=True)

        # Step 3: Minimal test_dummy.py so unit tests in pre-commit pass in isolated repo
        with open(os.path.join(self.test_dir, "tests/test_dummy.py"), "w", encoding="utf-8") as f:
            f.write(
                "import unittest\n\nclass DummyTest(unittest.TestCase):\n"
                "    def test_ok(self):\n        self.assertTrue(True)\n"
            )
        subprocess.run(["git", "add", "tests/test_dummy.py"], cwd=self.test_dir, check=True)

        res_sanitized = subprocess.run(
            ["git", "commit", "-m", "Commit sanitized service"],
            cwd=self.test_dir,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            res_sanitized.returncode,
            0,
            f"Sanitized commit should succeed, got output: {res_sanitized.stdout}",
        )

    def test_fallback_scanner_catches_jwt_when_gitleaks_absent(self):
        """Ensure fallback regex catches JWT token when Gitleaks is not available."""
        jwt_token = "".join(
            [
                "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.",
                "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.",
                "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
            ]
        )
        file_path = os.path.join(self.test_dir, "config.py")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(f'TOKEN = "{jwt_token}"\n')

        subprocess.run(["git", "add", "config.py"], cwd=self.test_dir, check=True)

        # Run git commit with environment where gitleaks is not found
        fake_home = tempfile.mkdtemp()
        try:
            env = os.environ.copy()
            env["PATH"] = "/usr/bin:/bin"
            env["HOME"] = fake_home

            result = subprocess.run(
                ["git", "commit", "-m", "Add config with JWT"],
                cwd=self.test_dir,
                env=env,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0, "Fallback scanner should abort commit on JWT")
            output = result.stdout + result.stderr
            self.assertIn("Local Blocking", output)
            self.assertIn("Active JWT token detected", output)
        finally:
            shutil.rmtree(fake_home)

    def test_env_file_blocking(self):
        """Ensure .env file is blocked while .env.example is permitted."""
        # 1. Staged .env must be blocked
        env_path = os.path.join(self.test_dir, ".env")
        with open(env_path, "w", encoding="utf-8") as f:
            f.write("SECRET_KEY=confidential\n")
        subprocess.run(["git", "add", ".env"], cwd=self.test_dir, check=True)

        res_env = subprocess.run(
            ["git", "commit", "-m", "Commit .env file"],
            cwd=self.test_dir,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res_env.returncode, 0, "Staged .env should be blocked")

        # 2. Unstage .env and stage .env.example
        subprocess.run(["git", "restore", "--staged", ".env"], cwd=self.test_dir, check=True)
        os.remove(env_path)

        example_path = os.path.join(self.test_dir, ".env.example")
        with open(example_path, "w", encoding="utf-8") as f:
            f.write("SECRET_KEY=your-secret-here\n")
        with open(os.path.join(self.test_dir, "tests/test_dummy.py"), "w", encoding="utf-8") as f:
            f.write(
                "import unittest\n\nclass DummyTest(unittest.TestCase):\n"
                "    def test_ok(self):\n        self.assertTrue(True)\n"
            )
        subprocess.run(
            ["git", "add", ".env.example", "tests/test_dummy.py"], cwd=self.test_dir, check=True
        )

        res_example = subprocess.run(
            ["git", "commit", "-m", "Commit .env.example"],
            cwd=self.test_dir,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            res_example.returncode,
            0,
            f".env.example should be permitted, got: {res_example.stdout} {res_example.stderr}",
        )


if __name__ == "__main__":
    unittest.main()

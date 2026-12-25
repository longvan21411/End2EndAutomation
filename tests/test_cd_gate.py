import os
import subprocess
import sys
import time
import unittest


class CDGateTestCase(unittest.TestCase):
    def setUp(self):
        self.repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workflow_path = os.path.join(self.repo_root, ".github", "workflows", "cd-gate-g2.yml")
        self.dockerfile_path = os.path.join(self.repo_root, "Dockerfile")
        self.dockerignore_path = os.path.join(self.repo_root, ".dockerignore")
        self.deploy_script = os.path.join(self.repo_root, "scripts", "deploy.sh")
        self.smoke_script = os.path.join(self.repo_root, "scripts", "smoke-test.sh")

    def test_cd_workflow_structure(self):
        """Ensure CD Gate G2 workflow exists and implements all deployment stages."""
        self.assertTrue(
            os.path.isfile(self.workflow_path),
            f"CD workflow missing: {self.workflow_path}",
        )
        with open(self.workflow_path, encoding="utf-8") as f:
            content = f.read()

        self.assertIn("CD Gate - G2", content)
        self.assertIn("on:", content)
        self.assertIn("workflow_dispatch:", content)
        self.assertIn("package-and-verify:", content)
        self.assertIn("deploy:", content)
        self.assertIn("cd-gate-decision:", content)
        self.assertIn("FAIL AND ROLLBACK", content)
        self.assertIn("APPROVE RELEASE", content)

    def test_dockerfile_security_compliance(self):
        """Ensure Dockerfile uses rootless user, healthcheck, and multi-stage build."""
        self.assertTrue(os.path.isfile(self.dockerfile_path))
        self.assertTrue(os.path.isfile(self.dockerignore_path))

        with open(self.dockerfile_path, encoding="utf-8") as f:
            df = f.read()

        self.assertIn("AS builder", df)
        self.assertIn("AS runner", df)
        self.assertIn("useradd", df)
        self.assertIn("USER appuser", df)
        self.assertIn("HEALTHCHECK", df)
        self.assertIn("gunicorn", df)
        self.assertIn("observability", df)

    def test_scripts_executable(self):
        """Ensure deployment and smoke test scripts are executable."""
        self.assertTrue(os.access(self.deploy_script, os.X_OK))
        self.assertTrue(os.access(self.smoke_script, os.X_OK))

    def test_smoke_test_execution_against_live_service(self):
        """Ensure smoke-test.sh passes against a running application instance."""
        test_port = 5058
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "--bind",
                f"127.0.0.1:{test_port}",
                "app:app",
            ],
            cwd=self.repo_root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        try:
            time.sleep(1.5)
            result = subprocess.run(
                [self.smoke_script, f"http://127.0.0.1:{test_port}"],
                cwd=self.repo_root,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                f"Smoke test failed: {result.stdout} {result.stderr}",
            )
            self.assertIn("All Post-Deployment Smoke Tests PASSED", result.stdout)
        finally:
            proc.terminate()
            proc.wait()


if __name__ == "__main__":
    unittest.main()

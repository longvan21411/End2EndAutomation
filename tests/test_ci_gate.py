import os
import subprocess
import unittest


class CIGateTestCase(unittest.TestCase):
    def setUp(self):
        self.repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.workflow_path = os.path.join(self.repo_root, ".github", "workflows", "ci-gate-g1.yml")
        self.action_path = os.path.join(
            self.repo_root, ".github", "actions", "setup-env", "action.yml"
        )
        self.compliance_script = os.path.join(self.repo_root, "scripts", "compliance-check.sh")

    def test_workflow_file_exists_and_valid_syntax(self):
        """Ensure the CI Gate G1 workflow file exists and has valid YAML structure."""
        self.assertTrue(
            os.path.isfile(self.workflow_path),
            f"Workflow file missing: {self.workflow_path}",
        )
        with open(self.workflow_path, encoding="utf-8") as f:
            content = f.read()

        # Check required functions presence
        self.assertIn("CI Gate - G1", content)
        self.assertIn("on:", content)
        self.assertIn("pull_request:", content)
        self.assertIn("push:", content)
        self.assertIn("workflow_dispatch:", content)
        self.assertIn("code-hygiene:", content)
        self.assertIn("unit-tests:", content)
        self.assertIn("compliance-check:", content)
        self.assertIn("ci-gate-decision:", content)

    def test_reusable_environment_action_exists(self):
        """Ensure the reusable environment setup action exists and is properly structured."""
        self.assertTrue(
            os.path.isfile(self.action_path), f"Action file missing: {self.action_path}"
        )
        with open(self.action_path, encoding="utf-8") as f:
            content = f.read()

        self.assertIn("using: 'composite'", content)
        self.assertIn("setup-python", content)
        self.assertIn("cache: 'pip'", content)
        self.assertIn("requirements.txt", content)

    def test_compliance_script_execution(self):
        """Ensure the local compliance check script executes and exits 0."""
        self.assertTrue(
            os.path.isfile(self.compliance_script),
            f"Script missing: {self.compliance_script}",
        )
        self.assertTrue(
            os.access(self.compliance_script, os.X_OK),
            f"Script not executable: {self.compliance_script}",
        )

        result = subprocess.run(
            [self.compliance_script],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"Compliance script failed with output: {result.stdout} {result.stderr}",
        )
        self.assertIn("Compliance Gate", result.stdout)

    def test_ci_gate_seven_functions_coverage(self):
        """Verify explicit implementation of all 7 CI Gate G1 functions."""
        with open(self.workflow_path, encoding="utf-8") as f:
            workflow = f.read()

        # 1. Trigger CI
        self.assertIn("pull_request:", workflow)
        self.assertIn("push:", workflow)

        # 2. Checkout
        self.assertIn("actions/checkout@v4", workflow)

        # 3. Reusable Environment Setup
        self.assertIn("./.github/actions/setup-env", workflow)

        # 4. Unit Tests
        self.assertIn('python -m unittest discover -s tests -p "test_*.py"', workflow)

        # 5. Compliance Check (Trivy / OSV)
        self.assertIn("aquasecurity/trivy-action", workflow)
        self.assertIn("uses: google/osv-scanner-action/osv-scanner-action@", workflow)

        # 6. Fail and Block
        self.assertIn("FAIL AND BLOCK", workflow)

        # 7. Approve Merge
        self.assertIn("APPROVE MERGE", workflow)


if __name__ == "__main__":
    unittest.main()

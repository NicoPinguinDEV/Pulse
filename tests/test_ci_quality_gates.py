"""Contract tests for Pulse's GitHub CI gates and merge/deploy checks."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class GitHubQualityGateContractTests(unittest.TestCase):
    def test_stable_required_gate_names_exist_in_workflows_and_deploy_verifier(self):
        syntax = read(".github/workflows/python-syntax.yml")
        security = read(".github/workflows/security.yml")
        deploy = read(".github/workflows/deploy-vps.yml")
        verifier = read("scripts/verify_github_ci.py")

        self.assertIn("name: Required CI gate (merge + deploy)", syntax)
        self.assertIn("name: Required security gate (merge + deploy)", security)
        self.assertIn('"Required CI gate (merge + deploy)"', deploy)
        self.assertIn('"Required security gate (merge + deploy)"', deploy)
        self.assertIn('"Required CI gate (merge + deploy)"', verifier)
        self.assertIn('"Required security gate (merge + deploy)"', verifier)

    def test_ci_gate_fails_closed_for_mandatory_jobs(self):
        syntax = read(".github/workflows/python-syntax.yml")
        security = read(".github/workflows/security.yml")
        self.assertIn("if: always()", syntax)
        self.assertIn("if: always()", security)
        self.assertIn('jobs.get(name, {}).get("result") != "success"', syntax)
        self.assertIn('e2e == "skipped" and os.environ.get("E2E_REQUIRED") == "false"', syntax)
        self.assertIn('benchmark not in ("success", "skipped")', syntax)
        self.assertIn('if [[ "$LOCK_AUDIT_RESULT" != "success" ]]; then', security)

    def test_gitleaks_scans_the_pr_range_and_full_history_schedule(self):
        workflow = read(".github/workflows/python-syntax.yml")
        secret_job = workflow.split("  secret-scan:", 1)[1].split("\n\n  dependency-audit:", 1)[0]
        self.assertIn("fetch-depth: 0", secret_job)
        self.assertRegex(secret_job, r"gitleaks/gitleaks-action@[0-9a-f]{40}")
        self.assertIn("  push:", workflow)
        self.assertIn("  pull_request:", workflow)
        self.assertIn("  schedule:", workflow)

    def test_gitleaks_does_not_require_pr_write_permissions(self):
        workflow = read(".github/workflows/python-syntax.yml")
        secret_job = workflow.split("  secret-scan:", 1)[1].split("\\n\\n  dependency-audit:", 1)[0]
        self.assertIn('GITLEAKS_ENABLE_COMMENTS: "false"', secret_job)
        self.assertIn("      contents: read", secret_job)
        self.assertNotIn("pull-requests: write", secret_job)
        self.assertNotIn("pull-requests: read", secret_job)
        self.assertNotIn("security-events: write", secret_job)

    def test_historical_gitleaks_exception_is_one_exact_fingerprint(self):
        fingerprint = (
            "9e972bfd7b27f4a19c6b9b0cd0771d5033399286:"
            ".gitleaksignore:generic-api-key:10"
        )
        ignore = read(".gitleaksignore")
        self.assertEqual(ignore.count(fingerprint), 1)
        self.assertIn("Historischer Fehlalarm", ignore)
        self.assertNotIn("generic-api-key:.*", ignore)

    def test_critical_jobs_have_bounded_runtime(self):
        security = read(".github/workflows/security.yml")
        deploy = read(".github/workflows/deploy-vps.yml")
        lock_audit = security.split("  lock-audit:", 1)[1].split("\n\n  required-security-gate:", 1)[0]
        deploy_job = deploy.split("  deploy:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("timeout-minutes: 30", lock_audit)
        self.assertIn("timeout-minutes: 30", deploy_job)

    def test_all_remote_actions_are_pinned_to_full_commit_shas(self):
        workflows = ROOT / ".github" / "workflows"
        offenders = []
        for path in sorted(workflows.glob("*.yml")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                match = re.match(r"\s*uses:\s*([^\s]+)", line)
                if not match:
                    continue
                reference = match.group(1)
                if reference.startswith("./"):
                    continue
                if not re.search(r"@[0-9a-f]{40}$", reference):
                    offenders.append(f"{path.relative_to(ROOT)}:{number}: {reference}")
        self.assertEqual(offenders, [], "\n".join(offenders))


if __name__ == "__main__":
    unittest.main()

"""Regression contracts for the trusted-base PR quality workflow."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "pull-request-quality.yml").read_text(encoding="utf-8")
SCRIPT = (ROOT / ".github" / "scripts" / "pull-request-quality.mjs").read_text(encoding="utf-8")


class PullRequestQualityWorkflowTests(unittest.TestCase):
    def test_uses_pull_request_not_blocked_pull_request_target(self):
        self.assertIn("  pull_request:", WORKFLOW)
        self.assertNotIn("pull_request_target", WORKFLOW)

    def test_checks_out_only_the_trusted_base_branch(self):
        self.assertIn("ref: ${{ github.event.repository.default_branch }}", WORKFLOW)
        self.assertIn("persist-credentials: false", WORKFLOW)
        self.assertNotIn("pull.head.sha", WORKFLOW)
        self.assertNotIn("github.event.pull_request.head.ref", WORKFLOW)

    def test_fork_and_dependabot_prs_skip_label_writes_but_keep_title_check(self):
        self.assertIn("headRepository.toLowerCase() === repository.toLowerCase()", SCRIPT)
        self.assertIn('actor.toLowerCase() !== "dependabot[bot]"', SCRIPT)
        self.assertIn("if (canWriteLabels)", SCRIPT)
        self.assertIn("Conventional-Commit", SCRIPT)
        self.assertIn("Fork-/Dependabot-Token ist schreibgeschützt", SCRIPT)

    def test_syntax_check_reads_immutable_head_files_without_executing_them(self):
        self.assertIn("raw.githubusercontent.com", SCRIPT)
        self.assertIn("pull.head?.sha", SCRIPT)
        self.assertIn('spawnSync("node", ["--check", temporaryFile]', SCRIPT)
        self.assertNotIn("execSync", SCRIPT)
        self.assertNotIn("eval(", SCRIPT)

    def test_fork_head_metadata_is_validated_before_building_raw_url(self):
        self.assertIn("headRepositoryParts.length !== 2", SCRIPT)
        self.assertIn("headRepositoryParts.every((part) => /^[A-Za-z0-9_.-]+$/.test(part))", SCRIPT)
        self.assertIn("/^[0-9a-f]{40}$/i.test(headSha)", SCRIPT)


if __name__ == "__main__":
    unittest.main()

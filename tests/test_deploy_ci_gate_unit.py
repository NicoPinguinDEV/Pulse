"""Tests for the fail-closed GitHub Actions gate used by VPS deployment paths."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_github_ci as gate  # noqa: E402


SHA = "a" * 40


def make_run(run_id: int, *, conclusion="success", created_at="2026-12-01T10:00:00Z", event="push"):
    return {
        "id": run_id,
        "head_sha": SHA,
        "head_branch": "main",
        "event": event,
        "status": "completed",
        "conclusion": conclusion,
        "created_at": created_at,
        "run_attempt": 1,
    }


def jobs_for(workflow, *, skipped=()):
    skipped = set(skipped)
    names = workflow["required_jobs"] + workflow["allowed_skipped_jobs"]
    return {
        "total_count": len(names),
        "jobs": [
            {"name": name, "status": "completed",
             "conclusion": "skipped" if name in skipped else "success"}
            for name in names
        ],
    }


class GithubCiGateTests(unittest.TestCase):
    def responses(self, *, first_run=None, first_jobs=None, second_run=None, second_jobs=None):
        return [
            first_run or {"workflow_runs": [make_run(11)]},
            first_jobs or jobs_for(gate.WORKFLOWS[0]),
            second_run or {"workflow_runs": [make_run(22)]},
            second_jobs or jobs_for(gate.WORKFLOWS[1]),
        ]

    def test_both_workflows_and_all_required_jobs_must_pass(self):
        with patch.object(gate, "_get_json", side_effect=self.responses()):
            result = gate.verify_commit("NicoPinguinDEV/Pulse", SHA)
        self.assertEqual(len(result), 2)
        self.assertIn("Run 11", result[0])
        self.assertIn("Run 22", result[1])

    def test_scheduled_run_is_not_accepted_as_a_push_run(self):
        with patch.object(gate, "_get_json", return_value={
            "workflow_runs": [make_run(11, event="schedule")]
        }), self.assertRaisesRegex(gate.VerificationError, "kein Push-Lauf"):
            gate.verify_commit("NicoPinguinDEV/Pulse", SHA)

    def test_newest_failed_run_overrides_older_success(self):
        runs = {"workflow_runs": [
            make_run(10, created_at="2026-12-01T09:00:00Z"),
            make_run(11, conclusion="failure", created_at="2026-12-01T10:00:00Z"),
        ]}
        with patch.object(gate, "_get_json", return_value=runs), self.assertRaisesRegex(
            gate.VerificationError, "neuester Push-Lauf ist nicht erfolgreich"
        ):
            gate.verify_commit("NicoPinguinDEV/Pulse", SHA)

    def test_missing_required_job_blocks_deployment(self):
        jobs = jobs_for(gate.WORKFLOWS[0])
        jobs["jobs"] = jobs["jobs"][1:]
        jobs["total_count"] -= 1
        with patch.object(gate, "_get_json", side_effect=self.responses(first_jobs=jobs)), self.assertRaisesRegex(
            gate.VerificationError, "Pflichtjobs fehlen"
        ):
            gate.verify_commit("NicoPinguinDEV/Pulse", SHA)

    def test_only_documented_optional_jobs_may_be_skipped(self):
        optional = gate.WORKFLOWS[0]["allowed_skipped_jobs"][0]
        with patch.object(
            gate, "_get_json", side_effect=self.responses(first_jobs=jobs_for(gate.WORKFLOWS[0], skipped=(optional,)))
        ):
            gate.verify_commit("NicoPinguinDEV/Pulse", SHA)
        unexpected = gate.WORKFLOWS[0]["required_jobs"][0]
        with patch.object(
            gate, "_get_json", side_effect=self.responses(first_jobs=jobs_for(gate.WORKFLOWS[0], skipped=(unexpected,)))
        ), self.assertRaisesRegex(gate.VerificationError, "nicht erfolgreiche Jobs"):
            gate.verify_commit("NicoPinguinDEV/Pulse", SHA)

    def test_unavailable_github_api_fails_closed(self):
        with patch.object(gate, "_get_json", side_effect=gate.VerificationError("offline")), self.assertRaisesRegex(
            gate.VerificationError, "offline"
        ):
            gate.verify_commit("NicoPinguinDEV/Pulse", SHA)

    def test_invalid_repo_or_sha_is_rejected_before_network_access(self):
        with patch.object(gate, "_get_json") as request, self.assertRaises(gate.VerificationError):
            gate.verify_commit("not-a-repository", SHA)
        request.assert_not_called()
        with patch.object(gate, "_get_json") as request, self.assertRaises(gate.VerificationError):
            gate.verify_commit("NicoPinguinDEV/Pulse", "short")
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()

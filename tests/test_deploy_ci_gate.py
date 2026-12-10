"""Deployment gate wiring and public reverse-proxy container hardening tests."""
from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DeployCiWiringTests(unittest.TestCase):
    def test_remote_deploy_verifies_ci_before_backup_and_checkout_mutation(self):
        script = (ROOT / "deploy" / "remote_deploy.sh").read_text(encoding="utf-8")
        gate = script.index('CI_VERIFIER="/usr/local/sbin/pulse-verify-github-ci.py"')
        self.assertLess(gate, script.index("# 1) Backup with the running version"))
        self.assertLess(gate, script.index('git reset --hard "$SHA"'))
        self.assertIn("Never execute a verifier supplied by the candidate commit itself", script)
        self.assertIn("kein Backup, Reset oder Build ausgeführt", script)

    def test_boot_update_verifies_exact_sha_before_stopping_or_merging(self):
        script = (ROOT / "scripts" / "pulse-vps-boot-update.sh").read_text(encoding="utf-8")
        gate = script.index('if ! "$CI_VERIFIER" --repo NicoPinguinDEV/Pulse --sha "$target"; then')
        self.assertLess(gate, script.index('docker compose stop "$SERVICE_NAME"'))
        self.assertLess(gate, script.index('git merge --ff-only "$target"'))

    def test_one_time_bootstrap_installs_only_a_ci_verified_main_commit(self):
        path = ROOT / "scripts" / "install_pulse_ci_gate.sh"
        script = path.read_text(encoding="utf-8")
        self.assertIn('if [[ "$(id -u)" != "0" ]]; then', script)
        self.assertIn('if [[ "$branch" != "main" ]]; then', script)
        self.assertIn('if [[ "$head" != "$main_sha" || "$head" != "$EXPECTED_SHA" ]]; then', script)
        self.assertIn('if [[ ! "$EXPECTED_SHA" =~ ^[0-9a-f]{40}$ ]]; then', script)
        self.assertIn('python3 scripts/verify_github_ci.py --repo NicoPinguinDEV/Pulse --sha "$head"', script)
        self.assertIn('/usr/local/sbin/pulse-verify-github-ci.py', script)
        from tests.test_deploy_config import bash_syntax_check
        result = bash_syntax_check(path)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_caddy_has_least_privilege_runtime_settings(self):
        compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        caddy = compose.split("  caddy:", 1)[1].split("\nnetworks:", 1)[0]
        self.assertIn("cap_drop: [ALL]", caddy)
        self.assertIn("cap_add: [NET_BIND_SERVICE]", caddy)
        self.assertIn("read_only: true", caddy)
        self.assertIn("pids_limit: 128", caddy)
        self.assertIn("/tmp:size=16m,mode=1777,nosuid,nodev,noexec", caddy)
        self.assertIn("caddy_data:/data", caddy)
        self.assertIn("caddy_config:/config", caddy)


if __name__ == "__main__":
    unittest.main()

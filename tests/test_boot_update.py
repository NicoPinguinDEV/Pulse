"""The VPS boot updater must pull main safely before starting the container."""
import unittest
from pathlib import Path

from tests.test_deploy_config import bash_syntax_check  # real bash only; POSIX path also on Windows

ROOT = Path(__file__).resolve().parents[1]


class BootUpdateTests(unittest.TestCase):
    def test_compose_does_not_start_old_container_ahead_of_systemd_update(self):
        compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        unit = (ROOT / "systemd" / "pulse-github-update.service").read_text(encoding="utf-8")
        self.assertIn('restart: "no"', compose)
        self.assertIn("After=network-online.target docker.service", unit)
        self.assertIn("ExecStart=/usr/local/sbin/pulse-vps-boot-update.sh", unit)
        self.assertIn("WantedBy=multi-user.target", unit)

    def test_boot_script_syntax_and_safety_guards(self):
        path = ROOT / "scripts" / "pulse-vps-boot-update.sh"
        script = path.read_text(encoding="utf-8")
        self.assertIn("git fetch origin main", script)
        self.assertIn('CI_VERIFIER="/usr/local/sbin/pulse-verify-github-ci.py"', script)
        self.assertIn('install -o root -g root -m 755 scripts/verify_github_ci.py "$CI_VERIFIER"', script)
        self.assertIn('git merge --ff-only "$target"', script)
        self.assertIn("git merge-base --is-ancestor HEAD", script)
        self.assertIn("BACKUP_ROOT=", script)
        self.assertIn("assets/support_wait.mp3", script)
        self.assertIn("docker compose up -d --build", script)
        self.assertIn("/healthz", script)
        self.assertIn('git reset --hard "$previous"', script)
        self.assertNotIn("git reset --hard origin/main", script)
        same_commit_branch = script.split('if [[ "$previous" == "$target" ]]; then', 1)[1].split('log "Neuer GitHub-Stand erkannt:', 1)[0]
        self.assertIn('if [[ ! -x "$CI_VERIFIER" ]]; then', same_commit_branch)
        self.assertNotIn("install_updated_helper", same_commit_branch)
        gate_check = script.index('if ! "$CI_VERIFIER" --repo NicoPinguinDEV/Pulse --sha "$target"; then')
        self.assertLess(gate_check, script.index('docker compose stop "$SERVICE_NAME"'))
        self.assertLess(gate_check, script.index('git merge --ff-only "$target"'))
        result = bash_syntax_check(path)  # last: a skip without real bash must not skip the guards above
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_compose_healthcheck_stays_enabled(self):
        compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("/healthz", compose)
        self.assertIn("start_period: 120s", compose)


if __name__ == "__main__":
    unittest.main()

"""Enforce practical size budgets for production Python modules.

The limits prevent another monolithic source file while allowing tests and
generated/vendor directories to have their own sizing characteristics.
"""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MAX_PRODUCTION_MODULE_LINES = 4_500
MAX_WEB_DOMAIN_LINES = 2_500
# Temporary per-module ceilings: approximately 5% growth over main@d3af5f6.
# These are guardrails, not target sizes; future extraction PRs should lower them.
HOTSPOT_LINE_BUDGETS = {
    "pulse_pro.py": 3_300,
    "pulse_ultimate.py": 3_500,
    "pulse_db.py": 1_900,
    "pulse_shared/services/scheduled_announcements.py": 300,
    "pulse_shared/services/wiki.py": 320,
    # Explicit domain imports and router registration replace the compatibility loader.
    "webserver.py": 2_450,
    "cogs/pulse_suite.py": 3_160,
}
IGNORED_PARTS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    "build",
    "dist",
    "tests",
}


def production_python_modules() -> list[Path]:
    """Return repository-owned production Python modules, excluding tests/build output."""
    paths = []
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT)
        if any(part in IGNORED_PARTS for part in relative.parts):
            continue
        if path.name.startswith("test_"):
            continue
        paths.append(path)
    return sorted(paths)


def line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


class ArchitectureBudgetTests(unittest.TestCase):
    def test_production_modules_stay_within_the_global_size_budget(self):
        oversized = [
            (str(path.relative_to(ROOT)), line_count(path))
            for path in production_python_modules()
            if line_count(path) > MAX_PRODUCTION_MODULE_LINES
        ]
        self.assertEqual(
            oversized,
            [],
            "Production modules must stay at or below "
            f"{MAX_PRODUCTION_MODULE_LINES:,} lines. Split by responsibility, "
            "preserving public interfaces and behavior.",
        )

    def test_web_domain_modules_stay_within_their_size_budget(self):
        web_root = ROOT / "pulse_web"
        oversized = [
            (str(path.relative_to(ROOT)), line_count(path))
            for path in sorted(web_root.glob("*.py"))
            if line_count(path) > MAX_WEB_DOMAIN_LINES
        ]
        self.assertEqual(
            oversized,
            [],
            "Web domain modules must stay at or below "
            f"{MAX_WEB_DOMAIN_LINES:,} lines.",
        )

    def test_known_architecture_hotspots_stay_within_temporary_growth_budgets(self):
        missing = [
            relative_path
            for relative_path in HOTSPOT_LINE_BUDGETS
            if not (ROOT / relative_path).is_file()
        ]
        self.assertEqual(
            missing,
            [],
            "When a hotspot is intentionally moved, update this inventory in the same refactor.",
        )
        oversized = [
            (relative_path, line_count(ROOT / relative_path), maximum)
            for relative_path, maximum in HOTSPOT_LINE_BUDGETS.items()
            if (ROOT / relative_path).is_file()
            and line_count(ROOT / relative_path) > maximum
        ]
        self.assertEqual(
            oversized,
            [],
            "Large architecture hotspots may not grow beyond their temporary per-file budgets. "
            "Extract a cohesive responsibility or revise the budget with an explicit audit.",
        )


if __name__ == "__main__":
    unittest.main()

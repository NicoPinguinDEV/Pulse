"""Guard the dependency direction of Pulse's reusable shared services."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "pulse_shared" / "services"
FORBIDDEN_IMPORT_ROOTS = {
    "cogs",
    "discord",
    "fastapi",
    "main",
    "pulse_db",
    "pulse_pro",
    "pulse_ultimate",
    "pulse_web",
    "webserver",
}


class SharedServiceBoundaryTests(unittest.TestCase):
    def test_shared_services_do_not_import_integration_or_composition_modules(self):
        violations = []
        service_files = sorted(SERVICE_ROOT.glob("*.py"))
        self.assertTrue(service_files, "At least one shared service must be present.")

        for path in service_files:
            if path.name == "__init__.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported = [node.module]
                else:
                    continue

                for module_name in imported:
                    root = module_name.split(".", 1)[0]
                    if root in FORBIDDEN_IMPORT_ROOTS:
                        violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: {module_name}")

        self.assertEqual(
            violations,
            [],
            "Shared services must remain independent of Discord/FastAPI integration layers.",
        )


if __name__ == "__main__":
    unittest.main()

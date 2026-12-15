"""Compatibility and dependency-boundary tests for the extracted Pulse Pro shell."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from unittest.mock import patch

import pulse_db
import pulse_pro
import pulse_pro_shell
import pulse_version
import webserver as ws
from tests.runtime_isolation import setUpModule, tearDownModule  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]
USER = {"id": "123456789012345678", "global_name": "Team <Test>", "avatar": "avatar"}
PERMS = {"can_view_dashboard": True, "can_manage_tickets": True, "is_admin": False}


class ProShellExtractionTests(unittest.TestCase):
    def test_sidebar_legacy_facade_matches_explicit_renderer(self):
        with patch.object(pulse_db, "unread_count", return_value=3):
            legacy = pulse_pro.pro_sidebar_html("Bochum RP", "inbox", USER, PERMS)
            explicit = pulse_pro_shell.render_sidebar(
                "Bochum RP",
                "inbox",
                USER,
                PERMS,
                ws=ws,
                db=pulse_db,
                version=pulse_version.PULSE_VERSION,
            )
        self.assertEqual(legacy, explicit)

    def test_command_palette_legacy_facade_matches_extracted_renderer(self):
        self.assertEqual(
            pulse_pro.build_command_modal(ws, PERMS),
            pulse_pro_shell.build_command_modal(ws, PERMS),
        )

    def test_head_hook_legacy_facade_matches_extracted_renderer(self):
        self.assertEqual(
            pulse_pro.pro_head_extra("Dashboard"),
            pulse_pro_shell.render_head_extra(
                "Dashboard",
                pro_css=pulse_pro.PRO_CSS,
                pro_js=pulse_pro.PRO_JS,
                particle_js=pulse_pro.PARTICLE_JS,
            ),
        )

    def test_extracted_shell_does_not_import_composition_root_modules(self):
        source = (ROOT / "pulse_pro_shell.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".", 1)[0])
        self.assertTrue({"webserver", "pulse_pro", "pulse_db"}.isdisjoint(imported), imported)


if __name__ == "__main__":
    unittest.main()

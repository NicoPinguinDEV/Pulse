"""Architecture regression guards for shared SQLite connection ownership."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SQLITE_ADAPTER_MODULES = (
    "cogs/flaggenquiz.py",
    "cogs/teamliste.py",
    "cogs/abmeldung.py",
    "cogs/buero_system.py",
    "cogs/activity_check.py",
    "cogs/rp_verwaltung.py",
    "pulse_player_reports.py",
)


def _is_sqlite_connect_call(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return False
    owner = node.func.value
    return isinstance(owner, ast.Name) and owner.id == "sqlite3" and node.func.attr == "connect"


class SQLiteArchitectureBoundaryTests(unittest.TestCase):
    def test_legacy_cogs_use_the_shared_connection_adapter(self):
        for relative_path in SQLITE_ADAPTER_MODULES:
            with self.subTest(module=relative_path):
                source = (ROOT / relative_path).read_text(encoding="utf-8")
                tree = ast.parse(source, filename=relative_path)
                imports_adapter = any(
                    isinstance(node, ast.Import)
                    and any(alias.name == "pulse_sqlite" for alias in node.names)
                    for node in ast.walk(tree)
                )
                direct_connections = [
                    node.lineno for node in ast.walk(tree) if _is_sqlite_connect_call(node)
                ]
                adapter_connections = [
                    node.lineno
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "pulse_sqlite"
                    and node.func.attr == "connect"
                ]

                self.assertTrue(imports_adapter, "pulse_sqlite must be imported.")
                self.assertTrue(adapter_connections, "Database connections must use pulse_sqlite.connect().")
                self.assertEqual(
                    direct_connections,
                    [],
                    "Direct sqlite3.connect() calls bypass connection lifecycle tracking.",
                )


if __name__ == "__main__":
    unittest.main()

"""A-07: bugs found by the linter (undefined names) – regression tests and a guard against new ones."""
import builtins
import dis
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import pulse_db
import webserver as ws
from tests.test_pulse_admin_area import ADMIN, fake_auth_for

ROOT = Path(__file__).resolve().parents[1]
TEAM_ROLE = SimpleNamespace(id=555000000000000001, name="Supporter", managed=False, is_default=lambda: False)


class ProfileSaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        base = Path(self.tmp.name)
        self.audit = []
        self.patches = [patch.object(ws, "CONFIG_FILE", str(base / "config.json")),
                        patch.object(pulse_db, "DB_PATH", str(base / "pulse.db")),
                        patch.object(ws, "log_audit", lambda *a, **k: self.audit.append(a[2]))]
        for p in self.patches:
            p.start()
        pulse_db.init_db()
        ws._CONFIG_CACHE.update(key=None, data=None)
        ws.save_json(ws.CONFIG_FILE, {"team_role_ids": [TEAM_ROLE.id]})

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        ws._CONFIG_CACHE.update(key=None, data=None)
        self.tmp.cleanup()

    def test_saving_a_dashboard_profile_finishes_with_audit_entry(self):
        base = fake_auth_for(ADMIN)

        def auth(*a, **k):
            ctx = base(*a, **k)
            ctx.guild = SimpleNamespace(**dict(vars(ctx.guild), get_role=lambda rid: TEAM_ROLE if rid == TEAM_ROLE.id else None))
            ctx.config = ws.load_config()
            return ctx
        with patch.object(ws, "auth", auth):
            response = TestClient(ws.app, raise_server_exceptions=False).post(
                "/settings/dashboard-profile/save",
                data={"dashboard_profile_name": "Support-Profil", "dashboard_discord_roles": str(TEAM_ROLE.id),
                      "can_manage_tickets": "1"}, follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text[-300:])  # before: NameError → error page
        self.assertIn("Digitale Zwischenrolle gespeichert", self.audit)


class UndefinedNameGuard(unittest.TestCase):
    def test_no_undefined_names_in_runtime_code(self):
        ruff = shutil.which("ruff")
        cmd = [ruff] if ruff else [sys.executable, "-m", "ruff"]
        probe = subprocess.run(cmd + ["--version"], capture_output=True, text=True)
        if probe.returncode != 0:
            self.skipTest("ruff nicht installiert (Entwicklungswerkzeug)")
        # The pulse_web domain sources are intentionally executed in webserver.__dict__.
        # Standalone F821 analysis cannot see that shared namespace and reports valid
        # runtime globals as undefined. Their LOAD_GLOBAL references are checked below.
        result = subprocess.run(cmd + ["check", "--isolated", "--select", "F821", "--output-format", "concise",
                                       "--exclude", "deps,venv,.venv,tests,tools,pulse_web/*", "."],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])

    def test_extracted_handlers_only_load_defined_shared_globals(self):
        """Check domain functions against the live namespace used by the compatibility loader."""
        builtin_names = vars(builtins)
        missing = []

        def nested_code_objects(root_code):
            stack = [root_code]
            seen = set()
            while stack:
                code = stack.pop()
                if code in seen:
                    continue
                seen.add(code)
                yield code
                stack.extend(value for value in code.co_consts if isinstance(value, types.CodeType))

        def functions_in(module):
            for value in vars(module).values():
                if isinstance(value, types.FunctionType):
                    yield value
                elif isinstance(value, type):
                    for member in vars(value).values():
                        if isinstance(member, (staticmethod, classmethod)):
                            member = member.__func__
                        if isinstance(member, property):
                            yield from (part for part in (member.fget, member.fset, member.fdel)
                                        if isinstance(part, types.FunctionType))
                        elif isinstance(member, types.FunctionType):
                            yield member

        for module in (*ws._PULSE_WARNING_MODULES, *ws._PULSE_WEB_MODULES):
            source_file = Path(module.__file__).resolve()
            for function in functions_in(module):
                if Path(function.__code__.co_filename).resolve() != source_file:
                    continue
                namespace = function.__globals__
                for code in nested_code_objects(function.__code__):
                    for instruction in dis.get_instructions(code):
                        if instruction.opname != "LOAD_GLOBAL":
                            continue
                        name = instruction.argval
                        if isinstance(name, str) and name not in namespace and name not in builtin_names:
                            missing.append(f"{module.__name__}.{function.__qualname__}: {name}")

        self.assertFalse(missing, "Undefined global names in extracted web handlers:\\n" + "\\n".join(sorted(set(missing))))


if __name__ == "__main__":
    unittest.main()

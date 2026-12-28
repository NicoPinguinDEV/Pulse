"""U-14: server-side sessions (list, sign out everywhere, idle timeout, team exit) and API key scopes/expiry/rate limit."""
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import pulse_db
import pulse_sessions
import pulse_ultimate as pu
import webserver as ws
from tests.test_pulse_admin_area import TEAMLER, fake_auth_for

# Browsers always send Origin on POST; cookie POSTs without it are refused (pulse_security, audit H1).
BROWSER = {"Origin": "http://testserver"}
from tests.runtime_isolation import setUpModule, tearDownModule  # noqa: F401  (Phase 9: no ./pulse.db)


class TempDb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = patch.object(pulse_db, "DB_PATH", str(Path(self.tmp.name) / "pulse.db"))
        self.db.start()
        pulse_db.init_db()
        pu._INIT = False
        ws._rate_hits.clear()

    def tearDown(self):
        self.db.stop()
        pu._INIT = False
        self.tmp.cleanup()


def token(uid="7", sid=None, iat=None):
    data = {"id": uid, "exp": int(time.time() + 600)}
    if sid:
        data["sid"] = sid
    signed = ws.sign_payload(data, typ=ws.TOKEN_DASHBOARD)
    payload = ws.verify_session_token(signed, ws.TOKEN_DASHBOARD)
    if iat is not None:
        payload["iat"] = iat
    return signed, payload


class SessionTests(TempDb):
    def test_device_label(self):
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
        self.assertEqual(pulse_sessions.device_label(ua), "Chrome · Windows")
        self.assertEqual(pulse_sessions.device_label(""), "Unbekanntes Gerät")

    def test_session_schema_ddl_runs_once_per_database_file(self):
        statements = []
        with pulse_db.connect() as connection:
            connection.set_trace_callback(statements.append)
            pulse_sessions._init(connection)
            pulse_sessions._init(connection)

        normalized = [statement.strip().upper() for statement in statements]
        table_creates = [
            statement for statement in normalized
            if statement.startswith("CREATE TABLE IF NOT EXISTS DASHBOARD_SESSIONS")
        ]
        index_creates = [
            statement for statement in normalized
            if statement.startswith("CREATE INDEX IF NOT EXISTS IDX_DASHBOARD_SESSIONS_USER")
        ]
        self.assertEqual(len(table_creates), 1)
        self.assertEqual(len(index_creates), 1)

        repeated = []
        with pulse_db.connect() as connection:
            connection.set_trace_callback(repeated.append)
            pulse_sessions._init(connection)
        self.assertFalse(any(statement.lstrip().upper().startswith("CREATE ") for statement in repeated))

    def test_invalid_idle_timeout_values_fall_back_without_import_crash(self):
        code = """
import importlib
import os
import pulse_sessions

for value in ("nan", "inf", "-inf", "not-a-number"):
    os.environ["PULSE_SESSION_IDLE_HOURS"] = value
    importlib.reload(pulse_sessions)
    assert pulse_sessions.IDLE_SECONDS == 24 * 3600, value

os.environ["PULSE_SESSION_IDLE_HOURS"] = "9000"
importlib.reload(pulse_sessions)
assert pulse_sessions.IDLE_SECONDS == 8760 * 3600

os.environ["PULSE_SESSION_IDLE_HOURS"] = "-1"
importlib.reload(pulse_sessions)
assert pulse_sessions.IDLE_SECONDS == 900
"""
        env = os.environ.copy()
        env.pop("PULSE_SESSION_IDLE_HOURS", None)
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_lifecycle_and_old_cookies(self):
        sid = pulse_sessions.create("7", "Firefox Linux")
        self.assertTrue(pulse_sessions.is_valid(token(sid=sid)[1]))
        self.assertFalse(pulse_sessions.is_valid(token()[1]))  # AUTH-1: no session id -> never valid
        self.assertFalse(pulse_sessions.is_valid(token(sid="unknown")[1]))
        self.assertFalse(pulse_sessions.is_valid(token(uid="8", sid=sid)[1]))  # sid belongs to someone else
        self.assertEqual([s["device"] for s in pulse_sessions.list_for("7")], ["Firefox · Linux"])
        self.assertTrue(pulse_sessions.revoke("7", sid))
        self.assertFalse(pulse_sessions.is_valid(token(sid=sid)[1]))

    def test_idle_timeout(self):
        sid = pulse_sessions.create("7", now=time.time() - pulse_sessions.IDLE_SECONDS - 10)
        self.assertFalse(pulse_sessions.is_valid(token(sid=sid)[1]))
        self.assertEqual(pulse_sessions.list_for("7"), [])

    def test_revoke_all_also_ends_old_cookies_keep_current(self):
        a, b = pulse_sessions.create("7"), pulse_sessions.create("7")
        old = token(iat=int(time.time()) - 5)[1]
        self.assertFalse(pulse_sessions.is_valid(old))  # AUTH-1: cookies without sid are never accepted
        self.assertEqual(pulse_sessions.revoke_all("7", keep_sid=a), 1)
        self.assertTrue(pulse_sessions.is_valid(token(sid=a)[1]))
        self.assertFalse(pulse_sessions.is_valid(token(sid=b)[1]))
        self.assertFalse(pulse_sessions.is_valid(old))
        pulse_sessions.revoke_all("7")
        self.assertFalse(pulse_sessions.is_valid(token(sid=a)[1]))
        fresh = pulse_sessions.create("7")              # review: a login in the same second stays valid
        self.assertTrue(pulse_sessions.is_valid(token(sid=fresh)[1]))

    def test_logout_and_cookie_check(self):
        sid = pulse_sessions.create("7")
        signed, _ = token(sid=sid)
        self.assertEqual(ws.get_current_user(signed)["id"], "7")
        client = TestClient(ws.app, raise_server_exceptions=False, headers=BROWSER)
        client.cookies.set("user_session", signed)
        client.post("/logout", follow_redirects=False)
        with self.assertRaises(ws.HTTPException):
            ws.get_current_user(signed)  # the copied cookie is useless after logout

    def test_ended_session_lands_on_login_not_in_a_redirect_loop(self):
        # Review finding: "/" only checked the signature and sent the user to the start page, which
        # rejected the revoked session and sent them back to "/" – ERR_TOO_MANY_REDIRECTS.
        sid = pulse_sessions.create("7")
        signed, _ = token(sid=sid)
        pulse_sessions.revoke("7", sid)
        client = TestClient(ws.app, raise_server_exceptions=False, headers=BROWSER)
        client.cookies.set("user_session", signed)
        response = client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers.get("location"), "/team-login")
        self.assertIn('user_session=""', response.headers.get("set-cookie", ""))  # dead cookie removed
        client.cookies.set("user_session", signed)
        chain = client.get("/me")                                # following redirects must end on the login page
        self.assertEqual(chain.status_code, 200)
        self.assertLessEqual(len(chain.history), 2)

    def test_team_exit_revokes(self):
        sid = pulse_sessions.create("7")
        signed, _ = token(sid=sid)
        member = SimpleNamespace(id=7, roles=[])
        guild = SimpleNamespace(id=1, name="G", chunked=True, get_member=lambda _: member)
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(bot=SimpleNamespace(get_guild=lambda _: guild))),
                                  query_params={})
        with patch.object(ws, "compute_perms", lambda *a: ({"can_view_dashboard": False, "is_admin": False}, member)):
            with self.assertRaises(ws.HTTPException) as denied:
                ws.auth(request, signed, perm=None)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertFalse(pulse_sessions.is_valid(token(sid=sid)[1]))

    def test_missing_member_in_unchunked_cache_does_not_revoke(self):
        sid = pulse_sessions.create("7")
        signed, _ = token(sid=sid)
        guild = SimpleNamespace(id=1, name="G", chunked=False)
        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(bot=SimpleNamespace(get_guild=lambda _: guild))),
                                  query_params={})
        with patch.object(ws, "compute_perms", lambda *a: ({"can_view_dashboard": False, "is_admin": False}, None)):
            with self.assertRaises(ws.HTTPException):
                ws.auth(request, signed, perm=None)
        self.assertTrue(pulse_sessions.is_valid(token(sid=sid)[1]))

    def test_sessions_page(self):
        sid = pulse_sessions.create("123", "Chrome Windows")
        pulse_sessions.create("123", "Safari iPhone")
        client = TestClient(ws.app, raise_server_exceptions=False, headers=BROWSER)
        client.cookies.set("user_session", token(uid="123", sid=sid)[0])
        with patch.object(ws, "auth", fake_auth_for(TEAMLER)):
            page = client.get("/me/sessions")
            self.assertEqual(page.status_code, 200)
            self.assertIn("dieses Gerät", page.text)
            self.assertIn("Safari · iPhone", page.text)
            done = client.post("/me/sessions/revoke-others", follow_redirects=False)
            self.assertIn("t=ok", done.headers["location"])
        self.assertEqual(len(pulse_sessions.list_for("123")), 1)


class ApiKeyTests(TempDb):
    def add_key(self, raw, scopes=None, expires=None):
        pu.setup()
        with pu.cx() as c:
            c.execute("INSERT INTO ultimate_api_keys(id,name,token_hash,created_by_id,created_at,revoked_at,scopes,expires_at)"
                      " VALUES(?,?,?,?,?,?,?,?)", (pu.uid("key"), "t", hashlib.sha256(raw.encode()).hexdigest(), "1", pu.iso(), None,
                                                   scopes, expires))

    def test_old_keys_keep_full_access(self):
        self.add_key("old")
        self.assertEqual(pu.check_api_key("old", "team"), 200)
        self.assertTrue(pu.validate_api_key("old"))

    def test_scope_expiry_and_last_used(self):
        self.add_key("scoped", scopes="overview")
        self.assertEqual(pu.check_api_key("scoped", "overview"), 200)
        self.assertEqual(pu.check_api_key("scoped", "team"), 403)
        with pu.cx() as c:
            self.assertIsNotNone(c.execute("SELECT last_used_at FROM ultimate_api_keys").fetchone()[0])
        self.add_key("expired", expires="2000-01-01T00:00:00+00:00")
        self.assertEqual(pu.check_api_key("expired"), 401)
        self.assertEqual(pu.check_api_key("nope"), 401)

    def test_rate_limit(self):
        self.add_key("busy")
        limit = pu.API_RATE_LIMIT[0]
        results = [pu.check_api_key("busy") for _ in range(limit + 1)]
        self.assertEqual(results[-1], 429)
        self.assertEqual(results[0], 200)

    def test_endpoint_reports_scope_error(self):
        self.add_key("scoped", scopes="overview")
        response = TestClient(ws.app, raise_server_exceptions=False).get("/ultimate/api/v2/team", headers={"X-Pulse-API-Key": "scoped"})
        self.assertEqual(response.status_code, 403)

    def test_only_admins_can_revoke_existing_integrations(self):
        from fastapi.responses import HTMLResponse
        from tests.test_ticket_access import fake_auth

        self.add_key("integration", scopes="overview")
        with pu.cx() as db:
            key_id = db.execute("SELECT id FROM ultimate_api_keys").fetchone()[0]
        revoke = f"/ultimate/system/api-key/{key_id}/revoke"
        leader = {"can_view_dashboard": True, "can_promote": True}

        # Exercise the route without the application lifespan, which initializes
        # shared runtime stores against this test's temporary database.
        client = TestClient(ws.app, follow_redirects=False)
        self.addCleanup(client.close)
        with patch.object(pu, "audit") as audit:
            with patch.object(ws, "auth", fake_auth(leader)):
                denied = client.post(revoke, headers=BROWSER)
                self.assertEqual(denied.status_code, 403)
                self.assertEqual(pu.check_api_key("integration", "overview"), 200)
                with patch.object(pu, "page", side_effect=lambda *args: HTMLResponse(args[-1])):
                    listing = client.get("/ultimate/system/api-keys")
                    self.assertEqual(listing.status_code, 200)
                    self.assertNotIn(revoke, listing.text)
                audit.assert_not_called()
            with patch.object(ws, "auth", fake_auth({**leader, "is_admin": True})):
                with patch.object(pu, "page", side_effect=lambda *args: HTMLResponse(args[-1])):
                    self.assertIn(revoke, client.get("/ultimate/system/api-keys").text)
                self.assertEqual(client.post(revoke, headers=BROWSER).status_code, 303)
            audit.assert_called_once()
        self.assertEqual(pu.check_api_key("integration", "overview"), 401)

    def test_existing_table_gets_new_columns(self):
        with pu.cx() as c:
            c.execute("CREATE TABLE ultimate_api_keys(id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,"
                      " created_by_id TEXT NOT NULL, created_at TEXT NOT NULL, revoked_at TEXT)")
            c.execute("INSERT INTO ultimate_api_keys VALUES('k','alt',?,'1','2026-01-01',NULL)", (hashlib.sha256(b"legacy").hexdigest(),))
        pu.setup()
        self.assertEqual(pu.check_api_key("legacy", "team"), 200)  # data kept, old key still works


if __name__ == "__main__":
    unittest.main()


class SessionHardeningTests(TempDb):
    """AUTH-1 / AUTH-3: a forged cookie without server-side session never works, sessions have an absolute
    server-side lifetime, and a session that cannot be checked is refused (fail closed)."""

    def test_forged_far_future_token_without_sid_is_useless(self):
        forged = ws.sign_payload({"id": "7", "exp": int(time.time() + 10 * 365 * 86400), "iat": int(time.time() + 86400)},
                                 typ=ws.TOKEN_DASHBOARD)
        self.assertIsNone(ws.dashboard_session(forged))
        with self.assertRaises(ws.HTTPException):
            ws.get_current_user(forged)

    def test_token_with_unknown_sid_is_useless(self):
        signed, _ = token(sid="nie-vergeben")
        self.assertIsNone(ws.dashboard_session(signed))

    def test_absolute_lifetime_ends_a_session_that_stays_active(self):
        long_ago = time.time() - pulse_sessions.MAX_SESSION_SECONDS - 60
        sid = pulse_sessions.create("7", now=long_ago)
        with pulse_sessions._db().connect() as db:  # keep it "active": the idle limit must not be what ends it
            db.execute("UPDATE dashboard_sessions SET last_seen=? WHERE sid=?", (time.time(), sid))
        self.assertFalse(pulse_sessions.is_valid(token(sid=sid)[1]))
        self.assertEqual(pulse_sessions.list_for("7"), [])

    def test_session_within_lifetime_stays_valid(self):
        sid = pulse_sessions.create("7", now=time.time() - pulse_sessions.MAX_SESSION_SECONDS + 3600)
        with pulse_sessions._db().connect() as db:
            db.execute("UPDATE dashboard_sessions SET last_seen=? WHERE sid=?", (time.time(), sid))
        self.assertTrue(pulse_sessions.is_valid(token(sid=sid)[1]))

    def test_database_error_fails_closed(self):
        sid = pulse_sessions.create("7")
        signed, _ = token(sid=sid)
        self.assertIsNotNone(ws.dashboard_session(signed))
        with patch.object(pulse_sessions, "is_valid", side_effect=RuntimeError("database is locked")):
            self.assertIsNone(ws.dashboard_session(signed))

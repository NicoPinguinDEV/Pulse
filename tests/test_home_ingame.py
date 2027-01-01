import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

import pulse_home_ingame as home
import pulse_ingame_discord as ingame
import webserver as ws


class HomeIngameTests(unittest.TestCase):
    def setUp(self):
        self.role = SimpleNamespace(id=50, name="Ingame")
        self.member = SimpleNamespace(id=10, display_name="Test <Mira>", roles=[],
                                      guild_permissions=SimpleNamespace(administrator=False))
        self.guild = SimpleNamespace(id=ws.GUILD_ID, get_member=lambda uid: self.member if uid == 10 else None)
        self.state = {"ic": {}, "crews": {}, "requests": {}}
        self.duty = ingame.Duty(self.state, dict.fromkeys(range(10, 15), "shift"), {10, 11, 12, 13},
                                {14}, set(), self.role, None)
        self.ctx = SimpleNamespace(guild=self.guild, member=self.member, config={}, perms={})
        auth = patch.object(ws, "auth", return_value=self.ctx)
        load_duty = patch.object(ingame, "duty_for", return_value=self.duty)
        self.auth = auth.start()
        load_duty.start()
        self.addCleanup(auth.stop)
        self.addCleanup(load_duty.stop)
        self.client = TestClient(ws.app, headers={"Origin": "http://testserver"}, follow_redirects=False)

    def post(self, **data):
        response = self.client.post("/me/ingame", data=data)
        self.assertEqual(response.status_code, 303)
        location = urlsplit(response.headers["location"])
        self.assertEqual((location.path, location.fragment), ("/me", "me-ingame"))
        return parse_qs(location.query)

    def test_render_compact_sections_and_escapes_request_content(self):
        self.state["requests"] = {
            "123456789abc": {"status": "open", "author": 10, "summary": "<script>alert(1)</script>"},
            "123456789def": {"status": "open", "author": 11, "summary": "Privater Inhalt anderer Anfragender"},
        }
        html = home.render(self.ctx, {}, None, ws)
        self.assertIn('id="me-ingame"', html)
        self.assertIn("OOC mit Ingame-Rechten: 4", html)
        self.assertIn('<details class="me-ingame-panel"><summary>Anfragen', html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertNotIn("Privater Inhalt anderer Anfragender", html)
        self.assertNotIn("Rang ändern", html)

    def test_browser_status_action_updates_shared_state_and_respects_ooc_floor(self):
        with patch("pulse_ingame_operations.save") as save:
            result = self.post(action="ic")
            self.assertEqual(result["t"], ["ok"])
            self.assertEqual(self.state["ic"], {"10": "shift"})
            save.assert_called_once_with(ws.GUILD_ID, self.state)
            self.state["ic"] = {"11": "shift"}
            refused = self.post(action="ic")
            self.assertEqual(refused["t"], ["err"])
            self.assertIn("Mindestens 3", refused["msg"][0])
            self.assertEqual(save.call_count, 1)

    def test_manipulated_vehicle_form_does_not_assign_without_ingame_permission(self):
        self.duty.entitled.remove(self.member.id)
        with patch("pulse_ingame_operations.save") as save:
            result = self.client.post("/me/ingame", data={
                "action": "vehicle_assign", "panel": "vehicles", "name": "Streife 21", "lead_id": 11, "trainee_id": 14,
            })
            self.assertEqual(result.status_code, 403)
            self.assertEqual(self.state["crews"], {})
            save.assert_not_called()

    def test_manipulated_setup_form_is_rejected_for_non_admin(self):
        self.guild.get_role = lambda _rid: self.role
        self.guild.get_channel = lambda _cid: None
        with patch("pulse_ingame_operations.save") as save:
            result = self.client.post("/me/ingame", data={"action": "setup", "role_id": 50, "channel_id": 51})
            self.assertEqual(result.status_code, 403)
            save.assert_not_called()

    def test_write_without_an_allowed_action_is_forbidden(self):
        response = self.client.post("/me/ingame")
        self.assertEqual(response.status_code, 403)

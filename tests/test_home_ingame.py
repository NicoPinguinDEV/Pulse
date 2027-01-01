import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

import pulse_db
import pulse_home_ingame as home
import webserver as ws


class HomePatrolTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        database = patch.object(pulse_db, "DB_PATH", str(Path(directory.name) / "pulse.db"))
        database.start()
        self.addCleanup(database.stop)
        pulse_db.init_db()
        self.members = {10: SimpleNamespace(id=10, display_name="Mira <Nord>"),
                        11: SimpleNamespace(id=11, display_name="Timo")}
        self.guild = SimpleNamespace(id=ws.GUILD_ID, get_member=self.members.get)
        self.ctx = SimpleNamespace(guild=self.guild, member=self.members[10])
        auth = patch.object(ws, "auth", return_value=self.ctx)
        auth.start()
        self.addCleanup(auth.stop)
        self.client = TestClient(ws.app, headers={"Origin": "http://testserver"}, follow_redirects=False)

    def post(self, **data):
        response = self.client.post("/me/ingame", data=data)
        self.assertEqual(response.status_code, 303)
        location = urlsplit(response.headers["location"])
        self.assertEqual((location.path, location.fragment), ("/me", "me-ingame"))
        self.assertEqual(parse_qs(location.query)["t"], ["ok"])

    def render(self):
        response = self.client.get("/me/ingame")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.text

    def test_both_status_choices_work_without_setup_shift_or_role(self):
        self.assertIn('value="ic"', self.render())
        self.assertIn('value="ooc"', self.render())
        self.post(action="ic")
        self.assertIn("Du bist: IC", self.render())
        self.post(action="ooc")
        self.assertIn("Du bist: OOC", self.render())
        self.post(action="off")
        self.assertIn("Nicht unterwegs", self.render())

    def test_people_can_create_and_join_the_same_vehicle(self):
        self.post(action="ic")
        self.post(action="create", name="<Streife> 17")
        key, = home._load(self.guild.id)["vehicles"]
        self.ctx.member = self.members[11]
        self.post(action="ooc")
        self.post(action="join", vehicle=key)
        html = self.render()
        self.assertIn("&lt;Streife&gt; 17", html)
        self.assertIn("Mira &lt;Nord&gt; (IC), Timo (OOC)", html)
        self.post(action="create", name="Streife 18")
        fleet = home._load(self.guild.id)["vehicles"]
        self.assertEqual(fleet[key]["members"], ["10"])
        self.assertEqual([row["members"] for row in fleet.values()], [["10"], ["11"]])
        self.post(action="off")
        self.assertEqual([row["members"] for row in home._load(self.guild.id)["vehicles"].values()], [["10"], []])

    def test_other_team_member_cannot_remove_vehicle_or_leave_for_someone_else(self):
        self.post(action="create", name="Streife 17")
        key, = home._load(self.guild.id)["vehicles"]
        self.ctx.member = self.members[11]
        for action in ("leave", "remove"):
            response = self.client.post("/me/ingame", data={"action": action, "vehicle": key, "user_id": 10})
            self.assertEqual(response.status_code, 403)
        self.assertEqual(home._load(self.guild.id)["vehicles"][key]["members"], ["10"])

    def test_unknown_action_is_denied(self):
        self.assertEqual(self.client.post("/me/ingame").status_code, 403)

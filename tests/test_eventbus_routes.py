"""Audit #117: Event-Bus-Routen /api/events/poll und /api/events/stream (Rechte, Cursor, Verbindungsgrenze)."""
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import pulse_db
import webserver as ws
from tests.test_ticket_access import ADMIN, HIGH, NORMAL, OTHER_GUILD, SUPPORTER, CategoryPatch, ctx_for, fake_auth

import pulse_eventbus as bus
import pulse_events as events
from tests.test_teamakte_pages import LEAD, TEAM, Base


class EventBusRouteTests(Base):
    def test_poll_starts_at_the_end_then_delivers_only_new_events_without_payload(self):
        with self.as_user(LEAD):
            first = self.client.get("/api/events/poll").json()
            self.assertEqual(first["events"], [])
            events.emit("task", "completed", target_type="task", target_id="t1", actor_id="1", actor_name="Ann",
                        payload={"title": "geheimer Titel"}, correlation_id="task:t1")
            data = self.client.get(f"/api/events/poll?cursor={first['cursor']}").json()
        self.assertGreater(data["cursor"], first["cursor"])
        self.assertNotIn("geheimer Titel", str(data))

    def test_poll_uses_category_and_guild_acl(self):
        with pulse_db.connect() as db:
            for index, ticket in enumerate((HIGH, NORMAL, OTHER_GUILD), 1):
                db.execute(
                    "INSERT INTO tickets(id,channel_id,guild_id,user_id,user_name,category,status,opened_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (ticket["id"], str(index), ticket["guild_id"], "9", "Test",
                     ticket["category"], "open", "2026-12-01T10:00:00+00:00"),
                )
        with CategoryPatch(), patch.object(ws, "auth", fake_auth(SUPPORTER)):
            cursor = self.client.get("/api/events/poll").json()["cursor"]
            for ticket in (HIGH, NORMAL, OTHER_GUILD):
                events.emit("ticket", "opened", target_type="ticket", target_id=ticket["id"])
            payload = self.client.get(f"/api/events/poll?cursor={cursor}").json()
            self.assertEqual([row["target_id"] for row in payload["events"]], [NORMAL["id"]])
        for perms, roles in ((SUPPORTER, [777]), (ADMIN, [])):
            with CategoryPatch(), patch.object(ws, "auth", fake_auth(perms, roles)):
                payload = self.client.get(f"/api/events/poll?cursor={cursor}").json()
                self.assertEqual([row["target_id"] for row in payload["events"]], [HIGH["id"], NORMAL["id"]])

    def test_invalid_cursor_reports_reset(self):
        with self.as_user(TEAM):
            self.assertTrue(self.client.get("/api/events/poll?cursor=abc").json()["reset"])

    def test_denied_without_dashboard_access(self):
        with self.as_user({}):
            self.assertEqual(self.client.get("/api/events/poll").status_code, 403)
            self.assertEqual(self.client.get("/api/events/stream").status_code, 403)

    def test_stream_closes_and_releases_slot_when_auth_is_revoked(self):
        with patch.object(ws, "auth", side_effect=[ctx_for(SUPPORTER), HTTPException(403)]) as auth:
            response = self.client.get("/api/events/stream")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "")
        self.assertEqual(auth.call_count, 2)
        self.assertNotIn("123", bus._slots_user)

    def test_stream_refuses_when_the_per_user_cap_is_reached(self):
        taken = [bus.acquire_slot("1") for _ in range(bus.MAX_STREAMS_PER_USER)]
        try:
            with self.as_user(TEAM, "1"):
                self.assertEqual(self.client.get("/api/events/stream").status_code, 503)
        finally:
            for ok in taken:
                if ok:
                    bus.release_slot("1")


if __name__ == "__main__":
    unittest.main()

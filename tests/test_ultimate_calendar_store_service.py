"""Isolated contract tests for the injected Ultimate calendar/poll store."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pulse_shared.services.ultimate_calendar import (
    CalendarRsvpError,
    PollError,
    UltimateCalendarStore,
)


class UltimateCalendarStoreServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "ultimate.db"
        self.now = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)
        self.store = UltimateCalendarStore(
            connect=self.connect,
            initialize=self.initialize,
            iso=lambda: self.now.isoformat(timespec="seconds"),
            utcnow=lambda: self.now,
        )
        self.initialize()

    def tearDown(self):
        self.temp.cleanup()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database, timeout=1)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS ultimate_calendar (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS ultimate_calendar_rsvps (
                    event_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    response TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (event_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS ultimate_polls (
                    id TEXT PRIMARY KEY,
                    active INTEGER NOT NULL,
                    ends_at TEXT,
                    options_json TEXT NOT NULL,
                    poll_type TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ultimate_poll_votes (
                    poll_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    option_index INTEGER NOT NULL,
                    voted_at TEXT NOT NULL,
                    PRIMARY KEY (poll_id, user_id, option_index)
                );
                """
            )

    def add_event(self, event_id, *, kind="event", starts_at=None, title="Teamabend"):
        starts_at = starts_at or self.now + timedelta(days=1)
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO ultimate_calendar(id,title,kind,start_at,location) VALUES(?,?,?,?,?)",
                (event_id, title, kind, starts_at.isoformat(timespec="seconds"), "Discord"),
            )

    def add_poll(self, poll_id, *, poll_type="single", ends_at=None):
        import json

        with self.connect() as connection:
            connection.execute(
                "INSERT INTO ultimate_polls(id,active,ends_at,options_json,poll_type) VALUES(?,?,?,?,?)",
                (poll_id, 1, ends_at, json.dumps(["A", "B", "C"]), poll_type),
            )

    def test_rsvp_upsert_removal_and_private_listing(self):
        self.add_event("event-1")
        self.add_event("event-2", title="Besprechung", starts_at=self.now + timedelta(days=2))
        self.add_event("deadline", kind="deadline")
        self.store.set_calendar_rsvp("event-1", "42", "Muster", "going")
        self.store.set_calendar_rsvp("event-1", "42", "Muster Neu", "declined")
        self.store.set_calendar_rsvp("event-2", "43", "Andere Person", "going")

        with self.connect() as connection:
            rows = connection.execute(
                "SELECT user_id,display_name,response FROM ultimate_calendar_rsvps "
                "WHERE event_id='event-1'"
            ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["user_id"], rows[0]["display_name"], rows[0]["response"]), ("42", "Muster Neu", "declined"))

        own = self.store.list_user_calendar_rsvps("42")
        self.assertEqual([row["event_id"] for row in own], ["event-1"])
        self.assertNotIn("user_id", own[0])
        self.assertNotIn("display_name", own[0])
        self.assertEqual(
            [row["id"] for row in self.store.list_upcoming_rsvp_events(limit=20)],
            ["event-1", "event-2"],
        )
        self.assertEqual(self.store.list_upcoming_rsvp_events("besprech"), [
            {"id": "event-2", "title": "Besprechung", "kind": "event", "start_at": (self.now + timedelta(days=2)).isoformat(timespec="seconds")}
        ])

        self.store.set_calendar_rsvp("event-1", "42", "Muster Neu", "remove")
        self.assertEqual(self.store.list_user_calendar_rsvps("42"), [])

    def test_rsvp_validation_preserves_existing_status_contract(self):
        self.add_event("event-1")
        self.add_event("deadline", kind="deadline")
        for args, expected_status in (
            (("missing", "42", "Muster", "going"), 404),
            (("event-1", "", "Muster", "going"), 400),
            (("event-1", "42", "Muster", "maybe"), 400),
            (("deadline", "42", "Muster", "going"), 400),
        ):
            with self.subTest(args=args):
                with self.assertRaises(CalendarRsvpError) as raised:
                    self.store.set_calendar_rsvp(*args)
                self.assertEqual(raised.exception.status, expected_status)

        self.add_event("past", starts_at=self.now - timedelta(minutes=1))
        with self.assertRaises(CalendarRsvpError) as raised:
            self.store.set_calendar_rsvp("past", "42", "Muster", "going", require_upcoming=True)
        self.assertEqual(raised.exception.status, 400)
        # Dashboard behaviour remains unchanged: the optional upcoming-only restriction is off by default.
        self.assertEqual(self.store.set_calendar_rsvp("past", "42", "Muster", "going")["id"], "past")

    def test_poll_vote_replacement_single_multi_and_expiry(self):
        self.add_poll("single")
        self.add_poll("multiple", poll_type="multiple")
        self.add_poll("ended", ends_at=(self.now - timedelta(minutes=1)).isoformat())

        self.assertEqual(self.store.cast_poll_vote("single", "42", ["1", "0", "x"]), [0])
        self.assertEqual(self.store.cast_poll_vote("single", "42", ["1"]), [1])
        self.assertEqual(self.store.cast_poll_vote("multiple", "43", ["2", "0"]), [0, 2])

        with self.connect() as connection:
            single = connection.execute(
                "SELECT option_index FROM ultimate_poll_votes WHERE poll_id='single' AND user_id='42'"
            ).fetchall()
            multi = connection.execute(
                "SELECT option_index FROM ultimate_poll_votes WHERE poll_id='multiple' AND user_id='43' ORDER BY option_index"
            ).fetchall()
        self.assertEqual([row["option_index"] for row in single], [1])
        self.assertEqual([row["option_index"] for row in multi], [0, 2])

        with self.assertRaises(PollError) as raised:
            self.store.cast_poll_vote("missing", "42", [0])
        self.assertEqual(raised.exception.status, 404)
        with self.assertRaises(PollError) as raised:
            self.store.cast_poll_vote("single", "42", ["bad"])
        self.assertEqual(raised.exception.status, 400)
        with self.assertRaises(PollError) as raised:
            self.store.cast_poll_vote("ended", "42", [0])
        self.assertEqual(raised.exception.status, 410)
        with self.connect() as connection:
            active = connection.execute(
                "SELECT active FROM ultimate_polls WHERE id='ended'"
            ).fetchone()["active"]
        self.assertEqual(active, 0)


if __name__ == "__main__":
    unittest.main()

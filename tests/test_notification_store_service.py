"""NotificationStore tests with isolated SQLite storage and injected helpers."""

from __future__ import annotations

import itertools
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pulse_sqlite
from pulse_shared.services.notifications import NotificationStore


class NotificationStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / "inbox.db"
        self.ids = itertools.count(1)
        self.times = itertools.count(0)
        origin = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)

        def now():
            return (origin + timedelta(seconds=next(self.times))).isoformat(timespec="seconds")

        with pulse_sqlite.connect(self.database) as connection:
            connection.execute(
                """CREATE TABLE notifications (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL,
                    body TEXT NOT NULL, kind TEXT DEFAULT 'info', url TEXT DEFAULT '/pulse-inbox',
                    read_at TEXT, created_at TEXT NOT NULL, dedupe_key TEXT
                )"""
            )

        self.store = NotificationStore(
            connect=lambda: pulse_sqlite.connect(self.database),
            make_id=lambda prefix: f"{prefix}-{next(self.ids)}",
            now=now,
        )

    def test_create_and_recent_duplicate_return_the_same_notification_id(self):
        notification_id = self.store.create(
            "100", "Neue Aufgabe", "Bitte prüfen", "info", "/tasks", "task:42"
        )
        duplicate_id = self.store.create(
            "100", "Andere Darstellung", "Duplikat", "warning", "/tickets", "task:42"
        )
        self.assertEqual(duplicate_id, notification_id)
        self.assertEqual(self.store.unread_count("100"), 1)
        rows = self.store.list_for_user("100")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Neue Aufgabe")
        self.assertEqual(rows[0]["url"], "/tasks")

    def test_deduplication_window_expiry_allows_a_new_notification(self):
        first = self.store.create("100", "Erste", "1", dedupe_key="same", dedupe_window_seconds=0)
        second = self.store.create("100", "Zweite", "2", dedupe_key="same", dedupe_window_seconds=0)
        self.assertNotEqual(first, second)
        self.assertEqual(len(self.store.list_for_user("100")), 2)

    def test_muted_notifications_are_stored_as_read(self):
        self.store.create("100", "Hinweis", "Gelesen", unread=False)
        self.store.create("200", "Hinweis", "Ungelesen", unread=True)
        self.assertEqual(self.store.unread_count("100"), 0)
        self.assertEqual(self.store.unread_count("200"), 1)

    def test_list_is_user_scoped_and_limit_is_bounded(self):
        self.store.create("100", "Erste", "1")
        self.store.create("100", "Zweite", "2")
        self.store.create("100", "Dritte", "3")
        self.store.create("200", "Fremd", "Nicht sichtbar")
        self.assertEqual([row["title"] for row in self.store.list_for_user("100", limit=2)], ["Dritte", "Zweite"])
        bounded = self.store.list_for_user("100", limit=0)
        self.assertEqual(len(bounded), 1)
        self.assertEqual(bounded[0]["title"], "Dritte")

    def test_mark_one_and_all_notifications_read_is_user_scoped(self):
        first = self.store.create("100", "Erste", "1")
        self.store.create("100", "Zweite", "2")
        self.store.create("200", "Fremd", "3")
        self.store.mark_read("100", first)
        self.assertEqual(self.store.unread_count("100"), 1)
        self.assertEqual(self.store.unread_count("200"), 1)
        self.store.mark_read("100")
        self.assertEqual(self.store.unread_count("100"), 0)
        self.assertEqual(self.store.unread_count("200"), 1)


if __name__ == "__main__":
    unittest.main()

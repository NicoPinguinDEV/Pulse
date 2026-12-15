"""TaskStore tests use injected dependencies and an isolated SQLite database."""

from __future__ import annotations

import itertools
import tempfile
import unittest
from pathlib import Path

import pulse_sqlite
from pulse_shared.services.tasks import TaskStore


USER_A = "100000000000000001"
USER_B = "100000000000000002"


class TaskStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / "tasks.db"
        self.ids = itertools.count(1)
        with pulse_sqlite.connect(self.database) as connection:
            connection.executescript(
                """
                CREATE TABLE tasks (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT DEFAULT '',
                    assignee_id TEXT, assignee_name TEXT, creator_id TEXT NOT NULL,
                    creator_name TEXT NOT NULL, status TEXT DEFAULT 'open',
                    priority TEXT DEFAULT 'normal', due_at TEXT, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, archived_at TEXT
                );
                CREATE TABLE task_history (
                    id TEXT PRIMARY KEY, task_id TEXT NOT NULL, actor_id TEXT NOT NULL,
                    actor_name TEXT NOT NULL, old_status TEXT, new_status TEXT,
                    old_priority TEXT, new_priority TEXT, note TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE tickets (
                    id TEXT PRIMARY KEY, claimed_by_id TEXT, priority TEXT,
                    status TEXT DEFAULT 'open'
                );
                """
            )

        self.store = TaskStore(
            connect=lambda: pulse_sqlite.connect(self.database),
            make_id=lambda prefix: f"{prefix}-{next(self.ids)}",
            now=lambda: "2026-12-15T12:00:00+00:00",
        )

    def test_create_list_update_and_history_preserve_the_existing_contract(self):
        task_id = self.store.create_task(
            "Dienstplan prüfen", "Details", USER_A, "Alice", "1", "Leitung", "normal", "2026-12-20"
        )
        task = self.store.get_task(task_id)
        self.assertEqual(task["title"], "Dienstplan prüfen")
        self.assertEqual(task["assignee_id"], USER_A)
        self.assertEqual(task["created_at"], "2026-12-15T12:00:00+00:00")
        self.assertEqual(self.store.list_tasks(assignee_id=USER_A)[0]["id"], task_id)

        self.assertTrue(
            self.store.update_task(
                task_id, status="done", priority="high", actor_id="900", actor_name="Leitung", note="Abgenommen"
            )
        )
        updated = self.store.get_task(task_id)
        self.assertEqual((updated["status"], updated["priority"]), ("done", "high"))
        self.assertIsNotNone(updated["archived_at"])
        history = self.store.task_history(task_id)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["actor_id"], "900")
        self.assertEqual(history[0]["note"], "Abgenommen")

    def test_totals_match_capped_assignee_task_lists(self):
        self.store.create_task("A-1", "", USER_A, "Alice", "1", "Leitung", "urgent")
        self.store.create_task("A-2", "", USER_A, "Alice", "1", "Leitung", "normal")
        self.store.create_task("B-1", "", USER_B, "Bob", "1", "Leitung", "high")
        self.store.create_task("B-2", "", USER_B, "Bob", "1", "Leitung", "low")
        totals = self.store.task_totals_by_assignee(limit_per_assignee=1)
        self.assertEqual(totals, {USER_A: (1, 0), USER_B: (1, 0)})
        self.assertEqual(self.store.task_totals_by_assignee(assignee_ids=[]), {})

    def test_distribution_considers_task_and_ticket_load_and_writes_history(self):
        self.store.create_task("A-1", "", USER_A, "Alice", "1", "Leitung")
        self.store.create_task("A-2", "", USER_A, "Alice", "1", "Leitung")
        with pulse_sqlite.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO tickets(id,claimed_by_id,priority,status) VALUES (?,?,?,?)",
                ("ticket-1", USER_B, "high", "open"),
            )
        urgent = self.store.create_task("Urgent", "", None, "", "1", "Leitung", "urgent")
        normal = self.store.create_task("Normal", "", None, "", "1", "Leitung", "normal")

        assignments = self.store.auto_distribute_unassigned_tasks(
            [{"id": USER_A, "name": "Alice"}, {"id": USER_B, "name": "Bob"}],
            "900",
            "Leitung",
            limit=2,
        )
        self.assertEqual([item["task_id"] for item in assignments], [urgent, normal])
        self.assertEqual([item["assignee_id"] for item in assignments], [USER_B, USER_A])
        self.assertEqual(self.store.get_task(urgent)["assignee_name"], "Bob")
        self.assertEqual(self.store.task_history(urgent)[0]["actor_id"], "900")

    def test_no_candidates_or_invalid_candidates_do_not_change_tasks(self):
        task_id = self.store.create_task("Unassigned", "", None, "", "1", "Leitung")
        self.assertEqual(self.store.auto_distribute_unassigned_tasks([], "900", "Leitung"), [])
        self.assertEqual(
            self.store.auto_distribute_unassigned_tasks([{"id": "invalid", "name": "Nobody"}], "900", "Leitung"),
            [],
        )
        self.assertIsNone(self.store.get_task(task_id)["assignee_id"])


if __name__ == "__main__":
    unittest.main()

"""Regression tests for the legacy flag-quiz SQLite adapter."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pulse_sqlite
from cogs import flaggenquiz


class FlaggenQuizPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.database = Path(self.temp.name) / "flaggenquiz.db"
        self.database_patch = patch.object(flaggenquiz, "DB_NAME", str(self.database))
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)

    def test_existing_legacy_schema_is_extended_without_losing_config(self):
        connection = sqlite3.connect(self.database)
        try:
            connection.execute(
                "CREATE TABLE quiz_config (guild_id INTEGER PRIMARY KEY, channel_id INTEGER)"
            )
            connection.execute(
                "INSERT INTO quiz_config (guild_id, channel_id) VALUES (?, ?)",
                (123, 456),
            )
            connection.commit()
        finally:
            connection.close()

        flaggenquiz.init_db()

        self.assertEqual(flaggenquiz.get_quiz_config(123), (456, None))
        with pulse_sqlite.connect(self.database) as connection:
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(quiz_config)")}
        self.assertIn("current_flag", columns)

    def test_configuration_and_score_return_shapes_remain_compatible(self):
        flaggenquiz.set_quiz_channel(123, 456)
        flaggenquiz.save_current_flag(123, "Deutschland")
        self.assertEqual(flaggenquiz.get_quiz_config(123), (456, "Deutschland"))

        flaggenquiz.add_point(123, 42)
        flaggenquiz.add_point(123, 42)
        flaggenquiz.add_point(123, 43)
        self.assertEqual(flaggenquiz.get_top_scores(123), [(42, 2), (43, 1)])

    def test_legacy_cog_connections_are_closed_and_visible_to_health_stats(self):
        before = pulse_sqlite.connection_stats()
        flaggenquiz.set_quiz_channel(123, 456)
        flaggenquiz.get_quiz_config(123)
        flaggenquiz.add_point(123, 42)
        flaggenquiz.get_top_scores(123)
        after = pulse_sqlite.connection_stats()

        self.assertEqual(after["open"], before["open"])
        self.assertGreater(after["opened_total"], before["opened_total"])


if __name__ == "__main__":
    unittest.main()

"""Regression tests for concurrent SQLite reads and write protection."""
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pulse_db


class ConcurrentReadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.path = patch.object(pulse_db, "DB_PATH", str(Path(self.tmp.name) / "pulse.db"))
        self.path.start()
        self.addCleanup(self.path.stop)
        pulse_db.init_db()

    def test_readers_can_read_committed_data_while_writer_is_active(self):
        written = threading.Event()
        release = threading.Event()

        def writer():
            with pulse_db.connect() as conn:
                conn.execute("INSERT INTO settings(key,value_json) VALUES (?,?)", ("concurrent", "1"))
                written.set()
                if not release.wait(5):
                    raise TimeoutError("writer was not released")

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(writer)
            try:
                self.assertTrue(written.wait(5))
                with pulse_db.read_connect() as conn:
                    row = conn.execute("SELECT value_json FROM settings WHERE key=?", ("concurrent",)).fetchone()
                    self.assertIsNone(row)
            finally:
                release.set()
            future.result(timeout=5)
        with pulse_db.read_connect() as conn:
            self.assertIsNotNone(conn.execute("SELECT value_json FROM settings WHERE key=?", ("concurrent",)).fetchone())

    def test_read_connection_rejects_writes(self):
        with pulse_db.read_connect() as conn:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM settings")


if __name__ == "__main__":
    unittest.main()

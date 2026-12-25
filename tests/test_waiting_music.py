import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pulse_waiting_music as music


class WaitingMusicTests(unittest.TestCase):
    def test_berlin_boundaries_and_regular_music(self):
        cfg = {"waiting_music_enabled": True}
        for utc, track in [
            ("2026-12-23T22:59", "waiting_lounge"),
            ("2026-12-23T23:00", "waiting_christmas"),
            ("2026-12-30T22:59", "waiting_christmas"),
            ("2026-12-30T23:00", "waiting_new_year"),
            ("2027-01-02T22:59", "waiting_new_year"),
            ("2027-01-02T23:00", "waiting_lounge"),
        ]:
            with self.subTest(utc=utc):
                now = datetime.fromisoformat(utc).replace(tzinfo=timezone.utc)
                self.assertEqual(music.waiting_music_path(cfg, now=now).stem, track)

    def test_disabled_music_and_uploaded_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(music.pulse_paths, "DATA_DIR", Path(tmp)):
            upload = Path(tmp) / "upload.mp3"
            upload.write_bytes(b"uploaded")
            cfg = {"waiting_music_enabled": False, "waiting_music_path": upload.name}
            holiday = datetime(2026, 12, 24, tzinfo=timezone.utc)
            self.assertIsNone(music.waiting_music_path(cfg, now=holiday))

            cfg["waiting_music_enabled"] = True
            self.assertEqual(music.waiting_music_path(cfg, now=holiday).stem, "waiting_christmas")
            self.assertEqual(music.waiting_music_path(cfg, now=datetime(2026, 7, 1, tzinfo=timezone.utc)), upload.resolve())
            with patch.object(music.pulse_paths, "CODE_DIR", Path(tmp)):
                self.assertEqual(music.waiting_music_path(cfg, now=holiday), upload.resolve())

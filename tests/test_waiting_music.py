import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cogs import voice_support
import pulse_waiting_music as music
from tests.test_auto_channel_music import FakeVoiceChannel


class WaitingMusicTests(unittest.TestCase):
    def test_existing_waiting_music_path_takes_precedence_over_old_announcements(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(music.pulse_paths, "DATA_DIR", Path(tmp)):
            upload = Path(tmp) / "assets" / "support_wait.mp3"
            upload.parent.mkdir()
            upload.write_bytes(b"uploaded")
            cfg = {
                "waiting_music_enabled": True, "waiting_music_path": "assets/support_wait.mp3",
                "custom_after_hours_audio_path": "uploads/old.mp3", "custom_opening_audio_path": "uploads/intro.mp3",
            }
            self.assertEqual(music.waiting_music_path(cfg), upload.resolve())
            cfg["waiting_music_enabled"] = False
            self.assertIsNone(music.waiting_music_path(cfg))

    def test_lounge_is_the_single_fallback(self):
        cfg = {"waiting_music_enabled": True, "waiting_music_path": "missing.mp3"}
        self.assertEqual(music.waiting_music_path(cfg).name, "waiting_lounge.mp3")

    def test_support_plays_the_same_source_even_outside_opening_hours(self):
        async def run():
            bot = SimpleNamespace(voice_clients=[], loop=asyncio.get_running_loop())
            guild = SimpleNamespace(id=1, bot=bot)
            room = FakeVoiceChannel(2, guild)
            room.members = [SimpleNamespace(id=3)]
            guild.get_channel = {2: room}.get
            bot.get_guild = {1: guild}.get
            with patch.object(voice_support.tasks.Loop, "start"):
                cog = voice_support.VoiceSupport(bot)
            case = {"case_id": "test", "guild_id": 1, "user_id": 3, "waiting_in_shared_room": True,
                    "waiting_room_id": 2, "outside_opening_hours": True, "after_hours_notice_played": True}
            cfg = {"active": True, "guild_id": 1, "waiting_room_channel_id": 2, "waiting_music_enabled": True}
            with patch.object(voice_support, "WaitingMusicSource") as player:
                self.assertTrue(await cog._start_waiting_audio(case, cfg))
                room.client.playing = False
                with patch.object(voice_support, "get_config", return_value=cfg), patch.object(
                    voice_support, "get_cases", return_value={"test": case}
                ):
                    await cog.music_loop()
                self.assertEqual(room.client.play_calls, 2)
                self.assertEqual(player.call_count, 2)
                player.assert_called_with(music.waiting_music_path(cfg), loop=False)
        asyncio.run(run())

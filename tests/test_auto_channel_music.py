"""Automated tests for priority-based automatic voice music."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import discord

from cogs import auto_channel_music as music


class FakeMember:
    def __init__(self, *, bot=False):
        self.bot = bot


class FakeVoiceClient:
    def __init__(self, guild, channel, bot):
        self.guild = guild
        self.channel = channel
        self.bot = bot
        self.connected = True
        self.playing = False
        self.play_calls = 0
        self.move_calls = []
        self.disconnect_calls = 0
        self.after = None
        self.move_error = None

    def is_connected(self):
        return self.connected

    def is_playing(self):
        return self.playing

    def is_paused(self):
        return False

    def play(self, source, *, after=None):
        self.source = source
        self.playing = True
        self.play_calls += 1
        self.after = after

    def stop(self):
        self.playing = False

    async def move_to(self, channel):
        if self.move_error:
            raise self.move_error
        self.channel = channel
        self.move_calls.append(channel.id)

    async def disconnect(self, force=False):
        self.connected = False
        self.playing = False
        self.disconnect_calls += 1
        if self in self.bot.voice_clients:
            self.bot.voice_clients.remove(self)


class FakeVoiceChannel(discord.VoiceChannel):
    @property
    def members(self):
        return self._test_members

    @members.setter
    def members(self, value):
        self._test_members = value

    def __init__(self, channel_id, guild):
        self.id = channel_id
        self.guild = guild
        self.members = []
        self.connect_calls = 0
        self.connect_error = None
        self.client = None

    async def connect(self, *, cls=discord.VoiceClient, self_deaf=True):
        self.connect_calls += 1
        await asyncio.sleep(0)
        if self.connect_error:
            raise self.connect_error
        self.client = FakeVoiceClient(self.guild, self, self.guild.bot)
        self.guild.bot.voice_clients.append(self.client)
        return self.client


class AutoMusicTests(unittest.TestCase):
    def setUp(self):
        self.bot = SimpleNamespace(
            voice_clients=[], guilds=[], loop=None, get_cog=lambda _name: None,
            user=SimpleNamespace(id=999),
        )
        self.guild = SimpleNamespace(id=1, bot=self.bot)
        self.primary = FakeVoiceChannel(music.PRIMARY_CHANNEL_ID, self.guild)
        self.secondary = FakeVoiceChannel(music.SECONDARY_CHANNEL_ID, self.guild)
        self.channels = {self.primary.id: self.primary, self.secondary.id: self.secondary}
        self.guild.get_channel = self.channels.get
        self.bot.get_guild = lambda guild_id: self.guild if guild_id == 1 else None
        self.bot.guilds = [self.guild]
        self.cog = music.AutoChannelMusic(self.bot)
        config_patch = patch.object(music, "get_voice_support_config", return_value={})
        config_patch.start()
        self.addCleanup(config_patch.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "pulse-test-track.mp3"
        self.path.touch()
        self.addCleanup(self.path.unlink, missing_ok=True)
        self.path_patch = patch.object(self.cog, "_music_path", return_value=self.path)
        self.path_patch.start()
        self.addCleanup(self.path_patch.stop)
        self.source_patch = patch.object(music, "WaitingMusicSource", side_effect=lambda *args, **kwargs: SimpleNamespace())
        self.source_patch.start()
        self.addCleanup(self.source_patch.stop)

    def test_calendar_refresh_switches_the_track_on_the_existing_connection(self):
        async def run():
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            client = self.primary.client
            self.assertEqual(client.play_calls, 1)

            seasonal_path = self.path.with_name("seasonal.mp3")
            with patch.object(self.cog, "_music_path", return_value=seasonal_path):
                await self.cog.refresh_music_selection()
                await self.cog.refresh_music_selection()
            self.assertEqual(client.play_calls, 2)
            self.assertEqual(client.source.pulse_waiting_path, seasonal_path)
            self.assertEqual(self.primary.connect_calls, 1)

        asyncio.run(run())

    def test_waiting_music_uses_an_opus_source_for_both_channels(self):
        async def run():
            self.secondary.members = [FakeMember()]
            self.primary.members = [FakeMember()]
            opus_source = SimpleNamespace(is_opus=lambda: True)
            with patch.object(music, "WaitingMusicSource", return_value=opus_source) as factory:
                await self.cog.reconcile(self.guild)
                self.assertIs(self.primary.client.source, opus_source)
                self.primary.members = []
                await self.cog.reconcile(self.guild)
                self.assertIs(self.primary.client.channel, self.secondary)
                self.assertIs(self.primary.client.source, opus_source)
            factory.assert_called_once()

        asyncio.run(run())

    def test_idle_player_recovers_when_its_looping_track_ends_without_an_error(self):
        async def run():
            self.primary.members = [FakeMember()]
            with patch.object(self.cog, "_schedule_recovery") as schedule:
                await self.cog.reconcile(self.guild)
                client = self.primary.client
                client.playing = False
                client.after(None)
                schedule.assert_called_once_with(self.guild.id)
                schedule.reset_mock()
                client.source = None
                client.after(None)
                schedule.assert_not_called()

        asyncio.run(run())

    def test_selects_primary_when_both_channels_are_occupied(self):
        self.primary.members = [FakeMember()]
        self.secondary.members = [FakeMember()]
        self.assertIs(music.select_priority_channel(self.guild), self.primary)

    def test_pulse_own_voice_state_event_can_reconcile_after_disconnect(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            bot_member = SimpleNamespace(bot=True, id=self.bot.user.id, guild=self.guild)
            await self.cog.on_voice_state_update(bot_member, None, None)
        asyncio.run(scenario())
        self.assertEqual(self.primary.connect_calls, 1)
        self.assertEqual(self.primary.client.play_calls, 1)

    def test_selects_secondary_when_primary_is_empty(self):
        self.secondary.members = [FakeMember()]
        self.assertIs(music.select_priority_channel(self.guild), self.secondary)

    def test_bots_do_not_count_as_users(self):
        self.primary.members = [FakeMember(bot=True)]
        self.secondary.members = [FakeMember(bot=True)]
        self.assertIsNone(music.select_priority_channel(self.guild))

    def test_connects_once_and_starts_one_player(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            await self.cog.reconcile(self.guild)
        asyncio.run(scenario())
        self.assertEqual(self.primary.connect_calls, 1)
        self.assertEqual(self.primary.client.play_calls, 1)

    def test_moves_managed_music_between_channels_without_restarting_it(self):
        async def scenario():
            self.secondary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            client = self.secondary.client
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            self.primary.members = []
            await self.cog.reconcile(self.guild)
            return client
        client = asyncio.run(scenario())
        self.assertEqual(client.move_calls, [self.primary.id, self.secondary.id])
        self.assertEqual(client.play_calls, 1)

    def test_disconnects_existing_player_when_music_configuration_is_disabled(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            client = self.primary.client
            self.path_patch.stop()
            with patch.object(self.cog, "_music_path", return_value=None):
                await self.cog.reconcile(self.guild)
            return client
        client = asyncio.run(scenario())
        self.assertEqual(client.disconnect_calls, 1)
        self.assertFalse(client.connected)

    def test_does_not_take_over_an_idle_connection_created_by_another_cog(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            existing = FakeVoiceClient(self.guild, self.primary, self.bot)
            self.bot.voice_clients.append(existing)
            await self.cog.reconcile(self.guild)
            return existing
        existing = asyncio.run(scenario())
        self.assertEqual(self.primary.connect_calls, 0)
        self.assertEqual(existing.play_calls, 0)
        self.assertNotIn(1, self.cog._managed_voice_clients)

    def test_voice_support_handoff_suspends_auto_until_support_disconnects(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            auto_client = self.primary.client
            yielded = await self.cog.yield_to_voice_support(self.guild.id)
            self.assertTrue(yielded)
            self.assertFalse(auto_client.is_playing())
            await self.cog.reconcile(self.guild)
            self.assertEqual(self.primary.connect_calls, 1)

            support_channel = FakeVoiceChannel(777, self.guild)
            await auto_client.disconnect(force=True)
            support_client = FakeVoiceClient(self.guild, support_channel, self.bot)
            self.bot.voice_clients.append(support_client)
            self.cog.complete_voice_support_handoff(self.guild.id, support_client)
            await self.cog.reconcile(self.guild)
            self.assertEqual(self.primary.connect_calls, 1)

            await support_client.disconnect(force=True)
            bot_member = SimpleNamespace(bot=True, id=self.bot.user.id, guild=self.guild)
            await self.cog.on_voice_state_update(bot_member, None, None)
            return support_client
        support_client = asyncio.run(scenario())
        self.assertEqual(support_client.disconnect_calls, 1)
        self.assertEqual(self.primary.connect_calls, 2)
        self.assertEqual(self.primary.client.play_calls, 1)

    def test_failed_channel_move_reconnects_and_restarts_playback_once(self):
        async def scenario():
            self.secondary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            old_client = self.secondary.client
            old_client.move_error = RuntimeError("move unavailable")
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            return old_client
        old_client = asyncio.run(scenario())
        self.assertEqual(old_client.disconnect_calls, 1)
        self.assertEqual(self.primary.connect_calls, 1)
        self.assertEqual(self.primary.client.play_calls, 1)

    def test_move_without_discord_confirmation_reconnects_to_support(self):
        async def scenario():
            self.secondary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            client = self.secondary.client

            async def ignored_move(_target):
                pass

            client.move_to = ignored_move
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            self.assertFalse(client.connected)
            self.assertTrue(self.primary.client.is_playing())

        asyncio.run(scenario())

    def test_disconnects_when_both_channels_become_empty(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            await self.cog.reconcile(self.guild)
            client = self.primary.client
            self.primary.members = []
            await self.cog.reconcile(self.guild)
            return client
        client = asyncio.run(scenario())
        self.assertEqual(client.disconnect_calls, 1)
        self.assertFalse(client.connected)

    def test_does_not_take_over_a_voice_client_owned_by_another_cog(self):
        async def scenario():
            other_channel = FakeVoiceChannel(999, self.guild)
            self.primary.members = [FakeMember()]
            existing = FakeVoiceClient(self.guild, other_channel, self.bot)
            existing.playing = True
            self.bot.voice_clients.append(existing)
            await self.cog.reconcile(self.guild)
            return existing
        existing = asyncio.run(scenario())
        self.assertTrue(existing.connected)
        self.assertEqual(self.primary.connect_calls, 0)
        self.assertEqual(existing.move_calls, [])

    def test_voice_connection_failure_is_handled(self):
        self.primary.members = [FakeMember()]
        self.primary.connect_error = RuntimeError("voice unavailable")
        asyncio.run(self.cog.reconcile(self.guild))
        self.assertEqual(self.primary.connect_calls, 1)
        self.assertIsNone(self.primary.client)

    def test_simultaneous_voice_events_create_only_one_connection(self):
        async def scenario():
            self.primary.members = [FakeMember()]
            member = SimpleNamespace(bot=False, guild=self.guild)
            await asyncio.gather(
                self.cog.on_voice_state_update(member, None, None),
                self.cog.on_voice_state_update(member, None, None),
                self.cog.on_voice_state_update(member, None, None),
            )
        asyncio.run(scenario())
        self.assertEqual(self.primary.connect_calls, 1)
        self.assertEqual(self.primary.client.play_calls, 1)


if __name__ == "__main__":
    unittest.main()

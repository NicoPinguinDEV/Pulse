"""Priority-based automatic music for the two BOCHUM RP voice channels."""
from __future__ import annotations

import asyncio
from pathlib import Path

import discord
from discord.ext import commands, tasks

import pulse_ids
from cogs.voice_support import get_config as get_voice_support_config
from pulse_jobs import tracked
from pulse_waiting_music import waiting_music_path


PRIMARY_CHANNEL_ID = pulse_ids.AUTO_MUSIC_PRIMARY_CHANNEL_ID
SECONDARY_CHANNEL_ID = pulse_ids.AUTO_MUSIC_SECONDARY_CHANNEL_ID


def has_human_members(channel) -> bool:
    """Bots, including Pulse itself, never make an automatic-music channel occupied."""
    return any(not getattr(member, "bot", False) for member in getattr(channel, "members", []))


def select_priority_channel(guild):
    """Return the upper channel when occupied, otherwise the occupied lower channel."""
    primary = guild.get_channel(PRIMARY_CHANNEL_ID)
    secondary = guild.get_channel(SECONDARY_CHANNEL_ID)
    if primary is not None and has_human_members(primary):
        return primary
    if secondary is not None and has_human_members(secondary):
        return secondary
    return None


class WaitingMusicSource(discord.FFmpegOpusAudio):
    """Encode directly into Discord's 20 ms Opus packets in the FFmpeg process."""

    def __init__(self, path: Path):
        super().__init__(
            str(path),
            before_options="-stream_loop -1",
            options="-map 0:a:0 -vn -frame_duration 20 -page_duration 20000",
            bitrate=96,
        )

    def read(self) -> bytes:
        packet = super().read()
        # FFmpeg's Ogg stream starts with metadata packets, which aren't RTP audio.
        while packet.startswith((b"OpusHead", b"OpusTags")):
            packet = super().read()
        return packet


class AutoChannelMusic(commands.Cog):
    """Owns at most one auto-music voice client per guild and serializes every reconciliation."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._locks: dict[int, asyncio.Lock] = {}
        self._managed_voice_clients: dict[int, object] = {}
        # A VoiceSupport handoff prevents the auto-router from reconnecting between
        # stopping its player and the support cog claiming/connecting the shared VC.
        self._external_voice_pending: set[int] = set()
        self._external_voice_clients: dict[int, object] = {}
        self._recovery_tasks: dict[int, asyncio.Task] = {}
        self._missing_audio_logged = False

    def _music_path(self) -> Path | None:
        return waiting_music_path(get_voice_support_config())

    def _voice_client(self, guild_id: int):
        return next(
            (client for client in getattr(self.bot, "voice_clients", [])
             if getattr(getattr(client, "guild", None), "id", None) == guild_id),
            None,
        )

    def _owns_client(self, guild_id: int, voice_client) -> bool:
        return self._managed_voice_clients.get(guild_id) is voice_client

    async def _disconnect_managed(self, guild_id: int, voice_client) -> None:
        """Stop and release only a connection owned by this cog; retain ownership on transient failure."""
        try:
            if voice_client.is_playing() or voice_client.is_paused():
                voice_client.stop()
            await voice_client.disconnect(force=True)
        except (discord.ClientException, discord.HTTPException, RuntimeError) as exc:
            try:
                disconnected = not voice_client.is_connected()
            except Exception:
                disconnected = False
            if disconnected:
                self._managed_voice_clients.pop(guild_id, None)
            print(f"⚠️ Auto-Musik: Verbindung in Server {guild_id} konnte nicht beendet werden ({type(exc).__name__}).")
        else:
            self._managed_voice_clients.pop(guild_id, None)

    async def reconcile(self, guild) -> None:
        """Serialize state changes; every waiter recalculates the desired channel after the lock."""
        if guild is None:
            return
        lock = self._locks.setdefault(int(guild.id), asyncio.Lock())
        async with lock:
            await self._reconcile_locked(guild)

    async def yield_to_voice_support(self, guild_id: int) -> bool:
        """Stop only our own player and reserve the guild VC for the existing VoiceSupport cog."""
        guild_id = int(guild_id)
        lock = self._locks.setdefault(guild_id, asyncio.Lock())
        async with lock:
            voice_client = self._voice_client(guild_id)
            if voice_client is None or not self._owns_client(guild_id, voice_client):
                return False
            try:
                if voice_client.is_playing() or voice_client.is_paused():
                    voice_client.stop()
            except (discord.ClientException, RuntimeError) as exc:
                print(f"⚠️ Auto-Musik: Wiedergabe konnte für Voice-Support nicht gestoppt werden ({type(exc).__name__}).")
                return False
            self._managed_voice_clients.pop(guild_id, None)
            self._external_voice_pending.add(guild_id)
            return True

    def complete_voice_support_handoff(self, guild_id: int, voice_client) -> None:
        """Mark the exact client claimed by VoiceSupport as externally owned."""
        guild_id = int(guild_id)
        self._external_voice_pending.discard(guild_id)
        self._external_voice_clients[guild_id] = voice_client

    async def cancel_voice_support_handoff(self, guild_id: int) -> None:
        """Release a failed handoff and resume auto music when no other cog owns the VC."""
        guild_id = int(guild_id)
        self._external_voice_pending.discard(guild_id)
        self._external_voice_clients.pop(guild_id, None)
        guild = self.bot.get_guild(guild_id)
        if guild is not None:
            voice_client = self._voice_client(guild_id)
            target = select_priority_channel(guild)
            if (
                voice_client is not None
                and target is not None
                and getattr(getattr(voice_client, "channel", None), "id", None) == target.id
                and not voice_client.is_playing()
                and not voice_client.is_paused()
            ):
                self._managed_voice_clients[guild_id] = voice_client
            await self.reconcile(guild)

    async def _reconcile_locked(self, guild) -> None:
        guild_id = int(guild.id)
        # Keep the shared connection exclusively with VoiceSupport between our
        # stop/release and the support cog's successful play. The pending state
        # closes the race caused by the bot's own disconnect/connect voice events.
        if guild_id in self._external_voice_pending:
            return
        voice_client = self._voice_client(guild_id)
        delegated = self._external_voice_clients.get(guild_id)
        if delegated is not None:
            if voice_client is delegated and delegated.is_connected():
                return
            self._external_voice_clients.pop(guild_id, None)

        target = select_priority_channel(guild)
        owned = self._owns_client(guild_id, voice_client) if voice_client else False

        if target is None:
            if owned:
                await self._disconnect_managed(guild_id, voice_client)
            return

        audio_path = self._music_path()
        if audio_path is None:
            if owned:
                # A runtime config change must stop an already-running auto player too.
                await self._disconnect_managed(guild_id, voice_client)
            if not self._missing_audio_logged:
                print("⚠️ Auto-Musik: Keine aktive Voice-Support-Wartemusik konfiguriert; automatische Wiedergabe bleibt aus.")
                self._missing_audio_logged = True
            return
        self._missing_audio_logged = False

        if voice_client is not None:
            try:
                if not voice_client.is_connected() or not getattr(voice_client, "channel", None):
                    await voice_client.disconnect(force=True)
                    self._managed_voice_clients.pop(guild_id, None)
                    voice_client = None
                    owned = False
            except (discord.ClientException, discord.HTTPException, RuntimeError):
                self._managed_voice_clients.pop(guild_id, None)
                voice_client = None
                owned = False

        if voice_client is not None and voice_client.channel and voice_client.channel.id != target.id:
            # Voice-Support and other voice features share the guild's single Discord voice
            # connection. Never take over a connection that this cog does not own.
            if not owned:
                print(
                    f"ℹ️ Auto-Musik: Server {guild_id} nutzt bereits eine andere Voice-Funktion "
                    f"in Kanal {voice_client.channel.id}; diese Verbindung wird nicht verdrängt."
                )
                return
            try:
                await voice_client.move_to(target)
            except (discord.ClientException, discord.Forbidden, discord.HTTPException, RuntimeError) as exc:
                print(f"⚠️ Auto-Musik: Kanalwechsel zu {target.id} fehlgeschlagen ({type(exc).__name__}); versuche Neuverbindung.")
                try:
                    await voice_client.disconnect(force=True)
                except (discord.ClientException, discord.HTTPException, RuntimeError):
                    try:
                        still_connected = voice_client.is_connected()
                    except Exception:
                        still_connected = False
                    if still_connected:
                        # Keep ownership; the next voice event/recovery retries the move.
                        return
                self._managed_voice_clients.pop(guild_id, None)
                voice_client = None
                owned = False

        if voice_client is not None and not owned:
            # Do not adopt an idle client created by VoiceSupport or another cog.
            print(
                f"ℹ️ Auto-Musik: Server {guild_id} nutzt bereits eine andere Voice-Funktion "
                f"in Kanal {getattr(getattr(voice_client, 'channel', None), 'id', 'unbekannt')}; "
                "diese Verbindung wird nicht verdrängt."
            )
            return

        if voice_client is None:
            try:
                voice_client = await target.connect(self_deaf=True)
            except (discord.ClientException, discord.Forbidden, discord.HTTPException,
                    asyncio.TimeoutError, OSError, RuntimeError) as exc:
                print(f"⚠️ Auto-Musik: Verbindung mit Kanal {target.id} fehlgeschlagen ({type(exc).__name__}).")
                return
            self._managed_voice_clients[guild_id] = voice_client

        try:
            if voice_client.is_playing() or voice_client.is_paused():
                current_path = getattr(getattr(voice_client, "source", None), "pulse_waiting_path", audio_path)
                if current_path == audio_path:
                    return
                voice_client.stop()

            source = WaitingMusicSource(audio_path)
            source.pulse_waiting_path = audio_path

            def after_playback(error):
                if error:
                    print(f"⚠️ Auto-Musik: Wiedergabe in Server {guild_id} beendet ({type(error).__name__}).")
                # The input loops indefinitely. A player that still owns
                # this source and hits EOF needs recovery even without an error.
                if getattr(voice_client, "source", None) is source:
                    self._schedule_recovery(guild_id)

            try:
                voice_client.play(source, after=after_playback)
            except Exception:
                source.cleanup()
                raise
            print(f"🎵 Auto-Musik gestartet · Server {guild_id} · Kanal {target.id}")
        except (discord.ClientException, discord.Forbidden, discord.HTTPException, OSError, RuntimeError) as exc:
            print(f"⚠️ Auto-Musik: Wiedergabe in Kanal {target.id} fehlgeschlagen ({type(exc).__name__}).")
            try:
                await voice_client.disconnect(force=True)
            except (discord.ClientException, discord.HTTPException, RuntimeError):
                try:
                    still_connected = voice_client.is_connected()
                except Exception:
                    still_connected = False
                if not still_connected:
                    self._managed_voice_clients.pop(guild_id, None)
            else:
                self._managed_voice_clients.pop(guild_id, None)
            # Retry a transient FFmpeg/voice failure without creating a second client.
            self._schedule_recovery(guild_id)

    def _schedule_recovery(self, guild_id: int) -> None:
        """A single tracked recovery task per guild prevents duplicate players after FFmpeg errors."""
        def schedule():
            current = self._recovery_tasks.get(guild_id)
            if current is None or current.done():
                task = self.bot.loop.create_task(self._recover(guild_id), name=f"pulse-auto-music-recovery-{guild_id}")
                self._recovery_tasks[guild_id] = task

        try:
            self.bot.loop.call_soon_threadsafe(schedule)
        except RuntimeError:
            pass

    async def _recover(self, guild_id: int) -> None:
        try:
            await asyncio.sleep(2)
            guild = self.bot.get_guild(guild_id)
            if guild is not None:
                await self.reconcile(guild)
        finally:
            self._recovery_tasks.pop(guild_id, None)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        bot_user_id = getattr(getattr(self.bot, "user", None), "id", None)
        if getattr(member, "bot", False) and getattr(member, "id", None) != bot_user_id:
            return
        # The bot's own event must be reconciled for external disconnect/move recovery;
        # has_human_members() still excludes every bot from occupancy decisions.
        await self.reconcile(member.guild)

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in list(getattr(self.bot, "guilds", []) or []):
            await self.reconcile(guild)

    async def cog_load(self):
        self.refresh_music_selection.start()

    @tasks.loop(seconds=30)
    @tracked("Warteraum-Musikauswahl", 30, pausable=False)
    async def refresh_music_selection(self):
        for guild_id in tuple(self._managed_voice_clients):
            guild = self.bot.get_guild(guild_id)
            if guild is not None:
                await self.reconcile(guild)

    def cog_unload(self):
        self.refresh_music_selection.cancel()
        for task in tuple(self._recovery_tasks.values()):
            task.cancel()
        self._recovery_tasks.clear()


async def setup(bot: commands.Bot):
    await bot.add_cog(AutoChannelMusic(bot))

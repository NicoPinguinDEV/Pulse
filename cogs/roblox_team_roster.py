"""Persistent Roblox roster panel for BOCHUM RP team members.

Members provide only their Roblox username. Discord identity and current team
role are derived from Discord; IC-rights status is selected from a fixed menu.
"""

from __future__ import annotations

import asyncio
import math
import re
import sqlite3
from datetime import datetime, timezone

import discord
from pulse_discord_icons import PulseEmbed
from discord.ext import commands

import pulse_paths
import pulse_sqlite
from pulse_embed_design import color as pulse_color, footer_text as pulse_footer_text
from pulse_interactions import PulseView
from pulse_nickname_utils import automatic_role_prefix, split_absence_suffix, strip_pulse_prefixes
from pulse_team_roles import discord_role_sort_key
import pulse_ids

ROSTER_CHANNEL_ID = pulse_ids.ROBLOX_TEAM_ROSTER_CHANNEL_ID
ROSTER_DB_NAME = pulse_paths.data_file("roblox_team_roster.db")
PAGE_SIZE = 20
LEADERSHIP_ROLE_ID = pulse_ids.TEAM_HIRE_GROUP_ROLE_IDS["fuehrungsebene"]
IC_RIGHTS_AVAILABLE = "available"
IC_RIGHTS_NEEDED = "needed"
IC_RIGHTS_LABELS = {
    IC_RIGHTS_AVAILABLE: "✅ Vorhanden",
    IC_RIGHTS_NEEDED: "🕒 Werden benötigt",
    "unknown": "⚪ Noch nicht angegeben",
}
USERNAME_PATTERN = re.compile(r"(?=.{3,20}\Z)[A-Za-z0-9]+(?:_[A-Za-z0-9]+)?\Z")


def normalize_roblox_username(value: object) -> str:
    """Validate the Roblox username format without silently changing the name."""
    username = str(value or "").strip()
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError("Der Roblox-Benutzername muss 3–20 Zeichen haben und darf nur Buchstaben, Zahlen und Unterstriche enthalten.")
    return username


def notruf_hamburg_commands(username: object, display_name: object, role_name: object, *,
                            in_character: bool = False) -> tuple[str, str]:
    username = normalize_roblox_username(username)
    nickname, _ = split_absence_suffix(display_name)
    parts = [part.strip() for part in (nickname or "").split("|", 2)]
    if len(parts) > 1 and parts[0].casefold() == "borp":
        parts.pop(0)
    nickname = strip_pulse_prefixes(parts[0]) or username
    rank = automatic_role_prefix(role_name).removesuffix(" ✗")
    # One line per command, with no characters that can end its Discord code block.
    nickname = " ".join(nickname.replace("`", "").split()) or username
    rank = " ".join(rank.replace("`", "").replace("|", " ").split()) or "Team"
    status = "IC" if in_character else "OOC"
    return f"/nametag set {username} BORP | {nickname} | {rank} | {status}", f"/fly {username}"


def _role_id(role_id: int) -> int:
    import webserver

    return webserver.resolve_backup_role_id(role_id)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class RobloxTeamRosterCog(commands.Cog):
    """Owns the Roblox roster database, persistent panel and live display."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.view = RobloxRosterView(self)
        self.channel = None
        self.message = None
        self._panel_ready = False
        self._setup_lock = asyncio.Lock()
        self._refresh_lock = asyncio.Lock()
        self.init_db()

    def init_db(self) -> None:
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS roblox_team_roster (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    roblox_username TEXT NOT NULL,
                    ic_rights_status TEXT NOT NULL DEFAULT 'unknown'
                        CHECK (ic_rights_status IN ('available', 'needed', 'unknown')),
                    team_role_id INTEGER,
                    team_role_name TEXT NOT NULL DEFAULT 'Teamrolle',
                    team_role_position INTEGER NOT NULL DEFAULT 0,
                    discord_name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS roblox_team_roster_panel (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_roblox_team_roster_guild_role
                ON roblox_team_roster (guild_id, team_role_position DESC, team_role_name)
                """
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _configured_team_role_ids() -> set[int]:
        """Use the same configured team-role source as the existing absence system."""
        try:
            import webserver

            values = (webserver.load_config() or {}).get("team_role_ids", [])
            return {
                int(value)
                for value in values
                if str(value).strip().isdigit() and int(value) > 0
            }
        except (ImportError, OSError, TypeError, ValueError, sqlite3.Error):
            return set()

    @classmethod
    def is_team_member(cls, member: object) -> bool:
        # Bots and administrators without a configured team role are not team-list members.
        if getattr(member, "bot", False):
            return False
        role_ids = cls._configured_team_role_ids()
        return bool(role_ids) and any(
            _safe_int(getattr(role, "id", 0)) in role_ids
            for role in (getattr(member, "roles", None) or ())
        )

    @classmethod
    def team_role_for(cls, member: object):
        role_ids = cls._configured_team_role_ids()
        matching = [
            role
            for role in (getattr(member, "roles", None) or ())
            if _safe_int(getattr(role, "id", 0)) in role_ids
        ]
        return sorted(matching, key=discord_role_sort_key)[0] if matching else None

    @staticmethod
    def is_leadership_member(member: object) -> bool:
        """Only the configured Führungsebene role may remove roster entries."""
        return any(
            _safe_int(getattr(role, "id", 0)) == LEADERSHIP_ROLE_ID
            for role in (getattr(member, "roles", None) or ())
        )

    @classmethod
    def is_eligible_for_ic_rights(cls, member: object) -> bool:
        if not cls.is_team_member(member):
            return False
        blocked_roles = {pulse_ids.WARN_IC_LOCK_ROLE_ID, _role_id(pulse_ids.WARN_IC_LOCK_ROLE_ID)}
        return all(_safe_int(getattr(role, "id", 0)) not in blocked_roles for role in member.roles)

    async def _notify_ic_rights_contacts(self, guild, member, username: str, *, registered: bool = False) -> None:
        eligible = self.is_eligible_for_ic_rights(member)
        name = discord.utils.escape_markdown(str(member.display_name))
        if registered:
            detail = "Teammitglied ohne IC-Sperre. Der Bedarf kann jetzt geprüft werden." if eligible else "Aktuell nicht zur Vergabe von IC-Rechten berechtigt."
            text = f"**Neuer Eintrag in der IC-Rechteliste**\n{name} · Roblox: `{username}`\n{detail}"
        elif eligible:
            text = f"**IC-Rechte können jetzt vergeben werden**\n{name} · Roblox: `{username}`\nDer Eintrag hat aktuell keine IC-Sperre."
        else:
            return
        channel = self.channel
        if channel is not None and channel.guild.id == guild.id:
            text += f"\n[IC-Rechteliste öffnen](https://discord.com/channels/{guild.id}/{channel.id})"
        failures = 0
        for user_id in pulse_ids.IC_RIGHTS_NOTIFICATION_USER_IDS:
            try:
                recipient = guild.get_member(user_id) or await guild.fetch_member(user_id)
                if not recipient.bot:
                    await recipient.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                failures += 1
        if failures:
            print(f"⚠️ IC-Rechteliste: {failures} Direktnachrichten an die IC-Ansprechpartner konnten nicht zugestellt werden.")

    @staticmethod
    def _role_snapshot(member: object, role: object | None) -> tuple[int | None, str, int]:
        if role is not None:
            return (
                _safe_int(getattr(role, "id", 0)) or None,
                str(getattr(role, "name", "Teamrolle"))[:100],
                _safe_int(getattr(role, "position", 0)),
            )
        permissions = getattr(member, "guild_permissions", None)
        if getattr(permissions, "administrator", False):
            return None, "Administrator", 0
        return None, "Teamrolle", 0

    def get_entry(self, guild_id: int, user_id: int) -> dict | None:
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            row = conn.execute(
                """
                SELECT guild_id, user_id, roblox_username, ic_rights_status,
                       team_role_id, team_role_name, team_role_position,
                       discord_name, created_at, updated_at
                FROM roblox_team_roster
                WHERE guild_id = ? AND user_id = ?
                """,
                (int(guild_id), int(user_id)),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        keys = (
            "guild_id", "user_id", "roblox_username", "ic_rights_status",
            "team_role_id", "team_role_name", "team_role_position",
            "discord_name", "created_at", "updated_at",
        )
        return dict(zip(keys, row))

    def get_entries(self, guild_id: int) -> list[dict]:
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            rows = conn.execute(
                """
                SELECT guild_id, user_id, roblox_username, ic_rights_status,
                       team_role_id, team_role_name, team_role_position,
                       discord_name, created_at, updated_at
                FROM roblox_team_roster
                WHERE guild_id = ?
                """,
                (int(guild_id),),
            ).fetchall()
        finally:
            conn.close()
        keys = (
            "guild_id", "user_id", "roblox_username", "ic_rights_status",
            "team_role_id", "team_role_name", "team_role_position",
            "discord_name", "created_at", "updated_at",
        )
        return [dict(zip(keys, row)) for row in rows]

    def create_entry(self, guild_id: int, member: object, username: str, role: object | None) -> bool:
        username = normalize_roblox_username(username)
        role_id, role_name, role_position = self._role_snapshot(member, role)
        now = _utc_now()
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            conn.execute(
                """
                INSERT INTO roblox_team_roster (
                    guild_id, user_id, roblox_username, ic_rights_status,
                    team_role_id, team_role_name, team_role_position,
                    discord_name, created_at, updated_at
                ) VALUES (?, ?, ?, 'unknown', ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(guild_id),
                    int(getattr(member, "id")),
                    username,
                    role_id,
                    role_name,
                    role_position,
                    str(getattr(member, "display_name", getattr(member, "name", "Discord-Mitglied")))[:100],
                    now,
                    now,
                ),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()

    def update_username(self, guild_id: int, user_id: int, username: str) -> bool:
        username = normalize_roblox_username(username)
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            cursor = conn.execute(
                """
                UPDATE roblox_team_roster
                SET roblox_username = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (username, _utc_now(), int(guild_id), int(user_id)),
            )
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()

    def set_ic_rights(self, guild_id: int, user_id: int, status: str) -> bool:
        if status not in {IC_RIGHTS_AVAILABLE, IC_RIGHTS_NEEDED}:
            return False
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            cursor = conn.execute(
                """
                UPDATE roblox_team_roster
                SET ic_rights_status = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ? AND ic_rights_status <> ?
                """,
                (status, _utc_now(), int(guild_id), int(user_id), status),
            )
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()

    def update_member_snapshot(self, guild_id: int, member: object, role: object | None) -> bool:
        # Keep the roster entry when the last team role is removed; only its
        # cached team status changes. The IC-rights record remains untouched.
        role_id, role_name, role_position = (
            self._role_snapshot(member, role)
            if role is not None
            else (None, "Nicht mehr im Team", 0)
        )
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            cursor = conn.execute(
                """
                UPDATE roblox_team_roster
                SET team_role_id = ?, team_role_name = ?, team_role_position = ?,
                    discord_name = ?, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (
                    role_id,
                    role_name,
                    role_position,
                    str(getattr(member, "display_name", getattr(member, "name", "Discord-Mitglied")))[:100],
                    _utc_now(),
                    int(guild_id),
                    int(getattr(member, "id")),
                ),
            )
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()

    def mark_member_left_server(self, guild_id: int, user_id: int) -> bool:
        """Keep the IC-rights record but mark that the Discord member left the guild."""
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            cursor = conn.execute(
                """
                UPDATE roblox_team_roster
                SET team_role_id = NULL, team_role_name = 'Server verlassen',
                    team_role_position = 0, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (_utc_now(), int(guild_id), int(user_id)),
            )
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()

    def update_role_metadata(self, guild_id: int, role: object) -> bool:
        """Refresh cached role names/positions when a configured Discord role changes."""
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            cursor = conn.execute(
                """
                UPDATE roblox_team_roster
                SET team_role_name = ?, team_role_position = ?, updated_at = ?
                WHERE guild_id = ? AND team_role_id = ?
                """,
                (
                    str(getattr(role, "name", "Teamrolle"))[:100],
                    _safe_int(getattr(role, "position", 0)),
                    _utc_now(),
                    int(guild_id),
                    int(getattr(role, "id")),
                ),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()

    def delete_entry(self, guild_id: int, user_id: int) -> bool:
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            cursor = conn.execute(
                "DELETE FROM roblox_team_roster WHERE guild_id = ? AND user_id = ?",
                (int(guild_id), int(user_id)),
            )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()

    def _panel_message_id(self, guild_id: int) -> int | None:
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            row = conn.execute(
                "SELECT message_id FROM roblox_team_roster_panel WHERE guild_id = ?",
                (int(guild_id),),
            ).fetchone()
        finally:
            conn.close()
        return _safe_int(row[0]) if row and row[0] else None

    def _save_panel_message(self, guild_id: int, channel_id: int, message_id: int) -> None:
        conn = pulse_sqlite.connect(ROSTER_DB_NAME, row_factory=None)
        try:
            conn.execute(
                """
                INSERT INTO roblox_team_roster_panel (guild_id, channel_id, message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    channel_id = excluded.channel_id,
                    message_id = excluded.message_id
                """,
                (int(guild_id), int(channel_id), int(message_id)),
            )
            conn.commit()
        finally:
            conn.close()

    def _sort_entries(self, guild: discord.Guild, rows: list[dict]) -> list[dict]:
        def key(row: dict):
            user_id = int(row["user_id"])
            member = guild.get_member(user_id)
            current_role = self.team_role_for(member) if member is not None else None
            if current_role is not None:
                # The highest configured role is recalculated from live positions.
                # A different configured role may have moved above the previously saved role.
                role_key = discord_role_sort_key(current_role)
            else:
                role_id = _safe_int(row.get("team_role_id"))
                role = guild.get_role(role_id) if role_id else None
                if role is not None:
                    role_key = discord_role_sort_key(role)
                else:
                    role_key = (-_safe_int(row.get("team_role_position")), -role_id)
            return (*role_key, str(row.get("discord_name") or "").casefold(), user_id)

        return sorted(rows, key=key)

    def build_embed(self, guild: discord.Guild, page: int = 0) -> discord.Embed:
        """Render a compact, readable roster without exposing Discord snowflake IDs."""
        rows = self._sort_entries(guild, self.get_entries(guild.id))
        total_pages = max(1, math.ceil(len(rows) / PAGE_SIZE))
        page = max(0, min(int(page), total_pages - 1))
        start = page * PAGE_SIZE
        visible = rows[start:start + PAGE_SIZE]

        available_count = sum(row.get("ic_rights_status") == IC_RIGHTS_AVAILABLE for row in rows)
        needed_count = sum(row.get("ic_rights_status") == IC_RIGHTS_NEEDED for row in rows)
        unknown_count = len(rows) - available_count - needed_count

        embed = PulseEmbed(
            title="🎮 ROBLOX-TEAMLISTE",
            description=(
                "**BOCHUM RP · TEAMÜBERSICHT**\n"
                "Alle registrierten Roblox-Namen auf einen Blick. "
                "Discord-Anzeigename und Teamrolle werden automatisch übernommen. "
                "Ehemalige Teammitglieder bleiben gespeichert, bis die Führungsebene sie entfernt."
            ),
            color=pulse_color("brand"),
        )
        embed.add_field(name="MITGLIEDER", value=f"**{len(rows)}**", inline=True)
        embed.add_field(name="IC-RECHTE VORHANDEN", value=f"**{available_count}**", inline=True)
        embed.add_field(name="IC-RECHTE BENÖTIGT", value=f"**{needed_count}**", inline=True)
        embed.add_field(name="STATUS OFFEN", value=f"**{unknown_count}**", inline=True)

        if not visible:
            embed.add_field(
                name="Noch keine Einträge",
                value="Das Team kann sich über **Roblox-Namen eintragen** hinzufügen.",
                inline=False,
            )

        for row in visible:
            member = guild.get_member(int(row["user_id"]))
            role_name = str(row.get("team_role_name") or "Teamrolle")
            if member is not None:
                current_role = self.team_role_for(member)
                if current_role is not None:
                    role_name = str(current_role.name)
                else:
                    role_name = "Nicht mehr im Team"

            # Embed fields do not resolve raw <@id> mention strings into readable names.
            # Prefer the live server nickname/display name and fall back to the stored snapshot.
            display_name = (
                getattr(member, "display_name", None) if member is not None else None
            ) or row.get("discord_name") or "Unbekanntes Mitglied"
            display_name = discord.utils.escape_mentions(
                discord.utils.escape_markdown(str(display_name).strip())
            )[:100]
            role_name = discord.utils.escape_markdown(role_name)[:100]
            # Usernames are validated to ASCII letters, numbers and underscores; keep them literal inside code formatting.
            username = str(row["roblox_username"])[:20]
            ic_status = IC_RIGHTS_LABELS.get(
                str(row.get("ic_rights_status")), IC_RIGHTS_LABELS["unknown"]
            )
            embed.add_field(
                name=f"{display_name} · {role_name}",
                value=f"**Roblox:** `{username}`\n**IC-Rechte:** {ic_status}",
                inline=False,
            )

        embed.set_footer(
            text=pulse_footer_text(
                f"{len(rows)} Mitglieder · Seite {page + 1}/{total_pages}"
            )
        )
        return embed

    def _configure_page_buttons(self, guild: discord.Guild) -> None:
        rows = self._sort_entries(guild, self.get_entries(guild.id))
        pages = max(1, math.ceil(len(rows) / PAGE_SIZE))
        self.view.page = max(0, min(self.view.page, pages - 1))
        self.view.previous_button.disabled = self.view.page <= 0
        self.view.next_button.disabled = self.view.page >= pages - 1
        start = self.view.page * PAGE_SIZE
        options = [
            discord.SelectOption(
                label=str(row["discord_name"])[:100],
                description=f'Roblox: {row["roblox_username"]}'[:100],
                value=str(row["user_id"]),
            )
            for row in rows[start:start + PAGE_SIZE]
        ]
        self.view.commands_select.disabled = not options
        self.view.commands_select.options = options or [discord.SelectOption(label="Keine Einträge", value="none")]

    async def _show_commands(self, interaction: discord.Interaction, user_id: int) -> None:
        guild = interaction.guild
        if guild is None or not (self.is_team_member(interaction.user) or self.is_leadership_member(interaction.user)):
            await interaction.response.send_message("❌ Diese Befehle sind für Teammitglieder.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        entry = self.get_entry(guild.id, user_id)
        member = guild.get_member(user_id) if entry else None
        if entry and member is None:
            try:
                member = await guild.fetch_member(user_id)
            except discord.HTTPException:
                pass
        role = self.team_role_for(member) if member is not None else None
        if entry is None or role is None or not self.is_eligible_for_ic_rights(member):
            await interaction.followup.send("Für diesen Eintrag können aktuell keine IC-Rechte vorbereitet werden.", ephemeral=True)
            return
        try:
            nametag, fly = notruf_hamburg_commands(entry["roblox_username"], member.display_name, role.name)
        except ValueError:
            await interaction.followup.send("Der gespeicherte Roblox-Name ist ungültig.", ephemeral=True)
            return
        await interaction.followup.send(
            f"**Nametag**\n```\n{nametag}\n```\n**Fly**\n```\n{fly}\n```",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def ensure_panel(self) -> None:
        if self._panel_ready:
            return
        async with self._setup_lock:
            if self._panel_ready:
                return
            channel = self.bot.get_channel(ROSTER_CHANNEL_ID)
            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(ROSTER_CHANNEL_ID)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                    print(f"⚠️ Roblox-Namensliste: Kanal {ROSTER_CHANNEL_ID} nicht erreichbar ({type(exc).__name__}).")
                    return
            guild = getattr(channel, "guild", None)
            if guild is None or not hasattr(channel, "send"):
                print("⚠️ Roblox-Namensliste: Die konfigurierte Kanal-ID ist kein beschreibbarer Server-Textkanal.")
                return

            self.channel = channel
            message_id = self._panel_message_id(guild.id)
            if message_id:
                try:
                    self.message = await channel.fetch_message(message_id)
                except discord.NotFound:
                    self.message = None
                except (discord.Forbidden, discord.HTTPException) as exc:
                    print(f"⚠️ Roblox-Namensliste: Bestehende Panel-Nachricht nicht lesbar ({type(exc).__name__}).")
                    return

            if self.message is None:
                self.view.page = 0
                self._configure_page_buttons(guild)
                self.message = await channel.send(
                    embed=self.build_embed(guild, 0),
                    view=self.view,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                self._save_panel_message(guild.id, channel.id, self.message.id)
            else:
                await self.refresh_panel()
            self._panel_ready = True
            print(f"✅ Roblox-Namensliste im Kanal {ROSTER_CHANNEL_ID} ist bereit.")

    async def refresh_panel(self) -> None:
        if self.channel is None or self.message is None:
            return
        async with self._refresh_lock:
            guild = self.channel.guild
            try:
                self._configure_page_buttons(guild)
                embed = self.build_embed(guild, self.view.page)
                try:
                    await self.message.edit(
                        embed=embed,
                        view=self.view,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                except discord.NotFound:
                    # Recreate a deleted panel immediately; do not make recovery depend on a bot restart.
                    self.message = await self.channel.send(
                        embed=embed,
                        view=self.view,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    self._save_panel_message(guild.id, self.channel.id, self.message.id)
                    self._panel_ready = True
                    print("🛠️ Roblox-Namensliste: Gelöschtes Panel wurde automatisch neu erstellt.")
            except sqlite3.Error as exc:
                print(f"⚠️ Roblox-Namensliste: Datenbankfehler bei der Listenaktualisierung ({type(exc).__name__}).")
            except (discord.Forbidden, discord.HTTPException) as exc:
                print(f"⚠️ Roblox-Namensliste: Aktualisierung fehlgeschlagen ({type(exc).__name__}).")

    async def _change_page(self, interaction: discord.Interaction, delta: int) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Diese Funktion ist nur auf dem Server verfügbar.", ephemeral=True)
            return
        total = len(self.get_entries(interaction.guild.id))
        pages = max(1, math.ceil(total / PAGE_SIZE))
        self.view.page = max(0, min(self.view.page + delta, pages - 1))
        self._configure_page_buttons(interaction.guild)
        await interaction.response.edit_message(
            embed=self.build_embed(interaction.guild, self.view.page),
            view=self.view,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def _open_register(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or not self.is_team_member(interaction.user):
            await interaction.response.send_message("❌ Nur Teammitglieder können sich eintragen.", ephemeral=True)
            return
        if self.get_entry(interaction.guild.id, interaction.user.id):
            await interaction.response.send_message(
                "ℹ️ Du hast bereits einen Eintrag. Nutze **Eigenen Eintrag bearbeiten**, um deinen Roblox-Namen zu ändern.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(RobloxUsernameModal(self, editing=False))

    async def _open_edit(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or not self.is_team_member(interaction.user):
            await interaction.response.send_message("❌ Nur Teammitglieder können ihren Eintrag bearbeiten.", ephemeral=True)
            return
        entry = self.get_entry(interaction.guild.id, interaction.user.id)
        if entry is None:
            await interaction.response.send_message(
                "ℹ️ Du hast noch keinen Eintrag. Nutze zuerst **Roblox-Namen eintragen**.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(
            RobloxUsernameModal(self, editing=True, current_username=entry["roblox_username"])
        )

    async def _set_ic_rights(self, interaction: discord.Interaction, status: str) -> None:
        if interaction.guild is None or not self.is_team_member(interaction.user):
            await interaction.response.send_message("❌ Nur Teammitglieder können diesen Status ändern.", ephemeral=True)
            return
        if status not in {IC_RIGHTS_AVAILABLE, IC_RIGHTS_NEEDED}:
            await interaction.response.send_message("❌ Ungültige Auswahl.", ephemeral=True)
            return
        entry = self.get_entry(interaction.guild.id, interaction.user.id)
        if entry is None:
            await interaction.response.send_message(
                "ℹ️ Trage zuerst deinen Roblox-Benutzernamen ein. Danach kannst du hier deinen IC-Rechte-Status auswählen.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        changed = self.set_ic_rights(interaction.guild.id, interaction.user.id, status)
        if changed:
            await self.refresh_panel()
            await interaction.followup.send(
                f"✅ Dein IC-Rechte-Status wurde auf **{IC_RIGHTS_LABELS[status]}** gesetzt.",
                ephemeral=True,
            )
        else:
            latest = self.get_entry(interaction.guild.id, interaction.user.id)
            message = "ℹ️ Dieser Status ist schon gespeichert." if latest else "❌ Dein Eintrag konnte nicht aktualisiert werden."
            await interaction.followup.send(message, ephemeral=True)
        if changed and status == IC_RIGHTS_NEEDED:
            await self._notify_ic_rights_contacts(interaction.guild, interaction.user, entry["roblox_username"])

    async def _open_remove_entry(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message(
                "Diese Funktion ist nur auf dem Server verfügbar.", ephemeral=True
            )
            return
        if not self.is_leadership_member(interaction.user):
            await interaction.response.send_message(
                "❌ Nur Mitglieder der Führungsebene dürfen Einträge aus der IC-Rechteliste entfernen.",
                ephemeral=True,
            )
            return

        rows = self._sort_entries(
            interaction.guild, self.get_entries(interaction.guild.id)
        )
        total_pages = max(1, math.ceil(len(rows) / PAGE_SIZE))
        page = max(0, min(int(self.view.page), total_pages - 1))
        self.view.page = page
        visible = rows[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
        if not visible:
            await interaction.response.send_message(
                "ℹ️ Auf dieser Seite befinden sich keine Einträge.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"Wähle einen Eintrag von Seite **{page + 1}/{total_pages}** aus. "
            "Nur die Führungsebene kann diese Entfernung bestätigen.",
            view=RobloxRosterRemovalView(self, interaction.guild.id, visible),
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_ready(self):
        await self.ensure_panel()

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.roles == after.roles and before.display_name == after.display_name:
            return
        entry = self.get_entry(after.guild.id, after.id)
        if entry is None:
            return
        if self.is_team_member(after):
            self.update_member_snapshot(
                after.guild.id, after, self.team_role_for(after)
            )
        else:
            # Losing team roles must never erase the IC-rights record.
            self.update_member_snapshot(after.guild.id, after, None)
        await self.refresh_panel()
        if (
            before.roles != after.roles
            and entry["ic_rights_status"] != IC_RIGHTS_AVAILABLE
            and self.is_eligible_for_ic_rights(after)
            and not self.is_eligible_for_ic_rights(before)
        ):
            await self._notify_ic_rights_contacts(after.guild, after, entry["roblox_username"])

    async def _sync_guild_team_roles(self, guild: discord.Guild, reason: str) -> None:
        """Recalculate role snapshots for every saved member after hierarchy changes."""
        changed = False
        for entry in self.get_entries(guild.id):
            user_id = int(entry["user_id"])
            member = guild.get_member(user_id)
            if member is None:
                try:
                    member = await guild.fetch_member(user_id)
                except discord.NotFound:
                    changed = self.mark_member_left_server(
                        guild.id, user_id
                    ) or changed
                    continue
                except (discord.Forbidden, discord.HTTPException) as exc:
                    print(
                        "⚠️ Roblox-Namensliste: Mitglied bei Rollen-Synchronisierung "
                        f"({reason}) nicht prüfbar ({type(exc).__name__}); Eintrag bleibt vorerst erhalten."
                    )
                    continue

            if self.is_team_member(member):
                changed = self.update_member_snapshot(
                    guild.id, member, self.team_role_for(member)
                ) or changed
            else:
                changed = self.update_member_snapshot(
                    guild.id, member, None
                ) or changed

        if changed:
            await self.refresh_panel()
        elif self.channel is not None and self.message is not None:
            # Even without a snapshot change, the Discord role hierarchy may have
            # changed the visible order of the list.
            await self.refresh_panel()

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role):
        if before.name == after.name and before.position == after.position:
            return
        if int(after.id) not in self._configured_team_role_ids():
            return
        await self._sync_guild_team_roles(after.guild, "Rollenänderung")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        """Re-evaluate saved members when a configured or previously assigned role is deleted."""
        guild = role.guild
        stored_role_used = any(
            _safe_int(entry.get("team_role_id")) == int(role.id)
            for entry in self.get_entries(guild.id)
        )
        if int(role.id) not in self._configured_team_role_ids() and not stored_role_used:
            return
        await self._sync_guild_team_roles(guild, "Rollenlöschung")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        # A returning member keeps their existing record; refresh only the role snapshot.
        if self.get_entry(member.guild.id, member.id) is None:
            return
        role = self.team_role_for(member) if self.is_team_member(member) else None
        self.update_member_snapshot(member.guild.id, member, role)
        await self.refresh_panel()

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        # Leaving Discord is not authorization to erase a person's IC-rights record.
        if self.mark_member_left_server(member.guild.id, member.id):
            await self.refresh_panel()


class RobloxRosterRemovalSelect(discord.ui.Select):
    """Ephemeral, page-scoped removal selector for Führungsebene members."""

    def __init__(self, cog: RobloxTeamRosterCog, guild_id: int, entries: list[dict]):
        self.cog = cog
        self.guild_id = int(guild_id)
        options = []
        for entry in entries[:PAGE_SIZE]:
            display_name = str(entry.get("discord_name") or "Unbekannt")[:55]
            username = str(entry.get("roblox_username") or "")[:20]
            role_name = str(entry.get("team_role_name") or "Unbekannt")[:45]
            status = IC_RIGHTS_LABELS.get(
                str(entry.get("ic_rights_status")), IC_RIGHTS_LABELS["unknown"]
            )
            options.append(
                discord.SelectOption(
                    label=f"{display_name} · {username}"[:100],
                    value=str(int(entry["user_id"])),
                    description=f"{role_name} · {status}"[:100],
                )
            )
        super().__init__(
            placeholder="Eintrag von dieser Listenseite auswählen",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="pulse_roblox_roster:remove_select",
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None or int(interaction.guild.id) != self.guild_id:
            await interaction.response.send_message(
                "❌ Diese Auswahl gehört zu einem anderen Server.",
                ephemeral=True,
            )
            return
        # Re-check the role at confirmation time; opening the selector is not enough.
        if not self.cog.is_leadership_member(interaction.user):
            await interaction.response.send_message(
                "❌ Nur Mitglieder der Führungsebene dürfen Einträge entfernen.",
                ephemeral=True,
            )
            return

        user_id = _safe_int(self.values[0])
        entry = self.cog.get_entry(self.guild_id, user_id)
        if entry is None:
            await interaction.response.send_message(
                "ℹ️ Dieser Eintrag wurde bereits entfernt. Bitte öffne die Auswahl erneut.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        if self.cog.delete_entry(self.guild_id, user_id):
            await self.cog.refresh_panel()
            display_name = discord.utils.escape_mentions(
                discord.utils.escape_markdown(
                    str(entry.get("discord_name") or "Unbekannt")
                )
            )[:80]
            await interaction.followup.send(
                f"✅ **{display_name}** wurde aus der IC-Rechteliste entfernt.",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                "❌ Der Eintrag konnte nicht entfernt werden.",
                ephemeral=True,
            )


class RobloxRosterRemovalView(PulseView):
    """Short-lived private confirmation surface for leadership-only removals."""

    def __init__(self, cog: RobloxTeamRosterCog, guild_id: int, entries: list[dict]):
        super().__init__(timeout=120)
        self.add_item(RobloxRosterRemovalSelect(cog, guild_id, entries))


class RobloxUsernameModal(discord.ui.Modal):
    """One-field modal; during registration/editing members enter only their Roblox name."""

    def __init__(self, cog: RobloxTeamRosterCog, *, editing: bool, current_username: str = ""):
        super().__init__(title="Roblox-Namen bearbeiten" if editing else "Roblox-Namen eintragen")
        self.cog = cog
        self.editing = editing
        self.username = discord.ui.TextInput(
            label="Roblox-Benutzername",
            placeholder="z. B. Spieler123",
            min_length=3,
            max_length=20,
            required=True,
            default=current_username or None,
        )
        self.add_item(self.username)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None or not self.cog.is_team_member(interaction.user):
            await interaction.response.send_message("❌ Nur aktuelle Teammitglieder können den Eintrag speichern.", ephemeral=True)
            return
        try:
            username = normalize_roblox_username(self.username.value)
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        try:
            if self.editing:
                saved = self.cog.update_username(interaction.guild.id, interaction.user.id, username)
            else:
                role = self.cog.team_role_for(interaction.user)
                saved = self.cog.create_entry(interaction.guild.id, interaction.user, username, role)
            if not saved:
                message = (
                    "ℹ️ Dein Eintrag existiert nicht mehr. Bitte trage dich erneut ein."
                    if self.editing
                    else "ℹ️ Du hast bereits einen Eintrag. Bitte nutze die Bearbeiten-Funktion."
                )
                await interaction.followup.send(message, ephemeral=True)
                return
            await self.cog.refresh_panel()
            await interaction.followup.send(
                "✅ Dein Roblox-Benutzername wurde gespeichert." if not self.editing
                else "✅ Dein Roblox-Benutzername wurde aktualisiert.",
                ephemeral=True,
            )
            if not self.editing:
                await self.cog._notify_ic_rights_contacts(interaction.guild, interaction.user, username, registered=True)
        except (sqlite3.Error, OSError) as exc:
            print(f"⚠️ Roblox-Namensliste: Speichern fehlgeschlagen ({type(exc).__name__}).")
            await interaction.followup.send("❌ Dein Eintrag konnte wegen eines Speicherfehlers nicht gesichert werden. Bitte versuche es erneut.", ephemeral=True)


class ICRightsSelect(discord.ui.Select):
    def __init__(self, cog: RobloxTeamRosterCog):
        self.cog = cog
        super().__init__(
            placeholder="IC-Rechte: Status auswählen",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label="Ich habe bereits IC-Rechte", value=IC_RIGHTS_AVAILABLE, emoji="✅"),
                discord.SelectOption(label="Ich benötige noch IC-Rechte", value=IC_RIGHTS_NEEDED, emoji="🕒"),
            ],
            custom_id="pulse_roblox_roster:ic_rights",
            row=1,
        )

    async def callback(self, interaction: discord.Interaction):
        await self.cog._set_ic_rights(interaction, self.values[0])


class ICCommandsSelect(discord.ui.Select):
    def __init__(self, cog: RobloxTeamRosterCog):
        self.cog = cog
        super().__init__(
            placeholder="Person für Notruf-Hamburg-Befehle auswählen",
            options=[discord.SelectOption(label="Keine Einträge", value="none")],
            disabled=True,
            custom_id="pulse_roblox_roster:ic_commands",
            row=3,
        )

    async def callback(self, interaction: discord.Interaction):
        await self.cog._show_commands(interaction, _safe_int(self.values[0]))


class RobloxRosterView(PulseView):
    """Persistent panel controls; one database row per guild member."""

    def __init__(self, cog: RobloxTeamRosterCog):
        super().__init__(timeout=None)
        self.cog = cog
        self.page = 0
        self.register_button = discord.ui.Button(
            label="Roblox-Namen eintragen",
            emoji="📝",
            style=discord.ButtonStyle.success,
            custom_id="pulse_roblox_roster:register",
            row=0,
        )
        self.edit_button = discord.ui.Button(
            label="Eigenen Eintrag bearbeiten",
            emoji="✏️",
            style=discord.ButtonStyle.primary,
            custom_id="pulse_roblox_roster:edit",
            row=0,
        )
        self.previous_button = discord.ui.Button(
            label="Zurück",
            emoji="◀️",
            style=discord.ButtonStyle.secondary,
            custom_id="pulse_roblox_roster:previous",
            row=0,
            disabled=True,
        )
        self.next_button = discord.ui.Button(
            label="Weiter",
            emoji="▶️",
            style=discord.ButtonStyle.secondary,
            custom_id="pulse_roblox_roster:next",
            row=0,
            disabled=True,
        )
        self.register_button.callback = self._register_callback
        self.edit_button.callback = self._edit_callback
        self.previous_button.callback = self._previous_callback
        self.next_button.callback = self._next_callback
        self.add_item(self.register_button)
        self.add_item(self.edit_button)
        self.add_item(self.previous_button)
        self.add_item(self.next_button)
        self.add_item(ICRightsSelect(cog))
        self.remove_button = discord.ui.Button(
            label="Eintrag entfernen",
            emoji="🗑️",
            style=discord.ButtonStyle.danger,
            custom_id="pulse_roblox_roster:remove",
            row=2,
        )
        self.remove_button.callback = self._remove_entry_callback
        self.add_item(self.remove_button)
        self.commands_select = ICCommandsSelect(cog)
        self.add_item(self.commands_select)

    async def _register_callback(self, interaction: discord.Interaction):
        await self.cog._open_register(interaction)

    async def _edit_callback(self, interaction: discord.Interaction):
        await self.cog._open_edit(interaction)

    async def _previous_callback(self, interaction: discord.Interaction):
        await self.cog._change_page(interaction, -1)

    async def _next_callback(self, interaction: discord.Interaction):
        await self.cog._change_page(interaction, 1)

    async def _remove_entry_callback(self, interaction: discord.Interaction):
        await self.cog._open_remove_entry(interaction)


async def setup(bot: commands.Bot):
    cog = RobloxTeamRosterCog(bot)
    bot.add_view(cog.view)
    await bot.add_cog(cog)

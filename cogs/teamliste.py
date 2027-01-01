import asyncio
import json
import sqlite3
import discord
from pulse_discord_icons import PulseEmbed
from pulse_embed_design import color as _pulse_color
from pulse_discord_style import edit_styled, send_styled
from discord import app_commands
from discord.ext import commands, tasks

import pulse_jobs
from pulse_tasks import spawn as spawn_task
import pulse_paths
import pulse_sqlite
import pulse_public_consent
import pulse_interactions
from pulse_team_roles import discord_role_sort_key, team_role_group

BASE_DIR = pulse_paths.DATA_DIR  # Phase 13: runtime data (databases, shifts.json) – not the code folder
DB_NAME = str(BASE_DIR / "teamliste.db")
ABMELDUNGEN_DB = str(BASE_DIR / "abmeldungen.db")


def _embed_signature(embed: discord.Embed) -> tuple:
    """Compare all user-visible embed fields before sending a Discord PATCH."""
    colour = embed.color.value if embed.color else None
    timestamp = embed.timestamp.isoformat() if embed.timestamp else None
    data = embed.to_dict()
    fields = tuple((field["name"], field["value"], bool(field.get("inline"))) for field in data.get("fields", []))
    footer = (embed.footer.text, embed.footer.icon_url)
    author = (embed.author.name, embed.author.url, embed.author.icon_url)
    image = (embed.image.url, embed.thumbnail.url)
    return (data.get("title"), embed.description, embed.url, colour, timestamp, footer, author, image, fields)


def _retry_after_seconds(exc: discord.HTTPException) -> float:
    """Parse Discord Retry-After; unknown headers fall back to a conservative pause."""
    value = getattr(exc, "retry_after", None)
    if value is None:
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", {}) or {}
        value = headers.get("Retry-After") or headers.get("retry-after")
    try:
        return max(0.0, min(3600.0, float(value)))
    except (TypeError, ValueError):
        return 5.0



# --- DATENBANK HELFER ---
def init_db():
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value INTEGER
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role_id INTEGER UNIQUE,
            category TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            key TEXT PRIMARY KEY,
            msg_id INTEGER
        )
    """)
    conn.commit()
    conn.close()


def set_config(key: str, value: int):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (key, value)
    )
    conn.commit()
    conn.close()


def get_config(key: str):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM config WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


# Rollen-Verwaltung in DB
def add_role_to_db(role_id: int, category: str):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO roles (role_id, category) VALUES (?, ?)",
        (role_id, category),
    )
    conn.commit()
    conn.close()


def remove_role_from_db(role_id: int):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM roles WHERE role_id = ?", (role_id,))
    conn.commit()
    conn.close()


def clear_category_from_db(category: str):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM roles WHERE category = ?", (category,))
    conn.commit()
    conn.close()


def get_roles_by_category(category: str) -> list[int]:
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT role_id FROM roles WHERE category = ? ORDER BY id ASC",
        (category,),
    )
    rows = cursor.fetchall()
    conn.close()
    return [r[0] for r in rows]


TEAMLIST_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("fuehrungsebene", "Führungsebenen-Liste"),
    ("leitungsebene", "Leitungsebenen-Liste"),
    ("highteam", "HighTeam-Liste"),
    ("lowteam", "LowTeam-Liste"),
)
TEAMLIST_LAYOUT_VERSION = 3
_TEAMLIST_FOOTER = "Powered by TeamBot ⚡"


def reconcile_team_role_categories(guild: discord.Guild) -> None:
    """Move known BOCHUM ranks into their current list category without touching members."""
    init_db()
    with pulse_sqlite.connect(DB_NAME, row_factory=None) as conn:
        rows = conn.execute("SELECT role_id, category FROM roles").fetchall()

    for raw_role_id, stored_category in rows:
        try:
            role_id = int(raw_role_id)
        except (TypeError, ValueError):
            continue
        role = guild.get_role(role_id)
        if role is None:
            continue
        expected_category = team_role_group(getattr(role, "name", ""))
        if expected_category and expected_category != stored_category:
            add_role_to_db(role_id, expected_category)


# Nachricht-IDs speichern
def set_msg_id(key: str, msg_id: int):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO messages (key, msg_id) VALUES (?, ?)",
        (key, msg_id),
    )
    conn.commit()
    conn.close()


def get_msg_id(key: str):
    init_db()
    conn = pulse_sqlite.connect(DB_NAME, row_factory=None)
    cursor = conn.cursor()
    cursor.execute("SELECT msg_id FROM messages WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


class PublicTeamConsentView(pulse_interactions.PulseView):
    """Single-user, one-time confirmation; viewing the message does not grant consent."""

    def __init__(self, cog: "TeamlisteCog", user_id: int, role_ids: list[int]):
        super().__init__(timeout=300)
        self.cog = cog
        self.user_id = int(user_id)
        self.role_ids = list(role_ids)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if int(interaction.user.id) != self.user_id:
            await interaction.response.send_message(
                "Diese Freigabe ist nur für die Person bestimmt, die sie angefordert hat.",
                ephemeral=True,
            )
            return False
        return await super().interaction_check(interaction)

    @discord.ui.button(
        label="Öffentliche Anzeige erlauben",
        style=discord.ButtonStyle.success,
        emoji="✅",
    )
    async def confirm_public_display(self, interaction: discord.Interaction, button: discord.ui.Button):
        current_roles = self.cog.public_team_role_ids(interaction.user)
        if current_roles != self.role_ids:
            await interaction.response.edit_message(
                content="Deine Teamrollen haben sich geändert. Bitte starte /teamseite_freigabe erneut und prüfe die neue Anzeige.",
                view=None,
            )
            return
        if not current_roles:
            await interaction.response.edit_message(
                content="Du hast aktuell keine konfigurierte Teamrolle. Es wurde keine Freigabe gespeichert.",
                view=None,
            )
            return
        pulse_public_consent.grant(interaction.user.id, current_roles)
        await interaction.response.edit_message(
            content=(
                "✅ Deine freiwillige Freigabe wurde gespeichert. Dein Discord-Anzeigename und deine aktuell "
                "konfigurierten Teamrollen können nun öffentlich auf der BOCHUM-RP-Website erscheinen. "
                "Profilbilder werden nicht angezeigt. Deine Teammitgliedschaft hängt nicht von dieser Freigabe ab. "
                "Du kannst sie jederzeit mit /teamseite_freigabe_widerrufen zurückziehen."
            ),
            view=None,
        )


class TeamlisteCog(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()
        self._is_updating = False  # Verhindert parallele Updates
        self._update_debounce_task: asyncio.Task | None = None
        self.update_list_loop.start()

    def cog_unload(self):
        self.update_list_loop.cancel()
        if self._update_debounce_task and not self._update_debounce_task.done():
            self._update_debounce_task.cancel()

    def public_team_role_ids(self, member: discord.Member) -> list[int]:
        configured = set()
        for category in ("fuehrungsebene", "leitungsebene", "highteam", "lowteam"):
            try:
                configured.update(int(role_id) for role_id in get_roles_by_category(category))
            except (TypeError, ValueError, sqlite3.Error, OSError):
                continue
        return sorted(
            int(role.id) for role in getattr(member, "roles", ())
            if int(getattr(role, "id", 0) or 0) in configured
        )

    @app_commands.command(
        name="teamseite_freigabe",
        description="Öffentliche Teamvorstellung freiwillig freigeben",
    )
    @app_commands.guild_only()
    async def teamseite_freigabe(self, interaction: discord.Interaction):
        member = interaction.user
        role_ids = self.public_team_role_ids(member)
        if not role_ids:
            await interaction.response.send_message(
                "Du hast aktuell keine der für die öffentliche Teamvorstellung konfigurierten Teamrollen. "
                "Ohne solche Rolle kann keine Freigabe erteilt werden. Eine frühere Freigabe kann jederzeit "
                "mit /teamseite_freigabe_widerrufen zurückgezogen werden.",
                ephemeral=True,
            )
            return

        disclosure = (
            "**Freiwillige Freigabe der öffentlichen Teamvorstellung**\n\n"
            "Wenn du auf **„Öffentliche Anzeige erlauben“** klickst, stimmst du ausdrücklich zu, dass "
            "BOCHUM RP auf seiner frei erreichbaren Website deinen aktuellen Discord-Anzeigenamen und deine "
            "aktuell konfigurierten Teamrollen anzeigt. Profilbilder werden nicht eingebunden; die Teamkarte "
            "verwendet lokal gerenderte Initialen und lädt keine Bildressourcen von Discord-CDN-Domains. "
            "Die Angaben sind weltweit öffentlich abrufbar und können kopiert "
            "oder anderweitig gespeichert werden.\n\n"
            "**Nicht veröffentlicht werden:** Discord-ID als sichtbares Profilfeld, Online-Status, Abwesenheiten, "
            "private Kontaktdaten, Verwarnungen, interne Notizen oder Moderationsdaten.\n\n"
            "Die Freigabe ist freiwillig. Du kannst sie jederzeit mit /teamseite_freigabe_widerrufen zurückziehen. "
            "Das hat keine Auswirkung auf deine Teamrolle oder Teammitgliedschaft. Nach Widerruf wird dein Profil "
            "bei der nächsten Seitenanfrage nicht mehr angezeigt; bereits erstellte Screenshots, Kopien, Browser-Caches "
            "oder externe Protokolle können außerhalb unseres Einflusses fortbestehen.\n\n"
            "Bitte lies vor einer Entscheidung auch die [Datenschutzerklärung](https://39209-52526.pph-server.de/datenschutz). "
            "Wenn du minderjährig bist, bestätige die Freigabe erst, nachdem mit deinen Erziehungsberechtigten und dem "
            "Betreiber geklärt wurde, ob zusätzliche Zustimmung oder Schutzmaßnahmen erforderlich sind.\n\n"
            "Das bloße Öffnen dieser Nachricht oder das Nichtstun erteilt keine Freigabe."
        )
        await interaction.response.send_message(
            disclosure,
            view=PublicTeamConsentView(self, interaction.user.id, role_ids),
            ephemeral=True,
        )

    @app_commands.command(
        name="teamseite_freigabe_widerrufen",
        description="Öffentliche Teamvorstellung nicht länger erlauben",
    )
    @app_commands.guild_only()
    async def teamseite_freigabe_widerrufen(self, interaction: discord.Interaction):
        changed = pulse_public_consent.withdraw(interaction.user.id)
        message = (
            "✅ Deine Freigabe wurde widerrufen. Dein Profil wird bei der nächsten Seitenanfrage nicht mehr angezeigt. "
            "Deine Teamrolle und Teammitgliedschaft bleiben davon unberührt. Bereits gespeicherte Kopien oder "
            "Screenshots außerhalb der Website können fortbestehen."
            if changed else
            "Für dich ist aktuell keine aktive öffentliche Teamfreigabe gespeichert."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        pulse_public_consent.withdraw(member.id)

    # Liest Abmeldungen einmal pro Listenaktualisierung statt pro Teammitglied.
    def get_abmeldungen_map(self) -> dict[int, str]:
        try:
            with pulse_sqlite.connect_readonly(ABMELDUNGEN_DB, timeout=3) as conn:
                rows = conn.execute("SELECT user_id, bis FROM abmeldungen").fetchall()
            return {int(user_id): str(bis) for user_id, bis in rows if user_id is not None}
        except (sqlite3.Error, OSError, TypeError, ValueError):
            return {}

    # Reads the shared shift record once per team-list refresh. An active shift
    # takes precedence for display, while the leave remains recorded separately.
    def get_active_shift_map(self) -> dict[int, str]:
        try:
            with open(BASE_DIR / "shifts.json", "r", encoding="utf-8") as file:
                data = json.load(file)
            active = data.get("active_shifts", {}) if isinstance(data, dict) else {}
            if not isinstance(active, dict):
                return {}
            result = {}
            for user_id, shift in active.items():
                if not str(user_id).isdigit() or not isinstance(shift, dict):
                    continue
                status = str(shift.get("status") or "online").lower()
                if status in {"online", "break"}:
                    result[int(user_id)] = status
            return result
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return {}

    # Legacy-Helfer für andere Aufrufer.
    def get_abmeldung_info(self, user_id: int) -> str | None:
        return self.get_abmeldungen_map().get(int(user_id))

    # Formatiert den Online-Status mit Status-Punkten
    def format_status(self, status: discord.Status) -> str:
        if status == discord.Status.online:
            return "🟢 Online"
        elif status == discord.Status.idle:
            return "🟡 Abwesend"
        elif status == discord.Status.dnd:
            return "🔴 Bitte nicht stören"
        else:
            return "⚪ Offline"

    # Erstellt das Embed im SCNX-Stil mit rotem Rand
    def create_team_embed(
        self, guild: discord.Guild, title: str, category: str
    ) -> discord.Embed:
        role_ids = get_roles_by_category(category)
        lines = []

        if not role_ids:
            lines.append(
                f"*Keine Rollen für {title} konfiguriert. Nutze `/teamrollen_hinzufuegen`.*"
            )
        else:
            # 1. Rollen-Objekte laden
            roles = [guild.get_role(rid) for rid in role_ids]
            # The category stored by /teamrollen_hinzufuegen is authoritative.
            # Do not hide explicitly configured roles just because their name is not
            # part of the current canonical BOCHUM rank catalogue.
            valid_roles = [role for role in roles if role is not None]
            # Discord's live role hierarchy is authoritative: highest role first.
            sorted_roles = sorted(valid_roles, key=discord_role_sort_key)

            # Eine DB-Abfrage statt einer SQLite-Verbindung je Mitglied.
            abmeldungen = self.get_abmeldungen_map()
            active_shifts = self.get_active_shift_map()
            for role in sorted_roles:
                lines.append(f"❯ **{role.name}**")

                if role.members:
                    for member in role.members:
                        bis_datum = abmeldungen.get(member.id)
                        shift_status = active_shifts.get(member.id)
                        if shift_status == "online":
                            status_text = (
                                f"🟢 Im Dienst (Abmeldung bis {bis_datum} hinterlegt)"
                                if bis_datum else "🟢 Im Dienst"
                            )
                        elif shift_status == "break":
                            status_text = (
                                f"☕ Pause (Abmeldung bis {bis_datum} hinterlegt)"
                                if bis_datum else "☕ Pause"
                            )
                        elif bis_datum:
                            status_text = f"🌴 Abgemeldet (bis {bis_datum})"
                        else:
                            status_text = self.format_status(member.status)
                        lines.append(f"• {member.mention}:  {status_text}")
                else:
                    lines.append(
                        f"Kein Mitglied des Servers hat die {role.mention} Rolle."
                    )

                lines.append("")

        description_text = "\n".join(lines)

        # Rot gefärbtes Embed
        embed = PulseEmbed(
            title=f"{title} | {guild.name.upper()}",
            description=description_text[:4000],
            color=_pulse_color("danger"),
        )

        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        embed.set_footer(text="Powered by TeamBot ⚡")
        return embed

    async def _ensure_teamlist_layout(self, channel) -> bool:
        """Recreate only tracked TeamBot list messages once so channel order matches the new layout."""
        if get_config("teamlist_layout_version") == TEAMLIST_LAYOUT_VERSION:
            return True

        tracked_messages = []
        bot_user_id = getattr(getattr(self.bot, "user", None), "id", None)
        for key, _title in TEAMLIST_CATEGORIES:
            msg_id = get_msg_id(key)
            if not msg_id:
                continue
            try:
                message = await channel.fetch_message(msg_id)
            except discord.NotFound:
                continue
            except discord.HTTPException as exc:
                print(f"⚠️ Teamliste: Alte Nachricht ({key}) konnte nicht geprüft werden: {exc}")
                return False

            author_id = getattr(getattr(message, "author", None), "id", None)
            author_is_bot = bool(getattr(getattr(message, "author", None), "bot", False))
            has_teamlist_footer = any(
                getattr(getattr(embed, "footer", None), "text", "") == _TEAMLIST_FOOTER
                for embed in (getattr(message, "embeds", None) or ())
            )
            if (bot_user_id is not None and author_id != bot_user_id) or (
                bot_user_id is None and not author_is_bot
            ) or not has_teamlist_footer:
                print(f"⚠️ Teamliste: Nachricht ({key}) passt nicht zur gespeicherten TeamBot-Nachricht; sie wird nicht gelöscht.")
                return False
            tracked_messages.append(message)

        # Discord cannot move existing messages. Delete only exact, verified message IDs
        # managed by Pulse; the regular refresh immediately recreates them in the new order.
        for message in tracked_messages:
            try:
                await message.delete()
            except discord.NotFound:
                continue
            except discord.HTTPException as exc:
                print(f"⚠️ Teamliste: Alte TeamBot-Nachricht konnte nicht ersetzt werden: {exc}")
                return False

        for key, _title in TEAMLIST_CATEGORIES:
            set_msg_id(key, 0)
        set_config("teamlist_layout_version", TEAMLIST_LAYOUT_VERSION)
        return True

    # Aktualisiert die vier Embed-Nachrichten in der gewünschten Ebenen-Reihenfolge.
    async def update_teamlist(self, guild: discord.Guild):
        if self._is_updating:
            return

        self._is_updating = True
        try:
            channel_id = get_config("teamlist_channel_id")
            if not channel_id:
                return

            channel = guild.get_channel(channel_id)
            if not channel:
                return

            reconcile_team_role_categories(guild)
            if not await self._ensure_teamlist_layout(channel):
                return

            for key, title in TEAMLIST_CATEGORIES:
                embed = self.create_team_embed(guild, title, key)
                msg_id = get_msg_id(key)

                if msg_id and msg_id != 0:
                    msg = None
                    try:
                        msg = await channel.fetch_message(msg_id)
                        if len(msg.embeds) == 1 and _embed_signature(msg.embeds[0]) == _embed_signature(embed):
                            continue

                        await edit_styled(msg, embed=embed)
                        await asyncio.sleep(2)

                    except discord.NotFound:
                        new_msg = await send_styled(channel, embed=embed)
                        set_msg_id(key, new_msg.id)
                        await asyncio.sleep(2)

                    except discord.HTTPException as e:
                        if e.status == 429:
                            retry_after = _retry_after_seconds(e)
                            if retry_after > 30:
                                print(f"⏳ Teamliste ({key}): Rate-Limit aktiv; nächster regulärer Durchlauf übernimmt (Retry-After {retry_after:.1f}s).")
                                return
                            await asyncio.sleep(retry_after)
                            try:
                                if msg is None:
                                    msg = await channel.fetch_message(msg_id)
                                await edit_styled(msg, embed=embed)
                                await asyncio.sleep(2)
                            except discord.NotFound:
                                new_msg = await send_styled(channel, embed=embed)
                                set_msg_id(key, new_msg.id)
                                await asyncio.sleep(2)
                            except discord.HTTPException as retry_error:
                                print(f"⏳ Teamliste ({key}): erneuter Discord-Aufruf fehlgeschlagen; Durchlauf wird beendet ({retry_error.status}).")
                                return
                        elif e.code == 30046:
                            try:
                                await channel.purge(limit=1, check=lambda m: m.id == msg_id)
                            except discord.HTTPException:
                                pass
                            new_msg = await send_styled(channel, embed=embed)
                            set_msg_id(key, new_msg.id)
                            await asyncio.sleep(2)
                        else:
                            print(f"HTTP-Fehler beim Aktualisieren der Teamliste ({key}): {e}")
                else:
                    new_msg = await send_styled(channel, embed=embed)
                    set_msg_id(key, new_msg.id)
                    await asyncio.sleep(2)

        finally:
            self._is_updating = False

    # Sicherheitsabgleich alle fünf Minuten; Änderungen werden separat gebündelt.
    @tasks.loop(minutes=5)
    @pulse_jobs.tracked("Teamliste Abgleich (5 min)", 300, pausable=False)  # P-06: visible in the system status
    async def update_list_loop(self):
        await self.bot.wait_until_ready()
        channel_id = get_config("teamlist_channel_id")
        if channel_id:
            channel = self.bot.get_channel(channel_id)
            if channel and channel.guild:
                # Ein Fehler (z. B. Forbidden beim Neuanlegen) darf den 5-Minuten-Abgleich nicht dauerhaft beenden.
                try:
                    await self.update_teamlist(channel.guild)
                except Exception as e:
                    print(f"⚠️ Teamliste: Sicherheitsabgleich fehlgeschlagen ({type(e).__name__}); nächster Durchlauf versucht es erneut.")
                    pulse_jobs.record_error("Teamliste Abgleich (5 min)", e)

    async def _debounced_update_teamlist(self, guild: discord.Guild):
        try:
            # Mehrere Rollen-/Nickname-Updates in kurzer Folge zu einem Update bündeln.
            await asyncio.sleep(8)
            if not self.bot.is_closed():
                await self.update_teamlist(guild)
        except asyncio.CancelledError:
            raise
        finally:
            if self._update_debounce_task is asyncio.current_task():
                self._update_debounce_task = None

    # Rollen-/Namensänderungen lösen keine parallelen Listen-Neuberechnungen aus.
    @commands.Cog.listener()
    async def on_member_update(
        self, before: discord.Member, after: discord.Member
    ):
        if before.roles != after.roles:
            old_scope = self.public_team_role_ids(before)
            new_scope = self.public_team_role_ids(after)
            if old_scope != new_scope:
                pulse_public_consent.withdraw(after.id)

        if before.roles != after.roles or before.display_name != after.display_name:
            if self._update_debounce_task and not self._update_debounce_task.done():
                self._update_debounce_task.cancel()
            self._update_debounce_task = spawn_task(
                self._debounced_update_teamlist(after.guild),
                name="pulse-teamlist-debounced-update",
                critical=True,
            )

    # COMMANDS
    @app_commands.command(
        name="setup_teamliste",
        description="[Admin] Richtet den Kanal für die Teamlisten ein",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setup_teamliste(
        self, interaction: discord.Interaction, kanal: discord.TextChannel
    ):
        previous_channel_id = get_config("teamlist_channel_id")
        set_config("teamlist_channel_id", kanal.id)
        if previous_channel_id != kanal.id:
            for key, _title in TEAMLIST_CATEGORIES:
                set_msg_id(key, 0)

        await interaction.response.send_message(
            f"✅ Teamliste-Kanal auf {kanal.mention} gesetzt! Generiere Embeds...",
            ephemeral=True,
        )
        await self.update_teamlist(interaction.guild)

    @app_commands.command(
        name="teamrollen_hinzufuegen",
        description="[Admin] Fügt bis zu 10 Rollen gleichzeitig hinzu",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.choices(
        liste=[
            app_commands.Choice(name="Führungsebenen-Liste", value="fuehrungsebene"),
            app_commands.Choice(name="Leitungsebenen-Liste", value="leitungsebene"),
            app_commands.Choice(name="HighTeam-Liste", value="highteam"),
            app_commands.Choice(name="LowTeam-Liste", value="lowteam"),
        ]
    )
    async def add_roles(
        self,
        interaction: discord.Interaction,
        liste: app_commands.Choice[str],
        rolle1: discord.Role,
        rolle2: discord.Role = None,
        rolle3: discord.Role = None,
        rolle4: discord.Role = None,
        rolle5: discord.Role = None,
        rolle6: discord.Role = None,
        rolle7: discord.Role = None,
        rolle8: discord.Role = None,
        rolle9: discord.Role = None,
        rolle10: discord.Role = None,
    ):
        input_roles = [
            r
            for r in [
                rolle1,
                rolle2,
                rolle3,
                rolle4,
                rolle5,
                rolle6,
                rolle7,
                rolle8,
                rolle9,
                rolle10,
            ]
            if r is not None
        ]

        added_mentions = []
        for role in input_roles:
            add_role_to_db(role.id, liste.value)
            added_mentions.append(role.mention)

        await interaction.response.send_message(
            f"✅ **{len(added_mentions)} Rolle(n)** zur **{liste.name}** hinzugefügt:\n"
            + ", ".join(added_mentions),
            ephemeral=True,
        )
        await self.update_teamlist(interaction.guild)

    @app_commands.command(
        name="teamrolle_entfernen",
        description="[Admin] Entfernt eine Rolle aus der Teamliste",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_roles=True)
    async def remove_role(
        self, interaction: discord.Interaction, rolle: discord.Role
    ):
        remove_role_from_db(rolle.id)
        await interaction.response.send_message(
            f"🗑️ Rolle {rolle.mention} wurde entfernt!", ephemeral=True
        )
        await self.update_teamlist(interaction.guild)

    @app_commands.command(
        name="teamliste_leeren",
        description="[Admin] Löscht alle Rollen aus einer bestimmten Liste",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.choices(
        liste=[
            app_commands.Choice(name="Führungsebenen-Liste", value="fuehrungsebene"),
            app_commands.Choice(name="Leitungsebenen-Liste", value="leitungsebene"),
            app_commands.Choice(name="HighTeam-Liste", value="highteam"),
            app_commands.Choice(name="LowTeam-Liste", value="lowteam"),
        ]
    )
    async def clear_roles(
        self, interaction: discord.Interaction, liste: app_commands.Choice[str]
    ):
        clear_category_from_db(liste.value)
        await interaction.response.send_message(
            f"🧹 Alle Rollen aus der **{liste.name}** wurden gelöscht!",
            ephemeral=True,
        )
        await self.update_teamlist(interaction.guild)

    @app_commands.command(
        name="update_teamliste",
        description="[Admin] Erzwingt eine sofortige Aktualisierung der Teamliste",
    )
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_roles=True)
    async def force_update_teamliste(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await self.update_teamlist(interaction.guild)
        await interaction.followup.send(
            "✅ Teamliste wurde manuell aktualisiert!", ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(TeamlisteCog(bot))

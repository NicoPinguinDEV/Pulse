"""BOT-03: start, pause, resume and end a shift directly in Discord.

Same logic and data as the dashboard (webserver.apply_shift_action): the same warning lock, the same
LOA hint, the same Voice-Support-Bereitschaft sync, the same end-of-shift summary. Two ways in:
* `/dienst start|pause|weiter|ende|status` for the person themself,
* a persistent panel (`/dienst panel`, admins) with four buttons – survives restarts.
Rights are checked on every click: only people who may see the dashboard (team members) can use it.
"""
from __future__ import annotations

import discord
from pulse_discord_icons import PulseEmbed
from discord import app_commands
from discord.ext import commands

import pulse_db
from pulse_embed_design import color as _pulse_color, footer_text as _brand_footer_text
from pulse_discord_style import send_styled
from pulse_interactions import PulseView
import pulse_ingame_discord as ingame
from pulse_ingame_operations import OperationError

PANEL_SETTING = "duty_panel"  # {"channel_id": …, "message_id": …} – also shown in the panel overview (BOT-14)

def _locale(interaction: discord.Interaction) -> str:
    import pulse_i18n
    return pulse_i18n.get_locale(
        getattr(getattr(interaction, "user", None), "id", None),
        getattr(interaction, "locale", None),
    )


def _t(interaction: discord.Interaction, key: str, **values) -> str:
    import pulse_i18n
    return pulse_i18n.translate(_locale(interaction), key, **values)


def _translate_result(interaction: discord.Interaction, message: str) -> str:
    import pulse_i18n
    return pulse_i18n.translate_duty_message(_locale(interaction), message)


BUTTONS = (("start", "Dienst starten", "🟢", discord.ButtonStyle.success),
           ("break", "Pause", "⏸️", discord.ButtonStyle.secondary),
           ("resume", "Weiter", "▶️", discord.ButtonStyle.primary),
           ("end", "Dienst beenden", "🔴", discord.ButtonStyle.danger))


def may_use_duty(guild, user_id) -> bool:
    import webserver
    perms, _ = webserver.compute_perms(guild, user_id, webserver.load_config())
    return bool(perms.get("can_view_dashboard") or perms.get("is_admin"))


async def run_duty_action(interaction: discord.Interaction, action: str) -> None:
    """Shared by the slash commands and the panel buttons."""
    import webserver
    if interaction.guild is None or not may_use_duty(interaction.guild, interaction.user.id):
        await interaction.response.send_message(_t(interaction, "duty_team_only"), ephemeral=True)
        return
    if action == "status":
        await interaction.response.send_message("⏱ " + _translate_result(interaction, webserver.shift_status_text(interaction.user.id)), ephemeral=True)
        return
    ok, message = webserver.apply_shift_action(interaction.user.id, action)
    await interaction.response.send_message(("✅ " if ok else "❌ ") + _translate_result(interaction, message), ephemeral=True)
    if ok:
        await webserver.sync_duty_after_shift(interaction.client, interaction.guild, interaction.user.id)
        try:
            import pulse_presence
            await pulse_presence.update(interaction.client)
        except Exception:
            pass


async def run_shift_note(interaction: discord.Interaction, note: str) -> None:
    """Add a private, immutable note to the invoking member's currently active shift."""
    import webserver
    if interaction.guild is None or not may_use_duty(interaction.guild, interaction.user.id):
        await interaction.response.send_message(
            _t(interaction, "duty_note_team_only"), ephemeral=True
        )
        return
    perms, _ = webserver.compute_perms(
        interaction.guild, interaction.user.id, webserver.load_config()
    )
    if not (perms.get("can_add_notes") or perms.get("is_admin")):
        await interaction.response.send_message(
            _t(interaction, "duty_note_permission"),
            ephemeral=True,
        )
        return
    text = str(note or "").strip()
    if not text:
        await interaction.response.send_message(_t(interaction, "duty_note_required"), ephemeral=True)
        return
    if len(text) > 1000:
        await interaction.response.send_message(
            _t(interaction, "duty_note_too_long"), ephemeral=True
        )
        return

    uid = str(interaction.user.id)
    try:
        import pulse_shift_history
        import pulse_shift_utils
        member_state = pulse_shift_history.load_member_view(webserver, uid)
        active = member_state.get("active_shifts", {}) if isinstance(member_state, dict) else {}
        shift = active.get(uid) if isinstance(active, dict) else None
    except Exception as exc:
        await interaction.response.send_message(
            _t(interaction, "duty_note_read_error", error_type=type(exc).__name__),
            ephemeral=True,
        )
        return
    if not isinstance(shift, dict) or not shift.get("started_at_iso"):
        await interaction.response.send_message(
            _t(interaction, "duty_note_inactive"),
            ephemeral=True,
        )
        return

    event_id = str(
        shift.get("shift_event_id")
        or pulse_shift_utils.shift_event_id(uid, shift.get("started_at_iso"))
    )
    try:
        note_id = pulse_db.create_shift_note(
            event_id, interaction.guild.id, uid,
            getattr(interaction.user, "display_name", None) or getattr(interaction.user, "name", "Teammitglied"),
            text,
        )
    except ValueError as exc:
        await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
        return

    try:
        webserver.log_audit(
            getattr(interaction.user, "display_name", None) or getattr(interaction.user, "name", "Teammitglied"),
            uid, "Schichtnotiz erstellt", f"Notiz-ID {note_id} · Schicht {event_id}",
        )
    except Exception:
        pass
    await interaction.response.send_message(
        _t(interaction, "duty_note_saved"),
        ephemeral=True,
    )


async def run_shift_notes(
    interaction: discord.Interaction, member: discord.Member | None = None
) -> None:
    """Show own notes; notes about another member require leadership permissions."""
    import webserver
    if interaction.guild is None or not may_use_duty(interaction.guild, interaction.user.id):
        await interaction.response.send_message(
            _t(interaction, "duty_notes_team_only"), ephemeral=True
        )
        return
    target = member or interaction.user
    target_id = str(target.id)
    actor_id = str(interaction.user.id)
    if target_id != actor_id:
        perms, _ = webserver.compute_perms(
            interaction.guild, interaction.user.id, webserver.load_config()
        )
        if not (perms.get("can_promote") or perms.get("is_admin")):
            await interaction.response.send_message(
                _t(interaction, "duty_notes_lead_only"),
                ephemeral=True,
            )
            return
    rows = pulse_db.list_shift_notes(interaction.guild.id, target_id, limit=10)
    target_name = (
        getattr(target, "display_name", None)
        or getattr(target, "global_name", None)
        or getattr(target, "name", "Teammitglied")
    )
    if not rows:
        await interaction.response.send_message(
            _t(interaction, "duty_notes_none", name=discord.utils.escape_markdown(str(target_name))),
            ephemeral=True,
        )
        return

    lines = [_t(interaction, "duty_notes_title", name=discord.utils.escape_markdown(str(target_name)))]
    for row in rows:
        created = discord.utils.escape_markdown(str(row.get("created_at") or "Zeit unbekannt"))
        body = discord.utils.escape_mentions(
            discord.utils.escape_markdown(str(row.get("note") or ""))
        )
        lines.append(f"• {created}\n{body}")
    output = "\n\n".join(lines)
    if len(output) > 1900:
        output = output[:1880].rsplit("\n", 1)[0] + "\n" + _t(interaction, "duty_notes_more_hidden")
    await interaction.response.send_message(output, ephemeral=True)


class DutyPanelView(PulseView):
    def __init__(self):
        super().__init__(timeout=None)
        for action, label, emoji, style in BUTTONS:
            button = discord.ui.Button(label=label, emoji=emoji, style=style, custom_id=f"pulse_dienst:{action}")
            button.callback = self._make_callback(action)
            self.add_item(button)

    @staticmethod
    def _make_callback(action):
        async def callback(interaction: discord.Interaction):
            await run_duty_action(interaction, action)
        return callback


def panel_embed(guild_name: str = "") -> discord.Embed:
    """Brand-consistent shift-control card; interaction IDs remain in DutyPanelView."""
    embed = PulseEmbed(
        title="⏱ DIENSTVERWALTUNG",
        description=(
            "**Deine Schicht – direkt in Discord**\n"
            "Starte, pausiere oder beende deine Arbeitszeit mit den Schaltflächen unter dieser Karte.\n\n"
            "**Schichtsteuerung**\n"
            "Startet die Erfassung, setzt Pausen und Fortsetzungen korrekt zusammen und beendet die Schicht mit der gewohnten Zeitgutschrift.\n\n"
            "**Synchronisierung**\n"
            "Die Schichtdaten entsprechen dem TeamOS-Dashboard. Die Voice-Support-Bereitschaft wird nach einer erfolgreichen Aktion automatisch abgeglichen.\n\n"
            "Deinen persönlichen Stand kannst du jederzeit mit `/dienst status` abrufen."
        ),
        color=_pulse_color("brand"),
    )
    embed.set_author(name="BOCHUM RP · TEAMOPERATIONS")
    embed.set_footer(text=_brand_footer_text(f"DIENST-PANEL{(' · ' + guild_name) if guild_name else ''}"))
    return embed


class Dienst(commands.GroupCog, group_name="dienst", group_description="Eigene Schicht starten, pausieren und beenden"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        super().__init__()

    @app_commands.command(name="start", description="Startet deine Schicht.")
    async def start(self, interaction: discord.Interaction):
        await run_duty_action(interaction, "start")

    @app_commands.command(name="pause", description="Pausiert deine laufende Schicht.")
    async def pause(self, interaction: discord.Interaction):
        await run_duty_action(interaction, "break")

    @app_commands.command(name="weiter", description="Setzt deine pausierte Schicht fort.")
    async def weiter(self, interaction: discord.Interaction):
        await run_duty_action(interaction, "resume")

    @app_commands.command(name="ende", description="Beendet deine Schicht und schreibt die Zeit gut.")
    async def ende(self, interaction: discord.Interaction):
        await run_duty_action(interaction, "end")

    @app_commands.command(name="status", description="Zeigt, ob du im Dienst bist und deine Zeit diese Woche.")
    async def status(self, interaction: discord.Interaction):
        await run_duty_action(interaction, "status")

    async def run_ingame(self, interaction, handler, *args):
        try:
            await handler(interaction, *args)
        except OperationError as error:
            await ingame.reply(interaction, str(error))

    @app_commands.command(name="ingame-einrichten", description="Legt Ingame-Rechte und den privaten Anfragenkanal fest.")
    @app_commands.default_permissions(administrator=True)
    async def ingame_einrichten(self, interaction: discord.Interaction, rolle: discord.Role, kanal: discord.TextChannel):
        await self.run_ingame(interaction, ingame.configure, rolle, kanal)

    @app_commands.command(name="ic", description="Wechselt im Dienst zu IC und zeigt deinen Roblox-Nametag an.")
    async def ic(self, interaction: discord.Interaction):
        await self.run_ingame(interaction, ingame.status, True)

    @app_commands.command(name="ooc", description="Wechselt im Dienst zu OOC.")
    async def ooc(self, interaction: discord.Interaction):
        await self.run_ingame(interaction, ingame.status, False)

    @app_commands.command(name="einsatzlage", description="Zeigt IC, OOC und alle aktuellen Fahrzeugbesatzungen.")
    async def einsatzlage(self, interaction: discord.Interaction, seite: app_commands.Range[int, 1, 200] = 1):
        await self.run_ingame(interaction, ingame.overview, seite)

    @app_commands.command(name="fahrzeug-zuweisen", description="Teilt eine Person mit Ingame-Rechten und einen Test-Supporter ein.")
    async def fahrzeug_zuweisen(self, interaction: discord.Interaction, fahrzeug: app_commands.Range[str, 1, 40],
                               ingame_teamler: discord.Member, test_supporter: discord.Member):
        await self.run_ingame(interaction, ingame.vehicle, fahrzeug, ingame_teamler, test_supporter)

    @app_commands.command(name="fahrzeug-freigeben", description="Gibt ein Fahrzeug wieder frei.")
    async def fahrzeug_freigeben(self, interaction: discord.Interaction, fahrzeug: app_commands.Range[str, 1, 40]):
        await self.run_ingame(interaction, ingame.vehicle, fahrzeug)

    @app_commands.command(name="anfrage", description="Erstellt eine Anfrage an das Team mit Ingame-Rechten.")
    async def anfrage(self, interaction: discord.Interaction, beschreibung: app_commands.Range[str, 1, 500]):
        await self.run_ingame(interaction, ingame.request_support, beschreibung)

    @app_commands.command(name="anfragen", description="Zeigt Ingame-Anfragen und ihren Bearbeitungsstatus.")
    async def anfragen(self, interaction: discord.Interaction, seite: app_commands.Range[int, 1, 200] = 1):
        await self.run_ingame(interaction, ingame.requests, seite)

    @app_commands.command(name="anfrage-annehmen", description="Übernimmt eine offene Anfrage während des OOC-Dienstes.")
    async def anfrage_annehmen(self, interaction: discord.Interaction, id: app_commands.Range[str, 12, 12]):
        await self.run_ingame(interaction, ingame.request_action, id)

    @app_commands.command(name="anfrage-abschliessen", description="Schließt deine übernommene Anfrage mit einem Ergebnis ab.")
    async def anfrage_abschliessen(self, interaction: discord.Interaction, id: app_commands.Range[str, 12, 12],
                                   ergebnis: app_commands.Range[str, 1, 500]):
        await self.run_ingame(interaction, ingame.request_action, id, ergebnis)

    @app_commands.command(name="anfrage-freigeben", description="Gibt eine übernommene Anfrage zur Bearbeitung zurück.")
    async def anfrage_freigeben(self, interaction: discord.Interaction, id: app_commands.Range[str, 12, 12]):
        await self.run_ingame(interaction, ingame.release_request, id)

    @app_commands.command(name="notiz", description="Speichert eine private Notiz zu deiner laufenden Schicht.")
    @app_commands.describe(text="Kurze Dokumentation eines Ereignisses (maximal 1.000 Zeichen).")
    async def notiz(self, interaction: discord.Interaction, text: app_commands.Range[str, 1, 1000]):
        await run_shift_note(interaction, text)

    @app_commands.command(name="notizen", description="Zeigt deine Schichtnotizen; Leitung kann andere einsehen.")
    @app_commands.describe(member="Optionales Teammitglied (nur Leitung).")
    async def notizen(self, interaction: discord.Interaction, member: discord.Member | None = None):
        await run_shift_notes(interaction, member)

    @app_commands.command(name="panel", description="Veröffentlicht das Dienst-Panel in diesem Kanal (nur Admins).")
    @app_commands.default_permissions(manage_guild=True)
    async def panel(self, interaction: discord.Interaction):
        import webserver
        perms, _ = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config()) if interaction.guild else ({}, None)
        if not perms.get("is_admin"):
            await interaction.response.send_message(_t(interaction, "duty_panel_admin_only"), ephemeral=True)
            return
        try:
            message = await send_styled(
                interaction.channel,
                embed=panel_embed(interaction.guild.name),
                view=DutyPanelView(),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException as exc:
            await interaction.response.send_message(_t(interaction, "duty_panel_send_error", error_type=type(exc).__name__), ephemeral=True)
            return
        pulse_db.set_setting(PANEL_SETTING, {"channel_id": interaction.channel.id, "message_id": message.id})
        webserver.log_audit(interaction.user.display_name, str(interaction.user.id), "Dienst-Panel veröffentlicht",
                            f"Kanal {interaction.channel.id}")
        await interaction.response.send_message(_t(interaction, "duty_panel_published"), ephemeral=True)


async def setup(bot: commands.Bot):
    bot.add_view(DutyPanelView())  # persistent: the buttons keep working after a restart
    await bot.add_cog(Dienst(bot))

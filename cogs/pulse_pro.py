"""Pulse Pro Discord layer: commands, presence and housekeeping automation."""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import discord
from pulse_discord_style import send_styled
from pulse_embed_design import color as _pulse_color
from discord import app_commands
from discord.ext import commands, tasks

import pulse_db as db
from pulse_jobs import record_error, tracked
from pulse_time import parse_timestamp
from pulse_env_validation import safe_int


GUILD_ID = safe_int("DISCORD_GUILD_ID", 0, 0, 2**63 - 1)
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")


async def _pulse_favorites_autocomplete(interaction: discord.Interaction, current: str):
    """Offer only commands the caller can currently use; removal also exposes stale own entries."""
    if not interaction.guild:
        return []
    try:
        import webserver
        import pulse_command_favorites as favorites

        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            return []
        saved = favorites.normalize_favorites(db.get_setting(favorites.setting_key(interaction.user.id), []))
        action = getattr(getattr(interaction, "namespace", None), "aktion", "")
        action = getattr(action, "value", action)
        if action == "entfernen":
            candidates = saved
        elif action == "hinzufügen":
            allowed = favorites.permitted_command_names(
                interaction.client.tree,
                perms,
                getattr(interaction.user, "guild_permissions", None),
            )
            candidates = [name for name in allowed if name not in saved]
        else:
            return []
        query = str(current or "").casefold()
        return [
            app_commands.Choice(name=f"/{name}"[:100], value=name)
            for name in candidates
            if query in name.casefold()
        ][:25]
    except Exception:
        return []


def _calendar_rsvp_allowed(interaction) -> bool:
    """Team calendar RSVPs need the same access as the dashboard calendar (can_view_dashboard)."""
    if not getattr(interaction, "guild", None):
        return False
    try:
        import webserver

        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config())
    except Exception as exc:
        record_error("Event-Rückmeldung (Rechte)", exc)
        return False
    return bool(member) and bool(perms.get("can_view_dashboard") or perms.get("is_admin"))


async def _calendar_rsvp_autocomplete(interaction: discord.Interaction, current: str):
    """Upcoming RSVP-capable events only; never attendee data, nothing without access."""
    if not _calendar_rsvp_allowed(interaction):
        return []
    try:
        import pulse_ultimate

        rows = pulse_ultimate.list_upcoming_rsvp_events(current, limit=25)
    except Exception:
        return []
    return [
        app_commands.Choice(
            name=f"{' '.join(str(row.get('title') or 'Termin').split())[:70]} · {_private_timestamp(row.get('start_at'))}"[:100],
            value=str(row["id"])[:100],
        )
        for row in rows
    ]


def panel_url(path: str = "/dashboard") -> str:
    return f"{PUBLIC_BASE_URL}{path}" if PUBLIC_BASE_URL else path


def _private_label(value, fallback: str = "–", limit: int = 100) -> str:
    raw = " ".join(str(value or fallback).split())[:limit]
    return discord.utils.escape_mentions(discord.utils.escape_markdown(raw))


def _private_timestamp(value) -> str:
    raw = str(value or "").strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
    except (TypeError, ValueError, OverflowError):
        return _private_label(raw, "Zeit nicht verfügbar", 50)


def _quiet_hours_label(start, end) -> str:
    if start is None or end is None:
        return "Nicht eingestellt"
    try:
        first, last = int(start), int(end)
    except (TypeError, ValueError):
        return "Nicht eingestellt"
    if not (0 <= first <= 23 and 0 <= last <= 23) or first == last:
        return "Nicht eingestellt"
    return f"{first:02d}:00–{last:02d}:00"


def _event_card_embed(event: dict, data: dict) -> discord.Embed:
    import pulse_event_cards as cards
    fields = cards.card_fields(event, data)
    embed = discord.Embed(title=fields["title"], description=fields["description"], color=discord.Color.blurple())
    for name, value, inline in fields["fields"]:
        embed.add_field(name=name, value=value[:1000], inline=inline)
    embed.set_footer(text="Antworten über die Buttons · gilt nur für das Team")
    return embed


class EventRsvpButton(discord.ui.DynamicItem[discord.ui.Button], template=r"pulse:rsvp:(?P<eid>[A-Za-z0-9_-]{1,60}):(?P<resp>going|declined|remove)"):
    """#41: Zu-/Absage-Buttons einer Terminkarte (überleben Neustarts, weil die ID den Termin enthält)."""

    STYLES = {"going": discord.ButtonStyle.success, "declined": discord.ButtonStyle.danger, "remove": discord.ButtonStyle.secondary}

    def __init__(self, event_id: str, response: str):
        import pulse_event_cards as cards
        super().__init__(discord.ui.Button(label=cards.RESPONSES[response][0], style=self.STYLES[response], custom_id=cards.custom_id(event_id, response)))
        self.event_id, self.response = event_id, response

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["eid"], match["resp"])

    async def callback(self, interaction: discord.Interaction):
        import asyncio

        import pulse_event_cards as cards
        import pulse_ultimate
        import webserver
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config())
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message("❌ Diese Karte ist für das Team.", ephemeral=True); return
        try:
            data = await asyncio.to_thread(cards.respond, self.event_id, interaction.user.id, interaction.user.display_name, self.response)
        except pulse_ultimate.CalendarRsvpError as exc:
            await interaction.response.send_message(f"❌ {exc.message}", ephemeral=True); return
        event = await asyncio.to_thread(cards.get_event, self.event_id)
        if not event:
            await interaction.response.send_message("Termin nicht gefunden.", ephemeral=True); return
        await interaction.response.edit_message(embed=_event_card_embed(event, data))


def _poll_card_embed(poll: dict) -> discord.Embed:
    import pulse_poll_cards as polls
    fields = polls.card_fields(poll)
    embed = discord.Embed(title=fields["title"], description=fields["description"], color=discord.Color.blurple())
    embed.set_footer(text=fields["footer"])
    return embed


class PollVoteButton(discord.ui.DynamicItem[discord.ui.Button], template=r"pulse:poll:(?P<pid>[A-Za-z0-9_-]{1,60}):(?P<idx>\d)"):
    """#44: Abstimmungs-Button einer Umfragekarte (ID enthält Umfrage und Option, daher neustartfest)."""

    def __init__(self, poll_id: str, index: int, label: str = ""):
        import pulse_poll_cards as polls
        super().__init__(discord.ui.Button(label=(label or f"Option {int(index) + 1}")[:80], style=discord.ButtonStyle.primary, custom_id=polls.custom_id(poll_id, index)))
        self.poll_id, self.index = poll_id, int(index)

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["pid"], int(match["idx"]))

    async def callback(self, interaction: discord.Interaction):
        import asyncio

        import pulse_poll_cards as polls
        import pulse_ultimate
        import webserver
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config())
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message("❌ Diese Umfrage ist für das Team.", ephemeral=True); return
        try:
            poll = await asyncio.to_thread(polls.vote, self.poll_id, interaction.user.id, self.index)
        except pulse_ultimate.PollError as exc:
            await interaction.response.send_message(f"❌ {exc.message}", ephemeral=True); return
        await interaction.response.edit_message(embed=_poll_card_embed(poll))


async def _announcement_template_autocomplete(interaction: discord.Interaction, current: str):
    """Offer only central announcement templates the caller may use in this guild."""
    if interaction.guild is None:
        return []
    try:
        import webserver
        import pulse_templates

        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member or not pulse_templates.can_use(perms, "announcement"):
            return []
        rows = pulse_templates.lookup(perms, interaction.guild.id, "announcement")
        needle = str(current or "").casefold()
        return [
            app_commands.Choice(
                name=f"{row['title']} · v{row['current_version']}"[:100],
                value=pulse_templates.selection_token(row["id"], row["current_version"]),
            )
            for row in rows
            if needle in f"{row['title']} {row['scope']} {row['id']}".casefold()
        ][:25]
    except Exception:
        return []


class PulsePro(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        try:
            bot.add_dynamic_items(PollVoteButton)
        except Exception as exc:
            record_error("Umfragekarten", exc)
        try:
            bot.add_dynamic_items(EventRsvpButton)
        except Exception as exc:  # a bot without dynamic-item support keeps every other function
            record_error("Terminkarten", exc)
        self.housekeeping_loop.start()

    def cog_unload(self):
        self.housekeeping_loop.cancel()

    def guild(self):
        return self.bot.get_guild(GUILD_ID) if GUILD_ID else None

    def team_members(self, guild):
        try:
            import webserver
            cfg = webserver.load_config()
            role_ids = set(cfg.get("team_role_ids", []))
            return [m for m in guild.members if not m.bot and any(r.id in role_ids for r in m.roles)]
        except Exception as exc:
            record_error("Housekeeping (5 min)", exc)
            return []

    def manager_members(self, guild):
        try:
            import webserver
            cfg = webserver.load_config()
            role_ids = cfg.get("team_role_ids", [])
            out = []
            for m in self.team_members(guild):
                perms, _ = webserver.compute_perms(guild, m.id, cfg)
                if perms.get("can_promote") or perms.get("is_admin"):
                    out.append(m)
            return out
        except Exception as exc:
            record_error("Housekeeping (5 min)", exc)
            return []

    @tasks.loop(minutes=5)
    @tracked("Housekeeping (5 min)", 300)  # P-06
    async def housekeeping_loop(self):
        guild = self.guild()
        if not guild:
            return
        try:
            # Keep important work visible without repeatedly notifying the same person.
            now = datetime.now(timezone.utc)
            import webserver
            # Resolve permissions/team managers once per pass instead of for each ticket/application.
            manager_cache = self.manager_members(guild)
            housekeeping_cfg = webserver.load_config()
            # Warning/probation expiries and their Discord role consequences must be
            # enforced repeatedly, including after a bot restart.
            try:
                warn_expiry = await webserver.cleanup_expired_team_warnings(guild, housekeeping_cfg)
                penalty_expiry = await webserver.cleanup_expired_warn_restrictions(guild, housekeeping_cfg)
                probation_expiry = await webserver.process_expired_probations(guild)
                if warn_expiry.get("expired") or warn_expiry.get("failed") or penalty_expiry.get("removed") or penalty_expiry.get("failed") or probation_expiry.get("completed") or probation_expiry.get("failed"):
                    print(
                        f"🧾 Ablaufkontrolle: Warnungen {warn_expiry}; "
                        f"Sperrrollen {penalty_expiry}; Probezeiten {probation_expiry}"
                    )
            except Exception as exc:
                record_error("Housekeeping (5 min)", exc)
            try:
                shift_report = await webserver.process_overdue_shifts(guild, housekeeping_cfg)
                if shift_report.get("closed") or shift_report.get("warned") or shift_report.get("failed") or shift_report.get("max_warns"):
                    print(f"⏱ Automatische Schichtkontrolle: {shift_report}")
            except Exception as exc:
                record_error("Housekeeping (5 min)", exc)
            if now.hour == 3 and now.minute < 5:
                try:
                    db.purge_old_notifications(90)
                except Exception as exc:
                    record_error("Housekeeping (5 min)", exc)
            try:
                # D-08: retention periods (off by default) – at most once a day, in a worker thread.
                import pulse_retention
                if pulse_retention.due_today(now):
                    report = await asyncio.to_thread(pulse_retention.run, webserver, now)
                    if report.get("ran"):
                        print(f"🔒 Datenbereinigung: {report['applications']} Bewerbungen, {report['audit']} Audit-Einträge entfernt.")
            except Exception as exc:
                record_error("Housekeeping (5 min)", exc)
            overdue = [t for t in db.list_tasks(limit=1000) if t.get("due_at") and t.get("status") not in ("done", "archived")]
            for task in overdue:
                try:
                    due = datetime.fromisoformat(str(task["due_at"]).replace("Z", "+00:00"))
                    if due.tzinfo is None:
                        due = due.replace(tzinfo=timezone.utc)
                except Exception:
                    continue
                if due <= now and task.get("assignee_id"):
                    try:
                        db.notify(
                            task["assignee_id"],
                            "⏰ Aufgabe überfällig",
                            f"{task['title']} ist überfällig.",
                            "warning",
                            "/tasks",
                            f"overdue:{task['id']}",
                            21600,
                        )
                    except Exception as exc:  # Phase 14.6: must not skip ticket/LOA reminders and presence
                        record_error("Housekeeping (5 min)", exc)
                        break
            # Bewerbungen, die länger als 48h offen sind, an berechtigte Entscheider melden.
            try:
                apps = webserver.load_json(webserver.APPS_FILE, {})
                for aid, app_data in apps.items():
                    if app_data.get("status") != "pending":
                        continue
                    # D-09: tolerant parser (Berlin time, any stored format); unreadable dates are skipped.
                    created = parse_timestamp(app_data.get("created_at"))
                    if created is None or (now - created).total_seconds() < 172800:
                        continue
                    for manager in manager_cache:
                        db.notify(manager.id, "📝 Bewerbung wartet", f"Bewerbung {aid} von {app_data.get('name','Unbekannt')} wartet seit über 48 Stunden.", "warning", "/applications", f"stale-application:{aid}", 86400)
            except Exception as exc:
                record_error("Housekeeping (5 min)", exc)

            for ticket in db.list_tickets(limit=1000, open_only=True):
                if ticket.get("status") == "closed":
                    continue
                try:
                    opened = datetime.fromisoformat(str(ticket["opened_at"]).replace("Z", "+00:00"))
                    if opened.tzinfo is None:
                        opened = opened.replace(tzinfo=timezone.utc)
                except Exception:
                    continue
                age = (now - opened).total_seconds()
                if age >= 1800:
                    try:
                        for member in manager_cache:
                            db.notify(
                                member.id,
                                "🎫 Ticket wartet",
                                f"{ticket['category']} · {ticket['user_name']} wartet seit mehr als 30 Minuten.",
                                "warning",
                                "/tickets",
                                f"stale-ticket:{ticket['id']}",
                                21600,
                            )
                    except Exception as exc:  # Phase 14.6: must not skip LOA reminders and presence
                        record_error("Housekeeping (5 min)", exc)
                        break
            # LOA end reminder when the existing web data contains ISO dates.
            try:
                import webserver
                loas = webserver.get_loas()
                end_window = now.astimezone(webserver.TZ) if getattr(webserver, "TZ", None) else now
                for item in loas.values():
                    raw = str(item.get("bis", ""))
                    try:
                        end = datetime.fromisoformat(raw)
                        if end.tzinfo is None:
                            end = end.replace(tzinfo=end_window.tzinfo)
                        hours = (end - end_window).total_seconds() / 3600
                        if 0 <= hours <= 24:
                            uid = item.get("user_id") or item.get("discord_id")
                            if uid:
                                db.notify(uid, "🌴 LOA endet bald", "Deine Abmeldung endet innerhalb der nächsten 24 Stunden.", "info", "/loa", f"loa-ending:{uid}:{raw}", 86400)
                    except Exception:
                        continue
            except Exception as exc:
                record_error("Housekeeping (5 min)", exc)
            try:
                import pulse_presence  # BOT-13
                await pulse_presence.update(self.bot)
            except Exception as exc:
                record_error("Housekeeping (5 min)", exc)
        except Exception as exc:
            record_error("Housekeeping (5 min)", exc)

    @housekeeping_loop.before_loop
    async def before_housekeeping(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_ready(self):
        # BOT-13: the status is set once in main.on_ready via pulse_presence (no second, differently counted text)
        await self.send_startup_report()

    async def send_startup_report(self):
        """Post one compact start report per process to the optional system alert channel."""
        if getattr(self.bot, "_pulse_startup_report_sent", False):
            return  # on_ready also fires after gateway reconnects
        self.bot._pulse_startup_report_sent = True
        raw_channel = os.getenv("PULSE_SYSTEM_ALERT_CHANNEL_ID", "").strip()
        guild = self.guild()
        if not raw_channel.isdigit() or not guild:
            return
        channel = guild.get_channel(int(raw_channel))
        if channel is None:
            print(f"⚠️ Start-Diagnose: Alert-Kanal {raw_channel} nicht gefunden.")
            return
        try:
            import webserver
            import pulse_ultimate
            loaded = getattr(self.bot, "pulse_loaded_cogs", [])
            failed = getattr(self.bot, "pulse_failed_cogs", [])
            synced = getattr(self.bot, "pulse_synced_commands", None)
            rss = pulse_ultimate.process_rss_mb()
            ok = not failed and synced is not None
            embed = discord.Embed(
                title=("✅" if ok else "⚠️") + " Pulse gestartet",
                description=f"Version **{getattr(webserver, 'PULSE_VERSION', '?')}** ist online.",
                color=_pulse_color("success") if ok else _pulse_color("warning"),
                timestamp=datetime.now(timezone.utc),
            )
            embed.add_field(name="Module", value=f"{len(loaded)} geladen" + (f", {len(failed)} Fehler" if failed else ""), inline=True)
            embed.add_field(name="Slash Commands", value=str(synced) if synced is not None else "Sync fehlgeschlagen", inline=True)
            embed.add_field(name="RAM", value=f"{rss:.0f} MB" if rss else "nicht messbar", inline=True)
            if failed:
                embed.add_field(name="Nicht geladen", value="\n".join(f"• {x}" for x in failed[:10])[:1000], inline=False)
            embed.add_field(name="Dashboard", value=f"[Öffnen]({panel_url('/me')})", inline=False)
            await send_styled(channel, embed=embed)
        except (discord.Forbidden, discord.HTTPException) as exc:
            print(f"⚠️ Start-Diagnose konnte nicht gesendet werden: {type(exc).__name__}")
        except Exception as exc:
            print(f"⚠️ Start-Diagnose fehlgeschlagen: {type(exc).__name__}: {exc}")

    @app_commands.command(name="ultimate", description="Öffnet das Pulse Command Center im Dashboard.")
    async def ultimate(self, interaction: discord.Interaction):
        """Provide the actual Discord slash command for the existing /ultimate dashboard route."""
        if not interaction.guild:
            await interaction.response.send_message(
                "Dieser Befehl ist nur auf dem Server verfügbar.", ephemeral=True
            )
            return

        import webserver
        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(
            interaction.guild, interaction.user.id, cfg
        )
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message(
                "❌ Du hast keinen Zugriff auf Pulse.", ephemeral=True
            )
            return

        url = panel_url("/ultimate")
        embed = discord.Embed(
            title="⚡ Pulse Command Center",
            description=(
                "Öffne die zentrale Team- und Systemübersicht von Pulse. "
                "Der Link ist nur für angemeldete, berechtigte Teammitglieder nutzbar."
            ),
            color=_pulse_color("info"),
        )
        view = discord.ui.View(timeout=60)
        if url.startswith(("https://", "http://")):
            embed.add_field(
                name="Dashboard",
                value=f"[Command Center öffnen]({url})",
                inline=False,
            )
            view.add_item(
                discord.ui.Button(
                    label="Command Center öffnen",
                    style=discord.ButtonStyle.link,
                    url=url,
                    emoji="⚡",
                )
            )
            await interaction.response.send_message(
                embed=embed, view=view, ephemeral=True
            )
        else:
            embed.add_field(
                name="Dashboard-Adresse fehlt",
                value=(
                    "Die öffentliche Dashboard-Adresse ist noch nicht konfiguriert. "
                    "Bitte PUBLIC_BASE_URL in der .env prüfen."
                ),
                inline=False,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="pulse-favoriten", description="Deine persönlichen Schnellzugriffe auf Pulse-Befehle verwalten.")
    @app_commands.describe(
        aktion="Favoriten anzeigen, hinzufügen oder entfernen",
        befehl="Der Slash-Befehl, den du speichern oder entfernen möchtest",
    )
    @app_commands.choices(aktion=[
        app_commands.Choice(name="Anzeigen", value="anzeigen"),
        app_commands.Choice(name="Hinzufügen", value="hinzufügen"),
        app_commands.Choice(name="Entfernen", value="entfernen"),
    ])
    @app_commands.autocomplete(befehl=_pulse_favorites_autocomplete)
    async def pulse_favorites(
        self,
        interaction: discord.Interaction,
        aktion: app_commands.Choice[str],
        befehl: str = "",
    ):
        """Manage up to eight per-user shortcuts without granting additional command rights."""
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True)
            return
        import webserver
        import pulse_command_favorites as favorites

        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message("❌ Du hast keinen Zugriff auf Pulse.", ephemeral=True)
            return

        key = favorites.setting_key(interaction.user.id)
        saved = favorites.normalize_favorites(db.get_setting(key, []))
        allowed = favorites.permitted_command_names(
            self.bot.tree,
            perms,
            getattr(interaction.user, "guild_permissions", None),
        )
        action = str(getattr(aktion, "value", aktion) or "")

        if action == "anzeigen":
            embed = discord.Embed(
                title="⭐ Deine Pulse-Befehlsfavoriten",
                description="Deine persönlichen Schnellzugriffe. Ein Klick auf einen Befehlsnamen öffnet die passende Slash-Befehl-Eingabe.",
                color=_pulse_color("info"),
            )
            if not saved:
                embed.description = "Du hast noch keine Befehlsfavoriten gespeichert. Nutze /pulse-favoriten mit Hinzufügen."
            else:
                rows = []
                for name in saved:
                    if name in allowed:
                        rows.append(f"• {favorites.command_mention(self.bot.tree, name)}")
                    else:
                        rows.append("• Ein gespeicherter Befehl ist derzeit nicht verfügbar.")
                embed.add_field(name=f"Gespeichert ({len(saved)}/{favorites.MAX_FAVORITES})", value="\n".join(rows)[:1024], inline=False)
            embed.set_footer(text="Favoriten ändern keine Berechtigungen. Rechte werden bei jedem Befehl erneut geprüft.")
            await interaction.response.send_message(embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
            return

        if action not in {"hinzufügen", "entfernen"}:
            await interaction.response.send_message("❌ Unbekannte Favoritenaktion.", ephemeral=True)
            return
        if not str(befehl or "").strip():
            await interaction.response.send_message("Bitte wähle einen Befehl über die Autovervollständigung aus.", ephemeral=True)
            return

        try:
            if action == "hinzufügen":
                updated = favorites.add_favorite(saved, befehl, allowed)
                message = f"⭐ /{befehl} wurde zu deinen Favoriten hinzugefügt."
            else:
                updated = favorites.remove_favorite(saved, befehl)
                message = f"🗑 /{befehl} wurde aus deinen Favoriten entfernt."
            db.set_setting(key, updated)
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        await interaction.response.send_message(
            f"{message} ({len(updated)}/{favorites.MAX_FAVORITES})",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name="pulse", description="Öffnet Pulse und zeigt die wichtigsten Teamzahlen.")
    async def pulse(self, interaction: discord.Interaction):
        try:
            if not interaction.guild:
                await interaction.response.send_message("Dieser Befehl ist nur auf dem Server verfügbar.", ephemeral=True)
                return
            import webserver
            cfg = webserver.load_config()
            perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
            if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
                await interaction.response.send_message("❌ Du hast keinen Zugriff auf Pulse.", ephemeral=True)
                return
            shifts = webserver.load_shift_state()
            active = len(shifts.get("active_shifts", {}))
            tickets = len([x for x in db.list_tickets(limit=1000, open_only=True) if x.get("status") != "closed"])
            tasks_open = len([x for x in db.list_tasks(limit=1000) if x.get("status") in ("open", "in_progress")])
            promos = len(db.promotion_requests("pending", 100))
            embed = discord.Embed(title="⚡ Pulse TeamOS", description="Zentrale Teamverwaltung", color=_pulse_color("info"))
            embed.add_field(name="🟢 Im Dienst", value=str(active), inline=True)
            embed.add_field(name="🎫 Offene Tickets", value=str(tickets), inline=True)
            embed.add_field(name="📋 Aktive Aufgaben", value=str(tasks_open), inline=True)
            embed.add_field(name="✓ Freigaben", value=str(promos), inline=True)
            # Personal block: the most common question is "how am I doing this week?".
            uid = str(interaction.user.id)
            own = shifts.get("active_shifts", {}).get(uid)
            weekly = (
                webserver.calculate_weekly_seconds(uid, shifts.get("history", []), shifts.get("active_shifts", {}))
                if "history" in shifts else webserver.calculate_weekly_seconds_for_member(uid, shifts.get("active_shifts", {}))
            )
            goal = float(cfg.get("weekly_goal_hours", 3.0) or 0)
            pct = min(100, int(weekly * 100 / (goal * 3600))) if goal else 100
            state = {"online": "🟢 Im Dienst", "break": "☕ Pause"}.get(own.get("status") if own else "", "⚪ Nicht im Dienst")
            my_tasks = len([
                task for task in db.list_tasks(assignee_id=uid, limit=100)
                if task.get("status") not in ("done", "archived")
            ])
            my_tickets = len([
                ticket for ticket in db.list_tickets(claimed_by_id=uid, limit=100, open_only=True)
                if ticket.get("status") != "closed"
            ])
            attempts = db.attempts(user_id=uid, limit=100)
            passed_trainings = {
                str(item.get("training_id"))
                for item in attempts
                if item.get("passed") and item.get("training_id")
            }
            configured_role_ids = {
                int(role_id) for role_id in cfg.get("team_role_ids", [])
                if str(role_id).isdigit()
            }
            team_roles = [
                role for role in getattr(member, "roles", [])
                if int(getattr(role, "id", 0) or 0) in configured_role_ids
            ]
            highest_role = max(
                team_roles,
                key=lambda role: int(getattr(role, "position", 0) or 0),
                default=None,
            )
            role_name = getattr(highest_role, "name", None) or "Keine Teamrolle"
            embed.add_field(
                name="👤 Deine Übersicht",
                value=(
                    f"🎖 {role_name}\n{state}\n"
                    f"⏱ {webserver.fmt_duration(weekly)} von {goal:g} h ({pct} %)\n"
                    f"📋 {my_tasks} offene Aufgaben · 🎫 {my_tickets} übernommene Tickets\n"
                    f"🎓 {len(passed_trainings)} bestandene Schulungen"
                ),
                inline=False,
            )
            embed.add_field(name="🌐 Dashboard", value=f"[Mein Pulse]({panel_url('/me')}) · [Übersicht]({panel_url()})", inline=False)
            embed.set_footer(text="Pulse Pro")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as exc:
            print(f"Pulse slash command error: {exc}")
            if not interaction.response.is_done():
                await interaction.response.send_message("Pulse konnte gerade nicht geladen werden.", ephemeral=True)

    @app_commands.command(name="pulse-hilfe", description="Zeigt alle Pulse-Befehle, passend zu deinen Rechten.")
    async def pulse_help(self, interaction: discord.Interaction):
        import pulse_i18n
        locale = pulse_i18n.get_locale(getattr(interaction.user, "id", None), getattr(interaction, "locale", None))
        if not interaction.guild:
            await interaction.response.send_message(pulse_i18n.translate(locale, "guild_only"), ephemeral=True)
            return
        import webserver
        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message(pulse_i18n.translate(locale, "no_access"), ephemeral=True)
            return
        # BOT-04: generated from the registered commands (incl. groups like /dienst), filtered by rights.
        from pulse_command_help import build_help, entries
        sections = build_help(entries(self.bot.tree), perms, getattr(interaction.user, "guild_permissions", None))
        embed = discord.Embed(
            title=pulse_i18n.translate(locale, "help_title"),
            description=pulse_i18n.translate(locale, "help_dashboard", url=panel_url('/me')),
            color=_pulse_color("info"),
        )
        # Discord limits: 1024 characters per field, 25 fields and 6000 characters per embed.
        def add(name, lines):
            value = "\n".join(lines)
            if len(embed.fields) >= 24 or len(embed) + len(name) + len(value) > 5800:
                return False
            embed.add_field(name=name, value=value, inline=False)
            return True
        complete = True
        for title, rows in sections:
            title = pulse_i18n.translate_help_section(locale, title)
            chunk, part = [], 0
            for cmd, text in rows:
                line = f"`{cmd}` – {(text or '')[:60]}"
                if sum(len(x) + 1 for x in chunk) + len(line) > 1000:
                    complete = add(title + pulse_i18n.translate(locale, "help_continued") if part else title, chunk) and complete
                    chunk, part = [], part + 1
                chunk.append(line)
            if chunk:
                complete = add(title + pulse_i18n.translate(locale, "help_continued") if part else title, chunk) and complete
        if not complete:
            embed.description += pulse_i18n.translate(locale, "help_overflow")
        embed.set_footer(text=pulse_i18n.translate(locale, "help_footer"))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="teamstatus", description="Zeigt den aktuellen Teamstatus.")
    async def teamstatus(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True)
            return
        import webserver
        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message("❌ Kein Zugriff.", ephemeral=True)
            return
        members = self.team_members(interaction.guild)
        active = webserver.load_shifts().get("active_shifts", {})
        lines = []
        for m in sorted(members, key=lambda x: x.display_name.lower()):
            sh = active.get(str(m.id))
            discord_status = str(getattr(m, "status", discord.Status.offline))
            presence = {"online":"🟢 Online","idle":"🟡 AFK","dnd":"🔴 Nicht stören","offline":"⚪ Offline"}.get(discord_status, "⚪ Offline")
            shift_state = " · 🟢 Im Dienst" if sh and sh.get("status") == "online" else (" · ☕ Pause" if sh and sh.get("status") == "break" else "")
            activity = ""
            for a in (getattr(m, "activities", []) or []):
                value = getattr(a, "name", None) or getattr(a, "state", None)
                if value:
                    activity = f" · {str(value)[:60]}"
                    break
            lines.append(f"{presence}{shift_state} · **{m.display_name}**{activity}")
        text = "\n".join(lines[:40]) or "Keine Teammitglieder gefunden."
        embed = discord.Embed(title="◉ Pulse Teamstatus", description=text, color=_pulse_color("info"))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="mytasks", description="Zeigt deine offenen Pulse-Aufgaben.")
    async def mytasks(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True)
            return
        import webserver
        cfg = webserver.load_config()
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member:
            await interaction.response.send_message("❌ Kein Zugriff.", ephemeral=True)
            return
        rows = db.list_tasks(assignee_id=interaction.user.id, limit=12)
        rows = [x for x in rows if x.get("status") not in ("done", "archived")]
        if not rows:
            await interaction.response.send_message("✅ Du hast aktuell keine offenen Aufgaben.", ephemeral=True)
            return
        embed = discord.Embed(title="📋 Meine Aufgaben", color=_pulse_color("info"))
        for task in rows[:8]:
            pr = {"urgent":"🚨","high":"🟠","normal":"🟢","low":"⚪"}.get(task.get("priority"),"•")
            embed.add_field(name=f"{pr} {task['title']}", value=f"{task.get('description') or 'Keine Beschreibung'}\n`{task['id']}`", inline=False)
        embed.set_footer(text=f"Weitere Aufgaben: {panel_url('/tasks')}")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="meine-tickets", description="Zeigt dir deine letzten Tickets auf diesem Discord-Server.")
    async def my_tickets(self, interaction: discord.Interaction):
        """Private self-service view; SQL scopes the result to the caller and current guild."""
        if interaction.guild is None:
            await interaction.response.send_message("Dieser Befehl ist nur auf einem Discord-Server verfügbar.", ephemeral=True)
            return
        try:
            rows = db.list_user_tickets(interaction.guild.id, interaction.user.id, limit=10)
        except Exception as exc:
            record_error("Meine Tickets", exc)
            await interaction.response.send_message("Deine Tickets konnten gerade nicht geladen werden.", ephemeral=True)
            return
        if not rows:
            await interaction.response.send_message("🎫 Du hast auf diesem Server noch keine Tickets erstellt.", ephemeral=True)
            return
        status_labels = {
            "open": "Offen",
            "in_progress": "In Bearbeitung",
            "waiting": "Wartet",
            "closed": "Geschlossen",
        }
        priority_labels = {"urgent": "Dringend", "high": "Hoch", "normal": "Normal", "low": "Niedrig"}
        embed = discord.Embed(title="🎫 Deine Tickets", color=_pulse_color("info"))
        for ticket in rows[:10]:
            ticket_id = _private_label(ticket.get("id"), "Unbekannte ID", 50)
            category = _private_label(ticket.get("category"), "Ohne Kategorie", 70)
            status = status_labels.get(str(ticket.get("status") or ""), _private_label(ticket.get("status"), "Unbekannt", 40))
            priority = priority_labels.get(str(ticket.get("priority") or ""), "Normal")
            channel_id = str(ticket.get("channel_id") or "")
            channel = f"<#{channel_id}>" if channel_id.isdigit() else "Kanal nicht verfügbar"
            value = (
                f"**Status:** {status} · **Priorität:** {priority}\n"
                f"**Erstellt:** {_private_timestamp(ticket.get('opened_at'))}\n"
                f"**Kanal:** {channel}"
            )
            embed.add_field(name=f"{category} · {ticket_id}", value=value[:1024], inline=False)
        embed.set_footer(text="Private Ansicht · Es werden nur deine Tickets dieses Servers angezeigt.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="meine-events", description="Zeigt deine kommenden Event- und Meeting-Anmeldungen.")
    async def my_events(self, interaction: discord.Interaction):
        """Private RSVP view; the query returns only the invoking user's own responses."""
        if interaction.guild is None:
            await interaction.response.send_message("Dieser Befehl ist nur auf einem Discord-Server verfügbar.", ephemeral=True)
            return
        try:
            import pulse_ultimate
            rows = pulse_ultimate.list_user_calendar_rsvps(interaction.user.id, limit=10)
        except Exception as exc:
            record_error("Meine Events", exc)
            await interaction.response.send_message("Deine Event-Anmeldungen konnten gerade nicht geladen werden.", ephemeral=True)
            return
        if not rows:
            await interaction.response.send_message("📅 Du hast aktuell keine kommenden Event- oder Meeting-Anmeldungen.", ephemeral=True)
            return
        embed = discord.Embed(title="📅 Deine kommenden Events", color=_pulse_color("info"))
        for event in rows[:10]:
            title = _private_label(event.get("title"), "Termin ohne Titel", 180)
            response = "✅ Zugesagt" if event.get("response") == "going" else "❌ Abgesagt"
            kind = _private_label(event.get("kind"), "Event", 35)
            location = _private_label(event.get("location"), "Kein Ort angegeben", 100)
            value = (
                f"**Beginn:** {_private_timestamp(event.get('start_at'))}\n"
                f"**Rückmeldung:** {response} · **Art:** {kind}\n"
                f"**Ort:** {location}"
            )
            embed.add_field(name=title, value=value[:1024], inline=False)
        embed.set_footer(text="Private Ansicht · Rückmeldung ändern: /event-rueckmeldung")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="event-rueckmeldung",
        description="Sagt zu einem kommenden Team-Termin zu oder ab oder zieht deine Rückmeldung zurück.",
    )
    @app_commands.describe(termin="Kommender Termin", rueckmeldung="Deine Rückmeldung")
    @app_commands.choices(rueckmeldung=[
        app_commands.Choice(name="Zusagen", value="going"),
        app_commands.Choice(name="Absagen", value="declined"),
        app_commands.Choice(name="Rückmeldung zurückziehen", value="remove"),
    ])
    @app_commands.autocomplete(termin=_calendar_rsvp_autocomplete)
    async def event_rsvp(self, interaction: discord.Interaction, termin: str, rueckmeldung: app_commands.Choice[str]):
        """Same rules as the dashboard RSVP; writes only the caller's own row."""
        if not _calendar_rsvp_allowed(interaction):
            await interaction.response.send_message(
                "❌ Rückmeldungen zu Team-Terminen sind nur mit Pulse-Zugang möglich.", ephemeral=True
            )
            return
        import pulse_ultimate
        response = getattr(rueckmeldung, "value", rueckmeldung)
        display_name = getattr(interaction.user, "display_name", None) or "Teammitglied"
        try:
            event = pulse_ultimate.set_calendar_rsvp(
                termin, interaction.user.id, display_name, response, require_upcoming=True
            )
        except pulse_ultimate.CalendarRsvpError as exc:
            await interaction.response.send_message(f"❌ {exc.message}", ephemeral=True)
            return
        except Exception as exc:
            record_error("Event-Rückmeldung", exc)
            await interaction.response.send_message("Deine Rückmeldung konnte gerade nicht gespeichert werden.", ephemeral=True)
            return
        label = {"going": "zugesagt", "declined": "abgesagt", "remove": "zurückgezogen"}[response]
        try:
            actor = SimpleNamespace(user={"id": str(interaction.user.id), "global_name": display_name})
            pulse_ultimate.audit(actor, "Kalenderteilnahme geändert", event["id"], str(event["title"]), f"{label} (Discord)")
        except Exception as exc:
            record_error("Event-Rückmeldung (Audit)", exc)
        title = _private_label(event.get("title"), "Termin ohne Titel", 180)
        await interaction.response.send_message(
            f"✅ Rückmeldung {label}: **{title}** · {_private_timestamp(event.get('start_at'))}",
            ephemeral=True,
        )

    @app_commands.command(name="meine-benachrichtigungen", description="Zeigt deine persönlichen Pulse-Benachrichtigungseinstellungen.")
    async def my_notifications(self, interaction: discord.Interaction):
        """Read-only view of the caller's notification preferences; no other member is queried."""
        try:
            import pulse_notify_prefs
            prefs = pulse_notify_prefs.load(interaction.user.id)
            muted = set(prefs.get("muted") or [])
            muted_labels = [
                label for key, (label, _keywords) in pulse_notify_prefs.CATEGORIES.items()
                if key in muted
            ]
            muted_text = ", ".join(muted_labels) if muted_labels else "Keine Bereiche stummgeschaltet"
            quiet = _quiet_hours_label(prefs.get("quiet_from"), prefs.get("quiet_to"))
            embed = discord.Embed(title="🔔 Deine Benachrichtigungen", color=_pulse_color("info"))
            embed.add_field(name="Discord-Direktnachrichten", value="Aktiviert" if prefs.get("dm") else "Deaktiviert", inline=True)
            embed.add_field(name="Deine Ruhezeit", value=quiet, inline=True)
            embed.add_field(name="Stummgeschaltete Bereiche", value=muted_text, inline=False)
            embed.add_field(
                name="Wichtiger Hinweis",
                value="System- und Sicherheitsmeldungen können nicht stummgeschaltet werden.",
                inline=False,
            )
            embed.set_footer(text="Private Ansicht · Es werden nur deine persönlichen Einstellungen angezeigt.")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as exc:
            record_error("Meine Benachrichtigungen", exc)
            await interaction.response.send_message(
                "Deine Benachrichtigungseinstellungen konnten gerade nicht geladen werden.",
                ephemeral=True,
            )

    @app_commands.command(name="selbstservice", description="Deine Tickets, Termine und Einstellungen auf einen Blick.")
    async def self_service(self, interaction: discord.Interaction):
        """Bundled private overview; each part reads only the caller's own data and fails on its own."""
        if interaction.guild is None:
            await interaction.response.send_message("Dieser Befehl ist nur auf einem Discord-Server verfügbar.", ephemeral=True)
            return
        embed = discord.Embed(title="🧭 Dein Selbstservice", color=_pulse_color("info"))
        try:
            tickets = db.list_user_tickets(interaction.guild.id, interaction.user.id, limit=10, open_only=True)
            open_tickets = [t for t in tickets if str(t.get("status") or "") != "closed"]
            lines = [
                f"<#{t['channel_id']}>" if str(t.get("channel_id") or "").isdigit() else _private_label(t.get("id"), "Ticket", 50)
                for t in open_tickets[:3]
            ]
            value = f"{len(open_tickets)} offen" + (": " + ", ".join(lines) if lines else "")
        except Exception as exc:
            record_error("Selbstservice (Tickets)", exc)
            value = "Gerade nicht verfügbar."
        embed.add_field(name="🎫 Tickets · /meine-tickets", value=value[:1024], inline=False)
        try:
            import pulse_ultimate
            events = pulse_ultimate.list_user_calendar_rsvps(interaction.user.id, limit=3)
            value = "\n".join(
                f"{'✅' if e.get('response') == 'going' else '❌'} {_private_label(e.get('title'), 'Termin', 80)} · "
                f"{_private_timestamp(e.get('start_at'))}"
                for e in events
            ) or "Keine kommenden Rückmeldungen."
        except Exception as exc:
            record_error("Selbstservice (Termine)", exc)
            value = "Gerade nicht verfügbar."
        embed.add_field(name="📅 Termine · /meine-events · /event-rueckmeldung", value=value[:1024], inline=False)
        try:
            import pulse_notify_prefs
            prefs = pulse_notify_prefs.load(interaction.user.id)
            value = (
                f"DMs: {'aktiviert' if prefs.get('dm') else 'deaktiviert'} · "
                f"Ruhezeit: {_quiet_hours_label(prefs.get('quiet_from'), prefs.get('quiet_to'))} · "
                f"{len(prefs.get('muted') or [])} Bereiche stumm"
            )
        except Exception as exc:
            record_error("Selbstservice (Benachrichtigungen)", exc)
            value = "Gerade nicht verfügbar."
        embed.add_field(name="🔔 Benachrichtigungen · /meine-benachrichtigungen", value=value[:1024], inline=False)
        embed.set_footer(text="Private Ansicht · Es werden nur deine eigenen Daten dieses Servers angezeigt.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="teamannounce", description="Sendet eine Team-Ankündigung und speichert sie in Pulse.")
    @app_commands.describe(
        title="Kurzer Titel (bei Vorlagenauswahl automatisch ausgefüllt)",
        message="Inhalt der Ankündigung (bei Vorlagenauswahl automatisch ausgefüllt)",
        importance="Priorität",
        bestaetigung="Lesebestätigung verlangen",
        vorschau="Erst eine Vorschau mit Bestätigung zeigen",
        vorlage="Optionale zentrale Ankündigungsvorlage",
    )
    @app_commands.choices(importance=[app_commands.Choice(name="Info", value="info"),app_commands.Choice(name="Wichtig", value="warning"),app_commands.Choice(name="Dringend", value="urgent")])
    @app_commands.autocomplete(vorlage=_announcement_template_autocomplete)
    async def teamannounce(
        self,
        interaction: discord.Interaction,
        title: str = "",
        message: str = "",
        importance: app_commands.Choice[str] = None,
        bestaetigung: bool = False,
        vorschau: bool = False,
        vorlage: str = "",
    ):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import webserver
        cfg=webserver.load_config(); perms, member=webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        import pulse_policy
        if not member or not pulse_policy.can(perms, "announcement.publish"):
            await interaction.response.send_message("❌ Dafür fehlt dir die Berechtigung.", ephemeral=True); return
        kind = importance.value if importance else "info"
        title = str(title or "").strip()[:160]
        message = str(message or "").strip()[:4000]
        if vorlage:
            try:
                import pulse_templates

                parsed = pulse_templates.parse_selection_token(vorlage)
                if parsed is None:
                    raise ValueError("Bitte eine Vorlage aus der Autovervollständigung auswählen.")
                template_id, template_version = parsed
                template = pulse_templates.get(perms, interaction.guild.id, template_id, template_version)
                if template is None or template.get("kind") != "announcement" or template.get("archived_at"):
                    raise ValueError("Diese Ankündigungsvorlage ist nicht mehr verfügbar.")
                values = {
                    "server": interaction.guild.name,
                    "name": interaction.user.display_name,
                    "datum": datetime.now(getattr(webserver, "TZ", timezone.utc)).strftime("%d.%m.%Y"),
                }
                rendered = pulse_templates.render(
                    perms, interaction.guild.id, template_id, values, version=template_version
                )
                title = str(template["title"]).strip()[:160]
                message = rendered["text"][:4000]
            except (ValueError, PermissionError) as exc:
                await interaction.response.send_message("❌ " + str(exc), ephemeral=True)
                return
        if not title or not message:
            await interaction.response.send_message(
                "Titel und Nachricht dürfen nicht leer sein. Gib beide Werte ein oder wähle eine zentrale Vorlage.",
                ephemeral=True,
            )
            return
        if vorschau:  # #121: Vorschau als Aktionskarte - nur die startende Person bestätigt, einmalig, mit erneuter Rechteprüfung
            import pulse_action_cards as action_cards
            guild_ref, user_ref = interaction.guild, interaction.user

            async def run(confirm_interaction):
                text = await self._publish_announcement(guild_ref, user_ref, title, message, kind, bestaetigung, webserver.load_config())
                await confirm_interaction.followup.send(text, ephemeral=True)
            card = action_cards.ActionCard(owner_id=user_ref.id, action="announcement.publish", title=f"Ankündigung: {title}", run=run,
                                           perms_provider=lambda: webserver.compute_perms(guild_ref, user_ref.id, webserver.load_config())[0],
                                           domain="announcement", action_name="publish", ttl=120)
            preview = discord.Embed(title=f"Vorschau · {title}"[:250], description=message[:1500], color=discord.Color.blurple())
            preview.set_footer(text="Mit „Bestätigen“ wird die Ankündigung an das Team gesendet und gespeichert.")
            await interaction.response.send_message(embed=preview, view=action_cards.ActionCardView(card), ephemeral=True)
            return
        text = await self._publish_announcement(interaction.guild, interaction.user, title, message, kind, bestaetigung, cfg)
        await interaction.response.send_message(text, ephemeral=True)

    async def _publish_announcement(self, guild, user, title, message, kind, bestaetigung, cfg) -> str:
        """Speichert die Ankündigung, sendet das Embed und benachrichtigt das Team; gibt den Antworttext zurück."""
        import webserver
        aid=db.create_announcement(title,message,user.id,user.display_name,kind)
        if bestaetigung:  # #53: Lesebestätigung, Bestätigen über /bestaetigungen oder das Dashboard
            import pulse_ack_pages
            pulse_ack_pages.require_and_notify(guild,cfg,"announcement",aid,title,actor_id=user.id,actor_name=user.display_name)
        color=_pulse_color("danger") if kind=="urgent" else _pulse_color("warning") if kind=="warning" else _pulse_color("info")
        sent=await webserver.send_team_update_embed(guild,title,message,color)
        for m in self.team_members(guild):
            if m.id != user.id:
                db.notify(m.id, f"📢 {title}", message, "warning" if kind in ("warning","urgent") else "info", "/announcements", f"announcement:{aid}", 86400)
        return "✅ Ankündigung veröffentlicht" + (f" · {sent.jump_url}" if sent else "")

    @app_commands.command(name="teamtask", description="Erstellt eine Pulse-Aufgabe für ein Teammitglied.")
    @app_commands.describe(member="Zuständiges Teammitglied", title="Aufgabentitel", description="Beschreibung", priority="Priorität", due="Deadline, optional: YYYY-MM-DD HH:MM")
    @app_commands.choices(priority=[app_commands.Choice(name="Normal",value="normal"),app_commands.Choice(name="Hoch",value="high"),app_commands.Choice(name="Dringend",value="urgent")])
    async def teamtask(self, interaction: discord.Interaction, member: discord.Member, title: str, description: str = "", priority: app_commands.Choice[str] = None, due: str = ""):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import webserver
        cfg=webserver.load_config(); perms, actor=webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not actor or not (perms.get("can_manage_tasks") or perms.get("can_promote") or perms.get("is_admin")):
            await interaction.response.send_message("❌ Dafür fehlt dir die Berechtigung.", ephemeral=True); return
        if member.bot:
            await interaction.response.send_message("Bots können keine Team-Aufgaben erhalten.", ephemeral=True); return
        if not any(r.id in cfg.get("team_role_ids",[]) for r in member.roles):
            await interaction.response.send_message("Das ausgewählte Mitglied ist kein Teammitglied.", ephemeral=True); return
        due_at=None
        if due.strip():
            try:
                dt=datetime.strptime(due.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc); due_at=dt.isoformat()
            except ValueError:
                await interaction.response.send_message("Ungültige Deadline. Nutze `YYYY-MM-DD HH:MM`.", ephemeral=True); return
        pr=(priority.value if priority else "normal")
        import pulse_task_actions  # #124: dieselbe Regel, dasselbe Ereignis und dieselbe Benachrichtigung wie im Dashboard
        res=pulse_task_actions.create(perms,interaction.user.id,interaction.user.display_name,title,description=description,assignee_id=member.id,
            assignee_name=member.display_name,priority=pr,due_at=due_at,source="discord")
        if not res["ok"]:
            await interaction.response.send_message(f"❌ {res['message']}", ephemeral=True); return
        tid=res["task"]["id"]
        import pulse_inbox_contract as contract  # #119: derselbe Ort im Dashboard (nur mit PUBLIC_BASE_URL)
        link=contract.absolute_link(contract.link_for(domain="task",target_id=tid),PUBLIC_BASE_URL)
        await interaction.response.send_message(f"✅ Aufgabe `{tid}` wurde **{member.display_name}** zugewiesen."+(f"\n🔗 {link}" if link else ""),ephemeral=True)

    async def _task_autocomplete(self, interaction: discord.Interaction, current: str):
        """#4: offene Aufgaben dieser Person (nur die eigenen; Führungskräfte tippen fremde IDs selbst)."""
        needle = str(current or "").strip().casefold()
        rows = db.list_tasks(assignee_id=interaction.user.id, limit=100)
        return [app_commands.Choice(name=f"{r['title'][:70]} · {r['id']}"[:100], value=str(r["id"])) for r in rows
                if r.get("status") not in ("done", "archived") and (not needle or needle in f"{r['title']} {r['id']}".casefold())][:25]

    @app_commands.command(name="taskdone", description="Markiert eine Pulse-Aufgabe als erledigt.")
    @app_commands.describe(task_id="Pulse Aufgaben-ID")
    @app_commands.autocomplete(task_id=_task_autocomplete)
    async def taskdone(self, interaction: discord.Interaction, task_id: str):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import webserver
        cfg=webserver.load_config(); perms, member=webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not member:
            await interaction.response.send_message("❌ Kein Teamzugriff.", ephemeral=True); return
        task=db.get_task(task_id.strip())
        if not task:
            await interaction.response.send_message("❌ Aufgabe nicht gefunden.", ephemeral=True); return
        if task.get("status") in ("done","archived"):
            await interaction.response.send_message("Die Aufgabe ist bereits erledigt.", ephemeral=True); return
        import pulse_task_actions  # #124: dieselbe Regel, dasselbe Ereignis und dieselbe Benachrichtigung wie im Dashboard
        res=pulse_task_actions.update(perms,interaction.user.id,interaction.user.display_name,task["id"],status="done",source="discord",note="Per Discord erledigt")
        if not res["ok"]:
            msg="❌ Du bist nicht für diese Aufgabe zuständig." if res["code"]=="forbidden" else f"❌ {res['message']}"
            await interaction.response.send_message(msg, ephemeral=True); return
        await interaction.response.send_message(f"✅ `{task['title']}` als erledigt markiert.",ephemeral=True)

    @app_commands.command(name="menue", description="Dein persönliches Pulse-Menü: häufige Aktionen aller Bereiche an einem Ort.")
    async def menue(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import pulse_menu
        import webserver
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config())
        if not member:
            await interaction.response.send_message("❌ Kein Teamzugriff.", ephemeral=True); return
        user_id = interaction.user.id

        def render(key):
            data = pulse_menu.section(key, user_id, perms, PUBLIC_BASE_URL)
            embed = discord.Embed(title=data["title"], description="\n".join(data["lines"]), color=discord.Color.blurple())
            embed.set_footer(text="Das Menü führt nichts aus – die Befehle prüfen deine Rechte selbst.")
            return embed, data["links"]

        def build_view(current):
            view = discord.ui.View(timeout=300)
            select = discord.ui.Select(placeholder="Bereich wählen", options=[
                discord.SelectOption(label=pulse_menu.LABELS[k][2:].strip()[:100], value=k, default=(k == current))
                for k in pulse_menu.available_sections(perms)])

            async def choose(inter: discord.Interaction):
                if inter.user.id != user_id:
                    await inter.response.send_message("Dieses Menü gehört einer anderen Person.", ephemeral=True); return
                embed, links = render(select.values[0])
                await inter.response.edit_message(embed=embed, view=build_view(select.values[0]))
            select.callback = choose
            view.add_item(select)
            for label, url in render(current)[1][:4]:
                view.add_item(discord.ui.Button(label=label[:80], style=discord.ButtonStyle.link, url=url))
            return view
        embed, _links = render("aufgaben")
        await interaction.response.send_message(embed=embed, view=build_view("aufgaben"), ephemeral=True)

    @app_commands.command(name="bestaetigungen", description="Zeigt deine offenen Lesebestätigungen und lässt dich sie bestätigen.")
    async def bestaetigungen(self, interaction: discord.Interaction):
        import pulse_ack
        pending = pulse_ack.pending_for(interaction.user.id)
        if not pending:
            await interaction.response.send_message("✅ Du hast nichts zu bestätigen.", ephemeral=True); return
        shown = pending[:25]
        options = [discord.SelectOption(label=p["title"][:100], value=f"{p['kind']}|{p['subject_id']}", description=p["kind_label"]) for p in shown]
        select = discord.ui.Select(placeholder="Beitrag als gelesen bestätigen", options=options, min_values=1, max_values=len(options))

        async def confirm(inter: discord.Interaction):
            done = 0
            for value in select.values:
                kind, _, sid = value.partition("|")
                done += bool(pulse_ack.acknowledge(kind, sid, inter.user.id, inter.user.display_name))
            await inter.response.edit_message(content=f"✅ {done} Beitrag/Beiträge als gelesen bestätigt.", view=None)
        select.callback = confirm
        view = discord.ui.View(timeout=300)
        view.add_item(select)
        lines = "\n".join(f"• {discord.utils.escape_markdown(p['title'][:90])} ({p['kind_label']})" for p in shown)
        await interaction.response.send_message(f"📌 **Offene Bestätigungen ({len(pending)})**\n{lines}", view=view, ephemeral=True,
                                                allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="umfrage", description="Startet eine Team-Umfrage mit Buttons in diesem Kanal (2 bis 5 Optionen).")
    @app_commands.describe(frage="Die Frage", optionen="Optionen, getrennt mit |", dauer_stunden="Optional: Ende nach so vielen Stunden")
    async def umfrage(self, interaction: discord.Interaction, frage: str, optionen: str, dauer_stunden: app_commands.Range[int, 1, 336] | None = None):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import pulse_poll_cards as polls
        import webserver
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config())
        import pulse_policy
        if not member or not pulse_policy.can(perms, "poll.create"):
            await interaction.response.send_message("❌ Dafür fehlt dir die Berechtigung.", ephemeral=True); return
        try:
            poll = polls.create(frage, optionen, dauer_stunden, interaction.user.id, interaction.user.display_name)
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True); return
        view = discord.ui.View(timeout=None)
        for index, option in enumerate(poll["options"]):
            view.add_item(PollVoteButton(poll["id"], index, option))
        await interaction.response.send_message(embed=_poll_card_embed(poll), view=view, allowed_mentions=discord.AllowedMentions.none())
        webserver.log_audit(interaction.user.display_name, str(interaction.user.id), "Umfrage gestartet", poll["title"])

    async def _event_autocomplete(self, interaction: discord.Interaction, current: str):
        import pulse_ultimate
        rows = pulse_ultimate.list_upcoming_rsvp_events(current, 25)
        return [app_commands.Choice(name=f"{r['title'][:70]} · {str(r['start_at'])[:10]}", value=str(r["id"])) for r in rows]

    @app_commands.command(name="terminkarte", description="Veröffentlicht eine Terminkarte mit Zu-/Absage-Buttons in diesem Kanal.")
    @app_commands.describe(termin="Termin aus dem Team-Kalender")
    @app_commands.autocomplete(termin=_event_autocomplete)
    async def terminkarte(self, interaction: discord.Interaction, termin: str):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import pulse_event_cards as cards
        import webserver
        perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, webserver.load_config())
        import pulse_policy
        if not member or not pulse_policy.can(perms, "announcement.publish"):
            await interaction.response.send_message("❌ Dafür fehlt dir die Berechtigung.", ephemeral=True); return
        event = cards.get_event(termin)
        if not event or str(event.get("kind") or "").casefold() not in __import__("pulse_ultimate").RSVP_EVENT_KINDS:
            await interaction.response.send_message("❌ Dieser Termin kann keine Zu-/Absagen sammeln.", ephemeral=True); return
        view = discord.ui.View(timeout=None)
        for response in cards.RESPONSES:
            view.add_item(EventRsvpButton(event["id"], response))
        await interaction.response.send_message(embed=_event_card_embed(event, cards.answers(event["id"])), view=view, allowed_mentions=discord.AllowedMentions.none())
        webserver.log_audit(interaction.user.display_name, str(interaction.user.id), "Terminkarte veröffentlicht", event["title"])

    @app_commands.command(name="regelwerk", description="Sucht Stellen im Regelwerk und nennt die Quelle.")
    @app_commands.describe(suche="Stichwort oder Paragraph, z. B. Safezone oder 7.3", regelwerk="Optional nur ein Regelwerk durchsuchen")
    @app_commands.choices(regelwerk=[app_commands.Choice(name="Ingame/RP", value="ingame"), app_commands.Choice(name="Discord", value="discord")])
    async def regelwerk(self, interaction: discord.Interaction, suche: str, regelwerk: app_commands.Choice[str] | None = None):
        import pulse_rules_lookup as rules
        data = rules.search(suche, regelwerk.value if regelwerk else None, limit=4)
        if not data["results"]:
            await interaction.response.send_message("Dazu habe ich keine Stelle im Regelwerk gefunden. Frag im Zweifel das Serverteam.", ephemeral=True)
            return
        lines = [f"**{discord.utils.escape_markdown(r['cite'])}**\n{discord.utils.escape_markdown(r['text'][:350])}" for r in data["results"]]
        text = "📖 **Regelwerk**\n" + "\n\n".join(lines) + "\n-# Wörtliche Stellen, keine Auslegung. Maßnahmen entscheidet das Serverteam."
        await interaction.response.send_message(text[:1990], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="pulse-sprache", description="Stellt deine persönliche Pulse-Anzeigesprache ein.")
    @app_commands.describe(sprache="Automatisch der Discord-Sprache folgen oder eine Sprache festlegen")
    @app_commands.choices(sprache=[
        app_commands.Choice(name="Automatisch (Discord)", value="auto"),
        app_commands.Choice(name="Deutsch", value="de"),
        app_commands.Choice(name="English", value="en"),
    ])
    async def pulse_language(self, interaction: discord.Interaction, sprache: app_commands.Choice[str]):
        """Set a self-only locale preference; auto follows the Discord client locale."""
        import pulse_i18n
        if not interaction.guild:
            locale = pulse_i18n.get_locale(getattr(interaction.user, "id", None), getattr(interaction, "locale", None))
            await interaction.response.send_message(pulse_i18n.translate(locale, "guild_only"), ephemeral=True)
            return
        try:
            preference = pulse_i18n.set_locale(interaction.user.id, sprache.value)
            locale = pulse_i18n.get_locale(interaction.user.id, getattr(interaction, "locale", None))
            if preference == "auto":
                message = pulse_i18n.translate(locale, "language_auto")
            else:
                message = pulse_i18n.translate(
                    locale, "language_saved", language=pulse_i18n.LANGUAGES[preference]
                )
            embed = discord.Embed(
                title=pulse_i18n.translate(locale, "language_title"),
                description=message,
                color=_pulse_color("info"),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as exc:
            print(f"Pulse language command error: {type(exc).__name__}")
            locale = pulse_i18n.get_locale(getattr(interaction.user, "id", None), getattr(interaction, "locale", None))
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    pulse_i18n.translate(locale, "language_error"), ephemeral=True
                )

    @app_commands.command(name="profil", description="Zeigt dir dein persönliches Pulse-Teamprofil.")
    async def profile(self, interaction: discord.Interaction):
        """Private, self-only profile summary; never accepts another member as a target."""
        import pulse_i18n
        locale = pulse_i18n.get_locale(getattr(interaction.user, "id", None), getattr(interaction, "locale", None))
        if not interaction.guild:
            await interaction.response.send_message(pulse_i18n.translate(locale, "guild_only"), ephemeral=True)
            return
        try:
            import webserver

            cfg = webserver.load_config()
            perms, member = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
            if not member or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
                await interaction.response.send_message(pulse_i18n.translate(locale, "no_access"), ephemeral=True)
                return

            user_id = str(interaction.user.id)
            shifts = webserver.load_shift_state()
            active_shifts = shifts.get("active_shifts", {})
            own_shift = active_shifts.get(user_id)
            history = shifts.get("history", [])
            weekly_seconds = (
                webserver.calculate_weekly_seconds(user_id, history, active_shifts)
                if "history" in shifts
                else webserver.calculate_weekly_seconds_for_member(user_id, active_shifts)
            )
            try:
                weekly_goal = max(0.0, float(cfg.get("weekly_goal_hours", 3.0) or 0))
            except (TypeError, ValueError):
                weekly_goal = 3.0
            weekly_percent = min(100, int(weekly_seconds * 100 / (weekly_goal * 3600))) if weekly_goal else 100

            open_tasks = [
                task for task in db.list_tasks(assignee_id=user_id, limit=100)
                if task.get("status") not in ("done", "archived")
            ]
            open_tickets = [
                ticket for ticket in db.list_tickets(claimed_by_id=user_id, limit=100, open_only=True)
                if ticket.get("status") != "closed"
            ]
            attempts = db.attempts(user_id=user_id, limit=100)
            passed_training_ids = {
                str(item.get("training_id"))
                for item in attempts
                if item.get("passed") and item.get("training_id")
            }

            duty_status = {
                "online": pulse_i18n.translate(locale, "duty_online"),
                "break": pulse_i18n.translate(locale, "duty_break"),
            }.get((own_shift or {}).get("status"), pulse_i18n.translate(locale, "duty_offline"))
            configured_team_roles = {
                int(role_id) for role_id in cfg.get("team_role_ids", [])
                if str(role_id).isdigit()
            }
            member_team_roles = [
                role for role in getattr(member, "roles", [])
                if int(getattr(role, "id", 0) or 0) in configured_team_roles
            ]
            highest_team_role = max(
                member_team_roles,
                key=lambda role: int(getattr(role, "position", 0) or 0),
                default=None,
            )
            role_name = getattr(highest_team_role, "name", None) or pulse_i18n.translate(locale, "role_none")
            display_name = getattr(member, "display_name", None) or getattr(interaction.user, "display_name", "Teammitglied")

            embed = discord.Embed(
                title=pulse_i18n.translate(locale, "profile_title", display_name=display_name),
                description=pulse_i18n.translate(locale, "profile_description"),
                color=_pulse_color("info"),
            )
            embed.add_field(name=pulse_i18n.translate(locale, "profile_role"), value=str(role_name), inline=True)
            embed.add_field(name=pulse_i18n.translate(locale, "profile_duty"), value=duty_status, inline=True)
            embed.add_field(
                name=pulse_i18n.translate(locale, "profile_week"),
                value=pulse_i18n.translate(
                    locale,
                    "profile_week_value",
                    duration=webserver.fmt_duration(weekly_seconds),
                    goal=weekly_goal,
                    percent=weekly_percent,
                ),
                inline=False,
            )
            embed.add_field(name=pulse_i18n.translate(locale, "profile_tasks"), value=str(len(open_tasks)), inline=True)
            embed.add_field(name=pulse_i18n.translate(locale, "profile_tickets"), value=str(len(open_tickets)), inline=True)
            embed.add_field(name=pulse_i18n.translate(locale, "profile_training"), value=str(len(passed_training_ids)), inline=True)
            embed.add_field(
                name=pulse_i18n.translate(locale, "profile_dashboard"),
                value=f"[{pulse_i18n.translate(locale, 'profile_open_dashboard')}]({panel_url('/me')})",
                inline=False,
            )
            embed.set_footer(text=pulse_i18n.translate(locale, "profile_footer"))
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as exc:
            print(f"Pulse profile command error: {type(exc).__name__}")
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    pulse_i18n.translate(locale, "profile_error"), ephemeral=True
                )

    @app_commands.command(name="memberinfo", description="Zeigt kompakte Pulse-Infos zu einem Teammitglied.")
    @app_commands.describe(member="Teammitglied")
    async def memberinfo(self, interaction: discord.Interaction, member: discord.Member):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True); return
        import webserver
        cfg=webserver.load_config(); perms, actor=webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not actor or not (perms.get("can_view_dashboard") or perms.get("is_admin")):
            await interaction.response.send_message("❌ Kein Zugriff.", ephemeral=True); return
        shifts=webserver.load_shifts(); hist=[h for h in shifts.get("history",[]) if str(h.get("mod_id"))==str(member.id)]
        sec=webserver.calculate_weekly_seconds(str(member.id),shifts.get("history",[]),shifts.get("active_shifts",{}))
        tickets=len([t for t in db.list_tickets(limit=2000) if str(t.get("claimed_by_id"))==str(member.id)])
        tasks=len([t for t in db.list_tasks(assignee_id=member.id,limit=200,include_archived=True)])
        embed=discord.Embed(title=f"👤 {member.display_name}",description=f"[Teamakte öffnen]({panel_url(f'/member/{member.id}')})",color=_pulse_color("info"))
        embed.add_field(name="Rolle",value=webserver.member_role(member,cfg.get("team_role_ids",[])),inline=True); embed.add_field(name="Wochenzeit",value=webserver.fmt_duration(sec),inline=True); embed.add_field(name="Schichten",value=str(len(hist)),inline=True)
        embed.add_field(name="Tickets bearbeitet",value=str(tickets),inline=True); embed.add_field(name="Aufgaben",value=str(tasks),inline=True); embed.add_field(name="Status",value="🟢 Im Dienst" if str(member.id) in shifts.get("active_shifts",{}) else "⚪ Offline",inline=True)
        await interaction.response.send_message(embed=embed,ephemeral=True)

    # K-08: slash-command errors are handled by pulse_command_errors.PulseCommandTree (main.py).
    # The former `on_app_command_error` listener here was never dispatched by discord.py.

    @app_commands.command(name="pulsehealth", description="Zeigt den Systemstatus von Pulse.")
    async def pulsehealth(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True)
            return
        import webserver
        cfg = webserver.load_config()
        perms, _ = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not perms.get("is_admin"):
            await interaction.response.send_message("❌ Nur Administratoren können den Systemstatus anzeigen.", ephemeral=True)
            return
        bot_ready = self.bot.is_ready()
        db_ok = True
        try:
            with db.connect() as cx:
                cx.execute("SELECT 1")
        except Exception:
            db_ok = False
        embed = discord.Embed(title="♥ Pulse Systemstatus", color=_pulse_color("success") if bot_ready and db_ok else _pulse_color("warning"))
        embed.add_field(name="Bot", value="🟢 Online" if bot_ready else "🔴 Offline", inline=True)
        embed.add_field(name="Datenbank", value="🟢 OK" if db_ok else "🔴 Fehler", inline=True)
        embed.add_field(name="Cogs", value=str(len(self.bot.extensions)), inline=True)
        version = getattr(webserver, "PULSE_VERSION", "unknown")
        embed.add_field(name="Version", value=f"Pulse {version}", inline=True)
        try:
            role_rows = webserver.warning_role_health(interaction.guild, cfg)
            ok_roles = sum(1 for row in role_rows if row.get("ok"))
            embed.add_field(name="Warnrollen", value=f"{ok_roles}/5 bereit", inline=True)
        except Exception:
            embed.add_field(name="Warnrollen", value="⚠️ Nicht prüfbar", inline=True)
        embed.add_field(name="Health-Endpunkt", value="/healthz", inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="pulse-diagnose", description="[Admin] Prüft RAM, Datenbanken, Warnrollen und wichtige Kanäle.")
    async def pulse_diagnose(self, interaction: discord.Interaction):
        if not interaction.guild:
            await interaction.response.send_message("Nur auf dem Server verfügbar.", ephemeral=True)
            return

        import webserver
        import pulse_ultimate
        cfg = webserver.load_config()
        perms, _ = webserver.compute_perms(interaction.guild, interaction.user.id, cfg)
        if not perms.get("is_admin"):
            await interaction.response.send_message(
                "❌ Nur Administratoren können die vollständige Systemdiagnose ausführen.",
                ephemeral=True,
            )
            return

        rss = pulse_ultimate.process_rss_mb()
        peak = pulse_ultimate.process_peak_rss_mb()
        db_ok = True
        ultimate_db_ok = True
        try:
            with db.connect() as cx:
                cx.execute("SELECT 1")
        except Exception:
            db_ok = False
        try:
            with pulse_ultimate.cx() as cx:
                cx.execute("SELECT 1")
        except Exception:
            ultimate_db_ok = False

        # Diagnose the persisted Büro setting rather than assuming the default ID.
        try:
            import cogs.buero_system as office_system
            office_ping_id = int(
                office_system.get_config("ping_channel_id")
                or office_system.DEFAULT_PING_CHANNEL_ID
            )
            office_waiting_id = int(
                office_system.get_config("warteraum_channel_id")
                or office_system.DEFAULT_WAITING_ROOM_ID
            )
        except Exception:
            office_ping_id = 1560211874602160218
            office_waiting_id = 1528821871057965067

        channel_checks = []
        for label, channel_id in (
            ("Büro-Pings", office_ping_id),
            ("Team-Updates", webserver.TEAM_UPDATE_CHANNEL_ID),
            ("Social-Promo", 1530972281893949521),
        ):
            channel = self.bot.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await interaction.guild.fetch_channel(channel_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    channel = None
            if not isinstance(channel, discord.TextChannel):
                channel_checks.append(f"🔴 {label}: Kanal fehlt / nicht erreichbar")
                continue
            me = interaction.guild.me
            can_send = bool(me and channel.permissions_for(me).send_messages)
            can_embed = bool(me and channel.permissions_for(me).embed_links)
            status = "🟢 erreichbar"
            if not can_send:
                status = "🔴 keine Sendeberechtigung"
            elif not can_embed:
                status = "🟡 Nachrichten möglich, Embeds nicht erlaubt"
            channel_checks.append(f"{status} · {label} · {channel.mention}")

        if getattr(webserver, "SESSION_SECRET_PROBLEM", ""):
            channel_checks.insert(0, f"🔴 Sicherheit · {webserver.SESSION_SECRET_PROBLEM}")
        try:
            from pulse_audio_check import audio_status
            audio = audio_status()
            channel_checks.append(f"{'🟢' if audio['ok'] else '🟡'} Voice-Audio · {audio['message']}")
        except Exception:
            pass
        waiting_channel = interaction.guild.get_channel(office_waiting_id)
        if waiting_channel is None:
            try:
                waiting_channel = await interaction.guild.fetch_channel(office_waiting_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                waiting_channel = None
        if isinstance(waiting_channel, discord.VoiceChannel):
            channel_checks.append(f"🟢 erreichbar · Büro-Warteraum · {waiting_channel.mention}")
        else:
            channel_checks.append("🔴 Büro-Warteraum: Sprachkanal fehlt / nicht erreichbar")

        try:
            role_rows = webserver.warning_role_health(interaction.guild, cfg)
            role_ok = sum(1 for row in role_rows if row.get("ok"))
            role_text = f"{role_ok}/5 Warnrollen bereit"
        except Exception:
            role_ok = 0
            role_text = "⚠️ nicht prüfbar"

        ai_mod = self.bot.get_cog("AIModeration")
        queue = getattr(ai_mod, "queue", None)
        ai_queue_text = (
            f"{queue.qsize()}/{getattr(ai_mod, 'max_queue_size', 0)}"
            if queue is not None else "KI-Moderation nicht geladen"
        )
        cogs_text = f"{len(self.bot.cogs)} Cogs / {len(self.bot.extensions)} Erweiterungen"
        ram_level = pulse_ultimate.memory_guard_level(rss)
        ram_labels = {0: "🟢 Normal", 1: "🟡 Warnung", 2: "🟠 Kritisch", 3: "🔴 Notfallreserve"}
        ram_text = "Nicht verfügbar" if rss is None else (
            f"{ram_labels[ram_level]} · {rss:.1f} MB / {pulse_ultimate.RAM_LIMIT_MB:.0f} MB "
            f"(Spitze: {peak:.1f} MB)" if peak is not None else
            f"{ram_labels[ram_level]} · {rss:.1f} MB / {pulse_ultimate.RAM_LIMIT_MB:.0f} MB"
        )
        trend = pulse_ultimate.ram_trend_snapshot()
        if trend.get("growth_mb") is None:
            trend_text = f"Messwerte werden gesammelt ({trend.get('samples', 0)} Samples)"
        else:
            trend_text = (
                f"{float(trend['growth_mb']):+.1f} MB in "
                f"{float(trend.get('window_minutes') or 0):.0f} Min. · "
                f"{float(trend.get('growth_mb_per_hour') or 0):+.1f} MB/Stunde"
            )
        bot_member = interaction.guild.me
        if bot_member:
            bot_permissions_ready = all((
                bot_member.guild_permissions.manage_roles,
                bot_member.guild_permissions.kick_members,
                bot_member.guild_permissions.move_members,
            ))
            bot_permissions_text = "\n".join((
                ("🟢" if bot_member.guild_permissions.manage_roles else "🔴") + " Rollen verwalten",
                ("🟢" if bot_member.guild_permissions.kick_members else "🔴") + " Mitglieder kicken",
                ("🟢" if bot_member.guild_permissions.move_members else "🔴") + " Mitglieder verschieben",
            ))
        else:
            bot_permissions_ready = False
            bot_permissions_text = "🔴 Bot-Mitglied nicht verfügbar"

        critical = (not self.bot.is_ready()) or (not db_ok) or (not ultimate_db_ok) or ram_level >= 2
        warnings = ram_level == 1 or role_ok < 5 or not bot_permissions_ready or any(
            row.startswith(("🔴", "🟡")) for row in channel_checks
        )
        color = _pulse_color("danger") if critical else (
            _pulse_color("warning") if warnings else _pulse_color("success")
        )
        embed = discord.Embed(
            title="🩺 Pulse – Systemdiagnose",
            description="Prüfung der wichtigsten Laufzeitkomponenten. Die Diagnose nimmt keine Teamänderungen vor.",
            color=color,
            timestamp=datetime.now(timezone.utc),
        )
        embed.add_field(name="RAM-Schutz", value=ram_text, inline=False)
        embed.add_field(name="RAM-Langzeittrend", value=trend_text, inline=False)
        embed.add_field(name="Bot-Berechtigungen", value=bot_permissions_text, inline=False)
        embed.add_field(name="Discord", value="🟢 verbunden" if self.bot.is_ready() else "🔴 nicht bereit", inline=True)
        embed.add_field(name="Pulse-Datenbank", value="🟢 OK" if db_ok else "🔴 Fehler", inline=True)
        embed.add_field(name="TeamOS-Datenbank", value="🟢 OK" if ultimate_db_ok else "🔴 Fehler", inline=True)
        embed.add_field(name="Warnrollen", value=role_text, inline=True)
        embed.add_field(name="KI-Moderationswarteschlange", value=ai_queue_text, inline=True)
        embed.add_field(name="Geladene Module", value=cogs_text, inline=True)
        embed.add_field(name="Wichtige Kanalprüfungen", value="\n".join(channel_checks), inline=False)
        embed.set_footer(text=(f"RAM-Schwellen: {pulse_ultimate.RAM_WARN_MB:.0f} MB Warnung · "
                          f"{pulse_ultimate.RAM_CRITICAL_MB:.0f} MB kritisch · "
                          f"{pulse_ultimate.RAM_EMERGENCY_MB:.0f} MB Notfallreserve"))
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(PulsePro(bot))


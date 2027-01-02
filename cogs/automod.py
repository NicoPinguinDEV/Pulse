"""Configurable, local-first AutoMod with warnings and escalating repeat-offence timeouts.

Configuration lives in config.json → "pulse_automod" and is managed at /admin/security. Everything is
normalised by pulse_moderation.normalize_automod, so the dashboard and the bot use identical values.

* mode "observe": nothing is deleted or punished – matches are only logged and reported (safe rollout).
* mode "test": live messages are evaluated in an isolated detector state and recorded as simulations; no message is deleted, no DM is sent and no timeout is applied.
* mode "enforce": the message is deleted; the n-th violation inside the strike window escalates
  (warning → timeout, doubling up to a maximum, see pulse_moderation.automod_step).
* rule "profanity" (Schimpfwortfilter, opt-in): the message is deleted and the violation is counted in the
  persistent table profanity_strikes (pulse_profanity_strikes.py, per server and user, inside the strike window).
  1st/2nd violation: warning DM; from the 3rd on: warning DM + timeout of 60 seconds.
  Other rules never touch this counter. Edited messages are re-checked; the (guild, message) pair is counted once.
* Message contents are never stored: the flood detector keeps only a hash per recent message,
  and the case log only rule, channel, action and strike number.
"""
from __future__ import annotations

import sqlite3
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord
from pulse_discord_icons import PulseEmbed
from discord import app_commands
from discord.ext import commands

import pulse_logcfg
from pulse_discord_style import send_styled
from pulse_moderation import AUTOMOD_RULE_LABELS, automod_rule_is_exempt, automod_step, match_rules, normalize_automod
from pulse_profanity import category_label

RULE_LABELS = AUTOMOD_RULE_LABELS
STRIKE_WINDOW_SECONDS = 60 * 60  # default; the configured window (strike_window_minutes) wins
TIMEOUT_MINUTES = 10
MAX_TRACKED_USERS = 5000


def _ids(values) -> set[int]:
    if not isinstance(values, (list, tuple, set, frozenset)):
        return set()
    return {int(value) for value in values if str(value).isdigit() and int(value) > 0}


class PulseAutoMod(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # (guild, user, mode) -> recent (monotonic time, content hash); test traffic cannot prime enforce counters.
        self._messages: dict[tuple[int, int, str], deque[tuple[float, int]]] = defaultdict(lambda: deque(maxlen=20))
        self._strikes: dict[tuple[int, int], deque[float]] = defaultdict(lambda: deque(maxlen=10))
        self._message_events = 0

    def _prune_state(self, strike_window: float = STRIKE_WINDOW_SECONDS) -> None:
        self._message_events += 1
        if self._message_events % 200:
            return
        now = time.monotonic()
        for key, events in list(self._messages.items()):
            while events and now - events[0][0] > 60:
                events.popleft()
            if not events:
                self._messages.pop(key, None)
        for key, strikes in list(self._strikes.items()):
            while strikes and now - strikes[0] > strike_window:
                strikes.popleft()
            if not strikes:
                self._strikes.pop(key, None)
        while len(self._messages) > MAX_TRACKED_USERS:
            self._messages.pop(next(iter(self._messages)))
        while len(self._strikes) > MAX_TRACKED_USERS:
            self._strikes.pop(next(iter(self._strikes)))

    def _config(self) -> dict:
        import webserver
        config = webserver.load_config().get("pulse_automod", {})
        return config if isinstance(config, dict) else {}

    def _hits(self, message: discord.Message, config: dict, *, edited: bool = False) -> list[tuple[str, str]]:
        if not config.get("enabled") or not config.get("rules"):
            return []
        key = (message.guild.id, message.author.id, str(config.get("mode") or "enforce"))
        now = time.monotonic()
        recent = self._messages.get(key, ()) if edited else self._messages[key]
        cutoff = now - config["flood_seconds"]
        content = (message.clean_content or "").strip()
        digest = hash(content.casefold())
        if not edited:
            while recent and recent[0][0] < cutoff:
                recent.popleft()
            recent.append((now, digest))
        duplicate_count = sum(1 for stamp, value in recent if stamp >= cutoff and value == digest) if content else 0
        return match_rules(
            content,
            rules=config["rules"],
            mention_count=len(message.mentions) + len(message.role_mentions) + int(message.mention_everyone),
            mention_limit=config["mention_limit"],
            duplicate_count=duplicate_count,
            message_count=sum(1 for stamp, _ in recent if stamp >= cutoff),
            blocked_terms=config["blocked_terms"],
            blocked_domains=config["blocked_domains"],
            allowed_domains=config["allowed_domains"],
            caps_percent=config["caps_percent"],
            caps_min_letters=config["caps_min_letters"],
            duplicate_limit=config["duplicate_limit"],
            flood_messages=config["flood_messages"],
            profanity=config["profanity"],
            profanity_text=getattr(message, "content", None),
        )

    def _rule(self, message: discord.Message, config: dict) -> str | None:
        hits = self._hits(message, normalize_automod(config))
        return hits[0][0] if hits else None

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        await self._moderate(message)

    async def _moderate(self, message: discord.Message, *, edited: bool = False):
        guild = message.guild
        if guild is None or message.author.bot or message.webhook_id or not isinstance(message.author, discord.Member):
            return
        import pulse_guild_guard  # DISC-8: AutoMod acts only in allowed guilds (its config is the home server's)
        if not pulse_guild_guard.is_allowed_guild(guild.id):
            return
        if guild.owner_id == message.author.id or message.author.guild_permissions.manage_messages:
            return

        config = normalize_automod(self._config())
        self._prune_state(config["strike_window_minutes"] * 60)
        if not config["enabled"]:
            return
        if set(config["exempt_role_ids"]) & {role.id for role in message.author.roles}:
            return
        if message.channel.id in set(config["exempt_channel_ids"]):
            return
        parent_id = getattr(getattr(message.channel, "category", None), "id", None)
        if parent_id and parent_id in set(config["exempt_channel_ids"]):
            return  # a category ID in the channel list exempts all its channels

        hits = self._hits(message, config, edited=edited)
        if not hits:
            return
        channel_ids = {
            getattr(message.channel, "id", None),
            getattr(message.channel, "parent_id", None),
            getattr(getattr(message.channel, "category", None), "id", None),
            getattr(getattr(getattr(message.channel, "parent", None), "category", None), "id", None),
        }
        role_ids = {getattr(role, "id", None) for role in (message.author.roles or [])}
        hits = [
            (rule, reason) for rule, reason in hits
            if not automod_rule_is_exempt(
                rule,
                role_ids=role_ids,
                channel_ids=channel_ids,
                rule_exemptions=config["rule_exemptions"],
            )
        ]
        if not hits:
            return
        rule, reason = hits[0]
        label = RULE_LABELS[rule]
        test_mode = config["mode"] == "test"
        observe = config["mode"] == "observe"
        dry_run = observe or test_mode
        extra: dict = {}

        if dry_run:
            action = ("TEST: Regel würde auslösen (keine Maßnahme)" if test_mode
                      else "Nur beobachtet (keine Maßnahme)")
            strike_count = 0
        elif rule == "profanity":
            outcome = await self._enforce_profanity(message, config)
            if outcome is None:
                return  # this message was already counted (parallel or repeated event)
            action, strike_count, extra = outcome
        else:
            try:
                await message.delete()
            except discord.NotFound:
                pass  # already removed by someone else – still counts as a violation
            except discord.Forbidden:
                print(f"⚠️ AutoMod konnte eine Nachricht nicht löschen: fehlende Berechtigung in Kanal {message.channel.id}.")
                return
            except discord.HTTPException as exc:
                print(f"⚠️ AutoMod konnte eine Nachricht nicht löschen: HTTP {exc.status}.")
                return

            user_key = (guild.id, message.author.id)
            now = time.monotonic()
            strikes = self._strikes[user_key]
            while strikes and now - strikes[0] > config["strike_window_minutes"] * 60:
                strikes.popleft()
            strikes.append(now)
            strike_count = len(strikes)
            step = automod_step(strike_count, config)

            if step["action"] == "timeout":
                minutes = step["minutes"]
                action = f"Timeout {minutes} Min. vorbereitet"
                try:
                    await message.author.timeout(
                        timedelta(minutes=minutes),
                        reason=f"Pulse AutoMod: wiederholter Verstoß ({label}, Fall {strike_count})",
                    )
                    action = f"Timeout {minutes} Min."
                except discord.Forbidden:
                    action = "Timeout fehlgeschlagen (Berechtigung/Rollenhierarchie)"
                    print(f"⚠️ AutoMod konnte {message.author.id} nicht timeouten: Berechtigung oder Rollenposition.")
                except discord.HTTPException as exc:
                    action = "Timeout fehlgeschlagen"
                    print(f"⚠️ AutoMod-Timeout für {message.author.id} fehlgeschlagen: HTTP {exc.status}.")
            else:
                action = "Nachricht entfernt"
                if config["warn_dm"]:
                    action = "Warnung gesendet"
                    try:
                        await message.author.send(
                            f"Deine Nachricht auf **{guild.name}** wurde wegen **{label}** entfernt. "
                            "Bitte beachte die Serverregeln; ein erneuter Verstoß kann zu einem Timeout führen."
                        )
                    except discord.Forbidden:
                        action = "Nachricht entfernt (DM geschlossen)"
                        print(f"ℹ️ AutoMod konnte {message.author.id} nicht per DM warnen (DMs geschlossen).")
                    except discord.HTTPException as exc:
                        print(f"⚠️ AutoMod-Warnung für {message.author.id} fehlgeschlagen: HTTP {exc.status}.")

        bot_user = getattr(self.bot, "user", None)
        try:
            import pulse_db
            event_id = pulse_db.record_event(
                "AutoMod-Testtreffer" if test_mode else "AutoMod-Maßnahme",
                "user",
                message.author.id,
                str(getattr(bot_user, "id", 0) or 0),
                str(bot_user or "Pulse AutoMod"),
                {
                    "guild_id": guild.id,
                    "rule": rule,
                    "reason": reason[:160],
                    "channel_id": message.channel.id,
                    "message_id": getattr(message, "id", None),
                    "action": action,
                    "strike": strike_count,
                    "mode": config["mode"],
                    "simulation": test_mode,
                    **extra,
                },
            )
            if extra.get("strike_id"):
                import pulse_profanity_strikes
                pulse_profanity_strikes.finalize(
                    extra["strike_id"], action=action, timeout_minutes=extra.get("timeout_minutes", 0),
                    outcome=extra.get("outcome", "ok"), event_id=event_id,
                )
        except (sqlite3.Error, OSError) as exc:
            event_id = None
            print(f"⚠️ AutoMod-Maßnahme für {message.author.id} konnte nicht dauerhaft protokolliert werden: {type(exc).__name__}.")

        log_channel = guild.get_channel(pulse_logcfg.MUTE_LOG_CHANNEL_ID) if rule == "profanity" and not dry_run else None
        if log_channel is not None:
            embed = PulseEmbed(title="Pulse AutoMod · Schimpfwortfilter", timestamp=discord.utils.utcnow())
            embed.add_field(name="Betroffen", value=f"<@{message.author.id}> · `{message.author.id}`")
            if bot_user is not None:
                embed.add_field(name="Durch", value=f"<@{bot_user.id}> · `{bot_user.id}`")
            embed.add_field(name="Quelle", value=f"<#{message.channel.id}> · `{message.channel.id}`")
            embed.add_field(name="Nachrichten-ID", value=f"`{message.id}`")
            embed.add_field(name="Wortliste", value=category_label(extra["category"]))
            embed.add_field(name="Verstoß im Zeitfenster", value=f"{strike_count} · {config['strike_window_minutes']} Min.")
            embed.add_field(name="Nachricht", value=extra["deletion"])
            dm_status = {"sent": "Gesendet", "closed": "Geschlossen", "error": "Fehlgeschlagen"}
            embed.add_field(name="Verwarnung per DM", value=dm_status.get(extra.get("dm"), "Nicht versucht"))
            embed.add_field(name="Maßnahme", value=action, inline=False)
            if event_id:
                embed.add_field(name="Pulse-Ereignis-ID", value=f"`{event_id}`")
            try:
                await send_styled(log_channel, embed=embed, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as exc:
                print(f"⚠️ AutoMod-Protokoll in Kanal {log_channel.id} fehlgeschlagen: HTTP {exc.status}.")

        alert_id = config["alert_channel_id"]
        alert_channel = guild.get_channel(alert_id) if alert_id else None
        if alert_channel is not None and (log_channel is None or alert_channel.id != log_channel.id):
            prefix = ("🧪 AutoMod (Testmodus)" if test_mode else
                      "👁️ AutoMod (Beobachtung)" if observe else "🛡️ AutoMod")
            try:
                await alert_channel.send(
                    f"{prefix}: {label} · <@{message.author.id}> (`{message.author.id}`) · "
                    f"<#{message.channel.id}> · {action}"
                    + (f" · Fall {strike_count}" if strike_count else "")
                    + (f" · Ereignis-ID `{event_id}`" if event_id else ""),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.Forbidden:
                print(f"⚠️ AutoMod konnte den Protokolleintrag in Kanal {alert_id} nicht senden.")
            except discord.HTTPException as exc:
                print(f"⚠️ AutoMod-Protokollierung fehlgeschlagen: HTTP {exc.status}.")

    @staticmethod
    def _timeout_blocker(guild, member) -> str | None:
        """Why Pulse cannot time this member out, checked before calling Discord (None = try it)."""
        if getattr(getattr(member, "guild_permissions", None), "administrator", False):
            return "Administrator"
        me = getattr(guild, "me", None)
        if me is None:
            return None
        if not getattr(getattr(me, "guild_permissions", None), "moderate_members", True):
            return "fehlende Berechtigung"
        try:
            top, other = getattr(me, "top_role", None), getattr(member, "top_role", None)
            if top is not None and other is not None and top <= other:
                return "Rollenhierarchie"
        except TypeError:
            pass
        return None

    async def _enforce_profanity(self, message: discord.Message, config: dict):
        """Delete, count persistently, warn and time out for 60 seconds from the third violation.

        Returns (action text, strike number, log extras) or None when the message was already counted.
        A failed delete is logged but never counted; a closed DM or failed timeout never undoes the count.
        """
        import pulse_profanity as pp
        import pulse_profanity_strikes as strikes
        guild, member = message.guild, message.author
        category = pp.detect_category(getattr(message, "content", message.clean_content) or "", config["profanity"]) or "custom"
        extra: dict = {"category": category, "outcome": "ok", "timeout_minutes": 0, "deletion": "Löschen fehlgeschlagen"}

        me = getattr(guild, "me", None)
        try:
            perms = message.channel.permissions_for(me) if me is not None else None
        except Exception:
            perms = None
        if perms is not None and not getattr(perms, "manage_messages", True):
            extra["outcome"] = "error"
            print(f"⚠️ AutoMod konnte eine Nachricht nicht löschen: fehlende Berechtigung in Kanal {message.channel.id}.")
            return "Löschen nicht möglich (fehlende Berechtigung)", 0, extra
        try:
            await message.delete()
            extra["deletion"] = "Gelöscht"
        except discord.NotFound:
            extra["deletion"] = "Bereits entfernt"
        except discord.Forbidden:
            extra["outcome"] = "error"
            print(f"⚠️ AutoMod konnte eine Nachricht nicht löschen: fehlende Berechtigung in Kanal {message.channel.id}.")
            return "Löschen fehlgeschlagen (Berechtigung)", 0, extra
        except discord.HTTPException as exc:
            extra["outcome"] = "error"
            print(f"⚠️ AutoMod konnte eine Nachricht nicht löschen: HTTP {exc.status}.")
            return f"Löschen fehlgeschlagen (HTTP {exc.status})", 0, extra

        try:
            registered = strikes.register_violation(
                guild.id, member.id, getattr(member, "display_name", "") or str(member.id),
                getattr(message, "id", None), message.channel.id, category, config["strike_window_minutes"],
            )
        except (sqlite3.Error, OSError) as exc:
            print(f"⚠️ Schimpfwort-Verstoß von {member.id} konnte nicht dauerhaft gezählt werden: {type(exc).__name__}.")
            registered = {"id": 0, "strike_number": 1}  # fail safe: warn only, never time out without a stored count
        if registered is None:
            return None
        number = registered["strike_number"]
        extra["strike_id"] = registered["id"]
        step = pp.profanity_step(number)

        timed_out = False
        if step["action"] == "timeout":
            seconds = step["seconds"]
            duration = timedelta(seconds=seconds)
            current_end = getattr(member, "timed_out_until", None)
            if current_end is not None and current_end >= discord.utils.utcnow() + duration:
                action = f"{number}. Verwarnung, längerer Timeout besteht bis {discord.utils.format_dt(current_end, 'F')}"
            else:
                blocker = self._timeout_blocker(guild, member)
                if blocker is None:
                    try:
                        await member.timeout(
                            duration,
                            reason=(f"Pulse AutoMod: Schimpfwortfilter (Verstoß {number}, "
                                    f"Nachricht {message.id}, Kanal {message.channel.id})"),
                        )
                        timed_out = True
                        extra["timeout_minutes"] = seconds // 60
                        extra["timeout_seconds"] = seconds
                        action = f"{number}. Verwarnung + Timeout {seconds} Sek."
                    except discord.Forbidden:
                        blocker = "Berechtigung/Rollenhierarchie"
                    except discord.HTTPException as exc:
                        blocker = f"HTTP {exc.status}"
                if blocker is not None:
                    extra["outcome"] = "error"
                    action = f"{number}. Verwarnung, Timeout fehlgeschlagen ({blocker})"
                    print(f"⚠️ AutoMod konnte {member.id} nicht timeouten: {blocker}.")
        else:
            action = f"{number}. Verwarnung"

        title, text = pp.dm_text(number, getattr(guild, "name", ""), timeout_applied=timed_out)
        try:
            await send_styled(
                member,
                embed=PulseEmbed(title=title, description=text),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            extra["dm"] = "sent"
        except discord.Forbidden:
            action += " (DM geschlossen)"
            extra["dm"] = "closed"
            if extra["outcome"] == "ok":
                extra["outcome"] = "partial"
        except discord.HTTPException as exc:
            action += " (DM fehlgeschlagen)"
            extra["dm"] = "error"
            if extra["outcome"] == "ok":
                extra["outcome"] = "partial"
            print(f"⚠️ AutoMod-Warnung für {member.id} fehlgeschlagen: HTTP {exc.status}.")
        extra["username"] = str(getattr(member, "display_name", "") or "")[:100]
        return action, number, extra

    async def _feedback_access(self, interaction: discord.Interaction) -> bool:
        """Require both the Pulse moderation right and Discord's message-management permission."""
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("❌ Nur auf einem Discord-Server verfügbar.", ephemeral=True)
            return False
        try:
            import webserver
            perms, _member = webserver.compute_perms(
                interaction.guild, interaction.user.id, webserver.load_config()
            )
        except Exception:
            perms = {}
        discord_perms = interaction.user.guild_permissions
        allowed = bool(
            (perms.get("is_admin") or perms.get("can_moderate_kicks"))
            and (discord_perms.manage_messages or discord_perms.administrator)
        )
        if not allowed:
            await interaction.response.send_message(
                "❌ Für AutoMod-Feedback brauchst du das Pulse-Moderationsrecht und das Discord-Recht „Nachrichten verwalten“.",
                ephemeral=True,
            )
            return False
        return True

    @app_commands.command(
        name="automod-fehlalarm",
        description="Einen echten AutoMod-Treffer mit Begründung als Fehlalarm markieren.",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(
        fall_id="Ereignis-ID aus der AutoMod-Meldung",
        begruendung="Warum war das hier kein Regelverstoß? (8–500 Zeichen)",
    )
    async def automod_false_positive(
        self, interaction: discord.Interaction, fall_id: str, begruendung: str
    ):
        if not await self._feedback_access(interaction):
            return
        import pulse_automod_feedback
        try:
            row = pulse_automod_feedback.record_false_positive(
                fall_id,
                interaction.guild.id,
                interaction.user.id,
                interaction.user.display_name,
                begruendung,
            )
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        except sqlite3.Error as exc:
            print(f"AutoMod-Feedback konnte nicht gespeichert werden: {type(exc).__name__}")
            await interaction.response.send_message(
                "❌ Das Feedback konnte wegen eines Datenbankfehlers nicht gespeichert werden.",
                ephemeral=True,
            )
            return
        embed = PulseEmbed(
            title="🟨 AutoMod-Fehlalarm dokumentiert",
            description=(
                f"Fall-ID: `{row['event_id']}`\n"
                f"Regel: **{RULE_LABELS.get(row['rule'], row['rule'])}**\n"
                f"Begründung: {row['reason']}\n\n"
                "Der Treffer bleibt in der Fallhistorie. Es wird keine Sanktion zurückgenommen oder automatisch eine Regel geändert."
            ),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="automod-feedback",
        description="Die letzten dokumentierten AutoMod-Fehlalarme ansehen.",
    )
    @app_commands.default_permissions(manage_messages=True)
    async def automod_feedback_list(self, interaction: discord.Interaction):
        if not await self._feedback_access(interaction):
            return
        import pulse_automod_feedback
        rows = pulse_automod_feedback.list_false_positives(interaction.guild.id, limit=15)
        lines = [
            f"`{row['event_id']}` · **{RULE_LABELS.get(row['rule'], row['rule'])}** · "
            f"{row['reviewer_name']} · {row['reason'][:180]}"
            for row in rows
        ]
        embed = PulseEmbed(
            title="📋 AutoMod-Fehlalarmprüfungen",
            description="\n".join(lines) if lines else "Noch keine Fehlalarme dokumentiert.",
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.content != after.content:
            await self._moderate(after, edited=True)

    @commands.Cog.listener()
    async def on_raw_message_edit(self, event: discord.RawMessageUpdateEvent):
        # Cached edits are handled above. Discord can also report an edit to an older message.
        if event.cached_message is not None or event.guild_id is None or "content" not in event.data:
            return
        import pulse_guild_guard
        if not pulse_guild_guard.is_allowed_guild(event.guild_id) or not normalize_automod(self._config())["enabled"]:
            return
        guild = self.bot.get_guild(event.guild_id)
        if guild is None:
            return
        try:
            channel = guild.get_channel_or_thread(event.channel_id) or await guild.fetch_channel(event.channel_id)
            message = await channel.fetch_message(event.message_id)
        except (discord.HTTPException, discord.InvalidData):
            return
        await self._moderate(message, edited=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(PulseAutoMod(bot))

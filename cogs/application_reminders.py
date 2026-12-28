"""Applicant role lifecycle and recurring interview reminders."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from unicodedata import normalize

import discord
from discord.ext import commands, tasks

import pulse_db
import pulse_ids as _pulse_ids
import pulse_testmode
from pulse_jobs import tracked


GUILD_ID = _pulse_ids.GUILD_ID
APPLICATION_ROLE_ID = _pulse_ids.APPLICATION_ROLE_ID
APPLICATION_REMINDER_CHANNEL_ID = _pulse_ids.APPLICATION_REMINDER_CHANNEL_ID
REMINDER_INTERVAL_MINUTES = 30
REMINDER_INTERVAL_SECONDS = REMINDER_INTERVAL_MINUTES * 60
REMINDER_MESSAGE_SETTING_KEY = "application_reminder_message_id"
ROLE_GRANTS_SETTING_KEY = "application_role_grants"
ROLE_GRACE_PERIOD = timedelta(days=3)
ROLE_CHECK_MINUTES = 5
logger = logging.getLogger(__name__)
REMINDER_TEXT = (
    "⏰ **Erinnerung an alle Bewerber:** Bitte vereinbart zeitnah euren Termin "
    "für das verpflichtende Bewerbungsgespräch mit der BOCHUM-RP-Leitung. "
    "Die Erinnerung wird alle 30 Minuten gesendet, solange eure Bewerberrolle "
    "noch gesetzt ist."
)


def _application_ticket_sources() -> tuple[set[str], set[str]]:
    from cogs.tickets import ticket_category_definitions, ticket_config

    categories = {"application", "bewerbung", "bewerbungsticket", "Bewerbung"}
    for key, definition in ticket_category_definitions().items():
        labels = (key, definition.get("name"), definition.get("prefix"), definition.get("channel_label"))
        if any("bewerbung" in normalize("NFKC", str(label)).casefold() for label in labels):
            categories.add(key)

    # A dedicated one-option panel in the application channel can also use a generic category.
    panels = {
        str(panel["id"]) for panel in ticket_config().get("ticket_panels", []) or []
        if isinstance(panel, dict) and panel.get("id")
        and str(panel.get("channel_id")) == str(APPLICATION_REMINDER_CHANNEL_ID)
        and len(panel.get("category_keys") or []) == 1
    }
    return categories, panels


async def _delete_previous_applicant_reminder(
    channel,
    *,
    bot_user_id: int,
    reminder_content: str,
) -> None:
    """Delete the last reminder, recovering from a missing/stale stored message ID."""
    stored_message_id = pulse_db.get_setting(REMINDER_MESSAGE_SETTING_KEY)
    try:
        stored_message_id = int(stored_message_id) if stored_message_id is not None else None
    except (TypeError, ValueError):
        stored_message_id = None

    if stored_message_id:
        try:
            previous = await channel.fetch_message(stored_message_id)
        except discord.NotFound:
            previous = None

        if (
            previous is not None
            and previous.author.id == bot_user_id
            and previous.content == reminder_content
        ):
            try:
                await previous.delete()
            except discord.NotFound:
                pass
            return

    # First run, stale ID, or manually removed/changed message: recover older
    # reminders left by previous versions without touching unrelated messages.
    async for candidate in channel.history(limit=100):
        if (
            candidate.author.id != bot_user_id
            or candidate.content != reminder_content
        ):
            continue
        try:
            await candidate.delete()
        except discord.NotFound:
            pass


async def send_applicant_reminder(bot: commands.Bot) -> None:
    """Ping only the applicant role in its reminder channel and replace the old post.

    The applicant role is the source of truth: once it is removed after the
    interview workflow, the member is no longer included in subsequent mentions.
    """
    guild = bot.get_guild(GUILD_ID)
    if guild is None:
        raise RuntimeError(f"BOCHUM-RP-Server {GUILD_ID} ist nicht im Cache.")

    role = guild.get_role(APPLICATION_ROLE_ID)
    if role is None:
        raise RuntimeError(f"Bewerberrolle {APPLICATION_ROLE_ID} wurde nicht gefunden.")

    channel = guild.get_channel(APPLICATION_REMINDER_CHANNEL_ID)
    if channel is None:
        channel = await bot.fetch_channel(APPLICATION_REMINDER_CHANNEL_ID)

    channel_guild_id = getattr(getattr(channel, "guild", None), "id", None)
    if channel_guild_id != guild.id:
        raise RuntimeError(
            f"Erinnerungskanal {APPLICATION_REMINDER_CHANNEL_ID} gehört nicht zum BOCHUM-RP-Server."
        )

    send = getattr(channel, "send", None)
    if not callable(send):
        raise RuntimeError(
            f"Erinnerungskanal {APPLICATION_REMINDER_CHANNEL_ID} kann keine Nachrichten empfangen."
        )

    bot_user_id = getattr(getattr(bot, "user", None), "id", None)
    if bot_user_id is None:
        raise RuntimeError("Pulse-Bot-Identität ist für die Erinnerungsbereinigung nicht verfügbar.")

    reminder_content = f"{role.mention}\n{REMINDER_TEXT}"
    await _delete_previous_applicant_reminder(
        channel,
        bot_user_id=bot_user_id,
        reminder_content=reminder_content,
    )

    message = await send(
        content=reminder_content,
        allowed_mentions=discord.AllowedMentions(
            roles=[role],
            users=False,
            everyone=False,
        ),
    )
    message_id = getattr(message, "id", None)
    if message_id is not None:
        pulse_db.set_setting(REMINDER_MESSAGE_SETTING_KEY, int(message_id))


class ApplicationReminderCog(commands.Cog):
    """Sends ticket instructions and expires unanswered grants of the applicant role."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._sending_notice: set[str] = set()
        self.applicant_reminder.start()
        self.applicant_role_check.start()

    @staticmethod
    def _grants() -> dict:
        return pulse_db.get_setting(ROLE_GRANTS_SETTING_KEY, {})

    def _save_grant(self, user_id: str, grant: dict | None) -> None:
        grants = self._grants()
        if grant is None:
            if grants.pop(user_id, None) is None:
                return
        else:
            grants[user_id] = grant
        pulse_db.set_setting(ROLE_GRANTS_SETTING_KEY, grants)

    async def _record_role_grant(self, member: discord.Member) -> None:
        user_id = str(member.id)
        grant = self._grants().get(user_id)
        if grant is None:
            grant = {"granted_at": datetime.now(timezone.utc).isoformat()}
            self._save_grant(user_id, grant)
        await self._send_ticket_notice(member, grant)

    async def _send_ticket_notice(self, member: discord.Member, grant: dict) -> None:
        user_id = str(member.id)
        if grant.get("notified") or user_id in self._sending_notice:
            return
        self._sending_notice.add(user_id)
        try:
            panel = f"https://discord.com/channels/{GUILD_ID}/{APPLICATION_REMINDER_CHANNEL_ID}"
            await member.send(
                f"Hallo! Du hast die Bewerberrolle erhalten. Bitte öffne innerhalb von **3 Tagen** "
                f"ein [Bewerbungsticket]({panel}), damit das Team dein Bewerbungsgespräch mit dir vereinbaren kann. "
                "Ohne Bewerbungsticket wird deine Bewerberrolle nach Ablauf der Frist entfernt. "
                "Falls du bereits ein Bewerbungsticket hast, melde dich dort.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden:
            logger.info("Bewerber-DM für %s von Discord verweigert", user_id)
        except discord.HTTPException as exc:
            logger.warning("Bewerber-DM für %s fehlgeschlagen (Discord-Status %s)", user_id, exc.status)
            return  # retry on the next check
        finally:
            self._sending_notice.discard(user_id)
        current = self._grants().get(user_id)
        if current and current["granted_at"] == grant["granted_at"]:
            self._save_grant(user_id, {**current, "notified": True})

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if after.guild.id != GUILD_ID or after.bot or not pulse_testmode.guild_allowed(after.guild.id):
            return
        had_role = before.get_role(APPLICATION_ROLE_ID) is not None
        has_role = after.get_role(APPLICATION_ROLE_ID) is not None
        if had_role == has_role:
            return
        if has_role:
            await self._record_role_grant(after)
        else:
            self._save_grant(str(after.id), None)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if (member.guild.id == GUILD_ID and not member.bot and pulse_testmode.guild_allowed(member.guild.id)
                and member.get_role(APPLICATION_ROLE_ID) is not None):
            await self._record_role_grant(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.guild.id == GUILD_ID and pulse_testmode.guild_allowed(member.guild.id):
            self._save_grant(str(member.id), None)

    @staticmethod
    def _has_application_ticket(member: discord.Member, grant: dict, sources: tuple[set[str], set[str]]) -> bool:
        categories, panels = sources
        since = datetime.fromisoformat(grant["granted_at"]).isoformat(timespec="seconds")
        return pulse_db.user_has_ticket_since(
            member.guild.id, member.id, since, category_keys=categories, panel_ids=panels,
        )

    async def _expire_unanswered_grant(self, member: discord.Member, role: discord.Role, grant: dict) -> None:
        guild = member.guild
        user_id = str(member.id)
        sources = _application_ticket_sources()
        if self._has_application_ticket(member, grant, sources):
            self._save_grant(user_id, {**grant, "responded": True})
            return
        try:
            fresh_member = await guild.fetch_member(member.id)
            if self._grants().get(user_id) != grant:
                return
            if fresh_member.get_role(role.id) is None:
                self._save_grant(user_id, None)
                return
            # A ticket can be opened while the Discord lookup is in flight.
            if self._has_application_ticket(member, grant, _application_ticket_sources()):
                self._save_grant(user_id, {**grant, "responded": True})
                return
            await fresh_member.remove_roles(role, reason="Bewerberrolle abgelaufen: 3 Tage ohne Bewerbungsticket")
        except discord.NotFound:
            if self._grants().get(user_id) == grant:
                self._save_grant(user_id, None)
        except discord.HTTPException as exc:
            logger.warning("Bewerberrolle für %s konnte nicht entfernt werden (Discord-Status %s)", user_id, exc.status)

    @tasks.loop(minutes=ROLE_CHECK_MINUTES)
    @tracked("Bewerberrolle und Ticketfrist", ROLE_CHECK_MINUTES * 60)
    async def applicant_role_check(self) -> None:
        guild = self.bot.get_guild(GUILD_ID)
        if guild is None or guild.unavailable or not pulse_testmode.guild_allowed(guild.id):
            return
        role = guild.get_role(APPLICATION_ROLE_ID)
        if role is None:
            return
        now = datetime.now(timezone.utc)
        members = {str(member.id): member for member in role.members if not member.bot}
        grants = self._grants()
        for user_id in grants.keys() - members.keys():
            if guild.chunked or guild.get_member(int(user_id)) is not None:
                self._save_grant(user_id, None)

        for user_id, member in members.items():
            if member.get_role(role.id) is None or guild.get_member(member.id) is None:
                continue
            grant = self._grants().get(user_id)
            if grant is None:
                grant = {"granted_at": now.isoformat()}
                self._save_grant(user_id, grant)
            if not grant.get("responded") and now - datetime.fromisoformat(grant["granted_at"]) >= ROLE_GRACE_PERIOD:
                await self._expire_unanswered_grant(member, role, grant)
            else:
                await self._send_ticket_notice(member, grant)

    @applicant_role_check.before_loop
    async def before_applicant_role_check(self) -> None:
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=REMINDER_INTERVAL_MINUTES)
    @tracked("Bewerbertermin-Erinnerung (30 min)", REMINDER_INTERVAL_SECONDS)
    async def applicant_reminder(self) -> None:
        await send_applicant_reminder(self.bot)

    @applicant_reminder.before_loop
    async def before_applicant_reminder(self) -> None:
        await self.bot.wait_until_ready()
        # Avoid an immediate role ping on every restart/deployment.
        await asyncio.sleep(REMINDER_INTERVAL_SECONDS)

    def cog_unload(self) -> None:
        self.applicant_reminder.cancel()
        self.applicant_role_check.cancel()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ApplicationReminderCog(bot))

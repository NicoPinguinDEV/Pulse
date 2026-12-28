"""Tests for the recurring applicant interview reminder."""

import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from discord.ext import tasks

import pulse_db
import pulse_ids
from cogs.application_reminders import (
    ApplicationReminderCog,
    REMINDER_MESSAGE_SETTING_KEY,
    REMINDER_TEXT,
    ROLE_GRANTS_SETTING_KEY,
    send_applicant_reminder,
)


class ApplicantReminderTests(unittest.TestCase):
    def setUp(self):
        self.role = SimpleNamespace(
            id=pulse_ids.APPLICATION_ROLE_ID,
            mention=f"<@&{pulse_ids.APPLICATION_ROLE_ID}>",
        )
        self.sent_message = SimpleNamespace(id=987654321)
        self.send = AsyncMock(return_value=self.sent_message)
        self.channel = SimpleNamespace(send=self.send, guild=None)
        self.channel.fetch_message = AsyncMock()
        self.history_messages = []
        self.history_calls = 0

        async def history(limit=100):
            self.history_calls += 1
            self.assertEqual(limit, 100)
            for message in self.history_messages:
                yield message

        self.channel.history = history
        self.guild = SimpleNamespace(
            id=pulse_ids.GUILD_ID,
            get_role=lambda role_id: self.role if role_id == pulse_ids.APPLICATION_ROLE_ID else None,
            get_channel=lambda channel_id: (
                self.channel if channel_id == pulse_ids.APPLICATION_REMINDER_CHANNEL_ID else None
            ),
        )
        self.channel.guild = self.guild
        self.bot = SimpleNamespace(
            user=SimpleNamespace(id=123456789),
            get_guild=lambda guild_id: self.guild if guild_id == pulse_ids.GUILD_ID else None,
            fetch_channel=AsyncMock(return_value=self.channel),
        )
        self.get_setting_patch = patch.object(pulse_db, "get_setting", return_value=None)
        self.set_setting_patch = patch.object(pulse_db, "set_setting")
        self.get_setting_mock = self.get_setting_patch.start()
        self.set_setting_mock = self.set_setting_patch.start()
        self.addCleanup(self.get_setting_patch.stop)
        self.addCleanup(self.set_setting_patch.stop)

    def _message(self, *, author_id, content, message_id):
        return SimpleNamespace(
            id=message_id,
            author=SimpleNamespace(id=author_id),
            content=content,
            delete=AsyncMock(),
        )

    def test_mentions_only_the_applicant_role_in_the_configured_channel(self):
        asyncio.run(send_applicant_reminder(self.bot))

        self.send.assert_awaited_once()
        kwargs = self.send.await_args.kwargs
        self.assertIn(self.role.mention, kwargs["content"])
        self.assertIn("Bewerbungsgespräch", kwargs["content"])
        self.assertEqual(kwargs["allowed_mentions"].roles, [self.role])
        self.assertIs(kwargs["allowed_mentions"].users, False)
        self.assertIs(kwargs["allowed_mentions"].everyone, False)
        self.bot.fetch_channel.assert_not_awaited()
        self.set_setting_mock.assert_called_once_with(
            REMINDER_MESSAGE_SETTING_KEY,
            self.sent_message.id,
        )

    def test_deletes_only_previous_bot_reminders_before_sending(self):
        reminder_content = f"{self.role.mention}\n{REMINDER_TEXT}"
        previous = self._message(
            author_id=self.bot.user.id,
            content=reminder_content,
            message_id=111,
        )
        unrelated_bot_message = self._message(
            author_id=self.bot.user.id,
            content=f"{reminder_content} (andere Nachricht)",
            message_id=222,
        )
        another_authors_message = self._message(
            author_id=999,
            content=reminder_content,
            message_id=333,
        )
        self.history_messages = [unrelated_bot_message, another_authors_message, previous]

        async def send_after_cleanup(**_kwargs):
            previous.delete.assert_awaited_once()
            unrelated_bot_message.delete.assert_not_awaited()
            another_authors_message.delete.assert_not_awaited()
            return self.sent_message

        self.send.side_effect = send_after_cleanup
        asyncio.run(send_applicant_reminder(self.bot))

        previous.delete.assert_awaited_once()
        unrelated_bot_message.delete.assert_not_awaited()
        another_authors_message.delete.assert_not_awaited()
        self.send.assert_awaited_once()
        self.assertEqual(self.history_calls, 1)

    def test_uses_stored_message_id_without_scanning_history(self):
        previous = self._message(
            author_id=self.bot.user.id,
            content=f"{self.role.mention}\n{REMINDER_TEXT}",
            message_id=444,
        )
        self.get_setting_mock.return_value = previous.id
        self.channel.fetch_message = AsyncMock(return_value=previous)

        asyncio.run(send_applicant_reminder(self.bot))

        self.channel.fetch_message.assert_awaited_once_with(previous.id)
        previous.delete.assert_awaited_once()
        self.assertEqual(self.history_calls, 0)
        self.set_setting_mock.assert_called_once_with(
            REMINDER_MESSAGE_SETTING_KEY,
            self.sent_message.id,
        )

    def test_fetches_the_reminder_channel_when_not_cached(self):
        self.guild.get_channel = lambda _channel_id: None

        asyncio.run(send_applicant_reminder(self.bot))

        self.bot.fetch_channel.assert_awaited_once_with(pulse_ids.APPLICATION_REMINDER_CHANNEL_ID)
        self.send.assert_awaited_once()

    def test_refuses_a_channel_from_another_server(self):
        self.channel.guild = SimpleNamespace(id=pulse_ids.GUILD_ID + 1)

        with self.assertRaisesRegex(RuntimeError, "gehört nicht zum BOCHUM-RP-Server"):
            asyncio.run(send_applicant_reminder(self.bot))

        self.send.assert_not_awaited()

    def test_missing_applicant_role_does_not_send_a_ping(self):
        self.guild.get_role = lambda _role_id: None

        with self.assertRaisesRegex(RuntimeError, "Bewerberrolle"):
            asyncio.run(send_applicant_reminder(self.bot))

        self.send.assert_not_awaited()

    def test_reminder_loop_uses_a_30_minute_interval(self):
        self.assertEqual(ApplicationReminderCog.applicant_reminder.minutes, 30)


class ApplicantRoleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(pulse_db, "DB_PATH", str(Path(directory) / "pulse.db")))
        self.role = SimpleNamespace(id=pulse_ids.APPLICATION_ROLE_ID, members=[])
        self.guild = SimpleNamespace(id=pulse_ids.GUILD_ID, unavailable=False, chunked=True)
        self.guild.get_role = {self.role.id: self.role}.get
        self.member = SimpleNamespace(id=42, bot=False, guild=self.guild, get_role=self.guild.get_role,
                                      send=AsyncMock(), remove_roles=AsyncMock())
        self.before = SimpleNamespace(get_role=lambda _: None)
        self.role.members.append(self.member)
        self.guild.get_member = {self.member.id: self.member}.get
        self.guild.fetch_member = AsyncMock(return_value=self.member)
        self.bot = SimpleNamespace(get_guild={self.guild.id: self.guild}.get)
        with patch.object(tasks.Loop, "start"):
            self.cog = ApplicationReminderCog(self.bot)

    def seed_grant(self, age):
        granted_at = (datetime.now(timezone.utc) - age).isoformat()
        pulse_db.set_setting(ROLE_GRANTS_SETTING_KEY, {str(self.member.id): {"granted_at": granted_at, "notified": True}})

    async def test_roles_granted_in_discord_send_one_dm_and_regrant_starts_a_new_window(self):
        await self.cog.on_member_update(self.before, self.member)
        await self.cog.applicant_role_check()
        self.member.send.assert_awaited_once()
        content = self.member.send.await_args.args[0]
        self.assertIn("Bewerbungsticket", content)
        self.assertIn("3 Tagen", content)
        self.assertIn(str(pulse_ids.APPLICATION_REMINDER_CHANNEL_ID), content)
        self.member.remove_roles.assert_not_awaited()

        self.seed_grant(timedelta(days=5))
        after_removal = SimpleNamespace(**{**vars(self.member), "get_role": lambda _: None})
        await self.cog.on_member_update(self.member, after_removal)
        await self.cog.on_member_update(after_removal, self.member)
        await self.cog.applicant_role_check()
        self.assertEqual(self.member.send.await_count, 2)
        self.member.remove_roles.assert_not_awaited()

    async def test_existing_role_receives_instruction_and_full_grace_period(self):
        await self.cog.applicant_role_check()
        self.member.send.assert_awaited_once()
        self.member.remove_roles.assert_not_awaited()

    async def test_expired_persisted_grant_removes_only_the_applicant_role(self):
        self.seed_grant(timedelta(days=3, minutes=1))
        pulse_db.create_ticket(22, self.guild.id, self.member.id, "Nico", "support")
        await self.cog.applicant_role_check()

        self.member.send.assert_not_awaited()
        self.guild.fetch_member.assert_awaited_once_with(self.member.id)
        self.member.remove_roles.assert_awaited_once_with(
            self.role, reason="Bewerberrolle abgelaufen: 3 Tage ohne Bewerbungsticket"
        )

    async def test_closed_application_ticket_from_the_grace_period_counts_as_contact(self):
        self.seed_grant(timedelta(days=3, minutes=1))
        category = "custom_example"
        pulse_db.set_setting("ticket_system_config", {"ticket_categories": [{
            "id": category, "name": "📩 𝐁𝐞𝐰𝐞𝐫𝐛𝐮𝐧𝐠𝐬𝐭𝐢𝐜𝐤𝐞𝐭",
        }]})
        ticket = pulse_db.create_ticket(22, self.guild.id, self.member.id, "Nico", category)
        pulse_db.close_ticket(ticket, "Gespräch vereinbart")

        await self.cog.applicant_role_check()

        self.member.remove_roles.assert_not_awaited()
        self.guild.fetch_member.assert_not_awaited()
        self.assertTrue(pulse_db.get_setting(ROLE_GRANTS_SETTING_KEY)[str(self.member.id)]["responded"])

    async def test_ticket_opened_during_member_lookup_prevents_role_removal(self):
        self.seed_grant(timedelta(days=4))

        async def open_ticket_and_fetch_member(_member_id):
            pulse_db.create_ticket(22, self.guild.id, self.member.id, "Nico", "bewerbung")
            return self.member

        self.guild.fetch_member.side_effect = open_ticket_and_fetch_member
        await self.cog.applicant_role_check()

        self.guild.fetch_member.assert_awaited_once_with(self.member.id)
        self.member.remove_roles.assert_not_awaited()
        self.assertTrue(pulse_db.get_setting(ROLE_GRANTS_SETTING_KEY)[str(self.member.id)]["responded"])

    async def test_open_ticket_from_dedicated_panel_counts_even_with_generic_category(self):
        self.seed_grant(timedelta(days=4))
        pulse_db.set_setting("ticket_system_config", {"ticket_panels": [{
            "id": "applications", "channel_id": pulse_ids.APPLICATION_REMINDER_CHANNEL_ID,
            "category_keys": ["leadership"],
        }]})
        ticket = pulse_db.create_ticket(22, self.guild.id, self.member.id, "Nico", "leadership")
        pulse_db.set_ticket_panel(ticket, "applications")

        await self.cog.applicant_role_check()

        self.member.remove_roles.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()

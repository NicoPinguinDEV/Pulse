"""Tests for the copyright notice content and duplicate-safe publication."""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import discord

from cogs import copyright_notice as notice


class FakeMessage:
    def __init__(self, message_id, author_id, embed):
        self.id = message_id
        self.author = SimpleNamespace(id=author_id)
        self.embeds = [embed]
        self.edits = 0
        self.jump_url = f"https://discord.com/channels/1/2/{message_id}"

    async def edit(self, **kwargs):
        self.edits += 1
        self.embeds = [kwargs["embed"]]
        return self


class FakeTextChannel:
    def __init__(self, channel_id, messages=None):
        self.id = channel_id
        self.mention = f"<#{channel_id}>"
        self.messages = list(messages or [])
        self.sent = []

    async def fetch_message(self, message_id):
        for message in self.messages:
            if message.id == message_id:
                return message
        raise discord.NotFound(SimpleNamespace(status=404, reason="missing"), "missing")

    async def history(self, limit=100):
        snapshot = list(self.messages)[:limit]
        await asyncio.sleep(0)
        for message in snapshot:
            yield message

    async def send(self, **kwargs):
        message = FakeMessage(9000 + len(self.sent), 123, kwargs["embed"])
        self.sent.append(message)
        self.messages.insert(0, message)
        return message


class CopyrightNoticeTests(unittest.TestCase):
    def setUp(self):
        self.bot = SimpleNamespace(user=SimpleNamespace(id=123))
        self.cog = notice.CopyrightNoticeCog(self.bot)
        self.guild = SimpleNamespace(id=1)
        self.channel = FakeTextChannel(notice.COPYRIGHT_CHANNEL_ID)
        self.settings = {}

    def test_embed_is_red_and_contains_all_original_statements(self):
        embed = notice.build_copyright_embed()
        self.assertEqual(embed.title, "© COPYRIGHT-SCHUTZ | Bochum RP V1")
        self.assertEqual(embed.color.value, 0xE53935)
        self.assertLessEqual(len(embed.description), 4096)
        self.assertLessEqual(
            len(embed.title) + len(embed.description) + len(embed.footer.text or ""),
            6000,
        )
        for phrase in (
            "Der gesamte Inhalt dieses Discord-Servers unterliegt dem Schutz des geistigen Eigentums der Serverleitung von",
            "• Sämtliche Regelwerke, Texte und Anleitungen",
            "• Das komplette Serverkonzept und Roleplay-System",
            "• Strukturen, Rollenideen und Fraktionssysteme",
            "• Selbst entwickelte Mechaniken, Systeme und Abläufe",
            "• Visuelle Inhalte wie Designs, Logos, Banner und Grafiken",
            "• Alle weiteren individuell erstellten Inhalte",
            "Diese Inhalte wurden speziell für dieses Projekt entwickelt und sind **nicht frei zur Nutzung** verfügbar.",
            "• Kopieren, übernehmen oder zu veröffentlichen",
            "• In eigenen Projekten oder auf fremden Servern zu verwenden",
            "• Als Vorlage für andere Communities zu nutzen",
            "• Ganz oder teilweise zu reproduzieren oder zu verändern",
            "• Als „eigene Arbeit“ auszugeben",
            "Dies gilt sowohl für den direkten als auch für den abgewandelten Gebrauch.",
            "• Die sofortige Entfernung von kopierten Inhalten zu verlangen",
            "• Betroffene Nutzer dauerhaft vom Server und allen Plattformen auszuschließen",
            "• Betroffene Server/Projekte bei Discord & Roblox zu melden",
            "• Rechtliche Schritte einzuleiten, sofern erforderlich",
            "Dieser Server stellt ein eigenständig aufgebautes Roleplay-Projekt dar.",
            "Mit dem **Betreten** dieses Discord-Servers erklärst du dich automatisch mit diesen Schutzbestimmungen einverstanden.",
        ):
            self.assertIn(phrase, embed.description)

    def test_first_run_sends_one_message_and_persists_its_id(self):
        async def scenario():
            with patch.object(notice.pulse_db, "get_setting", side_effect=lambda key, default=None: self.settings.get(key, default)), \
                 patch.object(notice.pulse_db, "set_setting", side_effect=lambda key, value: self.settings.__setitem__(key, value)):
                message, action = await self.cog.ensure_notice(self.guild, self.channel)
            return message, action
        message, action = asyncio.run(scenario())
        self.assertEqual(action, "veröffentlicht")
        self.assertEqual(len(self.channel.sent), 1)
        self.assertEqual(self.settings[f"{notice.SETTING_PREFIX}:1"]["message_id"], message.id)

    def test_second_run_updates_existing_message_instead_of_sending_duplicate(self):
        existing = FakeMessage(444, 123, notice.build_copyright_embed())
        self.channel.messages.append(existing)
        self.settings[f"{notice.SETTING_PREFIX}:1"] = {
            "channel_id": self.channel.id,
            "message_id": existing.id,
        }

        async def scenario():
            with patch.object(notice.pulse_db, "get_setting", side_effect=lambda key, default=None: self.settings.get(key, default)), \
                 patch.object(notice.pulse_db, "set_setting", side_effect=lambda key, value: self.settings.__setitem__(key, value)):
                return await self.cog.ensure_notice(self.guild, self.channel)
        message, action = asyncio.run(scenario())
        self.assertIs(message, existing)
        self.assertEqual(action, "aktualisiert")
        self.assertEqual(existing.edits, 1)
        self.assertEqual(self.channel.sent, [])

    def test_simultaneous_first_runs_create_only_one_message(self):
        async def scenario():
            with patch.object(notice.pulse_db, "get_setting", side_effect=lambda key, default=None: self.settings.get(key, default)), \
                 patch.object(notice.pulse_db, "set_setting", side_effect=lambda key, value: self.settings.__setitem__(key, value)):
                return await asyncio.gather(
                    self.cog.ensure_notice(self.guild, self.channel),
                    self.cog.ensure_notice(self.guild, self.channel),
                )
        results = asyncio.run(scenario())
        self.assertEqual(len(self.channel.sent), 1)
        self.assertEqual({action for _, action in results}, {"veröffentlicht", "aktualisiert"})

    def test_history_recovery_updates_bot_message_when_setting_is_missing(self):
        existing = FakeMessage(445, 123, notice.build_copyright_embed())
        self.channel.messages.append(existing)

        async def scenario():
            with patch.object(notice.pulse_db, "get_setting", return_value={}), \
                 patch.object(notice.pulse_db, "set_setting"):
                return await self.cog.ensure_notice(self.guild, self.channel)
        message, action = asyncio.run(scenario())
        self.assertIs(message, existing)
        self.assertEqual(action, "aktualisiert")
        self.assertEqual(self.channel.sent, [])

    def test_human_message_with_same_title_is_never_modified(self):
        human = FakeMessage(446, 999, notice.build_copyright_embed())
        self.channel.messages.append(human)

        async def scenario():
            with patch.object(notice.pulse_db, "get_setting", return_value={}), \
                 patch.object(notice.pulse_db, "set_setting"):
                return await self.cog.ensure_notice(self.guild, self.channel)
        message, action = asyncio.run(scenario())
        self.assertEqual(action, "veröffentlicht")
        self.assertIsNot(message, human)
        self.assertEqual(human.edits, 0)
        self.assertEqual(len(self.channel.sent), 1)


if __name__ == "__main__":
    unittest.main()

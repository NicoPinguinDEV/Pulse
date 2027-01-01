import unittest
from unittest.mock import AsyncMock, patch

import discord

from pulse_discord_icons import PulseEmbed, component_icon, icon, plain_label, prepare_icons
from pulse_discord_style import classic_batch, layout_from_embed
from pulse_embed_design import make_embed


def emoji(key, number):
    return discord.PartialEmoji(name=f"pulse_{key}", id=123456789012345670 + number)


class IconRenderingTests(unittest.TestCase):
    def setUp(self):
        self.installed = {"ticket": emoji("ticket", 1), "person": emoji("person", 2),
                          "success": emoji("success", 3)}
        self.patch = patch("pulse_discord_icons._installed", self.installed)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_classic_and_modern_use_same_icons_without_changing_original(self):
        embed = PulseEmbed(title="🎫 Ticket öffnen", description="Im Code bleibt `🎫` unverändert.")
        embed.add_field(name="👤 Erstellt von", value="<@123456789012345678>")
        expected = f"{icon('ticket')} Ticket öffnen"
        data = embed.to_dict()
        self.assertEqual(data["title"], expected)
        self.assertEqual(data["fields"][0]["name"], f"{icon('person')} Erstellt von")
        self.assertEqual(data["description"], embed.description)
        self.assertEqual(embed.raw_dict()["title"], "🎫 Ticket öffnen")
        self.assertEqual(embed.copy().to_dict(), data)
        blocks = layout_from_embed(embed).to_components()[0]["components"]
        self.assertTrue(blocks[0]["content"].startswith(f"## {expected}\n"))
        self.assertTrue(blocks[1]["content"].startswith(f"**{icon('person')} Erstellt von**"))

    def test_semantic_status_and_configured_custom_emoji(self):
        embed = make_embed("success", title="Buchung bestätigt", footer="")
        self.assertEqual(embed.to_dict()["title"], f"{icon('success')} Buchung bestätigt")
        self.assertEqual(plain_label(embed.to_dict()["title"]), "Buchung bestätigt")
        self.assertEqual(plain_label("🎧 Voice-Support"), "Voice-Support")
        configured = "<a:community:123456789012345678>"
        self.assertEqual(PulseEmbed(title=f"{configured} Ticket").to_dict()["title"], f"{configured} Ticket")
        self.assertEqual(component_icon(configured), configured)
        self.assertEqual(component_icon("🎫"), icon("ticket"))

    def test_classic_batches_respect_the_combined_size(self):
        first = PulseEmbed(title="Ticket", description="a" * 4000)
        second = PulseEmbed(title="Ticket", description="b" * 1988)
        fitted = classic_batch([first, second])
        self.assertEqual(sum(map(len, fitted)), 6000)
        self.assertEqual([item.title for item in fitted], ["Ticket", "Ticket"])
        self.assertEqual([item.description for item in fitted], [first.description, second.description])

    def test_fallback_has_no_unresolved_pulse_emoji_markup(self):
        self.installed.clear()
        self.assertEqual(icon("ticket"), "🎫")
        self.assertEqual(PulseEmbed(title="🎫 Ticket").to_dict()["title"], "🎫 Ticket")
        legacy = PulseEmbed(title="<:ticket:1360768000235409559> Ticket")
        self.assertEqual(legacy.to_dict()["title"], "🎫 Ticket")


class IconStartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_reuses_existing_emoji_and_uploads_only_missing_png(self):
        ticket = emoji("ticket", 1)
        person = emoji("person", 2)
        client = AsyncMock(spec=discord.Client)
        client.fetch_application_emojis.return_value = [ticket]
        client.create_application_emoji.return_value = person
        with patch("pulse_discord_icons._installed", {}), patch(
            "pulse_discord_icons._FALLBACKS", {"ticket": "🎫", "person": "👤"},
        ):
            await prepare_icons(client)
            self.assertEqual(icon("ticket"), str(ticket))
            self.assertEqual(icon("person"), str(person))
        client.create_application_emoji.assert_awaited_once()
        upload = client.create_application_emoji.await_args.kwargs
        self.assertEqual(upload["name"], "pulse_person")
        self.assertTrue(upload["image"].startswith(b"\x89PNG\r\n\x1a\n"))

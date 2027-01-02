"""Regression tests for the Emergency Hamburg private-server dashboard parser."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import discord

import pulse_embed_design
from cogs.notruf_hamburg_stats import (
    NotrufHamburgStats,
    _occupancy_display,
    build_dashboard_embed,
    build_dashboard_layout,
    parse_server_list,
)


SERVER_ID = "11111111-2222-4333-8444-555555555555"


class NotrufHamburgParserTests(unittest.TestCase):
    def setUp(self):
        self.payload = [{
            "privateServerId": SERVER_ID,
            "serverName": "Example Server",
            "ownerName": "example_owner",
            "currentPlayers": 18,
            "maxPlayers": 44,
            "queueLength": 3,
        }]

    def test_extracts_the_exact_private_server(self):
        result = parse_server_list(self.payload, SERVER_ID)
        self.assertEqual(
            (result["server_name"], result["owner_name"], result["current_players"], result["max_players"]),
            ("Example Server", "example_owner", 18, 44),
        )
        self.assertEqual(result["queue_length"], 3)

    def test_queue_length_distinguishes_empty_from_unavailable(self):
        for value, expected in ((0, 0), (None, None), (-1, None), (True, None), ("unknown", None)):
            with self.subTest(value=value):
                self.payload[0]["queueLength"] = value
                result = parse_server_list(self.payload, SERVER_ID)
                self.assertEqual(result["queue_length"], expected)
                self.assertEqual(result["current_players"], 18)
        del self.payload[0]["queueLength"]
        self.assertIsNone(parse_server_list(self.payload, SERVER_ID)["queue_length"])

    def test_does_not_match_another_server_by_name_or_owner(self):
        result = parse_server_list(self.payload, "00000000-0000-0000-0000-000000000000")
        self.assertIsNone(result)

    def test_id_comparison_is_case_insensitive(self):
        result = parse_server_list(self.payload, SERVER_ID.upper())
        self.assertIsNotNone(result)

    def test_rejects_malformed_server_lists(self):
        with self.assertRaises(ValueError):
            parse_server_list({"servers": self.payload}, SERVER_ID)

    def test_rejects_invalid_player_counts_in_the_target_entry(self):
        self.payload[0]["currentPlayers"] = "unknown"
        with self.assertRaises(ValueError):
            parse_server_list(self.payload, SERVER_ID)

    def test_missing_capacity_is_not_fabricated(self):
        self.payload[0]["maxPlayers"] = None
        result = parse_server_list(self.payload, SERVER_ID)
        self.assertIsNone(result["max_players"])


class NotrufHamburgDashboardDesignTests(unittest.TestCase):
    def build(self, **kwargs):
        brand = pulse_embed_design.normalize_branding({})
        with patch.object(pulse_embed_design, "branding", return_value=brand):
            return build_dashboard_embed(**kwargs)

    def test_online_dashboard_uses_branded_layout_and_player_capacity(self):
        embed = self.build(
            status="online",
            checked_at="2026-12-21T20:45:00+00:00",
            current={
                "server_name": "Bochum RP",
                "owner_name": "oilfilter",
                "current_players": 46,
                "max_players": 50,
                "queue_length": 0,
            },
            last_success=None,
            server_code="borp",
            radio_code="bo-rp",
            thumbnail_url="https://cdn.example.test/pulse-avatar.png",
            banner_url="https://cdn.example.test/bochum-banner.png",
        )

        self.assertEqual(embed.title, "Bochum RP")
        self.assertEqual(
            [field.name for field in embed.fields],
            ["📶 STATUS", "👥 SPIELER", "👑 INHABER", "🔑 SERVERCODE", "📻 FUNKCODE"],
        )
        self.assertTrue(all(not field.inline for field in embed.fields))
        self.assertIn("🟢 Online", embed.fields[0].value)
        self.assertIn("46 / 50  |  Warteschlange: 0", embed.fields[1].value)
        self.assertIn("**92%** Auslastung", embed.fields[1].value)
        self.assertEqual(embed.thumbnail.url, "https://cdn.example.test/pulse-avatar.png")
        self.assertEqual(embed.image.url, "https://cdn.example.test/bochum-banner.png")
        self.assertIn("© BOCHUM RP | V1", embed.footer.text)
        self.assertIn("Aktualisiert alle 10 Minuten", embed.footer.text)

    def test_missing_public_listing_keeps_last_known_count_clearly_separate(self):
        embed = self.build(
            status="not_listed",
            checked_at="2026-12-21T20:45:00+00:00",
            current=None,
            last_success={
                "server_name": "Bochum RP",
                "owner_name": "oilfilter",
                "current_players": 46,
                "max_players": 50,
                "queue_length": 4,
                "fetched_at": "2026-12-21T20:35:00+00:00",
            },
            server_code="borp",
            radio_code="bo-rp",
        )

        self.assertIn("Server nicht gelistet", embed.fields[0].value)
        self.assertIn("Aktuell nicht verfügbar  |  Warteschlange: –", embed.fields[1].value)
        self.assertEqual(embed.fields[2].name, "📌 LETZTER BEKANNTER STAND")
        self.assertIn("46 / 50  |  Warteschlange: 4", embed.fields[2].value)
        self.assertIn("Stand <t:", embed.fields[2].value)
        self.assertNotIn("0 / 50", " ".join(field.value for field in embed.fields))

    def test_older_snapshot_can_lack_queue_and_capacity(self):
        embed = self.build(
            status="error",
            checked_at="2026-12-21T20:45:00+00:00",
            current=None,
            last_success={"current_players": 18},
        )
        self.assertIn("18 / –  |  Warteschlange: –", embed.fields[2].value)
        self.assertNotIn("Auslastung", embed.fields[2].value)

    def test_capacity_bar_fills_and_changes_colour_with_occupancy(self):
        low = _occupancy_display(10, 50)
        medium = _occupancy_display(40, 50)
        high = _occupancy_display(46, 50)

        self.assertIn("**20%** Auslastung", low)
        self.assertEqual(low.count("🟩"), 2)
        self.assertIn("**80%** Auslastung", medium)
        self.assertEqual(medium.count("🟨"), 8)
        self.assertIn("**92%** Auslastung", high)
        self.assertEqual(high.count("🟥"), 9)
        self.assertEqual(high.count("▫️"), 1)
        self.assertIn("4 Plätze frei", high)

    def test_capacity_bar_handles_unknown_capacity_and_overflow(self):
        self.assertEqual(_occupancy_display(46, None), "")
        full = _occupancy_display(55, 50)
        self.assertIn("**100%** Auslastung", full)
        self.assertEqual(full.count("🟥"), 10)
        self.assertIn("0 Plätze frei", full)

        almost_full = _occupancy_display(49, 50)
        self.assertEqual(almost_full.count("▫️"), 1)
        self.assertIn("1 Platz frei", almost_full)


class NotrufHamburgModernLayoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_banner_and_join_button_are_inside_the_accented_card(self):
        brand = pulse_embed_design.normalize_branding({})
        with patch.object(pulse_embed_design, "branding", return_value=brand):
            embed = build_dashboard_embed(
                status="online",
                checked_at="2026-12-21T20:45:00+00:00",
                current={"current_players": 50, "max_players": 50, "queue_length": 8},
                last_success=None,
                thumbnail_url="https://cdn.example.test/avatar.png",
                banner_url="https://cdn.example.test/banner.png",
            )
            join_url = "https://www.roblox.com/share"
            button = discord.ui.Button(label="Jetzt beitreten", url=join_url)
            card, = build_dashboard_layout(embed, button).to_components()

        self.assertEqual(card["accent_color"], pulse_embed_design.color_int("info", brand))
        header, divider, status, players, owner, code, banner, action_divider, action, footer = card["components"]
        self.assertEqual(header["accessory"]["media"]["url"], "https://cdn.example.test/avatar.png")
        self.assertEqual(divider["type"], 14)
        self.assertIn("🟢 Online", status["content"])
        self.assertIn("50 / 50  |  Warteschlange: 8", players["content"])
        self.assertIn("**100%** Auslastung", players["content"])
        self.assertIn("INHABER", owner["content"])
        self.assertIn("SERVERCODE", code["content"])
        self.assertEqual(banner["items"][0]["media"]["url"], "https://cdn.example.test/banner.png")
        self.assertEqual(action_divider["type"], 14)
        self.assertEqual(action["components"][0]["url"], join_url)
        self.assertIn("Aktualisiert", footer["content"])

    async def test_refresh_updates_existing_message_with_live_queue(self):
        stats = NotrufHamburgStats(SimpleNamespace(user=None))
        stats.private_server_id = SERVER_ID
        stats.join_url = "https://www.roblox.com/share"
        message = SimpleNamespace(id=42, flags=SimpleNamespace(components_v2=True), edit=AsyncMock())
        state = {"message_id": message.id}
        channel = SimpleNamespace(fetch_message=AsyncMock(return_value=message), send=AsyncMock())
        live = {"private_server_id": SERVER_ID, "current_players": 35, "max_players": 50, "queue_length": 2}
        brand = pulse_embed_design.normalize_branding({})

        with (
            patch.object(pulse_embed_design, "branding", return_value=brand),
            patch("cogs.notruf_hamburg_stats._load_state", return_value=state),
            patch("cogs.notruf_hamburg_stats._save_state"),
            patch.object(stats, "_get_channel", return_value=channel),
            patch.object(stats, "_fetch_server", return_value=live),
        ):
            await stats._refresh_once()

        channel.send.assert_not_awaited()
        message.edit.assert_awaited_once()
        card, = message.edit.await_args.kwargs["view"].to_components()
        self.assertIn("Warteschlange: 2", card["components"][3]["content"])
        self.assertEqual(state["last_success"]["queue_length"], 2)

    async def test_server_change_hides_previous_server_data_and_can_run_without_link(self):
        stats = NotrufHamburgStats(SimpleNamespace(user=None))
        stats.private_server_id = SERVER_ID
        stats.channel_id = 42
        stats.join_url = ""
        state = {"last_success": {"private_server_id": "old-id", "current_players": 46}}
        brand = pulse_embed_design.normalize_branding({})

        with patch.object(pulse_embed_design, "branding", return_value=brand):
            embed = build_dashboard_embed(
                status="not_listed",
                checked_at="2026-12-21T20:45:00+00:00",
                current=None,
                last_success=stats._last_success(state),
            )
            card, = build_dashboard_layout(embed, stats._join_button()).to_components()

        self.assertTrue(stats._configured())
        self.assertIsNone(stats._join_view())
        self.assertNotIn("📌 LETZTER BEKANNTER STAND", [field.name for field in embed.fields])
        self.assertFalse(any(component["type"] == 1 for component in card["components"]))


if __name__ == "__main__":
    unittest.main()

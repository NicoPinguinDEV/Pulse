"""Regression tests for the Emergency Hamburg private-server dashboard parser."""
import unittest
from unittest.mock import patch

import pulse_embed_design
from cogs.notruf_hamburg_stats import _occupancy_display, build_dashboard_embed, parse_server_list


SERVER_ID = "11111111-2222-4333-8444-555555555555"


class NotrufHamburgParserTests(unittest.TestCase):
    def setUp(self):
        self.payload = [{
            "privateServerId": SERVER_ID,
            "serverName": "Example Server",
            "ownerName": "example_owner",
            "currentPlayers": 18,
            "maxPlayers": 44,
        }]

    def test_extracts_the_exact_private_server(self):
        result = parse_server_list(self.payload, SERVER_ID)
        self.assertEqual(
            (result["server_name"], result["owner_name"], result["current_players"], result["max_players"]),
            ("Example Server", "example_owner", 18, 44),
        )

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
            },
            last_success=None,
            server_code="borp",
            radio_code="bo-rp",
            thumbnail_url="https://cdn.example.test/pulse-avatar.png",
        )

        self.assertEqual(embed.title, "🚨 NOTRUF HAMBURG")
        self.assertIn("SERVER ONLINE", embed.description)
        self.assertEqual(embed.fields[0].name, "👥 LIVE-SPIELERSTAND")
        self.assertIn("46 / 50", embed.fields[0].value)
        self.assertIn("92% Auslastung", embed.fields[0].value)
        self.assertEqual(embed.author.name, "BOCHUM RP · SERVERMONITORING")
        self.assertEqual(embed.thumbnail.url, "https://cdn.example.test/pulse-avatar.png")
        self.assertIn("© BOCHUM RP | V1", embed.footer.text)
        self.assertIn("NOTRUF HAMBURG", embed.footer.text)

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
                "fetched_at": "2026-12-21T20:35:00+00:00",
            },
            server_code="borp",
            radio_code="bo-rp",
        )

        self.assertIn("SERVER NICHT GELISTET", embed.description)
        self.assertEqual(embed.fields[0].name, "👥 LIVE-SPIELERSTAND")
        self.assertIn("Aktuell nicht verfügbar", embed.fields[0].value)
        self.assertEqual(embed.fields[1].name, "📌 LETZTER BEKANNTER STAND")
        self.assertIn("46 / 50", embed.fields[1].value)
        self.assertNotIn("0 / 50", " ".join(field.value for field in embed.fields))

    def test_capacity_bar_fills_and_changes_colour_with_occupancy(self):
        low = _occupancy_display(10, 50)
        medium = _occupancy_display(40, 50)
        high = _occupancy_display(46, 50)

        self.assertIn("20% AUSLASTUNG", low)
        self.assertEqual(low.count("🟩"), 4)
        self.assertIn("80% AUSLASTUNG", medium)
        self.assertEqual(medium.count("🟨"), 16)
        self.assertIn("92% AUSLASTUNG", high)
        self.assertEqual(high.count("🟥"), 18)
        self.assertEqual(high.count("▫️"), 2)
        self.assertIn("4 Plätze frei", high)

    def test_capacity_bar_handles_unknown_capacity_and_overflow(self):
        self.assertEqual(_occupancy_display(46, None), "")
        full = _occupancy_display(55, 50)
        self.assertIn("100% AUSLASTUNG", full)
        self.assertEqual(full.count("🟥"), 20)
        self.assertIn("0 Plätze frei", full)

if __name__ == "__main__":
    unittest.main()

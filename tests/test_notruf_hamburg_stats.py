"""Regression tests for the Emergency Hamburg private-server dashboard parser."""
import unittest

from cogs.notruf_hamburg_stats import parse_server_list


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


if __name__ == "__main__":
    unittest.main()

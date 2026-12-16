"""Configured team-list roles remain visible even outside the canonical rank catalogue."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cogs.teamliste import TeamlisteCog


class TeamlistRoleConfigurationTests(unittest.TestCase):
    def test_explicitly_configured_custom_role_is_not_hidden_by_rank_name_filter(self):
        role = SimpleNamespace(
            id=42001,
            name="Zusätzliche Teamrolle",
            position=5,
            mention="<@&42001>",
            members=[],
        )
        guild = SimpleNamespace(
            name="BOCHUM RP",
            icon=None,
            get_role=lambda role_id: role if int(role_id) == role.id else None,
        )
        cog = object.__new__(TeamlisteCog)
        cog.get_abmeldungen_map = lambda: {}
        cog.get_active_shift_map = lambda: {}

        with patch("cogs.teamliste.get_roles_by_category", return_value=[role.id]):
            embed = cog.create_team_embed(guild, "LowTeam-Liste", "lowteam")

        self.assertIn("Zusätzliche Teamrolle", embed.description)
        self.assertIn(role.mention, embed.description)


if __name__ == "__main__":
    unittest.main()

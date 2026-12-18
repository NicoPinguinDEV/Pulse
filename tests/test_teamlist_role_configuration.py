"""Configured team-list roles remain visible even outside the canonical rank catalogue."""

from types import SimpleNamespace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cogs.teamliste import (
    TEAMLIST_CATEGORIES,
    TEAMLIST_LAYOUT_VERSION,
    TeamlisteCog,
    add_role_to_db,
    get_roles_by_category,
    reconcile_team_role_categories,
)


class TeamlistRoleConfigurationTests(unittest.TestCase):
    def test_teamlist_categories_are_ordered_from_leadership_to_low_team(self):
        self.assertEqual(
            [category for category, _title in TEAMLIST_CATEGORIES],
            ["fuehrungsebene", "leitungsebene", "highteam", "lowteam"],
        )
        # Bump this whenever existing Discord list messages must be recreated
        # to apply a changed top-to-bottom message order.
        self.assertEqual(TEAMLIST_LAYOUT_VERSION, 3)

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

    def test_roles_follow_discord_position_not_the_static_rank_catalogue(self):
        higher = SimpleNamespace(
            id=42002, name="Eigene höhere Rolle", position=90,
            mention="<@&42002>", members=[],
        )
        lower = SimpleNamespace(
            id=42003, name="Eigene niedrigere Rolle", position=12,
            mention="<@&42003>", members=[],
        )
        role_map = {higher.id: higher, lower.id: lower}
        guild = SimpleNamespace(
            name="BOCHUM RP", icon=None,
            get_role=lambda role_id: role_map.get(int(role_id)),
        )
        cog = object.__new__(TeamlisteCog)
        cog.get_abmeldungen_map = lambda: {}
        cog.get_active_shift_map = lambda: {}

        with patch("cogs.teamliste.get_roles_by_category", return_value=[lower.id, higher.id]):
            embed = cog.create_team_embed(guild, "LowTeam-Liste", "lowteam")

        self.assertLess(
            embed.description.index("Eigene höhere Rolle"),
            embed.description.index("Eigene niedrigere Rolle"),
        )

    def test_legacy_leadership_roles_are_split_without_changing_member_roles(self):
        founder = SimpleNamespace(id=42004, name="Founder")
        project_lead = SimpleNamespace(id=42005, name="Projektleitung")
        role_map = {founder.id: founder, project_lead.id: project_lead}
        guild = SimpleNamespace(get_role=lambda role_id: role_map.get(int(role_id)))

        with tempfile.TemporaryDirectory() as directory:
            database = str(Path(directory) / "teamliste.db")
            with patch("cogs.teamliste.DB_NAME", database):
                add_role_to_db(founder.id, "fuehrungsebene")
                add_role_to_db(project_lead.id, "fuehrungsebene")
                reconcile_team_role_categories(guild)
                self.assertEqual(get_roles_by_category("fuehrungsebene"), [founder.id])
                self.assertEqual(get_roles_by_category("leitungsebene"), [project_lead.id])


if __name__ == "__main__":
    unittest.main()

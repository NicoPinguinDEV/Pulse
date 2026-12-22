"""Regression tests for the persistent Roblox team roster."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cogs import roblox_team_roster as roster


class RobloxUsernameValidationTests(unittest.TestCase):
    def test_accepts_common_username_formats(self):
        self.assertEqual(roster.normalize_roblox_username(" Player_123 "), "Player_123")
        self.assertEqual(roster.normalize_roblox_username("Nico123"), "Nico123")

    def test_rejects_invalid_username_formats(self):
        for value in ("ab", "contains space", "name.with.dot", "@everyone", "x" * 21, ""):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    roster.normalize_roblox_username(value)


class RobloxTeamRoleTests(unittest.TestCase):
    def test_highest_configured_team_role_is_selected(self):
        high = SimpleNamespace(id=20, name="SR.-Mod", position=30)
        low = SimpleNamespace(id=10, name="Mod", position=10)
        member = SimpleNamespace(roles=[low, high])
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={10, 20}):
            self.assertIs(roster.RobloxTeamRosterCog.team_role_for(member), high)

    def test_non_team_member_is_not_accepted(self):
        role = SimpleNamespace(id=10)
        member = SimpleNamespace(
            roles=[role],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={20}):
            self.assertFalse(roster.RobloxTeamRosterCog.is_team_member(member))

    def test_administrator_can_use_panel_without_team_role(self):
        member = SimpleNamespace(
            roles=[],
            guild_permissions=SimpleNamespace(administrator=True),
        )
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value=set()):
            self.assertTrue(roster.RobloxTeamRosterCog.is_team_member(member))


class RobloxRosterStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "roblox_team_roster.db"
        self.db_patch = patch.object(roster, "ROSTER_DB_NAME", self.db_path)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.temp_dir.cleanup)
        self.cog = object.__new__(roster.RobloxTeamRosterCog)
        self.cog.init_db()
        self.member = SimpleNamespace(
            id=12345,
            display_name="DiscordName",
            guild_permissions=SimpleNamespace(administrator=False),
        )
        self.role = SimpleNamespace(id=987, name="SR.-Mod", position=25)

    def test_one_entry_per_member_and_guild(self):
        self.assertTrue(self.cog.create_entry(147, self.member, "Roblox_Nico", self.role))
        self.assertFalse(self.cog.create_entry(147, self.member, "SecondName", self.role))
        entry = self.cog.get_entry(147, self.member.id)
        self.assertEqual(entry["roblox_username"], "Roblox_Nico")
        self.assertEqual(entry["team_role_name"], "SR.-Mod")
        self.assertEqual(entry["ic_rights_status"], "unknown")

    def test_member_can_have_independent_entries_in_different_guilds(self):
        self.assertTrue(self.cog.create_entry(147, self.member, "Roblox_Nico", self.role))
        self.assertTrue(self.cog.create_entry(148, self.member, "Roblox_Nico2", self.role))
        self.assertEqual(len(self.cog.get_entries(147)), 1)
        self.assertEqual(len(self.cog.get_entries(148)), 1)

    def test_update_changes_only_target_members_username(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        other = SimpleNamespace(
            id=12346,
            display_name="Other",
            guild_permissions=SimpleNamespace(administrator=False),
        )
        self.cog.create_entry(147, other, "OtherRoblox", self.role)
        self.assertTrue(self.cog.update_username(147, self.member.id, "ChangedName"))
        self.assertFalse(self.cog.update_username(147, 99999, "ChangedName"))
        self.assertEqual(self.cog.get_entry(147, self.member.id)["roblox_username"], "ChangedName")
        self.assertEqual(self.cog.get_entry(147, other.id)["roblox_username"], "OtherRoblox")

    def test_ic_rights_status_is_limited_to_two_choices(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        self.assertTrue(self.cog.set_ic_rights(147, self.member.id, roster.IC_RIGHTS_AVAILABLE))
        self.assertEqual(
            self.cog.get_entry(147, self.member.id)["ic_rights_status"],
            roster.IC_RIGHTS_AVAILABLE,
        )
        self.assertTrue(self.cog.set_ic_rights(147, self.member.id, roster.IC_RIGHTS_NEEDED))
        self.assertEqual(
            self.cog.get_entry(147, self.member.id)["ic_rights_status"],
            roster.IC_RIGHTS_NEEDED,
        )
        self.assertFalse(self.cog.set_ic_rights(147, self.member.id, "arbitrary-text"))
        self.assertFalse(self.cog.set_ic_rights(147, 99999, roster.IC_RIGHTS_AVAILABLE))

    def test_role_snapshot_updates_without_creating_another_entry(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        updated_role = SimpleNamespace(id=987, name="Leitung", position=40)
        self.assertTrue(self.cog.update_role_metadata(147, updated_role))
        rows = self.cog.get_entries(147)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["team_role_name"], "Leitung")
        self.assertEqual(rows[0]["team_role_position"], 40)

    def test_entry_removal_is_scoped_to_guild_and_user(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        self.cog.create_entry(148, self.member, "Roblox_Nico2", self.role)
        self.assertTrue(self.cog.delete_entry(147, self.member.id))
        self.assertIsNone(self.cog.get_entry(147, self.member.id))
        self.assertIsNotNone(self.cog.get_entry(148, self.member.id))


if __name__ == "__main__":
    unittest.main()

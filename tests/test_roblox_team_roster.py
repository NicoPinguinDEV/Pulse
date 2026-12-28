"""Regression tests for the persistent Roblox team roster."""
import tempfile
import unittest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from cogs import roblox_team_roster as roster


class RobloxUsernameValidationTests(unittest.TestCase):
    def test_builds_paste_ready_commands_from_current_rank_and_nickname(self):
        nametag, fly = roster.notruf_hamburg_commands("walter848586", "Stv.SL ✗ Jürgen", "Stv.Serverleitung")
        self.assertEqual(nametag, "/nametag set walter848586 BORP | Jürgen | Stv.SL | OOC")
        self.assertEqual(fly, "/fly walter848586")

    def test_accepts_common_username_formats(self):
        self.assertEqual(roster.normalize_roblox_username(" Player_123 "), "Player_123")
        self.assertEqual(roster.normalize_roblox_username("Nico123"), "Nico123")

    def test_rejects_invalid_username_formats(self):
        for value in ("ab", "contains space", "name.with.dot", "@everyone", "x" * 21, "", "_Player", "Player_", "Player__123", "Player_123_456", "a" * 19 + "_a"):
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

    def test_member_must_have_a_configured_team_role(self):
        configured_role = SimpleNamespace(id=10)
        unrelated_role = SimpleNamespace(id=20)
        member = SimpleNamespace(
            bot=False,
            roles=[configured_role],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={10}):
            self.assertTrue(roster.RobloxTeamRosterCog.is_team_member(member))
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={10}):
            member.roles = [unrelated_role]
            self.assertFalse(roster.RobloxTeamRosterCog.is_team_member(member))
            member.roles = []
            self.assertFalse(roster.RobloxTeamRosterCog.is_team_member(member))

    def test_administrator_without_configured_team_role_is_not_accepted(self):
        member = SimpleNamespace(
            bot=False,
            roles=[],
            guild_permissions=SimpleNamespace(administrator=True),
        )
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value=set()):
            self.assertFalse(roster.RobloxTeamRosterCog.is_team_member(member))

    def test_bots_are_rejected_even_when_they_have_a_team_role(self):
        member = SimpleNamespace(
            bot=True,
            roles=[SimpleNamespace(id=10)],
            guild_permissions=SimpleNamespace(administrator=True),
        )
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={10}):
            self.assertFalse(roster.RobloxTeamRosterCog.is_team_member(member))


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

    def test_parallel_duplicate_registration_creates_exactly_one_entry(self):
        def register(_):
            return self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(register, range(16)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(len(self.cog.get_entries(147)), 1)

    def test_empty_list_has_a_visible_placeholder(self):
        guild = SimpleNamespace(
            id=147,
            get_role=lambda _role_id: None,
            get_member=lambda _user_id: None,
        )
        embed = self.cog.build_embed(guild)
        self.assertEqual(embed.fields[-1].name, "Noch keine Einträge")
        self.assertIn("Roblox-Namen eintragen", embed.fields[-1].value)
        self.assertTrue(any(field.name == "MITGLIEDER" and field.value == "**0**" for field in embed.fields))

    def test_embed_shows_discord_display_name_instead_of_raw_user_id(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        guild = SimpleNamespace(
            id=147,
            get_member=lambda user_id: self.member if user_id == self.member.id else None,
            get_role=lambda role_id: self.role if role_id == self.role.id else None,
        )
        with patch.object(
            roster.RobloxTeamRosterCog,
            "_configured_team_role_ids",
            return_value={self.role.id},
        ):
            embed = self.cog.build_embed(guild)

        rendered = "\n".join(
            [embed.title or "", embed.description or ""]
            + [f"{field.name}\n{field.value}" for field in embed.fields]
        )
        self.assertIn("DiscordName", rendered)
        self.assertIn("Roblox_Nico", rendered)
        self.assertNotIn(f"<@{self.member.id}>", rendered)
        self.assertNotIn(str(self.member.id), rendered)
        self.assertIsNone(embed.color)

    def test_embed_falls_back_to_saved_discord_name_when_member_is_not_cached(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        guild = SimpleNamespace(
            id=147,
            get_member=lambda _user_id: None,
            get_role=lambda role_id: self.role if role_id == self.role.id else None,
        )
        embed = self.cog.build_embed(guild)
        rendered = "\n".join(
            [f"{field.name}\n{field.value}" for field in embed.fields]
        )
        self.assertIn("DiscordName", rendered)
        self.assertNotIn(str(self.member.id), rendered)

    def test_page_change_never_pings_members_in_the_embed(self):
        import asyncio

        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        self.cog.view = roster.RobloxRosterView(self.cog)
        guild = SimpleNamespace(
            id=147,
            get_role=lambda role_id: self.role if role_id == self.role.id else None,
            get_member=lambda _user_id: None,
        )
        response = SimpleNamespace(edit_message=AsyncMock())
        interaction = SimpleNamespace(guild=guild, response=response)

        asyncio.run(self.cog._change_page(interaction, 0))

        allowed = response.edit_message.await_args.kwargs["allowed_mentions"]
        self.assertFalse(allowed.users)
        self.assertFalse(allowed.roles)
        self.assertFalse(allowed.everyone)

    def test_extension_setup_registers_the_persistent_view_with_the_bot(self):
        import asyncio

        with patch.object(roster, "ROSTER_DB_NAME", self.db_path):
            bot = SimpleNamespace(add_view=Mock(), add_cog=AsyncMock())
            asyncio.run(roster.setup(bot))

        bot.add_view.assert_called_once()
        registered_view = bot.add_view.call_args.args[0]
        self.assertIsNone(registered_view.timeout)
        bot.add_cog.assert_awaited_once()
        self.assertIs(bot.add_cog.await_args.args[0].view, registered_view)

    def test_view_is_persistent_and_component_ids_are_unique(self):
        view = roster.RobloxRosterView(self.cog)
        custom_ids = [item.custom_id for item in view.children]
        self.assertIsNone(view.timeout)
        self.assertEqual(len(custom_ids), 7)
        self.assertTrue(all(custom_ids))
        self.assertEqual(len(custom_ids), len(set(custom_ids)))
        self.assertIn("pulse_roblox_roster:ic_rights", custom_ids)
        self.assertIn("pulse_roblox_roster:remove", custom_ids)
        self.assertIn("pulse_roblox_roster:ic_commands", custom_ids)

    def test_command_selection_returns_private_copyable_blocks_for_the_selected_member(self):
        self.member.roles = [self.role]
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        guild = SimpleNamespace(id=147, get_member=lambda _: self.member, get_role=lambda _: self.role)
        self.cog.view = roster.RobloxRosterView(self.cog)
        self.cog._configure_page_buttons(guild)
        self.assertEqual(self.cog.view.commands_select.options[0].value, str(self.member.id))
        interaction = SimpleNamespace(guild=guild, user=self.member, response=SimpleNamespace(defer=AsyncMock()),
                                      followup=SimpleNamespace(send=AsyncMock()))
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={self.role.id}), patch.object(
            roster, "_role_id", side_effect=lambda role_id: role_id
        ):
            asyncio.run(self.cog._show_commands(interaction, self.member.id))
        call = interaction.followup.send.await_args
        self.assertTrue(call.kwargs["ephemeral"])
        self.assertIn("```\n/fly Roblox_Nico\n```", call.args[0])

    def test_notifies_only_the_two_ic_contacts_at_registration_and_once_per_request(self):
        self.member.roles = [self.role]
        self.cog.channel = None
        self.cog.refresh_panel = AsyncMock()
        first_id, second_id = roster.pulse_ids.IC_RIGHTS_NOTIFICATION_USER_IDS
        first = SimpleNamespace(id=first_id, bot=False, send=AsyncMock())
        second = SimpleNamespace(id=second_id, bot=False, send=AsyncMock())
        leader = SimpleNamespace(id=123, bot=False, send=AsyncMock())
        guild = SimpleNamespace(id=147, get_role=lambda _: SimpleNamespace(members=[leader]),
                                get_member={first_id: first, leader.id: leader}.get,
                                fetch_member=AsyncMock(return_value=second))
        interaction = SimpleNamespace(guild=guild, user=self.member, response=SimpleNamespace(defer=AsyncMock()),
                                      followup=SimpleNamespace(send=AsyncMock()))
        modal = roster.RobloxUsernameModal(self.cog, editing=False, current_username="Roblox_Nico")
        modal.username._value = "Roblox_Nico"
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={self.role.id}), patch.object(
            roster, "_role_id", side_effect=lambda role_id: role_id
        ):
            asyncio.run(modal.on_submit(interaction))
            asyncio.run(modal.on_submit(interaction))
            asyncio.run(self.cog._set_ic_rights(interaction, roster.IC_RIGHTS_NEEDED))
            asyncio.run(self.cog._set_ic_rights(interaction, roster.IC_RIGHTS_NEEDED))
        for contact in (first, second):
            self.assertEqual(contact.send.await_count, 2)
            self.assertIn("Neuer Eintrag", contact.send.await_args_list[0].args[0])
            self.assertIn("können jetzt vergeben", contact.send.await_args_list[1].args[0])
        self.assertEqual(guild.fetch_member.await_args_list, [unittest.mock.call(second_id)] * 2)
        leader.send.assert_not_awaited()

    def test_removing_an_ic_lock_notifies_the_ic_contacts_for_an_open_request(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        self.cog.set_ic_rights(147, self.member.id, roster.IC_RIGHTS_NEEDED)
        self.cog.refresh_panel = AsyncMock()
        self.cog._notify_ic_rights_contacts = AsyncMock()
        guild = SimpleNamespace(id=147)
        after = SimpleNamespace(id=self.member.id, guild=guild, roles=[self.role], display_name="DiscordName")
        before = SimpleNamespace(roles=[self.role, SimpleNamespace(id=roster.pulse_ids.WARN_IC_LOCK_ROLE_ID)],
                                 display_name=after.display_name)
        with patch.object(roster.RobloxTeamRosterCog, "_configured_team_role_ids", return_value={self.role.id}), patch.object(
            roster, "_role_id", side_effect=lambda role_id: role_id
        ):
            asyncio.run(self.cog.on_member_update(before, after))
        self.cog._notify_ic_rights_contacts.assert_awaited_once_with(guild, after, "Roblox_Nico")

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

    def test_list_order_recalculates_highest_role_after_position_changes(self):
        high_at_registration = SimpleNamespace(id=987, name="Teamleitung", position=30)
        lower_at_registration = SimpleNamespace(id=988, name="Moderator", position=20)
        member_with_two_roles = SimpleNamespace(
            id=12345,
            display_name="First",
            roles=[high_at_registration, lower_at_registration],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        member_with_one_role = SimpleNamespace(
            id=12346,
            display_name="Second",
            roles=[high_at_registration],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        self.cog.create_entry(147, member_with_two_roles, "Roblox_First", high_at_registration)
        self.cog.create_entry(147, member_with_one_role, "Roblox_Second", high_at_registration)

        # The previously lower role is promoted above the stored role after registration.
        lower_at_registration.position = 40
        members = {
            member_with_two_roles.id: member_with_two_roles,
            member_with_one_role.id: member_with_one_role,
        }
        roles = {
            high_at_registration.id: high_at_registration,
            lower_at_registration.id: lower_at_registration,
        }
        guild = SimpleNamespace(
            get_member=lambda user_id: members.get(user_id),
            get_role=lambda role_id: roles.get(role_id),
        )
        with patch.object(
            roster.RobloxTeamRosterCog,
            "_configured_team_role_ids",
            return_value={high_at_registration.id, lower_at_registration.id},
        ):
            ordered = self.cog._sort_entries(guild, self.cog.get_entries(147))
        self.assertEqual(
            [row["user_id"] for row in ordered],
            [member_with_two_roles.id, member_with_one_role.id],
        )

    def test_hierarchy_sync_updates_the_saved_top_role(self):
        previous_top = SimpleNamespace(id=987, name="Teamleitung", position=30)
        newly_promoted = SimpleNamespace(id=988, name="Moderator", position=20)
        member = SimpleNamespace(
            id=self.member.id,
            bot=False,
            display_name="DiscordName",
            roles=[previous_top, newly_promoted],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        self.cog.create_entry(147, member, "Roblox_Nico", previous_top)
        newly_promoted.position = 40
        guild = SimpleNamespace(
            id=147,
            get_member=lambda user_id: member if user_id == self.member.id else None,
        )
        self.cog.channel = None
        self.cog.message = None
        with patch.object(
            roster.RobloxTeamRosterCog,
            "_configured_team_role_ids",
            return_value={previous_top.id, newly_promoted.id},
        ):
            import asyncio
            asyncio.run(self.cog._sync_guild_team_roles(guild, "Test"))
        entry = self.cog.get_entry(147, self.member.id)
        self.assertEqual(entry["team_role_id"], newly_promoted.id)
        self.assertEqual(entry["team_role_name"], newly_promoted.name)

    def test_role_snapshot_updates_without_creating_another_entry(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        updated_role = SimpleNamespace(id=987, name="Leitung", position=40)
        self.assertTrue(self.cog.update_role_metadata(147, updated_role))
        rows = self.cog.get_entries(147)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["team_role_name"], "Leitung")
        self.assertEqual(rows[0]["team_role_position"], 40)

    def test_deleted_team_role_falls_back_to_the_member_next_highest_role(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        next_role = SimpleNamespace(id=988, name="Moderator", position=20)
        member = SimpleNamespace(
            id=self.member.id,
            bot=False,
            display_name="DiscordName",
            roles=[next_role],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        guild = SimpleNamespace(
            id=147,
            get_member=lambda user_id: member if user_id == self.member.id else None,
        )
        deleted_role = SimpleNamespace(id=self.role.id, guild=guild)
        self.cog.channel = None
        self.cog.message = None
        with patch.object(
            roster.RobloxTeamRosterCog,
            "_configured_team_role_ids",
            return_value={self.role.id, next_role.id},
        ):
            import asyncio
            asyncio.run(self.cog.on_guild_role_delete(deleted_role))
        entry = self.cog.get_entry(147, self.member.id)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["team_role_id"], next_role.id)
        self.assertEqual(entry["team_role_name"], next_role.name)

    def test_deleted_last_team_role_preserves_ic_rights_entry(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        self.cog.set_ic_rights(
            147, self.member.id, roster.IC_RIGHTS_AVAILABLE
        )
        member = SimpleNamespace(
            id=self.member.id,
            bot=False,
            display_name="DiscordName",
            roles=[],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        guild = SimpleNamespace(
            id=147,
            get_member=lambda user_id: member if user_id == self.member.id else None,
        )
        deleted_role = SimpleNamespace(id=self.role.id, guild=guild)
        self.cog.channel = None
        self.cog.message = None
        with patch.object(
            roster.RobloxTeamRosterCog,
            "_configured_team_role_ids",
            return_value=set(),
        ):
            import asyncio
            asyncio.run(self.cog.on_guild_role_delete(deleted_role))
        entry = self.cog.get_entry(147, self.member.id)
        self.assertIsNotNone(entry)
        self.assertIsNone(entry["team_role_id"])
        self.assertEqual(entry["team_role_name"], "Nicht mehr im Team")
        self.assertEqual(entry["ic_rights_status"], roster.IC_RIGHTS_AVAILABLE)

    def test_member_role_loss_keeps_the_roster_entry(self):
        import asyncio

        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        before = SimpleNamespace(
            roles=[self.role], display_name="DiscordName"
        )
        after = SimpleNamespace(
            id=self.member.id,
            guild=SimpleNamespace(id=147),
            roles=[],
            display_name="DiscordName",
            guild_permissions=SimpleNamespace(administrator=False),
        )
        self.cog.refresh_panel = AsyncMock()
        with patch.object(
            roster.RobloxTeamRosterCog,
            "_configured_team_role_ids",
            return_value={self.role.id},
        ):
            asyncio.run(self.cog.on_member_update(before, after))

        entry = self.cog.get_entry(147, self.member.id)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["team_role_name"], "Nicht mehr im Team")
        self.assertEqual(entry["roblox_username"], "Roblox_Nico")

    def test_member_leaving_discord_keeps_the_roster_entry(self):
        import asyncio

        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        member = SimpleNamespace(
            id=self.member.id,
            guild=SimpleNamespace(id=147),
            display_name="DiscordName",
        )
        self.cog.refresh_panel = AsyncMock()
        asyncio.run(self.cog.on_member_remove(member))

        entry = self.cog.get_entry(147, self.member.id)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["team_role_name"], "Server verlassen")

    def test_only_exact_leadership_role_is_authorized_for_removal(self):
        leader = SimpleNamespace(
            roles=[SimpleNamespace(id=1561359045238067300)],
            guild_permissions=SimpleNamespace(administrator=False),
        )
        administrator_without_leadership = SimpleNamespace(
            roles=[],
            guild_permissions=SimpleNamespace(administrator=True),
        )
        ordinary_member = SimpleNamespace(roles=[])

        self.assertTrue(roster.RobloxTeamRosterCog.is_leadership_member(leader))
        self.assertFalse(
            roster.RobloxTeamRosterCog.is_leadership_member(
                administrator_without_leadership
            )
        )
        self.assertFalse(
            roster.RobloxTeamRosterCog.is_leadership_member(ordinary_member)
        )

    def test_removal_select_rechecks_leadership_before_deleting(self):
        import asyncio

        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        entry = self.cog.get_entry(147, self.member.id)
        view = roster.RobloxRosterRemovalView(self.cog, 147, [entry])
        selector = view.children[0]
        selector._values = [str(self.member.id)]

        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=147),
            user=SimpleNamespace(roles=[]),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        asyncio.run(selector.callback(interaction))

        interaction.response.send_message.assert_awaited_once()
        self.assertIsNotNone(self.cog.get_entry(147, self.member.id))

    def test_leadership_can_remove_selected_roster_entry(self):
        import asyncio

        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        entry = self.cog.get_entry(147, self.member.id)
        view = roster.RobloxRosterRemovalView(self.cog, 147, [entry])
        selector = view.children[0]
        selector._values = [str(self.member.id)]

        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=147),
            user=SimpleNamespace(
                roles=[SimpleNamespace(id=1561359045238067300)]
            ),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        self.cog.refresh_panel = AsyncMock()
        asyncio.run(selector.callback(interaction))

        self.assertIsNone(self.cog.get_entry(147, self.member.id))
        self.cog.refresh_panel.assert_awaited_once()
        interaction.followup.send.assert_awaited_once()

    def test_entry_removal_is_scoped_to_guild_and_user(self):
        self.cog.create_entry(147, self.member, "Roblox_Nico", self.role)
        self.cog.create_entry(148, self.member, "Roblox_Nico2", self.role)
        self.assertTrue(self.cog.delete_entry(147, self.member.id))
        self.assertIsNone(self.cog.get_entry(147, self.member.id))
        self.assertIsNotNone(self.cog.get_entry(148, self.member.id))


if __name__ == "__main__":
    unittest.main()

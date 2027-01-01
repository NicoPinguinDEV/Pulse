import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from pulse_hire_roles import RoleBundleError, apply_rank_bundle, manual_hire_role_ids
from tests.test_manual_hire_roles import Role


class TeamRankBundleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.previous_rank = Role(11, "Supporter", 10)
        self.target_rank = Role(12, "Teamleitung", 25)
        old_ids = manual_hire_role_ids("Supporter")
        new_ids = manual_hire_role_ids("Teamleitung")
        self.roles = {rid: Role(rid, str(rid), 7) for rid in set(old_ids + new_ids)}
        self.roles[self.previous_rank.id] = self.previous_rank
        self.roles[self.target_rank.id] = self.target_rank
        for role in self.roles.values():
            role.permissions = discord.Permissions.none()
        self.unrelated = Role(71, "Event-Gast", 2)
        self.member = SimpleNamespace(
            id=90, bot=False, top_role=self.previous_rank, roles=[
                self.previous_rank, *(self.roles[rid] for rid in old_ids), self.unrelated
            ], edit=AsyncMock(), guild_permissions=discord.Permissions.none(),
        )
        self.actor = SimpleNamespace(top_role=Role(75, "Leitung", 40), roles=[],
                                     guild_permissions=discord.Permissions(manage_roles=True))
        self.guild = SimpleNamespace(
            id=10, owner_id=101, get_role=self.roles.get,
            me=SimpleNamespace(guild_permissions=discord.Permissions(manage_roles=True), top_role=Role(76, "Pulse", 50)),
        )
        self.rank_ids = [11, 12]

    async def apply(self, target):
        return await apply_rank_bundle(self.guild, self.member, target, self.rank_ids,
                                       reason="Test", actor=self.actor, config={})

    async def test_promotion_replaces_rank_and_levels_in_one_update(self):
        self.assertTrue(await self.apply(self.target_rank))
        self.member.edit.assert_awaited_once()
        desired = self.member.edit.await_args.kwargs["roles"]
        self.assertEqual({role.id for role in desired}, {12, 71, *manual_hire_role_ids("Teamleitung")})

    async def test_missing_level_never_changes_roles(self):
        del self.roles[manual_hire_role_ids("Teamleitung")[-1]]
        with self.assertRaisesRegex(RoleBundleError, "fehlt"):
            await self.apply(self.target_rank)
        self.member.edit.assert_not_awaited()

    async def test_bundled_permissions_cannot_escalate_actor_privileges(self):
        self.roles[manual_hire_role_ids("Teamleitung")[-1]].permissions = discord.Permissions(ban_members=True)
        with self.assertRaisesRegex(RoleBundleError, "zusätzliche Rechte"):
            await self.apply(self.target_rank)
        self.member.edit.assert_not_awaited()

    async def test_removing_last_rank_removes_team_membership_and_levels(self):
        self.assertTrue(await self.apply(None))
        self.assertEqual(self.member.edit.await_args.kwargs["roles"], [self.unrelated])

    async def test_server_without_bochum_bundle_keeps_its_rank_workflow(self):
        self.guild.get_role = {11: self.previous_rank, 12: self.target_rank}.get
        self.assertFalse(await self.apply(self.target_rank))
        self.member.edit.assert_not_awaited()

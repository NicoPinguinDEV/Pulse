"""Deterministic team membership and level roles for BOCHUM RP ranks.

The selected configured rank is assigned by the dashboard. This module returns only
the additional team-membership, position-level and four-tier group roles. Those
additional roles must never be added to the configured rank list used for permissions.
"""
from __future__ import annotations

import pulse_ids
from pulse_team_roles import canonical_team_role_name


_LEVEL_BY_ROLE = {
    "Founder": "owner_team",
    "Rechte Hand": "rechte_hand",
    "Owner": "owner_team",
    "Co.Owner": "owner_team",
    "Projektleitung": "projektleitung",
    "Stv.Projektleitung": "projektleitung",
    "Serverleitung": "serverleitung",
    "Stv.Serverleitung": "serverleitung",
    "Management": "management",
    "Stv.Management": "management",
    "Teamleitung": "teamleitung",
    "Stv.Teamleitung": "teamleitung",
    "Ausbilder": "ausbilder",
    "Fraktionsverwaltung": "fraktionsverwaltung",
    "Eventleitung": "eventleitung",
    "Sr.Admin": "admin",
    "Admin": "admin",
    "Jr.Admin": "admin",
    "Sr.Moderator": "moderation",
    "Moderator": "moderation",
    "Jr.Moderator": "moderation",
    "Sr.Supporter": "supporter",
    "Supporter": "supporter",
    "Test Supporter": "supporter",
}

_GROUP_BY_ROLE = {
    **dict.fromkeys(("Founder", "Rechte Hand", "Owner", "Co.Owner"), "fuehrungsebene"),
    **dict.fromkeys(("Projektleitung", "Stv.Projektleitung", "Serverleitung", "Stv.Serverleitung"), "leitungsebene"),
    **dict.fromkeys(
        ("Management", "Stv.Management", "Teamleitung", "Stv.Teamleitung", "Ausbilder",
         "Fraktionsverwaltung", "Eventleitung"),
        "high_team",
    ),
    **dict.fromkeys(
        ("Sr.Admin", "Admin", "Jr.Admin", "Sr.Moderator", "Moderator", "Jr.Moderator",
         "Sr.Supporter", "Supporter", "Test Supporter"),
        "low_team",
    ),
}


def manual_hire_role_ids(role_name: object) -> tuple[int, ...]:
    """Return (team-member, position-level, group-level) role IDs for an active rank.

    Unknown or retired role names fail closed with an empty tuple.
    """
    canonical = canonical_team_role_name(role_name)
    if canonical is None:
        return ()

    level_key = _LEVEL_BY_ROLE.get(canonical)
    group_key = _GROUP_BY_ROLE.get(canonical)
    level_id = pulse_ids.TEAM_HIRE_LEVEL_ROLE_IDS.get(level_key)
    group_id = pulse_ids.TEAM_HIRE_GROUP_ROLE_IDS.get(group_key)
    if not level_id or not group_id or not pulse_ids.TEAM_MEMBER_ROLE_ID:
        return ()

    return tuple(dict.fromkeys((
        int(pulse_ids.TEAM_MEMBER_ROLE_ID),
        int(level_id),
        int(group_id),
    )))


class RoleBundleError(ValueError):
    """The configured team/level roles cannot safely be applied."""


def plan_team_rank_roles(guild, member, new_rank, rank_ids, *, actor=None,
                         actor_is_admin=False, remove_ids=(), config=None):
    """Return one complete Discord role update for a mapped rank.

    Custom ranks without a Pulse mapping retain their existing workflow. With
    no target rank, remove the membership bundle along with all team ranks.
    """
    from webserver import load_config, resolve_backup_role_id

    desired_ids = manual_hire_role_ids(getattr(new_rank, "name", None))
    if new_rank is not None and not desired_ids:
        return None

    configured = set(map(int, rank_ids))
    config = config if isinstance(config, dict) else load_config()
    bundle_ids = {pulse_ids.TEAM_MEMBER_ROLE_ID, *pulse_ids.TEAM_HIRE_LEVEL_ROLE_IDS.values(),
                  *pulse_ids.TEAM_HIRE_GROUP_ROLE_IDS.values()}
    resolved_ids = {role_id: resolve_backup_role_id(role_id, config) for role_id in bundle_ids}
    managed_ids = bundle_ids | set(resolved_ids.values())
    # Other Discord servers can have a rank named "Moderator" without adopting these role IDs.
    if guild.id != pulse_ids.GUILD_ID and not any(guild.get_role(rid) for rid in managed_ids):
        return None
    current = {r.id: r for r in member.roles}
    if new_rank is None and not current.keys() & managed_ids:
        return None
    removals = configured | managed_ids | set(remove_ids)
    desired = {rid: r for rid, r in current.items() if rid not in removals and not r.is_default()}
    if new_rank is not None:
        desired[new_rank.id] = new_rank
        for role_id in desired_ids:
            resolved = resolved_ids[role_id]
            role = guild.get_role(resolved)
            if role is None:
                raise RoleBundleError(f"Team-/Ebenenrolle {resolved} fehlt. Bitte die Rollenkonfiguration prüfen.")
            if role.id in configured:
                raise RoleBundleError(f"{role.name} ist zugleich als Rangrolle konfiguriert. Bitte die Zuordnung prüfen.")
            desired[role.id] = role

    bot = guild.me
    if not bot or not bot.guild_permissions.manage_roles or member.top_role.position >= bot.top_role.position:
        raise RoleBundleError("Pulse benötigt Rollenrechte und muss in der Hierarchie über dem Mitglied stehen.")
    if member.id == guild.owner_id or member.bot:
        raise RoleBundleError("Dieses Mitglied kann nicht über einen Rangwechsel bearbeitet werden.")
    changed = (current.keys() ^ desired.keys()) - {guild.id}
    for role_id in changed:
        role = desired.get(role_id) or current[role_id]
        if role.managed or role.is_default() or role.position >= bot.top_role.position:
            raise RoleBundleError(f"Pulse kann die Rolle {role.name} wegen der Hierarchie nicht ändern.")
        if role_id not in desired or actor_is_admin:
            continue
        if role.permissions.administrator:
            raise RoleBundleError(f"Nur Admins dürfen die Rolle {role.name} vergeben.")
        if role_id in managed_ids:
            grantor = actor if actor is not None else member
            if role.permissions.value & ~grantor.guild_permissions.value:
                raise RoleBundleError(f"Die Rolle {role.name} enthält zusätzliche Rechte und kann nicht vergeben werden.")
            if actor is not None and role.position >= actor.top_role.position and role not in actor.roles:
                raise RoleBundleError(f"Die Ebenenrolle {role.name} liegt außerhalb deiner Rollen-Hierarchie.")
    return list(desired.values())


async def apply_rank_bundle(guild, member, new_rank, rank_ids, *, reason, **options) -> bool:
    """Apply the mapped rank and its bundle together, or leave a custom rank to its caller."""
    roles = plan_team_rank_roles(guild, member, new_rank, rank_ids, **options)
    if roles is None:
        return False
    await member.edit(roles=roles, reason=reason[:512])
    return True

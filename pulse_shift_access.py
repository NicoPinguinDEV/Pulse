"""Authorization for ending another member's active shift."""

from pulse_ids import TEAM_HIRE_GROUP_ROLE_IDS


_SHIFT_LEADERSHIP_ROLES = {
    TEAM_HIRE_GROUP_ROLE_IDS["leitungsebene"],
    TEAM_HIRE_GROUP_ROLE_IDS["fuehrungsebene"],
}


def has_shift_leadership_role(member) -> bool:
    return any(role.id in _SHIFT_LEADERSHIP_ROLES for role in getattr(member, "roles", ()))


def can_manage_member_shifts(ctx) -> bool:
    return bool(ctx.perms.get("can_promote") or ctx.perms.get("is_admin") or has_shift_leadership_role(ctx.member))


def can_end_member_shift(ctx, target) -> bool:
    actor = ctx.member
    if actor is None or target is None or target.bot or actor.id == target.id:
        return False
    has_leadership_role = has_shift_leadership_role(actor)
    if ctx.perms.get("is_admin") and not has_leadership_role:
        return True
    if not (has_leadership_role or ctx.perms.get("can_promote")):
        return False

    rank_ids = {int(value) for value in (ctx.config.get("team_role_ids") or ()) if str(value).isdigit()}
    rank_ids -= _SHIFT_LEADERSHIP_ROLES
    actor_rank = max((role.position for role in actor.roles if role.id in rank_ids), default=None)
    target_rank = max((role.position for role in target.roles if role.id in rank_ids), default=None)
    # Shared group roles and unrelated Discord roles do not indicate someone's team rank.
    return actor_rank is not None and target_rank is not None and actor_rank > target_rank

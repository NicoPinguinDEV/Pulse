"""A-03: one place that computes dashboard permissions – with the origin of every permission.

Rules (deny by default):
* Server owner and Discord administrators: every permission, `is_admin`.
* Otherwise permissions come **only** from configured team roles (`config["team_role_ids"]`):
  - `config["permissions"][role_id]` of a team role,
  - a team role that was never configured: only `can_view_dashboard` (E-4 – analytics only explicitly),
  - dashboard profiles (`config["dashboard_roles"]`) mapped to one of the member's team roles.
  A role that is not (or no longer) a team role grants nothing, even if it still has an entry in
  `config["permissions"]` – before A-03 the extra Pulse permissions ignored that rule.
* Inheritances live only here (`INHERITED`).
Dashboard profiles never change Discord roles or `is_admin`.
"""
from __future__ import annotations

from pulse_team_roles import canonical_team_role_name

BASE_KEYS = (
    "can_view_dashboard", "can_warn", "can_promote", "can_add_notes",
    "can_manage_tickets", "can_manage_applications", "can_manage_tasks",
    "can_manage_training", "can_manage_wiki", "can_view_analytics",
)
EXTRA_KEYS = (
    "can_manage_announcements", "can_manage_handover", "can_manage_promotions", "can_view_team_status",
    "can_manage_checkins", "can_moderate_kicks", "can_moderate_bans", "can_moderate_bolo",
    # Server Control Center (Deploy, Neustart, Rollback, Container-Logs): never granted implicitly – only
    # server owner/Discord administrators or an explicit team-role/profile setting.
    "can_manage_server",
)
ALL_KEYS = BASE_KEYS + EXTRA_KEYS
DEFAULT_UNCONFIGURED_TEAM_ROLE = ("can_view_dashboard",)  # E-4
# Leadership (can_promote) also manages these – the single place for implicit inheritance.
INHERITED = {"can_promote": ("can_manage_applications", "can_manage_tickets", "can_manage_announcements",
                             "can_manage_promotions")}


def _ids(values) -> set[int]:
    return {int(v) for v in (values or []) if str(v).isdigit()}


def permission_grants(guild, member, config: dict) -> dict:
    """{"is_admin": bool, "grants": {permission: [origin, ...]}} for one member (None → nothing)."""
    result = {"is_admin": False, "grants": {}}
    if member is None:
        return result
    grants: dict[str, list[str]] = {}

    def grant(key, origin):
        grants.setdefault(key, [])
        if origin not in grants[key]:
            grants[key].append(origin)

    if member.id == getattr(guild, "owner_id", None) or getattr(getattr(member, "guild_permissions", None), "administrator", False):
        result["is_admin"] = True
        for key in ALL_KEYS:
            grant(key, "Serverinhaber/Administrator")
        result["grants"] = grants
        return result

    team_ids = _ids(config.get("team_role_ids", []))
    configured = config.get("permissions", {}) or {}
    member_roles = list(getattr(member, "roles", []) or [])
    for role in member_roles:
        if role.id not in team_ids:
            continue  # deny by default: only team roles grant dashboard permissions
        role_perms = configured.get(str(role.id))
        name = getattr(role, "name", str(role.id))
        if role_perms is None:
            for key in DEFAULT_UNCONFIGURED_TEAM_ROLE:
                grant(key, f"Teamrolle {name} (Standard, nie konfiguriert)")
            continue
        for key in ALL_KEYS:
            if isinstance(role_perms, dict) and role_perms.get(key):
                grant(key, f"Teamrolle {name}")

    member_role_ids = {int(role.id) for role in member_roles}
    for profile_id, profile in (config.get("dashboard_roles", {}) or {}).items():
        if not isinstance(profile, dict):
            continue
        if not (_ids(profile.get("discord_role_ids", [])) & member_role_ids & team_ids):
            continue
        profile_perms = profile.get("permissions", {}) or {}
        for key in ALL_KEYS:
            if profile_perms.get(key):
                grant(key, f"Dashboard-Profil {profile.get('name') or profile_id}")

    for source, inherited in INHERITED.items():
        if source in grants:
            for key in inherited:
                grant(key, f"geerbt von {source}")
    result["grants"] = grants
    return result


def compute(guild, user_id, config: dict) -> tuple[dict, object]:
    """Same contract as the former webserver.compute_perms: ({key: bool, ..., "is_admin": bool}, member)."""
    try:
        member = guild.get_member(int(user_id))
    except Exception:
        member = None
    info = permission_grants(guild, member, config)
    perms = {key: key in info["grants"] for key in ALL_KEYS}
    perms["is_admin"] = info["is_admin"]
    # Fraktionsverwaltung is a dedicated current team role. Resolve by its decorated
    # role name so replacing the Discord role ID does not break access.
    # Every /factions route checks pulse_factions.can_manage again.
    perms["can_manage_factions"] = info["is_admin"] or any(
        canonical_team_role_name(getattr(role, "name", "")) == "Fraktionsverwaltung"
        for role in getattr(member, "roles", None) or []
    )
    return perms, member


def explain(guild, user_id, config: dict) -> dict:
    """For "Wer darf was?" (F-01): every permission with its origins (empty list = not granted)."""
    try:
        member = guild.get_member(int(user_id))
    except Exception:
        member = None
    info = permission_grants(guild, member, config)
    return {"is_admin": info["is_admin"], "member": member is not None,
            "permissions": {key: info["grants"].get(key, []) for key in ALL_KEYS}}


# Dashboard action requirements shared by the web adapters.
ACTION_PERMS = {
    "promote": "can_promote", "demote": "can_promote", "team_kick": "can_promote", "hire": "can_promote",
    "warn_with_proof": "can_manage_team_warnings", "remove_warn": "can_manage_team_warnings", "add_note": "can_add_notes",
    "submit_loa": "can_view_dashboard", "cancel_loa": "can_view_dashboard",
    "vote_app": "can_view_dashboard", "decide_app": "can_manage_applications",
    "meeting_rsvp": "can_view_dashboard", "add_meeting_topic": "can_view_dashboard",
    "delete_meeting_topic": "can_view_dashboard", "set_meeting_info": "can_promote",
    "reset_support_case_period": "can_promote",
    "save_role_permissions": "admin", "set_weekly_goal": "admin", "save_team_roles": "admin",
    "save_dashboard_role": "admin", "delete_dashboard_role": "admin",
}


def dashboard_action_requirement(action: str, requirements=None) -> str | None:
    """Return the required permission, or None for an unknown action."""
    return (ACTION_PERMS if requirements is None else requirements).get(action)


def authorize_dashboard_action(action, request, session, authenticate, requirements=None):
    """Apply the same action policy before dispatching any protected action."""
    from fastapi import HTTPException

    required = dashboard_action_requirement(action, requirements)
    if required is None:
        raise HTTPException(status_code=400, detail="Unbekannte Aktion.")
    return authenticate(request, session, perm=None if required == "admin" else required, admin=required == "admin")

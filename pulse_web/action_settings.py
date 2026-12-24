"""Dashboard settings action handlers."""

async def handle_settings_actions(action, actor, actor_id, can_add_notes, can_manage_applications, can_manage_tasks, can_manage_tickets, can_manage_training, can_manage_wiki, can_promote, can_view_analytics, can_view_dashboard, can_warn, config, dashboard_discord_role_ids, dashboard_role_id, dashboard_role_name, guild, role_id, team_role_ids, team_roles, weekly_goal):
    import webserver as ws

    if action == "save_dashboard_role":
        name = (dashboard_role_name or "").strip()[:40]
        if not name:
            return ws.back("/settings", "Bitte gib einen Namen für das Dashboard-Profil an.", False)

        profiles = config.setdefault("dashboard_roles", {})
        profile_key = (dashboard_role_id or "").strip()
        if profile_key and profile_key not in profiles:
            return ws.back("/settings", "Dieses Dashboard-Profil wurde nicht gefunden. Bitte lade die Einstellungen neu.", False)
        if any(
            str(existing_key) != profile_key and isinstance(existing, dict)
            and str(existing.get("name", "")).casefold() == name.casefold()
            for existing_key, existing in profiles.items()
        ):
            return ws.back("/settings", "Es gibt bereits ein Dashboard-Profil mit diesem Namen.", False)
        if not profile_key:
            if len(profiles) >= 50:
                return ws.back("/settings", "Es können maximal 50 Dashboard-Profile angelegt werden.", False)
            profile_key = f"dash_{ws.uuid.uuid4().hex[:10]}"

        allowed_role_ids = {int(value) for value in config.get("team_role_ids", []) if str(value).isdigit()}
        selected_ids = {int(value) for value in dashboard_discord_role_ids}
        if selected_ids - allowed_role_ids:
            return ws.back("/settings", "Dashboard-Profile dürfen nur vorhandene, konfigurierte Discord-Teamrollen verwenden.", False)
        valid_role_ids = []
        for selected_id in sorted(selected_ids):
            role = guild.get_role(selected_id)
            if role and not role.managed and not role.is_default():
                valid_role_ids.append(role.id)

        profile_permissions = {
            "can_view_dashboard": can_view_dashboard, "can_warn": can_warn,
            "can_promote": can_promote, "can_add_notes": can_add_notes,
            "can_manage_tickets": can_manage_tickets, "can_manage_applications": can_manage_applications,
            "can_manage_tasks": can_manage_tasks, "can_manage_training": can_manage_training,
            "can_manage_wiki": can_manage_wiki, "can_view_analytics": can_view_analytics,
        }
        profiles[profile_key] = {
            "name": name,
            "permissions": profile_permissions,
            "discord_role_ids": valid_role_ids,
        }
        ws.save_json(ws.CONFIG_FILE, config)
        enabled = ", ".join(label for key, label in ws.DASHBOARD_PERMISSION_LABELS if profile_permissions.get(key)) or "keine Rechte"
        ws.log_audit(actor, actor_id, "Dashboard-Profil gespeichert", f"{name} ({profile_key}) · {enabled}")
        return ws.back("/settings", f"Dashboard-Profil „{name}“ gespeichert.")

    if action == "delete_dashboard_role":
        profile_key = (dashboard_role_id or "").strip()
        profiles = config.setdefault("dashboard_roles", {})
        if not profile_key or profile_key not in profiles:
            return ws.back("/settings", "Dieses Dashboard-Profil wurde nicht gefunden.", False)
        profile_value = profiles[profile_key]
        profile_name = str(profile_value.get("name") or profile_key) if isinstance(profile_value, dict) else profile_key
        del profiles[profile_key]
        ws.save_json(ws.CONFIG_FILE, config)
        ws.log_audit(actor, actor_id, "Dashboard-Profil gelöscht", f"{profile_name} ({profile_key}); Discord-Teamrollen-Zuordnungen entfernt")
        return ws.back("/settings", f"Digitales Dashboard-Profil „{profile_name}“ wurde gelöscht.")

    # ---------- Einstellungen (nur Admins) ----------
    if action == "save_role_permissions":
        if role_id not in team_role_ids:
            return ws.back("/settings", "Diese Rolle ist keine Team-Rolle.", False)
        config["permissions"][str(role_id)] = {
            "can_view_dashboard": can_view_dashboard, "can_warn": can_warn,
            "can_promote": can_promote, "can_add_notes": can_add_notes,
            "can_manage_tickets": can_manage_tickets, "can_manage_applications": can_manage_applications,
            "can_manage_tasks": can_manage_tasks, "can_manage_training": can_manage_training,
            "can_manage_wiki": can_manage_wiki, "can_view_analytics": can_view_analytics,
        }
        ws.save_json(ws.CONFIG_FILE, config)
        ws.log_audit(actor, actor_id, "Rechte Gespeichert", f"Rolle {role_id}")
        return ws.back("/settings", "Rechte gespeichert.")

    if action == "set_weekly_goal":
        if weekly_goal is None or not (0 < weekly_goal <= 100):
            return ws.back("/settings", "Bitte einen Wert zwischen 0,5 und 100 angeben.", False)
        config["weekly_goal_hours"] = round(weekly_goal, 1)
        ws.save_json(ws.CONFIG_FILE, config)
        ws.log_audit(actor, actor_id, "Wochenziel Geändert", f"{weekly_goal:g}h")
        return ws.back("/settings", "Wochenziel gespeichert.")

    if action == "save_team_roles":
        valid = [guild.get_role(r) for r in team_roles]
        valid = sorted((r for r in valid if r), key=lambda r: r.position)
        config["team_role_ids"] = [r.id for r in valid]
        ws.save_json(ws.CONFIG_FILE, config)
        ws.log_audit(actor, actor_id, "Team-Rollen Geändert", ", ".join(r.name for r in valid) or "keine")
        return ws.back("/settings", f"{len(valid)} Team-Rollen gespeichert.")
    return None

"""Legacy dashboard warning operations: warning roles. """

from pulse_web._compat import bind_legacy_namespace as _bind_legacy_namespace
_bind_legacy_namespace(globals())
del _bind_legacy_namespace

async def cleanup_expired_warn_restrictions(guild, config: dict | None = None):
    """Entfernt abgelaufene Warn-Folgerollen. Läuft auch nach Neustarts weiter."""
    team_db = load_json(DATA_FILE, {})
    if not isinstance(team_db, dict):
        return {"checked": 0, "removed": 0, "failed": 0}

    result = {"checked": 0, "removed": 0, "failed": 0}
    changed = False
    current = now_de()
    # (user_id, index, warn id from the file, reason, removed restrictions) – applied to a fresh copy at the end
    removals = []

    for user_id, entry in team_db.items():
        if not isinstance(entry, dict):
            continue
        for index, warn in enumerate(entry.get("warns_list", []) or []):
            if not isinstance(warn, dict):
                continue
            temp_roles = (warn.get("consequences") or {}).get("temporary_roles", [])
            if not isinstance(temp_roles, list):
                continue

            keep = []
            for restriction in temp_roles:
                if not isinstance(restriction, dict):
                    keep.append(restriction)
                    result["failed"] += 1
                    continue
                try:
                    expires = parse_dt(str(restriction.get("expires_at") or ""))
                except Exception:
                    keep.append(restriction)
                    continue

                warn_is_active = (
                    bool(warn.get("active", True))
                    and not warn.get("revoked_at")
                    and not warning_is_expired(warn, current)
                )
                if warn_is_active and current < expires:
                    keep.append(restriction)
                    continue

                # Keep all warning-related punishment roles while any other
                # team warning remains active. Keep this expiry record as well so
                # the role is removed automatically once the final warning ends.
                result["checked"] += 1
                another_active_source = any(
                    other is not warn
                    and isinstance(other, dict)
                    and other.get("active", True)
                    and not other.get("revoked_at")
                    and not warning_is_expired(other, current)
                    for other in (entry.get("warns_list", []) or [])
                )
                if another_active_source:
                    keep.append(restriction)
                    continue

                try:
                    role_id = int(restriction.get("role_id") or 0)
                except (TypeError, ValueError):
                    keep.append(restriction)
                    result["failed"] += 1
                    continue
                if role_id <= 0:
                    keep.append(restriction)
                    result["failed"] += 1
                    continue

                member = guild.get_member(int(user_id)) if guild else None
                role = guild.get_role(role_id) if guild else None

                if not member or not role:
                    result["removed"] += 1
                    continue

                if guild.me and (not guild.me.guild_permissions.manage_roles or role.position >= guild.me.top_role.position):
                    keep.append(restriction)
                    result["failed"] += 1
                    continue

                try:
                    if role in member.roles:
                        await member.remove_roles(
                            role,
                            reason=f"Warn-Folge abgelaufen · {restriction.get('label') or role.name}"
                        )
                    result["removed"] += 1
                except discord.Forbidden:
                    keep.append(restriction)
                    result["failed"] += 1
                except Exception:
                    keep.append(restriction)
                    result["failed"] += 1

            removed = [r for r in temp_roles if not any(r is k for k in keep)]
            if removed:
                removals.append((user_id, index, warn.get("id"), warn.get("reason"), removed))
                changed = True

    if changed:
        # remove_roles() was awaited above, possibly for many members: apply only the removed expiry records to a
        # fresh copy, so warnings, notes or new consequences saved meanwhile by other handlers are not overwritten.
        with _io_lock:
            _apply_warn_restriction_removals(removals)
    return result


def _apply_warn_restriction_removals(removals) -> None:
    """K-04 for cleanup_expired_warn_restrictions: remove only the expired records from the current file.
    Warnings are matched by their stored id, or (no id yet) by position and reason; a warning that changed
    meanwhile is skipped and decided again on the next run."""
    fresh = load_json(DATA_FILE, {})
    if not isinstance(fresh, dict):
        return
    touched = set()
    for user_id, index, warn_id, reason, removed in removals:
        fresh_entry = fresh.get(user_id)
        warns = (fresh_entry.get("warns_list") or []) if isinstance(fresh_entry, dict) else []
        target = next((w for w in warns if isinstance(w, dict) and warn_id and w.get("id") == warn_id), None)
        if target is None and not warn_id and index < len(warns):
            candidate = warns[index]
            if isinstance(candidate, dict) and not candidate.get("id") and candidate.get("reason") == reason:
                target = candidate
        if target is None:
            continue  # warning removed or changed meanwhile – the next run decides again
        consequences = target.setdefault("consequences", {})
        roles = consequences.get("temporary_roles")
        if isinstance(roles, list):
            consequences["temporary_roles"] = [r for r in roles if r not in removed]
            touched.add(user_id)
    for user_id in touched:
        normalize_warns(fresh[user_id])
    if touched:
        save_json(DATA_FILE, fresh)

async def sync_warn_roles(guild, member, count: int, config: dict | None = None):
    """Synchronisiert exakt eine Warn-Rolle 1-5 und gibt einen Diagnosebericht zurück."""
    report = {"ok": True, "count": max(0, min(int(count or 0), 5)), "role": None, "message": "Warn-Rollen synchronisiert."}
    if not (SYNC_WARN_ROLES and guild and member):
        report["message"] = "Warn-Rollen-Synchronisierung deaktiviert."
        return report

    ids = get_warn_role_ids(config)
    target_level = report["count"] if report["count"] > 0 else None
    target_role = guild.get_role(ids[target_level]) if target_level else None
    if target_level and not target_role:
        report.update(ok=False, message=f"Warn-Rolle {target_level} ({ids[target_level]}) wurde nicht gefunden.")
        return report

    health = {row["level"]: row for row in warning_role_health(guild, config)}

    # Erst alle betroffenen Rollen prüfen, dann erst Discord verändern.
    # So entsteht bei einer falsch positionierten alten Warnrolle kein Zwischenzustand
    # mit zwei Warnstufen gleichzeitig.
    if target_level:
        target_health = health.get(target_level)
        if not target_health or not target_health["ok"]:
            detail = target_health["detail"] if target_health else "Warnrolle nicht konfiguriert"
            report.update(ok=False, message=f"Warn-Rolle {target_level}: {detail}.")
            return report

    for level in sorted(ids):
        role = guild.get_role(ids[level])
        if role and role in member.roles and level != target_level:
            current_health = health.get(level)
            if not current_health or not current_health["ok"]:
                detail = current_health["detail"] if current_health else "Warnrolle nicht verwaltbar"
                report.update(ok=False, message=f"Warn-Rolle {level}: {detail}.")
                return report

    try:
        for level in sorted(ids):
            role = guild.get_role(ids[level])
            if not role:
                continue
            if level == target_level:
                if role not in member.roles:
                    await member.add_roles(role, reason=f"Warn-System (Dashboard) · Stufe {level}")
                report["role"] = role
            elif role in member.roles:
                await member.remove_roles(role, reason="Warn-System (Dashboard) · alte Stufe entfernen")
        return report
    except discord.Forbidden:
        report.update(ok=False, message="Discord verweigert die Rollenänderung. Prüfe Bot-Rolle und Manage-Roles-Recht.")
        return report
    except Exception as exc:
        print(f"Warn-Rolle konnte nicht angepasst werden: {exc}")
        report.update(ok=False, message=f"Technischer Fehler bei der Warn-Rolle: {exc}")
        return report

async def reconcile_warning_roles(guild, config: dict | None = None) -> dict:
    """Bringt alle Teammitglieder auf den korrekten Warnrollen-Stand."""
    result = {"checked": 0, "updated": 0, "failed": 0, "errors": []}
    if not SYNC_WARN_ROLES:
        result["message"] = "Warn-Rollen-Synchronisierung ist deaktiviert."
        return result
    if not guild:
        result["errors"].append("Guild nicht verfügbar")
        return result
    team_role_ids = {int(x) for x in (config or load_config()).get("team_role_ids", [])}
    warn_role_ids = set(get_warn_role_ids(config).values())
    team_db = load_json(DATA_FILE, {})
    for member in guild.members:
        if member.bot:
            continue
        is_team = any(r.id in team_role_ids for r in member.roles)
        has_warn_role = any(r.id in warn_role_ids for r in member.roles)
        if not is_team and not has_warn_role:
            continue

        entry = team_db.get(str(member.id), {})
        # Warnrollen richten sich nach aktiven Warnungen, auch wenn Warn 5 bereits
        # die Teamrollen entfernt hat. Dadurch bleibt die Warnstufe nachvollziehbar.
        count = len(active_warns(entry)) if isinstance(entry, dict) else 0
        report = await sync_warn_roles(guild, member, count, config)
        result["checked"] += 1
        if report.get("ok"):
            result["updated"] += 1
        else:
            result["failed"] += 1
            if len(result["errors"]) < 10:
                result["errors"].append(f"{member.display_name}: {report.get('message')}")
    return result

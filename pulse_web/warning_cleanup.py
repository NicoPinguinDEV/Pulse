"""Legacy dashboard warning operations: warning cleanup. """

import webserver as ws

async def restore_expired_warn_sanctions(guild, member, entry: dict, config: dict | None = None) -> dict:
    """Reverse temporary warning sanctions once no active team warnings remain.

    A Warn-5 Team-Kick is permanent; only temporary role restrictions/downranks
    can be reversed automatically. Re-hiring always requires an explicit manager action.
    """
    result = {"restored": [], "failed": [], "changed": False}
    if not guild or not member or ws.active_warns(entry):
        return result

    cfg = config or ws.load_config()
    team_role_ids = {
        int(role_id) for role_id in (cfg.get("team_role_ids") or [])
        if str(role_id).isdigit()
    }
    current_team_ids = {role.id for role in member.roles if role.id in team_role_ids}
    warnings = entry.get("warns_list", []) or []
    permanent_test_kick = any(
        isinstance(item, dict)
        and bool((item.get("consequences") or {}).get("test_supporter_team_kick"))
        for item in warnings
    )
    # Treat older Warn-5 kicks as permanent too; pre-7.14.3 records could otherwise
    # automatically restore a team rank when the last warning expired.
    permanent_team_kick = any(
        isinstance(item, dict)
        and (item.get("consequences") or {}).get("team_kick_applied")
        and not (item.get("consequences") or {}).get("team_kick_reverted_at")
        for item in warnings
    )
    if permanent_team_kick:
        stamp = ws.now_de().isoformat(timespec="seconds")
        for item in warnings:
            if not isinstance(item, dict):
                continue
            item_consequences = item.get("consequences") or {}
            if item_consequences.get("team_kick_applied") and not item_consequences.get("team_kick_reverted_at"):
                needs_marker = (
                    not item_consequences.get("team_kick_permanent")
                    or not item_consequences.get("team_kick_restore_skipped_at")
                )
                item_consequences["team_kick_permanent"] = True
                item_consequences.setdefault("team_kick_restore_skipped_at", stamp)
                if needs_marker:
                    result["changed"] = True

    manual_team_override = bool(current_team_ids) and any(
        isinstance(item, dict)
        and (item.get("consequences") or {}).get("team_kick_applied")
        and not (item.get("consequences") or {}).get("team_kick_reverted_at")
        and not (item.get("consequences") or {}).get("test_supporter_team_kick")
        for item in warnings
    )
    if permanent_test_kick or permanent_team_kick or manual_team_override:
        for item in warnings:
            if not isinstance(item, dict):
                continue
            item_consequences = item.get("consequences") or {}
            if (
                item_consequences.get("downrank_applied")
                and not item_consequences.get("downrank_reverted_at")
                and not item_consequences.get("downrank_restore_skipped_at")
            ):
                item_consequences["downrank_restore_skipped_at"] = ws.now_de().isoformat(timespec="seconds")
                result["changed"] = True

    # Reverse only temporary warning sanctions. Team-Kicks remain permanent; a manager must re-hire explicitly.
    for warn in reversed(warnings):
        if not isinstance(warn, dict):
            continue
        consequences = warn.get("consequences") or {}

        if (
            consequences.get("team_kick_applied")
            and not consequences.get("team_kick_reverted_at")
            and not consequences.get("team_kick_restore_skipped_at")
            and not consequences.get("test_supporter_team_kick")
        ):
            raw_previous_ids = consequences.get("team_kick_removed_role_ids") or []
            previous_ids = []
            for value in raw_previous_ids:
                try:
                    role_id = int(value)
                except (TypeError, ValueError):
                    continue
                if role_id in team_role_ids and role_id not in previous_ids:
                    previous_ids.append(role_id)

            # If a manager already re-hired the member, do not overwrite their edit.
            if current_team_ids:
                consequences["team_kick_restore_skipped_at"] = ws.now_de().isoformat(timespec="seconds")
                result["changed"] = True
            elif not previous_ids:
                # Older records did not keep a snapshot of the old rank.
                consequences["team_kick_restore_skipped_at"] = ws.now_de().isoformat(timespec="seconds")
                result["changed"] = True
            else:
                previous_roles = [guild.get_role(role_id) for role_id in previous_ids]
                if any(role is None or role.managed for role in previous_roles):
                    result["failed"].append("Die ursprüngliche Teamrolle des Team-Kicks fehlt oder ist verwaltet.")
                elif (
                    not guild.me
                    or not guild.me.guild_permissions.manage_roles
                    or any(role.position >= guild.me.top_role.position for role in previous_roles)
                ):
                    result["failed"].append("Team-Kick-Rücknahme fehlgeschlagen: Bot-Rollenrechte/Hiearchie prüfen.")
                else:
                    try:
                        await member.add_roles(
                            *previous_roles,
                            reason=f"Warn-Folge aufgehoben: keine aktiven Team-Warnungen mehr (Warn {warn.get('id')})",
                        )
                        current_team_ids.update(previous_ids)
                        consequences["team_kick_reverted_at"] = ws.now_de().isoformat(timespec="seconds")
                        result["restored"].extend(role.name for role in previous_roles)
                        result["changed"] = True
                        ws.log_audit(
                            "Pulse – Warn-Ablaufkontrolle",
                            "system",
                            "Team-Kick-Folge aufgehoben",
                            f"{member.display_name} ({member.id}) · Teamrollen wiederhergestellt: "
                            f"{', '.join(role.name for role in previous_roles)} · keine aktiven Warnungen mehr.",
                        )
                    except (ws.discord.Forbidden, ws.discord.HTTPException) as exc:
                        result["failed"].append(f"Team-Kick-Rücknahme: {type(exc).__name__}")

        if (
            not permanent_test_kick
            and not manual_team_override
            and consequences.get("downrank_applied")
            and not consequences.get("downrank_reverted_at")
            and not consequences.get("downrank_restore_skipped_at")
        ):
            raw_previous_ids = consequences.get("downrank_from_role_ids") or []
            previous_ids = []
            for value in raw_previous_ids:
                try:
                    role_id = int(value)
                except (TypeError, ValueError):
                    continue
                if role_id in team_role_ids and role_id not in previous_ids:
                    previous_ids.append(role_id)
            try:
                downrank_to_id = int(consequences.get("downrank_to_role_id") or 0)
            except (TypeError, ValueError):
                downrank_to_id = 0

            # Only undo the exact rank that Pulse applied; respect later manual changes.
            if downrank_to_id and current_team_ids != {downrank_to_id}:
                if current_team_ids:
                    consequences["downrank_restore_skipped_at"] = ws.now_de().isoformat(timespec="seconds")
                    result["changed"] = True
                continue
            if not previous_ids:
                # Safe migration behavior: do not guess a rank for pre-7.8.8 records.
                consequences["downrank_restore_skipped_at"] = ws.now_de().isoformat(timespec="seconds")
                result["changed"] = True
                continue

            previous_roles = [guild.get_role(role_id) for role_id in previous_ids]
            current_roles = [guild.get_role(role_id) for role_id in current_team_ids]
            all_roles = previous_roles + current_roles
            if any(role is None or role.managed for role in all_roles):
                result["failed"].append("Für die Downrank-Rücknahme fehlt eine Teamrolle oder sie ist verwaltet.")
                continue
            if (
                not guild.me
                or not guild.me.guild_permissions.manage_roles
                or any(role.position >= guild.me.top_role.position for role in all_roles)
            ):
                result["failed"].append("Downrank-Rücknahme fehlgeschlagen: Bot-Rollenrechte/Hiearchie prüfen.")
                continue
            from pulse_hire_roles import RoleBundleError, apply_rank_bundle

            try:
                roles_to_add = [role for role in previous_roles if role.id not in current_team_ids]
                roles_to_remove = [role for role in current_roles if role.id not in set(previous_ids)]
                reason = f"Warn-Downrank aufgehoben: keine aktiven Team-Warnungen mehr (Warn {warn.get('id')})"
                restored_bundle = len(previous_roles) == 1 and await apply_rank_bundle(
                    guild, member, previous_roles[0], team_role_ids, reason=reason, config=config,
                )
                if not restored_bundle:
                    if roles_to_add:
                        await member.add_roles(*roles_to_add, reason=reason)
                    if roles_to_remove:
                        await member.remove_roles(*roles_to_remove, reason=reason)
                current_team_ids.difference_update(role.id for role in roles_to_remove)
                current_team_ids.update(role.id for role in previous_roles)
                consequences["downrank_reverted_at"] = ws.now_de().isoformat(timespec="seconds")
                result["restored"].extend(role.name for role in previous_roles)
                result["changed"] = True
                ws.log_audit(
                    "Pulse – Warn-Ablaufkontrolle",
                    "system",
                    "Downrank-Folge aufgehoben",
                    f"{member.display_name} ({member.id}) · Teamrolle(n) wiederhergestellt: "
                    f"{', '.join(role.name for role in previous_roles)} · keine aktiven Warnungen mehr.",
                )
            except RoleBundleError as exc:
                result["failed"].append(str(exc))
            except (ws.discord.Forbidden, ws.discord.HTTPException) as exc:
                result["failed"].append(f"Downrank-Rücknahme: {type(exc).__name__}")

    if result["restored"]:
        unique_names = list(dict.fromkeys(result["restored"]))
        try:
            await ws.send_dm_notification(
                member,
                f"✅ Deine Team-Warnungen sind abgelaufen oder wurden zurückgezogen. "
                f"Folgende zeitlich gebundene Team-Bestrafung(en) wurden aufgehoben: {', '.join(unique_names)}.",
            )
        except Exception as exc:
            print(f"⚠️ DM zu aufgehobenen Warn-Folgen für {member.id} fehlgeschlagen: {exc}")
        try:
            await ws.send_team_update_embed(
                guild,
                "✅ Team-Update: Warn-Folgen aufgehoben",
                f"Für {member.mention} sind keine aktiven Team-Warnungen mehr vorhanden. "
                "Automatisch gespeicherte Downrank-/Team-Kick-Folgen wurden geprüft und gegebenenfalls zurückgenommen.",
                ws._pulse_color("success"),
                target=member.mention,
                action="Warn-Folgen aufgehoben",
                actor="Pulse – automatische Warn-Ablaufkontrolle",
                fields=[("Wiederhergestellt", ", ".join(unique_names), False)],
                thumbnail=member.display_avatar.url,
            )
        except Exception as exc:
            print(f"⚠️ Team-Update zu aufgehobenen Warn-Folgen fehlgeschlagen: {exc}")

    return result


async def cleanup_expired_team_warnings(guild, config: dict | None = None):
    """Expire warnings, reliably synchronize roles, and restore temporary sanctions."""
    result = {
        "checked": 0, "expired": 0, "roles_synced": 0, "failed": 0,
        "sanctions_restored": 0, "sanctions_failed": 0,
    }
    if not guild:
        result["failed"] = 1
        return result

    team_db = ws.load_json(ws.DATA_FILE, {})
    if not isinstance(team_db, dict):
        return result

    current = ws.now_de()
    current_iso = current.isoformat(timespec="seconds")
    changed = False
    users_to_process = []

    for user_id, entry in team_db.items():
        if not isinstance(entry, dict):
            continue
        changed = ws.normalize_warns(entry) or changed
        newly_expired = []
        for warn in entry.get("warns_list", []) or []:
            if not isinstance(warn, dict):
                continue
            result["checked"] += 1
            if warn.get("active", True) and not warn.get("revoked_at") and ws.warning_is_expired(warn, current):
                warn["active"] = False
                warn["expired_at"] = current_iso
                warn["expired_reason"] = "Gültigkeitsdauer abgelaufen"
                newly_expired.append(warn)
                result["expired"] += 1
                changed = True

        # Retry role sync for warnings that were already marked expired by an
        # earlier run, but whose Discord role synchronization did not complete.
        pending_expired = [
            warn for warn in (entry.get("warns_list", []) or [])
            if isinstance(warn, dict)
            and warn.get("expired_reason") == "Gültigkeitsdauer abgelaufen"
            and not warn.get("expiry_roles_synced_at")
            and not warn.get("expiry_roles_sync_skipped_at")
        ]

        no_active_warnings = not ws.active_warns(entry)
        sanctions_pending = no_active_warnings and any(
            isinstance(warn, dict)
            and (
                (
                    (warn.get("consequences") or {}).get("downrank_applied")
                    and not (warn.get("consequences") or {}).get("downrank_reverted_at")
                    and not (warn.get("consequences") or {}).get("downrank_restore_skipped_at")
                )
                or (
                    (warn.get("consequences") or {}).get("team_kick_applied")
                    and not (warn.get("consequences") or {}).get("team_kick_reverted_at")
                    and not (warn.get("consequences") or {}).get("team_kick_restore_skipped_at")
                    and not (warn.get("consequences") or {}).get("test_supporter_team_kick")
                )
            )
            for warn in (entry.get("warns_list", []) or [])
        )
        if newly_expired or pending_expired or sanctions_pending:
            users_to_process.append((str(user_id), entry, newly_expired, pending_expired))

    # Persist expiry timestamps before making Discord API calls. A temporary API
    # error must not reactivate a warning, and pending role sync is retried below.
    if changed:
        ws.save_json(ws.DATA_FILE, team_db)

    cfg = config or ws.load_config()
    sanctions_changed = False
    state_changed = False

    for user_id, entry, newly_expired, pending_expired in users_to_process:
        numeric_user_id = str(user_id).isdigit()
        member = guild.get_member(int(user_id)) if numeric_user_id else None
        member_not_found = False

        # The member cache can be incomplete. Fetch from Discord before deciding
        # a role sync is impossible; a confirmed 404 means the user left the guild.
        if member is None and numeric_user_id and (newly_expired or pending_expired):
            try:
                member = await guild.fetch_member(int(user_id))
            except ws.discord.NotFound:
                member_not_found = True
            except Exception as exc:
                result["failed"] += 1
                print(f"⚠️ Discord-Mitglied {user_id} konnte für Warnungsablauf nicht geladen werden: {exc}")
        elif member is None and not numeric_user_id:
            result["failed"] += 1
            print(f"⚠️ Ungültige Discord-User-ID bei Warnungsablauf: {user_id!r}")

        if member:
            if pending_expired:
                report = await ws.sync_warn_roles(guild, member, len(ws.active_warns(entry)), cfg)
                if report.get("ok"):
                    for warn in pending_expired:
                        warn["expiry_roles_synced_at"] = current_iso
                        warn.pop("expiry_roles_sync_skipped_at", None)
                        warn.pop("expiry_roles_sync_skip_reason", None)
                    state_changed = True
                    result["roles_synced"] += 1
                else:
                    result["failed"] += 1
                    message = report.get("message") or "Unbekannter Fehler"
                    print(f"⚠️ Warnrollen-Sync für {user_id} fehlgeschlagen: {message}")

            if not ws.active_warns(entry):
                restoration = await ws.restore_expired_warn_sanctions(guild, member, entry, cfg)
                if restoration.get("changed"):
                    sanctions_changed = True
                result["sanctions_restored"] += len(restoration.get("restored", []))
                result["sanctions_failed"] += len(restoration.get("failed", []))
                if restoration.get("failed"):
                    result["failed"] += len(restoration["failed"])
                    for issue in restoration["failed"]:
                        print(f"⚠️ Warn-Folge konnte für {member.id} nicht aufgehoben werden: {issue}")

        elif member_not_found:
            # A user who left the guild has no server roles to synchronize.
            # Record the skip so the five-minute task does not repeatedly fetch them.
            for warn in pending_expired:
                warn["expiry_roles_sync_skipped_at"] = current_iso
                warn["expiry_roles_sync_skip_reason"] = "Mitglied nicht mehr auf dem Server"
                state_changed = True
            if pending_expired:
                print(f"ℹ️ Warnrollen-Sync für {user_id} übersprungen: Mitglied ist nicht mehr auf dem Server.")

        # If lookup failed temporarily, leave pending markers untouched. The
        # next scheduled cleanup will retry; expiry itself remains persisted.
        if newly_expired:
            reasons = "; ".join(str(w.get("reason") or "Kein Grund") for w in newly_expired[:3])
            ws.log_audit(
                "Pulse – automatische Warn-Ablaufkontrolle",
                "system",
                "Team-Warnung abgelaufen",
                f"User-ID {user_id}: {len(newly_expired)} Warnung(en) abgelaufen. Gründe: {reasons}",
            )
            if member:
                try:
                    await ws.send_dm_notification(
                        member,
                        f"✅ Deine Team-Verwarnung(en) bei **{guild.name}** sind abgelaufen. "
                        f"Verbleibende aktive Warnungen: {len(ws.active_warns(entry))}/5.",
                    )
                except Exception as exc:
                    print(f"⚠️ DM über abgelaufene Warnung für {user_id} fehlgeschlagen: {exc}")

    if sanctions_changed or state_changed:
        ws.save_json(ws.DATA_FILE, team_db)
    return result

async def process_expired_probations(guild) -> dict:
    """End active promotion probation periods after their selected 3 or 7 days."""
    result = {"checked": 0, "completed": 0, "failed": 0}
    if not guild:
        result["failed"] = 1
        return result

    team_db = ws.load_json(ws.DATA_FILE, {})
    if not isinstance(team_db, dict):
        return result
    current = ws.now_de()
    changed = False
    completed = []
    for user_id, entry in team_db.items():
        if not isinstance(entry, dict):
            continue
        probation = entry.get("probation")
        if not isinstance(probation, dict) or not probation.get("active"):
            continue
        result["checked"] += 1
        try:
            expires_at = ws.parse_dt(str(probation.get("expires_at") or ""))
        except (TypeError, ValueError, OverflowError):
            result["failed"] += 1
            continue
        if current < expires_at:
            continue
        probation["active"] = False
        probation["status"] = "completed"
        probation["completed_at"] = current.isoformat(timespec="seconds")
        probation["completion_reason"] = "Probezeit erfolgreich abgelaufen"
        completed.append((str(user_id), probation))
        changed = True
        result["completed"] += 1

    if changed:
        ws.save_json(ws.DATA_FILE, team_db)
    for user_id, probation in completed:
        member = guild.get_member(int(user_id)) if str(user_id).isdigit() else None
        display_name = member.display_name if member else f"User {user_id}"
        ws.log_audit(
            "Pulse – Probezeit-Automatik",
            "system",
            "Probezeit abgeschlossen",
            f"{display_name} ({user_id}) · neue Rolle-ID {probation.get('new_role_id')} · "
            f"Probezeit bis {probation.get('expires_at')}",
        )
    return result

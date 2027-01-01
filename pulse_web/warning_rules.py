"""Legacy dashboard warning operations: warning rules. """

import webserver as ws

def get_warn_role_ids(config: dict | None = None) -> dict:
    """Return the canonical five warning levels, remapped after a backup restore."""
    return {
        level: ws.resolve_backup_role_id(role_id, config)
        for level, role_id in ws.WARN_ROLE_IDS.items()
    }

def _legacy_warning_expiry(warn: dict, current: ws.datetime | None = None) -> tuple[ws.datetime, int, str]:
    """Calculate a stable expiry for old active warnings that have no expires_at.

    Older warnings without a configured duration use seven calendar days (the issue
    date counts as day one), so a legacy warning dated 16.10 expires on 22.10.
    Explicit duration_days values retain their full elapsed duration.
    """
    raw_duration = warn.get("duration_days")
    duration_is_explicit = raw_duration is not None and str(raw_duration).strip() != ""
    try:
        duration_days = int(raw_duration) if duration_is_explicit else 7
        if not 1 <= duration_days <= 365:
            raise ValueError("invalid warning duration")
    except (TypeError, ValueError, OverflowError):
        duration_days = 7
        duration_is_explicit = False

    issued_at = None
    for field in ("issued_at", "issued_at_iso", "created_at", "created_at_iso", "date", "timestamp"):
        issued_at = ws.parse_timestamp(warn.get(field))
        if issued_at is not None:
            break

    now = current or ws.now_de()
    if issued_at is not None:
        # New/explicitly timed warnings run for the full number of elapsed days.
        # Unconfigured legacy warnings count the issue date as day 1 to preserve
        # the requested seven-calendar-day rule for already-existing records.
        days = duration_days if duration_is_explicit else max(0, duration_days - 1)
        expires_at = issued_at + ws.timedelta(days=days)
        source = "legacy_explicit_duration" if duration_is_explicit else "legacy_default_7_calendar_days"
    else:
        # Never guess the age of an undated historical warning. Give it one
        # seven-day grace period from migration; normalize_warns persists the
        # computed timestamp so subsequent reads cannot extend that deadline.
        expires_at = now + ws.timedelta(days=duration_days)
        source = "legacy_missing_date_grace_period"

    return expires_at, duration_days, source


def normalize_warns(entry: dict) -> bool:
    """Migriert Warns zu einem stabilen Format mit Status statt hartem Löschen."""
    raw = entry.get("warns_list", [])
    if not isinstance(raw, list):
        raw = []
    normalized = []
    changed = not isinstance(entry.get("warns_list"), list)

    for warn in raw:
        if isinstance(warn, dict):
            item = dict(warn)
        else:
            item = {"reason": str(warn), "proof": "", "by": "Altsystem", "date": "N/A"}
            changed = True
        if not item.get("id"):
            item["id"] = f"warn_{ws.uuid.uuid4().hex[:10]}"
            changed = True
        if "active" not in item:
            item["active"] = True
            changed = True
        item.setdefault("reason", "Kein Grund")
        item.setdefault("proof", "")
        item.setdefault("by", "System")
        item.setdefault("date", "N/A")
        item.setdefault("revoked_at", None)
        item.setdefault("revoked_by", None)
        item.setdefault("revoked_reason", "")
        item.setdefault("expires_at", None)
        item.setdefault("duration_days", None)
        item.setdefault("expired_at", None)
        item.setdefault("expired_reason", "")
        if item.get("active", True) and not item.get("revoked_at") and not item.get("expires_at"):
            expiry, duration_days, migration_source = ws._legacy_warning_expiry(item)
            item["duration_days"] = duration_days
            item["expires_at"] = expiry.isoformat(timespec="seconds")
            item.setdefault("expiry_migrated_at", ws.now_de().isoformat(timespec="seconds"))
            item["expiry_migration_source"] = migration_source
            changed = True
        normalized.append(item)

    if normalized != entry.get("warns_list"):
        entry["warns_list"] = normalized
        changed = True
    return changed


def _restriction_expired(restriction: dict, current: ws.datetime | None = None) -> bool:
    try:
        return ws.parse_dt(str(restriction.get("expires_at") or "")) <= (current or ws.now_de())
    except (TypeError, ValueError, OverflowError):
        return False


def warning_is_expired(warn: dict, current: ws.datetime | None = None) -> bool:
    """Whether an optional warning expiry timestamp has passed."""
    raw_expiry = warn.get("expires_at") if isinstance(warn, dict) else None
    if not raw_expiry:
        return False
    try:
        return ws.parse_dt(str(raw_expiry)) <= (current or ws.now_de())
    except (TypeError, ValueError, OverflowError):
        # A malformed historical value must not silently erase a warning.
        return False


def active_warns(entry: dict) -> list[dict]:
    """Count active, unexpired warnings while retaining expired/revoked history."""
    ws.normalize_warns(entry)
    current = ws.now_de()
    return [
        w for w in entry.get("warns_list", [])
        if isinstance(w, dict)
        and w.get("active", True)
        and not w.get("revoked_at")
        and not ws.warning_is_expired(w, current)
    ]


def warning_role_health(guild, config: dict | None = None) -> list[dict]:
    """Prüft Existenz und Bot-Hierarchie aller fünf Warn-Rollen."""
    ids = ws.get_warn_role_ids(config)
    me = getattr(guild, "me", None) if guild else None
    rows = []
    seen = {}
    for level in sorted(ids):
        rid = ids[level]
        role = guild.get_role(rid) if guild else None
        if rid in seen and rid:
            rows.append({"level": level, "id": rid, "role": role, "ok": False, "detail": f"Diese Rolle ist bereits als Warn {seen[rid]} konfiguriert"})
            continue
        if rid:
            seen[rid] = level
        if not role:
            rows.append({"level": level, "id": rid, "role": None, "ok": False, "detail": "Rolle nicht gefunden"})
        elif role.is_default() or role.managed:
            rows.append({"level": level, "id": rid, "role": role, "ok": False, "detail": "Rolle ist nicht verwaltbar"})
        elif me and not me.guild_permissions.manage_roles:
            rows.append({"level": level, "id": rid, "role": role, "ok": False, "detail": "Bot hat keine 'Rollen verwalten'-Berechtigung"})
        elif me and me.top_role.position <= role.position:
            rows.append({"level": level, "id": rid, "role": role, "ok": False, "detail": "Bot-Rolle steht nicht darüber"})
        else:
            rows.append({"level": level, "id": rid, "role": role, "ok": True, "detail": "Bereit"})
    return rows


async def _add_temporary_warn_role(guild, member, role_id: int, warn: dict, label: str):
    """Vergibt eine Warn-Folgerolle bis zum Ablauf der zugehörigen Warnung."""
    result = {"ok": True, "role_id": role_id, "expires_at": None, "message": ""}
    role = guild.get_role(role_id) if guild else None
    if not role:
        result.update(ok=False, message=f"{label}-Rolle {role_id} wurde nicht gefunden.")
        return result
    if role.is_default() or role.managed:
        result.update(ok=False, message=f"{label}-Rolle ist nicht verwaltbar.")
        return result
    if guild.me and (not guild.me.guild_permissions.manage_roles or role.position >= guild.me.top_role.position):
        result.update(ok=False, message=f"Bot kann die {label}-Rolle nicht verwalten.")
        return result

    # The punishment follows the warning lifetime selected in the dashboard.
    # Legacy warnings without an expiry retain the safe seven-day default.
    raw_warn_expiry = warn.get("expires_at")
    try:
        expires_at = ws.parse_dt(str(raw_warn_expiry)).isoformat(timespec="seconds") if raw_warn_expiry else (ws.now_de() + ws.timedelta(days=ws.WARN_TEMP_ROLE_DAYS)).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError):
        expires_at = (ws.now_de() + ws.timedelta(days=ws.WARN_TEMP_ROLE_DAYS)).isoformat(timespec="seconds")
    try:
        if role not in member.roles:
            await member.add_roles(role, reason=f"Warn-Folge {label} · Warn {warn.get('id')}")
        consequences = warn.setdefault("consequences", {})
        temporary_roles = consequences.setdefault("temporary_roles", [])
        temporary_roles = [
            x for x in temporary_roles
            if str(x.get("role_id")) != str(role_id)
        ]
        temporary_roles.append({
            "role_id": role_id,
            "label": label,
            "expires_at": expires_at,
            "active": True,
        })
        consequences["temporary_roles"] = temporary_roles
        result["expires_at"] = expires_at
        try:
            expiry_text = ws.datetime.fromisoformat(expires_at).strftime("%d.%m.%Y %H:%M")
        except Exception:
            expiry_text = expires_at
        result["message"] = f"{label} bis {expiry_text}"
        return result
    except ws.discord.Forbidden:
        result.update(ok=False, message=f"Discord verweigert die {label}-Rolle.")
        return result
    except Exception as exc:
        result.update(ok=False, message=f"{label}-Rolle fehlgeschlagen: {exc}")
        return result


async def _apply_warn4_downrank(guild, member, warn: dict, team_role_ids: list[int]):
    """Downrankt bei Warn 4 genau eine Team-Rangstufe."""
    if warn.get("consequences", {}).get("downrank_applied"):
        return {"ok": True, "message": "Downrank bereits ausgeführt.", "changed": False}

    if not team_role_ids:
        return {"ok": False, "message": "Keine Team-Rollen konfiguriert.", "changed": False}

    ranked_team_role_ids = ws.ordered_team_role_ids(guild, team_role_ids)
    target_idx = ws.team_rank(member, ranked_team_role_ids, guild)
    if target_idx <= 0:
        return {"ok": True, "message": "Bereits auf niedrigster Team-Rangstufe.", "changed": False}

    new_role = guild.get_role(ranked_team_role_ids[target_idx - 1])
    old_roles = [r for r in member.roles if r.id in team_role_ids]
    if not new_role:
        return {"ok": False, "message": "Zielrolle für den automatischen Downrank nicht gefunden.", "changed": False}
    if guild.me and (not guild.me.guild_permissions.manage_roles or new_role.position >= guild.me.top_role.position):
        return {"ok": False, "message": "Bot kann die Zielrolle für den automatischen Downrank nicht verwalten.", "changed": False}

    actor = warn.get("by") or "Warn-System"
    reason = warn.get("reason") or "Warn 4"
    from pulse_hire_roles import RoleBundleError, apply_rank_bundle

    try:
        role_reason = f"Automatischer Downrank durch {actor}: {reason}"
        if not await apply_rank_bundle(guild, member, new_role, team_role_ids, reason=role_reason):
            await member.add_roles(new_role, reason=role_reason)
            remove = [r for r in old_roles if r.id != new_role.id]
            if remove:
                await member.remove_roles(*remove, reason=role_reason)
        consequences = warn.setdefault("consequences", {})
        consequences["downrank_applied"] = True
        consequences["downrank_from_role_ids"] = [role.id for role in old_roles]
        consequences["downrank_to_role_id"] = new_role.id
        return {"ok": True, "message": f"Automatisch auf {new_role.name} degradiert.", "changed": True}
    except RoleBundleError as exc:
        return {"ok": False, "message": str(exc), "changed": False}
    except ws.discord.Forbidden:
        return {"ok": False, "message": "Discord verweigert den automatischen Downrank.", "changed": False}
    except Exception as exc:
        return {"ok": False, "message": f"Automatischer Downrank fehlgeschlagen: {exc}", "changed": False}


async def _apply_warn5_team_kick(
    guild, member, warn: dict, team_role_ids: list[int], config: dict | None = None
):
    """Permanently remove all roles except citizen/ex-team when a Warn-5 Team-Kick fires."""
    consequences = warn.setdefault("consequences", {})
    if consequences.get("team_kick_applied"):
        return {"ok": True, "message": "Team-Kick bereits ausgeführt.", "changed": False}

    current_team_roles = [role for role in member.roles if role.id in team_role_ids]
    consequences["team_kick_applied"] = True
    if not current_team_roles:
        consequences["team_kick_applied"] = False
        return {"ok": True, "message": "Mitglied hatte bereits keine Team-Rolle mehr.", "changed": False}

    actor = warn.get("by") or "Warn-System"
    reason = warn.get("reason") or "Warn 5"
    result = await ws.apply_team_kick_role_reset(
        guild, member, config if isinstance(config, dict) else ws.load_config(),
        f"automatischer Team-Kick durch {actor}: {reason}",
    )
    if not result.get("ok"):
        consequences["team_kick_applied"] = False
        return {"ok": False, "message": result.get("message", "Automatischer Team-Kick fehlgeschlagen."), "changed": False}

    # Team-Kick is permanent: warning expiry must never silently re-hire the member.
    consequences["team_kick_removed_role_ids"] = [role.id for role in current_team_roles]
    consequences["team_kick_permanent"] = True
    consequences["team_kick_restore_skipped_at"] = ws.now_de().isoformat(timespec="seconds")
    kept = ", ".join(role.name for role in result.get("keep_roles", []))
    return {
        "ok": True, "message": f"Automatischer Team-Kick ausgeführt. Alle Rollen außer {kept} wurden entfernt.",
        "changed": bool(result.get("changed")), "removed_role_ids": result.get("removed_role_ids", []),
    }

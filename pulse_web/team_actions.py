"""Team action helpers and moderation decisions."""

from pulse_web._compat import bind_legacy_namespace as _bind_legacy_namespace
_bind_legacy_namespace(globals())
del _bind_legacy_namespace

def normalize_dashboard_action(action: str) -> str:
    """Map legacy dashboard ``kick`` forms to the safe, team-only action."""
    return "team_kick" if action == "kick" else action


# =============================================================
# ZENTRALER ACTION-HANDLER (jede Aktion mit Rechteprüfung)
# =============================================================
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



def user_entry(team_db: dict, key: str) -> dict:
    entry = team_db.setdefault(key, {})
    for k, v in (("warns_list", []), ("notes", []), ("ticket_cases", 0), ("support_cases", 0)):
        entry.setdefault(k, v)
    normalize_warns(entry)
    return entry


def can_see_warnings(perms: dict, viewer_id, target_id) -> bool:
    """E-3 / D-08: team warnings (incl. count and reason) only for the person themself, can_warn and admins."""
    perms = perms or {}
    return str(viewer_id) == str(target_id) or bool(perms.get("can_warn") or perms.get("can_manage_team_warnings") or perms.get("is_admin"))


def can_see_notes(perms: dict) -> bool:
    """E-3 / D-08: internal team notes only for can_add_notes, leadership (can_promote) and admins."""
    perms = perms or {}
    return bool(perms.get("can_add_notes") or perms.get("can_promote") or perms.get("is_admin"))


def commit_member_entry(uid, before: dict, ours: dict) -> dict:
    """K-04: merge our changes of one member into the *current* team_data.json (no await inside)."""
    from pulse_store import merge_entry
    with _io_lock:
        team_db = load_json(DATA_FILE, {})
        if not isinstance(team_db, dict):
            team_db = {}
        merged = merge_entry(before, ours, user_entry(team_db, str(uid)))
        team_db[str(uid)] = merged
        save_json(DATA_FILE, team_db)
        return merged


def track_member_entry(uid, entry: dict):
    """Snapshot of a member entry; `.commit()` writes only our changes back (see pulse_store)."""
    from pulse_store import EntryTracker
    return EntryTracker(uid, entry, commit_member_entry)


def commit_shift_event(event: dict) -> None:
    """K-04: store one changed history event without writing back a stale copy of all shifts."""
    event_id = event.get("shift_event_id")
    identity = (event.get("mod_id"), event.get("started_at_iso"), event.get("ended_at_iso"))
    with _io_lock:
        shifts_db = load_json(SHIFTS_FILE, {})
        history = shifts_db.setdefault("history", [])
        for pos, item in enumerate(history):
            if not isinstance(item, dict):
                continue
            same = (item.get("shift_event_id") == event_id) if event_id else (
                (item.get("mod_id"), item.get("started_at_iso"), item.get("ended_at_iso")) == identity)
            if same:
                history[pos] = dict(event)
                break
        else:
            return
        save_json(SHIFTS_FILE, shifts_db)


def team_since_for(member, entry=None, apps=None) -> str:
    """Resolve team entry date without depending on complete application records.

    Priority: explicit team_since, independent employment event, legacy accepted/hired
    application timestamps, then Discord joined_at. Lists can pass a preloaded apps snapshot.
    """
    entry = entry if isinstance(entry, dict) else {}
    raw = str(entry.get("team_since") or "").strip()
    if raw:
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%z", "%d.%m.%Y %H:%M"):
            try:
                return datetime.strptime(raw, fmt).strftime("%d.%m.%Y")
            except Exception:
                pass

    event_hired_at = employment_hired_at(entry, member.id)
    if event_hired_at:
        try:
            event_timestamp = parse_timestamp(event_hired_at)
            if event_timestamp is not None:
                return display(event_timestamp, with_time=False)
        except Exception:
            pass

    try:
        if callable(apps):
            apps = apps()
        if apps is None:
            apps = load_json(APPS_FILE, {})
        candidates = []
        for item in apps.values() if isinstance(apps, dict) else []:
            if str(item.get("user_id")) != str(member.id) or str(item.get("status")) not in {"hired", "accepted"}:
                continue
            decided = parse_timestamp(item.get("decided_at"))  # D-09: every stored format
            if decided is not None:
                candidates.append(decided)
        if candidates:
            return display(min(candidates), with_time=False)  # Berlin date
    except Exception:
        pass

    return member.joined_at.strftime("%d.%m.%Y") if member.joined_at else "unbekannt"


def migrate_warning_data():
    """Normalisiert bestehende Warn-Datensätze einmalig beim Start."""
    team_db = load_json(DATA_FILE, {})
    if not isinstance(team_db, dict):
        return
    changed = False
    for entry in team_db.values():
        if isinstance(entry, dict):
            changed = normalize_warns(entry) or changed
    if changed:
        save_json(DATA_FILE, team_db)


migrate_warning_data()


# ---------- BOT-05: what follows a rank change (dashboard and slash commands) ----------
async def finish_promotion(guild, *, member, previous_role, new_role, probation_days: int, actor_name: str,
                           actor_id: str, reason: str, source: str = "Dashboard") -> dict:
    """After the roles were changed: probation entry (3 or 7 days, kept history), DM, team update, audit.
    Without a previous team role there is nothing to fall back to, so no probation is recorded."""
    probation_days = int(probation_days)
    probation_started = now_de()
    probation_expires = probation_started + timedelta(days=probation_days)
    if previous_role is not None:
        team_db = load_json(DATA_FILE, {})
        team_entry = user_entry(team_db, str(member.id))
        tracker = track_member_entry(member.id, team_entry)  # K-04
        previous_probation = team_entry.get("probation")
        if isinstance(previous_probation, dict) and previous_probation.get("active"):
            history = team_entry.setdefault("probation_history", [])
            history.append(dict(previous_probation))
            team_entry["probation_history"] = history[-10:]
        team_entry["probation"] = {
            "active": True,
            "status": "active",
            "days": probation_days,
            "previous_role_id": previous_role.id,
            "new_role_id": new_role.id,
            "started_at": probation_started.isoformat(timespec="seconds"),
            "expires_at": probation_expires.isoformat(timespec="seconds"),
            "promoted_by": actor_name,
            "promoted_by_id": actor_id,
            "reason": reason,
        }
        tracker.commit()
    until = probation_expires.strftime("%d.%m.%Y %H:%M")
    probation_text = f"{probation_days} Tage · bis {until}" if previous_role is not None else "keine (vorher keine Teamrolle)"
    await send_dm_notification(
        member,
        f"🎉 **Herzlichen Glückwunsch!** Du wurdest auf **{guild.name}** zum **{new_role.name}** befördert. "
        + (f"Deine Probezeit beträgt **{probation_days} Tage** und endet am **{until}**." if previous_role is not None else ""),
    )
    await send_team_update_embed(
        guild,
        "⬆️ Team-Update: Beförderung",
        f"{member.mention} wurde befördert.",
        _pulse_color("success"),
        target=member.mention,
        action="Beförderung",
        actor=actor_name,
        fields=[("Vorherige Rolle", previous_role.mention if previous_role is not None else "Keine", True),
                ("Neue Rolle", new_role.mention, True), ("Probezeit", probation_text, True), ("Grund", reason, False),
                ("Quelle", source, True)],
        thumbnail=member.display_avatar.url,
    )
    log_audit(actor_name, actor_id, "Beförderung",
              f"{member.display_name} -> {new_role.name} · Probezeit: {probation_text} · Grund: {reason}")
    return {"probation": previous_role is not None, "probation_text": probation_text}


async def finish_demotion(guild, *, member, previous_role, new_role, actor_name: str, actor_id: str, reason: str,
                          source: str = "Dashboard") -> None:
    """After the roles were changed: DM, team update and audit for a demotion (new_role None = no team rank left)."""
    if new_role is not None:
        await send_dm_notification(member, f"⚠️ Du wurdest auf **{guild.name}** auf die Rolle **{new_role.name}** degradiert.")
        await send_team_update_embed(
            guild,
            "⬇️ Team-Update: Degradierung",
            f"{member.mention} wurde degradiert.",
            _pulse_color("warning"),
            target=member.mention,
            action="Degradierung",
            actor=actor_name,
            fields=[("Vorherige Rolle", previous_role.mention if previous_role is not None else "Unbekannt", True),
                    ("Neue Rolle", new_role.mention, True), ("Grund", reason, False), ("Quelle", source, True)],
            thumbnail=member.display_avatar.url,
        )
        log_audit(actor_name, actor_id, "Degradierung", f"{member.display_name} -> {new_role.name} · Grund: {reason}")
        return
    await send_dm_notification(member, f"⚠️ Du wurdest aus dem Team-Rollenrang auf **{guild.name}** entfernt.")
    await send_team_update_embed(
        guild,
        "⬇️ Team-Update: Teamrolle entfernt",
        f"{member.mention} hat keine Teamrolle mehr.",
        _pulse_color("danger"),
        target=member.mention,
        action="Teamrolle entfernt",
        actor=actor_name,
        fields=[("Grund", reason, False), ("Quelle", source, True)],
        thumbnail=member.display_avatar.url,
    )
    log_audit(actor_name, actor_id, "Degradierung", f"{member.display_name} -> Keine Teamrolle · Grund: {reason}")


# ---------- BOT-05: one logic for team warnings (dashboard and slash commands) ----------
WARN_MIN_DAYS, WARN_MAX_DAYS = 1, 365


async def issue_team_warning(guild, *, actor_member, actor_name: str, actor_id: str, member, reason: str,
                             duration_days: int, proof: str = "", config: dict | None = None,
                             actor_is_admin: bool = False, source: str = "Dashboard") -> dict:
    """Checks, stores (K-04 merge), sets warn roles and consequences, posts the team update, DMs the
    person and escalates 5/5 to leadership. Returns {"ok", "message", "warn", "count", "role_report",
    "consequence_report"}; ok=False before anything was stored means the warning was refused."""
    config = config if config is not None else load_config()
    team_role_ids = config.get("team_role_ids", [])
    reason = (reason or "").strip()[:1000]  # /warn allowed 1000 before BOT-05 (review fix); the dashboard field stays at 500
    refused = lambda message: {"ok": False, "stored": False, "message": message}
    if not reason:
        return refused("Bitte einen Grund angeben.")
    try:
        duration_days = int(duration_days)
    except (TypeError, ValueError):
        duration_days = 0
    if not WARN_MIN_DAYS <= duration_days <= WARN_MAX_DAYS:
        return refused(f"Die Warn-Gültigkeit muss zwischen {WARN_MIN_DAYS} und {WARN_MAX_DAYS} Tagen liegen.")
    if member is None:
        return refused("Mitglied nicht gefunden.")
    if member.bot:
        return refused("Bots können keine Team-Verwarnung erhalten.")
    if str(member.id) == str(actor_id):
        return refused("Du kannst dir selbst keine Team-Verwarnung geben.")
    configured_team_ids = {int(value) for value in team_role_ids if str(value).isdigit()}
    if not configured_team_ids or not any(getattr(role, "id", None) in configured_team_ids for role in getattr(member, "roles", ()) or ()):
        return refused("Team-Verwarnungen können nur an Teammitglieder mit einer konfigurierten Teamrolle vergeben werden.")
    actor_rank = team_rank(actor_member, team_role_ids, guild)
    target_rank = team_rank(member, team_role_ids, guild)
    admin_actor = bool(
        actor_is_admin
        or getattr(actor_member, "id", None) == getattr(guild, "owner_id", None)
        or getattr(getattr(actor_member, "guild_permissions", None), "administrator", False)
    )
    if actor_rank < 0 and admin_actor:
        actor_rank = len(ordered_team_role_ids(guild, team_role_ids))
    if actor_rank < 0:
        return refused("Dein Teamrang konnte nicht ermittelt werden. Prüfe deine konfigurierte Teamrolle.")
    if target_rank < 0:
        return refused("Der Teamrang des Zielmitglieds konnte nicht sicher ermittelt werden. Die Verwarnung wurde nicht vergeben.")
    if not can_manage_team_warnings(guild, actor_member, team_role_ids):
        return refused("Team-Verwarnungen dürfen erst ab Rang Teamleitung vergeben werden.")
    if target_rank >= actor_rank:
        return refused("Du darfst keine Team-Warnung an ein Mitglied mit gleichem oder höherem Teamrang vergeben.")

    team_db = load_json(DATA_FILE, {})
    entry = user_entry(team_db, str(member.id))
    tracker = track_member_entry(member.id, entry)  # K-04: merge-on-save after awaits
    current_count = len(active_warns(entry))
    if current_count >= 5:
        return refused("Dieses Teammitglied hat bereits die maximale Anzahl von 5 aktiven Verwarnungen.")
    allowed_warn, protection_message = await enforce_team_warn_protection(guild, actor_member, member, config, source=source)
    if not allowed_warn:
        return refused(protection_message)
    allowed_impact, impact_message = await enforce_high_impact_warning_approval(
        guild, actor_member, member, entry, current_count, config, source=source,
    )
    if not allowed_impact:
        return refused(impact_message)

    proof_url = safe_url(proof)
    warn = {
        "id": f"warn_{uuid.uuid4().hex[:6]}", "reason": reason, "proof": proof_url,
        "by": actor_name, "date": now_de().strftime("%d.%m.%Y %H:%M"),
        "duration_days": duration_days,
        "expires_at": (now_de() + timedelta(days=duration_days)).isoformat(timespec="seconds"),
        "active": True, "revoked_at": None, "revoked_by": None, "revoked_reason": "",
    }
    entry["warns_list"].append(warn)
    count = len(active_warns(entry))
    tracker.commit()
    log_audit(actor_name, actor_id, "Verwarnung", f"User-ID {member.id} ({count}/5): {reason}")
    role_report = await sync_warn_roles(guild, member, count, config)
    consequence_report = await apply_warn_consequences(guild, member, warn, count, config, entry=entry)
    tracker.commit()
    await send_team_update_embed(
        guild,
        "⚠️ Team-Update: Verwarnung",
        f"{member.mention} hat eine neue Verwarnung erhalten.",
        _pulse_color("warning"),
        target=f"{member.mention}\nWarn-Stufe: {count}/5",
        action=f"Verwarnung {count}/5",
        actor=actor_name,
        fields=[
            ("Grund", reason, False),
            ("Beweis", proof_url or "Kein Beweis-Link", False),
            ("Gültig bis", warn["expires_at"], True),
            ("Quelle", source, True),
            ("Discord-Warnrolle", f"✅ {role_report.get('role').mention}" if role_report.get("ok") and role_report.get("role") else (f"✅ keine Warnrolle bei 0" if count == 0 else f"❌ {role_report.get('message')}"), False),
        ],
        thumbnail=member.display_avatar.url,
    )
    consequence_text = "; ".join(x for x in consequence_report.get("actions", []) if x)
    dm_suffix = f"\n**Automatische Folge:** {consequence_text}" if consequence_text else ""
    await send_dm_notification(member, f"⚠️ Du hast eine Verwarnung erhalten ({count}/5)!\n**Grund:** {reason}\n**Von:** {actor_name}{dm_suffix}")
    if count >= 5:
        # Führungskräfte erhalten zusätzlich eine Pulse-Inbox-Meldung.
        for manager in guild.members:
            if manager.bot or manager.id == member.id:
                continue
            manager_perms, _ = compute_perms(guild, manager.id, config)
            if manager_perms.get("can_promote") or manager_perms.get("is_admin"):
                try:
                    pulse_db.notify(manager.id, "🚨 5/5 Team-Warnungen",
                                    f"{member.display_name} hat 5 aktive Verwarnungen. Bitte Fall prüfen.",
                                    "warning", "/warns", f"warn-escalation:{member.id}:{count}", 86400)
                except Exception as exc:
                    print(f"Warn-Eskalationsbenachrichtigung fehlgeschlagen: {exc}")
        await send_team_update_embed(
            guild,
            "🚨 Team-Update: 5 Verwarnungen",
            f"**Mitglied:** {member.mention} ({member.display_name})\n**Status:** Automatisch aus dem Team entfernt.",
            _pulse_color("danger"),
            target=member.mention,
            action="Warn-Schwelle 5/5",
            actor=actor_name,
            fields=[("Warnrollen-Sync", "✅ Erfolgreich" if role_report.get("ok") else f"❌ {role_report.get('message')}")],
            thumbnail=member.display_avatar.url,
        )
    ok = bool(role_report.get("ok") and consequence_report.get("ok"))
    if ok:
        message = f"Verwarnung eingetragen ({count}/5). Automatische Folge ausgeführt."
    else:
        problems = []
        if not role_report.get("ok"):
            problems.append(f"Warnrolle: {role_report.get('message')}")
        if not consequence_report.get("ok"):
            problems.extend(consequence_report.get("actions", []))
        suffix = " · ".join(x for x in problems if x) or "Eine automatische Folge konnte nicht vollständig ausgeführt werden."
        message = f"Verwarnung eingetragen ({count}/5), aber: {suffix}"
    return {"ok": ok, "stored": True, "message": message, "warn": warn, "count": count,
            "role_report": role_report, "consequence_report": consequence_report}


async def revoke_team_warning(guild, *, member, warn_id: str, revoke_reason: str, actor_name: str, actor_id: str,
                              config: dict | None = None, source: str = "Team-Dashboard",
                              actor_member=None, actor_is_admin: bool = False) -> dict:
    """Withdraws one warning: marks it, lifts its temporary consequences (unless another active warning
    still justifies them), syncs warn roles, posts the team update and writes the audit."""
    config = config if config is not None else load_config()
    revoke_reason = (revoke_reason or "").strip()[:500]
    if member is None:
        return {"ok": False, "stored": False, "message": "Mitglied nicht gefunden."}
    # SEC-09: self-revocation is forbidden for everyone, including Discord administrators.
    if str(member.id) == str(actor_id):
        return {"ok": False, "stored": False, "message": "Eigene Team-Verwarnungen kannst du nicht zurückziehen."}
    team_role_ids = config.get("team_role_ids", [])
    target_rank = team_rank(member, team_role_ids, guild)
    actor_rank = team_rank(actor_member, team_role_ids, guild) if actor_member is not None else -1
    admin_actor = bool(
        actor_is_admin
        or getattr(actor_member, "id", None) == getattr(guild, "owner_id", None)
        or getattr(getattr(actor_member, "guild_permissions", None), "administrator", False)
    )
    if actor_rank < 0 and admin_actor:
        actor_rank = len(ordered_team_role_ids(guild, team_role_ids))
    # Fail closed: an unrecognised target/actor rank must never bypass the hierarchy guard.
    if actor_rank < 0:
        return {"ok": False, "stored": False,
                "message": "Dein Teamrang konnte nicht ermittelt werden. Prüfe deine konfigurierte Teamrolle."}
    if target_rank < 0:
        return {"ok": False, "stored": False,
                "message": "Für dieses Mitglied wurde keine konfigurierte Teamrolle gefunden. Die Verwarnung wurde nicht verändert."}
    if not can_manage_team_warnings(guild, actor_member, team_role_ids):
        return {"ok": False, "stored": False,
                "message": "Team-Verwarnungen dürfen erst ab Rang Teamleitung verwaltet werden."}
    if target_rank >= actor_rank:
        return {"ok": False, "stored": False,
                "message": "Du darfst keine Verwarnung eines Mitglieds mit gleichem oder höherem Teamrang zurückziehen."}
    if not revoke_reason:
        return {"ok": False, "stored": False, "message": "Bitte einen Grund für die Rücknahme der Verwarnung angeben."}
    team_db = load_json(DATA_FILE, {})
    entry = user_entry(team_db, str(member.id))
    tracker = track_member_entry(member.id, entry)  # K-04: merge-on-save after awaits
    target = next((w for w in entry["warns_list"] if str(w.get("id")) == str(warn_id)), None)
    if target is None or not target.get("active", True) or target.get("revoked_at"):
        return {"ok": False, "stored": False,
                "message": "Diese Verwarnung wurde bereits zurückgezogen oder ist nicht mehr vorhanden. Bitte die Seite aktualisieren."}
    target["active"] = False
    target["revoked_at"] = now_de().strftime("%d.%m.%Y %H:%M")
    target["revoked_by"] = actor_name
    target["revoked_reason"] = revoke_reason
    count = len(active_warns(entry))
    tracker.commit()

    original_reason = str(target.get("reason") or "Kein Grund")
    original_by = str(target.get("by") or "System")
    original_date = str(target.get("date") or "N/A")
    # Temporäre Folgen dieser konkreten Warnung beim Zurückziehen sofort entfernen.
    temp_roles = (target.get("consequences") or {}).get("temporary_roles", [])
    temp_remove_failed = False
    temp_roles_to_keep = []
    for restriction in temp_roles:
        role_id = int(restriction.get("role_id", 0) or 0)
        role = guild.get_role(role_id)
        if not role:
            continue
        # A different active warning keeps temporary punishments in place,
        # even if the warning that originally granted the role was revoked.
        other_active_warning = any(
            other is not target
            and isinstance(other, dict)
            and other.get("active", True)
            and not other.get("revoked_at")
            and not warning_is_expired(other)
            for other in entry.get("warns_list", [])
        )
        if other_active_warning:
            temp_roles_to_keep.append(restriction)
            continue
        try:
            if role in member.roles:
                if guild.me and (not guild.me.guild_permissions.manage_roles or role.position >= guild.me.top_role.position):
                    temp_remove_failed = True
                    temp_roles_to_keep.append(restriction)
                    continue
                await member.remove_roles(role, reason=f"Warn zurückgezogen · {revoke_reason}")
        except discord.Forbidden:
            temp_remove_failed = True
            temp_roles_to_keep.append(restriction)
        except Exception:
            temp_remove_failed = True
            temp_roles_to_keep.append(restriction)
    target.setdefault("consequences", {})["temporary_roles"] = temp_roles if temp_remove_failed else temp_roles_to_keep
    tracker.commit()
    role_report = await sync_warn_roles(guild, member, count, config)

    await send_team_update_embed(
        guild,
        "✅ Team-Update: Verwarnung zurückgezogen",
        f"Die Verwarnung von {member.mention} wurde durch {source} zurückgezogen.",
        _pulse_color("success"),
        target=f"{member.mention}\nAktive Warnungen: {count}/5",
        action="Warn zurückgezogen",
        actor=actor_name,
        fields=[
            ("Ursprünglicher Grund", original_reason, False),
            ("Ausgestellt von", original_by, True),
            ("Ausgestellt am", original_date, True),
            ("Rücknahmegrund", revoke_reason, False),
            ("Warn-ID", warn_id, True),
            ("Discord-Warnrolle", "✅ Synchronisiert" if role_report.get("ok") else f"❌ {role_report.get('message')}"),
        ],
        thumbnail=member.display_avatar.url,
    )
    log_audit(actor_name, actor_id, "Warn Zurückgezogen",
              f"User-ID {member.id}, Warn-ID {warn_id}, Grund: {original_reason}, Rücknahme: {revoke_reason}")
    if role_report.get("ok") and not temp_remove_failed:
        message = f"Verwarnung zurückgezogen ({count}/5)."
    elif not role_report.get("ok"):
        message = f"Verwarnung zurückgezogen ({count}/5), aber Discord-Warnrolle konnte nicht synchronisiert werden: {role_report.get('message')}"
    else:
        message = f"Verwarnung zurückgezogen ({count}/5), aber eine temporäre Sperrrolle konnte nicht entfernt werden – Rollenhierarchie prüfen."
    return {"ok": bool(role_report.get("ok")) and not temp_remove_failed, "stored": True, "message": message,
            "count": count, "role_report": role_report}

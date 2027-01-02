"""Team voice routes and helpers."""

import webserver as ws
from fastapi import APIRouter
from pulse_hire_roles import RoleBundleError, manual_hire_role_ids
from pulse_ids import CITIZEN_ROLE_ID, TEAM_HIRE_GROUP_ROLE_IDS, TEAM_HIRE_LEVEL_ROLE_IDS, TEAM_MEMBER_ROLE_ID

router = APIRouter()

@router.post("/team/voice-support/audio")
async def manage_voice_support_audio(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Redirect an old team form to the current audio settings."""
    ws.auth(request, user_session, perm="can_promote")
    return ws.RedirectResponse("/voice-support#waiting-music", status_code=303)


# =============================================================
# ROUTE: MITGLIEDER-DETAILSEITE
# =============================================================
@router.get("/team/{user_id}/roles", response_class=ws.HTMLResponse)
async def team_role_manager(request: ws.Request, user_id: int, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm="can_promote")
    guild, config = ctx.guild, ctx.config
    member = guild.get_member(user_id)
    if not member:
        raise ws.HTTPException(status_code=404, detail="Mitglied nicht gefunden.")
    if member.bot or member.id == guild.owner_id or member.id == int(ctx.user["id"]):
        raise ws.HTTPException(status_code=403, detail="Dieses Mitglied kann nicht über die Rollenverwaltung bearbeitet werden.")

    team_role_ids = ws.ordered_team_role_ids(guild, config.get("team_role_ids", []))
    actor_idx = ws.team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
    target_idx = ws.team_rank(member, team_role_ids, guild)
    if not ctx.perms.get("is_admin") and actor_idx <= target_idx:
        raise ws.HTTPException(status_code=403, detail="Du kannst nur Mitglieder mit niedrigerem Rang bearbeiten.")

    # Grouped, searchable manager; posts the same fields to the unchanged save handler below.
    from pulse_role_manager import ROLE_CSS, render_role_manager
    return ws.render_page(
        f"Rollenverwaltung · {member.display_name}", ctx, "team",
        render_role_manager(ws.esc, ctx, member, team_role_ids), ROLE_CSS,
    )


# SEC-08: rights that let the holder take over or sanction beyond the Pulse model. Deliberately not the
# everyday ones (manage_messages, manage_nicknames, …) that ordinary department roles carry.
ESCALATING_ROLE_PERMISSIONS = ("administrator", "manage_guild", "manage_roles", "manage_channels", "manage_webhooks",
                               "ban_members", "kick_members")


def _dashboard_reset_roles(guild, member, replacement, team_role_ids, config, actor, is_admin):
    """Build the complete role list before making a single Discord update."""
    team_rank = replacement is not None and replacement.id in team_role_ids
    status_ids = (CITIZEN_ROLE_ID,)
    if team_rank:
        status_ids = manual_hire_role_ids(replacement.name) or (TEAM_MEMBER_ROLE_ID,)
    level_ids = {TEAM_MEMBER_ROLE_ID, *TEAM_HIRE_LEVEL_ROLE_IDS.values(), *TEAM_HIRE_GROUP_ROLE_IDS.values()}
    if replacement is not None and (
        replacement.id in level_ids or replacement.id in {ws.resolve_backup_role_id(rid, config) for rid in level_ids}
    ):
        raise RoleBundleError("Ebenenrollen werden automatisch aus dem gewählten Teamrang abgeleitet.")
    desired = {role.id: role for role in member.roles if role.managed}
    if replacement is not None:
        desired[replacement.id] = replacement
    for role_id in status_ids:
        role = guild.get_role(ws.resolve_backup_role_id(role_id, config))
        if role is None or role.managed or role.is_default() or role.id in team_role_ids:
            raise RoleBundleError("Eine Bürger-, Teamler- oder Ebenenrolle fehlt oder ist falsch konfiguriert.")
        if not is_admin and (
            role.permissions.administrator or role.permissions.value & ~actor.guild_permissions.value
        ):
            raise RoleBundleError(f"Du darfst die Ebenenrolle {role.name} nicht vergeben.")
        desired[role.id] = role

    bot = guild.me
    if not bot or not bot.guild_permissions.manage_roles or member.top_role.position >= bot.top_role.position:
        raise RoleBundleError("Pulse benötigt Rollenrechte und muss in der Hierarchie über dem Mitglied stehen.")
    if not is_admin and (member.guild_permissions.administrator or member.top_role.position >= actor.top_role.position):
        raise RoleBundleError("Du darfst die Rollen dieses Mitglieds nicht zurücksetzen.")

    current = {role.id: role for role in member.roles if not role.is_default()}
    to_add = [role for rid, role in desired.items() if rid not in current]
    to_remove = [role for rid, role in current.items() if rid not in desired]
    for role in to_add + to_remove:
        if role.position >= bot.top_role.position or (not is_admin and role.position >= actor.top_role.position):
            raise RoleBundleError(f"Die Rolle {role.name} liegt außerhalb der Rollen-Hierarchie.")
    return list(desired.values()), to_add, to_remove


@router.post("/team/{user_id}/roles")
async def team_role_manager_save(
    request: ws.Request,
    user_id: int,
    add_role_ids: ws.List[int] = ws.Form(default=[]),
    remove_role_ids: ws.List[int] = ws.Form(default=[]),
    action_reason: str = ws.Form(...),
    user_session: str = ws.Cookie(None),
    reset_roles: bool = ws.Form(False),
):
    ctx = ws.auth(request, user_session, perm="can_promote")
    guild, config = ctx.guild, ctx.config
    member = guild.get_member(user_id)
    if not member:
        return ws.back("/team", "Mitglied nicht gefunden.", False)
    if member.bot or member.id == guild.owner_id or member.id == int(ctx.user["id"]):
        return ws.back(f"/team/{user_id}/roles", "Dieses Mitglied kann nicht bearbeitet werden.", False)

    add_set, remove_set = set(add_role_ids or []), set(remove_role_ids or [])
    team_role_ids = ws.ordered_team_role_ids(guild, config.get("team_role_ids", []))
    conflict = add_set & remove_set
    if conflict:
        return ws.back(f"/team/{user_id}/roles", "Eine Rolle darf nicht gleichzeitig hinzugefügt und entfernt werden.", False)

    actor_idx = ws.team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
    target_idx = ws.team_rank(member, team_role_ids, guild)
    if not ctx.perms.get("is_admin") and actor_idx <= target_idx:
        return ws.back(f"/team/{user_id}/roles", "Du kannst nur Mitglieder mit niedrigerem Rang bearbeiten.", False)

    # AUTHZ-5: the role manager is an alternative rank-change path – an active Teamler-Schutz lockout applies here too.
    safety_ok, safety_message = await ws.enforce_team_safety_action_lockout(
        guild, ctx.member, member, "promote", config, source="Rollenmanager",
    )
    if not safety_ok:
        return ws.back(f"/team/{user_id}/roles", safety_message, False)

    action_reason = (action_reason or "").strip()[:500]
    if not action_reason:
        return ws.back(f"/team/{user_id}/roles", "Bitte einen Grund für die Rollenänderung angeben.", False)

    all_ids = add_set | remove_set
    if not all_ids:
        return ws.back(f"/team/{user_id}/roles", "Keine Rollenänderung ausgewählt.", False)
    reset_roles = reset_roles or bool(remove_set)
    if reset_roles and len(add_set) > 1:
        return ws.back(f"/team/{user_id}/roles", "Wähle beim Zurücksetzen höchstens eine Ersatzrolle aus.", False)

    selected = []
    for rid in sorted(all_ids):
        role = guild.get_role(rid)
        if not role or role.is_default() or role.managed:
            return ws.back(f"/team/{user_id}/roles", f"Rolle {rid} ist nicht verwaltbar.", False)
        if guild.me and role.position >= guild.me.top_role.position:
            return ws.back(f"/team/{user_id}/roles", f"Die Rolle **{role.name}** steht über der Bot-Rolle.", False)
        if not ctx.perms.get("is_admin"):
            if ctx.member is None or role.position >= ctx.member.top_role.position:
                return ws.back(f"/team/{user_id}/roles", f"Die Rolle **{role.name}** steht auf oder über deinem Rang.", False)
            # SEC-08: a role below the own top role can still carry server-wide rights (e.g. a forgotten
            # admin or moderation role). Only admins hand those out; configured team roles keep their
            # rank rule (their moderation rights are intended), Administrator is never delegable.
            role_perms = role.permissions
            risky = [name for name in ESCALATING_ROLE_PERMISSIONS if getattr(role_perms, name, False)]
            if rid in add_set and (role_perms.administrator or (risky and role.id not in team_role_ids)):
                return ws.back(f"/team/{user_id}/roles",
                            f"Die Rolle **{role.name}** hat weitreichende Serverrechte ({', '.join(risky[:4])}) – "
                            "nur Administratoren dürfen sie vergeben.", False)
        selected.append(role)

    actor = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
    reason = f"Rollenänderung durch {actor}: {action_reason}"[:512]
    rank_lock = ws._rank_target_lock(guild.id, member.id)
    if rank_lock.locked():
        return ws.back(f"/team/{user_id}/roles", "Für dieses Mitglied läuft gerade eine Rang-Aktion.", False)
    await rank_lock.acquire()
    try:
        if reset_roles:
            member = await guild.fetch_member(user_id)
        current_ids = {role.id for role in member.roles}
        was_team_member = bool(current_ids.intersection(team_role_ids))
        if reset_roles:
            if not remove_set <= current_ids:
                return ws.back(f"/team/{user_id}/roles", "Die Rollen haben sich geändert. Bitte prüfe die Auswahl erneut.", False)
            replacement = next((role for role in selected if role.id in add_set), None)
            desired, to_add, to_remove = _dashboard_reset_roles(
                guild, member, replacement, team_role_ids, config, ctx.member, ctx.perms.get("is_admin"),
            )
            if to_add or to_remove:
                await member.edit(roles=desired, reason=reason)
            is_team_member = any(role.id in team_role_ids for role in desired)
            if was_team_member and not is_team_member:
                await ws._cleanup_absence_after_team_exit(guild, member)
        else:
            to_add = [role for role in selected if role.id not in current_ids]
            to_remove = []
            if to_add:
                await member.add_roles(*to_add, reason=reason)
            is_team_member = bool((current_ids | add_set).intersection(team_role_ids))
        add_text = ", ".join(r.mention for r in to_add) or "Keine"
        remove_text = ", ".join(r.mention for r in to_remove) or "Keine"
        audit_ref = ws.log_audit(
            actor,
            ctx.user["id"],
            "Rollenänderung",
            f"{member.display_name}: +{[r.name for r in to_add]} -{[r.name for r in to_remove]} · Grund: {action_reason}",
        )
        if not was_team_member and is_team_member:
            hired_at = ws.now_de().isoformat(timespec="seconds")
            team_db = ws.load_json(ws.DATA_FILE, {})
            team_entry = ws.user_entry(team_db, str(member.id))
            team_entry["team_since"] = hired_at
            ws.store_employment_event(team_entry, ws.build_employment_event(
                user_id=member.id,
                hired_at=hired_at,
                actor_id=ctx.user["id"],
                source="team_role_assignment",
                audit_ref=audit_ref,
                career_path=team_entry.get("career_path"),
            ))
            ws.save_json(ws.DATA_FILE, team_db)
        await ws.send_team_update_embed(
            guild,
            "⚙️ Team-Update: Rollenänderung",
            f"{member.mention} wurde über die Pulse-Rollenverwaltung geändert.",
            ws._pulse_color("info"),
            target=member.mention,
            action="Rollen zurückgesetzt" if reset_roles else "Mehrfach-Rollenänderung",
            actor=actor,
            fields=[
                ("➕ Hinzugefügt", add_text, False),
                ("➖ Entfernt", remove_text, False),
                ("📝 Grund", action_reason, False),
            ],
            thumbnail=member.display_avatar.url,
        )
        return ws.back(f"/team/{user_id}/roles", "Rollenänderung erfolgreich gespeichert.")
    except RoleBundleError as exc:
        return ws.back(f"/team/{user_id}/roles", str(exc), False)
    except ws.discord.Forbidden:
        return ws.back(f"/team/{user_id}/roles", "Discord verweigert die Rollenänderung. Prüfe Bot-Rolle und Rollenrechte.", False)
    except Exception as exc:
        print(f"Rollenverwaltung fehlgeschlagen: {exc}")
        return ws.back(f"/team/{user_id}/roles", "Rollenänderung fehlgeschlagen.", False)
    finally:
        rank_lock.release()

@router.get("/member/{user_id}", response_class=ws.HTMLResponse)
async def member_detail(request: ws.Request, user_id: int, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    user_id = int(user_id)
    guild = ctx.guild
    member = guild.get_member(user_id)
    if not member:
        raise ws.HTTPException(status_code=404, detail=f"Mitglied mit ID {user_id} wurde nicht gefunden.")

    team_role_ids = ws.ordered_team_role_ids(guild, ctx.config.get("team_role_ids", []))
    team_db = ws.load_json(ws.DATA_FILE, {})
    shifts_db = ws.load_shifts()
    info = team_db.get(str(user_id), {"warns_list": [], "notes": [], "ticket_cases": 0, "support_cases": 0})
    if ws.normalize_warns(info):
        team_db[str(user_id)] = info
        ws.save_json(ws.DATA_FILE, team_db)
    ws.normalize_warns(info)
    warns = info.get("warns_list", [])
    active_warn_count = len(ws.active_warns(info))
    weekly = ws.calculate_weekly_seconds(str(user_id), shifts_db["history"], shifts_db["active_shifts"]) / 3600
    support_period_start = ws.pulse_db.get_support_case_period_start()
    voice_case_stats = ws.pulse_db.voice_support_case_counts(support_period_start, guild.id)
    voice_active_counts = ws.active_voice_support_case_counts(guild.id)
    ticket_stats = ws.pulse_db.ticket_member_activity_counts(support_period_start, guild.id)
    voice_case_completed = int(voice_case_stats.get(str(user_id), {}).get("completed", 0))
    voice_case_active = int(voice_active_counts.get(str(user_id), 0))
    ticket_case_stats = ticket_stats.get(str(user_id), {})
    ticket_case_completed = int(ticket_case_stats.get("completed", 0))
    ticket_case_active = int(ticket_case_stats.get("active", 0))
    support_period_start_label = ws.format_support_case_period_start(support_period_start)

    roles = [r for r in member.roles if r.id in team_role_ids]
    top = max(roles, key=lambda r: r.position) if roles else member.top_role
    top_color = ws.role_hex(top)
    is_self = str(user_id) == ctx.user["id"]

    warns_html = ""
    for w in warns:
        proof = ws.safe_url(w.get("proof"))
        proof_btn = f'<a href="{ws.esc(proof)}" target="_blank" rel="noopener noreferrer" class="text-indigo-600 dark:text-indigo-400 hover:underline ml-2 font-medium">🔗 Beweis</a>' if proof else ""
        remove = f"""
                <form action="/action" method="post" onsubmit="return confirm('Diesen Warn wirklich zurückziehen?');">
                    <input type="hidden" name="action" value="remove_warn"><input type="hidden" name="user_id" value="{user_id}">
                    <input type="hidden" name="warn_id" value="{ws.esc(w.get('id'))}"><input type="hidden" name="redirect_to_member" value="1">
                    <input type="text" name="warn_revoke_reason" maxlength="500" placeholder="Grund für die Rücknahme..." required class="{ws.INPUT} py-1.5 w-56">
                    <button class="text-rose-500 hover:underline font-semibold">🗑️ Zurückziehen</button>
                </form>""" if ctx.perms["can_warn"] else ""
        warns_html += f"""
        <div class="bg-slate-50 dark:bg-[#0b0e14] p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-2">
            <div class="flex justify-between items-center text-slate-400 font-mono text-[10px]">
                <span>Datum: {ws.esc(w.get('date', 'N/A'))} | Von: {ws.esc(w.get('by', 'System'))}</span>{remove}
            </div>
            <div class="text-slate-400">Gültigkeit: {ws.esc((w.get("duration_days") or "Dauerhaft") if not w.get("expires_at") else str(w.get("duration_days") or "") + " Tage · bis " + str(w.get("expires_at")) )}</div>
        <div class="text-slate-700 dark:text-slate-200"><strong>Grund:</strong> {ws.esc(w.get('reason', 'Kein Grund'))}{proof_btn}</div>
        </div>"""

    notes_html = "".join(f"<div class='text-xs bg-slate-50 dark:bg-[#0b0e14] p-3 rounded-xl border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300'>• {ws.esc(n)}</div>"
                         for n in info.get("notes", []))

    history = [h for h in shifts_db["history"] if str(h.get("mod_id")) == str(user_id)][-8:]
    shifts_html = "".join(f"""
        <div class="flex justify-between text-xs bg-slate-50 dark:bg-[#0b0e14] px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-800">
            <span class="text-slate-500">{ws.esc(ws.fmt_date(h.get('date')))}{(' · automatisch beendet · unbestätigt (0 h)' if ws.needs_duration_confirmation(h) else ' · automatisch beendet') if h.get('auto_closed') else ''}</span>
            <span class="font-mono font-semibold text-slate-800 dark:text-slate-200">{ws.fmt_duration(ws.credited_shift_seconds(h))}</span>
        </div>""" for h in reversed(history))

    actions_html = ""
    if ctx.perms["can_promote"] and not is_self:
        can_manage_target = ctx.perms.get("is_admin") or (
            team_role_ids and ws.team_rank(ctx.member, team_role_ids, guild) > ws.team_rank(member, team_role_ids, guild)
        )
        if can_manage_target:
            actions_html = f"""
            <div class="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-[#0b0e14]/50 p-4 space-y-4">
                <div>
                    <div class="text-xs font-bold text-slate-900 dark:text-white mb-2">Team-Rang ändern</div>
                    <form action="/action" method="post" class="flex flex-wrap gap-2 items-center">
                        <input type="hidden" name="user_id" value="{member.id}"><input type="hidden" name="redirect_to_member" value="1">
                        <input type="text" name="action_reason" maxlength="500" placeholder="Pflicht: Grund für Beförderung / Degradierung..." required class="{ws.INPUT} min-w-64">
                        <select name="probation_days" class="{ws.INPUT}" aria-label="Probezeit (nur bei Beförderung)"><option value="">Probezeit wählen</option><option value="3">3 Tage Probezeit</option><option value="7">7 Tage Probezeit</option></select>
                        <button name="action" value="promote" onclick="this.form.querySelector('[name=probation_days]').required=true; return confirm('Wirklich befördern?')" class="bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 px-3.5 py-2 rounded-xl text-xs font-semibold transition">⬆️ Befördern</button>
                        <button name="action" value="demote" onclick="this.form.querySelector('[name=probation_days]').required=false; return confirm('Wirklich degradieren?')" class="bg-amber-500/10 hover:bg-amber-500/20 text-amber-600 dark:text-amber-400 border border-amber-500/30 px-3.5 py-2 rounded-xl text-xs font-semibold transition">⬇️ Degradieren</button>
                    </form>
                </div>
                <div class="flex flex-wrap gap-2">
                    <a href="/team/{member.id}/roles" class="bg-indigo-500/10 hover:bg-indigo-600 hover:text-white text-indigo-600 dark:text-indigo-400 border border-indigo-500/30 px-3.5 py-2 rounded-xl text-xs font-semibold transition">⚙️ Rollen verwalten</a>
                    <form action="/action" method="post" class="flex flex-wrap gap-2 items-center" onsubmit="return confirm('Dieses Mitglied wirklich aus dem Team entfernen? Es bleibt auf dem Discord-Server.');">
                        <input type="hidden" name="action" value="kick"><input type="hidden" name="user_id" value="{member.id}">
                        <input type="text" name="action_reason" maxlength="500" placeholder="Pflicht: Grund für den Kick..." required class="{ws.INPUT} w-64">
                        <button class="bg-rose-500/10 hover:bg-rose-600 hover:text-white text-rose-600 dark:text-rose-400 border border-rose-500/30 px-3.5 py-2 rounded-xl text-xs font-semibold transition">🚪 Kicken</button>
                    </form>
                </div>
            </div>
            <hr class="border-slate-100 dark:border-slate-800 my-4">"""
    warn_form = f"""
        <h3 class="text-sm font-bold text-slate-900 dark:text-white">Verwarnung ausstellen</h3>
        <form action="/action" method="post" class="space-y-2.5 text-xs">
            <input type="hidden" name="user_id" value="{member.id}"><input type="hidden" name="action" value="warn_with_proof"><input type="hidden" name="redirect_to_member" value="1">
            <input type="text" name="warn_reason" maxlength="500" placeholder="Grund für die Verwarnung..." required class="{ws.INPUT}">
            <label class="block text-xs font-semibold">Gültigkeit der Warnung (Tage)<input type="number" name="warn_duration_days" min="1" max="365" value="7" required class="{ws.INPUT} w-full mt-1"><span class="text-slate-400 font-normal">Nach Ablauf wird die Warn automatisch deaktiviert.</span></label>
            <input type="url" name="warn_proof" placeholder="Beweis-Link (Screenshot / Video URL)..." class="{ws.INPUT}">
            <button class="bg-amber-500 hover:bg-amber-600 px-4 py-2 rounded-xl font-semibold text-white shadow-sm transition">⚠️ Verwarnung eintragen</button>
        </form>
        <hr class="border-slate-100 dark:border-slate-800 my-4">""" if ctx.perms["can_warn"] else ""

    note_form = f"""
        <form action="/action" method="post" class="flex gap-2 pt-1 text-xs">
            <input type="hidden" name="user_id" value="{member.id}"><input type="hidden" name="action" value="add_note"><input type="hidden" name="redirect_to_member" value="1">
            <input type="text" name="note_text" maxlength="500" placeholder="Neue Notiz..." required class="{ws.INPUT}">
            <button class="{ws.BTN} px-4">Hinzufügen</button>
        </form>""" if ctx.perms["can_add_notes"] else ""

    warn_color = "text-rose-500" if active_warn_count >= 5 else "text-amber-500"
    body = f"""
    <div class="flex items-center gap-4 mb-8">
        <a href="/team" class="bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300 p-2.5 rounded-xl transition shadow-sm">←</a>
        <img src="{ws.esc(member.display_avatar.url)}" alt="" class="w-12 h-12 rounded-full border border-slate-200 dark:border-slate-700 shadow-sm">
        <div>
            <h1 class="text-xl font-bold text-slate-900 dark:text-white leading-tight">{ws.esc(member.display_name)}</h1>
            <p class="text-xs text-slate-400 font-mono">@{ws.esc(member.name)}</p>
        </div>
    </div>
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div class="lg:col-span-2 space-y-6">
            <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div class="{ws.CARD} p-5"><div class="text-xs text-slate-400 font-semibold mb-1">Voice-Support erledigt</div><div class="text-2xl font-bold text-sky-600 dark:text-sky-400">{voice_case_completed}</div><div class="text-[10px] text-slate-400 mt-1">Seit {ws.esc(support_period_start_label)}</div></div>
                <div class="{ws.CARD} p-5"><div class="text-xs text-slate-400 font-semibold mb-1">Aktive Supportfälle</div><div class="text-2xl font-bold">{voice_case_active}</div><div class="text-[10px] text-slate-400 mt-1">Aktuell zugewiesen</div></div>
                <div class="{ws.CARD} p-5"><div class="text-xs text-slate-400 font-semibold mb-1">Tickets erledigt</div><div class="text-2xl font-bold text-violet-600 dark:text-violet-400">{ticket_case_completed}</div><div class="text-[10px] text-slate-400 mt-1">Seit {ws.esc(support_period_start_label)}</div></div>
                <div class="{ws.CARD} p-5"><div class="text-xs text-slate-400 font-semibold mb-1">Aktive Tickets</div><div class="text-2xl font-bold">{ticket_case_active}</div><div class="text-[10px] text-slate-400 mt-1">Aktuell übernommen</div></div>
                <div class="{ws.CARD} p-5"><div class="text-xs text-slate-400 font-semibold mb-1">Wochenstunden</div><div class="text-2xl font-bold text-indigo-600 dark:text-indigo-400">{weekly:.1f}h</div></div>
                <div class="{ws.CARD} p-5"><div class="text-xs text-slate-400 font-semibold mb-1">Verwarnungen</div><div class="text-2xl font-bold {warn_color}">{len(warns)}/5</div></div>
            </div>
            <div class="{ws.CARD} p-6 space-y-4">
                {actions_html}{warn_form}
                <h3 class="text-sm font-bold text-slate-900 dark:text-white">Notizen</h3>
                <div class="space-y-2 max-h-36 overflow-y-auto">{notes_html or "<p class='text-xs text-slate-400 italic'>Keine Notizen hinterlegt.</p>"}</div>
                {note_form}
            </div>
            <div class="{ws.CARD} p-6 space-y-3">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white">Verwarnungs-Historie ({active_warn_count} aktiv / {len(warns)} gesamt)</h3>
                <div class="space-y-2 max-h-64 overflow-y-auto">{warns_html or "<p class='text-xs text-slate-400 italic'>Keine Verwarnungen vorhanden.</p>"}</div>
            </div>
        </div>
        <div class="space-y-4">
            <div class="text-right text-xl font-extrabold uppercase tracking-widest opacity-90 break-words" style="color:{top_color};">» {ws.esc(ctx.guild_name)} ✕ {ws.esc(top.name)}</div>
            <div class="{ws.CARD} p-6 space-y-4 text-xs">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white border-b border-slate-100 dark:border-slate-800 pb-2">Information</h3>
                <div><div class="text-slate-400 mb-0.5">Nutzername</div><div class="font-medium">[{ws.esc(top.name)}] {ws.esc(member.display_name)}</div></div>
                <div><div class="text-slate-400 mb-0.5">ID</div><div class="text-slate-600 dark:text-slate-300 font-mono">{member.id}</div></div>
                <div><div class="text-slate-400 mb-0.5">Team seit</div><div>{ws.esc(ws.team_since_for(member, info))}</div></div>
                <div><div class="text-slate-400 mb-0.5">Auf dem Server seit</div><div>{member.joined_at.strftime('%d.%m.%Y') if member.joined_at else 'unbekannt'}</div></div>
            </div>
            <div class="{ws.CARD} p-6 space-y-2">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white">Letzte Schichten</h3>
                {shifts_html or "<p class='text-xs text-slate-400 italic'>Noch keine Schichten.</p>"}
            </div>
        </div>
    </div>"""
    return ws.render_page(member.display_name, ctx, "team", body)

# =============================================================
# ROUTE: TEAM-BESPRECHUNGS-TOOL
# =============================================================

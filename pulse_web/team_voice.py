"""Team voice routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.post("/team/voice-support/audio")
async def manage_voice_support_audio(
    request: ws.Request,
    audio_type: str = ws.Form(...),
    audio_action: str = ws.Form("upload"),
    audio_file: ws.UploadFile | None = ws.File(None),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, perm="can_promote")
    def audio_redirect(message, ok=True):
        response = ws.back("/team", message, ok)
        response.headers["location"] = response.headers.get("location", "/team") + "#voice-audio"
        return response

    if audio_type not in {"opening", "after_hours"}:
        return audio_redirect( "Ungültiger Audio-Typ.", False)
    if audio_action not in {"upload", "remove"}:
        return audio_redirect( "Ungültige Audio-Aktion.", False)

    config_key = "custom_opening_audio_path" if audio_type == "opening" else "custom_after_hours_audio_path"
    expected_prefix = f"{ctx.guild.id}_support_{audio_type}_"
    audio_dir = ws.VOICE_SUPPORT_AUDIO_DIR.resolve()

    def remove_owned_audio(raw_path):
        raw = str(raw_path or "").strip()
        if not raw:
            return
        try:
            candidate = ws.Path(raw)
            if not candidate.is_absolute():
                candidate = ws.DATA_DIR / candidate
            candidate = candidate.resolve()
            if candidate.parent == audio_dir and candidate.name.startswith(expected_prefix) and candidate.is_file():
                candidate.unlink()
        except (OSError, RuntimeError):
            pass

    config = ws.pulse_db.get_setting("voice_support_config", {})
    if not isinstance(config, dict):
        config = {}
    old_path = str(config.get(config_key) or "").strip()

    if audio_action == "remove":
        config.pop(config_key, None)
        ws.pulse_db.set_setting("voice_support_config", config)
        remove_owned_audio(old_path)
        actor_name = ctx.member.display_name if ctx.member else str(ctx.user.get("global_name") or "Teamleitung")
        ws.log_audit(actor_name, str(ctx.user["id"]), "Voice-Support Audio entfernt",
                  f"{'Während der Supportzeiten' if audio_type == 'opening' else 'Außerhalb der Supportzeiten'} · eigene Datei entfernt")
        return audio_redirect( "Eigene Audio entfernt. Die Standardkonfiguration wird wieder verwendet.")

    if not audio_file or not audio_file.filename:
        return audio_redirect( "Bitte zuerst eine Audiodatei auswählen.", False)
    extension = ws.Path(audio_file.filename).suffix.lower()
    if extension not in ws.VOICE_SUPPORT_AUDIO_EXTENSIONS:
        return audio_redirect( "Dateiformat nicht unterstützt. Erlaubt sind MP3, WAV, OGG, FLAC und M4A.", False)

    try:
        raw = await audio_file.read(ws.MAX_VOICE_SUPPORT_AUDIO_BYTES + 1)
    except Exception:
        return audio_redirect( "Die Audiodatei konnte nicht gelesen werden.", False)
    finally:
        try:
            await audio_file.close()
        except Exception:
            pass

    if len(raw) > ws.MAX_VOICE_SUPPORT_AUDIO_BYTES:
        return audio_redirect( f"Die Audiodatei ist zu groß. Maximum: {ws.MAX_VOICE_SUPPORT_AUDIO_BYTES // (1024 * 1024)} MB.", False)
    if len(raw) < 100:
        return audio_redirect( "Die Datei ist leer oder zu kurz, um eine gültige Audiodatei zu sein.", False)

    def valid_audio_signature(ext, data):
        if ext == ".mp3":
            return data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)
        if ext == ".wav":
            return data[:4] in {b"RIFF", b"RF64"} and data[8:12] == b"WAVE"
        if ext == ".ogg":
            return data.startswith(b"OggS")
        if ext == ".flac":
            return data.startswith(b"fLaC")
        if ext == ".m4a":
            return len(data) >= 12 and data[4:8] == b"ftyp"
        return False

    if not valid_audio_signature(extension, raw):
        return audio_redirect( "Die Dateiendung passt nicht zum Audioinhalt oder die Datei ist beschädigt.", False)

    try:
        ws.VOICE_SUPPORT_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        target = ws.VOICE_SUPPORT_AUDIO_DIR / f"{ctx.guild.id}_support_{audio_type}_{ws.uuid.uuid4().hex[:8]}{extension}"
        temporary = target.with_name(target.name + ".uploading")
        temporary.write_bytes(raw)
        ws.os.replace(temporary, target)
        relative_path = target.resolve().relative_to(ws.DATA_DIR.resolve()).as_posix()
        config[config_key] = relative_path
        ws.pulse_db.set_setting("voice_support_config", config)
        if old_path and old_path != relative_path:
            remove_owned_audio(old_path)
        actor_name = ctx.member.display_name if ctx.member else str(ctx.user.get("global_name") or "Teamleitung")
        human_type = "Während der Supportzeiten" if audio_type == "opening" else "Außerhalb der Supportzeiten"
        ws.log_audit(actor_name, str(ctx.user["id"]), "Voice-Support Audio gespeichert",
                  f"{human_type} · {target.name} · {len(raw)} Bytes")
        return audio_redirect( f"{human_type}: Audiodatei erfolgreich gespeichert.")
    except (OSError, ValueError, RuntimeError) as exc:
        try:
            if "temporary" in locals() and temporary.exists():
                temporary.unlink()
        except OSError:
            pass
        print(f"⚠️ Voice-Support Audio-Upload fehlgeschlagen: {type(exc).__name__}: {exc}")
        return audio_redirect( "Audio konnte nicht gespeichert werden. Prüfe den verfügbaren Speicherplatz.", False)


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
    was_team_member = bool(team_role_ids and any(r.id in team_role_ids for r in member.roles))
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


@router.post("/team/{user_id}/roles")
async def team_role_manager_save(
    request: ws.Request,
    user_id: int,
    add_role_ids: ws.List[int] = ws.Form(default=[]),
    remove_role_ids: ws.List[int] = ws.Form(default=[]),
    action_reason: str = ws.Form(...),
    user_session: str = ws.Cookie(None),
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
    was_team_member = bool(team_role_ids and any(r.id in team_role_ids for r in member.roles))
    conflict = add_set & remove_set
    if conflict:
        return ws.back(f"/team/{user_id}/roles", "Eine Rolle darf nicht gleichzeitig hinzugefügt und entfernt werden.", False)

    team_role_ids = ws.ordered_team_role_ids(guild, config.get("team_role_ids", []))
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

    old_roles = [r for r in member.roles if r.id in all_ids]
    to_add = [r for r in selected if r.id in add_set and r not in member.roles]
    to_remove = [r for r in selected if r.id in remove_set and r in member.roles]

    try:
        if to_add:
            await member.add_roles(*to_add, reason=f"Rollenänderung durch {ctx.user.get('global_name') or ctx.user.get('username') or 'Team'}: {action_reason}")
        if to_remove:
            await member.remove_roles(*to_remove, reason=f"Rollenänderung durch {ctx.user.get('global_name') or ctx.user.get('username') or 'Team'}: {action_reason}")

        resulting_role_ids = ({r.id for r in member.roles} | {r.id for r in to_add}) - {r.id for r in to_remove}
        is_team_member = bool(team_role_ids and any(rid in team_role_ids for rid in resulting_role_ids))
        actor = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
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
            action="Mehrfach-Rollenänderung",
            actor=actor,
            fields=[
                ("➕ Hinzugefügt", add_text, False),
                ("➖ Entfernt", remove_text, False),
                ("📝 Grund", action_reason, False),
            ],
            thumbnail=member.display_avatar.url,
        )
        return ws.back(f"/team/{user_id}/roles", "Rollenänderung erfolgreich gespeichert.")
    except ws.discord.Forbidden:
        return ws.back(f"/team/{user_id}/roles", "Discord verweigert die Rollenänderung. Prüfe Bot-Rolle und Rollenrechte.", False)
    except Exception as exc:
        print(f"Rollenverwaltung fehlgeschlagen: {exc}")
        return ws.back(f"/team/{user_id}/roles", "Rollenänderung fehlgeschlagen.", False)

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

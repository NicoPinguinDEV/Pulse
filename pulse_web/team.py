"""Team directory, member details, duty, meetings, leave and applicant notifications."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()



@router.get("/team", response_class=ws.HTMLResponse)
async def team_list_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    guild = ctx.guild
    weekly_goal = float(ctx.config.get("weekly_goal_hours", 3.0))
    team_role_ids = ws.ordered_team_role_ids(guild, ctx.config.get("team_role_ids", []))
    shifts_db = ws.load_shifts()
    active = shifts_db["active_shifts"]
    loas = ws.get_loas()
    team_db = ws.load_json(ws.DATA_FILE, {})
    voice_audio_cfg = ws.pulse_db.get_setting("voice_support_config", {})
    if not isinstance(voice_audio_cfg, dict):
        voice_audio_cfg = {}
    support_period_start = ws.pulse_db.get_support_case_period_start()
    voice_support_counts = ws.pulse_db.voice_support_case_counts(support_period_start, guild.id)
    voice_active_counts = ws.active_voice_support_case_counts(guild.id)
    ticket_counts = ws.pulse_db.ticket_member_activity_counts(support_period_start, guild.id)
    support_period_start_label = ws.format_support_case_period_start(support_period_start)
    voice_period_total = sum(int(item.get("completed", 0)) for item in voice_support_counts.values())
    ticket_period_total = sum(int(item.get("completed", 0)) for item in ticket_counts.values())
    activity = ws.get_activity_today(guild.id)
    activity_exists = bool(activity["check_id"])
    activity_confirmed = activity["confirmed"]
    apps_cache: list = []

    def apps_once():  # Phase 10: applications.json once per page instead of once per member without team_since
        if not apps_cache:
            apps_cache.append(ws.load_json(ws.APPS_FILE, {}))
        return apps_cache[0]

    members = []
    for member in guild.members:
        roles = [r for r in member.roles if r.id in team_role_ids]
        if not roles:
            continue
        top = max(roles, key=lambda r: r.position)
        secs = ws.calculate_weekly_seconds(str(member.id), shifts_db["history"], active)
        hrs = secs / 3600
        loa = loas.get(str(member.id))
        on_loa = bool(loa and loa["active"])
        members.append({
            "id": member.id, "name": member.display_name, "username": member.name,
            "avatar": member.display_avatar.url, "role": top.name, "role_id": top.id,
            "team_rank_idx": ws.team_rank(member, team_role_ids, guild), "pos": top.position,
            "team_since": ws.team_since_for(member, team_db.get(str(member.id)) if isinstance(team_db, dict) else None,
                                         apps_once),
            "color": ws.role_hex(top),
            # E-3: the warning badge is only shown to the person themself and can_warn/admins.
            "warns": (len(ws.active_warns(ws.user_entry(team_db, str(member.id)))) if isinstance(team_db, dict) else 0)
                     if ws.can_see_warnings(ctx.perms, ctx.user.get("id"), member.id) else 0,
            "hrs": hrs, "reached": hrs >= weekly_goal, "on_loa": on_loa,
            "voice_cases_completed": int(voice_support_counts.get(str(member.id), {}).get("completed", 0)),
            "voice_cases_active": voice_active_counts.get(str(member.id), 0),
            "ticket_cases_completed": int(ticket_counts.get(str(member.id), {}).get("completed", 0)),
            "ticket_cases_active": int(ticket_counts.get(str(member.id), {}).get("active", 0)),
            "loa_until": ws.fmt_date(loa["bis"]) if on_loa else "",
            "duty": active.get(str(member.id), {}).get("status"),
            "activity": (
                "confirmed"
                if activity_exists and (activity["eligible"] is None or member.id in activity["eligible"]) and member.id in activity_confirmed
                else "open"
                if activity_exists and (activity["eligible"] is None or member.id in activity["eligible"])
                else "not_in_snapshot"
                if activity_exists
                else "none"
            ),
            "discord_status": str(member.status),
            "discord_activity": next(
                (
                    getattr(a, "name", None) or getattr(a, "state", None)
                    for a in (member.activities or [])
                    if getattr(a, "name", None) or getattr(a, "state", None)
                ),
                None,
            ),
        })
    members.sort(key=lambda m: (-m["pos"], m["name"].lower()))

    below = len([m for m in members if not m["reached"] and not m["on_loa"]])
    activity_confirmed_count = sum(1 for m in members if m["activity"] == "confirmed")
    activity_open_count = sum(1 for m in members if m["activity"] == "open")
    activity_outside_snapshot_count = sum(1 for m in members if m["activity"] == "not_in_snapshot")
    activity_summary = (
        f"✅ {activity_confirmed_count} bestätigt · ⏳ {activity_open_count} offen"
        + (f" · ⚪ {activity_outside_snapshot_count} nicht im Check" if activity_outside_snapshot_count else "")
        if activity_exists else "⚪ Heute noch kein Activity Check"
    )
    summary = (f"{len(members)} Mitglieder · ✅ {len([m for m in members if m['reached']])} Ziel erreicht · "
               f"⚠️ {below} unter Ziel · 🟢 {len([m for m in members if m['duty']])} im Dienst · 🌴 {len([m for m in members if m['on_loa']])} abgemeldet · Activity: {activity_summary} · "
               f"🎧 {voice_period_total} Voice-Supportfälle · 🎫 {ticket_period_total} Tickets abgeschlossen seit {support_period_start_label}")

    confirmed_names = [m["name"] for m in members if m["activity"] == "confirmed"]
    open_names = [m["name"] for m in members if m["activity"] == "open"]
    not_in_snapshot_names = [m["name"] for m in members if m["activity"] == "not_in_snapshot"]
    activity_panel = f"""
    <section id="activity" class="{ws.CARD} p-5 mb-5">
        <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
            <div><h2 class="text-base font-bold text-slate-900 dark:text-white">✅ Activity Check – Teamübersicht</h2>
            <p class="text-[11px] text-slate-500 dark:text-slate-400">{activity["check_date"]} · direkt aus dem Bot-Activity-Check</p></div>
            <div class="flex gap-2 text-[11px] font-semibold"><span class="px-3 py-1.5 rounded-xl border {ws.BADGE_OK}">✅ {activity_confirmed_count} bestätigt</span><span class="px-3 py-1.5 rounded-xl border {ws.BADGE_BAD}">⏳ {activity_open_count} offen</span></div>
        </div>
        <div class="grid md:grid-cols-2 gap-4 mt-4">
            <div class="rounded-xl bg-emerald-500/5 border border-emerald-500/20 p-3"><div class="text-[10px] font-bold uppercase tracking-wider text-emerald-600 mb-2">Bestätigt</div><div class="text-xs leading-6">{ws.esc(", ".join(confirmed_names) or "Noch niemand bestätigt.")}</div></div>
            <div class="rounded-xl bg-rose-500/5 border border-rose-500/20 p-3"><div class="text-[10px] font-bold uppercase tracking-wider text-rose-600 mb-2">Noch offen</div><div class="text-xs leading-6">{ws.esc(", ".join(open_names) or ("Niemand offen." if activity_exists else "Heute wurde noch kein Check gesendet."))}</div></div>
            <div class="rounded-xl bg-slate-500/5 border border-slate-500/20 p-3 md:col-span-2"><div class="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">Nicht Teil dieses Checks</div><div class="text-xs leading-6">{ws.esc(", ".join(not_in_snapshot_names) or "Niemand.")}</div></div>
        </div>
    </section>"""

    rows_html = ""
    actor_team_rank = ws.team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
    for m in members:
        style = ws.BADGE_WARN if m["on_loa"] else (ws.BADGE_OK if m["reached"] else ws.BADGE_BAD)
        can_manage_target = bool(
            not ctx.perms.get("is_admin")
            and ctx.member
            and ws.team_rank(ctx.member, team_role_ids, guild) > m["team_rank_idx"]
        ) or bool(ctx.perms.get("is_admin"))
        can_promote_target = bool(
            can_manage_target
            and m["team_rank_idx"] >= 0
            and m["team_rank_idx"] + 1 < len(team_role_ids)
            and (
                ctx.perms.get("is_admin")
                or (ctx.member and ws.team_rank(ctx.member, team_role_ids, guild) > m["team_rank_idx"] + 1)
            )
        )
        can_demote_target = bool(can_manage_target and m["team_rank_idx"] >= 0)
        role_actions = ""
        if can_manage_target:
            promote_form = f'''
                <form action="/action" method="post" class="inline" onsubmit="return fillActionReason(this, 'Beförderung');">
                    <input type="hidden" name="action" value="promote">
                    <input type="hidden" name="user_id" value="{m['id']}">
                    <input type="hidden" name="redirect_to_member" value="">
                    <input type="hidden" name="action_reason" value="">
                    <select name="probation_days" required class="{ws.INPUT} text-xs"><option value="">Probezeit wählen</option><option value="3">3 Tage Probezeit</option><option value="7">7 Tage Probezeit</option></select>
                    <button class="w-full text-left px-3 py-2 rounded-lg text-xs hover:bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" {'disabled title="Höchster Rang erreicht"' if not can_promote_target else ''}>⬆️ Befördern</button>
                </form>''' if can_promote_target else ""
            demote_form = f'''
                <form action="/action" method="post" class="inline" onsubmit="return fillActionReason(this, 'Degradierung');">
                    <input type="hidden" name="action" value="demote">
                    <input type="hidden" name="user_id" value="{m['id']}">
                    <input type="hidden" name="redirect_to_member" value="">
                    <input type="hidden" name="action_reason" value="">
                    <button class="w-full text-left px-3 py-2 rounded-lg text-xs hover:bg-amber-500/10 text-amber-600 dark:text-amber-400">⬇️ Degradieren</button>
                </form>''' if can_demote_target else ""
            kick_form = f'''
                <form action="/action" method="post" class="inline" onsubmit="return fillActionReason(this, 'Kick') && confirm('Dieses Mitglied wirklich vom Discord-Server kicken?');">
                    <input type="hidden" name="action" value="kick">
                    <input type="hidden" name="user_id" value="{m['id']}">
                    <input type="hidden" name="redirect_to_member" value="">
                    <input type="hidden" name="action_reason" value="">
                    <button class="w-full text-left px-3 py-2 rounded-lg text-xs hover:bg-rose-500/10 text-rose-600 dark:text-rose-400">🚪 Team-Kick</button>
                </form>'''
            role_actions = f'''
                <details class="relative">
                    <summary class="list-none cursor-pointer select-none inline-flex items-center gap-2 px-3.5 py-2 bg-indigo-500/10 hover:bg-indigo-600 hover:text-white rounded-xl text-indigo-600 dark:text-indigo-400 text-xs transition font-semibold shadow-sm">
                        👁️ Aktionen
                    </summary>
                    <div class="absolute right-0 top-full mt-2 z-30 w-52 p-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#141824] shadow-2xl">
                        <a href="/member/{m['id']}" class="block px-3 py-2 rounded-lg text-xs hover:bg-slate-100 dark:hover:bg-slate-800">👤 Teamakte öffnen</a>
                        {promote_form}
                        {demote_form}
                        <a href="/team/{m['id']}/roles" class="block px-3 py-2 rounded-lg text-xs hover:bg-indigo-500/10 text-indigo-600 dark:text-indigo-400">⚙️ Rollen ändern</a>
                        <div class="my-1 border-t border-slate-100 dark:border-slate-800"></div>
                        {kick_form}
                    </div>
                </details>'''
        else:
            role_actions = f'<a href="/member/{m["id"]}" class="px-3.5 py-2 bg-indigo-500/10 hover:bg-indigo-600 hover:text-white rounded-xl text-indigo-600 dark:text-indigo-400 text-xs transition font-semibold shadow-sm">👁️ Details</a>'
        bar_color = "bg-amber-500" if m["on_loa"] else ("bg-emerald-500" if m["reached"] else "bg-rose-500")
        pct = min(100, int(m["hrs"] / weekly_goal * 100)) if weekly_goal > 0 else 100
        loa_badge = (f'<span class="border {ws.BADGE_WARN} text-[10px] px-2.5 py-0.5 rounded-full font-semibold">Abgemeldet bis {ws.esc(m["loa_until"])}</span>'
                     if m["on_loa"] else "")
        duty_badge = ""
        if m["duty"]:
            duty_badge = (f'<span class="border {ws.BADGE_WARN if m["duty"] == "break" else ws.BADGE_OK} text-[10px] px-2.5 py-0.5 rounded-full font-semibold">'
                          f'{"☕ Pause" if m["duty"] == "break" else "🟢 Im Dienst"}</span>')
        presence_labels = {
            "online": "🟢 Online",
            "idle": "🟡 Abwesend",
            "dnd": "🔴 Bitte nicht stören",
            "offline": "⚪ Offline",
        }
        presence_text = presence_labels.get(m["discord_status"], "⚪ Offline")
        presence_badge = f'<span class="text-[10px] px-2 py-0.5 rounded-full font-semibold border bg-slate-50 dark:bg-slate-900/30 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700">{presence_text}</span>'
        activity_badge_class = (
            ws.BADGE_OK if m["activity"] == "confirmed"
            else ws.BADGE_BAD if m["activity"] == "open"
            else "bg-slate-100 dark:bg-slate-800 text-slate-500 border-slate-200 dark:border-slate-700"
        )
        activity_badge_text = (
            "✅ Aktiv bestätigt" if m["activity"] == "confirmed"
            else "⏳ Nicht bestätigt" if m["activity"] == "open"
            else "⚪ Nicht Teil dieses Checks" if m["activity"] == "not_in_snapshot"
            else "⚪ Kein Check"
        )
        activity_name = f'<span class="text-[10px] text-slate-400 truncate max-w-[220px]" title="{ws.esc(m["discord_activity"])}">🎮 {ws.esc(m["discord_activity"])}</span>' if m["discord_activity"] else ""
        warn_badge = (f'<span class="border border-rose-500/30 bg-rose-500/10 text-rose-600 dark:text-rose-400 text-[10px] px-2 py-0.5 rounded-full font-semibold">🚨 {m["warns"]}/5 Warnungen</span>' if m["warns"] >= 5 else
                      f'<span class="border border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400 text-[10px] px-2 py-0.5 rounded-full font-semibold">⚠ {m["warns"]}/5 Warnungen</span>' if m["warns"] else '')
        rows_html += f"""
        <div class="team-row {ws.CARD} hover:bg-slate-50 dark:hover:bg-[#1a2030] transition px-5 py-4 flex flex-col md:flex-row md:items-center justify-between gap-3"
             data-search="{ws.esc((m['name'] + ' ' + m['username'] + ' ' + m['role']).lower())}" data-below="{1 if (not m['reached'] and not m['on_loa']) else 0}">
            <div class="flex items-center gap-3.5 md:w-1/5 min-w-0">
                <img src="{ws.esc(m['avatar'])}" alt="" class="w-11 h-11 rounded-full border border-slate-200 dark:border-slate-700 shadow-sm">
                <div class="truncate">
                    <div class="font-semibold text-sm text-slate-900 dark:text-white flex items-center gap-2 flex-wrap"><span>{ws.esc(m['name'])}</span>{presence_badge}{loa_badge}{duty_badge}{warn_badge}<span class="text-[10px] px-2 py-0.5 rounded-full font-semibold border {activity_badge_class}">{activity_badge_text}</span>{activity_name}</div>
                    <div class="text-xs text-slate-400 font-mono">@{ws.esc(m['username'])}</div>
                </div>
            </div>
            <div class="md:w-1/5 space-y-1.5">
                <div class="flex items-center gap-3 flex-wrap">
                    <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border" style="background-color:{m['color']}15;color:{m['color']};border-color:{m['color']}40;">
                        <span class="w-1.5 h-1.5 rounded-full" style="background-color:{m['color']}"></span>{ws.esc(m['role'])}
                    </span>
                    <span class="text-xs font-mono font-bold px-2.5 py-1 rounded-lg border {style}" title="Soll-Ziel: {weekly_goal}h/Woche">⏱️ {m['hrs']:.1f}h / {weekly_goal:g}h</span>
                    <span class="text-xs font-mono font-bold px-2.5 py-1 rounded-lg border border-sky-500/30 bg-sky-500/10 text-sky-600 dark:text-sky-400" title="Abgeschlossene Voice-Supportfälle seit dem letzten Teammeeting; offen = aktuell zugewiesene Fälle">🎧 {m['voice_cases_completed']} erledigt · {m['voice_cases_active']} offen</span>
                    <span class="text-xs font-mono font-bold px-2.5 py-1 rounded-lg border border-violet-500/30 bg-violet-500/10 text-violet-600 dark:text-violet-400" title="Tickets seit dem letzten Teammeeting; offen = aktuell übernommene Tickets">🎫 {m['ticket_cases_completed']} erledigt · {m['ticket_cases_active']} offen</span>
                </div>
                <div class="text-[10px] text-slate-400">🗓️ Team seit <span class="font-semibold text-slate-500 dark:text-slate-300">{ws.esc(m['team_since'])}</span></div>
                <div class="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden"><div class="h-full {bar_color}" style="width:{pct}%"></div></div>
            </div>
            <div class="md:w-2/5 flex flex-wrap md:justify-end gap-2 items-center">
                {role_actions}
            </div>
        </div>"""

    head = """<style>
        details > summary::-webkit-details-marker { display: none; }
        details[open] > summary { background: rgba(79,70,229,.14); }
        .team-row details[open] { z-index: 40; }
    </style>
    <script>
        function fillActionReason(form, label) {
            const reason = prompt("Bitte gib den Grund für " + label + " ein:");
            if (reason === null) return false;
            const clean = reason.trim().slice(0, 500);
            if (!clean) {
                alert("Ein Grund ist Pflicht.");
                return false;
            }
            const field = form.querySelector('[name="action_reason"]');
            if (field) field.value = clean;
            return true;
        }
        function filterTeam() {
            const q = document.getElementById('searchInput').value.toLowerCase();
            const onlyBelow = document.getElementById('onlyBelow').checked;
            document.querySelectorAll('.team-row').forEach(r => {
                const ok = r.dataset.search.includes(q) && (!onlyBelow || r.dataset.below === '1');
                r.style.display = ok ? '' : 'none';
            });
        }
    </script>"""
    hire_panel = ""
    if ctx.perms.get("can_promote") or ctx.perms.get("is_admin"):
        hire_roles = [
            guild.get_role(rid) for rid in team_role_ids
            if guild.get_role(rid) and not guild.get_role(rid).managed and not guild.get_role(rid).is_default()
        ]
        if hire_roles:
            hire_role_options = "".join(
                f'<option value="{role.id}">{ws.esc(role.name)}</option>'
                for role in hire_roles
            )
            hire_panel = f"""
            <section class="{ws.CARD} p-5 mb-6">
                <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-3 mb-4">
                    <div>
                        <h2 class="text-base font-bold text-slate-900 dark:text-white">➕ Teamler manuell einstellen</h2>
                        <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">Discord-ID, Benutzername oder Anzeigename eingeben und die Teamrolle festlegen. Die Person muss bereits auf diesem Discord-Server sein.</p>
                    </div>
                    <span class="text-[10px] font-semibold px-3 py-1 rounded-full border {ws.BADGE_OK}">Führung</span>
                </div>
                <form action="/action" method="post" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
                    <input type="hidden" name="action" value="hire">
                    <label class="text-[11px] font-semibold text-slate-600 dark:text-slate-300">Discord-Nutzer
                        <input name="target_user_id" required maxlength="100" autocomplete="off" class="mt-1 w-full bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2.5 text-xs" placeholder="ID, @Benutzername oder Name">
                    </label>
                    <label class="text-[11px] font-semibold text-slate-600 dark:text-slate-300">Teamrolle
                        <select name="hire_role_id" required class="mt-1 w-full bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2.5 text-xs">
                            <option value="">Teamrolle auswählen…</option>
                            {hire_role_options}
                        </select>
                    </label>
                    <label class="text-[11px] font-semibold text-slate-600 dark:text-slate-300">Pflichtgrund
                        <input name="action_reason" required maxlength="500" class="mt-1 w-full bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2.5 text-xs" placeholder="Grund für die Einstellung">
                    </label>
                    <div class="flex items-end">
                        <button class="w-full px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm" onclick="return confirm('Diese Person wirklich mit der ausgewählten Teamrolle einstellen?')">🎉 Teamler einstellen</button>
                    </div>
                </form>
            </section>"""
        else:
            hire_panel = f'<section class="{ws.CARD} p-4 mb-6 text-sm text-amber-600">⚠️ Es sind keine gültigen Teamrollen konfiguriert. Bitte zuerst die Teamrollen in den Einstellungen festlegen.</section>'


    voice_audio_editor = ""
    if ctx.perms.get("can_promote") or ctx.perms.get("is_admin"):
        def audio_status(config_key, fallback_text):
            raw_path = str(voice_audio_cfg.get(config_key) or "").strip()
            if not raw_path:
                if config_key == "custom_opening_audio_path" and voice_audio_cfg.get("waiting_music_enabled") and voice_audio_cfg.get("waiting_music_path"):
                    return "ℹ️ Keine eigene Datei. Die bisher konfigurierte Wartemusik bleibt als Rückfalloption aktiv."
                return fallback_text
            try:
                candidate = ws.Path(raw_path)
                if not candidate.is_absolute():
                    candidate = ws.DATA_DIR / candidate
                candidate = candidate.resolve()
                if candidate.is_file():
                    return f"✅ Eigene Audiodatei aktiv: {ws.esc(candidate.name)} · {round(candidate.stat().st_size / 1024, 1)} KB"
            except (OSError, RuntimeError):
                pass
            return "⚠️ Der gespeicherte Audiopfad ist nicht verfügbar. Bitte lade die Datei erneut hoch."

        def audio_remove_form(audio_type, config_key):
            if not str(voice_audio_cfg.get(config_key) or "").strip():
                return ""
            return f"""
                <form action="/team/voice-support/audio" method="post" onsubmit="return confirm('Eigene Audio wirklich entfernen?')">
                    <input type="hidden" name="audio_type" value="{audio_type}">
                    <input type="hidden" name="audio_action" value="remove">
                    <button class="px-3 py-2 rounded-xl text-xs font-semibold border border-rose-500/30 bg-rose-500/5 text-rose-600 dark:text-rose-400 hover:bg-rose-500/10">Eigene Audio entfernen</button>
                </form>"""

        opening_audio_status = audio_status(
            "custom_opening_audio_path",
            "⚪ Keine eigene Audio eingerichtet. Während der Supportzeiten wird dann keine eigene Wartemeldung abgespielt."
        )
        after_hours_audio_status = audio_status(
            "custom_after_hours_audio_path",
            "✅ Eingebaute deutsche Standardansage aktiv."
        )
        voice_audio_editor = f"""
        <section id="voice-audio" class="{ws.CARD} p-5 md:p-6 mb-6 space-y-4">
            <div>
                <h2 class="text-base font-bold text-slate-900 dark:text-white">🔊 Voice-Support-Audios</h2>
                <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">Eigene Audiodateien direkt hier verwalten. Änderungen werden gespeichert und vom Voice-Support ohne Änderung an den Öffnungszeiten verwendet. Erlaubt: MP3, WAV, OGG, FLAC oder M4A · maximal {ws.MAX_VOICE_SUPPORT_AUDIO_BYTES // (1024 * 1024)} MB.</p>
            </div>
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div class="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 space-y-3">
                    <h3 class="text-sm font-bold text-slate-900 dark:text-white">🟢 Während der Supportzeiten</h3>
                    <p class="text-xs text-slate-500">Wird im privaten Support-Sprachraum wiederholt, solange der Bürger auf einen Supporter wartet. Sobald ein Teamler übernimmt, stoppt die Wiedergabe.</p>
                    <p class="text-xs font-semibold">{opening_audio_status}</p>
                    <form action="/team/voice-support/audio" method="post" enctype="multipart/form-data" class="space-y-3">
                        <input type="hidden" name="audio_type" value="opening">
                        <input type="hidden" name="audio_action" value="upload">
                        <input type="file" name="audio_file" aria-label="Audiodatei wählen" accept=".mp3,.wav,.ogg,.flac,.m4a,audio/*" required class="block w-full text-xs text-slate-600 dark:text-slate-300">
                        <button class="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold">Audio während Supportzeiten speichern</button>
                    </form>
                    {audio_remove_form("opening", "custom_opening_audio_path")}
                </div>
                <div class="rounded-2xl border border-slate-200 dark:border-slate-700 p-4 space-y-3">
                    <h3 class="text-sm font-bold text-slate-900 dark:text-white">🌙 Außerhalb der Supportzeiten</h3>
                    <p class="text-xs text-slate-500">Wird einmal im gemeinsamen Warteraum abgespielt, wenn ein neuer Supportfall außerhalb der Öffnungszeiten aufgenommen wird. Ohne eigene Datei bleibt die deutsche Standardansage aktiv.</p>
                    <p class="text-xs font-semibold">{after_hours_audio_status}</p>
                    <form action="/team/voice-support/audio" method="post" enctype="multipart/form-data" class="space-y-3">
                        <input type="hidden" name="audio_type" value="after_hours">
                        <input type="hidden" name="audio_action" value="upload">
                        <input type="file" name="audio_file" aria-label="Audiodatei wählen" accept=".mp3,.wav,.ogg,.flac,.m4a,audio/*" required class="block w-full text-xs text-slate-600 dark:text-slate-300">
                        <button class="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold">Audio außerhalb Supportzeiten speichern</button>
                    </form>
                    {audio_remove_form("after_hours", "custom_after_hours_audio_path")}
                </div>
            </div>
        </section>"""

    body = f"""
    <div class="flex flex-col md:flex-row md:justify-between md:items-center gap-4 mb-6">
        <div>
            <div class="text-xs text-slate-400 mb-1">Team / <span class="text-indigo-600 dark:text-indigo-400 font-medium">Teamliste</span></div>
            <h1 class="text-2xl font-bold text-slate-900 dark:text-white">Teamliste & Wochenziel ({weekly_goal:g}h)</h1>
            <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">{summary}</p>
            <div class="mt-2 inline-flex flex-wrap items-center gap-2 text-[11px] font-semibold">
                <span class="px-3 py-1.5 rounded-xl border {ws.BADGE_OK if activity_exists else "bg-slate-100 dark:bg-slate-800 text-slate-500 border-slate-200 dark:border-slate-700"}">{"✅ Activity Check ausgewertet" if activity_exists else "⚪ Kein Activity Check heute"}</span>
                <a href="/team" class="px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 hover:bg-indigo-600 hover:text-white transition">🔄 Aktualisieren</a>
            </div>
        </div>
        <div class="flex items-center gap-3">
            <label class="text-xs flex items-center gap-1.5 cursor-pointer text-slate-600 dark:text-slate-300"><input type="checkbox" id="onlyBelow" onchange="filterTeam()" class="rounded"> Nur unter Ziel</label>
            <input type="text" id="searchInput" oninput="filterTeam()" placeholder="Teammitglied suchen..." class="bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-700 text-xs text-slate-900 dark:text-white rounded-xl px-4 py-2.5 w-56 focus:outline-none focus:border-indigo-500 shadow-sm">
        </div>
    </div>
    {hire_panel}
    {voice_audio_editor}
    <div class="space-y-3">{rows_html or f"<div class='text-center py-12 text-slate-400 text-sm {ws.CARD}'>Keine Teammitglieder gefunden. Team-Rollen kannst du unter Einstellungen festlegen.</div>"}</div>"""
    return ws.render_page("Teamliste", ctx, "team", body, head)

"""Dashboard overview routes and helpers."""

import asyncio

import webserver as ws
from pulse_shared.services.dashboard_overview import load_dashboard_overview
from fastapi import APIRouter

router = APIRouter()

@router.get("/dashboard", response_class=ws.HTMLResponse)
async def dashboard_main(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    guild = ctx.guild
    mod_id = ctx.user["id"]

    overview = await asyncio.to_thread(
        load_dashboard_overview,
        ws.load_shifts,
        ws.get_melonly_repository,
        lambda: ws.load_json(ws.APPS_FILE, {}),
        ws.get_loas,
    )
    shifts_db = overview.shifts
    melonly_repository = overview.melonly_repository
    logs_total = overview.log_count
    apps_db = overview.applications
    active_shifts = shifts_db["active_shifts"]
    loas = overview.leaves
    team_role_ids = ctx.config.get("team_role_ids", [])

    active_staff_count = len([s for s in active_shifts.values() if s.get("status") in ("online", "break")])
    loa_count = len([l for l in loas.values() if l["active"]])
    pending_apps_count = len([a for a in apps_db.values() if a.get("status") in {"pending", "interview"}])

    current_shift = active_shifts.get(mod_id)
    shift_status = current_shift.get("status") if current_shift else "offline"
    elapsed = ws.shift_elapsed(current_shift) if current_shift else 0
    status_label = {"online": "IM DIENST", "break": "PAUSE", "offline": "OFFLINE"}.get(shift_status, "OFFLINE")

    if shift_status == "offline":
        shift_buttons = '<button name="shift_action" value="start" class="col-span-2 bg-emerald-600 hover:bg-emerald-500 text-white font-bold py-3 px-4 rounded-xl transition shadow-md shadow-emerald-900/10 text-xs">▶️ Schicht Starten</button>'
    else:
        middle = ('<button name="shift_action" value="break" class="bg-amber-500/10 hover:bg-amber-500/20 text-amber-600 dark:text-amber-400 border border-amber-500/30 font-semibold py-2.5 px-3 rounded-xl transition text-xs">⏸️ Pause</button>'
                  if shift_status == "online" else
                  '<button name="shift_action" value="resume" class="bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 font-semibold py-2.5 px-3 rounded-xl transition text-xs">▶️ Fortsetzen</button>')
        shift_buttons = middle + '<button name="shift_action" value="end" class="bg-rose-500/10 hover:bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30 font-semibold py-2.5 px-3 rounded-xl transition text-xs">⏹️ Beenden</button>'

    # Wochen-Rangliste (inkl. laufender Schichten)
    board = []
    for member in guild.members:
        if any(r.id in team_role_ids for r in member.roles):
            secs = ws.calculate_weekly_seconds(str(member.id), shifts_db["history"], active_shifts)
            if secs > 0:
                board.append((member.display_name, secs))
    board.sort(key=lambda x: x[1], reverse=True)
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    leaderboard_html = "".join(f"""
        <div class="flex items-center justify-between bg-slate-50 dark:bg-[#0b0e14] px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 text-xs">
            <div class="flex items-center gap-2"><span class="font-bold text-sm">{medals[i]}</span>
            <span class="text-slate-700 dark:text-slate-200 font-medium truncate max-w-[140px]">{ws.esc(n)}</span></div>
            <span class="text-indigo-600 dark:text-indigo-400 font-mono font-bold">{s / 3600:.1f}h</span>
        </div>""" for i, (n, s) in enumerate(board[:3], 1))

    # Wer ist gerade im Dienst?
    duty_html = ""
    for uid, s in active_shifts.items():
        on_break = s.get("status") == "break"
        duty_html += f"""
        <div class="flex items-center justify-between text-xs bg-slate-50 dark:bg-[#0b0e14] px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800">
            <span class="flex items-center gap-2 font-medium truncate"><span class="w-2 h-2 rounded-full {'bg-amber-500' if on_break else 'bg-emerald-500 animate-pulse'}"></span>{ws.esc(ws.display_of(guild, uid))}</span>
            <span class="font-mono text-slate-500">{'☕ ' if on_break else ''}{ws.fmt_duration(ws.shift_elapsed(s))}</span>
        </div>"""

    # Logs / Melonly
    logs_html = ""
    edit_log_id = str(request.query_params.get("edit_log") or "")
    is_manager = ctx.perms["can_promote"] or ctx.perms["is_admin"]
    type_labels = {"Warn":"⚠️ Warn","Kick":"🚪 Kick","Ban":"🚫 Ban","Ban BOLO":"🚨 Ban BOLO","Notiz":"📝 Notiz"}

    # Search the complete archive for a player's history, not only the latest 50 records.
    player_history_query = str(request.query_params.get("player_history") or "").strip()[:80]
    normalized_query = player_history_query.lstrip("@").strip().casefold()

    player_history_matches = melonly_repository.player_history(player_history_query) if normalized_query else []
    history_active = bool(normalized_query)
    logs_to_render = (
        reversed(player_history_matches)
        if history_active else reversed(melonly_repository.latest(50))
    )
    history_query_param = f"player_history={ws.quote(player_history_query, safe='')}&" if history_active else ""
    history_return_to = (
        f"/dashboard?player_history={ws.quote(player_history_query, safe='')}#playerlog"
        if history_active else "/dashboard#playerlog"
    )

    history_players = sorted(
        {str(log.get("target_user") or "").strip().lstrip("@") for log in player_history_matches
         if str(log.get("target_user") or "").strip()},
        key=str.casefold,
    )
    if history_active:
        history_warns = sum(1 for log in player_history_matches if log.get("type") == "Warn")
        history_kicks = sum(1 for log in player_history_matches if log.get("type") == "Kick")
        history_bans = sum(1 for log in player_history_matches if log.get("type") in {"Ban", "Ban BOLO"})
        history_notes = sum(1 for log in player_history_matches if log.get("type") == "Notiz")
        matched_people = ", ".join("@" + name for name in history_players[:4]) or player_history_query
        if len(history_players) > 4:
            matched_people += f" (+{len(history_players) - 4} weitere)"
        player_history_summary = f"""
            <div class="{ws.CARD} p-4 space-y-3">
                <div class="flex items-start justify-between gap-3">
                    <div class="min-w-0">
                        <div class="text-sm font-bold text-slate-900 dark:text-white">🔎 Spieler-Verlauf</div>
                        <div class="text-xs text-slate-500 dark:text-slate-400 mt-1 break-words">{ws.esc(matched_people)}</div>
                    </div>
                    <span class="shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold bg-indigo-500/10 text-indigo-600 dark:text-indigo-300">{len(player_history_matches)} Vorgänge</span>
                </div>
                <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    <div class="rounded-lg bg-slate-50 dark:bg-[#0b0e14] p-2"><div class="text-[10px] text-slate-500">Warns</div><div class="font-bold text-sm">{history_warns}</div></div>
                    <div class="rounded-lg bg-slate-50 dark:bg-[#0b0e14] p-2"><div class="text-[10px] text-slate-500">Kicks</div><div class="font-bold text-sm">{history_kicks}</div></div>
                    <div class="rounded-lg bg-slate-50 dark:bg-[#0b0e14] p-2"><div class="text-[10px] text-slate-500">Bans / BOLO</div><div class="font-bold text-sm">{history_bans}</div></div>
                    <div class="rounded-lg bg-slate-50 dark:bg-[#0b0e14] p-2"><div class="text-[10px] text-slate-500">Notizen</div><div class="font-bold text-sm">{history_notes}</div></div>
                </div>
                <p class="text-[11px] text-slate-500 dark:text-slate-400">Alle gespeicherten Vorgänge dieses Suchtreffers werden angezeigt – auch ältere Einträge außerhalb der normalen letzten 50.</p>
            </div>"""
    else:
        player_history_summary = ""
    empty_logs_html = (
        f'<div class="text-xs text-slate-500 dark:text-slate-400 bg-white dark:bg-[#141824] p-6 rounded-2xl border border-slate-200 dark:border-slate-800 text-center shadow-sm">Keine Vorgänge für „{ws.esc(player_history_query)}“ gefunden. Bitte prüfe den Roblox-@Namen oder die ID.</div>'
        if history_active else
        "<div class='text-xs text-slate-400 italic bg-white dark:bg-[#141824] p-6 rounded-2xl border border-slate-200 dark:border-slate-800 text-center shadow-sm'>Noch keine Logs eingetragen.</div>"
    )

    for log in logs_to_render:
        ltype = log.get("type", "Log")
        badge = ws.LOG_TYPE_STYLE.get(ltype, "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300")
        search = f"{log.get('target_user','')} {log.get('roblox_id','')} {log.get('moderator','')} {ltype} {log.get('reason','')}".lower()
        can_edit = ws.can_manage_melonly_entry(ctx, log)
        edit_button = (
            f'<a href="/dashboard?{history_query_param}edit_log={ws.quote(str(log.get("id") or ""))}#playerlog" class="text-indigo-500 hover:underline font-semibold">✏️ Bearbeiten</a>'
            if can_edit else ""
        )
        delete_form = f"""
                <form action="/log/delete" method="post" onsubmit="return confirm('Diesen Log-Eintrag wirklich löschen?');">
                    <input type="hidden" name="log_id" value="{ws.esc(log.get('id'))}">
                    <input type="hidden" name="return_to" value="{ws.esc(history_return_to)}">
                    <button class="text-rose-500 hover:underline font-semibold">🗑️ Löschen</button>
                </form>""" if can_edit else ""
        edit_form = ""
        if edit_log_id == str(log.get("id")) and can_edit:
            edit_options = "".join(
                f'<option value="{ws.esc(key)}" {"selected" if ltype == key else ""}>{ws.esc(label)}</option>'
                for key, label in type_labels.items()
            )
            edit_form = f"""
            <form action="/log/edit" method="post" class="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/60 space-y-2.5">
                <input type="hidden" name="log_id" value="{ws.esc(log.get('id'))}">
                <input type="hidden" name="return_to" value="{ws.esc(history_return_to)}">
                <input class="{ws.INPUT}" name="target_user" maxlength="50" value="{ws.esc(log.get('target_user'))}" required>
                <input class="{ws.INPUT}" name="roblox_id" maxlength="15" value="{ws.esc(log.get('roblox_id','N/A'))}" placeholder="Roblox ID">
                <select class="{ws.INPUT}" name="log_type">{edit_options}</select>
                <textarea class="{ws.INPUT} h-24" name="reason" maxlength="1000" required>{ws.esc(log.get('reason'))}</textarea>
                <div class="flex gap-2">
                    <button class="{ws.BTN} px-4 py-2 text-xs">💾 Änderungen speichern</button>
                    <a href="/dashboard#playerlog" class="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold">Abbrechen</a>
                </div>
            </form>"""
        logs_html += f"""
        <div class="log-card {ws.CARD} p-4 space-y-2 hover:shadow transition-all" data-type="{ws.esc(ltype)}" data-search="{ws.esc(search)}">
            <div class="flex items-center justify-between border-b border-slate-100 dark:border-slate-800/60 pb-2">
                <div class="flex items-center gap-2 min-w-0">
                    <span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold border {badge}">{ws.esc(ltype)}</span>
                    <span class="text-xs font-semibold text-slate-900 dark:text-white truncate">{ws.esc(log.get('target_user'))}</span>
                </div>
                <span class="text-[10px] text-slate-400 font-mono shrink-0">{ws.esc(log.get('created_at'))}</span>
            </div>
            <div class="text-xs text-slate-600 dark:text-slate-300 space-y-1">
                <div><span class="text-slate-400">Roblox ID:</span> <span class="font-mono text-slate-800 dark:text-slate-200">{ws.esc(log.get('roblox_id', 'N/A'))}</span></div>
                <div><span class="text-slate-400">Grund:</span> <span class="text-slate-700 dark:text-slate-200 break-words">{ws.esc(log.get('reason'))}</span></div>
            </div>
            <div class="text-[10px] text-slate-400 pt-1 border-t border-slate-100 dark:border-slate-800/40 flex justify-between items-center gap-3">
                <span>Moderator: {ws.esc(log.get('moderator'))}</span>
                <span class="flex items-center gap-3">{edit_button}{delete_form}</span>
            </div>
            {edit_form}
        </div>"""

    chips = "".join(
        f'<button type="button" data-type="{t}" onclick="setTypeFilter(\'{t}\')" class="type-chip {"active" if t == "all" else ""} px-2.5 py-1 rounded-lg text-[11px] font-semibold border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#141824] text-slate-600 dark:text-slate-300">{label}</button>'
        for t, label in [("all", "Alle"), ("Warn", "⚠️ Warn"), ("Kick", "🚪 Kick"), ("Ban", "🚫 Ban"), ("Ban BOLO", "🚨 Ban BOLO"), ("Notiz", "📝 Notiz")])

    body = f"""
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        {ws.stat_card("🛡️", "Team im Dienst", active_staff_count, "emerald")}
        {ws.stat_card("📜", "Registrierte Logs", logs_total, "indigo")}
        {ws.stat_card("🌴", "Aktive Abmeldungen", loa_count, "amber")}
        {ws.stat_card("📋", "Offene Bewerbungen", pending_apps_count, "purple")}
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <div class="lg:col-span-4 space-y-6">
            <div class="{ws.CARD} p-6 space-y-5">
                <div class="flex items-center justify-between">
                    <div>
                        <h2 class="text-lg font-bold text-slate-900 dark:text-white">Schicht-Steuerung</h2>
                        <p class="text-xs text-slate-500 dark:text-slate-400">Pausen zählen nicht zur Arbeitszeit</p>
                    </div>
                    <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border {ws.BADGE_OK}">
                        <span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>{active_staff_count} im Dienst
                    </span>
                </div>
                <div class="bg-slate-50 dark:bg-[#0b0e14] border border-slate-200 dark:border-slate-800 rounded-xl p-3 flex items-center justify-between text-xs">
                    <span class="flex items-center gap-2 font-medium">
                        <span class="w-2 h-2 rounded-full {'bg-emerald-500 animate-pulse' if shift_status == 'online' else ('bg-amber-500' if shift_status == 'break' else 'bg-slate-400')}"></span>{status_label}
                    </span>
                    <span id="liveShiftTimer" data-base="{elapsed}" data-running="{1 if shift_status == 'online' else 0}" class="font-mono font-bold text-indigo-600 dark:text-indigo-400">{ws.fmt_duration(elapsed)}</span>
                </div>
                <form action="/shift/action" method="post" class="grid grid-cols-2 gap-3">{shift_buttons}</form>
            </div>

            <div class="{ws.CARD} p-6 space-y-3">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white">🟢 Aktuell im Dienst</h3>
                <div class="space-y-2">{duty_html or "<div class='text-xs text-slate-400 italic'>Gerade ist niemand im Dienst.</div>"}</div>
            </div>

            <div class="{ws.CARD} p-6 space-y-3">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white">🏆 Wochen-Aktivität (Top 3)</h3>
                <div class="space-y-2">{leaderboard_html or "<div class='text-xs text-slate-400 italic'>Noch keine Daten vorhanden.</div>"}</div>
            </div>
        </div>

        <div class="lg:col-span-4 space-y-6">
            <div id="playerlog" class="{ws.CARD} p-6 space-y-4">
                <div>
                    <h2 class="text-lg font-bold text-slate-900 dark:text-white">🛡️ Melonly – Spielerakte</h2>
                    <p class="text-xs text-slate-500 dark:text-slate-400">Roblox-Spieler suchen, ID automatisch übernehmen und Vorgang protokollieren. <span class="font-semibold text-indigo-500">Nur im Panel – keine Team-Updates.</span></p>
                </div>
                <form action="/log/create" method="post" class="space-y-4 text-xs">
                    <div>
                        <label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Roblox Username *</label>
                        <input type="text" id="robloxUsernameInput" name="target_user" maxlength="50" list="robloxUserSuggestions" autocomplete="off" oninput="lookupRobloxUser(this.value)" onfocus="searchRobloxUsers(this.value)" placeholder="z. B. Spieler123" required class="{ws.INPUT}">
                        <div id="robloxSuggestionPanel" class="hidden mt-2 overflow-hidden rounded-xl border border-indigo-200 dark:border-indigo-800/70 bg-white dark:bg-[#10141f] shadow-sm" role="listbox" aria-label="Roblox-Spielervorschläge"></div>
                        <datalist id="robloxUserSuggestions"></datalist>
                    </div>
                    <div id="robloxUserPreview" class="hidden"></div>
                    <div>
                        <label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Roblox Player ID (Auto-Ausfüllung)</label>
                        <input type="text" name="roblox_id" id="robloxIdInput" placeholder="z. B. 12345678" class="{ws.INPUT}">
                    </div>
                    <div>
                        <label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Typ der Strafe *</label>
                        <select name="log_type" required class="{ws.INPUT}">
                            <option value="Warn">⚠️ Verwarnung (Warn)</option>
                            <option value="Kick">🚪 Kick</option>
                            <option value="Ban">🚫 Ban</option>
                            <option value="Ban BOLO">🚨 Ban BOLO</option>
                            <option value="Notiz">📝 Notiz / Hinweis</option>
                        </select>
                    </div>
                    <div>
                        <label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Begründung *</label>
                        <textarea name="reason" maxlength="1000" placeholder="Grund hier eingeben..." required class="{ws.INPUT} h-24"></textarea>
                    </div>
                    <button class="w-full {ws.BTN} py-3">Log Speichern</button>
                </form>
            </div>
        </div>

        <div class="lg:col-span-4 space-y-4">
            <div class="flex items-center justify-between">
                <h2 class="text-lg font-bold text-slate-900 dark:text-white">Protokoll</h2>
                <div class="flex items-center gap-2">
                    <a href="/export/logs" class="bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs px-2.5 py-1.5 rounded-lg text-slate-700 dark:text-slate-300 transition shadow-sm">📊 CSV</a>
                    <span class="text-xs text-slate-400 font-mono">{logs_total} gesamt</span>
                </div>
            </div>
            <form action="/dashboard#playerlog" method="get" class="flex flex-col sm:flex-row gap-2">
                <input type="search" name="player_history" maxlength="80" value="{ws.esc(player_history_query)}" placeholder="Roblox-@Name oder Spieler-ID suchen…" required class="{ws.INPUT} flex-1">
                <button type="submit" class="{ws.BTN} px-4 py-2.5 text-xs shrink-0">🔎 Spielerakte suchen</button>
                {('<a href="/dashboard#playerlog" class="px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-center">Suche zurücksetzen</a>' if history_active else '')}
            </form>
            {player_history_summary}
            <div class="flex flex-wrap gap-1.5">{chips}</div>
            <input type="text" id="logSearch" oninput="filterLogs()" placeholder="🔎 Name, ID, Moderator oder Grund..." class="w-full bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-800 rounded-xl px-3.5 py-2 text-xs text-slate-900 dark:text-white focus:outline-none focus:border-indigo-500 shadow-sm">
            <div class="space-y-3 max-h-[calc(100vh-300px)] overflow-y-auto pr-1">
                {logs_html or empty_logs_html}
            </div>
            <p class="text-[10px] text-slate-400">{f"Alle {len(player_history_matches)} gespeicherten Vorgänge der Spielerakte werden angezeigt." if history_active else "Die Standardansicht zeigt die letzten 50 Einträge – der CSV-Export enthält alle."}</p>
        </div>
    </div>"""
    return ws.render_page("Moderatoren-Panel", ctx, "dashboard", body, ws.DASHBOARD_HEAD)


# =============================================================
# ROUTE: PULSE COMMAND CENTER / ULTIMATE
# =============================================================
@router.get("/ultimate", response_class=ws.HTMLResponse)
async def ultimate_dashboard(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Modernes Pulse Command Center: Team, Dienstzeit, Activity, Tickets und Handlungsbedarf auf einer Seite."""
    ctx = ws.auth(request, user_session)
    guild = ctx.guild
    uid = str(ctx.user["id"])
    team_role_ids = ctx.config.get("team_role_ids", [])
    shifts_db = ws.load_shifts()
    active_shifts = shifts_db.get("active_shifts", {})
    apps_db = ws.load_json(ws.APPS_FILE, {})
    loas = ws.get_loas()

    members = [m for m in guild.members if not m.bot and any(r.id in team_role_ids for r in m.roles)]
    members.sort(key=lambda m: m.display_name.lower())

    current_shift = active_shifts.get(uid)
    shift_status = current_shift.get("status") if current_shift else "offline"
    current_elapsed = ws.shift_elapsed(current_shift) if current_shift else 0
    weekly_goal = max(0.0, float(ctx.config.get("weekly_goal_hours", 3.0) or 0))
    weekly_seconds = ws.calculate_weekly_seconds(uid, shifts_db.get("history", []), active_shifts)
    weekly_hours = weekly_seconds / 3600
    weekly_pct = min(100, int((weekly_hours / weekly_goal) * 100)) if weekly_goal > 0 else 100

    activity = ws.get_activity_today(guild.id)
    eligible = activity.get("eligible")
    confirmed = activity.get("confirmed", set())
    activity_confirmed = sum(1 for m in members if activity.get("check_id") and (eligible is None or m.id in eligible) and m.id in confirmed)
    activity_open = sum(1 for m in members if activity.get("check_id") and (eligible is None or m.id in eligible) and m.id not in confirmed)

    try: tickets = ws.pulse_db.list_tickets(limit=3000)
    except Exception: tickets = []
    open_tickets = [t for t in tickets if t.get("status") != "closed"]
    urgent_tickets = [t for t in open_tickets if t.get("priority") == "urgent"]

    try: tasks = ws.pulse_db.list_tasks(limit=3000)
    except Exception: tasks = []
    open_tasks = [t for t in tasks if t.get("status") not in {"done", "archived"}]

    def is_overdue(t):
        raw = t.get("due_at")
        if not raw: return False
        try:
            due = ws.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if due.tzinfo is None: due = due.replace(tzinfo=ws.now_de().tzinfo)
            return due <= ws.now_de()
        except Exception: return False

    overdue_tasks = [t for t in open_tasks if is_overdue(t)]
    pending_apps = sum(1 for a in apps_db.values() if str(a.get("status", "")).lower() in {"pending", "new", "in_review", "in prüfung", "review"})
    active_loas = sum(1 for x in loas.values() if x.get("active"))

    team_db = ws.load_json(ws.DATA_FILE, {})
    warning_5 = 0
    for m in members:
        try:
            if len(ws.active_warns(ws.user_entry(team_db, str(m.id)))) >= 5: warning_5 += 1
        except Exception: pass

    presence_counts = {
        "online": sum(str(m.status) == "online" for m in members),
        "idle": sum(str(m.status) == "idle" for m in members),
        "dnd": sum(str(m.status) == "dnd" for m in members),
        "offline": sum(str(m.status) == "offline" for m in members),
    }
    duty_count = sum(1 for x in active_shifts.values() if x.get("status") in {"online", "break"})
    try: unread = ws.pulse_db.unread_count(ctx.user["id"])
    except Exception: unread = 0

    health_rows = ws.warning_role_health(guild, ctx.config) if (ctx.perms.get("is_admin") or ctx.perms.get("can_warn")) else []
    health_ok = not health_rows or all(r.get("ok") for r in health_rows)
    critical = bool(warning_5 or urgent_tickets or overdue_tasks or not health_ok)
    attention = bool(pending_apps or open_tickets or active_loas or activity_open)
    state_text, state_cls, state_icon = (
        ("Sofort handeln", "bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20", "🔴") if critical else
        ("Aufmerksamkeit", "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20", "🟡") if attention else
        ("Alles normal", "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20", "🟢")
    )

    def person_card(m):
        duty = active_shifts.get(str(m.id))
        duty_label = "🟢 Im Dienst" if duty and duty.get("status") == "online" else "☕ Pause" if duty and duty.get("status") == "break" else ""
        presence = {"online": ("Online", "bg-emerald-500"), "idle": ("Abwesend", "bg-amber-500"), "dnd": ("Bitte nicht stören", "bg-rose-500"), "offline": ("Offline", "bg-slate-400")}.get(str(m.status), ("Offline", "bg-slate-400"))
        roles = [r for r in m.roles if r.id in team_role_ids]
        top = max(roles, key=lambda r: r.position) if roles else m.top_role
        warns_count = 0
        try: warns_count = len(ws.active_warns(ws.user_entry(team_db, str(m.id))))
        except Exception: pass
        return f'''
        <a href="/member/{m.id}" class="pulse-glass pulse-hover rounded-2xl p-4 flex items-center gap-3 group">
            <div class="relative shrink-0">
                <img src="{ws.esc(m.display_avatar.url)}" alt="" class="w-11 h-11 rounded-full border border-slate-200/60 dark:border-slate-700 shadow-sm object-cover">
                <span class="absolute -right-0.5 -bottom-0.5 w-3.5 h-3.5 rounded-full {presence[1]} border-2 border-white dark:border-[#0b0e14] pulse-dot"></span>
            </div>
            <div class="min-w-0 flex-1">
                <div class="font-semibold text-sm text-slate-900 dark:text-white truncate">{ws.esc(m.display_name)}</div>
                <div class="text-[10px] text-slate-500 dark:text-slate-400 truncate">{ws.esc(top.name)} · {presence[0]}{(" · " + duty_label) if duty_label else ""}</div>
            </div>
            <div class="flex items-center gap-1.5">
                {f'<span class="text-[10px] px-2 py-1 rounded-full border bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20">⚠ {warns_count}</span>' if warns_count else ''}
                <span class="text-slate-400 group-hover:text-indigo-500 transition">›</span>
            </div>
        </a>'''

    team_preview = "".join(person_card(m) for m in members[:10]) or '<div class="text-xs text-slate-400 py-8 text-center">Noch keine Teammitglieder konfiguriert.</div>'

    if shift_status == "offline":
        shift_action_html = '<button name="shift_action" value="start" class="w-full rounded-2xl bg-emerald-600 hover:bg-emerald-500 text-white py-3.5 font-bold shadow-lg shadow-emerald-900/10 transition">▶️ Schicht starten</button>'
    else:
        shift_action_html = (
            '<button name="shift_action" value="break" class="flex-1 rounded-2xl border border-amber-500/20 bg-amber-500/10 hover:bg-amber-500/15 text-amber-600 dark:text-amber-400 py-3 font-bold transition">⏸ Pause</button>'
            if shift_status == "online" else
            '<button name="shift_action" value="resume" class="flex-1 rounded-2xl border border-emerald-500/20 bg-emerald-500/10 hover:bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 py-3 font-bold transition">▶️ Fortsetzen</button>'
        )
        shift_action_html += '<button name="shift_action" value="end" class="flex-1 rounded-2xl border border-rose-500/20 bg-rose-500/10 hover:bg-rose-500/15 text-rose-600 dark:text-rose-400 py-3 font-bold transition">⏹ Beenden</button>'

    manager_link = '<a href="/suite" class="inline-flex items-center justify-center rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white px-4 py-2.5 text-xs font-bold transition">Führungs-Suite öffnen</a>' if (ctx.perms.get("can_promote") or ctx.perms.get("is_admin")) else ""
    action_links = [('/team', '👥', 'Teamliste'),('/tickets', '🎫', 'Tickets'),('/applications', '📝', 'Bewerbungen'),('/meetings', '🎙️', 'Meeting'),('/wiki', '📚', 'Wiki')]
    action_html = "".join(f'<a href="{href}" class="pulse-glass pulse-hover rounded-2xl p-4 text-center"><div class="text-2xl mb-1">{icon}</div><div class="text-[11px] font-bold text-slate-700 dark:text-slate-200">{label}</div></a>' for href,icon,label in action_links)

    attention_items = []
    if warning_5: attention_items.append(f'<a href="/team" class="flex items-center justify-between gap-3 p-3 rounded-xl bg-rose-500/5 border border-rose-500/15"><span class="text-xs text-rose-700 dark:text-rose-300">🚨 {warning_5} Teammitglied(er) bei 5/5 Warnungen</span><span class="text-[10px] font-bold">Prüfen →</span></a>')
    if urgent_tickets: attention_items.append(f'<a href="/tickets" class="flex items-center justify-between gap-3 p-3 rounded-xl bg-rose-500/5 border border-rose-500/15"><span class="text-xs text-rose-700 dark:text-rose-300">🚨 {len(urgent_tickets)} dringende Tickets offen</span><span class="text-[10px] font-bold">Öffnen →</span></a>')
    if overdue_tasks: attention_items.append(f'<a href="/tasks" class="flex items-center justify-between gap-3 p-3 rounded-xl bg-amber-500/5 border border-amber-500/15"><span class="text-xs text-amber-700 dark:text-amber-300">⏰ {len(overdue_tasks)} Aufgaben überfällig</span><span class="text-[10px] font-bold">Prüfen →</span></a>')
    if activity_open: attention_items.append(f'<a href="/team#activity" class="flex items-center justify-between gap-3 p-3 rounded-xl bg-indigo-500/5 border border-indigo-500/15"><span class="text-xs text-indigo-700 dark:text-indigo-300">✅ {activity_open} Activity-Check-Antwort(en) fehlen</span><span class="text-[10px] font-bold">Ansehen →</span></a>')
    if not health_ok: attention_items.append('<a href="/settings" class="flex items-center justify-between gap-3 p-3 rounded-xl bg-amber-500/5 border border-amber-500/15"><span class="text-xs text-amber-700 dark:text-amber-300">🛡️ Warnrollen-Konfiguration prüfen</span><span class="text-[10px] font-bold">Settings →</span></a>')
    attention_html = "".join(attention_items) or '<div class="text-xs text-slate-400 py-5 text-center">Keine offenen Handlungsfelder. Gute Arbeit.</div>'

    recent_events = []
    try:
        for ev in ws.pulse_db.events(limit=6):
            label, actor, when = ws.esc(ev.get("event_type") or "Ereignis"), ws.esc(ev.get("actor_name") or "System"), ws.esc(ev.get("created_at") or "")
            recent_events.append(f'<div class="flex items-start gap-3 py-2.5 border-b border-slate-200/60 dark:border-slate-800 last:border-0"><span class="w-8 h-8 rounded-xl bg-indigo-500/10 text-indigo-500 grid place-items-center shrink-0">•</span><div class="min-w-0"><div class="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate">{label}</div><div class="text-[10px] text-slate-400 truncate">{actor} · {when}</div></div></div>')
    except Exception: recent_events=[]
    events_html="".join(recent_events) or '<div class="text-xs text-slate-400 py-5">Noch keine zentralen Events vorhanden.</div>'

    hero = f'''
    <section class="pulse-glass pulse-hero pulse-ring rounded-3xl p-6 md:p-8 mb-6 overflow-hidden relative">
        <div class="absolute -right-14 -top-16 w-44 h-44 rounded-full bg-indigo-500/10 blur-2xl"></div>
        <div class="relative flex flex-col xl:flex-row xl:items-center xl:justify-between gap-6">
            <div class="min-w-0">
                <div class="text-[11px] uppercase tracking-[.18em] font-black text-indigo-500 dark:text-indigo-400 mb-2">Pulse Command Center</div>
                <div class="flex flex-wrap items-center gap-3">
                    <h1 class="text-2xl md:text-3xl font-black text-slate-900 dark:text-white">Hallo, {ws.esc(ctx.user.get("global_name") or ctx.user.get("username") or "Team")} 👋</h1>
                    <span class="inline-flex items-center gap-2 text-[11px] font-bold px-3 py-1.5 rounded-full border {state_cls}">{state_icon} {state_text}</span>
                </div>
                <p class="text-sm text-slate-500 dark:text-slate-400 mt-2 max-w-3xl">Die wichtigsten Team-, Dienst- und Moderationsdaten an einem Ort. Änderungen kommen direkt aus Discord und Pulse.</p>
                <div class="flex flex-wrap gap-2 mt-5">{action_html}{manager_link}</div>
            </div>
            <div class="shrink-0 rounded-2xl border border-white/30 dark:border-slate-700/50 bg-white/40 dark:bg-slate-900/30 p-4 min-w-[190px]">
                <div class="text-[10px] uppercase tracking-widest font-black text-slate-400 mb-1">Lokale Zeit</div>
                <div id="pulseLiveClock" class="text-3xl font-black font-mono text-slate-900 dark:text-white">{ws.now_de().strftime("%H:%M:%S")}</div>
                <div class="text-[10px] text-slate-500 dark:text-slate-400 mt-1">{ws.now_de().strftime("%d.%m.%Y")} · Europe/Berlin</div>
                <div class="mt-3 text-[10px] text-slate-400">📥 {unread} ungelesene Pulse-Nachrichten</div>
            </div>
        </div>
    </section>'''

    stats_html=f'''
    <div class="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <div class="pulse-glass pulse-hover rounded-2xl p-5"><div class="text-[10px] uppercase tracking-widest font-black text-slate-400">Team online</div><div class="text-3xl font-black mt-1">{presence_counts["online"]}</div><div class="text-[10px] text-slate-500 mt-1">{presence_counts["idle"]} abwesend · {presence_counts["dnd"]} DND</div></div>
        <div class="pulse-glass pulse-hover rounded-2xl p-5"><div class="text-[10px] uppercase tracking-widest font-black text-slate-400">Im Dienst</div><div class="text-3xl font-black mt-1">{duty_count}</div><div class="text-[10px] text-slate-500 mt-1">Schichtsystem</div></div>
        <div class="pulse-glass pulse-hover rounded-2xl p-5"><div class="text-[10px] uppercase tracking-widest font-black text-slate-400">Offene Tickets</div><div class="text-3xl font-black mt-1">{len(open_tickets)}</div><div class="text-[10px] text-slate-500 mt-1">{len(urgent_tickets)} dringend</div></div>
        <div class="pulse-glass pulse-hover rounded-2xl p-5"><div class="text-[10px] uppercase tracking-widest font-black text-slate-400">Bewerbungen</div><div class="text-3xl font-black mt-1">{pending_apps}</div><div class="text-[10px] text-slate-500 mt-1">wartend auf Prüfung</div></div>
    </div>'''

    body=f'''
    {hero}{stats_html}
    <div class="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div class="xl:col-span-8 space-y-6">
            <section class="pulse-glass rounded-3xl p-5 md:p-6">
                <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-5"><div><div class="text-[10px] uppercase tracking-widest font-black text-indigo-500">Dein Dienst</div><h2 class="text-lg font-black text-slate-900 dark:text-white">Persönlicher Überblick</h2></div><span class="text-[11px] font-bold px-3 py-1.5 rounded-full border {("bg-emerald-500/10 text-emerald-600 border-emerald-500/20" if shift_status=="online" else "bg-amber-500/10 text-amber-600 border-amber-500/20" if shift_status=="break" else "bg-slate-500/10 text-slate-500 border-slate-500/20")}">{"🟢 IM DIENST" if shift_status=="online" else "☕ PAUSE" if shift_status=="break" else "⚪ OFFLINE"}</span></div>
                <div class="grid md:grid-cols-3 gap-4">
                    <div class="rounded-2xl bg-slate-50/80 dark:bg-slate-950/30 border border-slate-200/70 dark:border-slate-800 p-4"><div class="text-[10px] text-slate-400 uppercase tracking-widest font-black">Aktuelle Schicht</div><div class="text-2xl font-black mt-1" id="ultimateShiftTimer">{ws.fmt_duration(current_elapsed)}</div><div class="text-[10px] text-slate-500 mt-1">Pausen werden nicht gutgeschrieben</div></div>
                    <div class="md:col-span-2 rounded-2xl bg-slate-50/80 dark:bg-slate-950/30 border border-slate-200/70 dark:border-slate-800 p-4"><div class="flex justify-between text-[10px] uppercase tracking-widest font-black text-slate-400"><span>Wochenziel</span><span>{weekly_hours:.1f}h / {weekly_goal:g}h</span></div><div class="mt-3 h-3 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden"><div class="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-400 transition-all" style="width:{weekly_pct}%"></div></div><div class="flex justify-between mt-2 text-[10px] text-slate-500"><span>{weekly_pct}% erreicht</span><span>⏱ {ws.fmt_duration(weekly_seconds)}</span></div></div>
                </div>
                <form action="/shift/action" method="post" class="flex flex-col sm:flex-row gap-2 mt-4">{shift_action_html}</form>
            </section>
            <section class="pulse-glass rounded-3xl p-5 md:p-6">
                <div class="flex items-center justify-between gap-3 mb-5"><div><div class="text-[10px] uppercase tracking-widest font-black text-indigo-500">Live Team</div><h2 class="text-lg font-black text-slate-900 dark:text-white">Wer ist gerade da?</h2></div><a href="/team" class="text-xs font-bold text-indigo-500 hover:underline">Gesamte Teamliste →</a></div>
                <div class="grid md:grid-cols-2 gap-3">{team_preview}</div>
                {f'<div class="text-[10px] text-slate-400 mt-4 text-center">+ {len(members)-10} weitere Teammitglieder</div>' if len(members)>10 else ''}
            </section>
        </div>
        <div class="xl:col-span-4 space-y-6">
            <section class="pulse-glass rounded-3xl p-5"><div class="flex items-center justify-between"><div><div class="text-[10px] uppercase tracking-widest font-black text-rose-500">Priorität</div><h2 class="text-lg font-black text-slate-900 dark:text-white">Handlungsbedarf</h2></div><span class="text-xl">{state_icon}</span></div><div class="mt-4 space-y-2">{attention_html}</div></section>
            <section class="pulse-glass rounded-3xl p-5"><div class="flex items-center justify-between mb-4"><div><div class="text-[10px] uppercase tracking-widest font-black text-indigo-500">Activity Check</div><h2 class="text-lg font-black text-slate-900 dark:text-white">Team-Rückmeldungen</h2></div><a href="/team#activity" class="text-xs font-bold text-indigo-500 hover:underline">Details →</a></div><div class="grid grid-cols-3 gap-2 text-center"><div class="rounded-2xl bg-emerald-500/5 border border-emerald-500/15 p-3"><div class="text-2xl font-black text-emerald-600">{activity_confirmed}</div><div class="text-[10px] text-slate-500">Bestätigt</div></div><div class="rounded-2xl bg-rose-500/5 border border-rose-500/15 p-3"><div class="text-2xl font-black text-rose-600">{activity_open}</div><div class="text-[10px] text-slate-500">Offen</div></div><div class="rounded-2xl bg-slate-500/5 border border-slate-500/15 p-3"><div class="text-2xl font-black">{len(members)}</div><div class="text-[10px] text-slate-500">Team</div></div></div><div class="mt-3 text-[10px] text-slate-500">{("Check vom " + ws.esc(activity.get("check_date") or "")) if activity.get("check_id") else "Heute wurde noch kein Activity Check gestartet."}</div></section>
            <section class="pulse-glass rounded-3xl p-5"><div class="flex items-center justify-between mb-4"><div><div class="text-[10px] uppercase tracking-widest font-black text-indigo-500">System</div><h2 class="text-lg font-black text-slate-900 dark:text-white">Letzte Ereignisse</h2></div><a href="/search" class="text-xs font-bold text-indigo-500 hover:underline">Suche →</a></div>{events_html}</section>
        </div>
    </div>'''

    extra_js=f'''
    <script>
    (function(){{
        const base={int(current_elapsed)}; const running={"true" if shift_status=="online" else "false"}; const started=Date.now();
        const el=document.getElementById("ultimateShiftTimer");
        function tick(){{ if(!el)return; const s=base+(running?Math.floor((Date.now()-started)/1000):0); el.textContent=Math.floor(s/3600)+"h "+Math.floor((s%3600)/60)+"m "+(s%60)+"s"; }}
        tick(); if(running)setInterval(tick,1000);
    }})();
    </script>'''
    return ws.render_page("Pulse Command Center", ctx, "ultimate", body, ws.DASHBOARD_HEAD + extra_js)


# =============================================================
# MELOONLY – eigenständige Spielerakte mit vollständiger Verlaufssuche
# =============================================================

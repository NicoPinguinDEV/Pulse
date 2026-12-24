"""Dashboard melonly routes and helpers."""

import webserver as ws
from pulse_shift_utils import format_shift_duration
from fastapi import APIRouter

router = APIRouter()

@router.get("/melonly", response_class=ws.HTMLResponse)
async def melonly_alias(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    if not (ctx.perms.get("can_warn") or ctx.perms.get("can_add_notes") or ctx.perms.get("is_admin")):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung.")

    repository = ws.get_melonly_repository()
    query = str(request.query_params.get("player_history") or "").strip()[:80]
    needle = query.lstrip("@").strip().casefold()
    edit_log_id = str(request.query_params.get("edit_log") or "")

    matches = repository.player_history(query) if needle else []
    searched = bool(needle)
    selected_logs = list(reversed(matches if searched else repository.latest(50)))
    return_to = f"/melonly?player_history={ws.quote(query, safe='')}" if searched else "/melonly"
    search_param = f"player_history={ws.quote(query, safe='')}&" if searched else ""

    type_counts = repository.count_by_type()
    ban_count = type_counts.get("Ban", 0) + type_counts.get("Ban BOLO", 0)
    kick_count = type_counts.get("Kick", 0)
    note_count = type_counts.get("Notiz", 0)
    logs_total = repository.count()

    summary = ""
    if searched:
        names = sorted({str(log.get("target_user") or "").strip().lstrip("@") for log in matches if str(log.get("target_user") or "").strip()}, key=str.casefold)
        display_names = ", ".join("@" + name for name in names[:4]) or query
        if len(names) > 4:
            display_names += f" (+{len(names) - 4} weitere)"
        count_warn = sum(1 for log in matches if log.get("type") == "Warn")
        count_kick = sum(1 for log in matches if log.get("type") == "Kick")
        count_ban = sum(1 for log in matches if log.get("type") in {"Ban", "Ban BOLO"})
        count_note = sum(1 for log in matches if log.get("type") == "Notiz")
        summary = f"""
        <div class="{ws.CARD} p-4 space-y-3">
          <div class="flex items-start justify-between gap-3">
            <div><h2 class="font-bold text-sm">🔎 Spieler-Verlauf</h2><p class="text-xs text-slate-500 mt-1">{ws.esc(display_names)}</p></div>
            <span class="rounded-full px-3 py-1 bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 text-xs font-bold">{len(matches)} Vorgänge</span>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div class="rounded-xl bg-slate-50 dark:bg-[#0b0e14] p-3"><div class="text-[10px] text-slate-500">Warns</div><div class="text-lg font-bold">{count_warn}</div></div>
            <div class="rounded-xl bg-slate-50 dark:bg-[#0b0e14] p-3"><div class="text-[10px] text-slate-500">Kicks</div><div class="text-lg font-bold">{count_kick}</div></div>
            <div class="rounded-xl bg-slate-50 dark:bg-[#0b0e14] p-3"><div class="text-[10px] text-slate-500">Bans / BOLOs</div><div class="text-lg font-bold">{count_ban}</div></div>
            <div class="rounded-xl bg-slate-50 dark:bg-[#0b0e14] p-3"><div class="text-[10px] text-slate-500">Notizen</div><div class="text-lg font-bold">{count_note}</div></div>
          </div>
          <p class="text-[11px] text-slate-500">Alle gespeicherten Treffer werden gezeigt – nicht nur die letzten 50 Einträge.</p>
        </div>"""

    logs_html = ""
    for log in selected_logs:
        log_type = str(log.get("type") or "Log")
        badge = ws.LOG_TYPE_STYLE.get(log_type, "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200")
        target = str(log.get("target_user") or "Unbekannt")
        rid = str(log.get("roblox_id") or "N/A")
        log_id = str(log.get("id") or "")
        reason = str(log.get("reason") or "")
        moderator = str(log.get("moderator") or "Unbekannt")
        can_edit = ws.can_manage_melonly_entry(ctx, log)
        edit_link = (
            f'<a href="/dashboard?{search_param}edit_log={ws.quote(log_id, safe="")}#playerlog" class="text-indigo-500 hover:underline font-semibold">✏️ Bearbeiten</a>'
            if can_edit else ""
        )
        delete_form = f"""
          <form action="/log/delete" method="post" onsubmit="return confirm('Diesen Eintrag wirklich löschen?');">
            <input type="hidden" name="log_id" value="{ws.esc(log_id)}">
            <input type="hidden" name="return_to" value="{ws.esc(return_to)}">
            <button class="text-rose-500 hover:underline font-semibold">🗑️ Löschen</button>
          </form>""" if can_edit else ""
        logs_html += f"""
        <article class="{ws.CARD} p-4 space-y-2">
          <div class="flex items-start justify-between gap-3 border-b border-slate-100 dark:border-slate-800/60 pb-2">
            <div class="flex items-center gap-2 min-w-0"><span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold border {badge}">{ws.esc(log_type)}</span><span class="text-xs font-semibold break-all">{ws.esc(target)}</span></div>
            <span class="text-[10px] text-slate-400 font-mono shrink-0">{ws.esc(log.get("created_at") or "Zeit unbekannt")}</span>
          </div>
          <div class="text-xs space-y-1"><div><span class="text-slate-400">Roblox ID:</span> <span class="font-mono">{ws.esc(rid)}</span></div><div><span class="text-slate-400">Grund:</span> <span class="break-words">{ws.esc(reason)}</span></div></div>
          <div class="text-[10px] text-slate-400 pt-1 border-t border-slate-100 dark:border-slate-800/40 flex justify-between items-center gap-3"><span>Moderator: {ws.esc(moderator)}</span><span class="flex items-center gap-3">{edit_link}{delete_form}</span></div>
        </article>"""

    if not logs_html:
        if searched:
            logs_html = f'<div class="{ws.CARD} p-8 text-center"><div class="text-3xl mb-2">🔎</div><div class="font-bold text-sm">Keine Einträge gefunden</div><p class="text-xs text-slate-500 mt-2">Zu „{ws.esc(query)}“ wurden keine gespeicherten Vorgänge gefunden. Prüfe den @-Namen oder die Roblox-ID.</p></div>'
        else:
            logs_html = f'<div class="{ws.CARD} p-8 text-center text-xs text-slate-500">Noch keine Spieler-Vorgänge gespeichert.</div>'

    body = f"""
    <div class="max-w-7xl mx-auto space-y-6">
      <div class="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div><div class="text-[11px] font-semibold tracking-wide uppercase text-indigo-500 mb-1">Pulse TeamOS · Moderation</div><h1 class="text-2xl font-bold text-slate-900 dark:text-white">🛡️ Melonly</h1><p class="text-sm text-slate-500 dark:text-slate-400 mt-1">Roblox-Spieler direkt suchen, ID übernehmen und Moderationsvorgänge sauber dokumentieren.</p></div>
        <a href="/ultimate" class="inline-flex items-center justify-center px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold">← Übersicht</a>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
        {ws.stat_card("🚫", "Bans / BOLOs", ban_count, "rose")}{ws.stat_card("🚪", "Kicks", kick_count, "amber")}{ws.stat_card("📝", "Notizen", note_count, "indigo")}{ws.stat_card("📚", "Alle Einträge", logs_total, "purple")}
      </div>
      <div class="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <section class="xl:col-span-4">
          <div class="{ws.CARD} p-5 space-y-4" id="player-create">
            <div><h2 class="text-base font-bold">🛡️ Spieler eintragen</h2><p class="text-xs text-slate-500 mt-1">Der Eintrag wird im Pulse-Moderationsprotokoll gespeichert.</p></div>
            <form action="/log/create" method="post" class="space-y-3 text-xs">
              <input type="hidden" name="return_to" value="{ws.esc(return_to)}">
              <div><label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Roblox Username *</label><input type="text" id="robloxUsernameInput" name="target_user" maxlength="50" list="robloxUserSuggestions" autocomplete="off" oninput="lookupRobloxUser(this.value)" onfocus="searchRobloxUsers(this.value)" placeholder="@Username" required class="{ws.INPUT}"><div id="robloxSuggestionPanel" class="hidden mt-2 overflow-hidden rounded-xl border border-indigo-200 dark:border-indigo-800/70 bg-white dark:bg-[#10141f] shadow-sm" role="listbox" aria-label="Roblox-Spielervorschläge"></div><datalist id="robloxUserSuggestions"></datalist></div>
              <div id="robloxUserPreview" class="hidden"></div>
              <div><label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Roblox Player ID</label><input type="text" name="roblox_id" id="robloxIdInput" placeholder="z. B. 12345678" class="{ws.INPUT}"></div>
              <div><label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Aktion</label><select name="log_type" required class="{ws.INPUT}"><option value="Warn">⚠️ Warn</option><option value="Kick">🚪 Kick</option><option value="Ban">🚫 Ban</option><option value="Ban BOLO">🚨 Ban BOLO</option><option value="Notiz">📝 Notiz</option></select></div>
              <div><label class="block text-slate-600 dark:text-slate-400 mb-1 font-semibold">Grund</label><textarea name="reason" maxlength="1000" placeholder="Begründung / Notiz…" required class="{ws.INPUT} h-24"></textarea></div>
              <button class="w-full {ws.BTN} py-3">✓ Spieler-Vorgang eintragen</button>
              <p class="text-[10px] leading-relaxed text-slate-500">Ban/Kick sind hier Protokoll-Aktionen und keine automatische Roblox-API-Sperre.</p>
            </form>
          </div>
        </section>
        <section class="xl:col-span-8 space-y-4" id="playerlog">
          <div class="flex items-center justify-between gap-3"><div><h2 class="text-lg font-bold">{"Spieler-Verlauf" if searched else "Letzte Spieler-Vorgänge"}</h2><p class="text-xs text-slate-500 mt-1">{"Alle passenden Einträge" if searched else "Die Übersicht zeigt die letzten 50 Vorgänge."}</p></div><a href="/export/logs" class="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold">📊 CSV</a></div>
          <form action="/melonly" method="get" class="flex flex-col sm:flex-row gap-2"><input type="search" name="player_history" maxlength="80" value="{ws.esc(query)}" placeholder="Roblox-@Name oder Spieler-ID eingeben…" required class="{ws.INPUT} flex-1"><button type="submit" class="{ws.BTN} px-4 py-2.5 text-xs shrink-0">🔎 Spieler suchen</button>{('<a href="/melonly#playerlog" class="px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-center">Suche zurücksetzen</a>' if searched else '')}</form>
          {summary}
          <div class="space-y-3 max-h-[calc(100vh-240px)] overflow-y-auto pr-1">{logs_html}</div>
          <p class="text-[10px] text-slate-400">{"Alle " + str(len(matches)) + " gespeicherten Vorgänge des Suchtreffers werden gezeigt." if searched else "Nutze die Suche, um den vollständigen Verlauf eines einzelnen Spielers aufzurufen."}</p>
        </section>
      </div>
    </div>
    """
    return ws.render_page("Melonly", ctx, "melonly", body, ws.DASHBOARD_HEAD)

# =============================================================
# ACTION: SCHICHT-SYSTEM (Start / Pause / Fortsetzen / Ende)
# =============================================================
def shift_end_open_items_text(mod_id: str, now: ws.datetime) -> str:
    """Short summary of open work at shift end: claimed open tickets and overdue tasks."""
    tickets = [t for t in ws.pulse_db.list_tickets(claimed_by_id=mod_id, limit=50) if t.get("status") != "closed"]
    overdue = 0
    for task in ws.pulse_db.list_tasks(assignee_id=mod_id, limit=100):
        if task.get("status") in ("done", "archived") or not task.get("due_at"):
            continue
        try:
            if ws.parse_dt(str(task["due_at"]).replace("Z", "+00:00")) < now:
                overdue += 1
        except (TypeError, ValueError):
            continue
    parts = []
    if tickets:
        parts.append(f"{len(tickets)} übernommene Ticket{'s' if len(tickets) != 1 else ''} noch offen – bei Bedarf freigeben oder übergeben")
    if overdue:
        parts.append(f"{overdue} überfällige Aufgabe{'n' if overdue != 1 else ''}")
    return (" Noch offen: " + "; ".join(parts) + ".") if parts else " Keine offenen Tickets oder überfälligen Aufgaben – sauberer Abschluss! ✅"


SHIFT_ACTIONS = ("start", "break", "resume", "end")


def apply_shift_action(mod_id, shift_action: str) -> tuple[bool, str]:
    """BOT-03: start/pause/resume/end one person's shift – the single logic for the dashboard, the Discord
    panel and /dienst. Synchronous on purpose: load and save happen without an await in between."""
    mod_id = str(mod_id)
    shifts_db = ws.load_shifts()
    team_db = ws.load_json(ws.DATA_FILE, {})
    active = shifts_db["active_shifts"]
    shift = active.get(mod_id)
    now = ws.now_de()

    if shift_action == "start":
        if shift:
            return False, "Du hast bereits eine laufende Schicht."
        if len(ws.active_warns(ws.user_entry(team_db, mod_id))) >= 5:
            return False, "Schicht-Start gesperrt: Du hast bereits 5 aktive Verwarnungen!"
        # An active leave is informational, not a lock: team members may
        # voluntarily work during an LOA without deleting or shortening it.
        loa = ws.get_loas().get(mod_id)
        leave_active = bool(loa and loa.get("active"))
        active[mod_id] = {
            "status": "online",
            "started_at_iso": now.isoformat(),
            "segment_start_iso": now.isoformat(),
            "date": now.strftime("%Y-%m-%d"),
            "accumulated_seconds": 0,
        }
        msg = (
            f"Schicht gestartet. Deine Abmeldung bleibt bis {ws.fmt_date(loa['bis'])} hinterlegt "
            "und wird nicht automatisch beendet."
            if leave_active
            else "Schicht gestartet – viel Erfolg!"
        )

    elif shift_action == "break" and shift and shift.get("status") == "online":
        shift["accumulated_seconds"] = ws.shift_elapsed_precise(shift, now)
        shift["status"] = "break"
        shift["segment_start_iso"] = None
        msg = "Pause gestartet."

    elif shift_action == "resume" and shift and shift.get("status") == "break":
        shift["status"] = "online"
        shift["segment_start_iso"] = now.isoformat()
        msg = "Schicht fortgesetzt."

    elif shift_action == "end" and shift:
        duration = ws.shift_elapsed(shift, now)
        shifts_db["history"].append({
            "mod_id": mod_id, "date": shift.get("date"), "duration_seconds": duration,
            "started_at_iso": shift.get("started_at_iso"), "ended_at_iso": now.isoformat(),
        })
        del active[mod_id]
        msg = f"Schicht beendet – {format_shift_duration(duration)} gutgeschrieben."
        # Handover hint (never blocks ending the shift): what is still open for this person.
        try:
            msg += ws.shift_end_open_items_text(mod_id, now)
        except Exception as exc:
            print(f"⚠️ Schichtende-Übersicht nicht verfügbar: {type(exc).__name__}")
    else:
        return False, "Diese Aktion ist gerade nicht möglich."

    ws.save_json(ws.SHIFTS_FILE, shifts_db)
    return True, msg

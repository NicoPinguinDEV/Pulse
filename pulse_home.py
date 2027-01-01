"""Mein Pulse: personal start page for every team member (shift, goal, tasks, status)."""
from __future__ import annotations

from datetime import datetime

from fastapi import Cookie, Request
from fastapi.responses import HTMLResponse, RedirectResponse

import pulse_db as db
import pulse_flags
import pulse_help
import pulse_home_ingame as home_ingame
import pulse_home_layouts as home_layouts
import pulse_live
from pulse_ingame_operations import OperationDenied, OperationError
from pulse_home_shifts import HOME_SHIFT_HEAD, active_shift_profiles
from pulse_shift_clock import shift_clock, shift_clock_head
from pulse_home_styles import HOME_LAYOUT_HEAD
from pulse_home_utils import (
    WEEKDAY_SHORT,
    daily_seconds,
    due_state,
    format_hm,
    goal_progress,
    greeting,
    shift_streak,
)
from pulse_melonly_search import MELOONLY_SEARCH_HEAD

DUE_PILL = {
    "overdue": ("bad", "Überfällig"),
    "today": ("warn", "Heute fällig"),
    "soon": ("warn", "Bald fällig"),
    "later": ("", "Geplant"),
}

HOME_WIDGETS = (
    ("week", "Meine Woche"),
    ("tickets", "Meine Tickets"),
    ("tasks", "Meine Aufgaben"),
    ("waiting", "Wartet auf dich"),
    ("status", "Mein Status"),
    ("meeting", "Nächste Besprechung"),
    ("inbox", "Neu für mich"),
    ("shift_notes", "Schichtnotizen"),
    ("live", "Live-Status"),
    ("ack", "Offene Bestätigungen"),
    ("polls", "Aktive Abstimmungen"),
    ("besprechungen", "Besprechungen"),
)
DEFAULT_HOME_WIDGETS = tuple(key for key, _label in HOME_WIDGETS)
HOME_WIDGETS_KEY = "home_widgets"
FAVORITES_KEY = "dashboard_favorites"
MAX_DASHBOARD_FAVORITES = 8


def _safe_favorite_destinations(destinations):
    """Return only known, local dashboard paths from the configured destination map."""
    paths = destinations.keys() if isinstance(destinations, dict) else destinations or ()
    safe = []
    for raw in paths:
        path = str(raw)
        if (
            path.startswith("/")
            and not path.startswith("//")
            and "\\" not in path
            and not any(ord(char) < 32 for char in path)
            and "://" not in path
        ):
            safe.append(path)
    return safe


def normalize_dashboard_favorites(value, destinations):
    """Keep user favorites unique, local, allowlisted, ordered, and bounded."""
    if not isinstance(value, (list, tuple)):
        return []
    allowed = set(_safe_favorite_destinations(destinations))
    selected = []
    for raw in value:
        path = str(raw)
        if path in allowed and path not in selected:
            selected.append(path)
            if len(selected) >= MAX_DASHBOARD_FAVORITES:
                break
    return selected


def normalize_home_widgets(value):
    """Keep only known widgets; None/invalid legacy values use the complete default layout."""
    if value is None or not isinstance(value, (list, tuple, set)):
        return list(DEFAULT_HOME_WIDGETS)
    selected = {str(item) for item in value}
    return [key for key, _label in HOME_WIDGETS if key in selected]


def member_open_tickets(user_id: str, limit: int = 50) -> list[dict]:
    """Fetch a bounded page of a member's open tickets; filter before LIMIT in SQLite."""
    return db.list_tickets(claimed_by_id=str(user_id), limit=limit, open_only=True)



def _top_team_role(member, team_role_ids):
    ids = {int(x) for x in team_role_ids or [] if str(x).isdigit()}
    roles = [r for r in getattr(member, "roles", []) if r.id in ids]
    return max(roles, key=lambda r: r.position) if roles else None


def register(app) -> None:
    import webserver as ws
    from pulse_pro import parse_due, render_pro_page

    e = ws.esc

    def card(title, inner, action=""):
        return (
            f'<section class="pulse-card"><div class="pulse-card-h"><h2 class="pulse-section-title">{title}</h2>{action}</div>'
            f'<div class="pulse-card-b">{inner}</div></section>'
        )

    def live_region(key, markup):
        """Mark read-only home widgets for targeted refreshes from the current server-rendered page."""
        return f'<div data-pulse-live-region="{e(key)}">{markup}</div>'

    # Buttons sit on the red/anthracite hero, so they use white/translucent styles for contrast.
    HERO_BTN = {
        "primary": "background:#fff;color:#B21C32;border-color:#fff",
        "ghost": "background:rgba(255,255,255,.14);color:#fff;border-color:rgba(255,255,255,.35)",
    }

    def shift_button(action, label, kind):
        return (
            '<form action="/shift/action" method="post" class="inline">'
            f'<input type="hidden" name="shift_action" value="{action}"><input type="hidden" name="return_to" value="/me">'
            f'<button class="pulse-btn" style="{HERO_BTN[kind]}">{label}</button></form>'
        )

    @app.get("/me", response_class=HTMLResponse)
    async def my_pulse(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        uid = str(ctx.user["id"])
        now = ws.now_de()
        today = now.date()
        perms = ctx.perms

        # ---- Schicht & Wochenziel ----
        # The home view also renders the live team roster, so read the shared
        # shift state once and use the same history for every weekly total.
        shifts = ws.load_shifts()
        active = shifts.get("active_shifts", {})
        history = shifts.get("history", [])
        current = active.get(uid)
        status = current.get("status") if current else "offline"
        elapsed = ws.shift_elapsed(current, now) if current else 0
        weekly = ws.calculate_weekly_seconds(uid, history, active)
        goal = float(ctx.config.get("weekly_goal_hours", 3.0) or 0)
        pct, remaining = goal_progress(weekly, goal)
        try:
            active_date = datetime.strptime(str(current.get("date")), "%Y-%m-%d").date() if current else None
        except (TypeError, ValueError):
            active_date = today if current else None
        days = daily_seconds(history, uid, today, 7, active_date=active_date, active_seconds=elapsed)
        streak = shift_streak(history, uid, today, active_today=bool(current))

        # ---- Status: Warnungen & Abmeldung ----
        team_db = ws.load_json(ws.DATA_FILE, {})
        entry = dict(team_db.get(uid) or {})
        warns = ws.active_warns(entry)
        loa = ws.get_loas().get(uid)
        loa_active = bool(loa and loa.get("active"))

        # ---- Aufgaben, Tickets, Inbox, Meeting ----
        tasks = [t for t in db.list_tasks(assignee_id=uid, limit=60) if t.get("status") not in ("done", "archived")]
        tasks.sort(key=lambda t: (parse_due(t.get("due_at")) is None, str(t.get("due_at") or "")))
        my_tickets = member_open_tickets(uid, limit=50)
        unread = [n for n in db.notifications(uid, 20) if not n.get("read_at")][:5]
        meeting = ws.load_meetings()
        my_rsvp = (meeting.get("rsvps", {}).get(uid) or {}).get("status")

        member = ctx.member
        name = (member.display_name if member else None) or ctx.user.get("global_name") or ctx.user.get("username") or "Team"
        role = _top_team_role(member, ctx.config.get("team_role_ids", [])) if member else None

        shift_profiles = active_shift_profiles(ws, ctx, active, now)

        # ---- Hero mit Schichtsteuerung ----
        status_label = {"online": "Im Dienst", "break": "Pause", "offline": "Nicht im Dienst"}.get(status, "Nicht im Dienst")
        if status == "online":
            buttons = shift_button("break", "⏸ Pause", "ghost") + shift_button("end", "■ Schicht beenden", "ghost")
        elif status == "break":
            buttons = shift_button("resume", "▶ Fortsetzen", "primary") + shift_button("end", "■ Schicht beenden", "ghost")
        else:
            buttons = shift_button("start", "▶ Schicht starten", "primary")
        goal_bar = (
            f'<div class="pulse-progress" role="progressbar" aria-label="Wochenziel" '
            f'aria-valuenow="{pct}" aria-valuetext="{format_hm(weekly)} von {goal:g} Stunden">'
            f'<span style="width:{pct}%"></span></div>'
            if goal > 0 else ""
        )
        hero = f'''
        <div class="pulse-hero me-hero"><div class="pulse-hero-grid">
          <div class="me-welcome"><div class="pulse-kicker">Mein Pulse · {e(now.strftime("%d.%m.%Y"))}</div>
            <h1 class="pulse-title">{e(greeting(now.hour))}, {e(name)}</h1>
            <div class="pulse-sub">{e(role.name) if role else "Teammitglied"} · {status_label}{" · Abmeldung bis " + e(ws.fmt_date(loa.get("bis"))) if loa_active else ""}</div>
            <div class="flex flex-wrap gap-2 mt-4">{buttons}</div></div>
          <div class="pulse-hero-box">
            <div class="me-shift-clock">
              <div class="label">Aktuelle Schicht</div>
              {shift_clock(ws, current, now, "value pulse-time", "meShiftTimer", tag="div")}
            </div>
            {shift_profiles}
            <div class="me-week-summary">
              <div class="label">Gesamt diese Woche: <strong>{format_hm(weekly)}</strong></div>
              {f'<div class="label">Wochenziel: {goal:g} h</div>' if goal > 0 else ""}
              {goal_bar}
            </div>
          </div>
        </div></div>'''

        melonly_history = ""
        melonly_panel = card("Melonly", '<p class="pulse-row-meta">Für Melonly fehlt dir die Leseberechtigung.</p>')
        if ws.can_access_melonly(ctx):
            melonly_repo = ws.get_melonly_repository()
            page_size = 8
            log_counts = melonly_repo.count_by_type()
            total_logs = sum(log_counts.get(kind, 0) for kind in ws.VALID_LOG_TYPES)
            last_page = max(1, (total_logs + page_size - 1) // page_size)
            try:
                requested_page = int(request.query_params.get("melonly_page", "1"))
            except ValueError:
                requested_page = 1
            history_page = min(max(1, requested_page), last_page)
            melonly_logs = melonly_repo.latest_matching_types(
                ws.VALID_LOG_TYPES, page_size, offset=(history_page - 1) * page_size,
            )
            melonly_types = [
                ("Warn", bool(perms.get("can_warn"))),
                ("Kick", bool(perms.get("can_moderate_kicks"))),
                ("Ban", bool(perms.get("can_moderate_bans"))),
                ("Ban BOLO", bool(perms.get("can_moderate_bolo"))),
                ("Notiz", bool(perms.get("can_add_notes"))),
            ]
            if perms.get("is_admin"):
                melonly_types = [(kind, True) for kind, _allowed in melonly_types]
            melonly_options = "".join(
                f'<option value="{kind}">{kind}</option>' for kind, allowed in melonly_types if allowed
            )
            melonly_form = (
                '<form action="/log/create" method="post" id="melonlyForm" data-melonly-home class="me-melonly-form">'
                '<input type="hidden" name="return_to" value="/me">'
                '<div class="me-melonly-field">'
                '<label for="melonlyName">Roblox-Spieler suchen</label>'
                f'<input id="melonlyName" name="target_user" maxlength="50" required placeholder="@Username" '
                f'autocomplete="off" aria-controls="melonlySuggestions" class="{ws.INPUT} w-full">'
                '<div id="melonlySuggestions" hidden class="me-melonly-suggestions" '
                'role="group" aria-label="Roblox-Spielervorschläge"></div>'
                '<input type="hidden" id="melonlyId" name="roblox_id">'
                '<div id="melonlyPreview" hidden></div></div>'
                '<div class="me-melonly-field">'
                '<label for="meMelonlyType">Vorgang</label>'
                f'<select id="meMelonlyType" name="log_type" required class="{ws.INPUT} w-full">{melonly_options}</select></div>'
                '<div class="me-melonly-field me-melonly-reason">'
                '<label for="meMelonlyReason">Grund</label>'
                f'<textarea id="meMelonlyReason" name="reason" maxlength="1000" required rows="3" placeholder="Begründung" class="{ws.INPUT} w-full"></textarea></div>'
                '<button class="pulse-btn primary me-melonly-submit" type="submit">Melonly-Eintrag speichern</button></form>'
                if melonly_options else
                '<p class="pulse-row-meta">Du kannst Melonly-Einträge ansehen, hast aber keine Schreibberechtigung.</p>'
            )
            melonly_rows = []
            for log in melonly_logs:
                kind = log.get("type") or "Log"
                pill_class = {"Ban": "bad", "Ban BOLO": "bad", "Kick": "warn", "Warn": "warn"}.get(kind, "")
                melonly_rows.append(
                    '<li class="me-recent-entry"><div class="me-recent-main">'
                    f'<div class="me-recent-title">{e(log.get("target_user") or "Unbekannt")}</div>'
                    f'<div class="me-recent-date">{e(log.get("created_at") or "")}</div></div>'
                    f'<span class="pulse-pill {pill_class}">{e(kind)}</span>'
                    f'<p class="me-recent-reason">{e(log.get("reason") or "")}</p></li>'
                )
            recent = (
                '<div class="me-recent-scroll" tabindex="0" role="region" aria-label="Letzte Melonly-Einträge">'
                '<ul class="me-recent-list" role="list">' + "".join(melonly_rows) + '</ul></div>'
                if melonly_rows else '<div class="pulse-empty">Noch keine Melonly-Einträge.</div>'
            )
            if last_page > 1:
                newer = (
                    f'<a class="pulse-btn ghost" href="/me?melonly_page={history_page - 1}#me-melonly-history">← Neuere</a>'
                    if history_page > 1 else ""
                )
                older = (
                    f'<a class="pulse-btn ghost" href="/me?melonly_page={history_page + 1}#me-melonly-history">Ältere →</a>'
                    if history_page < last_page else ""
                )
                recent += (
                    '<nav class="me-history-pages" aria-label="Seiten im Melonly-Verlauf">'
                    f'<span>Seite {history_page} von {last_page}</span><div>{newer}{older}</div></nav>'
                )
            melonly_panel = card(
                "Melonly", melonly_form,
                '<a href="/melonly" class="me-melonly-link">Alle ansehen →</a>',
            )
            melonly_history = (
                '<aside id="me-melonly-history" class="me-melonly-history" aria-label="Melonly-Verlauf">'
                f'<div id="melonlyGlobal">{card("Letzte Einträge", recent)}</div>'
                '<div id="melonlyFile" hidden aria-live="polite"></div></aside>'
            )

        # ---- Kennzahlen ----
        stats = [
            ("◷", "Woche", format_hm(weekly)),
            ("◎", "Wochenziel", f"{pct} %"),
            ("🔥", "Serie", f"{streak} {'Tag' if streak == 1 else 'Tage'}"),
            ("▣", "Meine Tickets", str(len(my_tickets))),
            ("✓", "Offene Aufgaben", str(len(tasks))),
            ("⚠", "Aktive Warnungen", f"{len(warns)}/5"),
        ]
        stat_html = "".join(
            f'<div class="pulse-stat"><div class="icon">{icon}</div><div class="label">{label}</div><div class="value">{e(value)}</div></div>'
            for icon, label, value in stats
        )

        # ---- 7-Tage-Verlauf ----
        peak = max(1, *(seconds for _, seconds in days))
        bars = "".join(
            f'<li class="me-day{" is-today" if day == today else ""}" '
            f'aria-label="{e(day.strftime("%d.%m.%Y"))}, {e(format_hm(seconds))}">'
            f'<span class="pulse-time me-day-duration">{format_hm(seconds)}</span>'
            '<div class="me-day-track" aria-hidden="true">'
            f'<span style="height:{max(4, int(seconds * 100 / peak)) if seconds else 0}%"></span></div>'
            f'<span class="me-day-label">{WEEKDAY_SHORT[day.weekday()]}</span></li>'
            for day, seconds in days
        )
        shift_chart = f'<ul class="me-week-chart" role="list" aria-label="Schichtdauer je Tag">{bars}</ul>'
        goal_text = (
            f"Noch {format_hm(remaining)} bis zum Wochenziel." if remaining else "Wochenziel erreicht – stark! 🎉"
        )
        progress = (
            f'<div class="flex justify-between text-[11px] mb-2"><span>{goal_text}</span><b>{pct} %</b></div>'
            f'<div class="pulse-progress"><span style="width:{pct}%"></span></div>'
            + shift_chart
        )

        # ---- Aufgaben ----
        def task_row(t):
            due = parse_due(t.get("due_at"))
            state = due_state(due, now)
            kind, label = DUE_PILL.get(state, ("", "Ohne Deadline"))
            due_text = ws.fmt_date(str(t.get("due_at"))[:10]) if due else ""
            return (
                f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(t.get("title"))}</div>'
                f'<div class="pulse-row-meta">{e(due_text)}{" · " if due_text else ""}{e(t.get("priority") or "normal")}</div></div>'
                f'<div class="flex items-center gap-2"><span class="pulse-pill {kind}">{label}</span>'
                f'<form action="/tasks/update" method="post"><input type="hidden" name="task_id" value="{e(t.get("id"))}">'
                f'<input type="hidden" name="status" value="done"><button class="pulse-btn good" title="Als erledigt markieren">✓</button></form></div></div>'
            )
        task_html = "".join(task_row(t) for t in tasks[:6]) or '<div class="pulse-empty">Keine offenen Aufgaben – alles erledigt.</div>'
        if len(tasks) > 6:
            task_html += f'<a href="/tasks" class="block text-center text-[11px] text-indigo-500 mt-2">Alle {len(tasks)} Aufgaben ansehen →</a>'

        # ---- Mein Status ----
        warn_rows = "".join(
            f'<div class="pulse-alert"><strong>⚠ {e(w.get("reason") or "Ohne Grund")}</strong>'
            f'<div class="text-slate-400 mt-1">{e(w.get("date") or "")}'
            f'{" · läuft ab " + e(str(w.get("expires_at"))[:10]) if w.get("expires_at") else ""}</div></div>'
            for w in warns
        ) or '<div class="pulse-alert"><strong>✓ Keine aktiven Warnungen</strong><div class="text-slate-400 mt-1">Weiter so!</div></div>'
        loa_html = (
            f'<div class="pulse-alert mt-2"><strong>☾ Abgemeldet bis {e(ws.fmt_date(loa.get("bis")))}</strong>'
            f'<div class="text-slate-400 mt-1">{e(loa.get("grund") or "")}</div></div>'
            if loa_active else
            '<a href="/loa" class="pulse-alert mt-2 block"><strong>☾ Keine aktive Abmeldung</strong><div class="text-slate-400 mt-1">Abwesend? Hier abmelden →</div></a>'
        )

        # ---- Meeting ----
        rsvp_text = {"accepted": "✓ Zugesagt", "declined": "✕ Abgesagt"}.get(my_rsvp, "Noch keine Rückmeldung")
        rsvp_forms = "".join(
            f'<form action="/action" method="post"><input type="hidden" name="action" value="meeting_rsvp">'
            f'<input type="hidden" name="rsvp_status" value="{value}"><button class="pulse-btn {kind}">{label}</button></form>'
            for value, label, kind in (("accepted", "Zusagen", "good"), ("declined", "Absagen", "ghost"))
            if value != my_rsvp
        )
        meeting_html = (
            f'<div class="pulse-row-title">{e(meeting.get("title"))}</div>'
            f'<div class="pulse-row-meta mt-1">🗓 {e(meeting.get("date_time"))}</div>'
            f'<div class="flex flex-wrap items-center gap-2 mt-3"><span class="pulse-pill">{rsvp_text}</span>{rsvp_forms}</div>'
        )

        # ---- Inbox ----
        inbox_html = "".join(
            f'<a href="{e(n.get("url") or "/pulse-inbox") if str(n.get("url") or "").startswith("/") else "/pulse-inbox"}" class="pulse-row">'
            f'<div class="pulse-row-main"><div class="pulse-row-title">{e(n.get("title"))}</div><div class="pulse-row-meta">{e(n.get("body"))}</div></div></a>'
            for n in unread
        ) or '<div class="pulse-empty">Keine ungelesenen Benachrichtigungen.</div>'

        # ---- Wartet auf dich (Führung) ----
        waiting = ""
        if perms.get("can_manage_applications") or perms.get("can_promote") or perms.get("is_admin"):
            apps = sum(1 for a in ws.load_json(ws.APPS_FILE, {}).values() if isinstance(a, dict) and a.get("status") == "pending")
            if apps:
                waiting += f'<a href="/applications" class="pulse-alert block"><strong>✎ {apps} offene Bewerbungen</strong></a>'
        if perms.get("can_promote") or perms.get("is_admin"):
            promos = len(db.promotion_requests("pending", 200))
            if promos:
                waiting += f'<a href="/promotions" class="pulse-alert block"><strong>⇧ {promos} Beförderungsanträge</strong></a>'
        if perms.get("can_manage_tickets") or perms.get("can_promote") or perms.get("is_admin"):
            unclaimed = sum(1 for t in db.list_tickets(limit=300) if t.get("status") == "open" and not t.get("claimed_by_id"))
            if unclaimed:
                waiting += f'<a href="/tickets" class="pulse-alert block"><strong>▣ {unclaimed} Tickets ohne Bearbeiter</strong></a>'
        # ---- Meine Tickets: who is waiting on whom, with the reason (same rules as /tickets) ----
        from pulse_ticket_design import automation_settings
        from pulse_ticket_triage import triage
        ticket_settings = automation_settings(ws.pulse_ticket_config().get("automation"))
        triaged = sorted(((t, triage(t, now, ticket_settings)) for t in my_tickets), key=lambda pair: pair[1]["sort_key"])
        ticket_rows = "".join(
            f'<div class="pulse-row" style="flex-wrap:wrap"><div class="pulse-row-main" style="flex:1;min-width:160px">'
            f'<div class="pulse-row-title">{e(t.get("user_name") or "Ticket")}</div>'
            f'<div class="pulse-row-meta {"text-rose-500" if info["overdue"] else ""}">{e(info["reason"])}</div>'
            f'<div class="pulse-row-meta text-indigo-500">→ {e(info["next_step"])}</div></div>'
            + (f'<a class="pulse-btn ghost" target="_blank" rel="noopener" href="https://discord.com/channels/{ctx.guild.id}/{e(t.get("channel_id"))}">Öffnen ↗</a>'
               if str(t.get("channel_id") or "").isdigit() else "")
            + "</div>"
            for t, info in triaged[:5]
        ) or '<div class="pulse-empty">Du bearbeitest gerade keine Tickets.</div>'
        tickets_card = card("🎫 Meine Tickets", ticket_rows, '<a href="/tickets?status=mine" class="text-[11px] text-indigo-500">Alle →</a>')

        cockpit_link = (
            '<a href="/cockpit" class="text-[11px] text-indigo-500">Cockpit →</a>'
            if perms.get("can_promote") or perms.get("is_admin") else ""
        )
        waiting_card = card("⏳ Wartet auf dich", waiting, cockpit_link) if waiting else ""

        # U-02: personal start page and widget preferences; stored per user in pulse.db settings.
        current_start = ws.start_page_for(ctx.user["id"])
        start_options = "".join(f'<option value="{e(path)}"{" selected" if path == current_start else ""}>{e(label)}</option>'
                                for path, label in ws.START_PAGES.items())
        active_layout = home_layouts.active_layout(uid)
        selected_widgets = (active_layout["widgets"] if active_layout
                            else normalize_home_widgets(db.get_setting(f"{HOME_WIDGETS_KEY}:{uid}", None)))
        favorite_key = f"{FAVORITES_KEY}:{uid}"
        favorites = normalize_dashboard_favorites(db.get_setting(favorite_key, []), ws.START_PAGES)
        safe_pages = set(_safe_favorite_destinations(ws.START_PAGES))
        favorite_rows = "".join(
            f'<div class="pulse-row"><div class="pulse-row-main"><a class="pulse-row-title" href="{e(path)}">{e(ws.START_PAGES[path])}</a>'
            f'<div class="pulse-row-meta">{e(path)}</div></div>'
            f'<form method="post" action="/me/favorites/remove"><input type="hidden" name="path" value="{e(path)}">'
            f'<button class="pulse-btn ghost" type="submit" aria-label="Favorit entfernen">Entfernen</button></form></div>'
            for path in favorites
        ) or '<div class="pulse-empty">Noch keine Favoriten gespeichert.</div>'
        favorite_options = "".join(
            f'<option value="{e(path)}">{e(label)}</option>'
            for path, label in ws.START_PAGES.items()
            if path not in favorites and path in safe_pages
        )
        favorite_add = (
            f'<form method="post" action="/me/favorites/add" class="flex flex-wrap gap-2 mt-3">'
            f'<label class="sr-only" for="favoritePath">Dashboard-Seite auswählen</label>'
            f'<select id="favoritePath" name="path" class="pulse-input flex-1" required>{favorite_options}</select>'
            f'<button class="pulse-btn ghost" type="submit" {"disabled" if len(favorites) >= MAX_DASHBOARD_FAVORITES or not favorite_options else ""}>Hinzufügen</button></form>'
            f'<p class="text-[11px] text-slate-400 mt-2">Bis zu {MAX_DASHBOARD_FAVORITES} persönliche Schnellzugriffe.</p>'
        )
        favorites_card = card("⭐ Meine Favoriten", favorite_rows + favorite_add)
        widget_checks = "".join(
            f'<label class="flex items-center gap-2 text-sm"><input type="checkbox" name="widgets" value="{key}" '
            f'class="accent-orange-600"{" checked" if key in selected_widgets else ""}> {e(label)}</label>'
            for key, label in HOME_WIDGETS
        )
        start_page_form = (
            f'<form method="post" action="/me/start-page" class="space-y-3">'
            f'<div class="flex flex-wrap gap-2 items-center">'
            f'<label class="sr-only" for="startPage">Startseite</label>'
            f'<select id="startPage" name="start_page" class="pulse-input flex-1">{start_options}</select>'
            f'<button class="pulse-btn ghost" type="submit">Speichern</button></div>'
            f'<p class="text-[11px] text-slate-400">Diese Seite öffnet sich nach dem Login.</p>'
            f'<fieldset class="space-y-2"><legend class="text-xs font-semibold mb-2">Widgets auf „Mein Pulse“{pulse_help.tip("widgets")}</legend>'
            f'<input type="hidden" name="widgets_present" value="1">{widget_checks}'
            f'<p class="text-[11px] text-slate-400">Wähle die Karten aus, die du auf deiner persönlichen Startseite sehen möchtest.</p></fieldset>'
            f'</form>'
            f'<a href="/me/layouts" class="text-[11px] text-indigo-500 mt-2 inline-block">🎛 Eigene Dashboard-Layouts verwalten'
            f'{" · aktiv: " + e(active_layout["name"]) if active_layout else ""} →</a>'
            f'<a href="/me/sessions" class="text-[11px] text-indigo-500 mt-2 inline-block">🔐 Meine Sitzungen verwalten →</a>'
            + (' <a href="/me/month" class="text-[11px] text-indigo-500 mt-2 inline-block">📅 Mein Monat →</a>'
               if pulse_flags.enabled("my_month") else "")
        )
        widget_cards = {
            "week": live_region("me-week", card("📈 Meine Woche", progress, '<a href="/stats" class="text-[11px] text-indigo-500">Analytics →</a>')),
            "tickets": live_region("me-tickets", tickets_card),
            "tasks": card("📋 Meine Aufgaben", task_html, '<a href="/tasks" class="text-[11px] text-indigo-500">Alle →</a>'),
            "status": live_region("me-status", card("🛡 Mein Status", warn_rows + loa_html)),
            "meeting": card("🎙 Nächste Besprechung", meeting_html, '<a href="/meetings" class="text-[11px] text-indigo-500">Details →</a>'),
            "inbox": live_region("me-inbox", card("📥 Neu für mich", inbox_html, '<a href="/pulse-inbox" class="text-[11px] text-indigo-500">Inbox →</a>')),            "live": card("📡 Live-Status", pulse_live.widget_html(e, pulse_live.is_lead(ctx.perms))),
        }
        if waiting_card:
            widget_cards["waiting"] = waiting_card
        try:  # #57: weitere Widgets aus den neuen Modulen; ein Fehler lässt nur das jeweilige Widget weg
            import pulse_home_widgets
            widget_cards.update(pulse_home_widgets.cards(uid, card, e))
        except Exception:  # noqa: BLE001
            pass
        if "shift_notes" in selected_widgets and ctx.guild:
            recent_shift_notes = db.list_shift_notes(ctx.guild.id, uid, limit=8)
            shift_note_rows = "".join(
                f'<div class="pulse-row"><div class="pulse-row-main">'
                f'<div class="pulse-row-meta">Schichtnotiz · {e(str(item.get("created_at") or "")[:16].replace("T", " "))}</div>'
                f'<div class="text-xs whitespace-pre-wrap">{e(item.get("note") or "")}</div>'
                f'</div></div>'
                for item in recent_shift_notes
            ) or '<div class="pulse-empty">Noch keine Schichtnotizen vorhanden.</div>'
            if current and current.get("started_at_iso"):
                if perms.get("can_add_notes") or perms.get("is_admin"):
                    shift_note_form = (
                        '<form action="/shift/notes" method="post" class="mt-3 space-y-2">'
                        '<input type="hidden" name="return_to" value="/me">'
                        '<label class="block text-xs font-semibold" for="shiftNoteText">Notiz für deine aktuelle Schicht</label>'
                        '<textarea id="shiftNoteText" name="note" maxlength="1000" required '
                        'class="pulse-input w-full" rows="3" placeholder="Wichtige Ereignisse, offene Punkte oder Hinweise für die nächste Schicht…"></textarea>'
                        '<button class="pulse-btn ghost" type="submit">Schichtnotiz speichern</button></form>'
                    )
                else:
                    shift_note_form = '<p class="text-xs text-slate-400 mt-3">Dir fehlt die Berechtigung zum Erstellen von Schichtnotizen.</p>'
            else:
                shift_note_form = '<p class="text-xs text-slate-400 mt-3">Notizen können während einer laufenden Schicht hinzugefügt werden.</p>'
            widget_cards["shift_notes"] = card(
                "🗒 Schichtnotizen",
                shift_note_rows + shift_note_form,
                f'<a href="/member/{e(uid)}" class="text-[11px] text-indigo-500">Teamakte →</a>',
            )

        left_widgets = []
        right_widgets = [favorites_card]
        if active_layout:
            ordered = [key for key in active_layout["widgets"] if key in widget_cards]
            if active_layout["columns"] == 1:
                left_widgets = [widget_cards[key] for key in ordered]
            else:
                midpoint = (len(ordered) + 1) // 2
                left_widgets = [widget_cards[key] for key in ordered[:midpoint]]
                right_widgets.extend(widget_cards[key] for key in ordered[midpoint:])
        else:
            if "week" in selected_widgets:
                left_widgets.append(widget_cards["week"])
            if "tickets" in selected_widgets:
                left_widgets.append(widget_cards["tickets"])
            if "tasks" in selected_widgets:
                left_widgets.append(widget_cards["tasks"])
            if waiting_card and "waiting" in selected_widgets:
                right_widgets.append(widget_cards["waiting"])
            for key in ("status", "meeting", "inbox", "shift_notes", "live", "ack", "polls", "besprechungen"):
                if key in selected_widgets and key in widget_cards:
                    right_widgets.append(widget_cards[key])

        raw_ingame_page = request.query_params.get("ingame_page", "")
        ingame_page = int(raw_ingame_page) if raw_ingame_page.isascii() and raw_ingame_page.isdecimal() and len(raw_ingame_page) <= 3 else 1
        ingame_card = home_ingame.render(
            ctx, active, getattr(request.app.state, "bot", None), ws,
            request.query_params.get("ingame", ""), ingame_page,
        )
        body = f'''
        <div class="me-workspace">
          <div class="me-dashboard-grid{' has-history' if melonly_history else ''}">
            <section class="me-duty" aria-label="Schichtsteuerung">{hero}</section>
            <section class="me-melonly-compose" aria-label="Melonly">{melonly_panel}</section>
            {melonly_history}
          </div>
          {ingame_card}
          {card("Schichtzeiten · Letzte 7 Tage", shift_chart)}
        </div>'''
        head = (HOME_LAYOUT_HEAD + HOME_SHIFT_HEAD + shift_clock_head(ws.now_de())
                + (home_ingame.INGAME_HEAD if ingame_card else "")
                + (MELOONLY_SEARCH_HEAD if melonly_history else ""))
        return render_pro_page(ws, "Mein Pulse", ctx, "me", body, head)

    @app.post("/me/start-page")
    async def my_start_page(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        choice = str(form.get("start_page") or "")
        if choice not in ws.START_PAGES:
            return ws.back("/me", "Diese Startseite gibt es nicht.", False)
        db.set_setting(f"start_page:{ctx.user['id']}", choice)
        if str(form.get("widgets_present") or "") == "1":
            selected = normalize_home_widgets(form.getlist("widgets"))
            db.set_setting(f"{HOME_WIDGETS_KEY}:{ctx.user['id']}", selected)
            db.delete_setting(f"{home_layouts.ACTIVE_KEY}:{ctx.user['id']}")
            return ws.back("/me", f"Startseite und {len(selected)} Widget(s) gespeichert. Das Standard-Layout ist aktiv.", True)
        return ws.back("/me", f"Startseite gespeichert: {ws.START_PAGES[choice]}.", True)

    @app.get("/me/layouts", response_class=HTMLResponse)
    async def my_home_layouts(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        uid = str(ctx.user["id"])
        layouts = home_layouts.list_layouts(uid)
        active = home_layouts.active_layout(uid)
        selected = active["widgets"] if active else normalize_home_widgets(
            db.get_setting(f"{HOME_WIDGETS_KEY}:{uid}", None)
        )
        positions = {key: index + 1 for index, key in enumerate(selected)}
        fields = []
        for index, (key, label) in enumerate(HOME_WIDGETS, 1):
            checked = " checked" if key in selected else ""
            position = positions.get(key, index)
            fields.append(
                f'<div class="pulse-row" data-widget-row="{key}" draggable="true" '
                f'style="align-items:center;cursor:grab">'
                f'<span aria-hidden="true" class="text-slate-400">⠿</span>'
                f'<label style="display:flex;gap:8px;align-items:center;flex:1">'
                f'<input type="checkbox" name="widgets" value="{key}"{checked}>{e(label)}</label>'
                f'<label class="text-xs">Position <input class="pulse-input" style="width:64px" type="number" '
                f'min="1" max="{len(HOME_WIDGETS)}" name="position_{key}" value="{position}"></label>'
                f'<div class="flex gap-1"><button class="pulse-btn ghost" type="button" data-widget-move="up" '
                f'aria-label="{e(label)} nach oben" title="Nach oben">↑</button>'
                f'<button class="pulse-btn ghost" type="button" data-widget-move="down" '
                f'aria-label="{e(label)} nach unten" title="Nach unten">↓</button></div></div>'
            )
        rows = []
        for item in layouts:
            is_active = bool(active and active["id"] == item["id"])
            status = '<span class="pulse-pill good">Aktiv</span>' if is_active else ""
            rows.append(
                f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(item["name"])} {status}</div>'
                f'<div class="pulse-row-meta">{len(item["widgets"])} Widgets · {item["columns"]} Spalte(n)</div></div>'
                f'<div class="flex flex-wrap gap-2"><form method="post" action="/me/layouts/activate">'
                f'<input type="hidden" name="layout_id" value="{e(item["id"])}">'
                f'<button class="pulse-btn ghost" type="submit">Aktivieren</button></form>'
                f'<form method="post" action="/me/layouts/delete">'
                f'<input type="hidden" name="layout_id" value="{e(item["id"])}">'
                f'<button class="pulse-btn bad" type="submit">Löschen</button></form></div></div>'
            )
        rows_html = "".join(rows) or '<div class="pulse-empty">Noch keine eigenen Layouts gespeichert.</div>'
        fields_html = "".join(fields)
        active_name = e(active["name"]) if active else "Standard"
        body = (
            '<div class="pulse-topbar"><div><div class="pulse-section-title">🎛 Eigene Dashboard-Layouts</div>'
            '<div class="pulse-section-sub">Speichere mehrere persönliche Anordnungen deiner „Mein Pulse“-Widgets. '
            'Du kannst sie jederzeit wechseln; Berechtigungen und Teamdaten bleiben unverändert.</div></div>'
            '<a href="/me" class="pulse-btn ghost">← Mein Pulse</a></div>'
            f'<section class="pulse-card"><div class="pulse-card-b space-y-3">{rows_html}'
            '<form method="post" action="/me/layouts/default">'
            '<button class="pulse-btn ghost" type="submit">Standard-Layout verwenden</button></form>'
            '</div></section>'
            '<section class="pulse-card mt-4"><div class="pulse-card-h"><div class="pulse-section-title">Neues Layout speichern</div></div>'
            '<div class="pulse-card-b"><form method="post" action="/me/layouts/save" class="space-y-3">'
            '<label class="guard-field">Name<input class="pulse-input" name="name" maxlength="40" required placeholder="z. B. Support-Schicht"></label>'
            '<label class="guard-field">Spalten<select class="pulse-input" name="columns">'
            '<option value="2">Zwei Spalten</option><option value="1">Eine Spalte</option></select></label>'
            f'<fieldset id="homeWidgetOrder" data-home-widget-order class="space-y-2"><legend class="text-xs font-semibold">Widgets und Reihenfolge</legend>{fields_html}</fieldset>'
            '<p class="text-xs text-slate-400">Ziehe die Zeilen an die gewünschte Position oder nutze ↑ und ↓. Die Zahlen aktualisieren sich automatisch. Bei zwei Spalten wird die Reihenfolge in zwei gleich große Bereiche geteilt.</p>'
            '<button class="pulse-btn primary" type="submit">💾 Layout speichern und aktivieren</button></form></div></section>'
            f'<p class="text-xs text-slate-400 mt-3">Bis zu {home_layouts.MAX_LAYOUTS} eigene Layouts. Aktives Layout: {active_name}.</p>'
            '<script>'
            'document.addEventListener("DOMContentLoaded",function(){'
            'const list=document.querySelector("[data-home-widget-order]");if(!list)return;'
            'const rows=()=>Array.from(list.querySelectorAll("[data-widget-row]"));'
            'const sync=()=>rows().forEach((row,index)=>{const input=row.querySelector("input[name^=position_]");if(input)input.value=String(index+1);});'
            'let dragged=null;'
            'list.addEventListener("dragstart",function(event){const row=event.target.closest("[data-widget-row]");'
            'if(!row)return;dragged=row;event.dataTransfer.effectAllowed="move";event.dataTransfer.setData("text/plain",row.dataset.widgetRow);});'
            'list.addEventListener("dragover",function(event){if(!dragged)return;event.preventDefault();'
            'const target=event.target.closest("[data-widget-row]");if(!target||target===dragged)return;'
            'const rect=target.getBoundingClientRect();list.insertBefore(dragged,event.clientY<rect.top+rect.height/2?target:target.nextSibling);});'
            'list.addEventListener("drop",function(event){event.preventDefault();sync();});'
            'list.addEventListener("dragend",function(){dragged=null;sync();});'
            'list.addEventListener("click",function(event){const button=event.target.closest("[data-widget-move]");if(!button)return;'
            'const row=button.closest("[data-widget-row]");if(!row)return;const siblings=rows();const index=siblings.indexOf(row);'
            'if(button.dataset.widgetMove==="up"&&index>0)list.insertBefore(row,siblings[index-1]);'
            'if(button.dataset.widgetMove==="down"&&index>=0&&index<siblings.length-1)list.insertBefore(siblings[index+1],row);sync();});'
            '});</script>'
        )
        return HTMLResponse(render_pro_page(ws, "Eigene Layouts", ctx, "me", body))

    @app.post("/me/layouts/save")
    async def my_home_layout_save(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        positions = {key: form.get(f"position_{key}") for key, _label in HOME_WIDGETS}
        try:
            saved = home_layouts.save_layout(
                ctx.user["id"], form.get("name"), form.getlist("widgets"),
                columns=form.get("columns", 2), positions=positions,
            )
        except ValueError as exc:
            return ws.back("/me/layouts", str(exc), False)
        action = "ersetzt" if saved["replaced"] else "gespeichert"
        return ws.back("/me/layouts", f"Layout „{saved['name']}“ {action} und aktiviert.", True)

    @app.post("/me/layouts/activate")
    async def my_home_layout_activate(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        selected = home_layouts.activate_layout(ctx.user["id"], form.get("layout_id"))
        if selected is None:
            return ws.back("/me/layouts", "Dieses Layout wurde nicht gefunden.", False)
        return ws.back("/me/layouts", f"Layout „{selected['name']}“ aktiviert.", True)

    @app.post("/me/layouts/delete")
    async def my_home_layout_delete(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        removed = home_layouts.delete_layout(ctx.user["id"], form.get("layout_id"))
        if removed is None:
            return ws.back("/me/layouts", "Dieses Layout wurde nicht gefunden.", False)
        return ws.back("/me/layouts", f"Layout „{removed['name']}“ gelöscht.", True)

    @app.post("/me/layouts/default")
    async def my_home_layout_default(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        db.delete_setting(f"{home_layouts.ACTIVE_KEY}:{ctx.user['id']}")
        return ws.back("/me", "Dein Standard-Layout ist wieder aktiv.", True)

    @app.post("/me/favorites/add")
    async def my_favorite_add(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        path = str(form.get("path") or "")
        allowed = set(_safe_favorite_destinations(ws.START_PAGES))
        if path not in allowed:
            return ws.back("/me", "Diese Dashboard-Seite kann nicht als Favorit gespeichert werden.", False)
        key = f"{FAVORITES_KEY}:{ctx.user['id']}"
        favorites = normalize_dashboard_favorites(db.get_setting(key, []), ws.START_PAGES)
        if path in favorites:
            return ws.back("/me", "Diese Seite ist bereits in deinen Favoriten.", True)
        if len(favorites) >= MAX_DASHBOARD_FAVORITES:
            return ws.back("/me", f"Du kannst höchstens {MAX_DASHBOARD_FAVORITES} Favoriten speichern.", False)
        favorites.append(path)
        db.set_setting(key, favorites)
        return ws.back("/me", f"{ws.START_PAGES[path]} wurde zu deinen Favoriten hinzugefügt.", True)

    @app.post("/me/favorites/remove")
    async def my_favorite_remove(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        path = str(form.get("path") or "")
        key = f"{FAVORITES_KEY}:{ctx.user['id']}"
        favorites = normalize_dashboard_favorites(db.get_setting(key, []), ws.START_PAGES)
        if path not in favorites:
            return ws.back("/me", "Dieser Favorit wurde nicht gefunden.", False)
        favorites.remove(path)
        db.set_setting(key, favorites)
        return ws.back("/me", "Favorit entfernt.", True)

    @app.get("/me/sessions", response_class=HTMLResponse)
    async def my_sessions(request: Request, user_session: str = Cookie(None)):
        """U-14: own dashboard sessions with device and last activity."""
        import pulse_sessions
        from datetime import datetime, timezone
        ctx = ws.auth(request, user_session)
        current = (ws.verify_session_token(user_session, ws.TOKEN_DASHBOARD) or {}).get("sid")
        iso = lambda ts: datetime.fromtimestamp(float(ts), timezone.utc).isoformat(timespec="seconds")
        rows = "".join(
            f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(s["device"])}'
            f'{" · <b>dieses Gerät</b>" if s["sid"] == current else ""}</div><div class="pulse-row-meta">angemeldet {ws.time_tag(iso(s["created_at"]))}'
            f' · zuletzt aktiv {ws.time_tag(iso(s["last_seen"]))}</div></div>'
            + ("" if s["sid"] == current else
               f'<form method="post" action="/me/sessions/revoke"><input type="hidden" name="sid" value="{e(s["sid"])}">'
               f'<button class="pulse-btn ghost" type="submit">Abmelden</button></form>')
            + "</div>"
            for s in pulse_sessions.list_for(ctx.user["id"])
        ) or ws.empty_state("Keine gespeicherten Sitzungen – du bist mit einem älteren Login angemeldet.", "🔐")
        idle = pulse_sessions.IDLE_SECONDS // 3600
        body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">🔐 Meine Sitzungen</div>'
                f'<div class="pulse-section-sub">Geräte, auf denen du im Dashboard angemeldet bist. Nach {idle} h ohne Aktivität endet eine Sitzung automatisch.</div></div>'
                f'<a href="/me" class="pulse-btn ghost whitespace-nowrap">← Mein Pulse</a></div>'
                f'<section class="pulse-card"><div class="pulse-card-b space-y-2">{rows}</div></section>'
                f'<section class="pulse-card mt-4"><div class="pulse-card-b flex flex-wrap gap-2">'
                f'<form method="post" action="/me/sessions/revoke-others"><button class="pulse-btn ghost" type="submit">Alle anderen Geräte abmelden</button></form>'
                f'<form method="post" action="/me/sessions/revoke-all" onsubmit="return confirm(\'Wirklich überall abmelden – auch hier?\')">'
                f'<button class="pulse-btn bad" type="submit">Überall abmelden</button></form></div></section>')
        return render_pro_page(ws, "Meine Sitzungen", ctx, "me", body)

    @app.post("/me/sessions/revoke")
    async def my_session_revoke(request: Request, user_session: str = Cookie(None)):
        import pulse_sessions
        ctx = ws.auth(request, user_session)
        sid = str((await request.form()).get("sid") or "")
        if not pulse_sessions.revoke(ctx.user["id"], sid):
            return ws.back("/me/sessions", "Diese Sitzung gibt es nicht (mehr).", False)
        return ws.back("/me/sessions", "Gerät abgemeldet.", True)

    @app.post("/me/sessions/revoke-others")
    async def my_session_revoke_others(request: Request, user_session: str = Cookie(None)):
        import pulse_sessions
        ctx = ws.auth(request, user_session)
        current = (ws.verify_session_token(user_session, ws.TOKEN_DASHBOARD) or {}).get("sid")
        if not current:
            return ws.back("/me/sessions", "Dein Login ist älter als die Sitzungsliste – bitte „Überall abmelden“ nutzen.", False)
        count = pulse_sessions.revoke_all(ctx.user["id"], reason="andere Geräte abgemeldet", keep_sid=current)
        return ws.back("/me/sessions", f"{count} andere Sitzung(en) abgemeldet.", True)

    @app.post("/me/sessions/revoke-all")
    async def my_session_revoke_all(request: Request, user_session: str = Cookie(None)):
        import pulse_sessions
        ctx = ws.auth(request, user_session)
        pulse_sessions.revoke_all(ctx.user["id"])
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Überall abgemeldet", "alle Dashboard-Sitzungen beendet")
        response = RedirectResponse(url="/", status_code=303)
        response.delete_cookie(key="user_session")
        return response

    @app.post("/me/ingame")
    async def my_ingame_action(request: Request, user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        form = await request.form()
        panel = str(form.get("panel") or "")
        target = f"/me?ingame={panel}#me-ingame" if panel in home_ingame.PANELS else home_ingame.RETURN_TO
        try:
            ok, message = await home_ingame.apply(ctx, form)
        except OperationDenied as error:
            raise ws.HTTPException(status_code=403, detail=str(error)) from error
        except OperationError as error:
            ok, message = False, str(error)
        return ws.back(target, message, ok)


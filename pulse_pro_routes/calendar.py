"""Calendar routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
    credited_shift_seconds,
    initials,
)
from pulse_registration_identity import preserve_endpoint_names


def register(card, cctx, e, pill, team, work_stats, ws):
    async def stats_v5(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm='can_view_analytics'); s=work_stats(c); members=team(c.guild,c.config.get('team_role_ids',[])); shifts=ws.load_shift_state(); active=shifts.get('active_shifts',{}); week=[]
        if "history" in shifts:
            hist=shifts.get("history",[])
            for m in members: week.append((ws.calculate_weekly_seconds(str(m.id),hist,active),m.display_name))
            total_seconds=sum(credited_shift_seconds(h) for h in hist)
        else:
            member_ids=[str(m.id) for m in members]
            weekly=ws.shift_weekly_totals(member_ids)
            for m in members: week.append((ws.calculate_weekly_seconds_from_totals(str(m.id),weekly,active),m.display_name))
            total_seconds=ws.shift_total_credited_seconds()
        week.sort(reverse=True); maxs=max([x[0] for x in week],default=0) or 1  # nobody on duty yet this week → 0 %
        rows=''.join(f'<div class="pulse-row"><div class="flex items-center gap-3"><div class="pulse-avatar">{e(initials(n))}</div><div><div class="pulse-row-title">{e(n)}</div><div class="pulse-progress mt-2 w-[180px]"><span style="width:{round(v/maxs*100)}%"></span></div></div></div><div class="pulse-time font-bold">{ws.fmt_duration(v)}</div></div>' for v,n in week[:20])
        closed=sum(1 for t in s['tickets'] if t['status']=='closed'); rated=[t['rating'] for t in s['tickets'] if t.get('rating')]; avg=sum(rated)/len(rated) if rated else 0
        body=f'''<div class="pulse-topbar"><div><div class="pulse-section-title">◒ Team-Analytics</div><div class="pulse-section-sub">Zahlen für Planung, Support und Aktivität.</div></div><a href="/export/team.csv" class="pulse-btn ghost">⇩ CSV Export</a></div><div class="pulse-stat-grid"><div class="pulse-stat"><div class="icon">⏱</div><div class="label">Dienststunden</div><div class="value">{total_seconds/3600:.1f}h</div></div><div class="pulse-stat"><div class="icon">▣</div><div class="label">Tickets gesamt</div><div class="value">{len(s['tickets'])}</div></div><div class="pulse-stat"><div class="icon">★</div><div class="label">Ø Ticketbewertung</div><div class="value">{avg:.1f}</div></div><div class="pulse-stat"><div class="icon">!</div><div class="label">Warnungen</div><div class="value">{sum(len(v.get('warns_list',[])) for v in ws.load_json(ws.DATA_FILE,{}).values() if isinstance(v,dict))}</div></div></div><div class="pulse-two">{card('Dienstzeit diese Woche',rows or '<div class="pulse-empty">Keine Daten.</div>','⏱')}{card('Support',f'<div class="grid grid-cols-2 gap-3"><div class="pulse-stat"><div class="label">Geschlossen</div><div class="value">{closed}</div></div><div class="pulse-stat"><div class="label">Offen</div><div class="value">{len(s["tickets"])-closed}</div></div></div>','▣')}</div>'''
        return pro.render_pro_page(ws,'Analytics',c,'stats',body)

    async def calendar_v5(request: Request, user_session: str=pro.Cookie(None), month: str=""):
        c = cctx(request, user_session)
        local_tz = ws.now_de().tzinfo
        month_value = str(month or ws.now_de().strftime("%Y-%m"))[:7]
        try:
            month_date = pro.datetime.strptime(month_value, "%Y-%m").date()
        except (TypeError, ValueError):
            month_date = ws.now_de().date()
            month_value = month_date.strftime("%Y-%m")

        first_day = month_date.replace(day=1)
        grid_start = first_day - pro.timedelta(days=first_day.weekday())
        grid_end = grid_start + pro.timedelta(days=42)
        range_start = pro.datetime.combine(grid_start, pro.datetime.min.time(), tzinfo=local_tz).astimezone(pro.timezone.utc).isoformat(timespec="seconds")
        range_end = pro.datetime.combine(grid_end, pro.datetime.min.time(), tzinfo=local_tz).astimezone(pro.timezone.utc).isoformat(timespec="seconds")

        def parse_calendar_datetime(value):
            if not value:
                return None
            raw = str(value).strip()
            try:
                parsed = pro.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                parsed = None
                for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y", "%Y-%m-%d"):
                    try:
                        parsed = pro.datetime.strptime(raw, fmt)
                        break
                    except ValueError:
                        continue
                if parsed is None:
                    return None
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=local_tz)
            return parsed.astimezone(local_tz)

        import pulse_interviews as interviews
        # #99: interview rows are described by pulse_interviews – applicant identity, application number and the
        # participant list only reach viewers with recruiting permission; everyone else gets generic facts.
        privileged = bool(c.perms.get("can_manage_applications") or c.perms.get("can_promote") or c.perms.get("is_admin"))
        try:
            interview_index = interviews.link_index(ws.load_json(ws.APPS_FILE, {}))
        except Exception:
            interview_index = {}
        calendar_events = []
        for event in pro.db.list_calendar_events(range_start, range_end, 2000):
            start_dt = parse_calendar_datetime(event.get("starts_at"))
            end_dt = parse_calendar_datetime(event.get("ends_at")) or start_dt
            if start_dt is None:
                continue
            interview = None
            if interviews.looks_like_interview(event) or str(event.get("id")) in interview_index:
                try:
                    interview = interviews.describe(event, interview_index, privileged=privileged)
                except Exception:  # fail closed: a broken record must never fall back to the stored (identifying) title
                    interview = {"title": interviews.EVENT_TITLE, "description": "", "status": "scheduled",
                                 "status_label": interviews.STATUS_LABELS["scheduled"], "minutes": interviews.DEFAULT_MINUTES,
                                 "participants": [], "headcount": 0, "app_url": "", "linked": False}
            calendar_events.append({
                "title": interview["title"] if interview else (event.get("title") or "Event"),
                "category": "interview" if interview else (event.get("category") or "event"),
                "location": event.get("location") or "",
                "description": "" if interview else (event.get("description") or ""),
                "start": start_dt,
                "end": end_dt,
                "source": "interview" if interview else "event",
                "interview": interview,
            })

        # Keep the currently configured meeting visible as a calendar item too.
        configured_meeting = ws.load_meetings()
        meeting_start = parse_calendar_datetime(configured_meeting.get("date_time"))
        if meeting_start and configured_meeting.get("date_time") != "Noch nicht angesetzt" and configured_meeting.get("title"):
            calendar_events.append({
                "title": configured_meeting["title"], "category": "meeting", "location": "",
                "description": "", "start": meeting_start, "end": meeting_start, "source": "meeting",
            })

        # Leave entries remain visible as all-day spans without altering the LOA data.
        try:
            for leave in ws.get_loas().values():
                start_leave = parse_calendar_datetime(leave.get("von"))
                end_leave = parse_calendar_datetime(leave.get("bis")) or start_leave
                if start_leave and end_leave and end_leave.date() >= grid_start and start_leave.date() < grid_end:
                    calendar_events.append({
                        "title": (leave.get("name") or "Team-Abmeldung"),
                        "category": "leave", "location": "", "description": "Hinterlegte Abmeldung",
                        "start": start_leave.replace(hour=0, minute=0, second=0, microsecond=0),
                        "end": end_leave.replace(hour=23, minute=59, second=0, microsecond=0),
                        "source": "leave",
                    })
        except Exception:
            pass

        by_day = {}
        for offset in range(42):
            day = grid_start + pro.timedelta(days=offset)
            day_events = []
            for event in calendar_events:
                if event["start"].date() <= day <= event["end"].date():
                    day_events.append(event)
            day_events.sort(key=lambda item: (item["start"], item["title"].casefold()))
            by_day[day.isoformat()] = day_events

        month_names = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        month_label = f"{month_names[month_date.month - 1]} {month_date.year}"
        previous_month = (first_day - pro.timedelta(days=1)).strftime("%Y-%m")
        next_month = (first_day + pro.timedelta(days=32)).replace(day=1).strftime("%Y-%m")
        today = ws.now_de().date()
        weekdays = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
        weekday_html = "".join(f'<div class="cal-weekday">{name}</div>' for name in weekdays)
        day_cells = []
        event_icons = {"event": "📌", "meeting": "◫", "training": "🎓", "announcement": "📢", "leave": "☾", "interview": "🎙️"}
        for offset in range(42):
            day = grid_start + pro.timedelta(days=offset)
            day_key = day.isoformat()
            outside = day.month != month_date.month
            today_class = " cal-today" if day == today else ""
            outside_class = " cal-outside" if outside else ""
            chips = []
            for event in by_day[day_key][:3]:
                icon = event_icons.get(event["category"], "📌")
                title = e(event["title"])
                if event["source"] == "leave":
                    time_label = "Abwesenheit"
                elif event["start"].date() == event["end"].date():
                    time_label = event["start"].strftime("%H:%M")
                else:
                    time_label = event["start"].strftime("%H:%M") if event["start"].date() == day else "Ganztägig"
                location = f' · {e(event["location"])}' if event["location"] and day == event["start"].date() else ""
                tag, attrs, close = "div", "", "</div>"
                interview = event.get("interview")
                if interview:
                    time_label = f'{event["start"].strftime("%H:%M")}–{event["end"].strftime("%H:%M")}' if event["end"] != event["start"] else event["start"].strftime("%H:%M")
                    title = f'{title} · {e(interview["status_label"])}'
                    attrs = f' data-interview-status="{e(interview["status"])}"'
                    if interview["app_url"]:
                        tag, close, attrs = "a", "</a>", attrs + f' href="{e(interview["app_url"])}"'
                chips.append(
                    f'<{tag} class="cal-event cal-{e(event["category"])}"{attrs} title="{title}: {e(event["description"])}{location}">'
                    f'<span>{icon}</span><span class="cal-event-text">{title}</span>'
                    f'<span class="cal-event-time">{e(time_label)}</span>{close}'
                )
            more = f'<div class="cal-more">+{len(by_day[day_key]) - 3} weitere</div>' if len(by_day[day_key]) > 3 else ""
            today_label = '<span class="cal-today-label">Heute</span>' if day == today else ""
            day_cells.append(
                f'<div class="cal-day{today_class}{outside_class}"><div class="cal-day-top"><span class="cal-day-number">{day.day}</span>'
                f'{today_label}</div>{"".join(chips)}{more}</div>'
            )

        # #99: agenda of the interviews of the shown month (own event type, status, duration, participants, link)
        month_interviews = sorted((ev for ev in calendar_events if ev.get("interview") and ev["start"].year == month_date.year
                                   and ev["start"].month == month_date.month), key=lambda ev: ev["start"])
        agenda_rows = []
        for ev in month_interviews:
            info = ev["interview"]
            who = ""
            if info["participants"]:
                who = ", ".join(f'{e(p["name"])} ({e(", ".join(p["roles"]))})' for p in info["participants"])
            elif info["headcount"]:
                who = f'{info["headcount"]} Teilnehmer'
            heading = f'<a href="{e(info["app_url"])}" class="font-semibold underline">{e(info["title"])}</a>' if info["app_url"] else f'<span class="font-semibold">{e(info["title"])}</span>'
            agenda_rows.append(
                f'<li class="pulse-row" data-interview-status="{e(info["status"])}"><div class="pulse-row-main">'
                f'<div class="pulse-row-title">🎙️ {heading} {pill(info["status_label"])}</div>'
                f'<div class="pulse-row-meta">{e(ev["start"].strftime("%d.%m.%Y %H:%M"))}–{e(ev["end"].strftime("%H:%M"))} · {info["minutes"]} Min.'
                f'{(" · " + who) if who else ""}</div></div></li>')
        interview_agenda = (
            '<section class="pulse-card p-5 mt-4" aria-labelledby="cal-interviews"><div class="pulse-section-title mb-2" id="cal-interviews">🎙️ Bewerbungsgespräche in diesem Monat</div>'
            + (f'<ul class="space-y-2">{"".join(agenda_rows)}</ul>' if agenda_rows else
               '<div class="pulse-empty" data-empty="interviews">Für diesen Monat sind keine Bewerbungsgespräche geplant.</div>')
            + '</section>')

        flash = str(request.query_params.get("msg") or "").strip()
        flash_html = f'<div class="pulse-alert mb-4">{e(flash)}</div>' if flash else ""
        create_form = f'''<form action="/calendar/create" method="post" class="space-y-3">
          <input type="hidden" name="month" value="{e(month_value)}">
          <label class="block text-xs font-semibold">Event-Titel<input name="title" required maxlength="120" class="pulse-input mt-1" placeholder="z. B. Teammeeting oder Schulung"></label>
          <label class="block text-xs font-semibold">Beginn<input name="starts_at" type="datetime-local" required class="pulse-input mt-1"></label>
          <label class="block text-xs font-semibold">Ende (optional)<input name="ends_at" type="datetime-local" class="pulse-input mt-1"></label>
          <label class="block text-xs font-semibold">Art<select name="category" class="pulse-input mt-1"><option value="event">Allgemeines Event</option><option value="meeting">Meeting</option><option value="training">Schulung</option><option value="announcement">Ankündigung</option></select></label>
          <label class="block text-xs font-semibold">Ort / Discord-Kanal (optional)<input name="location" maxlength="150" class="pulse-input mt-1" placeholder="z. B. Discord: Besprechungsraum"></label>
          <label class="block text-xs font-semibold">Beschreibung (optional)<textarea name="description" maxlength="2000" class="pulse-input pulse-textarea mt-1" placeholder="Details zum Termin ..."></textarea></label>
          <button class="pulse-btn primary w-full">＋ Event eintragen</button>
        </form>'''
        calendar_css = '''<style>
        .calendar-shell{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:16px}
        .calendar-main{min-width:0}.cal-weekdays,.cal-grid{display:grid;grid-template-columns:repeat(7,minmax(0,1fr))}
        .cal-weekday{padding:10px 6px;text-align:center;font-size:10px;font-weight:800;color:var(--muted);text-transform:uppercase}
        .cal-day{min-height:118px;min-width:0;padding:7px;border:1px solid var(--border);background:var(--surface);margin:-.5px;overflow:hidden}
        .cal-day-top{display:flex;align-items:center;justify-content:space-between;gap:3px;margin-bottom:6px}
        .cal-day-number{font-size:11px;font-weight:800}.cal-today{position:relative;background:color-mix(in srgb,var(--p) 7%,var(--surface));border-color:var(--p)}
        .cal-today-label{font-size:8px;color:var(--p);font-weight:800}.cal-outside{opacity:.48;background:var(--surface2)}
        .cal-event{display:flex;align-items:center;gap:3px;margin:3px 0;padding:4px 5px;border-radius:5px;font-size:9px;background:rgba(255,118,92,.10);color:var(--text);min-width:0}
        .cal-event-text{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;min-width:0}.cal-event-time{font-size:8px;color:var(--muted)}
        .cal-interview{background:rgba(124,92,255,.16);border-left:3px solid #7c5cff}a.cal-event{text-decoration:none}.cal-meeting{background:rgba(18,183,106,.13)}.cal-training{background:rgba(14,165,233,.13)}.cal-announcement{background:rgba(247,144,9,.14)}.cal-leave{background:rgba(148,163,184,.18)}
        .cal-more{font-size:8px;color:var(--muted);padding:2px 4px}.cal-nav{display:flex;align-items:center;gap:7px}.cal-nav a{border:1px solid var(--border);background:var(--surface2);border-radius:9px;padding:7px 10px;font-size:12px;font-weight:800}
        @media(max-width:1050px){.calendar-shell{grid-template-columns:1fr}.calendar-shell>*{min-width:0}.calendar-form{order:-1}}
        @media(max-width:720px){.calendar-scroll{overflow-x:auto;padding-bottom:8px}.calendar-scroll>.cal-weekdays,.calendar-scroll>.cal-grid{min-width:650px}.cal-day{min-height:94px;padding:5px}.cal-event{font-size:8px}}
        </style>'''
        body = (
            calendar_css + flash_html
            + f'<div class="pulse-topbar"><div><div class="pulse-section-title">▦ Team-Kalender</div>'
              f'<div class="pulse-section-sub">Monatsübersicht für Events, Meetings und Abmeldungen.</div></div>'
              f'<div class="cal-nav"><a href="/calendar?month={previous_month}" aria-label="Vorheriger Monat">‹</a>'
              f'<strong>{e(month_label)}</strong><a href="/calendar?month={next_month}" aria-label="Nächster Monat">›</a>'
              f'<a href="/calendar" title="Zum aktuellen Monat">Heute</a></div></div>'
            + '<div class="calendar-shell"><section class="calendar-main">'
            + '<div class="pulse-card p-3 calendar-scroll"><div class="cal-weekdays">' + weekday_html + '</div>'
            + '<div class="cal-grid">' + "".join(day_cells) + '</div></div>' + interview_agenda + '</section>'
            + f'<aside class="pulse-card p-5 calendar-form"><div class="pulse-section-title mb-1">＋ Neues Event</div>'
              f'<div class="pulse-section-sub mb-4">Termine werden im Pulse-Datenbestand gespeichert.</div>{create_form}</aside></div>'
        )
        return pro.render_pro_page(ws,'Kalender',c,'calendar',body)

    async def create_calendar_event_v5(
        request: Request,
        title: str = pro.Form(...),
        starts_at: str = pro.Form(...),
        ends_at: str = pro.Form(""),
        category: str = pro.Form("event"),
        location: str = pro.Form(""),
        description: str = pro.Form(""),
        month: str = pro.Form(""),
        user_session: str = pro.Cookie(None),
    ):
        c = cctx(request, user_session)
        title = str(title or "").strip()
        location = str(location or "").strip()
        description = str(description or "").strip()
        category = str(category or "event").strip().lower()
        safe_month = month if len(month) == 7 and month[4:5] == "-" and month[:4].isdigit() and month[5:7].isdigit() else ws.now_de().strftime("%Y-%m")
        if not title or len(title) > 120:
            return ws.back(f"/calendar?month={safe_month}", "Bitte einen Titel mit maximal 120 Zeichen angeben.", False)
        if category not in {"event", "meeting", "training", "announcement"}:
            return ws.back(f"/calendar?month={safe_month}", "Diese Event-Art wird nicht unterstützt.", False)
        if len(location) > 150 or len(description) > 2000:
            return ws.back(f"/calendar?month={safe_month}", "Ort oder Beschreibung ist zu lang.", False)

        def localize(raw):
            parsed = pro.datetime.fromisoformat(str(raw).strip())
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=ws.now_de().tzinfo)
            return parsed.astimezone(pro.timezone.utc)

        try:
            start_dt = localize(starts_at)
            end_dt = localize(ends_at) if str(ends_at or "").strip() else None
        except (TypeError, ValueError, OverflowError):
            return ws.back(f"/calendar?month={safe_month}", "Bitte gültige Start- und Endzeitpunkte auswählen.", False)
        if end_dt and end_dt <= start_dt:
            return ws.back(f"/calendar?month={safe_month}", "Das Ende muss nach dem Beginn liegen.", False)
        if end_dt and end_dt - start_dt > pro.timedelta(days=366):
            return ws.back(f"/calendar?month={safe_month}", "Events dürfen höchstens 366 Tage dauern.", False)

        try:
            pro.db.create_calendar_event(
                title, start_dt.isoformat(timespec="seconds"),
                end_dt.isoformat(timespec="seconds") if end_dt else None,
                category, location, description, c.user.get("id"),
                c.user.get("global_name") or c.user.get("username") or "Team",
            )
        except Exception:
            return ws.back(f"/calendar?month={safe_month}", "Event konnte nicht gespeichert werden. Bitte erneut versuchen.", False)
        ws.log_audit(
            c.user.get("global_name") or c.user.get("username") or "Team",
            c.user.get("id"), "Kalender-Event erstellt",
            f"{title} · Beginn {start_dt.isoformat(timespec='minutes')}",
        )
        return ws.back(f"/calendar?month={safe_month}", "Event wurde erfolgreich eingetragen.", True)

    async def search_v5(request: Request, q: str="", user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); q=(q or '').strip().lower(); results=[]
        if q:
            for m in team(c.guild,c.config.get('team_role_ids',[])):
                if q in f'{m.display_name} {m.name} {m.id}'.lower(): results.append(('◌',m.display_name,'Teammitglied',f'/member/{m.id}'))
            for t in ws.pulse_ticket_access.filter_tickets(c,pro.db.list_tickets(limit=1000)) if (c.perms.get('can_manage_tickets') or c.perms.get('can_promote') or c.perms.get('is_admin')) else []:
                if q in f'{t["id"]} {t["user_name"]} {t["category"]}'.lower(): results.append(('▣',t['id'],'Ticket', '/tickets'))
            for x in pro.db.announcements(300):
                if q in f'{x["title"]} {x["content"]}'.lower(): results.append(('✦',x['title'],'Ankündigung','/announcements'))
            for x in pro.db.wiki_pages():
                if q in f'{x["title"]} {x["category"]} {x["content"]}'.lower(): results.append(('▤',x['title'],'Wiki',f'/wiki/{x["id"]}'))
        rows=''.join(f'<a href="{e(r[3])}" class="pulse-row"><div class="pulse-avatar">{r[0]}</div><div class="pulse-row-main"><div class="pulse-row-title">{e(r[1])}</div><div class="pulse-row-meta">{e(r[2])}</div></div></a>' for r in results[:100])
        body=f'''<div class="pulse-topbar"><div><div class="pulse-section-title">⌕ Globale Suche</div><div class="pulse-section-sub">Mitglieder, Tickets, Wiki und Ankündigungen.</div></div></div><form class="pulse-search mb-4" style="max-width:none"><span>⌕</span><input autofocus name="q" value="{e(q)}" placeholder="Name, Discord-ID, Ticket-ID, Stichwort…"><button class="pulse-btn primary">Suchen</button></form><div class="space-y-2">{rows or ('<div class="pulse-empty">Keine Treffer.</div>' if q else '<div class="pulse-empty">Suche nach einem Begriff.</div>')}</div>'''
        return pro.render_pro_page(ws,'Suche',c,'search',body)

    # ---------------- Professional member profile ----------------
    def can_see_member_warnings(c,target_id):
        return ws.can_see_warnings(c.perms,c.user.get('id'),target_id)

    def can_see_member_notes(c):
        return ws.can_see_notes(c.perms)

    preserve_endpoint_names((stats_v5, calendar_v5, create_calendar_event_v5, search_v5, can_see_member_warnings, can_see_member_notes,), "pulse_pro")
    return (calendar_v5, can_see_member_notes, can_see_member_warnings, create_calendar_event_v5, search_v5, stats_v5,)

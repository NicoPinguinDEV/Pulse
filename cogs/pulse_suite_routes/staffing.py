"""Staffing routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/suite/forecast",response_class=suite.HTMLResponse)
    async def staffing_forecast_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        capacity=suite.staffing_forecast.normalize_capacity(
            suite.setting("staffing_forecast_tickets_per_person_hour",suite.staffing_forecast.DEFAULT_CAPACITY)
        )
        current=suite.datetime.now(suite.ZoneInfo("Europe/Berlin"))
        history_start=(current.astimezone(suite.timezone.utc)-suite.timedelta(days=suite.staffing_forecast.MAX_HISTORY_DAYS+2)).isoformat(timespec="seconds")
        with suite.db.connect() as connection:
            ticket_rows=[dict(row) for row in connection.execute(
                "SELECT opened_at FROM tickets WHERE guild_id=? AND opened_at>=? ORDER BY opened_at DESC LIMIT ?",
                (str(ctx.guild.id),history_start,suite.staffing_forecast.MAX_TICKETS),
            ).fetchall()]
        schedule_start=(current.date()-suite.timedelta(days=1)).isoformat()
        schedule_end=(current.date()+suite.timedelta(days=suite.staffing_forecast.MAX_DAYS_AHEAD)).isoformat()
        with suite.cx() as connection:
            shifts=[dict(row) for row in connection.execute(
                "SELECT date,start_time,end_time,assignee_id,assignee_name FROM suite_schedule "
                "WHERE guild_id=? AND date BETWEEN ? AND ? ORDER BY date,start_time LIMIT ?",
                (str(ctx.guild.id),schedule_start,schedule_end,suite.staffing_forecast.MAX_SHIFTS),
            ).fetchall()]
        forecast=suite.staffing_forecast.build_forecast(
            ticket_rows,shifts,now=current,history_days=56,days_ahead=7,
            tickets_per_person_hour=capacity,
        )
        weekday_names=("Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag")
        load=suite.staffing_forecast.build_load_forecast(ticket_rows,now=current,history_days=56,days_ahead=7)
        load_rows="".join(
            f'<tr><td>{suite.esc(weekday_names[d["weekday"]])} · {suite.esc(d["date"])}</td>'
            + (f'<td>{d["expected"]:.1f}</td><td>'
               + (f'{d["low"]:.1f}–{d["high"]:.1f}' if d["low"] is not None else "–")
               + '</td>' if d["expected"] is not None else '<td>–</td><td>–</td>')
            + f'<td>{d["samples"]}</td><td>{suite.esc(d["confidence"])}</td></tr>'
            for d in load["days"]
        )
        trend="" if load["trend_percent"] is None else f' · Trend letzte 4 vs. vorherige 4 Wochen: {load["trend_percent"]:+d} %'
        load_card=(
            '<div class="card" style="margin-top:13px"><h3>🎫 Ticketlast pro Tag</h3>'
            '<div class="scroll"><table class="table"><thead><tr><th>Tag</th><th>Erwartet</th><th>80 %-Bereich</th>'
            f'<th>Vergleichstage</th><th>Verlässlichkeit</th></tr></thead><tbody>{load_rows}</tbody></table></div>'
            f'<p class="tiny" style="margin-top:10px">Basis: {load["history_tickets"]} Tickets aus {load["history_days"]} Tagen{suite.esc(trend)}. '
            f'Bereich: {suite.esc(load["interval"])}. Ohne ausreichende Daten wird keine Zahl erfunden.</p></div>'
        )
        table_rows=[]
        for item in forecast["rows"]:
            weekday=weekday_names[suite.datetime.fromisoformat(item["date"]).weekday()]
            next_hour=(item["hour"]+1)%24
            gap=(f'<span class="badge bad">−{item["gap"]} Bedarf</span>'
                 if item["gap"] else '<span class="badge ok">abgedeckt</span>')
            table_rows.append(
                f'<tr><td>{suite.esc(weekday)} · {suite.esc(item["date"])} {item["hour"]:02d}:00–{next_hour:02d}:00</td>'
                f'<td>{item["expected_tickets"]:.2f}</td><td>{item["required_staff"]}</td>'
                f'<td>{item["planned_staff"]}</td><td>{gap}</td></tr>'
            )
        table=(
            '<div class="scroll"><table class="table"><thead><tr><th>Zeitfenster</th>'
            '<th>Erwartete Tickets / h</th><th>Rechnerischer Bedarf</th>'
            '<th>Geplante Mitarbeitende</th><th>Abdeckung</th></tr></thead><tbody>'
            + "".join(table_rows) + "</tbody></table></div>"
            if table_rows else
            '<div class="notice">Keine verwertbaren historischen Ticket-Eingänge oder geplanten Schichten im Zeitraum. '
            'Die Prognose bleibt leer, statt Bedarf zu erfinden.</div>'
        )
        gap_count=forecast["gap_slots_count"]
        truncation_note=(
            '<p class="tiny">Anzeige auf 56 Zeitfenster begrenzt; die größten Bedarfslücken werden zuerst gezeigt.</p>'
            if forecast["truncated"] else ""
        )
        settings_form=(
            '<div class="card"><h3>⚙️ Planungsannahme</h3>'
            '<p class="tiny">Wie viele neu eingehende Tickets kann eine Person durchschnittlich in einer Stunde bearbeiten?</p>'
            '<form method="post" action="/suite/forecast/settings" class="form">'
            f'<div class="field"><label>Tickets je Person / Stunde</label><input class="input" type="number" '
            f'name="tickets_per_person_hour" min="0.5" max="10" step="0.5" value="{capacity:.1f}" required></div>'
            '<div class="span2"><button class="btn primary" type="submit">Annahme speichern</button></div></form></div>'
        )
        body=(
            '<div class="hero"><div class="kicker">Personalplanung · 7 Tage</div>'
            '<h2 style="font-size:24px;font-weight:950;margin:0 0 7px">📈 Personalbedarfsprognose</h2>'
            '<p class="muted">Historische Ticket-Eingänge nach Wochentag und Stunde im Vergleich mit dem eingetragenen Dienstplan.</p></div>'
            f'<div class="grid g4"><div class="card"><div class="tiny">Historische Tickets</div><div class="metric">{forecast["history_tickets"]}</div>'
            f'<div class="tiny">letzte {forecast["history_days"]} abgeschlossene Tage</div></div>'
            f'<div class="card"><div class="tiny">Berücksichtigte Schichten</div><div class="metric">{forecast["planned_shifts_count"]}</div></div>'
            f'<div class="card"><div class="tiny">Prognose-Zeitraum</div><div class="metric">{forecast["days_ahead"]} Tage</div></div>'
            f'<div class="card"><div class="tiny">Zeitslots mit Bedarfslücke</div><div class="metric">{gap_count}</div></div></div>'
            f'{load_card}'
            f'<div class="card" style="margin-top:13px"><h3>🔎 Erwarteter Bedarf und Abdeckung</h3>{table}{truncation_note}'
            '<p class="tiny" style="margin-top:10px">Die Prognose mittelt Ticket-Eingänge der letzten acht abgeschlossenen Wochen je Wochentag und Stunde. '
            'Der rechnerische Bedarf basiert auf der einstellbaren Kapazität und ist ein Planungsrichtwert, keine automatische Personalentscheidung. '
            'Nur vorhandene Schichtplaneinträge zählen als Abdeckung. Maximal 2.000 Tickets und 1.000 Schichten werden ausgewertet; bis zu 56 Zeitfenster werden nach größter Bedarfslücke priorisiert angezeigt.</p></div>'
            + settings_form
        )
        return suite.page(ctx,"forecast","Personalbedarfsprognose","Ticketvolumen · Dienstplanabdeckung · Planungsrichtwert",body)

    @app.post("/suite/forecast/settings")
    async def staffing_forecast_settings(
        request:Request,tickets_per_person_hour:str=suite.Form(...),user_session:str=suite.Cookie(None),
    ):
        ctx=suite.auth(request,user_session,manager=True)
        try:
            capacity=float(tickets_per_person_hour)
        except (TypeError,ValueError):
            raise suite.HTTPException(400,"Bitte eine gültige Ticketkapazität angeben.")
        if not (suite.staffing_forecast.MIN_CAPACITY<=capacity<=suite.staffing_forecast.MAX_CAPACITY):
            raise suite.HTTPException(400,"Die Kapazität muss zwischen 0,5 und 10 Tickets pro Person/Stunde liegen.")
        capacity=round(capacity*2)/2
        suite.set_setting("staffing_forecast_tickets_per_person_hour",capacity)
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),"staffing-forecast",
              "Personalbedarfsprognose","staffing_forecast_capacity_changed",f"{capacity:.1f} Tickets je Person/Stunde")
        return suite.RedirectResponse("/suite/forecast",303)

    @app.post("/suite/schedule/swaps/create")
    async def schedule_swap_create(
        request:Request,request_shift_id:str=suite.Form(...),target_shift_id:str=suite.Form(...),
        user_session:str=suite.Cookie(None),
    ):
        ctx=suite.auth(request,user_session)
        try:
            request_id=suite.create_schedule_swap_request(
                ctx.guild.id,request_shift_id,target_shift_id,ctx.user["id"],
                ctx.user.get("global_name") or "Teammitglied",
            )
        except PermissionError as exc:
            raise suite.HTTPException(403,str(exc))
        except ValueError as exc:
            raise suite.HTTPException(400,str(exc))
        request_row=next((x for x in suite.schedule_swap_requests(ctx.guild.id,ctx.user["id"],limit=50)
                          if x["id"]==request_id),None)
        if request_row:
            suite.db.notify(
                request_row["target_id"],"🔄 Schichttausch-Anfrage",
                f'{request_row["requester_name"]} möchte {request_row.get("request_date")} · '
                f'{request_row.get("request_shift_name")} gegen deine Schicht tauschen.',
                "info","/suite/my-schedule",f"schedule-swap:{request_id}",86400,
            )
            suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),request_row["target_id"],
                  request_row["target_name"],"schedule_swap_requested",request_id)
        return suite.RedirectResponse("/suite/my-schedule",303)

    @app.post("/suite/schedule/swaps/{request_id}/respond")
    async def schedule_swap_respond(
        request:Request,request_id:str,decision:str=suite.Form(...),user_session:str=suite.Cookie(None),
    ):
        ctx=suite.auth(request,user_session)
        if decision not in {"accept","reject"}:
            raise suite.HTTPException(400,"Ungültige Antwort.")
        try:
            status=suite.respond_schedule_swap_request(
                request_id,ctx.guild.id,ctx.user["id"],decision=="accept",
            )
        except PermissionError as exc:
            raise suite.HTTPException(403,str(exc))
        except ValueError as exc:
            raise suite.HTTPException(409,str(exc))
        request_row=next((x for x in suite.schedule_swap_requests(ctx.guild.id,ctx.user["id"],limit=50)
                          if x["id"]==request_id),None)
        if request_row:
            message=("Die Gegenseite hat dem Schichttausch zugestimmt. Die Leitung muss noch freigeben."
                     if status=="pending_manager" else "Die Gegenseite hat den Schichttausch abgelehnt.")
            suite.db.notify(
                request_row["requester_id"],"🔄 Schichttausch beantwortet",message,
                "success" if status=="pending_manager" else "warning","/suite/my-schedule",
                f"schedule-swap-response:{request_id}",86400,
            )
            suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),request_row["requester_id"],
                  request_row["requester_name"],"schedule_swap_peer_response",status)
        return suite.RedirectResponse("/suite/my-schedule",303)

    @app.post("/suite/schedule/swaps/{request_id}/cancel")
    async def schedule_swap_cancel(request:Request,request_id:str,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session)
        if not suite.cancel_schedule_swap_request(request_id,ctx.guild.id,ctx.user["id"]):
            raise suite.HTTPException(409,"Der Antrag kann nicht mehr zurückgezogen werden.")
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),request_id,"Schichttausch","schedule_swap_cancelled","Vom Antragsteller zurückgezogen.")
        return suite.RedirectResponse("/suite/my-schedule",303)

    @app.post("/suite/schedule/swaps/{request_id}/decision")
    async def schedule_swap_decision(
        request:Request,request_id:str,decision:str=suite.Form(...),note:str=suite.Form(""),
        user_session:str=suite.Cookie(None),
    ):
        ctx=suite.auth(request,user_session,manager=True)
        if decision not in {"approve","reject"}:
            raise suite.HTTPException(400,"Ungültige Entscheidung.")
        try:
            result=suite.decide_schedule_swap_request(
                request_id,ctx.guild.id,ctx.user["id"],
                ctx.user.get("global_name") or "Leitung",decision=="approve",note[:500],
            )
        except ValueError as exc:
            raise suite.HTTPException(409,str(exc))
        request_row=next((x for x in suite.schedule_swap_requests(ctx.guild.id,limit=100)
                          if x["id"]==request_id),None)
        if request_row:
            approved=result["status"]=="approved"
            message=("Der Schichttausch wurde genehmigt; der Dienstplan ist aktualisiert."
                     if approved else f'Der Schichttausch wurde abgelehnt. {note[:300]}')
            for user_id in {request_row["requester_id"],request_row["target_id"]}:
                suite.db.notify(
                    user_id,"🔄 Schichttausch entschieden",message,
                    "success" if approved else "warning","/suite/my-schedule",
                    f"schedule-swap-decision:{request_id}:{result['status']}",86400,
                )
            suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),
                  request_row["requester_id"],request_row["requester_name"],
                  "schedule_swap_decided",result["status"]+" · "+note[:300])
        return suite.RedirectResponse("/suite/schedule",303)

    preserve_endpoint_names((staffing_forecast_page, staffing_forecast_settings, schedule_swap_create, schedule_swap_respond, schedule_swap_cancel, schedule_swap_decision,), "cogs.pulse_suite", "register_routes")

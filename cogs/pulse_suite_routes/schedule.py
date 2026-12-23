"""Schedule routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
    esc,
    total_time,
    weekly,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite/time",response_class=suite.HTMLResponse)
    async def time_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);web=webserver;sh=web.load_shifts();ms=suite.members(ctx.guild,web);hist=sh.get("history",[]);d=suite.now().date().isoformat();month=suite.now().strftime("%Y-%m")
        day=sum(web.credited_shift_seconds(x) for x in hist if x.get("date")==d)+sum(web.shift_elapsed(x) for x in sh.get("active_shifts",{}).values() if x.get("date")==d);monthsec=sum(web.credited_shift_seconds(x) for x in hist if str(x.get("date","")).startswith(month))
        forms='<form method=post action=/shift/action style="display:inline"><input type=hidden name=shift_action value=start><button class="btn primary">▶ Start</button></form> <form method=post action=/shift/action style="display:inline"><input type=hidden name=shift_action value=break><button class=btn>☕ Pause</button></form> <form method=post action=/shift/action style="display:inline"><input type=hidden name=shift_action value=resume><button class=btn>↻ Fortsetzen</button></form> <form method=post action=/shift/action style="display:inline"><input type=hidden name=shift_action value=end><button class="btn danger">■ Ende</button></form>'
        rows=''.join(f'<tr><td>{i}</td><td><a href=/suite/member/{m.id}><b>{esc(m.display_name)}</b></a></td><td>{suite.secfmt(weekly(m,web))}</td><td>{suite.secfmt(total_time(m,web))}</td><td>{suite.secfmt(max(0,weekly(m,web)-int(float(suite.setting("weekly_goal_hours",3))*3600)))}</td></tr>' for i,m in enumerate(sorted(ms,key=lambda x:weekly(x,web),reverse=True),1))
        return suite.page(ctx,"time","Dienstzeit 2.0","Start → Pause → Fortsetzen → Ende · Tag / Woche / Monat",f'<div class=card>{forms}</div><div class="grid g4" style="margin-top:13px"><div class=card><div class=tiny>Heute</div><div class=metric>{suite.secfmt(day)}</div></div><div class=card><div class=tiny>Aktive Schichten</div><div class=metric>{sum(x.get("status") in {"online","break"} for x in sh.get("active_shifts",{}).values())}</div></div><div class=card><div class=tiny>Wochenziel</div><div class=metric>{float(suite.setting("weekly_goal_hours",3)):.1f}h</div></div><div class=card><div class=tiny>Monat</div><div class=metric>{suite.secfmt(monthsec)}</div></div></div><div class=card style="margin-top:13px"><h3>🏆 Wochenrangliste · Überstunden</h3><div class=scroll><table class=table><tr><th>#</th><th>Teamler</th><th>Woche</th><th>Gesamt</th><th>Überstunden</th></tr>{rows}</table></div></div>')

    @app.get("/suite/my-schedule",response_class=suite.HTMLResponse)
    async def my_schedule(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session)
        today=suite.datetime.now(suite.ZoneInfo("Europe/Berlin")).date().isoformat()
        with suite.cx() as c:
            rows=[dict(x) for x in c.execute(
                "SELECT * FROM suite_schedule WHERE guild_id=? AND assignee_id=? ORDER BY date,start_time",
                (ctx.guild.id,str(ctx.user["id"])),
            ).fetchall()]
            other_rows=[dict(x) for x in c.execute(
                """SELECT * FROM suite_schedule WHERE guild_id=? AND assignee_id!=?
                   AND date>=? ORDER BY date,start_time LIMIT 200""",
                (ctx.guild.id,str(ctx.user["id"]),today),
            ).fetchall()]
        own_future=[x for x in rows if str(x.get("date") or "")>=today]
        own_options="".join(
            f'<option value="{suite.esc(x["id"])}">{suite.esc(x["date"])} · {suite.esc(x["shift_name"])} · {suite.esc(x["start_time"])}–{suite.esc(x["end_time"])}</option>'
            for x in own_future
        )
        target_options="".join(
            f'<option value="{suite.esc(x["id"])}">{suite.esc(x["date"])} · {suite.esc(x["shift_name"])} · {suite.esc(x["assignee_name"])} · {suite.esc(x["start_time"])}–{suite.esc(x["end_time"])}</option>'
            for x in other_rows
        )
        shift_cards="".join(
            f'<div class=card><div class=row><span><b>{suite.esc(x["date"])}</b> · {suite.esc(x["shift_name"])}'
            f'<div class=tiny>{suite.esc(x["start_time"])}–{suite.esc(x["end_time"])}</div></span></div></div>'
            for x in rows
        ) or "<div class=card>Keine Schichten eingetragen.</div>"
        request_form=(
            '<div class=card style="margin-top:13px"><h3>🔄 Schichttausch beantragen</h3>'
            '<p class=tiny>Wähle eine deiner zukünftigen Schichten und die Gegenschicht eines anderen Teammitglieds. '
            'Die Gegenseite muss zustimmen; anschließend entscheidet die Leitung.</p>'
            '<form method=post action=/suite/schedule/swaps/create class=form>'
            f'<div class=field><label>Deine Schicht</label><select class=select name=request_shift_id required>{own_options}</select></div>'
            f'<div class=field><label>Gegenschicht</label><select class=select name=target_shift_id required>{target_options}</select></div>'
            '<div class=span2><button class="btn primary" type=submit>Schichttausch anfragen</button></div></form></div>'
            if own_options and target_options else
            '<div class=card style="margin-top:13px"><h3>🔄 Schichttausch</h3><p class=tiny>Für einen Tausch werden zwei zukünftige, unterschiedlichen Teammitgliedern zugewiesene Schichten benötigt.</p></div>'
        )
        request_rows=suite.schedule_swap_requests(ctx.guild.id,ctx.user["id"],limit=50)
        rendered=[]
        for item in request_rows:
            mine=str(item["requester_id"])==str(ctx.user["id"])
            direction="Dein Antrag" if mine else f'Anfrage von {suite.esc(item["requester_name"])}'
            details=(
                f'{suite.esc(item.get("request_date") or "Schicht")} · {suite.esc(item.get("request_shift_name") or "—")} '
                f'({suite.esc(item.get("request_start") or "")}–{suite.esc(item.get("request_end") or "")})'
                f' ↔ {suite.esc(item.get("target_date") or "Schicht")} · {suite.esc(item.get("target_shift_name") or "—")} '
                f'({suite.esc(item.get("target_start") or "")}–{suite.esc(item.get("target_end") or "")})'
            )
            actions=""
            if item["status"]=="pending_peer" and not mine:
                actions=(
                    f'<form method=post action="/suite/schedule/swaps/{suite.esc(item["id"])}/respond" class="flex gap-2">'
                    '<button class="btn primary" name=decision value=accept>✓ Zustimmen</button>'
                    '<button class="btn danger" name=decision value=reject>Ablehnen</button></form>'
                )
            elif item["status"] in {"pending_peer","pending_manager"} and mine:
                actions=(
                    f'<form method=post action="/suite/schedule/swaps/{suite.esc(item["id"])}/cancel">'
                    '<button class="btn danger">Antrag zurückziehen</button></form>'
                )
            status_label={
                "pending_peer":"Wartet auf Gegenseite","pending_manager":"Wartet auf Leitung",
                "approved":"Genehmigt","rejected":"Abgelehnt","cancelled":"Zurückgezogen / erledigt",
            }.get(item["status"],"Unbekannt")
            rendered.append(
                f'<div class=row><div><b>{direction}</b><div class=tiny>{details}</div>'
                f'<div class="tiny" style="margin-top:4px">{status_label}</div></div>{actions}</div>'
            )
        swaps=(
            '<div class=card style="margin-top:13px"><h3>📨 Tauschanfragen</h3>'
            + "".join(rendered) + '</div>'
            if rendered else ""
        )
        body=shift_cards+request_form+swaps
        return suite.page(ctx,"myschedule","Mein Dienstplan","Deine persönlichen Schichten, Tauschanfragen und 30-Minuten-Erinnerungen",body)

    @app.get("/suite/schedule",response_class=suite.HTMLResponse)
    async def schedule_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);ms=suite.members(ctx.guild,webserver)
        with suite.cx() as c:rows=[dict(x) for x in c.execute("SELECT * FROM suite_schedule WHERE guild_id=? ORDER BY date,start_time",(ctx.guild.id,)).fetchall()]
        opts="".join(f'<option value="{m.id}">{esc(m.display_name)}</option>' for m in ms)
        pending_swaps=suite.schedule_swap_requests(ctx.guild.id,status="pending_manager",limit=50)
        swap_rows="".join(
            f'<div class=row><div><b>{esc(x["requester_name"])} ↔ {esc(x["target_name"])}</b>'
            f'<div class=tiny>{esc(x.get("request_date") or "")} · {esc(x.get("request_shift_name") or "")} '
            f'({esc(x.get("request_start") or "")}–{esc(x.get("request_end") or "")})'
            f' ↔ {esc(x.get("target_date") or "")} · {esc(x.get("target_shift_name") or "")} '
            f'({esc(x.get("target_start") or "")}–{esc(x.get("target_end") or "")})</div></div>'
            f'<form method=post action="/suite/schedule/swaps/{esc(x["id"])}/decision" class="flex gap-2">'
            '<button class="btn primary" name=decision value=approve>Genehmigen</button>'
            '<button class="btn danger" name=decision value=reject>Ablehnen</button></form></div>'
            for x in pending_swaps
        ) or '<div class=tiny>Keine von der Gegenseite bestätigten Anfragen offen.</div>'
        with suite.cx() as c:minimums=[dict(x) for x in c.execute("SELECT * FROM suite_schedule_minimums WHERE guild_id=? ORDER BY weekday,start_time",(str(ctx.guild.id),)).fetchall()]
        today_local=suite.now().date()
        gaps=suite.schedule_rules.coverage_gaps([x for x in rows if x["date"]>=(today_local-suite.timedelta(days=1)).isoformat()],minimums,today_local,7)
        day_names=("Mo","Di","Mi","Do","Fr","Sa","So")
        gap_html="".join(f'<div class=row><span>{esc(g["date"])} · {esc(g["start_time"])}–{esc(g["end_time"])}</span><b>{g["planned_min"]} von {g["required"]} geplant</b></div>' for g in gaps[:40]) or ('<div class=tiny>Keine Besetzungslücken in den nächsten 7 Tagen.</div>' if minimums else '<div class=tiny>Noch keine Mindestbesetzung festgelegt.</div>')
        rule_html="".join(f'<div class=row><span>{"täglich" if r["weekday"] is None else day_names[int(r["weekday"])]} · {esc(r["start_time"])}–{esc(r["end_time"])}</span><span>mind. {int(r["min_staff"])} <form method=post action="/suite/schedule/minimums/{esc(r["id"])}/delete" style="display:inline"><button class="btn danger" aria-label="Regel entfernen">✕</button></form></span></div>' for r in minimums)
        coverage_html=(
            '<div class=card style="margin-top:13px"><h3>🛡 Dienstabdeckung (7 Tage)</h3>'+gap_html+'</div>'
            '<div class=card style="margin-top:13px"><h3>👥 Mindestbesetzung'+__import__('pulse_help').tip('schedule_minimums')+'</h3>'+rule_html+
            '<form class=form method=post action=/suite/schedule/minimums/add><div class=field><label>Wochentag</label><select class=select name=weekday><option value="">täglich</option>'
            +"".join(f'<option value="{i}">{n}</option>' for i,n in enumerate(day_names))+
            '</select></div><div class=field><label>Von</label><input class=input type=time name=start_time required></div><div class=field><label>Bis</label><input class=input type=time name=end_time required></div>'
            '<div class=field><label>Mindestens</label><input class=input type=number name=min_staff min=1 max=50 value=1 required></div><div class=span2><button class="btn primary">Regel speichern</button></div></form></div>'
        )
        body=f'<div class="grid g2"><div class=card><h3>➕ Dienst planen</h3><form class=form method=post action=/suite/schedule/create><div class=field><label>Datum</label><input class=input type=date name=date required></div><div class=field><label>Dienst</label><input class=input name=shift_name required></div><div class=field><label>Start</label><input class=input type=time name=start_time required></div><div class=field><label>Ende</label><input class=input type=time name=end_time required></div><div class="field span2"><label>Teamler</label><select class=select name=assignee_id required>{opts}</select></div><div class=span2><button class="btn primary">Planen</button></div></form></div><div class=card><h3>⏰ Nächste Schichten</h3>{''.join(f'<div class=row><span>{esc(x["date"])} · {esc(x["shift_name"])}<div class=tiny>{esc(x["start_time"])}–{esc(x["end_time"])}</div></span><b>{esc(x["assignee_name"])}</b></div>' for x in rows[:15])}</div></div><div class=card style="margin-top:13px"><h3>✅ Schichttausch-Freigaben</h3>{swap_rows}</div><div class=card style="margin-top:13px"><h3>📅 Wochenplan</h3>{''.join(f'<div class=row>{esc(x["date"])} · {esc(x["shift_name"])} · {esc(x["assignee_name"])} <span>{esc(x["start_time"])}–{esc(x["end_time"])}</span> <form method=post action="/suite/schedule/{esc(x["id"])}/delete" style="display:inline"><button class="btn danger" aria-label="Dienst absagen">✕</button></form></div>' for x in rows)}</div>{coverage_html}'
        lead=suite.shift_reminders_logic.normalize_lead(suite.setting("shift_reminder_minutes",suite.shift_reminders_logic.DEFAULT_LEAD_MINUTES))
        body+=(f'<div class=card style="margin-top:13px"><h3>⏰ Schicht-Erinnerung{__import__('pulse_help').tip('shift_reminder')}</h3><div class=tiny>Alle Eingeplanten erhalten eine Benachrichtigung kurz vor Schichtbeginn.</div>'
               f'<form class=form method=post action=/suite/schedule/reminder-lead><div class=field><label>Vorlauf in Minuten</label><input class=input type=number name=minutes min={suite.shift_reminders_logic.MIN_LEAD_MINUTES} max={suite.shift_reminders_logic.MAX_LEAD_MINUTES} value={lead} required></div>'
               '<div class=span2><button class="btn primary">Speichern</button></div></form></div>')
        return suite.page(ctx,"schedule","Dienstplan","Früh-, Spät- und Sonderdienste · Schichttausch mit Gegenseiten- und Leitungsfreigabe",body)

    @app.post("/suite/schedule/reminder-lead")
    async def schedule_reminder_lead(request:Request,minutes:str=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        try:lead=int(str(minutes).strip())
        except ValueError:raise suite.HTTPException(400,"Bitte die Vorlaufzeit als ganze Zahl in Minuten angeben.")
        if not suite.shift_reminders_logic.MIN_LEAD_MINUTES<=lead<=suite.shift_reminders_logic.MAX_LEAD_MINUTES:
            raise suite.HTTPException(400,f"Die Vorlaufzeit muss zwischen {suite.shift_reminders_logic.MIN_LEAD_MINUTES} und {suite.shift_reminders_logic.MAX_LEAD_MINUTES} Minuten liegen.")
        suite.set_setting("shift_reminder_minutes",lead)
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),"schedule-reminder","Schicht-Erinnerung","shift_reminder_lead_changed",f"{lead} Minuten")
        return suite.RedirectResponse("/suite/schedule",303)

    @app.post("/suite/schedule/create")
    async def schedule_create(request:Request,date:str=suite.Form(...),shift_name:str=suite.Form(...),start_time:str=suite.Form(...),end_time:str=suite.Form(...),assignee_id:int=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);m=ctx.guild.get_member(assignee_id)
        if not m:raise suite.HTTPException(404,"Teamler nicht gefunden")
        try:
            shift=suite.schedule_rules.validate_shift(date,shift_name,start_time,end_time)
        except ValueError as exc:
            raise suite.HTTPException(400,str(exc))
        shift["assignee_id"]=str(m.id)
        lo=(suite.datetime.fromisoformat(shift["date"])-suite.timedelta(days=1)).date().isoformat()
        hi=(suite.datetime.fromisoformat(shift["date"])+suite.timedelta(days=1)).date().isoformat()
        with suite.cx() as c:
            nearby=[dict(x) for x in c.execute("SELECT * FROM suite_schedule WHERE guild_id=? AND assignee_id=? AND date BETWEEN ? AND ?",(str(ctx.guild.id),str(m.id),lo,hi)).fetchall()]
        clash=suite.schedule_rules.find_conflicts(shift,nearby)
        if clash:
            raise suite.HTTPException(409,f"{m.display_name} hat bereits einen überlappenden Dienst ({clash[0]['date']} {clash[0]['start_time']}–{clash[0]['end_time']}).")
        sid="sch_"+suite.uuid.uuid4().hex[:10]
        with suite.cx() as c:c.execute("INSERT INTO suite_schedule VALUES(?,?,?,?,?,?,?,?,?,?,?)",(sid,str(ctx.guild.id),shift["date"],shift["shift_name"],shift["start_time"],shift["end_time"],str(m.id),m.display_name,str(ctx.user["id"]),ctx.user.get("global_name",""),suite.iso()))
        suite.db.notify(m.id,"🗓 Dienst geplant",f"{shift['date']} · {shift['shift_name']} · {shift['start_time']}-{shift['end_time']}","info","/suite/schedule",f"schedule:{sid}",86400);suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),m.id,m.display_name,"schedule_created",f"{shift['date']} · {shift['shift_name']}");return suite.RedirectResponse("/suite/schedule",303)

    @app.post("/suite/schedule/{shift_id}/delete")
    async def schedule_delete(request:Request,shift_id:str,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        with suite.cx() as c:
            row=c.execute("SELECT * FROM suite_schedule WHERE id=? AND guild_id=?",(shift_id,str(ctx.guild.id))).fetchone()
            if not row:raise suite.HTTPException(404,"Dienst nicht gefunden")
            pending=c.execute("SELECT 1 FROM suite_schedule_swap_requests WHERE guild_id=? AND status IN ('pending_peer','pending_manager') AND (request_shift_id=? OR target_shift_id=?) LIMIT 1",(str(ctx.guild.id),shift_id,shift_id)).fetchone()
            if pending:raise suite.HTTPException(409,"Für diesen Dienst läuft eine Tauschanfrage. Bitte zuerst entscheiden.")
            c.execute("DELETE FROM suite_schedule WHERE id=? AND guild_id=?",(shift_id,str(ctx.guild.id)))
        item=dict(row)
        suite.db.notify(item["assignee_id"],"🗓 Dienst abgesagt",f"{item['date']} · {item['shift_name']} · {item['start_time']}-{item['end_time']}","warning","/suite/schedule",f"schedule-del:{shift_id}",86400)
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),item["assignee_id"],item["assignee_name"],"schedule_deleted",f"{item['date']} · {item['shift_name']}")
        return suite.RedirectResponse("/suite/schedule",303)

    @app.post("/suite/schedule/minimums/add")
    async def schedule_minimum_add(request:Request,weekday:str=suite.Form(""),start_time:str=suite.Form(...),end_time:str=suite.Form(...),min_staff:str=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        try:
            rule=suite.schedule_rules.validate_minimum(weekday,start_time,end_time,min_staff)
        except ValueError as exc:
            raise suite.HTTPException(400,str(exc))
        with suite.cx() as c:
            if c.execute("SELECT COUNT(*) FROM suite_schedule_minimums WHERE guild_id=?",(str(ctx.guild.id),)).fetchone()[0]>=50:
                raise suite.HTTPException(400,"Höchstens 50 Besetzungsregeln.")
            c.execute("INSERT INTO suite_schedule_minimums VALUES(?,?,?,?,?,?,?,?,?)",("min_"+suite.uuid.uuid4().hex[:10],str(ctx.guild.id),rule["weekday"],rule["start_time"],rule["end_time"],rule["min_staff"],str(ctx.user["id"]),ctx.user.get("global_name",""),suite.iso()))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),"schedule-minimum","Mindestbesetzung","schedule_minimum_added",f"{rule['weekday']} {rule['start_time']}-{rule['end_time']} min {rule['min_staff']}")
        return suite.RedirectResponse("/suite/schedule",303)

    @app.post("/suite/schedule/minimums/{rule_id}/delete")
    async def schedule_minimum_delete(request:Request,rule_id:str,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        with suite.cx() as c:
            removed=c.execute("DELETE FROM suite_schedule_minimums WHERE id=? AND guild_id=?",(rule_id,str(ctx.guild.id))).rowcount
        if not removed:raise suite.HTTPException(404,"Regel nicht gefunden")
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),"schedule-minimum","Mindestbesetzung","schedule_minimum_deleted",rule_id)
        return suite.RedirectResponse("/suite/schedule",303)

    preserve_endpoint_names((time_page, my_schedule, schedule_page, schedule_reminder_lead, schedule_create, schedule_delete, schedule_minimum_add, schedule_minimum_delete,), "cogs.pulse_suite", "register_routes")

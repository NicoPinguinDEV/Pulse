"""Calendar routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite/calendar",response_class=suite.HTMLResponse)
    async def calendar_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);web=webserver;d=suite.now().date();view=request.query_params.get("view","month")
        with suite.cx() as c:ev=[dict(x) for x in c.execute("SELECT * FROM suite_events WHERE guild_id=? ORDER BY start_at",(ctx.guild.id,)).fetchall()];sch=[dict(x) for x in c.execute("SELECT * FROM suite_schedule WHERE guild_id=? ORDER BY date,start_time",(ctx.guild.id,)).fetchall()]
        items=[(x["start_at"],x["kind"],x["title"],x["description"]) for x in ev]+[(x["date"]+"T"+x["start_time"],"Dienstplan",x["shift_name"],x["assignee_name"]) for x in sch]+[(str(x["von"]),"Abmeldung",x.get("name",""),x.get("grund","")) for x in web.get_loas().values() if x.get("active")]
        if view=="day":items=[x for x in items if str(x[0])[:10]==d.isoformat()]
        elif view=="week":a=(d-suite.timedelta(days=d.weekday())).isoformat();b=(d+suite.timedelta(days=6-d.weekday())).isoformat();items=[x for x in items if a<=str(x[0])[:10]<=b]
        else:items=[x for x in items if str(x[0])[:7]==d.strftime("%Y-%m")]
        kinds=["Meeting","Schulung","Prüfung","Abmeldung","Dienstplan","Event","Bewerbung","Beförderung"]
        form='<div class=card><h3>➕ Kalendereintrag</h3><form class=form method=post action=/suite/calendar/create><div class=field><label>Titel</label><input class=input name=title required></div><div class=field><label>Typ</label><select class=select name=kind>'+''.join(f'<option>{esc(x)}</option>' for x in kinds)+'</select></div><div class=field><label>Start</label><input class=input type=datetime-local name=start_at required></div><div class=field><label>Ende</label><input class=input type=datetime-local name=end_at></div><div class="field span2"><label>Beschreibung</label><textarea class=ta name=description></textarea></div><div class=span2><button class="btn primary">Speichern</button></div></form></div>'
        tabs=" ".join(f'<a class="btn {"primary" if view==x.lower() else ""}" href="/suite/calendar?view={x.lower()}">{x}</a>' for x in ["Tag","Woche","Monat"]);listing="".join(f'<div class=row><span><b>{esc(x[2])}</b><div class=tiny>{esc(x[1])} · {esc(x[0])}</div></span><span>{esc(x[3])}</span></div>' for x in items[:100])
        return suite.page(ctx,"calendar","Team-Kalender 2.0","Tages-, Wochen- und Monatsansicht",form+f'<div class=card style="margin-top:13px"><div>{tabs}</div>{listing or "Keine Termine."}</div>')

    @app.post("/suite/calendar/create")
    async def calendar_create(request:Request,title:str=suite.Form(...),kind:str=suite.Form(...),start_at:str=suite.Form(...),end_at:str=suite.Form(""),description:str=suite.Form(""),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);eid="evt_"+suite.uuid.uuid4().hex[:10]
        with suite.cx() as c:c.execute("INSERT INTO suite_events VALUES(?,?,?,?,?,?,?,?,?,?,?)",(eid,str(ctx.guild.id),title[:160],kind[:50],start_at,end_at,description[:3000],"",str(ctx.user["id"]),ctx.user.get("global_name",""),suite.iso()))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),eid,title,"calendar_created",kind);return suite.RedirectResponse("/suite/calendar",303)

    preserve_endpoint_names((calendar_page, calendar_create,), "cogs.pulse_suite", "register_routes")

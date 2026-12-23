"""Applications routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
    appname,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite/applications",response_class=suite.HTMLResponse)
    async def applications_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session)
        if not webserver.can_review_applications(ctx):raise suite.HTTPException(403,"Keine Recruiting-Berechtigung.")
        apps=webserver.load_json(webserver.APPS_FILE,{})
        import pulse_shared.utils.application_duplicates as duplicate_detection
        duplicate_index=duplicate_detection.build_duplicate_index(apps)
        rows=''.join(
            f'<div class=card><div class=row><span><b>{esc(appname(aid,x))}</b><div class=tiny>{esc(aid)} · {esc(x.get("status","pending"))} · {esc(x.get("processor_name","—"))}</div></span><a class=btn href="/suite/applications/{esc(aid)}">Öffnen</a></div>'
            f'{duplicate_detection.render_duplicate_notice(apps,aid,esc,duplicate_index=duplicate_index)}</div>'
            for aid,x in apps.items() if isinstance(x,dict)
        )
        return suite.page(ctx,"apps","Bewerbungszentrum 2.0","Bewerbungsnummer · Bearbeiter · Status · Gespräch · Testergebnis · Entscheidung",rows or "<div class=card>Keine Bewerbungen.</div>")

    @app.get("/suite/applications/{app_id}",response_class=suite.HTMLResponse)
    async def application_page(request:Request,app_id:str,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session)
        if not webserver.can_review_applications(ctx):raise suite.HTTPException(403,"Keine Recruiting-Berechtigung.")
        apps=webserver.load_json(webserver.APPS_FILE,{});item=apps.get(app_id)
        if not item:raise suite.HTTPException(404,"Bewerbung nicht gefunden")
        import pulse_shared.utils.application_duplicates as duplicate_detection
        duplicate_index=duplicate_detection.build_duplicate_index(apps)
        duplicate_notice=duplicate_detection.render_duplicate_notice(apps,app_id,suite.esc,duplicate_index=duplicate_index)
        hist=item.get("history",[]);body=f'<div class="grid g2"><div class=card><h3>👤 {suite.esc(suite.appname(app_id,item))}</h3><div class=tiny>{suite.esc(app_id)}</div>{duplicate_notice}<pre style="white-space:pre-wrap">{suite.esc(suite.json.dumps(item,ensure_ascii=False,indent=2))}</pre></div><div class=card><form method=post action="/suite/applications/{suite.esc(app_id)}/update"><div class=field><label>Status</label><select class=select name=status><option>pending</option><option>in_review</option><option>interview</option><option>accepted</option><option>rejected</option></select></div><div class=field><label>Testergebnis</label><input class=input name=testergebnis></div><div class=field><label>Interne Notizen</label><textarea class=ta name=note></textarea></div><button class="btn primary">Speichern</button></form><h3>🕘 Historie</h3>{''.join(f'<div class=row><span>{suite.esc(x.get("action"))}</span><span class=tiny>{suite.esc(x.get("at"))} · {suite.esc(x.get("by"))}</span></div>' for x in hist) or "Keine Historie."}</div></div>'
        return suite.page(ctx,"apps",f"Bewerbung · {suite.appname(app_id,item)}","Recruiting-Fall mit Status, Bearbeiter, Testergebnis, Gespräch und Verlauf",body)

    @app.post("/suite/applications/{app_id}/update")
    async def application_update(request:Request,app_id:str,status:str=suite.Form(...),testergebnis:str=suite.Form(""),note:str=suite.Form(""),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        async with webserver.APPLICATION_DECISION_LOCK:
            apps=webserver.load_json(webserver.APPS_FILE,{})
            item=apps.get(app_id)
            if not item:raise suite.HTTPException(404,"Bewerbung nicht gefunden")
            if status not in {"pending","in_review","interview","accepted","rejected"}:raise suite.HTTPException(400,"Ungültiger Status")
            before=suite.copy.deepcopy(item);expected_status=str(item.get("status") or "")
            # AUTHZ-10: this route must not bypass the decision process (Board: min. reviews, reason, role/DM
            # follow-ups, status revision). Decided applications stay decided, and accept/reject only exist there.
            if expected_status in {"hired","accepted","rejected"} and status!=expected_status:raise suite.HTTPException(409,"Entschiedene Bewerbungen können nicht mehr geändert werden.")
            if status in {"accepted","rejected"} and status!=expected_status:raise suite.HTTPException(400,"Annahme und Ablehnung werden im Bewerbungs-Board entschieden (Mindestbewertungen, Pflichtgrund, Benachrichtigung).")
            item["status"]=status;item["processor_id"]=ctx.user["id"];item["processor_name"]=ctx.user.get("global_name","");item["testergebnis"]=testergebnis[:1000];item["internal_notes"]=note[:3000];item.setdefault("history",[]).append({"at":suite.iso(),"action":status,"by":ctx.user.get("global_name",""),"details":note[:1000]});item["history"]=item["history"][-100:]
            webserver.get_applications_repository().update_entry(app_id,expected_status=expected_status,before=before,updated=item)
            suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),app_id,suite.appname(app_id,item),"application_updated",f"{status} · {note}")
        return suite.RedirectResponse(f"/suite/applications/{app_id}",303)

    @app.get("/suite/interviews",response_class=suite.HTMLResponse)
    async def interviews_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session)
        if not webserver.can_review_applications(ctx):raise suite.HTTPException(403,"Keine Recruiting-Berechtigung.")
        with suite.cx() as c:rows=[dict(x) for x in c.execute("SELECT * FROM suite_interviews ORDER BY created_at DESC LIMIT 200").fetchall()]
        listing=''.join(f'<div class=card><b>{esc(x["applicant_name"])}</b><div class=tiny>{esc(x["application_id"])} · {esc(x["created_at"])}</div><div class=metric>{x["overall"]}% geeignet</div><div>{esc(x["recommendation"])}</div></div>' for x in rows)
        return suite.page(ctx,"interviews","Bewerbungsgespräche","Bewertung von Auftreten, Kommunikation, Regelkenntnis, Aktivität und Teamfähigkeit",f'<div class=card><a class="btn primary" href=/suite/interview/create>🎤 Gespräch starten</a></div><div class="grid g3" style="margin-top:13px">{listing or "Keine Gespräche."}</div>')

    @app.get("/suite/interview/create",response_class=suite.HTMLResponse)
    async def interview_form(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);apps=webserver.load_json(webserver.APPS_FILE,{});opts="".join(f'<option value="{esc(k)}">{esc(appname(k,v))}</option>' for k,v in apps.items())
        body=f'<div class=card><form class=form method=post action=/suite/interview/create><div class=field><label>Bewerbung</label><select class=select name=application_id required>{opts}</select></div><div class=field><label>Auftreten</label><input class=input type=number min=0 max=100 name=auftreten required></div><div class=field><label>Kommunikation</label><input class=input type=number min=0 max=100 name=kommunikation required></div><div class=field><label>Regelkenntnis</label><input class=input type=number min=0 max=100 name=regeln required></div><div class=field><label>Aktivität</label><input class=input type=number min=0 max=100 name=aktivitaet required></div><div class=field><label>Teamfähigkeit</label><input class=input type=number min=0 max=100 name=team required></div><div class="field span2"><label>Notizen</label><textarea class=ta name=notes></textarea></div><div class=span2><button class="btn primary">Gespräch auswerten</button></div></form></div>'
        return suite.page(ctx,"interviews","Bewerbungsgespräch starten","Automatische Eignungsempfehlung",body)

    @app.post("/suite/interview/create")
    async def interview_create(request:Request,application_id:str=suite.Form(...),auftreten:int=suite.Form(...),kommunikation:int=suite.Form(...),regeln:int=suite.Form(...),aktivitaet:int=suite.Form(...),team:int=suite.Form(...),notes:str=suite.Form(""),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        async with webserver.APPLICATION_DECISION_LOCK:
            apps=webserver.load_json(webserver.APPS_FILE,{})
            item=apps.get(application_id)
            if not item:raise suite.HTTPException(404,"Bewerbung nicht gefunden")
            before=suite.copy.deepcopy(item);expected_status=str(item.get("status") or "")
            # AUTHZ-10: an interview never revives an already decided application.
            if expected_status not in {"","pending","in_review","interview"}:raise suite.HTTPException(409,"Für diese Bewerbung kann kein Gespräch mehr angelegt werden.")
            v=[max(0,min(100,x)) for x in (auftreten,kommunikation,regeln,aktivitaet,team)];overall=sum(v)//5;rec="Sehr geeignet" if overall>=85 else "Geeignet" if overall>=70 else "Bedingt geeignet" if overall>=55 else "Nicht empfohlen";iid="int_"+suite.uuid.uuid4().hex[:10]
            with suite.cx() as c:c.execute("INSERT INTO suite_interviews VALUES(?,?,?,?,?,?,?,?,?,?,?)",(iid,application_id,str(item.get("discord_id") or item.get("user_id") or ""),suite.appname(application_id,item),suite.json.dumps(dict(zip(("Auftreten","Kommunikation","Regelkenntnis","Aktivität","Teamfähigkeit"),v)),ensure_ascii=False),overall,rec,notes[:3000],str(ctx.user["id"]),ctx.user.get("global_name",""),suite.iso()))
            item["interview_id"]=iid;item["testergebnis"]=f"{overall}% · {rec}";item["status"]="interview";item.setdefault("history",[]).append({"at":suite.iso(),"action":"interview","by":ctx.user.get("global_name",""),"details":f"{overall}% · {rec}"})
            webserver.get_applications_repository().update_entry(application_id,expected_status=expected_status,before=before,updated=item)
            suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),application_id,suite.appname(application_id,item),"interview_created",f"{overall}% · {rec}")
        return suite.RedirectResponse("/suite/interviews",303)

    preserve_endpoint_names((applications_page, application_page, application_update, interviews_page, interview_form, interview_create,), "cogs.pulse_suite", "register_routes")

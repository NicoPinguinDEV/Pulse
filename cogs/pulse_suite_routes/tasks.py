"""Tasks routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite/tasks",response_class=suite.HTMLResponse)
    async def tasks_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);ts=suite.db.list_tasks(limit=3000,include_archived=True);groups={x:[] for x in ["backlog","open","in_progress","control","done"]}
        with suite.cx() as c:meta={str(x["task_id"]):dict(x) for x in c.execute("SELECT * FROM suite_task_meta").fetchall()}
        for t in ts:
            st=meta.get(str(t["id"]),{}).get("board_status") or ("done" if t.get("status") in {"done","archived"} else t.get("status") or "open");groups.setdefault(st,groups["open"]).append(t)
        cols=[]
        for st,label in [("backlog","Backlog"),("open","Offen"),("in_progress","In Arbeit"),("control","Kontrolle"),("done","Fertig")]:
            cols.append(f'<div class=col><b>{label}</b>{"".join(f"<div class=notice><a href=/suite/task/{t["id"]}><b>{esc(t["title"])}</b></a><div class=tiny>{esc(t.get("priority"))} · {esc(t.get("due_at") or "ohne Deadline")}</div></div>" for t in groups[st][:40]) or "Leer"}</div>')
        return suite.page(ctx,"tasks","Aufgabenmanagement 2.0","Backlog → Offen → In Arbeit → Kontrolle → Fertig · Checklisten, Kommentare, Bearbeiter und Anhänge",f'<div class=kan>{"".join(cols)}</div>')

    @app.get("/suite/task/{task_id}",response_class=suite.HTMLResponse)
    async def task_detail(request:Request,task_id:str,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);t=suite.db.get_task(task_id)
        if not t:raise suite.HTTPException(404,"Aufgabe nicht gefunden")
        with suite.cx() as c:r=c.execute("SELECT * FROM suite_task_meta WHERE task_id=?",(task_id,)).fetchone()
        m=dict(r) if r else {"checklist_json":"[]","comments_json":"[]","attachments_json":"[]"};checks=suite.json.loads(m["checklist_json"]);comments=suite.json.loads(m["comments_json"]);atts=suite.json.loads(m["attachments_json"])
        body=f'<div class="grid g2"><div class=card><h3>{suite.esc(t["title"])}</h3><div class=tiny>{suite.esc(t.get("description"))}</div><p>Priorität: <b>{suite.esc(t.get("priority"))}</b> · Deadline: <b>{suite.esc(t.get("due_at") or "—")}</b></p><form method=post action=/suite/tasks/{task_id}/move><select class=select name=status><option>backlog</option><option>open</option><option>in_progress</option><option>control</option><option>done</option></select><button class="btn">Status speichern</button></form><form method=post action=/suite/task/{task_id}/meta><input type=hidden name=mode value=comment><textarea class=ta name=value placeholder="Kommentar …"></textarea><button class=btn>Kommentar</button></form><form method=post action=/suite/task/{task_id}/meta style="margin-top:8px"><input type=hidden name=mode value=check><input class=input name=value placeholder="Checklistenpunkt …"><button class=btn>Hinzufügen</button></form><form method=post action=/suite/task/{task_id}/meta style="margin-top:8px"><input type=hidden name=mode value=attachment><input class=input name=value placeholder="https://…"><button class=btn>Anhang</button></form></div><div class=card><h3>✅ Checkliste</h3>{''.join(f'<div class=row>{"✅" if x.get("done") else "⬜"} {suite.esc(x.get("text"))}</div>' for x in checks) or "Leer"}<h3>💬 Kommentare</h3>{''.join(f'<div class=notice><b>{suite.esc(x.get("by"))}</b><div class=tiny>{suite.esc(x.get("at"))}</div>{suite.esc(x.get("text"))}</div>' for x in comments) or "Leer"}<h3>📎 Anhänge</h3>{''.join(f'<div class=notice><a target=_blank href="{suite.esc(x.get("url"))}">{suite.esc(x.get("url"))}</a></div>' for x in atts) or "Keine"}</div></div>'
        return suite.page(ctx,"tasks",f"Aufgabe · {t['title']}","Zusammenarbeit, Checklisten, Kommentare und Anhänge",body)

    @app.post("/suite/task/{task_id}/meta")
    async def task_meta(request:Request,task_id:str,mode:str=suite.Form(...),value:str=suite.Form(""),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);t=suite.db.get_task(task_id)
        if not t:raise suite.HTTPException(404,"Aufgabe nicht gefunden")
        # Kommentare darf jedes Teammitglied schreiben; Checkliste/Anhänge ändern nur Berechtigte oder die zugewiesene Person.
        if mode!="comment" and not suite.can_edit_task(ctx,t):raise suite.HTTPException(403,"Dafür fehlt dir die Berechtigung.")
        with suite.cx() as c:
            c.execute("INSERT OR IGNORE INTO suite_task_meta(task_id,updated_at) VALUES(?,?)",(task_id,suite.iso()));r=dict(c.execute("SELECT * FROM suite_task_meta WHERE task_id=?",(task_id,)).fetchone());key={"comment":"comments_json","check":"checklist_json","attachment":"attachments_json"}.get(mode)
            if key:
                a=suite.json.loads(r[key] or "[]")
                if mode=="comment":a.append({"by":ctx.user.get("global_name",""),"at":suite.iso(),"text":value[:1500]})
                elif mode=="check":a.append({"text":value[:200],"done":False})
                elif value.startswith(("https://","http://")):a.append({"url":value[:1000]})
                c.execute(f"UPDATE suite_task_meta SET {key}=?,updated_at=? WHERE task_id=?",(suite.json.dumps(a,ensure_ascii=False),suite.iso(),task_id))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),task_id,t["title"],"task_meta_updated",mode);return suite.RedirectResponse(f"/suite/task/{task_id}",303)

    @app.post("/suite/tasks/{task_id}/move")
    async def task_move(request:Request,task_id:str,status:str=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);t=suite.db.get_task(task_id)
        if not t or status not in {"backlog","open","in_progress","control","done"}:raise suite.HTTPException(400,"Ungültig")
        if not suite.can_edit_task(ctx,t):raise suite.HTTPException(403,"Dafür fehlt dir die Berechtigung.")
        st="done" if status=="done" else "in_progress" if status in {"in_progress","control"} else "open";suite.db.update_task(task_id,status=st,actor_id=ctx.user["id"],actor_name=ctx.user.get("global_name",""),note=f"Board: {status}")
        with suite.cx() as c:c.execute("INSERT OR IGNORE INTO suite_task_meta(task_id,updated_at) VALUES(?,?)",(task_id,suite.iso()));c.execute("UPDATE suite_task_meta SET board_status=?,updated_at=? WHERE task_id=?",(status,suite.iso(),task_id))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),task_id,t["title"],"task_moved",status);return suite.RedirectResponse("/suite/tasks",303)

    @app.get("/suite/news",response_class=suite.HTMLResponse)
    async def news_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);rows=suite.db.announcements(200);body='<div class="grid g2"><div class=card><form method=post action=/suite/news/create><input class=input name=title placeholder="Titel" required><select class=select name=kind style="margin-top:8px"><option>info</option><option>warning</option><option>urgent</option><option>success</option></select><textarea class=ta name=content style="margin-top:8px" placeholder="Nachricht …" required></textarea><button class="btn primary" style="margin-top:8px">Veröffentlichen + Discord</button></form></div><div class=card><h3>📚 Pinnwand</h3>'+''.join(f'<div class=notice><b>{esc(x.get("title"))}</b><div class=tiny>{esc(x.get("created_at"))} · {esc(x.get("author_name"))}</div><div>{esc(x.get("content"))}</div></div>' for x in rows)+'</div></div>';return suite.page(ctx,"news","Team-Kommunikationszentrale","News · Wichtig · Dringend · Erfolge · Informationen",body)

    @app.post("/suite/news/create")
    async def news_create(request:Request,title:str=suite.Form(...),kind:str=suite.Form(...),content:str=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);aid=suite.db.create_announcement(title[:160],content[:4000],ctx.user["id"],ctx.user.get("global_name",""),kind);color=suite._pulse_color("success") if kind=="success" else suite._pulse_color("danger") if kind=="urgent" else suite._pulse_color("warning") if kind=="warning" else suite._pulse_color("info");await webserver.send_team_update_embed(ctx.guild,title,content,color,actor=ctx.user.get("global_name",""),action="Team-News");suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),aid,title,"announcement_created",kind);return suite.RedirectResponse("/suite/news",303)

    preserve_endpoint_names((tasks_page, task_detail, task_meta, task_move, news_page, news_create,), "cogs.pulse_suite", "register_routes")

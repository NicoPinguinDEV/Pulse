"""Promotions routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
    esc,
    json,
)
from pulse_registration_identity import preserve_endpoint_names
from pulse_hire_roles import RoleBundleError, apply_rank_bundle


def register(app, webserver):
    @app.get("/suite/promotions",response_class=suite.HTMLResponse)
    async def promotions_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);web=webserver;ms=suite.members(ctx.guild,web);rids={int(x) for x in web.load_config().get("team_role_ids",[])};roles=sorted([r for r in ctx.guild.roles if r.id in rids],key=lambda r:r.position,reverse=True);opts="".join(f'<option value="{m.id}">{esc(m.display_name)}</option>' for m in ms);ropts="".join(f'<option value="{r.id}">{esc(r.name)}</option>' for r in roles)
        cards=''.join(f'<div class=card><div class=row><b>{esc(p["target_name"])}</b><span class="badge">{esc(p["status"])}</span></div><div class=tiny>{esc(p["current_role"])} → {esc(p["target_role"])} · Score {p["score"]}/100 · {len(json.loads(p["approvals_json"] or "[]"))}/{p["required_approvals"]} Freigaben</div><p>{esc(p["reason"])}</p><form method=post action=/suite/promotions/{p["id"]}/action><button class="btn primary" name=decision value=approve>✅ Genehmigen</button> <button class=btn name=decision value=revision>↩ Bearbeiten</button> <button class="btn danger" name=decision value=reject>❌ Ablehnen</button></form></div>' for p in suite._promos() if p["status"] in {"pending","revision"})
        body=f'<div class="grid g2"><div class=card><h3>📈 Antrag</h3><form class=form method=post action=/suite/promotions/create><div class=field><label>Mitarbeiter</label><select class=select name=target_id required>{opts}</select></div><div class=field><label>Zielposition</label><select class=select name=target_role_id required>{ropts}</select></div><div class="field span2"><label>Begründung</label><textarea class=ta name=reason required></textarea></div><div class=field><label>Leistung</label><input class=input name=performance></div><div class=field><label>Aktivität</label><input class=input name=activity></div><div class=span2><button class="btn primary">Antrag erstellen</button></div></form></div><div class=card><h3>📋 Offene Vorgänge</h3>{cards or "Keine offenen Vorgänge."}</div></div>'
        return suite.page(ctx,"team","Beförderungen 2.0","Mitarbeiter · aktuelle Position · Zielposition · Begründung · Leistung · Aktivität · Warnungen · Score",body)

    @app.post("/suite/promotions/create")
    async def promotions_create(request:Request,target_id:int=suite.Form(...),target_role_id:int=suite.Form(...),reason:str=suite.Form(...),performance:str=suite.Form(""),activity:str=suite.Form(""),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);web=webserver;m=ctx.guild.get_member(target_id);r=ctx.guild.get_role(target_role_id);ids={int(x) for x in web.load_config().get("team_role_ids",[])}
        # ctx.user ist die Session (dict); die Rollenhierarchie kommt vom Discord-Mitglied ctx.member.
        actor=ctx.member
        if not actor or not m or not r or r.id not in ids or str(m.id)==str(ctx.user["id"]) or r.position>=actor.top_role.position:raise suite.HTTPException(403,"Ungültige Zielposition oder Hierarchie.")
        # AUTHZ-4: only existing team members can be promoted here (hiring has its own flow) and the shared
        # actor-rank rules apply already when the request is created.
        if not any(x.id in ids for x in m.roles):raise suite.HTTPException(403,"Nur Teammitglieder können befördert werden.")
        _problem=suite.actor_rank_change_problem(actor=actor,actor_is_admin=bool(ctx.perms.get("is_admin")),target=m,role=r,ordered_team_role_ids=web.ordered_team_role_ids(ctx.guild,ids),action="promote")
        if _problem:raise suite.HTTPException(403,_problem)
        pid="prom_"+suite.uuid.uuid4().hex[:10];required=2 if r.position>=actor.top_role.position-1 else 1
        with suite.cx() as c:c.execute("INSERT INTO suite_promotions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(pid,str(m.id),m.display_name,m.top_role.name,str(m.top_role.id),r.name,str(r.id),reason[:2000],performance[:1000],activity[:1000],str(len(suite.warns(m,web))),suite.team_score(m,web)["score"],"pending",required,"[]",str(ctx.user["id"]),ctx.user.get("global_name",""),"",suite.iso(),suite.iso()))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),m.id,m.display_name,"promotion_created",f"{m.top_role.name} → {r.name} · {reason}");return suite.RedirectResponse("/suite/promotions",303)

    @app.post("/suite/promotions/{pid}/action")
    async def promotions_action(request:Request,pid:str,decision:str=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        with suite.cx() as c:r=c.execute("SELECT * FROM suite_promotions WHERE id=?",(pid,)).fetchone()
        if not r:raise suite.HTTPException(404,"Antrag nicht gefunden")
        p=dict(r);a=suite.json.loads(p["approvals_json"] or "[]")
        if p["status"] not in {"pending","revision"}:return suite.RedirectResponse("/suite/promotions",303)
        if decision=="revision":
            with suite.cx() as c:c.execute("UPDATE suite_promotions SET status='revision',decision_note=?,updated_at=? WHERE id=?",(f"Zur Bearbeitung von {ctx.user.get('global_name','')}",suite.iso(),pid))
        elif decision=="reject":
            with suite.cx() as c:c.execute("UPDATE suite_promotions SET status='rejected',decision_note=?,updated_at=? WHERE id=?",(f"Abgelehnt von {ctx.user.get('global_name','')}",suite.iso(),pid));suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),p["target_id"],p["target_name"],"promotion_rejected","Antrag abgelehnt")
        else:
            # AUTHZ-4: four-eyes (the requester never approves), permissions/hierarchy/lockouts are re-checked
            # at approval time and the state change is a compare-and-set, so parallel or repeated requests
            # cannot approve twice or overwrite each other's approvals.
            web=webserver
            if str(p.get("created_by_id"))==str(ctx.user["id"]):raise suite.HTTPException(403,"Vier-Augen-Prinzip: Den eigenen Antrag muss jemand anderes freigeben.")
            if any(str(x.get("id"))==str(ctx.user["id"]) for x in a):raise suite.HTTPException(400,"Du hast bereits freigegeben")
            if suite.locked():raise suite.HTTPException(423,"Pulse Emergency Lock ist aktiv.")
            m=ctx.guild.get_member(int(p["target_id"]));role=ctx.guild.get_role(int(p["target_role_id"]))
            _ids={int(x) for x in web.load_config().get("team_role_ids",[])}
            if not ctx.member or not m or not role or role.position>=ctx.member.top_role.position:raise suite.HTTPException(403,"Rollenhierarchie blockiert.")
            _problem=suite.actor_rank_change_problem(actor=ctx.member,actor_is_admin=bool(ctx.perms.get("is_admin")),target=m,role=role,ordered_team_role_ids=web.ordered_team_role_ids(ctx.guild,_ids),action="promote")
            if _problem:raise suite.HTTPException(403,_problem)
            _safe_ok,_safe_msg=await web.enforce_team_safety_action_lockout(ctx.guild,ctx.member,m,"promote",source="Suite-Freigabe")
            if not _safe_ok:raise suite.HTTPException(403,_safe_msg)
            a.append({"id":ctx.user["id"],"name":ctx.user.get("global_name",""),"at":suite.iso()})
            _new=suite.json.dumps(a,ensure_ascii=False)
            if len(a)>=int(p["required_approvals"]):
                with suite.cx() as c:_claimed=c.execute("UPDATE suite_promotions SET status='executing',approvals_json=?,updated_at=? WHERE id=? AND status IN ('pending','revision') AND approvals_json=?",(_new,suite.iso(),pid,p["approvals_json"])).rowcount
                if _claimed!=1:raise suite.HTTPException(409,"Der Antrag wurde gleichzeitig geändert – bitte Seite neu laden.")
                try:
                    reason = "Pulse Promotion " + pid
                    if not await apply_rank_bundle(ctx.guild, m, role, _ids, reason=reason, actor=ctx.member,
                                                   actor_is_admin=bool(ctx.perms.get("is_admin"))):
                        await m.add_roles(role, reason=reason)
                except Exception as exc:
                    with suite.cx() as c:c.execute("UPDATE suite_promotions SET status=?,approvals_json=?,updated_at=? WHERE id=? AND status='executing'",(p["status"],p["approvals_json"],suite.iso(),pid))
                    if isinstance(exc, RoleBundleError):
                        raise suite.HTTPException(409, str(exc)) from exc
                    raise suite.HTTPException(502,"Discord hat die Rollenvergabe abgelehnt – der Antrag bleibt offen.")
                with suite.cx() as c:c.execute("UPDATE suite_promotions SET status='approved',updated_at=? WHERE id=? AND status='executing'",(suite.iso(),pid))
                suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),m.id,m.display_name,"promote",f'{p["current_role"]} → {role.name} · Antrag {pid}')
            else:
                with suite.cx() as c:_stored=c.execute("UPDATE suite_promotions SET approvals_json=?,updated_at=? WHERE id=? AND status IN ('pending','revision') AND approvals_json=?",(_new,suite.iso(),pid,p["approvals_json"])).rowcount
                if _stored!=1:raise suite.HTTPException(409,"Der Antrag wurde gleichzeitig geändert – bitte Seite neu laden.")
                suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),p["target_id"],p["target_name"],"promotion_approval",f'{len(a)}/{p["required_approvals"]}')
        return suite.RedirectResponse("/suite/promotions",303)

    @app.get("/suite/training",response_class=suite.HTMLResponse)
    async def training_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);ts=suite.db.training_list();ms=suite.members(ctx.guild,webserver)
        with suite.cx() as c:aa=[dict(x) for x in c.execute("SELECT * FROM suite_training_assignments ORDER BY assigned_at DESC LIMIT 500").fetchall()]
        opts="".join(f'<option value="{m.id}">{esc(m.display_name)}</option>' for m in ms);topts="".join(f'<option value="{esc(t["id"])}">{esc(t["title"])}</option>' for t in ts);cards=''.join(f'<div class=card><h3>{esc(t["title"])}</h3><div class=tiny>{esc(t.get("description"))}</div><div class=metric>{t.get("passing",0)}%</div><span class="badge blue">{len(t.get("questions",[])) if "questions" in t else "MC"} Fragen</span></div>' for t in ts[:40]);assigns=''.join(f'<div class=row><span>{esc(a["user_name"])}<div class=tiny>{esc(a["training_id"])}</div></span><span class=badge>{esc(a["status"])}{" · Zertifikat" if a["status"]=="passed" else ""}</span></div>' for a in aa[:80])
        body=f'<div class="grid g2"><div class=card><h3>🎯 Schulung zuweisen</h3><form method=post action=/suite/training/assign><select class=select name=training_id>{topts}</select><select class=select name=user_id style="margin-top:8px">{opts}</select><button class="btn primary" style="margin-top:8px">Zuweisen</button></form></div><div class=card><h3>📜 Ausbildungsfortschritt</h3>{assigns or "Keine Zuweisungen."}</div></div><div class="grid g3" style="margin-top:13px">{cards or "Keine Kurse."}</div>'
        return suite.page(ctx,"training","Schulungszentrum 2.0","Kurse · Multiple Choice · Mindestpunktzahl · Wiederholungen · Zertifikate",body)

    @app.post("/suite/training/assign")
    async def training_assign(request:Request,training_id:str=suite.Form(...),user_id:int=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);m=ctx.guild.get_member(user_id);t=suite.db.get_training(training_id)
        if not m or not t:raise suite.HTTPException(404,"Nicht gefunden")
        aid="asg_"+suite.uuid.uuid4().hex[:10]
        with suite.cx() as c:c.execute("INSERT INTO suite_training_assignments VALUES(?,?,?,?,?,?,?,?)",(aid,training_id,str(m.id),m.display_name,"assigned",str(ctx.user["id"]),ctx.user.get("global_name",""),suite.iso()))
        suite.db.notify(m.id,"🎓 Schulung zugewiesen",t["title"],"info","/suite/training",f"training:{aid}",86400);suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),m.id,m.display_name,"training_assigned",t["title"]);return suite.RedirectResponse("/suite/training",303)

    preserve_endpoint_names((promotions_page, promotions_create, promotions_action, training_page, training_assign,), "cogs.pulse_suite", "register_routes")

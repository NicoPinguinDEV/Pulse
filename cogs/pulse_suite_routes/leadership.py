"""Leadership routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
    team_score,
    warns,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite",response_class=suite.HTMLResponse)
    async def leadership(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);web=webserver;ms=suite.members(ctx.guild,web);sh=web.load_shifts();today=suite.now().date().isoformat();active=sum(str(m.status) in {"online","idle","dnd"} for m in ms);duty=sum(x.get("status") in {"online","break"} for x in sh.get("active_shifts",{}).values())
        day=sum(web.credited_shift_seconds(x) for x in sh.get("history",[]) if x.get("date")==today)+sum(web.shift_elapsed(x) for x in sh.get("active_shifts",{}).values() if x.get("date")==today)
        apps=web.load_json(web.APPS_FILE,{});pending=sum(str(a.get("status","pending")).lower() in {"pending","new","in_review","in prüfung","review"} for a in apps.values());threes=sum(len(warns(m,web))>=3 for m in ms);ticks=suite.db.list_tickets(limit=3000);overdue=[x for x in suite.db.list_tasks(limit=3000) if x.get("status") not in {"done","archived"} and x.get("due_at") and (suite.local(x.get("due_at")) or suite.now())<=suite.now()];loas=sum(1 for x in web.get_loas().values() if x.get("active"));promos=len([p for p in suite._promos() if p.get("status") in {"pending","revision"}]);low=[m for m in ms if suite.weekly(m,web)<float(suite.setting("weekly_goal_hours",3))*3600]
        try:
            import pulse_ultimate as runtime_monitor
            ram_now=runtime_monitor.container_memory_mb()
            ram_peak=runtime_monitor.process_peak_rss_mb()
            ram_level=runtime_monitor.memory_guard_level(ram_now)
            ram_trend=runtime_monitor.ram_trend_snapshot()
        except Exception:
            ram_now=None;ram_peak=None;ram_level=0;ram_trend={"growth_mb":None,"window_minutes":None,"growth_mb_per_hour":None}
        red=threes or overdue or any(x.get("priority")=="urgent" and x.get("status")!="closed" for x in ticks) or ram_level>=2
        yellow=bool(low or pending or loas or promos or ram_level==1)
        state=("🔴 Sofort handeln","bad") if red else ("🟡 Aufmerksamkeit nötig","warn") if yellow else ("🟢 Alles normal","ok")
        with suite.cx() as c:last=[dict(x) for x in c.execute("SELECT * FROM suite_audit ORDER BY rowid DESC LIMIT 8").fetchall()]
        body=f'<div class="grid g4"><div class=card><div class=tiny>Aktuell aktiv</div><div class=metric>{active}</div></div><div class=card><div class=tiny>Im Dienst</div><div class=metric>{duty}</div></div><div class=card><div class=tiny>Heute Dienstzeit</div><div class=metric>{suite.secfmt(day)}</div></div><div class=card><div class=tiny>Systemlage</div><div class=metric><span class="badge {state[1]}">{state[0]}</span></div></div></div><div class="grid g4" style="margin-top:13px"><div class=card><h3>🚨 Handlungsbedarf</h3><div class=list><div class=row>Offene Bewerbungen <b>{pending}</b></div><div class=row>3+ aktive Warnungen <b>{threes}</b></div><div class=row>Offene Tickets <b>{sum(x.get("status")!="closed" for x in ticks)}</b></div><div class=row>Überfällige Aufgaben <b>{len(overdue)}</b></div><div class=row>Abmeldungen <b>{loas}</b></div><div class=row>Beförderungen <b>{promos}</b></div></div></div><div class=card><h3>🟡 Wenig Dienstzeit</h3>{''.join(f'<div class=row><a href=/suite/member/{m.id}><b>{suite.esc(m.display_name)}</b></a><span class=tiny>{suite.secfmt(suite.weekly(m,web))}</span></div>' for m in low[:8]) or "Niemand."}</div><div class=card><h3>✅ Heute aktiv</h3>{''.join(f'<div class=row><a href=/suite/member/{m.id}><b>{suite.esc(m.display_name)}</b></a><span class=tiny>{suite.secfmt(suite.weekly(m,web))} Woche</span></div>' for m in ms if str(m.id) in {str(x.get("mod_id")) for x in sh.get("history",[]) if x.get("date")==today} or str(m.id) in sh.get("active_shifts",{})) or "Noch niemand."}</div><div class=card><h3>🛡 Letzte Teamänderungen</h3><div class=timeline>{''.join(f'<div class=event><b>{suite.esc(x["action"])}</b><div class=tiny>{suite.esc(x["occurred_at"])} · {suite.esc(x["actor_name"])} → {suite.esc(x["target_name"])} · {suite.esc(x["request_id"])}</div><div>{suite.esc(x["details"])}</div></div>' for x in last) or "Noch keine Audits."}</div></div></div><div class="grid g2" style="margin-top:13px"><div class=card><h3>📈 Wochenrangliste</h3>{''.join(f'<div class=row>#{i} <b>{suite.esc(m.display_name)}</b><span>{suite.secfmt(suite.weekly(m,web))} · {team_score(m,web)["score"]}/100</span></div>' for i,m in enumerate(sorted(ms,key=lambda x:suite.weekly(x,web),reverse=True)[:10],1))}</div><div class=card><h3>⚡ Schnellzugriff</h3><a class=btn href=/suite/promotions>Beförderungen</a> <a class=btn href=/suite/applications>Bewerbungen</a> <a class=btn href=/suite/tasks>Aufgaben</a> <a class=btn href=/suite/audit>Audit Center</a></div></div>'
        ram_text="Nicht verfügbar" if ram_now is None else f"{ram_now:.1f} MB / {runtime_monitor.RAM_LIMIT_MB:.0f} MB Containerlimit" + (f" · Prozessspitze {ram_peak:.1f} MB" if ram_peak is not None else "")
        if ram_trend.get("growth_mb") is None:
            trend_text="Messwerte werden gesammelt"
        else:
            growth=float(ram_trend["growth_mb"])
            trend_text=f"{growth:+.1f} MB in {float(ram_trend.get('window_minutes') or 0):.0f} Min. · {float(ram_trend.get('growth_mb_per_hour') or 0):+.1f} MB/Stunde"
        ram_badge={0:"ok",1:"warn",2:"bad",3:"bad"}.get(ram_level,"warn")
        body+=f'<div class="grid g2" style="margin-top:13px"><div class=card><h3>🧠 RAM-Schutz</h3><div class=row><span>Aktueller Verbrauch</span><b>{suite.esc(ram_text)}</b></div><div class=row><span>Zustand</span><span class="badge {ram_badge}">{["Normal","Warnung","Kritisch","Notfallreserve"][ram_level]}</span></div><div class=row><span>Trend</span><b>{suite.esc(trend_text)}</b></div><a class=btn href=/ultimate>Systemmonitor öffnen</a></div><div class=card><h3>🧭 Tagesprioritäten</h3><div class=row><span>Überfällige Aufgaben</span><b>{len(overdue)}</b></div><div class=row><span>Offene Tickets</span><b>{sum(x.get("status")!="closed" for x in ticks)}</b></div><div class=row><span>Offene Bewerbungen</span><b>{pending}</b></div><div class=row><span>Offene Beförderungen</span><b>{promos}</b></div><div class=row><span>Teamler mit 3+ aktiven Warnungen</span><b>{threes}</b></div></div></div>'
        return suite.page(ctx,"suite","Führungspanel","Aktive Lage, Personal, Warnungen, Tickets, Aufgaben und Änderungen",body)

    @app.get("/suite/team",response_class=suite.HTMLResponse)
    async def team_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);web=webserver;rows=""
        # One request-scoped snapshot; per-member metrics are aggregated in SQLite/one history pass.
        team_members=suite.members(ctx.guild,web)
        member_snapshots=suite.member_rows()
        shift_state=web.load_shift_state()
        shift_member_ids=[str(m.id) for m in team_members]
        if "history" in shift_state:
            credited_totals={}
            selected_members=set(shift_member_ids)
            for entry in shift_state.get("history",[]):
                if isinstance(entry,dict):
                    uid=str(entry.get("mod_id"))
                    if uid in selected_members:
                        credited_totals[uid]=credited_totals.get(uid,0)+web.credited_shift_seconds(entry)
            weekly_totals=web.weekly_history_totals(shift_state.get("history",[]))
            weekly_totals={uid:seconds for uid,seconds in weekly_totals.items() if uid in selected_members}
        else:
            credited_totals=web.shift_total_credited_seconds_by_member(shift_member_ids)
            weekly_totals=web.shift_weekly_totals(shift_member_ids)
        task_totals=suite.db.task_totals_by_assignee(1000,shift_member_ids)
        ticket_totals=suite.db.closed_ticket_totals_by_assignee()
        passed_attempts=suite.db.passed_attempts_by_user(200,shift_member_ids)
        weekly_goal_seconds=max(1,float(suite.setting("weekly_goal_hours",3))*3600)
        team_data=web.load_json(web.DATA_FILE,{})
        for m in team_members:
            s=suite.team_score(m,web,team_data=team_data,shift_state=shift_state,weekly_totals=weekly_totals,
                         task_totals=task_totals,ticket_totals=ticket_totals,passed_attempts=passed_attempts,
                         weekly_goal_seconds=weekly_goal_seconds)
            sm=member_snapshots.get(str(m.id)) or {};cl="ok" if s["score"]>=80 else "warn" if s["score"]>=60 else "bad"
            rows+=f'<tr><td><a href=/suite/member/{m.id}><b>{suite.esc(m.display_name)}</b></a><div class=tiny>{m.id}</div></td><td>{suite.esc(m.top_role.name)}</td><td>{suite.secfmt(suite.total_time(m,web,shift_state,credited_totals))}</td><td>{suite.secfmt(suite.weekly(m,web,shift_state,weekly_totals))}</td><td><span class="badge {cl}">{s["score"]}/100</span></td><td>{min(5,len(suite.warns(m,web,team_data)))}/5</td><td>{suite.esc(sm.get("probation_end") if sm else "—")}</td><td>{"🟢" if str(m.status) in {"online","idle","dnd"} else "⚪"}</td></tr>'
        body=f'<div class=card><input class=input id=tf placeholder="Name oder Discord-ID…" oninput="f(this.value)"><div class=scroll style="margin-top:10px"><table class=table id=tt><thead><tr><th>Teamler</th><th>Position</th><th>Gesamt</th><th>Woche</th><th>Score</th><th>Warnungen</th><th>Probezeit</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table></div></div>'
        return suite.page(ctx,"team","Teamakten","Digitale Personalakte mit Score, Dienstzeit, Warnungen und Probezeit",body,"function f(q){q=q.toLowerCase();document.querySelectorAll('#tt tbody tr').forEach(r=>r.style.display=r.innerText.toLowerCase().includes(q)?'':'none')}")

    @app.get("/suite/member/{member_id}",response_class=suite.HTMLResponse)
    async def member_page(request:Request,member_id:int,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);web=webserver;m=ctx.guild.get_member(member_id)
        if not m or m.bot or m not in suite.members(ctx.guild,web):raise suite.HTTPException(404,"Teammitglied nicht gefunden")
        suite.upsert_member(m);sm=suite.member_row(member_id) or {};td=web.load_json(web.DATA_FILE,{});entry=web.user_entry(td,str(member_id));s=suite.team_score(m,web)
        with suite.cx() as c:ps=[dict(x) for x in c.execute("SELECT * FROM suite_promotions WHERE target_id=? ORDER BY created_at DESC",(str(member_id),)).fetchall()];aud=[dict(x) for x in c.execute("SELECT * FROM suite_audit WHERE target_id=? OR actor_id=? ORDER BY rowid DESC LIMIT 80",(str(member_id),str(member_id))).fetchall()]
        ticks=[x for x in web.pulse_ticket_access.filter_tickets(ctx,suite.db.list_tickets(limit=3000)) if str(x.get("user_id"))==str(member_id) or str(x.get("claimed_by_id"))==str(member_id)];tasks_=suite.db.list_tasks(assignee_id=member_id,limit=1000,include_archived=True);sh=web.load_shifts();hist=[x for x in sh.get("history",[]) if str(x.get("mod_id"))==str(member_id)];last=hist[-1].get("ended_at_iso") if hist else "—"
        try:
            with suite.closing(suite.sqlite3.connect(suite.os.path.join(suite.BASE,"activity_check.db"))) as c, c:act=c.execute("SELECT COUNT(*) FROM responses WHERE user_id=?",(member_id,)).fetchone()[0]
        except Exception:act=0
        tabs=[("o","Übersicht"),("t","Dienstzeit"),("w","Warnungen"),("ti","Tickets"),("ta","Aufgaben"),("n","Notizen"),("p","Beförderungen"),("a","Audit")]
        panes=f'<div>{''.join(f"<button class=btn onclick=tab(\'{k}\')>{v}</button> " for k,v in tabs)}</div><div id=o class=pane style="margin-top:13px"><div class="grid g4"><div class=card><div class=tiny>Eintritt</div><b>{suite.esc(sm.get("joined_at","—"))}</b></div><div class=card><div class=tiny>Position</div><b>{suite.esc(m.top_role.name)}</b></div><div class=card><div class=tiny>Beförderungen</div><b>{sum(x.get("status")=="approved" for x in ps)}</b></div><div class=card><div class=tiny>Degradierungen</div><b>{sum(x.get("action")=="demote" for x in aud)}</b></div><div class=card><div class=tiny>Gesamtzeit</div><b>{suite.secfmt(suite.total_time(m,web))}</b></div><div class=card><div class=tiny>Woche</div><b>{suite.secfmt(suite.weekly(m,web))}</b></div><div class=card><div class=tiny>Letzte Aktivität</div><b>{suite.esc(last)}</b></div><div class=card><div class=tiny>Letzter Login</div><b>{suite.esc(sm.get("last_seen","—"))}</b></div><div class=card><div class=tiny>Letzter Activity Check</div><b>{act} bestätigt</b></div><div class=card><div class=tiny>Interne Bewertung</div><b>{suite.esc(sm.get("internal_rating",80))}/100</b></div><div class=card><div class=tiny>Rangfortschritt</div><b>{suite.rank_progress(m,web)}%</b></div><div class=card><div class=tiny>Team Score</div><b>{s["score"]}/100</b><div class=tiny>Aktivität {s["activity"]} · Zuverlässigkeit {s["reliability"]} · Support {s["support"]} · Disziplin {s["discipline"]}</div></div></div></div><div id=t class=pane style="display:none"><div class=card><div class=metric>{suite.secfmt(suite.total_time(m,web))}</div><div class=muted>Woche {suite.secfmt(suite.weekly(m,web))} · Schichten {len(hist)}</div></div></div><div id=w class=pane style="display:none"><div class=card>{(''.join(f"<div class=row><span>{suite.esc(x.get('id'))} · {suite.esc(x.get('date'))}<br>{suite.esc(x.get('reason'))}</span><span class=badge>{'Aktiv' if x.get('active',True) else 'Zurückgezogen'}</span></div>" for x in entry.get("warns_list",[])) or "Keine Warnungen.") if web.can_see_warnings(ctx.perms,ctx.user.get("id"),member_id) else "🔒 Nur für die Person selbst und Verwarnungsberechtigte sichtbar."}</div></div><div id=ti class=pane style="display:none"><div class=card>{''.join(f"<div class=row><b>{suite.esc(x.get('id'))}</b><span>{suite.esc(x.get('status'))} · {suite.esc(x.get('category'))}</span></div>" for x in ticks) or "Keine Tickets."}</div></div><div id=ta class=pane style="display:none"><div class=card>{''.join(f"<div class=row><a href=/suite/task/{x['id']}><b>{suite.esc(x.get('title'))}</b></a><span>{suite.esc(x.get('status'))}</span></div>" for x in tasks_) or "Keine Aufgaben."}</div></div><div id=n class=pane style="display:none"><div class=card><form method=post action=/suite/member/{member_id}/note><textarea class=ta name=note>{suite.esc(sm.get('notes',''))}</textarea><button class="btn primary">Notiz speichern</button></form></div></div><div id=p class=pane style="display:none"><div class=card>{''.join(f"<div class=row><span>{suite.esc(x.get('current_role'))} → {suite.esc(x.get('target_role'))}</span><b>{suite.esc(x.get('status'))}</b></div>" for x in ps) or "Keine Vorgänge."}</div></div><div id=a class=pane style="display:none"><div class=card>{''.join(f"<div class=event><b>{suite.esc(x.get('action'))}</b> · {suite.esc(x.get('occurred_at'))}<div class=tiny>{suite.esc(x.get('details'))} · {suite.esc(x.get('request_id'))}</div></div>" for x in aud) or "Keine Audits."}</div></div>'
        return suite.page(ctx,"team",f"Teamakte · {m.display_name}","Übersicht · Dienstzeit · Warnungen · Tickets · Aufgaben · Notizen · Beförderungen · Audit",panes,"function tab(x){document.querySelectorAll('.pane').forEach(e=>e.style.display=e.id==x?'block':'none')}")

    @app.post("/suite/member/{member_id}/note")
    async def member_note(request:Request,member_id:int,note:str=suite.Form(...),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        target=ctx.guild.get_member(member_id)
        if not target or target.bot or target not in suite.members(ctx.guild,webserver):
            raise suite.HTTPException(404,"Teammitglied nicht gefunden")
        with suite.cx() as c:c.execute("UPDATE suite_members SET notes=?,last_seen=? WHERE user_id=?",(note[:5000],suite.iso(),str(member_id)))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),member_id,target.display_name,"note_updated","Interne Notiz aktualisiert");return suite.RedirectResponse(f"/suite/member/{member_id}",303)

    preserve_endpoint_names((leadership, team_page, member_page, member_note,), "cogs.pulse_suite", "register_routes")

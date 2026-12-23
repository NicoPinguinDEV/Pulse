"""Dashboard routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
    fmt_dt,
    initials,
    recent_event_title,
)
from pulse_registration_identity import preserve_endpoint_names


def register(card, cctx, e, member_role, pill, work_stats, ws):
    async def dashboard_v5(request: Request, user_session: str = pro.Cookie(None)):
        c=cctx(request,user_session); s=work_stats(c); goal=float(c.config.get("weekly_goal_hours",3.0)); pct=min(100,round(s["weekly"]/(goal*3600)*100)) if goal else 100
        shift=s["current"]; status=shift.get("status") if shift else "offline"; elapsed=ws.shift_elapsed(shift) if shift else 0
        open_t=[t for t in s["tickets"] if t["status"]!="closed"]; overdue=[]; now=ws.now_de()
        for t in s["tasks"]:
            due=pro.parse_due(t.get("due_at"));
            if t.get("status") not in ("done","archived") and due and due < now: overdue.append(t)
        active_people=[]
        ids=c.config.get("team_role_ids",[])
        for uid, sh in ws.load_shifts().get("active_shifts",{}).items():
            m=c.guild.get_member(int(uid)) if str(uid).isdigit() else None
            if m: active_people.append((m,sh))
        active_people.sort(key=lambda x:x[0].display_name.lower())
        notices=pro.db.notifications(c.user["id"],6)
        events=pro.db.events(limit=10)
        recent_html="".join(f'<div class="pulse-row"><div class="pulse-avatar">{e("EV" if ev["actor_name"]=="System" else initials(ev["actor_name"]))}</div><div class="pulse-row-main"><div class="pulse-row-title">{e(recent_event_title(ev.get("event_type")))}</div><div class="pulse-row-meta">{e(ev["actor_name"] or "System")} · {e(fmt_dt(ev["created_at"]))}</div></div></div>' for ev in events)
        duty_html="".join(f'<div class="pulse-row"><div class="flex items-center gap-3 min-w-0"><div class="pulse-avatar">{e(initials(m.display_name))}</div><div class="pulse-row-main"><div class="pulse-row-title truncate">{e(m.display_name)}</div><div class="pulse-row-meta">{e(member_role(m,ids))}</div></div></div><div class="text-right"><div>{pill("Pause" if sh.get("status")=="break" else "Im Dienst", "warn" if sh.get("status")=="break" else "good")}</div><div class="pulse-row-meta pulse-time">{ws.fmt_duration(ws.shift_elapsed(sh))}</div></div></div>' for m,sh in active_people[:10])
        teamdb=ws.load_json(ws.DATA_FILE,{})
        active_warn_total=sum(len(ws.active_warns(v)) for v in teamdb.values() if isinstance(v,dict))
        critical_warn_people=sum(1 for v in teamdb.values() if isinstance(v,dict) and len(ws.active_warns(v)) >=5)
        urgent=""
        if s["apps"]: urgent += f'<a href="/applications" class="pulse-alert"><strong>✎ {s["apps"]} offene Bewerbungen</strong><div class="text-slate-400 mt-1">Bitte zeitnah bearbeiten.</div></a>'
        if critical_warn_people:
            urgent += f'<a href="/warns" class="pulse-alert"><strong>🚨 {critical_warn_people} Teamler bei 5/5 Warnungen</strong><div class="text-slate-400 mt-1">Verwarnungen und Konsequenzen prüfen.</div></a>'
        elif active_warn_total:
            urgent += f'<a href="/warns" class="pulse-alert"><strong>⚠ {active_warn_total} aktive Team-Warnungen</strong><div class="text-slate-400 mt-1">Zur Verwarnungszentrale.</div></a>'
        if open_t: urgent += f'<a href="/tickets" class="pulse-alert"><strong>▣ {len(open_t)} offene Tickets</strong><div class="text-slate-400 mt-1">Dringende Tickets zuerst übernehmen.</div></a>'
        if not urgent: urgent='<div class="pulse-empty">Alles ruhig. Aktuell keine kritischen Vorgänge.</div>'
        n_html="".join(f'<a href="{e(n.get("url") or "/pulse-inbox")}" class="pulse-row"><div class="pulse-avatar">{e((n.get("title") or "?")[:1])}</div><div class="pulse-row-main"><div class="pulse-row-title">{e(n.get("title"))}</div><div class="pulse-row-meta">{e(n.get("body"))}</div></div></a>' for n in notices) or '<div class="pulse-empty">Keine neuen Benachrichtigungen.</div>'
        shift_badge={"online":"Im Dienst","break":"Pause","offline":"Offline"}.get(status,"Offline")
        shift_kind="good" if status=="online" else "warn" if status=="break" else ""
        shift_actions=(f'<form action="/shift/action" method="post" class="flex flex-wrap gap-2"><button name="shift_action" value="break" class="pulse-btn ghost">⏸ Pause</button><button name="shift_action" value="end" class="pulse-btn bad">⏹ Beenden</button></form>' if status=="online" else f'<form action="/shift/action" method="post" class="flex flex-wrap gap-2"><button name="shift_action" value="resume" class="pulse-btn good">▶ Fortsetzen</button><button name="shift_action" value="end" class="pulse-btn bad">⏹ Beenden</button></form>' if status=="break" else '<form action="/shift/action" method="post"><button name="shift_action" value="start" class="pulse-btn primary w-full">▶ Schicht starten</button></form>')
        body=f'''<div class="pulse-topbar"><div class="pulse-brand"><div class="pulse-brand-mark">P</div><div><div class="text-sm font-extrabold">Pulse TeamOS</div><div class="text-[10px] text-slate-400">Teamübersicht · {e(c.guild.name)}</div></div></div><button onclick="pulseTogglePalette(true)" class="pulse-btn ghost hidden sm:inline-flex">⌕ Suchen <span class="pulse-key">Ctrl K</span></button><div class="flex items-center gap-2"><span class="pulse-pill good"><span class="pulse-status-dot bg-emerald-500"></span>System online</span><button onclick="pulseToggleTheme()" class="pulse-icon-btn">◐</button></div></div>
        <section class="pulse-hero"><div class="pulse-hero-grid"><div><div class="pulse-kicker">Willkommen zurück</div><div class="pulse-title">{e(c.user.get("global_name") or c.user.get("username"))}</div><div class="pulse-sub">Dein zentraler Überblick über Team, Support und die wichtigsten offenen Vorgänge.</div><div class="flex flex-wrap gap-2 mt-5"><a href="/team-status" class="pulse-btn" style="background:rgba(255,255,255,.1);color:white;border-color:rgba(255,255,255,.18)">◉ Teamstatus ansehen</a></div></div><div class="pulse-hero-box"><div class="label">DEINE WOCHEN-AKTIVITÄT</div><div class="value">{ws.fmt_duration(s["weekly"])}</div><div class="pulse-progress mt-3" style="background:rgba(255,255,255,.12);border-color:rgba(255,255,255,.15)"><span style="width:{pct}%;background:white"></span></div><div class="text-[10px] mt-2 opacity-75">{pct}% von {goal:g}h Wochenziel</div></div></div></section>
        <div class="pulse-stat-grid" data-pulse-live-region="dashboard-stats"><div class="pulse-stat"><div class="icon">🟢</div><div class="label">Team im Dienst</div><div class="value" data-live="active">{s["active"]}</div></div><div class="pulse-stat"><div class="icon">▣</div><div class="label">Offene Tickets</div><div class="value" data-live="open_tickets">{len(open_t)}</div></div><div class="pulse-stat"><div class="icon">✎</div><div class="label">Bewerbungen</div><div class="value" data-live="applications">{s["apps"]}</div></div><div class="pulse-stat"><div class="icon">☾</div><div class="label">Aktive LOA</div><div class="value" data-live="loas">{s["loas"]}</div></div><div class="pulse-stat"><div class="icon">⚠</div><div class="label">Aktive Verwarnungen</div><div class="value">{active_warn_total}</div></div></div>
        <div class="pulse-grid"><div class="space-y-4"><section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">⏱ Schicht-Steuerung</div><div class="pulse-section-sub">Pausen werden nicht als Arbeitszeit gezählt.</div></div>{pill(shift_badge,shift_kind)}</div><div class="pulse-card-b"><div class="flex items-end justify-between gap-4"><div><div class="text-[10px] text-slate-400">Aktuelle Dauer</div><div id="v5ShiftTimer" class="text-3xl font-extrabold pulse-time mt-1">{ws.fmt_duration(elapsed)}</div></div><div class="text-right"><div class="text-[10px] text-slate-400">Status</div><div class="text-sm font-bold mt-1">{shift_badge}</div></div></div><div class="mt-4">{shift_actions}</div></div></section>{card('Aufmerksamkeit',urgent,'!')}<div data-pulse-live-region="dashboard-duty">{card('Live im Dienst',duty_html or '<div class="pulse-empty">Niemand ist aktuell im Dienst.</div>','◉')}</div></div><div class="space-y-4"><div data-pulse-live-region="dashboard-inbox">{card('Meine Inbox',n_html,'◈')}</div><div data-pulse-live-region="dashboard-activity">{card('Letzte Aktivität',recent_html or '<div class="pulse-empty">Noch keine zentralen Events erfasst.</div>','↯')}</div><section class="pulse-card"><div class="pulse-card-b"><div class="flex items-center justify-between"><div><div class="pulse-section-title">⚡ Schnellaktionen</div><div class="pulse-section-sub">Häufige Aufgaben direkt öffnen.</div></div></div><div class="grid grid-cols-2 gap-2 mt-3"><a href="/tickets" class="pulse-btn ghost">▣ Tickets</a><a href="/applications" class="pulse-btn ghost">✎ Bewerbung</a></div></div></section></div></div>'''
        head=f'''<script>document.addEventListener('DOMContentLoaded',()=>{{const el=document.getElementById('v5ShiftTimer');const base={elapsed};const running={str(status=='online').lower()};const t0=Date.now();function x(){{let s=base+(running?Math.floor((Date.now()-t0)/1000):0);el.textContent=Math.floor(s/3600)+'h '+Math.floor((s%3600)/60)+'m';}}x();if(running)setInterval(x,1000);}});</script>'''
        return pro.render_pro_page(ws,'Übersicht',c,'dashboard',body,head)

    # ---------------- Inbox ----------------
    async def inbox_v5(request: Request, user_session: str=pro.Cookie(None)):
        import pulse_notify_prefs as np  # U-11: grouping and personal settings
        c=cctx(request,user_session); notices=pro.db.notifications(c.user['id'],120)
        unread=sum(1 for n in notices if not n.get('read_at'))
        groups={}
        for n in notices: n['_cat']=np.category_for(n.get('url'),n.get('title')); groups.setdefault(n['_cat'],[0,0]); groups[n['_cat']][0]+=1; groups[n['_cat']][1]+=int(not n.get('read_at'))
        labels=dict({k:v[0] for k,v in np.CATEGORIES.items()},system='⚙️ System')
        selected=request.query_params.get('cat') or ''
        if selected not in labels: selected=''
        chips=''.join(f'<a href="/pulse-inbox{"?cat="+k if k else ""}" class="pulse-pill {"good" if k==selected else ""}"{" aria-current=\"page\"" if k==selected else ""}>{e(lbl)}{(" · "+str(cnt)) if cnt else ""}</a>' for k,lbl,cnt in [('', 'Alle', unread)]+[(k,labels[k],groups[k][1]) for k in labels if k in groups])
        prefs=np.load(c.user['id'])
        hours=lambda name,val:f'<select name="{name}" class="pulse-input" style="width:auto;min-width:6.5rem" aria-label="{"Ruhezeit von" if name=="quiet_from" else "Ruhezeit bis"}"><option value="">–</option>'+''.join(f'<option value="{h}"{" selected" if val==h else ""}>{h:02d}:00</option>' for h in range(24))+'</select>'
        mute_boxes=''.join(f'<label class="flex items-center gap-2 text-xs"><input type="checkbox" name="show" value="{k}"{"" if k in prefs["muted"] else " checked"}> {e(lbl)}</label>' for k,(lbl,_w) in np.CATEGORIES.items())
        settings_html=(f'<form method="post" action="/pulse-inbox/settings" class="space-y-3"><div class="text-xs text-slate-400">Abgewählte Bereiche landen still als „gelesen“ in der Inbox. System-Hinweise kommen immer.</div>'
                       f'<div class="grid sm:grid-cols-2 gap-2">{mute_boxes}</div>'
                       f'<label class="flex items-center gap-2 text-xs"><input type="checkbox" name="dm" value="1"{" checked" if prefs["dm"] else ""}> Zusätzlich als Discord-DM</label>'
                       f'<div class="flex flex-wrap items-center gap-2 text-xs"><span>Ruhezeit (keine DMs):</span>{hours("quiet_from",prefs["quiet_from"])}<span>bis</span>{hours("quiet_to",prefs["quiet_to"])}</div>'
                       f'<button class="pulse-btn ghost" type="submit">Einstellungen speichern</button></form>')
        if c.perms.get('is_admin'):  # BOT-12: server-wide quiet time for reminder DMs
            sq=np.server_quiet()
            settings_html+=(f'<form method="post" action="/pulse-inbox/server-quiet" class="space-y-2 mt-5 pt-4" style="border-top:1px solid var(--border)">'
                            f'<div class="pulse-section-title">🌙 Server-Ruhezeit für Erinnerungs-DMs</div>'
                            f'<div class="text-xs text-slate-400">Gilt für alle: DMs warten in dieser Zeit und kommen danach gebündelt. „–“ bei beiden = keine Server-Ruhezeit. Warnungen sind keine Erinnerungen und kommen sofort.</div>'
                            f'<div class="flex flex-wrap items-center gap-2 text-xs"><span>Von</span>{hours("quiet_from",sq["quiet_from"])}<span>bis</span>{hours("quiet_to",sq["quiet_to"])}</div>'
                            f'<button class="pulse-btn ghost" type="submit">Server-Ruhezeit speichern</button></form>')
        if selected: notices=[n for n in notices if n['_cat']==selected]
        def notice_row(n):
            action = '' if n.get('read_at') else f'<form action="/pulse-inbox/read/{e(n.get("id"))}" method="post"><button title="Als gelesen markieren" class="pulse-icon-btn">✓</button></form>'
            return f'<div class="pulse-row"><a href="{e(n.get("url") or "/pulse-inbox")}" class="flex items-center gap-3 min-w-0 flex-1"><div class="pulse-avatar">{e((n.get("title") or "?")[:1])}</div><div class="pulse-row-main"><div class="pulse-row-title">{e(n.get("title"))}</div><div class="pulse-row-meta">{e(n.get("body"))} · {e(pro.fmt_dt(n.get("created_at")))}</div></div>{pill("Neu", "bad") if not n.get("read_at") else pill("Gelesen")}</a>{action}</div>'
        feed=''.join(notice_row(n) for n in notices)
        return pro.render_pro_page(ws,'Pulse Inbox',c,'inbox',f'''<div class="pulse-topbar"><div><div class="pulse-section-title">◈ Pulse Inbox</div><div class="pulse-section-sub">Zentrale Benachrichtigungen für deinen Arbeitsalltag.</div></div><div class="flex items-center gap-2"><span class="pulse-pill {'bad' if unread else 'good'}">{unread} ungelesen</span><form action="/pulse-inbox/read" method="post"><button class="pulse-btn ghost">✓ Alle lesen</button></form></div></div><section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">Deine Nachrichten</div><div class="pulse-section-sub">Neue Ereignisse, Erinnerungen und Aufgaben.</div></div></div><div class="pulse-card-b space-y-2"><nav class="flex flex-wrap gap-2 mb-3" aria-label="Nach Bereich filtern">{chips}</nav>{feed or ws.empty_state('Postfach ist leer.' if not selected else 'In diesem Bereich gibt es nichts.','📭')}</div></section><section class="pulse-card mt-4"><div class="pulse-card-h"><div><div class="pulse-section-title">⚙ Benachrichtigungen einstellen</div><div class="pulse-section-sub">Welche Bereiche, ob als Discord-DM und wann Ruhe ist.</div></div></div><div class="pulse-card-b">{settings_html}</div></section>''')

    async def inbox_server_quiet(request: Request, user_session: str=pro.Cookie(None)):
        import pulse_notify_prefs as np  # BOT-12
        c=cctx(request,user_session,perm=None,admin=True); form=await request.form()
        value=np.save_server_quiet(form.get('quiet_from'),form.get('quiet_to'))
        text=f"{value['quiet_from']:02d}–{value['quiet_to']:02d} Uhr" if value['quiet_from'] is not None else 'keine'
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Server-Ruhezeit geändert',text)
        return ws.back('/pulse-inbox',f'Server-Ruhezeit gespeichert: {text}.')

    async def inbox_settings(request: Request, user_session: str=pro.Cookie(None)):
        import pulse_notify_prefs as np  # U-11
        c=cctx(request,user_session); form=await request.form(); shown=set(form.getlist('show'))
        np.save(c.user['id'],{'muted':[k for k in np.CATEGORIES if k not in shown],'dm':form.get('dm')=='1','quiet_from':form.get('quiet_from'),'quiet_to':form.get('quiet_to')})
        return ws.back('/pulse-inbox','Benachrichtigungs-Einstellungen gespeichert.')

    async def inbox_read_all(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); pro.db.mark_notifications_read(c.user['id']); return ws.back('/pulse-inbox','Benachrichtigungen als gelesen markiert.')

    async def inbox_read_one(request: Request, nid: str, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); pro.db.mark_notifications_read(c.user['id'], nid); return ws.back('/pulse-inbox','Benachrichtigung als gelesen markiert.')

    # ---------------- Team status ----------------

    preserve_endpoint_names((dashboard_v5, inbox_v5, inbox_server_quiet, inbox_settings, inbox_read_all, inbox_read_one,), "pulse_pro")
    return (dashboard_v5, inbox_read_all, inbox_read_one, inbox_server_quiet, inbox_settings, inbox_v5,)

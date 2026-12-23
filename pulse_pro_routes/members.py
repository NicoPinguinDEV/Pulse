"""Members routes for pulse_pro."""

from pulse_pro import (
    Cookie,
    HTTPException,
    Request,
    credited_shift_seconds,
    db,
    fmt_dt,
    needs_duration_confirmation,
    render_pro_page,
)
from pulse_registration_identity import preserve_endpoint_names


def register(can_see_member_notes, can_see_member_warnings, card, cctx, e, member_role, pill, ws):
    async def member_v5(request: Request, user_id: int, user_session: str=Cookie(None)):
        c=cctx(request,user_session)
        target=c.guild.get_member(user_id)
        if not target or target.bot:
            raise HTTPException(404,'Teammitglied nicht gefunden.')
        ids=c.config.get('team_role_ids',[])
        if ids and not any(r.id in ids for r in target.roles) and target.id != c.user['id']:
            raise HTTPException(404,'Teammitglied nicht gefunden.')

        teamdb=ws.load_json(ws.DATA_FILE,{})
        entry=teamdb.setdefault(str(target.id),{})
        ws.user_entry(teamdb,str(target.id))
        ws.normalize_warns(entry)
        if not isinstance(teamdb.get(str(target.id)),dict):
            teamdb[str(target.id)]={}
            entry=teamdb[str(target.id)]
        warns=entry.get('warns_list',[]) or []
        active_warns=ws.active_warns(entry)
        revoked_warns=[w for w in warns if w not in active_warns]

        shifts=ws.load_shifts()
        hist=[h for h in shifts.get('history',[]) if str(h.get('mod_id'))==str(target.id)]
        active=shifts.get('active_shifts',{}).get(str(target.id))
        weekly=ws.calculate_weekly_seconds(str(target.id),shifts.get('history',[]),shifts.get('active_shifts',{}))

        is_own_profile = str(c.user.get('id')) == str(target.id)
        can_see_shift_notes = bool(is_own_profile or c.perms.get('can_promote') or c.perms.get('is_admin'))
        shift_note_rows = db.list_shift_notes(c.guild.id, target.id, limit=10) if can_see_shift_notes else []
        shift_note_items = ''.join(
            f'<div class="pulse-row items-start"><div class="pulse-row-main">'
            f'<div class="pulse-row-meta">{e(str(item.get("created_at") or "—"))}</div>'
            f'<div class="text-sm whitespace-pre-wrap">{e(str(item.get("note") or ""))}</div>'
            f'</div></div>'
            for item in shift_note_rows
        )
        if is_own_profile and (c.perms.get('can_add_notes') or c.perms.get('is_admin')):
            if isinstance(active, dict) and active.get('started_at_iso'):
                shift_note_form = (
                    '<form action="/shift/notes" method="post" class="space-y-2">'
                    '<textarea name="note" required maxlength="1000" class="pulse-input pulse-textarea" '
                    'placeholder="Was ist während deiner Schicht passiert?"></textarea>'
                    '<button class="pulse-btn primary">Schichtnotiz speichern</button></form>'
                )
            else:
                shift_note_form = '<div class="pulse-empty">Starte deine Schicht, um eine Notiz hinzuzufügen.</div>'
        elif is_own_profile:
            shift_note_form = '<div class="pulse-empty">Dir fehlt die Berechtigung zum Erstellen von Schichtnotizen.</div>'
        else:
            shift_note_form = ''
        shift_note_section = (
            f'<section class="pulse-card mt-4" id="shift-notes"><div class="pulse-card-h">'
            f'<div><div class="pulse-section-title">🗒 Schichtnotizen</div>'
            f'<div class="pulse-section-sub">Eigene Einträge und freigegebene Leitungsansichten.</div></div></div>'
            f'<div class="pulse-card-b space-y-3">{shift_note_form}'
            f'{shift_note_items or "<div class=pulse-empty>Noch keine Schichtnotizen.</div>"}</div></section>'
        ) if can_see_shift_notes else ''

        tickets=ws.pulse_ticket_access.filter_tickets(c,[t for t in db.list_tickets(limit=2000) if str(t.get('user_id'))==str(target.id) or str(t.get('claimed_by_id'))==str(target.id)])  # AC-07: only tickets the viewer may see
        tasks=[t for t in db.list_tasks(limit=2000,include_archived=True) if str(t.get('assignee_id'))==str(target.id) or str(t.get('creator_id'))==str(target.id)]
        evs=[x for x in db.events(limit=2000) if str(x.get('actor_id'))==str(target.id) or (x.get('target_type')=='user' and str(x.get('target_id'))==str(target.id))][:40]
        role=member_role(target,ids)
        role_color=f'#{max([r for r in target.roles if r.id in ids],key=lambda r:r.position).color.value:06x}' if any(r.id in ids for r in target.roles) else '#B94732'
        avatar=f'https://cdn.discordapp.com/avatars/{target.id}/{target.avatar.key}.png' if target.avatar else 'https://cdn.discordapp.com/embed/avatars/0.png'

        def warning_row(w, active=True):
            proof=ws.safe_url(w.get('proof')) if active else ws.safe_url(w.get('proof'))
            proof_html=f'<a href="{e(proof)}" target="_blank" rel="noopener noreferrer" class="text-[10px] text-indigo-500 hover:underline">🔗 Beweis</a>' if proof else ''
            expired=bool(w.get("expired_at")) or ws.warning_is_expired(w)
            state=pill('Aktiv','warn') if active else (pill('Abgelaufen','good') if expired else pill('Zurückgezogen','good'))
            action_html=''
            if active and c.perms.get('can_manage_team_warnings'):
                action_html=f'''<form action="/action" method="post" class="mt-2 flex flex-wrap gap-2" onsubmit="return confirm('Diese Verwarnung wirklich zurückziehen?');">
                    <input type="hidden" name="action" value="remove_warn">
                    <input type="hidden" name="user_id" value="{target.id}">
                    <input type="hidden" name="warn_id" value="{e(w.get('id'))}">
                    <input type="hidden" name="redirect_to_member" value="1">
                    <input name="warn_revoke_reason" maxlength="500" required class="pulse-input flex-1 min-w-[180px]" placeholder="Pflicht: Rücknahmegrund">
                    <button class="pulse-btn bad">↩ Zurückziehen</button>
                </form>'''
            revoked_meta=''
            if not active:
                revoked_meta=f'<div class="text-[10px] text-slate-400 mt-2">↩ {e(w.get("revoked_at") or "N/A")} · von {e(w.get("revoked_by") or "Team")} · {e(w.get("revoked_reason") or "Kein Grund")}</div>'
            expiry_label=''
            if w.get("expires_at"):
                try:
                    expiry_label=' · gültig bis '+ws.parse_dt(str(w.get("expires_at"))).strftime("%d.%m.%Y %H:%M")
                except Exception:
                    expiry_label=' · Ablauf: '+str(w.get("expires_at"))
            return f'''<article class="pulse-row items-start"><div class="pulse-avatar">⚠</div><div class="pulse-row-main"><div class="flex items-center gap-2 flex-wrap"><div class="pulse-row-title">{e(w.get("reason") or w.get("grund") or "Verwarnung")}</div>{state}</div><div class="pulse-row-meta">{e(w.get("date") or "—")} · ausgestellt von {e(w.get("by") or "Team")} · ID {e(w.get("id") or "—")}{e(expiry_label)}</div>{proof_html}{revoked_meta}{action_html}</div></article>'''

        active_html=''.join(warning_row(w,True) for w in reversed(active_warns))
        revoked_html=''.join(warning_row(w,False) for w in reversed(revoked_warns[-12:]))

        role_health=ws.warning_role_health(c.guild,c.config)
        role_bad=sum(1 for x in role_health if not x['ok'])
        role_pills=''.join(
            f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">Warn {x["level"]} · {e(x["role"].name if x["role"] else "Nicht gefunden")}</div><div class="pulse-row-meta">ID {x["id"]} · {e(x["detail"])}</div></div>{pill("Bereit","good") if x["ok"] else pill("Prüfen","bad")}</div>'
            for x in role_health
        )

        note_html=''.join(f'<div class="pulse-row"><div class="pulse-row-main"><div class="text-[11px] whitespace-pre-wrap">{e(str(n))}</div></div></div>' for n in entry.get('notes',[])[-8:][::-1])
        task_html=''.join(f'<a href="/tasks" class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(t["title"])}</div><div class="pulse-row-meta">{e(t.get("status"))} · {e(t.get("assignee_name") or "Niemand")}</div></div>{pill(t.get("priority","normal"))}</a>' for t in tasks[:10])
        priority_labels={'urgent':'Dringend','high':'Hoch','normal':'Normal','low':'Niedrig'}
        ticket_rows=[]
        for t in tickets[:10]:
            tid=e(str(t.get('id',''))); category=e(str(t.get('category',''))); status_txt=e(str(t.get('status',''))); opened=e(str(t.get('opened_at','')))
            prio=t.get('priority','normal'); prio_text=priority_labels.get(prio,str(prio)); prio_kind='warn' if prio in ('high','urgent') else ''
            ticket_rows.append(f'<a href="/ticket/{tid}" class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{tid} · {category}</div><div class="pulse-row-meta">{status_txt} · {opened}</div></div>{pill(prio_text,prio_kind)}</a>')
        ticket_html=''.join(ticket_rows)
        event_html=''.join(f'<div class="pulse-row"><div class="pulse-avatar">↯</div><div class="pulse-row-main"><div class="pulse-row-title">{e(x.get("event_type"))}</div><div class="pulse-row-meta">{e(x.get("actor_name") or "System")} · {e(fmt_dt(x.get("created_at")))}</div></div></div>' for x in evs)

        quick=''
        if c.perms.get('can_manage_team_warnings'):
            quick += f'''<form action="/action" method="post" class="pulse-card p-4 space-y-2">
                <div class="pulse-section-title">⚠ Neue Verwarnung</div>
                <input type="hidden" name="action" value="warn_with_proof"><input type="hidden" name="user_id" value="{target.id}"><input type="hidden" name="redirect_to_member" value="1">
                <input name="warn_reason" required maxlength="500" class="pulse-input" placeholder="Warn-Grund">
                <label class="pulse-section-sub">Gültigkeit der Warnung (Tage)<input type="number" name="warn_duration_days" min="1" max="365" value="7" required class="pulse-input w-full" style="margin-top:6px"></label>
                <input name="warn_proof" maxlength="1000" class="pulse-input" placeholder="Beweis / Link (optional)">
                <button class="pulse-btn bad w-full">Verwarnung ausstellen</button>
            </form>'''
        if c.perms.get('can_add_notes') or c.perms.get('is_admin'):
            quick += f'''<form action="/action" method="post" class="pulse-card p-4 space-y-2">
                <div class="pulse-section-title">📝 Teamnotiz</div>
                <input type="hidden" name="action" value="add_note"><input type="hidden" name="user_id" value="{target.id}"><input type="hidden" name="redirect_to_member" value="1">
                <textarea name="note_text" required maxlength="1000" class="pulse-input pulse-textarea" placeholder="Interne Teamnotiz…"></textarea>
                <button class="pulse-btn ghost w-full">Notiz speichern</button>
            </form>'''

        actions_html = ''
        if c.perms.get('can_promote') or c.perms.get('is_admin'):
            actor_idx = ws.team_rank(c.member, ids) if c.member else -1
            target_idx = ws.team_rank(target, ids)
            can_manage_target = c.perms.get('is_admin') or actor_idx > target_idx
            if can_manage_target and target.id != c.user['id'] and target.id != c.guild.owner_id:
                actions_html = f'''
        <section class="pulse-card mb-4">
          <div class="pulse-card-h">
            <div><div class="pulse-section-title">⚙ Team-Aktionen</div><div class="pulse-section-sub">Beförderung, Degradierung, Rollenverwaltung und Team-Entfernung.</div></div>
            <span class="pulse-pill good">Führung</span>
          </div>
          <div class="pulse-card-b space-y-4">
            <div>
              <div class="pulse-section-sub" style="margin-bottom:7px">Team-Rang</div>
              <form action="/action" method="post" class="flex flex-wrap gap-2 items-center">
                <input type="hidden" name="user_id" value="{target.id}">
                <input type="hidden" name="redirect_to_member" value="1">
                <input type="text" name="action_reason" maxlength="500" required class="pulse-input flex-1 min-w-[260px]" placeholder="Pflicht: Grund für Beförderung / Degradierung">
                <select name="probation_days" class="pulse-input" aria-label="Probezeit (nur bei Beförderung)"><option value="">Probezeit wählen</option><option value="3">3 Tage Probezeit</option><option value="7">7 Tage Probezeit</option></select>
                <button name="action" value="promote" class="pulse-btn good" onclick="this.form.querySelector('[name=probation_days]').required=true; return confirm('Wirklich befördern?')">⬆️ Befördern</button>
                <button name="action" value="demote" class="pulse-btn ghost" onclick="this.form.querySelector('[name=probation_days]').required=false; return confirm('Wirklich degradieren?')">⬇️ Degradieren</button>
              </form>
            </div>
            <div class="flex flex-wrap gap-2">
              <a href="/team/{target.id}/roles" class="pulse-btn primary">⚙️ Rollen ändern</a>
              <form action="/action" method="post" class="flex flex-wrap gap-2 items-center" onsubmit="return confirm('Möchtest du dieses Mitglied wirklich aus dem BOCHUM-RP-Team entfernen?\n\nEs werden die Teamrollen und übrigen entfernbaren Rollen entfernt. Die Bürgerrolle und Ex-Teamler-Rolle bleiben erhalten.\n\nDas Mitglied bleibt weiterhin auf dem Discord-Server.')">
                <input type="hidden" name="action" value="team_kick">
                <input type="hidden" name="user_id" value="{target.id}">
                <input type="hidden" name="redirect_to_member" value="0">
                <input type="text" name="action_reason" maxlength="500" required class="pulse-input min-w-[260px]" placeholder="Pflicht: Grund für die Team-Entfernung">
                <button class="pulse-btn bad">🚪 Aus dem Team entfernen</button>
              </form>
            </div>
          </div>
        </section>
        '''
        # E-2: automatically closed shifts count 0 h until a higher-ranked leader confirms the real duration.
        can_confirm_shift=(target.id!=int(c.user['id']) and bool(c.perms.get('is_admin') or
                           (c.perms.get('can_promote') and c.member and ws.team_rank(c.member,ids)>ws.team_rank(target,ids))))
        max_minutes=int(ws.MAX_CONFIRMED_SHIFT_HOURS*60)
        shift_rows=[]
        for ev in reversed([h for h in hist if h.get('auto_closed')][-12:]):
            closed_at=e(str(ev.get('ended_at_iso') or ev.get('date') or 'Zeit unbekannt'))
            if ev.get('duration_confirmed'):
                who=e(str(ev.get('duration_confirmed_by_name') or ev.get('duration_confirmed_by') or 'Führungskraft'))
                shift_rows.append(f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">✅ Bestätigt · {closed_at}</div>'
                                  f'<div class="pulse-row-meta">{ws.fmt_duration(credited_shift_seconds(ev))} angerechnet · {who} · {e(str(ev.get("duration_confirmed_at") or ""))}</div>'
                                  f'<div class="pulse-row-meta">{e(str(ev.get("duration_confirmation_reason") or ""))}</div></div></div>')
                continue
            if not needs_duration_confirmation(ev):
                continue
            measured=f' · gemessen {ws.fmt_duration(int(ev.get("measured_seconds") or 0))}' if ev.get('measured_seconds') else ''
            title=f'<div class="pulse-row-title">⏳ Unbestätigte automatische Beendigung · {closed_at}</div>'
            if can_confirm_shift:
                ev_id=e(str(ev.get('shift_event_id') or ws.shift_event_id(target.id,ev.get('started_at_iso'))))
                shift_rows.append(f'<form action="/shift/history/confirm-duration" method="post" class="pulse-row items-start flex-col gap-2">'
                                  f'<div class="pulse-row-main">{title}<div class="pulse-row-meta">Derzeit 0 h angerechnet{measured} · höchstens {max_minutes//60} h {max_minutes%60:02d} min bestätigbar.</div></div>'
                                  f'<input type="hidden" name="target_user_id" value="{target.id}"><input type="hidden" name="shift_event_id" value="{ev_id}">'
                                  f'<label class="w-full text-xs">Tatsächliche Dauer in Minuten (0–{max_minutes})<input class="pulse-input mt-1" type="number" name="duration_minutes" min="0" max="{max_minutes}" required></label>'
                                  f'<label class="w-full text-xs">Pflichtgrund / Nachweis<input class="pulse-input mt-1" name="reason" maxlength="500" minlength="5" required placeholder="z. B. Schichtende anhand des Logs bestätigt"></label>'
                                  f'<button class="pulse-btn primary self-start">Dauer bestätigen</button></form>')
            else:
                shift_rows.append(f'<div class="pulse-row"><div class="pulse-row-main">{title}<div class="pulse-row-meta">0 h angerechnet{measured}; Bestätigung durch eine höherrangige Führungskraft ausstehend.</div></div></div>')
        shift_confirmation_html=(f'<section class="pulse-card mt-4" id="shift-history"><div class="pulse-card-h"><div><div class="pulse-section-title">⏱ Automatisch beendete Schichten</div>'
                                 f'<div class="pulse-section-sub">Unbestätigte Schichten zählen 0 Stunden. Jede Bestätigung wird mit Person, Zeitpunkt und Pflichtgrund protokolliert.</div></div></div>'
                                 f'<div class="pulse-card-b space-y-2">{"".join(shift_rows)}</div></section>') if shift_rows else ''
        status='Im Dienst' if active and active.get('status')=='online' else 'Pause' if active else 'Offline'
        status_kind='good' if active and active.get('status')=='online' else 'warn' if active else ''
        # D-08 / E-3: warnings only for the person themself and can_warn; notes only for can_add_notes and leadership.
        can_see_warns=can_see_member_warnings(c,target.id)
        can_see_notes=can_see_member_notes(c)
        hidden='<div class="pulse-empty">🔒 Nur für die Person selbst und Berechtigte sichtbar.</div>'
        if not can_see_warns:
            active_html=revoked_html=''; active_warns=revoked_warns=[]
        if not can_see_notes:
            note_html=''
        warn_count=f'{len(active_warns)}/5' if can_see_warns else '—'
        revoked_count=str(len(revoked_warns)) if can_see_warns else '—'
        body=f'''<div class="pulse-topbar"><div><a href="/team" class="pulse-btn ghost">← Team</a><a href="/warns" class="pulse-btn ghost ml-2">⚠ Warnzentrale</a>{'<a href="/team/planung" class="pulse-btn ghost ml-2">🗓 Teamplanung</a>' if (c.perms.get('is_admin') or c.perms.get('can_promote')) else ''}</div><div class="flex items-center gap-2">{pill(status,status_kind)}</div></div>
        <section class="pulse-hero"><div class="flex flex-col md:flex-row md:items-center gap-5"><img src="{avatar}" class="w-16 h-16 rounded-2xl border border-white/20" alt=""><div class="flex-1"><div class="pulse-kicker">Teamakte</div><div class="pulse-title">{e(target.display_name)}</div><div class="pulse-sub">{e(role)} · Discord ID {e(target.id)} · 🗓️ Team seit {e(ws.team_since_for(target, entry))}</div></div><div class="pulse-hero-box min-w-[220px]"><div class="label">WOCHENAKTIVITÄT</div><div class="value">{ws.fmt_duration(weekly)}</div><div class="pulse-progress mt-3" style="background:rgba(255,255,255,.12);border-color:rgba(255,255,255,.15)"><span style="width:{min(100,round(weekly/(max(0.5,float(c.config.get('weekly_goal_hours',3)))*3600)*100))}%;background:white"></span></div></div></div></section>
        <div class="pulse-stat-grid"><div class="pulse-stat"><div class="icon">⚠</div><div class="label">Aktive Warnungen</div><div class="value">{warn_count}</div></div><div class="pulse-stat"><div class="icon">↩</div><div class="label">Zurückgezogen</div><div class="value">{revoked_count}</div></div><div class="pulse-stat"><div class="icon">⏱</div><div class="label">Schichten</div><div class="value">{len(hist)}</div></div><div class="pulse-stat"><div class="icon">🎫</div><div class="label">Tickets</div><div class="value">{len(tickets)}</div></div></div>
        {actions_html}
        <div class="pulse-grid"><div class="space-y-4">{card("Aktive Verwarnungen",(active_html or '<div class="pulse-empty">Keine aktiven Verwarnungen.</div>') if can_see_warns else hidden,'⚠')}{card("Warn-Historie",(revoked_html or '<div class="pulse-empty">Keine zurückgezogenen Warnungen.</div>') if can_see_warns else hidden,'↩')}{card("Notizen",(note_html or '<div class="pulse-empty">Keine Notizen.</div>') if can_see_notes else hidden,'📝')}{card("Aktivität",event_html or '<div class="pulse-empty">Noch keine zentralen Events.</div>','↯')}</div><div class="space-y-4">{card("Warnrollen-Status",role_pills,'⚙')}{card("Tickets",ticket_html or '<div class="pulse-empty">Keine Tickets.</div>','🎫')}{quick}</div></div>'''
        # U-10: everything chronologically in one place; E-3 is applied inside pulse_timeline.build as well.
        import pulse_timeline
        # Events by the person and about them (team protection uses 'team_member', the suite audit 'suite').
        all_events=[x for x in db.events(limit=2000) if str(x.get('actor_id'))==str(target.id) or (x.get('target_type') in ('user','team_member','suite') and str(x.get('target_id'))==str(target.id))]
        timeline=pulse_timeline.build(warns=warns,shifts=hist,tickets=tickets,tasks=tasks,events=all_events,notes=entry.get('notes',[]),
                                      show_warns=can_see_warns,show_notes=can_see_notes,user_id=target.id)
        import pulse_teamakte_pages  # Audit #71/#75/#76: 360° overview, goals, promotion package
        body+=pulse_teamakte_pages.member_section(ws,c,target,entry,active_warns)
        body+=shift_note_section
        body+=shift_confirmation_html
        body+=f'<section class="pulse-card mt-4" id="zeitleiste"><div class="pulse-card-h"><div><div class="pulse-section-title">🕓 Zeitleiste</div><div class="pulse-section-sub">Warnungen, Schichten, Tickets, Aufgaben, Ereignisse und Notizen – neueste zuerst.</div></div></div><div class="pulse-card-b">{pulse_timeline.render(timeline,f"/member/{target.id}",request.query_params.get("tl",""),ws.time_tag)}</div></section>'
        return render_pro_page(ws,f'Teamakte · {target.display_name}',c,'team',body)

    preserve_endpoint_names((member_v5,), "pulse_pro")
    return (member_v5,)

"""Reports routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
    credited_shift_seconds,
    fmt_dt,
)
from pulse_registration_identity import preserve_endpoint_names


def register(card, cctx, e, pill, ws):
    async def ticket_detail_v5(request: Request, ticket_id: str, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm='can_manage_tickets'); t=pro.db.get_ticket(ticket_id=ticket_id)
        if not ws.pulse_ticket_access.can_access_ticket(c,t): raise pro.HTTPException(404,'Ticket nicht gefunden.')
        evs=pro.db.ticket_events(ticket_id,150)
        history=''.join(f'<div class="pulse-row"><div class="pulse-avatar">↯</div><div class="pulse-row-main"><div class="pulse-row-title">{e(x["event_type"])}</div><div class="pulse-row-meta">{e(x["actor_name"])} · {e(fmt_dt(x["created_at"]))}</div><div class="text-[11px] text-slate-500 mt-1">{e(x.get("details"))}</div></div></div>' for x in evs)
        transcript=f'<a href="/ticket/transcript/{pro.quote(pro.os.path.basename(t.get("transcript_path") or ""))}" class="pulse-btn ghost">Transcript öffnen</a>' if t.get('transcript_path') else '<span class="pulse-pill">Kein Transcript</span>'
        body=f'<div class="pulse-topbar"><div><a href="/tickets" class="pulse-btn ghost">← Tickets</a></div>{pill("Geschlossen","good") if t.get("status")=="closed" else pill("Offen","warn")}</div><section class="pulse-card"><div class="pulse-card-b"><div class="flex flex-wrap items-start justify-between gap-4"><div><div class="pulse-kicker">Ticket</div><div class="text-2xl font-extrabold mt-1">{e(t["id"])}</div><div class="text-xs text-slate-500 mt-1">{e(t["user_name"])} · {e(t["category"])}</div></div><div class="flex gap-2"><a href="/ticket/{pro.quote(str(t["id"]))}/summary" class="pulse-btn ghost">🧾 Übergabe-Zusammenfassung</a>{transcript}</div></div><div class="grid md:grid-cols-4 gap-3 mt-5"><div class="pulse-stat"><div class="label">Priorität</div><div class="value text-base">{e(t.get("priority"))}</div></div><div class="pulse-stat"><div class="label">Bearbeiter</div><div class="value text-base">{e(t.get("claimed_by_name") or "Niemand")}</div></div><div class="pulse-stat"><div class="label">Bewertung</div><div class="value text-base">{e(str(t.get("rating") or "—"))} ⭐</div></div><div class="pulse-stat"><div class="label">Schließgrund</div><div class="value text-base">{e(t.get("close_reason") or "—")}</div></div></div></div></section>{card("Ticket-Verlauf",history or '<div class="pulse-empty">Noch keine Events.</div>','↯')}'
        return pro.render_pro_page(ws,f'Ticket · {ticket_id}',c,'tickets',body)

    async def ticket_summary_v5(request: Request, ticket_id: str, user_session: str=pro.Cookie(None)):
        # #134: the same local summary as /ticket zusammenfassung – live channel for open tickets, transcript for closed ones.
        import pulse_summaries
        import pulse_ticket_extras
        c=cctx(request,user_session,perm='can_manage_tickets'); t=pro.db.get_ticket(ticket_id=ticket_id)
        if not ws.pulse_ticket_access.can_access_ticket(c,t): raise pro.HTTPException(404,'Ticket nicht gefunden.')
        messages, source, problem = [], 'Discord-Verlauf', ''
        bot=getattr(request.app.state,'bot',None); guild=bot.get_guild(ws.GUILD_ID) if bot else None
        channel=guild.get_channel(int(t['channel_id'])) if guild and str(t.get('channel_id') or '').isdigit() else None
        if t.get('status')!='closed' and channel is not None:
            try:
                messages=await pulse_summaries.channel_messages(channel)
            except Exception as exc:
                problem=f'Der Kanalverlauf konnte nicht gelesen werden ({type(exc).__name__}).'
        elif t.get('transcript_path'):
            source='Archiviertes Transkript'
            messages=pulse_summaries.parse_transcript(pulse_ticket_extras._read_candidate_transcript(pro.os.path.basename(str(t.get('transcript_path')))))
            if not messages: problem='Das Transkript ist nicht lesbar, zu groß oder leer.'
        else:
            problem='Für dieses Ticket ist weder ein erreichbarer Kanal noch ein Transkript vorhanden.'
        summary=pulse_summaries.summarize_ticket(messages,ticket=t,events=pro.db.ticket_events(ticket_id,50),source=source)
        inner=(f'<div class="pulse-empty">{e(problem)}</div>' if problem else '')+pulse_summaries.ticket_summary_html(summary)
        body=f'<div class="pulse-topbar"><div><a href="/ticket/{pro.quote(str(t["id"]))}" class="pulse-btn ghost">← Ticket {e(t["id"])}</a></div>{pill("Geschlossen","good") if t.get("status")=="closed" else pill("Offen","warn")}</div>{card("Übergabe-Zusammenfassung",inner,"🧾")}'
        return pro.render_pro_page(ws,f'Ticket · {ticket_id} · Zusammenfassung',c,'tickets',body)

    async def meetings_history_v5(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); items=pro.db.meeting_history(150)
        rows=''.join(f'<article class="pulse-row"><div class="pulse-avatar">◫</div><div class="pulse-row-main"><div class="pulse-row-title">{e(x["title"])}</div><div class="pulse-row-meta">{e(x["date_time"])} · archiviert {e(fmt_dt(x["created_at"]))}</div><div class="text-[11px] text-slate-500 mt-2 whitespace-pre-wrap">{e(x.get("description"))}</div></div>{pill("Protokoll" if x.get("notes") else "Ohne Protokoll")}</article>' for x in items)
        body=f'<div class="pulse-topbar"><div><div class="pulse-section-title">▤ Meeting-Historie</div><div class="pulse-section-sub">Archivierte Besprechungen bleiben nachvollziehbar.</div></div><a href="/meetings" class="pulse-btn primary">◫ Neues Meeting</a></div>{card("Vergangene Meetings",rows or '<div class=\"pulse-empty\">Noch keine archivierten Meetings.</div>','▤')}'
        return pro.render_pro_page(ws,'Meeting-Historie',c,'meeting-history',body)

    async def achievements_v5(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); uid=str(c.user['id']); shifts=ws.load_shifts(); hist=[h for h in shifts.get('history',[]) if str(h.get('mod_id'))==uid]; shift_count=len(hist); hours=sum(credited_shift_seconds(h) for h in hist)/3600
        tickets_closed,tasks_done=pro.db.user_achievement_counts(uid)
        handovers=sum(1 for h in pro.db.list_handovers(3000,True) if str(h.get('author_id'))==uid)
        meeting_count=0
        for x in pro.db.meeting_history(3000):
            try:
                attendees=pro.json.loads(x.get('attendees_json') or '{}')
                if str(attendees.get(uid)).lower() in ('yes','accepted','true','1'): meeting_count+=1
            except Exception: pass
        flag_points=0
        try:
            import sqlite3
            with pro.closing(sqlite3.connect(ws.pulse_paths.data_file('flaggenquiz.db'))) as cx, cx:
                row=cx.execute('SELECT points FROM quiz_scores WHERE guild_id=? AND user_id=?',(c.guild.id,int(uid))).fetchone(); flag_points=int(row[0]) if row else 0
        except Exception: pass
        metrics={'shifts':shift_count,'hours':hours,'tickets_closed':tickets_closed,'meetings':meeting_count,'flag_correct':flag_points,'handovers':handovers,'tasks_done':tasks_done}
        cards=[]; unlocked=0
        for a in pro.db.achievements():
            value=metrics.get(a['metric'],0); target=int(a['target']); pct=min(100,int(value/target*100)) if target else 100; ok=value>=target; unlocked += int(ok)
            cards.append(f'<section class="pulse-card"><div class="pulse-card-b"><div class="flex items-start gap-3"><div class="text-2xl">{e(a["icon"])}</div><div class="flex-1"><div class="pulse-section-title">{e(a["name"])}</div><div class="pulse-section-sub">{e(a["description"])}</div></div>{pill("Freigeschaltet","good") if ok else pill(f"{value:g} / {target}")}</div><div class="pulse-progress mt-4"><span style="width:{pct}%"></span></div><div class="text-[10px] text-slate-400 mt-2">{pct}%</div></div></section>')
        body=f'<div class="pulse-topbar"><div><div class="pulse-section-title">◆ Achievements</div><div class="pulse-section-sub">Teamfortschritt und persönliche Meilensteine.</div></div><span class="pulse-pill good">{unlocked} / {len(cards)} freigeschaltet</span></div><div class="pulse-stat-grid"><div class="pulse-stat"><div class="icon">⏱</div><div class="label">Schichten</div><div class="value">{shift_count}</div></div><div class="pulse-stat"><div class="icon">🔥</div><div class="label">Stunden</div><div class="value">{hours:.1f}</div></div><div class="pulse-stat"><div class="icon">🎫</div><div class="label">Tickets</div><div class="value">{tickets_closed}</div></div><div class="pulse-stat"><div class="icon">✅</div><div class="label">Aufgaben</div><div class="value">{tasks_done}</div></div></div><div class="grid md:grid-cols-2 xl:grid-cols-3 gap-4">{"".join(cards)}</div>'
        return pro.render_pro_page(ws,'Achievements',c,'achievements',body)

    preserve_endpoint_names((ticket_detail_v5, ticket_summary_v5, meetings_history_v5, achievements_v5,), "pulse_pro")
    return (achievements_v5, meetings_history_v5, ticket_detail_v5, ticket_summary_v5,)

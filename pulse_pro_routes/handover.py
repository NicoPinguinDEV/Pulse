"""Handover routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
    fmt_dt,
)
from pulse_registration_identity import preserve_endpoint_names


def register(card, cctx, e, pill, team, team_update, ws):
    async def handover_page(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); items=pro.db.list_handovers(100); tasks=pro.db.list_tasks(status='in_progress',limit=20); tickets=pro.open_handover_tickets(limit=100)
        rows=''.join(f'<article class="pulse-row"><div class="pulse-row-main"><div class="flex items-center gap-2">{pill("🚨 Dringend","bad") if x["priority"]=="urgent" else pill("Normal")}<div class="pulse-row-title">{e(x["title"])}</div></div><div class="text-[11px] text-slate-500 mt-2 whitespace-pre-wrap">{e(x["content"])}</div><div class="pulse-row-meta">{e(x["author_name"])} · {e(fmt_dt(x["created_at"]))}</div></div></article>' for x in items)
        context=f'<div class="grid grid-cols-1 sm:grid-cols-3 gap-2"><a href="/tickets" class="pulse-btn ghost">▣ {len(tickets)} offene Tickets</a><a href="/tasks" class="pulse-btn ghost">□ {len(tasks)} in Arbeit</a><a href="/team-status" class="pulse-btn ghost">◉ Teamstatus</a></div>'
        can_other=c.perms.get('can_manage_handover') or c.perms.get('can_promote') or c.perms.get('is_admin')
        form_html=''
        if can_other or c.perms.get('can_view_dashboard'):
            form_html='<form action="/handover/create" method="post" class="space-y-3"><input name="title" required maxlength="120" class="pulse-input" placeholder="Titel, z. B. Abendübergabe"><select name="priority" class="pulse-input"><option value="normal">Normal</option><option value="urgent">🚨 Dringend</option></select><textarea name="content" required maxlength="2500" class="pulse-input pulse-textarea" placeholder="Was muss die nächste Schicht wissen? Offene Fälle, wichtige Hinweise, Absprachen…"></textarea><button class="pulse-btn primary w-full">↪ Übergabe veröffentlichen</button></form>'
        empty_handover='<div class="pulse-empty">Noch keine aktiven Übergaben.</div>'
        empty_form='<div class="pulse-empty">Du kannst aktuell keine Übergabe erstellen.</div>'
        body=f'<div class="pulse-topbar"><div><div class="pulse-section-title">↪ Schicht-Übergabe</div><div class="pulse-section-sub">Lass die nächste Schicht nicht im Dunkeln stehen.</div></div>{pill("Übergaben: "+str(len(items)),"good")}</div><div class="pulse-grid"><div class="space-y-4">{card("Aktuelle Übergaben",rows or empty_handover,"↪")}{card("Arbeitsstand",context,"▣")}</div><div>{card("Neue Übergabe erstellen",form_html or empty_form,"↪")}</div></div>'
        return pro.render_pro_page(ws,'Schicht-Übergabe',c,'handover',body)


    async def create_handover(request: Request, title: str=pro.Form(...), content: str=pro.Form(...), priority: str=pro.Form('normal'), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None); manager=c.perms.get('can_manage_handover') or c.perms.get('can_view_dashboard')
        if not manager: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        title=title.strip()[:120]; content=content.strip()[:2500];
        if not title or not content: return ws.back('/handover','Titel und Inhalt sind Pflicht.',False)
        hid=pro.db.create_handover(title,content,c.user['id'],c.user.get('global_name') or 'Team',priority if priority in ('normal','urgent') else 'normal')
        pro.db.record_event('handover_created','handover',hid,c.user['id'],c.user.get('global_name') or 'Team',{'title':title,'priority':priority})
        for m in team(c.guild,c.config.get('team_role_ids',[])):
            if str(m.id)!=str(c.user['id']): pro.db.notify(m.id,'↪ Neue Übergabe',title,'info','/handover',f'handover:{hid}',86400)
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Übergabe Erstellt',f'{title} · {hid}')
        return ws.back('/handover','Übergabe veröffentlicht.')

    # ---------------- Announcements ----------------
    async def announcements_page(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None); manager=c.perms.get('can_manage_announcements') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not manager: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        items=pro.db.announcements(100); rows=''.join(f'<article class="pulse-row"><div class="pulse-avatar">✦</div><div class="pulse-row-main"><div class="pulse-row-title">{e(x["title"])}</div><div class="pulse-row-meta">{e(x["author_name"])} · {e(fmt_dt(x["created_at"]))}</div><div class="text-[11px] text-slate-500 whitespace-pre-wrap mt-2">{e(x["content"])}</div></div>{pill("Discord gesendet","good") if x.get("discord_message_id") else pill("Lokal")}</article>' for x in items)
        form_html='<form action="/announcements/create" method="post" class="space-y-3"><input name="title" required maxlength="160" class="pulse-input" placeholder="Titel"><select name="kind" class="pulse-input"><option value="info">ℹ Information</option><option value="success">✅ Erfolg</option><option value="warning">⚠️ Wichtig</option><option value="critical">🚨 Dringend</option></select><textarea name="content" required maxlength="4000" class="pulse-input pulse-textarea" placeholder="Text der Team-Ankündigung…"></textarea><label class="text-xs flex gap-2 items-center"><input type="checkbox" name="ack" value="1"> Lesebestätigung erforderlich</label><button class="pulse-btn primary w-full">✦ Ankündigung senden</button></form>'
        form_html=__import__('pulse_templates_pages').announcement_picker(ws,c)+form_html  # #123: Ankündigungsvorlagen aus der Bibliothek
        empty_ann='<div class="pulse-empty">Noch keine Ankündigungen.</div>'
        body=f'<div class="pulse-topbar"><div><div class="pulse-section-title">✦ Team-Ankündigungen</div><div class="pulse-section-sub">Ein Beitrag, ein Embed, ein Audit-Eintrag.</div></div></div><div class="pulse-grid"><div>{card("Historie",rows or empty_ann,"✦")}</div><div>{card("Neue Ankündigung",form_html,"✦")}</div></div>'
        return pro.render_pro_page(ws,'Ankündigungen',c,'announcements',body)


    async def create_announcement(request: Request, title: str=pro.Form(...), content: str=pro.Form(...), kind: str=pro.Form('info'), ack: str=pro.Form(''), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None); manager=c.perms.get('can_manage_announcements') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not manager: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        colors={'info':pro._pulse_color("info"),'success':pro._pulse_color("success"),'warning':pro._pulse_color("warning"),'critical':pro._pulse_color("danger")}
        msg=await team_update(c.guild,title.strip()[:160],content.strip()[:4000],colors.get(kind,pro._pulse_color("info")))
        aid=pro.db.create_announcement(title.strip()[:160],content.strip()[:4000],c.user['id'],c.user.get('global_name') or 'Team',kind,getattr(msg,'id',None))
        pro.db.record_event('announcement_created','announcement',aid,c.user['id'],c.user.get('global_name') or 'Team',{'kind':kind,'sent':bool(msg)})
        if ack=='1':  # #53: Lesebestätigung für diese Ankündigung
            __import__('pulse_ack_pages').require_and_notify(c.guild,c.config,'announcement',aid,title.strip()[:160],actor_id=c.user['id'],actor_name=c.user.get('global_name') or 'Team')
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Ankündigung Gesendet',title.strip()[:160])
        return ws.back('/announcements','Ankündigung gespeichert und an Discord gesendet.' if msg else 'Ankündigung lokal gespeichert – kein Team-Update-Kanal gefunden.',bool(msg))

    # ---------------- Promotions / approvals ----------------

    preserve_endpoint_names((handover_page, create_handover, announcements_page, create_announcement,), "pulse_pro")
    return (announcements_page, create_announcement, create_handover, handover_page,)

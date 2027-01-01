"""Promotions routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
    fmt_dt,
    initials,
)
from pulse_registration_identity import preserve_endpoint_names


def register(card, cctx, e, pill, team, ws):
    async def promotions_page(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None); manager=c.perms.get('can_manage_promotions') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not manager: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        ids=c.config.get('team_role_ids',[]); roles=[r for r in c.guild.roles if r.id in ids and not r.managed]; members=team(c.guild,ids); pending=pro.db.promotion_requests('pending',100)
        role_opts=''.join(f'<option value="{r.id}">{e(r.name)}</option>' for r in sorted(roles,key=lambda r:r.position))
        member_opts=''.join(f'<option value="{m.id}">{e(m.display_name)}</option>' for m in members)
        rows=''.join(f'<article class="pulse-row"><div class="pulse-avatar">{e(initials(x["target_user_name"]))}</div><div class="pulse-row-main"><div class="pulse-row-title">{e(x["target_user_name"])} → <span class="text-indigo-500">{e(x["requested_role"])}</span></div><div class="pulse-row-meta">von {e(x["created_by_name"])} · {e(fmt_dt(x["created_at"]))}</div><div class="text-[11px] text-slate-500 mt-2 whitespace-pre-wrap">{e(x["reason"])}</div></div><div class="flex gap-2"><form action="/promotions/decide" method="post"><input type="hidden" name="promotion_id" value="{e(x["id"])}"><input type="hidden" name="status" value="approved"><button class="pulse-btn good">✓ Freigeben</button></form><form action="/promotions/decide" method="post"><input type="hidden" name="promotion_id" value="{e(x["id"])}"><input type="hidden" name="status" value="rejected"><button class="pulse-btn bad">✕ Ablehnen</button></form></div></article>' for x in pending)
        form_html=f'<form action="/promotions/create" method="post" class="space-y-3"><select name="target_user_id" required class="pulse-input"><option value="">Mitglied auswählen…</option>{member_opts}</select><select name="requested_role_id" required class="pulse-input"><option value="">Neue Rolle auswählen…</option>{role_opts}</select><input name="reason" required maxlength="2000" class="pulse-input" placeholder="Begründung"><button class="pulse-btn primary w-full">✓ Antrag erstellen</button></form>'
        empty_prom='<div class="pulse-empty">Keine offenen Beförderungsanträge.</div>'
        body=f'<div class="pulse-topbar"><div><div class="pulse-section-title">✓ Beförderungsverwaltung</div><div class="pulse-section-sub">Anträge nachvollziehbar anlegen, prüfen und auditieren.</div></div>{pill(str(len(pending))+" offen","warn")}</div><div class="pulse-grid"><div>{card("Offene Anträge",rows or empty_prom,"✓")}</div><div>{card("Antrag erstellen",form_html,"✓")}</div></div>'
        return pro.render_pro_page(ws,'Beförderungen',c,'approvals',body)


    def _promotion_role_problem(c, role, target) -> str:
        """SEC-01: the requested role is free form input – only a configured, unmanaged team role, and a
        non-admin only below the own team rank (same rule as /action promote, the role manager and
        pulse_next.promote_now). Empty string = allowed."""
        team_ids = [int(x) for x in c.config.get('team_role_ids', []) if str(x).isdigit()]
        if role.id not in team_ids or role.managed:
            return 'Zielrolle ist keine Teamrolle – nichts beantragt oder vergeben.'
        if role.permissions.administrator:
            return 'Rollen mit Administratorrechten werden nicht über Beförderungen vergeben.'
        if target.id == int(c.user['id']):
            return 'Du kannst dich nicht selbst befördern.'
        if c.perms.get('is_admin'):
            return ''
        if c.member is None:
            return 'Dein Teamrang konnte nicht ermittelt werden.'
        ordered = ws.ordered_team_role_ids(c.guild, team_ids)
        actor_rank = ws.team_rank(c.member, team_ids)
        role_rank = ordered.index(role.id) if role.id in ordered else len(ordered)
        if role_rank >= actor_rank or role >= c.member.top_role:
            return 'Du kannst nicht auf deinen eigenen Rang oder höher befördern.'
        return ''

    _promotion_decisions_running: set = set()

    async def create_promotion(request: Request, target_user_id: int=pro.Form(...), requested_role_id: int=pro.Form(...), reason: str=pro.Form(...), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None); manager=c.perms.get('can_manage_promotions') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not manager: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        target=c.guild.get_member(target_user_id); role=c.guild.get_role(requested_role_id)
        if not target or not role: return ws.back('/approvals','Mitglied oder Zielrolle nicht gefunden.',False)
        if target.bot: return ws.back('/approvals','Bots können nicht befördert werden.',False)
        if not c.perms.get('is_admin') and c.member and ws.team_rank(c.member,c.config.get('team_role_ids',[])) <= ws.team_rank(target,c.config.get('team_role_ids',[])):
            return ws.back('/approvals','Du kannst nur einen niedrigeren Rang als deinen eigenen bearbeiten.',False)
        problem=_promotion_role_problem(c,role,target)
        if problem: return ws.back('/approvals',problem,False)
        current=[r for r in target.roles if r.id in c.config.get('team_role_ids',[])]
        current_role=max(current,key=lambda r:r.position) if current else None
        pid=pro.db.create_promotion_request(target.id,target.display_name,current_role.name if current_role else '',role.name,reason.strip(),c.user['id'],c.user.get('global_name') or 'Team',role.id,current_role.id if current_role else None)
        pro.db.record_event('promotion_created','promotion',pid,c.user['id'],c.user.get('global_name') or 'Team',{'target':target.id,'role':role.id})
        pro.db.notify(target.id,'✓ Beförderungsantrag gestellt',f'{c.user.get("global_name")}: {current_role.name if current_role else "Team"} → {role.name}','info','/approvals',f'promotion:{pid}',86400)
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Beförderungsantrag',f'{target.display_name} → {role.name}')
        return ws.back('/approvals','Beförderungsantrag erstellt.')

    async def decide_promotion(request: Request, promotion_id: str=pro.Form(...), status: str=pro.Form(...), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None); manager=c.perms.get('can_manage_promotions') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not manager: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        req=next((x for x in pro.db.promotion_requests('pending',200) if x['id']==promotion_id),None)
        if not req: return ws.back('/approvals','Antrag nicht mehr offen.',False)
        if status not in ('approved','rejected'): return ws.back('/approvals','Ungültige Entscheidung.',False)
        if status=='approved' and str(req.get('created_by_id'))==str(c.user['id']) and not c.perms.get('is_admin'):
            return ws.back('/approvals','Vier-Augen-Prinzip: Den eigenen Antrag muss jemand anderes freigeben.',False)
        if status=='approved':
            # AUTHZ-5: an active Teamler-Schutz lockout also blocks this promotion path.
            _tid=str(req.get('target_user_id') or '')
            _ok,_msg=await ws.enforce_team_safety_action_lockout(c.guild,c.member,c.guild.get_member(int(_tid)) if _tid.isdigit() else None,'promote',source='Freigaben')
            if not _ok: return ws.back('/approvals',_msg,False)
        # SEC-01: parallel clicks on "Freigeben" must not run the role change twice (single process).
        if promotion_id in _promotion_decisions_running: return ws.back('/approvals','Dieser Antrag wird gerade entschieden.',False)
        _promotion_decisions_running.add(promotion_id)
        try:
            return await _decide_promotion(c,req,promotion_id,status)
        finally:
            _promotion_decisions_running.discard(promotion_id)

    async def _decide_promotion(c, req, promotion_id, status):
        if status=='approved':
            target=c.guild.get_member(int(req['target_user_id'])); role=c.guild.get_role(int(req['requested_role_id'])) if req.get('requested_role_id') else None
            if not target or not role: return ws.back('/approvals','Mitglied oder Zielrolle existiert nicht mehr.',False)
            if not c.perms.get('is_admin') and c.member and ws.team_rank(c.member,c.config.get('team_role_ids',[])) <= ws.team_rank(target,c.config.get('team_role_ids',[])):
                return ws.back('/approvals','Rangprüfung fehlgeschlagen.',False)
            problem=_promotion_role_problem(c,role,target)
            if problem: return ws.back('/approvals',problem,False)
            if c.guild.me and c.guild.me.top_role.position <= role.position: return ws.back('/approvals','Der Bot steht nicht über der Zielrolle.',False)
            from pulse_hire_roles import RoleBundleError, apply_rank_bundle
            try:
                team_ids=c.config.get('team_role_ids',[])
                reason = f'Pulse Beförderung von {c.user.get("global_name")}'
                if not await apply_rank_bundle(c.guild, target, role, team_ids, reason=reason, actor=c.member,
                                               actor_is_admin=bool(c.perms.get('is_admin')), config=c.config):
                    remove = [r for r in target.roles if r.id in team_ids and r.id != role.id]
                    if remove:
                        await target.remove_roles(*remove, reason=reason)
                    await target.add_roles(role, reason=reason)
                msg=f'{req["target_user_name"]} wurde zu {role.name} befördert.'
            except RoleBundleError as exc:
                return ws.back('/approvals', str(exc), False)
            except pro.discord.Forbidden:
                return ws.back('/approvals','Discord hat das Rollenupdate verweigert.',False)
            except pro.discord.HTTPException as exc:
                return ws.back('/approvals',f'Rollenupdate fehlgeschlagen (HTTP {exc.status}) – bitte erneut versuchen.',False)
        else: msg=f'{req["target_user_name"]}: Antrag abgelehnt.'
        if not pro.db.decide_promotion_request(promotion_id,status,c.user['id'],c.user.get('global_name') or 'Team'):
            return ws.back('/approvals','Antrag wurde bereits entschieden.',False)
        pro.db.record_event('promotion_decided','promotion',promotion_id,c.user['id'],c.user.get('global_name') or 'Team',{'status':status})
        target_id=req['target_user_id']; pro.db.notify(target_id,'✓ Beförderungsantrag entschieden',msg,'success' if status=='approved' else 'warning','/team',f'promotion-decision:{promotion_id}',86400)
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Beförderung Entscheiden',msg)
        return ws.back('/approvals',msg)

    async def approvals_page(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); can=c.perms.get('can_manage_applications') or c.perms.get('can_promote') or c.perms.get('is_admin')
        if not can: raise pro.HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        apps=ws.load_json(ws.APPS_FILE,{}); pending_apps=[(k,a) for k,a in apps.items() if a.get('status')=='pending']; pending_p=pro.db.promotion_requests('pending',100)
        rows=''.join(f'<a href="/applications" class="pulse-row"><div class="pulse-avatar">✎</div><div class="pulse-row-main"><div class="pulse-row-title">{e(a.get("name","Bewerbung"))}</div><div class="pulse-row-meta">Bewerbung {e(k)} · {e(a.get("created_at"))}</div></div>{pill("Bewerbung","warn")}</a>' for k,a in pending_apps[:12])
        prows=''.join(f'<a href="/approvals" class="pulse-row"><div class="pulse-avatar">✓</div><div class="pulse-row-main"><div class="pulse-row-title">{e(x["target_user_name"])} → {e(x["requested_role"])}</div><div class="pulse-row-meta">{e(x["created_by_name"])} · {e(fmt_dt(x["created_at"]))}</div></div>{pill("Beförderung","good")}</a>' for x in pending_p[:12])
        body=f'''<div class="pulse-topbar"><div><div class="pulse-section-title">✓ Freigabecenter</div><div class="pulse-section-sub">Alles, was eine Entscheidung von der Teamleitung braucht.</div></div></div><div class="pulse-stat-grid"><div class="pulse-stat"><div class="icon">✎</div><div class="label">Bewerbungen</div><div class="value">{len(pending_apps)}</div></div><div class="pulse-stat"><div class="icon">✓</div><div class="label">Beförderungen</div><div class="value">{len(pending_p)}</div></div><div class="pulse-stat"><div class="icon">!</div><div class="label">Gesamt offen</div><div class="value">{len(pending_apps)+len(pending_p)}</div></div></div><div class="pulse-two">{card('Bewerbungen',rows or '<div class="pulse-empty">Keine offenen Bewerbungen.</div>','✎')}{card('Beförderungsanträge',prows or '<div class="pulse-empty">Keine offenen Anträge.</div>','✓')}</div>'''
        return pro.render_pro_page(ws,'Freigabecenter',c,'approvals',body)

    # ---------------- Modern tasks ----------------

    preserve_endpoint_names((promotions_page, _promotion_role_problem, create_promotion, decide_promotion, _decide_promotion, approvals_page,), "pulse_pro")
    return (approvals_page, create_promotion, decide_promotion, promotions_page,)

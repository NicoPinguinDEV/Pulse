"""Tasks routes for pulse_pro."""

from pulse_pro import (
    Cookie,
    Form,
    HTTPException,
    Request,
    datetime,
    db,
    fmt_dt,
    parse_due,
    render_pro_page,
)
from pulse_registration_identity import preserve_endpoint_names


def register(card, cctx, e, pill, team, ws):
    async def tasks_v5(request: Request, user_session: str=Cookie(None)):
        c=cctx(request,user_session); manager=c.perms.get('can_manage_tasks') or c.perms.get('can_promote') or c.perms.get('is_admin'); tasks=db.list_tasks(limit=500); cols={k:[t for t in tasks if t['status']==k] for k in ('open','in_progress','done')}; members=team(c.guild,c.config.get('team_role_ids',[])); opts=''.join(f'<option value="{m.id}">{e(m.display_name)}</option>' for m in members)
        def task_card(t):
            due=parse_due(t.get('due_at')); overdue=due and due<datetime.now().astimezone() and t.get('status') not in ('done','archived'); can=(manager or str(t.get('assignee_id'))==str(c.user['id'])); pr={'urgent':('🚨 Dringend','bad'),'high':('🟠 Hoch','warn'),'normal':('🟢 Normal','good'),'low':('⚪ Niedrig','')} .get(t['priority'],('Normal',''))
            actions=''
            if can and t['status']=='open': actions += f'<button onclick="document.getElementById(\"task-{t["id"]}\").submit()" class="text-indigo-500">▶</button>'
            if can and t['status']!='done': actions += f'<form id="task-{e(t["id"])}" action="/tasks/update" method="post" class="inline"><input type="hidden" name="task_id" value="{e(t["id"])}"><input type="hidden" name="status" value="done"><button class="text-emerald-500">✓</button></form>'
            return f'<article class="pulse-row"><div class="pulse-row-main"><div class="flex items-center gap-2 flex-wrap">{pill(*pr)}<div class="pulse-row-title">{e(t["title"])}</div>{pill("Überfällig","bad") if overdue else ""}</div><div class="pulse-row-meta">{e(t.get("assignee_name") or "Niemand")} · {e("Deadline "+fmt_dt(t.get("due_at")) if due else "Keine Deadline")}</div><div class="text-[11px] text-slate-500 mt-2">{e(t.get("description"))}</div></div><div class="flex items-center gap-2">{actions}</div></article>'
        col_parts=[]
        for k,title in [('open','🟡 Offen'),('in_progress','🔵 In Arbeit'),('done','✅ Erledigt')]:
            content=''.join(task_card(t) for t in cols[k]) or '<div class="pulse-empty">Leer.</div>'
            col_parts.append(f'<div class="space-y-2"><div class="flex items-center justify-between mb-2"><div class="pulse-section-title">{title}</div>{pill(str(len(cols[k])))}</div>{content}</div>')
        cols_html=''.join(col_parts)
        form_html=f'<form action="/tasks/create" method="post" class="space-y-3"><input name="title" required maxlength="120" class="pulse-input" placeholder="Aufgabe"><select name="assignee_id" class="pulse-input"><option value="">Niemand</option>{opts}</select><select name="priority" class="pulse-input"><option value="normal">🟢 Normal</option><option value="high">🟠 Hoch</option><option value="urgent">🚨 Dringend</option><option value="low">⚪ Niedrig</option></select><input type="datetime-local" name="due_at" aria-label="Fällig am" class="pulse-input"><textarea name="description" maxlength="600" class="pulse-input pulse-textarea" placeholder="Beschreibung"></textarea><button class="pulse-btn primary w-full">□ Aufgabe erstellen</button></form>' if manager else ''; form=card('Neue Aufgabe',form_html,'□') if manager else ''
        distribute_form=(
            '<form action="/tasks/distribute" method="post">'
            '<button class="pulse-btn ghost" type="submit">⚖ Unzugewiesene Aufgaben fair verteilen</button>'
            '<p class="text-[10px] text-slate-500 mt-1">Nur unzugewiesene Aufgaben · offene Tickets fließen in die Belastung ein · bestehende Zuständigkeiten bleiben erhalten</p></form>'
            if manager else ""
        )
        body=f'''<div class="pulse-topbar"><div><div class="pulse-section-title">□ Aufgaben</div><div class="pulse-section-sub">Klarer Verantwortlicher, klare Frist, klare Übergabe.</div></div><div class="flex flex-wrap items-center gap-2"><a href="/handover" class="pulse-btn ghost">↪ Übergabe</a>{distribute_form}</div></div>{form}<div class="grid grid-cols-1 xl:grid-cols-3 gap-4 mt-5">{cols_html}</div>'''
        return render_pro_page(ws,'Aufgaben',c,'tasks',body)

    async def update_task_v5(request: Request, task_id: str=Form(...), status: str=Form(...), priority: str=Form(None), due_at: str=Form(None), assignee_id: str=Form(None), user_session: str=Cookie(None)):
        # #124: one rule for web and bot (pulse_task_actions) - same permission, event and notification.
        import pulse_task_actions
        c=cctx(request,user_session)
        if not db.get_task(task_id): return ws.back('/tasks','Aufgabe nicht gefunden.',False)
        manager=pulse_task_actions.may_manage(c.perms)
        if status not in pulse_task_actions.STATUSES: raise HTTPException(400,'Ungültiger Status.')
        assign_name=None
        if manager and assignee_id is not None:
            m=c.guild.get_member(int(assignee_id)) if assignee_id.isdigit() else None; assignee_id=str(m.id) if m else ''; assign_name=m.display_name if m else ''
        name=c.user.get('global_name') or 'Team'
        res=pulse_task_actions.update(c.perms,c.user['id'],name,task_id,status=status,
            priority=priority if manager and priority in pulse_task_actions.PRIORITIES else None,
            due_at=due_at if manager and due_at is not None else None,
            assignee_id=assignee_id if manager and assignee_id is not None else None,assignee_name=assign_name,source='web')
        if res['code']=='forbidden': raise HTTPException(403,'Dafür fehlt dir die Berechtigung.')
        if res['code']=='invalid': raise HTTPException(400,res['message'])
        if res['code']=='not_found': return ws.back('/tasks','Aufgabe nicht gefunden.',False)
        ws.log_audit(c.user.get('global_name'),c.user['id'],'Aufgabe Aktualisiert',f'{task_id} → {status}')
        return ws.back('/tasks','Aufgabe aktualisiert.')

    # ---------------- Modern tickets ----------------

    preserve_endpoint_names((tasks_v5, update_task_v5,), "pulse_pro")
    return (tasks_v5, update_task_v5,)

"""Overview routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate", response_class=ultimate.HTMLResponse)
    async def ultimate_home(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        import webserver
        guild = ctx.guild
        members = ultimate.team_members(guild)
        for m in members:
            ultimate.ensure_profile(m)
        cases = ultimate.case_rows(500)
        open_cases = sum(x["status"] not in ("closed", "resolved") for x in cases)
        urgent = sum(x["priority"] == "urgent" and x["status"] not in ("closed", "resolved") for x in cases)
        feedback = 0
        with ultimate.cx() as c:
            feedback = c.execute("SELECT COUNT(*) FROM ultimate_feedback WHERE status IN ('new','reviewing')").fetchone()[0]
            handovers = c.execute("SELECT COUNT(*) FROM ultimate_handovers WHERE status='open'").fetchone()[0]
            polls = c.execute("SELECT COUNT(*) FROM ultimate_polls WHERE active=1").fetchone()[0]
            automations = c.execute("SELECT COUNT(*) FROM ultimate_automations WHERE enabled=1").fetchone()[0]
            departments = c.execute("SELECT COUNT(*) FROM ultimate_departments WHERE active=1").fetchone()[0]
        active_shifts = webserver.load_shifts().get("active_shifts", {})
        online = sum(str(m.status) in {"online", "idle", "dnd"} for m in members)
        shared = ultimate.stats_context()
        avg_score = round(sum(ultimate.member_stats(m, shared)["score"] for m in members) / len(members)) if members else 0
        metrics = "".join(
            ultimate.card(f'<div class="tiny">{lab}</div><div class="metric">{val}</div>')
            for lab, val in (
                ("👥 Teammitglieder", len(members)), ("🟢 Online", online),
                ("⏱ Im Dienst", len(active_shifts)), ("🚨 Offene Fälle", open_cases),
                ("🔥 Kritische Fälle", urgent), ("💬 Offenes Feedback", feedback),
                ("🧭 Übergaben", handovers), ("🗳 Aktive Abstimmungen", polls),
            )
        )
        warnings = []
        for m in members:
            s = ultimate.member_stats(m, shared)
            if s["warnings"] >= 5:
                warnings.append(f'🚨 <b>{ultimate.esc(m.display_name)}</b> hat {s["warnings"]}/5 Warnungen.')
            elif s["activity_pct"] < 50:
                warnings.append(f'⚠️ <b>{ultimate.esc(m.display_name)}</b> liegt bei nur {s["activity_pct"]}% Wochenziel.')
        alerts = ultimate.card("<h2 style='margin-top:0'>🚨 Aufmerksamkeit</h2>" + "".join(f"<div class='row'>{x}</div>" for x in warnings[:8]) if warnings else "<h2 style='margin-top:0'>🚨 Aufmerksamkeit</h2><div class='tiny'>Aktuell keine kritischen Hinweise.</div>")
        try:
            import pulse_next
            with pulse_next.cx() as nc:
                pending_approvals_count = nc.execute(
                    "SELECT COUNT(*) FROM next_approvals WHERE status='pending' AND requester_id!=?",
                    (str(ctx.user["id"]),),
                ).fetchone()[0]
                unread_news_count = nc.execute(
                    """SELECT COUNT(*) FROM next_announcements a
                       WHERE NOT EXISTS(
                         SELECT 1 FROM next_announcement_reads r
                         WHERE r.announcement_id=a.id AND r.user_id=?
                       )""",
                    (str(ctx.user["id"]),),
                ).fetchone()[0]
                due_goals_count = nc.execute(
                    """SELECT COUNT(*) FROM next_goals
                       WHERE status='active' AND due_at IS NOT NULL AND due_at<=?""",
                    ((ultimate.datetime.now(ultimate.timezone.utc)+ultimate.timedelta(days=3)).isoformat(),),
                ).fetchone()[0]
            overdue_tasks_count = 0
            for task in ultimate.db.list_tasks(limit=1000, include_archived=False):
                if str(task.get("status") or "") in {"done","archived"}:
                    continue
                due = str(task.get("due_date") or task.get("deadline") or "")
                if due:
                    try:
                        if ultimate.datetime.fromisoformat(due.replace("Z","+00:00")) < ultimate.datetime.now(ultimate.timezone.utc):
                            overdue_tasks_count += 1
                    except Exception:
                        pass
            overdue_ticket_count = ultimate.db.count_sla_overdue_tickets()
        except Exception:
            pending_approvals_count = unread_news_count = due_goals_count = overdue_tasks_count = overdue_ticket_count = 0
        today_actions = "".join(
            f"<a class='row' href='{href}'><span>{icon} <b>{ultimate.esc(label)}</b></span><span class='pill'>{count}</span></a>"
            for icon,label,count,href in (
                ("✅","Offene Freigaben",pending_approvals_count,"/ultimate/approvals"),
                ("📢","Ungelesene Team-News",unread_news_count,"/ultimate/announcements"),
                ("🎯","Ziele mit naher Frist",due_goals_count,"/ultimate/goals"),
                ("📋","Überfällige Aufgaben",overdue_tasks_count,"/ultimate/tasks"),
                ("🎫","SLA-überfällige Tickets",overdue_ticket_count,"/ultimate/support"),
            )
            if count
        ) or "<div class='tiny'>Für heute stehen aktuell keine dringenden Pulse-Aufgaben an.</div>"
        ops = ultimate.card("<h2 style='margin-top:0'>🧭 Heute erledigen</h2>"+today_actions)
        body = ops + f'<div class="grid g4">{metrics}</div><div class="grid g2" style="margin-top:13px">{alerts}{ultimate.card(f"<h2 style=\'margin-top:0\'>📊 Team-Score</h2><div class=\'metric\'>{avg_score}/100</div><p class=\'tiny\'>Durchschnittlicher Performance-Score aus Aktivität, Zuverlässigkeit, Support, Disziplin und Training.</p><div class=\'progress\'><div style=\'width:{avg_score}%\'></div></div>")}</div><div class="grid g3" style="margin-top:13px">{ultimate.card(f"<h3 style=\'margin-top:0\'>🏢 Abteilungen</h3><div class=\'metric\'>{departments}</div><a class=\'btn primary\' href=\'/ultimate/departments\'>Verwalten</a>")}{ultimate.card("<h3 style=\'margin-top:0\'>🤖 Automationen</h3><div class=\'metric\'>"+str(automations)+"</div><a class=\'btn primary\' href=\'/ultimate/automations\'>Regeln öffnen</a>")}{ultimate.card("<h3 style=\'margin-top:0\'>🧩 Module</h3><div class=\'tiny\'>Cases · Roblox · Feedback · Polls · Kalender · Awards · Zertifikate · Dateien · API</div>")}</div>'
        return ultimate.page(ctx, "ultimate", "Pulse Ultimate Command Center", "Zentrale Leitstelle für Team, Fälle, Automationen und Leistung.", body)

    @app.get("/ultimate/team", response_class=ultimate.HTMLResponse)
    async def ultimate_team(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        guild = ctx.guild
        members = sorted(ultimate.team_members(guild), key=lambda x: x.display_name.lower())
        rows = []

        def compute():  # M-C1: SQLite/JSON work for every member – off the event loop the bot shares
            shared = ultimate.stats_context()
            return [ultimate.member_stats(m, shared) for m in members]
        all_stats = await ultimate.asyncio.to_thread(compute)
        # #61: name search and status filter (server side), so a filter can be stored as a personal view.
        statuses = ("available", "service", "break", "training", "admin", "unavailable")
        f_q = str(request.query_params.get("q") or "").strip()[:60].casefold()
        f_status = request.query_params.get("status") if request.query_params.get("status") in statuses else ""
        for m, s in zip(members, all_stats):
            p = s["profile"]
            status = p.get("internal_status", "available")
            if (f_q and f_q not in m.display_name.casefold() and f_q not in m.name.casefold()) or (f_status and status != f_status):
                continue
            warn_text = f'{s["warnings"]}/5' if __import__("webserver").can_see_warnings(ctx.perms, ctx.user.get("id"), m.id) else "—"  # E-3
            rows.append(
                f'<div class="card"><div class="row"><div><b>{ultimate.esc(m.display_name)}</b><div class="tiny">@{ultimate.esc(m.name)}</div></div>'
                f'<span class="pill">{ultimate.esc(status)}</span></div><div class="tiny">Score</div><div class="metric">{s["score"]}/100</div>'
                f'<div class="tiny">Woche: {s["weekly_seconds"]//3600}h {(s["weekly_seconds"]%3600)//60}m · Warnungen: {warn_text}</div>'
                f'<div style="margin-top:10px"><div class="progress"><div style="width:{s["activity_pct"]}%"></div></div></div>'
                f'<div style="margin-top:10px"><a class="btn primary" href="/ultimate/team/{m.id}">Teamakte</a></div></div>'
            )
        own = ultimate.get_profile(str(ctx.user["id"])) or {}
        own_form = f"""<div class="card" style="margin-bottom:13px">
          <h3>🟢 Mein Teamstatus</h3>
          <form method="post" action="/ultimate/team/status" class="form">
            <select class="select" name="internal_status">
              {''.join(f"<option {'selected' if s==own.get('internal_status','available') else ''}>{s}</option>" for s in ('available','service','break','training','admin','unavailable'))}
            </select>
            <input class="input" name="internal_message" maxlength="300" value="{ultimate.esc(own.get('internal_message',''))}" placeholder="Kurze interne Info">
            <button class="btn primary">Status speichern</button>
          </form>
        </div>"""
        import pulse_views
        status_options = "<option value=''>jeder Status</option>" + "".join(
            f"<option value='{x}'{' selected' if x == f_status else ''}>{x}</option>" for x in statuses)
        filter_form = (
            '<div class="card" style="margin-bottom:13px"><form class="form" method="get" action="/ultimate/team" role="search">'
            f'<input class="input" name="q" maxlength="60" value="{ultimate.esc(request.query_params.get("q") or "")}" aria-label="Teammitglied suchen" placeholder="Name suchen …">'
            f'<select class="select" name="status" aria-label="Nach Status filtern">{status_options}</select>'
            '<button class="btn primary">🔎 Filtern</button>'
            + ('<a class="btn" href="/ultimate/team">Zurücksetzen</a>' if (f_q or f_status) else "") + "</form></div>")
        saved_views = pulse_views.bar("/ultimate/team", ctx.user["id"], request.query_params.multi_items(), style="ultimate")
        empty_text = "Kein Teammitglied passt zum Filter." if (f_q or f_status) else "Keine Teammitglieder."
        body = own_form + saved_views + filter_form + f'<div class="grid g3">{"".join(rows) or ultimate.card(f"<div class=tiny>{empty_text}</div>")}</div>'
        return ultimate.page(ctx, "team", "Teamakten", "Leistung, Disziplin, Probezeit, Status, Abteilungen und Historie.", body)

    @app.get("/ultimate/team/{user_id}", response_class=ultimate.HTMLResponse)
    async def ultimate_member(request: Request, user_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        member = ctx.guild.get_member(int(user_id)) if str(user_id).isdigit() else None
        if not member or (member not in ultimate.team_members(ctx.guild) and not ctx.perms.get("is_admin")):  # AUTHZ-9: files exist for team members (admins may open any)
            raise ultimate.HTTPException(404, "Teammitglied nicht gefunden.")
        s = ultimate.member_stats(member)
        p = s["profile"]
        with ultimate.cx() as c:
            deps = c.execute(
                """SELECT d.name,dm.role FROM ultimate_department_members dm
                   JOIN ultimate_departments d ON d.id=dm.department_id WHERE dm.user_id=? AND d.active=1""",
                (str(member.id),),
            ).fetchall()
            awards = c.execute(
                "SELECT * FROM ultimate_awards WHERE user_id=? ORDER BY created_at DESC LIMIT 20",
                (str(member.id),),
            ).fetchall()
            certs = c.execute(
                "SELECT * FROM ultimate_certificates WHERE user_id=? ORDER BY issued_at DESC LIMIT 20",
                (str(member.id),),
            ).fetchall()
            case_count = c.execute(
                "SELECT COUNT(*) FROM ultimate_cases WHERE subject_id=?",
                (str(member.id),),
            ).fetchone()[0]
        deps_html = "".join(f"<span class='pill'>{ultimate.esc(d['name'])} · {ultimate.esc(d['role'])}</span> " for d in deps) or "<span class='tiny'>Keine Abteilung</span>"
        awards_html = "".join(f"<div class='row'>{ultimate.esc(a['icon'])} <b>{ultimate.esc(a['title'])}</b><span class='tiny'>{ultimate.esc(a['period'])}</span></div>" for a in awards) or "<div class='tiny'>Noch keine Awards.</div>"
        cert_html = "".join(f"<div class='row'>🎓 <b>{ultimate.esc(c['title'])}</b><span>{int(c['score'])}%</span></div>" for c in certs) or "<div class='tiny'>Keine Zertifikate.</div>"
        can_edit = ctx.perms.get("can_promote") or ctx.perms.get("is_admin")
        cert_form = f"""<div class="card"><h3>🎓 Zertifikat ausstellen</h3><form class="form" method="post" action="/ultimate/certificates/create">
          <input class="input span2" name="title" placeholder="z.B. Support-Grundausbildung" required>
          <input class="input" type="number" name="score" min="0" max="100" value="100">
          <input class="input" name="valid_until" placeholder="optional: 2027-10-05">
          <input type="hidden" name="user_id" value="{member.id}">
          <button class="btn primary span2">Zertifikat ausstellen</button>
        </form></div>""" if can_edit else ""
        form = f"""<div class="card"><h3>Profil bearbeiten</h3><form class="form" method="post" action="/ultimate/team/{member.id}/update">
            <div><label>Status</label><select class="select" name="internal_status"><option>available</option><option>service</option><option>break</option><option>training</option><option>admin</option><option>unavailable</option></select></div>
            <div><label>Interne Bewertung (0-100)</label><input class="input" type="number" name="rating" min="0" max="100" value="{int(p.get('rating',80))}"></div>
            <div class="span2"><label>Interne Nachricht</label><input class="input" name="internal_message" maxlength="300" value="{ultimate.esc(p.get('internal_message',''))}"></div>
            <div class="span2"><button class="btn primary">Speichern</button></div></form></div>""" if can_edit else ""
        body = f"""<div class="grid g4">
            {ultimate.card(f"<div class=tiny>Team-Score</div><div class=metric>{s['score']}/100</div>")}
            {ultimate.card(f"<div class=tiny>Wochenzeit</div><div class=metric>{s['weekly_seconds']//3600}h {(s['weekly_seconds']%3600)//60}m</div>")}
            {ultimate.card(f"<div class=tiny>Warnungen</div><div class=metric>{s['warnings'] if __import__('webserver').can_see_warnings(ctx.perms, ctx.user.get('id'), member.id) else '—'}{'/5' if __import__('webserver').can_see_warnings(ctx.perms, ctx.user.get('id'), member.id) else ''}</div>")}
            {ultimate.card(f"<div class=tiny>Fälle</div><div class=metric>{case_count}</div>")}
        </div>
        <div class="grid g2" style="margin-top:13px">
          {ultimate.card(f"<h3>🏢 Abteilungen</h3><div>{deps_html}</div>")}
          {ultimate.card(f"<h3>🎯 Probezeit</h3><div class=tiny>{ultimate.esc(p.get('probation_end') or 'Nicht gesetzt')}</div><div class=metric>{ultimate.esc(p.get('internal_status','available'))}</div>")}
          {ultimate.card(f"<h3>🏆 Awards</h3>{awards_html}")}
          {ultimate.card(f"<h3>🎓 Zertifikate</h3>{cert_html}")}
        </div>{cert_form}{form}"""
        return ultimate.page(ctx, "team", f"Teamakte · {member.display_name}", "Digitale Personalakte mit Leistungs- und Karrieredaten.", body)

    @app.post("/ultimate/team/{user_id}/update")
    async def ultimate_member_update(
        request: Request, user_id: str,
        internal_status: str = ultimate.Form(...),
        rating: int = ultimate.Form(80),
        internal_message: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        member_id = ultimate.member_path_id(user_id)
        member = ctx.guild.get_member(member_id)
        if member is None:
            raise ultimate.HTTPException(404, "Teammitglied nicht gefunden.")
        from pulse_rank_guard import actor_target_management_problem
        import webserver
        problem = actor_target_management_problem(
            actor=ctx.member,
            actor_is_admin=bool(ctx.perms.get("is_admin")),
            target=member,
            ordered_team_role_ids=webserver.ordered_team_role_ids(ctx.guild, ctx.config.get("team_role_ids", [])),
        )
        if problem:
            raise ultimate.HTTPException(status_code=403, detail=problem)
        if internal_status not in {"available", "service", "break", "training", "admin", "unavailable"}:
            raise ultimate.HTTPException(status_code=400, detail="Ungültiger interner Teamstatus.")
        with ultimate.cx() as c:
            row = c.execute("SELECT * FROM ultimate_profiles WHERE user_id=?", (str(member_id),)).fetchone()
            if not row:
                ultimate.ensure_profile(member)
            c.execute(
                "UPDATE ultimate_profiles SET internal_status=?,rating=?,internal_message=?,updated_at=? WHERE user_id=?",
                (internal_status, max(0,min(100,rating)), internal_message[:300], ultimate.iso(), str(member_id)),
            )
        ultimate.audit(ctx, "Profil aktualisiert", str(member_id), member.display_name, f"Status={internal_status}; rating={rating}")
        return ultimate.RedirectResponse(f"/ultimate/team/{member_id}", status_code=303)

    preserve_endpoint_names((ultimate_home, ultimate_team, ultimate_member, ultimate_member_update,), "pulse_ultimate")

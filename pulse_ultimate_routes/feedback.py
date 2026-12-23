"""Feedback routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
    _FEEDBACK_STATUS,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/feedback", response_class=ultimate.HTMLResponse)
    async def ultimate_feedback(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        can_manage = ctx.perms.get("can_promote") or ctx.perms.get("is_admin")
        with ultimate.cx() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM ultimate_feedback ORDER BY created_at DESC LIMIT 200"
            ).fetchall()] if can_manage else []
        list_html = "".join(
            ultimate.card(f"""<div class=row><div><b>{esc(x['title'])}</b><div class='tiny'>{esc(x['category'])} · {esc(x['author_name'] or 'Anonym')}</div></div><span class='pill'>{esc(x['status'])}</span></div>
            <p class='tiny'>{esc(x['content'][:500])}</p>
            {f"<form method='post' action='/ultimate/api/feedback/{x['id']}' class='form'><select class='select' name='status'>{''.join(f"<option {'selected' if s==x['status'] else ''}>{s}</option>" for s in _FEEDBACK_STATUS)}</select><input class='input' name='manager_note' value='{esc(x['manager_note'])}' placeholder='Interne Antwort / Notiz'><button class='btn primary span2'>Status speichern</button></form>" if can_manage else ""}""")
            for x in rows
        )
        import pulse_community_feedback
        discord_rows = pulse_community_feedback.list_feedback(ctx.guild.id, limit=200) if can_manage else []
        discord_list_html = "".join(
            ultimate.card(f"""<div class=row><div><b>{esc(x['title'])}</b><div class='tiny'>Discord · {esc('Vorschlag' if x.get('kind') == 'suggestion' else 'Feedback')} · {esc(x['category'])} · {esc(x['author_name'] or 'Anonym')}</div></div><span class='pill'>{esc(x['status'])}</span>
            <p class='tiny'>{esc(x['content'][:500])}</p>
            <p class='tiny'>Abstimmung: 👍 {x['votes_for']} · 👎 {x['votes_against']}</p>
            <form method='post' action='/ultimate/api/feedback/{x['id']}' class='form'>
              <select class='select' name='status'>{''.join(f"<option {'selected' if status==x['status'] else ''}>{status}</option>" for status in _FEEDBACK_STATUS if status != 'voting' or x.get('kind') == 'suggestion')}</select>
              <input class='input' name='manager_note' value='{esc(x['manager_note'])}' placeholder='Interne Antwort / Notiz'>
              <button class='btn primary span2'>Status speichern</button>
            </form>""")
            for x in discord_rows
        )
        body = f"""<div class="card"><h3>💬 Feedback senden</h3><form class="form" method="post" action="/ultimate/feedback/create">
          <input class="input" name="title" placeholder="Titel" required><input class="input" name="category" value="general">
          <textarea class="ta span2" name="content" placeholder="Was möchtest du verbessern?" required></textarea>
          <label class='span2'><input type='checkbox' name='anonymous'> anonym senden</label><button class='btn primary span2'>Absenden</button></form></div>
          {f"<div class='grid g2' style='margin-top:13px'>{list_html + discord_list_html or ultimate.card('<div class=tiny>Kein Feedback.</div>')}</div>" if can_manage else ""}"""
        return ultimate.page(ctx, "feedback", "Feedback", "Anonyme oder normale Verbesserungsvorschläge und Führungsauswertung.", body)

    @app.post("/ultimate/feedback/create")
    async def ultimate_feedback_create(
        request: Request, title: str = ultimate.Form(...), category: str = ultimate.Form("general"),
        content: str = ultimate.Form(...), anonymous: bool = ultimate.Form(False),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session)
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_feedback VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ultimate.uid("fb"), category[:50], title.strip()[:160], content.strip()[:4000], int(anonymous),
                 None if anonymous else str(ctx.user["id"]),
                 "Anonym" if anonymous else (ctx.user.get("global_name") or ctx.user.get("username") or "Team"),
                 "new", "", ultimate.iso(), ultimate.iso()),
            )
        ultimate.db.notify(ctx.user["id"], "💬 Feedback gespeichert", "Danke für dein Feedback.", "success", "/ultimate/feedback")
        return ultimate.RedirectResponse("/ultimate/feedback", status_code=303)

    @app.get("/ultimate/handovers", response_class=ultimate.HTMLResponse)
    async def ultimate_handovers(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        viewer = str(ctx.user["id"])
        lead = bool(ctx.perms.get("can_promote") or ctx.perms.get("is_admin"))
        with ultimate.cx() as c:
            # AC-06: same visibility as archiving (SEC-13) – author, recipient, handovers without a fixed person, leadership.
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM ultimate_handovers WHERE status='open' AND (?=1 OR from_id=? OR to_id=? OR COALESCE(to_id,'')='') "
                "ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 ELSE 2 END, created_at DESC",
                (1 if lead else 0, viewer, viewer),
            ).fetchall()]
        team = ultimate.team_members(ctx.guild)
        opts = "".join(f"<option value='{m.id}'>{esc(m.display_name)}</option>" for m in team if str(m.id) != str(ctx.user["id"]))
        items = "".join(
            ultimate.card(f"<div class=row><b>{esc(x['title'])}</b><span class='pill'>{esc(x['priority'])}</span></div><p class='tiny'>{esc(x['content'])}</p><div class='tiny'>Von {esc(x['from_name'])} → {esc(x['to_name'] or 'offen')}</div><form method='post' action='/ultimate/handovers/{x['id']}/close'><button class='btn'>Archivieren</button></form>")
            for x in rows
        )
        body = f"""<div class="card"><h3>🧭 Übergabe erstellen</h3><form class="form" method="post" action="/ultimate/handovers/create">
          <input class="input" name="title" placeholder="Übergabe-Titel" required><select class="select" name="priority"><option>normal</option><option>high</option><option>urgent</option></select>
          <select class="select" name="to_id"><option value="">Keine feste Person</option>{opts}</select>
          <textarea class="ta span2" name="content" placeholder="Was muss die nächste Person wissen?" required></textarea>
          <button class="btn primary span2">Übergabe speichern</button></form></div>
          <div class="grid g2" style="margin-top:13px">{items or ultimate.card('<div class=tiny>Keine offenen Übergaben.</div>')}</div>"""
        return ultimate.page(ctx, "handover", "Übergaben", "Saubere Übergaben zwischen Schichten und Führungskräften.", body)

    @app.post("/ultimate/handovers/create")
    async def ultimate_handover_create(
        request: Request, title: str = ultimate.Form(...), content: str = ultimate.Form(...),
        priority: str = ultimate.Form("normal"), to_id: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session)
        target = ctx.guild.get_member(int(to_id)) if to_id.isdigit() else None
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_handovers VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ultimate.uid("ho"), title.strip()[:160], content.strip()[:5000], priority,
                 str(ctx.user["id"]), ctx.user.get("global_name") or ctx.user.get("username") or "Team",
                 str(target.id) if target else None, target.display_name if target else "",
                 "open", ultimate.iso(), None),
            )
        if target:
            ultimate.db.notify(target.id, "🧭 Neue Übergabe", title.strip(), "warning", "/ultimate/handovers")
        ultimate.audit(ctx, "Übergabe erstellt", "", title.strip(), f"An {target.display_name if target else 'offen'}")
        return ultimate.RedirectResponse("/ultimate/handovers", status_code=303)

    @app.post("/ultimate/handovers/{handover_id}/close")
    async def ultimate_handover_close(request: Request, handover_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        uid = str(ctx.user["id"])
        lead = bool(ctx.perms.get("can_promote") or ctx.perms.get("is_admin"))
        with ultimate.cx() as c:
            # SEC-13: only the author, the recipient, anyone for an open handover (no fixed person) or
            # leadership archives a handover – before, every team member could archive everybody's.
            closed = c.execute("UPDATE ultimate_handovers SET status='closed',archived_at=? WHERE id=? AND status='open'"
                               " AND (?=1 OR from_id=? OR to_id=? OR COALESCE(to_id,'')='')",
                               (ultimate.iso(), handover_id, 1 if lead else 0, uid, uid)).rowcount
        if not closed:  # M-A1-2: unknown or already archived – no second "archiviert" audit entry
            raise ultimate.HTTPException(status_code=404, detail="Übergabe nicht gefunden oder bereits archiviert.")
        ultimate.audit(ctx, "Übergabe archiviert", handover_id)
        return ultimate.RedirectResponse("/ultimate/handovers", status_code=303)

    preserve_endpoint_names((ultimate_feedback, ultimate_feedback_create, ultimate_handovers, ultimate_handover_create, ultimate_handover_close,), "pulse_ultimate")

"""Departments routes for pulse_ultimate."""

from pulse_ultimate import (
    Cookie,
    Form,
    HTMLResponse,
    HTTPException,
    RedirectResponse,
    Request,
    audit,
    card,
    ctx_auth,
    cx,
    esc,
    iso,
    page,
    re,
    sqlite3,
    team_members,
    uid,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/departments", response_class=HTMLResponse)
    async def ultimate_departments(request: Request, user_session: str = Cookie(None)):
        ctx = ctx_auth(request, user_session, manager=True)
        members = team_members(ctx.guild)
        with cx() as c:
            deps = [dict(r) for r in c.execute("SELECT * FROM ultimate_departments WHERE active=1 ORDER BY name").fetchall()]
        cards = []
        opts = "".join(f"<option value='{m.id}'>{esc(m.display_name)}</option>" for m in members)
        for d in deps:
            with cx() as c:
                count = c.execute("SELECT COUNT(*) FROM ultimate_department_members WHERE department_id=?", (d["id"],)).fetchone()[0]
            cards.append(card(f"<div class=row><b>{esc(d['name'])}</b><span class='pill'>{count} Mitglieder</span></div><div class=tiny>{esc(d['description'])}</div><div style='margin-top:8px'><a class='btn' href='/ultimate/departments/{d['id']}'>Öffnen</a></div>"))
        body = f"""<div class="card"><h3>🏢 Abteilung anlegen</h3><form class="form" method="post" action="/ultimate/departments/create">
          <input class="input" name="name" placeholder="Support / Recruiting / Moderation" required>
          <input class="input" name="color" placeholder="#B94732">
          <textarea class="ta span2" name="description" placeholder="Aufgabe und Zuständigkeit"></textarea>
          <select class="select" name="leader_id"><option value="">Keine Leitung</option>{opts}</select>
          <button class="btn primary">Abteilung erstellen</button></form></div><div class="grid g2" style="margin-top:13px">{"".join(cards) or card("<div class=tiny>Keine Abteilungen.</div>")}</div>"""
        return page(ctx, "departments", "Abteilungen", "Organigramm, Zuständigkeiten und Teamzuordnung.", body)

    @app.post("/ultimate/departments/create")
    async def ultimate_department_create(
        request: Request, name: str = Form(...), description: str = Form(""),
        color: str = Form("#B94732"), leader_id: str = Form(""),
        user_session: str = Cookie(None),
    ):
        ctx = ctx_auth(request, user_session, manager=True)
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color.strip()):
            color = "#B94732"
        try:
            with cx() as c:
                c.execute(
                    "INSERT INTO ultimate_departments VALUES(?,?,?,?,?,?,?)",
                    (uid("dep"), name.strip()[:80], description[:1000], color,
                     leader_id[:32] or None, 1, iso()),
                )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Diese Abteilung existiert bereits.")
        audit(ctx, "Abteilung erstellt", "", name.strip(), "")
        return RedirectResponse("/ultimate/departments", status_code=303)

    @app.get("/ultimate/departments/{department_id}", response_class=HTMLResponse)
    async def ultimate_department_detail(request: Request, department_id: str, user_session: str = Cookie(None)):
        ctx = ctx_auth(request, user_session, manager=True)
        with cx() as c:
            dep = c.execute("SELECT * FROM ultimate_departments WHERE id=?", (department_id,)).fetchone()
            rows = c.execute(
                "SELECT user_id,role FROM ultimate_department_members WHERE department_id=? ORDER BY joined_at",
                (department_id,),
            ).fetchall()
        if not dep:
            raise HTTPException(404, "Abteilung nicht gefunden.")
        member_map = {str(m.id): m for m in team_members(ctx.guild)}
        people = "".join(
            f"<div class='row'><b>{esc(member_map.get(str(x['user_id'])).display_name if member_map.get(str(x['user_id'])) else x['user_id'])}</b><span class='pill'>{esc(x['role'])}</span><form method='post' action='/ultimate/departments/{esc(department_id)}/remove'><input type='hidden' name='user_id' value='{esc(x['user_id'])}'><button class='btn danger'>Entfernen</button></form></div>"
            for x in rows
        )
        opts = "".join(f"<option value='{m.id}'>{esc(m.display_name)}</option>" for m in team_members(ctx.guild))
        body = f"""<div class="card"><h3>👥 Mitglied hinzufügen</h3><form method="post" action="/ultimate/departments/{esc(department_id)}/add" class="form">
          <select class="select" name="user_id" required>{opts}</select><select class="select" name="role"><option>member</option><option>lead</option><option>specialist</option></select><button class="btn primary">Hinzufügen</button></form></div>
          {card(f"<h3>{esc(dep['name'])}</h3><p class='tiny'>{esc(dep['description'])}</p>{people or '<div class=tiny>Keine Mitglieder.</div>'}")}"""
        return page(ctx, "departments", f"Abteilung · {dep['name']}", "Mitglieder und Zuständigkeiten.", body)

    @app.post("/ultimate/departments/{department_id}/add")
    async def ultimate_department_add(
        request: Request, department_id: str, user_id: str = Form(...),
        role: str = Form("member"), user_session: str = Cookie(None),
    ):
        ctx = ctx_auth(request, user_session, manager=True)
        if role not in {"member", "lead", "specialist"}:
            raise HTTPException(400, "Ungültige Abteilungsrolle.")
        with cx() as c:
            dep = c.execute("SELECT id FROM ultimate_departments WHERE id=? AND active=1", (department_id,)).fetchone()
            if not dep:
                raise HTTPException(404, "Abteilung nicht gefunden.")
            c.execute(
                "INSERT OR REPLACE INTO ultimate_department_members VALUES(?,?,?,?)",
                (department_id, str(user_id), role, iso()),
            )
        audit(ctx, "Abteilungsmitglied hinzugefügt", user_id, "", f"{department_id}/{role}")
        return RedirectResponse(f"/ultimate/departments/{dep[0]}", status_code=303)

    @app.post("/ultimate/departments/{department_id}/remove")
    async def ultimate_department_remove(
        request: Request, department_id: str, user_id: str = Form(...),
        user_session: str = Cookie(None),
    ):
        ctx = ctx_auth(request, user_session, manager=True)
        with cx() as c:
            dep = c.execute("SELECT id FROM ultimate_departments WHERE id=?", (department_id,)).fetchone()
            c.execute(
                "DELETE FROM ultimate_department_members WHERE department_id=? AND user_id=?",
                (department_id, str(user_id)),
            )
        audit(ctx, "Abteilungsmitglied entfernt", user_id, "", department_id)
        return RedirectResponse(f"/ultimate/departments/{dep[0]}" if dep else "/ultimate/departments", status_code=303)

    preserve_endpoint_names((ultimate_departments, ultimate_department_create, ultimate_department_detail, ultimate_department_add, ultimate_department_remove,), "pulse_ultimate")

"""Cases routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
    UploadFile,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/cases", response_class=ultimate.HTMLResponse)
    async def ultimate_cases(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        import pulse_realm
        rows = ultimate.case_rows(200)
        realm_counts = pulse_realm.counts(rows)
        flt = request.query_params.get("bereich", "")
        rows = [r for r in rows if pulse_realm.matches(r.get("realm"), flt)]
        cards = []
        for x in rows:
            cards.append(
                ultimate.card(f"""<div class="row"><div><b>{ultimate.esc(x['case_no'])} · {ultimate.esc(x['title'])}</b><div class="tiny">{ultimate.esc(x['subject_name'])} · {ultimate.esc(x['category'])} · <b>{ultimate.esc(pulse_realm.label(x.get('realm')))}</b></div></div>{ultimate.status_badge(x['status'])}</div>
                <div class="tiny">Priorität: {ultimate.esc(x['priority'])} · Verantwortlich: {ultimate.esc(x['assignee_name'] or 'Niemand')}</div>
                <p class="tiny">{ultimate.esc(x['description'][:400])}</p>
                <a class="btn primary" href="/ultimate/cases/{ultimate.esc(x['id'])}">Fall öffnen</a>""")
            )
        realm_bar = " · ".join(f"<a href='/ultimate/cases{'' if k == 'alle' else '?bereich=' + k}'>{ultimate.esc(label)} ({n})</a>" for k, label, n in (
            ("alle", "Alle", sum(realm_counts.values())), ("ic", "IC", realm_counts["ic"]), ("ooc", "OOC", realm_counts["ooc"]), ("offen", "Nicht zugeordnet", realm_counts["offen"])))
        body = f"""<div class="tiny" style="margin-bottom:8px">Bereich: {realm_bar}</div><div class="card"><h3>🚨 Neuen Fall anlegen</h3><form class="form" method="post" action="/ultimate/cases/create">
            <span class="tiny">Bereich{__import__("pulse_help").tip("realm")}</span><select class="select" name="realm" required aria-label="Bereich"><option value="">IC oder OOC wählen …</option><option value="ic">IC (im Spiel)</option><option value="ooc">OOC (Discord / außerhalb des Spiels)</option></select>
            <input class="input" name="title" placeholder="Falltitel" maxlength="160" required>
            <select class="select" name="category"><option>general</option><option>moderation</option><option>team</option><option>support</option><option>recruiting</option><option>security</option><option>roblox</option></select>
            <select class="select" name="priority"><option>normal</option><option>low</option><option>high</option><option>urgent</option></select>
            <input class="input" name="subject_name" placeholder="Betroffene Person / Spieler">
            <input class="input" name="subject_id" placeholder="Discord-/Roblox-ID">
            <textarea class="ta span2" name="description" maxlength="5000" placeholder="Sachverhalt..."></textarea>
            <button class="btn primary span2">Fall erstellen</button></form></div>
            <div class="grid g2" style="margin-top:13px">{"".join(cards) or ultimate.card("<div class=tiny>Keine Fälle.</div>")}</div>"""
        return ultimate.page(ctx, "cases", "Fallverwaltung", "PX-Fälle mit Priorität, Verantwortlichen, Timeline und Beweisen.", body)

    @app.post("/ultimate/cases/create")
    async def ultimate_case_create(
        request: Request,
        title: str = ultimate.Form(...), category: str = ultimate.Form("general"),
        priority: str = ultimate.Form("normal"), subject_name: str = ultimate.Form(""),
        subject_id: str = ultimate.Form(""), description: str = ultimate.Form(""), realm: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        if priority not in ultimate._PRIORITY or not title.strip():
            raise ultimate.HTTPException(400, "Ungültige Falldaten.")
        import pulse_realm
        try:
            realm = pulse_realm.normalize(realm)  # leer bleibt für ältere Aufrufer erlaubt, ein ungültiger Wert nicht
        except ValueError as exc:
            raise ultimate.HTTPException(400, str(exc))
        now_s = ultimate.iso()
        case_id = ultimate.uid("case")
        number = ultimate.case_number()
        with ultimate.cx() as c:
            c.execute(
                """INSERT INTO ultimate_cases(id,case_no,title,category,priority,status,subject_type,subject_id,
                subject_name,description,assignee_id,assignee_name,created_by_id,created_by_name,created_at,updated_at,closed_at,realm)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (case_id, number, title.strip()[:160], category[:40], priority, "open",
                 "player" if category == "roblox" else "team", subject_id[:100],
                 subject_name[:160], description[:5000], None, "", str(ctx.user["id"]),
                 ctx.user.get("global_name") or ctx.user.get("username") or "Team",
                 now_s, now_s, None, realm),
            )
        ultimate.add_case_event(case_id, ctx, "created", description[:1000] or "Fall erstellt")
        ultimate.audit(ctx, "Fall erstellt", case_id, number, f"{category}/{priority}")
        return ultimate.RedirectResponse("/ultimate/cases", status_code=303)

    @app.post("/ultimate/cases/{case_id}/realm")
    async def ultimate_case_realm(request: Request, case_id: str, realm: str = ultimate.Form(...), user_session: str = ultimate.Cookie(None)):
        """#50: assign or correct the IC/OOC area of one case (leadership)."""
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        import pulse_realm
        try:
            value = pulse_realm.normalize(realm, allow_empty=False)
        except ValueError as exc:
            raise ultimate.HTTPException(400, str(exc))
        with ultimate.cx() as c:
            row = c.execute("SELECT case_no FROM ultimate_cases WHERE id=?", (case_id,)).fetchone()
            if not row:
                raise ultimate.HTTPException(404, "Fall nicht gefunden.")
            c.execute("UPDATE ultimate_cases SET realm=?, updated_at=? WHERE id=?", (value, ultimate.iso(), case_id))
        ultimate.add_case_event(case_id, ctx, "updated", f"Bereich: {pulse_realm.label(value)}")
        ultimate.audit(ctx, "Fall-Bereich gesetzt", case_id, row["case_no"], value)
        return ultimate.RedirectResponse(f"/ultimate/cases/{case_id}", status_code=303)

    @app.get("/ultimate/cases/{case_id}", response_class=ultimate.HTMLResponse)
    async def ultimate_case_detail(request: Request, case_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            case = c.execute("SELECT * FROM ultimate_cases WHERE id=?", (case_id,)).fetchone()
            events = c.execute(
                "SELECT * FROM ultimate_case_events WHERE case_id=? ORDER BY created_at DESC LIMIT 100",
                (case_id,),
            ).fetchall()
            attachments = c.execute(
                "SELECT * FROM ultimate_attachments WHERE owner_type='case' AND owner_id=? ORDER BY created_at DESC",
                (case_id,),
            ).fetchall()
            players = c.execute(
                """SELECT p.*,cp.relation FROM ultimate_case_players cp
                   JOIN ultimate_roblox_profiles p ON p.roblox_id=cp.roblox_id
                   WHERE cp.case_id=?""",
                (case_id,),
            ).fetchall()
        if not case:
            raise ultimate.HTTPException(404, "Fall nicht gefunden.")
        ev = "".join(f"<div class='row'><div><b>{ultimate.esc(x['event_type'])}</b><div class='tiny'>{ultimate.esc(x['details'])}</div></div><span class='tiny'>{ultimate.esc(x['created_at'])}</span></div>" for x in events)
        att = "".join(f"<div class='row'><a href='/ultimate/cases/{ultimate.esc(case_id)}/attachments/{x['id']}'>📎 {ultimate.esc(x['original_name'])}</a><span class='tiny'>{x['size_bytes']} B · {ultimate.esc(x['sha256'][:12])}</span></div>" for x in attachments) or "<div class='tiny'>Keine Beweise/Dateien.</div>"
        pls = "".join(f"<div class='row'><span>🎮 {ultimate.esc(x['display_name'])} (@{ultimate.esc(x['username'])})</span><span class='pill'>{ultimate.esc(x['status'])}</span></div>" for x in players) or "<div class='tiny'>Keine Roblox-Spieler verknüpft.</div>"
        body = f"""<div class="grid g2">
          {ultimate.card(f"<div class=row><b>{ultimate.esc(case['case_no'])}</b>{ultimate.status_badge(case['status'])}</div><h2>{ultimate.esc(case['title'])}</h2><p class=tiny>{ultimate.esc(case['description'])}</p><div class=tiny>Priorität: {ultimate.esc(case['priority'])} · Bearbeiter: {ultimate.esc(case['assignee_name'] or 'Niemand')}</div>")}
          {ultimate.card(f"""<h3>🎮 Roblox-Akte</h3>{pls}
            <form method="post" action="/ultimate/cases/{ultimate.esc(case_id)}/players/add" class="form" style="margin-top:10px">
              <input class="input" name="roblox_id" placeholder="Roblox-ID" required>
              <select class="select" name="relation"><option>subject</option><option>witness</option><option>reporter</option></select>
              <button class="btn primary">Verknüpfen</button>
            </form>""")}
        </div>
        <div class="grid g2" style="margin-top:13px">
          {ultimate.card(f"<h3>🕵 Timeline</h3>{ev or '<div class=tiny>Keine Ereignisse.</div>'}")}
          {ultimate.card(f"<h3>📎 Beweise</h3>{att}<a class='btn primary' href='/ultimate/cases/{ultimate.esc(case_id)}/upload'>Datei hinzufügen</a>")}
        </div>
        {__import__("pulse_case_report").detail_card(case_id, case["status"], ultimate.esc)}
        {ultimate.card(f"""<form class="form" method="post" action="/ultimate/cases/{ultimate.esc(case_id)}/update">
          <select class="select" name="status">{"".join(f"<option {'selected' if s==case['status'] else ''}>{s}</option>" for s in ultimate._CASE_STATUSES)}</select>
          <select class="select" name="priority">{"".join(f"<option {'selected' if p==case['priority'] else ''}>{p}</option>" for p in ultimate._PRIORITY)}</select>
          <input class="input" name="assignee_name" value="{ultimate.esc(case['assignee_name'])}" placeholder="Bearbeitername">
          <button class="btn primary">Fall aktualisieren</button>
        </form>""")}"""
        return ultimate.page(ctx, "cases", f"Fall {case['case_no']}", "Fallakte mit Timeline und Beweisverwaltung.", body)

    @app.post("/ultimate/cases/{case_id}/update")
    async def ultimate_case_update(
        request: Request, case_id: str, status: str = ultimate.Form(...),
        priority: str = ultimate.Form(...), assignee_name: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        if status not in ultimate._CASE_STATUSES or priority not in ultimate._PRIORITY:
            raise ultimate.HTTPException(400, "Ungültiger Fallstatus.")
        with ultimate.cx() as c:
            exists = c.execute("SELECT id FROM ultimate_cases WHERE id=?", (case_id,)).fetchone()
            if not exists:
                raise ultimate.HTTPException(404, "Fall nicht gefunden.")
            closed_at = ultimate.iso() if status == "closed" else None
            c.execute(
                "UPDATE ultimate_cases SET status=?,priority=?,assignee_name=?,updated_at=?,closed_at=? WHERE id=?",
                (status, priority, assignee_name[:160], ultimate.iso(), closed_at, case_id),
            )
        ultimate.add_case_event(case_id, ctx, "updated", f"Status={status}; Priorität={priority}; Bearbeiter={assignee_name[:160]}")
        ultimate.audit(ctx, "Fall aktualisiert", case_id, "", f"{status}/{priority}")
        return ultimate.RedirectResponse(f"/ultimate/cases/{exists[0]}", status_code=303)

    @app.get("/ultimate/cases/{case_id}/upload", response_class=ultimate.HTMLResponse)
    async def ultimate_upload_page(request: Request, case_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        body = f"""<div class="card"><h2>📎 Beweis anhängen</h2><form method="post" action="/ultimate/cases/{ultimate.esc(case_id)}/upload" enctype="multipart/form-data">
        <input class="input" type="file" name="file" required><p class="tiny">Maximal 10 MB.</p><button class="btn primary">Hochladen</button></form></div>"""
        return ultimate.page(ctx, "cases", "Datei hinzufügen", "Beweise werden mit Hash und Metadaten gespeichert.", body)

    @app.post("/ultimate/cases/{case_id}/upload")
    async def ultimate_upload(
        request: Request, case_id: str, file: UploadFile = ultimate.File(...),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            case_row = c.execute("SELECT id FROM ultimate_cases WHERE id=?", (case_id,)).fetchone()
        if not case_row:
            raise ultimate.HTTPException(404, "Fall nicht gefunden.")
        safe = ultimate.re.sub(r"[^A-Za-z0-9._-]+", "_", file.filename or "upload.bin")[:120]
        # Read at most limit+1 bytes; the per-file cap keeps this temporary buffer bounded.
        try:
            data = await file.read(ultimate.MAX_UPLOAD_BYTES + 1)
        finally:
            await file.close()
        if len(data) > ultimate.MAX_UPLOAD_BYTES:
            raise ultimate.HTTPException(413, "Datei ist größer als 10 MB.")
        digest = ultimate.hashlib.sha256(data).hexdigest()
        stored = f"{case_id}_{digest[:12]}_{safe}"
        ultimate.ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
        contained = ultimate.contained_file(ultimate.ATTACHMENTS_DIR, stored)
        if not contained:
            raise ultimate.HTTPException(400, "Ungültiger Dateiname.")
        path = ultimate.Path(contained)
        existed = path.exists()  # same case + same content = same file of an earlier upload
        path.write_bytes(data)
        try:
            with ultimate.cx() as c:
                c.execute(
                    "INSERT INTO ultimate_attachments(id,owner_type,owner_id,original_name,stored_name,content_type,size_bytes,"
                    "sha256,uploaded_by_id,uploaded_by_name,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (ultimate.uid("file"), "case", case_id, safe, stored, file.content_type or "application/octet-stream",
                     len(data), digest, str(ctx.user["id"]),
                     ctx.user.get("global_name") or ctx.user.get("username") or "Team", ultimate.iso()),
                )
        except Exception:
            if not existed:  # M-F1: no orphaned evidence file without a database entry
                path.unlink(missing_ok=True)
            raise
        ultimate.add_case_event(case_id, ctx, "attachment", safe)
        ultimate.audit(ctx, "Beweis hochgeladen", case_id, safe, f"{len(data)} Bytes · {digest[:16]}")
        return ultimate.RedirectResponse(f"/ultimate/cases/{case_row[0]}", status_code=303)

    @app.get("/ultimate/roblox", response_class=ultimate.HTMLResponse)
    async def ultimate_roblox(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            players = c.execute(
                "SELECT * FROM ultimate_roblox_profiles ORDER BY updated_at DESC LIMIT 200"
            ).fetchall()
        rows = "".join(
            ultimate.card(f"<div class=row><div><b>{esc(x['display_name'])}</b><div class=tiny>@{esc(x['username'])} · ID {esc(x['roblox_id'])}</div></div><span class='pill'>{esc(x['status'])}</span></div><div class=tiny>{esc(x['notes'][:250])}</div>")
            for x in players
        )
        body = f"""<div class="card"><h3>🎮 Roblox-Spielerakte</h3>
        <form class="form" method="post" action="/ultimate/roblox/save">
          <input class="input" name="username" placeholder="Roblox Username" required>
          <input class="input" name="roblox_id" placeholder="Roblox ID">
          <input class="input span2" name="display_name" placeholder="Display Name">
          <input class="input" name="avatar_url" placeholder="Avatar URL">
          <select class="select" name="status"><option>clear</option><option>watch</option><option>bolo</option><option>banned</option></select>
          <textarea class="ta span2" name="notes" placeholder="Interne Notizen..."></textarea>
          <button class="btn primary span2">Spielerakte speichern</button>
        </form></div><div class="grid g2" style="margin-top:13px">{rows or ultimate.card("<div class=tiny>Keine Spielerakten.</div>")}</div>"""
        return ultimate.page(ctx, "roblox", "Roblox-Spielerakten", "Moderationsakte, BOLO-Status und interne Notizen.", body)

    @app.post("/ultimate/roblox/save")
    async def ultimate_roblox_save(
        request: Request, username: str = ultimate.Form(...), roblox_id: str = ultimate.Form(""),
        display_name: str = ultimate.Form(""), avatar_url: str = ultimate.Form(""),
        status: str = ultimate.Form("clear"), notes: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        clean_id = str(roblox_id).strip()
        if not clean_id.isdigit():
            raise ultimate.HTTPException(400, "Roblox-ID muss numerisch sein.")
        if status not in {"clear", "watch", "bolo", "banned"}:
            raise ultimate.HTTPException(400, "Ungültiger Spielerstatus.")
        with ultimate.cx() as c:
            c.execute(
                """INSERT OR REPLACE INTO ultimate_roblox_profiles
                (roblox_id,username,display_name,avatar_url,notes,status,updated_at)
                VALUES(?,?,?,?,?,?,?)""",
                (clean_id, username.strip()[:50], (display_name.strip() or username.strip())[:80],
                 avatar_url.strip()[:500], notes.strip()[:3000], status, ultimate.iso()),
            )
        ultimate.audit(ctx, "Roblox-Akte aktualisiert", clean_id, username.strip(), f"Status={status}")
        return ultimate.RedirectResponse("/ultimate/roblox", status_code=303)

    @app.post("/ultimate/cases/{case_id}/players/add")
    async def ultimate_case_player_add(
        request: Request, case_id: str, roblox_id: str = ultimate.Form(...),
        relation: str = ultimate.Form("subject"), user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        rid = roblox_id.strip()
        with ultimate.cx() as c:
            case = c.execute("SELECT id FROM ultimate_cases WHERE id=?", (case_id,)).fetchone()
            profile = c.execute("SELECT 1 FROM ultimate_roblox_profiles WHERE roblox_id=?", (rid,)).fetchone()
        if not case:
            raise ultimate.HTTPException(404, "Fall nicht gefunden.")
        if not rid.isdigit():
            raise ultimate.HTTPException(400, "Roblox-ID muss numerisch sein.")
        if not profile:
            raise ultimate.HTTPException(404, "Roblox-Spielerakte zuerst unter Roblox anlegen.")
        if relation not in {"subject","witness","reporter"}:
            relation = "subject"
        with ultimate.cx() as c:
            c.execute(
                "INSERT OR REPLACE INTO ultimate_case_players VALUES(?,?,?,?)",
                (case_id, rid, relation, ultimate.iso()),
            )
        ultimate.add_case_event(case_id, ctx, "player_linked", f"Roblox {rid} · {relation}")
        ultimate.audit(ctx, "Roblox-Spieler mit Fall verknüpft", case_id, rid, relation)
        return ultimate.RedirectResponse(f"/ultimate/cases/{case[0]}", status_code=303)

    preserve_endpoint_names((ultimate_cases, ultimate_case_create, ultimate_case_realm, ultimate_case_detail, ultimate_case_update, ultimate_upload_page, ultimate_upload, ultimate_roblox, ultimate_roblox_save, ultimate_case_player_add,), "pulse_ultimate")

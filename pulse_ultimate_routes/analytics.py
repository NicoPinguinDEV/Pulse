"""Analytics routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/analytics", response_class=ultimate.HTMLResponse)
    async def ultimate_analytics(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, perm="can_view_analytics")
        import webserver
        members = ultimate.team_members(ctx.guild)
        shared = ultimate.stats_context()
        stats = [(m, ultimate.member_stats(m, shared)) for m in members]
        stats.sort(key=lambda x: (-x[1]["score"], x[0].display_name.lower()))
        avg_score = round(sum(s["score"] for _, s in stats) / len(stats)) if stats else 0
        total_hours = round(sum(s["total_seconds"] for _, s in stats) / 3600, 1)
        tickets, closed_tickets = ultimate.analytics_ticket_totals(shared)
        apps = webserver.load_json(webserver.APPS_FILE, {})
        active_apps = sum(str(a.get("status")) in {"pending","in_review","interview"} for a in apps.values())
        top = "".join(
            f"<div class='row'><b>#{i} {esc(m.display_name)}</b><span>{s['score']}/100 · {s['total_seconds']//3600}h</span></div>"
            for i,(m,s) in enumerate(stats[:10],1)
        ) or "<div class='tiny'>Keine Teamdaten.</div>"
        body = f"""<div class='grid g4'>
          {ultimate.card(f"<div class='tiny'>Team-Score</div><div class='metric'>{avg_score}/100</div>")}
          {ultimate.card(f"<div class='tiny'>Gesamtdienstzeit</div><div class='metric'>{total_hours}h</div>")}
          {ultimate.card(f"<div class='tiny'>Tickets</div><div class='metric'>{tickets}</div>")}
          {ultimate.card(f"<div class='tiny'>Bewerbungen offen</div><div class='metric'>{active_apps}</div>")}
        </div>
        <div class='grid g2' style='margin-top:13px'>
          {ultimate.card("<h3 style='margin-top:0'>🏆 Team-Leaderboard</h3>"+top)}
          {ultimate.card(f"<h3 style='margin-top:0'>🎫 Ticket-Leistung</h3><div class='metric'>{closed_tickets}</div><div class='tiny'>geschlossene Tickets im aktuellen Datenbestand</div><div class='progress' style='margin-top:10px'><div style='width:{round(closed_tickets/max(1,tickets)*100)}%'></div></div>")}
        </div>"""
        return ultimate.page(ctx, "analytics", "Analytics", "Leistung, Support, Dienstzeit und Team-Trends.", body)

    @app.post("/ultimate/team/status")
    async def ultimate_team_status(
        request: Request,
        internal_status: str = ultimate.Form(...),
        internal_message: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session)
        allowed_status = {"available","service","break","training","admin","unavailable"}
        if internal_status not in allowed_status:
            raise ultimate.HTTPException(400, "Ungültiger Status.")
        ultimate.ensure_profile(ctx.guild.get_member(int(ctx.user["id"])))
        with ultimate.cx() as c:
            c.execute(
                "UPDATE ultimate_profiles SET internal_status=?,internal_message=?,updated_at=? WHERE user_id=?",
                (internal_status, internal_message[:300], ultimate.iso(), str(ctx.user["id"])),
            )
        ultimate.audit(ctx, "Eigener Teamstatus geändert", str(ctx.user["id"]), "", internal_status)
        return ultimate.RedirectResponse("/ultimate/team", status_code=303)

    @app.post("/ultimate/certificates/create")
    async def ultimate_certificate_create(
        request: Request,
        user_id: str = ultimate.Form(...),
        title: str = ultimate.Form(...),
        score: int = ultimate.Form(0),
        valid_until: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        member_id = ultimate.member_path_id(user_id)
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_certificates(id,user_id,title,score,issuer_id,issuer_name,issued_at,valid_until)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (ultimate.uid("cert"), str(user_id), title.strip()[:160], max(0,min(100,score)),
                 str(ctx.user["id"]), ctx.user.get("global_name") or ctx.user.get("username") or "Team",
                 ultimate.iso(), valid_until.strip()[:80] or None),
            )
        ultimate.db.notify(user_id, "🎓 Neues Zertifikat", title.strip(), "success", f"/ultimate/team/{user_id}")
        ultimate.audit(ctx, "Zertifikat vergeben", user_id, title.strip(), f"{score}%")
        return ultimate.RedirectResponse(f"/ultimate/team/{member_id}", status_code=303)

    @app.get("/ultimate/status")
    async def ultimate_public_status(request: Request):
        import webserver
        bot = getattr(request.app.state, "bot", None)
        guild = bot.get_guild(webserver.GUILD_ID) if bot else None
        db_ok = True
        try:
            ultimate.db.init_db()
            with ultimate.db.connect() as c:
                c.execute("SELECT 1")
        except Exception:
            db_ok = False
        import pulse_security
        if not pulse_security.is_internal_client(request.client.host if request.client else None):
            return ultimate.JSONResponse({"service": "Pulse TeamOS", "status": "ok" if bot and guild and db_ok else "degraded"})
        return ultimate.JSONResponse({
            "service": "Pulse TeamOS",
            "version": getattr(webserver, "PULSE_VERSION", "unknown"),
            "status": "operational" if guild and db_ok else "degraded",
            "bot_ready": bool(bot and bot.is_ready()),
            "guild_ready": bool(guild),
            "database": "ok" if db_ok else "error",
        })

    preserve_endpoint_names((ultimate_analytics, ultimate_team_status, ultimate_certificate_create, ultimate_public_status,), "pulse_ultimate")

"""Awards routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/awards", response_class=ultimate.HTMLResponse)
    async def ultimate_awards(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        team = sorted(ultimate.team_members(ctx.guild), key=lambda m: m.display_name.lower())
        opts = "".join(f"<option value='{m.id}'>{esc(m.display_name)}</option>" for m in team)
        with ultimate.cx() as c:
            rows = c.execute("SELECT * FROM ultimate_awards ORDER BY created_at DESC LIMIT 200").fetchall()
        body = f"""<div class="card"><h3>🏆 Award vergeben</h3><form class="form" method="post" action="/ultimate/awards/create">
          <select class="select" name="user_id" required>{opts}</select><input class="input" name="icon" value="🏆">
          <input class="input" name="title" placeholder="Mitarbeiter des Monats" required><input class="input" name="period" placeholder="Oktober 2026">
          <textarea class="ta span2" name="description" placeholder="Begründung"></textarea><button class="btn primary span2">Award vergeben</button></form></div>
          <div class='grid g3' style='margin-top:13px'>{''.join(ultimate.card(f"<div class=metric>{esc(x['icon'])}</div><b>{esc(x['title'])}</b><div class=tiny>{esc(x['description'])} · {esc(x['period'])}</div>") for x in rows) or ultimate.card("<div class=tiny>Keine Awards.</div>")}</div>"""
        return ultimate.page(ctx, "awards", "Awards & Auszeichnungen", "Mitarbeiter des Monats, Meilensteine und besondere Leistungen.", body)

    @app.post("/ultimate/awards/create")
    async def ultimate_award_create(
        request: Request, user_id: str = ultimate.Form(...), title: str = ultimate.Form(...),
        description: str = ultimate.Form(""), icon: str = ultimate.Form("🏆"), period: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_awards VALUES(?,?,?,?,?,?,?,?,?)",
                (ultimate.uid("award"), str(user_id), title.strip()[:160], description[:1000],
                 icon[:4] or "🏆", period[:80], str(ctx.user["id"]),
                 ctx.user.get("global_name") or ctx.user.get("username") or "Team", ultimate.iso()),
            )
        ultimate.db.notify(user_id, "🏆 Neue Auszeichnung", title.strip(), "success", "/ultimate/team/" + str(user_id))
        ultimate.audit(ctx, "Award vergeben", user_id, title.strip(), period)
        return ultimate.RedirectResponse("/ultimate/awards", status_code=303)

    # ------------------------------------------------------------------ automations (one engine, 7.18 editor)
    LEGACY_ACTIONS = ["notify_managers", "notify_team", "create_case", "create_task", "team_report", "notify_user",
                      "ticket_sla_alert", "inactivity_report", "probation_report"]

    preserve_endpoint_names((ultimate_awards, ultimate_award_create,), "pulse_ultimate")
    return (LEGACY_ACTIONS,)

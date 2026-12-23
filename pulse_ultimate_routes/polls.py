"""Polls routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/polls", response_class=ultimate.HTMLResponse)
    async def ultimate_polls(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        with ultimate.cx() as c:
            c.execute(
                "UPDATE ultimate_polls SET active=0 WHERE active=1 AND ends_at IS NOT NULL AND ends_at != '' AND ends_at <= ?",
                (ultimate.iso(),),
            )
            polls = [dict(r) for r in c.execute(
                "SELECT * FROM ultimate_polls WHERE active=1 ORDER BY created_at DESC LIMIT 100"
            ).fetchall()]
        cards = []
        for p in polls:
            options = ultimate.json.loads(p["options_json"])
            result = ultimate.poll_results(p["id"])
            opts = ""
            for i, option in enumerate(options):
                opts += f"<label class='row'><input type='checkbox' name='option' value='{i}'> {ultimate.esc(option)} <span class='pill'>{result.get(i,0)}</span></label>"
            cards.append(ultimate.card(f"<h3>{ultimate.esc(p['title'])}</h3><div class='tiny'>{ultimate.esc(p['description'])}</div><form method='post' action='/ultimate/polls/{p['id']}/vote'>{opts}<button class='btn primary'>Abstimmen</button></form>"))
        create_form = ""
        if ctx.perms.get("can_promote") or ctx.perms.get("is_admin"):
            create_form = """<div class="card"><h3>🗳 Abstimmung erstellen</h3><form class="form" method="post" action="/ultimate/polls/create">
            <input class="input" name="title" placeholder="Frage" required><input class="input" name="poll_type" value="single">
            <input class="input span2" name="options" placeholder="Option A | Option B | Option C" required>
            <input class="input" name="ends_at" placeholder="optional ISO-Datum"><label><input type="checkbox" name="anonymous"> anonym</label>
            <button class="btn primary span2">Erstellen</button></form></div>"""
        body = f"{create_form}<div class='grid g2' style='margin-top:13px'>{''.join(cards) or ultimate.card('<div class=tiny>Keine aktiven Abstimmungen.</div>')}</div>"
        return ultimate.page(ctx, "polls", "Abstimmungen", "Teamentscheidungen, Feedback und Beteiligung.", body)

    @app.post("/ultimate/polls/create")
    async def ultimate_poll_create(
        request: Request, title: str = ultimate.Form(...), poll_type: str = ultimate.Form("single"),
        options: str = ultimate.Form(...), ends_at: str = ultimate.Form(""),
        anonymous: bool = ultimate.Form(False), user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        opts = [x.strip()[:200] for x in options.split("|") if x.strip()]
        if poll_type not in ultimate._POLL_TYPES or len(opts) < 2 or len(opts) > 10:
            raise ultimate.HTTPException(400, "Bitte 2 bis 10 Optionen angeben.")
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_polls VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ultimate.uid("poll"), title.strip()[:160], "", poll_type, ultimate.json.dumps(opts, ensure_ascii=False),
                 ends_at.strip()[:80] or None, int(anonymous), str(ctx.user["id"]),
                 ctx.user.get("global_name") or ctx.user.get("username") or "Team", ultimate.iso(), 1),
            )
        ultimate.audit(ctx, "Abstimmung erstellt", "", title.strip(), "")
        return ultimate.RedirectResponse("/ultimate/polls", status_code=303)

    @app.post("/ultimate/polls/{poll_id}/vote")
    async def ultimate_poll_vote(request: Request, poll_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        form = await request.form()
        choices = form.getlist("option")
        try:  # one voting rule for dashboard and Discord (#44)
            selected = ultimate.cast_poll_vote(poll_id, ctx.user["id"], choices)
        except ultimate.PollError as exc:
            raise ultimate.HTTPException(exc.status, exc.message)
        ultimate.audit(ctx, "Abstimmung abgegeben", poll_id, "", f"Optionen={selected}")
        return ultimate.RedirectResponse("/ultimate/polls", status_code=303)

    preserve_endpoint_names((ultimate_polls, ultimate_poll_create, ultimate_poll_vote,), "pulse_ultimate")

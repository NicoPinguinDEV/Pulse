"""Polls routes for pulse_ultimate."""

from pulse_ultimate import (
    Cookie,
    Form,
    HTMLResponse,
    HTTPException,
    PollError,
    RedirectResponse,
    Request,
    _POLL_TYPES,
    audit,
    card,
    cast_poll_vote,
    ctx_auth,
    cx,
    esc,
    iso,
    json,
    page,
    poll_results,
    uid,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/polls", response_class=HTMLResponse)
    async def ultimate_polls(request: Request, user_session: str = Cookie(None)):
        ctx = ctx_auth(request, user_session)
        with cx() as c:
            c.execute(
                "UPDATE ultimate_polls SET active=0 WHERE active=1 AND ends_at IS NOT NULL AND ends_at != '' AND ends_at <= ?",
                (iso(),),
            )
            polls = [dict(r) for r in c.execute(
                "SELECT * FROM ultimate_polls WHERE active=1 ORDER BY created_at DESC LIMIT 100"
            ).fetchall()]
        cards = []
        for p in polls:
            options = json.loads(p["options_json"])
            result = poll_results(p["id"])
            opts = ""
            for i, option in enumerate(options):
                opts += f"<label class='row'><input type='checkbox' name='option' value='{i}'> {esc(option)} <span class='pill'>{result.get(i,0)}</span></label>"
            cards.append(card(f"<h3>{esc(p['title'])}</h3><div class='tiny'>{esc(p['description'])}</div><form method='post' action='/ultimate/polls/{p['id']}/vote'>{opts}<button class='btn primary'>Abstimmen</button></form>"))
        create_form = ""
        if ctx.perms.get("can_promote") or ctx.perms.get("is_admin"):
            create_form = """<div class="card"><h3>🗳 Abstimmung erstellen</h3><form class="form" method="post" action="/ultimate/polls/create">
            <input class="input" name="title" placeholder="Frage" required><input class="input" name="poll_type" value="single">
            <input class="input span2" name="options" placeholder="Option A | Option B | Option C" required>
            <input class="input" name="ends_at" placeholder="optional ISO-Datum"><label><input type="checkbox" name="anonymous"> anonym</label>
            <button class="btn primary span2">Erstellen</button></form></div>"""
        body = f"{create_form}<div class='grid g2' style='margin-top:13px'>{''.join(cards) or card('<div class=tiny>Keine aktiven Abstimmungen.</div>')}</div>"
        return page(ctx, "polls", "Abstimmungen", "Teamentscheidungen, Feedback und Beteiligung.", body)

    @app.post("/ultimate/polls/create")
    async def ultimate_poll_create(
        request: Request, title: str = Form(...), poll_type: str = Form("single"),
        options: str = Form(...), ends_at: str = Form(""),
        anonymous: bool = Form(False), user_session: str = Cookie(None),
    ):
        ctx = ctx_auth(request, user_session, manager=True)
        opts = [x.strip()[:200] for x in options.split("|") if x.strip()]
        if poll_type not in _POLL_TYPES or len(opts) < 2 or len(opts) > 10:
            raise HTTPException(400, "Bitte 2 bis 10 Optionen angeben.")
        with cx() as c:
            c.execute(
                "INSERT INTO ultimate_polls VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (uid("poll"), title.strip()[:160], "", poll_type, json.dumps(opts, ensure_ascii=False),
                 ends_at.strip()[:80] or None, int(anonymous), str(ctx.user["id"]),
                 ctx.user.get("global_name") or ctx.user.get("username") or "Team", iso(), 1),
            )
        audit(ctx, "Abstimmung erstellt", "", title.strip(), "")
        return RedirectResponse("/ultimate/polls", status_code=303)

    @app.post("/ultimate/polls/{poll_id}/vote")
    async def ultimate_poll_vote(request: Request, poll_id: str, user_session: str = Cookie(None)):
        ctx = ctx_auth(request, user_session)
        form = await request.form()
        choices = form.getlist("option")
        try:  # one voting rule for dashboard and Discord (#44)
            selected = cast_poll_vote(poll_id, ctx.user["id"], choices)
        except PollError as exc:
            raise HTTPException(exc.status, exc.message)
        audit(ctx, "Abstimmung abgegeben", poll_id, "", f"Optionen={selected}")
        return RedirectResponse("/ultimate/polls", status_code=303)

    preserve_endpoint_names((ultimate_polls, ultimate_poll_create, ultimate_poll_vote,), "pulse_ultimate")

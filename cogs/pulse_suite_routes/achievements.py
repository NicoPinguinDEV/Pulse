"""Achievements routes for the Pulse suite."""

from cogs.pulse_suite import (
    Cookie,
    HTMLResponse,
    Request,
    achievement_texts,
    auth,
    esc,
    members,
    page,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite/achievements",response_class=HTMLResponse)
    async def achievements_page(request:Request,user_session:str=Cookie(None)):
        ctx=auth(request,user_session);web=webserver;cards=[]
        team_members=members(ctx.guild,web)
        achievement_rows=achievement_texts(team_members,web)
        for m in team_members:cards.append(f'<div class=card><h3>{esc(m.display_name)}</h3><div>{achievement_rows.get(str(m.id), "")}</div></div>')
        return page(ctx,"ach","Team-Erfolge","100 Tickets · 50 Dienststunden · 30 Bewerbungen · Warnfreiheit",f'<div class="grid g3">{"".join(cards)}</div>')

    preserve_endpoint_names((achievements_page,), "cogs.pulse_suite", "register_routes")

"""Independent mobile-first Pulse dashboard.

This module adds its own route and compact layout. Existing desktop pages,
routes, navigation and data stores remain unchanged.
"""
from fastapi import Cookie, Form, HTTPException, Request
from fastapi.responses import HTMLResponse


def can_view_mobile_shifts(perms):
    """Match the existing /team-status visibility rule."""
    return bool(perms.get("can_view_team_status") or perms.get("can_promote") or perms.get("is_admin"))


def mobile_navigation(perms, melonly_allowed, shifts_allowed=None):
    if shifts_allowed is None:
        shifts_allowed = can_view_mobile_shifts(perms)
    items = [
        ("home", "Start", "/mobile", "⌂"),
        ("team", "Team", "/mobile?view=team", "♟"),
    ]
    if shifts_allowed:
        items.append(("shifts", "Schichten", "/mobile?view=shifts", "◷"))
    if melonly_allowed:
        items.append(("melonly", "Melonly", "/melonly", "▣"))
    return tuple(items)


def _records(ws, ctx):
    guild = ctx.guild
    roles = ws.ordered_team_role_ids(guild, ctx.config.get("team_role_ids", []))
    allowed = set(roles)
    shifts = ws.load_shifts()
    active = shifts.get("active_shifts", {}) if isinstance(shifts, dict) else {}
    if not isinstance(active, dict):
        active = {}
    actor_rank = ws.team_rank(ctx.member, roles, guild) if ctx.member else -1
    admin = bool(ctx.perms.get("is_admin"))
    result = []
    for member in getattr(guild, "members", ()) or ():
        if getattr(member, "bot", False):
            continue
        member_roles = [role for role in (getattr(member, "roles", ()) or ()) if getattr(role, "id", None) in allowed]
        if not member_roles:
            continue
        role = max(member_roles, key=lambda item: getattr(item, "position", 0))
        rank = ws.team_rank(member, roles, guild)
        shift = active.get(str(member.id))
        result.append({
            "id": int(member.id),
            "name": str(getattr(member, "display_name", None) or getattr(member, "name", "Mitglied")),
            "role": str(getattr(role, "name", "Team")),
            "rank": rank,
            "shift": shift if isinstance(shift, dict) else None,
            "can_manage": bool(ctx.perms.get("can_promote") and (admin or (ctx.member and actor_rank > rank))),
        })
    result.sort(key=lambda item: (-item["rank"], item["name"].casefold()))
    return result, active


def _duration(ws, shift):
    if not shift:
        return "Nicht im Dienst"
    label = "Pause" if shift.get("status") == "break" else "Im Dienst"
    try:
        return f"{label} · {ws.fmt_duration(ws.shift_elapsed(shift))}"
    except Exception:
        return label


def _layout(title, active, user_name, guild_name, body, navigation):
    import html
    e = html.escape
    nav = []
    for key, label, href, icon in navigation:
        cls = " active" if key == active else ""
        current = ' aria-current="page"' if key == active else ""
        nav.append(f'<a class="nav{cls}" href="{e(href, quote=True)}"{current}><b>{e(icon)}</b><span>{e(label)}</span></a>')
    css = """
    :root{color-scheme:dark;--bg:#0d1118;--panel:#171d27;--line:#2b3544;--text:#f4f6f9;--muted:#9ba8b8;--accent:#ff8069;--green:#42c58b;--amber:#eab45b}
    *{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 10% -15%,rgba(255,128,105,.13),transparent 42%),var(--bg);color:var(--text);font:15px/1.5 system-ui,sans-serif}
    a{color:inherit;text-decoration:none}button,input{font:inherit}.page{max-width:760px;margin:auto;padding:22px 16px 104px}
    .head{display:flex;align-items:center;justify-content:space-between;margin-bottom:26px}.brand{display:flex;align-items:center;gap:10px}
    .logo{width:42px;height:42px;border-radius:14px;background:linear-gradient(145deg,#ff9a80,#eb5f4e);display:grid;place-items:center;color:#17191e;font-weight:950}
    .brandname{font-size:14px;font-weight:850}.sub{font-size:11px;color:var(--muted)}.desktop{font-size:12px;color:#ffad9c;border:1px solid #70483f;padding:8px 11px;border-radius:12px}
    .eyebrow{font-size:10px;font-weight:850;letter-spacing:.16em;text-transform:uppercase;color:var(--accent)}
    h1{font-size:clamp(25px,7vw,34px);line-height:1.12;margin:7px 0}.intro{font-size:13px;color:var(--muted);margin:0}
    .stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:22px 0}.stat,.card,.member,.shift{background:var(--panel);border:1px solid var(--line);border-radius:17px;padding:14px}
    .stat small{display:block;color:var(--muted);font-size:11px}.stat strong{font-size:24px}.cards,.list{display:grid;gap:10px}
    .card{display:flex;align-items:center;gap:13px;min-height:84px}.ico{width:44px;height:44px;border-radius:14px;background:#3b2727;color:#ff9b88;display:grid;place-items:center;font-size:21px}
    .grow{flex:1;min-width:0}.card strong{display:block;font-size:14px}.card small{display:block;color:var(--muted);font-size:12px;margin-top:3px}
    .section{display:flex;align-items:center;justify-content:space-between;margin:24px 2px 11px}.section h2{font-size:16px;margin:0}.muted{color:var(--muted);font-size:11px}
    .search{width:100%;margin:14px 0;padding:12px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--text)}
    .row{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.name{font-weight:800;font-size:14px}.role{font-size:12px;color:var(--muted);margin-top:3px}
    .pill{font-size:10px;border:1px solid var(--line);border-radius:99px;padding:5px 8px;white-space:nowrap;color:var(--muted)}
    .pill.on{color:var(--green)}.pill.break{color:var(--amber)}.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}
    .btn{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:9px 12px;border:1px solid var(--line);border-radius:11px;background:#202936;font-size:12px;font-weight:750}
    .primary{background:var(--accent);border-color:var(--accent);color:#211613}.empty,.notice{padding:16px;border:1px dashed #3b4656;border-radius:14px;color:var(--muted);font-size:12px}
    .notice{border-style:solid;border-color:#70483f;background:#291d1b;color:#ffc0b3;margin:14px 0}
    .back{display:inline-block;color:#ffad9c;font-size:12px;margin-bottom:15px}.bottom{position:fixed;left:0;right:0;bottom:0;background:#10151df2;border-top:1px solid var(--line);padding:9px 8px calc(9px + env(safe-area-inset-bottom));display:grid;grid-template-columns:repeat(auto-fit,minmax(0,1fr));gap:3px}
    .nav{display:flex;flex-direction:column;align-items:center;gap:3px;border-radius:10px;padding:6px 2px;color:var(--muted);font-size:10px;font-weight:750}.nav b{font-size:19px}.nav.active{color:#ff9b88;background:#382522}
    .footer{text-align:center;color:#667487;font-size:10px;margin-top:22px}@media(min-width:620px){.cards{grid-template-columns:repeat(2,1fr)}.stats{grid-template-columns:repeat(3,1fr)}}
    """
    return HTMLResponse(
        '<!doctype html><html lang="de"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="theme-color" content="#11151d"><meta name="robots" content="noindex,nofollow">'
        f'<title>{e(title)} · Pulse Mobile</title><style>{css}</style></head><body>'
        f'<main class="page"><header class="head"><div class="brand"><div class="logo">P</div><div><div class="brandname">PULSE MOBILE</div>'
        f'<div class="sub">{e(guild_name)} · {e(user_name)}</div></div></div><a class="desktop" href="/dashboard">Desktop ↗</a></header>'
        f'{body}<div class="footer">Pulse TeamOS · Mobile-Oberfläche</div></main>'
        f'<nav class="bottom" aria-label="Mobile Navigation">{"".join(nav)}</nav></body></html>',
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"},
    )


def register(app):
    import webserver as ws

    @app.get("/mobile", response_class=HTMLResponse)
    async def mobile_dashboard(request: Request, view: str = "home", user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        perms = ctx.perms or {}
        melonly_allowed = bool(ws.can_access_melonly(ctx))
        shifts_allowed = can_view_mobile_shifts(perms)
        navigation = mobile_navigation(perms, melonly_allowed, shifts_allowed)
        records, active_shifts = _records(ws, ctx)
        user_name = ctx.user.get("global_name") or ctx.user.get("username") or "Teammitglied"
        e = __import__("html").escape

        if view == "team":
            rows = []
            for item in records:
                shift = item["shift"]
                shift_class = "break" if shift and shift.get("status") == "break" else ("on" if shift else "")
                actions = f'<a class="btn" href="/member/{item["id"]}">Teamakte</a>'
                if item["can_manage"]:
                    actions += f'<a class="btn" href="/team/{item["id"]}/roles">Rollen verwalten</a>'
                search = e((item["name"] + " " + item["role"]).casefold(), quote=True)
                rows.append(
                    f'<article class="member" data-search="{search}"><div class="row"><div><div class="name">{e(item["name"])}</div>'
                    f'<div class="role">{e(item["role"])}</div></div><span class="pill {shift_class}">{e(_duration(ws, shift))}</span></div>'
                    f'<div class="actions">{actions}</div></article>'
                )
            listing = "".join(rows) or '<div class="empty">Keine Mitglieder mit konfigurierten Teamrollen gefunden.</div>'
            body = (
                '<a class="back" href="/mobile">← Startseite</a><div class="eyebrow">Teamverwaltung</div><h1>Teamliste</h1>'
                '<p class="intro">Kompakte Mitgliederübersicht mit Suche, Teamakten und berechtigter Rollenverwaltung.</p>'
                '<input id="teamSearch" class="search" type="search" placeholder="Teammitglied suchen …" aria-label="Teammitglied suchen">'
                f'<div class="section"><h2>Mitglieder</h2><span class="muted">{len(records)} insgesamt</span></div>'
                f'<div class="list">{listing}</div>'
                '<div class="notice">Beförderungen, Degradierungen und Team-Kicks bleiben in der vollständigen Teamverwaltung verfügbar.</div>'
                '<a class="btn primary" href="/team">Vollständige Teamverwaltung öffnen</a>'
                '<script>(function(){const i=document.getElementById("teamSearch");if(!i)return;i.addEventListener("input",function(){'
                'const q=i.value.trim().toLocaleLowerCase("de");document.querySelectorAll("[data-search]").forEach(function(r){r.hidden=!r.dataset.search.includes(q);});});})();</script>'
            )
            active, title = "team", "Teamliste"

        elif view == "shifts":
            if not shifts_allowed:
                raise HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für die Schichtübersicht.")
            running = [item for item in records if item["shift"]]
            rows = []
            for item in running:
                shift = item["shift"]
                status = "break" if shift.get("status") == "break" else "on"
                label = "Pause" if status == "break" else "Im Dienst"
                rows.append(
                    f'<article class="shift"><div class="row"><div><div class="name">{e(item["name"])}</div>'
                    f'<div class="role">{e(item["role"])}</div></div><span class="pill {status}">{label}</span></div>'
                    f'<div class="role">{e(_duration(ws, shift))}</div></article>'
                )
            own = active_shifts.get(str(ctx.user["id"]))
            if not own:
                controls = '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="start"><button class="btn primary">Dienst starten</button></form>'
            elif own.get("status") == "break":
                controls = (
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="resume"><button class="btn primary">Pause beenden</button></form>'
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="end"><button class="btn">Dienst beenden</button></form>'
                )
            else:
                controls = (
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="break"><button class="btn">Pause starten</button></form>'
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="end"><button class="btn primary">Dienst beenden</button></form>'
                )
            listing = "".join(rows) or '<div class="empty">Aktuell ist niemand aus dem Team im Dienst.</div>'
            pauses = sum(1 for item in running if item["shift"].get("status") == "break")
            body = (
                '<a class="back" href="/mobile">← Startseite</a><div class="eyebrow">Dienstzeiten</div><h1>Schichtübersicht</h1>'
                '<p class="intro">Dienste, Pausen und die eigene Schicht direkt am Handy verwalten.</p>'
                f'<div class="stats"><div class="stat"><small>Aktive Schichten</small><strong>{len(running)}</strong></div>'
                f'<div class="stat"><small>Pausen</small><strong>{pauses}</strong></div></div>'
                '<div class="section"><h2>Meine Schicht</h2></div>'
                f'<div class="shift"><div class="name">{e(_duration(ws, own))}</div><div class="actions">{controls}</div></div>'
                '<div class="section"><h2>Team im Dienst</h2></div>'
                f'<div class="list">{listing}</div><a class="btn primary" style="margin-top:14px" href="/team-status">Teamstatus öffnen</a>'
            )
            active, title = "shifts", "Schichtzeiten"

        else:
            count_active = sum(1 for item in records if item["shift"])
            cards = [
                ("Teamliste & Verwaltung", "Mitglieder, Teamakten und Rollen verwalten.", "/mobile?view=team", "♟"),
            ]
            if shifts_allowed:
                cards.append(("Schichtzeiten", "Dienste, Pausen und eigene Schichtaktionen.", "/mobile?view=shifts", "◷"))
            if melonly_allowed:
                cards.append(("Melonly", "Spielerakten, Einträge und vollständige Historie.", "/melonly", "▣"))
            quick = "".join(
                f'<a class="card" href="{e(href, quote=True)}"><span class="ico">{e(icon)}</span><span class="grow">'
                f'<strong>{e(label)}</strong><small>{e(description)}</small></span><b>›</b></a>'
                for label, description, href, icon in cards
            )
            body = (
                f'<div class="eyebrow">{e(ctx.guild_name)} · TEAMOS</div><h1>Hallo, {e(str(user_name))}.</h1>'
                '<p class="intro">Die wichtigsten Pulse-Funktionen – kompakt für unterwegs.</p>'
                f'<div class="stats"><div class="stat"><small>Teammitglieder</small><strong>{len(records)}</strong></div>'
                f'<div class="stat"><small>Im Dienst</small><strong>{count_active}</strong></div>'
                '<div class="stat"><small>Ansicht</small><strong>Mobile</strong></div></div>'
                '<div class="section"><h2>Schnellzugriff</h2><span class="muted">Mobile Ansicht</span></div>'
                f'<div class="cards">{quick}</div>'
                '<div class="section"><h2>Desktop-Version</h2></div>'
                '<p class="intro">Das normale Dashboard bleibt unverändert und ist über den Desktop-Link erreichbar.</p>'
                '<a class="btn primary" style="margin-top:14px" href="/dashboard">Normales Dashboard öffnen</a>'
            )
            active, title = "home", "Mobiles Dashboard"

        flash = f'<div class="notice" role="status">{e(ctx.msg)}</div>' if ctx.msg else ""
        return _layout(title, active, str(user_name), str(ctx.guild_name), flash + body, navigation)

    @app.post("/mobile/shift/action")
    async def mobile_shift_action(request: Request, shift_action: str = Form(...), user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        if not can_view_mobile_shifts(ctx.perms):
            raise HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für die Schichtübersicht.")
        if shift_action not in {"start", "break", "resume", "end"}:
            raise HTTPException(status_code=400, detail="Unbekannte Schichtaktion.")
        ok, message = ws.apply_shift_action(ctx.user["id"], shift_action)
        if ok:
            await ws.sync_duty_after_shift(getattr(request.app.state, "bot", None), ctx.guild, ctx.user["id"])
        return ws.back("/mobile?view=shifts", message, ok)

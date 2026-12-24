"""Tickets categories routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.post("/tickets/categories/delete")
async def pulse_ticket_category_delete(
    request: ws.Request,
    category_id: str = ws.Form(...),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, admin=True)
    if category_id in {"support", "bug", "unban", "highteam", "leadership"}:
        return ws.back("/tickets/panels", "Standardkategorien können nicht gelöscht, aber zurückgesetzt werden.", False)
    settings = ws.pulse_ticket_config()
    definitions = settings.get("ticket_categories", [])
    definitions = [item for item in definitions if isinstance(item, dict)] if isinstance(definitions, list) else []
    if not any(str(item.get("id") or "") == str(category_id) for item in definitions):
        return ws.back("/tickets/panels", "Eigene Kategorie wurde nicht gefunden.", False)
    found = False
    for item in definitions:
        if str(item.get("id") or "") == str(category_id):
            # Keep metadata so already-open or historic tickets retain their privacy and display labels.
            item["active"] = False
            if item.get("welcome_banner_file"):
                ws._remove_ticket_panel_image(item["welcome_banner_file"], f"cat-{category_id}")
                item["welcome_banner_file"] = ""
            found = True
            break
    if not found:
        return ws.back("/tickets/panels", "Eigene Kategorie wurde nicht gefunden.", False)
    settings["ticket_categories"] = definitions
    panels = settings.get("ticket_panels", [])
    if isinstance(panels, list):
        for panel in panels:
            if isinstance(panel, dict) and isinstance(panel.get("category_keys"), list):
                panel["category_keys"] = [key for key in panel["category_keys"] if str(key) != str(category_id)]
    ws.pulse_db.set_setting("ticket_system_config", settings)
    return ws.back("/tickets/panels", "Eigene Kategorie wurde deaktiviert und aus allen Panel-Auswahlen entfernt. Bestehende Tickets behalten ihre Rollen- und Kategorieinfos.", True)


@router.get("/tickets/transcript/{ticket_id}")
async def pulse_ticket_transcript(request: ws.Request, ticket_id: str, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm="can_manage_tickets")
    ticket = ws.pulse_db.get_ticket(ticket_id=ticket_id)
    if not ws.pulse_ticket_access.can_access_ticket(ctx, ticket):
        raise ws.HTTPException(status_code=404, detail="Ticket nicht gefunden.")
    transcript_name = ws.os.path.basename(str(ticket.get("transcript_path") or ""))
    if not transcript_name or transcript_name != f"{ticket_id}.txt":
        raise ws.HTTPException(status_code=404, detail="Für dieses Ticket ist kein Transkript gespeichert.")
    transcript_dir = (ws.DATA_DIR / "transcripts").resolve()
    transcript_file = (transcript_dir / transcript_name).resolve()
    if transcript_file.parent != transcript_dir or not transcript_file.is_file():
        raise ws.HTTPException(status_code=404, detail="Transkriptdatei ist nicht vorhanden.")
    return ws.FileResponse(path=str(transcript_file), media_type="text/plain; charset=utf-8", filename=transcript_name)


def _ticket_transcript_file(ticket):
    transcript_name = ws.os.path.basename(str(ticket.get("transcript_path") or ""))
    if not transcript_name or transcript_name != f"{ticket.get('id')}.txt":
        return None
    transcript_dir = (ws.DATA_DIR / "transcripts").resolve()
    transcript_file = (transcript_dir / transcript_name).resolve()
    return transcript_file if transcript_file.parent == transcript_dir and transcript_file.is_file() else None


@router.get("/tickets/transcript/{ticket_id}/view", response_class=ws.HTMLResponse)
async def pulse_ticket_transcript_view(request: ws.Request, ticket_id: str, user_session: str = ws.Cookie(None)):
    """BOT-06: the stored transcript as a readable page (the download stays at /tickets/transcript/{id})."""
    import pulse_ticket_extras
    from pulse_pro import render_pro_page
    ctx = ws.auth(request, user_session, perm="can_manage_tickets")
    ticket = ws.pulse_db.get_ticket(ticket_id=ticket_id)
    if not ws.pulse_ticket_access.can_access_ticket(ctx, ticket):
        raise ws.HTTPException(status_code=404, detail="Ticket nicht gefunden.")
    path = ws._ticket_transcript_file(ticket)
    if path is None:
        raise ws.HTTPException(status_code=404, detail="Für dieses Ticket ist kein Transkript gespeichert.")
    text = path.read_text(encoding="utf-8", errors="replace")[:2_000_000]
    body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">📄 Transkript {ws.esc(ticket_id)}</div>'
            f'<div class="pulse-section-sub">Referenz <code>TK:{ws.esc(ticket_id)}</code> · {ws.esc(ticket.get("user_name"))} · {ws.esc(ticket.get("category"))} · geschlossen {ws.esc(str(ticket.get("closed_at") or "")[:16])}</div></div>'
            f'<div class="flex gap-2"><a class="pulse-btn ghost" href="/tickets?status=closed">← Tickets</a>'
            f'<a class="pulse-btn ghost" href="/tickets/transcript/{ws.quote(ticket_id)}">⬇ Download</a></div></div>'
            '<style>.tr-msg{padding:8px 10px;border-radius:10px;background:var(--surface2);margin-bottom:6px}.tr-meta{font-size:11px;color:var(--muted)}'
            '.tr-meta b{color:inherit}.tr-text{font-size:13px;white-space:pre-wrap;word-break:break-word}.tr-line{font-size:11px;color:var(--muted);margin:4px 0}</style>'
            f'<section class="pulse-card"><div class="pulse-card-b">{pulse_ticket_extras.transcript_html(text)}</div></section>')
    import sys
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], f"Transkript {ticket_id}", ctx, "tickets", body))


def _checklist_ctx(request, user_session):
    ctx = ws.auth(request, user_session, perm=None)
    if not (ctx.perms.get("is_admin") or ctx.perms.get("can_promote")):
        raise ws.HTTPException(status_code=403, detail="On- und Offboarding verwaltet die Leitung.")
    return ctx


@router.get("/team/checklists", response_class=ws.HTMLResponse)
async def team_checklists_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    """BOT-11: open on-/offboarding checklists; leadership ticks steps and assigns mentors."""
    import sys

    import pulse_checklists as pc
    from pulse_pro import render_pro_page
    ctx = ws._checklist_ctx(request, user_session)
    team_ids = set(int(x) for x in ctx.config.get("team_role_ids", []) if str(x).isdigit())
    team = sorted((m for m in getattr(ctx.guild, "members", []) if not m.bot and any(r.id in team_ids for r in m.roles)),
                  key=lambda m: m.display_name.lower())

    def card(item):
        steps = "".join(
            f'<form method="post" action="/team/checklists/toggle" class="flex items-center gap-2">'
            f'<input type="hidden" name="checklist_id" value="{ws.esc(item["id"])}"><input type="hidden" name="step" value="{ws.esc(s["key"])}">'
            f'<button class="pulse-btn ghost" type="submit" aria-pressed="{"true" if s["done"] else "false"}">{"✅" if s["done"] else "⬜"}</button>'
            f'<span class="text-xs">{ws.esc(s["label"])}{" · " + ws.esc(s["done"]["by"]) if s["done"] else ""}</span></form>'
            for s in item["steps"])
        mentor = ""
        if item["kind"] == "onboarding":
            options = "".join(f'<option value="{m.id}"{" selected" if str(m.id) == str(item.get("mentor_id")) else ""}>{ws.esc(m.display_name)}</option>'
                              for m in team if str(m.id) != str(item["user_id"]))
            mentor = (f'<form method="post" action="/team/checklists/mentor" class="flex flex-wrap gap-2 items-center mt-2">'
                      f'<input type="hidden" name="checklist_id" value="{ws.esc(item["id"])}">'
                      f'<select name="mentor_id" class="pulse-input" style="width:auto" aria-label="Mentor wählen"><option value="">Mentor wählen…</option>{options}</select>'
                      f'<button class="pulse-btn ghost" type="submit">Speichern</button></form>')
        title = "🟢 Onboarding" if item["kind"] == "onboarding" else "🚪 Offboarding"
        return (f'<section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">{title} · {ws.esc(item["user_name"])}</div>'
                f'<div class="pulse-section-sub">seit {ws.time_tag(item["created_at"])} · {item["progress"]}/{len(item["steps"])} erledigt'
                f'{" · Mentor: " + ws.esc(item["mentor_name"]) if item.get("mentor_name") else ""}</div></div>'
                f'<a class="pulse-btn ghost" href="/member/{ws.esc(item["user_id"])}">Teamakte</a></div>'
                f'<div class="pulse-card-b space-y-1">{steps}{mentor}</div></section>')
    open_items = pc.list_open()
    done_items = pc.list_done()
    body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">☑ On- &amp; Offboarding</div>'
            f'<div class="pulse-section-sub">Checklisten entstehen automatisch beim Teambeitritt und -austritt. Team-Offboarding entfernt nur Teamrollen – kein Server-Kick.</div></div></div>'
            f'<div class="space-y-4">{"".join(card(i) for i in open_items) or ws.empty_state("Keine offenen Checklisten.", "☑")}</div>'
            + (f'<section class="pulse-card mt-4"><div class="pulse-card-h"><div class="pulse-section-title">Abgeschlossen</div></div><div class="pulse-card-b space-y-1">'
               + "".join(f'<div class="pulse-row"><div class="pulse-row-title">{"🟢" if i["kind"] == "onboarding" else "🚪"} {ws.esc(i["user_name"])}</div>'
                         f'<div class="pulse-row-meta">{ws.time_tag(i["completed_at"])}</div></div>' for i in done_items) + '</div></section>'
               if done_items else ""))
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], "On- & Offboarding", ctx, "team-checklists", body))


@router.post("/team/checklists/toggle")
async def team_checklists_toggle(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_checklists as pc
    ctx = ws._checklist_ctx(request, user_session)
    form = await request.form()
    actor = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
    try:
        item = pc.toggle(str(form.get("checklist_id") or ""), str(form.get("step") or ""), actor)
    except ValueError as exc:
        return ws.back("/team/checklists", str(exc), False)
    if item.get("completed_at"):
        ws.log_audit(actor, ctx.user["id"], "Checkliste abgeschlossen", f"{item['kind']} · {item['user_name']} ({item['user_id']})")
        return ws.back("/team/checklists", f"Checkliste für {item['user_name']} abgeschlossen.")
    return ws.back("/team/checklists")


@router.post("/team/checklists/mentor")
async def team_checklists_mentor(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_checklists as pc
    ctx = ws._checklist_ctx(request, user_session)
    form = await request.form()
    mentor_id = str(form.get("mentor_id") or "")
    mentor = ctx.guild.get_member(int(mentor_id)) if mentor_id.isdigit() else None
    checklist = pc.get(str(form.get("checklist_id") or ""))
    team_ids = {int(x) for x in ctx.config.get("team_role_ids", []) if str(x).isdigit()}
    # review fix: only a team member, and not the person being onboarded
    if mentor is None or mentor.bot or not any(r.id in team_ids for r in mentor.roles) \
            or (checklist and str(checklist["user_id"]) == str(mentor.id)):
        return ws.back("/team/checklists", "Bitte ein anderes Teammitglied als Mentor wählen.", False)
    actor = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
    try:
        item = pc.set_mentor(str(form.get("checklist_id") or ""), mentor.id, mentor.display_name, actor)
    except ValueError as exc:
        return ws.back("/team/checklists", str(exc), False)
    ws.log_audit(actor, ctx.user["id"], "Mentor zugewiesen", f"{mentor.display_name} für {item['user_name']}")
    return ws.back("/team/checklists", f"{mentor.display_name} begleitet jetzt {item['user_name']}.")


def _mod_case_ctx(request, user_session):
    ctx = ws.auth(request, user_session, perm=None)
    if not (ctx.perms.get("is_admin") or ctx.perms.get("can_moderate_kicks") or ctx.perms.get("can_moderate_bans")):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir ein Moderationsrecht.")
    return ctx


@router.get("/mod-cases", response_class=ws.HTMLResponse)
async def mod_cases_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    """BOT-09: case file of the citizen moderation (/mod …) – search, pages, CSV."""
    import pulse_lists
    import pulse_mod_cases as mc
    from pulse_pro import render_pro_page
    ctx = ws._mod_case_ctx(request, user_session)
    params = pulse_lists.params(request.query_params)
    rows = pulse_lists.search(mc.list_cases(), params["q"],
                              lambda c: f"{c['id']} {c['target_name']} {c['target_id']} {c['reason']} {c['actor_name']} {c['action']}")
    page_rows, meta = pulse_lists.paginate(rows, params["page"], params["per"])
    state = {"active": ("aktiv", "warn"), "expired": ("abgelaufen", "good"), "failed": ("fehlgeschlagen", "bad")}
    items = "".join(
        f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title"><code>{ws.esc(c["id"])}</code> · '
        f'{ws.esc(mc.ACTIONS.get(c["action"], c["action"]))} · {ws.esc(c["target_name"])} <span class="pulse-row-meta">({ws.esc(c["target_id"])})</span> '
        f'<span class="pulse-pill {state.get(c["status"], ("", ""))[1]}">{ws.esc(state.get(c["status"], (c["status"], ""))[0])}</span></div>'
        f'<div class="pulse-row-meta">{ws.time_tag(c["created_at"])} · von {ws.esc(c["actor_name"])}'
        f'{" · bis " + ws.esc(str(c["expires_at"])[:16].replace("T", " ")) + " UTC" if c.get("expires_at") else ""}'
        f'{" · DM zugestellt" if c.get("dm_sent") else " · keine DM"}</div>'
        f'<div class="text-xs mt-1">{ws.esc(c["reason"])}</div>'
        + (f'<div class="text-xs mt-1">Beweis: <a class="text-indigo-500" rel="noopener noreferrer" target="_blank" href="{ws.esc(ws.safe_url(c["proof"]))}">{ws.esc(c["proof"][:80])}</a></div>'
           if c.get("proof") and ws.safe_url(c["proof"]) else "")
        + '</div></div>' for c in page_rows) or ws.empty_state("Noch keine Moderationsfälle.", "⚖")
    appeal_rows = mc.list_appeals(getattr(getattr(ctx, "guild", None), "id", None), status="pending", limit=25)
    appeal_items = "".join(
        f'<div class="pulse-row"><div class="pulse-row-main">'
        f'<div class="pulse-row-title"><code>{ws.esc(row["case_id"])}</code> · '
        f'<span class="pulse-pill warn">offen</span></div>'
        f'<div class="pulse-row-meta">Betroffene Person: {ws.esc(row["target_id"])} · '
        f'{ws.esc(row["submitted_at"][:16].replace("T", " "))} UTC · '
        f'Frist: {ws.esc(row["deadline_at"][:10])}</div>'
        f'<div class="text-xs mt-1">{ws.esc(row["reason"])}</div>'
        f'</div></div>'
        for row in appeal_rows
    ) or ws.empty_state("Keine offenen Einsprüche.", "⚖")
    appeal_section = (
        '<section class="pulse-card mb-4"><div class="pulse-card-h"><div>'
        '<div class="pulse-section-title">⚖ Offene Einsprüche</div>'
        '<div class="pulse-section-sub">Einsprüche werden von berechtigten Moderatoren geprüft. '
        'Entscheidungen lösen keine Sanktionen automatisch auf.</div></div></div>'
        f'<div class="pulse-card-b space-y-2">{appeal_items}</div></section>'
    )
    q = params["q"]
    body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">⚖ Bürger-Moderation</div>'
            f'<div class="pulse-section-sub">Fallakte aller /mod-Aktionen. Neue Fälle entstehen nur in Discord über /mod warn|timeout|kick|ban.</div></div>'
            f'<div class="flex gap-2"><a class="pulse-btn ghost" href="/mod-cases/verlauf">🗂 Gesamtverlauf</a>'
            f'<a class="pulse-btn ghost" href="/mod-cases.csv{("?q=" + ws.quote(q)) if q else ""}">⬇ CSV</a></div></div>'
            + appeal_section + __import__("pulse_views").bar("/mod-cases", ctx.user["id"], request.query_params.multi_items()) +
            f'<section class="pulse-card"><div class="pulse-card-b"><form method="get" class="pulse-search mb-4" role="search" style="max-width:none">'
            f'<span>⌕</span><input name="q" value="{ws.esc(q)}" aria-label="Fälle durchsuchen" placeholder="Fall-ID, Name, Grund, Moderator…"><button class="pulse-btn primary">Suchen</button></form>'
            f'<div class="space-y-2">{items}</div>{pulse_lists.pager("/mod-cases", meta, {"q": q})}</div></section>')
    import sys
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], "Bürger-Moderation", ctx, "mod-cases", body))


@router.get("/mod-cases.csv")
async def mod_cases_csv(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_lists
    import pulse_mod_cases as mc
    ctx = ws._mod_case_ctx(request, user_session)
    q = str(request.query_params.get("q") or "")
    rows = pulse_lists.search(mc.list_cases(), q, lambda c: f"{c['id']} {c['target_name']} {c['target_id']} {c['reason']} {c['actor_name']} {c['action']}")
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Moderationsfälle exportiert", f"{len(rows)} Fälle")
    return pulse_lists.csv_response(f"pulse_moderation_{ws.now_de().strftime('%Y-%m-%d')}.csv",
                                    ["Fall", "Aktion", "Person", "Discord-ID", "Grund", "Beweis", "Bis", "Moderator", "Erstellt", "Status"],
                                    [(c["id"], mc.ACTIONS.get(c["action"], c["action"]), c["target_name"], c["target_id"], c["reason"],
                                      c.get("proof"), c.get("expires_at"), c["actor_name"], c["created_at"], c["status"]) for c in rows])


@router.get("/mod-cases/verlauf", response_class=ws.HTMLResponse)
async def mod_cases_history_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Audit #11/#12: shared case references and one history across all case files (read-only)."""
    import pulse_case_registry as reg
    from pulse_pro import render_pro_page
    ctx = ws.auth(request, user_session, perm=None)
    kinds = reg.allowed_kinds(ctx.perms)
    if not reg.allowed_kinds(ctx.perms, include_reference_only=True):  # #116: ticket/report managers may open their references
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir ein Moderations-, Warn- oder Leitungsrecht.")
    guild_id = getattr(getattr(ctx, "guild", None), "id", None)
    ref_q = str(request.query_params.get("ref") or "").strip()[:60]
    user_q = ws.re.sub(r"\D", "", str(request.query_params.get("user") or ""))[:20]
    found = None
    notice = ""
    if ref_q:
        found = reg.resolve(ref_q, ctx.perms, guild_id=guild_id)
        if found:
            user_q = user_q or found.get("person_id", "")
        else:
            notice = "Keine sichtbare Akte zu dieser Referenz gefunden (unbekannt oder ohne Recht für diese Fallart)."
    history = reg.person_history(user_q, ctx.perms, guild_id=guild_id) if user_q else None
    if ref_q or user_q:
        ws.log_audit(ctx.user.get("global_name") or ctx.user.get("username"), ctx.user["id"], "Fall-Gesamtverlauf eingesehen",
                  f"Referenz {ref_q or '–'} · Person {user_q or '–'}")

    def row(e: dict) -> str:
        """A history event (``event`` set) or a single case from a reference lookup."""
        link = (f' · <a class="text-indigo-500" href="{ws.esc(e["url"])}">Akte öffnen</a>' if e.get("url") else "")
        appeal = f' · Einspruch: {ws.esc(e["appeal_status"])}' if e.get("appeal_status") else ""
        when = e.get("at") if "event" in e else e.get("created_at")
        actor = e.get("event_actor") if "event" in e else e.get("actor")
        detail = e.get("event_detail") if "event" in e else e.get("detail")
        step = f'<b>{ws.esc(e["event_label"])}</b> · ' if "event" in e else ""
        detail_html = f'<div class="text-xs mt-1">{ws.esc(detail)}</div>' if detail else ""
        return (f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{step}<code>{ws.esc(e["ref"])}</code> · '
                f'{ws.esc(e["kind_label"])} · {ws.esc(e["title"])} <span class="pulse-pill">{ws.esc(e["status_label"])}</span></div>'
                f'<div class="pulse-row-meta">{ws.time_tag(when) if when else "Zeit unbekannt"}'
                f'{" · von " + ws.esc(actor) if actor else ""}{appeal}{link}</div>'
                f'{detail_html}</div></div>')

    labels = ", ".join(reg.KINDS[k] for k in reg.KIND_ORDER if k in kinds)
    parts = []
    if notice:
        parts.append(f'<div class="pulse-card mb-4"><div class="pulse-card-b text-sm">{ws.esc(notice)}</div></div>')
    if found:
        parts.append(f'<section class="pulse-card mb-4"><div class="pulse-card-h"><div class="pulse-section-title">🔎 Gefundene Akte</div></div>'
                     f'<div class="pulse-card-b">{row(found)}</div></section>')
    if history is not None:
        import pulse_case_repeat
        hint = pulse_case_repeat.repeat_hint(user_q, ctx.perms, guild_id=guild_id)
        limits = (" · " + ws.esc("; ".join(hint["limits"]))) if hint["limits"] else ""
        parts.append(f'<section class="pulse-card mb-4"><div class="pulse-card-b"><b>{ws.esc(hint["text"])}</b>'
                     + (f'<div class="text-xs mt-1">{ws.esc(", ".join(hint["refs"]))}</div>' if hint["refs"] else "")
                     + f'<div class="text-xs mt-1">{ws.esc(hint["rule"])}{limits}</div></div></section>')
        missing = "".join(f'<div class="text-xs text-amber-600">⚠ {ws.esc(reg.KINDS[k])} konnte gerade nicht gelesen werden.</div>'
                          for k in history["unavailable"])
        items = "".join(row(e) for e in history["entries"]) or ws.empty_state("Keine Fälle zu dieser Person in den für dich sichtbaren Akten.", "⚖")
        parts.append(f'<section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">🗂 Gesamtverlauf · {ws.esc(user_q)}</div>'
                     f'<div class="pulse-section-sub">Neueste zuerst · {len(history["entries"])} von {history["total"]} Ereignissen · '
                     f'verknüpft nur über die gespeicherte Discord-ID</div></div></div>'
                     f'<div class="pulse-card-b space-y-2">{missing}{items}</div></section>')
    body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">🗂 Fall-Gesamtverlauf</div>'
            f'<div class="pulse-section-sub">Eine Referenz und ein Verlauf für alle Fallakten. Sichtbar für dich: {ws.esc(labels)}. '
            f'Nur lesend; jede Akte bleibt in ihrem eigenen Bereich.</div></div>'
            f'<a class="pulse-btn ghost" href="/mod-cases">⚖ Bürger-Moderation</a></div>'
            f'<section class="pulse-card mb-4"><div class="pulse-card-b"><form method="get" class="flex flex-wrap gap-2" role="search">'
            f'<input class="pulse-input" name="ref" value="{ws.esc(ref_q)}" aria-label="Fallreferenz" placeholder="Referenz, z. B. BM:MOD-1A2B3C oder PX-2026-0001">'
            f'<input class="pulse-input" name="user" value="{ws.esc(user_q)}" inputmode="numeric" aria-label="Discord-ID" placeholder="Discord-ID der Person">'
            f'<button class="pulse-btn primary">Anzeigen</button></form>'
            f'<div class="text-xs mt-2">Fallarten: BM = Bürger-Moderation, TF = Team-/Spielerfall, TW = Teamwarnung, KI = KI-Moderation.</div>'
            f'</div></section>' + "".join(parts))
    import sys
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], "Fall-Gesamtverlauf", ctx, "mod-cases", body))


def _mod_stats_bars(items, total: int) -> str:
    """Labelled horizontal bars; widths come only from the given counts."""
    rows = []
    for label, count, extra in items:
        width = round(count * 100 / total) if total else 0
        rows.append(f'<div class="mb-3"><div class="flex justify-between text-xs mb-1"><span>{ws.esc(label)}</span>'
                    f'<span class="font-semibold">{count}{ws.esc(extra)}</span></div>'
                    f'<div class="pulse-progress" role="img" aria-label="{ws.esc(label)}: {count}"><span style="width:{width}%"></span></div></div>')
    return "".join(rows)


def _mod_stats_value(value, suffix: str = "") -> str:
    return "–" if value is None else f"{value}{suffix}"


@router.get("/mod-cases/beweise", response_class=ws.HTMLResponse)
async def mod_case_evidence_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Audit #14: one evidence list per case reference (managed records plus legacy evidence, read-only)."""
    import pulse_case_evidence as ev
    from pulse_pro import render_pro_page
    ctx = ws.auth(request, user_session, perm=None)
    ref = str(request.query_params.get("ref") or "").strip()[:60]
    notice = str(request.query_params.get("msg") or "")[:200]
    guild_id = getattr(getattr(ctx, "guild", None), "id", None)
    data = ev.evidence_for(ref, ctx.perms, guild_id=guild_id) if ref else None
    body_parts = []
    if notice:
        body_parts.append(f'<div class="pulse-card mb-4"><div class="pulse-card-b text-sm">{ws.esc(notice)}</div></div>')
    if ref and not data:
        body_parts.append('<div class="pulse-card mb-4"><div class="pulse-card-b text-sm">Keine sichtbare Akte zu dieser Referenz (unbekannt oder ohne Recht für diese Fallart).</div></div>')
    if data:
        def line(item):
            label = ws.esc(item["value"][:120]) if item["kind"] != "file" else ws.esc(item["value"])
            shown = (f'<a class="text-indigo-500" rel="noopener noreferrer" target="_blank" href="{ws.esc(item["url"])}">{label}</a>'
                     if item.get("url") else label)
            removed = (f' · <b>entfernt</b> von {ws.esc(item.get("removed_by_name") or "")}: {ws.esc(item.get("remove_reason") or "")}'
                       if item.get("removed") else "")
            form = ""
            if item["source"] == "managed" and not item.get("removed"):
                form = (f'<form method="post" action="/mod-cases/beweise/remove" class="flex gap-2 mt-1">'
                        f'<input type="hidden" name="ref" value="{ws.esc(data["ref"])}"><input type="hidden" name="evidence_id" value="{ws.esc(item["id"])}">'
                        f'<input class="pulse-input" name="reason" required minlength="5" maxlength="300" aria-label="Grund der Entfernung" placeholder="Grund der Entfernung">'
                        f'<button class="pulse-btn ghost">Entfernen</button></form>')
            origin = "Altbestand" if item["source"] == "legacy" else f'hinzugefügt von {ws.esc(item.get("added_by") or "")} · {ws.esc(str(item.get("added_at") or "")[:16])}'
            return (f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{shown}</div>'
                    f'<div class="pulse-row-meta">{ws.esc(ev.KINDS.get(item["kind"], "Datei"))} · {origin}{removed}'
                    f'{(" · " + ws.esc(item["note"])) if item.get("note") else ""}</div>{form}</div></div>')
        rows = "".join(line(i) for i in data["legacy"] + data["managed"]) or ws.empty_state("Noch keine Beweise zu diesem Fall.", "📎")
        add = (f'<form method="post" action="/mod-cases/beweise/add" class="flex flex-wrap gap-2 mt-3">'
               f'<input type="hidden" name="ref" value="{ws.esc(data["ref"])}">'
               f'<select class="pulse-input" name="kind" aria-label="Art"><option value="link">Link</option><option value="text">Notiz</option></select>'
               f'<input class="pulse-input" name="value" required maxlength="{ev.MAX_LINK}" aria-label="Inhalt" placeholder="https://… oder Notiz">'
               f'<input class="pulse-input" name="note" maxlength="{ev.MAX_NOTE}" aria-label="Anmerkung" placeholder="Anmerkung (optional)">'
               f'<button class="pulse-btn primary">Beweis hinzufügen</button></form>')
        body_parts.append(f'<section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">📎 Beweise zu <code>{ws.esc(data["ref"])}</code></div>'
                          f'<div class="pulse-section-sub">{ws.esc(data["case"]["title"])} · {data["active_count"]} aktive Einträge · Entfernen bleibt nachvollziehbar</div></div></div>'
                          f'<div class="pulse-card-b space-y-2">{rows}{add}</div></section>')
    body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">📎 Fall-Beweise</div>'
            f'<div class="pulse-section-sub">Einheitliche Beweisverwaltung für alle Fallakten, für die du berechtigt bist.</div></div>'
            f'<a class="pulse-btn ghost" href="/mod-cases/verlauf">🗂 Gesamtverlauf</a></div>'
            f'<section class="pulse-card mb-4"><div class="pulse-card-b"><form method="get" class="flex flex-wrap gap-2" role="search">'
            f'<input class="pulse-input" name="ref" value="{ws.esc(ref)}" aria-label="Fallreferenz" placeholder="Referenz, z. B. BM:MOD-1A2B3C">'
            f'<button class="pulse-btn primary">Öffnen</button></form></div></section>' + "".join(body_parts))
    import sys
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], "Fall-Beweise", ctx, "mod-cases", body))



"""Tickets evidence routes and helpers."""

import webserver as ws
from pulse_discord_icons import PulseEmbed
from fastapi import APIRouter

router = APIRouter()

def _evidence_redirect(ref: str, message: str):
    """Fixed local target; the reference is re-built from a validated (kind, id) pair, never echoed as given."""
    import pulse_case_registry as reg
    parsed = reg.parse_ref(ref)
    safe_ref = reg.make_ref(*parsed) if parsed else ""
    return ws.RedirectResponse("/mod-cases/beweise?" + ws.urlencode({"ref": safe_ref, "msg": message[:200]}), status_code=303)


@router.post("/mod-cases/beweise/add")
async def mod_case_evidence_add(request: ws.Request, ref: str = ws.Form(...), kind: str = ws.Form(...), value: str = ws.Form(...),
                                note: str = ws.Form(""), user_session: str = ws.Cookie(None)):
    import pulse_case_evidence as ev
    ctx = ws.auth(request, user_session, perm=None)
    import pulse_case_registry
    if not pulse_case_registry.allowed_kinds(ctx.perms):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir ein Moderations-, Warn- oder Leitungsrecht.")
    actor = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
    try:
        item = ev.add_evidence(ref, ctx.perms, guild_id=getattr(ctx.guild, "id", None), kind=kind, value=value, note=note,
                               actor_id=ctx.user["id"], actor_name=actor)
    except PermissionError:
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir das Recht für diese Fallart.")
    except ValueError as exc:
        return ws._evidence_redirect(ref, str(exc))
    ws.log_audit(actor, ctx.user["id"], "Fall-Beweis hinzugefügt", f"{item['case_ref']} · {item['id']} · {item['kind']}")
    return ws._evidence_redirect(item["case_ref"], "Beweis hinzugefügt.")


@router.post("/mod-cases/beweise/remove")
async def mod_case_evidence_remove(request: ws.Request, ref: str = ws.Form(...), evidence_id: str = ws.Form(...),
                                   reason: str = ws.Form(...), user_session: str = ws.Cookie(None)):
    import pulse_case_evidence as ev
    ctx = ws.auth(request, user_session, perm=None)
    import pulse_case_registry
    if not pulse_case_registry.allowed_kinds(ctx.perms):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir ein Moderations-, Warn- oder Leitungsrecht.")
    actor = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
    try:
        row = ev.remove_evidence(evidence_id, ctx.perms, guild_id=getattr(ctx.guild, "id", None), reason=reason,
                                 actor_id=ctx.user["id"], actor_name=actor)
    except PermissionError:
        raise ws.HTTPException(status_code=404, detail="Beweis nicht gefunden.")
    except ValueError as exc:
        return ws._evidence_redirect(ref, str(exc))
    ws.log_audit(actor, ctx.user["id"], "Fall-Beweis entfernt", f"{row['case_ref']} · {row['id']} · {reason[:100]}")
    return ws._evidence_redirect(row["case_ref"], "Beweis entfernt (bleibt im Verlauf sichtbar).")


@router.get("/mod-cases/stats", response_class=ws.HTMLResponse)
async def mod_cases_stats_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Audit #24: moderation statistics by type, result, duration and AutoMod quality (read-only, one guild)."""
    import pulse_mod_stats as ms
    from pulse_pro import render_pro_page
    ctx = ws._mod_case_ctx(request, user_session)
    days = ms.normalize_period(request.query_params.get("days"))
    stats = ms.collect(ws.GUILD_ID, days)
    aria_current = ' aria-current="page"'
    periods = "".join(
        f'<a class="pulse-btn {"primary" if p == days else "ghost"}" href="/mod-cases/stats?days={p}"'
        f'{aria_current if p == days else ""}>{p} Tage</a>' for p in ms.PERIODS)
    head = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">📊 Moderationsstatistik</div>'
            f'<div class="pulse-section-sub">Auswertung der /mod-Fälle und AutoMod-Maßnahmen dieses Servers. '
            f'Nur gespeicherte Daten; Testtreffer zählen nicht als Maßnahme.</div></div>'
            f'<div class="flex flex-wrap gap-2" role="group" aria-label="Zeitraum">{periods}'
            f'<a class="pulse-btn ghost" href="/mod-cases">⚖ Fallakte</a>'
            f'<a class="pulse-btn ghost" href="/mod-cases/stats.csv?days={days}">⬇ CSV</a></div></div>')
    if not stats.get("available"):
        body = head + f'<section class="pulse-card"><div class="pulse-card-b">{ws.empty_state(stats.get("reason", "Keine Daten."), "⚠")}</div></section>'
    elif not stats["has_data"]:
        body = head + f'<section class="pulse-card"><div class="pulse-card-b">{ws.empty_state(f"In den letzten {days} Tagen gab es keine Moderationsfälle und keine AutoMod-Treffer.", "📊")}</div></section>'
    else:
        c, a = stats["cases"], stats["automod"]

        def delta(value):
            return "±0" if value == 0 else f"{value:+d}"
        tiles = [("⚖", "Fälle", c["total"], f"{delta(stats['cases_delta'])} zum Vorzeitraum"),
                 ("⏱", "Median bis Abschluss", ws._mod_stats_value(c["median_hours_to_close"], " h"), f"{c['closed_count']} abgeschlossen"),
                 ("✉", "DM zugestellt", ws._mod_stats_value(c["dm_rate"], " %"), "der Fälle"),
                 ("📎", "Mit Beweis", ws._mod_stats_value(c["proof_rate"], " %"), f"Vorlage: {ws._mod_stats_value(c['template_rate'], ' %')}"),
                 ("🔁", "Wiederholungen", c["repeat_people"], f"von {c['affected_people']} Personen"),
                 ("🤖", "AutoMod-Maßnahmen", a["total"], f"{delta(stats['automod_delta'])} · {a['tests']} Testtreffer"),
                 ("⚠", "Fehlalarmquote", ws._mod_stats_value(a["false_positive_rate"], " %"), f"{a['false_positives']} geprüft")]
        grid = "".join(f'<div class="pulse-stat"><div class="icon" aria-hidden="true">{i}</div><div class="label">{ws.esc(lbl)}</div>'
                       f'<div class="value">{ws.esc(v)}</div><div class="pulse-row-meta">{ws.esc(sub)}</div></div>' for i, lbl, v, sub in tiles)
        peak = max((max(n, m) for _d, n, m in stats["daily"]), default=0) or 1
        trend = "".join(
            f'<div title="{ws.esc(d)}: {n} Fälle, {m} AutoMod" style="flex:1;display:flex;gap:1px;align-items:flex-end;height:100%">'
            f'<span style="flex:1;height:{round(n * 100 / peak)}%;background:var(--p);border-radius:2px 2px 0 0;min-height:{1 if n else 0}px"></span>'
            f'<span style="flex:1;height:{round(m * 100 / peak)}%;background:var(--muted);opacity:.55;border-radius:2px 2px 0 0;min-height:{1 if m else 0}px"></span></div>'
            for d, n, m in stats["daily"])
        trend_card = (f'<section class="pulse-card mb-4"><div class="pulse-card-h"><div><div class="pulse-section-title">Verlauf je Tag</div>'
                      f'<div class="pulse-section-sub">Orange: /mod-Fälle · Grau: AutoMod-Maßnahmen</div></div></div>'
                      f'<div class="pulse-card-b"><div role="img" aria-label="Tagesverlauf der letzten {days} Tage" '
                      f'style="display:flex;gap:2px;align-items:flex-end;height:110px">{trend}</div></div></section>')
        by_type = ws._mod_stats_bars([(lbl, n, "") for _k, lbl, n in c["by_action"]], c["total"])
        by_result = ws._mod_stats_bars([(lbl, n, "") for _k, lbl, n in c["by_status"]]
                                    + ([("sonstiger Status", c["other_status"], "")] if c["other_status"] else []), c["total"])
        rules = ws._mod_stats_bars([(rule, n, f" · {fp} Fehlalarm{'e' if fp != 1 else ''}") for rule, n, fp in a["by_rule"]], a["total"]) \
            or ws.empty_state("Keine AutoMod-Maßnahmen im Zeitraum.", "🤖")
        mods = "".join(f'<div class="pulse-row"><div class="pulse-row-title">{ws.esc(name)}</div><span class="pulse-pill">{n}</span></div>'
                       for name, n in c["moderators"]) or ws.empty_state("Keine Fälle im Zeitraum.", "⚖")

        def card(title, sub, inner):
            return (f'<section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">{ws.esc(title)}</div>'
                    f'<div class="pulse-section-sub">{ws.esc(sub)}</div></div></div><div class="pulse-card-b">{inner}</div></section>')
        body = (head + f'<div class="pulse-stat-grid">{grid}</div>' + trend_card
                + '<div class="pulse-two mb-4">' + card("Nach Maßnahme", "Anteil an allen /mod-Fällen", by_type)
                + card("Nach Ergebnis", f"Fehlgeschlagen: {ws._mod_stats_value(c['failure_rate'], ' %')}", by_result) + '</div>'
                + '<div class="pulse-two">' + card("AutoMod nach Regel", f"Median bis Fehlalarmprüfung: {ws._mod_stats_value(a['median_hours_to_review'], ' h')}", rules)
                + card("Fälle je Moderator", "Top 10 im Zeitraum – Menge, keine Leistungsbewertung", f'<div class="pulse-list">{mods}</div>') + '</div>')
    import sys
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], "Moderationsstatistik", ctx, "mod-stats", body))


@router.get("/mod-cases/stats.csv")
async def mod_cases_stats_csv(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_lists
    import pulse_mod_stats as ms
    ctx = ws._mod_case_ctx(request, user_session)
    days = ms.normalize_period(request.query_params.get("days"))
    stats = ms.collect(ws.GUILD_ID, days)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Moderationsstatistik exportiert", f"{days} Tage")
    return pulse_lists.csv_response(f"pulse_moderationsstatistik_{ws.now_de().strftime('%Y-%m-%d')}.csv",
                                    ["Kennzahl", "Wert", "Vergleich/Hinweis"], ms.csv_rows(stats))


@router.get("/tickets/tools", response_class=ws.HTMLResponse)
async def pulse_ticket_tools(request: ws.Request, user_session: str = ws.Cookie(None)):
    """BOT-06: quick replies (admins edit), ticket bans (ticket team), rating report."""
    import pulse_ticket_extras as tx
    from pulse_pro import render_pro_page
    ctx = ws.auth(request, user_session, perm="can_manage_tickets")
    is_admin = bool(ctx.perms.get("is_admin"))
    try:
        from cogs.tickets import category_meta, ticket_category_definitions
        categories = [(key, category_meta(key)[0]) for key in ticket_category_definitions()]
    except Exception:
        categories = []
    reply_blocks = "".join(
        f'<label class="grid gap-1 text-xs font-semibold">{ws.esc(label)}'
        f'<textarea class="pulse-input pulse-textarea" name="replies_{ws.esc(key)}" rows="3" placeholder="Titel | Text (eine Antwort pro Zeile)"'
        f'{"" if is_admin else " readonly"}>{ws.esc(tx.replies_as_text(key))}</textarea></label>'
        for key, label in [("*", "Für alle Kategorien")] + categories)
    replies_form = (f'<form method="post" action="/tickets/tools/replies" class="space-y-3">{reply_blocks}'
                    + ('<button class="pulse-btn primary" type="submit">💾 Schnellantworten speichern</button>' if is_admin
                       else '<div class="text-xs text-slate-400">Bearbeiten können nur Admins.</div>') + '</form>')
    blocks = tx.load_blocks()
    block_rows = "".join(
        f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title"><code>{ws.esc(uid)}</code>'
        f'{" · " + ws.esc(getattr(ctx.guild.get_member(int(uid)), "display_name", "")) if str(uid).isdigit() and ctx.guild.get_member(int(uid)) else ""}</div>'
        f'<div class="pulse-row-meta">bis {ws.esc(str(entry.get("until"))[:10])} · {ws.esc(entry.get("reason"))} · von {ws.esc(entry.get("by"))}</div></div>'
        f'<form method="post" action="/tickets/tools/unblock"><input type="hidden" name="user_id" value="{ws.esc(uid)}">'
        f'<button class="pulse-btn ghost" type="submit">Aufheben</button></form></div>'
        for uid, entry in blocks.items() if tx.block_for_entry(entry)) or '<div class="pulse-empty">Keine aktiven Ticket-Sperren. Setzen: /ticket sperre im Discord.</div>'
    report = tx.ratings_report(ws.pulse_db.list_tickets(status="closed", limit=2000))
    names = dict(categories)

    def table(rows, label_of=lambda k: k):
        return "".join(f'<div class="pulse-row"><div class="pulse-row-title">{ws.esc(label_of(k))}</div>'
                       f'<div class="pulse-row-meta">⭐ {avg:.2f} · {n} Bewertungen</div></div>' for k, avg, n in rows[:20]) \
            or '<div class="pulse-empty">Noch keine Bewertungen.</div>'
    rating_html = (f'<div class="text-xs mb-3">Gesamt: {"⭐ %.2f" % report["average"] if report["average"] else "–"} aus {report["count"]} Bewertungen</div>'
                   f'<div class="grid lg:grid-cols-2 gap-4"><div><div class="pulse-section-title mb-2">Nach Kategorie</div>{table(report["by_category"], lambda k: names.get(k, k))}</div>'
                   f'<div><div class="pulse-section-title mb-2">Nach Teammitglied</div>{table(report["by_staff"])}</div></div>')
    body = (f'<div class="pulse-topbar"><div><div class="pulse-section-title">🧰 Ticket-Werkzeuge</div>'
            f'<div class="pulse-section-sub">Schnellantworten für /ticket antwort, Ticket-Sperren und die Auswertung der Bewertungen.</div></div>'
            f'<a class="pulse-btn ghost" href="/tickets">← Tickets</a></div>'
            f'<section class="pulse-card"><div class="pulse-card-h"><div class="pulse-section-title">💬 Schnellantworten</div></div><div class="pulse-card-b">{replies_form}</div></section>'
            f'<section class="pulse-card mt-4"><div class="pulse-card-h"><div class="pulse-section-title">🚫 Ticket-Sperren</div></div><div class="pulse-card-b space-y-2">{block_rows}</div></section>'
            f'<section class="pulse-card mt-4"><div class="pulse-card-h"><div class="pulse-section-title">⭐ Bewertungen</div></div><div class="pulse-card-b">{rating_html}</div></section>')
    import sys
    return ws.HTMLResponse(render_pro_page(sys.modules["webserver"], "Ticket-Werkzeuge", ctx, "tickets", body))


@router.post("/tickets/tools/replies")
async def pulse_ticket_tools_replies(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_ticket_extras as tx
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    form = await request.form()
    try:
        from cogs.tickets import ticket_category_definitions
        keys = ["*", *ticket_category_definitions().keys()]
    except Exception:
        keys = ["*"]
    saved = tx.save_replies({key: form.get(f"replies_{key}", "") for key in keys})
    import pulse_ticket_replies  # F8: every save also becomes a version in the template library (never blocks saving)
    pulse_ticket_replies.sync_from_legacy(ctx.perms, ctx.guild.id, ctx.user["id"],
                                          ctx.user.get("global_name") or ctx.user.get("username") or "Admin", saved)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Ticket-Schnellantworten geändert",
              f"{sum(len(v) for v in saved.values())} Antworten")
    return ws.back("/tickets/tools", "Schnellantworten gespeichert.")


@router.post("/tickets/tools/unblock")
async def pulse_ticket_tools_unblock(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_ticket_extras as tx
    ctx = ws.auth(request, user_session, perm="can_manage_tickets")
    user_id = str((await request.form()).get("user_id") or "")
    if not tx.unblock(user_id):
        return ws.back("/tickets/tools", "Für diese Person gab es keine Sperre.", False)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Ticket-Sperre aufgehoben", user_id)
    return ws.back("/tickets/tools", "Ticket-Sperre aufgehoben.")


@router.post("/tickets/action")
async def pulse_tickets_dashboard_action(
    request: ws.Request,
    ticket_id: str = ws.Form(...),
    action: str = ws.Form(...),
    reason: str = ws.Form(""),
    priority: str = ws.Form("normal"),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, perm="can_manage_tickets")
    ticket = ws.pulse_db.get_ticket(ticket_id=ticket_id)
    if not ws.pulse_ticket_access.can_access_ticket(ctx, ticket):
        return ws.back("/tickets", "Ticket nicht gefunden oder gehört zu einem anderen Server.", False)

    bot = getattr(request.app.state, "bot", None)
    if not bot or not bot.is_ready():
        return ws.back("/tickets", "Pulse-Bot ist nicht erreichbar.", False)
    actor_id = int(ctx.member.id)
    actor_name = ctx.member.display_name
    channel_id = int(ticket.get("channel_id") or 0)
    channel = ctx.guild.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except (ws.discord.NotFound, ws.discord.Forbidden, ws.discord.HTTPException, ValueError):
            channel = None

    if action == "reopen":
        if ticket.get("status") != "closed":
            return ws.back("/tickets", "Nur geschlossene Tickets können wieder geöffnet werden.", False)
        from pulse_ticket_design import reopen_allowed
        allowed, refusal = reopen_allowed(
            ticket, ws.pulse_ticket_config().get("reopen"), ws.datetime.now(ws.timezone.utc),
            is_admin=bool(ctx.perms.get("is_admin")),
        )
        if not allowed:
            return ws.back("/tickets?status=closed", refusal, False)
        try:
            from cogs.tickets import TICKET_PARENT_NAME, TicketControlView, category_channel_name, category_meta, category_roles, safe_channel_name, ticket_category_definitions
            owner = ctx.guild.get_member(int(ticket.get("user_id") or 0))
            if owner is None:
                try:
                    owner = await ctx.guild.fetch_member(int(ticket.get("user_id") or 0))
                except (ws.discord.NotFound, ws.discord.Forbidden, ws.discord.HTTPException, ValueError):
                    owner = None
            parent = ws.discord.utils.get(ctx.guild.categories, name=TICKET_PARENT_NAME)
            if parent is None:
                parent = await ctx.guild.create_category(TICKET_PARENT_NAME, reason="Pulse-Ticket erneut geöffnet")
            roles = category_roles(ctx.guild, str(ticket.get("category") or "support"))
            overwrites = {
                ctx.guild.default_role: ws.discord.PermissionOverwrite(view_channel=False),
                ctx.guild.me: ws.discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True, manage_messages=True, manage_permissions=True, attach_files=True, embed_links=True),
            }
            if owner:
                overwrites[owner] = ws.discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True)
            for role in roles:
                overwrites[role] = ws.discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_messages=True, attach_files=True, embed_links=True)
            short_id = ws.re.sub(r"[^a-zA-Z0-9]", "", str(ticket.get("id") or ""))[-8:] or "ticket"
            channel = await ctx.guild.create_text_channel(
                category_channel_name(ticket_category_definitions().get(str(ticket.get("category") or "support"), {}),
                                      getattr(owner, "name", None) or str(ticket.get("user_name") or "user"),
                                      f"-r{short_id[-4:].lower()}"),
                category=parent,
                overwrites=overwrites,
                topic=f"Pulse Ticket | ticket:{ticket_id} | user:{ticket.get('user_id')} | category:{ticket.get('category')}",
                reason=f"Pulse-Ticket erneut geöffnet von {actor_name}",
            )
            if not ws.pulse_db.reopen_ticket(ticket_id, channel.id, actor_id, actor_name):
                await channel.delete(reason="Ticket-Datenbank hat Wiederöffnung abgelehnt")
                return ws.back("/tickets?status=closed", "Ticket konnte nicht wieder geöffnet werden.", False)
            updated = ws.pulse_db.get_ticket(ticket_id=ticket_id) or ticket
            label, _, emoji, _, _ = category_meta(str(updated.get("category") or "support"))
            embed = PulseEmbed(
                title=f"{emoji} {label} – Ticket erneut geöffnet",
                description=f"Dieses Ticket wurde von {ctx.member.mention} erneut geöffnet. Der bisherige Verlauf bleibt in der Transcript-Datei erhalten.",
                color=ws._pulse_color("success"),
                timestamp=ws.discord.utils.utcnow(),
            )
            embed.add_field(name="Ticket-ID", value=str(ticket_id), inline=True)
            embed.add_field(name="Ersteller", value=str(updated.get("user_name") or "Unbekannt"), inline=True)
            embed.add_field(name="Status", value="🟢 Offen", inline=True)
            await ws.send_styled(channel, embed=embed, view=TicketControlView(), allowed_mentions=ws.discord.AllowedMentions.none())
            ws.pulse_db.record_event("ticket_reopened_dashboard", "ticket", ticket_id, actor_id, actor_name, {"channel_id": channel.id},
                              correlation_id=f"ticket:{ticket_id}")
            await ws._send_pulse_ticket_log(bot, ctx.guild, "reopened", updated, ctx.member)
            return ws.back("/tickets?status=open", f"Ticket {ticket_id} wurde wieder geöffnet.")
        except (ws.discord.Forbidden, ws.discord.HTTPException, ImportError) as exc:
            print(f"⚠️ Pulse-Tickets: Wiederöffnung fehlgeschlagen ({type(exc).__name__}).")
            return ws.back("/tickets?status=closed", "Ticket konnte nicht wieder geöffnet werden. Prüfe die Bot-Rechte.", False)

    if ticket.get("status") == "closed":
        return ws.back("/tickets?status=closed", "Dieses Ticket ist bereits geschlossen.", False)

    if action == "claim":
        if not ws.pulse_db.claim_ticket(ticket["id"], actor_id, actor_name):
            latest = ws.pulse_db.get_ticket(ticket_id=ticket_id)
            who = latest.get("claimed_by_name") if latest else "jemand anderem"
            return ws.back("/tickets?status=claimed", f"Ticket wurde bereits von {who} übernommen.", False)
        latest = ws.pulse_db.get_ticket(ticket_id=ticket_id) or ticket
        ws.pulse_db.record_event("ticket_claimed_dashboard", "ticket", ticket_id, actor_id, actor_name, {"channel_id": channel_id},
                          correlation_id=f"ticket:{ticket_id}")
        try:
            from cogs.tickets import TicketControlView, refresh_ticket_embed
            await ws._refresh_pulse_ticket_discord_state(channel, latest)
        except Exception:
            pass
        if isinstance(channel, ws.discord.TextChannel):
            try:
                await channel.send(f"📥 {ctx.member.mention} hat dieses Ticket über das Pulse-Dashboard übernommen.", allowed_mentions=ws.discord.AllowedMentions(users=[ctx.member], roles=False, everyone=False))
            except (ws.discord.Forbidden, ws.discord.HTTPException):
                pass
        await ws._send_pulse_ticket_log(bot, ctx.guild, "claimed", latest, ctx.member)
        return ws.back("/tickets?status=claimed", f"Ticket {ticket_id} wurde übernommen.")

    if action == "unclaim":
        if str(ticket.get("claimed_by_id") or "") != str(actor_id) and not ctx.perms.get("is_admin"):
            return ws.back("/tickets?status=claimed", "Du darfst nur deine eigenen Tickets freigeben (Admins dürfen alle freigeben).", False)
        if not ws.pulse_db.unclaim_ticket(ticket["id"], actor_id, actor_name):
            return ws.back("/tickets?status=claimed", "Ticket konnte nicht freigegeben werden.", False)
        latest = ws.pulse_db.get_ticket(ticket_id=ticket_id) or ticket
        await ws._refresh_pulse_ticket_discord_state(channel, latest)
        if isinstance(channel, ws.discord.TextChannel):
            try:
                await channel.send(f"{actor_name} hat das Ticket im Pulse-Dashboard freigegeben.", allowed_mentions=ws.discord.AllowedMentions.none())
            except (ws.discord.Forbidden, ws.discord.HTTPException):
                pass
        await ws._send_pulse_ticket_log(bot, ctx.guild, "unclaimed", latest, ctx.member)
        return ws.back("/tickets?status=open", f"Ticket {ticket_id} wurde freigegeben.")

    if action == "priority":
        if priority not in ws.PULSE_TICKET_PRIORITY_LABELS:
            return ws.back("/tickets", "Ungültige Ticketpriorität.", False)
        if not ws.pulse_db.update_ticket_priority(ticket_id, priority, actor_id, actor_name):
            return ws.back("/tickets", "Priorität konnte nicht geändert werden.", False)
        latest = ws.pulse_db.get_ticket(ticket_id=ticket_id) or ticket
        await ws._refresh_pulse_ticket_discord_state(channel, latest)
        ws.pulse_db.record_event("ticket_priority_dashboard", "ticket", ticket_id, actor_id, actor_name, {"priority": priority},
                          correlation_id=f"ticket:{ticket_id}")
        await ws._send_pulse_ticket_log(bot, ctx.guild, "priority", latest, ctx.member)
        return ws.back(f"/tickets?status={('claimed' if latest.get('claimed_by_id') else 'open')}", f"Priorität für Ticket {ticket_id} geändert auf {ws.PULSE_TICKET_PRIORITY_LABELS[priority]}.")

    if action == "close":
        reason = str(reason or "").strip()[:500]
        if not reason:
            return ws.back("/tickets", "Beim Schließen ist ein Grund erforderlich.", False)
        if not ws.pulse_policy.can(ctx.perms, "ticket.manage"):
            return ws.back("/tickets", "Dafür fehlt dir die Berechtigung.", False)
        if not isinstance(channel, ws.discord.TextChannel):
            return ws.back("/tickets", "Der Ticketkanal ist nicht erreichbar; das Ticket wurde nicht verändert.", False)
        # K-06: without a complete transcript the channel is kept and the ticket stays open.
        from pulse_transcripts import TranscriptError, archive_transcript, keep_channel_after_failure
        log_channel = ctx.guild.get_channel(ws.pulse_ticket_log_channel_id("closed"))
        try:
            transcript_name = await archive_transcript(channel, ticket["id"], log_channel=log_channel)
        except TranscriptError as exc:
            ws.pulse_db.record_event("ticket_archive_failed", "ticket", ticket_id, actor_id, actor_name, {"error": str(exc)},
                              correlation_id=f"ticket:{ticket_id}")
            await keep_channel_after_failure(channel, ticket, str(exc))
            return ws.back("/tickets", f"Ticket {ticket_id} nicht geschlossen: {exc}. Der Kanal bleibt erhalten.", False)
        if not ws.pulse_db.close_ticket(ticket["id"], reason, transcript_name, actor_id, actor_name):
            return ws.back("/tickets", "Ticket konnte nicht geschlossen werden.", False)
        closed = ws.pulse_db.get_ticket(ticket_id=ticket_id) or ticket
        ws.pulse_db.record_event("ticket_closed_dashboard", "ticket", ticket_id, actor_id, actor_name, {"reason": reason},
                          correlation_id=f"ticket:{ticket_id}")
        await ws._send_pulse_ticket_log(bot, ctx.guild, "closed", closed, ctx.member)
        try:
            owner = ctx.guild.get_member(int(ticket.get("user_id") or 0))
            if owner:
                dm = PulseEmbed(title="🎫 Dein Ticket wurde geschlossen", color=ws._pulse_color("info"))
                dm.description = f"Ticket {ticket_id} wurde von {actor_name} geschlossen.\n\nGrund: {reason}"
                await ws.send_styled(owner, embed=dm)
        except (ws.discord.Forbidden, ws.discord.HTTPException, ValueError):
            pass
        try:
            await channel.delete(reason=f"Pulse Ticket geschlossen aus dem Dashboard von {actor_name}")
        except (ws.discord.Forbidden, ws.discord.HTTPException):
            pass
        return ws.back("/tickets?status=closed", f"Ticket {ticket_id} wurde geschlossen.")

    return ws.back("/tickets", "Unbekannte Ticketaktion.", False)


# =============================================================
# ROUTE 2: TEAMLISTE (Wochenziel mit Fortschrittsbalken)
# =============================================================
def format_support_case_period_start(value: str) -> str:
    """Format the stored UTC period boundary in Pulse's configured local timezone."""
    try:
        stamp = ws.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            stamp = stamp.astimezone(ws.TZ)
        return stamp.strftime("%d.%m.%Y %H:%M Uhr")
    except (TypeError, ValueError, OverflowError):
        return str(value or "unbekannt")


def active_voice_support_case_counts(guild_id: int) -> dict[str, int]:
    """Count currently open voice-support cases by their assigned staff member."""
    cases = ws.pulse_db.get_setting("voice_support_cases", {})
    counts: dict[str, int] = {}
    if not isinstance(cases, dict):
        return counts
    for case in cases.values():
        if not isinstance(case, dict) or str(case.get("guild_id", "")) != str(guild_id):
            continue
        staff_id = str(case.get("assigned_staff_id") or "").strip()
        if not staff_id or staff_id == "0":
            continue
        counts[staff_id] = counts.get(staff_id, 0) + 1
    return counts

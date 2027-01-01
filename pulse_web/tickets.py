"""Team activity APIs, ticket configuration/workflows, moderation cases and checklists."""

import webserver as ws
from pulse_discord_icons import PulseEmbed
from fastapi import APIRouter

router = APIRouter()

import pulse_policy



@router.get("/api/team/activity")
async def team_activity_api(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    activity = ws.get_activity_today(ctx.guild.id)
    role_ids = ctx.config.get("team_role_ids", [])
    members = [
        m for m in ctx.guild.members
        if not m.bot and any(r.id in role_ids for r in m.roles)
    ]
    current_ids = {m.id for m in members}
    eligible = activity.get("eligible")
    statuses = {}
    for m in members:
        if not activity["check_id"]:
            statuses[str(m.id)] = "none"
        elif eligible is not None and m.id not in eligible:
            statuses[str(m.id)] = "not_in_snapshot"
        else:
            statuses[str(m.id)] = "confirmed" if m.id in activity["confirmed"] else "open"

    confirmed = sum(1 for m in members if statuses.get(str(m.id)) == "confirmed")
    eligible_ids = eligible if eligible is not None else current_ids
    open_count = (
        sum(1 for uid in eligible_ids if uid in current_ids and uid not in activity["confirmed"])
        if activity["check_id"] else 0
    )
    return ws.JSONResponse({
        "ok": True,
        "check_id": activity["check_id"],
        "date": activity["check_date"],
        "confirmed": confirmed,
        "open": open_count,
        "team_total": len(members),
        "snapshot_total": len(eligible) if eligible is not None else len(members),
        "statuses": statuses,
    })

@router.get("/api/team/warn-roles")
async def warn_roles_api(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm="can_warn")
    rows = ws.warning_role_health(ctx.guild, ctx.config)
    return ws.JSONResponse({
        "ok": all(x["ok"] for x in rows),
        "sync_enabled": ws.SYNC_WARN_ROLES,
        "roles": [
            {"level": x["level"], "id": x["id"], "name": x["role"].name if x["role"] else None,
             "ok": x["ok"], "detail": x["detail"]}
            for x in rows
        ],
    })


# =============================================================
# PULSE-EIGENES TICKETSYSTEM (Dashboard)
# =============================================================
# =============================================================
# PULSE-EIGENES TICKETSYSTEM (Dashboard)
# =============================================================
PULSE_TICKET_DEFAULT_PANEL_CHANNEL_IDS = ws._pulse_ids.TICKET_PANEL_CHANNEL_IDS
PULSE_TICKET_OPEN_LOG_CHANNEL_ID = ws._pulse_ids.TICKET_OPEN_LOG_CHANNEL_ID
PULSE_TICKET_CLAIM_LOG_CHANNEL_ID = ws._pulse_ids.TICKET_CLAIM_LOG_CHANNEL_ID
PULSE_TICKET_META = {
    "support": ("Allgemeiner Support", "🎫"),
    "bug": ("Bug melden", "⚙️"),
    "unban": ("Entbannungsantrag", "📩"),
    "highteam": ("Highteam Ticket", "💢"),
    "leadership": ("Führungsebene Ticket", "🐬"),
}
PULSE_TICKET_PRIORITY_LABELS = {
    "low": "⚪ Niedrig",
    "normal": "🟢 Normal",
    "high": "🟠 Hoch",
    "urgent": "🚨 Dringend",
}
PULSE_TICKET_PRIORITY_ORDER = {"urgent": 0, "high": 1, "normal": 2, "low": 3}


def pulse_ticket_config() -> dict:
    config = ws.pulse_db.get_setting("ticket_system_config", {}) or {}
    return config if isinstance(config, dict) else {}


def pulse_ticket_category_registry() -> dict:
    """Return built-in plus configurable custom Pulse ticket categories."""
    registry = {
        "support": {"id": "support", "name": "Allgemeiner Support", "emoji": "🎫", "description": "Fragen, Hilfe und allgemeine Anliegen", "prefix": "support", "max_open": 10, "group": "team", "role_ids": [], "parent_category_id": 0, "opening_message": "", "active": True, "builtin": True},
        "bug": {"id": "bug", "name": "Bug melden", "emoji": "⚙️", "description": "Technische Fehler oder Server-Bugs melden", "prefix": "bug", "max_open": 5, "group": "team", "role_ids": [], "parent_category_id": 0, "opening_message": "", "active": True, "builtin": True},
        "unban": {"id": "unban", "name": "Entbannungsantrag", "emoji": "📩", "description": "Antrag auf Überprüfung einer Sanktion", "prefix": "unban", "max_open": 5, "group": "team", "role_ids": [], "parent_category_id": 0, "opening_message": "", "active": True, "builtin": True},
        "highteam": {"id": "highteam", "name": "Highteam Ticket", "emoji": "💢", "description": "Vertrauliche Angelegenheiten für das Highteam", "prefix": "highteam", "max_open": 3, "group": "highteam", "role_ids": [], "parent_category_id": 0, "opening_message": "", "active": True, "builtin": True},
        "leadership": {"id": "leadership", "name": "Führungsebene Ticket", "emoji": "🐬", "description": "Vertrauliche Angelegenheiten für die Führungsebene", "prefix": "leadership", "max_open": 3, "group": "leadership", "role_ids": [], "parent_category_id": 0, "opening_message": "", "active": True, "builtin": True},
    }
    saved = ws.pulse_ticket_config().get("ticket_categories", [])
    for item in saved if isinstance(saved, list) else []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or "").strip()
        if not key or not ws.re.fullmatch(r"[a-z0-9_-]{1,80}", key):
            continue
        if key not in registry and not key.startswith("custom_"):
            continue
        base = registry.get(key, {"id": key, "name": "", "emoji": "🎫", "description": "", "prefix": key, "max_open": 0, "group": "team", "role_ids": [], "parent_category_id": 0, "opening_message": "", "active": True, "builtin": False})
        base.update(item)
        base["id"] = key
        base["builtin"] = key in {"support", "bug", "unban", "highteam", "leadership"}
        registry[key] = base
    return registry


def pulse_ticket_panel_channel_ids() -> tuple[int, ...]:
    raw = ws.pulse_ticket_config().get("panel_channel_ids", list(PULSE_TICKET_DEFAULT_PANEL_CHANNEL_IDS))
    if not isinstance(raw, list):
        raw = list(PULSE_TICKET_DEFAULT_PANEL_CHANNEL_IDS)
    ids = []
    for value in raw[:25]:
        try:
            channel_id = int(value)
        except (TypeError, ValueError):
            continue
        if channel_id > 0 and channel_id not in ids:
            ids.append(channel_id)
    return tuple(ids) or PULSE_TICKET_DEFAULT_PANEL_CHANNEL_IDS


def pulse_ticket_log_channel_id(kind: str) -> int:
    config = ws.pulse_ticket_config()
    key = "ticket_open_log_channel_id" if kind == "created" else "ticket_claim_log_channel_id"
    fallback = PULSE_TICKET_OPEN_LOG_CHANNEL_ID if kind == "created" else PULSE_TICKET_CLAIM_LOG_CHANNEL_ID
    try:
        return int(config.get(key) or fallback)
    except (TypeError, ValueError):
        return fallback


def _ticket_dashboard_embed(ticket: dict, actor, kind: str, guild) -> ws.discord.Embed:
    label, emoji = PULSE_TICKET_META.get(str(ticket.get("category")), ("Ticket", "🎫"))
    titles = {
        "created": "🎫 Neues Ticket geöffnet",
        "claimed": "📥 Ticket übernommen",
        "unclaimed": "↩️ Ticket freigegeben",
        "closed": "🔒 Ticket geschlossen",
        "reopened": "🔓 Ticket erneut geöffnet",
        "priority": "🚦 Ticket-Priorität geändert",
    }
    descriptions = {
        "created": "Ein neues Ticket wurde über Pulse erstellt.",
        "claimed": "Ein Teammitglied hat ein Pulse-Ticket beansprucht.",
        "unclaimed": "Ein beanspruchtes Ticket wurde freigegeben.",
        "closed": "Ein Pulse-Ticket wurde geschlossen.",
        "reopened": "Ein zuvor geschlossenes Ticket wurde erneut geöffnet.",
        "priority": "Die Priorität eines Pulse-Tickets wurde geändert.",
    }
    channel_id = str(ticket.get("channel_id") or "")
    is_claimed = bool(ticket.get("claimed_by_id"))
    embed = PulseEmbed(
        title=titles.get(kind, "🎫 Pulse-Ticket aktualisiert"),
        description=descriptions.get(kind, "Ein Pulse-Ticket wurde aktualisiert."),
        color=ws._pulse_color("success") if kind in {"created", "reopened"} else (
            ws._pulse_color("danger") if kind == "closed" else (
                ws._pulse_color("warning") if kind == "priority" else ws._pulse_color("info")
            )
        ),
        timestamp=ws.discord.utils.utcnow(),
    )
    embed.add_field(name="Ticket-ID", value=str(ticket.get("id") or "unbekannt")[:100], inline=True)
    embed.add_field(name="Kategorie", value=f"{emoji} {label}", inline=True)
    embed.add_field(name="Status", value="🔒 Geschlossen" if ticket.get("status") == "closed" else ("🔵 In Bearbeitung" if is_claimed else "🟢 Offen"), inline=True)
    embed.add_field(name="Priorität", value=PULSE_TICKET_PRIORITY_LABELS.get(str(ticket.get("priority") or "normal"), "🟢 Normal"), inline=True)
    creator = str(ticket.get("user_name") or "Unbekannt")[:200]
    creator_id = str(ticket.get("user_id") or "")
    embed.add_field(name="Ersteller", value=creator + (f" ({creator_id})" if creator_id else ""), inline=True)
    if ticket.get("claimed_by_name"):
        embed.add_field(name="Aktueller Bearbeiter", value=str(ticket.get("claimed_by_name"))[:200], inline=True)
    if actor:
        embed.add_field(name="Aktion von", value=f"{actor.display_name} ({actor.id})", inline=True)
    if ticket.get("rating"):
        embed.add_field(name="Bewertung", value=f"{ticket['rating']}/5", inline=True)
    if ticket.get("close_reason") and ticket.get("status") == "closed":
        embed.add_field(name="Schließgrund", value=str(ticket.get("close_reason"))[:900], inline=False)
    if channel_id.isdigit():
        embed.add_field(name="Ticket-Kanal", value=f"<#{channel_id}>", inline=True)
        embed.url = f"https://discord.com/channels/{guild.id}/{channel_id}"
    embed.set_footer(text="Pulse Ticket-System • Ereignisprotokoll")
    return embed


async def _send_pulse_ticket_log(bot, guild, kind: str, ticket: dict, actor=None):
    if kind not in {"created", "reopened", "claimed"}:
        return False
    destination_id = ws.pulse_ticket_log_channel_id("created" if kind in {"created", "reopened"} else "claimed")
    destination = guild.get_channel(destination_id)
    if destination is None:
        try:
            destination = await bot.fetch_channel(destination_id)
        except (ws.discord.NotFound, ws.discord.Forbidden, ws.discord.HTTPException):
            destination = None
    if not isinstance(destination, ws.discord.TextChannel) or destination.guild.id != guild.id:
        print(f"⚠️ Pulse-Tickets: Protokollkanal {destination_id} nicht erreichbar.")
        return False
    try:
        await destination.send(
            embed=ws._ticket_dashboard_embed(ticket, actor, kind, guild),
            allowed_mentions=ws.discord.AllowedMentions.none(),
        )
        return True
    except (ws.discord.Forbidden, ws.discord.HTTPException) as exc:
        print(f"⚠️ Pulse-Tickets: Protokoll in {destination_id} fehlgeschlagen ({type(exc).__name__}).")
        return False


async def _refresh_pulse_ticket_discord_state(channel, ticket: dict):
    """Keep the ticket's Discord embed/button state aligned with dashboard actions."""
    if not isinstance(channel, ws.discord.TextChannel):
        return
    try:
        from cogs.tickets import move_ticket_channel, refresh_ticket_embed
        await refresh_ticket_embed(channel, ticket)
        if ticket.get("status") != "closed":
            await move_ticket_channel(channel, ticket, claimed=bool(ticket.get("claimed_by_id")))
    except Exception as exc:
        print(f"⚠️ Pulse-Tickets: Discord-Anzeige konnte nicht mit dem Dashboard synchronisiert werden ({type(exc).__name__}).")


def _ticket_channel_options(guild, selected_ids) -> str:
    selected = {int(item) for item in selected_ids if str(item).isdigit()}
    return "".join(
        f'<option value="{channel.id}" {"selected" if channel.id in selected else ""}>#{ws.html.escape(channel.name)} · {channel.id}</option>'
        for channel in sorted(guild.text_channels, key=lambda item: item.position)
    )


def _ticket_role_options(guild, field_name: str, selected_ids) -> str:
    selected = {int(item) for item in selected_ids if str(item).isdigit()}
    roles = [role for role in guild.roles if not role.is_default() and not role.managed]
    return "".join(
        f'<option value="{role.id}" {"selected" if role.id in selected else ""}>{ws.html.escape(role.name)} · {role.id}</option>'
        for role in sorted(roles, key=lambda item: item.position, reverse=True)
    )


@router.get("/tickets/panels", response_class=ws.HTMLResponse)
@router.get("/tickets", response_class=ws.HTMLResponse)
async def pulse_tickets_dashboard(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm="can_manage_tickets")
    if request.url.path == "/tickets/panels" and not ctx.perms.get("is_admin"):
        return ws.HTMLResponse(
            content="<!doctype html><html lang='de'><meta charset='utf-8'><title>Keine Berechtigung</title><body style='font-family:system-ui;background:#0b1020;color:#e8eefb;padding:40px'><h1>Kein Zugriff auf den Panel-Builder</h1><p>Nur Dashboard-Administratoren dürfen Ticket-Panels und Kategorien verwalten.</p><p><a style='color:#b9c7ff' href='/tickets'>Zur Ticket-Zentrale</a></p></body></html>",  # design-lint: standalone (eigenständige Fehlerseite ohne Dashboard-Shell)
            status_code=403,
            headers={"Cache-Control": "no-store"},
        )
    if request.url.path == "/tickets/panels":
        # Visual builder (live Discord preview, images, welcome texts, forms, automation).
        from pulse_ticket_builder import render_ticket_builder
        return render_ticket_builder(request, ctx)
    guild = ctx.guild
    settings = ws.pulse_ticket_config()
    category_registry = ws.pulse_ticket_category_registry()
    items = [
        item for item in ws.pulse_db.list_tickets(limit=2000)
        if str(item.get("guild_id")) == str(guild.id)
    ]
    items.sort(key=lambda item: (
        PULSE_TICKET_PRIORITY_ORDER.get(str(item.get("priority") or "normal"), 2),
        str(item.get("opened_at") or ""),
    ), reverse=False)
    open_items = [item for item in items if item.get("status") != "closed" and not item.get("claimed_by_id")]
    claimed_items = [item for item in items if item.get("status") != "closed" and item.get("claimed_by_id")]
    closed_items = [item for item in items if item.get("status") == "closed"]
    urgent_count = sum(1 for item in items if item.get("status") != "closed" and item.get("priority") == "urgent")
    rated_count = sum(1 for item in items if item.get("rating"))

    filter_name = request.query_params.get("status", "all")
    if filter_name not in {"open", "claimed", "closed", "all", "rated"}:
        filter_name = "open"
    query = str(request.query_params.get("q", "")).strip()[:100].casefold()
    category_filter = str(request.query_params.get("category", "")).strip()
    groups = {
        "open": open_items,
        "claimed": claimed_items,
        "closed": closed_items,
        "all": items,
        "rated": [item for item in items if item.get("rating")],
    }
    selected_items = groups[filter_name]
    if category_filter in category_registry:
        selected_items = [item for item in selected_items if str(item.get("category")) == category_filter]
    if query:
        selected_items = [
            item for item in selected_items
            if query in str(item.get("id") or "").casefold()
            or query in str(item.get("user_name") or "").casefold()
            or query in str(item.get("claimed_by_name") or "").casefold()
            or query in str(item.get("category") or "").casefold()
            or query in str(item.get("close_reason") or "").casefold()
        ]
    selected_items = selected_items[:200]

    nav = "".join(
        f'<a class="tab {"active" if key == filter_name else ""}" href="/tickets?status={key}">{label}</a>'
        for key, label in (
            ("open", f"Offen ({len(open_items)})"),
            ("claimed", f"Übernommen ({len(claimed_items)})"),
            ("closed", f"Geschlossen ({len(closed_items)})"),
            ("rated", f"Bewertet ({rated_count})"),
            ("all", f"Alle ({len(items)})"),
        )
    )
    category_options = '<option value="">Alle Kategorien</option>' + "".join(
        f'<option value="{ws.html.escape(key)}" {"selected" if category_filter == key else ""}>{ws.html.escape(str(meta.get("emoji") or "🎫"))} {ws.html.escape(str(meta.get("name") or "Ticket"))}</option>'
        for key, meta in category_registry.items()
    )
    cards = []
    for ticket in selected_items:
        ticket_id = str(ticket.get("id") or "")
        safe_ticket_id = ws.html.escape(ticket_id)
        category_definition = category_registry.get(str(ticket.get("category")), {})
        category = str(category_definition.get("name") or "Ticket")
        emoji = str(category_definition.get("emoji") or "🎫")
        creator = ws.html.escape(str(ticket.get("user_name") or "Unbekannt"))
        opened = ws.html.escape(str(ticket.get("opened_at") or ""))
        channel_id = str(ticket.get("channel_id") or "")
        channel_link = (
            f'<a class="btn" href="https://discord.com/channels/{guild.id}/{channel_id}" target="_blank" rel="noopener">Discord öffnen ↗</a>'
            if channel_id.isdigit() else ""
        )
        closed = ticket.get("status") == "closed"
        is_claimed = bool(ticket.get("claimed_by_id"))
        priority = str(ticket.get("priority") or "normal")
        priority_label = PULSE_TICKET_PRIORITY_LABELS.get(priority, "🟢 Normal")
        status_html = (
            '<span class="state closed">Geschlossen</span>' if closed else
            ('<span class="state claimed">In Bearbeitung</span>' if is_claimed else '<span class="state open">Offen</span>')
        )
        actions = channel_link
        if closed:
            reason_html = ws.html.escape(str(ticket.get("close_reason") or "Kein Schließgrund hinterlegt"))
            actions += (
                f'<a class="btn" href="/tickets/transcript/{safe_ticket_id}">Transcript ansehen</a>'
                if ticket.get("transcript_path") else ""
            )
            actions += (
                f'<form method="post" action="/tickets/action"><input type="hidden" name="ticket_id" value="{safe_ticket_id}">'
                '<input type="hidden" name="action" value="reopen"><button class="btn primary" type="submit">Wieder öffnen</button></form>'
            )
            detail = f'<div class="detail">Schließgrund: {reason_html}</div>'
            if ticket.get("closed_by_name"):
                detail += f'<div class="muted">Geschlossen von: {ws.html.escape(str(ticket.get("closed_by_name")))}</div>'
        else:
            actions += (
                f'<form method="post" action="/tickets/action"><input type="hidden" name="ticket_id" value="{safe_ticket_id}">'
                '<input type="hidden" name="action" value="priority">'
                '<select name="priority" aria-label="Ticketpriorität">'
                + "".join(
                    f'<option value="{value}" {"selected" if priority == value else ""}>{label}</option>'
                    for value, label in PULSE_TICKET_PRIORITY_LABELS.items()
                )
                + '</select><button class="btn" type="submit">Priorität speichern</button></form>'
            )
            if is_claimed:
                if str(ticket.get("claimed_by_id")) == str(ctx.member.id) or ctx.perms.get("is_admin"):
                    actions += (
                        f'<form method="post" action="/tickets/action"><input type="hidden" name="ticket_id" value="{safe_ticket_id}">'
                        '<input type="hidden" name="action" value="unclaim"><button class="btn" type="submit">Freigeben</button></form>'
                    )
            else:
                actions += (
                    f'<form method="post" action="/tickets/action"><input type="hidden" name="ticket_id" value="{safe_ticket_id}">'
                    '<input type="hidden" name="action" value="claim"><button class="btn primary" type="submit">Übernehmen</button></form>'
                )
            actions += (
                f'<form method="post" action="/tickets/action" class="close-form"><input type="hidden" name="ticket_id" value="{safe_ticket_id}">'
                '<input type="hidden" name="action" value="close"><input name="reason" required maxlength="500" placeholder="Schließgrund">'
                '<button class="btn danger" type="submit">Schließen</button></form>'
            )
            detail = (
                f'<div class="detail">Bearbeiter: {ws.html.escape(str(ticket.get("claimed_by_name") or "Niemand"))} · Priorität: {ws.html.escape(priority_label)}</div>'
            )
        rating_html = (
            f'<div class="muted">Bewertung: {"⭐" * int(ticket.get("rating") or 0)} ({int(ticket.get("rating") or 0)}/5)'
            + (f' · {ws.html.escape(str(ticket.get("rating_comment") or ""))}' if ticket.get("rating_comment") else "")
            + '</div>'
            if ticket.get("rating") else ""
        )
        cards.append(
            '<article class="ticket"><div class="ticket-main"><div class="kicker">'
            + emoji + " " + ws.html.escape(category) + " · <code>" + safe_ticket_id + "</code> · "
            + ws.html.escape(priority_label) + "</div><h3>" + creator + "</h3>"
            + '<div class="muted">Eröffnet: ' + opened + "</div>"
            + detail + rating_html + '</div><div class="ticket-side">' + status_html
            + '<div class="actions">' + actions + "</div></div></article>"
        )
    listing = "".join(cards) or '<div class="empty">Keine Tickets entsprechen dieser Auswahl.</div>'
    message = ws.html.escape(str(ctx.msg or ""))
    notice = f'<div class="notice {"ok" if ctx.msg_ok else "err"}">{message}</div>' if message else ""

    panel_ids = ws.pulse_ticket_panel_channel_ids()
    panel_input = ", ".join(str(item) for item in panel_ids)
    log_open_id = ws.pulse_ticket_log_channel_id("created")
    log_claim_id = ws.pulse_ticket_log_channel_id("claimed")
    settings_html = ""
    panel_builder_html = (
        '<section class="panel-builder settings" id="panel-builder">'
        '<div class="builder-heading"><div><h2>🎛️ Panel-Builder</h2>'
        '<p>Der Panel-Builder ist nur für Dashboard-Administratoren verfügbar.</p></div></div></section>'
    )
    if ctx.perms.get("is_admin"):
        role_cfg = settings
        team_selected = role_cfg.get("team_role_ids", ctx.config.get("team_role_ids", []))
        highteam_selected = role_cfg.get("highteam_role_ids", [])
        leadership_selected = role_cfg.get("leadership_role_ids", [])
        panel_options = "".join(
            f'<option value="{channel.id}" {"selected" if channel.id in panel_ids else ""}>#{ws.html.escape(channel.name)} · {channel.id}</option>'
            for channel in sorted(guild.text_channels, key=lambda item: item.position)
        )
        channel_options_open = ws._ticket_channel_options(guild, [log_open_id])
        channel_options_claim = ws._ticket_channel_options(guild, [log_claim_id])
        team_options = ws._ticket_role_options(guild, "team_role_ids", team_selected)
        highteam_options = ws._ticket_role_options(guild, "highteam_role_ids", highteam_selected)
        leadership_options = ws._ticket_role_options(guild, "leadership_role_ids", leadership_selected)

        # Multi-panel designer: every panel can have its own Discord channel, embed and categories.
        panel_configs = settings.get("ticket_panels", [])
        panel_configs = [p for p in panel_configs if isinstance(p, dict)] if isinstance(panel_configs, list) else []
        text_channels = sorted(guild.text_channels, key=lambda item: item.position)
        role_list = [role for role in guild.roles if not role.is_default() and not role.managed]
        category_channels = sorted(guild.categories, key=lambda item: item.position)
        panel_cards = []
        active_categories = [(key, meta) for key, meta in category_registry.items() if meta.get("active", True)]

        for panel in panel_configs:
            pid = str(panel.get("id") or "")
            safe_pid = ws.html.escape(pid, quote=True)
            selected_keys = {str(value) for value in panel.get("category_keys", []) if str(value) in category_registry}
            channel_id = str(panel.get("channel_id") or "")
            channel_options_for_panel = '<option value="">Kanal auswählen …</option>' + "".join(
                f'<option value="{ch.id}" {"selected" if str(ch.id) == channel_id else ""}>#{ws.html.escape(ch.name)} · {ch.id}</option>'
                for ch in text_channels
            )
            category_checks = "".join(
                f'<label class="check"><input type="checkbox" name="category_keys" value="{ws.html.escape(key, quote=True)}" {"checked" if key in selected_keys else ""}><span>{ws.html.escape(str(meta.get("emoji") or "🎫"))} <strong>{ws.html.escape(str(meta.get("name") or key))}</strong><small>{ws.html.escape(str(meta.get("description") or ""))}</small></span></label>'
                for key, meta in active_categories
            )
            color_value = str(panel.get("color") or "#5865F2")
            if not ws.re.fullmatch(r"#[0-9a-fA-F]{6}", color_value):
                color_value = "#5865F2"
            state_label = "✅ Veröffentlicht" if panel.get("message_id") else "📝 Noch nicht veröffentlicht"
            panel_cards.append(f"""<details class="builder-item"><summary><span>{ws.html.escape(str(panel.get("name") or "Panel"))}</span><small>{state_label}</small></summary>
<form method="post" action="/tickets/panels/save" class="builder-form">
<input type="hidden" name="panel_id" value="{safe_pid}">
<label>Interner Panelname<input name="name" value="{ws.html.escape(str(panel.get("name") or ""), quote=True)}" maxlength="80" required></label>
<label>Panel-Kanal<select name="channel_id" required>{channel_options_for_panel}</select></label>
<label>Embed-Titel<input name="title" value="{ws.html.escape(str(panel.get("title") or panel.get("name") or "Ticket-Support"), quote=True)}" maxlength="256" required></label>
<label>Embed-Farbe<input type="color" name="color" value="{color_value}" required></label>
<label class="wide">Embed-Beschreibung<textarea name="description" maxlength="4000" rows="3" required>{ws.html.escape(str(panel.get("description") or ""))}</textarea></label>
<label class="wide">Fußzeile<input name="footer" value="{ws.html.escape(str(panel.get("footer") or "Pulse Ticket-System"), quote=True)}" maxlength="200"></label>
<fieldset class="wide"><legend>Kategorien in diesem Panel (bis zu 25)</legend><div class="check-grid">{category_checks}</div></fieldset>
<div class="wide actions"><button class="btn primary" type="submit">Änderungen speichern</button></div>
</form>
<div class="actions panel-actions">
<form method="post" action="/tickets/panels/publish"><input type="hidden" name="panel_id" value="{safe_pid}"><button class="btn success" type="submit">🚀 Panel veröffentlichen / aktualisieren</button></form>
<form method="post" action="/tickets/panels/delete" onsubmit="return confirm('Dieses Panel wirklich löschen? Die registrierte Panel-Nachricht wird ebenfalls entfernt.');"><input type="hidden" name="panel_id" value="{safe_pid}"><button class="btn danger" type="submit">Panel löschen</button></form>
</div></details>""")
        panel_cards_html = "".join(panel_cards) or '<div class="empty small-empty">Du hast noch keine eigenen Panels erstellt. Erstelle dein erstes Panel rechts.</div>'

        category_editor_cards = []
        for key, meta in category_registry.items():
            category_id_html = ws.html.escape(key, quote=True)
            selected_roles_raw = meta.get("role_ids") or settings.get(str(meta.get("group") or "team") + "_role_ids", ctx.config.get("team_role_ids", []))
            if not isinstance(selected_roles_raw, (list, tuple, set)):
                selected_roles_raw = []
            selected_role_ids = {str(value) for value in selected_roles_raw if str(value).isdigit()}
            parent_id = str(meta.get("parent_category_id") or "")
            parent_options = '<option value="">Standard-Ticketkategorie verwenden</option>' + "".join(
                f'<option value="{cat.id}" {"selected" if str(cat.id) == parent_id else ""}>📁 {ws.html.escape(cat.name)} · {cat.id}</option>'
                for cat in category_channels
            )
            role_options_for_category = "".join(
                f'<option value="{role.id}" {"selected" if str(role.id) in selected_role_ids else ""}>{ws.html.escape(role.name)} · {role.id}</option>'
                for role in sorted(role_list, key=lambda item: item.position, reverse=True)
            )
            group_options = "".join(
                f'<option value="{value}" {"selected" if str(meta.get("group") or "team") == value else ""}>{label}</option>'
                for value, label in (("team", "Support-Team"), ("highteam", "Highteam"), ("leadership", "Führungsebene"))
            )
            delete_form_html = ""
            if not meta.get("builtin"):
                delete_form_html = f"""<form method="post" action="/tickets/categories/delete" class="category-delete" onsubmit="return confirm('Diese eigene Kategorie wirklich löschen?');"><input type="hidden" name="category_id" value="{category_id_html}"><button class="btn danger" type="submit">Eigene Kategorie löschen</button></form>"""
            category_editor_cards.append(f"""<details class="builder-item category-item"><summary><span>{ws.html.escape(str(meta.get("emoji") or "🎫"))} {ws.html.escape(str(meta.get("name") or key))}</span><small>{"Standardkategorie" if meta.get("builtin") else "Eigene Kategorie"}</small></summary>
<form method="post" action="/tickets/categories/save" class="builder-form">
<input type="hidden" name="category_id" value="{category_id_html}">
<label>Name<input name="name" value="{ws.html.escape(str(meta.get("name") or ""), quote=True)}" maxlength="80" required></label>
<label>Präfix für Ticketkanäle<input name="prefix" value="{ws.html.escape(str(meta.get("prefix") or key), quote=True)}" pattern="[a-zA-Z0-9_-]{{1,24}}" maxlength="24" required></label>
<label>Emoji<input name="emoji" value="{ws.html.escape(str(meta.get("emoji") or "🎫"), quote=True)}" maxlength="100" required></label>
<label>Maximal offene Tickets (0 = unbegrenzt)<input type="number" name="max_open" min="0" max="1000" value="{int(meta.get("max_open") or 0)}"></label>
<label class="wide">Beschreibung im Auswahlmenü<input name="description" value="{ws.html.escape(str(meta.get("description") or ""), quote=True)}" maxlength="100" required></label>
<label>Discord-Zielkategorie<select name="parent_category_id">{parent_options}</select></label>
<label>Zuständige Rollen (Mehrfachauswahl)<select name="role_ids" multiple size="5">{role_options_for_category}</select></label>
<label class="wide">Begrüßung im neuen Ticket<textarea name="opening_message" maxlength="1800" rows="3">{ws.html.escape(str(meta.get("opening_message") or ""))}</textarea></label>
<label>Bearbeitungsbereich<select name="group">{group_options}</select></label>
<div class="wide actions"><button class="btn primary" type="submit">Kategorie speichern</button></div>
</form>
{delete_form_html}
</details>""")
        category_editor_html = "".join(category_editor_cards)
        new_category_options_roles = "".join(
            f'<option value="{role.id}">{ws.html.escape(role.name)} · {role.id}</option>'
            for role in sorted(role_list, key=lambda item: item.position, reverse=True)
        )
        new_parent_options = '<option value="">Standard-Ticketkategorie verwenden</option>' + "".join(
            f'<option value="{cat.id}">📁 {ws.html.escape(cat.name)} · {cat.id}</option>'
            for cat in category_channels
        )
        default_category_keys = [key for key, meta in active_categories][:25]
        new_panel_checks = "".join(
            f'<label class="check"><input type="checkbox" name="category_keys" value="{ws.html.escape(key, quote=True)}" {"checked" if key in default_category_keys else ""}><span>{ws.html.escape(str(meta.get("emoji") or "🎫"))} <strong>{ws.html.escape(str(meta.get("name") or key))}</strong><small>{ws.html.escape(str(meta.get("description") or ""))}</small></span></label>'
            for key, meta in active_categories
        )
        panel_builder_html = f"""<section class="panel-builder settings" id="panel-builder">
<div class="builder-heading"><div><div class="muted">PULSE TICKET SYSTEM</div><h2>🎛️ Panel-Builder</h2><p>Erstelle beliebig viele separate Panels. Jedes Panel hat einen eigenen Kanal, eigenes Embed-Design und eine eigene Kategorienauswahl. Speichern und anschließend veröffentlichen.</p></div><span class="builder-count">{len(panel_configs)} Panels</span></div>
<div class="builder-columns"><div><h3>Deine Panels</h3><div class="builder-list">{panel_cards_html}</div></div>
<div><h3>➕ Neues Panel erstellen</h3><form method="post" action="/tickets/panels/save" class="builder-form">
<label>Interner Panelname<input name="name" placeholder="z. B. Support-Zentrale" maxlength="80" required></label>
<label>Panel-Kanal<select name="channel_id" required><option value="">Kanal auswählen …</option>{''.join(f'<option value="{ch.id}">#{ws.html.escape(ch.name)} · {ch.id}</option>' for ch in text_channels)}</select></label>
<label>Embed-Titel<input name="title" value="Ticket-Support" maxlength="256" required></label>
<label>Embed-Farbe<input type="color" name="color" value="#5865F2" required></label>
<label class="wide">Embed-Beschreibung<textarea name="description" maxlength="4000" rows="4" required>Wähle unten die passende Kategorie aus. Pulse erstellt anschließend einen privaten Ticket-Kanal.</textarea></label>
<label class="wide">Fußzeile<input name="footer" value="Pulse Ticket-System" maxlength="200"></label>
<fieldset class="wide"><legend>Kategorien für dieses Panel (bis zu 25)</legend><div class="check-grid">{new_panel_checks}</div></fieldset>
<button class="btn primary wide" type="submit">Panel erstellen und speichern</button>
</form></div></div>
<hr>
<div class="builder-heading"><div><h3>📂 Kategorien verwalten</h3><p>Jede Kategorie kann ein eigenes Präfix, Emoji, Beschreibung, zuständige Rollen, Discord-Zielkategorie und einen Begrüßungstext besitzen. Füge Kategorien anschließend über die Checkboxen zu beliebigen Panels hinzu.</p></div></div>
<div class="category-editor-grid">{category_editor_html}
<details class="builder-item"><summary><span>➕ Neue Ticket-Kategorie anlegen</span><small>Benutzerdefiniert</small></summary>
<form method="post" action="/tickets/categories/save" class="builder-form">
<input type="hidden" name="category_id" value="">
<label>Name<input name="name" placeholder="z. B. Fraktionsverwaltung" maxlength="80" required></label>
<label>Präfix für Ticketkanäle<input name="prefix" placeholder="fraktion" pattern="[a-zA-Z0-9_-]{{1,24}}" maxlength="24" required></label>
<label>Emoji<input name="emoji" value="🎫" maxlength="100" required></label>
<label>Maximal offene Tickets (0 = unbegrenzt)<input type="number" name="max_open" min="0" max="1000" value="0"></label>
<label class="wide">Beschreibung im Auswahlmenü<input name="description" placeholder="Worum geht es in dieser Kategorie?" maxlength="100" required></label>
<label>Discord-Zielkategorie<select name="parent_category_id">{new_parent_options}</select></label>
<label>Zuständige Rollen (Mehrfachauswahl)<select name="role_ids" multiple size="5">{new_category_options_roles}</select></label>
<label class="wide">Begrüßung im neuen Ticket<textarea name="opening_message" maxlength="1800" rows="3" placeholder="Dieser Text wird im neuen Ticket angezeigt."></textarea></label>
<label>Bearbeitungsbereich<select name="group"><option value="team">Support-Team</option><option value="highteam">Highteam</option><option value="leadership">Führungsebene</option></select></label>
<button class="btn primary wide" type="submit">Kategorie erstellen</button>
</form></details>
</div></section>"""

        settings_html = f"""<section class="settings">
<details><summary>⚙ Ticket-System konfigurieren</summary>
<form method="post" action="/tickets/settings" class="settings-form">
<label>Panel-Kanäle (mehrere auswählen, für Mehrfachauswahl STRG halten)<select name="panel_channel_ids" multiple size="6" required>{panel_options}</select></label>
<label>Protokoll: neue Tickets<select name="open_log_channel_id" required>{channel_options_open}</select></label>
<label>Protokoll: beanspruchte Tickets<select name="claim_log_channel_id" required>{channel_options_claim}</select></label>
<label>Zuständige Rollen: Allgemeiner Support, Bug und Entbannungsantrag<select name="team_role_ids" multiple size="6">{team_options}</select></label>
<label>Zuständige Rollen: Highteam<select name="highteam_role_ids" multiple size="5">{highteam_options}</select></label>
<label>Zuständige Rollen: Führungsebene<select name="leadership_role_ids" multiple size="5">{leadership_options}</select></label>
<p class="muted">Die Rollenauswahl steuert Sichtbarkeit, Ping und Bearbeitungsrechte der jeweiligen Ticketkategorie. Wird für einen Bereich keine Rolle ausgewählt, greift bei allgemeinen Tickets die bestehende Pulse-Teamrollen-Konfiguration.</p>
<button class="btn primary" type="submit">Einstellungen speichern</button>
</form>
<form method="post" action="/tickets/setup-panels"><button class="btn" type="submit">Panels aktualisieren/einrichten</button></form>
</details></section>"""

    page = f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pulse · Ticket-Zentrale</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(circle at 12% 0%,#1a2850 0,transparent 35%),#0b1020;color:#e8eefb;font-family:system-ui,Segoe UI,sans-serif}}a{{color:inherit;text-decoration:none}}
.wrap{{max-width:1280px;margin:auto;padding:28px 18px 56px}}header,.hero{{display:flex;justify-content:space-between;gap:15px;flex-wrap:wrap;align-items:center}}.brand{{font-size:20px;font-weight:900}}.nav,.tabs,.actions{{display:flex;gap:8px;flex-wrap:wrap;align-items:center}}
h1{{font-size:clamp(28px,4vw,40px);margin:22px 0 8px}}.muted{{color:#9cabc5;font-size:12px}}.btn,.tab{{border:1px solid #2a3952;border-radius:10px;padding:9px 12px;font-size:12px;font-weight:800;background:#172238;color:#e8eefb;cursor:pointer;display:inline-flex;align-items:center}}.btn.primary,.tab.active{{background:#647cf5;border-color:#647cf5;color:white}}.btn.danger{{background:#502034;border-color:#81394d}}
.stats{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:22px 0}}.stat,.ticket,.settings{{background:#121a2c;border:1px solid #27354d;border-radius:17px;padding:16px}}.stat span{{color:#9cabc5;font-size:12px}}.stat strong{{display:block;font-size:28px;margin-top:4px}}
.ticket-list{{display:grid;gap:10px;margin-top:14px}}.ticket{{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}}.ticket-main{{flex:1;min-width:220px}}.kicker{{color:#b9c7ff;font-size:12px;font-weight:800;margin-bottom:8px}}h3{{margin:0 0 5px;font-size:17px}}.detail{{font-size:12px;color:#c4cde0;margin-top:10px;overflow-wrap:anywhere}}.ticket-side{{display:grid;justify-items:end;gap:10px;min-width:240px}}.actions form{{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:0}}.actions{{justify-content:flex-end;max-width:680px}}input,select{{max-width:100%;background:#0b1221;color:#e8eefb;border:1px solid #27354d;border-radius:9px;padding:9px;font-size:11px}}select[name="priority"]{{width:130px}}.close-form input[name="reason"]{{width:150px}}
.state{{font-size:10px;font-weight:900;border-radius:999px;padding:6px 9px}}.state.open{{background:#153b31;color:#9cf0d0}}.state.claimed{{background:#1c2c55;color:#bfcaff}}.state.closed{{background:#333b4c;color:#d9e0ed}}.empty{{text-align:center;padding:45px;color:#9cabc5;border:1px dashed #27354d;border-radius:17px}}.notice{{padding:12px;border-radius:12px;margin-top:14px;font-size:12px}}.notice.ok{{background:#123b30;color:#adf5d8}}.notice.err{{background:#4a1e2c;color:#ffd4dc}}footer{{margin-top:28px;color:#9cabc5;font-size:11px}}.filters{{display:flex;gap:9px;flex-wrap:wrap;margin:12px 0}}.filters input{{min-width:230px}}.filters select{{min-width:180px}}.settings{{margin-top:24px}}summary{{font-weight:900;cursor:pointer}}.settings-form{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin-top:18px}}.panel-builder{{padding:22px}}.builder-heading{{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}}.builder-heading h2{{margin:6px 0}}.panel-builder h3{{margin:16px 0 10px}}.builder-heading p{{max-width:900px;color:#9cabc5;font-size:13px}}.builder-count{{background:#202d4a;border:1px solid #34486f;padding:9px 13px;border-radius:999px;font-weight:800}}.builder-columns{{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:14px}}.builder-list,.category-editor-grid{{display:grid;gap:10px}}.category-editor-grid{{grid-template-columns:repeat(2,minmax(0,1fr));margin-top:12px}}.builder-item{{background:#0d1527;border:1px solid #2a3952;border-radius:12px;padding:13px;margin-bottom:10px}}.builder-item summary{{display:flex;justify-content:space-between;gap:10px;align-items:center}}.builder-item summary small{{color:#9cabc5;font-size:10px}}.builder-form{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:16px}}.builder-form label{{display:grid;gap:6px;font-size:12px;font-weight:750}}.builder-form input,.builder-form textarea,.builder-form select{{width:100%;font:inherit}}.builder-form textarea{{resize:vertical;background:#0b1221;color:#e8eefb;border:1px solid #27354d;border-radius:9px;padding:10px}}.builder-form .wide{{grid-column:1/-1}}.builder-form fieldset{{border:1px solid #2a3952;border-radius:10px;padding:12px;min-width:0}}.builder-form legend{{font-size:12px;font-weight:800;padding:0 6px}}.check-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}}.check{{display:flex!important;align-items:flex-start;gap:8px!important;padding:9px;background:#121a2c;border-radius:8px;font-weight:500!important}}.check input{{width:auto!important;margin-top:3px}}.check span{{display:grid;gap:3px}}.check small{{color:#9cabc5;font-weight:400}}.panel-actions{{justify-content:flex-start;margin-top:12px}}.category-delete{{margin-top:10px}}.btn.success{{background:#124534;border-color:#246c4e}}.small-empty{{padding:20px}}.settings-form label{{display:grid;gap:6px;font-size:12px;font-weight:800}}.settings-form select[multiple]{{width:100%;min-height:130px}}.settings-form p,.settings-form button{{grid-column:1/-1}}
@media(max-width:820px){{.stats{{grid-template-columns:repeat(2,minmax(0,1fr))}}.settings-form{{grid-template-columns:1fr}}.builder-columns,.category-editor-grid{{grid-template-columns:1fr}}.ticket-side{{width:100%;justify-items:start}}.actions{{justify-content:flex-start}}}}
@media(max-width:480px){{.stats{{grid-template-columns:1fr}}.wrap{{padding:18px 12px 40px}}}}
</style>{ws.SCROLL_RESTORE_SCRIPT}</head><body><main class="wrap">
<header><a class="brand" href="/dashboard">⚡ Pulse TeamOS</a><nav class="nav"><a class="btn" href="/dashboard">Dashboard</a><a class="btn" href="/team">Teamliste</a><a class="btn" href="/tickets">Ticket-Zentrale</a><a class="btn primary" href="/tickets/panels#panel-builder">Panel-Builder</a></nav></header>
<section class="hero"><div><div class="muted">BOCHUM RP · TEAM OPERATIONS · <strong>Pulse Release v{ws.PULSE_VERSION}</strong></div><h1>Ticket-Zentrale</h1><div class="muted">Tickets priorisieren, übernehmen, wieder öffnen, schließen und nachhalten – direkt in Pulse.</div></div><a class="btn" href="https://discord.com/channels/{guild.id}/{log_open_id}" target="_blank" rel="noopener">Öffnungsprotokoll ↗</a></section>
{notice}
{panel_builder_html}
<section class="stats"><div class="stat"><span>Offen</span><strong>{len(open_items)}</strong></div><div class="stat"><span>🚨 Dringend</span><strong>{urgent_count}</strong></div><div class="stat"><span>◉ Übernommen</span><strong>{len(claimed_items)}</strong></div><div class="stat"><span>★ Bewertet</span><strong>{rated_count}</strong></div></section>
<nav class="tabs">{nav}</nav>
<form class="filters" method="get" action="/tickets"><input name="q" value="{ws.html.escape(str(request.query_params.get('q', '')), quote=True)}" placeholder="Ticket-ID, Nutzer, Bearbeiter oder Grund suchen"><select name="category">{category_options}</select><input type="hidden" name="status" value="{ws.html.escape(filter_name)}"><button class="btn primary" type="submit">Suchen / filtern</button><a class="btn" href="/tickets">Zurücksetzen</a></form>
<section class="ticket-list">{listing}</section>
{settings_html}
<footer>Pulse TeamOS · Native Pulse-Tickets · Ticketdaten, Aktionen und Protokolle bleiben im eigenen Pulse-System.</footer>
</main></body></html>"""
    if request.url.path == "/tickets/panels":
        # Render a dedicated builder page instead of merely scrolling within the ticket list.
        # Reuse the established stylesheet and the same admin form handlers.
        document_head = page.split("<body>", 1)[0] + "<body>"
        page = document_head + f"""
<main class="wrap">
<header>
  <a class="brand" href="/dashboard">⚡ Pulse TeamOS</a>
  <nav class="nav">
    <a class="btn" href="/dashboard">Dashboard</a>
    <a class="btn" href="/team">Teamliste</a>
    <a class="btn" href="/tickets">Ticket-Zentrale</a>
    <a class="btn primary" href="/tickets/panels">Panel-Builder</a>
  </nav>
</header>
<section class="hero">
  <div><div class="muted">BOCHUM RP · TEAM OPERATIONS · <strong>Pulse Release v{ws.PULSE_VERSION}</strong></div>
  <h1>Ticket-Panel-Builder</h1>
  <div class="muted">Erstelle mehrere unabhängige Ticket-Panels und verwalte deren Kategorien direkt in Pulse.</div></div>
  <a class="btn" href="/tickets">← Zur Ticket-Zentrale</a>
</section>
{notice}
{panel_builder_html}
<footer>Pulse TeamOS · Ticket-Panel-Builder · Einstellungen werden im eigenen Pulse-System gespeichert.</footer>
</main></body></html>"""
    return ws.HTMLResponse(content=page, headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})

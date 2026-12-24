"""Tickets configuration routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.post("/tickets/settings")
async def pulse_tickets_dashboard_settings(
    request: ws.Request,
    panel_channel_ids: list[str] = ws.Form(default=[]),
    open_log_channel_id: str = ws.Form(...),
    claim_log_channel_id: str = ws.Form(...),
    team_role_ids: list[str] = ws.Form(default=[]),
    highteam_role_ids: list[str] = ws.Form(default=[]),
    leadership_role_ids: list[str] = ws.Form(default=[]),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, admin=True)
    if not panel_channel_ids:
        return ws.back("/tickets", "Bitte wähle mindestens einen Ticketpanel-Kanal aus.", False)
    if len(panel_channel_ids) > 25:
        return ws.back("/tickets", "Es können höchstens 25 Panel-Kanäle ausgewählt werden.", False)

    bot = getattr(request.app.state, "bot", None)
    if not bot or not bot.is_ready():
        return ws.back("/tickets", "Pulse-Bot ist nicht bereit.", False)

    valid_panels = []
    for raw in panel_channel_ids:
        try:
            channel_id = int(raw)
        except (TypeError, ValueError):
            return ws.back("/tickets", "Ungültige Panel-Kanal-ID.", False)
        channel = ctx.guild.get_channel(channel_id)
        if not isinstance(channel, ws.discord.TextChannel) or channel.guild.id != ctx.guild.id:
            return ws.back("/tickets", f"Panel-Kanal {channel_id} ist kein Textkanal dieses Servers.", False)
        if channel_id not in valid_panels:
            valid_panels.append(channel_id)

    log_ids = {}
    for key, raw in (("ticket_open_log_channel_id", open_log_channel_id), ("ticket_claim_log_channel_id", claim_log_channel_id)):
        try:
            channel_id = int(raw)
        except (TypeError, ValueError):
            return ws.back("/tickets", "Ungültige Protokoll-Kanal-ID.", False)
        channel = ctx.guild.get_channel(channel_id)
        if not isinstance(channel, ws.discord.TextChannel) or channel.guild.id != ctx.guild.id:
            return ws.back("/tickets", f"Protokoll-Kanal {channel_id} ist kein Textkanal dieses Servers.", False)
        log_ids[key] = channel_id

    role_values = {}
    for key, raw_values in (
        ("team_role_ids", team_role_ids),
        ("highteam_role_ids", highteam_role_ids),
        ("leadership_role_ids", leadership_role_ids),
    ):
        values = []
        for raw in raw_values:
            try:
                role_id = int(raw)
            except (TypeError, ValueError):
                return ws.back("/tickets", "Ungültige Rollen-ID.", False)
            role = ctx.guild.get_role(role_id)
            if role is None or role.is_default() or role.managed:
                return ws.back("/tickets", "Bitte wähle nur gültige, normale Serverrollen.", False)
            if role_id not in values:
                values.append(role_id)
        role_values[key] = values

    settings = ws.pulse_ticket_config()
    settings.update(log_ids)
    settings.update(role_values)
    settings["panel_channel_ids"] = valid_panels
    ws.pulse_db.set_setting("ticket_system_config", settings)
    return ws.back("/tickets", f"Ticket-Einstellungen gespeichert: {len(valid_panels)} Panelkanal/-kanäle konfiguriert.", True)


@router.post("/tickets/setup-panels")
async def pulse_ticket_panels_setup(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, admin=True)
    bot = getattr(request.app.state, "bot", None)
    if not bot or not bot.is_ready():
        return ws.back("/tickets", "Pulse-Bot ist nicht bereit.", False)
    cog = bot.get_cog("Tickets")
    if not cog or not hasattr(cog, "setup_panels_for_guild"):
        return ws.back("/tickets", "Das Pulse-Ticketmodul ist nicht geladen.", False)
    try:
        result = await cog.setup_panels_for_guild(ctx.guild)
    except (ws.discord.Forbidden, ws.discord.HTTPException) as exc:
        print(f"⚠️ Pulse-Ticketpanels über Dashboard konnten nicht eingerichtet werden ({type(exc).__name__}).")
        return ws.back("/tickets", "Discord hat die Einrichtung abgelehnt. Prüfe die Rechte des Bots.", False)
    successes = len(result.get("successes", []))
    failures = result.get("failures", [])
    message = f"Pulse-Ticketpanels: {successes}/{result.get('expected', 6)} eingerichtet."
    if failures:
        message += " Nicht eingerichtet: " + "; ".join(failures)
    return ws.back("/tickets", message, successes > 0 and not failures)



@router.post("/tickets/panels/save")
async def pulse_ticket_panel_save(
    request: ws.Request,
    name: str = ws.Form(...),
    channel_id: str = ws.Form(...),
    title: str = ws.Form(...),
    description: str = ws.Form(...),
    color: str = ws.Form("#5865F2"),
    footer: str = ws.Form("Pulse Ticket-System"),
    panel_id: str = ws.Form(""),
    category_keys: list[str] = ws.Form(default=[]),
    thumbnail_url: str = ws.Form(""),
    banner_url: str = ws.Form(""),
    use_server_icon: bool = ws.Form(False),
    show_load: bool = ws.Form(False),
    list_categories: bool = ws.Form(False),
    component_style: str = ws.Form("select"),
    placeholder: str = ws.Form(""),
    welcome_title: str = ws.Form(""),
    welcome_message: str = ws.Form(""),
    ping_roles: bool = ws.Form(False),
    remove_thumbnail: bool = ws.Form(False),
    remove_banner: bool = ws.Form(False),
    builder_v2: bool = ws.Form(False),
    thumbnail_upload: ws.UploadFile | None = ws.File(None),
    banner_upload: ws.UploadFile | None = ws.File(None),
    welcome_thumbnail_url: str = ws.Form(""),
    welcome_banner_url: str = ws.Form(""),
    welcome_use_avatar: bool = ws.Form(False),
    remove_welcome_thumbnail: bool = ws.Form(False),
    remove_welcome_banner: bool = ws.Form(False),
    welcome_thumbnail_upload: ws.UploadFile | None = ws.File(None),
    welcome_banner_upload: ws.UploadFile | None = ws.File(None),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, admin=True)
    bot = getattr(request.app.state, "bot", None)
    if not bot or not bot.is_ready():
        return ws.back("/tickets/panels", "Pulse-Bot ist nicht bereit. Panel wurde nicht gespeichert.", False)
    try:
        target_channel_id = int(channel_id)
    except (TypeError, ValueError):
        return ws.back("/tickets/panels", "Bitte wähle einen gültigen Panel-Kanal aus.", False)
    target_channel = ctx.guild.get_channel(target_channel_id)
    if not isinstance(target_channel, ws.discord.TextChannel) or target_channel.guild.id != ctx.guild.id:
        return ws.back("/tickets/panels", "Der ausgewählte Panel-Kanal gehört nicht zu diesem Server.", False)

    cleaned_name = str(name).strip()[:80]
    cleaned_title = str(title).strip()[:256]
    cleaned_description = str(description).strip()[:4000]
    cleaned_footer = str(footer).strip()[:200]
    cleaned_color = str(color).strip()
    if not cleaned_name or not cleaned_title or not cleaned_description:
        return ws.back("/tickets/panels", "Panelname, Embed-Titel und Beschreibung sind Pflichtfelder.", False)
    if not ws.re.fullmatch(r"#[0-9a-fA-F]{6}", cleaned_color):
        return ws.back("/tickets/panels", "Die Embed-Farbe ist ungültig.", False)

    registry = ws.pulse_ticket_category_registry()
    if len(category_keys) > 25:
        return ws.back("/tickets/panels", "Pro Panel sind höchstens 25 Kategorien möglich.", False)
    valid_keys = []
    for key in category_keys:
        key = str(key).strip()
        if key not in registry or not registry[key].get("active", True):
            return ws.back("/tickets/panels", "Eine ausgewählte Ticket-Kategorie ist ungültig oder deaktiviert.", False)
        if key not in valid_keys:
            valid_keys.append(key)
    if not valid_keys:
        return ws.back("/tickets/panels", "Wähle mindestens eine Kategorie für dieses Panel aus.", False)

    settings = ws.pulse_ticket_config()
    panels = settings.get("ticket_panels", [])
    panels = [p for p in panels if isinstance(p, dict)] if isinstance(panels, list) else []
    cleaned_panel_id = str(panel_id or "").strip()
    existing = next((p for p in panels if str(p.get("id") or "") == cleaned_panel_id), None) if cleaned_panel_id else None
    if cleaned_panel_id and existing is None:
        return ws.back("/tickets/panels", "Das zu bearbeitende Panel wurde nicht gefunden. Bitte lade die Seite neu.", False)
    if existing is None:
        cleaned_panel_id = "panel_" + ws.secrets.token_hex(6)
        existing = {"id": cleaned_panel_id, "created_at": ws.utc_now_naive_iso()}
        panels.append(existing)

    existing.update({
        "id": cleaned_panel_id,
        "name": cleaned_name,
        "channel_id": target_channel_id,
        "title": cleaned_title,
        "description": cleaned_description,
        "color": cleaned_color.upper(),
        "footer": cleaned_footer or "Pulse Ticket-System",
        "category_keys": valid_keys,
    })
    if builder_v2:
        # Fields of the visual builder; older forms without them keep the stored values.
        from pulse_ticket_design import normalize_panel
        candidate = normalize_panel({
            **existing,
            "thumbnail_url": thumbnail_url, "banner_url": banner_url,
            "use_server_icon": use_server_icon, "show_load": show_load,
            "component_style": component_style, "placeholder": placeholder,
            "welcome_title": str(welcome_title).strip()[:256],
            "welcome_message": str(welcome_message).strip()[:3500],
            "ping_roles": ping_roles,
            "welcome_thumbnail_url": welcome_thumbnail_url, "welcome_banner_url": welcome_banner_url,
            "welcome_use_avatar": welcome_use_avatar,
        })
        for key, raw_url in (("thumbnail_url", thumbnail_url), ("banner_url", banner_url),
                             ("welcome_thumbnail_url", welcome_thumbnail_url), ("welcome_banner_url", welcome_banner_url)):
            if raw_url.strip() and not candidate[key]:
                return ws.back(f"/tickets/panels?panel={cleaned_panel_id}", "Bild-URLs müssen mit https:// beginnen.", False)
        for key in ("thumbnail_url", "banner_url", "use_server_icon", "show_load", "component_style",
                    "placeholder", "welcome_title", "welcome_message", "ping_roles",
                    "welcome_thumbnail_url", "welcome_banner_url", "welcome_use_avatar"):
            existing[key] = candidate[key]
        existing["list_categories"] = bool(list_categories)
        for kind, upload, remove in (
            ("thumbnail", thumbnail_upload, remove_thumbnail),
            ("banner", banner_upload, remove_banner),
            ("welcome_thumbnail", welcome_thumbnail_upload, remove_welcome_thumbnail),
            ("welcome_banner", welcome_banner_upload, remove_welcome_banner),
        ):
            file_key = f"{kind}_file"
            if remove and existing.get(file_key):
                ws._remove_ticket_panel_image(existing.get(file_key), cleaned_panel_id)
                existing[file_key] = ""
            if upload is not None and upload.filename:
                stored, error = await ws._store_ticket_panel_image(upload, cleaned_panel_id, kind)
                if error:
                    return ws.back(f"/tickets/panels?panel={cleaned_panel_id}", error, False)
                if existing.get(file_key):
                    ws._remove_ticket_panel_image(existing.get(file_key), cleaned_panel_id)
                existing[file_key] = stored
    settings["ticket_panels"] = panels
    ws.pulse_db.set_setting("ticket_system_config", settings)
    target = f"/tickets/panels?panel={cleaned_panel_id}" if builder_v2 else "/tickets/panels"
    return ws.back(target, f"Panel „{cleaned_name}“ wurde gespeichert. Klicke auf „Panel veröffentlichen / aktualisieren“, um es in Discord anzuzeigen.", True)


TICKET_PANEL_IMAGE_DIR = ws.DATA_DIR / "uploads" / "ticket_panels"



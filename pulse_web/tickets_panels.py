"""Tickets panels routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

async def _store_ticket_panel_image(upload: ws.UploadFile, panel_id: str, kind: str):
    """Validate (signature + size) and store an uploaded panel image; returns (filename, error)."""
    from pulse_ticket_design import MAX_PANEL_IMAGE_BYTES, detect_image_type
    from pulse_uploads import save_image_upload
    safe_pid = ws.re.sub(r"[^A-Za-z0-9_-]", "", panel_id)[:40] or "panel"
    # Streamed to disk in chunks: a full 8 MB read per image pushed the container RAM up.
    return await save_image_upload(
        upload, ws.TICKET_PANEL_IMAGE_DIR, lambda ext: f"{safe_pid}_{kind}_{ws.secrets.token_hex(4)}.{ext}",
        MAX_PANEL_IMAGE_BYTES, detect=detect_image_type,
        too_large=f"Das Bild ist zu groß (maximal {MAX_PANEL_IMAGE_BYTES // (1024 * 1024)} MB).",
        wrong_type="Nur PNG-, JPG-, GIF- oder WEBP-Bilder sind erlaubt.",
    )


def _remove_ticket_panel_image(filename: str, panel_id: str):
    """Delete only images this panel owns inside the panel image folder."""
    safe_pid = ws.re.sub(r"[^A-Za-z0-9_-]", "", str(panel_id))[:40] or "panel"
    name = ws.os.path.basename(str(filename or ""))
    if not name.startswith(safe_pid + "_"):
        return
    path = (ws.TICKET_PANEL_IMAGE_DIR / name).resolve()
    if path.parent == ws.TICKET_PANEL_IMAGE_DIR.resolve() and path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


@router.get("/tickets/panels/media/{filename}")
async def pulse_ticket_panel_media(request: ws.Request, filename: str, user_session: str = ws.Cookie(None)):
    ws.auth(request, user_session, admin=True)
    name = ws.os.path.basename(filename)
    if not ws.re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.(png|jpg|gif|webp)", name):
        raise ws.HTTPException(status_code=404, detail="Bild nicht gefunden.")
    path = ws.contained_file(ws.TICKET_PANEL_IMAGE_DIR, name)
    if not path or not ws.os.path.isfile(path):
        raise ws.HTTPException(status_code=404, detail="Bild nicht gefunden.")
    return ws.FileResponse(path=path, headers={"Cache-Control": "private, max-age=300"})


@router.post("/tickets/panels/duplicate")
async def pulse_ticket_panel_duplicate(request: ws.Request, panel_id: str = ws.Form(...), user_session: str = ws.Cookie(None)):
    ws.auth(request, user_session, admin=True)
    settings = ws.pulse_ticket_config()
    panels = [p for p in settings.get("ticket_panels", []) if isinstance(p, dict)] if isinstance(settings.get("ticket_panels"), list) else []
    source = next((p for p in panels if str(p.get("id") or "") == str(panel_id)), None)
    if source is None:
        return ws.back("/tickets/panels", "Panel wurde nicht gefunden.", False)
    duplicate = {k: v for k, v in source.items() if k not in {"message_id", "published_channel_id", "thumbnail_file", "banner_file", "welcome_thumbnail_file", "welcome_banner_file"}}
    duplicate["id"] = "panel_" + ws.secrets.token_hex(6)
    duplicate["name"] = (str(source.get("name") or "Panel") + " (Kopie)")[:80]
    duplicate["created_at"] = ws.utc_now_naive_iso()
    panels.append(duplicate)
    settings["ticket_panels"] = panels
    ws.pulse_db.set_setting("ticket_system_config", settings)
    return ws.back(f"/tickets/panels?panel={duplicate['id']}", "Panel dupliziert. Hochgeladene Bilder bitte neu wählen.", True)


@router.post("/tickets/automation")
async def pulse_ticket_automation_save(
    request: ws.Request,
    unclaimed_ping_minutes: int = ws.Form(0),
    staff_reply_hours: int = ws.Form(0),
    user_reminder_hours: int = ws.Form(0),
    auto_close_hours: int = ws.Form(0),
    escalation_minutes: int = ws.Form(0),
    reopen_window_days: int = ws.Form(0),
    auto_assign_enabled: bool = ws.Form(False),
    max_open_per_staff: int = ws.Form(5),
    user_session: str = ws.Cookie(None),
):
    ws.auth(request, user_session, admin=True)
    from pulse_ticket_design import automation_settings, reopen_settings
    from pulse_ticket_distribution import distribution_settings
    settings = ws.pulse_ticket_config()
    current_automation = automation_settings(settings.get("automation"))
    category_sla = {
        key: dict(value)
        for key, value in current_automation.get("category_sla", {}).items()
        if isinstance(value, dict)
    }
    form = await request.form()
    pattern = ws.re.compile(r"^sla__([a-z0-9_-]{1,80})__(unclaimed_ping_minutes|staff_reply_hours|user_reminder_hours|escalation_minutes)$")
    for field, raw_value in form.multi_items():
        match = pattern.fullmatch(str(field))
        if not match:
            continue
        category, key = match.groups()
        raw_value = str(raw_value or "").strip()
        if not raw_value:
            category_sla.get(category, {}).pop(key, None)
        else:
            try:
                category_sla.setdefault(category, {})[key] = int(raw_value)
            except (TypeError, ValueError):
                return ws.back("/tickets/panels?tab=automation", f"Ungültiger SLA-Wert für Kategorie {category}.", False)
        if category in category_sla and not category_sla[category]:
            category_sla.pop(category, None)

    settings["automation"] = automation_settings({
        "unclaimed_ping_minutes": unclaimed_ping_minutes,
        "staff_reply_hours": staff_reply_hours,
        "user_reminder_hours": user_reminder_hours,
        "auto_close_hours": auto_close_hours,
        "escalation_minutes": escalation_minutes,
        "category_sla": category_sla,
    })
    settings["reopen"] = reopen_settings({"window_days": reopen_window_days})
    settings["distribution"] = distribution_settings({
        "enabled": auto_assign_enabled,
        "max_open_per_staff": max_open_per_staff,
    })
    ws.pulse_db.set_setting("ticket_system_config", settings)
    return ws.back("/tickets/panels?tab=automation", "Ticket-Automatik gespeichert.", True)


@router.post("/tickets/panels/publish")
async def pulse_ticket_panel_publish(
    request: ws.Request,
    panel_id: str = ws.Form(...),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, admin=True)
    bot = getattr(request.app.state, "bot", None)
    if not bot or not bot.is_ready():
        return ws.back("/tickets/panels", "Pulse-Bot ist nicht bereit. Das Panel wurde nicht veröffentlicht.", False)
    cog = bot.get_cog("Tickets")
    if not cog or not hasattr(cog, "publish_panel_for_guild"):
        return ws.back("/tickets/panels", "Der neue Pulse-Panel-Builder ist im laufenden Bot noch nicht geladen. Bitte den Host-Prozess neu starten.", False)
    try:
        result = await cog.publish_panel_for_guild(ctx.guild, panel_id)
    except ValueError as exc:
        return ws.back("/tickets/panels", str(exc), False)
    except (ws.discord.Forbidden, ws.discord.HTTPException) as exc:
        print(f"⚠️ Pulse-Panel {panel_id} konnte nicht veröffentlicht werden ({type(exc).__name__}).")
        return ws.back("/tickets/panels", "Discord hat das Veröffentlichen abgelehnt. Prüfe Kanalzugriff sowie Rechte zum Senden von Nachrichten und Einbettungen.", False)
    return ws.back("/tickets/panels", f"Panel „{result.get('panel_name', 'Panel')}“ wurde in {result.get('channel', 'Discord')} veröffentlicht bzw. aktualisiert.", True)


@router.post("/tickets/panels/delete")
async def pulse_ticket_panel_delete(
    request: ws.Request,
    panel_id: str = ws.Form(...),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, admin=True)
    settings = ws.pulse_ticket_config()
    panels = settings.get("ticket_panels", [])
    panels = [p for p in panels if isinstance(p, dict)] if isinstance(panels, list) else []
    panel = next((p for p in panels if str(p.get("id") or "") == str(panel_id)), None)
    if panel is None:
        return ws.back("/tickets/panels", "Panel wurde nicht gefunden.", False)
    bot = getattr(request.app.state, "bot", None)
    message_id = panel.get("message_id")
    destination_id = panel.get("published_channel_id") or panel.get("channel_id")
    if message_id and bot and bot.is_ready():
        try:
            destination = ctx.guild.get_channel(int(destination_id or 0))
            if isinstance(destination, ws.discord.TextChannel):
                message = await destination.fetch_message(int(message_id))
                await message.delete(reason="Pulse-Panel über die Website gelöscht")
        except ws.discord.NotFound:
            pass
        except (ws.discord.Forbidden, ws.discord.HTTPException, TypeError, ValueError) as exc:
            print(f"⚠️ Pulse-Panel {panel_id} konnte nicht entfernt werden ({type(exc).__name__}).")
            return ws.back("/tickets/panels", "Die Panel-Nachricht konnte nicht entfernt werden. Prüfe die Rechte des Bots; die Konfiguration bleibt erhalten.", False)
    settings["ticket_panels"] = [p for p in panels if str(p.get("id") or "") != str(panel_id)]
    ws.pulse_db.set_setting("ticket_system_config", settings)
    return ws.back("/tickets/panels", "Panel und seine Konfiguration wurden gelöscht.", True)


@router.post("/tickets/categories/save")
async def pulse_ticket_category_save(
    request: ws.Request,
    name: str = ws.Form(...),
    prefix: str = ws.Form(...),
    emoji: str = ws.Form("🎫"),
    description: str = ws.Form(...),
    max_open: int = ws.Form(0),
    parent_category_id: str = ws.Form(""),
    claimed_category_id: str = ws.Form(""),
    opening_message: str = ws.Form(""),
    group: str = ws.Form("team"),
    category_id: str = ws.Form(""),
    role_ids: list[str] = ws.Form(default=[]),
    ping_role_ids: list[str] = ws.Form(default=[]),
    channel_label: str = ws.Form(""),
    ping_roles_field: str = ws.Form(""),
    welcome_title: str = ws.Form(""),
    button_style: str = ws.Form("primary"),
    builder_v2: bool = ws.Form(False),
    return_to: str = ws.Form(""),
    welcome_banner_url: str = ws.Form(""),
    remove_welcome_banner: str = ws.Form(""),
    welcome_banner_upload: ws.UploadFile | None = ws.File(None),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, admin=True)
    cleaned_banner_url = str(welcome_banner_url or "").strip()[:500]
    if cleaned_banner_url and not ws.re.fullmatch(r"https://[^\s<>\"']{4,500}", cleaned_banner_url):
        return ws.back("/tickets/panels?tab=categories", "Die Banner-URL muss mit https:// beginnen.", False)
    if builder_v2:
        # Questions arrive as q_label_1..5 (+placeholder/required/long) from the visual builder.
        form = await request.form()
        from pulse_ticket_design import BUTTON_STYLES, clean_questions
        questions = clean_questions([
            {
                "label": form.get(f"q_label_{i}", ""),
                "placeholder": form.get(f"q_placeholder_{i}", ""),
                "required": bool(form.get(f"q_required_{i}")),
                "long": bool(form.get(f"q_long_{i}")),
            }
            for i in range(1, 6)
        ])
        if button_style not in BUTTON_STYLES:
            button_style = "primary"
    cleaned_name = str(name).strip()[:80]
    cleaned_prefix = str(prefix).strip().lower()
    cleaned_emoji = str(emoji).strip()[:100] or "🎫"
    cleaned_description = str(description).strip()[:100]
    cleaned_opening = str(opening_message).strip()[:1800]
    if not cleaned_name or not cleaned_description:
        return ws.back("/tickets/panels", "Kategorien benötigen einen Namen und eine Beschreibung.", False)
    if not ws.re.fullmatch(r"[a-z0-9_-]{1,24}", cleaned_prefix):
        return ws.back("/tickets/panels", "Das Präfix darf nur Buchstaben, Zahlen, Bindestriche und Unterstriche enthalten (max. 24 Zeichen).", False)
    if group not in {"team", "highteam", "leadership"}:
        return ws.back("/tickets/panels", "Ungültiger Bearbeitungsbereich.", False)
    if not 0 <= int(max_open) <= 1000:
        return ws.back("/tickets/panels", "Die Auslastungsgrenze muss zwischen 0 und 1000 liegen.", False)

    parent_id = 0
    if str(parent_category_id or "").strip():
        try:
            parent_id = int(parent_category_id)
        except (TypeError, ValueError):
            return ws.back("/tickets/panels", "Ungültige Discord-Kategorie.", False)
        parent = ctx.guild.get_channel(parent_id)
        if not isinstance(parent, ws.discord.CategoryChannel) or parent.guild.id != ctx.guild.id:
            return ws.back("/tickets/panels", "Die ausgewählte Ticket-Zielkategorie gehört nicht zu diesem Server.", False)

    claimed_id = 0
    if str(claimed_category_id or "").strip():
        try:
            claimed_id = int(claimed_category_id)
        except (TypeError, ValueError):
            return ws.back("/tickets/panels", "Ungültige Discord-Kategorie für übernommene Tickets.", False)
        claimed_parent = ctx.guild.get_channel(claimed_id)
        if not isinstance(claimed_parent, ws.discord.CategoryChannel) or claimed_parent.guild.id != ctx.guild.id:
            return ws.back("/tickets/panels", "Die Kategorie für übernommene Tickets gehört nicht zu diesem Server.", False)

    role_values = []
    for raw in role_ids:
        try:
            role_id = int(raw)
        except (TypeError, ValueError):
            return ws.back("/tickets/panels", "Ungültige Rollen-ID.", False)
        role = ctx.guild.get_role(role_id)
        if role is None or role.is_default() or role.managed:
            return ws.back("/tickets/panels", "Bitte wähle nur gültige, normale Serverrollen.", False)
        if role_id not in role_values:
            role_values.append(role_id)

    ping_values = []
    for raw in ping_role_ids:
        try:
            ping_id = int(raw)
        except (TypeError, ValueError):
            return ws.back("/tickets/panels?tab=categories", "Ungültige Ping-Rolle.", False)
        ping_role = ctx.guild.get_role(ping_id)
        if ping_role is None or ping_role.is_default() or ping_role.managed:
            return ws.back("/tickets/panels?tab=categories", "Bitte wähle als Ping nur normale Serverrollen (kein @everyone, keine Bot-Rollen).", False)
        if ping_id not in ping_values:
            ping_values.append(ping_id)
    if len(ping_values) > 10:
        return ws.back("/tickets/panels?tab=categories", "Höchstens 10 Ping-Rollen pro Kategorie.", False)

    registry = ws.pulse_ticket_category_registry()
    key = str(category_id or "").strip()
    if key:
        if key not in registry:
            return ws.back("/tickets/panels", "Die zu bearbeitende Kategorie wurde nicht gefunden.", False)
    else:
        key = "custom_" + ws.secrets.token_hex(5)
        while key in registry:
            key = "custom_" + ws.secrets.token_hex(5)
    settings = ws.pulse_ticket_config()
    definitions = settings.get("ticket_categories", [])
    definitions = [item for item in definitions if isinstance(item, dict)] if isinstance(definitions, list) else []
    category_value = {
        "id": key,
        "name": cleaned_name,
        "prefix": cleaned_prefix,
        "emoji": cleaned_emoji,
        "description": cleaned_description,
        "max_open": int(max_open),
        "group": group,
        "role_ids": role_values,
        "parent_category_id": parent_id,
        "claimed_category_id": claimed_id,
        "opening_message": cleaned_opening,
        "active": True,
    }
    previous = next((item for item in definitions if str(item.get("id") or "") == key), {})
    if ping_roles_field:
        # The builder sends this marker, so an empty selection really means "nobody is pinged".
        category_value["ping_role_ids"] = ping_values
    elif "ping_role_ids" in previous:
        category_value["ping_role_ids"] = previous["ping_role_ids"]
    if builder_v2:
        category_value.update({
            "welcome_title": str(welcome_title).strip()[:256],
            "questions": questions,
            "button_style": button_style,
            "welcome_banner_url": cleaned_banner_url,
            "welcome_banner_file": str(previous.get("welcome_banner_file") or ""),
            "channel_label": ws.re.sub(r"\s+", " ", str(channel_label or "")).strip()[:40],
        })
        # Own welcome banner per category (uploaded file > URL > panel banner).
        owner = f"cat-{key}"
        if remove_welcome_banner and category_value["welcome_banner_file"]:
            ws._remove_ticket_panel_image(category_value["welcome_banner_file"], owner)
            category_value["welcome_banner_file"] = ""
        if welcome_banner_upload is not None and welcome_banner_upload.filename:
            stored, error = await ws._store_ticket_panel_image(welcome_banner_upload, owner, "welcome_banner")
            if error:
                return ws.back("/tickets/panels?tab=categories", error, False)
            if category_value["welcome_banner_file"]:
                ws._remove_ticket_panel_image(category_value["welcome_banner_file"], owner)
            category_value["welcome_banner_file"] = stored
    else:
        # Older forms don't send these fields; keep what the visual builder stored.
        for extra in ("welcome_title", "questions", "button_style", "claimed_category_id",
                      "welcome_banner_url", "welcome_banner_file", "channel_label"):
            if extra in previous:
                category_value[extra] = previous[extra]
    replaced = False
    for index, item in enumerate(definitions):
        if str(item.get("id") or "") == key:
            definitions[index] = category_value
            replaced = True
            break
    if not replaced:
        definitions.append(category_value)
    settings["ticket_categories"] = definitions
    ws.pulse_db.set_setting("ticket_system_config", settings)
    target = return_to if ws.re.fullmatch(r"/tickets/panels(\?[A-Za-z0-9_=&-]{0,120})?", str(return_to or "")) else "/tickets/panels"
    return ws.back(target, f"Kategorie „{cleaned_name}“ wurde gespeichert und steht im Panel-Builder zur Auswahl.", True)



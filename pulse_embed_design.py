"""Central Discord design system for Pulse embeds.

One place for semantic colours, brand footer, Discord limits, safe text and
template rendering. Cogs ask for a *meaning* ("success", "warning") instead of
hard-coding discord.Color.* values, so the look stays consistent and can be
changed by an administrator in "Verwaltung → Discord-Auftritt".

The pure helpers here need no Discord connection and are unit-tested.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from string import Formatter

BRANDING_SETTING_KEY = "discord_branding"

# Pulse brand indigo plus calm semantic colours (no rainbow).
DEFAULT_COLORS = {
    "brand": "#5B5CF0",    # Pulse-Hauptfarbe, Information
    "success": "#12B76A",  # erledigt, bestätigt
    "warning": "#F79009",  # Aufmerksamkeit nötig
    "danger": "#F04438",   # Fehler, kritisch, Sanktion
    "neutral": "#667085",  # Protokoll, Audit, Status
    "highlight": "#EAB308",  # Auszeichnung, Beförderung
}
# Semantic aliases used by the cogs.
KIND_ALIASES = {
    "info": "brand", "primary": "brand", "brand": "brand",
    "success": "success", "ok": "success",
    "warning": "warning", "warn": "warning",
    "danger": "danger", "error": "danger", "critical": "danger",
    "neutral": "neutral", "audit": "neutral", "log": "neutral",
    "highlight": "highlight", "award": "highlight",
}
DEFAULT_BRANDING = {
    "brand_name": "Pulse TeamOS",
    "footer_text": "© BOCHUM RP | V1 · Pulse TeamOS",
    "colors": dict(DEFAULT_COLORS),
    # Pulse uses Discord Components V2 containers for a consistent, bar-free card layout.
    "style": "modern",
    "accent_bar": False,
}
# Components V2: all text of one message together may not exceed 4000 characters.
LAYOUT_TEXT_LIMIT = 4000

# Discord hard limits (https://discord.com/developers/docs/resources/message#embed-object-embed-limits)
LIMITS = {
    "title": 256, "description": 4096, "field_name": 256, "field_value": 1024,
    "footer": 2048, "author": 256, "fields": 25, "total": 6000, "content": 2000,
}

_HEX_RE = re.compile(r"^#?([0-9A-Fa-f]{6})$")
_cache: dict = {"at": 0.0, "value": None}
_CACHE_SECONDS = 30.0


# --------------------------------------------------------------------------- branding
def normalize_hex(value, fallback: str) -> str:
    match = _HEX_RE.match(str(value or "").strip())
    return f"#{match.group(1).upper()}" if match else fallback


def normalize_branding(raw) -> dict:
    """Validated branding with defaults for every missing/invalid value."""
    raw = raw if isinstance(raw, dict) else {}
    colors_raw = raw.get("colors") if isinstance(raw.get("colors"), dict) else {}
    brand_name = re.sub(r"\s+", " ", str(raw.get("brand_name") or "")).strip()[:60]
    footer = re.sub(r"\s+", " ", str(raw.get("footer_text") or "")).strip()[:160]
    return {
        "brand_name": brand_name or DEFAULT_BRANDING["brand_name"],
        "footer_text": footer or DEFAULT_BRANDING["footer_text"],
        "colors": {key: normalize_hex(colors_raw.get(key), default) for key, default in DEFAULT_COLORS.items()},
        # Older installations may still have "classic" or accent_bar=true saved.
        # Normalize both to the current neutral Components V2 design.
        "style": DEFAULT_BRANDING["style"],
        "accent_bar": False,
    }


def branding() -> dict:
    """Current branding (cached briefly so busy cogs do not hit SQLite per embed)."""
    now = time.monotonic()
    if _cache["value"] is not None and now - _cache["at"] < _CACHE_SECONDS:
        return _cache["value"]
    try:
        import pulse_db
        value = normalize_branding(pulse_db.get_setting(BRANDING_SETTING_KEY, {}))
    except Exception:
        value = normalize_branding({})
    _cache.update(at=now, value=value)
    return value


def save_branding(raw) -> dict:
    import pulse_db
    value = normalize_branding(raw)
    pulse_db.set_setting(BRANDING_SETTING_KEY, value)
    invalidate_cache()
    return value


def invalidate_cache() -> None:
    _cache.update(at=0.0, value=None)


def color_int(kind: str = "info", brand: dict | None = None) -> int:
    palette = (brand or branding())["colors"]
    key = KIND_ALIASES.get(str(kind or "info").lower(), "brand")
    return int(palette.get(key, DEFAULT_COLORS[key]).lstrip("#"), 16)


def color(kind: str = "info") -> None:
    """Legacy embed color argument; None keeps Discord from drawing a colored side rail."""
    return None


def footer_text(extra: str = "") -> str:
    base = branding()["footer_text"]
    return truncate(f"{base} · {extra}" if extra else base, LIMITS["footer"])


# --------------------------------------------------------------------------- text safety
def truncate(value, limit: int, ellipsis: str = "…") -> str:
    text = str(value if value is not None else "")
    if len(text) <= limit:
        return text
    return text[: max(0, limit - len(ellipsis))].rstrip() + ellipsis


_MASS_MENTION_RE = re.compile(r"@(everyone|here)", re.IGNORECASE)
_ROLE_MENTION_RE = re.compile(r"<@&\d+>")


def neutralize_mentions(text) -> str:
    """Break @everyone/@here and role pings in user-provided text (zero-width joiner)."""
    text = _MASS_MENTION_RE.sub(lambda m: "@\u200b" + m.group(1), str(text or ""))
    return _ROLE_MENTION_RE.sub(lambda m: m.group(0).replace("<@&", "<@\u200b&"), text)


def discord_timestamp(value: datetime | None, style: str = "f") -> str:
    """Discord renders <t:…> in each reader's local time zone."""
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return f"<t:{int(value.timestamp())}:{style}>"


# --------------------------------------------------------------------------- templates
class TemplateError(ValueError):
    pass


def template_variables(template: str) -> list[str]:
    """Names used in a {placeholder} template; raises TemplateError on broken braces."""
    names = []
    try:
        for _, field, spec, conversion in Formatter().parse(str(template or "")):
            if field is None:
                continue
            if not re.fullmatch(r"[a-z_]{1,32}", field) or spec or conversion:
                raise TemplateError(f"Ungültiger Platzhalter „{{{field}}}“.")
            names.append(field)
    except ValueError as exc:
        if isinstance(exc, TemplateError):
            raise
        raise TemplateError("Geschweifte Klammern sind nicht geschlossen. Nutze Platzhalter wie {display_name}.") from exc
    return names


def validate_template(template: str, allowed) -> list[str]:
    """Return human-readable problems (empty list = fine)."""
    try:
        used = template_variables(template)
    except TemplateError as exc:
        return [str(exc)]
    unknown = sorted({name for name in used if name not in set(allowed)})
    return [f"Unbekannter Platzhalter {{{name}}}." for name in unknown]


def render_template(template: str, values: dict) -> str:
    """Fill placeholders; unknown/unavailable ones become '–' instead of leaking '{x}'."""
    out = []
    try:
        parts = list(Formatter().parse(str(template or "")))
    except ValueError:
        return str(template or "").replace("{", "(").replace("}", ")")
    for literal, field, _, _ in parts:
        out.append(literal)
        if field is not None:
            value = values.get(field)
            out.append(str(value) if value not in (None, "") else "–")
    return "".join(out)


# --------------------------------------------------------------------------- embed spec
def build_embed_spec(kind: str = "info", *, title: str = "", description: str = "", fields=(),
                     thumbnail_url: str = "", image_url: str = "", footer: str | None = None,
                     timestamp: datetime | None = None, author_name: str = "", author_icon_url: str = "",
                     brand: dict | None = None) -> dict:
    """Pure, limit-safe embed description (dict) – converted by to_discord_embed()."""
    brand = brand or branding()
    spec = {
        "color": color_int(kind, brand),
        "icon_kind": kind,
        "title": truncate(title.strip(), LIMITS["title"]) if title else "",
        "description": truncate(description.strip(), LIMITS["description"]) if description else "",
        "fields": [],
        "thumbnail_url": safe_image_url(thumbnail_url),
        "image_url": safe_image_url(image_url),
        "footer": truncate(brand["footer_text"] if footer is None else footer, LIMITS["footer"]),
        "timestamp": timestamp,
        "author_name": truncate(author_name, LIMITS["author"]) if author_name else "",
        "author_icon_url": safe_image_url(author_icon_url),
    }
    for field in list(fields)[: LIMITS["fields"]]:
        name, value, inline = (tuple(field) + (False,))[:3]
        name = truncate(str(name or "").strip() or "\u200b", LIMITS["field_name"])
        value = truncate(str(value or "").strip() or "–", LIMITS["field_value"])
        spec["fields"].append((name, value, bool(inline)))
    _fit_total(spec)
    return spec


def _fit_total(spec: dict) -> None:
    """Shrink the description if the whole embed exceeds Discord's 6000-char total."""
    def total():
        return (len(spec["title"]) + len(spec["description"]) + len(spec["footer"]) + len(spec["author_name"])
                + sum(len(n) + len(v) for n, v, _ in spec["fields"]))
    while total() > LIMITS["total"] and spec["fields"]:
        spec["fields"].pop()
    overflow = total() - LIMITS["total"]
    if overflow > 0:
        spec["description"] = truncate(spec["description"], max(0, len(spec["description"]) - overflow))


def safe_image_url(value) -> str:
    """Only https:// or attachment:// images; anything else is dropped."""
    url = str(value or "").strip()
    if url.startswith("attachment://") and re.fullmatch(r"attachment://[A-Za-z0-9_.-]{1,100}", url):
        return url
    if re.fullmatch(r"https://[^\s<>\"']{4,1500}", url):
        return url
    return ""


def to_discord_embed(spec: dict):
    from pulse_discord_icons import PulseEmbed
    embed = PulseEmbed(color=None, title=spec["title"] or None, icon_kind=spec.get("icon_kind"),
                       description=spec["description"] or None, timestamp=spec.get("timestamp"))
    for name, value, inline in spec["fields"]:
        embed.add_field(name=name, value=value, inline=inline)
    if spec["thumbnail_url"]:
        embed.set_thumbnail(url=spec["thumbnail_url"])
    if spec["image_url"]:
        embed.set_image(url=spec["image_url"])
    if spec["author_name"]:
        embed.set_author(name=spec["author_name"], icon_url=spec["author_icon_url"] or None)
    if spec["footer"]:
        embed.set_footer(text=spec["footer"])
    return embed


def make_embed(kind: str = "info", **kwargs):
    """Brand embed in one call: make_embed('success', title=..., description=..., fields=[...])."""
    return to_discord_embed(build_embed_spec(kind, **kwargs))


def _card_fields(items, *, inline_default: bool) -> list[tuple[str, str, bool]]:
    """Normalise card field tuples and neutralise mass/role mentions in dynamic values."""
    result = []
    for item in items or ():
        if not isinstance(item, (tuple, list)) or len(item) not in (2, 3):
            raise ValueError("Kartenfelder müssen aus (Name, Wert) oder (Name, Wert, Inline) bestehen.")
        name, value = item[0], item[1]
        inline = bool(item[2]) if len(item) == 3 else inline_default
        safe_name = neutralize_mentions(name if name not in (None, "") else "–")
        safe_value = neutralize_mentions(value if value not in (None, "") else "–")
        result.append((safe_name, safe_value, inline))
    return result


def make_status_card(
    kind: str = "info",
    *,
    title: str,
    status: str = "",
    description: str = "",
    metrics=(),
    details=(),
    timestamp: datetime | None = None,
    thumbnail_url: str = "",
    footer_extra: str = "",
):
    """Standard status card: state first, primary metrics second, operational details last."""
    description_parts = []
    if status:
        description_parts.append(f"**{neutralize_mentions(status)}**")
    if description:
        description_parts.append(neutralize_mentions(description))
    fields = _card_fields(metrics, inline_default=True)
    fields.extend(_card_fields(details, inline_default=False))
    footer = footer_text(footer_extra) if footer_extra else None
    return make_embed(
        kind,
        title=neutralize_mentions(title),
        description="\n\n".join(description_parts),
        fields=fields,
        timestamp=timestamp,
        thumbnail_url=thumbnail_url,
        footer=footer,
    )


def make_event_card(
    kind: str = "info",
    *,
    title: str,
    event: str,
    actor: str = "",
    target: str = "",
    reason: str = "",
    details=(),
    timestamp: datetime | None = None,
    thumbnail_url: str = "",
    footer_extra: str = "",
):
    """Standard event card for team actions, recruiting and workflow decisions."""
    fields = []
    if actor:
        fields.append(("AUSGEFÜHRT VON", actor, True))
    if target:
        fields.append(("BETROFFEN", target, True))
    if reason:
        fields.append(("BEGRÜNDUNG", reason, False))
    fields.extend(_card_fields(details, inline_default=False))
    fields = _card_fields(fields, inline_default=False)
    footer = footer_text(footer_extra) if footer_extra else None
    return make_embed(
        kind,
        title=neutralize_mentions(title),
        description=neutralize_mentions(event),
        fields=fields,
        timestamp=timestamp,
        thumbnail_url=thumbnail_url,
        footer=footer,
    )


def make_audit_card(
    kind: str = "neutral",
    *,
    title: str,
    action: str,
    actor: str,
    target: str,
    reason: str = "",
    reference: str = "",
    details=(),
    timestamp: datetime | None = None,
    footer_extra: str = "AUDIT-PROTOKOLL",
):
    """Standard audit card with an explicit actor, target, reason and source reference."""
    fields = [
        ("AKTEUR", actor, True),
        ("ZIEL", target, True),
    ]
    if reason:
        fields.append(("GRUND", reason, False))
    if reference:
        fields.append(("REFERENZ", reference, False))
    fields.extend(_card_fields(details, inline_default=False))
    fields = _card_fields(fields, inline_default=False)
    footer = footer_text(footer_extra) if footer_extra else None
    return make_embed(
        kind,
        title=neutralize_mentions(title),
        description=neutralize_mentions(action),
        fields=fields,
        timestamp=timestamp,
        footer=footer,
    )


def make_metrics_card(
    kind: str = "info",
    *,
    title: str,
    summary: str = "",
    metrics=(),
    details=(),
    period: str = "",
    timestamp: datetime | None = None,
    thumbnail_url: str = "",
    footer_extra: str = "",
):
    """Standard KPI card: compact inline metrics followed by timeframe and context."""
    context = list(details or ())
    if period:
        context.insert(0, ("ZEITRAUM", period, False))
    return make_status_card(
        kind,
        title=title,
        description=summary,
        metrics=metrics,
        details=context,
        timestamp=timestamp,
        thumbnail_url=thumbnail_url,
        footer_extra=footer_extra,
    )


def progress_bar(current, total, *, width: int = 20) -> str:
    """Return an occupancy-aware segmented meter; unknown or invalid totals produce no bar."""
    if isinstance(current, bool) or isinstance(total, bool) or isinstance(width, bool):
        return ""
    try:
        current_value = int(current)
        total_value = int(total)
        width_value = int(width)
    except (TypeError, ValueError, OverflowError):
        return ""
    if current_value < 0 or total_value < 1 or width_value < 1 or width_value > 40:
        return ""
    is_full = current_value >= total_value
    percent = min(100 if is_full else 99, round(100 * current_value / total_value))
    filled = min(width_value if is_full else width_value - 1, round(width_value * percent / 100))
    segment = "🟥" if percent >= 90 else "🟨" if percent >= 70 else "🟩"
    return f"{segment * filled}{'▫️' * (width_value - filled)}  **{percent}%**"


def apply_brand_footer(embed, extra: str = ""):
    """Add the brand footer to an existing embed that has none (keeps custom footers)."""
    try:
        if not (embed.footer and embed.footer.text):
            embed.set_footer(text=footer_text(extra))
    except Exception:
        pass
    return embed


# --------------------------------------------------------------------------- modern layout
def layout_text_blocks(spec: dict, *, mention_line: str = "", heading: str = "###", reserved: int = 0) -> dict:
    """Pure text plan for the modern container, trimmed to Discord's 4000-character total.

    reserved: characters already used by extra blocks (e.g. the ticket load section).
    """
    from pulse_discord_icons import decorate_label

    title = spec.get("title") or ""
    title_url = spec.get("title_url")
    body = spec.get("description") or ""
    source_fields = spec.get("fields", [])
    fields = [f"**{name}**\n{value}" for name, value, _ in source_fields]
    footer = spec.get("footer") or ""
    stamp = discord_timestamp(spec.get("timestamp"), "f") if spec.get("timestamp") else ""
    footer_line = f"-# {footer}{' · ' + stamp if stamp else ''}" if (footer or stamp) else ""
    fixed = len(title) + len(mention_line) + sum(len(f) for f in fields) + len(footer_line) + reserved + 8
    if title_url:
        fixed += len(title_url) + 4
    room = max(0, LAYOUT_TEXT_LIMIT - fixed - len(body))
    decorated = decorate_label(title, kind=spec.get("icon_kind"), heading=True, room=room, limit=LAYOUT_TEXT_LIMIT)
    room -= len(decorated) - len(title)
    head = f"{heading} [{decorated}]({title_url})" if decorated and title_url else (
        f"{heading} {decorated}" if decorated else ""
    )
    fields = []
    for name, value, _ in source_fields:
        label = decorate_label(name, room=room, limit=LAYOUT_TEXT_LIMIT)
        room -= len(label) - len(name)
        fields.append(f"**{label}**\n{value}")
    fixed = len(head) + len(mention_line) + sum(len(f) for f in fields) + len(footer_line) + reserved + 8
    body = truncate(body, max(0, LAYOUT_TEXT_LIMIT - fixed))
    main = "\n".join(part for part in (mention_line, head, body) if part)
    return {"main": main, "fields": fields, "footer": footer_line}


def layout_from_spec(spec: dict, *, mention_line: str = "", action_items=(), action_rows=(), view=None,
                     brand: dict | None = None, heading: str = "##", extra_blocks=(), rows_outside: bool = False,
                     accent_colour: int | None = None, separate_sections: bool = False):
    """Discord Components V2 message (container with text, avatar on the right, banner, footer).

    action_items: buttons placed in an action row inside the container (e.g. verification).
    view: an existing LayoutView to fill (persistent views); a new one is created otherwise.
    """
    import discord
    from discord import ui

    brand = brand or branding()
    extra_blocks = [truncate(b, 2500) for b in extra_blocks if b]
    blocks = layout_text_blocks(spec, mention_line=mention_line, heading=heading,
                                reserved=sum(len(b) for b in extra_blocks))
    children = []
    if spec.get("thumbnail_url"):
        children.append(ui.Section(ui.TextDisplay(blocks["main"] or "\u200b"), accessory=ui.Thumbnail(spec["thumbnail_url"])))
    elif blocks["main"]:
        children.append(ui.TextDisplay(blocks["main"]))
    if separate_sections and children and blocks["fields"]:
        children.append(ui.Separator(spacing=discord.SeparatorSpacing.small))
    for field in blocks["fields"]:
        children.append(ui.TextDisplay(field))
    for block in extra_blocks:
        children.append(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large))
        children.append(ui.TextDisplay(block))
    if spec.get("image_url"):
        children.append(ui.MediaGallery(discord.MediaGalleryItem(spec["image_url"])))
    rows = [ui.ActionRow(*row) for row in action_rows if row]
    has_actions = bool(action_items or rows and not rows_outside)
    if separate_sections and has_actions and children:
        children.append(ui.Separator(spacing=discord.SeparatorSpacing.small))
    if action_items:
        children.append(ui.ActionRow(*action_items))
    if not rows_outside:
        children.extend(rows)
    if blocks["footer"]:
        if not (separate_sections and has_actions):
            children.append(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        children.append(ui.TextDisplay(blocks["footer"]))
    layout = view if view is not None else ui.LayoutView(timeout=None)
    layout.add_item(ui.Container(*children, accent_colour=accent_colour))
    if rows_outside:
        # Like GalaxyBot panels: the selection menu sits directly below the card.
        for row in rows:
            layout.add_item(row)
    return layout


def is_modern(brand: dict | None = None) -> bool:
    return (brand or branding()).get("style") == "modern"

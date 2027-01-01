"""Pulse application emojis and presentation helpers for Discord cards."""
from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path

import discord

_LOG = logging.getLogger(__name__)
_ASSETS = Path(__file__).with_name("assets") / "discord_icons"
_FALLBACKS = {
    "pulse": "⚡", "success": "✅", "warning": "⚠️", "danger": "❌",
    "shield": "🛡️", "ticket": "🎫", "team": "👥", "person": "👤",
    "form": "📝", "calendar": "📅", "clock": "⏱️", "chart": "📊",
    "log": "📜", "bell": "🔔", "voice": "🎧", "settings": "⚙️",
    "lock": "🔒", "star": "⭐", "message": "💬", "archive": "📦",
}
_SYMBOLS = {symbol.rstrip("\ufe0f"): key for key, symbol in _FALLBACKS.items()}
_SYMBOLS.update({
    "✔": "success", "🟢": "success", "🟡": "warning", "🛑": "danger", "🔴": "danger",
    "🚨": "shield", "⚖": "shield", "🎟": "ticket", "🤝": "team",
    "📋": "form", "📩": "form", "📌": "form", "🗓": "calendar", "🕒": "clock",
    "📈": "chart", "📉": "chart", "📂": "archive", "📁": "archive",
    "🧠": "voice", "🎙": "voice", "🔊": "voice", "🔐": "lock", "🔓": "lock",
    "🏆": "star", "🏅": "star", "📢": "bell", "📡": "bell",
    "💙": "team", "♥": "pulse", "◉": "pulse", "🧭": "pulse",
    "📥": "person", "↩": "ticket", "🚦": "warning",
})
_LEGACY_NAMES = {
    "ticket:1360768000235409559": "ticket",
    "chartsimple:1492541035497128132": "chart",
    "ut_low:1360768000239769621": "success",
}
_CUSTOM_PREFIX = re.compile(r"^<a?:([a-zA-Z0-9_]+):([0-9]+)>(?:\s+|$)")
_WORDS = (
    ("ticket", r"tickets?\w*|fälle?|fall|transkript\w*"),
    ("voice", r"voice|sprachkanal\w*|warteraum|support\w*"),
    ("shield", r"moderation\w*|automod\w*|schutz\w*|sanktion\w*|bann?(?:s|en)?|sicherheit\w*"),
    ("form", r"bewerbung\w*|recruiting|aufgaben?\w*|checklist\w*|antr[aä]g\w*"),
    ("calendar", r"termine?\w*|meeting\w*|event\w*|kalender\w*|buchung\w*"),
    ("clock", r"dienst\w*|schicht\w*|abmeldung\w*"),
    ("chart", r"statisti\w*|auslastung\w*|report\w*|aktivität\w*|metriken?"),
    ("log", r"audit\w*|log\w*|protokoll\w*"),
    ("bell", r"ankündigung\w*|benachrichtigung\w*|erinnerung\w*|neuigkeiten"),
    ("archive", r"backup\w*|archiv\w*|sicherung\w*"),
    ("team", r"team\w*|willkommen|mitglieder\w*|rollen\w*"),
    ("settings", r"einstellung\w*|konfiguration\w*|setup|automatisierung\w*"),
    ("message", r"feedback\w*|nachricht\w*|umfrage\w*"),
)
_TITLE_RULES = [(key, re.compile(rf"\b(?:{words})\b", re.IGNORECASE)) for key, words in _WORDS]
_KIND_ICONS = {
    "ok": "success", "success": "success", "warn": "warning", "warning": "warning",
    "error": "danger", "danger": "danger", "critical": "danger",
    "audit": "log", "log": "log", "highlight": "star", "award": "star",
}
_installed: dict[str, discord.Emoji] = {}


async def prepare_icons(client: discord.Client) -> None:
    """Reuse the application's existing emoji IDs and upload missing Pulse artwork."""
    _installed.clear()
    try:
        async with asyncio.timeout(35):
            existing = {emoji.name: emoji for emoji in await client.fetch_application_emojis()}
            for key in _FALLBACKS:
                name = f"pulse_{key}"
                if name in existing:
                    _installed[key] = existing[name]
            for key in (key for key in _FALLBACKS if key not in _installed):
                name = f"pulse_{key}"
                _installed[key] = await client.create_application_emoji(
                    name=name, image=(_ASSETS / f"{name}.png").read_bytes(),
                )
    except (discord.HTTPException, OSError, TimeoutError) as error:
        _LOG.warning("Pulse-Emojis teilweise verfügbar (%s/%s, %s).",
                     len(_installed), len(_FALLBACKS), type(error).__name__)


def icon(key: str) -> str:
    """Discord text markup, with a matching Unicode fallback."""
    emoji = _installed.get(key)
    return str(emoji) if emoji is not None else _FALLBACKS[key]


def component_icon(value: str) -> str:
    """Upgrade a stock Unicode component icon and preserve configured custom emoji."""
    key = _SYMBOLS.get(value.rstrip("\ufe0f"))
    return icon(key) if key in _installed else value


def _split_prefix(label: str) -> tuple[str | None, str]:
    custom = _CUSTOM_PREFIX.match(label)
    if custom:
        name, emoji_id = custom.groups()
        key = _LEGACY_NAMES.get(f"{name}:{emoji_id}") or name.removeprefix("pulse_")
        if key in _FALLBACKS and (name.startswith("pulse_") or f"{name}:{emoji_id}" in _LEGACY_NAMES):
            return key, label[custom.end():]
        return "external", label
    symbol, _, rest = label.partition(" ")
    key = _SYMBOLS.get(symbol.rstrip("\ufe0f"))
    return (key, rest.lstrip()) if key else (None, label)


def plain_label(label: str) -> str:
    """Card identity independent of the installed emoji IDs and legacy decoration."""
    return _split_prefix(label)[1]


def decorate_label(label: str, *, kind: str | None = None, heading: bool = False,
                   room: int, limit: int) -> str:
    """Replace stock decoration within the caller's remaining Discord text budget."""
    key, text = _split_prefix(label)
    if key == "external":
        return label
    if key is None and heading:
        key = _KIND_ICONS.get(kind) or next(
            (key for key, pattern in _TITLE_RULES if pattern.search(text)), "pulse",
        )
    emoji = _installed.get(key)
    if emoji is None:
        # Older Pulse-authored text can still contain an external hard-coded ID.
        if key and _CUSTOM_PREFIX.match(label):
            return f"{icon(key)} {text}".rstrip()
        return label
    result = f"{emoji} {text}".rstrip()
    return result if len(result) <= min(limit, len(label) + room) else label


class PulseEmbed(discord.Embed):
    """An embed which adds the current app's icons when sent or edited."""
    __slots__ = ("icon_kind",)

    def __init__(self, *, icon_kind: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self.icon_kind = icon_kind

    def raw_dict(self) -> dict:
        return super().to_dict()

    def copy(self):
        copy = self.from_dict(self.raw_dict())
        copy.icon_kind = getattr(self, "icon_kind", None)
        return copy

    def to_dict(self) -> dict:
        return self.wire_dict(room=max(0, 6000 - len(self)))

    def wire_dict(self, *, room: int) -> dict:
        payload = self.raw_dict()
        title = payload.get("title", "")
        new_title = decorate_label(title, kind=getattr(self, "icon_kind", None),
                                   heading=True, room=room, limit=256)
        if new_title:
            payload["title"] = new_title
        room -= len(new_title) - len(title)
        if "fields" in payload:
            fields = []
            for field in payload["fields"]:
                name = decorate_label(field["name"], room=room, limit=256)
                room -= len(name) - len(field["name"])
                fields.append({**field, "name": name})
            payload["fields"] = fields
        return payload

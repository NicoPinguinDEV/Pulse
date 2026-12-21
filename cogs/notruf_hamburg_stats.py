"""Discord live dashboard for the configured Emergency Hamburg private server.

The upstream endpoint is an unofficial public listing and only exposes a limited
set of currently listed servers. A missing entry is therefore never interpreted
as an offline server or as zero players.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import discord
import httpx
from discord.ext import commands, tasks

import pulse_db
import pulse_jobs
import pulse_ids as _pulse_ids
from pulse_embed_design import footer_text as _brand_footer_text, make_embed as _make_brand_embed
from pulse_discord_style import send_styled, upsert_styled

API_URL = "https://api.emergency-hamburg.com/public/servers"
POLL_INTERVAL_SECONDS = 600
JOB_NAME = "Notruf Hamburg Spieler-Dashboard"
STATE_KEY = "notruf_hamburg_dashboard_v1"
DEFAULT_CHANNEL_ID = _pulse_ids.NOTRUF_HAMBURG_STATS_CHANNEL_ID
DEFAULT_SERVER_NAME = "Bochum RP"
DEFAULT_OWNER_NAME = ""
DEFAULT_SERVER_CODE = ""
DEFAULT_RADIO_CODE = ""


def _env_text(key: str, default: str = "") -> str:
    return str(os.getenv(key, default) or "").strip()


def _is_join_url(value: str) -> bool:
    try:
        parsed = urlparse(str(value or "").strip())
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and (parsed.hostname or "").lower() in {"roblox.com", "www.roblox.com"}
        and parsed.path in {"/share", "/games/start"}
    )


def _as_count(value, field: str, *, optional: bool = False) -> int | None:
    if value is None and optional:
        return None
    if isinstance(value, bool):
        raise ValueError(f"Ungültiger Zahlenwert für {field}.")
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Ungültiger Zahlenwert für {field}.") from exc
    if number < 0:
        raise ValueError(f"Negativer Zahlenwert für {field}.")
    return number


def parse_server_list(
    payload,
    private_server_id: str,
    *,
    fallback_server_name: str = DEFAULT_SERVER_NAME,
    fallback_owner_name: str = DEFAULT_OWNER_NAME,
) -> dict | None:
    """Return one exact server match, None if absent, or raise for malformed data."""
    wanted = str(private_server_id or "").strip().casefold()
    if not wanted:
        raise ValueError("Private-Server-ID fehlt.")
    if not isinstance(payload, list):
        raise ValueError("Die Serverliste hat ein unerwartetes Format.")

    for entry in payload:
        if not isinstance(entry, dict):
            continue
        found = str(entry.get("privateServerId") or "").strip().casefold()
        if found != wanted:
            continue

        current = _as_count(entry.get("currentPlayers"), "currentPlayers")
        maximum = _as_count(entry.get("maxPlayers"), "maxPlayers", optional=True)
        if maximum is not None and maximum < 1:
            maximum = None
        return {
            "private_server_id": found,
            "server_name": str(entry.get("serverName") or fallback_server_name).strip()[:100],
            "owner_name": str(entry.get("ownerName") or fallback_owner_name).strip()[:80],
            "current_players": current,
            "max_players": maximum,
        }
    return None


def _safe_text(value: str, limit: int = 100) -> str:
    value = discord.utils.escape_mentions(str(value or "").strip())
    value = discord.utils.escape_markdown(value)
    return value[:limit] or "Nicht angegeben"


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _timestamp(value: str | None) -> str:
    parsed = _parse_iso(value)
    return discord.utils.format_dt(parsed, style="R") if parsed else "Nicht verfügbar"


def _load_state() -> dict:
    try:
        value = pulse_db.get_setting(STATE_KEY, {})
    except Exception as exc:
        print(f"⚠️ Notruf-Hamburg: Pulse-Statusspeicher nicht lesbar ({type(exc).__name__}).")
        return {}
    return value if isinstance(value, dict) else {}


def _save_state(state: dict) -> None:
    pulse_db.set_setting(STATE_KEY, state)


def _occupancy_display(current: int, maximum: int | None, *, width: int = 20) -> str:
    """Return a clearly segmented capacity meter with occupancy-aware colours."""
    try:
        current_value = max(0, int(current))
        maximum_value = int(maximum) if maximum is not None else 0
    except (TypeError, ValueError, OverflowError):
        return ""
    if maximum_value < 1:
        return ""

    percent = min(100, max(0, int(round(100 * current_value / maximum_value))))
    filled = max(0, min(width, int(round(width * percent / 100))))
    # Traffic-light colours show how close the server is to full capacity.
    marker = "🟥" if percent >= 90 else "🟨" if percent >= 70 else "🟩"
    bar = marker * filled + "▫️" * (width - filled)
    free_slots = max(0, maximum_value - current_value)
    return (
        f"{bar}\n"
        f"**{percent}% AUSLASTUNG** · **{free_slots} Plätze frei**"
    )


def build_dashboard_embed(
    *,
    status: str,
    checked_at: str,
    current: dict | None,
    last_success: dict | None,
    server_name: str = DEFAULT_SERVER_NAME,
    owner_name: str = DEFAULT_OWNER_NAME,
    server_code: str = DEFAULT_SERVER_CODE,
    radio_code: str = DEFAULT_RADIO_CODE,
    error_hint: str = "",
    thumbnail_url: str = "",
) -> discord.Embed:
    """Build the Notruf-Hamburg card using Pulse's configurable Discord design system."""
    states = {
        "online": (
            "success",
            "🟢 SERVER ONLINE",
            "Der private Server wurde bei der letzten Abfrage in der Serverliste gefunden.",
        ),
        "not_listed": (
            "warning",
            "🟠 SERVER NICHT GELISTET",
            "Der Server ist aktuell nicht in der öffentlichen Liste sichtbar. Das bedeutet nicht automatisch, dass er offline ist.",
        ),
        "error": (
            "danger",
            "🔴 DATENQUELLE NICHT ERREICHBAR",
            "Die aktuelle Spielerabfrage ist fehlgeschlagen. Vorhandene ältere Werte werden separat als letzter bekannter Stand angezeigt.",
        ),
        "starting": (
            "info",
            "🟡 SERVERABFRAGE STARTET",
            "Pulse bereitet die erste Live-Abfrage für diesen Server vor.",
        ),
    }
    kind, status_title, status_description = states.get(status, states["error"])
    shown = current if isinstance(current, dict) else None
    previous = last_success if isinstance(last_success, dict) else None

    display_server = (shown or previous or {}).get("server_name") or server_name
    display_owner = (shown or previous or {}).get("owner_name") or owner_name
    description = (
        f"**{_safe_text(display_server, 80)}**\n"
        f"{status_title}\n"
        f"{status_description}\n\n"
        "Automatische Aktualisierung alle **10 Minuten**."
    )

    fields: list[tuple[str, str, bool]] = []
    if shown is not None:
        players = shown.get("current_players", 0)
        maximum = shown.get("max_players")
        maximum_text = str(maximum) if maximum is not None else "–"
        player_value = f"# {players} / {maximum_text}\n**SPIELER ONLINE**"
        occupancy = _occupancy_display(players, maximum)
        if occupancy:
            player_value += f"\n{occupancy}"
        fields.append(("👥 LIVE-SPIELERSTAND", player_value, False))
    else:
        fields.append((
            "👥 LIVE-SPIELERSTAND",
            "**Aktuell nicht verfügbar**\nPulse zeigt keine erfundene Null-Spielerzahl an.",
            False,
        ))
        if previous is not None:
            old_players = previous.get("current_players", "–")
            old_maximum = previous.get("max_players")
            old_maximum_text = str(old_maximum) if old_maximum is not None else "–"
            previous_value = (
                f"**{old_players} / {old_maximum_text} Spieler**\n"
                f"Zuletzt erfolgreich {_timestamp(previous.get('fetched_at'))}"
            )
            old_occupancy = _occupancy_display(old_players, old_maximum)
            if old_occupancy:
                previous_value += f"\n{old_occupancy}"
            fields.append(("📌 LETZTER BEKANNTER STAND", previous_value, False))

    fields.extend((
        (
            "🖥️ SERVERINFORMATIONEN",
            f"**Servername**\n{_safe_text(display_server, 100)}\n\n"
            f"**Besitzer**\n`{_safe_text(display_owner, 80)}`",
            True,
        ),
        (
            "🔐 SERVERKENNUNGEN",
            f"**Servercode**\n`{_safe_text(server_code, 32)}`\n\n"
            f"**Funkcode**\n`{_safe_text(radio_code, 32)}`",
            True,
        ),
        (
            "🕒 ÜBERWACHUNG",
            f"**Letzte Prüfung**\n{_timestamp(checked_at)}\n\n"
            "**Aktualisierungsintervall**\nAlle 10 Minuten",
            False,
        ),
    ))
    if error_hint:
        fields.append(("⚠️ HINWEIS", _safe_text(error_hint, 250), False))

    return _make_brand_embed(
        kind,
        title="🚨 NOTRUF HAMBURG",
        description=description,
        fields=fields,
        author_name="BOCHUM RP · SERVERMONITORING",
        author_icon_url=thumbnail_url,
        thumbnail_url=thumbnail_url,
        footer=_brand_footer_text("NOTRUF HAMBURG · LIVE-ÜBERWACHUNG"),
        timestamp=_parse_iso(checked_at) or datetime.now(timezone.utc),
    )

class NotrufHamburgStats(commands.Cog):
    """Maintains one persistent Discord message for the configured private server."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.private_server_id = _env_text("PULSE_EMH_PRIVATE_SERVER_ID")
        self.join_url = _env_text("PULSE_EMH_JOIN_URL")
        try:
            self.channel_id = int(_env_text("PULSE_EMH_CHANNEL_ID", str(DEFAULT_CHANNEL_ID)))
        except ValueError:
            self.channel_id = 0
        self.server_name = _env_text("PULSE_EMH_SERVER_NAME", DEFAULT_SERVER_NAME)
        self.owner_name = _env_text("PULSE_EMH_OWNER_NAME", DEFAULT_OWNER_NAME)
        self.server_code = _env_text("PULSE_EMH_SERVER_CODE", DEFAULT_SERVER_CODE)
        self.radio_code = _env_text("PULSE_EMH_RADIO_CODE", DEFAULT_RADIO_CODE)
        self.http: httpx.AsyncClient | None = None

    def _configured(self) -> bool:
        valid_id = bool(re.fullmatch(r"[0-9a-fA-F-]{20,64}", self.private_server_id))
        return bool(self.channel_id > 0 and valid_id and _is_join_url(self.join_url))

    async def cog_load(self) -> None:
        if not self._configured():
            print(
                "ℹ️ Notruf-Hamburg-Dashboard deaktiviert: "
                "PULSE_EMH_PRIVATE_SERVER_ID und eine gültige PULSE_EMH_JOIN_URL fehlen."
            )
            return
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(10.0, connect=5.0),
            limits=httpx.Limits(max_connections=2, max_keepalive_connections=1),
            headers={"User-Agent": "Pulse-NotrufHamburgDashboard/1.0"},
        )
        self.refresh_dashboard.start()

    async def _get_channel(self):
        channel = self.bot.get_channel(self.channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(self.channel_id)
        if not hasattr(channel, "send") or not hasattr(channel, "fetch_message"):
            raise RuntimeError("Der konfigurierte Discord-Zielkanal kann keine Nachrichten verwalten.")
        return channel

    def _join_view(self) -> discord.ui.View:
        view = discord.ui.View(timeout=None)
        view.add_item(
            discord.ui.Button(
                label="Notruf Hamburg beitreten",
                emoji="🎮",
                style=discord.ButtonStyle.link,
                url=self.join_url,
            )
        )
        return view

    def _bot_avatar_url(self) -> str:
        avatar = getattr(self.bot.user, "display_avatar", None)
        return str(getattr(avatar, "url", "") or "")

    async def _get_or_create_message(self, channel):
        state = _load_state()
        raw_id = state.get("message_id")
        if str(raw_id or "").isdigit():
            try:
                return await channel.fetch_message(int(raw_id)), state
            except discord.NotFound:
                print("ℹ️ Notruf-Hamburg-Dashboard-Nachricht wurde gelöscht; Pulse erstellt sie neu.")

        initial = build_dashboard_embed(
            status="starting",
            checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            current=None,
            last_success=state.get("last_success") if isinstance(state.get("last_success"), dict) else None,
            server_name=self.server_name,
            owner_name=self.owner_name,
            server_code=self.server_code,
            radio_code=self.radio_code,
            thumbnail_url=self._bot_avatar_url(),
        )
        message = await send_styled(
            channel,
            embed=initial,
            view=self._join_view(),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        state["message_id"] = message.id
        _save_state(state)
        return message, state

    async def _fetch_server(self) -> dict | None:
        if self.http is None:
            raise RuntimeError("HTTP-Client des Notruf-Hamburg-Dashboards ist nicht gestartet.")
        response = await self.http.get(API_URL)
        response.raise_for_status()
        return parse_server_list(
            response.json(),
            self.private_server_id,
            fallback_server_name=self.server_name,
            fallback_owner_name=self.owner_name,
        )

    async def _refresh_once(self) -> None:
        channel = await self._get_channel()
        message, state = await self._get_or_create_message(channel)
        checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        last_success = state.get("last_success") if isinstance(state.get("last_success"), dict) else None
        current = None
        status = "error"
        error_hint = ""

        try:
            current = await self._fetch_server()
            if current is None:
                status = "not_listed"
                error_hint = (
                    "Der Server ist in der aktuellen öffentlichen Serverliste nicht enthalten. "
                    "Das bedeutet nicht automatisch, dass er offline ist."
                )
            else:
                status = "online"
                last_success = dict(current, fetched_at=checked_at)
                state["last_success"] = last_success
        except (httpx.HTTPError, ValueError, RuntimeError) as exc:
            pulse_jobs.record_error(JOB_NAME, exc)
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
                error_hint = "Die Datenquelle begrenzt Anfragen. Pulse versucht es im nächsten 10-Minuten-Zyklus erneut."
            else:
                error_hint = f"Abruf fehlgeschlagen ({type(exc).__name__}). Der letzte erfolgreiche Stand bleibt gekennzeichnet."
            print(f"⚠️ Notruf-Hamburg-Dashboard: {type(exc).__name__}.")

        state["last_checked_at"] = checked_at
        _save_state(state)
        embed = build_dashboard_embed(
            status=status,
            checked_at=checked_at,
            current=current,
            last_success=last_success,
            server_name=self.server_name,
            owner_name=self.owner_name,
            server_code=self.server_code,
            radio_code=self.radio_code,
            error_hint=error_hint,
            thumbnail_url=self._bot_avatar_url(),
        )
        updated_message = await upsert_styled(
            channel,
            message,
            embed=embed,
            view=self._join_view(),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        if updated_message.id != state.get("message_id"):
            state["message_id"] = updated_message.id
            _save_state(state)

    @tasks.loop(minutes=10)
    @pulse_jobs.tracked(JOB_NAME, POLL_INTERVAL_SECONDS, pausable=False)
    async def refresh_dashboard(self) -> None:
        await self._refresh_once()

    @refresh_dashboard.before_loop
    async def before_refresh_dashboard(self) -> None:
        await self.bot.wait_until_ready()

    async def cog_unload(self) -> None:
        if self.refresh_dashboard.is_running():
            self.refresh_dashboard.cancel()
        if self.http is not None and not self.http.is_closed:
            await self.http.aclose()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(NotrufHamburgStats(bot))

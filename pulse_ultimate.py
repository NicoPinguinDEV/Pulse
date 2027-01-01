"""Pulse Ultimate TeamOS layer.

This module adds the next-generation management features on top of the existing
Pulse stack while keeping legacy routes and data stores intact.

Implemented domains:
- personal/team records, departments and onboarding status
- cases + Roblox player records + evidence metadata
- handovers, feedback and polls
- calendar events, awards and certificates
- workflow/automation definitions and execution
- dashboards, analytics and JSON APIs
- system diagnostics, branding and feature flags
- attachment metadata with local storage
"""
from __future__ import annotations

import asyncio
import contextvars
import gc
import hashlib
import html
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from collections import OrderedDict, deque

import discord
from pulse_discord_icons import PulseEmbed
from pulse_embed_design import color as _pulse_color
from pulse_discord_style import send_styled
from fastapi import Cookie, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

import pulse_db as db
import pulse_paths
import pulse_sqlite
from pulse_schema.ultimate_schema import SCHEMA_SQL

from pulse_shared.services.ultimate_calendar import (
    RSVP_EVENT_KINDS,
    RSVP_RESPONSES,
    CalendarRsvpError,
    PollError,
    UltimateCalendarStore,
)
from pulse_tasks import spawn as spawn_task
from pulse_safe_path import contained_file
from pulse_safety import (
    RAM_CRITICAL_MB,
    RAM_CRITICAL_RECOVERY_MB,
    RAM_EMERGENCY_MB,
    RAM_EMERGENCY_RECOVERY_MB,
    RAM_LIMIT_MB,
    RAM_RECOVERY_MB,
    RAM_WARN_MB,
    memory_guard_level as _policy_memory_guard_level,
)
import pulse_ids as _pulse_ids  # A-09: fixed Discord IDs live in one place

BASE = pulse_paths.DATA_DIR  # Phase 13: runtime data (attachments, pulse.db) – not the code folder
ATTACHMENTS_DIR = BASE / "attachments"  # A-04: created where a file is stored (and in webserver.init_runtime), not on import
ULTIMATE_DB = BASE / "pulse.db"  # kept for compatibility; use ultimate_db() (D-05)


def ultimate_db() -> Path:
    """D-05: the same database file as pulse_db (honours PULSE_DB_PATH) – never a second pulse.db."""
    return Path(os.path.abspath(db.DB_PATH))


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
TEAM_UPDATE_CHANNEL_ID = _pulse_ids.TEAM_UPDATE_CHANNEL_ID

_PRIORITY = {"low": 0, "normal": 1, "high": 2, "urgent": 3}
_CASE_STATUSES = ("open", "investigating", "waiting", "resolved", "closed")
_FEEDBACK_STATUS = ("new", "reviewing", "voting", "planned", "done", "rejected")
_POLL_TYPES = ("single", "multiple")

_INIT = False
_AUTOMATION_TASK: Optional[asyncio.Task] = None
_RAM_GUARD_LEVEL = 0
_RAM_SAMPLES: deque[tuple[float, float]] = deque(maxlen=180)
_RAM_LAST_TREND_ALERT_AT = 0.0
RAM_TREND_WINDOW_SECONDS = 3600.0
RAM_TREND_MIN_AGE_SECONDS = 1800.0
RAM_TREND_GROWTH_MB_PER_HOUR = 20.0
RAM_TREND_ALERT_COOLDOWN_SECONDS = 3600.0


def memory_guard_level(rss_mb: Optional[float], current_level: Optional[int] = None) -> int:
    """Measure threshold state with hysteresis after a warning has occurred."""
    previous = _RAM_GUARD_LEVEL if current_level is None else current_level
    return _policy_memory_guard_level(
        rss_mb,
        previous,
        warn_mb=RAM_WARN_MB,
        critical_mb=RAM_CRITICAL_MB,
        emergency_mb=RAM_EMERGENCY_MB,
        recovery_mb=RAM_RECOVERY_MB,
        critical_recovery_mb=RAM_CRITICAL_RECOVERY_MB,
        emergency_recovery_mb=RAM_EMERGENCY_RECOVERY_MB,
    )


def ram_trend_snapshot() -> dict:
    """Return a bounded summary of recent RSS slope for the live system monitor."""
    now_mono = time.monotonic()
    latest = _RAM_SAMPLES[-1] if _RAM_SAMPLES else None
    baseline = next(
        (sample for sample in _RAM_SAMPLES if now_mono - sample[0] >= RAM_TREND_MIN_AGE_SECONDS),
        None,
    )
    if latest is None or baseline is None:
        return {
            "samples": len(_RAM_SAMPLES),
            "growth_mb": None,
            "growth_mb_per_hour": None,
            "window_minutes": None,
        }
    elapsed = max(1.0, latest[0] - baseline[0])
    growth = latest[1] - baseline[1]
    return {
        "samples": len(_RAM_SAMPLES),
        "growth_mb": round(growth, 1),
        "growth_mb_per_hour": round(growth * 3600.0 / elapsed, 1),
        "window_minutes": round(elapsed / 60.0, 1),
    }


async def runtime_memory_guard(bot) -> None:
    """Monitor RAM transitions and slow growth using a bounded, low-RAM sample ring.

    Piggybacks on the existing one-minute automation loop; creates no extra task.
    Discord notifications are sent only when a threshold changes or a long-term
    growth trend is detected, and are optional via PULSE_SYSTEM_ALERT_CHANNEL_ID.
    """
    global _RAM_GUARD_LEVEL, _RAM_LAST_TREND_ALERT_AT
    try:
        # Bot-Hosting limits the whole container, not only the Python process.
        # Include child processes such as ffmpeg when cgroup accounting is available.
        rss = container_memory_mb()
        if rss is None:
            return
        now_mono = time.monotonic()
        _RAM_SAMPLES.append((now_mono, rss))
        while _RAM_SAMPLES and now_mono - _RAM_SAMPLES[0][0] > RAM_TREND_WINDOW_SECONDS:
            _RAM_SAMPLES.popleft()

        previous = _RAM_GUARD_LEVEL
        level = memory_guard_level(rss, current_level=previous)
        messages: list[str] = []
        if level >= 1:
            # Freed heap pages (e.g. after image uploads) stay counted until glibc returns
            # them; trimming each guard cycle lets the hysteresis fall back to normal.
            try:
                from pulse_uploads import release_freed_memory
                release_freed_memory()
            except Exception:
                pass

        if level != previous:
            _RAM_GUARD_LEVEL = level
            if level == 0:
                messages.append(f"✅ Pulse RAM-Schutz: Verbrauch wieder im Normalbereich ({rss:.1f} MB).")
            else:
                labels = {1: "WARNUNG", 2: "KRITISCH", 3: "NOTFALLRESERVE"}
                message = (
                    f"⚠️ **Pulse RAM-Schutz – {labels[level]}**\n"
                    f"Gemessener Container-RAM: **{rss:.1f} MB / {RAM_LIMIT_MB:.0f} MB**. "
                    f"Schwellen: {RAM_WARN_MB:.0f} MB Warnung, {RAM_CRITICAL_MB:.0f} MB kritisch, "
                    f"{RAM_EMERGENCY_MB:.0f} MB Notfallreserve."
                )
                if level >= 2:
                    # Drop only expendable lookup cache entries, not team/session data.
                    try:
                        import webserver
                        lookup_cache = getattr(webserver, "_roblox_cache", None)
                        if lookup_cache is not None:
                            lookup_cache.clear()
                    except Exception:
                        pass
                    collected = gc.collect()
                    message += f"\nCache-Bereinigung und GC ausgeführt ({collected} Objekte gefunden)."
                    try:
                        from pulse_uploads import release_freed_memory
                        if release_freed_memory():
                            message += " Freigegebener Speicher wurde an das System zurückgegeben."
                    except Exception:
                        pass
                messages.append(message)

        # Growth alert: at least 30 minutes of samples, normalised to MB/hour.
        # The ring is capped at 180 points and only lives in this process.
        trend_sample = next(
            (
                sample for sample in _RAM_SAMPLES
                if now_mono - sample[0] >= RAM_TREND_MIN_AGE_SECONDS
            ),
            None,
        )
        if trend_sample is not None:
            elapsed = now_mono - trend_sample[0]
            growth = rss - trend_sample[1]
            growth_per_hour = growth * 3600.0 / max(1.0, elapsed)
            if (
                growth_per_hour >= RAM_TREND_GROWTH_MB_PER_HOUR
                and (
                    not _RAM_LAST_TREND_ALERT_AT
                    or now_mono - _RAM_LAST_TREND_ALERT_AT >= RAM_TREND_ALERT_COOLDOWN_SECONDS
                )
            ):
                _RAM_LAST_TREND_ALERT_AT = now_mono
                messages.append(
                    "📈 **Pulse RAM-Trend erkannt**\n"
                    f"Der Verbrauch stieg um {growth:.1f} MB in {elapsed / 60:.0f} Minuten "
                    f"(hochgerechnet {growth_per_hour:.1f} MB/Stunde; aktuell {rss:.1f} MB). "
                    "Bitte Logs und Cache-/Hintergrundaufgaben prüfen."
                )

        if not messages:
            return
        for message in messages:
            print(message.replace("**", ""))

        channel_id_raw = os.getenv("PULSE_SYSTEM_ALERT_CHANNEL_ID", "").strip()
        try:
            channel_id = int(channel_id_raw or "0")
        except (TypeError, ValueError):
            channel_id = 0
        if channel_id and bot:
            channel = bot.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await bot.fetch_channel(channel_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    channel = None
            if channel is not None and hasattr(channel, "send"):
                for message in messages:
                    try:
                        await channel.send(
                            message,
                            allowed_mentions=discord.AllowedMentions.none(),
                        )
                    except (discord.Forbidden, discord.HTTPException):
                        break
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f"⚠️ Pulse RAM-Schutz konnte nicht vollständig prüfen ({type(exc).__name__}).")

def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime] = None) -> str:
    return (dt or utcnow()).isoformat(timespec="seconds")


def process_rss_mb() -> Optional[float]:
    """Return the current process resident memory in MB when Linux exposes it."""
    try:
        statm = Path("/proc/self/statm").read_text(encoding="ascii").split()
        resident_pages = int(statm[1])
        page_size = int(os.sysconf("SC_PAGE_SIZE"))
        return round((resident_pages * page_size) / (1024 * 1024), 1)
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def container_memory_mb() -> Optional[float]:
    """Return container-wide memory in MiB when cgroup accounting is available.

    Bot-Hosting's limit applies to the container, which may include ffmpeg or
    other child processes that are not reflected in /proc/self/statm.
    Fall back to the Python process RSS on hosts without readable cgroup files.
    """
    for raw_path in (
        "/sys/fs/cgroup/memory.current",              # cgroup v2
        "/sys/fs/cgroup/memory/memory.usage_in_bytes", # cgroup v1
    ):
        try:
            value = int(Path(raw_path).read_text(encoding="ascii").strip())
            if value > 0:
                return round(value / (1024 * 1024), 1)
        except (OSError, ValueError):
            continue
    return process_rss_mb()


def process_peak_rss_mb() -> Optional[float]:
    """Return Linux VmHWM (peak resident memory) in MB, without extra packages."""
    try:
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith("VmHWM:"):
                return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    return None


def uid(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def cx():
    c = pulse_sqlite.connect(ultimate_db(), timeout=3)
    c.execute("PRAGMA busy_timeout=3000")
    return c


def _ultimate_calendar_store() -> UltimateCalendarStore:
    """Build the service with the current runtime DB and clock providers."""
    return UltimateCalendarStore(connect=cx, initialize=init_db, iso=iso, utcnow=utcnow)


def set_calendar_rsvp(event_id, user_id, display_name, response, *, require_upcoming=False):
    """Compatibility facade shared by the dashboard and Discord."""
    return _ultimate_calendar_store().set_calendar_rsvp(
        event_id, user_id, display_name, response, require_upcoming=require_upcoming
    )


def cast_poll_vote(poll_id, user_id, choices) -> list[int]:
    """Compatibility facade for the shared dashboard and Discord poll-vote rule."""
    return _ultimate_calendar_store().cast_poll_vote(poll_id, user_id, choices)


def list_upcoming_rsvp_events(query="", limit=25):
    """Compatibility facade for Discord autocomplete."""
    return _ultimate_calendar_store().list_upcoming_rsvp_events(query, limit)


def list_user_calendar_rsvps(user_id, limit=10):
    """Compatibility facade for private self-service views."""
    return _ultimate_calendar_store().list_user_calendar_rsvps(user_id, limit)


def init_db() -> None:
    global _INIT
    if _INIT:
        return
    with cx() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.executescript(
            SCHEMA_SQL
        )
        # U-14: scopes (NULL = all, like keys created before), expiry, last use – additive columns only.
        columns = {row[1] for row in c.execute("PRAGMA table_info(ultimate_api_keys)").fetchall()}
        for column in ("scopes", "expires_at", "last_used_at"):
            if column not in columns:
                c.execute(f"ALTER TABLE ultimate_api_keys ADD COLUMN {column} TEXT")
        # 7.18 automation editor: trigger options, step chain, test mode and per-step run results.
        # Additive columns only – automations and runs created before keep working unchanged.
        for table, additions in (
            ("ultimate_automations", (("trigger_config", "TEXT DEFAULT '{}'"), ("steps_json", "TEXT DEFAULT ''"),
                                      ("test_mode", "INTEGER DEFAULT 0"), ("updated_at", "TEXT"), ("updated_by_name", "TEXT"))),
            ("ultimate_automation_runs", (("trigger_info", "TEXT DEFAULT ''"), ("steps_json", "TEXT DEFAULT ''"),
                                          ("duration_ms", "INTEGER DEFAULT 0"), ("actor_name", "TEXT DEFAULT ''"))),
            ("ultimate_cases", (("realm", "TEXT NOT NULL DEFAULT ''"),)),  # #50: IC/OOC (additive)
        ):
            columns = {row[1] for row in c.execute(f"PRAGMA table_info({table})").fetchall()}
            for column, kind in additions:
                if column not in columns:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        # Workflow versions, retry queue and approval requests (additive, idempotent).
        import pulse_workflows
        pulse_workflows.ensure_schema(c)
    _INIT = True


def setting(key: str, default=None):
    init_db()
    with cx() as c:
        row = c.execute("SELECT value_json FROM ultimate_settings WHERE key=?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row[0])
    except Exception:
        return row[0]


def set_setting(key: str, value) -> None:
    init_db()
    with cx() as c:
        c.execute(
            "INSERT OR REPLACE INTO ultimate_settings(key,value_json) VALUES(?,?)",
            (key, json.dumps(value, ensure_ascii=False)),
        )


def seed_defaults() -> None:
    defaults = {
        "branding": {"name": "Pulse TeamOS", "accent": "#B94732", "logo_url": ""},
        "features": {
            "cases": True, "roblox_records": True, "departments": True,
            "feedback": True, "polls": True, "calendar": True,
            "automations": True, "awards": True, "certificates": True,
            "attachments": True, "api": True,
        },
        "organization_name": "Pulse TeamOS",
    }
    for key, value in defaults.items():
        if setting(key, None) is None:
            set_setting(key, value)


_SEEDED_DB = None


def setup() -> None:
    """Tables + default settings. M-C1: the defaults are seeded once per initialised database, not on every call
    (setup() runs for every profile read – before, 3 extra connections per team member on each page)."""
    global _SEEDED_DB
    first = not _INIT
    init_db()
    key = str(ultimate_db())
    if first or _SEEDED_DB != key:
        seed_defaults()
        _SEEDED_DB = key


def member_path_id(value) -> int:
    """A Discord user ID from the request as int, so links and redirects built from it contain only digits."""
    text = str(value or "").strip()
    if not text.isdigit() or len(text) > 20:
        raise HTTPException(400, "Ungültige Nutzer-ID.")
    return int(text)


SAFE_ATTACHMENT_TYPES = frozenset({
    "image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain",
    "video/mp4", "video/webm", "audio/mpeg", "audio/ogg", "audio/wav",
})


def ctx_auth(request: Request, user_session: str, manager: bool = False, perm: Optional[str] = "can_view_dashboard"):
    import webserver
    ctx = webserver.auth(request, user_session, perm=None if manager else perm)
    if manager and not (ctx.perms.get("can_promote") or ctx.perms.get("is_admin")):
        raise HTTPException(status_code=403, detail="Nur Führungskräfte.")
    return ctx


def team_members(guild):
    import webserver
    ids = {int(x) for x in webserver.load_config().get("team_role_ids", [])}
    return [m for m in guild.members if not m.bot and any(r.id in ids for r in m.roles)]


def audit(ctx, action: str, target_id: str = "", target_name: str = "", details: str = ""):
    import webserver
    webserver.log_audit(
        ctx.user.get("global_name") or ctx.user.get("username") or "Team",
        str(ctx.user["id"]),
        action,
        f"{target_name or target_id}: {details}"[:3000],
    )
    try:
        db.record_event(
            action,
            "ultimate",
            str(target_id),
            str(ctx.user["id"]),
            ctx.user.get("global_name") or ctx.user.get("username") or "Team",
            {"details": details},
        )
    except Exception:
        pass


def case_number() -> str:
    year = utcnow().year
    prefix = f"PX-{year}-%"
    with cx() as c:
        row = c.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(case_no, 9) AS INTEGER)), 0) FROM ultimate_cases WHERE case_no LIKE ?",
            (prefix,),
        ).fetchone()
        n = int(row[0] or 0) + 1
    return f"PX-{year}-{n:04d}"


def ensure_profile(member) -> None:
    setup()
    now_s = iso()
    with cx() as c:
        exists = c.execute("SELECT display_name, archived_at FROM ultimate_profiles WHERE user_id=?", (str(member.id),)).fetchone()
        if exists:
            if exists[0] == member.display_name and exists[1] is None:
                return  # M-C1: unchanged – no write transaction per member on every page view
            c.execute(
                "UPDATE ultimate_profiles SET display_name=?,archived_at=NULL WHERE user_id=?",
                (member.display_name, str(member.id)),
            )
        else:
            c.execute(  # OR IGNORE: two page views (worker threads) may create the same new profile at once
                """INSERT OR IGNORE INTO ultimate_profiles
                (user_id,display_name,joined_team_at,updated_at) VALUES(?,?,?,?)""",
                (str(member.id), member.display_name, now_s, now_s),
            )


def get_profile(user_id: str):
    setup()
    with cx() as c:
        row = c.execute("SELECT * FROM ultimate_profiles WHERE user_id=?", (str(user_id),)).fetchone()
    return dict(row) if row else None


def all_profiles() -> dict:
    """Phase 10: every profile row in one query (member_stats read them one connection per member)."""
    setup()
    with cx() as c:
        return {str(r["user_id"]): dict(r) for r in c.execute("SELECT * FROM ultimate_profiles").fetchall()}


def _history_by_member(history) -> dict | None:
    """Phase 10: shift history grouped once by mod_id (order kept). None for unexpected entries – member_stats then
    filters per member exactly as before, so a broken entry fails the same way it always did."""
    grouped: dict = {}
    try:
        for h in history:
            grouped.setdefault(str(h.get("mod_id")), []).append(h)
    except AttributeError:
        return None
    return grouped


def stats_context() -> dict:
    """M-C1: the member-independent inputs of member_stats, read once per page instead of once per member
    (before: 2 × 5000 tickets, shifts, team data and config for every single team member).
    Phase 10: also the per-member SQLite reads (tasks, training attempts, profiles) as one query each and the shift
    history grouped by member – a page with N members used ~4·N connections and N passes over the whole history."""
    import webserver
    claimed, closed = db.ticket_totals_by_assignee()
    shifts = webserver.load_shifts()
    return {"shifts": shifts, "claimed": claimed, "closed": closed,
            "team_data": webserver.load_json(webserver.DATA_FILE, {}), "config": webserver.load_config(),
            "history_by_member": _history_by_member(shifts.get("history", [])),
            "task_totals": db.task_totals_by_assignee(1000), "passed_attempts": db.passed_attempts_by_user(200),
            "profiles": all_profiles()}


def analytics_ticket_totals(context: dict) -> tuple[int, int]:
    """Reuse the ticket aggregates already loaded by stats_context for this analytics page."""
    claimed = context.get("claimed") if isinstance(context, dict) else {}
    closed = context.get("closed") if isinstance(context, dict) else {}
    return sum(claimed.values()), sum(closed.values())


def _context_profile(member, context: dict) -> dict:
    """The profile after ensure_profile – from the prefetched rows when they are current (same test as ensure_profile's
    no-write path), otherwise ensure_profile + a fresh read exactly as before."""
    uid_s = str(member.id)
    profiles = context.get("profiles")
    known = profiles.get(uid_s) if isinstance(profiles, dict) else None
    if known and known.get("display_name") == member.display_name and known.get("archived_at") is None:
        return dict(known)
    ensure_profile(member)
    profile = get_profile(uid_s) or {}
    if isinstance(profiles, dict) and profile:
        profiles[uid_s] = profile
    return dict(profile)


def member_stats(member, context: dict | None = None) -> dict:
    """Score and figures of one team member. Loops over many members pass one stats_context()."""
    import webserver
    context = context if context is not None else stats_context()
    uid_s = str(member.id)
    if isinstance(context.get("profiles"), dict):
        profile = _context_profile(member, context)
    else:  # a context without prefetched rows (older callers): unchanged path
        ensure_profile(member)
        profile = None
    shifts = context["shifts"]
    weekly = webserver.calculate_weekly_seconds(uid_s, shifts.get("history", []), shifts.get("active_shifts", {}))
    grouped = context.get("history_by_member")
    if isinstance(grouped, dict):
        history = grouped.get(uid_s, [])
    else:
        history = [h for h in shifts.get("history", []) if str(h.get("mod_id")) == uid_s]
    total_seconds = sum(webserver.credited_shift_seconds(h) for h in history)  # E-2
    active = shifts.get("active_shifts", {}).get(uid_s)
    if active:
        total_seconds += webserver.shift_elapsed(active)
    tickets = context["claimed"].get(uid_s, 0)
    closed_tickets = context["closed"].get(uid_s, 0)
    if isinstance(context.get("task_totals"), dict):
        task_count, tasks_done = context["task_totals"].get(uid_s, (0, 0))
    else:
        tasks = db.list_tasks(assignee_id=member.id, limit=1000, include_archived=True)
        task_count, tasks_done = len(tasks), sum(1 for t in tasks if t.get("status") in ("done", "archived"))
    if isinstance(context.get("passed_attempts"), dict):
        passed = context["passed_attempts"].get(uid_s, 0)
    else:
        passed = sum(1 for x in db.attempts(user_id=member.id, limit=200) if x.get("passed"))
    if profile is None:
        profile = get_profile(uid_s) or {}
    warnings = len(webserver.active_warns(webserver.user_entry(context["team_data"], uid_s)))
    weekly_goal = max(1.0, float(context["config"].get("weekly_goal_hours", 3.0)))
    activity_pct = min(100, round(weekly / 3600 / weekly_goal * 100))
    reliability_pct = 100 if not task_count else round(tasks_done / task_count * 100)
    support_pct = min(100, closed_tickets * 5)
    discipline_pct = max(0, 100 - warnings * 20)
    training_pct = min(100, passed * 25)
    score = round(
        activity_pct * 0.30
        + reliability_pct * 0.20
        + support_pct * 0.15
        + discipline_pct * 0.20
        + training_pct * 0.15
    )
    return {
        "weekly_seconds": weekly,
        "total_seconds": total_seconds,
        "shifts": len(history),
        "tickets": tickets,
        "closed_tickets": closed_tickets,
        "tasks": task_count,
        "tasks_done": tasks_done,
        "training_passed": passed,
        "warnings": warnings,
        "score": score,
        "activity_pct": activity_pct,
        "reliability_pct": reliability_pct,
        "support_pct": support_pct,
        "discipline_pct": discipline_pct,
        "training_pct": training_pct,
        "profile": profile,
    }


def case_rows(limit=100):
    setup()
    with cx() as c:
        return [dict(r) for r in c.execute(
            """SELECT * FROM ultimate_cases
               ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 ELSE 2 END,
               updated_at DESC LIMIT ?""",
            (max(1, min(int(limit), 500)),),
        ).fetchall()]


def poll_results(poll_id: str):
    setup()
    with cx() as c:
        rows = c.execute(
            "SELECT option_index,COUNT(*) AS votes FROM ultimate_poll_votes WHERE poll_id=? GROUP BY option_index",
            (poll_id,),
        ).fetchall()
    return {int(r["option_index"]): int(r["votes"]) for r in rows}


def add_case_event(case_id: str, ctx, event_type: str, details: str):
    with cx() as c:
        c.execute(
            "INSERT INTO ultimate_case_events VALUES(?,?,?,?,?,?,?)",
            (uid("ce"), case_id, str(ctx.user["id"]),
             ctx.user.get("global_name") or ctx.user.get("username") or "Team",
             event_type, details[:3000], iso()),
        )


def status_badge(status: str) -> str:
    # Theme-aware classes from the shared design system (readable in light and dark mode).
    classes = {"open": "blue", "investigating": "warn", "waiting": "blue", "resolved": "ok", "closed": ""}
    return f'<span class="badge {classes.get(status, "blue")}">{esc(status)}</span>'


def card(inner: str) -> str:
    return f'<div class="card">{inner}</div>'


def page(ctx, active: str, title: str, subtitle: str, body: str, extra_js: str = "") -> HTMLResponse:
    """Render an Ultimate/TeamOS page inside the shared Pulse shell (one navigation, light/dark)."""
    import webserver
    from pulse_design import legacy_page

    actions = '<a class="btn" href="/me">★ Mein Pulse</a><a class="btn primary" href="/ultimate">⚡ Command Center</a>'
    # legacy_page inserts `scripts` as raw HTML: bare JavaScript was shown as page text and never ran
    # (the live system monitor on /ultimate/system stayed at "wird geladen").
    if extra_js.strip() and not extra_js.lstrip().startswith("<"):
        extra_js = f"<script>{extra_js}</script>"
    return legacy_page(
        webserver, ctx, f"u:{active}", title, subtitle, body,
        actions=actions, scripts=extra_js, kicker="Pulse TeamOS · Command Center",
    )


# U-14: what a key may read. Keys from before U-14 have scopes NULL and keep access to everything.
API_SCOPES = {"overview": "Übersicht (/ultimate/api/v2/overview)", "team": "Teamliste (/ultimate/api/v2/team)"}
API_RATE_LIMIT = (120, 60)  # requests per key and window in seconds
API_EXPIRY_CHOICES = {"30": 30, "90": 90, "365": 365, "0": 0}  # 0 = unbefristet


def check_api_key(token: str, scope: Optional[str] = None) -> int:
    """HTTP status for this key: 200 ok, 401 unknown/revoked/expired, 403 scope missing, 429 too many requests."""
    setup()
    if not token or len(token) > 200:
        return 401
    digest = hashlib.sha256(token.encode()).hexdigest()
    with cx() as c:
        row = c.execute(
            "SELECT id,scopes,expires_at,last_used_at FROM ultimate_api_keys WHERE token_hash=? AND revoked_at IS NULL",
            (digest,),
        ).fetchone()
    if not row:
        return 401
    if row["expires_at"] and row["expires_at"] <= iso():
        return 401
    if scope and row["scopes"] is not None and scope not in row["scopes"].split(","):
        return 403
    import webserver
    if webserver.rate_limited(f"apikey:{row['id']}", *API_RATE_LIMIT):
        return 429
    now = iso()
    if (row["last_used_at"] or "")[:16] != now[:16]:  # written at most once a minute
        with cx() as c:
            c.execute("UPDATE ultimate_api_keys SET last_used_at=? WHERE id=?", (now, row["id"]))
    return 200


def require_api_key(request: Request, scope: str) -> None:
    status = check_api_key(request.headers.get("X-Pulse-API-Key", ""), scope)
    if status != 200:
        raise HTTPException(status, {401: "Ungültiger oder abgelaufener API-Key.", 403: "Dieser API-Key darf diesen Bereich nicht lesen.",
                                     429: "Zu viele Anfragen – bitte kurz warten."}[status])


def validate_api_key(token: str) -> bool:
    return check_api_key(token) == 200


def register(app) -> None:
    # Phase 9 (A-04): no setup() here – webserver.init_runtime and every data function call it before use.
    if getattr(app.state, "pulse_ultimate_registered", False):
        return

    from pulse_ultimate_routes.overview import register as _register_overview
    _register_overview(app)
    from pulse_ultimate_routes.cases import register as _register_cases
    _register_cases(app)
    from pulse_ultimate_routes.departments import register as _register_departments
    _register_departments(app)
    from pulse_ultimate_routes.calendar import register as _register_calendar
    _register_calendar(app)
    from pulse_ultimate_routes.polls import register as _register_polls
    _register_polls(app)
    from pulse_ultimate_routes.feedback import register as _register_feedback
    _register_feedback(app)
    from pulse_ultimate_routes.awards import register as _register_awards
    (LEGACY_ACTIONS,) = _register_awards(app)
    from pulse_ultimate_routes.automation_editor import register as _register_automation_editor
    (_workflows, antinuke_rule_labels, automation_view, dependency_check, editor, is_admin, load_automation, refresh_triggers,) = _register_automation_editor()
    from pulse_ultimate_routes.automations import register as _register_automations
    _register_automations(LEGACY_ACTIONS, _workflows, antinuke_rule_labels, app, automation_view, dependency_check, editor, is_admin, load_automation, refresh_triggers)
    from pulse_ultimate_routes.system import register as _register_system
    _register_system(app)
    from pulse_ultimate_routes.keys import register as _register_keys
    _register_keys(app)
    from pulse_ultimate_routes.api import register as _register_api
    _register_api(app)
    from pulse_ultimate_routes.analytics import register as _register_analytics
    _register_analytics(app)
    from pulse_ultimate_routes.api_v2 import register as _register_api_v2
    _register_api_v2(app)



async def _run_automation(bot, automation: dict):
    import webserver
    action = automation["action_type"]
    payload = json.loads(automation["action_payload"] or "{}")
    guild = bot.get_guild(webserver.GUILD_ID)
    condition = payload.get("condition") if isinstance(payload, dict) else None

    if condition:
        team = team_members(guild) if guild else []
        open_cases_count = sum(x["status"] not in ("closed","resolved") for x in case_rows(500))
        open_tickets_count = db.count_open_tickets()
        cond_type = str(condition.get("type","always"))
        threshold = float(condition.get("value",0) or 0)
        current = {
            "open_cases_gte": open_cases_count,
            "open_tickets_gte": open_tickets_count,
            "team_online_gte": sum(str(m.status) in {"online","idle","dnd"} for m in team),
            "team_size_gte": len(team),
        }.get(cond_type, 1)
        if cond_type != "always" and float(current) < threshold:
            return "condition_not_met"
    if not guild:
        return "guild unavailable"

    if action == "notify_user":
        target_id = str(payload.get("user_id") or "")
        target = guild.get_member(int(target_id)) if target_id.isdigit() else None
        if not target:
            return "target unavailable"
        title = str(payload.get("title") or automation["name"])[:160]
        body = str(payload.get("body") or "Automatische Pulse-Benachrichtigung.")[:1000]
        db.notify(target.id, title, body, "warning" if payload.get("urgent") else "info", payload.get("url") or "/ultimate")
        return f"notification {target.id}"

    if action in {"notify_managers", "notify_team"}:
        target_members = team_members(guild)
        if action == "notify_managers":
            filtered = []
            for m in target_members:
                perms, _ = webserver.compute_perms(guild, m.id, webserver.load_config())
                if perms.get("can_promote") or perms.get("is_admin"):
                    filtered.append(m)
            target_members = filtered
        title = str(payload.get("title") or automation["name"])[:160]
        body = str(payload.get("body") or "Automatische Pulse-Benachrichtigung.")[:1000]
        for m in target_members:
            db.notify(m.id, title, body, "warning" if payload.get("urgent") else "info", payload.get("url") or "/ultimate")
        return f"{len(target_members)} notifications"

    if action == "create_task":
        assignee_id = payload.get("assignee_id")
        title = str(payload.get("title") or automation["name"])[:160]
        target = guild.get_member(int(assignee_id)) if str(assignee_id).isdigit() else None
        if not target:
            return "assignee unavailable"
        tid = db.create_task(title, str(payload.get("description") or "")[:2500], target.id, target.display_name,
                             "0", "Pulse Automation", str(payload.get("priority") or "normal"))
        db.notify(target.id, "📋 Automatische Aufgabe", title, "info", "/tasks")
        return f"task {tid}"

    if action == "create_case":
        title = str(payload.get("title") or automation["name"])[:160]
        case_id = uid("case")
        with cx() as c:
            c.execute(
                """INSERT INTO ultimate_cases
                (id,case_no,title,category,priority,status,subject_type,subject_id,subject_name,description,
                 assignee_id,assignee_name,created_by_id,created_by_name,created_at,updated_at,closed_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (case_id, case_number(), title, str(payload.get("category") or "automation")[:40],
                 str(payload.get("priority") or "normal"), "open", "automation", str(payload.get("subject_id") or ""),
                 str(payload.get("subject_name") or ""), str(payload.get("description") or "")[:5000],
                 None, "", "0", "Pulse Automation", iso(), iso(), None),
            )
        return f"case {case_id}"

    if action == "team_report":
        import webserver
        members = team_members(guild)
        shared = stats_context()
        top = sorted(((member_stats(m, shared)["score"], m) for m in members), reverse=True, key=lambda x:x[0])[:10]
        desc = "\n".join(f"{i}. {m.display_name} · {score}/100" for i,(score,m) in enumerate(top,1)) or "Keine Teamdaten"
        channel = guild.get_channel(TEAM_UPDATE_CHANNEL_ID)
        if channel:
            embed = PulseEmbed(title="📊 Pulse Team-Report", description=desc, color=_pulse_color("info"))
            await send_styled(
                channel,
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        return f"report {len(top)}"

    if action == "ticket_sla_alert":
        import webserver
        minutes = max(5, min(1440, int(payload.get("minutes", 30))))
        overdue = []
        now_dt = utcnow()
        for ticket in db.list_tickets(limit=5000):
            if ticket.get("status") == "closed":
                continue
            try:
                opened = datetime.fromisoformat(str(ticket["opened_at"]).replace("Z","+00:00"))
                if (now_dt - opened).total_seconds() >= minutes * 60:
                    overdue.append(ticket)
            except Exception:
                continue
        managers = []
        for m in team_members(guild):
            perms, _ = webserver.compute_perms(guild, m.id, webserver.load_config())
            if perms.get("can_promote") or perms.get("is_admin"):
                managers.append(m)
        for m in managers:
            db.notify(m.id, "🚨 Ticket-SLA überschritten", f"{len(overdue)} Tickets warten länger als {minutes} Minuten.", "warning", "/tickets", f"sla:{minutes}:{len(overdue)}", 3600)
        return f"sla {len(overdue)}"

    if action == "inactivity_report":
        import webserver
        threshold_days = max(1, min(365, int(payload.get("days", 14))))
        warnings = []
        now_dt = utcnow()
        for m in team_members(guild):
            profile = get_profile(str(m.id)) or {}
            seen = profile.get("updated_at") or ""
            try:
                days = (now_dt - datetime.fromisoformat(seen.replace("Z","+00:00"))).days
            except Exception:
                continue
            if days >= threshold_days:
                warnings.append((m, days))
        for m in team_members(guild):
            perms, _ = webserver.compute_perms(guild, m.id, webserver.load_config())
            if perms.get("can_promote") or perms.get("is_admin"):
                for target, days in warnings:
                    db.notify(m.id, "⚠️ Inaktivität", f"{target.display_name} ist seit ca. {days} Tagen ohne Pulse-Aktivität.", "warning", f"/ultimate/team/{target.id}", f"inactive-report:{target.id}:{days}", 86400)
        return f"inactive {len(warnings)}"

    if action == "probation_report":
        due = []
        now_dt = utcnow()
        for m in team_members(guild):
            p = get_profile(str(m.id)) or {}
            try:
                end = datetime.fromisoformat(str(p.get("probation_end","")).replace("Z","+00:00"))
                if now_dt <= end <= now_dt + timedelta(days=int(payload.get("days",7) or 7)):
                    due.append((m,end))
            except Exception:
                continue
        for manager in team_members(guild):
            perms, _ = webserver.compute_perms(guild, manager.id, webserver.load_config())
            if perms.get("can_promote") or perms.get("is_admin"):
                for target,end in due:
                    db.notify(manager.id, "🎯 Probezeit endet bald", f"{target.display_name}: {end.strftime('%d.%m.%Y')}", "info", f"/ultimate/team/{target.id}", f"probation-report:{target.id}:{end.isoformat()}", 86400)
        return f"probation {len(due)}"

    return "unsupported action"


# --------------------------------------------------------------------------- automation engine (7.18)
# One engine for schedule and event automations: execute_automation() runs a step chain (or a legacy single
# action), stores one run row with per-step results and keeps at most MAX_RUNS_PER_AUTOMATION rows each.
MAX_RUNS_PER_AUTOMATION = 500
_LEGACY_FAILURES = ("guild unavailable", "target unavailable", "assignee unavailable", "unsupported action")
_EVENT_TRIGGER_CACHE: dict = {"db": None, "triggers": frozenset()}  # filled by refresh_event_triggers()
_EVENT_COUNTER = None  # pulse_automation_rules.EventCounter, created on first use
_EVENT_COOLDOWNS: OrderedDict[tuple, float] = OrderedDict()
_EVENT_SEEN: OrderedDict[tuple, bool] = OrderedDict()
_RUNNING: set = set()
_DISPATCH_DEPTH = contextvars.ContextVar("pulse_automation_dispatch_depth", default=0)


def automation_steps(automation: dict) -> list[dict]:
    try:
        steps = json.loads(automation.get("steps_json") or "[]")
    except (TypeError, ValueError):
        return []
    return [s for s in steps if isinstance(s, dict)] if isinstance(steps, list) else []


def automation_trigger_config(automation: dict) -> dict:
    try:
        data = json.loads(automation.get("trigger_config") or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def refresh_event_triggers() -> None:
    """Remember which event triggers have enabled automations (so Discord events skip the DB otherwise)."""
    init_db()
    with cx() as c:
        rows = c.execute("SELECT DISTINCT trigger_type FROM ultimate_automations WHERE enabled=1").fetchall()
    _EVENT_TRIGGER_CACHE.update(db=str(ultimate_db()), triggers=frozenset(r[0] for r in rows) & _rules().EVENT_TRIGGERS)


def _rules():
    import pulse_automation_rules
    return pulse_automation_rules


def save_automation_definition(value: dict, *, existing: dict | None, user_id: str, user_name: str, note: str = "",
                               force_disabled: bool = False) -> tuple[str, int, bool]:
    """Store a validated automation (editor save and version restore) and append its immutable version.

    Returns (automation_id, version, definition_changed). A changed definition ends open approvals and queued
    retries of the old one; an automation edited for the first time keeps its previous state as version 1.
    """
    import pulse_workflows
    rules = _rules()
    enabled = 0 if force_disabled else (1 if value["enabled"] else 0)
    payload = json.dumps({"condition": value["condition"]} if value["condition"]["type"] != "always" else {}, ensure_ascii=False)
    next_run = iso(utcnow() + timedelta(minutes=value["interval_minutes"]))
    fields = (value["name"], value["trigger_type"], value["interval_minutes"], value["steps"][0]["type"], payload, enabled,
              json.dumps(value["trigger_config"], ensure_ascii=False), json.dumps(value["steps"], ensure_ascii=False),
              1 if value["test_mode"] else 0, iso(), user_name,
              json.dumps(value.get("retry") or {}, ensure_ascii=False), json.dumps(value.get("approval") or {}, ensure_ascii=False))
    snapshot = rules.definition_snapshot(value)
    with cx() as c:
        if existing:
            automation_id = existing["id"]
            if not c.execute("SELECT 1 FROM ultimate_automation_versions WHERE automation_id=? LIMIT 1", (automation_id,)).fetchone():
                pulse_workflows.record_version(c, automation_id, pulse_workflows.row_definition(existing),
                                               author_id=str(existing.get("created_by_id") or "0"),
                                               author_name=str(existing.get("updated_by_name") or existing.get("created_by_name") or "Bestand"),
                                               note="Stand vor Einführung der Versionierung")
            c.execute("""UPDATE ultimate_automations SET name=?,trigger_type=?,interval_minutes=?,action_type=?,action_payload=?,
                         enabled=?,trigger_config=?,steps_json=?,test_mode=?,updated_at=?,updated_by_name=?,retry_json=?,approval_json=?,
                         next_run_at=? WHERE id=?""",
                      (*fields, next_run if existing["trigger_type"] != value["trigger_type"] or existing["interval_minutes"] != value["interval_minutes"]
                       else existing["next_run_at"], automation_id))
        else:
            automation_id = uid("auto")
            c.execute("""INSERT INTO ultimate_automations(name,trigger_type,interval_minutes,action_type,action_payload,enabled,
                         trigger_config,steps_json,test_mode,updated_at,updated_by_name,retry_json,approval_json,next_run_at,id,last_run_at,
                         created_by_id,created_by_name,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (*fields, next_run, automation_id, None, str(user_id), user_name, iso()))
        version, changed = pulse_workflows.record_version(c, automation_id, snapshot, author_id=str(user_id), author_name=user_name, note=note)
        if existing and changed:
            pulse_workflows.on_definition_changed(c, automation_id, f"Automation wurde geändert (Version {version}).")
    return automation_id, version, changed


async def _run_step(bot, guild, automation: dict, step: dict, context: dict) -> tuple[str, str]:
    """One step → (ok|failed|skipped, detail). Never raises for Discord errors."""
    rules = _rules()
    kind = step.get("type")
    text_ctx = {"name": automation.get("name", ""), "time": iso(), **{k: v for k, v in context.items() if isinstance(v, (str, int, float))},
                "events": ", ".join(context.get("events") or []) if isinstance(context.get("events"), list) else context.get("events", "")}
    if kind in rules.LEGACY_STEP_TYPES:
        payload = {k: (rules.render_text(v, text_ctx) if isinstance(v, str) and k in ("title", "body", "description") else v)
                   for k, v in step.items() if k != "type"}
        result = await _run_automation(bot, {**automation, "action_type": kind, "action_payload": json.dumps(payload)})
        return ("failed" if result in _LEGACY_FAILURES else "ok"), result
    if kind not in rules.STEP_TYPES:
        return "failed", "nicht unterstützte Aktion"
    import webserver
    import pulse_moderation as pm
    config = pm.normalize_antinuke(webserver.load_config().get("pulse_antinuke"))
    if kind == "activity_log":
        db.record_event("Automation: Protokoll", "automation", automation.get("id", ""), "0", "Pulse Automation",
                        {"automation": automation.get("name", ""), "text": rules.render_text(step.get("text"), text_ctx)[:1000],
                         "trigger": {k: v for k, v in context.items() if k in ("rule_id", "rule_label", "events", "actor_id", "result")}})
        return "ok", "Eintrag gespeichert"
    if guild is None:
        return "failed", "Server nicht verfügbar"
    if kind in ("security_alert", "notify_role"):
        channel = guild.get_channel(config["alert_channel_id"]) if config["alert_channel_id"] else None
        if channel is None:
            return "failed", "kein Anti-Nuke-Alarmkanal konfiguriert oder gefunden"
        text = rules.render_text(step.get("text") or "", text_ctx) or f"🤖 Automation „{automation.get('name', '')}“ ausgelöst."
        mentions = discord.AllowedMentions.none()
        if kind == "notify_role":
            if not config["manager_role_id"]:
                return "failed", "keine Verwaltungsrolle konfiguriert"
            text = f"<@&{config['manager_role_id']}> {text}"
            mentions = discord.AllowedMentions(everyone=False, users=False, roles=[discord.Object(id=config["manager_role_id"])])
        try:
            await channel.send(f"🤖 {text}"[:1900], allowed_mentions=mentions)
        except discord.Forbidden:
            return "failed", "Discord hat das Senden abgelehnt (Rechte im Alarmkanal)"
        except discord.HTTPException as exc:
            return "failed", f"Discord-Fehler HTTP {exc.status}"
        return "ok", f"gesendet in #{getattr(channel, 'name', channel.id)}"
    if kind == "antinuke_lockdown":
        if not config["enabled"] or config["mode"] != "protect":
            return "skipped", "Anti-Nuke ist nicht im aktiven Schutzmodus – kein Lockdown"
        from cogs.antinuke import start_lockdown
        result = await start_lockdown(guild, config["lockdown_channel_ids"], by=f"Automation {automation.get('name', '')}"[:80],
                                      reason=f"Pulse-Automation „{automation.get('name', '')}“")
        return ("ok" if result["status"] in ("ok", "partial") else result["status"]), result["detail"]
    return "failed", "nicht unterstützte Aktion"


def _store_run(automation: dict, status: str, summary: str, *, started: str, duration_ms: int,
               trigger_info: dict, steps: list, actor_name: str) -> str:
    run_id = uid("run")
    with cx() as c:
        c.execute(
            "INSERT INTO ultimate_automation_runs(id,automation_id,status,result,started_at,finished_at,trigger_info,steps_json,duration_ms,"
            "actor_name,automation_version) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, automation["id"], status, summary[:3000], started, iso(),
             json.dumps({**trigger_info, "automation_name": automation.get("name", "")}, ensure_ascii=False)[:3000],
             json.dumps(steps, ensure_ascii=False)[:6000], int(duration_ms), actor_name[:80], int(automation.get("current_version") or 0)),
        )
        c.execute(
            """DELETE FROM ultimate_automation_runs WHERE automation_id=? AND id NOT IN
               (SELECT id FROM ultimate_automation_runs WHERE automation_id=? ORDER BY started_at DESC LIMIT ?)""",
            (automation["id"], automation["id"], MAX_RUNS_PER_AUTOMATION),
        )
    return run_id


async def execute_automation(bot, automation: dict, *, trigger_info: dict, context: dict | None = None,
                             actor_name: str = "", dry_run: bool = False, approved: bool = False, actor_id: str = "") -> dict:
    """Run one automation once and store the result. dry_run (or test mode) only records what would run.

    An automation with approval stages does not run here: it creates one approval request and stores a run with the
    status "approval". Only pulse_workflows.execute_approved passes approved=True after every stage was decided.
    Failed steps of a real run are queued for the configured retries (only those steps, never the successful ones).
    """
    context = context or {}
    started, t0 = iso(), time.monotonic()
    key = automation["id"]
    depends = automation_trigger_config(automation).get("depends_on") or {}
    if depends.get("automation_id") and not dry_run and trigger_info.get("trigger") not in ("manual", "manual_test", "retry"):
        with cx() as c:  # newest real run of the other automation (tests and skips do not count)
            latest = c.execute("SELECT status,started_at,finished_at FROM ultimate_automation_runs WHERE automation_id=? "
                               "AND status IN ('success','error') ORDER BY started_at DESC LIMIT 1", (depends["automation_id"],)).fetchone()
        met, reason = _rules().dependency_met(dict(latest) if latest else None, int(depends.get("max_age_minutes") or 1440), utcnow())
        if not met:
            return {"status": "skipped", "summary": reason, "steps": []}
    if key in _RUNNING:
        return {"status": "skipped", "summary": "läuft bereits – doppelte Ausführung verhindert", "steps": []}
    _RUNNING.add(key)
    token = _DISPATCH_DEPTH.set(_DISPATCH_DEPTH.get() + 1)  # steps never re-trigger automations
    steps_done: list[dict] = []
    try:
        steps = automation_steps(automation)
        dry = dry_run or bool(automation.get("test_mode"))
        import webserver
        import pulse_workflows
        guild = bot.get_guild(webserver.GUILD_ID) if bot else None
        if not steps:  # automation from before 7.18: one action with a JSON payload
            if dry:
                status, summary = "test", f"Testlauf: würde „{automation.get('action_type')}“ ausführen"
            else:
                try:
                    result = await _run_automation(bot, automation)
                    status = "skipped" if result == "condition_not_met" else ("error" if result in _LEGACY_FAILURES else "success")
                    summary = result
                except Exception as exc:
                    status, summary = "error", str(exc)
            steps_done = [{"type": automation.get("action_type"), "status": status, "detail": summary[:300]}]
        else:
            condition = None
            try:
                condition = json.loads(automation.get("action_payload") or "{}").get("condition")
            except (TypeError, ValueError, AttributeError):
                condition = None
            if condition and condition.get("type", "always") != "always" and guild is not None:
                probe = await _run_automation(bot, {**automation, "action_type": "_condition_only",
                                                    "action_payload": json.dumps({"condition": condition})})
                if probe == "condition_not_met":
                    summary = "Bedingung nicht erfüllt – keine Aktion"
                    await asyncio.to_thread(_store_run, automation, "skipped", summary, started=started,
                                            duration_ms=int((time.monotonic() - t0) * 1000), trigger_info=trigger_info,
                                            steps=[], actor_name=actor_name)
                    return {"status": "skipped", "summary": summary, "steps": []}
            if not dry and not approved:
                gate = await asyncio.to_thread(pulse_workflows.request_approval, automation, trigger_info, context, actor_id, actor_name)
                if gate is not None:
                    status = "approval" if gate["created"] else "skipped"
                    run_id = await asyncio.to_thread(_store_run, automation, status, gate["summary"], started=started,
                                                     duration_ms=int((time.monotonic() - t0) * 1000), trigger_info=trigger_info,
                                                     steps=[], actor_name=actor_name)
                    if gate["created"]:
                        await pulse_workflows.notify_stage(bot, gate["request"])
                    return {"status": status, "summary": gate["summary"], "steps": [], "run_id": run_id,
                            "approval_id": (gate.get("request") or {}).get("id")}
            for step in steps[:_rules().MAX_STEPS]:
                if dry:
                    steps_done.append({"type": step.get("type"), "status": "test", "detail": "Testmodus – nicht ausgeführt"})
                    continue
                try:
                    state, detail = await _run_step(bot, guild, automation, step, context)
                except Exception as exc:  # a failing step never stops the remaining steps
                    state, detail = "failed", f"Fehler: {type(exc).__name__}"
                steps_done.append({"type": step.get("type"), "status": state, "detail": str(detail)[:300]})
            failed = [s for s in steps_done if s["status"] == "failed"]
            status = "test" if dry else ("error" if failed else "success")
            summary = " · ".join(f"{_rules().STEP_TYPES.get(s['type'], s['type'])}: {s['detail']}" for s in steps_done)
        duration = int((time.monotonic() - t0) * 1000)
        run_id = await asyncio.to_thread(_store_run, automation, status, summary, started=started, duration_ms=duration,
                                         trigger_info=trigger_info, steps=steps_done, actor_name=actor_name)
        retry_id = None
        if steps and status == "error":
            retry_id = await asyncio.to_thread(pulse_workflows.schedule_retry, automation, run_id, steps[:_rules().MAX_STEPS],
                                               steps_done, context, trigger_info)
        return {"status": status, "summary": summary, "steps": steps_done, "duration_ms": duration, "run_id": run_id,
                "retry_id": retry_id}
    finally:
        _DISPATCH_DEPTH.reset(token)
        _RUNNING.discard(key)


async def dispatch_event(bot, trigger: str, context: dict) -> int:
    """Run enabled automations whose event trigger matches. Bounded, deduplicated, no recursion."""
    global _EVENT_COUNTER
    if _DISPATCH_DEPTH.get() > 0:
        return 0  # an automation step caused this event – never start another chain from it
    if _EVENT_TRIGGER_CACHE["db"] != str(ultimate_db()) or trigger not in _EVENT_TRIGGER_CACHE["triggers"]:
        return 0
    rules = _rules()
    if _EVENT_COUNTER is None:
        _EVENT_COUNTER = rules.EventCounter()
    with cx() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM ultimate_automations WHERE enabled=1 AND trigger_type=? LIMIT 50", (trigger,)).fetchall()]
    ran, now = 0, time.monotonic()
    for automation in rows:
        cfg = automation_trigger_config(automation)
        if not rules.trigger_matches(trigger, cfg, trigger, context):
            continue
        dedupe = (automation["id"], context.get("audit_entry_id") or context.get("rule_id"), context.get("actor_id"), trigger)
        if dedupe in _EVENT_SEEN:
            continue
        _EVENT_SEEN[dedupe] = True
        while len(_EVENT_SEEN) > 2000:
            _EVENT_SEEN.popitem(last=False)
        group = (automation["id"], context.get("actor_id") if cfg.get("group", "actor") == "actor" else "*")
        if trigger == "antinuke_event" and int(cfg.get("min_count", 1)) > 1:
            count = _EVENT_COUNTER.hit(group, now, min_count=int(cfg["min_count"]), window_seconds=int(cfg.get("window_seconds", 10)))
            if count < int(cfg["min_count"]):
                continue
            _EVENT_COUNTER.reset(group)
        if _EVENT_COOLDOWNS.get(group, 0) > now:
            continue
        _EVENT_COOLDOWNS[group] = now + int(cfg.get("cooldown_seconds", 60))
        while len(_EVENT_COOLDOWNS) > 2000:
            _EVENT_COOLDOWNS.popitem(last=False)
        info = {"trigger": trigger, **{k: context.get(k) for k in ("rule_id", "rule_label", "events", "actor_id", "dry_run", "domain", "action") if k in context}}
        await execute_automation(bot, automation, trigger_info=info, context=context)
        ran += 1
    return ran


async def _automation_cycle(bot):
    """One run of the 60-second automation work (everything except the memory guard)."""
    # U-11: opt-in notification DMs, bounded batch per run on this existing loop.
    try:
        import pulse_notify_prefs
        if bot and pulse_notify_prefs.pending_dms():
            await pulse_notify_prefs.drain_dms(bot, os.getenv("PUBLIC_BASE_URL", ""))
    except Exception as exc:
        print(f"⚠️ Benachrichtigungs-DMs konnten nicht gesendet werden: {type(exc).__name__}")
    # F-10: monthly review DMs for people who opted in (first days of a month, once; same loop).
    try:
        import webserver
        import pulse_phase7
        pulse_phase7.queue_month_reviews(webserver)
    except Exception as exc:
        print(f"⚠️ Monatsrückblick konnte nicht vorbereitet werden: {type(exc).__name__}")
    # BOT-09: lift time-limited citizen bans whose expiry has passed (same loop, no new worker).
    try:
        from cogs.mod_cases import lift_expired_bans
        if bot:
            await lift_expired_bans(bot)
    except Exception as exc:
        print(f"⚠️ Befristete Bans konnten nicht geprüft werden: {type(exc).__name__}")
    # BOT-10: reminder DM about an hour before a scheduled application interview (same loop).
    try:
        import webserver
        if bot:
            await webserver.send_interview_reminders(bot)
    except Exception as exc:
        print(f"⚠️ Gesprächserinnerungen konnten nicht gesendet werden: {type(exc).__name__}")
    # #101: reviewers are reminded (dashboard notification, once a day) of applications that wait too long.
    try:
        import webserver
        webserver.send_stale_application_reminders()
    except Exception as exc:
        print(f"⚠️ Bewerbungs-Erinnerungen konnten nicht gesendet werden: {type(exc).__name__}")
    # Audit #158: resource history sample (at most every five minutes, bounded, same loop - no new worker).
    try:
        import pulse_ops
        import webserver
        pulse_ops.sample_resources(webserver.DATA_DIR)
        import pulse_server_control
        import pulse_version
        pulse_ops.record_release(pulse_version.PULSE_VERSION, (pulse_server_control.installed_commit(webserver.BASE_DIR) or {}).get("sha", ""))  # #169
        import pulse_report_schedule  # #88: weekly/monthly report into the leadership inbox (feature flag, off by default)
        pulse_report_schedule.run(webserver, bot.get_guild(webserver.GUILD_ID) if bot else None, webserver.load_config())
    except Exception as exc:
        print(f"⚠️ Ressourcenverlauf konnte nicht gespeichert werden: {type(exc).__name__}")
    # Warn-Folgerollen regelmäßig prüfen, damit 7-Tage-Sperren
    # auch nach einem Neustart zuverlässig automatisch enden.
    try:
        import webserver
        guild = bot.get_guild(webserver.GUILD_ID) if bot else None
        if guild:
            await webserver.cleanup_expired_warn_restrictions(guild, webserver.load_config())
    except Exception as exc:
        print(f"⚠️ Warn-Folgerollen konnten nicht bereinigt werden: {exc}")

    now = utcnow()
    with cx() as c:
        # Event automations (Anti-Nuke) run through dispatch_event, never on the schedule.
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM ultimate_automations WHERE enabled=1 AND next_run_at<=? "
            "AND trigger_type NOT IN ('antinuke_rule','antinuke_event','domain_event')",
            (iso(now),),
        ).fetchall()]
    for automation in rows:
        # The run is stored by execute_automation (status, result, per-step results, duration).
        try:
            await execute_automation(bot, automation, trigger_info={"trigger": "interval"})
        except Exception as exc:  # M-B1: one failing automation (e.g. locked DB) must not stop the others
            print(f"⚠️ Automation {automation.get('id')} fehlgeschlagen: {type(exc).__name__}")
        # Always move on to the next interval – no retry every 60 s after a failure.
        try:
            with cx() as c:
                next_run = now + timedelta(minutes=max(5, int(automation["interval_minutes"] or 0)))
                c.execute(
                    "UPDATE ultimate_automations SET last_run_at=?,next_run_at=? WHERE id=?",
                    (iso(), iso(next_run), automation["id"]),
                )
        except sqlite3.Error as exc:
            print(f"⚠️ Nächster Lauf für Automation {automation.get('id')} nicht gespeichert: {type(exc).__name__}")
    # Workflow approvals (deadlines, approved leftovers) and due retries – bounded per cycle, same loop, no new worker.
    try:
        import pulse_workflows
        await pulse_workflows.process_approvals(bot)
        await pulse_workflows.process_retries(bot)
    except Exception as exc:
        print(f"⚠️ Workflow-Freigaben/Wiederholungen konnten nicht verarbeitet werden: {type(exc).__name__}")


def calendar_reminder_candidates(
    now: datetime | None = None,
    lead_hours: int = 24,
    limit: int = 100,
) -> list[dict]:
    """Return only going RSVPs for eligible calendar events in the bounded reminder window."""
    current = now or utcnow()
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    try:
        hours = max(1, min(int(lead_hours), 168))
    except (TypeError, ValueError):
        hours = 24
    try:
        bounded = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        bounded = 100
    end = current + timedelta(hours=hours)
    with cx() as connection:
        rows = connection.execute(
            """
            SELECT event.id AS event_id, event.title, event.kind, event.start_at,
                   event.location, rsvp.user_id, rsvp.updated_at AS rsvp_updated_at
            FROM ultimate_calendar AS event
            INNER JOIN ultimate_calendar_rsvps AS rsvp ON rsvp.event_id=event.id
            WHERE rsvp.response='going'
              AND lower(trim(coalesce(event.kind, 'event'))) IN
                  ('event','meeting','training','besprechung','schulung')
              AND datetime(event.start_at) >= datetime(?)
              AND datetime(event.start_at) <= datetime(?)
            ORDER BY datetime(event.start_at) ASC, rsvp.user_id ASC
            LIMIT ?
            """,
            (current.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"), bounded),
        ).fetchall()
    return [dict(row) for row in rows]


def send_calendar_reminders(
    now: datetime | None = None,
    lead_hours: int = 24,
    limit: int = 100,
) -> int:
    """Queue one deduplicated inbox reminder per accepted RSVP; DMs follow existing preferences."""
    from zoneinfo import ZoneInfo

    try:
        local_zone = ZoneInfo("Europe/Berlin")
    except Exception:
        local_zone = timezone.utc
    rows = calendar_reminder_candidates(now=now, lead_hours=lead_hours, limit=limit)
    created = 0
    for row in rows:
        user_id = str(row.get("user_id") or "").strip()
        event_id = str(row.get("event_id") or "").strip()
        if not user_id.isdigit() or not event_id:
            continue
        try:
            start = datetime.fromisoformat(str(row.get("start_at") or "").replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            local_start = start.astimezone(local_zone)
            title = discord.utils.escape_mentions(str(row.get("title") or "Termin").strip())[:120]
            location = discord.utils.escape_mentions(str(row.get("location") or "").strip())[:180]
            body = (
                f"Du hast für **{title}** zugesagt. Der Termin beginnt am "
                f"**{local_start:%d.%m.%Y um %H:%M %Z}**."
            )
            if location:
                body += f" Ort: {location}."
            # A changed RSVP timestamp represents an explicit new confirmation.
            dedupe_key = f"ultimate-calendar-reminder:{event_id}:{row.get('rsvp_updated_at') or ''}"
            db.notify(
                user_id,
                f"📅 Erinnerung: {title}",
                body,
                kind="info",
                url="/ultimate/calendar",
                dedupe_key=dedupe_key,
                dedupe_window_seconds=365 * 24 * 60 * 60,
            )
            created += 1
        except Exception as exc:
            print(
                f"⚠️ Kalender-Erinnerung für Event {event_id} / Nutzer {user_id} "
                f"konnte nicht erstellt werden ({type(exc).__name__})."
            )
    return created


async def automation_loop(bot):
    import pulse_jobs  # P-06/P-01: registry and loop-lag measurement piggyback on this existing loop
    setup()
    pulse_jobs.start_stall_watchdog(asyncio.get_running_loop())  # names the code behind "Event-Loop verzögert"
    try:
        refresh_event_triggers()  # enables dispatch_event for Anti-Nuke automations
    except Exception as exc:
        print(f"⚠️ Ereignis-Automationen konnten nicht geladen werden: {type(exc).__name__}")
    while True:
        try:
          async with pulse_jobs.job("Automation (60 s)", 60):
            # Memory guard piggybacks on this existing loop; no extra worker is added.
            await runtime_memory_guard(bot)
            # O-07: queued system alerts (job/backup/database errors) – also during maintenance mode.
            try:
                import pulse_alerts
                await pulse_alerts.flush(bot)
            except Exception as exc:
                print(f"⚠️ Systemalarme konnten nicht gesendet werden: {type(exc).__name__}")
            # F-04: maintenance mode pauses the bot automations; the memory guard above keeps running.
            import pulse_flags
            if not pulse_flags.automations_paused():
                try:
                    await asyncio.to_thread(send_calendar_reminders)
                except Exception as exc:
                    pulse_jobs.record_error("Kalender-Erinnerungen", exc)
                await _automation_cycle(bot)
          started = asyncio.get_running_loop().time()
          await asyncio.sleep(60)
          pulse_jobs.record_loop_lag(60, asyncio.get_running_loop().time() - started)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            pulse_jobs.record_error("Automation (60 s)", exc, already_counted=getattr(exc, "_pulse_job_counted", False))  # was swallowed without any log before
            await asyncio.sleep(60)


async def start_automation(bot):
    global _AUTOMATION_TASK
    if _AUTOMATION_TASK and not _AUTOMATION_TASK.done():
        return _AUTOMATION_TASK
    _AUTOMATION_TASK = spawn_task(automation_loop(bot), name="pulse-automation", critical=True)
    return _AUTOMATION_TASK


async def stop_automation(timeout: float = 5.0) -> None:
    """Phase 9: stop the automation loop and the stall watchdog (bot shutdown). Idempotent; start_automation
    afterwards starts exactly one fresh loop."""
    global _AUTOMATION_TASK
    import pulse_jobs
    task, _AUTOMATION_TASK = _AUTOMATION_TASK, None
    pulse_jobs.stop_stall_watchdog()
    if task is None or task.done() or task is asyncio.current_task():
        return
    task.cancel()
    try:
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), timeout)
    except asyncio.TimeoutError:
        print("⚠️ Automation Engine hat sich nicht rechtzeitig beendet.")



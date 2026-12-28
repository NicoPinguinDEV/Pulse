"""P-06 / P-01: registry of background jobs and event-loop lag – no extra loop of its own.

Existing loops wrap their work in `async with job("name", interval_seconds):`. The registry keeps
name, interval, last start, duration, runs, failures and the last error (bounded: one record per
job). The automation loop reports how late its 60-second sleep woke up (`record_loop_lag`), which
shows when synchronous work blocks Discord and the dashboard.
"""
from __future__ import annotations

import contextlib
import functools
import random
import secrets
import sys
import threading
import time
import traceback
from datetime import datetime, timezone

LAG_WARN_SECONDS = 0.25
BACKOFF_MAX_SECONDS = 300.0  # Phase 14.6: a failing fast loop is retried at least every 5 minutes, never faster than its interval
TRACEBACK_REPEAT_SECONDS = 600.0  # the same error of one job prints its full traceback at most every 10 minutes
_JOBS: dict[str, dict] = {}
_LAG = {"last": 0.0, "max": 0.0, "max_at": "", "warnings": 0, "stalls": 0}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextlib.asynccontextmanager
async def job(name: str, interval_seconds: float | None = None):
    """Record one run of a background job. Errors are recorded and re-raised (the caller decides)."""
    entry = _entry(name, interval_seconds)
    entry["interval"] = interval_seconds
    entry["last_start"] = _now_iso()
    started = time.monotonic()
    failures_before = entry["failures"]
    try:
        yield entry
        # A loop that catches its own error and reports it with record_error() did not run OK – without this check
        # last_ok (same second) would hide the error from health_summary()/jobs_failing.
        if entry["failures"] == failures_before:
            entry["last_ok"] = _now_iso()
    except BaseException as exc:
        if not isinstance(exc, (GeneratorExit,)) and not exc.__class__.__name__ == "CancelledError":
            entry["failures"] += 1
            entry["last_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            entry["last_error_at"] = _now_iso()
            entry["last_error_id"] = secrets.token_hex(3).upper()
            try:
                exc._pulse_job_counted = True  # record_error must not count/log it twice
            except AttributeError:
                pass
            import pulse_logging
            pulse_logging.report_error(f"job.{name}", entry["last_error"], entry["last_error_id"])
            _alert(name, entry["last_error"])
        raise
    finally:
        entry["runs"] += 1
        entry["last_duration"] = round(time.monotonic() - started, 3)


def tracked(name: str, interval_seconds: float | None = None, pausable: bool = True):
    """Decorator for `@tasks.loop` bodies: every run is recorded in the registry.
    pausable=False: live support (voice queue, music) keeps running in maintenance mode (F-04).

    Phase 14.6: discord.ext.tasks only retries network errors; any other exception (sqlite3 "database is locked",
    discord.Forbidden, ...) ended the loop for the rest of the process. A failed run is recorded (error ID, alert,
    /healthz) and the loop keeps its schedule. Consecutive failures of a fast loop skip runs with exponential backoff
    (interval * 2^n, at most BACKOFF_MAX_SECONDS); loops with an interval of 5 minutes or more are never skipped.
    Cancellation (shutdown, cog_unload) still propagates."""
    def decorate(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            import pulse_flags
            if pausable and pulse_flags.automations_paused():  # F-04: maintenance mode skips the run (recorded, not an error)
                _entry(name, interval_seconds)["paused_at"] = _now_iso()
                return None
            entry = _entry(name, interval_seconds)
            now = time.monotonic()
            if now < entry.get("_retry_at", 0.0):
                return None  # backoff after repeated failures; the next run retries
            try:
                async with job(name, interval_seconds):
                    result = await fn(*args, **kwargs)
            except Exception as exc:
                failures = entry["consecutive_failures"] = entry.get("consecutive_failures", 0) + 1
                interval = interval_seconds or 0.0
                # Cap each doubling before storing it so repeated failures cannot overflow.
                delay = min(entry.get("_backoff_delay", interval / 2) * 2, BACKOFF_MAX_SECONDS)
                entry["_backoff_delay"] = delay
                # Measured from the start of this run: discord.ext.tasks schedules from the previous start, so a
                # 5-minute loop (delay capped at 300 s) is never skipped. 1 s tolerance for early wake-ups.
                entry["_retry_at"] = now + delay - 1.0 if delay > interval else 0.0
                print(f"⚠️ Hintergrundjob {name} fehlgeschlagen [Fehler-ID {entry.get('last_error_id', '?')}]: "
                      f"{entry['last_error']} – {failures}. Fehler in Folge, nächster Versuch planmäßig"
                      + (f" frühestens in {delay:.0f} s." if entry["_retry_at"] else "."))
                _print_traceback(entry, exc)
                return None
            entry["consecutive_failures"] = 0
            entry.pop("_backoff_delay", None)
            entry["_retry_at"] = 0.0
            return result
        return wrapper
    return decorate


def _entry(name: str, interval_seconds: float | None = None) -> dict:
    return _JOBS.setdefault(name, {"name": name, "interval": interval_seconds, "runs": 0, "failures": 0, "last_start": "",
                                   "last_duration": 0.0, "last_error": "", "last_error_at": ""})


def _print_traceback(entry: dict, exc: BaseException) -> None:
    """Full traceback for a new error; a repeating error (every 8 s in the music loop) only every 10 minutes."""
    now = time.monotonic()
    if entry.get("_tb_error") == entry["last_error"] and now - entry.get("_tb_at", -TRACEBACK_REPEAT_SECONDS) < TRACEBACK_REPEAT_SECONDS:
        return
    entry["_tb_error"], entry["_tb_at"] = entry["last_error"], now
    traceback.print_exception(type(exc), exc, exc.__traceback__)


def record_error(name: str, exc: BaseException, already_counted: bool = False) -> None:
    """For loops that catch errors themselves: log with traceback and keep the last error per job."""
    entry = _entry(name)
    if not already_counted:
        entry["failures"] += 1
        entry["last_error_id"] = secrets.token_hex(3).upper()
    entry["last_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    entry["last_error_at"] = _now_iso()
    print(f"⚠️ Hintergrundjob {name} fehlgeschlagen [Fehler-ID {entry.get('last_error_id', '?')}]: {entry['last_error']}")
    if not already_counted:  # job() has reported it already
        import pulse_logging
        pulse_logging.report_error(f"job.{name}", entry["last_error"], entry["last_error_id"])
        _alert(name, entry["last_error"])
    _print_traceback(entry, exc)


def _alert(name: str, error: str) -> None:
    """O-07: one throttled alert per job (30 min cooldown); posted by the automation loop."""
    try:
        import pulse_alerts
        pulse_alerts.raise_alert(f"job:{name}", f"⚠️ **Hintergrundjob fehlgeschlagen:** {name}\n`{error}`")
    except Exception:
        pass


def health_summary() -> dict:
    """O-07 for /healthz: newest successful run over all jobs and the jobs whose last run failed."""
    last_ok = max((j.get("last_ok", "") for j in _JOBS.values()), default="") or None
    failing = sorted(j["name"] for j in _JOBS.values() if j.get("last_error_at") and j["last_error_at"] > j.get("last_ok", ""))
    return {"last_job_ok": last_ok, "jobs_failing": failing}


def record_loop_lag(expected_seconds: float, actual_seconds: float) -> float:
    lag = max(0.0, actual_seconds - expected_seconds)
    _LAG["last"] = round(lag, 3)
    if lag > _LAG["max"]:
        _LAG["max"], _LAG["max_at"] = round(lag, 3), _now_iso()
    if lag >= LAG_WARN_SECONDS:
        _LAG["warnings"] += 1
        print(f"⚠️ Event-Loop verzögert: {lag * 1000:.0f} ms – synchrone Arbeit blockiert Discord und Dashboard.")
    return lag


STALL_WARN_SECONDS = 2.0
STALL_REPORT_COOLDOWN = 300.0
_WATCHDOG: dict = {"stop": None}


def _loop_stack(thread_id: int, limit: int = 12) -> str:
    frame = sys._current_frames().get(thread_id)
    if frame is None:
        return "(Stack nicht verfügbar)"
    lines = traceback.format_stack(frame)[-limit:]
    return "".join(lines).rstrip()


def start_stall_watchdog(loop, threshold: float = STALL_WARN_SECONDS, interval: float = 0.5,
                         report=print, cooldown: float = STALL_REPORT_COOLDOWN) -> threading.Event:
    """One daemon thread that names the code blocking the event loop.

    `record_loop_lag` only shows *that* the loop was blocked. This thread pings the loop and, when a
    ping stays unanswered for `threshold` seconds, prints the loop thread's current stack once per
    stall (at most every `cooldown` seconds). Started once per process; returns its stop event.
    """
    if _WATCHDOG["stop"] is not None and not _WATCHDOG["stop"].is_set():
        return _WATCHDOG["stop"]
    stop = threading.Event()
    _WATCHDOG["stop"] = stop
    loop_thread_id = threading.get_ident()
    state = {"last_seen": time.monotonic()}

    def _pong():
        state["last_seen"] = time.monotonic()

    def _watch():
        reported_for = None
        last_report = 0.0
        while not stop.wait(interval):
            try:
                loop.call_soon_threadsafe(_pong)
            except RuntimeError:  # loop closed
                return
            seen = state["last_seen"]
            blocked = time.monotonic() - seen
            if blocked < threshold or reported_for == seen:
                continue
            reported_for = seen
            _LAG["stalls"] = _LAG.get("stalls", 0) + 1
            if time.monotonic() - last_report < cooldown:
                continue
            last_report = time.monotonic()
            report(f"⚠️ Event-Loop blockiert seit {blocked:.1f} s – aktueller Stack:\n{_loop_stack(loop_thread_id)}")

    threading.Thread(target=_watch, name="pulse-loop-watchdog", daemon=True).start()
    return stop


def stop_stall_watchdog() -> None:
    """Phase 9: end the watchdog thread (shutdown); a later start_stall_watchdog starts a new one."""
    stop = _WATCHDOG["stop"]
    if stop is not None:
        stop.set()
    _WATCHDOG["stop"] = None


def jitter(seconds: float, spread: float = 0.1) -> float:
    """Spread periodic work a little so jobs do not all wake at the same second."""
    return max(0.0, seconds * (1 + random.uniform(-spread, spread)))


def snapshot() -> dict:
    jobs = ({k: v for k, v in j.items() if not k.startswith("_")} for j in _JOBS.values())  # _retry_at/_tb_*: internal
    return {"jobs": sorted(jobs, key=lambda j: j["name"]), "lag": dict(_LAG)}

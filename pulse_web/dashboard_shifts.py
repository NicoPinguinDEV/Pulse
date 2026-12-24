"""Dashboard shifts routes and helpers."""

import webserver as ws
from fastapi import APIRouter
from pulse_shift_utils import format_shift_duration

router = APIRouter()

def shift_status_text(mod_id) -> str:
    """One line for /dienst status and the panel answer."""
    shifts = ws.load_shifts()
    shift = shifts.get("active_shifts", {}).get(str(mod_id))
    week = ws.fmt_duration(ws.calculate_weekly_seconds(str(mod_id), shifts.get("history", []), shifts.get("active_shifts", {})))
    if not shift:
        return f"Du bist nicht im Dienst. Diese Woche: {week}."
    state = "im Dienst" if shift.get("status") == "online" else "in der Pause"
    return f"Du bist {state} seit {format_shift_duration(ws.shift_elapsed(shift))}. Diese Woche: {week}."


async def sync_duty_after_shift(bot, guild, mod_id) -> None:
    """Voice-Support-Bereitschaft is a view of this same shift state, not a second independent check-in.
    Keep its Discord role and status post in sync (dashboard and Discord use this)."""
    try:
        voice_support = bot.get_cog("VoiceSupport") if bot else None
        if voice_support and guild:
            await voice_support.sync_member_duty_role(guild, str(mod_id))
            await voice_support._refresh_duty_status(guild)
    except Exception as exc:
        print(f"⚠️ Voice-Support: Bereitschaft konnte nach Schichtaktion nicht aktualisiert werden: {exc}")


@router.post("/shift/action")
async def handle_shift_action(request: ws.Request, shift_action: str = ws.Form(...), return_to: str = ws.Form("/dashboard"),
                              user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    # Only known local pages; never redirect to user-supplied external URLs.
    target_page = return_to if return_to in {"/dashboard", "/me"} else "/dashboard"
    ok, msg = ws.apply_shift_action(ctx.user["id"], shift_action)  # BOT-03: same logic as the Discord panel
    if not ok:
        return ws.back(target_page, msg, False)
    await ws.sync_duty_after_shift(getattr(request.app.state, "bot", None), ctx.guild, ctx.user["id"])
    return ws.back(target_page, msg)


# =============================================================
# ACTION: LOGS ERSTELLEN & LÖSCHEN, CSV-EXPORT
# =============================================================
def safe_log_return_to(value: str) -> str:
    """Allow only local dashboard/Melonly return paths; reject external redirects."""
    value = str(value or "/dashboard").strip()
    if value in {"/dashboard", "/me", "/melonly"}:
        return value
    player_file = ws.re.fullmatch(r"/melonly\?player_file=(\d{1,15})", value)
    if player_file:  # personal Melonly player file of one Roblox player id
        return f"/melonly?player_file={player_file.group(1)}"
    for base in ("/dashboard", "/melonly"):
        prefix = base + "?player_history="
        if value.startswith(prefix):
            raw_query = value.split("player_history=", 1)[1].split("#", 1)[0].split("&", 1)[0]
            if ws.re.fullmatch(r"[A-Za-z0-9_%@._+-]{1,240}", raw_query):
                return f"{prefix}{raw_query}" + ("#playerlog" if base == "/dashboard" else "")
    return "/dashboard"


@router.post("/log/create")
async def create_log(request: ws.Request, target_user: str = ws.Form(...), roblox_id: str = ws.Form("N/A"),
                     log_type: str = ws.Form(...), reason: str = ws.Form(...),
                     return_to: str = ws.Form("/dashboard"), user_session: str = ws.Cookie(None)):
    return_to = ws.safe_log_return_to(return_to)
    ctx = ws.auth(request, user_session)
    target_user = target_user.strip()[:50]
    reason = reason.strip()[:1000]
    roblox_id = roblox_id.strip()
    if log_type not in ws.VALID_LOG_TYPES or not target_user or not reason:
        return ws.back(return_to, "Ungültige Eingabe.", False)
    if not ws.can_manage_melonly_type(
        log_type,
        can_warn=bool(ctx.perms.get("can_warn")),
        can_add_notes=bool(ctx.perms.get("can_add_notes")),
        can_moderate_kicks=bool(ctx.perms.get("can_moderate_kicks")),
        can_moderate_bans=bool(ctx.perms.get("can_moderate_bans")),
        can_moderate_bolo=bool(ctx.perms.get("can_moderate_bolo")),
        manager=bool(ctx.perms.get("is_admin")),
    ):
        raise ws.HTTPException(status_code=403, detail="Für diesen Melonly-Aktionstyp fehlt dir die gesonderte Berechtigung.")
    if not ws.re.fullmatch(r"\d{1,15}", roblox_id):
        roblox_id = "N/A"

    ws.get_melonly_repository().append({
        "id": f"log_{ws.uuid.uuid4().hex[:6]}",
        "target_user": target_user,
        "roblox_id": roblox_id,
        "type": log_type,
        "reason": reason,
        "moderator": ctx.user.get("global_name", "Dashboard Admin"),
        "moderator_id": ctx.user["id"],
        "created_at": ws.now_de().strftime("%d.%m.%Y %H:%M"),
    })
    # Melonly bleibt ausschließlich im Panel. Es gibt dafür bewusst kein Discord-Team-Update.
    ws.log_audit(
        ctx.user.get("global_name"),
        ctx.user["id"],
        "Melonly-Eintrag erstellt",
        f"Spieler: {target_user} ({log_type})",
    )
    return ws.back(return_to, f"{log_type}-Log für {target_user} gespeichert.")


@router.post("/log/edit")
async def edit_log(
    request: ws.Request,
    log_id: str = ws.Form(...),
    target_user: str = ws.Form(...),
    roblox_id: str = ws.Form("N/A"),
    log_type: str = ws.Form(...),
    reason: str = ws.Form(...),
    return_to: str = ws.Form("/dashboard"),
    user_session: str = ws.Cookie(None),
):
    return_to = ws.safe_log_return_to(return_to)
    ctx = ws.auth(request, user_session)
    repository = ws.get_melonly_repository()
    found = repository.find_first_by_id(log_id)
    if not found:
        return ws.back(return_to, "Log nicht gefunden.", False)
    log_seq, entry = found

    if not ws.can_manage_melonly_entry(ctx, entry, target_type=log_type):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung, diesen Melonly-Eintrag zu bearbeiten.")

    target_user = target_user.strip()[:50]
    reason = reason.strip()[:1000]
    roblox_id = roblox_id.strip()
    if log_type not in ws.VALID_LOG_TYPES or not target_user or not reason:
        return ws.back(return_to, "Ungültige Eingabe.", False)
    if not ws.re.fullmatch(r"\d{1,15}", roblox_id):
        roblox_id = "N/A"

    old_target = str(entry.get("target_user") or "")
    old_type = str(entry.get("type") or "Log")
    entry.update({
        "target_user": target_user,
        "roblox_id": roblox_id,
        "type": log_type,
        "reason": reason,
        "edited_at": ws.now_de().strftime("%d.%m.%Y %H:%M"),
        "edited_by": ctx.user.get("global_name") or ctx.user.get("username") or "Team",
    })
    if not repository.update_by_seq(log_seq, entry):
        return ws.back(return_to, "Log konnte nicht gespeichert werden. Bitte erneut laden.", False)
    ws.log_audit(
        ctx.user.get("global_name"),
        ctx.user["id"],
        "Melonly-Eintrag bearbeitet",
        f"{log_id}: {old_target} ({old_type}) -> {target_user} ({log_type})",
    )
    return ws.back(return_to, "Melonly-Eintrag wurde bearbeitet.")


@router.post("/log/delete")
async def delete_log(
    request: ws.Request,
    log_id: str = ws.Form(...),
    return_to: str = ws.Form("/dashboard"),
    user_session: str = ws.Cookie(None),
):
    return_to = ws.safe_log_return_to(return_to)
    ctx = ws.auth(request, user_session)
    repository = ws.get_melonly_repository()
    found = repository.find_first_by_id(log_id)
    if not found:
        return ws.back(return_to, "Log nicht gefunden.", False)
    _log_seq, entry = found
    if not ws.can_manage_melonly_entry(ctx, entry):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung, diesen Melonly-Eintrag zu löschen.")
    if not repository.delete_all_by_id(log_id):
        return ws.back(return_to, "Log konnte nicht gelöscht werden. Bitte erneut laden.", False)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Log Gelöscht",
              f"{entry.get('target_user')} ({entry.get('type')}) – ID {log_id}")
    return ws.back(return_to, "Melonly-Eintrag gelöscht.")



def get_setting_safe(key, default=None):
    """pulse_db settings read that never breaks a page (missing table, locked database)."""
    try:
        return ws.pulse_db.get_setting(key, default)
    except Exception:
        return default


def can_review_applications(ctx) -> bool:
    """Full applicant answers, evaluations and internal notes are restricted to recruiting staff."""
    import pulse_policy

    perms = getattr(ctx, "perms", {}) or {}
    return pulse_policy.can(perms, "application.manage")


def can_access_melonly(ctx) -> bool:
    """Return whether the member may read the Melonly player records.

    Keep this read gate aligned with the permission set used by the Melonly page.
    Per-action write permissions remain enforced separately by can_manage_melonly_entry.
    """
    perms = getattr(ctx, "perms", {}) or {}
    return bool(
        perms.get("is_admin")
        or any(perms.get(key) for key in (
            "can_warn", "can_moderate_kicks", "can_moderate_bans",
            "can_moderate_bolo", "can_add_notes",
        ))
    )



_MELONLY_REPOSITORY_CACHE = None
_MELONLY_REPOSITORY_CACHE_KEY = None


def get_melonly_repository():
    """Return the process-wide Melonly repository without changing or migrating data.

    Reusing one adapter lets the JSON backend keep its file-signature-validated
    snapshot and search indexes between dashboard requests. A changed data path,
    loader/saver, lock or backend setting creates a fresh adapter (important for
    test isolation and explicit backend selection).
    """
    global _MELONLY_REPOSITORY_CACHE, _MELONLY_REPOSITORY_CACHE_KEY
    key = (
        ws.os.path.abspath(ws.os.fspath(ws.LOGS_FILE)),
        ws.os.path.abspath(ws.os.fspath(ws.pulse_db.DB_PATH)),
        id(ws.load_json),
        id(ws.save_json),
        id(ws._io_lock),
        str(ws.os.environ.get("PULSE_LOGS_BACKEND", "") or "").strip().lower(),
    )
    with ws._io_lock:
        if _MELONLY_REPOSITORY_CACHE is None or key != _MELONLY_REPOSITORY_CACHE_KEY:
            from pulse_melonly_repository import MelonlyRepository
            _MELONLY_REPOSITORY_CACHE = MelonlyRepository(
                json_path=ws.LOGS_FILE,
                db_path=ws.pulse_db.DB_PATH,
                load_json=ws.load_json,
                save_json=ws.save_json,
                io_lock=ws._io_lock,
            )
            _MELONLY_REPOSITORY_CACHE_KEY = key
        return _MELONLY_REPOSITORY_CACHE


def can_manage_melonly_entry(ctx, entry: dict, target_type: str | None = None) -> bool:
    """Enforce per-action Melonly permissions in UI and every write endpoint."""
    perms = ctx.perms
    manager = bool(perms.get("is_admin"))
    options = {
        "can_warn": bool(perms.get("can_warn")),
        "can_add_notes": bool(perms.get("can_add_notes")),
        "can_moderate_kicks": bool(perms.get("can_moderate_kicks")),
        "can_moderate_bans": bool(perms.get("can_moderate_bans")),
        "can_moderate_bolo": bool(perms.get("can_moderate_bolo")),
        "manager": manager,
    }
    existing_type = str(entry.get("type") or "Log")
    if not ws.can_manage_melonly_type(existing_type, **options):
        return False
    if target_type is not None and not ws.can_manage_melonly_type(target_type, **options):
        return False
    return True


def csv_safe(value) -> str:
    """Schützt vor Excel-Formel-Injection (=, +, -, @)."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/export/logs")
async def export_logs(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm="can_view_analytics")
    # AUTHZ-8: the export contains every Melonly record (notes, bans, BOLOs) -> same read gate as the Melonly page.
    if not ws.can_access_melonly(ctx):
        raise ws.HTTPException(status_code=403, detail="Daf\u00fcr fehlt dir die Berechtigung.")
    output = ws.io.StringIO()
    output.write("\ufeff")  # BOM: Excel zeigt Umlaute korrekt an
    writer = ws.csv.writer(output, delimiter=';')
    writer.writerow(["ID", "Datum", "Typ", "Ziel-Nutzer", "Roblox ID", "Moderator", "Grund"])
    for log in ws.get_melonly_repository().iter_all():
        writer.writerow([ws.csv_safe(log.get(k)) for k in
                         ("id", "created_at", "type", "target_user", "roblox_id", "moderator", "reason")])
    filename = f"punishment_logs_{ws.now_de().strftime('%Y-%m-%d')}.csv"
    return ws.StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f"attachment; filename={filename}"})


# =============================================================
# ACTIVITY CHECK: STATUS DIREKT IN DER TEAMLISTE
# =============================================================
def get_activity_today(guild_id: int):
    """Lädt den heutigen Activity Check inklusive des eingefrorenen Teilnehmer-Snapshots."""
    today = ws.now_de().date().isoformat()
    empty = {"check_id": None, "check_date": today, "confirmed": set(), "eligible": None}
    if not ws.os.path.exists(ws.ACTIVITY_DB):
        return empty
    try:
        with ws.closing(ws.sqlite3.connect(ws.ACTIVITY_DB)) as conn, conn:
            row = conn.execute(
                "SELECT id FROM checks WHERE guild_id=? AND check_date=?",
                (guild_id, today),
            ).fetchone()
            if not row:
                return empty

            check_id = int(row[0])
            confirmed = {
                int(x[0])
                for x in conn.execute(
                    "SELECT user_id FROM responses WHERE check_id=?",
                    (check_id,),
                ).fetchall()
            }
            snapshot_rows = conn.execute(
                "SELECT user_id FROM check_members WHERE check_id=?",
                (check_id,),
            ).fetchall()
            columns = {str(x[1]) for x in conn.execute("PRAGMA table_info(checks)").fetchall()}
            snapshot_version = 0
            if "snapshot_version" in columns:
                version_row = conn.execute(
                    "SELECT snapshot_version FROM checks WHERE id=?", (check_id,)
                ).fetchone()
                snapshot_version = int(version_row[0] or 0) if version_row else 0
            # Empty set means a new check intentionally recorded an empty snapshot;
            # None is reserved for legacy checks that predate immutable snapshots.
            eligible = (
                {int(x[0]) for x in snapshot_rows}
                if snapshot_rows
                else (set() if snapshot_version >= 1 else None)
            )
            return {
                "check_id": check_id,
                "check_date": today,
                "confirmed": confirmed,
                "eligible": eligible,
                "snapshot_version": snapshot_version,
            }
    except ws.sqlite3.Error as exc:
        print(f"Activity-Check-Status konnte Datenbank nicht lesen: {type(exc).__name__}: {exc}")
        return empty

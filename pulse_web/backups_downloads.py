"""Backups downloads routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.get("/backup/download/{filename}")
async def download_backup(request: ws.Request, filename: str, user_session: str = ws.Cookie(None)):
    ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_backup_path(filename)
    if not path:
        raise ws.HTTPException(status_code=404, detail="Backup nicht gefunden.")
    return ws.FileResponse(path, media_type="application/json", filename=ws.os.path.basename(path))


def _remap_backup_ids(value, id_map: dict[str, int]):
    """Replace only exact Discord snowflake references, preserving all other values."""
    if isinstance(value, dict):
        return {key: ws._remap_backup_ids(item, id_map) for key, item in value.items()}
    if isinstance(value, list):
        return [ws._remap_backup_ids(item, id_map) for item in value]
    if isinstance(value, int) and not isinstance(value, bool):
        return id_map.get(str(value), value)
    if isinstance(value, str) and value.isdigit():
        return str(id_map.get(value, int(value)))
    return value


@router.post("/backup/restore")
async def restore_backup(
    request: ws.Request,
    filename: str = ws.Form(...),
    exact_restore: bool = ws.Form(False),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_backup_path(filename)
    if not path:
        return ws.back("/backups", "Backup nicht gefunden.", False)
    try:
        if ws.os.path.getsize(path) > ws.MAX_BACKUP_UPLOAD_BYTES:
            raise ValueError("Backup überschreitet das zulässige Dateigrößenlimit.")
        backup = await ws.asyncio.to_thread(ws.read_json_file, path)
        ws.validate_backup_document(backup, ctx.guild.id)
        panel = backup["panel_data"]

        # The legacy server-structure archive contains exported JSON only. It
        # cannot restore melonly_logs/melonly_logs_meta. Refuse before any
        # Discord or application state is modified; use the verified Full ZIP.
        ws.ensure_panel_backup_restore_backend_compatible(ws.get_melonly_repository())

        # Current state is snapshotted before touching Discord or Pulse runtime data.
        safety_snapshot = await ws.create_backup_file_async(ctx.guild, "pre_restore_")
        structure_report = await ws.restore_guild_structure(ctx.guild, backup, exact_restore=exact_restore)

        # Re-map IDs if deleted roles/channels had to be recreated with new Discord IDs.
        id_remap = structure_report.pop("id_remap", {})
        if id_remap:
            panel = ws._remap_backup_ids(panel, id_remap)

        restored_config = panel.get("config")
        if isinstance(restored_config, dict):
            aliases = restored_config.get("backup_role_id_aliases", {})
            if not isinstance(aliases, dict):
                aliases = {}
            built_in_role_ids = (
                list(ws.WARN_ROLE_IDS.values())
                + [ws.WARN_UPRANK_LOCK_ROLE_ID, ws.WARN_IC_LOCK_ROLE_ID, ws.TEST_SUPPORTER_ROLE_ID]
                + list(ws.TEAM_KICK_KEEP_ROLE_IDS)
            )
            for original_id in built_in_role_ids:
                replacement = id_remap.get(str(original_id))
                if replacement is not None and int(replacement) != int(original_id):
                    aliases[str(int(original_id))] = int(replacement)
            restored_config["backup_role_id_aliases"] = aliases

        mapping = {
            "team_data": ws.DATA_FILE, "config": ws.CONFIG_FILE, "logs": ws.LOGS_FILE,
            "shifts": ws.SHIFTS_FILE, "meetings": ws.MEETINGS_FILE, "applications": ws.APPS_FILE,
        }
        for key, target in mapping.items():
            if key in panel:
                ws.save_json(target, panel[key])
        if isinstance(panel.get("pulse_db"), dict):
            ws.pulse_db.import_state(ws._remap_backup_ids(panel["pulse_db"], id_remap))

        if isinstance(panel.get("loas"), list):
            with ws.closing(ws.sqlite3.connect(ws.DB_ABMELDUNGEN, timeout=5.0)) as conn, conn:
                conn.execute("DELETE FROM abmeldungen")
                conn.executemany(
                    "INSERT OR REPLACE INTO abmeldungen(user_id,user_name,grund,von,bis,original_nick,guild_id) VALUES (?,?,?,?,?,?,?)",
                    [
                        (item.get("user_id"), item.get("user_name", ""), item.get("grund", ""),
                         item.get("von", ""), item.get("bis", ""), item.get("original_nick", ""),
                         item.get("guild_id", ws.GUILD_ID))
                        for item in panel["loas"] if isinstance(item, dict) and item.get("user_id") is not None
                    ],
                )

        sqlite_files = panel.get("sqlite_files_base64", {})
        if isinstance(sqlite_files, dict) and "activity_check.db" in sqlite_files:
            decoded = ws.base64.b64decode(sqlite_files["activity_check.db"], validate=True)
            if not decoded.startswith(b"SQLite format 3\x00") or len(decoded) > 20 * 1024 * 1024:
                raise ValueError("Activity-Check-Datenbank im Backup ist beschädigt.")
            db_path = str(ws.DATA_DIR / "activity_check.db")
            temp_db = db_path + ".restore.tmp"
            with open(temp_db, "wb") as fh:
                fh.write(decoded)
            ws.os.replace(temp_db, db_path)

        ws.os.makedirs(ws.os.path.join(ws.DATA_DIR, "transcripts"), exist_ok=True)
        for name, transcript in (panel.get("transcripts") or {}).items():
            safe = ws.os.path.basename(str(name))
            if safe.endswith(".txt") and isinstance(transcript, str) and len(transcript) <= 2 * 1024 * 1024:
                with open(ws.os.path.join(ws.DATA_DIR, "transcripts", safe), "w", encoding="utf-8") as fh:
                    fh.write(transcript)

        warning_text = ""
        if structure_report["warnings"]:
            warning_text = (
                f" Hinweis: {structure_report['warning_count']} Strukturwarnung(en); "
                "Details stehen im Hosting-Log/Audit."
            )
            print("⚠️ Server-Backup mit Strukturwarnungen: " + " | ".join(structure_report["warnings"][:12]))

        details = (
            f"Datei: {ws.os.path.basename(path)} · Sicherheitskopie: {safety_snapshot} · "
            f"Rollenänderungen: {structure_report['roles_changed']} · "
            f"Kanaländerungen: {structure_report['channels_changed']} · "
            f"Mitglieder aktualisiert: {structure_report['members_changed']} · "
            f"Exakte Struktur: {structure_report['exact_restore']} · "
            f"Strukturwarnungen: {structure_report['warning_count']}"
        )
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Server + Pulse wiederhergestellt", details)
        return ws.back(
            "/backups",
            "Wiederherstellung abgeschlossen. "
            f"Rollen: {structure_report['roles_changed']}, Kanäle/Kategorien: {structure_report['channels_changed']}, "
            f"Mitglieder: {structure_report['members_changed']}. Sicherheitskopie: {safety_snapshot}.{warning_text}",
        )
    except Exception as exc:
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Backup Wiederherstellung Fehlgeschlagen", f"{ws.os.path.basename(path)} · {type(exc).__name__}: {str(exc)[:180]}")
        print(f"❌ Backup-Wiederherstellung fehlgeschlagen: {type(exc).__name__}: {exc}")
        return ws.back("/backups", f"Wiederherstellung fehlgeschlagen ({type(exc).__name__}). Sicherheitskopie vor Restore wurde, falls begonnen, behalten.", False)


@router.post("/backup/delete")
async def delete_backup(request: ws.Request, filename: str = ws.Form(...), user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_backup_path(filename)
    if not path:
        return ws.back("/backups", "Backup nicht gefunden.", False)
    ws.os.remove(path)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Backup Gelöscht", f"Filename: {ws.os.path.basename(path)}")
    return ws.back("/backups", "Backup gelöscht.")


# =============================================================
# D-01..D-04: Komplett-Backup (ZIP mit Manifest) – alle Datenbanken, JSON-Dateien und Uploads
# =============================================================
FULL_BACKUP_RESTORE_TEST_KEY = "backup_restore_test"
FULL_BACKUP_RESTORE_TEST_DAYS = 7
FULL_BACKUP_MIN_FREE_BYTES = 200 * 1024 * 1024


def full_backup_dir() -> str:
    return ws.os.path.abspath(ws.BACKUP_DIR)


def safe_full_backup_path(filename: str):
    """The existing backup file with exactly this name, or None. The path comes from the directory
    listing, never from the request (no path built from user input – CodeQL py/path-injection)."""
    import pulse_backup
    name = ws.os.path.basename(filename or "")
    if not pulse_backup.NAME_RE.fullmatch(name):
        return None
    for path in pulse_backup.list_backups(ws.full_backup_dir()):
        if path.name == name:
            return str(path)
    return None


async def create_full_backup_async(guild, prefix: str = ""):
    """D-03: Discord structure is copied in the event loop, all file/ZIP work runs in a thread."""
    import pulse_backup
    structure = ws.build_discord_structure(guild) if guild is not None else None
    return await ws.asyncio.to_thread(pulse_backup.create_full_backup, ws.DATA_DIR, ws.full_backup_dir(),
                                   discord_structure=structure, prefix=prefix)


def full_backup_status() -> dict:
    """Latest complete backup and the last automatic restore test (for system status)."""
    import pulse_backup
    backups = pulse_backup.list_backups(ws.full_backup_dir())
    test = ws.pulse_db.get_setting(FULL_BACKUP_RESTORE_TEST_KEY, {}) or {}
    total = sum(p.stat().st_size for p in backups)
    return {"latest": backups[0].name if backups else "", "count": len(backups), "restore_test": test,
            "total_mb": round(total / (1024 * 1024), 1), "total_ok": total <= pulse_backup.TOTAL_MAX_BYTES}


async def run_auto_full_backup(guild) -> None:
    """Called from the existing auto-backup loop (no extra loop): backup, retention, weekly restore test."""
    import pulse_backup
    try:
        ws.os.makedirs(ws.full_backup_dir(), exist_ok=True)
        free = ws.shutil.disk_usage(ws.full_backup_dir()).free
        latest = pulse_backup.list_backups(ws.full_backup_dir())
        needed = FULL_BACKUP_MIN_FREE_BYTES + (2 * latest[0].stat().st_size if latest else 0)
        if free < needed:
            ws.log_audit("System", "0", "Komplett-Backup übersprungen", f"Zu wenig Speicher frei ({free // (1024 * 1024)} MB)")
            print("⚠️ Komplett-Backup übersprungen: zu wenig freier Speicherplatz.")
            return
        await ws.asyncio.to_thread(pulse_backup.prune_auto_backups, ws.full_backup_dir())
        if pulse_backup.total_size(ws.full_backup_dir()) > pulse_backup.TOTAL_MAX_BYTES:
            ws.log_audit("System", "0", "Komplett-Backup übersprungen",
                      f"Gesamtgröße der Sicherungen über {pulse_backup.TOTAL_MAX_BYTES // (1024 * 1024)} MB (PULSE_BACKUP_TOTAL_MAX_MB) – "
                      "bitte alte manuelle Sicherungen löschen")
            print("⚠️ Komplett-Backup übersprungen: Gesamtgrenze der Sicherungen erreicht.")
            return
        path, manifest = await ws.create_full_backup_async(guild, "auto_")
        removed = await ws.asyncio.to_thread(pulse_backup.prune_auto_backups, ws.full_backup_dir())
        details = f"{path.name} · {len(manifest['files'])} Dateien · {len(removed)} alte entfernt"
        if manifest["warnings"]:
            details += " · Hinweise: " + "; ".join(manifest["warnings"])[:300]
            print("⚠️ Komplett-Backup: " + "; ".join(manifest["warnings"]))
        ws.log_audit("System", "0", "Komplett-Backup", details)
        last = ws.parse_timestamp((ws.pulse_db.get_setting(FULL_BACKUP_RESTORE_TEST_KEY, {}) or {}).get("at"))
        if last is None or (ws.datetime.now(last.tzinfo) - last).days >= FULL_BACKUP_RESTORE_TEST_DAYS:
            result = await ws.asyncio.to_thread(pulse_backup.restore_test, path)
            ws.pulse_db.set_setting(FULL_BACKUP_RESTORE_TEST_KEY, result)
            ws.log_audit("System", "0", "Restore-Test " + ("bestanden" if result["ok"] else "FEHLGESCHLAGEN"),
                      f"{result['backup']} · " + ("; ".join(result["problems"])[:300] or "alle Datenbanken intakt"))
            if not result["ok"]:
                print("🔴 Restore-Test fehlgeschlagen: " + "; ".join(result["problems"])[:300])
                ws._system_alert("backup:restore-test", "🔴 **Restore-Test fehlgeschlagen:** " + "; ".join(result["problems"])[:300])
    except Exception as exc:
        print(f"⚠️ Komplett-Backup fehlgeschlagen: {type(exc).__name__}: {exc}")
        ws._system_alert("backup:full", f"🔴 **Komplett-Backup fehlgeschlagen:** `{type(exc).__name__}` – vorhandene Sicherungen bleiben unverändert.")


def full_backup_section() -> str:
    import pulse_backup
    rows = ""
    for path in pulse_backup.list_backups(ws.full_backup_dir())[:40]:
        created = ws.datetime.fromtimestamp(path.stat().st_mtime).strftime("%d.%m.%Y %H:%M")
        tag = (" · AUTO" if "_auto_" in path.name else " · SICHERHEITSKOPIE" if "_pre_restore_" in path.name
               else " · VOR DEPLOY" if "_predeploy_" in path.name else " · VOR ROLLBACK" if "_prerollback_" in path.name else "")
        rows += f"""
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-t border-slate-200 dark:border-slate-800 pt-3">
            <div><div class="font-mono text-xs break-all">{ws.esc(path.name)}{tag}</div>
                 <div class="text-[11px] text-slate-400">{created} · {round(path.stat().st_size / (1024 * 1024), 2)} MB</div></div>
            <div class="flex flex-wrap gap-2">
                <a href="/backup/full/download/{ws.esc(path.name)}" class="bg-slate-100 dark:bg-slate-800 text-xs px-3 py-2 rounded-xl">📥 ZIP</a>
                <a href="/backup/full/preview/{ws.esc(path.name)}" class="bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/30 text-xs px-3 py-2 rounded-xl">🔍 Probelauf / Wiederherstellen</a>
                <form action="/backup/full/delete" method="post" onsubmit="return confirm('Komplett-Backup endgültig löschen?');">
                    <input type="hidden" name="filename" value="{ws.esc(path.name)}">
                    <button class="bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/30 text-xs px-3 py-2 rounded-xl">🗑️</button></form>
            </div>
        </div>"""
    status = ws.full_backup_status()
    test = status["restore_test"]
    test_line = ("Noch kein automatischer Restore-Test." if not test else
                 f"Letzter Restore-Test: {ws.esc(ws.display(test.get('at')))} · {'✅ bestanden' if test.get('ok') else '❌ fehlgeschlagen: ' + ws.esc('; '.join(test.get('problems', []))[:200])}")
    return f"""
        <div class="{ws.CARD} p-4 flex flex-col gap-3">
            <h2 class="font-bold text-slate-900 dark:text-white text-sm">🗄️ Komplett-Backup (alle Pulse-Daten)</h2>
            <p class="text-xs text-slate-500 dark:text-slate-400">Ein ZIP mit allen Datenbanken ({len(pulse_backup.SQLITE_FILES)}), allen JSON-Dateien ({len(pulse_backup.JSON_FILES)}), Uploads, Beweisen und Transkripten plus Prüfsummen-Manifest und Discord-Struktur. Nicht enthalten: <code>.env</code> und <code>.session_secret</code>. Automatisch mit jeder Auto-Sicherung; aufbewahrt werden 7 tägliche, 4 wöchentliche und 6 monatliche. {test_line}</p>
            <form action="/backup/full/create" method="post"><button class="{ws.BTN} text-xs py-3 px-5">🗄️ Komplett-Backup jetzt erstellen</button></form>
            {rows or '<div class="text-xs text-slate-400">Noch kein Komplett-Backup vorhanden.</div>'}
        </div>"""


@router.post("/backup/full/create")
async def full_backup_create(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    try:
        path, manifest = await ws.create_full_backup_async(ctx.guild)
    except Exception as exc:
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Komplett-Backup fehlgeschlagen", type(exc).__name__)
        return ws.back("/backups", f"Komplett-Backup fehlgeschlagen ({type(exc).__name__}). Vorhandene Sicherungen bleiben unverändert.", False)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Komplett-Backup erstellt", f"{path.name} · {len(manifest['files'])} Dateien")
    hint = (" Hinweis: " + "; ".join(manifest["warnings"])) if manifest["warnings"] else ""
    return ws.back("/backups", f"Komplett-Backup erstellt: {path.name} ({len(manifest['files'])} Dateien).{hint}", not manifest["warnings"])


@router.get("/backup/full/download/{filename}")
async def full_backup_download(request: ws.Request, filename: str, user_session: str = ws.Cookie(None)):
    ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_full_backup_path(filename)
    if not path:
        raise ws.HTTPException(status_code=404, detail="Backup nicht gefunden.")
    return ws.FileResponse(path, media_type="application/zip", filename=ws.os.path.basename(path))


@router.get("/backup/full/preview/{filename}", response_class=ws.HTMLResponse)
async def full_backup_preview(request: ws.Request, filename: str, user_session: str = ws.Cookie(None)):
    """D-01/D-02: dry run – shows what a restore would change. Writes nothing."""
    import pulse_backup
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_full_backup_path(filename)
    if not path:
        raise ws.HTTPException(status_code=404, detail="Backup nicht gefunden.")
    try:
        preview = await ws.asyncio.to_thread(pulse_backup.preview_restore, path, ws.DATA_DIR)
    except (ValueError, OSError, KeyError, ws.sqlite3.Error, ws.zipfile.BadZipFile) as exc:
        return ws.back("/backups", f"Backup nicht lesbar: {str(exc)[:200]}", False)
    manifest = preview["manifest"]
    live_warnings = "".join(f"<li>{ws.esc(w)}</li>" for w in preview.get("warnings", []))
    changed = [f for f in preview["files"] if f["status"] != "unverändert"]
    file_rows = "".join(f'<tr><td class="py-1 pr-3 font-mono break-all">{ws.esc(f["name"])}</td><td>{ws.esc(f["status"])}</td></tr>' for f in changed[:300])
    table_rows = "".join(f'<tr><td class="py-1 pr-3 font-mono">{ws.esc(t["db"])} · {ws.esc(t["table"])}</td><td>{ws.esc(t["current"])} → {ws.esc(t["backup"])}</td></tr>' for t in preview["tables"][:300])
    problems = "".join(f"<li>{ws.esc(p)}</li>" for p in preview["problems"])
    problem_box = (f'<div class="rounded-xl border border-rose-500/40 bg-rose-500/5 p-3 text-xs"><strong>Backup fehlerhaft – Wiederherstellung gesperrt:</strong><ul class="list-disc pl-5">{problems}</ul></div>'
                   if problems else "")
    if live_warnings:
        problem_box += (f'<div class="rounded-xl border border-amber-500/40 bg-amber-500/5 p-3 text-xs"><strong>Aktueller Stand:</strong>'
                        f'<ul class="list-disc pl-5">{live_warnings}</ul></div>')
    restore_form = "" if problems else f"""
        <form action="/backup/full/restore" method="post" class="{ws.CARD} p-4 flex flex-col gap-3" onsubmit="return window.confirm('Pulse-Daten jetzt aus diesem Backup wiederherstellen?');">
            <input type="hidden" name="filename" value="{ws.esc(ws.os.path.basename(path))}">
            <p class="text-xs text-slate-500 dark:text-slate-400">Vorher wird automatisch eine Sicherheitskopie des aktuellen Stands angelegt. Datenbanken werden in die laufenden Dateien kopiert und auf Integrität geprüft; Uploads werden ergänzt, aber nichts gelöscht. Die Discord-Struktur (Rollen/Kanäle) wird hier <strong>nicht</strong> verändert.</p>
            <label class="text-xs font-semibold">Zur Bestätigung <code>WIEDERHERSTELLEN</code> eingeben<input name="confirm" class="{ws.INPUT} mt-1" autocomplete="off" required></label>
            <button class="self-start bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/30 text-xs px-4 py-2 rounded-xl font-semibold">↩️ Pulse-Daten wiederherstellen</button>
        </form>"""
    skipped = len(manifest.get("skipped", []))
    body = f"""
    <div class="max-w-4xl space-y-4">
        <a href="/backups" class="text-xs text-indigo-500">← Backups</a>
        <h1 class="text-2xl font-bold">Probelauf: {ws.esc(ws.os.path.basename(path))}</h1>
        <p class="text-xs text-slate-500">Erstellt {ws.esc(ws.display(manifest.get("created_at")))} mit Pulse {ws.esc(manifest.get("pulse_version"))} · {len(manifest.get("files", []))} Dateien · {skipped} wegen Größenbudget/Fehler nicht enthalten.</p>
        {problem_box}
        <div class="{ws.CARD} p-4"><h2 class="font-bold text-sm mb-2">Tabellen mit anderer Zeilenzahl (jetzt → Backup)</h2>
            <table class="text-xs w-full">{table_rows or '<tr><td class="text-slate-400">Keine Unterschiede in den Zeilenzahlen.</td></tr>'}</table></div>
        <div class="{ws.CARD} p-4"><h2 class="font-bold text-sm mb-2">Dateien, die sich ändern oder neu entstehen ({len(changed)})</h2>
            <table class="text-xs w-full">{file_rows or '<tr><td class="text-slate-400">Keine Dateiänderungen.</td></tr>'}</table></div>
        {restore_form}
    </div>"""
    return ws.render_page("Backup-Probelauf", ctx, "backups", body)


@router.post("/backup/full/restore")
async def full_backup_restore(request: ws.Request, filename: str = ws.Form(...), confirm: str = ws.Form(""),
                              user_session: str = ws.Cookie(None)):
    import pulse_backup
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_full_backup_path(filename)
    if not path:
        return ws.back("/backups", "Backup nicht gefunden.", False)
    if confirm.strip() != "WIEDERHERSTELLEN":
        return ws.back(f"/backup/full/preview/{ws.os.path.basename(path)}", "Bitte zur Bestätigung WIEDERHERSTELLEN eingeben.", False)
    actor = ctx.user.get("global_name") or ctx.user.get("username")
    ws.log_audit(actor, ctx.user["id"], "Komplett-Wiederherstellung gestartet", ws.os.path.basename(path))
    try:
        # The JSON I/O lock is held while files are written, so no load-modify-save can interleave.
        report = await ws.asyncio.to_thread(pulse_backup.restore_full_backup, path, ws.DATA_DIR, ws.full_backup_dir(), lock=ws._io_lock)
    except Exception as exc:
        ws.log_audit(actor, ctx.user["id"], "Komplett-Wiederherstellung fehlgeschlagen", f"{type(exc).__name__}: {str(exc)[:200]}")
        return ws.back("/backups", f"Wiederherstellung fehlgeschlagen: {str(exc)[:240]}", False)
    details = (f"{ws.os.path.basename(path)} · Sicherheitskopie {report['safety_backup']} · DBs: {', '.join(report['databases'])} · "
               f"JSON: {len(report['json'])} · Dateien: {report['files']}")
    ws.log_audit(actor, ctx.user["id"], "Komplett-Wiederherstellung abgeschlossen", details)
    return ws.back("/backups", f"Pulse-Daten wiederhergestellt ({len(report['databases'])} Datenbanken, {len(report['json'])} JSON-Dateien, "
                            f"{report['files']} Dateien). Sicherheitskopie: {report['safety_backup']}. "
                            "Bitte den Bot jetzt neu starten, damit Module mit Zwischenspeicher (Social Media, KI-Moderation) "
                            "die wiederhergestellten Daten laden.")


@router.post("/backup/full/delete")
async def full_backup_delete(request: ws.Request, filename: str = ws.Form(...), user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    path = ws.safe_full_backup_path(filename)
    if not path:
        return ws.back("/backups", "Backup nicht gefunden.", False)
    import pulse_server_control  # Server Control Center: never delete the only working backup
    if not await ws.asyncio.to_thread(pulse_server_control.other_verified_backup_exists, ws.full_backup_dir(), ws.os.path.basename(path)):
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Komplett-Backup löschen abgelehnt",
                  f"{ws.os.path.basename(path)} · einzige geprüfte Sicherung")
        return ws.back("/backups", "Nicht gelöscht: Das ist die einzige Komplett-Sicherung, die die Prüfsummenkontrolle besteht. "
                                "Erst eine neue Sicherung erstellen.", False)
    ws.os.remove(path)
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Komplett-Backup gelöscht", ws.os.path.basename(path))
    return ws.back("/backups", "Komplett-Backup gelöscht.")



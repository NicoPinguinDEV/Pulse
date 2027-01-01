"""Backups automation routes and helpers."""

import webserver as ws
from pulse_discord_icons import PulseEmbed
from fastapi import APIRouter

router = APIRouter()

async def auto_backup_loop():
    if ws.AUTO_BACKUP_HOURS <= 0:
        return
    import pulse_jobs  # P-06: the auto-backup check is visible in the job registry
    while True:
        await ws.asyncio.sleep(300)
        try:
            async with pulse_jobs.job("Auto-Backup-Prüfung (5 min)", 300):
                bot = getattr(ws.app.state, "bot", None)
                guild = bot.get_guild(ws.GUILD_ID) if bot else None
                if guild:
                    times = [
                        ws.os.path.getmtime(ws.os.path.join(ws.BACKUP_DIR, f))
                        for f in ws.os.listdir(ws.BACKUP_DIR)
                        if ws.BACKUP_NAME_RE.fullmatch(f)
                    ]
                    if not times or ws.time.time() - max(times) > ws.AUTO_BACKUP_HOURS * 3600:
                        name = await ws.create_backup_file_async(guild, "auto_")
                        ws.log_audit("System", "0", "Auto-Backup", name)
                        await ws.run_auto_full_backup(guild)  # D-01/D-04: complete ZIP, retention, weekly restore test

                        # Optional off-host copy. The local backup remains valid even
                        # when Discord uploads fail or the attachment exceeds the cap.
                        raw_channel_id = ws.os.getenv("PULSE_BACKUP_DISCORD_CHANNEL_ID", "").strip()
                        if not raw_channel_id:
                            raw_channel_id = str(ws.load_config().get("backup_discord_channel_id", "") or "")
                        try:
                            channel_id = int(raw_channel_id)
                        except (TypeError, ValueError):
                            channel_id = 0
                        channel = (bot.get_channel(channel_id) or guild.get_channel(channel_id)) if channel_id else None
                        if channel and hasattr(channel, "send"):
                            full_path = ws.os.path.join(ws.BACKUP_DIR, name)
                            size = ws.os.path.getsize(full_path)
                            embed = PulseEmbed(
                                title="💾 Automatische Pulse-Sicherung",
                                description=(
                                    "Eine vollständige Pulse-Panel-Sicherung wurde erstellt. "
                                    "Die lokale Kopie bleibt zusätzlich im Dashboard unter /backups verfügbar."
                                ),
                                color=ws._pulse_color("success") if size <= 7_500_000 else ws._pulse_color("warning"),
                                timestamp=ws.now_de(),
                            )
                            embed.add_field(name="Datei", value=ws.os.path.basename(name), inline=False)
                            embed.add_field(name="Größe", value=f"{size / (1024 * 1024):.2f} MiB", inline=True)
                            try:
                                if size <= 7_500_000:
                                    await ws.send_styled(
                                        channel,
                                        embed=embed,
                                        file=ws.discord.File(full_path, filename=ws.os.path.basename(name)),
                                        allowed_mentions=ws.discord.AllowedMentions.none(),
                                    )
                                else:
                                    embed.add_field(
                                        name="Offsite-Kopie",
                                        value="Upload übersprungen: Datei ist zu groß. Nur die lokale Sicherung wurde erstellt.",
                                        inline=False,
                                    )
                                    await ws.send_styled(
                                        channel,
                                        embed=embed,
                                        allowed_mentions=ws.discord.AllowedMentions.none(),
                                    )
                                ws.log_audit("System", "0", "Auto-Backup Discord-Kopie", f"{name} · {size} Bytes")
                            except (ws.discord.Forbidden, ws.discord.HTTPException, OSError) as upload_error:
                                ws.log_audit(
                                    "System", "0", "Auto-Backup Upload Fehler",
                                    f"{name} · {type(upload_error).__name__}",
                                )
                                print(f"⚠️ Auto-Backup ist lokal vorhanden; Discord-Kopie fehlgeschlagen ({type(upload_error).__name__}).")
        except Exception as e:
            print(f"Auto-Backup fehlgeschlagen: {type(e).__name__}: {e}")
            ws._system_alert("backup:auto", f"🔴 **Auto-Backup fehlgeschlagen:** `{type(e).__name__}` – vorhandene Sicherungen bleiben unverändert.")


async def _start_background_tasks():
    # Initialise one small shared HTTP pool and keep the backup worker singular.
    ws._roblox_http_client()
    task = getattr(ws.app.state, "backup_task", None)
    if task is None or task.done():
        ws.app.state.backup_task = ws.spawn_task(ws.auto_backup_loop(), name="pulse-auto-backup", critical=True)


async def _stop_background_tasks():
    task = getattr(ws.app.state, "backup_task", None)
    if task is not None and not task.done():
        task.cancel()
        await ws.asyncio.gather(task, return_exceptions=True)
    client = getattr(ws.app.state, "roblox_http_client", None)
    if client is not None and not client.is_closed:
        await client.aclose()
    try:  # Server Control Center: shared HTTP pool to the host agent / GitHub
        import pulse_server_control
        await pulse_server_control.aclose()
    except Exception as exc:
        print(f"⚠️ Server Control Center: HTTP-Pool nicht geschlossen ({type(exc).__name__})")


@router.get("/backups", response_class=ws.HTMLResponse)
async def backups_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    files = sorted(
        (name for name in ws.os.listdir(ws.BACKUP_DIR) if ws.BACKUP_NAME_RE.fullmatch(name)),
        key=lambda name: ws.os.path.getmtime(ws.os.path.join(ws.BACKUP_DIR, name)),
        reverse=True,
    )
    rows = ""
    for name in files:
        path = ws.os.path.join(ws.BACKUP_DIR, name)
        created = ws.datetime.fromtimestamp(ws.os.path.getmtime(path), ws.TZ).strftime("%d.%m.%Y %H:%M") if ws.TZ else \
            ws.datetime.fromtimestamp(ws.os.path.getmtime(path)).strftime("%d.%m.%Y %H:%M")
        size = ws.os.path.getsize(path)
        auto = ' <span class="text-[10px] px-2 py-0.5 rounded-full border border-indigo-500/30 bg-indigo-500/10 text-indigo-500 font-sans">AUTO</span>' if name.startswith("auto_") else ""
        uploaded = ' <span class="text-[10px] px-2 py-0.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 text-cyan-500 font-sans">IMPORT</span>' if name.startswith("uploaded_") else ""
        rows += f"""
        <div class="{ws.CARD} p-4 flex flex-col gap-3">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                    <div class="font-bold text-slate-900 dark:text-white text-sm font-mono break-all">{ws.esc(name)}{auto}{uploaded}</div>
                    <div class="text-xs text-slate-400 mt-0.5">{created} · {round(size / 1024, 1)} KB</div>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                    <a href="/backup/download/{ws.esc(name)}" class="bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-xs px-3.5 py-2 rounded-xl text-slate-700 dark:text-slate-300 font-medium transition shadow-sm">📥 JSON herunterladen</a>
                    <form action="/backup/delete" method="post" onsubmit="return confirm('Backup wirklich endgültig löschen?');">
                        <input type="hidden" name="filename" value="{ws.esc(name)}">
                        <button class="bg-rose-500/10 hover:bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30 text-xs px-3.5 py-2 rounded-xl font-medium transition">🗑️ Löschen</button>
                    </form>
                </div>
            </div>
            <form action="/backup/restore" method="post" class="border-t border-slate-200 dark:border-slate-700 pt-3 flex flex-col gap-2" onsubmit="return confirm('Vollständige Server- und Pulse-Wiederherstellung starten? Es wird vorher automatisch eine Sicherheitskopie des aktuellen Zustands angelegt.');">
                <input type="hidden" name="filename" value="{ws.esc(name)}">
                <label class="flex items-start gap-2 text-xs text-slate-600 dark:text-slate-300">
                    <input type="checkbox" name="exact_restore" value="true" class="mt-0.5 rounded">
                    <span><strong>Exakte Struktur erzwingen:</strong> löscht zusätzliche, nicht im Backup enthaltene Kanäle und nicht verwaltete Rollen (nur soweit die Bot-Hierarchie es erlaubt).</span>
                </label>
                <button class="self-start bg-amber-500/10 hover:bg-amber-500/20 text-amber-600 dark:text-amber-400 border border-amber-500/30 text-xs px-3.5 py-2 rounded-xl font-medium transition">↩️ Server + Pulse wiederherstellen</button>
            </form>
        </div>"""

    auto_text = (
        f"Automatische Sicherungen alle {ws.AUTO_BACKUP_HOURS:g} Stunden; bis zu {ws.MAX_BACKUPS} automatische Dateien bleiben erhalten."
        if ws.AUTO_BACKUP_HOURS > 0 else "Automatische Sicherung ist deaktiviert (AUTO_BACKUP_HOURS=0)."
    )
    body = f"""
    <div class="flex flex-col gap-5 mb-6 max-w-4xl">
        <div>
            <h1 class="text-2xl font-bold text-slate-900 dark:text-white">Discord Server Backups</h1>
            <p class="text-xs text-slate-500 dark:text-slate-400 mt-2">Sichert Servername/-einstellungen, Rollen samt Berechtigungen und Reihenfolge, Kategorien, Kanäle samt Rechten, vorhandene Mitgliedsrollen/-Spitznamen sowie Pulse-Datenbanken, Konfiguration, Warnhistorien und Transkripte. {auto_text}</p>
        </div>
        <div class="{ws.CARD} p-4 flex flex-col gap-3">
            <h2 class="font-bold text-slate-900 dark:text-white text-sm">💾 Neues vollständiges Backup</h2>
            <p class="text-xs text-slate-500 dark:text-slate-400">Erstellt eine herunterladbare JSON-Datei. Für jede Wiederherstellung legt Pulse vorher automatisch eine Rückfall-Sicherung an.</p>
            <form action="/backup/create" method="post">
                <button class="{ws.BTN} text-xs py-3 px-5">💾 Server + Pulse sichern</button>
            </form>
        </div>
        {ws.full_backup_section()}
        <div class="{ws.CARD} p-4 flex flex-col gap-3">
            <h2 class="font-bold text-slate-900 dark:text-white text-sm">📤 Backup hochladen</h2>
            <p class="text-xs text-slate-500 dark:text-slate-400">Importiert ein zuvor von Pulse heruntergeladenes JSON-Backup (max. {ws.MAX_BACKUP_UPLOAD_BYTES // (1024 * 1024)} MiB). Das Backup muss zu diesem Discord-Server gehören und wird vor dem Speichern geprüft.</p>
            <form action="/backup/upload" method="post" enctype="multipart/form-data" class="flex flex-col sm:flex-row gap-3">
                <input type="file" name="backup_file" accept=".json,application/json" required class="block w-full text-xs text-slate-600 dark:text-slate-300">
                <button class="{ws.BTN} text-xs py-3 px-5 shrink-0">⬆️ Backup importieren</button>
            </form>
        </div>
        <div class="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 text-xs text-slate-600 dark:text-slate-300">
            <strong>Grenzen von Discord:</strong> Bot-Backups können keine alten Nachrichten/Verläufe, privaten DMs, externe Integrationen, Webhooks, Einladungen, Server-Boosts oder nicht mehr verfügbare benutzerdefinierte Emojis rekonstruieren. Mitglieder werden weder eingeladen noch entfernt. Für das Wiederherstellen von Rollen/Kanälen braucht Pulse passende Discord-Rechte und eine ausreichend hohe Bot-Rolle.
        </div>
    </div>
    <div class="space-y-3 max-w-4xl">{rows or f"<div class='text-xs text-slate-400 italic {ws.CARD} p-6 text-center'>Noch keine Backups vorhanden.</div>"}</div>"""
    return ws.render_page("Server Backups", ctx, "backups", body)


@router.post("/backup/create")
async def create_backup(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    try:
        name = await ws.create_backup_file_async(ctx.guild)
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Server-Backup Erstellt", f"Filename: {name}")
        return ws.back("/backups", f"Server- und Pulse-Backup erstellt: {name}")
    except Exception as exc:
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Server-Backup Fehlgeschlagen", type(exc).__name__)
        return ws.back("/backups", f"Backup fehlgeschlagen ({type(exc).__name__}). Vorhandene Sicherungen wurden nicht verändert.", False)


@router.post("/backup/upload")
async def upload_backup(
    request: ws.Request,
    backup_file: ws.UploadFile = ws.File(...),
    user_session: str = ws.Cookie(None),
):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    try:
        if not backup_file.filename or not backup_file.filename.lower().endswith(".json"):
            return ws.back("/backups", "Bitte eine Pulse-Backup-Datei mit der Endung .json auswählen.", False)
        raw = await backup_file.read(ws.MAX_BACKUP_UPLOAD_BYTES + 1)
        if len(raw) > ws.MAX_BACKUP_UPLOAD_BYTES:
            return ws.back("/backups", f"Datei zu groß. Maximum: {ws.MAX_BACKUP_UPLOAD_BYTES // (1024 * 1024)} MiB.", False)
        try:
            backup = ws.json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, ws.json.JSONDecodeError) as exc:
            raise ValueError("Die Datei ist keine gültige UTF-8-JSON-Datei.") from exc
        ws.validate_backup_document(backup, ctx.guild.id)
        settings = backup.get("guild_settings", {})
        if isinstance(settings, dict) and isinstance(settings.get("icon_base64"), str):
            icon_raw = ws.base64.b64decode(settings["icon_base64"], validate=True)
            if len(icon_raw) > 8 * 1024 * 1024:
                raise ValueError("Das Server-Icon im Backup ist zu groß.")
        sqlite_files = backup.get("panel_data", {}).get("sqlite_files_base64", {})
        for database_name, encoded in sqlite_files.items():
            if database_name != "activity_check.db" or not isinstance(encoded, str):
                raise ValueError("Unerlaubte Datenbankdatei im Backup.")
            if len(encoded) > 28 * 1024 * 1024:
                raise ValueError("Die Datenbankdatei im Backup ist zu groß.")
            decoded = ws.base64.b64decode(encoded, validate=True)
            if len(decoded) > 20 * 1024 * 1024 or not decoded.startswith(b"SQLite format 3\x00"):
                raise ValueError("Die SQLite-Datei im Backup ist beschädigt oder ungültig.")
        name = f"uploaded_backup_{ws.now_de().strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
        safe_path = ws.os.path.join(ws.BACKUP_DIR, name)
        # Normalize accepted JSON and write atomically; never trust the user-supplied filename.
        temp_path = safe_path + ".tmp"
        await ws.asyncio.to_thread(ws.write_json_file, temp_path, safe_path, backup)
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Backup Importiert", f"Filename: {name}")
        return ws.back("/backups", f"Backup geprüft und importiert: {name}")
    except (ValueError, OSError) as exc:
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Backup Import Abgelehnt", f"{type(exc).__name__}: {str(exc)[:180]}")
        return ws.back("/backups", f"Backup-Import abgelehnt: {str(exc)[:240]}", False)
    except Exception as exc:
        ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Backup Import Fehlgeschlagen", type(exc).__name__)
        return ws.back("/backups", f"Backup konnte nicht importiert werden ({type(exc).__name__}).", False)
    finally:
        await backup_file.close()

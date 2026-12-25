"""Voice routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(cctx, e, ws):
    async def voice_support_v5(request: Request, user_session: str=pro.Cookie(None)):
        c = cctx(request, user_session)
        if not (c.perms.get("can_manage_tickets") or c.perms.get("can_promote") or c.perms.get("is_admin")):
            raise pro.HTTPException(403, "Dafür fehlt dir die Berechtigung.")
        cfg = pro.db.get_setting("voice_support_config", {})
        cfg = cfg if isinstance(cfg, dict) else {}
        hours = cfg.get("hours", {})
        if not isinstance(hours, dict):
            hours = {}
        def channel_options(items, selected, placeholder):
            options = [f'<option value="0">— {e(placeholder)} —</option>']
            for item in items:
                sel = " selected" if str(item.id) == str(selected or "0") else ""
                options.append(f'<option value="{item.id}"{sel}>{e(item.name)} · {item.id}</option>')
            return "".join(options)
        def select_field(name, label, items, selected, placeholder):
            return f'<label class="block text-xs font-bold">{e(label)}<select name="{name}" class="pulse-input mt-2">{channel_options(items, selected, placeholder)}</select></label>'
        voice_channels = sorted(c.guild.voice_channels, key=lambda x: x.position)
        text_channels = sorted(c.guild.text_channels, key=lambda x: x.position)
        roles = sorted([r for r in c.guild.roles if not r.is_default() and not r.managed], key=lambda x: x.position, reverse=True)
        role_options = ['<option value="0">— Keine Rolle —</option>']
        for role in roles:
            sel = " selected" if str(role.id) == str(cfg.get("support_role_id") or "0") else ""
            role_options.append(f'<option value="{role.id}"{sel}>{e(role.name)} · {role.id}</option>')
        duty_role_options = ['<option value="0">— Keine Rolle —</option>']
        for role in roles:
            sel = " selected" if str(role.id) == str(cfg.get("duty_role_id") or "0") else ""
            duty_role_options.append(f'<option value="{role.id}"{sel}>{e(role.name)} · {role.id}</option>')
        defaults = {day: value.copy() for day, value in pro.DEFAULT_HOURS.items()}
        schedule_rows = []
        for day in pro.DAYS:
            item = {**defaults[day], **(hours.get(day, {}) if isinstance(hours.get(day), dict) else {})}
            checked = "checked" if item.get("enabled", False) else ""
            start = e(str(item.get("start") or defaults[day]["start"]))
            end = e(str(item.get("end") or defaults[day]["end"]))
            schedule_rows.append(
                f'<div class="pulse-row items-center"><div class="pulse-row-main"><label class="flex items-center gap-2 text-xs font-semibold"><input type="checkbox" name="hours_{day}_enabled" value="1" {checked}>{pro.DAY_NAMES[day]}</label></div>'
                f'<input type="time" class="pulse-input !w-[120px]" name="hours_{day}_start" value="{start}">'
                f'<span class="text-xs text-slate-400">bis</span><input type="time" class="pulse-input !w-[120px]" name="hours_{day}_end" value="{end}"></div>'
            )
        cases = pro.db.get_setting("voice_support_cases", {})
        cases = cases if isinstance(cases, dict) else {}
        case_rows = []
        for channel_key, case in sorted(cases.items(), key=lambda pair: str(pair[1].get("created_at", "")) if isinstance(pair[1], dict) else ""):
            if not isinstance(case, dict):
                continue
            raw_channel_id = case.get("channel_id") or channel_key
            chan = c.guild.get_channel(int(raw_channel_id)) if str(raw_channel_id).isdigit() else None
            if chan:
                case_link = f'<a class="pulse-btn ghost" href="https://discord.com/channels/{c.guild.id}/{chan.id}" target="_blank" rel="noopener noreferrer">Raum öffnen</a>'
            else:
                case_link = '<a class="pulse-btn ghost" href="/voice-support">Aktualisieren</a>'
            case_rows.append(
                f'<div class="pulse-row"><div class="pulse-avatar">🎧</div><div class="pulse-row-main"><div class="pulse-row-title">{e(case.get("user_name") or "Unbekannt")}</div>'
                f'<div class="pulse-row-meta">Fall {e(case.get("case_id") or "—")} · seit {e(case.get("created_at") or "—")}</div></div>'
                f'<div class="flex gap-2">{case_link}</div></div>'
            )
        rating_rows = pro.db.get_setting("voice_support_ratings", [])
        rating_rows = rating_rows if isinstance(rating_rows, list) else []
        rated = [int(x.get("rating", 0)) for x in rating_rows if isinstance(x, dict) and str(x.get("rating", "")).isdigit() and 1 <= int(x.get("rating", 0)) <= 5]
        average_rating = (sum(rated) / len(rated)) if rated else 0
        is_admin = bool(c.perms.get("is_admin"))
        config_form = ""
        if is_admin:
            config_form = f'''
            <form action="/voice-support/save" method="post" enctype="multipart/form-data" class="space-y-5">
              <section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">🎧 Raumeinstellungen</div><div class="pulse-section-sub">Alle Nutzer bleiben im gemeinsamen Warteraum. Pulse erstellt pro Nutzer einen Supportfall, kündigt den Status im Benachrichtigungskanal an und erstellt keinen neuen Sprachkanal.</div></div></div><div class="pulse-card-b grid md:grid-cols-2 gap-4">
                <label class="block text-xs font-bold">Support-Name<input name="room_name" class="pulse-input mt-2" required maxlength="60" value="{e(cfg.get('room_name') or 'Support')}"></label>
                {select_field("waiting_room_channel_id","Warteraum – Voice-Kanal",voice_channels,cfg.get("waiting_room_channel_id"),"Voice-Warteraum auswählen")}
                {select_field("notification_channel_id","Benachrichtigungs-Kanal",text_channels,cfg.get("notification_channel_id"),"Textkanal auswählen")}
                <label class="block text-xs font-bold">Support-Rolle<select name="support_role_id" class="pulse-input mt-2">{"".join(role_options)}</select><span class="pulse-section-sub mt-1">Wird außerhalb des Bereitschaftsmodus bei neuen Supportfällen benachrichtigt.</span></label>
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="active" value="1" {"checked" if cfg.get("active") else ""}>Support-System aktivieren</label>
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="notification_enabled" value="1" {"checked" if cfg.get("notification_enabled", True) else ""}>Supportfall-Meldungen und Live-Status aktivieren</label>
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="notes_enabled" value="1" {"checked" if cfg.get("notes_enabled", True) else ""}>Private Notiz-Threads pro Supportfall erstellen</label>
              </div></section>
              <section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">🕒 Öffnungszeiten</div><div class="pulse-section-sub">Außerhalb der Öffnungszeiten bleibt der Supportfall im gemeinsamen Warteraum offen. Die separate Ansage darunter wird einmal abgespielt; das Team kann den Fall weiterhin übernehmen.</div></div></div><div class="pulse-card-b space-y-1">{"".join(schedule_rows)}</div></section>
              <section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">🧠 Bereitschaft & Schichtsynchronisierung</div><div class="pulse-section-sub">Keine zweite unabhängige Check-in-Uhr: Pulse nutzt die bestehenden Dashboard-Schichten. Start/Fortsetzen gibt die Bereitschaftsrolle; Pause/Ende nimmt sie weg.</div></div></div><div class="pulse-card-b grid md:grid-cols-2 gap-4">
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="duty_mode" value="1" {"checked" if cfg.get("duty_mode") else ""}>Duty-/Bereitschaftsmodus aktivieren</label>
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="duty_message_enabled" value="1" {"checked" if cfg.get("duty_message_enabled", True) else ""}>Bereitschaftsstatus im Check-in-Kanal automatisch aktualisieren</label>
                {select_field("checkin_channel_id","Check-in-/Bereitschafts-Kanal",text_channels,cfg.get("checkin_channel_id"),"Textkanal auswählen")}
                <label class="block text-xs font-bold">Bereitschafts-Rolle<select name="duty_role_id" class="pulse-input mt-2">{"".join(duty_role_options)}</select><span class="pulse-section-sub mt-1">Nur Teammitglieder mit laufender Dashboard-Schicht erhalten diese Rolle.</span></label>
              </div></section>
              <section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">⭐ Bewertungen & Wartemusik</div><div class="pulse-section-sub">Nach dem Support kann der Nutzer bewerten. Für die Wiedergabe benötigt Pulse FFmpeg.</div></div></div><div class="pulse-card-b grid md:grid-cols-2 gap-4">
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="ratings_enabled" value="1" {"checked" if cfg.get("ratings_enabled", True) else ""}>Support-Bewertungen aktivieren</label>
                <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="waiting_music_enabled" value="1" {"checked" if cfg.get("waiting_music_enabled") else ""}>Wartemusik aktivieren</label>
                <label class="block text-xs font-bold md:col-span-2">Eigene Wartemusik (optional)<input type="file" name="waiting_music_file" accept=".mp3,.ogg,.wav,audio/mpeg,audio/ogg,audio/wav" class="pulse-input mt-2"><span class="pulse-section-sub mt-1">Außerhalb der Feiertage: {e(pro.os.path.basename(str(cfg.get('waiting_music_path') or 'Pulse-Lounge')))}</span></label>
                <p class="pulse-section-sub md:col-span-2">Bei aktivierter Wartemusik spielt Pulse vom 24. bis 30. Dezember Weihnachtsmusik und vom 31. Dezember bis einschließlich 2. Januar Silvestermusik. Maßgeblich ist die Berliner Uhrzeit.</p>
                <div class="pulse-card md:col-span-2">
                  <div class="pulse-card-h"><div><div class="pulse-section-title">🔊 Eigene Support-Audios</div><div class="pulse-section-sub">Die beiden Audios werden separat gespeichert und über diesen Bildschirm geändert. Erlaubt: MP3, WAV, OGG, FLAC oder M4A · maximal 10 MB je Datei.</div></div></div>
                  <div class="pulse-card-b grid md:grid-cols-2 gap-4">
                    <div class="space-y-3">
                      <div class="text-xs font-bold">🟢 Eröffnungsansage während der Supportzeiten</div>
                      <div class="pulse-section-sub">Diese Eröffnungsansage wird pro Supportfall genau einmal abgespielt. Anschließend läuft die aktivierte Wartemusik automatisch in Schleife, bis der Supporter übernimmt oder der Bürger den Warteraum verlässt.</div>
                      <div class="pulse-section-sub">Aktuell: <strong>{e(pro.os.path.basename(str(cfg.get('custom_opening_audio_path') or 'Keine eigene Audio')))}</strong></div>
                      <label class="block text-xs font-bold">Eigene Audio hochladen<input type="file" name="custom_opening_audio_file" accept=".mp3,.wav,.ogg,.flac,.m4a,audio/*" class="pulse-input mt-2"></label>
                      <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="remove_custom_opening_audio" value="1"> Eigene Audio entfernen und auf Standard zurücksetzen</label>
                    </div>
                    <div class="space-y-3">
                      <div class="text-xs font-bold">🌙 Außerhalb der Supportzeiten</div>
                      <div class="pulse-section-sub">Wird einmal im gemeinsamen Warteraum abgespielt. Ohne eigene Datei bleibt die integrierte deutsche Standardansage aktiv.</div>
                      <div class="pulse-section-sub">Aktuell: <strong>{e(pro.os.path.basename(str(cfg.get('custom_after_hours_audio_path') or 'Deutsche Standardansage')))}</strong></div>
                      <label class="block text-xs font-bold">Eigene Ansage hochladen<input type="file" name="custom_after_hours_audio_file" accept=".mp3,.wav,.ogg,.flac,.m4a,audio/*" class="pulse-input mt-2"></label>
                      <label class="flex items-center gap-2 text-xs"><input type="checkbox" name="remove_custom_after_hours_audio" value="1"> Eigene Ansage entfernen und Standardansage verwenden</label>
                    </div>
                  </div>
                </div>
                <div class="pulse-alert md:col-span-2"><strong>Wichtig zu Discord-Rechten</strong><div class="text-slate-400 mt-1">Pulse benötigt Kanäle verwalten, Kanäle ansehen, Mitglieder verschieben, Nachrichten senden, Embeds, private Threads verwalten und für Wartemusik Verbinden/Sprechen. Die Bot-Rolle muss hoch genug sein, um Support-Rollen zu verwalten.</div></div>
              </div></section>
              <button class="pulse-btn primary w-full">⚙ Support-System speichern</button>
            </form>'''
        else:
            config_form = '<div class="pulse-alert"><strong>Nur Ansicht</strong><div class="text-slate-400 mt-1">Die Support-Konfiguration kann nur von Dashboard-Administratoren geändert werden.</div></div>'
        status = "🟢 Aktiv" if cfg.get("active") else "⚪ Deaktiviert"
        duty_ids = []
        try:
            shifts = ws.load_shifts()
            duty_ids = [uid for uid, state in shifts.get("active_shifts", {}).items() if isinstance(state, dict) and state.get("status") == "online"]
        except Exception:
            pass
        body = f'''<div class="pulse-topbar"><div><div class="pulse-section-title">🎧 Voice-Support</div><div class="pulse-section-sub">Gemeinsamer Warteraum, nachvollziehbare Supportfälle, Fallnotizen, Bewertungen und Bereitschaft – direkt mit Pulse-Dienstzeiten verbunden.</div></div><span class="pulse-pill {"good" if cfg.get("active") else "warn"}">{status}</span></div><div class="pulse-live-strip pulse-row-meta mb-3" data-live-view role="status" aria-live="polite"><span class="pulse-status-dot bg-emerald-500" aria-hidden="true"></span> Live: <b data-live="voice_waiting">…</b> im Warteraum · zuletzt aktualisiert <span data-live-time>…</span><span class="pulse-live-error"> · Verbindung gestört, neuer Versuch läuft</span></div>
        <div class="pulse-stat-grid"><div class="pulse-stat"><div class="icon">🎧</div><div class="label">Offene Sprachfälle</div><div class="value">{len(cases)}</div></div><div class="pulse-stat"><div class="icon">🟢</div><div class="label">Aktuell im Dienst</div><div class="value">{len(duty_ids)}</div></div><div class="pulse-stat"><div class="icon">⭐</div><div class="label">Bewertungen</div><div class="value">{len(rated)}</div></div><div class="pulse-stat"><div class="icon">★</div><div class="label">Ø Bewertung</div><div class="value">{average_rating:.1f}/5</div></div></div>
        {config_form}
        <section class="pulse-card mt-5"><div class="pulse-card-h"><div><div class="pulse-section-title">📞 Aktuelle Supportfälle</div><div class="pulse-section-sub">Wartende Bürger bleiben im gemeinsamen Warteraum. Nach Übernahme wird der Bürger in den Sprachkanal des Supporters verschoben; beim Abschluss werden temporäre Rechte bereinigt.</div></div><a href="/voice-support" class="pulse-btn ghost">↻ Aktualisieren</a></div><div class="pulse-card-b space-y-2">{"".join(case_rows) or '<div class="pulse-empty">Aktuell keine offenen Sprach-Supportfälle.</div>'}</div></section>'''
        # BOT-07: visible audio problem (K-10) and supporter statistics from the closed-case history
        try:
            from pulse_audio_check import audio_status
            audio = audio_status()
        except Exception:
            audio = {"ok": False, "message": "Audio-Status nicht prüfbar"}
        if not audio.get("ok"):
            body = (f'<section class="pulse-alert mb-4" role="alert"><strong>🔇 Warteschleifen-Audio nicht verfügbar</strong>'
                    f'<div class="text-slate-400 mt-1">{e(audio.get("message"))} – Bürger im Warteraum hören nichts, Fälle funktionieren trotzdem.</div></section>') + body
        import pulse_voice_queue as vq
        stats = vq.supporter_stats(pro.db.get_setting(vq.HISTORY_KEY, []) or [], pro.db.get_setting("voice_support_ratings", []) or [])
        fmt = lambda v, unit: f"{v} {unit}" if v is not None else "–"
        stat_rows = "".join(
            f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(r["name"])}</div>'
            f'<div class="pulse-row-meta">{r["cases"]} Fälle · Wartezeit bis Übernahme {fmt(r["median_wait_min"], "Min.")} · '
            f'Dauer {fmt(r["median_duration_min"], "Min.")} · Bewertung {("⭐ %.2f (%d)" % (r["rating"], r["rated"])) if r["rating"] else "–"}</div></div></div>'
            for r in stats[:25]) or '<div class="pulse-empty">Noch keine abgeschlossenen Fälle in der Historie (wird ab diesem Update gesammelt).</div>'
        body += (f'<section class="pulse-card mt-4"><div class="pulse-card-h"><div><div class="pulse-section-title">📊 Supporter-Statistik</div>'
                 f'<div class="pulse-section-sub">Median der letzten {vq.HISTORY_MAX} abgeschlossenen Fälle.</div></div></div>'
                 f'<div class="pulse-card-b space-y-2">{stat_rows}</div></section>')
        return pro.render_pro_page(ws, "Voice-Support", c, "voice-support", body)

    async def voice_support_save(request: Request, user_session: str=pro.Cookie(None)):
        c = cctx(request, user_session, perm=None, admin=True)
        form = await request.form()
        def form_id(key):
            try:
                return max(0, int(form.get(key) or 0))
            except (TypeError, ValueError):
                return 0
        waiting = c.guild.get_channel(form_id("waiting_room_channel_id"))
        notify = c.guild.get_channel(form_id("notification_channel_id"))
        checkin = c.guild.get_channel(form_id("checkin_channel_id"))
        support_role = c.guild.get_role(form_id("support_role_id"))
        duty_role = c.guild.get_role(form_id("duty_role_id"))
        enabled = form.get("active") == "1"
        duty_mode = form.get("duty_mode") == "1"
        notification_enabled = form.get("notification_enabled") == "1"
        duty_message_enabled = form.get("duty_message_enabled") == "1"
        if waiting and not isinstance(waiting, pro.discord.VoiceChannel):
            return ws.back("/voice-support", "Der Warteraum muss ein normaler Sprachkanal sein.", False)
        if notify and not isinstance(notify, pro.discord.TextChannel):
            return ws.back("/voice-support", "Der Benachrichtigungskanal muss ein Textkanal sein.", False)
        if checkin and not isinstance(checkin, pro.discord.TextChannel):
            return ws.back("/voice-support", "Der Check-in-Kanal muss ein Textkanal sein.", False)
        if support_role and (support_role.managed or support_role.is_default()):
            return ws.back("/voice-support", "Diese Support-Rolle kann nicht verwendet werden.", False)
        if duty_role and (duty_role.managed or duty_role.is_default()):
            return ws.back("/voice-support", "Diese Bereitschaftsrolle kann nicht verwendet werden.", False)
        if enabled and (not isinstance(waiting, pro.discord.VoiceChannel) or not support_role):
            return ws.back("/voice-support", "Zum Aktivieren bitte einen gemeinsamen Warteraum und eine Support-Rolle auswählen.", False)
        if duty_mode and (not duty_role or (duty_message_enabled and not checkin)):
            return ws.back("/voice-support", "Für den Bereitschaftsmodus bitte Bereitschafts-Rolle und Check-in-Kanal auswählen.", False)
        room_name = str(form.get("room_name") or "Support").strip()[:60] or "Support"
        hours = {}
        for day in pro.DAYS:
            start = str(form.get(f"hours_{day}_start") or pro.DEFAULT_HOURS[day]["start"])
            end = str(form.get(f"hours_{day}_end") or pro.DEFAULT_HOURS[day]["end"])
            if not pro.re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", start) or not pro.re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", end):
                return ws.back("/voice-support", "Öffnungszeiten müssen im Format HH:MM angegeben werden.", False)
            hours[day] = {"enabled": form.get(f"hours_{day}_enabled") == "1", "start": start, "end": end}
        previous = pro.db.get_setting("voice_support_config", {})
        previous = previous if isinstance(previous, dict) else {}
        def valid_audio_signature(extension, data):
            if extension == ".mp3":
                return data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)
            if extension == ".wav":
                return data[:4] in {b"RIFF", b"RF64"} and data[8:12] == b"WAVE"
            if extension == ".ogg":
                return data.startswith(b"OggS")
            if extension == ".flac":
                return data.startswith(b"fLaC")
            if extension == ".m4a":
                return len(data) >= 12 and data[4:8] == b"ftyp"
            return False

        music_path = str(previous.get("waiting_music_path") or "")
        waiting_music_upload = form.get("waiting_music_file")
        waiting_music_data = None
        if waiting_music_upload and getattr(waiting_music_upload, "filename", ""):
            music_extension = pro.os.path.splitext(pro.os.path.basename(str(waiting_music_upload.filename)))[1].lower()
            if music_extension not in {".mp3", ".ogg", ".wav"}:
                return ws.back("/voice-support", "Die Wartemusik muss MP3, OGG oder WAV sein.", False)
            waiting_music_data = await waiting_music_upload.read(8 * 1024 * 1024 + 1)
            if len(waiting_music_data) > 8 * 1024 * 1024:
                return ws.back("/voice-support", "Die Wartemusik-Datei darf maximal 8 MB groß sein.", False)
            if len(waiting_music_data) < 100 or not valid_audio_signature(music_extension, waiting_music_data):
                return ws.back("/voice-support", "Die Wartemusik ist leer, beschädigt oder passt nicht zur Dateiendung.", False)
            music_path = pro.os.path.join("assets", "support_wait" + music_extension)

        # Validate both custom clips before writing either one so a bad second upload
        # never leaves a half-updated audio configuration.
        audio_specs = (
            ("opening", "custom_opening_audio_path", "custom_opening_audio_file", "remove_custom_opening_audio"),
            ("after_hours", "custom_after_hours_audio_path", "custom_after_hours_audio_file", "remove_custom_after_hours_audio"),
        )
        new_audio_paths = {}
        prepared_audio = []
        removed_audio_paths = []
        audio_dir = ws.VOICE_SUPPORT_AUDIO_DIR.resolve()

        def safe_remove_owned_audio(raw_path, audio_type):
            raw = str(raw_path or "").strip()
            if not raw:
                return
            try:
                candidate = pro.Path(raw)
                if not candidate.is_absolute():
                    candidate = ws.DATA_DIR / candidate
                candidate = candidate.resolve()
                expected_prefix = f"{c.guild.id}_support_{audio_type}_"
                if candidate.parent == audio_dir and candidate.name.startswith(expected_prefix) and candidate.is_file():
                    candidate.unlink()
            except (OSError, RuntimeError):
                pass

        for audio_type, config_key, upload_key, remove_key in audio_specs:
            old_path = str(previous.get(config_key) or "").strip()
            upload = form.get(upload_key)
            if upload and getattr(upload, "filename", ""):
                extension = pro.os.path.splitext(pro.os.path.basename(str(upload.filename)))[1].lower()
                if extension not in ws.VOICE_SUPPORT_AUDIO_EXTENSIONS:
                    return ws.back("/voice-support", "Audioformat nicht unterstützt. Erlaubt sind MP3, WAV, OGG, FLAC und M4A.", False)
                data = await upload.read(ws.MAX_VOICE_SUPPORT_AUDIO_BYTES + 1)
                if len(data) > ws.MAX_VOICE_SUPPORT_AUDIO_BYTES:
                    return ws.back("/voice-support", "Eine Support-Audio darf maximal 10 MB groß sein.", False)
                if len(data) < 100 or not valid_audio_signature(extension, data):
                    return ws.back("/voice-support", "Eine Audio-Datei ist leer, beschädigt oder passt nicht zu ihrer Dateiendung.", False)
                prepared_audio.append((audio_type, config_key, old_path, extension, data))
                new_audio_paths[config_key] = ""
            elif form.get(remove_key) == "1":
                new_audio_paths[config_key] = ""
                if old_path:
                    removed_audio_paths.append((old_path, audio_type))
            else:
                new_audio_paths[config_key] = old_path

        written_audio_paths = []
        try:
            if waiting_music_data is not None:
                asset_dir = pro.Path(ws.DATA_DIR) / "assets"  # Phase 13: uploaded waiting music = runtime data
                asset_dir.mkdir(parents=True, exist_ok=True)
                (pro.Path(ws.DATA_DIR) / music_path).write_bytes(waiting_music_data)

            audio_dir.mkdir(parents=True, exist_ok=True)
            for audio_type, config_key, old_path, extension, data in prepared_audio:
                target = audio_dir / f"{c.guild.id}_support_{audio_type}_{pro.uuid.uuid4().hex[:8]}{extension}"
                temporary = target.with_name(target.name + ".uploading")
                temporary.write_bytes(data)
                pro.os.replace(temporary, target)
                relative_path = target.resolve().relative_to(pro.Path(ws.DATA_DIR).resolve()).as_posix()
                new_audio_paths[config_key] = relative_path
                written_audio_paths.append((relative_path, audio_type))
                if old_path:
                    removed_audio_paths.append((old_path, audio_type))

            config = {
                **previous,
                "guild_id": c.guild.id, "active": enabled, "room_name": room_name,
                "waiting_room_channel_id": waiting.id if isinstance(waiting, pro.discord.VoiceChannel) else 0,
                "notification_channel_id": notify.id if isinstance(notify, pro.discord.TextChannel) else 0,
                "support_role_id": support_role.id if support_role else 0,
                "notes_enabled": form.get("notes_enabled") == "1",
                "notification_enabled": notification_enabled,
                "hours": hours,
                "duty_mode": duty_mode, "checkin_channel_id": checkin.id if isinstance(checkin, pro.discord.TextChannel) else 0,
                "duty_role_id": duty_role.id if duty_role else 0, "duty_message_enabled": duty_message_enabled,
                "ratings_enabled": form.get("ratings_enabled") == "1",
                "waiting_music_enabled": form.get("waiting_music_enabled") == "1",
                "waiting_music_path": music_path,
            }
            for obsolete_key in ("channel_prefix", "category_id", "use_existing_channels"):
                config.pop(obsolete_key, None)
            for config_key, stored_path in new_audio_paths.items():
                if stored_path:
                    config[config_key] = stored_path
                else:
                    config.pop(config_key, None)
            pro.db.set_setting("voice_support_config", config)
        except Exception as exc:
            for new_path, audio_type in written_audio_paths:
                safe_remove_owned_audio(new_path, audio_type)
            print(f"⚠️ Voice-Support Konfiguration konnte nicht gespeichert werden: {type(exc).__name__}: {exc}")
            return ws.back("/voice-support", "Die Konfiguration oder Audiodatei konnte nicht gespeichert werden. Bitte erneut versuchen.", False)

        for old_path, audio_type in removed_audio_paths:
            safe_remove_owned_audio(old_path, audio_type)
        ws.log_audit(c.user.get("global_name") or c.user.get("username"), c.user["id"], "Voice-Support Konfiguration gespeichert", f"Aktiv={enabled}; Bereitschaft={duty_mode}; Warteraum={waiting.id if isinstance(waiting, pro.discord.VoiceChannel) else 0}")
        bot = getattr(request.app.state, "bot", None)
        cog = bot.get_cog("VoiceSupport") if bot else None
        if cog and duty_mode:
            await cog._reconcile_duty_roles(c.guild, config)
            await cog._refresh_duty_status(c.guild)
        return ws.back("/voice-support", "Voice-Support-Konfiguration gespeichert.", True)

    # ---------------- Modern stats / calendar / settings / system / search ----------------

    preserve_endpoint_names((voice_support_v5, voice_support_save,), "pulse_pro")
    return (voice_support_save, voice_support_v5,)

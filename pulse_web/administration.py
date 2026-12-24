"""Setup, security and administrative settings/actions."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.get("/setup", response_class=ws.HTMLResponse)
async def setup_wizard(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    import pulse_system_checks
    checks = {
        name: (ok, detail)
        for name, ok, detail in pulse_system_checks.run(
            getattr(request.app.state, "bot", None), ctx.guild, ctx.config
        )
    }

    def check_ok(*names: str) -> bool:
        return all(checks.get(name, (False, "Prüfung fehlt"))[0] for name in names)

    def details(*names: str) -> str:
        return " · ".join(checks.get(name, (False, "Prüfung fehlt"))[1] for name in names)

    bot_ready = bool(getattr(getattr(request.app.state, "bot", None), "is_ready", lambda: False)())
    has_roles = bool(ctx.config.get("team_role_ids"))
    automod = ctx.config.get("pulse_automod", {})
    antinuke = ctx.config.get("pulse_antinuke", {})
    automod = automod if isinstance(automod, dict) else {}
    antinuke = antinuke if isinstance(antinuke, dict) else {}
    moderation_check_names = {
        "AutoMod · Nachrichteninhalt", "AutoMod · Nachrichten löschen",
        "Anti-Nuke · Audit-Log", "Anti-Nuke · Sperren",
    }
    moderation_checks = {name: value for name, value in checks.items() if name in moderation_check_names}

    def enabled_checks_ready(prefix: str) -> bool:
        relevant = [ok for name, (ok, _) in moderation_checks.items() if name.startswith(prefix)]
        return bool(relevant) and all(relevant)

    auto_ready = (not automod.get("enabled")) or enabled_checks_ready("AutoMod")
    nuke_ready = (not antinuke.get("enabled")) or enabled_checks_ready("Anti-Nuke")
    backup = ws.full_backup_status()
    restore_test = backup.get("restore_test") or {}
    backup_ready = bool(backup.get("latest") and backup.get("total_ok") and restore_test.get("ok"))

    steps = [
        ("Discord & Anmeldung", check_ok(".env-Pflichtwerte") and bot_ready,
         details(".env-Pflichtwerte", "Gateway-Latenz"), "/system",
         "Discord-Token, OAuth-Werte und Bot-Verbindung prüfen."),
        ("Teamrollen & Dashboard-Rechte", has_roles and check_ok("Rollenhierarchie"),
         "Teamrollen sind konfiguriert." if has_roles else "Noch keine Teamrollen ausgewählt.",
         "/settings", "Teamrollen zuordnen und die Bot-Rolle über den verwalteten Rollen platzieren."),
        ("AutoMod", auto_ready,
         "Aktiv und Bot-Berechtigungen vorhanden." if automod.get("enabled") else "Optional: noch nicht aktiviert.",
         "/admin/security", "Regeln, Ausnahmen und Nachrichtenverwaltungsrechte prüfen."),
        ("Anti-Nuke", nuke_ready,
         "Aktiv und Audit-/Sperrberechtigungen vorhanden." if antinuke.get("enabled") else "Optional: noch nicht aktiviert.",
         "/admin/security", "Ereignisse, Vertrauensrollen, Schwelle und Bot-Berechtigungen prüfen."),
        ("Backups & Wiederherstellung", backup_ready,
         f"{backup.get('count', 0)} Sicherungen · letzter Restore-Test {'bestanden' if restore_test.get('ok') else 'noch ausstehend'}",
         "/backups", "Erstes Komplett-Backup und den automatischen Restore-Test sicherstellen."),
    ]
    completed = sum(1 for _, ready, _, _, _ in steps if ready)
    rows = "".join(
        f'<a href="{href}" class="block rounded-2xl border border-slate-200 dark:border-slate-800 p-4 hover:border-indigo-400 focus-visible:ring-2">'
        f'<div class="flex flex-wrap items-center justify-between gap-2"><h2 class="font-bold">{ws.esc(name)}</h2>'
        f'<span class="text-xs font-semibold {"text-emerald-600" if ready else "text-amber-600"}">'
        f'{"Erledigt" if ready else ("Optional" if name in {"AutoMod", "Anti-Nuke"} and not (automod.get("enabled") if name == "AutoMod" else antinuke.get("enabled")) else "Nächster Schritt")}</span></div>'
        f'<p class="mt-2 text-sm text-slate-500">{ws.esc(detail)}</p><p class="mt-2 text-xs">{ws.esc(action)}</p></a>'
        for name, ready, detail, href, action in steps
    )
    body = f"""
    <div class="pulse-topbar">
        <div><div class="pulse-section-title">🧭 Pulse Einrichtungsassistent</div>
        <div class="pulse-section-sub">Sichere, schrittweise Inbetriebnahme – ohne Einstellungen automatisch zu verändern.</div></div>
        <a href="/system" class="{ws.BTN}">Vollständige Diagnose</a>
    </div>
    <div class="{ws.CARD} mb-5 p-5">
        <div class="flex items-center justify-between gap-4"><div><div class="font-bold">Einrichtungsfortschritt</div>
        <p class="mt-1 text-sm text-slate-500">{completed} von {len(steps)} Schritten bereit (optionale Schutzfunktionen sind nicht erforderlich).</p></div>
        <span class="text-2xl font-bold text-indigo-600">{round(completed / len(steps) * 100)}%</span></div>
        <div class="mt-4 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700" role="progressbar" aria-label="Einrichtungsfortschritt" aria-valuemin="0" aria-valuemax="{len(steps)}" aria-valuenow="{completed}">
            <div class="h-full rounded-full bg-indigo-600" style="width:{completed / len(steps) * 100:.0f}%"></div>
        </div>
    </div>
    <div class="grid gap-3 md:grid-cols-2">{rows}</div>
    """
    return ws.HTMLResponse(ws.render_page("Einrichtungsassistent", ctx, "setup", body))


@router.get("/security")
async def security_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    # The full AutoMod/Anti-Nuke management lives in Verwaltung → Sicherheit (pulse_guard_admin.py).
    ws.auth(request, user_session, perm=None, admin=True)
    return ws.RedirectResponse(url="/admin/security", status_code=303)


@router.post("/security")
async def save_security_settings(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    form = await request.form()

    def parse_ids(field: str, label: str) -> list[int]:
        values = [value for value in ws.re.split(r"[\s,;]+", str(form.get(field) or "").strip()) if value]
        if len(values) > 50 or any(not value.isdigit() or int(value) <= 0 for value in values):
            raise ValueError(f"{label}: Bitte ausschließlich bis zu 50 gültige positive IDs angeben.")
        return list(dict.fromkeys(int(value) for value in values))

    def parse_lines(field: str, label: str, *, domains: bool = False) -> list[str]:
        values = list(dict.fromkeys(line.strip().casefold() for line in str(form.get(field) or "").splitlines() if line.strip()))
        if len(values) > 100 or any(len(value) > 100 for value in values):
            raise ValueError(f"{label}: Maximal 100 Einträge mit höchstens 100 Zeichen sind erlaubt.")
        if domains:
            from pulse_moderation import valid_domain
            if any(not valid_domain(value) for value in values):
                raise ValueError(f"{label}: Bitte gültige Hostnamen wie example.com angeben, keine URLs oder Wildcards.")
        return values

    try:
        rules = sorted(set(form.getlist("automod_rules")) & {"spam", "mentions", "invites", "keywords", "domains"})
        events = sorted(set(form.getlist("antinuke_events")) & {
            "ban", "kick", "role_delete", "role_update", "channel_delete", "channel_update",
            "webhook_create", "webhook_delete", "webhook_update", "bot_add",
        })
        mention_limit = int(form.get("mention_limit", 5))
        action_limit = int(form.get("action_limit", 3))
        window_seconds = int(form.get("window_seconds", 10))
        if not 3 <= mention_limit <= 30:
            raise ValueError("Die Erwähnungsgrenze muss zwischen 3 und 30 liegen.")
        if not 2 <= action_limit <= 10:
            raise ValueError("Die Anti-Nuke-Schwelle muss zwischen 2 und 10 Aktionen liegen.")
        if not 5 <= window_seconds <= 60:
            raise ValueError("Das Anti-Nuke-Zeitfenster muss zwischen 5 und 60 Sekunden liegen.")
        alert_raw = str(form.get("alert_channel_id") or "").strip()
        alert_channel_id = int(alert_raw) if alert_raw.isdigit() else 0
        if alert_raw and not alert_channel_id:
            raise ValueError("Die Alarmkanal-ID muss eine positive Discord-ID sein.")
        if alert_channel_id and ctx.guild.get_channel(alert_channel_id) is None:
            raise ValueError("Der Alarmkanal wurde auf diesem Discord-Server nicht gefunden.")
        automod_enabled = bool(form.get("automod_enabled"))
        antinuke_enabled = bool(form.get("antinuke_enabled"))
        if automod_enabled and not rules:
            raise ValueError("Aktiviere mindestens eine AutoMod-Regel oder deaktiviere AutoMod.")
        if antinuke_enabled and not events:
            raise ValueError("Wähle mindestens ein Anti-Nuke-Ereignis oder deaktiviere Anti-Nuke.")
        automod = {
            "enabled": automod_enabled,
            "rules": rules,
            "mention_limit": mention_limit,
            "blocked_terms": parse_lines("blocked_terms", "Wortfilter"),
            "blocked_domains": parse_lines("blocked_domains", "Linkfilter", domains=True),
            "exempt_role_ids": parse_ids("automod_exempt_role_ids", "AutoMod-Ausnahmen"),
            "exempt_channel_ids": parse_ids("automod_exempt_channel_ids", "AutoMod-Ausnahmen"),
            "alert_channel_id": alert_channel_id,
        }
        antinuke = {
            "enabled": antinuke_enabled,
            "events": events,
            "action_limit": action_limit,
            "window_seconds": window_seconds,
            "trusted_role_ids": parse_ids("trusted_role_ids", "Vertrauensrollen"),
            "trusted_user_ids": parse_ids("trusted_user_ids", "Freigestellte Nutzer"),
            "alert_channel_id": alert_channel_id,
        }
    except (TypeError, ValueError) as exc:
        return ws.back("/admin/security", str(exc), False)

    # Compatibility form: it only knows the original fields – keep everything else set at /admin/security
    # (mode, response, escalation, …) instead of silently resetting it to the defaults.
    from pulse_moderation import normalize_antinuke, normalize_automod
    previous_automod = ctx.config.get("pulse_automod") if isinstance(ctx.config.get("pulse_automod"), dict) else {}
    previous_antinuke = ctx.config.get("pulse_antinuke") if isinstance(ctx.config.get("pulse_antinuke"), dict) else {}
    ctx.config["pulse_automod"] = normalize_automod({**previous_automod, **automod})
    if "profanity" in (previous_automod.get("rules") or []):  # the compatibility form cannot edit it – never switch it off silently
        ctx.config["pulse_automod"]["rules"] = sorted({*ctx.config["pulse_automod"]["rules"], "profanity"})
    ctx.config["pulse_antinuke"] = normalize_antinuke({**previous_antinuke, **antinuke})
    if isinstance(previous_antinuke.get("rules"), list):  # keep individual rules exactly as stored (also invalid ones)
        ctx.config["pulse_antinuke"]["rules"] = previous_antinuke["rules"]
    ctx.config["pulse_antinuke"]["revision"] = ctx.config["pulse_antinuke"]["revision"] + 1
    ws.save_json(ws.CONFIG_FILE, ctx.config)
    ws.log_audit(
        ctx.user.get("global_name") or ctx.user.get("username"),
        ctx.user["id"],
        "AutoMod/Anti-Nuke Konfiguration geändert",
        f"AutoMod={'aktiv' if automod_enabled else 'aus'} · Anti-Nuke={'aktiv' if antinuke_enabled else 'aus'}",
    )
    return ws.back("/admin/security", "AutoMod- und Anti-Nuke-Einstellungen gespeichert.")


# =============================================================
# ROUTE: EINSTELLUNGEN, RECHTE & AUDIT-LOG (nur Admins)
# =============================================================
@router.get("/settings", response_class=ws.HTMLResponse)
async def settings_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    guild, config = ctx.guild, ctx.config
    team_role_ids = config.get("team_role_ids", [])
    perms_cfg = config.get("permissions", {})
    weekly_goal = float(config.get("weekly_goal_hours", 3.0))

    role_boxes = "".join(f"""
        <label class="flex items-center gap-2 cursor-pointer text-xs py-1">
            <input type="checkbox" name="team_roles" value="{r.id}" {'checked' if r.id in team_role_ids else ''} class="rounded">
            <span class="font-semibold" style="color:{ws.role_hex(r)};">{ws.esc(r.name)}</span>
        </label>""" for r in sorted(guild.roles, key=lambda r: -r.position) if not r.is_default() and not r.managed)

    perm_cards = ""
    for rid in team_role_ids:
        role = guild.get_role(rid)
        if not role:
            continue
        rp = perms_cfg.get(str(rid), {"can_view_dashboard": True})
        def cb(name, label):
            return (f'<label class="flex items-center gap-2 cursor-pointer text-slate-700 dark:text-slate-300">'
                    f'<input type="checkbox" name="{name}" {"checked" if rp.get(name) else ""} class="rounded"><span>{label}</span></label>')
        perm_cards += f"""
        <div class="{ws.CARD} p-5 space-y-4">
            <div class="flex justify-between items-center border-b border-slate-100 dark:border-slate-800 pb-2.5">
                <span class="font-bold text-sm" style="color:{ws.role_hex(role)};">{ws.esc(role.name)}</span>
                <span class="text-[10px] text-slate-400 font-mono">ID: {role.id}</span>
            </div>
            <form action="/action" method="post" class="grid grid-cols-2 gap-3 text-xs">
                <input type="hidden" name="action" value="save_role_permissions"><input type="hidden" name="role_id" value="{role.id}">
                {cb('can_view_dashboard', 'Dashboard sehen')}{cb('can_warn', 'Verwarnen')}
                {cb('can_promote', 'Befördern/Degradieren/Kicken')}{cb('can_add_notes', 'Notizen erstellen')}
                {cb('can_manage_tickets', 'Tickets verwalten')}{cb('can_manage_applications', 'Bewerbungen verwalten')}
                {cb('can_manage_tasks', 'Aufgaben verwalten')}{cb('can_manage_training', 'Schulungen verwalten')}
                {cb('can_manage_wiki', 'Wiki verwalten')}{cb('can_view_analytics', 'Statistiken sehen')}
                <button class="col-span-2 mt-2 {ws.BTN} py-2.5">Rechte Speichern</button>
            </form>
        </div>"""

    # Interne Dashboard-Profile werden echten Discord-Teamrollen zugeordnet.
    dashboard_role_cfg = config.get("dashboard_roles", {})

    def dashboard_permission_boxes(profile_permissions, default_dashboard=False):
        return "".join(
            f'<label class="flex items-start gap-2 text-xs text-slate-700 dark:text-slate-300">'
            f'<input type="checkbox" name="{key}" {"checked" if (profile_permissions.get(key) or (default_dashboard and key == "can_view_dashboard")) else ""} class="rounded mt-0.5">'
            f'<span>{ws.esc(label)}</span></label>'
            for key, label in ws.DASHBOARD_PERMISSION_LABELS
        )

    def dashboard_discord_role_boxes(selected_role_ids):
        selected = {int(value) for value in selected_role_ids if str(value).isdigit()}
        role_items = []
        for rid in team_role_ids:
            role = guild.get_role(int(rid))
            if not role or role.is_default() or role.managed:
                continue
            role_items.append(
                f'<label class="flex items-start gap-2 text-xs text-slate-700 dark:text-slate-300">'
                f'<input type="checkbox" name="dashboard_discord_role_ids" value="{role.id}" '
                f'{"checked" if role.id in selected else ""} class="rounded mt-0.5">'
                f'<span><span class="font-semibold">{ws.esc(role.name)}</span> '
                f'<span class="text-slate-400">({role.id})</span></span></label>'
            )
        return "".join(role_items) or "<p class='text-xs text-slate-400'>Zuerst unter Team-Rollen mindestens eine Discord-Teamrolle konfigurieren.</p>"

    dashboard_role_cards = ""
    for dashboard_role_key, profile in sorted(dashboard_role_cfg.items(), key=lambda item: str(item[1].get("name", item[0]) if isinstance(item[1], dict) else item[0]).casefold()):
        if not isinstance(profile, dict):
            continue
        profile_permissions = profile.get("permissions", {})
        dashboard_role_name = str(profile.get("name") or dashboard_role_key)
        mapped_role_ids = profile.get("discord_role_ids", [])
        mapped_role_names = [
            guild.get_role(int(rid)).name
            for rid in mapped_role_ids
            if str(rid).isdigit() and guild.get_role(int(rid))
        ]
        dashboard_role_cards += f"""
        <div class="{ws.CARD} p-5 space-y-4">
            <form action="/action" method="post" class="space-y-3">
                <input type="hidden" name="action" value="save_dashboard_role">
                <input type="hidden" name="dashboard_role_id" value="{ws.esc(dashboard_role_key)}">
                <label class="block text-xs font-semibold">Name des digitalen Profils
                    <input required maxlength="40" name="dashboard_role_name" value="{ws.esc(dashboard_role_name)}" class="{ws.INPUT} w-full mt-1">
                </label>
                <div class="space-y-2">
                    <p class="text-xs font-bold">Discord-Teamrollen, die dieses Profil erhalten</p>
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{dashboard_discord_role_boxes(mapped_role_ids)}</div>
                </div>
                <div class="space-y-2">
                    <p class="text-xs font-bold">Dashboard-Berechtigungen</p>
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{dashboard_permission_boxes(profile_permissions)}</div>
                </div>
                <button class="{ws.BTN} w-full py-2.5">Profil & Zuordnung speichern</button>
            </form>
            <p class="text-[11px] text-slate-500">Aktuell zugeordnet: {ws.esc(", ".join(mapped_role_names) if mapped_role_names else "Keine Discord-Teamrolle")}</p>
            <form action="/action" method="post" onsubmit="return confirm('Dieses digitale Dashboard-Profil wirklich löschen?')">
                <input type="hidden" name="action" value="delete_dashboard_role">
                <input type="hidden" name="dashboard_role_id" value="{ws.esc(dashboard_role_key)}">
                <button class="w-full rounded-xl border border-rose-300 dark:border-rose-900 text-rose-600 dark:text-rose-400 px-3 py-2 text-xs font-semibold">Digitales Profil löschen</button>
            </form>
        </div>"""

    dashboard_new_role_form = f"""
    <div class="{ws.CARD} p-5 space-y-4">
        <h3 class="font-bold text-sm">➕ Neues digitales Dashboard-Profil</h3>
        <form action="/action" method="post" class="space-y-3">
            <input type="hidden" name="action" value="save_dashboard_role">
            <label class="block text-xs font-semibold">Profilname
                <input required maxlength="40" name="dashboard_role_name" placeholder="z. B. Support, Personalverwaltung, Leitung" class="{ws.INPUT} w-full mt-1">
            </label>
            <div class="space-y-2">
                <p class="text-xs font-bold">Zugeordnete Discord-Teamrollen</p>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{dashboard_discord_role_boxes([])}</div>
            </div>
            <div class="space-y-2">
                <p class="text-xs font-bold">Dashboard-Berechtigungen</p>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">{dashboard_permission_boxes({}, default_dashboard=True)}</div>
            </div>
            <p class="text-[11px] text-slate-500">Speichern legt eine digitale Rolle in Pulse an. Es wird keine neue Discord-Rolle erstellt oder verändert.</p>
            <button class="{ws.BTN} w-full py-2.5">Digitales Profil erstellen</button>
        </form>
    </div>"""

    dashboard_role_section = f"""
    <section class="{ws.CARD} p-6 space-y-5">
        <div>
            <h2 class="text-lg font-bold text-slate-900 dark:text-white">🧩 Digitale Dashboard-Rollen</h2>
            <p class="text-xs text-slate-500 mt-1">Diese Rollen existieren nur in Pulse. Du erstellst ein Profil, wählst seine Rechte und ordnest ihm eine oder mehrere bereits konfigurierte Discord-Teamrollen zu. Alle Mitglieder dieser Discord-Rollen erhalten das Profil automatisch. Discord-Rollen, Serverrechte und Rollenhierarchie werden nicht verändert.</p>
        </div>
        {dashboard_new_role_form}
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">{dashboard_role_cards or "<p class='text-xs text-slate-400 italic'>Noch keine digitalen Dashboard-Profile angelegt.</p>"}</div>
    </section>"""

    audit = ws.load_json(ws.AUDIT_FILE, [])
    audit_html = "".join(f"""
        <div class="audit-row bg-slate-50 dark:bg-[#0b0e14] border border-slate-200 dark:border-slate-800 rounded-xl p-3 text-xs flex flex-col sm:flex-row sm:justify-between sm:items-center gap-1" data-search="{ws.esc((str(e.get('actor')) + ' ' + str(e.get('action')) + ' ' + str(e.get('details'))).lower())}">
            <div class="break-words"><span class="font-bold text-slate-900 dark:text-white">{ws.esc(e.get('actor'))}</span>
                <span class="text-indigo-600 dark:text-indigo-400 font-semibold px-2">[{ws.esc(e.get('action'))}]</span>
                <span class="text-slate-600 dark:text-slate-300">{ws.esc(e.get('details'))}</span></div>
            <span class="text-[10px] text-slate-400 font-mono shrink-0">{ws.esc(e.get('timestamp'))}</span>
        </div>""" for e in reversed(audit[-100:]))

    head = """<script>function filterAudit(){const q=document.getElementById('auditSearch').value.toLowerCase();
        document.querySelectorAll('.audit-row').forEach(r=>r.style.display=r.dataset.search.includes(q)?'':'none');}</script>"""
    body = f"""
    <h1 class="text-2xl font-bold text-slate-900 dark:text-white mb-2">Einstellungen & Panel-Audit-Log</h1>
    <p class="text-xs text-slate-500 dark:text-slate-400 mb-6">Server-ID: <code class="text-indigo-600 dark:text-indigo-400 font-mono">{ws.GUILD_ID}</code></p>
    <div class="space-y-8">
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div class="{ws.CARD} p-6 space-y-3">
                <h2 class="text-base font-bold text-slate-900 dark:text-white">🎯 Wochenziel</h2>
                <form action="/action" method="post" class="flex gap-2 items-center text-xs">
                    <input type="hidden" name="action" value="set_weekly_goal">
                    <input type="number" step="0.5" min="0.5" max="100" name="weekly_goal" aria-label="Wochenziel in Stunden" value="{weekly_goal:g}" class="{ws.INPUT} w-28"> <span>Stunden pro Woche</span>
                    <button class="{ws.BTN} px-4 py-3">Speichern</button>
                </form>
            </div>
            <div class="{ws.CARD} p-6 space-y-3">
                <h2 class="text-base font-bold text-slate-900 dark:text-white">👥 Team-Rollen</h2>
                <p class="text-[11px] text-slate-500">Die Reihenfolge der Beförderungen richtet sich nach der Rollen-Position im Server (niedrig → hoch).</p>
                <form action="/action" method="post" class="space-y-2">
                    <input type="hidden" name="action" value="save_team_roles">
                    <div class="max-h-48 overflow-y-auto grid grid-cols-1 sm:grid-cols-2">{role_boxes}</div>
                    <button class="{ws.BTN} px-4 py-2.5 text-xs">Team-Rollen speichern</button>
                </form>
            </div>
        </div>
        <div>
            <h2 class="text-lg font-bold text-slate-900 dark:text-white mb-1">Rollen-Berechtigungen</h2>
            <p class="text-[11px] text-slate-500 mb-4">Admins/Server-Owner haben immer alle Rechte. Neue Team-Rollen dürfen standardmäßig nur das Dashboard sehen.</p>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">{perm_cards or "<p class='text-xs text-slate-400 italic'>Keine Team-Rollen konfiguriert.</p>"}</div>
        </div>
        {dashboard_role_section}
        <div class="{ws.CARD} p-6 space-y-4">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <h2 class="text-lg font-bold text-slate-900 dark:text-white">📜 Panel-Audit-Log (letzte 100)</h2>
                <input type="text" id="auditSearch" oninput="filterAudit()" placeholder="🔎 Filtern..." class="bg-slate-50 dark:bg-[#0b0e14] border border-slate-200 dark:border-slate-700 rounded-xl px-3 py-2 text-xs w-full sm:w-56">
            </div>
            <div class="space-y-2 max-h-96 overflow-y-auto pr-1">{audit_html or "<p class='text-xs text-slate-400 italic'>Keine Audit-Einträge vorhanden.</p>"}</div>
        </div>
    </div>"""
    return ws.render_page("Einstellungen & Rechte", ctx, "settings", body, head)



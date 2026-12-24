"""Settings routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    PERMISSION_LABELS,
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(apply_recommended_role_profiles, cctx, clear_all_role_permissions, e, legacy_recommended_role_profile, pill, recommended_role_profile, ws):
    async def settings_v5(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        roles=[r for r in c.guild.roles if not r.is_default() and not r.managed]
        role_ids=c.config.get('team_role_ids',[])
        profile_notice=""
        try:
            profile_version=int(c.config.get("permissions_profile_version", 0) or 0)
        except (TypeError, ValueError):
            profile_version=0
        if profile_version < 3:
            disabled_count=clear_all_role_permissions(c)
            profile_version=3
            profile_notice=f'<section class="pulse-alert mb-5"><strong>🛑 Sicherheitsreset abgeschlossen.</strong><div class="text-slate-400 mt-1">Alle Pulse-Rollenrechte wurden für {disabled_count} Rollen deaktiviert. Serverinhaber und echte Discord-Administratoren behalten den technischen Adminzugriff. Teamdaten und andere Einstellungen wurden nicht verändert.</div></section>'
        elif role_ids and profile_version < 1:
            initialized=apply_recommended_role_profiles(c)
            profile_notice=f'<section class="pulse-alert mb-5"><strong>🔐 Empfohlene Standardrechte wurden gesetzt.</strong><div class="text-slate-400 mt-1">Die Standardprofile sind aktiv. PK erhält mehr Rechte als Teamleitung; Support bekommt keine Kicks, Bans oder BOLO-Einträge. Bitte prüfe die Karten unten.</div></section>'
        elif role_ids and profile_version < 2:
            permission_map=c.config.setdefault('permissions',{})
            keys=tuple(dict.fromkeys((*ws.PERM_KEYS,*pro.EXTRA_PERMS)))
            migrated=0
            preserved=0
            for raw_id in role_ids:
                try: role_id=int(raw_id)
                except (TypeError,ValueError): continue
                role=c.guild.get_role(role_id)
                if not role: continue
                current=permission_map.get(str(role_id),{})
                normalized={key:bool(current.get(key)) for key in keys}
                legacy=legacy_recommended_role_profile(role)
                if normalized == legacy:
                    updated=recommended_role_profile(role)
                    if updated != normalized:
                        permission_map[str(role_id)]=updated
                        migrated += 1
                else:
                    # Preserve role settings manually changed by an administrator.
                    preserved += 1
            c.config["permissions_profile_version"]=2
            ws.save_json(ws.CONFIG_FILE,c.config)
            if migrated or preserved:
                profile_notice=f'<section class="pulse-alert mb-5"><strong>🔐 Rollen-Hierarchie korrigiert.</strong><div class="text-slate-400 mt-1">{migrated} unveränderte Standardprofile wurden aktualisiert; {preserved} manuell angepasste Profile blieben erhalten. PK liegt jetzt über Teamleitung.</div></section>'
        cfg=c.config.get('permissions',{})
        permission_labels=pro.PERMISSION_LABELS
        permission_fields=[(key,permission_labels.get(key,key.replace('can_','').replace('_',' ').title())) for key in (*ws.PERM_KEYS,*pro.EXTRA_PERMS)]
        cards=[]
        for rid in role_ids:
            role=c.guild.get_role(rid)
            if not role: continue
            rp=cfg.get(str(rid),{})
            fields=''.join(f'<label class="flex items-center gap-2 text-[11px] p-2 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800/50"><input type="checkbox" name="{k}" {"checked" if rp.get(k) else ""}><span>{e(label)}</span></label>' for k,label in permission_fields)
            cards.append(f'<section class="pulse-card"><div class="pulse-card-h"><div class="pulse-section-title" style="color:#{role.color.value:06x}">{e(role.name)}</div><span class="text-[9px] text-slate-400 font-mono">{rid}</span></div><div class="pulse-card-b"><form action="/settings/pro-save" method="post"><input type="hidden" name="role_id" value="{rid}"><div class="grid grid-cols-2 gap-1">{fields}</div><button class="pulse-btn primary mt-3 w-full">Rechte speichern</button></form></div></section>')
        warn_ids=ws.get_warn_role_ids(c.config)
        warn_rows=[]
        for level in range(1,6):
            role=c.guild.get_role(warn_ids[level])
            status=pill("OK","good") if role else pill("NICHT GEFUNDEN","bad")
            warn_rows.append(f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">Warn {level} · {e(role.name if role else "Nicht gefunden")}</div><div class="pulse-row-meta">Feste ID {warn_ids[level]}</div></div>{status}</div>')
        # Fünf Warnstufen sind serverweit verbindlich und werden nicht mehr durch Legacy-Konfiguration ersetzt.
        warn_role_card=f'''<section class="pulse-card mt-5"><div class="pulse-card-h"><div><div class="pulse-section-title">⚠ Warn-Rollen 1–5</div><div class="pulse-section-sub">Die fünf Discord-Warnrollen sind fest für Pulse hinterlegt und werden automatisch auf die aktive Warnstufe synchronisiert.</div></div></div><div class="pulse-card-b">{"".join(warn_rows)}<form action="/settings/pro-warn-roles" method="post" class="mt-3"><button class="pulse-btn primary w-full">↻ Fünf Warnrollen prüfen & synchronisieren</button></form></div></section>'''
        team_boxes=''.join(f'<label class="flex items-center gap-2 p-2 rounded-lg text-xs"><input type="checkbox" name="team_roles" value="{r.id}" {"checked" if r.id in role_ids else ""}><span style="color:#{r.color.value:06x}">{e(r.name)}</span></label>' for r in sorted(roles,key=lambda r:-r.position))

        # Role-based nickname prefixes are independent from Pulse's dashboard permission roles.
        nickname_prefix_cfg = c.config.get("role_nickname_prefixes", {})
        if not isinstance(nickname_prefix_cfg, dict):
            nickname_prefix_cfg = {}
        roles_by_id = {role.id: role for role in roles}
        valid_prefix_items = []
        for raw_role_id, raw_prefix in nickname_prefix_cfg.items():
            try:
                parsed_role_id = int(raw_role_id)
            except (TypeError, ValueError):
                continue
            valid_prefix_items.append((parsed_role_id, str(raw_prefix or "").strip()))
        configured_prefix_ids = {role_id for role_id, _ in valid_prefix_items}
        nickname_prefix_cards = []
        for role_id, prefix_value in sorted(
            valid_prefix_items,
            key=lambda item: (-(roles_by_id[item[0]].position if item[0] in roles_by_id else -1), item[0]),
        ):
            prefix_role = roles_by_id.get(role_id)
            prefix_role_name = prefix_role.name if prefix_role else "Discord-Rolle nicht gefunden"
            nickname_prefix_cards.append(
                f'<section class="pulse-card"><div class="pulse-card-h"><div>'
                f'<div class="pulse-section-title">{e(prefix_role_name)}</div>'
                f'<div class="pulse-section-sub">Rollen-ID: {role_id}</div></div>'
                f'<span class="text-[9px] text-slate-400">Aktiv</span></div>'
                f'<div class="pulse-card-b space-y-3">'
                f'<form action="/settings/nickname-prefix/save" method="post" class="space-y-3">'
                f'<input type="hidden" name="nickname_prefix_role_id" value="{role_id}">'
                f'<label class="block text-xs font-bold">Namenspräfix'
                f'<input required maxlength="24" name="nickname_prefix_value" value="{e(prefix_value)}" '
                f'placeholder="z. B. Bürger ✗" class="pulse-input mt-2"></label>'
                f'<p class="pulse-section-sub">Ergebnis: <strong>{e(prefix_value)} Name</strong></p>'
                f'<button class="pulse-btn primary w-full">Präfix speichern</button></form>'
                f'<form action="/settings/nickname-prefix/delete" method="post" '
                f'onsubmit="return confirm(\'Dieses Rollenpräfix wirklich entfernen? Betroffene Nicknames werden bei der nächsten Synchronisierung zurückgesetzt.\')">'
                f'<input type="hidden" name="nickname_prefix_role_id" value="{role_id}">'
                f'<button class="pulse-btn bad w-full">Präfix entfernen</button></form>'
                f'</div></section>'
            )
        prefix_role_options = ''.join(
            f'<option value="{role.id}">{e(role.name)} · {role.id}</option>'
            for role in sorted(roles, key=lambda role: (-role.position, role.name.casefold()))
            if role.id not in configured_prefix_ids
        )
        default_prefix_value = str(c.config.get("nickname_default_prefix", "Bürger ✗") or "").strip()
        nickname_default_section = (
            f'<section class="pulse-card"><div class="pulse-card-h"><div>'
            f'<div class="pulse-section-title">👤 Standardpräfix für neue und normale Mitglieder</div>'
            f'<div class="pulse-section-sub">Voreinstellung: Bürger ✗</div></div></div><div class="pulse-card-b">'
            f'<form action="/settings/nickname-prefix/default" method="post" class="space-y-3">'
            f'<label class="block text-xs font-bold">Standardpräfix'
            f'<input maxlength="24" name="nickname_default_prefix" value="{e(default_prefix_value)}" '
            f'placeholder="Bürger ✗" class="pulse-input mt-2"></label>'
            f'<p class="pulse-section-sub">Dieser Präfix wird bei jedem Beitritt verwendet, solange keine zugeordnete Discord-Rolle einen eigenen Präfix vorgibt. '
            f'Für keinen Standardpräfix das Feld leer lassen. Ein leerer Wert deaktiviert nur den Standard, nicht deine Rollenregeln.</p>'
            f'<button class="pulse-btn primary w-full">Standardpräfix speichern</button></form>'
            f'</div></section>'
        )
        nickname_prefix_section = (
            f'<section class="pulse-card mt-5"><div class="pulse-card-h"><div>'
            f'<div class="pulse-section-title">🏷️ Automatische Rollen-Namenspräfixe</div>'
            f'<div class="pulse-section-sub">Beispiele: „Bürger ✗ Name“ oder „VIP ✗ Name“.</div>'
            f'</div></div><div class="pulse-card-b space-y-4">'
            f'<div class="pulse-alert"><strong>Automatisch bei Beitritt, Rollenwechsel und Bot-Start</strong>'
            f'<div class="text-slate-400 mt-1">Wähle jede Discord-Rolle und lege den Text vor dem Namen fest. '
            f'Wenn ein Mitglied mehrere konfigurierte Rollen hat, gewinnt die in Discord höher positionierte Rolle. '
            f'Entfernt man alle zugeordneten Rollen, versucht Pulse den vorherigen Nickname wiederherzustellen. '
            f'Bestehende Mitglieder werden beim Bot-Start nachgezogen; Änderungen an Präfixregeln starten ebenfalls eine Synchronisierung. '
            f'Der Standardpräfix „Bürger ✗“ greift, solange keine Rollenregel passt. '
            f'Discord erlaubt maximal 32 Zeichen für Nicknames; lange Namen können deshalb gekürzt werden.</div></div>'
            f'{nickname_default_section}'
            f'<form action="/settings/nickname-prefix/sync" method="post" '
            f'onsubmit="return confirm(\'Die Namenspräfixe für bereits vorhandene Mitglieder im aktuell geladenen Server-Cache anwenden? Nicknames können geändert oder zurückgesetzt werden.\')">'
            f'<button class="pulse-btn ghost">↻ Bestehende Mitglieder synchronisieren</button></form>'
            f'<section class="pulse-card"><div class="pulse-card-h"><div>'
            f'<div class="pulse-section-title">➕ Präfix für eine Rolle hinzufügen</div>'
            f'<div class="pulse-section-sub">Es können auch Rollen außerhalb der Pulse-Teamrollen ausgewählt werden.</div>'
            f'</div></div><div class="pulse-card-b">'
            f'<form action="/settings/nickname-prefix/save" method="post" class="space-y-3">'
            f'<label class="block text-xs font-bold">Discord-Rolle'
            f'<select required name="nickname_prefix_role_id" class="pulse-input mt-2">'
            f'<option value="">Rolle auswählen …</option>{prefix_role_options}</select></label>'
            f'<label class="block text-xs font-bold">Präfix vor dem Namen'
            f'<input required maxlength="24" name="nickname_prefix_value" placeholder="z. B. Bürger ✗ oder VIP ✗" class="pulse-input mt-2"></label>'
            f'<button class="pulse-btn primary w-full">Rollenpräfix hinzufügen</button></form>'
            f'</div></section>'
            f'<div class="grid md:grid-cols-2 gap-4">{"".join(nickname_prefix_cards) or "<div class=\'pulse-empty\'>Noch keine Rollenpräfixe eingerichtet.</div>"}</div>'
            f'</div></section>'
        )


        # Digitale Zwischenrollen sind interne Pulse-Profile, die einer oder mehreren
        # konfigurierten Discord-Teamrollen zugewiesen werden.
        dashboard_role_cfg = c.config.get("dashboard_roles", {})
        configured_roles = []
        for raw_role_id in role_ids:
            try:
                role = c.guild.get_role(int(raw_role_id))
            except (TypeError, ValueError):
                role = None
            if role and not role.managed and not role.is_default():
                configured_roles.append(role)
        dashboard_role_cards = []
        for profile_key, profile in sorted(
            dashboard_role_cfg.items(),
            key=lambda item: str(item[1].get("name", item[0]) if isinstance(item[1], dict) else item[0]).casefold(),
        ):
            if not isinstance(profile, dict):
                continue
            profile_permissions = profile.get("permissions", {})
            selected_role_ids = {int(value) for value in profile.get("discord_role_ids", []) if str(value).isdigit()}
            selected_names = [role.name for role in configured_roles if role.id in selected_role_ids]
            role_checkboxes = ''.join(
                f'<label class="flex items-start gap-2 p-2 rounded-lg text-[11px] bg-slate-50 dark:bg-slate-900/40">'
                f'<input type="checkbox" name="dashboard_discord_roles" value="{role.id}" {"checked" if role.id in selected_role_ids else ""}>'
                f'<span>{e(role.name)}<span class="block text-slate-400 font-mono">{role.id}</span></span></label>'
                for role in configured_roles
            )
            profile_fields = ''.join(
                f'<label class="flex items-center gap-2 text-[11px] p-2 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800/50">'
                f'<input type="checkbox" name="{key}" value="1" {"checked" if profile_permissions.get(key) else ""}>'
                f'<span>{e(label)}</span></label>'
                for key, label in permission_fields
            )
            dashboard_role_cards.append(
                f'<section class="pulse-card"><div class="pulse-card-h"><div>'
                f'<div class="pulse-section-title">{e(profile.get("name") or profile_key)}</div>'
                f'<div class="pulse-section-sub">Digitale Zwischenrolle · {len(selected_names)} Discord-Teamrolle(n) zugeordnet</div>'
                f'</div><span class="text-[9px] text-slate-400 font-mono">{e(profile_key)}</span></div>'
                f'<div class="pulse-card-b space-y-4">'
                f'<form action="/settings/dashboard-profile/save" method="post" class="space-y-4">'
                f'<input type="hidden" name="dashboard_profile_id" value="{e(profile_key)}">'
                f'<label class="block text-xs font-bold">Name der digitalen Rolle'
                f'<input required maxlength="40" name="dashboard_profile_name" value="{e(profile.get("name") or profile_key)}" class="pulse-input mt-2"></label>'
                f'<div><div class="pulse-section-title mb-2">Discord-Teamrollen zuordnen</div>'
                f'<p class="pulse-section-sub mb-2">Alle Mitglieder dieser Discord-Rollen erhalten das ausgewählte Rechteprofil automatisch.</p>'
                f'<div class="grid sm:grid-cols-2 gap-2 max-h-64 overflow-y-auto">{role_checkboxes or "<p class=\'pulse-section-sub\'>Bitte zuerst oben unter Teamrollen Discord-Rollen auswählen und speichern.</p>"}</div></div>'
                f'<div><div class="pulse-section-title mb-2">Berechtigungen dieser digitalen Rolle</div>'
                f'<div class="grid sm:grid-cols-2 gap-1">{profile_fields}</div></div>'
                f'<button class="pulse-btn primary w-full">Digitale Rolle speichern</button></form>'
                f'<form action="/settings/dashboard-profile/delete" method="post" onsubmit="return confirm(\'Digitale Zwischenrolle und ihre Rechte-Zuordnung wirklich löschen?\')">'
                f'<input type="hidden" name="dashboard_profile_id" value="{e(profile_key)}">'
                f'<button class="pulse-btn bad w-full">Digitale Rolle löschen</button></form>'
                f'<div class="pulse-section-sub">Zugeordnet: {e(", ".join(selected_names) if selected_names else "Keine Discord-Teamrolle")}</div>'
                f'</div></section>'
            )

        new_profile_role_checkboxes = ''.join(
            f'<label class="flex items-start gap-2 p-2 rounded-lg text-[11px] bg-slate-50 dark:bg-slate-900/40">'
            f'<input type="checkbox" name="dashboard_discord_roles" value="{role.id}">'
            f'<span>{e(role.name)}<span class="block text-slate-400 font-mono">{role.id}</span></span></label>'
            for role in configured_roles
        )
        new_profile_fields = ''.join(
            f'<label class="flex items-center gap-2 text-[11px] p-2 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800/50">'
            f'<input type="checkbox" name="{key}" value="1" {"checked" if key == "can_view_dashboard" else ""}>'
            f'<span>{e(label)}</span></label>'
            for key, label in permission_fields
        )
        dashboard_roles_section = (
            f'<section class="mt-5 space-y-4"><div><div class="pulse-section-title">🔗 Digitale Zwischenrollen</div>'
            f'<div class="pulse-section-sub mt-1">Erstelle interne Rollenprofile wie bei GalaxyBot, konfiguriere deren Rechte und weise sie direkt vorhandenen Discord-Teamrollen zu.</div></div>'
            f'<div class="pulse-alert"><strong>Nur im Dashboard</strong><div class="text-slate-400 mt-1">Diese Zwischenrollen existieren ausschließlich in Pulse. Alle Mitglieder der zugeordneten Discord-Teamrollen erhalten die Rechte automatisch. Discord-Rollen und Serverrechte werden nicht verändert; du musst identische Rechte nicht mehr an jeder Discord-Rolle einzeln setzen.</div></div>'
            f'<section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">➕ Digitale Zwischenrolle erstellen</div>'
            f'<div class="pulse-section-sub">Name, Rechte und Ziel-Teamrollen in einem Schritt festlegen.</div></div></div><div class="pulse-card-b">'
            f'<form action="/settings/dashboard-profile/save" method="post" class="space-y-4">'
            f'<label class="block text-xs font-bold">Name der digitalen Rolle<input required maxlength="40" name="dashboard_profile_name" placeholder="z. B. Support-Rechte, Personalverwaltung" class="pulse-input mt-2"></label>'
            f'<div><div class="pulse-section-title mb-2">Discord-Teamrollen zuordnen</div><div class="grid sm:grid-cols-2 gap-2 max-h-64 overflow-y-auto">{new_profile_role_checkboxes or "<p class=\'pulse-section-sub\'>Bitte zuerst oben unter Teamrollen mindestens eine Discord-Rolle auswählen und speichern.</p>"}</div></div>'
            f'<div><div class="pulse-section-title mb-2">Berechtigungen auswählen</div><div class="grid sm:grid-cols-2 gap-1">{new_profile_fields}</div></div>'
            f'<button class="pulse-btn primary w-full">Digitale Zwischenrolle erstellen</button></form></div></section>'
            f'<div class="grid md:grid-cols-2 gap-4">{"".join(dashboard_role_cards) or "<div class=\'pulse-empty\'>Noch keine digitalen Zwischenrollen erstellt.</div>"}</div></section>'
        )
        audit=''.join(f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(a.get("actor"))} · {e(a.get("action"))}</div><div class="pulse-row-meta">{e(a.get("details"))}</div></div><div class="pulse-row-meta">{e(a.get("timestamp"))}</div></div>' for a in reversed(ws.load_json(ws.AUDIT_FILE,[])[-120:]))
        if c.config.get("all_role_permissions_disabled"):
            presets_action = '<div class="pulse-alert"><strong>🛑 Standardprofile gesperrt</strong><div class="text-slate-400 mt-1">Der globale Rechte-Reset ist aktiv. Es werden keine automatischen Standardrechte vergeben. Rechte können nur pro Rolle ausdrücklich in den einzelnen Rechtekarten gesetzt werden.</div></div>'
        else:
            presets_action = "<form action=\"/settings/pro-presets\" method=\"post\" onsubmit=\"return confirm('Empfohlene Profile für ALLE ausgewählten Teamrollen anwenden? Manuell konfigurierte Rechte werden überschrieben.');\"><button class=\"pulse-btn primary\">Empfohlene Profile erneut anwenden</button></form>"

        body=f'''<div class="pulse-topbar"><div><div class="pulse-section-title">⚙ Einstellungen</div><div class="pulse-section-sub">Teamrollen, Berechtigungen und Audit.</div></div></div>{profile_notice}<section class="pulse-card mb-5"><div class="pulse-card-b flex flex-col gap-4"><div class="flex flex-col md:flex-row md:items-center justify-between gap-3"><div><div class="pulse-section-title">🔐 Empfohlene Rechteprofile</div><div class="pulse-section-sub">Ordnet allen aktuell ausgewählten Teamrollen neue Standardrechte anhand ihres Discord-Rollennamens zu. Bereits manuell gesetzte Rechte werden dabei überschrieben.</div></div>{presets_action}</div><div class="pulse-alert"><strong>🛑 Alle Rollenrechte entziehen</strong><div class="text-slate-400 mt-1">Setzt jede gespeicherte Rollenberechtigung in Pulse auf „aus“ – einschließlich aller aktuell ausgewählten Teamrollen. Die Teamrollenauswahl und andere Einstellungen bleiben erhalten. Serverinhaber und echte Discord-Administratoren behalten den technischen Adminzugriff.</div><form action="/settings/pro-clear-all" method="post" onsubmit="return confirm('Wirklich ALLE Pulse-Berechtigungen für sämtliche Rollen deaktivieren? Nur Serverinhaber und echte Discord-Administratoren behalten Adminzugriff.');" class="mt-3"><button class="pulse-btn bad">Alle Rollenrechte entziehen</button></form></div></div></section><div class="pulse-two"><section class="pulse-card"><div class="pulse-card-h"><div class="pulse-section-title">👥 Teamrollen</div></div><div class="pulse-card-b"><form action="/settings/pro-roles" method="post"><div class="grid sm:grid-cols-2">{team_boxes}</div><button class="pulse-btn primary mt-3">Teamrollen speichern</button></form></div></section><section class="pulse-card"><div class="pulse-card-h"><div class="pulse-section-title">🎯 Wochenziel</div></div><div class="pulse-card-b"><form action="/settings/pro-goal" method="post" class="flex gap-2"><input class="pulse-input" type="number" min="0.5" max="100" step="0.5" name="weekly_goal" aria-label="Wochenziel in Stunden" value="{float(c.config.get('weekly_goal_hours',3.0)):g}"><button class="pulse-btn primary">Speichern</button></form></div></section></div>{dashboard_roles_section}{nickname_prefix_section}<div class="grid md:grid-cols-2 gap-4 mt-5">{"".join(cards)}</div>{warn_role_card}<section class="pulse-card mt-5"><div class="pulse-card-h"><div class="pulse-section-title">📜 Audit-Log</div></div><div class="pulse-card-b space-y-2 max-h-[520px] overflow-auto">{audit or '<div class="pulse-empty">Keine Audit-Einträge.</div>'}</div></section>'''
        return pro.render_pro_page(ws,'Einstellungen',c,'settings',body)

    async def settings_dashboard_profile_save(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        form=await request.form()
        name=str(form.get("dashboard_profile_name") or "").strip()[:40]
        profile_key=str(form.get("dashboard_profile_id") or "").strip()
        if not name:
            return ws.back('/settings','Bitte gib einen Namen für die digitale Zwischenrolle an.',False)

        profiles=c.config.setdefault("dashboard_roles",{})
        if profile_key and profile_key not in profiles:
            return ws.back('/settings','Diese digitale Zwischenrolle wurde nicht gefunden. Bitte lade die Einstellungen neu.',False)
        if any(
            str(key)!=profile_key and isinstance(value,dict)
            and str(value.get("name","")).casefold()==name.casefold()
            for key,value in profiles.items()
        ):
            return ws.back('/settings','Eine digitale Zwischenrolle mit diesem Namen existiert bereits.',False)
        if not profile_key:
            if len(profiles)>=50:
                return ws.back('/settings','Es können maximal 50 digitale Zwischenrollen angelegt werden.',False)
            profile_key=f"dash_{pro.uuid.uuid4().hex[:10]}"

        allowed_ids={int(value) for value in c.config.get("team_role_ids",[]) if str(value).isdigit()}
        selected_ids=set()
        for raw in form.getlist("dashboard_discord_roles"):
            try:
                selected_ids.add(int(raw))
            except (TypeError,ValueError):
                continue
        if selected_ids-allowed_ids:
            return ws.back('/settings','Es dürfen nur unter Teamrollen ausgewählte Discord-Rollen zugeordnet werden.',False)
        valid_roles=[]
        for rid in sorted(selected_ids):
            role=c.guild.get_role(rid)
            if not role or role.managed or role.is_default():
                return ws.back('/settings','Mindestens eine ausgewählte Discord-Teamrolle ist ungültig. Bitte lade die Seite neu.',False)
            valid_roles.append(rid)

        permission_keys=tuple(dict.fromkeys((*ws.PERM_KEYS,*pro.EXTRA_PERMS)))
        permissions={key:bool(form.get(key)) for key in permission_keys}
        profiles[profile_key]={
            "name":name,
            "permissions":permissions,
            "discord_role_ids":valid_roles,
        }
        ws.save_json(ws.CONFIG_FILE,c.config)
        mapped_names=", ".join(c.guild.get_role(rid).name for rid in valid_roles) or "keine Teamrolle"
        enabled=", ".join(PERMISSION_LABELS.get(key,key) for key in permission_keys if permissions.get(key)) or "keine Rechte"  # was an undefined name (A-07)
        ws.log_audit(
            c.user.get('global_name') or c.user.get('username'),c.user['id'],
            "Digitale Zwischenrolle gespeichert",
            f"{name} ({profile_key}) · Discord-Rollen: {mapped_names} · Rechte: {enabled}",
        )
        return ws.back('/settings',f'Digitale Zwischenrolle „{name}“ gespeichert.')

    async def settings_dashboard_profile_delete(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        form=await request.form()
        profile_key=str(form.get("dashboard_profile_id") or "").strip()
        profiles=c.config.setdefault("dashboard_roles",{})
        profile=profiles.get(profile_key)
        if not isinstance(profile,dict):
            return ws.back('/settings','Diese digitale Zwischenrolle wurde nicht gefunden.',False)
        profile_name=str(profile.get("name") or profile_key)
        del profiles[profile_key]
        ws.save_json(ws.CONFIG_FILE,c.config)
        ws.log_audit(
            c.user.get('global_name') or c.user.get('username'),c.user['id'],
            "Digitale Zwischenrolle gelöscht",f"{profile_name} ({profile_key})",
        )
        return ws.back('/settings',f'Digitale Zwischenrolle „{profile_name}“ wurde gelöscht.')

    async def settings_nickname_prefix_save(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        form=await request.form()
        try:
            role_id=int(str(form.get("nickname_prefix_role_id") or "").strip())
        except (TypeError,ValueError):
            return ws.back('/settings','Bitte wähle eine gültige Discord-Rolle aus.',False)
        role=c.guild.get_role(role_id)
        if not role or role.is_default() or role.managed:
            return ws.back('/settings','Diese Discord-Rolle ist ungültig oder wird von einer Integration verwaltet.',False)
        try:
            prefix=pro.normalize_role_prefix(form.get("nickname_prefix_value"))
        except ValueError as exc:
            return ws.back('/settings',str(exc),False)

        prefix_map=c.config.setdefault("role_nickname_prefixes",{})
        if not isinstance(prefix_map,dict):
            prefix_map={}
            c.config["role_nickname_prefixes"]=prefix_map
        if str(role_id) not in prefix_map and len(prefix_map)>=150:
            return ws.back('/settings','Es können maximal 150 Rollen-Namenspräfixe konfiguriert werden.',False)
        prefix_map[str(role_id)]=prefix
        ws.save_json(ws.CONFIG_FILE,c.config)
        ws.log_audit(
            c.user.get('global_name') or c.user.get('username'),c.user['id'],
            "Rollen-Namenspräfix gespeichert",f"{role.name} ({role_id}) → {prefix}",
        )
        bot=getattr(request.app.state,"bot",None)
        prefix_cog=bot.get_cog("RoleNicknamePrefixes") if bot else None
        if prefix_cog:
            prefix_cog.start_sync_existing_members(queue_if_running=True)
        return ws.back('/settings',f'Namenspräfix „{prefix}“ für „{role.name}“ gespeichert. Bestehende Mitglieder werden mit synchronisiert.')

    async def settings_nickname_prefix_default(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        form=await request.form()
        raw_prefix=str(form.get("nickname_default_prefix") or "").strip()
        if raw_prefix:
            try:
                prefix=pro.normalize_role_prefix(raw_prefix)
            except ValueError as exc:
                return ws.back('/settings',str(exc),False)
        else:
            prefix=""
        c.config["nickname_default_prefix"]=prefix
        ws.save_json(ws.CONFIG_FILE,c.config)
        ws.log_audit(
            c.user.get('global_name') or c.user.get('username'),c.user['id'],
            "Standard-Namenspräfix gespeichert",
            f"{prefix or 'deaktiviert'} · gilt als Fallback für Mitglieder ohne Rollenpräfix",
        )
        bot=getattr(request.app.state,"bot",None)
        prefix_cog=bot.get_cog("RoleNicknamePrefixes") if bot else None
        if prefix_cog:
            prefix_cog.start_sync_existing_members(queue_if_running=True)
        return ws.back('/settings',f'Standardpräfix {"„"+prefix+"“" if prefix else "deaktiviert"}. Bestehende Mitglieder werden ebenfalls synchronisiert.')

    async def settings_nickname_prefix_delete(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        form=await request.form()
        try:
            role_id=int(str(form.get("nickname_prefix_role_id") or "").strip())
        except (TypeError,ValueError):
            return ws.back('/settings','Bitte wähle eine gültige Discord-Rolle aus.',False)
        prefix_map=c.config.setdefault("role_nickname_prefixes",{})
        if not isinstance(prefix_map,dict) or str(role_id) not in prefix_map:
            return ws.back('/settings','Für diese Rolle ist kein Namenspräfix eingerichtet.',False)
        prefix=str(prefix_map.pop(str(role_id)) or "")
        role=c.guild.get_role(role_id)
        role_name=role.name if role else str(role_id)
        ws.save_json(ws.CONFIG_FILE,c.config)
        ws.log_audit(
            c.user.get('global_name') or c.user.get('username'),c.user['id'],
            "Rollen-Namenspräfix entfernt",f"{role_name} ({role_id}) · zuvor: {prefix}",
        )
        bot=getattr(request.app.state,"bot",None)
        prefix_cog=bot.get_cog("RoleNicknamePrefixes") if bot else None
        if prefix_cog:
            prefix_cog.start_sync_existing_members(queue_if_running=True)
        return ws.back('/settings',f'Namenspräfix für „{role_name}“ entfernt. Bestehende Mitglieder werden auf die verbleibende Präfixregel umgestellt.')

    async def settings_nickname_prefix_sync(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        bot=getattr(request.app.state,"bot",None)
        cog=bot.get_cog("RoleNicknamePrefixes") if bot else None
        if cog is None:
            return ws.back('/settings','Die Namenspräfix-Funktion ist nicht geladen. Bitte den Bot neu starten und die Hosting-Logs prüfen.',False)
        if not cog.start_sync_existing_members():
            return ws.back('/settings','Die Synchronisierung läuft bereits. Bitte warte, bis sie in den Hosting-Logs abgeschlossen ist.',False)
        ws.log_audit(
            c.user.get('global_name') or c.user.get('username'),c.user['id'],
            "Namenspräfix-Synchronisierung gestartet",
            "Bestehende Mitglieder mit konfigurierten Rollenpräfixen oder gespeichertem Präfixstatus",
        )
        return ws.back('/settings','Namenspräfix-Synchronisierung im Hintergrund gestartet. Den Fortschritt findest du in den Hosting-Logs.')

    async def settings_save(request: Request, role_id: int=pro.Form(...), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True); role=c.guild.get_role(role_id)
        if not role or role_id not in c.config.get('team_role_ids',[]): return ws.back('/settings','Ungültige Teamrolle.',False)
        form=await request.form(); cfg=c.config.setdefault('permissions',{}); rp={}
        for k in ws.PERM_KEYS + pro.EXTRA_PERMS: rp[k]=bool(form.get(k))
        cfg[str(role_id)]=rp; ws.save_json(ws.CONFIG_FILE,c.config); ws.log_audit(c.user.get('global_name'),c.user['id'],'Rechte Gespeichert',f'Rolle {role.name}')
        return ws.back('/settings','Rollenrechte gespeichert.')

    async def settings_roles(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        form=await request.form()
        vals=[]
        for x in form.getlist('team_roles'):
            try:
                r=c.guild.get_role(int(x))
                if r and not r.managed and not r.is_default():
                    vals.append(r.id)
            except (TypeError, ValueError):
                pass
        vals=sorted(set(vals),key=lambda rid:c.guild.get_role(rid).position)
        c.config['team_role_ids']=vals
        permission_map=c.config.setdefault('permissions',{})
        no_rights={key:False for key in tuple(dict.fromkeys((*ws.PERM_KEYS,*pro.EXTRA_PERMS)))}
        keep_roles_disabled=bool(c.config.get("all_role_permissions_disabled"))
        for rid in vals:
            role=c.guild.get_role(rid)
            if role and str(rid) not in permission_map:
                permission_map[str(rid)]=dict(no_rights) if keep_roles_disabled else recommended_role_profile(role)
        # Do not retrigger the one-time reset when the selected roles are edited later.
        c.config["permissions_profile_version"]=3 if keep_roles_disabled else 1
        ws.save_json(ws.CONFIG_FILE,c.config)
        ws.log_audit(c.user.get('global_name') or c.user.get('username'),c.user['id'],'Team-Rollen Geändert',','.join(str(x) for x in vals))
        return ws.back('/settings','Teamrollen und Standardrechte gespeichert.')

    async def settings_profiles(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        if c.config.get("all_role_permissions_disabled"):
            return ws.back('/settings','Der globale Rechte-Reset ist aktiv. Automatische Standardprofile bleiben gesperrt; nutze bei Bedarf die einzelne Rechtekarte einer Rolle.',False)
        changed=apply_recommended_role_profiles(c)
        return ws.back('/settings',f'Empfohlene Rechteprofile für {len(changed)} Teamrollen angewendet. Prüfe die Rechtekarten und passe sie anschließend bei Bedarf an.')

    async def settings_clear_all_permissions(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        count=clear_all_role_permissions(c)
        return ws.back('/settings',f'Pulse-Rechte für {count} Rollen vollständig deaktiviert. Nur Serverinhaber und echte Discord-Administratoren behalten den Adminzugriff.')

    async def settings_warn_roles(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        selected={str(level):ws.WARN_ROLE_IDS[level] for level in range(1,6)}
        c.config['warn_role_ids']=selected
        ws.save_json(ws.CONFIG_FILE,c.config)
        health=ws.warning_role_health(c.guild,c.config)
        sync_report=await ws.reconcile_warning_roles(c.guild,c.config)
        ok=all(x['ok'] for x in health) and not sync_report.get('failed')
        ws.log_audit(
            c.user.get('global_name'),c.user['id'],'Warn-Rollen Synchronisiert',
            ','.join(str(selected[str(i)]) for i in range(1,6))
        )
        msg='Die fünf festgelegten Warnrollen wurden geprüft und Teamrollen synchronisiert.'
        if sync_report.get('failed'):
            msg += f" {sync_report['failed']} Teamler konnten nicht synchronisiert werden."
        elif not ok:
            msg += ' Mindestens eine Warn-Rolle muss noch geprüft werden.'
        return ws.back('/settings',msg,ok)

    async def settings_warn_sync(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True)
        report=await ws.reconcile_warning_roles(c.guild,c.config)
        msg=f"Warn-Rollen abgeglichen: {report['updated']}/{report['checked']} synchron."
        if report.get('failed'):
            msg += f" {report['failed']} Fehler – Systemstatus/Verwarnungszentrale prüfen."
        return ws.back('/settings',msg,not report.get('failed'))
    async def settings_goal(request: Request, weekly_goal: float=pro.Form(...), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True); weekly_goal=max(.5,min(100,float(weekly_goal))); c.config['weekly_goal_hours']=round(weekly_goal,1); ws.save_json(ws.CONFIG_FILE,c.config); ws.log_audit(c.user.get('global_name'),c.user['id'],'Wochenziel Geändert',f'{weekly_goal:g}h'); return ws.back('/settings','Wochenziel gespeichert.')

    preserve_endpoint_names((settings_v5, settings_dashboard_profile_save, settings_dashboard_profile_delete, settings_nickname_prefix_save, settings_nickname_prefix_default, settings_nickname_prefix_delete, settings_nickname_prefix_sync, settings_save, settings_roles, settings_profiles, settings_clear_all_permissions, settings_warn_roles, settings_warn_sync, settings_goal,), "pulse_pro")
    return (settings_clear_all_permissions, settings_dashboard_profile_delete, settings_dashboard_profile_save, settings_goal, settings_nickname_prefix_default, settings_nickname_prefix_delete, settings_nickname_prefix_save, settings_nickname_prefix_sync, settings_profiles, settings_roles, settings_save, settings_v5, settings_warn_roles, settings_warn_sync,)

"""Automations routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
    esc,
)
from pulse_registration_identity import preserve_endpoint_names


def register(LEGACY_ACTIONS, _workflows, antinuke_rule_labels, app, automation_view, dependency_check, editor, is_admin, load_automation, refresh_triggers):
    @app.get("/ultimate/automations", response_class=ultimate.HTMLResponse)
    async def ultimate_automations(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        rules = ultimate._rules()
        q = request.query_params
        f_trigger, f_action, f_status = q.get("trigger", ""), q.get("action", ""), q.get("status", "")
        sort = q.get("sort", "next") if q.get("sort") in ("next", "name", "last_run", "status") else "next"
        with ultimate.cx() as c:
            rows = [dict(r) for r in c.execute(
                """SELECT a.*,
                    (SELECT r.status FROM ultimate_automation_runs r
                     WHERE r.automation_id=a.id ORDER BY r.started_at DESC LIMIT 1) AS last_status,
                    (SELECT r.result FROM ultimate_automation_runs r
                     WHERE r.automation_id=a.id ORDER BY r.started_at DESC LIMIT 1) AS last_result
                   FROM ultimate_automations a
                   ORDER BY a.enabled DESC,a.next_run_at"""
            ).fetchall()]
            run_rows = [dict(r) for r in c.execute(
                """SELECT r.*,a.name AS automation_name,a.trigger_type AS automation_trigger,a.steps_json AS automation_steps,
                          a.action_type AS automation_action
                   FROM ultimate_automation_runs r
                   LEFT JOIN ultimate_automations a ON a.id=r.automation_id
                   ORDER BY r.started_at DESC LIMIT 120"""
            ).fetchall()]
        admin = is_admin(ctx)
        visible = [x for x in rows if admin or not rules.needs_admin(automation_view(x))]
        if f_trigger:
            visible = [x for x in visible if x["trigger_type"] == f_trigger]
        if f_action:
            visible = [x for x in visible if f_action in {s.get("type") for s in ultimate.automation_steps(x)} | {x.get("action_type")}]
        if f_status:
            visible = [x for x in visible if (x.get("last_status") or "never") == f_status
                       or (f_status == "disabled" and not x["enabled"]) or (f_status == "test" and x.get("test_mode"))]
        order = {"error": 0, "test": 1, "skipped": 2, "success": 3}
        if sort == "name":
            visible.sort(key=lambda x: str(x["name"]).casefold())
        elif sort == "last_run":
            visible.sort(key=lambda x: str(x.get("last_run_at") or ""), reverse=True)
        elif sort == "status":
            visible.sort(key=lambda x: order.get(x.get("last_status") or "", 4))
        labels = antinuke_rule_labels() if admin else {}
        status_pill = {"success": "✅ erfolgreich", "error": "❌ Fehler", "test": "🧪 Testlauf", "skipped": "⏭️ übersprungen",
                       "approval": "⏳ wartet auf Freigabe"}
        cards = "".join(
            ultimate.card(
                f"<div class=row><b>{ultimate.esc(x['name'])}</b><span class='pill'>{'⏸ Deaktiviert' if not x['enabled'] else ('🧪 Testmodus' if x.get('test_mode') else '✅ Aktiv')}</span></div>"
                f"<div class='tiny' style='margin-top:4px'>{ultimate.esc(rules.describe({**automation_view(x)}, labels))}</div>"
                f"<div class='tiny'>{ultimate.esc(rules.TRIGGERS.get(x['trigger_type'], x['trigger_type']))}"
                + (f" · alle {x['interval_minutes']} min · nächster Lauf {ultimate.esc(x['next_run_at'])}" if x['trigger_type'] not in rules.EVENT_TRIGGERS else "")
                + (" · Legacy-JSON" if not ultimate.automation_steps(x) else "") + "</div>"
                f"<div class='tiny' style='margin-top:6px'>Letzter Lauf: {ultimate.esc(x.get('last_run_at') or 'Noch nicht ausgeführt')} · "
                f"{status_pill.get(x.get('last_status'), '—')}</div>"
                f"<div class='tiny'>{ultimate.esc(str(x.get('last_result') or '')[:220])}</div>"
                f"<div style='display:flex;flex-wrap:wrap;gap:6px;margin-top:10px'>"
                f"<a class='btn' href='/ultimate/automations?edit={ultimate.esc(x['id'])}#editor'>✏️ Bearbeiten</a>"
                f"<a class='btn' href='/ultimate/automations/{ultimate.esc(x['id'])}/versions'>🕘 Versionen ({int(x.get('current_version') or 0)})</a>"
                f"<form method='post' action='/ultimate/automations/{ultimate.esc(x['id'])}/toggle'>"
                f"<button class='btn {'danger' if x['enabled'] else 'primary'}'>{'⏸ Automation pausieren' if x['enabled'] else '▶ Automation fortsetzen'}</button></form>"
                f"<form method='post' action='/ultimate/automations/{ultimate.esc(x['id'])}/test'><button class='btn'>🧪 Testlauf</button></form>"
                f"<form method='post' action='/ultimate/automations/{ultimate.esc(x['id'])}/run' onsubmit=\"if(!window.confirm('Automation jetzt wirklich ausführen? Die Aktionen werden tatsächlich ausgeführt.'))return false;this.confirm.value='1';\">"
                f"<input type='hidden' name='confirm' value='0'><button class='btn'>▶ Jetzt ausführen</button></form>"
                f"<form method='post' action='/ultimate/automations/{ultimate.esc(x['id'])}/delete' onsubmit=\"if(!window.confirm('Automation „{ultimate.esc(x['name'])}“ endgültig löschen? Der Ausführungsverlauf bleibt erhalten.'))return false;this.confirm.value='1';\">"
                f"<input type='hidden' name='confirm' value='0'><button class='btn danger'>🗑 Löschen</button></form></div>"
            )
            for x in visible
        )
        visible_ids = {x["id"] for x in rows if admin or not rules.needs_admin(automation_view(x))}
        run_rows = [r for r in run_rows if r["automation_id"] in visible_ids or (admin and r["automation_id"] not in {x["id"] for x in rows})][:30]

        def run_steps(r):
            try:
                steps = ultimate.json.loads(r.get("steps_json") or "[]")
            except ValueError:
                steps = []
            icons = {"ok": "✅", "failed": "❌", "skipped": "⏭️", "test": "🧪", "success": "✅", "error": "❌"}
            return "".join(f"<li>{icons.get(s.get('status'), '•')} {esc(rules.STEP_TYPES.get(s.get('type'), s.get('type')))}: {esc(s.get('detail', ''))}</li>"
                           for s in steps if isinstance(s, dict))

        def run_trigger(r):
            try:
                info = ultimate.json.loads(r.get("trigger_info") or "{}")
            except ValueError:
                info = {}
            if not isinstance(info, dict) or not info:
                return ""
            bits = [rules.TRIGGERS.get(info.get("trigger"), {"manual": "manuell", "manual_test": "Testlauf", "retry": "Wiederholung"}.get(info.get("trigger"), info.get("trigger") or ""))]
            if info.get("attempt"):
                bits.append(f"Versuch {info['attempt']}")
            if info.get("approval_id"):
                bits.append("nach Freigabe")
            if info.get("rule_label"):
                bits.append(f"Regel „{info['rule_label']}“")
            if info.get("events"):
                bits.append("Ereignis " + ", ".join(info["events"]) if isinstance(info["events"], list) else str(info["events"]))
            if info.get("actor_id"):
                bits.append(f"Akteur {info['actor_id']}")
            return " · ".join(str(b) for b in bits if b)
        def run_name(r):
            if r.get("automation_name"):
                return r["automation_name"]
            try:
                info = ultimate.json.loads(r.get("trigger_info") or "{}")
            except ValueError:
                info = {}
            return (info.get("automation_name") if isinstance(info, dict) else None) or r["automation_id"]

        def run_html(r):
            meta = status_pill.get(r["status"], r["status"])
            meta += f" · beendet: {ultimate.esc(r.get('finished_at') or '—')}"
            if r.get("duration_ms"):
                meta += f" · {int(r['duration_ms'])} ms"
            if r.get("actor_name"):
                meta += f" · durch {ultimate.esc(r['actor_name'])}"
            trig, steps = run_trigger(r), run_steps(r)
            out = f"<div class='event'><b>{ultimate.esc(r['started_at'])}</b> · {ultimate.esc(run_name(r))}<div class='tiny'>{meta}</div>"
            if trig:
                out += f"<div class='tiny'>Auslöser: {ultimate.esc(trig)}</div>"
            if steps:
                out += f"<ul class='tiny' style='margin:4px 0 0 16px'>{steps}</ul>"
            else:
                out += f"<div>{ultimate.esc(str(r.get('result') or '')[:500])}</div>"
            return out + "</div>"
        run_history = "".join(run_html(r) for r in run_rows)
        failing = [x for x in visible if x.get("last_status") == "error"]
        problems = "".join(f"<div class='tiny'>❌ {ultimate.esc(x['name'])}: {ultimate.esc(str(x.get('last_result') or '')[:160])}</div>" for x in failing)
        if admin:
            known_rules = set(labels)
            for x in rows:
                cfg = ultimate.automation_trigger_config(x)
                if x["trigger_type"] == "antinuke_rule" and cfg.get("rule_id") and cfg["rule_id"] not in known_rules:
                    problems += f"<div class='tiny'>⚠ {ultimate.esc(x['name'])}: Anti-Nuke-Regel {ultimate.esc(cfg['rule_id'])} existiert nicht mehr.</div>"
        for x in visible:
            if not ultimate.automation_steps(x) and x.get("action_type") not in LEGACY_ACTIONS:
                problems += f"<div class='tiny'>⚠ {ultimate.esc(x['name'])}: unbekannte Aktion „{ultimate.esc(x.get('action_type'))}“ – bitte bearbeiten.</div>"
        trig_opts = "<option value=''>alle Auslöser</option>" + "".join(
            f"<option value='{k}'{' selected' if f_trigger == k else ''}>{ultimate.esc(v)}</option>" for k, v in rules.TRIGGERS.items() if admin or k not in rules.ADMIN_TRIGGERS)
        act_opts = "<option value=''>alle Aktionen</option>" + "".join(
            f"<option value='{k}'{' selected' if f_action == k else ''}>{ultimate.esc(v)}</option>" for k, v in rules.STEP_TYPES.items() if admin or k not in rules.ADMIN_STEP_TYPES)
        st_opts = "".join(f"<option value='{k}'{' selected' if f_status == k else ''}>{v}</option>" for k, v in (
            ("", "jeder Status"), ("success", "zuletzt erfolgreich"), ("error", "zuletzt fehlgeschlagen"), ("test", "Testmodus/Testlauf"),
            ("skipped", "übersprungen"), ("never", "noch nie ausgeführt"), ("disabled", "deaktiviert")))
        sort_opts = "".join(f"<option value='{k}'{' selected' if sort == k else ''}>{v}</option>" for k, v in (
            ("next", "nächster Lauf"), ("name", "Name"), ("last_run", "letzte Ausführung"), ("status", "letztes Ergebnis (Fehler zuerst)")))
        edit_id = q.get("edit", "")
        record = load_automation(edit_id, ctx) if edit_id else None
        import pulse_views
        saved_views = pulse_views.bar("/ultimate/automations", ctx.user["id"], q.multi_items(), style="ultimate")
        body = f"""<div style="margin-bottom:10px"><a class="btn" href="/ultimate/automations/vorlagen">📚 Vorlagen</a></div>{editor(ctx, record)}
          <div style="margin-top:13px">{saved_views}</div>
          <div class="card" style="margin-top:13px"><form class="form" method="get" action="/ultimate/automations">
           <select class="select" name="trigger" aria-label="Auslöser filtern">{trig_opts}</select>
           <select class="select" name="action" aria-label="Aktion filtern">{act_opts}</select>
           <select class="select" name="status" aria-label="Status filtern">{st_opts}</select>
           <select class="select" name="sort" aria-label="Sortierung">{sort_opts}</select>
           <button class="btn span2">🔎 Filtern &amp; sortieren</button></form>
           {('<div style="margin-top:8px"><b class="tiny">Fehlerprüfung</b>' + problems + '</div>') if problems else '<div class="tiny" style="margin-top:8px">✅ Keine fehlerhaften Automationen gefunden.</div>'}</div>
          <div class="grid g2" style="margin-top:13px">{cards or ultimate.card("<div class=tiny>Keine Automationen.</div>")}</div>
          {_workflows().panels(admin=admin, manager=bool(ctx.perms.get("can_promote")), user_id=str(ctx.user["id"]), visible_ids=visible_ids)}
          <div class="card" style="margin-top:13px"><h3>🧾 Letzte 30 Ausführungen</h3>
          <div class="tiny">Gespeichert werden höchstens {ultimate.MAX_RUNS_PER_AUTOMATION} Ausführungen pro Automation.</div>
          <div class="timeline">{run_history or "<div class=tiny>Noch keine Ausführungen protokolliert.</div>"}</div></div>"""
        return ultimate.page(ctx, "automations", "Automationen", "Wenn → Und → Dann: Automationen anlegen, bearbeiten, testen und Ausführungen nachvollziehen.", body)

    def editor_payload(form) -> dict:
        rules = ultimate._rules()
        steps = []
        for i in range(1, rules.MAX_STEPS + 1):
            kind = str(form.get(f"step{i}_type") or "").strip()
            if not kind:
                continue
            number = str(form.get(f"step{i}_number") or "").strip() or None
            body = str(form.get(f"step{i}_body") or "")
            target = str(form.get(f"step{i}_target") or "").strip()
            steps.append({"type": kind, "title": form.get(f"step{i}_title") or "", "body": body, "text": body, "description": body,
                          "user_id": target, "assignee_id": target, "minutes": number, "days": number,
                          "priority": form.get(f"step{i}_priority") or "normal", "urgent": form.get(f"step{i}_urgent") == "1"})
        trigger = str(form.get("trigger_type") or "")
        return {
            "name": form.get("name"), "trigger_type": trigger, "interval_minutes": form.get("interval_minutes"),
            "trigger_config": {"rule_id": form.get("rule_id") or "", "include_dry_run": form.get("include_dry_run") == "1",
                               "events": form.getlist("events"), "min_count": form.get("min_count"),
                               "window_seconds": form.get("window_seconds"), "group": form.get("group") or "actor",
                               "cooldown_seconds": form.get("de_cooldown") if trigger == "domain_event" else form.get("cooldown_seconds"),
                               "domain": form.get("de_domain") or "", "action": form.get("de_action") or "*",
                               "depends_on": {"automation_id": form.get("dep_id") or "", "max_age_minutes": form.get("dep_max_age")}},
            "condition": {"type": form.get("condition_type") or "always", "value": form.get("condition_value")},
            "steps": steps, "enabled": form.get("enabled") == "1", "test_mode": form.get("test_mode") == "1",
            **_workflows().editor_payload(form),
        }

    @app.get("/ultimate/automations/vorlagen", response_class=ultimate.HTMLResponse)
    async def ultimate_automation_templates(request: Request, user_session: str = ultimate.Cookie(None)):
        """#152: versionierte Vorlagenbibliothek; Übernahme legt immer einen ausgeschalteten Testmodus-Entwurf an."""
        import pulse_workflow_templates as library
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        sections = []
        for key, label in library.CATEGORIES.items():
            cards = "".join(
                f"<div class='card'><b>{ultimate.esc(t['name'])}</b> <span class='pill'>Version {t['version']}</span>"
                f"<div class='tiny' style='margin:6px 0'>{ultimate.esc(t['summary'])}</div><div class='tiny'>{ultimate.esc(t['description'])}</div>"
                f"<form method='post' action='/ultimate/automations/vorlagen/{ultimate.esc(t['id'])}' style='margin-top:8px'>"
                f"<button class='btn'>Als Entwurf übernehmen</button></form></div>"
                for t in library.catalog() if t["category"] == key)
            sections.append(f"<h3 style='margin:14px 0 6px'>{ultimate.esc(label)}</h3><div class='grid g2'>{cards}</div>")
        body = ("<div class='tiny'>Vorlagen werden als <b>ausgeschalteter Entwurf im Testmodus</b> übernommen. Du prüfst sie im Editor und schaltest sie selbst scharf. "
                "Vorlagen enthalten keine Discord-IDs und keine Sicherheitsaktionen.</div>" + "".join(sections)
                + "<div style='margin-top:12px'><a class='btn' href='/ultimate/automations'>← Zu den Automationen</a></div>")
        return ultimate.page(ctx, "automations", "Automations-Vorlagen", "Versionierte Vorlagen für Recruiting, Dienst und Support.", body)

    @app.post("/ultimate/automations/vorlagen/{template_id}")
    async def ultimate_automation_template_use(request: Request, template_id: str, user_session: str = ultimate.Cookie(None)):
        import pulse_workflow_templates as library
        import webserver
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        template = library.get(template_id)
        if template is None:
            raise ultimate.HTTPException(404, "Vorlage nicht gefunden.")
        value = library.draft(template)
        name = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
        automation_id, version, _changed = ultimate.save_automation_definition(value, existing=None, user_id=str(ctx.user["id"]), user_name=name,
                                                                      note=library.note(template), force_disabled=True)
        refresh_triggers()
        ultimate.audit(ctx, "Automation aus Vorlage erstellt", automation_id, value["name"], library.note(template))
        return webserver.back(f"/ultimate/automations?edit={automation_id}#editor", f"Entwurf „{value['name']}“ angelegt (ausgeschaltet, Testmodus). Bitte prüfen und aktivieren.", True)

    @app.post("/ultimate/automations/save")
    async def ultimate_automation_save(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        form = await request.form()
        automation_id = str(form.get("automation_id") or "").strip()
        existing = load_automation(automation_id, ctx) if automation_id else None  # 403 for security automations
        try:
            value = ultimate._rules().normalize_automation(editor_payload(form), is_admin=is_admin(ctx), own_id=automation_id)
            dep_id = (value["trigger_config"].get("depends_on") or {}).get("automation_id")
            if dep_id:
                dependency_check(dep_id, automation_id, ctx)
        except PermissionError as exc:
            raise ultimate.HTTPException(403, str(exc))
        except ValueError as exc:
            import webserver
            return webserver.back("/ultimate/automations" + (f"?edit={automation_id}" if automation_id else "") + "#editor", str(exc), False)
        name = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
        automation_id, version, _changed = ultimate.save_automation_definition(value, existing=existing, user_id=str(ctx.user["id"]), user_name=name)
        refresh_triggers()
        ultimate.audit(ctx, "Automation geändert" if existing else "Automation erstellt", automation_id, value["name"],
              f"Version {version} · " + ultimate._rules().describe(value, antinuke_rule_labels() if is_admin(ctx) else {}))
        import webserver
        return webserver.back("/ultimate/automations", f"Automation „{value['name']}“ gespeichert" + (" (Testmodus)" if value["test_mode"] else "") + ".", True)

    @app.post("/ultimate/automations/create")
    async def ultimate_automation_create(
        request: Request, name: str = ultimate.Form(...), trigger_type: str = ultimate.Form("interval"),
        interval_minutes: int = ultimate.Form(1440), action_type: str = ultimate.Form(...),
        payload: str = ultimate.Form("{}"), user_session: str = ultimate.Cookie(None),
    ):
        # Kept for existing forms/scripts: one scheduled action with a JSON payload. Only the actions the
        # engine really supports are accepted (an unknown action used to be stored and fail on every run).
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        if trigger_type != "interval":
            raise ultimate.HTTPException(400, "Dieser Weg unterstützt nur den Auslöser „interval“ – Ereignis-Auslöser im Editor anlegen.")
        if action_type not in LEGACY_ACTIONS:
            raise ultimate.HTTPException(400, "Unbekannte Aktion.")
        try:
            obj = ultimate.json.loads(payload)
            if not isinstance(obj, dict):
                raise ValueError
        except Exception:
            raise ultimate.HTTPException(400, "Payload muss gültiges JSON-Objekt sein.")
        next_run = ultimate.utcnow() + ultimate.timedelta(minutes=max(5, min(10080, interval_minutes)))
        with ultimate.cx() as c:
            c.execute(
                """INSERT INTO ultimate_automations(id,name,trigger_type,interval_minutes,action_type,action_payload,enabled,
                   next_run_at,last_run_at,created_by_id,created_by_name,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (ultimate.uid("auto"), name.strip()[:160], trigger_type[:40], max(5, min(10080, interval_minutes)),
                 action_type[:60], ultimate.json.dumps(obj, ensure_ascii=False), 1, ultimate.iso(next_run), None,
                 str(ctx.user["id"]), ctx.user.get("global_name") or ctx.user.get("username") or "Team", ultimate.iso()),
            )
        ultimate.audit(ctx, "Automation erstellt", "", name.strip(), action_type)
        return ultimate.RedirectResponse("/ultimate/automations", status_code=303)

    @app.post("/ultimate/automations/{automation_id}/toggle")
    async def ultimate_automation_toggle(
        request: Request, automation_id: str, user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        record = load_automation(automation_id, ctx)
        with ultimate.cx() as c:
            enabled = 0 if record["enabled"] else 1
            next_run_at = (
                ultimate.iso(ultimate.utcnow() + ultimate.timedelta(minutes=max(5, int(record["interval_minutes"]))))
                if enabled else record["next_run_at"]
            )
            c.execute(
                "UPDATE ultimate_automations SET enabled=?,next_run_at=? WHERE id=?",
                (enabled, next_run_at, automation_id),
            )
        refresh_triggers()
        ultimate.audit(
            ctx, "Automation fortgesetzt" if enabled else "Automation pausiert",
            automation_id, record["name"], f"enabled={enabled}",
        )
        return ultimate.RedirectResponse("/ultimate/automations", status_code=303)

    @app.post("/ultimate/automations/{automation_id}/delete")
    async def ultimate_automation_delete(request: Request, automation_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        record = load_automation(automation_id, ctx)
        form = await request.form()
        import webserver
        if form.get("confirm") != "1":
            return webserver.back("/ultimate/automations", "Löschen bitte bestätigen.", False)
        with ultimate.cx() as c:
            c.execute("DELETE FROM ultimate_automations WHERE id=?", (automation_id,))
            _workflows().on_definition_changed(c, automation_id, "Automation wurde gelöscht.", deleted=True)
        refresh_triggers()
        ultimate.audit(ctx, "Automation gelöscht", automation_id, record["name"], "Ausführungsverlauf bleibt erhalten")
        return webserver.back("/ultimate/automations", f"Automation „{record['name']}“ gelöscht.", True)

    async def manual_run(request, automation_id, user_session, dry_run: bool):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        record = load_automation(automation_id, ctx)
        form = await request.form()
        import webserver
        if not dry_run and form.get("confirm") != "1":
            return webserver.back("/ultimate/automations", "Ausführen bitte bestätigen.", False)
        name = ctx.user.get("global_name") or ctx.user.get("username") or "Team"
        bot = getattr(request.app.state, "bot", None)
        context = {"actor_id": "", "actor_name": name, "rule_label": "manueller Test", "events": [], "result": ""}
        result = await ultimate.execute_automation(bot, record, trigger_info={"trigger": "manual_test" if dry_run else "manual"},
                                          actor_id=str(ctx.user["id"]),
                                          context=context, actor_name=name, dry_run=dry_run)
        ultimate.audit(ctx, "Automation getestet" if dry_run else "Automation manuell ausgeführt", automation_id, record["name"],
              f"{result['status']}: {result['summary'][:500]}")
        ok = result["status"] in ("success", "test", "skipped")
        return webserver.back("/ultimate/automations", f"{'Testlauf' if dry_run else 'Ausführung'} „{record['name']}“: "
                              f"{result['status']} – {result['summary'][:300]}", ok)

    @app.post("/ultimate/automations/{automation_id}/test")
    async def ultimate_automation_test(request: Request, automation_id: str, user_session: str = ultimate.Cookie(None)):
        return await manual_run(request, automation_id, user_session, True)

    @app.post("/ultimate/automations/{automation_id}/run")
    async def ultimate_automation_run(request: Request, automation_id: str, user_session: str = ultimate.Cookie(None)):
        return await manual_run(request, automation_id, user_session, False)

    # Versions, approvals and retries share load_automation (403 for security automations) and the save path.
    _workflows().register(app, load_automation=load_automation, is_admin=is_admin, automation_view=automation_view,
                          save_definition=ultimate.save_automation_definition)

    preserve_endpoint_names((ultimate_automations, editor_payload, ultimate_automation_templates, ultimate_automation_template_use, ultimate_automation_save, ultimate_automation_create, ultimate_automation_toggle, ultimate_automation_delete, manual_run, ultimate_automation_test, ultimate_automation_run,), "pulse_ultimate")

"""Automation Editor routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_registration_identity import preserve_endpoint_names


def register():
    def automation_view(row: dict) -> dict:
        return {"trigger_type": row.get("trigger_type"), "steps": ultimate.automation_steps(row), "action_type": row.get("action_type"),
                "trigger_config": ultimate.automation_trigger_config(row), "interval_minutes": row.get("interval_minutes"),
                "test_mode": bool(row.get("test_mode")),
                "retry": _workflows().retry_config(row), "approval": _workflows().approval_config(row),
                "condition": (ultimate.json.loads(row.get("action_payload") or "{}") or {}).get("condition") if str(row.get("action_payload") or "").startswith("{") else None}

    def _workflows():
        import pulse_workflows
        return pulse_workflows

    def dependency_check(dep_id: str, own_id: str, ctx) -> None:
        """#151: the dependency must exist, may not be a security automation for non-admins and may not wait (directly or
        through a chain of up to ten automations) for this automation again."""
        seen, current = set(), dep_id
        for _ in range(10):
            if current == own_id and own_id:
                raise ValueError("Zirkuläre Abhängigkeit: die gewählte Automation wartet selbst auf diese.")
            if current in seen:
                break
            seen.add(current)
            with ultimate.cx() as c:
                row = c.execute("SELECT * FROM ultimate_automations WHERE id=?", (current,)).fetchone()
            if not row:
                raise ValueError("Die gewählte Abhängigkeit existiert nicht.")
            record = dict(row)
            if current == dep_id and ultimate._rules().needs_admin(automation_view(record)) and not is_admin(ctx):
                raise PermissionError("Sicherheits-Automationen sind nur für Administratoren.")
            nxt = (ultimate.automation_trigger_config(record).get("depends_on") or {}).get("automation_id")
            if not nxt:
                break
            current = nxt

    def is_admin(ctx) -> bool:
        return bool(ctx.perms.get("is_admin"))

    def load_automation(automation_id: str, ctx) -> dict:
        with ultimate.cx() as c:
            row = c.execute("SELECT * FROM ultimate_automations WHERE id=?", (automation_id,)).fetchone()
        if not row:
            raise ultimate.HTTPException(404, "Automation nicht gefunden.")
        record = dict(row)
        if ultimate._rules().needs_admin(automation_view(record)) and not is_admin(ctx):
            raise ultimate.HTTPException(403, "Sicherheits-Automationen sind nur für Administratoren.")
        return record

    def refresh_triggers() -> None:
        try:
            ultimate.refresh_event_triggers()
        except Exception as exc:
            print(f"⚠️ Ereignis-Automationen konnten nicht aktualisiert werden: {type(exc).__name__}")

    def antinuke_rule_labels() -> dict:
        import webserver
        import pulse_moderation as pm
        cfg = pm.normalize_antinuke(webserver.load_config().get("pulse_antinuke"))
        return {"global": "Globale Standardregel", **{r["id"]: r["label"] for r in cfg["rules"]}}

    def editor(ctx, record: dict | None) -> str:
        rules = ultimate._rules()
        import pulse_moderation as pm
        view = automation_view(record) if record else {"trigger_type": "interval", "steps": [], "trigger_config": {},
                                                       "interval_minutes": 1440, "condition": None, "test_mode": False}
        if record and not view["steps"] and record.get("action_type"):  # legacy → editable as one step
            try:
                legacy_payload = ultimate.json.loads(record.get("action_payload") or "{}")
            except ValueError:
                legacy_payload = {}
            view["steps"] = [{"type": record["action_type"], **{k: v for k, v in legacy_payload.items() if k != "condition"}}]
        admin = is_admin(ctx)
        cfg = view["trigger_config"]
        cond = view.get("condition") or {"type": "always"}
        triggers = "".join(f"<option value='{k}'{' selected' if view['trigger_type'] == k else ''}>{ultimate.esc(v)}</option>"
                           for k, v in rules.TRIGGERS.items() if admin or k not in rules.ADMIN_TRIGGERS)
        conditions = "".join(f"<option value='{k}'{' selected' if cond.get('type') == k else ''}>{ultimate.esc(v)}</option>" for k, v in rules.CONDITIONS.items())
        labels = antinuke_rule_labels() if admin else {}
        rule_opts = "<option value=''>— jede Anti-Nuke-Regel —</option>" + "".join(
            f"<option value='{ultimate.esc(k)}'{' selected' if cfg.get('rule_id') == k else ''}>{ultimate.esc(v)}</option>" for k, v in labels.items())
        event_boxes = "".join(
            f"<label class='tiny' style='display:inline-flex;gap:5px;margin:3px 10px 3px 0'><input type='checkbox' name='events' value='{k}'"
            f"{' checked' if k in (cfg.get('events') or []) else ''}>{ultimate.esc(v)}</label>" for k, v in pm.ANTINUKE_EVENT_LABELS.items())
        step_rows = []
        for i in range(1, rules.MAX_STEPS + 1):
            step = view["steps"][i - 1] if i <= len(view["steps"]) else {}
            types = "<option value=''>— keine —</option>" + "".join(
                f"<option value='{k}'{' selected' if step.get('type') == k else ''}>{ultimate.esc(v)}</option>"
                for k, v in rules.STEP_TYPES.items() if admin or k not in rules.ADMIN_STEP_TYPES)
            prio = "".join(f"<option{' selected' if step.get('priority', 'normal') == p else ''}>{p}</option>" for p in rules.PRIORITIES)
            body = step.get("body") or step.get("text") or step.get("description") or ""
            number = step.get("minutes") or step.get("days") or ""
            step_rows.append(
                f"<div class='card' data-step-row style='padding:10px;margin-top:8px'><b class='tiny'>Aktion {i}</b> {__import__('pulse_workflow_flow').move_buttons(i)}<div class='form' style='margin-top:6px'>"
                f"<select class='select' name='step{i}_type' aria-label='Aktion {i}'>{types}</select>"
                f"<input class='input' name='step{i}_title' maxlength='160' placeholder='Titel (Benachrichtigung, Aufgabe, Fall)' value='{ultimate.esc(step.get('title', ''))}'>"
                f"<input class='input span2' name='step{i}_body' maxlength='1000' placeholder='Text / Beschreibung – Platzhalter: {{actor_id}} {{rule_label}} {{events}} {{result}} {{name}}' value='{ultimate.esc(body)}'>"
                f"<input class='input' name='step{i}_target' maxlength='22' placeholder='Discord-ID (Person / zuständig)' value='{ultimate.esc(step.get('user_id') or step.get('assignee_id') or '')}'>"
                f"<input class='input' type='number' name='step{i}_number' min='1' max='1440' placeholder='Minuten (SLA) / Tage (Berichte)' value='{ultimate.esc(number)}'>"
                f"<select class='select' name='step{i}_priority' aria-label='Priorität'>{prio}</select>"
                f"<label class='tiny'><input type='checkbox' name='step{i}_urgent' value='1'{' checked' if step.get('urgent') else ''}> dringend</label>"
                "</div></div>")
        enabled = record is None or bool(record.get("enabled"))
        import pulse_events
        import pulse_workflow_flow as flow
        domain_opts = "".join(f"<option value='{k}'{' selected' if cfg.get('domain') == k else ''}>{ultimate.esc(v)}</option>"
                              for k, v in pulse_events.DOMAINS.items() if (k, "*") not in rules.DOMAIN_EVENT_BLOCKED)
        dep_cfg = cfg.get("depends_on") or {}
        with ultimate.cx() as _c:
            others = [dict(r) for r in _c.execute("SELECT id,name,trigger_type,steps_json,action_type FROM ultimate_automations ORDER BY name LIMIT 200").fetchall()]
        dep_opts = "<option value=''>— keine Abhängigkeit —</option>" + "".join(
            f"<option value='{ultimate.esc(o['id'])}'{' selected' if dep_cfg.get('automation_id') == o['id'] else ''}>{ultimate.esc(o['name'])}</option>"
            for o in others if (not record or o["id"] != record["id"]) and (admin or not rules.needs_admin(automation_view(o))))
        flow_html = flow.render({**view, "steps": [s for s in view["steps"] if s.get("type")]}, ultimate.esc) if record else ""
        return f"""<div class="card" id="editor"><h3>{'✏️ Automation bearbeiten' if record else '🤖 Neue Automation'}</h3>
{flow_html}
<form class="form" method="post" action="/ultimate/automations/save">
 <input type="hidden" name="automation_id" value="{ultimate.esc(record['id'] if record else '')}">
 <input class="input span2" name="name" maxlength="160" required placeholder="Name, z. B. Anti-Nuke – Massenlöschung" value="{ultimate.esc(record['name'] if record else '')}">
 <label class="tiny span2"><b>WENN</b> – Auslöser</label>
 <select class="select" name="trigger_type" aria-label="Auslöser">{triggers}</select>
 <input class="input" type="number" name="interval_minutes" min="5" max="10080" value="{ultimate.esc(view.get('interval_minutes') or 1440)}" aria-label="Intervall in Minuten" placeholder="Intervall (Minuten, nur Zeitplan)">
 {"" if not admin else f'''<div class="span2 tiny" style="padding:8px;border:1px dashed var(--border);border-radius:10px">
  <b>Nur Anti-Nuke-Regel:</b> <select class="select" name="rule_id" aria-label="Anti-Nuke-Regel">{rule_opts}</select>
  <label><input type="checkbox" name="include_dry_run" value="1"{" checked" if cfg.get("include_dry_run", True) else ""}> auch im Alarm-/Testmodus</label><br>
  <b>Nur Sicherheitsereignis:</b> {event_boxes}<br>
  mindestens <input class="input" style="max-width:90px;display:inline-block" type="number" name="min_count" min="1" max="50" value="{ultimate.esc(cfg.get("min_count", 1))}"> Ereignisse in
  <input class="input" style="max-width:90px;display:inline-block" type="number" name="window_seconds" min="3" max="3600" value="{ultimate.esc(cfg.get("window_seconds", 10))}"> s,
  <select class="select" name="group" style="max-width:220px;display:inline-block"><option value="actor"{" selected" if cfg.get("group", "actor") == "actor" else ""}>gleiche verantwortliche Person</option><option value="all"{" selected" if cfg.get("group") == "all" else ""}>alle zusammen</option></select>
  · Cooldown <input class="input" style="max-width:100px;display:inline-block" type="number" name="cooldown_seconds" min="0" max="86400" value="{ultimate.esc(cfg.get("cooldown_seconds", 60))}"> s</div>'''}
 <div class="span2 tiny" style="padding:8px;border:1px dashed var(--border);border-radius:10px">
  <b>Nur Pulse-Ereignis:</b>{__import__("pulse_help").tip("automation_event")} Bereich <select class="select" name="de_domain" style="max-width:220px;display:inline-block" aria-label="Ereignisbereich">{domain_opts}</select>
  Aktion <input class="input" style="max-width:180px;display:inline-block" name="de_action" maxlength="64" placeholder="* = jede, z. B. completed" value="{ultimate.esc(cfg.get('action', '*') if view['trigger_type'] == 'domain_event' else '*')}" aria-label="Ereignisaktion">
  · Cooldown <input class="input" style="max-width:100px;display:inline-block" type="number" name="de_cooldown" min="0" max="86400" value="{ultimate.esc(cfg.get('cooldown_seconds', 60) if view['trigger_type'] == 'domain_event' else 60)}"> s</div>
 <div class="span2 tiny" style="padding:8px;border:1px dashed var(--border);border-radius:10px">
  <b>Abhängigkeit (optional):</b>{__import__("pulse_help").tip("automation_depends")} erst starten, wenn <select class="select" name="dep_id" style="max-width:260px;display:inline-block" aria-label="Abhängige Automation">{dep_opts}</select>
  in den letzten <input class="input" style="max-width:100px;display:inline-block" type="number" name="dep_max_age" min="1" max="{rules.MAX_DEPENDENCY_AGE_MIN}" value="{ultimate.esc(dep_cfg.get('max_age_minutes', rules.DEFAULT_DEPENDENCY_AGE_MIN))}"> Minuten erfolgreich lief</div>
 <label class="tiny span2"><b>UND</b> – Bedingung (Zeitplan)</label>
 <select class="select" name="condition_type" aria-label="Bedingung">{conditions}</select>
 <input class="input" type="number" name="condition_value" min="0" max="100000" value="{ultimate.esc(cond.get('value', 0))}" aria-label="Bedingungswert">
 <label class="tiny span2"><b>DANN</b> – Aktionen (werden nacheinander genau einmal ausgeführt; ein Fehler stoppt die übrigen nicht)</label>
 <div class="span2">{"".join(step_rows)}</div>
 {_workflows().editor_fields(record)}
 <label class="tiny"><input type="checkbox" name="enabled" value="1"{" checked" if enabled else ""}> aktiv</label>
 <label class="tiny"><input type="checkbox" name="test_mode" value="1"{" checked" if view.get('test_mode') else ""}> Testmodus (nur protokollieren)</label>
 <button class="btn primary span2">💾 Automation speichern</button></form>{flow.MOVE_SCRIPT}
 <div class="tiny" style="margin-top:8px">Nur Auslöser und Aktionen aus dieser Liste sind möglich – kein freier Code. Sicherheits-Auslöser und -Aktionen sind Administratoren vorbehalten.</div></div>"""

    preserve_endpoint_names((automation_view, _workflows, dependency_check, is_admin, load_automation, refresh_triggers, antinuke_rule_labels, editor,), "pulse_ultimate")
    return (_workflows, antinuke_rule_labels, automation_view, dependency_check, editor, is_admin, load_automation, refresh_triggers,)

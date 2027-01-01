"""Dashboard action dispatch and authorization."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

from pulse_web.action_team import handle_team_actions
from pulse_web.action_applications import handle_applications_actions
from pulse_web.action_meetings import handle_meetings_actions
from pulse_web.action_settings import handle_settings_actions

@router.post("/action")
async def handle_action(
    request: ws.Request,
    action: str = ws.Form(...),
    user_id: int = ws.Form(None),
    role_id: int = ws.Form(None),
    redirect_to_member: str = ws.Form(None),
    warn_reason: str = ws.Form(None),
    warn_proof: str = ws.Form(None),
    warn_duration_days: int = ws.Form(7),
    probation_days: int = ws.Form(None),
    warn_id: str = ws.Form(None),
    warn_revoke_reason: str = ws.Form(None),
    action_reason: str = ws.Form(None),
    note_text: str = ws.Form(None),
    loa_start: str = ws.Form(None),
    loa_end: str = ws.Form(None),
    loa_reason: str = ws.Form(None),
    target_user_id: str = ws.Form(None),
    applicant_id: int = ws.Form(None),
    applicant_name: str = ws.Form(None),
    applicant_text: str = ws.Form(None),
    career_path: str = ws.Form(None),
    app_id: str = ws.Form(None),
    vote: str = ws.Form(None),
    decision: str = ws.Form(None),
    return_to: str = ws.Form(None),
    expected_status: str = ws.Form(None),
    hire_role_id: int = ws.Form(None),
    rsvp_status: str = ws.Form(None),
    topic_title: str = ws.Form(None),
    topic_details: str = ws.Form(None),
    topic_id: str = ws.Form(None),
    meeting_title: str = ws.Form(None),
    meeting_datetime: str = ws.Form(None),
    meeting_desc: str = ws.Form(None),
    reset_rsvps: bool = ws.Form(False),
    clear_topics: bool = ws.Form(False),
    announce: bool = ws.Form(False),
    weekly_goal: float = ws.Form(None),
    team_roles: ws.List[int] = ws.Form(default=[]),
    dashboard_role_id: str = ws.Form(None),
    dashboard_role_name: str = ws.Form(None),
    dashboard_discord_role_ids: ws.List[int] = ws.Form(default=[]),
    can_view_dashboard: bool = ws.Form(False),
    can_warn: bool = ws.Form(False),
    can_promote: bool = ws.Form(False),
    can_add_notes: bool = ws.Form(False),
    can_manage_tickets: bool = ws.Form(False),
    can_manage_applications: bool = ws.Form(False),
    can_manage_tasks: bool = ws.Form(False),
    can_manage_training: bool = ws.Form(False),
    can_manage_wiki: bool = ws.Form(False),
    can_view_analytics: bool = ws.Form(False),
    user_session: str = ws.Cookie(None),
    apply_session: str = ws.Cookie(None)
):
    # Old forms may still submit action=kick; it is never a server-membership operation.
    action = ws.normalize_dashboard_action(action)
    # The shared dashboard action route must not bypass the public recruitment release gate.
    if action == "submit_application" and not ws.pulse_public_site.public_access_enabled():
        raise ws.HTTPException(status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    # ---------- Öffentliche Bewerbung inklusive serverseitig bewerteten Laufbahn-Test ----------
    if action == "submit_application":
        ip = request.client.host if request.client else "unknown"
        # K-01: every error page leads back to the same career form; the browser draft refills it.
        return_career = ws.known_career(career_path)
        form_url = f"/apply?career={ws.quote(return_career)}" if return_career else "/apply"
        back_link = (f'<a href="{form_url}" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">'
                     'Zurück zum Formular – deine Antworten sind noch da</a>')
        login_link = (f'<a href="/apply/login?career={ws.quote(return_career)}" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">'
                      'Neu mit Discord verbinden – deine Antworten bleiben erhalten</a>')
        if ws.rate_limited(f"apply:{ip}"):
            return ws.HTMLResponse(ws.simple_page("⏳", "Zu viele Bewerbungen", "Bitte versuche es später erneut.", back_link), status_code=429)
        if career_path not in ws.APPLICATION_CAREERS or not ws.application_module_states(ws.load_config()).get(career_path, False):
            return ws.HTMLResponse(ws.simple_page("⏸️", "Bewerbungsmodul geschlossen", "Für diese Laufbahn werden aktuell keine Bewerbungen angenommen.", back_link), status_code=403)
        apply_user = ws.verify_session_token(apply_session, ws.TOKEN_APPLY)
        if not apply_user or str(apply_user.get("id")) != str(applicant_id):
            return ws.HTMLResponse(ws.simple_page("🔒", "Discord-Verknüpfung fehlt",
                                            "Deine Sitzung ist abgelaufen oder fehlt. Deine Antworten sind in diesem Browser gespeichert – "
                                            "nach dem erneuten Verbinden mit Discord ist alles wieder da.", login_link), status_code=403)
        eligible, eligibility_status, eligibility_role, eligibility_message = await ws.verify_application_member(
            request, apply_user.get("id")
        )
        if not eligible:
            title = "Bewerbung nicht freigegeben" if eligibility_status == 403 else "Mitgliedschaft gerade nicht prüfbar"
            return ws.HTMLResponse(
                ws.simple_page("🔒", title, eligibility_message, back_link),
                status_code=eligibility_status,
            )
        name = (apply_user.get("global_name") or apply_user.get("username") or applicant_name or "").strip()[:80]
        text = (applicant_text or "").strip()[:2000]
        if not applicant_id or not name or not text:
            return ws.HTMLResponse(ws.simple_page("⚠️", "Angaben fehlen", "Bitte fülle die Motivation und alle Pflichtfelder aus.", back_link), status_code=400)
        try:
            # Die Laufbahnen haben unterschiedliche Testlängen (12/22/30).
            # Antworten anhand der serverseitig definierten Fragezahl aus dem Formular
            # lesen; zusätzliche oder manipulierte Felder können den Score nicht erhöhen.
            submitted_form = await request.form()
            career_definition = ws.APPLICATION_CAREERS.get(career_path or "")
            answer_count = len(career_definition["questions"]) if career_definition else 0
            submitted_answers = [
                str(submitted_form.get(f"answer_{index}", ""))
                for index in range(1, answer_count + 1)
            ]
            test_result = ws.grade_career_test(career_path or "", submitted_answers)
            practical_result = ws.grade_practical_tasks(career_path or "", submitted_form)
        except ValueError as exc:
            return ws.HTMLResponse(ws.simple_page("⚠️", "Online-Test unvollständig", str(exc), back_link), status_code=400)

        # K-04: duplicate check + insert must be one critical section; two concurrent
        # submissions by the same applicant must not create two active applications.
        with ws._io_lock:
            apps = ws.load_json(ws.APPS_FILE, {})
            if any(a.get("user_id") == str(applicant_id) and a.get("status") in {"pending", "interview"}
                   for a in apps.values()):
                return ws.HTMLResponse(ws.simple_page("ℹ️", "Bewerbung liegt bereits vor",
                                                "Deine Bewerbung wird gerade geprüft. Ein weiterer Antrag ist währenddessen nicht möglich.",
                                                back_link))
            app_id_new = f"app_{ws.uuid.uuid4().hex[:10]}"
            apps[app_id_new] = {
                "user_id": str(applicant_id),
                "name": name,
                "text": text,
                "status": "pending",
                "career_path": test_result["career_path"],
                "career_label": test_result["career_label"],
                "test_score": test_result["score"],
                "test_total": test_result["total"],
                "test_percent": test_result["percent"],
                "test_pass_percent": test_result["pass_percent"],
                "test_passed": test_result["passed"],
                "test_details": test_result["details"],
                "test_version": 3,
                "practical_answers": practical_result["answers"],
                "practical_review_status": "pending",
                "practical_version": 1,
                "upvotes": [],
                "downvotes": [],
                "created_at": ws.now_de().strftime("%d.%m.%Y %H:%M"),
            }
            ws.save_json(ws.APPS_FILE, apps)
        await ws.notify_new_application(request, app_id_new, apps[app_id_new])
        await ws.dm_applicant(request, applicant_id, "received", id=app_id_new)  # BOT-10
        result_status = "Bestanden" if test_result["passed"] else "noch nicht bestanden"
        result_text = (
            f"Deine Bewerbung wurde mit der Laufbahn {ws.esc(test_result['career_label'])} gespeichert. "
            f"Online-Test: {test_result['score']}/{test_result['total']} richtig ({test_result['percent']} %), "
            f"Status: {result_status}. Deine Praxisaufgaben wurden ebenfalls gespeichert und werden vom Team manuell geprüft."
        )
        clear_draft = ws.APPLY_DRAFT_CLEAR_SCRIPT.replace("__KEY__", ws.json.dumps(ws.apply_draft_key(applicant_id, career_path)))
        return ws.HTMLResponse(ws.simple_page("✅", "Bewerbung erfolgreich abgesendet!", result_text,
                                        '<a href="/apply" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">Zurück</a>' + clear_draft))

    # ---------- Ab hier: Login + Recht je nach Aktion ----------
    from pulse_permissions import authorize_dashboard_action
    ctx = authorize_dashboard_action(action, request, user_session, ws.auth, ws.ACTION_PERMS)
    guild, config = ctx.guild, ctx.config
    actor, actor_id = ctx.user.get("global_name"), ctx.user["id"]
    is_manager = ctx.perms["can_promote"] or ctx.perms["is_admin"]
    team_role_ids = ws.ordered_team_role_ids(guild, config.get("team_role_ids", []))
    if action == "decide_app" and not (ctx.perms.get("can_manage_applications") or ctx.perms.get("can_promote") or ctx.perms.get("is_admin")):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung.")
    member_url = f"/member/{user_id}" if redirect_to_member and user_id else "/dashboard"
    if return_to == "/me" and action in {"promote", "demote"}:
        member_url = "/me?ingame=ranks#me-ingame"

    # Active safety lockouts also block alternate high-impact dashboard actions.
    if action in {"promote", "demote", "team_kick", "hire", "remove_warn"}:
        actor_member = ctx.member or guild.get_member(int(actor_id)) if str(actor_id).isdigit() else ctx.member
        guard_target = guild.get_member(user_id) if user_id else None
        allowed_safety_action, safety_message = await ws.enforce_team_safety_action_lockout(
            guild, actor_member, guard_target, action, config, source="Dashboard",
        )
        if not allowed_safety_action:
            return ws.back(member_url, safety_message, False)

    # ---------- Manuelle Einstellung über Discord-ID oder Namen ----------
    if action in ('add_note', 'demote', 'hire', 'promote', 'remove_warn', 'team_kick', 'warn_with_proof'):
        return await handle_team_actions(action, action_reason, actor, actor_id, config, ctx, guild, hire_role_id, member_url, note_text, probation_days, target_user_id, team_role_ids, team_roles, user_id, warn_duration_days, warn_id, warn_proof, warn_reason, warn_revoke_reason)
    if action in ('cancel_loa', 'decide_app', 'submit_loa', 'vote_app'):
        return await handle_applications_actions(action, action_reason, actor, actor_id, app_id, ctx, decision, expected_status, guild, hire_role_id, is_manager, loa_end, loa_reason, loa_start, return_to, target_user_id, team_role_ids, user_id, vote)
    if action in ('add_meeting_topic', 'delete_meeting_topic', 'meeting_rsvp', 'reset_support_case_period', 'set_meeting_info'):
        return await handle_meetings_actions(action, actor, actor_id, announce, clear_topics, guild, is_manager, meeting_datetime, meeting_desc, meeting_title, reset_rsvps, rsvp_status, topic_details, topic_id, topic_title)
    if action in ('delete_dashboard_role', 'save_dashboard_role', 'save_role_permissions', 'save_team_roles', 'set_weekly_goal'):
        return await handle_settings_actions(action, actor, actor_id, can_add_notes, can_manage_applications, can_manage_tasks, can_manage_tickets, can_manage_training, can_manage_wiki, can_promote, can_view_analytics, can_view_dashboard, can_warn, config, dashboard_discord_role_ids, dashboard_role_id, dashboard_role_name, guild, role_id, team_role_ids, team_roles, weekly_goal)
    return ws.back("/dashboard")

# =============================================================
# PULSE v4 – ERWEITERTE TEAMOS MODULE
# =============================================================
try:
    from pulse_features import register as register_pulse_features
    register_pulse_features(ws.app)
except Exception as _feature_error:
    print(f"❌ Pulse-v4 Module konnten nicht registriert werden: {_feature_error}")

try:  # Audit #175: Abschlussbericht und interne Notizen für Teamfälle
    from pulse_case_report import register as register_case_report
    register_case_report(ws.app)
except Exception as _case_report_error:
    print(f"❌ Fall-Abschlussbericht konnte nicht registriert werden: {_case_report_error}")

try:  # Audit #106/#176: Academy-Übersicht
    from pulse_academy import register as register_academy
    register_academy(ws.app)
except Exception as _academy_error:
    print(f"❌ Academy konnte nicht registriert werden: {_academy_error}")

try:  # Audit #111/#113: Wiki-Suche und Pflichtlektüre
    from pulse_wiki_pages import register as register_wiki_pages
    register_wiki_pages(ws.app)
except Exception as _wiki_error:
    print(f"❌ Wiki-Zusatz konnte nicht registriert werden: {_wiki_error}")

try:  # Audit #123: zentrale Vorlagenbibliothek
    from pulse_templates_pages import register as register_templates_pages
    register_templates_pages(ws.app)
except Exception as _templates_error:
    print(f"❌ Vorlagenbibliothek konnte nicht registriert werden: {_templates_error}")

try:  # Audit #108: Quizverwaltung
    from pulse_quiz_admin import register as register_quiz_admin
    register_quiz_admin(ws.app)
except Exception as _quiz_error:
    print(f"❌ Quizverwaltung konnte nicht registriert werden: {_quiz_error}")

try:  # Audit #51: Besprechungsmodus
    from pulse_meetings_pages import register as register_meetings_pages
    register_meetings_pages(ws.app)
except Exception as _meetings_error:
    print(f"❌ Besprechungsmodus konnte nicht registriert werden: {_meetings_error}")

try:  # Audit #53: einheitliche Lesebestätigung
    from pulse_ack_pages import register as register_ack_pages
    register_ack_pages(ws.app)
except Exception as _ack_error:
    print(f"❌ Lesebestätigungen konnten nicht registriert werden: {_ack_error}")

try:  # Audit #168: Testserver-Modus
    from pulse_testmode import register as register_testmode
    register_testmode(ws.app)
except Exception as _testmode_error:
    print(f"❌ Testmodus konnte nicht registriert werden: {_testmode_error}")

try:  # Audit #47/#133: Regelwerk-Assistent mit Quellenangaben
    from pulse_rules_lookup import register as register_rules_lookup
    register_rules_lookup(ws.app)
except Exception as _rules_error:
    print(f"❌ Regelwerk-Assistent konnte nicht registriert werden: {_rules_error}")

try:  # Audit #71-#94: Teamplanung, 360°-Teamakte, Entwicklungsziele
    from pulse_teamakte_pages import register as register_teamakte_pages
    register_teamakte_pages(ws.app)
except Exception as _teamakte_error:
    print(f"❌ Teamakte-Module konnten nicht registriert werden: {_teamakte_error}")
try:  # Audit #58/#70: Live-Status und Aktivitätsfeed (Polling)
    from pulse_live import register as register_pulse_live
    register_pulse_live(ws.app)
except Exception as _live_error:
    print(f"❌ Live-Modul konnte nicht registriert werden: {_live_error}")
try:  # Audit #153-#172: Betriebskonsole (nur Administratoren, lesend)
    from pulse_ops_pages import register as register_ops_pages
    register_ops_pages(ws.app)
except Exception as _ops_error:
    print(f"❌ Betriebskonsole konnte nicht registriert werden: {_ops_error}")


try:
    from pulse_pro import register as register_pulse_pro
    register_pulse_pro(ws.app)
except Exception as _pro_error:
    print(f"❌ Pulse Pro Module konnten nicht registriert werden: {_pro_error}")


try:
    from pulse_ultimate import register as register_pulse_ultimate
    register_pulse_ultimate(ws.app)
except Exception as _ultimate_error:
    print(f"❌ Pulse Ultimate Module konnten nicht registriert werden: {_ultimate_error}")

try:
    from pulse_next import register as register_pulse_next
    register_pulse_next(ws.app)
except Exception as _next_error:
    print(f"❌ Pulse TeamOS 2.0 Module konnten nicht registriert werden: {_next_error}")

try:
    from pulse_intelligence import register as register_pulse_intelligence
    register_pulse_intelligence(ws.app)
except Exception as _intelligence_error:
    print(f"❌ Pulse Intelligence Module konnten nicht registriert werden: {_intelligence_error}")

try:
    from pulse_home import register as register_pulse_home
    register_pulse_home(ws.app)
except Exception as _home_error:
    print(f"❌ Mein Pulse konnte nicht registriert werden: {_home_error}")

try:
    import pulse_views
    pulse_views.register(ws.app)
except Exception as _views_error:
    print(f"❌ Gespeicherte Ansichten konnten nicht registriert werden: {_views_error}")

try:
    import pulse_privacy_requests_web
    pulse_privacy_requests_web.register(ws.app)
except Exception as _privacy_requests_error:
    print(f"❌ Datenschutzanfragen konnten nicht registriert werden: {_privacy_requests_error}")

try:
    from pulse_cockpit import register as register_pulse_cockpit
    register_pulse_cockpit(ws.app)
except Exception as _cockpit_error:
    print(f"❌ Leitungs-Cockpit konnte nicht registriert werden: {_cockpit_error}")

try:
    from pulse_social_dashboard import register as register_pulse_social
    register_pulse_social(ws.app)
except Exception as _social_error:
    print(f"❌ Social-Media-Seite konnte nicht registriert werden: {_social_error}")

try:
    from pulse_admin import register as register_pulse_admin
    register_pulse_admin(ws.app)
except Exception as _admin_error:
    print(f"❌ Verwaltungsbereich konnte nicht registriert werden: {_admin_error}")

try:
    from pulse_phase7 import register as register_pulse_phase7
    register_pulse_phase7(ws.app)
except Exception as _phase7_error:
    print(f"❌ Neue Funktionen (Phase 7) konnten nicht registriert werden: {_phase7_error}")

try:
    from pulse_server_control import register as register_pulse_server_control
    register_pulse_server_control(ws.app)
except Exception as _server_control_error:
    print(f"❌ Server Control Center konnte nicht registriert werden: {_server_control_error}")

try:
    from pulse_guard_admin import register as register_pulse_guard_admin
    register_pulse_guard_admin(ws.app)
except Exception as _guard_error:
    print(f"❌ Sicherheitsbereich (AutoMod & Anti-Nuke) konnte nicht registriert werden: {_guard_error}")

try:
    from pulse_factions_dashboard import register as register_pulse_factions
    register_pulse_factions(ws.app)
except Exception as _factions_error:
    print(f"❌ Fraktionsverwaltung konnte nicht registriert werden: {_factions_error}")

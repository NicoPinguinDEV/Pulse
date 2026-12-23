"""Dashboard action dispatch and authorization."""

from pulse_web._compat import bind_legacy_namespace as _bind_legacy_namespace
_bind_legacy_namespace(globals())
del _bind_legacy_namespace

@app.post("/action")
async def handle_action(
    request: Request,
    action: str = Form(...),
    user_id: int = Form(None),
    role_id: int = Form(None),
    redirect_to_member: str = Form(None),
    warn_reason: str = Form(None),
    warn_proof: str = Form(None),
    warn_duration_days: int = Form(7),
    probation_days: int = Form(None),
    warn_id: str = Form(None),
    warn_revoke_reason: str = Form(None),
    action_reason: str = Form(None),
    note_text: str = Form(None),
    loa_start: str = Form(None),
    loa_end: str = Form(None),
    loa_reason: str = Form(None),
    target_user_id: str = Form(None),
    applicant_id: int = Form(None),
    applicant_name: str = Form(None),
    applicant_text: str = Form(None),
    career_path: str = Form(None),
    app_id: str = Form(None),
    vote: str = Form(None),
    decision: str = Form(None),
    return_to: str = Form(None),
    expected_status: str = Form(None),
    hire_role_id: int = Form(None),
    rsvp_status: str = Form(None),
    topic_title: str = Form(None),
    topic_details: str = Form(None),
    topic_id: str = Form(None),
    meeting_title: str = Form(None),
    meeting_datetime: str = Form(None),
    meeting_desc: str = Form(None),
    reset_rsvps: bool = Form(False),
    clear_topics: bool = Form(False),
    announce: bool = Form(False),
    weekly_goal: float = Form(None),
    team_roles: List[int] = Form(default=[]),
    dashboard_role_id: str = Form(None),
    dashboard_role_name: str = Form(None),
    dashboard_discord_role_ids: List[int] = Form(default=[]),
    can_view_dashboard: bool = Form(False),
    can_warn: bool = Form(False),
    can_promote: bool = Form(False),
    can_add_notes: bool = Form(False),
    can_manage_tickets: bool = Form(False),
    can_manage_applications: bool = Form(False),
    can_manage_tasks: bool = Form(False),
    can_manage_training: bool = Form(False),
    can_manage_wiki: bool = Form(False),
    can_view_analytics: bool = Form(False),
    user_session: str = Cookie(None),
    apply_session: str = Cookie(None)
):
    # Old forms may still submit action=kick; it is never a server-membership operation.
    action = normalize_dashboard_action(action)
    # The shared dashboard action route must not bypass the public recruitment release gate.
    if action == "submit_application" and not pulse_public_site.public_access_enabled():
        raise HTTPException(status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    # ---------- Öffentliche Bewerbung inklusive serverseitig bewerteten Laufbahn-Test ----------
    if action == "submit_application":
        ip = request.client.host if request.client else "unknown"
        # K-01: every error page leads back to the same career form; the browser draft refills it.
        return_career = known_career(career_path)
        form_url = f"/apply?career={quote(return_career)}" if return_career else "/apply"
        back_link = (f'<a href="{form_url}" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">'
                     'Zurück zum Formular – deine Antworten sind noch da</a>')
        login_link = (f'<a href="/apply/login?career={quote(return_career)}" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">'
                      'Neu mit Discord verbinden – deine Antworten bleiben erhalten</a>')
        if rate_limited(f"apply:{ip}"):
            return HTMLResponse(simple_page("⏳", "Zu viele Bewerbungen", "Bitte versuche es später erneut.", back_link), status_code=429)
        if career_path not in APPLICATION_CAREERS or not application_module_states(load_config()).get(career_path, False):
            return HTMLResponse(simple_page("⏸️", "Bewerbungsmodul geschlossen", "Für diese Laufbahn werden aktuell keine Bewerbungen angenommen.", back_link), status_code=403)
        apply_user = verify_session_token(apply_session, TOKEN_APPLY)
        if not apply_user or str(apply_user.get("id")) != str(applicant_id):
            return HTMLResponse(simple_page("🔒", "Discord-Verknüpfung fehlt",
                                            "Deine Sitzung ist abgelaufen oder fehlt. Deine Antworten sind in diesem Browser gespeichert – "
                                            "nach dem erneuten Verbinden mit Discord ist alles wieder da.", login_link), status_code=403)
        eligible, eligibility_status, eligibility_role, eligibility_message = await verify_application_member(
            request, apply_user.get("id")
        )
        if not eligible:
            title = "Bewerbung nicht freigegeben" if eligibility_status == 403 else "Mitgliedschaft gerade nicht prüfbar"
            return HTMLResponse(
                simple_page("🔒", title, eligibility_message, back_link),
                status_code=eligibility_status,
            )
        name = (apply_user.get("global_name") or apply_user.get("username") or applicant_name or "").strip()[:80]
        text = (applicant_text or "").strip()[:2000]
        if not applicant_id or not name or not text:
            return HTMLResponse(simple_page("⚠️", "Angaben fehlen", "Bitte fülle die Motivation und alle Pflichtfelder aus.", back_link), status_code=400)
        try:
            # Die Laufbahnen haben unterschiedliche Testlängen (12/22/30).
            # Antworten anhand der serverseitig definierten Fragezahl aus dem Formular
            # lesen; zusätzliche oder manipulierte Felder können den Score nicht erhöhen.
            submitted_form = await request.form()
            career_definition = APPLICATION_CAREERS.get(career_path or "")
            answer_count = len(career_definition["questions"]) if career_definition else 0
            submitted_answers = [
                str(submitted_form.get(f"answer_{index}", ""))
                for index in range(1, answer_count + 1)
            ]
            test_result = grade_career_test(career_path or "", submitted_answers)
            practical_result = grade_practical_tasks(career_path or "", submitted_form)
        except ValueError as exc:
            return HTMLResponse(simple_page("⚠️", "Online-Test unvollständig", str(exc), back_link), status_code=400)

        # K-04: duplicate check + insert must be one critical section; two concurrent
        # submissions by the same applicant must not create two active applications.
        with _io_lock:
            apps = load_json(APPS_FILE, {})
            if any(a.get("user_id") == str(applicant_id) and a.get("status") in {"pending", "interview"}
                   for a in apps.values()):
                return HTMLResponse(simple_page("ℹ️", "Bewerbung liegt bereits vor",
                                                "Deine Bewerbung wird gerade geprüft. Ein weiterer Antrag ist währenddessen nicht möglich.",
                                                back_link))
            app_id_new = f"app_{uuid.uuid4().hex[:10]}"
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
                "created_at": now_de().strftime("%d.%m.%Y %H:%M"),
            }
            save_json(APPS_FILE, apps)
        await notify_new_application(request, app_id_new, apps[app_id_new])
        await dm_applicant(request, applicant_id, "received", id=app_id_new)  # BOT-10
        result_status = "Bestanden" if test_result["passed"] else "noch nicht bestanden"
        result_text = (
            f"Deine Bewerbung wurde mit der Laufbahn {esc(test_result['career_label'])} gespeichert. "
            f"Online-Test: {test_result['score']}/{test_result['total']} richtig ({test_result['percent']} %), "
            f"Status: {result_status}. Deine Praxisaufgaben wurden ebenfalls gespeichert und werden vom Team manuell geprüft."
        )
        clear_draft = APPLY_DRAFT_CLEAR_SCRIPT.replace("__KEY__", json.dumps(apply_draft_key(applicant_id, career_path)))
        return HTMLResponse(simple_page("✅", "Bewerbung erfolgreich abgesendet!", result_text,
                                        '<a href="/apply" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">Zurück</a>' + clear_draft))

    # ---------- Ab hier: Login + Recht je nach Aktion ----------
    required = ACTION_PERMS.get(action)
    if required is None:
        raise HTTPException(status_code=400, detail="Unbekannte Aktion.")
    ctx = auth(request, user_session, perm=None if required == "admin" else required, admin=(required == "admin"))
    guild, config = ctx.guild, ctx.config
    actor, actor_id = ctx.user.get("global_name"), ctx.user["id"]
    is_manager = ctx.perms["can_promote"] or ctx.perms["is_admin"]
    team_role_ids = ordered_team_role_ids(guild, config.get("team_role_ids", []))
    if action == "decide_app" and not (ctx.perms.get("can_manage_applications") or ctx.perms.get("can_promote") or ctx.perms.get("is_admin")):
        raise HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung.")
    member_url = f"/member/{user_id}" if redirect_to_member and user_id else "/dashboard"

    # Active safety lockouts also block alternate high-impact dashboard actions.
    if action in {"promote", "demote", "team_kick", "hire", "remove_warn"}:
        actor_member = ctx.member or guild.get_member(int(actor_id)) if str(actor_id).isdigit() else ctx.member
        guard_target = guild.get_member(user_id) if user_id else None
        allowed_safety_action, safety_message = await enforce_team_safety_action_lockout(
            guild, actor_member, guard_target, action, config, source="Dashboard",
        )
        if not allowed_safety_action:
            return back(member_url, safety_message, False)

    # ---------- Manuelle Einstellung über Discord-ID oder Namen ----------
    if action == "hire":
        query = (target_user_id or "").strip()
        action_reason = (action_reason or "").strip()[:500]
        if not query:
            return back("/team", "Bitte gib eine Discord-Nutzer-ID oder einen Discord-Namen ein.", False)
        if not action_reason:
            return back("/team", "Bitte gib einen Pflichtgrund für die Einstellung an.", False)
        if not hire_role_id:
            return back("/team", "Bitte wähle eine Teamrolle aus.", False)

        role = guild.get_role(hire_role_id)
        configured_team_role_ids = set(team_role_ids)
        if role is None or role.id not in configured_team_role_ids or role.managed or role.is_default():
            return back("/team", "Die ausgewählte Rolle ist keine gültige, konfigurierte Teamrolle.", False)
        if not guild.me:
            return back("/team", "Der Bot ist auf diesem Discord-Server noch nicht vollständig verfügbar.", False)
        if not guild.me.guild_permissions.manage_roles:
            return back("/team", "Dem Bot fehlt die Berechtigung 'Rollen verwalten'.", False)
        if role.position >= guild.me.top_role.position:
            return back("/team", "Der Bot muss in der Rollenliste über der ausgewählten Teamrolle stehen.", False)

        lookup = query
        if lookup.startswith("<@") and lookup.endswith(">"):
            lookup = lookup[2:-1].lstrip("!").strip()
        target = None
        if lookup.isdigit():
            target_id = int(lookup)
            target = guild.get_member(target_id)
            if target is None:
                try:
                    target = await guild.fetch_member(target_id)
                except discord.NotFound:
                    return back("/team", "Diese Discord-ID gehört zu keinem Mitglied dieses Servers. Bitte prüfe die ID und lade die Person zuerst auf den Server ein.", False)
                except discord.Forbidden:
                    return back("/team", "Discord verweigert das Abrufen dieses Mitglieds. Bitte prüfe die Bot-Berechtigungen.", False)
                except discord.HTTPException:
                    return back("/team", "Das Discord-Mitglied konnte gerade nicht geladen werden. Bitte versuche es erneut.", False)
        else:
            name_query = lookup.lstrip("@").strip().casefold()
            if not name_query:
                return back("/team", "Bitte gib einen gültigen Discord-Namen ein.", False)
            try:
                if not getattr(guild, "chunked", True):
                    await guild.chunk(cache=True)
            except (discord.Forbidden, discord.HTTPException):
                pass
            pool = [m for m in list(getattr(guild, "members", []) or []) if not m.bot]
            lookup_fields = (
                lambda m: str(getattr(m, "name", "") or "").casefold(),
                lambda m: str(getattr(m, "global_name", "") or "").casefold(),
                lambda m: str(getattr(m, "display_name", "") or "").casefold(),
            )
            for field in lookup_fields:
                exact = [m for m in pool if field(m) == name_query]
                if exact:
                    target = exact[0] if len(exact) == 1 else None
                    if len(exact) > 1:
                        examples = ", ".join(f"{m.display_name} (ID {m.id})" for m in exact[:5])
                        return back("/team", f"Der Name ist nicht eindeutig. Bitte verwende die Discord-ID. Treffer: {examples}", False)
                    break
            if target is None:
                partial = [
                    m for m in pool
                    if any(name_query in field(m) for field in lookup_fields)
                ]
                unique_partial = {m.id: m for m in partial}
                if len(unique_partial) == 1:
                    target = next(iter(unique_partial.values()))
                elif len(unique_partial) > 1:
                    examples = ", ".join(f"{m.display_name} (ID {m.id})" for m in list(unique_partial.values())[:5])
                    return back("/team", f"Mehrere Discord-Mitglieder passen zu dieser Eingabe. Bitte verwende die ID. Treffer: {examples}", False)

        if target is None:
            return back("/team", "Kein passendes Discord-Mitglied gefunden. Nutze am besten die Nutzer-ID oder prüfe, ob die Person bereits auf dem Server ist.", False)
        if target.bot or target.id == guild.owner_id or str(target.id) == str(actor_id):
            return back("/team", "Bots, der Serverinhaber und du selbst können nicht über diese Funktion eingestellt werden.", False)
        if target.top_role.position >= guild.me.top_role.position:
            return back("/team", "Der Bot kann dieses Mitglied wegen der Discord-Rollenhierarchie nicht verwalten. Die Bot-Rolle muss über der höchsten Rolle der Person stehen.", False)
        if any(r.id in configured_team_role_ids for r in target.roles):
            return back("/team", f"{target.display_name} besitzt bereits eine Teamrolle. Verwende stattdessen die Rollenverwaltung.", False)

        selected_rank = team_role_ids.index(role.id)
        actor_rank = team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
        if not ctx.perms.get("is_admin") and actor_rank <= selected_rank:
            return back("/team", "Du darfst niemanden auf deinen eigenen Rang oder einen höheren Rang einstellen.", False)

        # The selected rank stays the only rank role. The other roles are a deterministic
        # membership/level bundle and are deliberately not added to team_role_ids.
        from pulse_hire_roles import manual_hire_role_ids

        automatic_role_ids = manual_hire_role_ids(role.name)
        if not automatic_role_ids:
            return back("/team", "Für diese Teamrolle ist keine sichere Ebenen-Zuordnung hinterlegt. Bitte die Teamrollen-Zuordnung prüfen.", False)

        automatic_roles = []
        for automatic_role_id in automatic_role_ids:
            automatic_role = guild.get_role(automatic_role_id)
            if automatic_role is None or automatic_role.managed or automatic_role.is_default():
                return back(
                    "/team",
                    f"Eine benötigte Team-/Ebenenrolle ({automatic_role_id}) fehlt oder kann nicht vergeben werden. Es wurde nichts geändert.",
                    False,
                )
            if automatic_role.position >= guild.me.top_role.position:
                return back(
                    "/team",
                    f"Die Bot-Rolle muss über der zusätzlichen Team-/Ebenenrolle {automatic_role.name} stehen. Es wurde nichts geändert.",
                    False,
                )
            if (
                not ctx.perms.get("is_admin")
                and getattr(getattr(automatic_role, "permissions", None), "administrator", False)
            ):
                return back(
                    "/team",
                    f"Die zusätzliche Rolle {automatic_role.name} besitzt Administratorrechte und darf nicht automatisch vergeben werden.",
                    False,
                )
            if automatic_role.id != role.id:
                automatic_roles.append(automatic_role)

        hire_role_bundle = [role, *automatic_roles]
        existing_role_ids = {member_role.id for member_role in target.roles}
        roles_to_add = [hire_role for hire_role in hire_role_bundle if hire_role.id not in existing_role_ids]
        assigned_role_names = ", ".join(hire_role.name for hire_role in hire_role_bundle)

        async def rollback_partial_hire_roles():
            current_role_ids = {member_role.id for member_role in target.roles}
            partial = [
                hire_role for hire_role in roles_to_add
                if hire_role.id not in existing_role_ids and hire_role.id in current_role_ids
            ]
            if not partial:
                return True
            try:
                await target.remove_roles(
                    *partial,
                    reason=f"Rücknahme unvollständiger Teameinstellung durch {actor}: {action_reason}",
                )
                return True
            except (discord.Forbidden, discord.HTTPException):
                return False

        try:
            if roles_to_add:
                await target.add_roles(
                    *roles_to_add,
                    reason=f"Manuelle Teameinstellung durch {actor}: {action_reason}",
                )
        except discord.Forbidden:
            rolled_back = await rollback_partial_hire_roles()
            message = (
                "Discord hat die Rollenänderung verweigert. Teilweise gesetzte Rollen wurden zurückgenommen."
                if rolled_back else
                "Discord hat die Rollenänderung verweigert; eine teilweise Vergabe konnte nicht vollständig zurückgenommen werden. Bitte Mitgliedsrollen prüfen."
            )
            return back("/team", message, False)
        except discord.HTTPException:
            rolled_back = await rollback_partial_hire_roles()
            message = (
                "Die Teamrollen konnten gerade nicht vollständig vergeben werden. Teilweise gesetzte Rollen wurden zurückgenommen."
                if rolled_back else
                "Die Rollenvergabe ist fehlgeschlagen und eine teilweise Vergabe konnte nicht vollständig zurückgenommen werden. Bitte Mitgliedsrollen prüfen."
            )
            return back("/team", message, False)

        hired_at = now_de().isoformat(timespec="seconds")
        audit_ref = log_audit(
            actor, actor_id, "Manuelle Einstellung",
            f"{target.display_name} ({target.id}) -> {assigned_role_names} · Grund: {action_reason}",
        )
        team_db = load_json(DATA_FILE, {})
        team_entry = user_entry(team_db, str(target.id))
        team_entry["team_since"] = hired_at
        team_entry["manual_hire_by"] = str(actor)
        team_entry["manual_hire_reason"] = action_reason
        store_employment_event(team_entry, build_employment_event(
            user_id=target.id,
            hired_at=hired_at,
            actor_id=actor_id,
            source="manual_hire",
            audit_ref=audit_ref,
            career_path=team_entry.get("career_path"),
        ))
        save_json(DATA_FILE, team_db)

        await send_dm_notification(
            target,
            f"🎉 Du wurdest von **{guild.name}** in das Team aufgenommen. Deine neue Teamrolle: **{role.name}**. "
            f"Zugehörige Team- und Ebenenrollen: **{', '.join(r.name for r in automatic_roles)}**. Bei Fragen wende dich bitte an die Führungsebene."
        )
        await send_team_update_embed(
            guild,
            "🎉 Team-Update: Manuelle Einstellung",
            f"{target.mention} wurde manuell in das Team aufgenommen.",
            _pulse_color("success"),
            target=target.mention,
            action="Manuelle Einstellung",
            actor=actor,
            fields=[
                ("Teamrolle", role.mention, True),
                ("Zugehörige Team-/Ebenenrollen", ", ".join(r.mention for r in automatic_roles), False),
                ("Discord-ID", str(target.id), True),
                ("Grund", action_reason, False),
                ("Zeitpunkt", now_de().strftime("%d.%m.%Y %H:%M"), True),
            ],
            thumbnail=target.display_avatar.url,
        )
        return back(
            "/team",
            f"{target.display_name} wurde mit {role.name} und {len(automatic_roles)} zugehörigen Team-/Ebenenrollen erfolgreich eingestellt.",
        )

    # ---------- Befördern / Degradieren / Kicken ----------
    if action in ("promote", "demote", "team_kick"):
        member = guild.get_member(user_id) if user_id else None
        if not member:
            return back("/team", "Mitglied nicht gefunden.", False)
        if str(member.id) == actor_id:
            return back(member_url, "Du kannst diese Aktion nicht bei dir selbst ausführen.", False)
        if member.id == guild.owner_id or member.bot:
            return back(member_url, "Dieses Mitglied kann nicht bearbeitet werden.", False)
        actor_idx = team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
        target_idx = team_rank(member, team_role_ids, guild)
        if not ctx.perms["is_admin"] and actor_idx <= target_idx:
            return back(member_url, "Du kannst nur Mitglieder mit niedrigerem Rang bearbeiten.", False)

        action_reason = (action_reason or "").strip()[:500]
        if action in ("promote", "demote", "team_kick") and not action_reason:
            return back(member_url, "Bitte einen Grund für die Maßnahme angeben.", False)
        if action == "promote" and probation_days not in VALID_PROBATION_DAYS:
            return back(member_url, "Für jede Beförderung muss eine Probezeit von 3 oder 7 Tagen ausgewählt werden.", False)

        # DATA-3: one rank action per member at a time (per-target lock, no global lock) and no replay of the same
        # action right after it ran – a double click or repeated POST must not promote/demote twice, because the rank
        # is derived from the (possibly stale) member cache. Check + acquire have no await in between (atomic).
        rank_lock = _rank_target_lock(guild.id, member.id)
        if rank_lock.locked():
            return back(member_url, "Für dieses Mitglied läuft gerade eine Rang-Aktion. Bitte kurz warten.", False)
        if _rank_action_replayed(guild.id, member.id, action):
            return back(member_url, "Diese Aktion wurde für dieses Mitglied gerade erst ausgeführt. "
                                    "Zur Sicherheit bitte einen Moment warten und das Ergebnis prüfen.", False)
        await rank_lock.acquire()
        try:
            if action == "team_kick":
                if not guild.me:
                    return back(member_url, "Der Bot ist auf diesem Server noch nicht verfügbar.", False)

                team_roles = [role for role in member.roles if role.id in team_role_ids and not role.is_default()]
                if not team_roles:
                    return back(member_url, "Dieses Mitglied hat keine Teamrolle mehr.", False)

                # One shared, fail-closed implementation performs every role and hierarchy check
                # before making the single role update. It never calls Member.kick().
                kick_result = await apply_team_kick_role_reset(
                    guild, member, config, f"Dashboard durch {actor}: {action_reason}",
                    actor=ctx.member, actor_is_admin=bool(ctx.perms.get("is_admin")),  # AUTHZ-6
                )
                if not kick_result.get("ok"):
                    return back(
                        member_url,
                        str(kick_result.get("message") or "Team-Entfernung wurde sicherheitshalber abgebrochen."),
                        False,
                    )

                keep_roles = kick_result.get("keep_roles", [])
                removed_role_names = kick_result.get("removed_roles", [])
                keep_role_names = ", ".join(role.name for role in keep_roles)
                await send_dm_notification(
                    member,
                    f"❌ Du wurdest aus dem Team von **{guild.name}** entfernt. "
                    f"Du bleibst auf dem Discord-Server und behältst {keep_role_names}. Grund: {action_reason}",
                )
                await send_team_update_embed(
                    guild,
                    "🚪 Team-Update: Team-Kick",
                    f"{member.mention} wurde aus dem BOCHUM-RP-Team entfernt. "
                    "Die Person bleibt weiterhin auf dem Discord-Server.",
                    _pulse_color("danger"),
                    target=member.mention,
                    action="Team-Kick",
                    actor=actor,
                    fields=[
                        ("Entfernte Rollen", ", ".join(removed_role_names) if removed_role_names else "Keine zusätzlichen Rollen", False),
                        ("Verbleibende Rollen", ", ".join(role.mention for role in keep_roles), False),
                        ("Grund", action_reason, False),
                    ],
                    thumbnail=member.display_avatar.url,
                )
                log_audit(
                    actor,
                    actor_id,
                    "Team-Kick",
                    f"{member.display_name}: entfernte Rollen {', '.join(removed_role_names)} · "
                    f"behalten {keep_role_names} · Grund: {action_reason}",
                )
                return back(
                    "/team",
                    f"{member.display_name} wurde aus dem BOCHUM-RP-Team entfernt. "
                    "Das Mitglied bleibt auf dem Discord-Server.",
                )

            if action == "promote":
                new_idx = target_idx + 1
                if new_idx >= len(team_role_ids):
                    return back(member_url, "Höchster Rang bereits erreicht.", False)
                if not ctx.perms["is_admin"] and new_idx >= actor_idx:
                    return back(member_url, "Du kannst nicht auf deinen eigenen Rang oder höher befördern.", False)
                new_role = guild.get_role(team_role_ids[new_idx])
                if not new_role:
                    return back(member_url, "Die Zielrolle existiert nicht mehr (Team-Rollen in den Einstellungen prüfen).", False)
                old = [r for r in member.roles if r.id in team_role_ids and r.id != new_role.id]
                previous_role = max(old, key=lambda role: role.position) if old else None
                if previous_role is None:
                    return back(member_url, "Für eine Beförderung wurde keine vorherige Teamrolle gefunden. Bitte Teamrollen prüfen.", False)
                await member.add_roles(new_role, reason=f"Beförderung durch {actor}: {action_reason}")
                if old:
                    await member.remove_roles(*old, reason=f"Beförderung durch {actor}: {action_reason}")

                await finish_promotion(  # BOT-05: same follow-up as /promote
                    guild, member=member, previous_role=previous_role, new_role=new_role, probation_days=probation_days,
                    actor_name=actor, actor_id=actor_id, reason=action_reason, source="Dashboard",
                )
                return back(member_url, f"{member.display_name} wurde zum {new_role.name} befördert; Probezeit: {probation_days} Tage.")

            # demote
            if target_idx < 0:
                return back(member_url, "Dieses Mitglied hat keine Team-Rolle.", False)
            old = [r for r in member.roles if r.id in team_role_ids]
            new_idx = target_idx - 1
            if new_idx >= 0:
                new_role = guild.get_role(team_role_ids[new_idx])
                if not new_role:
                    return back(member_url, "Die Zielrolle existiert nicht mehr (Team-Rollen in den Einstellungen prüfen).", False)
                await member.add_roles(new_role, reason=f"Degradierung durch {actor}: {action_reason}")
                await member.remove_roles(*[r for r in old if r.id != new_role.id], reason=f"Degradierung durch {actor}: {action_reason}")
                await finish_demotion(  # BOT-05: same follow-up as /demote
                    guild, member=member, previous_role=old[0] if old else None, new_role=new_role,
                    actor_name=actor, actor_id=actor_id, reason=action_reason, source="Dashboard",
                )
                return back(member_url, f"{member.display_name} wurde zum {new_role.name} degradiert.")
            await member.remove_roles(*old, reason=f"Degradierung durch {actor}")
            await finish_demotion(guild, member=member, previous_role=old[0] if old else None, new_role=None,
                                  actor_name=actor, actor_id=actor_id, reason=action_reason, source="Dashboard")
            return back(member_url, f"{member.display_name} wurde aus dem Team-Rang entfernt.")
        except discord.Forbidden:
            return back(member_url, "Dem Bot fehlen Rechte – seine Rolle muss über den Team-Rollen stehen.", False)
        except Exception as e:
            print(f"Rang-Aktion fehlgeschlagen: {e}")
            return back(member_url, "Aktion fehlgeschlagen (Details in der Bot-Konsole).", False)
        finally:
            rank_lock.release()

    # ---------- Verwarnungen ----------
    if action == "warn_with_proof":
        if not user_id or not (warn_reason or "").strip():
            return back(member_url, "Bitte einen Grund angeben.", False)
        result = await issue_team_warning(  # BOT-05: same logic as /warn
            guild, actor_member=ctx.member or guild.get_member(int(actor_id)), actor_name=actor, actor_id=actor_id,
            member=guild.get_member(user_id), reason=warn_reason, duration_days=warn_duration_days, proof=warn_proof,
            config=config, actor_is_admin=bool(ctx.perms.get("is_admin")), source="Dashboard",
        )
        return back(member_url, result["message"], result["ok"])

    if action == "remove_warn":
        if not user_id or not warn_id:
            return back(member_url, "Ungültige Anfrage.", False)
        result = await revoke_team_warning(  # BOT-05: same logic as /warn-remove
            guild, member=guild.get_member(user_id), warn_id=warn_id, revoke_reason=warn_revoke_reason,
            actor_name=actor, actor_id=actor_id, config=config,
            actor_member=ctx.member or guild.get_member(int(actor_id)), actor_is_admin=bool(ctx.perms.get("is_admin")),
        )
        return back(member_url, result["message"], result["ok"])


    if action == "add_note":
        note = (note_text or "").strip()[:500]
        if not user_id or not note:
            return back(member_url, "Notiz ist leer.", False)

        # Resolve the submitted ID against this guild before touching the personnel file.
        target = guild.get_member(int(user_id))
        if target is None or getattr(target, "bot", False):
            return back("/team", "Teammitglied wurde nicht gefunden.", False)
        configured_role_ids = set(team_role_ids)
        if (
            configured_role_ids
            and str(target.id) != str(actor_id)
            and not any(
                getattr(role, "id", None) in configured_role_ids
                for role in (getattr(target, "roles", ()) or ())
            )
        ):
            return back("/team", "Interne Notizen können nur für Teammitglieder erstellt werden.", False)

        team_db = load_json(DATA_FILE, {})
        if not isinstance(team_db, dict):
            return back(member_url, "Die Teamakte konnte nicht geladen werden.", False)
        entry = user_entry(team_db, str(target.id))
        tracker = track_member_entry(target.id, entry)
        entry["notes"].append(f"[{now_de().strftime('%d.%m.%Y')}] {note} (von {actor})")
        # K-04: merge this note into the latest entry so concurrent updates are not overwritten.
        tracker.commit()
        log_audit(actor, actor_id, "Notiz Erstellt", f"User-ID {target.id}: {note}")
        return back(member_url, "Notiz gespeichert.")

    # ---------- Abmeldungen ----------
    if action == "submit_loa":
        target = user_id or int(actor_id)
        if str(target) != actor_id and not is_manager:
            return back("/loa", "Du kannst nur dich selbst abmelden.", False)
        if str(target) != actor_id and _loa_rank_problem(ctx, guild, team_role_ids, target):
            return back("/loa", "Du darfst nur Mitglieder unterhalb deines eigenen Teamrangs abmelden.", False)
        try:
            d_start = datetime.strptime(loa_start or "", "%Y-%m-%d").date()
            d_end = datetime.strptime(loa_end or "", "%Y-%m-%d").date()
        except ValueError:
            return back("/loa", "Ungültiges Datum.", False)
        if d_end < d_start:
            return back("/loa", "Das Enddatum liegt vor dem Startdatum.", False)
        if d_end < now_de().date():
            return back("/loa", "Das Enddatum liegt in der Vergangenheit.", False)
        m = guild.get_member(target)
        display_n = m.display_name if m else f"User-{target}"
        conn = sqlite3.connect(DB_ABMELDUNGEN)
        # Named columns: migrated databases have 'von' appended at the end, so a
        # positional insert stored the end date as original_nick (nickname became a date).
        # original_nick is the real Discord nickname, like the slash command stores it.
        conn.execute(
            "INSERT OR REPLACE INTO abmeldungen(user_id,user_name,grund,von,bis,original_nick,guild_id) VALUES (?,?,?,?,?,?,?)",
            (target, display_n, (loa_reason or "Kein Grund").strip()[:300], loa_start, loa_end,
             (m.nick if m else None), GUILD_ID),
        )
        conn.commit()
        conn.close()
        log_audit(actor, actor_id, "LOA Eingetragen", f"{display_n} bis {loa_end}")
        return back("/loa", f"Abmeldung für {display_n} gespeichert.")

    if action == "cancel_loa":
        try:
            target = int(target_user_id)
        except (TypeError, ValueError):
            return back("/loa", "Ungültige Anfrage.", False)
        if str(target) != actor_id and not is_manager:
            return back("/loa", "Du kannst nur deine eigene Abmeldung beenden.", False)
        if str(target) != actor_id and _loa_rank_problem(ctx, guild, team_role_ids, target):
            return back("/loa", "Du darfst nur Abmeldungen von Mitgliedern unterhalb deines eigenen Teamrangs beenden.", False)
        conn = sqlite3.connect(DB_ABMELDUNGEN)
        conn.execute("DELETE FROM abmeldungen WHERE user_id = ?", (target,))
        conn.commit()
        conn.close()
        log_audit(actor, actor_id, "LOA Storniert", f"User-ID {target}")
        return back("/loa", "Abmeldung beendet.")

    # ---------- Bewerbungen ----------
    if action == "vote_app":
        apps = load_json(APPS_FILE, {})
        item = apps.get(app_id or "")
        if not item or item.get("status") != "pending" or vote not in ("up", "down"):
            return back("/applications", "Bewerbung nicht mehr offen.", False)
        for key in ("upvotes", "downvotes"):
            item[key] = [u for u in item.get(key, []) if u != actor_id]
        item["upvotes" if vote == "up" else "downvotes"].append(actor_id)
        save_json(APPS_FILE, apps)
        return back("/applications")

    if action == "decide_app":
        import pulse_board
        app_return = pulse_board.safe_return(return_to)  # the recruiting board may be the return target, nothing else
        async with APPLICATION_DECISION_LOCK:
            apps = load_json(APPS_FILE, {})
            item = apps.get(app_id or "")
            if not item or (item.get("guild_id") not in (None, "") and str(item.get("guild_id")) != str(guild.id)):
                return back(app_return, "Bewerbung nicht gefunden.", False)

            original_item = copy.deepcopy(item)
            current_status = str(item.get("status") or "")
            stale_message = pulse_board.stale_reason(item, expected_status)
            if stale_message:
                return back(app_return, stale_message, False)
            if decision not in pulse_board.allowed_decisions(current_status):
                return back(app_return, "Diese Entscheidung passt nicht zum aktuellen Bewerbungsstatus.", False)
            import pulse_application_review as app_review
            gate_message = app_review.decision_gate(item, app_review.normalize_policy(get_setting_safe(app_review.POLICY_KEY)))
            if gate_message:
                return back(app_return, gate_message, False)

            def store_item() -> None:
                # Merge only fields changed by this decision. Concurrent reviews, votes,
                # reminder flags and history entries on the same application stay intact.
                from pulse_applications_repository import ApplicationRepositoryConflict

                try:
                    get_applications_repository().update_entry(
                        app_id,
                        expected_status=current_status,
                        before=original_item,
                        updated=item,
                    )
                except ApplicationRepositoryConflict as exc:
                    raise HTTPException(
                        status_code=409,
                        detail="Die Bewerbung wurde während der Discord-Aktion verändert. Bitte Status und Teamrolle prüfen und die Seite neu laden.",
                    ) from exc

            applicant = None
            try:
                applicant = guild.get_member(int(item.get("user_id")))
            except Exception:
                applicant = None

            action_reason = (action_reason or "").strip()[:500]
            if not action_reason:
                return back(app_return, "Bitte einen Grund bzw. eine Gesprächsnotiz angeben.", False)

            if decision == "accept":
                # Erste Annahme = Einladung zum Bewerbungsgespräch. Das ist ausdrücklich
                # KEINE Einstellung; die Team-Einstiegsrolle wird erst nach dem Gespräch vergeben.
                if not applicant:
                    return back(app_return, "Der Bewerber ist nicht mehr auf dem Discord-Server.", False)
                application_role = guild.get_role(APPLICATION_ROLE_ID)
                if application_role is None:
                    return back(
                        "/applications",
                        f"Die Bewerberolle {APPLICATION_ROLE_ID} wurde auf Discord nicht gefunden. Bitte die Rolle prüfen.",
                        False,
                    )
                if application_role.is_default() or application_role.managed:
                    return back(app_return, "Die Bewerberolle ist nicht verwaltbar.", False)
                if guild.me and (
                    not guild.me.guild_permissions.manage_roles
                    or application_role.position >= guild.me.top_role.position
                ):
                    return back(
                        "/applications",
                        "Der Bot benötigt „Rollen verwalten“ und muss in der Rollen-Hierarchie über der Bewerberolle stehen.",
                        False,
                    )
                try:
                    if application_role not in applicant.roles:
                        await applicant.add_roles(
                            application_role,
                            reason=f"Zum Bewerbungsgespräch eingeladen durch {actor}: {action_reason}",
                        )
                except discord.Forbidden:
                    return back(app_return, "Discord hat die Bewerberolle verweigert. Bitte Bot-Rechte und Rollen-Hierarchie prüfen.", False)
                except discord.HTTPException as exc:
                    print(f"Bewerberolle für {applicant.id} konnte nicht vergeben werden: {exc}")
                    return back(app_return, "Die Bewerberolle konnte wegen eines Discord-Fehlers nicht vergeben werden.", False)

                invited_at = now_de().strftime("%d.%m.%Y %H:%M")
                item["status"] = "interview"
                item["application_role_id"] = application_role.id
                item["application_role"] = application_role.name
                item["interview_invited_by"] = actor
                item["interview_invited_at"] = invited_at
                item["interview_invitation_reason"] = action_reason
                store_item()
                import pulse_app_comms  # BOT-10: resolve from the central versioned library, legacy fallback
                resolved = pulse_app_comms.resolve_for_guild("interview", str(guild.id),
                                                               server=guild.name, rolle=application_role.name, id=app_id)
                await send_applicant_notice(
                    applicant, resolved["text"], app_id=app_id, kind="interview", actor_id=actor_id, actor_name=actor,
                    template_ref=resolved["template_ref"],
                )
                await send_team_update_embed(
                    guild,
                    "🎙️ Bewerbungsgespräch erforderlich",
                    f"{applicant.mention} wurde zum verpflichtenden Bewerbungsgespräch eingeladen. Eine Einstellung ist noch nicht erfolgt.",
                    _pulse_color("info"),
                    target=applicant.mention,
                    action="Zum Bewerbungsgespräch eingeladen",
                    actor=actor,
                    fields=[
                        ("Bewerberolle", application_role.mention, True),
                        ("Laufbahn", item.get("career_label", "Nicht angegeben"), True),
                        ("Bewerbung", app_id or "—", True),
                        ("Grund / Hinweis", action_reason, False),
                        ("Eingeladen am", invited_at, True),
                    ],
                    thumbnail=applicant.display_avatar.url,
                )
                log_audit(
                    actor,
                    actor_id,
                    "Bewerbungsgespräch eingeladen",
                    f"{applicant.display_name} ({applicant.id}) erhielt Bewerberolle {application_role.id}; noch keine Einstellung. Grund: {action_reason}",
                )
                return back(app_return, f"{applicant.display_name} wurde zum Bewerbungsgespräch eingeladen. Noch keine Teamrolle vergeben.")

            if decision == "hire_after_interview":
                if current_status != "interview" or not item.get("interview_invited_at"):
                    return back(app_return, "Vor der Einstellung muss die Einladung zum Bewerbungsgespräch dokumentiert sein.", False)
                if not applicant:
                    return back(app_return, "Der Bewerber ist nicht mehr auf dem Discord-Server.", False)
                configured_roles = [
                    guild.get_role(rid) for rid in team_role_ids
                    if str(rid) != str(APPLICATION_ROLE_ID)
                ]
                configured_roles = [r for r in configured_roles if r and not r.managed]
                role = guild.get_role(hire_role_id) if hire_role_id else (
                    min(configured_roles, key=lambda r: r.position) if configured_roles else None
                )
                if role is None or role.id not in team_role_ids or role.id == APPLICATION_ROLE_ID:
                    return back(app_return, "Bitte nach dem Bewerbungsgespräch eine gültige Team-Einstiegsrolle auswählen.", False)
                # SEC-07: hire_role_id comes from the form – same rank rule as action=hire: nobody (but admins)
                # hires onto the own rank or higher, and nobody hires themselves.
                if str(applicant.id) == str(actor_id):
                    return back(app_return, "Du kannst dich nicht selbst einstellen.", False)
                ordered_ids = ordered_team_role_ids(guild, team_role_ids)
                selected_rank = ordered_ids.index(role.id) if role.id in ordered_ids else len(ordered_ids)
                actor_rank = team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
                if not ctx.perms.get("is_admin") and actor_rank <= selected_rank:
                    return back(app_return, "Du darfst niemanden auf deinen eigenen Rang oder einen höheren Rang einstellen.", False)
                application_role = guild.get_role(APPLICATION_ROLE_ID)
                if guild.me and (
                    not guild.me.guild_permissions.manage_roles
                    or role.position >= guild.me.top_role.position
                    or (application_role and application_role.position >= guild.me.top_role.position)
                ):
                    return back(
                        "/applications",
                        "Der Bot benötigt „Rollen verwalten“ und muss über der Team-Einstiegsrolle und der Bewerberolle stehen.",
                        False,
                    )
                # Ein Rollen-Edit ersetzt die Teamrangrolle und entfernt die Bewerberolle
                # in einem Discord-Aufruf, während alle anderen Rollen erhalten bleiben.
                remove_role_ids = set(team_role_ids) | {APPLICATION_ROLE_ID}
                roles_to_keep = [r for r in applicant.roles if r.id not in remove_role_ids]
                roles_to_keep.append(role)
                try:
                    await applicant.edit(
                        roles=roles_to_keep,
                        reason=f"Einstellung nach Bewerbungsgespräch durch {actor}: {action_reason}",
                    )
                except discord.Forbidden:
                    return back(app_return, "Discord hat die Einstellung verweigert. Bitte Bot-Rechte und Rollen-Hierarchie prüfen.", False)
                except discord.HTTPException as exc:
                    print(f"Einstellung nach Bewerbungsgespräch für {applicant.id} fehlgeschlagen: {exc}")
                    return back(app_return, "Die Einstellung konnte wegen eines Discord-Fehlers nicht durchgeführt werden.", False)

                hired_time = now_de()
                hired_at = hired_time.isoformat(timespec="seconds")
                decided_at = hired_time.strftime("%d.%m.%Y %H:%M")
                item["status"] = "hired"
                item["hired_role_id"] = role.id
                item["hired_role"] = role.name
                item["application_role_id"] = APPLICATION_ROLE_ID
                item["interview_completed_by"] = actor
                item["interview_completed_at"] = decided_at
                item["decision_reason"] = action_reason
                item["decided_by"] = actor
                item["decided_at"] = decided_at
                audit_ref = log_audit(
                    actor, actor_id, "Einstellung nach Bewerbungsgespräch",
                    f"{applicant.display_name} -> {role.name}; Bewerberolle {APPLICATION_ROLE_ID} entfernt. Grund: {action_reason}",
                )
                team_db = load_json(DATA_FILE, {})
                team_entry = user_entry(team_db, str(applicant.id))
                team_entry["team_since"] = hired_at
                if item.get("career_path"):
                    team_entry["career_path"] = item.get("career_path")
                    team_entry["career_label"] = item.get("career_label")
                    team_entry["application_test_percent"] = item.get("test_percent")
                    team_entry["application_test_passed"] = item.get("test_passed")
                store_employment_event(team_entry, build_employment_event(
                    user_id=applicant.id,
                    hired_at=hired_at,
                    actor_id=actor_id,
                    source="application_interview",
                    audit_ref=audit_ref,
                    career_path=item.get("career_path"),
                ))
                save_json(DATA_FILE, team_db)
                store_item()
                import pulse_app_comms  # BOT-10
                resolved = pulse_app_comms.resolve_for_guild("hired", str(guild.id), server=guild.name, rolle=role.name, id=app_id)
                await send_applicant_notice(
                    applicant, resolved["text"], app_id=app_id, kind="hired", actor_id=actor_id, actor_name=actor,
                    template_ref=resolved["template_ref"],
                )
                await send_team_update_embed(
                    guild,
                    "🎉 Team-Update: Einstellung nach Bewerbungsgespräch",
                    f"{applicant.mention} wurde nach dem verpflichtenden Bewerbungsgespräch eingestellt.",
                    _pulse_color("success"),
                    target=applicant.mention,
                    action="Einstellung nach Bewerbungsgespräch",
                    actor=actor,
                    fields=[
                        ("Einstiegsrolle", role.mention, True),
                        ("Bewerberolle", f"Entfernt (<@&{APPLICATION_ROLE_ID}>)", True),
                        ("Bewerbung", app_id or "—", True),
                        ("Gesprächsnotiz / Grund", action_reason, False),
                        ("Zeitpunkt", decided_at, True),
                    ],
                    thumbnail=applicant.display_avatar.url,
                )
                return back(app_return, f"{applicant.display_name} wurde nach dem Bewerbungsgespräch als {role.name} eingestellt.")

            if decision == "reject_after_interview" and applicant:
                application_role = guild.get_role(APPLICATION_ROLE_ID)
                if application_role and application_role in applicant.roles:
                    try:
                        await applicant.remove_roles(application_role, reason=f"Bewerbung nach Gespräch abgelehnt durch {actor}: {action_reason}")
                    except discord.Forbidden:
                        return back(app_return, "Die Ablehnung kann nicht abgeschlossen werden, weil Discord das Entfernen der Bewerberolle verweigert.", False)
                    except discord.HTTPException as exc:
                        print(f"Bewerberolle nach Ablehnung für {applicant.id} konnte nicht entfernt werden: {exc}")
                        return back(app_return, "Die Bewerberolle konnte nicht entfernt werden. Bitte Discord-Rechte prüfen.", False)

            item["status"] = "rejected"
            item["decided_by"] = actor
            item["decided_at"] = now_de().strftime("%d.%m.%Y %H:%M")
            item["decision_reason"] = action_reason
            store_item()
            import pulse_app_comms  # BOT-10
            reject_kind = "rejected_after_interview" if decision == "reject_after_interview" else "rejected"
            resolved = pulse_app_comms.resolve_for_guild(reject_kind, str(guild.id), server=guild.name, id=app_id)
            # #100: also journals the case that the applicant is no longer reachable (no DM is possible then)
            await send_applicant_notice(applicant, resolved["text"], app_id=app_id, kind=reject_kind, actor_id=actor_id,
                                        actor_name=actor, template_ref=resolved["template_ref"])
            await send_team_update_embed(
                guild,
                "📄 Team-Update: Bewerbung abgelehnt",
                f"Die Bewerbung von **{item.get('name','Unbekannt')}** wurde abgelehnt.",
                _pulse_color("danger"),
                target=item.get("name","Unbekannt"),
                action="Bewerbung nach Gespräch abgelehnt" if decision == "reject_after_interview" else "Bewerbung abgelehnt",
                actor=actor,
                fields=[("Bewerbung", app_id or "—", True), ("Grund", action_reason, False), ("Zeitpunkt", now_de().strftime("%d.%m.%Y %H:%M"), True)],
            )
            log_audit(actor, actor_id, "Bewerbung Entschieden", f"{item.get('name')}: abgelehnt · Grund: {action_reason}")
            return back(app_return, f"Bewerbung von {item.get('name')} abgelehnt.")
    # ---------- Meetings ----------
    if action == "meeting_rsvp":
        if rsvp_status not in ("accepted", "declined"):
            return back("/meetings", "Ungültiger Status.", False)
        meetings = load_meetings()
        meetings["rsvps"][actor_id] = {"name": actor, "status": rsvp_status}
        save_json(MEETINGS_FILE, meetings)
        return back("/meetings", "Zusage gespeichert." if rsvp_status == "accepted" else "Absage gespeichert.")

    if action == "add_meeting_topic":
        title, details = (topic_title or "").strip()[:100], (topic_details or "").strip()[:600]
        if not title or not details:
            return back("/meetings", "Titel und Beschreibung sind Pflicht.", False)
        meetings = load_meetings()
        meetings["topics"].append({"id": f"topic_{uuid.uuid4().hex[:6]}", "title": title, "details": details,
                                   "by": actor, "by_id": actor_id})
        save_json(MEETINGS_FILE, meetings)
        return back("/meetings", "Thema hinzugefügt.")

    if action == "delete_meeting_topic":
        meetings = load_meetings()
        topic = next((t for t in meetings["topics"] if t.get("id") == topic_id), None)
        if not topic:
            return back("/meetings", "Thema nicht gefunden.", False)
        if not (is_manager or topic.get("by_id") == actor_id):
            return back("/meetings", "Du darfst nur eigene Themen entfernen.", False)
        meetings["topics"] = [t for t in meetings["topics"] if t.get("id") != topic_id]
        save_json(MEETINGS_FILE, meetings)
        return back("/meetings", "Thema entfernt.")

    if action == "set_meeting_info":
        title, when = (meeting_title or "").strip()[:100], (meeting_datetime or "").strip()[:100]
        if not title or not when:
            return back("/meetings", "Titel und Zeitpunkt sind Pflicht.", False)
        meetings = load_meetings()
        # Vorherige Besprechung automatisch archivieren, sobald eine neue angesetzt wird.
        try:
            previous_title = meetings.get("title")
            previous_when = meetings.get("date_time")
            if previous_title and previous_when and previous_when != "Noch nicht angesetzt":
                pulse_db.save_meeting_history(previous_title, previous_when, meetings.get("description", ""), "", meetings.get("rsvps", {}))
        except Exception as e:
            print(f"Meeting-Historie konnte nicht gespeichert werden: {e}")
        meetings.update({"title": title, "date_time": when, "description": (meeting_desc or "").strip()[:500]})
        if reset_rsvps:
            meetings["rsvps"] = {}
        if clear_topics:
            meetings["topics"] = []
        save_json(MEETINGS_FILE, meetings)
        log_audit(actor, actor_id, "Meeting Aktualisiert", title)
        if announce:
            await send_team_update_embed(guild, "🎙️ Teambesprechung angesetzt",
                f"**{title}**\n📅 {when}\n{meetings['description']}\n\nZu-/Absagen im Dashboard unter *Teambesprechung*.", _pulse_color("info"))
        return back("/meetings", "Besprechung gespeichert.")

    if action == "reset_support_case_period":
        try:
            completed_period = pulse_db.finish_support_case_period(actor_id, actor)
            log_audit(
                actor, actor_id, "Supportfall-Zeitraum abgeschlossen",
                f"{completed_period['total']} abgeschlossene Pulse-Tickets · "
                f"{completed_period['start_at']} bis {completed_period['end_at']}",
            )
            return back(
                "/meetings",
                f"Teammeeting-Zeitraum archiviert: {completed_period['total']} abgeschlossene Supportfälle. "
                "Die neue Zählung läuft ab jetzt.",
            )
        except Exception as exc:
            print(f"Supportfall-Zeitraum konnte nicht zurückgesetzt werden: {type(exc).__name__}: {exc}")
            return back("/meetings", "Der Supportfall-Zeitraum konnte nicht gespeichert werden. Bitte erneut versuchen.", False)

    # ---------- Dashboard-only Rollenprofile (keine Discord-Rollenänderung) ----------
    if action == "save_dashboard_role":
        name = (dashboard_role_name or "").strip()[:40]
        if not name:
            return back("/settings", "Bitte gib einen Namen für das Dashboard-Profil an.", False)

        profiles = config.setdefault("dashboard_roles", {})
        profile_key = (dashboard_role_id or "").strip()
        if profile_key and profile_key not in profiles:
            return back("/settings", "Dieses Dashboard-Profil wurde nicht gefunden. Bitte lade die Einstellungen neu.", False)
        if any(
            str(existing_key) != profile_key and isinstance(existing, dict)
            and str(existing.get("name", "")).casefold() == name.casefold()
            for existing_key, existing in profiles.items()
        ):
            return back("/settings", "Es gibt bereits ein Dashboard-Profil mit diesem Namen.", False)
        if not profile_key:
            if len(profiles) >= 50:
                return back("/settings", "Es können maximal 50 Dashboard-Profile angelegt werden.", False)
            profile_key = f"dash_{uuid.uuid4().hex[:10]}"

        allowed_role_ids = {int(value) for value in config.get("team_role_ids", []) if str(value).isdigit()}
        selected_ids = {int(value) for value in dashboard_discord_role_ids}
        if selected_ids - allowed_role_ids:
            return back("/settings", "Dashboard-Profile dürfen nur vorhandene, konfigurierte Discord-Teamrollen verwenden.", False)
        valid_role_ids = []
        for selected_id in sorted(selected_ids):
            role = guild.get_role(selected_id)
            if role and not role.managed and not role.is_default():
                valid_role_ids.append(role.id)

        profile_permissions = {
            "can_view_dashboard": can_view_dashboard, "can_warn": can_warn,
            "can_promote": can_promote, "can_add_notes": can_add_notes,
            "can_manage_tickets": can_manage_tickets, "can_manage_applications": can_manage_applications,
            "can_manage_tasks": can_manage_tasks, "can_manage_training": can_manage_training,
            "can_manage_wiki": can_manage_wiki, "can_view_analytics": can_view_analytics,
        }
        profiles[profile_key] = {
            "name": name,
            "permissions": profile_permissions,
            "discord_role_ids": valid_role_ids,
        }
        save_json(CONFIG_FILE, config)
        enabled = ", ".join(label for key, label in DASHBOARD_PERMISSION_LABELS if profile_permissions.get(key)) or "keine Rechte"
        log_audit(actor, actor_id, "Dashboard-Profil gespeichert", f"{name} ({profile_key}) · {enabled}")
        return back("/settings", f"Dashboard-Profil „{name}“ gespeichert.")

    if action == "delete_dashboard_role":
        profile_key = (dashboard_role_id or "").strip()
        profiles = config.setdefault("dashboard_roles", {})
        if not profile_key or profile_key not in profiles:
            return back("/settings", "Dieses Dashboard-Profil wurde nicht gefunden.", False)
        profile_value = profiles[profile_key]
        profile_name = str(profile_value.get("name") or profile_key) if isinstance(profile_value, dict) else profile_key
        del profiles[profile_key]
        save_json(CONFIG_FILE, config)
        log_audit(actor, actor_id, "Dashboard-Profil gelöscht", f"{profile_name} ({profile_key}); Discord-Teamrollen-Zuordnungen entfernt")
        return back("/settings", f"Digitales Dashboard-Profil „{profile_name}“ wurde gelöscht.")

    # ---------- Einstellungen (nur Admins) ----------
    if action == "save_role_permissions":
        if role_id not in team_role_ids:
            return back("/settings", "Diese Rolle ist keine Team-Rolle.", False)
        config["permissions"][str(role_id)] = {
            "can_view_dashboard": can_view_dashboard, "can_warn": can_warn,
            "can_promote": can_promote, "can_add_notes": can_add_notes,
            "can_manage_tickets": can_manage_tickets, "can_manage_applications": can_manage_applications,
            "can_manage_tasks": can_manage_tasks, "can_manage_training": can_manage_training,
            "can_manage_wiki": can_manage_wiki, "can_view_analytics": can_view_analytics,
        }
        save_json(CONFIG_FILE, config)
        log_audit(actor, actor_id, "Rechte Gespeichert", f"Rolle {role_id}")
        return back("/settings", "Rechte gespeichert.")

    if action == "set_weekly_goal":
        if weekly_goal is None or not (0 < weekly_goal <= 100):
            return back("/settings", "Bitte einen Wert zwischen 0,5 und 100 angeben.", False)
        config["weekly_goal_hours"] = round(weekly_goal, 1)
        save_json(CONFIG_FILE, config)
        log_audit(actor, actor_id, "Wochenziel Geändert", f"{weekly_goal:g}h")
        return back("/settings", "Wochenziel gespeichert.")

    if action == "save_team_roles":
        valid = [guild.get_role(r) for r in team_roles]
        valid = sorted((r for r in valid if r), key=lambda r: r.position)
        config["team_role_ids"] = [r.id for r in valid]
        save_json(CONFIG_FILE, config)
        log_audit(actor, actor_id, "Team-Rollen Geändert", ", ".join(r.name for r in valid) or "keine")
        return back("/settings", f"{len(valid)} Team-Rollen gespeichert.")

    return back("/dashboard")

# =============================================================
# PULSE v4 – ERWEITERTE TEAMOS MODULE
# =============================================================
try:
    from pulse_features import register as register_pulse_features
    register_pulse_features(app)
except Exception as _feature_error:
    print(f"❌ Pulse-v4 Module konnten nicht registriert werden: {_feature_error}")

try:  # Audit #175: Abschlussbericht und interne Notizen für Teamfälle
    from pulse_case_report import register as register_case_report
    register_case_report(app)
except Exception as _case_report_error:
    print(f"❌ Fall-Abschlussbericht konnte nicht registriert werden: {_case_report_error}")

try:  # Audit #106/#176: Academy-Übersicht
    from pulse_academy import register as register_academy
    register_academy(app)
except Exception as _academy_error:
    print(f"❌ Academy konnte nicht registriert werden: {_academy_error}")

try:  # Audit #111/#113: Wiki-Suche und Pflichtlektüre
    from pulse_wiki_pages import register as register_wiki_pages
    register_wiki_pages(app)
except Exception as _wiki_error:
    print(f"❌ Wiki-Zusatz konnte nicht registriert werden: {_wiki_error}")

try:  # Audit #123: zentrale Vorlagenbibliothek
    from pulse_templates_pages import register as register_templates_pages
    register_templates_pages(app)
except Exception as _templates_error:
    print(f"❌ Vorlagenbibliothek konnte nicht registriert werden: {_templates_error}")

try:  # Audit #108: Quizverwaltung
    from pulse_quiz_admin import register as register_quiz_admin
    register_quiz_admin(app)
except Exception as _quiz_error:
    print(f"❌ Quizverwaltung konnte nicht registriert werden: {_quiz_error}")

try:  # Audit #51: Besprechungsmodus
    from pulse_meetings_pages import register as register_meetings_pages
    register_meetings_pages(app)
except Exception as _meetings_error:
    print(f"❌ Besprechungsmodus konnte nicht registriert werden: {_meetings_error}")

try:  # Audit #53: einheitliche Lesebestätigung
    from pulse_ack_pages import register as register_ack_pages
    register_ack_pages(app)
except Exception as _ack_error:
    print(f"❌ Lesebestätigungen konnten nicht registriert werden: {_ack_error}")

try:  # Audit #168: Testserver-Modus
    from pulse_testmode import register as register_testmode
    register_testmode(app)
except Exception as _testmode_error:
    print(f"❌ Testmodus konnte nicht registriert werden: {_testmode_error}")

try:  # Audit #47/#133: Regelwerk-Assistent mit Quellenangaben
    from pulse_rules_lookup import register as register_rules_lookup
    register_rules_lookup(app)
except Exception as _rules_error:
    print(f"❌ Regelwerk-Assistent konnte nicht registriert werden: {_rules_error}")

try:  # Audit #71-#94: Teamplanung, 360°-Teamakte, Entwicklungsziele
    from pulse_teamakte_pages import register as register_teamakte_pages
    register_teamakte_pages(app)
except Exception as _teamakte_error:
    print(f"❌ Teamakte-Module konnten nicht registriert werden: {_teamakte_error}")
try:  # Audit #58/#70: Live-Status und Aktivitätsfeed (Polling)
    from pulse_live import register as register_pulse_live
    register_pulse_live(app)
except Exception as _live_error:
    print(f"❌ Live-Modul konnte nicht registriert werden: {_live_error}")
try:  # Audit #153-#172: Betriebskonsole (nur Administratoren, lesend)
    from pulse_ops_pages import register as register_ops_pages
    register_ops_pages(app)
except Exception as _ops_error:
    print(f"❌ Betriebskonsole konnte nicht registriert werden: {_ops_error}")


try:
    from pulse_pro import register as register_pulse_pro
    register_pulse_pro(app)
except Exception as _pro_error:
    print(f"❌ Pulse Pro Module konnten nicht registriert werden: {_pro_error}")


try:
    from pulse_ultimate import register as register_pulse_ultimate
    register_pulse_ultimate(app)
except Exception as _ultimate_error:
    print(f"❌ Pulse Ultimate Module konnten nicht registriert werden: {_ultimate_error}")

try:
    from pulse_next import register as register_pulse_next
    register_pulse_next(app)
except Exception as _next_error:
    print(f"❌ Pulse TeamOS 2.0 Module konnten nicht registriert werden: {_next_error}")

try:
    from pulse_intelligence import register as register_pulse_intelligence
    register_pulse_intelligence(app)
except Exception as _intelligence_error:
    print(f"❌ Pulse Intelligence Module konnten nicht registriert werden: {_intelligence_error}")

try:
    from pulse_home import register as register_pulse_home
    register_pulse_home(app)
except Exception as _home_error:
    print(f"❌ Mein Pulse konnte nicht registriert werden: {_home_error}")

try:
    import pulse_views
    pulse_views.register(app)
except Exception as _views_error:
    print(f"❌ Gespeicherte Ansichten konnten nicht registriert werden: {_views_error}")

try:
    import pulse_privacy_requests_web
    pulse_privacy_requests_web.register(app)
except Exception as _privacy_requests_error:
    print(f"❌ Datenschutzanfragen konnten nicht registriert werden: {_privacy_requests_error}")

try:
    from pulse_cockpit import register as register_pulse_cockpit
    register_pulse_cockpit(app)
except Exception as _cockpit_error:
    print(f"❌ Leitungs-Cockpit konnte nicht registriert werden: {_cockpit_error}")

try:
    from pulse_social_dashboard import register as register_pulse_social
    register_pulse_social(app)
except Exception as _social_error:
    print(f"❌ Social-Media-Seite konnte nicht registriert werden: {_social_error}")

try:
    from pulse_admin import register as register_pulse_admin
    register_pulse_admin(app)
except Exception as _admin_error:
    print(f"❌ Verwaltungsbereich konnte nicht registriert werden: {_admin_error}")

try:
    from pulse_phase7 import register as register_pulse_phase7
    register_pulse_phase7(app)
except Exception as _phase7_error:
    print(f"❌ Neue Funktionen (Phase 7) konnten nicht registriert werden: {_phase7_error}")

try:
    from pulse_server_control import register as register_pulse_server_control
    register_pulse_server_control(app)
except Exception as _server_control_error:
    print(f"❌ Server Control Center konnte nicht registriert werden: {_server_control_error}")

try:
    from pulse_guard_admin import register as register_pulse_guard_admin
    register_pulse_guard_admin(app)
except Exception as _guard_error:
    print(f"❌ Sicherheitsbereich (AutoMod & Anti-Nuke) konnte nicht registriert werden: {_guard_error}")

try:
    from pulse_factions_dashboard import register as register_pulse_factions
    register_pulse_factions(app)
except Exception as _factions_error:
    print(f"❌ Fraktionsverwaltung konnte nicht registriert werden: {_factions_error}")

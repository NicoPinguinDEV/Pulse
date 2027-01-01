"""Dashboard applications action handlers."""

async def handle_applications_actions(action, action_reason, actor, actor_id, app_id, ctx, decision, expected_status, guild, hire_role_id, is_manager, loa_end, loa_reason, loa_start, return_to, target_user_id, team_role_ids, user_id, vote):
    import webserver as ws

    if action == "submit_loa":
        target = user_id or int(actor_id)
        if str(target) != actor_id and not is_manager:
            return ws.back("/loa", "Du kannst nur dich selbst abmelden.", False)
        if str(target) != actor_id and ws._loa_rank_problem(ctx, guild, team_role_ids, target):
            return ws.back("/loa", "Du darfst nur Mitglieder unterhalb deines eigenen Teamrangs abmelden.", False)
        try:
            d_start = ws.datetime.strptime(loa_start or "", "%Y-%m-%d").date()
            d_end = ws.datetime.strptime(loa_end or "", "%Y-%m-%d").date()
        except ValueError:
            return ws.back("/loa", "Ungültiges Datum.", False)
        if d_end < d_start:
            return ws.back("/loa", "Das Enddatum liegt vor dem Startdatum.", False)
        if d_end < ws.now_de().date():
            return ws.back("/loa", "Das Enddatum liegt in der Vergangenheit.", False)
        m = guild.get_member(target)
        display_n = m.display_name if m else f"User-{target}"
        conn = ws.sqlite3.connect(ws.DB_ABMELDUNGEN)
        # Named columns: migrated databases have 'von' appended at the end, so a
        # positional insert stored the end date as original_nick (nickname became a date).
        # original_nick is the real Discord nickname, like the slash command stores it.
        conn.execute(
            "INSERT OR REPLACE INTO abmeldungen(user_id,user_name,grund,von,bis,original_nick,guild_id) VALUES (?,?,?,?,?,?,?)",
            (target, display_n, (loa_reason or "Kein Grund").strip()[:300], loa_start, loa_end,
             (m.nick if m else None), ws.GUILD_ID),
        )
        conn.commit()
        conn.close()
        ws.log_audit(actor, actor_id, "LOA Eingetragen", f"{display_n} bis {loa_end}")
        return ws.back("/loa", f"Abmeldung für {display_n} gespeichert.")

    if action == "cancel_loa":
        try:
            target = int(target_user_id)
        except (TypeError, ValueError):
            return ws.back("/loa", "Ungültige Anfrage.", False)
        if str(target) != actor_id and not is_manager:
            return ws.back("/loa", "Du kannst nur deine eigene Abmeldung beenden.", False)
        if str(target) != actor_id and ws._loa_rank_problem(ctx, guild, team_role_ids, target):
            return ws.back("/loa", "Du darfst nur Abmeldungen von Mitgliedern unterhalb deines eigenen Teamrangs beenden.", False)
        conn = ws.sqlite3.connect(ws.DB_ABMELDUNGEN)
        conn.execute("DELETE FROM abmeldungen WHERE user_id = ?", (target,))
        conn.commit()
        conn.close()
        ws.log_audit(actor, actor_id, "LOA Storniert", f"User-ID {target}")
        return ws.back("/loa", "Abmeldung beendet.")

    # ---------- Bewerbungen ----------
    if action == "vote_app":
        apps = ws.load_json(ws.APPS_FILE, {})
        item = apps.get(app_id or "")
        if not item or item.get("status") != "pending" or vote not in ("up", "down"):
            return ws.back("/applications", "Bewerbung nicht mehr offen.", False)
        for key in ("upvotes", "downvotes"):
            item[key] = [u for u in item.get(key, []) if u != actor_id]
        item["upvotes" if vote == "up" else "downvotes"].append(actor_id)
        ws.save_json(ws.APPS_FILE, apps)
        return ws.back("/applications")

    if action == "decide_app":
        import pulse_board
        app_return = pulse_board.safe_return(return_to)  # the recruiting board may be the return target, nothing else
        async with ws.APPLICATION_DECISION_LOCK:
            apps = ws.load_json(ws.APPS_FILE, {})
            item = apps.get(app_id or "")
            if not item or (item.get("guild_id") not in (None, "") and str(item.get("guild_id")) != str(guild.id)):
                return ws.back(app_return, "Bewerbung nicht gefunden.", False)

            original_item = ws.copy.deepcopy(item)
            current_status = str(item.get("status") or "")
            stale_message = pulse_board.stale_reason(item, expected_status)
            if stale_message:
                return ws.back(app_return, stale_message, False)
            if decision not in pulse_board.allowed_decisions(current_status):
                return ws.back(app_return, "Diese Entscheidung passt nicht zum aktuellen Bewerbungsstatus.", False)
            import pulse_application_review as app_review
            gate_message = app_review.decision_gate(item, app_review.normalize_policy(ws.get_setting_safe(app_review.POLICY_KEY)))
            if gate_message:
                return ws.back(app_return, gate_message, False)

            def store_item() -> None:
                # Merge only fields changed by this decision. Concurrent reviews, votes,
                # reminder flags and history entries on the same application stay intact.
                from pulse_applications_repository import ApplicationRepositoryConflict

                try:
                    ws.get_applications_repository().update_entry(
                        app_id,
                        expected_status=current_status,
                        before=original_item,
                        updated=item,
                    )
                except ApplicationRepositoryConflict as exc:
                    raise ws.HTTPException(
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
                return ws.back(app_return, "Bitte einen Grund bzw. eine Gesprächsnotiz angeben.", False)

            if decision == "accept":
                # Erste Annahme = Einladung zum Bewerbungsgespräch. Das ist ausdrücklich
                # KEINE Einstellung; die Team-Einstiegsrolle wird erst nach dem Gespräch vergeben.
                if not applicant:
                    return ws.back(app_return, "Der Bewerber ist nicht mehr auf dem Discord-Server.", False)
                application_role = guild.get_role(ws.APPLICATION_ROLE_ID)
                if application_role is None:
                    return ws.back(
                        "/applications",
                        f"Die Bewerberolle {ws.APPLICATION_ROLE_ID} wurde auf Discord nicht gefunden. Bitte die Rolle prüfen.",
                        False,
                    )
                if application_role.is_default() or application_role.managed:
                    return ws.back(app_return, "Die Bewerberolle ist nicht verwaltbar.", False)
                if guild.me and (
                    not guild.me.guild_permissions.manage_roles
                    or application_role.position >= guild.me.top_role.position
                ):
                    return ws.back(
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
                except ws.discord.Forbidden:
                    return ws.back(app_return, "Discord hat die Bewerberolle verweigert. Bitte Bot-Rechte und Rollen-Hierarchie prüfen.", False)
                except ws.discord.HTTPException as exc:
                    print(f"Bewerberolle für {applicant.id} konnte nicht vergeben werden: {exc}")
                    return ws.back(app_return, "Die Bewerberolle konnte wegen eines Discord-Fehlers nicht vergeben werden.", False)

                invited_at = ws.now_de().strftime("%d.%m.%Y %H:%M")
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
                await ws.send_applicant_notice(
                    applicant, resolved["text"], app_id=app_id, kind="interview", actor_id=actor_id, actor_name=actor,
                    template_ref=resolved["template_ref"],
                )
                await ws.send_team_update_embed(
                    guild,
                    "🎙️ Bewerbungsgespräch erforderlich",
                    f"{applicant.mention} wurde zum verpflichtenden Bewerbungsgespräch eingeladen. Eine Einstellung ist noch nicht erfolgt.",
                    ws._pulse_color("info"),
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
                ws.log_audit(
                    actor,
                    actor_id,
                    "Bewerbungsgespräch eingeladen",
                    f"{applicant.display_name} ({applicant.id}) erhielt Bewerberolle {application_role.id}; noch keine Einstellung. Grund: {action_reason}",
                )
                return ws.back(app_return, f"{applicant.display_name} wurde zum Bewerbungsgespräch eingeladen. Noch keine Teamrolle vergeben.")

            if decision == "hire_after_interview":
                if current_status != "interview" or not item.get("interview_invited_at"):
                    return ws.back(app_return, "Vor der Einstellung muss die Einladung zum Bewerbungsgespräch dokumentiert sein.", False)
                if not applicant:
                    return ws.back(app_return, "Der Bewerber ist nicht mehr auf dem Discord-Server.", False)
                configured_roles = [
                    guild.get_role(rid) for rid in team_role_ids
                    if str(rid) != str(ws.APPLICATION_ROLE_ID)
                ]
                configured_roles = [r for r in configured_roles if r and not r.managed]
                role = guild.get_role(hire_role_id) if hire_role_id else (
                    min(configured_roles, key=lambda r: r.position) if configured_roles else None
                )
                if role is None or role.id not in team_role_ids or role.id == ws.APPLICATION_ROLE_ID:
                    return ws.back(app_return, "Bitte nach dem Bewerbungsgespräch eine gültige Team-Einstiegsrolle auswählen.", False)
                # SEC-07: hire_role_id comes from the form – same rank rule as action=hire: nobody (but admins)
                # hires onto the own rank or higher, and nobody hires themselves.
                if str(applicant.id) == str(actor_id):
                    return ws.back(app_return, "Du kannst dich nicht selbst einstellen.", False)
                ordered_ids = ws.ordered_team_role_ids(guild, team_role_ids)
                selected_rank = ordered_ids.index(role.id) if role.id in ordered_ids else len(ordered_ids)
                actor_rank = ws.team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
                if not ctx.perms.get("is_admin") and actor_rank <= selected_rank:
                    return ws.back(app_return, "Du darfst niemanden auf deinen eigenen Rang oder einen höheren Rang einstellen.", False)
                application_role = guild.get_role(ws.APPLICATION_ROLE_ID)
                if guild.me and (
                    not guild.me.guild_permissions.manage_roles
                    or role.position >= guild.me.top_role.position
                    or (application_role and application_role.position >= guild.me.top_role.position)
                ):
                    return ws.back(
                        "/applications",
                        "Der Bot benötigt „Rollen verwalten“ und muss über der Team-Einstiegsrolle und der Bewerberolle stehen.",
                        False,
                    )
                # Ein Rollen-Edit ersetzt die Teamrangrolle und entfernt die Bewerberolle
                # in einem Discord-Aufruf, während alle anderen Rollen erhalten bleiben.
                remove_role_ids = set(team_role_ids) | {ws.APPLICATION_ROLE_ID}
                roles_to_keep = [r for r in applicant.roles if r.id not in remove_role_ids]
                roles_to_keep.append(role)
                from pulse_hire_roles import RoleBundleError, apply_rank_bundle

                try:
                    reason = f"Einstellung nach Bewerbungsgespräch durch {actor}: {action_reason}"
                    if not await apply_rank_bundle(
                        guild, applicant, role, team_role_ids, reason=reason, remove_ids=(ws.APPLICATION_ROLE_ID,),
                        actor=ctx.member, actor_is_admin=bool(ctx.perms.get("is_admin")),
                    ):
                        await applicant.edit(roles=roles_to_keep, reason=reason)
                except RoleBundleError as exc:
                    return ws.back(app_return, str(exc), False)
                except ws.discord.Forbidden:
                    return ws.back(app_return, "Discord hat die Einstellung verweigert. Bitte Bot-Rechte und Rollen-Hierarchie prüfen.", False)
                except ws.discord.HTTPException as exc:
                    print(f"Einstellung nach Bewerbungsgespräch für {applicant.id} fehlgeschlagen: {exc}")
                    return ws.back(app_return, "Die Einstellung konnte wegen eines Discord-Fehlers nicht durchgeführt werden.", False)

                hired_time = ws.now_de()
                hired_at = hired_time.isoformat(timespec="seconds")
                decided_at = hired_time.strftime("%d.%m.%Y %H:%M")
                item["status"] = "hired"
                item["hired_role_id"] = role.id
                item["hired_role"] = role.name
                item["application_role_id"] = ws.APPLICATION_ROLE_ID
                item["interview_completed_by"] = actor
                item["interview_completed_at"] = decided_at
                item["decision_reason"] = action_reason
                item["decided_by"] = actor
                item["decided_at"] = decided_at
                audit_ref = ws.log_audit(
                    actor, actor_id, "Einstellung nach Bewerbungsgespräch",
                    f"{applicant.display_name} -> {role.name}; Bewerberolle {ws.APPLICATION_ROLE_ID} entfernt. Grund: {action_reason}",
                )
                team_db = ws.load_json(ws.DATA_FILE, {})
                team_entry = ws.user_entry(team_db, str(applicant.id))
                team_entry["team_since"] = hired_at
                if item.get("career_path"):
                    team_entry["career_path"] = item.get("career_path")
                    team_entry["career_label"] = item.get("career_label")
                    team_entry["application_test_percent"] = item.get("test_percent")
                    team_entry["application_test_passed"] = item.get("test_passed")
                ws.store_employment_event(team_entry, ws.build_employment_event(
                    user_id=applicant.id,
                    hired_at=hired_at,
                    actor_id=actor_id,
                    source="application_interview",
                    audit_ref=audit_ref,
                    career_path=item.get("career_path"),
                ))
                ws.save_json(ws.DATA_FILE, team_db)
                store_item()
                import pulse_app_comms  # BOT-10
                resolved = pulse_app_comms.resolve_for_guild("hired", str(guild.id), server=guild.name, rolle=role.name, id=app_id)
                await ws.send_applicant_notice(
                    applicant, resolved["text"], app_id=app_id, kind="hired", actor_id=actor_id, actor_name=actor,
                    template_ref=resolved["template_ref"],
                )
                await ws.send_team_update_embed(
                    guild,
                    "🎉 Team-Update: Einstellung nach Bewerbungsgespräch",
                    f"{applicant.mention} wurde nach dem verpflichtenden Bewerbungsgespräch eingestellt.",
                    ws._pulse_color("success"),
                    target=applicant.mention,
                    action="Einstellung nach Bewerbungsgespräch",
                    actor=actor,
                    fields=[
                        ("Einstiegsrolle", role.mention, True),
                        ("Bewerberolle", f"Entfernt (<@&{ws.APPLICATION_ROLE_ID}>)", True),
                        ("Bewerbung", app_id or "—", True),
                        ("Gesprächsnotiz / Grund", action_reason, False),
                        ("Zeitpunkt", decided_at, True),
                    ],
                    thumbnail=applicant.display_avatar.url,
                )
                return ws.back(app_return, f"{applicant.display_name} wurde nach dem Bewerbungsgespräch als {role.name} eingestellt.")

            if decision == "reject_after_interview" and applicant:
                application_role = guild.get_role(ws.APPLICATION_ROLE_ID)
                if application_role and application_role in applicant.roles:
                    try:
                        await applicant.remove_roles(application_role, reason=f"Bewerbung nach Gespräch abgelehnt durch {actor}: {action_reason}")
                    except ws.discord.Forbidden:
                        return ws.back(app_return, "Die Ablehnung kann nicht abgeschlossen werden, weil Discord das Entfernen der Bewerberolle verweigert.", False)
                    except ws.discord.HTTPException as exc:
                        print(f"Bewerberolle nach Ablehnung für {applicant.id} konnte nicht entfernt werden: {exc}")
                        return ws.back(app_return, "Die Bewerberolle konnte nicht entfernt werden. Bitte Discord-Rechte prüfen.", False)

            item["status"] = "rejected"
            item["decided_by"] = actor
            item["decided_at"] = ws.now_de().strftime("%d.%m.%Y %H:%M")
            item["decision_reason"] = action_reason
            store_item()
            import pulse_app_comms  # BOT-10
            reject_kind = "rejected_after_interview" if decision == "reject_after_interview" else "rejected"
            resolved = pulse_app_comms.resolve_for_guild(reject_kind, str(guild.id), server=guild.name, id=app_id)
            # #100: also journals the case that the applicant is no longer reachable (no DM is possible then)
            await ws.send_applicant_notice(applicant, resolved["text"], app_id=app_id, kind=reject_kind, actor_id=actor_id,
                                        actor_name=actor, template_ref=resolved["template_ref"])
            await ws.send_team_update_embed(
                guild,
                "📄 Team-Update: Bewerbung abgelehnt",
                f"Die Bewerbung von **{item.get('name','Unbekannt')}** wurde abgelehnt.",
                ws._pulse_color("danger"),
                target=item.get("name","Unbekannt"),
                action="Bewerbung nach Gespräch abgelehnt" if decision == "reject_after_interview" else "Bewerbung abgelehnt",
                actor=actor,
                fields=[("Bewerbung", app_id or "—", True), ("Grund", action_reason, False), ("Zeitpunkt", ws.now_de().strftime("%d.%m.%Y %H:%M"), True)],
            )
            ws.log_audit(actor, actor_id, "Bewerbung Entschieden", f"{item.get('name')}: abgelehnt · Grund: {action_reason}")
            return ws.back(app_return, f"Bewerbung von {item.get('name')} abgelehnt.")
    return None

"""Dashboard team action handlers."""

from pulse_hire_roles import RoleBundleError, apply_rank_bundle

async def handle_team_actions(action, action_reason, actor, actor_id, config, ctx, guild, hire_role_id, member_url, note_text, probation_days, target_user_id, team_role_ids, team_roles, user_id, warn_duration_days, warn_id, warn_proof, warn_reason, warn_revoke_reason):
    import webserver as ws

    if action == "hire":
        query = (target_user_id or "").strip()
        action_reason = (action_reason or "").strip()[:500]
        if not query:
            return ws.back("/team", "Bitte gib eine Discord-Nutzer-ID oder einen Discord-Namen ein.", False)
        if not action_reason:
            return ws.back("/team", "Bitte gib einen Pflichtgrund für die Einstellung an.", False)
        if not hire_role_id:
            return ws.back("/team", "Bitte wähle eine Teamrolle aus.", False)

        role = guild.get_role(hire_role_id)
        configured_team_role_ids = set(team_role_ids)
        if role is None or role.id not in configured_team_role_ids or role.managed or role.is_default():
            return ws.back("/team", "Die ausgewählte Rolle ist keine gültige, konfigurierte Teamrolle.", False)
        if not guild.me:
            return ws.back("/team", "Der Bot ist auf diesem Discord-Server noch nicht vollständig verfügbar.", False)
        if not guild.me.guild_permissions.manage_roles:
            return ws.back("/team", "Dem Bot fehlt die Berechtigung 'Rollen verwalten'.", False)
        if role.position >= guild.me.top_role.position:
            return ws.back("/team", "Der Bot muss in der Rollenliste über der ausgewählten Teamrolle stehen.", False)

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
                except ws.discord.NotFound:
                    return ws.back("/team", "Diese Discord-ID gehört zu keinem Mitglied dieses Servers. Bitte prüfe die ID und lade die Person zuerst auf den Server ein.", False)
                except ws.discord.Forbidden:
                    return ws.back("/team", "Discord verweigert das Abrufen dieses Mitglieds. Bitte prüfe die Bot-Berechtigungen.", False)
                except ws.discord.HTTPException:
                    return ws.back("/team", "Das Discord-Mitglied konnte gerade nicht geladen werden. Bitte versuche es erneut.", False)
        else:
            name_query = lookup.lstrip("@").strip().casefold()
            if not name_query:
                return ws.back("/team", "Bitte gib einen gültigen Discord-Namen ein.", False)
            try:
                if not getattr(guild, "chunked", True):
                    await guild.chunk(cache=True)
            except (ws.discord.Forbidden, ws.discord.HTTPException):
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
                        return ws.back("/team", f"Der Name ist nicht eindeutig. Bitte verwende die Discord-ID. Treffer: {examples}", False)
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
                    return ws.back("/team", f"Mehrere Discord-Mitglieder passen zu dieser Eingabe. Bitte verwende die ID. Treffer: {examples}", False)

        if target is None:
            return ws.back("/team", "Kein passendes Discord-Mitglied gefunden. Nutze am besten die Nutzer-ID oder prüfe, ob die Person bereits auf dem Server ist.", False)
        if target.bot or target.id == guild.owner_id or str(target.id) == str(actor_id):
            return ws.back("/team", "Bots, der Serverinhaber und du selbst können nicht über diese Funktion eingestellt werden.", False)
        if target.top_role.position >= guild.me.top_role.position:
            return ws.back("/team", "Der Bot kann dieses Mitglied wegen der Discord-Rollenhierarchie nicht verwalten. Die Bot-Rolle muss über der höchsten Rolle der Person stehen.", False)
        if any(r.id in configured_team_role_ids for r in target.roles):
            return ws.back("/team", f"{target.display_name} besitzt bereits eine Teamrolle. Verwende stattdessen die Rollenverwaltung.", False)

        selected_rank = team_role_ids.index(role.id)
        actor_rank = ws.team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
        if not ctx.perms.get("is_admin") and actor_rank <= selected_rank:
            return ws.back("/team", "Du darfst niemanden auf deinen eigenen Rang oder einen höheren Rang einstellen.", False)

        # The selected rank stays the only rank role. The other roles are a deterministic
        # membership/level bundle and are deliberately not added to team_role_ids.
        from pulse_hire_roles import manual_hire_role_ids

        automatic_role_ids = manual_hire_role_ids(role.name)
        if not automatic_role_ids:
            return ws.back("/team", "Für diese Teamrolle ist keine sichere Ebenen-Zuordnung hinterlegt. Bitte die Teamrollen-Zuordnung prüfen.", False)

        automatic_roles = []
        for default_role_id in automatic_role_ids:
            automatic_role_id = ws.resolve_backup_role_id(default_role_id, config)
            automatic_role = guild.get_role(automatic_role_id)
            if automatic_role is None or automatic_role.managed or automatic_role.is_default():
                return ws.back(
                    "/team",
                    f"Eine benötigte Team-/Ebenenrolle ({automatic_role_id}) fehlt oder kann nicht vergeben werden. Es wurde nichts geändert.",
                    False,
                )
            if automatic_role.position >= guild.me.top_role.position:
                return ws.back(
                    "/team",
                    f"Die Bot-Rolle muss über der zusätzlichen Team-/Ebenenrolle {automatic_role.name} stehen. Es wurde nichts geändert.",
                    False,
                )
            if (
                not ctx.perms.get("is_admin")
                and getattr(getattr(automatic_role, "permissions", None), "administrator", False)
            ):
                return ws.back(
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
            except (ws.discord.Forbidden, ws.discord.HTTPException):
                return False

        try:
            if roles_to_add:
                await target.add_roles(
                    *roles_to_add,
                    reason=f"Manuelle Teameinstellung durch {actor}: {action_reason}",
                )
        except ws.discord.Forbidden:
            rolled_back = await rollback_partial_hire_roles()
            message = (
                "Discord hat die Rollenänderung verweigert. Teilweise gesetzte Rollen wurden zurückgenommen."
                if rolled_back else
                "Discord hat die Rollenänderung verweigert; eine teilweise Vergabe konnte nicht vollständig zurückgenommen werden. Bitte Mitgliedsrollen prüfen."
            )
            return ws.back("/team", message, False)
        except ws.discord.HTTPException:
            rolled_back = await rollback_partial_hire_roles()
            message = (
                "Die Teamrollen konnten gerade nicht vollständig vergeben werden. Teilweise gesetzte Rollen wurden zurückgenommen."
                if rolled_back else
                "Die Rollenvergabe ist fehlgeschlagen und eine teilweise Vergabe konnte nicht vollständig zurückgenommen werden. Bitte Mitgliedsrollen prüfen."
            )
            return ws.back("/team", message, False)

        hired_at = ws.now_de().isoformat(timespec="seconds")
        audit_ref = ws.log_audit(
            actor, actor_id, "Manuelle Einstellung",
            f"{target.display_name} ({target.id}) -> {assigned_role_names} · Grund: {action_reason}",
        )
        team_db = ws.load_json(ws.DATA_FILE, {})
        team_entry = ws.user_entry(team_db, str(target.id))
        team_entry["team_since"] = hired_at
        team_entry["manual_hire_by"] = str(actor)
        team_entry["manual_hire_reason"] = action_reason
        ws.store_employment_event(team_entry, ws.build_employment_event(
            user_id=target.id,
            hired_at=hired_at,
            actor_id=actor_id,
            source="manual_hire",
            audit_ref=audit_ref,
            career_path=team_entry.get("career_path"),
        ))
        ws.save_json(ws.DATA_FILE, team_db)

        await ws.send_dm_notification(
            target,
            f"🎉 Du wurdest von **{guild.name}** in das Team aufgenommen. Deine neue Teamrolle: **{role.name}**. "
            f"Zugehörige Team- und Ebenenrollen: **{', '.join(r.name for r in automatic_roles)}**. Bei Fragen wende dich bitte an die Führungsebene."
        )
        await ws.send_team_update_embed(
            guild,
            "🎉 Team-Update: Manuelle Einstellung",
            f"{target.mention} wurde manuell in das Team aufgenommen.",
            ws._pulse_color("success"),
            target=target.mention,
            action="Manuelle Einstellung",
            actor=actor,
            fields=[
                ("Teamrolle", role.mention, True),
                ("Zugehörige Team-/Ebenenrollen", ", ".join(r.mention for r in automatic_roles), False),
                ("Discord-ID", str(target.id), True),
                ("Grund", action_reason, False),
                ("Zeitpunkt", ws.now_de().strftime("%d.%m.%Y %H:%M"), True),
            ],
            thumbnail=target.display_avatar.url,
        )
        return ws.back(
            "/team",
            f"{target.display_name} wurde mit {role.name} und {len(automatic_roles)} zugehörigen Team-/Ebenenrollen erfolgreich eingestellt.",
        )

    # ---------- Befördern / Degradieren / Kicken ----------
    if action in ("promote", "demote", "team_kick"):
        member = guild.get_member(user_id) if user_id else None
        if not member:
            return ws.back("/team", "Mitglied nicht gefunden.", False)
        if str(member.id) == actor_id:
            return ws.back(member_url, "Du kannst diese Aktion nicht bei dir selbst ausführen.", False)
        if member.id == guild.owner_id or member.bot:
            return ws.back(member_url, "Dieses Mitglied kann nicht bearbeitet werden.", False)
        actor_idx = ws.team_rank(ctx.member, team_role_ids, guild) if ctx.member else -1
        target_idx = ws.team_rank(member, team_role_ids, guild)
        if not ctx.perms["is_admin"] and actor_idx <= target_idx:
            return ws.back(member_url, "Du kannst nur Mitglieder mit niedrigerem Rang bearbeiten.", False)

        action_reason = (action_reason or "").strip()[:500]
        if action in ("promote", "demote", "team_kick") and not action_reason:
            return ws.back(member_url, "Bitte einen Grund für die Maßnahme angeben.", False)
        if action == "promote" and probation_days not in ws.VALID_PROBATION_DAYS:
            return ws.back(member_url, "Für jede Beförderung muss eine Probezeit von 3 oder 7 Tagen ausgewählt werden.", False)

        # DATA-3: one rank action per member at a time (per-target lock, no global lock) and no replay of the same
        # action right after it ran – a double click or repeated POST must not promote/demote twice, because the rank
        # is derived from the (possibly stale) member cache. Check + acquire have no await in between (atomic).
        rank_lock = ws._rank_target_lock(guild.id, member.id)
        if rank_lock.locked():
            return ws.back(member_url, "Für dieses Mitglied läuft gerade eine Rang-Aktion. Bitte kurz warten.", False)
        if ws._rank_action_replayed(guild.id, member.id, action):
            return ws.back(member_url, "Diese Aktion wurde für dieses Mitglied gerade erst ausgeführt. "
                                    "Zur Sicherheit bitte einen Moment warten und das Ergebnis prüfen.", False)
        await rank_lock.acquire()
        bundle_options = {"actor": ctx.member, "actor_is_admin": bool(ctx.perms.get("is_admin")), "config": config}
        try:
            if action == "team_kick":
                if not guild.me:
                    return ws.back(member_url, "Der Bot ist auf diesem Server noch nicht verfügbar.", False)

                team_roles = [role for role in member.roles if role.id in team_role_ids and not role.is_default()]
                if not team_roles:
                    return ws.back(member_url, "Dieses Mitglied hat keine Teamrolle mehr.", False)

                # One shared, fail-closed implementation performs every role and hierarchy check
                # before making the single role update. It never calls Member.kick().
                kick_result = await ws.apply_team_kick_role_reset(
                    guild, member, config, f"Dashboard durch {actor}: {action_reason}",
                    actor=ctx.member, actor_is_admin=bool(ctx.perms.get("is_admin")),  # AUTHZ-6
                )
                if not kick_result.get("ok"):
                    return ws.back(
                        member_url,
                        str(kick_result.get("message") or "Team-Entfernung wurde sicherheitshalber abgebrochen."),
                        False,
                    )

                keep_roles = kick_result.get("keep_roles", [])
                removed_role_names = kick_result.get("removed_roles", [])
                keep_role_names = ", ".join(role.name for role in keep_roles)
                await ws.send_dm_notification(
                    member,
                    f"❌ Du wurdest aus dem Team von **{guild.name}** entfernt. "
                    f"Du bleibst auf dem Discord-Server und behältst {keep_role_names}. Grund: {action_reason}",
                )
                await ws.send_team_update_embed(
                    guild,
                    "🚪 Team-Update: Team-Kick",
                    f"{member.mention} wurde aus dem BOCHUM-RP-Team entfernt. "
                    "Die Person bleibt weiterhin auf dem Discord-Server.",
                    ws._pulse_color("danger"),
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
                ws.log_audit(
                    actor,
                    actor_id,
                    "Team-Kick",
                    f"{member.display_name}: entfernte Rollen {', '.join(removed_role_names)} · "
                    f"behalten {keep_role_names} · Grund: {action_reason}",
                )
                return ws.back(
                    "/team",
                    f"{member.display_name} wurde aus dem BOCHUM-RP-Team entfernt. "
                    "Das Mitglied bleibt auf dem Discord-Server.",
                )

            if action == "promote":
                new_idx = target_idx + 1
                if new_idx >= len(team_role_ids):
                    return ws.back(member_url, "Höchster Rang bereits erreicht.", False)
                if not ctx.perms["is_admin"] and new_idx >= actor_idx:
                    return ws.back(member_url, "Du kannst nicht auf deinen eigenen Rang oder höher befördern.", False)
                new_role = guild.get_role(team_role_ids[new_idx])
                if not new_role:
                    return ws.back(member_url, "Die Zielrolle existiert nicht mehr (Team-Rollen in den Einstellungen prüfen).", False)
                old = [r for r in member.roles if r.id in team_role_ids and r.id != new_role.id]
                previous_role = max(old, key=lambda role: role.position) if old else None
                if previous_role is None:
                    return ws.back(member_url, "Für eine Beförderung wurde keine vorherige Teamrolle gefunden. Bitte Teamrollen prüfen.", False)
                reason = f"Beförderung durch {actor}: {action_reason}"
                if not await apply_rank_bundle(guild, member, new_role, team_role_ids, reason=reason, **bundle_options):
                    await member.add_roles(new_role, reason=reason)
                    if old:
                        await member.remove_roles(*old, reason=reason)

                await ws.finish_promotion(  # BOT-05: same follow-up as /promote
                    guild, member=member, previous_role=previous_role, new_role=new_role, probation_days=probation_days,
                    actor_name=actor, actor_id=actor_id, reason=action_reason, source="Dashboard",
                )
                return ws.back(member_url, f"{member.display_name} wurde zum {new_role.name} befördert; Probezeit: {probation_days} Tage.")

            # demote
            if target_idx < 0:
                return ws.back(member_url, "Dieses Mitglied hat keine Team-Rolle.", False)
            old = [r for r in member.roles if r.id in team_role_ids]
            new_idx = target_idx - 1
            if new_idx >= 0:
                new_role = guild.get_role(team_role_ids[new_idx])
                if not new_role:
                    return ws.back(member_url, "Die Zielrolle existiert nicht mehr (Team-Rollen in den Einstellungen prüfen).", False)
                reason = f"Degradierung durch {actor}: {action_reason}"
                if not await apply_rank_bundle(guild, member, new_role, team_role_ids, reason=reason, **bundle_options):
                    await member.add_roles(new_role, reason=reason)
                    await member.remove_roles(*[r for r in old if r.id != new_role.id], reason=reason)
                await ws.finish_demotion(  # BOT-05: same follow-up as /demote
                    guild, member=member, previous_role=old[0] if old else None, new_role=new_role,
                    actor_name=actor, actor_id=actor_id, reason=action_reason, source="Dashboard",
                )
                return ws.back(member_url, f"{member.display_name} wurde zum {new_role.name} degradiert.")
            reason = f"Degradierung durch {actor}: {action_reason}"
            if not await apply_rank_bundle(guild, member, None, team_role_ids, reason=reason, **bundle_options):
                await member.remove_roles(*old, reason=reason)
            await ws.finish_demotion(guild, member=member, previous_role=old[0] if old else None, new_role=None,
                                  actor_name=actor, actor_id=actor_id, reason=action_reason, source="Dashboard")
            return ws.back(member_url, f"{member.display_name} wurde aus dem Team-Rang entfernt.")
        except RoleBundleError as exc:
            return ws.back(member_url, str(exc), False)
        except ws.discord.Forbidden:
            return ws.back(member_url, "Dem Bot fehlen Rechte – seine Rolle muss über den Team-Rollen stehen.", False)
        except Exception as e:
            print(f"Rang-Aktion fehlgeschlagen: {e}")
            return ws.back(member_url, "Aktion fehlgeschlagen (Details in der Bot-Konsole).", False)
        finally:
            rank_lock.release()

    # ---------- Verwarnungen ----------
    if action == "warn_with_proof":
        if not user_id or not (warn_reason or "").strip():
            return ws.back(member_url, "Bitte einen Grund angeben.", False)
        result = await ws.issue_team_warning(  # BOT-05: same logic as /warn
            guild, actor_member=ctx.member or guild.get_member(int(actor_id)), actor_name=actor, actor_id=actor_id,
            member=guild.get_member(user_id), reason=warn_reason, duration_days=warn_duration_days, proof=warn_proof,
            config=config, actor_is_admin=bool(ctx.perms.get("is_admin")), source="Dashboard",
        )
        return ws.back(member_url, result["message"], result["ok"])

    if action == "remove_warn":
        if not user_id or not warn_id:
            return ws.back(member_url, "Ungültige Anfrage.", False)
        result = await ws.revoke_team_warning(  # BOT-05: same logic as /warn-remove
            guild, member=guild.get_member(user_id), warn_id=warn_id, revoke_reason=warn_revoke_reason,
            actor_name=actor, actor_id=actor_id, config=config,
            actor_member=ctx.member or guild.get_member(int(actor_id)), actor_is_admin=bool(ctx.perms.get("is_admin")),
        )
        return ws.back(member_url, result["message"], result["ok"])


    if action == "add_note":
        note = (note_text or "").strip()[:500]
        if not user_id or not note:
            return ws.back(member_url, "Notiz ist leer.", False)

        # Resolve the submitted ID against this guild before touching the personnel file.
        target = guild.get_member(int(user_id))
        if target is None or getattr(target, "bot", False):
            return ws.back("/team", "Teammitglied wurde nicht gefunden.", False)
        configured_role_ids = set(team_role_ids)
        if (
            configured_role_ids
            and str(target.id) != str(actor_id)
            and not any(
                getattr(role, "id", None) in configured_role_ids
                for role in (getattr(target, "roles", ()) or ())
            )
        ):
            return ws.back("/team", "Interne Notizen können nur für Teammitglieder erstellt werden.", False)

        team_db = ws.load_json(ws.DATA_FILE, {})
        if not isinstance(team_db, dict):
            return ws.back(member_url, "Die Teamakte konnte nicht geladen werden.", False)
        entry = ws.user_entry(team_db, str(target.id))
        tracker = ws.track_member_entry(target.id, entry)
        entry["notes"].append(f"[{ws.now_de().strftime('%d.%m.%Y')}] {note} (von {actor})")
        # K-04: merge this note into the latest entry so concurrent updates are not overwritten.
        tracker.commit()
        ws.log_audit(actor, actor_id, "Notiz Erstellt", f"User-ID {target.id}: {note}")
        return ws.back(member_url, "Notiz gespeichert.")
    return None

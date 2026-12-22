# Datenlandkarte

Automatisch erzeugt von `python tools/data_map.py` (statische Analyse, liest keine Laufzeitdaten).
*Schreibstellen* sind Zeilen mit typischen Schreibaufrufen (`save_json`, `INSERT/UPDATE/DELETE`, `write_text`, `os.replace` …) – als Einstieg, nicht vollständig.
Die Spalten `JSON-Backup /backups` und `ZIP-Backup /ultimate/backup` beschreiben ausschließlich die älteren Backup-Wege; das aktuelle `pulse_backup`-Komplett-Backup ist separat weiter unten dokumentiert.

## Dateien und Ordner

| Ablage | Module (lesen/schreiben) | Schreibstellen (Auszug) | JSON-Backup `/backups` | ZIP-Backup `/ultimate/backup` |
|---|---|---|---|---|
| `pulse.db` | `cogs/advanced_logs.py`, `cogs/pulse_suite.py`, `pulse_application_snapshot_store.py`, `pulse_backup.py`, `pulse_case_registry.py`, `pulse_certificates.py`, `pulse_command_sync.py`, `pulse_community_feedback.py`, `pulse_db.py`, `pulse_shared/services/wiki.py`, `pulse_factions.py`, `pulse_flags.py`, `pulse_health_api.py`, `pulse_home.py`, `pulse_lockdown_policy.py`, `pulse_melonly_migration.py`, `pulse_melonly_repository.py`, `pulse_migrations.py`, `pulse_mod_cases.py`, `pulse_next.py`, `pulse_ops.py`, `pulse_panels.py`, `pulse_paths.py`, `pulse_player_reports.py`, `pulse_privacy_requests.py`, `pulse_pro.py`, `pulse_retention.py`, `pulse_server_control.py`, `pulse_shift_history.py`, `pulse_system_checks.py`, `pulse_ticket_extras.py`, `pulse_ultimate.py`, `pulse_voice_queue.py`, `scripts/migrate_melonly.py`, `scripts/pulse_migrate_data.py`, `scripts/shift_history.py`, `webserver.py` | cogs/pulse_suite.py:73; pulse_next.py:667; pulse_player_reports.py:31 | ⚠️ nur 50 Tabellen über `export_state` | ✅ ganze Datei |
| `abmeldungen.db` | `cogs/abmeldung.py`, `cogs/activity_check.py`, `cogs/buero_system.py`, `cogs/flaggenquiz.py`, `cogs/role_nickname_prefixes.py`, `cogs/rp_verwaltung.py`, `cogs/teamliste.py`, `cogs/tickets.py`, `pulse_backup.py`, `pulse_panels.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | cogs/abmeldung.py:141,199,211,221,417,507; cogs/activity_check.py:35,83,91,99,114,167; cogs/buero_system.py:39,68,76,109,120,130; cogs/flaggenquiz.py:175,205,218,230,243,259; cogs/rp_verwaltung.py:22,35,43; cogs/teamliste.py:50,77,88,99,111,120; webserver.py:336,11057,12704,12725 | ❌ | ❌ |
| `activity_check.db` | `cogs/activity_check.py`, `cogs/pulse_suite.py`, `pulse_backup.py`, `pulse_panels.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | cogs/pulse_suite.py:647 | ❌ | ❌ |
| `pulse_suite.db` | `cogs/pulse_suite.py`, `pulse_backup.py`, `pulse_player_reports.py`, `pulse_retention.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `teamliste.db` | `cogs/teamliste.py`, `pulse_backup.py`, `pulse_panels.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `buero_system.db` | `cogs/buero_system.py`, `pulse_backup.py`, `pulse_panels.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `rp_verwaltung.db` | `cogs/rp_verwaltung.py`, `pulse_backup.py`, `pulse_panels.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `flaggenquiz.db` | `cogs/flaggenquiz.py`, `pulse_backup.py`, `pulse_panels.py`, `pulse_pro.py`, `scripts/pulse_migrate_data.py` | pulse_pro.py:3118 | ❌ | ❌ |
| `roblox_team_roster.db` | `cogs/roblox_team_roster.py`, `pulse_backup.py`, `pulse_panels.py`, `scripts/pulse_migrate_data.py` | cogs/roblox_team_roster.py:71,160,184,209,240,258 | ❌ | ❌ |
| `config.json` | `cogs/activity_check.py`, `cogs/ai_moderation.py`, `cogs/antinuke.py`, `cogs/automod.py`, `cogs/backups.py`, `cogs/pulse_next.py`, `pulse_antinuke_admin.py`, `pulse_backup.py`, `pulse_guard_admin.py`, `pulse_next.py`, `pulse_phase7.py`, `pulse_pro.py`, `pulse_settings_history.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | cogs/backups.py:48; pulse_antinuke_admin.py:151; pulse_guard_admin.py:240; pulse_phase7.py:284; pulse_pro.py:1129,1165,3167,3416,3436,3465; webserver.py:9761,11525,13125,13138,13153,13161 | ❌ | ✅ |
| `team_data.json` | `cogs/activity_check.py`, `cogs/ai_moderation.py`, `cogs/pulse_next.py`, `cogs/pulse_suite.py`, `cogs/social_promo.py`, `pulse_backup.py`, `pulse_case_registry.py`, `pulse_cockpit.py`, `pulse_consistency.py`, `pulse_home.py`, `pulse_next.py`, `pulse_phase7.py`, `pulse_pro.py`, `pulse_retention.py`, `pulse_store.py`, `pulse_ultimate.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | cogs/pulse_next.py:162; webserver.py:2709,2791,2830,2979,7985,8023 | ❌ | ✅ |
| `applications.json` | `cogs/pulse_pro.py`, `cogs/pulse_suite.py`, `pulse_application_duplicates.py`, `pulse_application_review.py`, `pulse_application_snapshot_store.py`, `pulse_backup.py`, `pulse_cockpit.py`, `pulse_consistency.py`, `pulse_home.py`, `pulse_intel.py`, `pulse_interviews.py`, `pulse_leitstelle.py`, `pulse_next.py`, `pulse_ops.py`, `pulse_phase7.py`, `pulse_pro.py`, `pulse_recruiting_stats.py`, `pulse_retention.py`, `pulse_teamakte_pages.py`, `pulse_ultimate.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | pulse_retention.py:308; webserver.py:9324,9361,9401,9467,9479,9555 | ❌ | ✅ |
| `shifts.json` | `cogs/pulse_suite.py`, `cogs/teamliste.py`, `pulse_backup.py`, `pulse_consistency.py`, `pulse_next.py`, `pulse_pro.py`, `pulse_retention.py`, `pulse_shift_history.py`, `scripts/pulse_migrate_data.py`, `scripts/shift_history.py`, `webserver.py` | cogs/pulse_suite.py:2723; pulse_pro.py:1490,1530; pulse_shift_history.py:12,303; webserver.py:1547,5005,11803 | ❌ | ✅ |
| `logs.json` | `cogs/pulse_suite.py`, `pulse_backup.py`, `pulse_consistency.py`, `pulse_melonly_migration.py`, `pulse_melonly_repository.py`, `pulse_melonly_store.py`, `pulse_next.py`, `pulse_ops.py`, `pulse_retention.py`, `scripts/migrate_melonly.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | — | ❌ | ✅ |
| `audit_logs.json` | `cogs/pulse_suite.py`, `pulse_antinuke_admin.py`, `pulse_backup.py`, `pulse_consistency.py`, `pulse_live.py`, `pulse_next.py`, `pulse_ops.py`, `pulse_pro.py`, `pulse_retention.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | pulse_retention.py:319; webserver.py:682 | ❌ | ✅ |
| `meetings.json` | `pulse_backup.py`, `pulse_next.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | webserver.py:635,13016,13026,13037,13058 | ❌ | ✅ |
| `pulse_announcement_archive.json` | `cogs/announcement_archive.py`, `pulse_backup.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `role_nickname_state.json` | `cogs/role_nickname_prefixes.py`, `pulse_backup.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `social_promo_sources.json` | `cogs/social_promo.py`, `pulse_backup.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `ai_moderation_cases.json` | `cogs/ai_moderation.py`, `pulse_backup.py`, `pulse_case_registry.py`, `pulse_retention.py`, `scripts/pulse_migrate_data.py` | — | ❌ | ❌ |
| `uploads` | `cogs/social_promo.py`, `cogs/tickets.py`, `pulse_admin.py`, `pulse_backup.py`, `pulse_case_evidence.py`, `pulse_paths.py`, `pulse_safe_path.py`, `pulse_ticket_design.py`, `pulse_ultimate.py`, `pulse_uploads.py`, `pulse_welcome.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | — | ❌ | ❌ |
| `attachments` | `cogs/advanced_logs.py`, `cogs/announcement_archive.py`, `cogs/pulse_suite.py`, `cogs/tickets.py`, `pulse_backup.py`, `pulse_case_evidence.py`, `pulse_next.py`, `pulse_paths.py`, `pulse_player_reports.py`, `pulse_summaries.py`, `pulse_ticket_extras.py`, `pulse_transcripts.py`, `pulse_ultimate.py`, `scripts/pulse_migrate_data.py` | cogs/pulse_suite.py:1235 | ❌ | ✅ |
| `transcripts` | `cogs/tickets.py`, `pulse_backup.py`, `pulse_discord_style.py`, `pulse_features.py`, `pulse_i18n.py`, `pulse_paths.py`, `pulse_retention.py`, `pulse_ticket_extras.py`, `pulse_transcripts.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | — | ❌ | ❌ |
| `backups` | `cogs/backups.py`, `pulse_admin.py`, `pulse_alerts.py`, `pulse_backup.py`, `pulse_flags.py`, `pulse_intelligence.py`, `pulse_melonly_migration.py`, `pulse_migrations.py`, `pulse_next.py`, `pulse_ops_pages.py`, `pulse_paths.py`, `pulse_retention.py`, `pulse_server_control.py`, `pulse_shift_history.py`, `scripts/migrate_melonly.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | — | ❌ | ✅ |
| `.session_secret` | `pulse_backup.py`, `pulse_paths.py`, `pulse_system_checks.py`, `scripts/pulse_migrate_data.py`, `webserver.py` | — | ❌ | ❌ |

## Tabellen (CREATE TABLE im Code) und JSON-Backup-Abdeckung von `pulse.db`

`pulse_db.export_state()` exportiert 50 Tabellen (`TABLES`). Tabellen anderer Datenbanken stehen nur informativ dabei.

| Tabelle | angelegt in | im JSON-Backup (`export_state`) |
|---|---|---|
| `abmeldungen` | `cogs/abmeldung.py`, `webserver.py` | ❌ |
| `achievement_progress` | `pulse_db.py` | ✅ |
| `achievements` | `pulse_db.py` | ✅ |
| `activity_warn_actions` | `cogs/activity_check.py` | ❌ |
| `announcements` | `pulse_db.py` | ✅ |
| `application_comm_journal` | `pulse_db.py` | ✅ |
| `application_snapshot_journal` | `pulse_application_snapshot_store.py` | ❌ |
| `application_snapshot_state` | `pulse_application_snapshot_store.py` | ❌ |
| `application_snapshots` | `pulse_application_snapshot_store.py` | ❌ |
| `automod_false_positive_feedback` | `pulse_automod_feedback.py` | ❌ |
| `calendar_events` | `pulse_db.py` | ✅ |
| `case_closing_reports` | `pulse_db.py` | ✅ |
| `case_evidence` | `pulse_case_evidence.py`, `pulse_db.py` | ✅ |
| `check_members` | `cogs/activity_check.py` | ❌ |
| `checkins` | `pulse_db.py` | ✅ |
| `checks` | `cogs/activity_check.py` | ❌ |
| `config` | `cogs/abmeldung.py`, `cogs/activity_check.py`, `cogs/buero_system.py`, `cogs/rp_verwaltung.py`, `cogs/teamliste.py` | ❌ |
| `dashboard_login_ip_audit` | `pulse_ip_audit.py` | ❌ |
| `dashboard_saved_views` | `pulse_db.py` | ✅ |
| `dashboard_sessions` | `pulse_sessions.py` | ❌ |
| `discord_community_feedback` | `pulse_community_feedback.py` | ❌ |
| `discord_community_feedback_votes` | `pulse_community_feedback.py` | ❌ |
| `discord_player_reports` | `pulse_player_reports.py` | ❌ |
| `events` | `pulse_db.py` | ✅ |
| `faction_categories` | `pulse_factions.py` | ❌ |
| `faction_warnings` | `pulse_factions.py` | ❌ |
| `factions` | `pulse_factions.py` | ❌ |
| `handover_notes` | `pulse_db.py` | ✅ |
| `meetings_history` | `pulse_db.py` | ✅ |
| `melonly_logs` | `pulse_melonly_store.py` | ❌ |
| `melonly_logs_meta` | `pulse_melonly_store.py` | ❌ |
| `message_template_versions` | `pulse_db.py`, `pulse_templates.py` | ✅ |
| `message_templates` | `pulse_db.py`, `pulse_templates.py` | ✅ |
| `messages` | `cogs/teamliste.py` | ❌ |
| `mod_case_appeals` | `pulse_db.py`, `pulse_mod_cases.py` | ✅ |
| `mod_cases` | `pulse_db.py`, `pulse_mod_cases.py` | ✅ |
| `mod_reason_template_versions` | `pulse_db.py`, `pulse_mod_reason_templates.py` | ✅ |
| `mod_reason_templates` | `pulse_db.py`, `pulse_mod_reason_templates.py` | ✅ |
| `next_achievements` | `pulse_next.py` | ❌ |
| `next_activity` | `pulse_next.py` | ❌ |
| `next_announcement_reads` | `pulse_next.py` | ❌ |
| `next_announcements` | `pulse_next.py` | ❌ |
| `next_approvals` | `pulse_next.py` | ❌ |
| `next_goal_updates` | `pulse_next.py` | ❌ |
| `next_goals` | `pulse_next.py` | ❌ |
| `next_idea_votes` | `pulse_next.py` | ❌ |
| `next_ideas` | `pulse_next.py` | ❌ |
| `next_member_achievements` | `pulse_next.py` | ❌ |
| `next_permission_overrides` | `pulse_next.py` | ❌ |
| `next_promotions` | `pulse_next.py` | ❌ |
| `next_score_snapshots` | `pulse_next.py` | ❌ |
| `next_team_events` | `pulse_next.py` | ❌ |
| `next_workflow_runs` | `pulse_next.py` | ❌ |
| `next_workflows` | `pulse_next.py` | ❌ |
| `notifications` | `pulse_db.py` | ✅ |
| `ops_error_groups` | `pulse_db.py` | ✅ |
| `ops_resource_samples` | `pulse_db.py` | ❌ |
| `pending_requests` | `cogs/buero_system.py` | ❌ |
| `privacy_request_events` | `pulse_db.py` | ✅ |
| `privacy_requests` | `pulse_db.py` | ✅ |
| `promotion_requests` | `pulse_db.py` | ✅ |
| `public_news` | `pulse_public_site.py` | ❌ |
| `public_team_consents` | `pulse_public_consent.py` | ❌ |
| `public_team_profiles` | `pulse_public_content.py` | ❌ |
| `quiz_config` | `cogs/flaggenquiz.py` | ❌ |
| `quiz_scores` | `cogs/flaggenquiz.py` | ❌ |
| `recovery_oauth_tokens` | `pulse_recovery.py` | ❌ |
| `responses` | `cogs/activity_check.py` | ❌ |
| `roles` | `cogs/teamliste.py` | ❌ |
| `scheduled_announcements` | `pulse_db.py` | ✅ |
| `schema_migrations` | `pulse_migrations.py`, `pulse_shift_history.py` | ❌ |
| `security_drills` | `pulse_db.py` | ✅ |
| `settings` | `pulse_db.py` | ✅ |
| `settings_history` | `pulse_settings_history.py` | ❌ |
| `shift_history` | `pulse_shift_history.py` | ❌ |
| `shift_history_meta` | `pulse_shift_history.py` | ❌ |
| `shift_notes` | `pulse_db.py` | ✅ |
| `suite_achievements` | `cogs/pulse_suite.py` | ❌ |
| `suite_actions` | `cogs/pulse_suite.py` | ❌ |
| `suite_audit` | `cogs/pulse_suite.py` | ❌ |
| `suite_cases` | `cogs/pulse_suite.py` | ❌ |
| `suite_events` | `cogs/pulse_suite.py` | ❌ |
| `suite_interviews` | `cogs/pulse_suite.py` | ❌ |
| `suite_members` | `cogs/pulse_suite.py` | ❌ |
| `suite_promotions` | `cogs/pulse_suite.py` | ❌ |
| `suite_schedule` | `cogs/pulse_suite.py` | ❌ |
| `suite_schedule_minimums` | `cogs/pulse_suite.py` | ❌ |
| `suite_schedule_swap_requests` | `cogs/pulse_suite.py` | ❌ |
| `suite_settings` | `cogs/pulse_suite.py` | ❌ |
| `suite_task_meta` | `cogs/pulse_suite.py` | ❌ |
| `suite_training_assignments` | `cogs/pulse_suite.py` | ❌ |
| `task_history` | `pulse_db.py` | ✅ |
| `tasks` | `pulse_db.py` | ✅ |
| `team_checklists` | `pulse_checklists.py` | ❌ |
| `team_dev_goals` | `pulse_db.py` | ✅ |
| `team_safety_actor_state` | `pulse_db.py` | ✅ |
| `team_safety_warn_events` | `pulse_db.py` | ✅ |
| `team_status` | `pulse_db.py` | ✅ |
| `ticket_events` | `pulse_db.py` | ✅ |
| `ticket_internal_notes` | `pulse_db.py`, `pulse_ticket_extras.py` | ✅ |
| `ticket_links` | `pulse_db.py`, `pulse_ticket_extras.py` | ✅ |
| `ticket_tags` | `pulse_ticket_extras.py` | ❌ |
| `tickets` | `pulse_db.py` | ✅ |
| `training_attempts` | `pulse_db.py` | ✅ |
| `training_certificate_notices` | `pulse_db.py` | ✅ |
| `training_certificates` | `pulse_db.py` | ✅ |
| `training_feedback` | `pulse_db.py` | ✅ |
| `training_path_items` | `pulse_db.py` | ✅ |
| `training_paths` | `pulse_db.py` | ✅ |
| `training_questions` | `pulse_db.py` | ✅ |
| `training_refresher_rules` | `pulse_db.py` | ✅ |
| `trainings` | `pulse_db.py` | ✅ |
| `ultimate_api_keys` | `pulse_ultimate.py` | ❌ |
| `ultimate_attachments` | `pulse_ultimate.py` | ❌ |
| `ultimate_automation_approvals` | `pulse_workflows.py` | ❌ |
| `ultimate_automation_retries` | `pulse_workflows.py` | ❌ |
| `ultimate_automation_runs` | `pulse_ultimate.py` | ❌ |
| `ultimate_automation_versions` | `pulse_workflows.py` | ❌ |
| `ultimate_automations` | `pulse_ultimate.py` | ❌ |
| `ultimate_awards` | `pulse_ultimate.py` | ❌ |
| `ultimate_calendar` | `pulse_ultimate.py` | ❌ |
| `ultimate_calendar_rsvps` | `pulse_ultimate.py` | ❌ |
| `ultimate_case_events` | `pulse_ultimate.py` | ❌ |
| `ultimate_case_players` | `pulse_ultimate.py` | ❌ |
| `ultimate_cases` | `pulse_ultimate.py` | ❌ |
| `ultimate_certificates` | `pulse_ultimate.py` | ❌ |
| `ultimate_department_members` | `pulse_ultimate.py` | ❌ |
| `ultimate_departments` | `pulse_ultimate.py` | ❌ |
| `ultimate_feedback` | `pulse_ultimate.py` | ❌ |
| `ultimate_handovers` | `pulse_ultimate.py` | ❌ |
| `ultimate_poll_votes` | `pulse_ultimate.py` | ❌ |
| `ultimate_polls` | `pulse_ultimate.py` | ❌ |
| `ultimate_profiles` | `pulse_ultimate.py` | ❌ |
| `ultimate_roblox_profiles` | `pulse_ultimate.py` | ❌ |
| `ultimate_settings` | `pulse_ultimate.py` | ❌ |
| `voice_support_case_history` | `pulse_db.py` | ❌ |
| `wiki_page_versions` | `pulse_db.py` | ✅ |
| `wiki_pages` | `pulse_db.py` | ✅ |
| `wiki_read_acks` | `pulse_db.py` | ✅ |
| `wiki_required_reads` | `pulse_db.py` | ✅ |

**Nicht im JSON-Backup:** 90 von 140 Tabellen.

## Speicherort (Phase 13, `pulse_paths`)

- Alle oben genannten Ablagen liegen unter **`PULSE_DATA_DIR`** (`pulse_paths.DATA_DIR`): im Docker-Setup `/data`, auf dem VPS `/opt/pulse/data`. Ohne `PULSE_DATA_DIR` gilt wie bisher das Arbeitsverzeichnis (Bot-Hosting, lokal).
- Zusätzlich dort: `logs/` (`logs/pulse.log`), `tmp/` (`TMPDIR`), die Markierung `.pulse-data.json` (Zustand der Migration) und die hochgeladene Wartemusik `assets/support_wait.*`. Mitgelieferte Assets (`assets/*.b64`, `static/`) bleiben im Code.
- `.env` liegt nicht im Datenverzeichnis, sondern neben `compose.yaml` auf dem Host und wird als Umgebungsvariablen übergeben.
- Übernahme aus dem alten Checkout: `scripts/pulse_migrate_data.py` (Probelauf, Backup, Prüfsummen, keine Überschreibungen).

## Komplett-Backup `pulse_backup` (aktueller Stand, maßgeblich)

- Enthält alle Datenbanken aus `pulse_backup.SQLITE_FILES`, alle JSON-Dateien aus `JSON_FILES`, die Ordner `uploads/`, `attachments/`, `transcripts/` (im Rahmen von `PULSE_BACKUP_MAX_MB`, Übersprungenes steht im Manifest) und die hochgeladene Wartemusik `assets/support_wait.{mp3,ogg,wav}`; bewusst nicht: `backups/`, `.env`, `.session_secret`. Nicht lesbare oder am Größenbudget scheiternde Einträge werden im Manifest als übersprungen bzw. mit Warnung ausgewiesen.
- `tests/test_full_backup.py` (CoverageTests) schlägt fehl, wenn eine neue `*.db`/`*.json`-Ablage im Code auftaucht, die weder gesichert noch bewusst ausgenommen ist.
- Der Restore-Test (`pulse_backup.restore_test`, wöchentlich und im Systemstatus) stellt das ganze Archiv probeweise in ein Temp-Verzeichnis wieder her: Prüfsummen, Integrität jeder Datenbank, Tabellen/Zeilen, JSON-Gültigkeit und für jeden Eintrag ein Wiederherstellungsziel.
- Die Abschnitte unten beschreiben den Stand **vor** dem Komplett-Backup und die älteren Backup-Wege (JSON-Backup, ZIP-Backup).

## Manuell geprüfte Ergänzungen (Stand P0-3, 20.10.2026)

- **ZIP-Backup und `backups/`:** Der Ordner ist nur das *Ziel* der ZIP-Datei (`pulse_next.create_backup`), kein Inhalt – die Spalte zeigt dort fälschlich ✅.
- **Transkripte im JSON-Backup:** Dateien über 2 MB oder über 10 MB gesamt werden **still übersprungen** (`webserver.build_backup`).
- **ZIP-Backup:** ganze `pulse.db` + 7 JSON-Dateien + `attachments/` bis zu einem Größenlimit; ohne `abmeldungen.db`, `activity_check.db`, die fünf weiteren Datenbanken, `uploads/` und `transcripts/`.
- **Nur in den älteren JSON-/ZIP-Backup-Pfaden nicht enthalten:** `pulse_suite.db`, `teamliste.db`, `buero_system.db`, `rp_verwaltung.db`, `flaggenquiz.db`, `pulse_announcement_archive.json`, `role_nickname_state.json`, `social_promo_sources.json`, `ai_moderation_cases.json` und `uploads/` (Panel-/Banner-Bilder, Voice-Audio). Diese Aussage gilt ausdrücklich nicht für das oben beschriebene aktuelle `pulse_backup`-Komplett-Backup; dort sind die konfigurierten Datenbanken, JSON-Dateien und Upload-Ordner enthalten, soweit sie lesbar sind und das Größenbudget eingehalten wird.
- **Auch im aktuellen Komplett-Backup bewusst ausgeschlossen:** `.session_secret` (sowie `.env` und `backups/`, siehe Abschnitt „Komplett-Backup `pulse_backup`“).
- **Wachstum ohne Grenze:** `shifts.json` (`history` wird nie gekürzt), `logs.json` (kein Kürzen beim Speichern), `applications.json`. Begrenzt: `audit_logs.json` (letzte 5.000), Bewertungen Voice (1.000), Pending-Bewertungen (500), Verifikations-Fehler (10).
- **Pfadabhängigkeit:** `PULSE_DB_PATH` gilt nur in `pulse_db.py`; `pulse_ultimate.py` nutzt fest `BASE/"pulse.db"` (D-05).


# Routen-Landkarte (effektiv zur Laufzeit)

Automatisch erzeugt von `python tools/route_map.py` aus dem laufenden FastAPI-Objekt (nicht von Hand bearbeiten).
Spalte *Prüfung* ist eine Quelltext-Heuristik (`auth(...)`, `cctx`, `ctx_for`, `admin_ctx`, `perm=`) – Hinweis, kein Beweis.

- **Effektive Routen (Methode × Pfad):** 513
- **Doppelt registriert:** 1 → `GET /ultimate`
- **Im Quelltext registriert, zur Laufzeit verdrängt:** 60
- **Ohne erkennbare Prüfung:** 67 (Login/OAuth/Health/Bewerbungsportal/öffentliche Seiten – einzeln prüfen)

> Achtung `remove_and_add` (`pulse_pro.py`): ersetzt nur die angegebenen HTTP-Methoden; andere Methoden desselben Pfads bleiben erhalten.

## Doppelte Registrierungen

| Methode | Pfad | aktive Handler (Reihenfolge) |
|---|---|---|
| GET | `/ultimate` | `pulse_web.dashboard.ultimate_dashboard` (pulse_web/dashboard_overview.py:298) → `pulse_ultimate.register.<locals>.ultimate_home` (pulse_ultimate_routes/overview.py:11) (FastAPI nimmt den **ersten** Treffer) |

## Verdrängte Handler (toter Code)

| Methode | Pfad | verdrängte Funktion | Ort | aktiv stattdessen |
|---|---|---|---|---|
| GET | `/achievements` | `achievements_v5` | pulse_pro_routes/system.py:161 | `pulse_pro.register.<locals>.achievements_v5` |
| GET | `/activity-check` | `activity_check_page` | pulse_pro_routes/system.py:176 | `pulse_pro.register.<locals>.activity_check_page` |
| POST | `/activity-check/setup` | `activity_check_setup` | pulse_pro_routes/system.py:177 | `pulse_pro.register.<locals>.activity_check_setup` |
| GET | `/announcements` | `announcements_page` | pulse_pro_routes/system.py:180 | `pulse_pro.register.<locals>.announcements_page` |
| POST | `/announcements/create` | `create_announcement` | pulse_pro_routes/system.py:181 | `pulse_pro.register.<locals>.create_announcement` |
| GET | `/api/melonly/player-file` | `melonly_player_file_api` | pulse_pro_routes/system.py:165 | `pulse_pro.register.<locals>.melonly_player_file_api` |
| GET | `/api/team/discord-status` | `discord_status_api` | pulse_pro_routes/system.py:169 | `pulse_pro.register.<locals>.discord_status_api` |
| GET | `/approvals` | `approvals_page` | pulse_pro_routes/system.py:182 | `pulse_pro.register.<locals>.approvals_page` |
| GET | `/calendar` | `calendar_v5` | pulse_pro_routes/system.py:146 | `pulse_pro.register.<locals>.calendar_v5` |
| POST | `/calendar/create` | `create_calendar_event_v5` | pulse_pro_routes/system.py:147 | `pulse_pro.register.<locals>.create_calendar_event_v5` |
| GET | `/dashboard` | `dashboard_v5` | pulse_pro_routes/system.py:133 | `pulse_pro.register.<locals>.dashboard_v5` |
| GET | `/dashboard` | `dashboard_main` | pulse_web/dashboard_overview.py:12 | `pulse_pro.register.<locals>.dashboard_v5` |
| GET | `/handover` | `handover_page` | pulse_pro_routes/system.py:178 | `pulse_pro.register.<locals>.handover_page` |
| POST | `/handover/create` | `create_handover` | pulse_pro_routes/system.py:179 | `pulse_pro.register.<locals>.create_handover` |
| GET | `/meetings-history` | `meetings_history_v5` | pulse_pro_routes/system.py:162 | `pulse_pro.register.<locals>.meetings_history_v5` |
| GET | `/melonly` | `melonly_page` | pulse_pro_routes/system.py:164 | `pulse_pro.register.<locals>.melonly_page` |
| GET | `/melonly` | `melonly_alias` | pulse_web/dashboard_melonly.py:10 | `pulse_pro.register.<locals>.melonly_page` |
| GET | `/member/{user_id}` | `member_v5` | pulse_pro_routes/system.py:154 | `pulse_pro.register.<locals>.member_v5` |
| GET | `/member/{user_id}` | `member_detail` | pulse_web/team_voice.py:173 | `pulse_pro.register.<locals>.member_v5` |
| GET | `/promotions` | `promotions_page` | pulse_pro_routes/system.py:184 | `pulse_pro.register.<locals>.promotions_page` |
| POST | `/promotions/create` | `create_promotion` | pulse_pro_routes/system.py:185 | `pulse_pro.register.<locals>.create_promotion` |
| POST | `/promotions/decide` | `decide_promotion` | pulse_pro_routes/system.py:186 | `pulse_pro.register.<locals>.decide_promotion` |
| GET | `/pulse-inbox` | `inbox_v5` | pulse_pro_routes/system.py:134 | `pulse_pro.register.<locals>.inbox_v5` |
| POST | `/pulse-inbox/read` | `inbox_read_all` | pulse_pro_routes/system.py:136 | `pulse_pro.register.<locals>.inbox_read_all` |
| POST | `/pulse-inbox/read/{nid}` | `inbox_read_one` | pulse_pro_routes/system.py:135 | `pulse_pro.register.<locals>.inbox_read_one` |
| POST | `/pulse-inbox/server-quiet` | `inbox_server_quiet` | pulse_pro_routes/system.py:138 | `pulse_pro.register.<locals>.inbox_server_quiet` |
| POST | `/pulse-inbox/settings` | `inbox_settings` | pulse_pro_routes/system.py:137 | `pulse_pro.register.<locals>.inbox_settings` |
| GET | `/search` | `search_v5` | pulse_pro_routes/system.py:148 | `pulse_pro.register.<locals>.search_v5` |
| GET | `/settings` | `settings_v5` | pulse_pro_routes/system.py:149 | `pulse_pro.register.<locals>.settings_v5` |
| GET | `/settings` | `settings_page` | pulse_web/administration.py:195 | `pulse_pro.register.<locals>.settings_v5` |
| POST | `/settings/dashboard-profile/delete` | `settings_dashboard_profile_delete` | pulse_pro_routes/system.py:189 | `pulse_pro.register.<locals>.settings_dashboard_profile_delete` |
| POST | `/settings/dashboard-profile/save` | `settings_dashboard_profile_save` | pulse_pro_routes/system.py:188 | `pulse_pro.register.<locals>.settings_dashboard_profile_save` |
| POST | `/settings/nickname-prefix/default` | `settings_nickname_prefix_default` | pulse_pro_routes/system.py:191 | `pulse_pro.register.<locals>.settings_nickname_prefix_default` |
| POST | `/settings/nickname-prefix/delete` | `settings_nickname_prefix_delete` | pulse_pro_routes/system.py:192 | `pulse_pro.register.<locals>.settings_nickname_prefix_delete` |
| POST | `/settings/nickname-prefix/save` | `settings_nickname_prefix_save` | pulse_pro_routes/system.py:190 | `pulse_pro.register.<locals>.settings_nickname_prefix_save` |
| POST | `/settings/nickname-prefix/sync` | `settings_nickname_prefix_sync` | pulse_pro_routes/system.py:193 | `pulse_pro.register.<locals>.settings_nickname_prefix_sync` |
| POST | `/settings/pro-clear-all` | `settings_clear_all_permissions` | pulse_pro_routes/system.py:196 | `pulse_pro.register.<locals>.settings_clear_all_permissions` |
| POST | `/settings/pro-goal` | `settings_goal` | pulse_pro_routes/system.py:197 | `pulse_pro.register.<locals>.settings_goal` |
| POST | `/settings/pro-presets` | `settings_profiles` | pulse_pro_routes/system.py:195 | `pulse_pro.register.<locals>.settings_profiles` |
| POST | `/settings/pro-roles` | `settings_roles` | pulse_pro_routes/system.py:194 | `pulse_pro.register.<locals>.settings_roles` |
| POST | `/settings/pro-save` | `settings_save` | pulse_pro_routes/system.py:187 | `pulse_pro.register.<locals>.settings_save` |
| POST | `/settings/pro-warn-roles` | `settings_warn_roles` | pulse_pro_routes/system.py:198 | `pulse_pro.register.<locals>.settings_warn_roles` |
| POST | `/settings/pro-warn-sync` | `settings_warn_sync` | pulse_pro_routes/system.py:199 | `pulse_pro.register.<locals>.settings_warn_sync` |
| POST | `/shift/admin-end` | `admin_end_shift` | pulse_pro_routes/system.py:166 | `pulse_pro.register.<locals>.admin_end_shift` |
| POST | `/shift/history/confirm-duration` | `confirm_auto_closed_shift_duration` | pulse_pro_routes/system.py:167 | `pulse_pro.register.<locals>.confirm_auto_closed_shift_duration` |
| POST | `/shift/notes` | `add_shift_note_dashboard` | pulse_pro_routes/system.py:168 | `pulse_pro.register.<locals>.add_shift_note_dashboard` |
| GET | `/stats` | `stats_v5` | pulse_pro_routes/system.py:145 | `pulse_pro.register.<locals>.stats_v5` |
| GET | `/tasks` | `tasks_v5` | pulse_pro_routes/system.py:139 | `pulse_pro.register.<locals>.tasks_v5` |
| POST | `/tasks/update` | `update_task_v5` | pulse_pro_routes/system.py:140 | `pulse_pro.register.<locals>.update_task_v5` |
| GET | `/team-status` | `team_status_page` | pulse_pro_routes/system.py:163 | `pulse_pro.register.<locals>.team_status_page` |
| POST | `/team-status/set` | `set_team_status` | pulse_pro_routes/system.py:175 | `pulse_pro.register.<locals>.set_team_status` |
| GET | `/ticket/{ticket_id}` | `ticket_detail_v5` | pulse_pro_routes/system.py:157 | `pulse_pro.register.<locals>.ticket_detail_v5` |
| GET | `/ticket/{ticket_id}/summary` | `ticket_summary_v5` | pulse_pro_routes/system.py:158 | `pulse_pro.register.<locals>.ticket_summary_v5` |
| GET | `/tickets` | `tickets_v5` | pulse_pro_routes/system.py:141 | `pulse_pro.register.<locals>.tickets_v5` |
| GET | `/tickets` | `pulse_tickets_dashboard` | pulse_web/tickets.py:254 | `pulse_pro.register.<locals>.tickets_v5` |
| POST | `/tickets/update` | `ticket_update_v5` | pulse_pro_routes/system.py:144 | `pulse_pro.register.<locals>.ticket_update_v5` |
| GET | `/voice-support` | `voice_support_v5` | pulse_pro_routes/system.py:142 | `pulse_pro.register.<locals>.voice_support_v5` |
| POST | `/voice-support/save` | `voice_support_save` | pulse_pro_routes/system.py:143 | `pulse_pro.register.<locals>.voice_support_save` |
| GET | `/warns` | `warns_v5` | pulse_pro_routes/system.py:155 | `pulse_pro.register.<locals>.warns_v5` |
| GET | `/warns.csv` | `warns_csv` | pulse_pro_routes/system.py:156 | `pulse_pro.register.<locals>.warns_csv` |

## Effektive Routen nach Bereich

### `/` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/` | `pulse_web.dashboard.home` | pulse_web/dashboard.py:8 | — (öffentlich/keine erkennbare Prüfung) |

### `/academy` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/academy` | `pulse_academy.register.<locals>.academy_page` | pulse_academy.py:64 | can_view_dashboard |

### `/achievements` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/achievements` | `pulse_pro.register.<locals>.achievements_v5` | pulse_pro_routes/reports.py:53 | can_view_dashboard |

### `/action` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| POST | `/action` | `pulse_web.action_dispatch.handle_action` | pulse_web/action_dispatch.py:13 | Session (eigene Prüfung) |

### `/activity-check` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/activity-check` | `pulse_pro.register.<locals>.activity_check_page` | pulse_pro_routes/activity.py:11 | can_manage_checkins |
| POST | `/activity-check/setup` | `pulse_pro.register.<locals>.activity_check_setup` | pulse_pro_routes/activity.py:137 | can_manage_checkins |

### `/admin` (82)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/admin` | `pulse_admin.register.<locals>.admin_hub` | pulse_admin.py:194 | angemeldet |
| GET | `/admin/betrieb` | `pulse_ops_pages.register.<locals>.operations_console` | pulse_ops_pages.py:201 | Admin |
| POST | `/admin/betrieb/rechte-soll` | `pulse_ops_pages.register.<locals>.save_rights_target` | pulse_ops_pages.py:192 | Admin |
| POST | `/admin/commands/sync` | `pulse_admin.register.<locals>.admin_commands_sync` | pulse_admin.py:733 | Admin |
| GET | `/admin/console` | `pulse_admin.register.<locals>.admin_console` | pulse_admin.py:834 | Admin |
| POST | `/admin/console/command` | `pulse_admin.register.<locals>.admin_console_command` | pulse_admin.py:893 | Admin |
| GET | `/admin/console/logs` | `pulse_admin.register.<locals>.admin_console_logs` | pulse_admin.py:887 | Admin |
| GET | `/admin/discord` | `pulse_admin.register.<locals>.admin_discord` | pulse_admin.py:380 | Admin |
| GET | `/admin/discord/banner/{filename}` | `pulse_admin.register.<locals>.admin_discord_banner` | pulse_admin.py:821 | Admin |
| POST | `/admin/discord/branding` | `pulse_admin.register.<locals>.admin_discord_branding` | pulse_admin.py:466 | Admin |
| POST | `/admin/discord/log-routing` | `pulse_admin.register.<locals>.admin_discord_log_routing` | pulse_admin.py:769 | Admin |
| POST | `/admin/discord/logs` | `pulse_admin.register.<locals>.admin_discord_logs` | pulse_admin.py:748 | Admin |
| POST | `/admin/discord/test` | `pulse_admin.register.<locals>.admin_discord_test` | pulse_admin.py:799 | Admin |
| POST | `/admin/discord/welcome` | `pulse_admin.register.<locals>.admin_discord_welcome` | pulse_admin.py:403 | Admin |
| GET | `/admin/features` | `pulse_phase7.register.<locals>.features_page` | pulse_phase7.py:124 | Admin |
| POST | `/admin/features/maintenance` | `pulse_phase7.register.<locals>.features_maintenance` | pulse_phase7.py:166 | Admin |
| POST | `/admin/features/toggle` | `pulse_phase7.register.<locals>.features_toggle` | pulse_phase7.py:153 | Admin |
| GET | `/admin/live-console` | `pulse_web.ui.admin_live_console` | pulse_web/ui.py:711 | Admin |
| POST | `/admin/live-console/command` | `pulse_web.ui.admin_live_console_command` | pulse_web/ui.py:789 | Admin |
| GET | `/admin/live-console/logs` | `pulse_web.ui.admin_live_console_logs` | pulse_web/ui.py:783 | Admin |
| GET | `/admin/panels` | `pulse_admin.register.<locals>.admin_panels` | pulse_admin.py:688 | Admin |
| POST | `/admin/panels/republish` | `pulse_admin.register.<locals>.admin_panels_republish` | pulse_admin.py:714 | Admin |
| GET | `/admin/privacy` | `pulse_admin.register.<locals>.admin_privacy` | pulse_admin.py:481 | Admin |
| POST | `/admin/privacy` | `pulse_admin.register.<locals>.admin_privacy_save` | pulse_admin.py:576 | Admin |
| GET | `/admin/privacy/export` | `pulse_admin.register.<locals>.admin_privacy_export` | pulse_admin.py:671 | Admin |
| GET | `/admin/privacy/requests` | `pulse_privacy_requests_web.register.<locals>.privacy_requests_page` | pulse_privacy_requests_web.py:51 | Admin |
| POST | `/admin/privacy/requests/create` | `pulse_privacy_requests_web.register.<locals>.privacy_requests_create` | pulse_privacy_requests_web.py:96 | Admin |
| GET | `/admin/privacy/requests/{request_id}` | `pulse_privacy_requests_web.register.<locals>.privacy_request_detail` | pulse_privacy_requests_web.py:119 | Admin |
| POST | `/admin/privacy/requests/{request_id}/assign` | `pulse_privacy_requests_web.register.<locals>.privacy_request_assign` | pulse_privacy_requests_web.py:226 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/privacy/requests/{request_id}/extend` | `pulse_privacy_requests_web.register.<locals>.privacy_request_extend` | pulse_privacy_requests_web.py:242 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/privacy/requests/{request_id}/note` | `pulse_privacy_requests_web.register.<locals>.privacy_request_note` | pulse_privacy_requests_web.py:247 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/privacy/requests/{request_id}/status` | `pulse_privacy_requests_web.register.<locals>.privacy_request_status` | pulse_privacy_requests_web.py:221 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/recovery/save` | `pulse_admin.register.<locals>.admin_recovery_save` | pulse_admin.py:591 | Admin |
| GET | `/admin/rights` | `pulse_phase7.register.<locals>.rights_page` | pulse_phase7.py:177 | Admin |
| GET | `/admin/security` | `pulse_guard_admin.register.<locals>.admin_security` | pulse_guard_admin.py:689 | Admin |
| POST | `/admin/security/antinuke` | `pulse_guard_admin.register.<locals>.admin_security_antinuke` | pulse_guard_admin.py:807 | Admin |
| POST | `/admin/security/antinuke/rules/delete` | `pulse_antinuke_admin.register.<locals>.antinuke_rule_delete` | pulse_antinuke_admin.py:770 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/security/antinuke/rules/preset` | `pulse_antinuke_admin.register.<locals>.antinuke_rule_preset` | pulse_antinuke_admin.py:774 | Admin |
| POST | `/admin/security/antinuke/rules/save` | `pulse_antinuke_admin.register.<locals>.antinuke_rule_save` | pulse_antinuke_admin.py:696 | Admin |
| POST | `/admin/security/antinuke/rules/simulate` | `pulse_antinuke_admin.register.<locals>.antinuke_rule_simulate` | pulse_antinuke_admin.py:799 | Admin |
| POST | `/admin/security/antinuke/rules/toggle` | `pulse_antinuke_admin.register.<locals>.antinuke_rule_toggle` | pulse_antinuke_admin.py:766 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/security/antinuke/trusted` | `pulse_antinuke_admin.register.<locals>.antinuke_trusted_save` | pulse_antinuke_admin.py:821 | Admin |
| POST | `/admin/security/antinuke/trusted/check` | `pulse_antinuke_admin.register.<locals>.antinuke_trusted_check` | pulse_antinuke_admin.py:849 | Admin |
| POST | `/admin/security/automod` | `pulse_guard_admin.register.<locals>.admin_security_automod` | pulse_guard_admin.py:694 | Admin |
| POST | `/admin/security/drills/run` | `pulse_antinuke_admin.register.<locals>.security_drill_run` | pulse_antinuke_admin.py:970 | Admin |
| POST | `/admin/security/lockdown/approve` | `pulse_antinuke_admin.register.<locals>.antinuke_lockdown_approve` | pulse_antinuke_admin.py:930 | Admin |
| POST | `/admin/security/lockdown/cancel` | `pulse_antinuke_admin.register.<locals>.antinuke_lockdown_cancel` | pulse_antinuke_admin.py:945 | Admin |
| POST | `/admin/security/lockdown/lift` | `pulse_antinuke_admin.register.<locals>.antinuke_lockdown_lift` | pulse_antinuke_admin.py:926 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/security/lockdown/policy` | `pulse_antinuke_admin.register.<locals>.antinuke_lockdown_policy` | pulse_antinuke_admin.py:957 | Admin |
| POST | `/admin/security/lockdown/start` | `pulse_antinuke_admin.register.<locals>.antinuke_lockdown_start` | pulse_antinuke_admin.py:922 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/security/profanity` | `pulse_guard_admin.register.<locals>.admin_security_profanity` | pulse_guard_admin.py:767 | Admin |
| POST | `/admin/security/quarantine/dismiss` | `pulse_guard_admin.register.<locals>.admin_security_quarantine_dismiss` | pulse_guard_admin.py:946 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/security/quarantine/restore` | `pulse_guard_admin.register.<locals>.admin_security_quarantine_restore` | pulse_guard_admin.py:942 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/admin/security/test` | `pulse_guard_admin.register.<locals>.admin_security_test` | pulse_guard_admin.py:873 | Admin |
| GET | `/admin/server` | `pulse_server_control.register.<locals>.server_control_page` | pulse_server_control.py:636 | angemeldet + eigene Prüfung (+ is_admin) |
| POST | `/admin/server/api/actions` | `pulse_server_control.register.<locals>.scc_action` | pulse_server_control.py:914 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/backups` | `pulse_server_control.register.<locals>.scc_backups` | pulse_server_control.py:675 | angemeldet + eigene Prüfung (+ is_admin) |
| POST | `/admin/server/api/backups/verify` | `pulse_server_control.register.<locals>.scc_backup_verify` | pulse_server_control.py:988 | angemeldet + eigene Prüfung |
| POST | `/admin/server/api/console` | `pulse_server_control.register.<locals>.scc_console` | pulse_server_control.py:825 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/container` | `pulse_server_control.register.<locals>.scc_container` | pulse_server_control.py:657 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/deploy` | `pulse_server_control.register.<locals>.scc_deploy_status` | pulse_server_control.py:666 | angemeldet + eigene Prüfung |
| POST | `/admin/server/api/deploy/fetch` | `pulse_server_control.register.<locals>.scc_fetch` | pulse_server_control.py:901 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/diagnose` | `pulse_server_control.register.<locals>.scc_diagnose` | pulse_server_control.py:694 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/health` | `pulse_server_control.register.<locals>.scc_health` | pulse_server_control.py:684 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/jobs/{job_id}` | `pulse_server_control.register.<locals>.scc_job` | pulse_server_control.py:708 | angemeldet + eigene Prüfung |
| POST | `/admin/server/api/jobs/{job_id}/cancel` | `pulse_server_control.register.<locals>.scc_cancel` | pulse_server_control.py:971 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/logs/stream` | `pulse_server_control.register.<locals>.scc_log_stream` | pulse_server_control.py:746 | angemeldet + eigene Prüfung |
| GET | `/admin/server/api/overview` | `pulse_server_control.register.<locals>.scc_overview` | pulse_server_control.py:644 | angemeldet + eigene Prüfung |
| GET | `/admin/settings-history` | `pulse_phase7.register.<locals>.history_page` | pulse_phase7.py:254 | Admin |
| POST | `/admin/settings-history/revert` | `pulse_phase7.register.<locals>.history_revert` | pulse_phase7.py:275 | Admin |
| GET | `/admin/testmodus` | `pulse_testmode.register.<locals>.testmode_page` | pulse_testmode.py:83 | Admin |
| POST | `/admin/testmodus/daten` | `pulse_testmode.register.<locals>.testmode_seed` | pulse_testmode.py:105 | Admin |
| GET | `/admin/visibility` | `pulse_phase7.register.<locals>.visibility_page` | pulse_phase7.py:214 | Admin |
| POST | `/admin/visibility/expected` | `pulse_phase7.register.<locals>.visibility_expected` | pulse_phase7.py:238 | Admin |
| GET | `/admin/website` | `pulse_public_site.register.<locals>.website_admin` | pulse_public_site.py:863 | Admin |
| POST | `/admin/website/news` | `pulse_public_site.register.<locals>.website_news_add` | pulse_public_site.py:985 | Admin |
| POST | `/admin/website/news/{news_id}/delete` | `pulse_public_site.register.<locals>.website_news_delete` | pulse_public_site.py:996 | Admin |
| GET | `/admin/website/preview` | `pulse_public_site.register.<locals>.website_preview` | pulse_public_site.py:905 | Admin |
| GET | `/admin/website/team` | `pulse_public_site.register.<locals>.website_team_admin` | pulse_public_site.py:913 | Admin |
| POST | `/admin/website/team` | `pulse_public_site.register.<locals>.website_team_add` | pulse_public_site.py:951 | Admin |
| POST | `/admin/website/team/{profile_id}/delete` | `pulse_public_site.register.<locals>.website_team_delete` | pulse_public_site.py:978 | Admin |
| POST | `/admin/website/team/{profile_id}/publish` | `pulse_public_site.register.<locals>.website_team_publish` | pulse_public_site.py:964 | Admin |

### `/announcements` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/announcements` | `pulse_pro.register.<locals>.announcements_page` | pulse_pro_routes/handover.py:39 | angemeldet (+ can_manage_announcements, can_promote, is_admin) |
| POST | `/announcements/create` | `pulse_pro.register.<locals>.create_announcement` | pulse_pro_routes/handover.py:50 | angemeldet (+ can_manage_announcements, can_promote, is_admin) |

### `/api` (12)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/api/events/poll` | `pulse_live.register.<locals>.events_poll` | pulse_live.py:119 | can_view_dashboard |
| GET | `/api/events/stream` | `pulse_live.register.<locals>.events_stream` | pulse_live.py:131 | can_view_dashboard |
| GET | `/api/live/feed` | `pulse_live.register.<locals>.live_feed` | pulse_live.py:109 | angemeldet |
| GET | `/api/live/status` | `pulse_live.register.<locals>.live_status` | pulse_live.py:104 | can_view_dashboard |
| GET | `/api/melonly/player-file` | `pulse_pro.register.<locals>.melonly_player_file_api` | pulse_pro_routes/melonly.py:14 | can_view_dashboard |
| GET | `/api/pulse/live` | `pulse_pro.register.<locals>.api_live` | pulse_pro_routes/system.py:111 | can_view_dashboard |
| GET | `/api/roblox-search` | `pulse_web.ui.roblox_search` | pulse_web/ui.py:578 | can_view_dashboard |
| GET | `/api/roblox-user` | `pulse_web.ui.roblox_user_lookup` | pulse_web/ui.py:514 | can_view_dashboard |
| GET | `/api/team/activity` | `pulse_web.tickets.team_activity_api` | pulse_web/tickets.py:13 | can_view_dashboard |
| GET | `/api/team/discord-status` | `pulse_pro.register.<locals>.discord_status_api` | pulse_pro_routes/team.py:67 | angemeldet (+ can_view_team_status) |
| GET | `/api/team/warn-roles` | `pulse_web.tickets.warn_roles_api` | pulse_web/tickets.py:50 | can_warn |
| POST | `/api/tutorials/{tutorial_id}/complete` | `pulse_tutorial.register.<locals>.complete_tutorial` | pulse_tutorial.py:51 | can_view_dashboard |

### `/applications` (14)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/applications` | `pulse_web.applications.applications_page` | pulse_web/applications_pages.py:8 | angemeldet |
| POST | `/applications/assign` | `pulse_web.applications.assign_application_reviewers` | pulse_web/applications_interviews.py:259 | angemeldet |
| GET | `/applications/board` | `pulse_phase7.register.<locals>.board_page` | pulse_phase7.py:445 | angemeldet (+ can_manage_applications, can_promote, is_admin) |
| POST | `/applications/board/deadlines` | `pulse_phase7.register.<locals>.board_deadlines` | pulse_phase7.py:514 | angemeldet (+ can_manage_applications, can_promote, is_admin) |
| GET | `/applications/config` | `pulse_web.applications.application_modules_config_page` | pulse_web/applications_interviews.py:392 | angemeldet |
| POST | `/applications/config` | `pulse_web.applications.save_application_modules_config` | pulse_web/applications_interviews.py:435 | angemeldet |
| POST | `/applications/interview-cancel` | `pulse_web.applications.application_interview_cancel` | pulse_web/applications_interviews.py:66 | angemeldet |
| POST | `/applications/interview-slot` | `pulse_web.applications.application_interview_slot` | pulse_web/applications_interviews.py:8 | angemeldet |
| GET | `/applications/journal/{app_id}` | `pulse_web.applications.application_comm_journal_page` | pulse_web/applications_interviews.py:364 | angemeldet |
| POST | `/applications/review` | `pulse_web.applications.save_application_review` | pulse_web/applications_interviews.py:201 | angemeldet |
| POST | `/applications/review-policy` | `pulse_web.applications.save_application_review_policy` | pulse_web/applications_interviews.py:306 | Admin |
| GET | `/applications/statistik` | `pulse_web.applications.application_stats_page` | pulse_web/applications_interviews.py:322 | angemeldet |
| POST | `/applications/templates` | `pulse_web.applications.application_templates_save` | pulse_web/applications_interviews.py:97 | Admin |
| POST | `/applications/templates/restore` | `pulse_web.applications.application_templates_restore` | pulse_web/applications_interviews.py:112 | Admin |

### `/apply` (5)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/apply` | `pulse_web.applications.public_apply_page` | pulse_web/applications.py:113 | Session (eigene Prüfung) |
| GET | `/apply/callback` | `pulse_web.applications.apply_callback` | pulse_web/applications.py:377 | Session (eigene Prüfung) |
| POST | `/apply/keepalive` | `pulse_web.applications.apply_keepalive` | pulse_web/applications.py:393 | Session (eigene Prüfung) |
| GET | `/apply/login` | `pulse_web.applications.apply_login` | pulse_web/applications.py:359 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/apply/logout` | `pulse_web.dashboard.apply_logout` | pulse_web/dashboard.py:113 | Session (eigene Prüfung) |

### `/approvals` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/approvals` | `pulse_pro.register.<locals>.approvals_page` | pulse_pro_routes/promotions.py:123 | can_view_dashboard (+ can_manage_applications, can_promote, is_admin) |

### `/backup` (10)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| POST | `/backup/create` | `pulse_web.backups.create_backup` | pulse_web/backups_automation.py:183 | Admin |
| POST | `/backup/delete` | `pulse_web.backups.delete_backup` | pulse_web/backups_downloads.py:148 | Admin |
| GET | `/backup/download/{filename}` | `pulse_web.backups.download_backup` | pulse_web/backups_downloads.py:8 | Admin |
| POST | `/backup/full/create` | `pulse_web.backups.full_backup_create` | pulse_web/backups_downloads.py:274 | Admin |
| POST | `/backup/full/delete` | `pulse_web.backups.full_backup_delete` | pulse_web/backups_downloads.py:369 | Admin |
| GET | `/backup/full/download/{filename}` | `pulse_web.backups.full_backup_download` | pulse_web/backups_downloads.py:287 | Admin |
| GET | `/backup/full/preview/{filename}` | `pulse_web.backups.full_backup_preview` | pulse_web/backups_downloads.py:296 | Admin |
| POST | `/backup/full/restore` | `pulse_web.backups.full_backup_restore` | pulse_web/backups_downloads.py:342 | Admin |
| POST | `/backup/restore` | `pulse_web.backups.restore_backup` | pulse_web/backups_downloads.py:30 | Admin |
| POST | `/backup/upload` | `pulse_web.backups.upload_backup` | pulse_web/backups_automation.py:195 | Admin |

### `/backups` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/backups` | `pulse_web.backups.backups_page` | pulse_web/backups_automation.py:108 | Admin |

### `/besprechungen` (7)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/besprechungen` | `pulse_meetings_pages.register.<locals>.meetings_page` | pulse_meetings_pages.py:27 | can_view_dashboard |
| POST | `/besprechungen/neu` | `pulse_meetings_pages.register.<locals>.meeting_new` | pulse_meetings_pages.py:45 | angemeldet |
| GET | `/besprechungen/{meeting_id}` | `pulse_meetings_pages.register.<locals>.meeting_detail` | pulse_meetings_pages.py:69 | can_view_dashboard |
| POST | `/besprechungen/{meeting_id}/abschliessen` | `pulse_meetings_pages.register.<locals>.meeting_close` | pulse_meetings_pages.py:145 | angemeldet |
| POST | `/besprechungen/{meeting_id}/anwesenheit` | `pulse_meetings_pages.register.<locals>.meeting_attendance` | pulse_meetings_pages.py:115 | angemeldet |
| POST | `/besprechungen/{meeting_id}/beschluss` | `pulse_meetings_pages.register.<locals>.meeting_decision` | pulse_meetings_pages.py:125 | angemeldet |
| POST | `/besprechungen/{meeting_id}/start` | `pulse_meetings_pages.register.<locals>.meeting_start` | pulse_meetings_pages.py:104 | angemeldet |

### `/bestaetigungen` (3)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/bestaetigungen` | `pulse_ack_pages.register.<locals>.ack_page` | pulse_ack_pages.py:44 | can_view_dashboard |
| POST | `/bestaetigungen/neu` | `pulse_ack_pages.register.<locals>.ack_new` | pulse_ack_pages.py:81 | angemeldet |
| POST | `/bestaetigungen/{kind}/{subject_id}/bestaetigen` | `pulse_ack_pages.register.<locals>.ack_confirm` | pulse_ack_pages.py:72 | can_view_dashboard |

### `/calendar` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/calendar` | `pulse_pro.register.<locals>.calendar_v5` | pulse_pro_routes/calendar.py:30 | can_view_dashboard (+ can_manage_applications, can_promote, is_admin) |
| POST | `/calendar/create` | `pulse_pro.register.<locals>.create_calendar_event_v5` | pulse_pro_routes/calendar.py:245 | can_view_dashboard |

### `/callback` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/callback` | `pulse_web.dashboard.callback` | pulse_web/dashboard.py:121 | Session (eigene Prüfung) |

### `/cockpit` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/cockpit` | `pulse_cockpit.register.<locals>.leadership_cockpit` | pulse_cockpit.py:82 | angemeldet (+ can_promote, is_admin) |

### `/cookies` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/cookies` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/dashboard` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/dashboard` | `pulse_pro.register.<locals>.dashboard_v5` | pulse_pro_routes/dashboard.py:15 | can_view_dashboard |

### `/datenschutz` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/datenschutz` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/export` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/export/logs` | `pulse_web.dashboard.export_logs` | pulse_web/dashboard_shifts.py:278 | can_view_analytics |
| GET | `/export/team.csv` | `pulse_pro.register.<locals>.team_export` | pulse_pro_routes/system.py:94 | can_view_analytics |

### `/factions` (11)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/factions` | `pulse_factions_dashboard.register.<locals>.factions_page` | pulse_factions_dashboard.py:155 | angemeldet + eigene Prüfung |
| POST | `/factions/categories/create` | `pulse_factions_dashboard.register.<locals>.faction_category_create` | pulse_factions_dashboard.py:410 | angemeldet + eigene Prüfung |
| POST | `/factions/categories/{category_id:int}/delete` | `pulse_factions_dashboard.register.<locals>.faction_category_delete` | pulse_factions_dashboard.py:438 | angemeldet + eigene Prüfung |
| POST | `/factions/categories/{category_id:int}/update` | `pulse_factions_dashboard.register.<locals>.faction_category_update` | pulse_factions_dashboard.py:423 | angemeldet + eigene Prüfung |
| POST | `/factions/create` | `pulse_factions_dashboard.register.<locals>.faction_create` | pulse_factions_dashboard.py:304 | angemeldet + eigene Prüfung |
| GET | `/factions/{faction_id:int}` | `pulse_factions_dashboard.register.<locals>.faction_detail` | pulse_factions_dashboard.py:238 | angemeldet + eigene Prüfung |
| POST | `/factions/{faction_id:int}/delete` | `pulse_factions_dashboard.register.<locals>.faction_delete` | pulse_factions_dashboard.py:357 | angemeldet + eigene Prüfung |
| POST | `/factions/{faction_id:int}/official` | `pulse_factions_dashboard.register.<locals>.faction_official` | pulse_factions_dashboard.py:343 | angemeldet + eigene Prüfung |
| POST | `/factions/{faction_id:int}/update` | `pulse_factions_dashboard.register.<locals>.faction_update` | pulse_factions_dashboard.py:318 | angemeldet + eigene Prüfung |
| POST | `/factions/{faction_id:int}/warnings/add` | `pulse_factions_dashboard.register.<locals>.faction_warn` | pulse_factions_dashboard.py:374 | angemeldet + eigene Prüfung |
| POST | `/factions/{faction_id:int}/warnings/{warning_id:int}/revoke` | `pulse_factions_dashboard.register.<locals>.faction_warn_revoke` | pulse_factions_dashboard.py:392 | angemeldet + eigene Prüfung |

### `/faq` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/faq` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/favicon.ico` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/favicon.ico` | `webserver.favicon` | webserver.py:285 | — (öffentlich/keine erkennbare Prüfung) |

### `/fraktionen` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/fraktionen` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/handover` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/handover` | `pulse_pro.register.<locals>.handover_page` | pulse_pro_routes/handover.py:12 | can_view_dashboard (+ can_manage_handover, can_promote, can_view_dashboard, is_admin) |
| POST | `/handover/create` | `pulse_pro.register.<locals>.create_handover` | pulse_pro_routes/handover.py:26 | angemeldet (+ can_manage_handover, can_view_dashboard) |

### `/health` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/health` | `pulse_pro.register.<locals>.api_health` | pulse_pro_routes/system.py:118 | — (öffentlich/keine erkennbare Prüfung) |

### `/healthz` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/healthz` | `pulse_health_api.healthz` | pulse_health_api.py:23 | — (öffentlich/keine erkennbare Prüfung) |

### `/impressum` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/impressum` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/leitstelle` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/leitstelle` | `pulse_teamakte_pages.register.<locals>.control_room` | pulse_teamakte_pages.py:307 | — (öffentlich/keine erkennbare Prüfung) |

### `/loa` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/loa` | `pulse_web.team.loa_page` | pulse_web/team_meetings.py:145 | can_view_dashboard |

### `/log` (3)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| POST | `/log/create` | `pulse_web.dashboard.create_log` | pulse_web/dashboard_shifts.py:65 | can_view_dashboard (+ can_add_notes, can_moderate_bans, can_moderate_bolo, can_moderate_kicks) |
| POST | `/log/delete` | `pulse_web.dashboard.delete_log` | pulse_web/dashboard_shifts.py:160 | can_view_dashboard |
| POST | `/log/edit` | `pulse_web.dashboard.edit_log` | pulse_web/dashboard_shifts.py:109 | can_view_dashboard |

### `/login` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/login` | `pulse_web.dashboard.login` | pulse_web/dashboard.py:71 | — (öffentlich/keine erkennbare Prüfung) |

### `/logout` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/logout` | `pulse_web.dashboard.logout_confirm` | pulse_web/dashboard.py:85 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/logout` | `pulse_web.dashboard.logout` | pulse_web/dashboard.py:95 | Session (eigene Prüfung) |

### `/manifest.webmanifest` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/manifest.webmanifest` | `pulse_pro.register.<locals>.manifest` | pulse_pro_routes/system.py:126 | — (öffentlich/keine erkennbare Prüfung) |

### `/me` (19)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/me` | `pulse_home.register.<locals>.my_pulse` | pulse_home.py:138 | can_view_dashboard (+ can_add_notes, can_manage_applications, can_manage_tickets, can_moderate_bans) |
| POST | `/me/favorites/add` | `pulse_home.register.<locals>.my_favorite_add` | pulse_home.py:704 | can_view_dashboard |
| POST | `/me/favorites/remove` | `pulse_home.register.<locals>.my_favorite_remove` | pulse_home.py:722 | can_view_dashboard |
| GET | `/me/ingame` | `pulse_home.register.<locals>.my_ingame_fragment` | pulse_home.py:793 | can_view_dashboard |
| POST | `/me/ingame` | `pulse_home.register.<locals>.my_ingame_action` | pulse_home.py:798 | can_view_dashboard |
| GET | `/me/layouts` | `pulse_home.register.<locals>.my_home_layouts` | pulse_home.py:582 | can_view_dashboard |
| POST | `/me/layouts/activate` | `pulse_home.register.<locals>.my_home_layout_activate` | pulse_home.py:680 | can_view_dashboard |
| POST | `/me/layouts/default` | `pulse_home.register.<locals>.my_home_layout_default` | pulse_home.py:698 | can_view_dashboard |
| POST | `/me/layouts/delete` | `pulse_home.register.<locals>.my_home_layout_delete` | pulse_home.py:689 | can_view_dashboard |
| POST | `/me/layouts/save` | `pulse_home.register.<locals>.my_home_layout_save` | pulse_home.py:665 | can_view_dashboard |
| GET | `/me/month` | `pulse_phase7.register.<locals>.my_month_page` | pulse_phase7.py:581 | can_view_dashboard |
| POST | `/me/month/optin` | `pulse_phase7.register.<locals>.my_month_optin` | pulse_phase7.py:610 | can_view_dashboard |
| GET | `/me/sessions` | `pulse_home.register.<locals>.my_sessions` | pulse_home.py:735 | can_view_dashboard |
| POST | `/me/sessions/revoke` | `pulse_home.register.<locals>.my_session_revoke` | pulse_home.py:764 | can_view_dashboard |
| POST | `/me/sessions/revoke-all` | `pulse_home.register.<locals>.my_session_revoke_all` | pulse_home.py:783 | can_view_dashboard |
| POST | `/me/sessions/revoke-others` | `pulse_home.register.<locals>.my_session_revoke_others` | pulse_home.py:773 | can_view_dashboard |
| POST | `/me/start-page` | `pulse_home.register.<locals>.my_start_page` | pulse_home.py:567 | can_view_dashboard |
| POST | `/me/views/save` | `pulse_views.register.<locals>.views_save` | pulse_views.py:144 | can_view_dashboard |
| POST | `/me/views/{view_id}/delete` | `pulse_views.register.<locals>.views_delete` | pulse_views.py:158 | can_view_dashboard |

### `/meetings` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/meetings` | `pulse_web.team.meetings_page` | pulse_web/team_meetings.py:9 | can_view_dashboard |

### `/meetings-history` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/meetings-history` | `pulse_pro.register.<locals>.meetings_history_v5` | pulse_pro_routes/reports.py:47 | can_view_dashboard |

### `/melonly` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/melonly` | `pulse_pro.register.<locals>.melonly_page` | pulse_pro_routes/melonly.py:34 | can_view_dashboard |

### `/member` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/member/{user_id}` | `pulse_pro.register.<locals>.member_v5` | pulse_pro_routes/members.py:12 | can_view_dashboard (+ can_add_notes, can_manage_team_warnings, can_promote, is_admin) |

### `/mobile` (7)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/mobile` | `pulse_mobile_dashboard.register.<locals>.mobile_dashboard` | pulse_mobile_dashboard.py:938 | can_view_dashboard |
| GET | `/mobile/icon-192.png` | `pulse_mobile_dashboard.register.<locals>.mobile_icon_192` | pulse_mobile_dashboard.py:908 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/mobile/icon-512.png` | `pulse_mobile_dashboard.register.<locals>.mobile_icon_512` | pulse_mobile_dashboard.py:918 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/mobile/icon.svg` | `pulse_mobile_dashboard.register.<locals>.mobile_icon` | pulse_mobile_dashboard.py:928 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/mobile/manifest.webmanifest` | `pulse_mobile_dashboard.register.<locals>.mobile_manifest` | pulse_mobile_dashboard.py:888 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/mobile/shift/action` | `pulse_mobile_dashboard.register.<locals>.mobile_shift_action` | pulse_mobile_dashboard.py:1049 | can_view_dashboard |
| GET | `/mobile/sw.js` | `pulse_mobile_dashboard.register.<locals>.mobile_service_worker` | pulse_mobile_dashboard.py:895 | — (öffentlich/keine erkennbare Prüfung) |

### `/mod-cases` (7)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/mod-cases` | `pulse_web.tickets.mod_cases_page` | pulse_web/tickets_categories.py:190 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/mod-cases/beweise` | `pulse_web.tickets.mod_case_evidence_page` | pulse_web/tickets_categories.py:349 | angemeldet |
| POST | `/mod-cases/beweise/add` | `pulse_web.tickets.mod_case_evidence_add` | pulse_web/tickets_evidence.py:17 | angemeldet |
| POST | `/mod-cases/beweise/remove` | `pulse_web.tickets.mod_case_evidence_remove` | pulse_web/tickets_evidence.py:37 | angemeldet |
| GET | `/mod-cases/stats` | `pulse_web.tickets.mod_cases_stats_page` | pulse_web/tickets_evidence.py:57 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/mod-cases/stats.csv` | `pulse_web.tickets.mod_cases_stats_csv` | pulse_web/tickets_evidence.py:123 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/mod-cases/verlauf` | `pulse_web.tickets.mod_cases_history_page` | pulse_web/tickets_categories.py:259 | angemeldet |

### `/mod-cases.csv` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/mod-cases.csv` | `pulse_web.tickets.mod_cases_csv` | pulse_web/tickets_categories.py:245 | — (öffentlich/keine erkennbare Prüfung) |

### `/news` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/news` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/news/{news_id}` | `pulse_public_site.register.<locals>.public_news_detail` | pulse_public_site.py:820 | — (öffentlich/keine erkennbare Prüfung) |

### `/nutzungsbedingungen` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/nutzungsbedingungen` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/promotions` (3)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/promotions` | `pulse_pro.register.<locals>.promotions_page` | pulse_pro_routes/promotions.py:13 | angemeldet (+ can_manage_promotions, can_promote, is_admin) |
| POST | `/promotions/create` | `pulse_pro.register.<locals>.create_promotion` | pulse_pro_routes/promotions.py:50 | angemeldet (+ can_manage_promotions, can_promote, is_admin) |
| POST | `/promotions/decide` | `pulse_pro.register.<locals>.decide_promotion` | pulse_pro_routes/promotions.py:68 | angemeldet (+ can_manage_promotions, can_promote, is_admin) |

### `/pulse-inbox` (5)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/pulse-inbox` | `pulse_pro.register.<locals>.inbox_v5` | pulse_pro_routes/dashboard.py:55 | can_view_dashboard (+ is_admin) |
| POST | `/pulse-inbox/read` | `pulse_pro.register.<locals>.inbox_read_all` | pulse_pro_routes/dashboard.py:101 | can_view_dashboard |
| POST | `/pulse-inbox/read/{nid}` | `pulse_pro.register.<locals>.inbox_read_one` | pulse_pro_routes/dashboard.py:104 | can_view_dashboard |
| POST | `/pulse-inbox/server-quiet` | `pulse_pro.register.<locals>.inbox_server_quiet` | pulse_pro_routes/dashboard.py:87 | Admin |
| POST | `/pulse-inbox/settings` | `pulse_pro.register.<locals>.inbox_settings` | pulse_pro_routes/dashboard.py:95 | can_view_dashboard |

### `/recovery` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/recovery/authorize` | `pulse_admin.register.<locals>.recovery_authorize` | pulse_admin.py:624 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/recovery/authorize/start` | `pulse_admin.register.<locals>.recovery_authorize_start` | pulse_admin.py:644 | — (öffentlich/keine erkennbare Prüfung) |

### `/regelwerk` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/regelwerk` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/regelwerk-suche` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/regelwerk-suche` | `pulse_rules_lookup.register.<locals>.rules_page` | pulse_rules_lookup.py:158 | can_view_dashboard |

### `/robots.txt` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/robots.txt` | `pulse_pro.register.<locals>.robots_txt` | pulse_pro_routes/system.py:171 | — (öffentlich/keine erkennbare Prüfung) |

### `/search` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/search` | `pulse_pro.register.<locals>.search_v5` | pulse_pro_routes/calendar.py:301 | can_view_dashboard (+ can_manage_tickets, can_promote, is_admin) |

### `/security` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/security` | `pulse_web.administration.security_page` | pulse_web/administration.py:92 | Admin |
| POST | `/security` | `pulse_web.administration.save_security_settings` | pulse_web/administration.py:99 | Admin |

### `/settings` (14)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/settings` | `pulse_pro.register.<locals>.settings_v5` | pulse_pro_routes/settings.py:12 | Admin |
| POST | `/settings/dashboard-profile/delete` | `pulse_pro.register.<locals>.settings_dashboard_profile_delete` | pulse_pro_routes/settings.py:309 | Admin |
| POST | `/settings/dashboard-profile/save` | `pulse_pro.register.<locals>.settings_dashboard_profile_save` | pulse_pro_routes/settings.py:254 | Admin |
| POST | `/settings/nickname-prefix/default` | `pulse_pro.register.<locals>.settings_nickname_prefix_default` | pulse_pro_routes/settings.py:359 | Admin |
| POST | `/settings/nickname-prefix/delete` | `pulse_pro.register.<locals>.settings_nickname_prefix_delete` | pulse_pro_routes/settings.py:383 | Admin |
| POST | `/settings/nickname-prefix/save` | `pulse_pro.register.<locals>.settings_nickname_prefix_save` | pulse_pro_routes/settings.py:326 | Admin |
| POST | `/settings/nickname-prefix/sync` | `pulse_pro.register.<locals>.settings_nickname_prefix_sync` | pulse_pro_routes/settings.py:407 | Admin |
| POST | `/settings/pro-clear-all` | `pulse_pro.register.<locals>.settings_clear_all_permissions` | pulse_pro_routes/settings.py:463 | Admin |
| POST | `/settings/pro-goal` | `pulse_pro.register.<locals>.settings_goal` | pulse_pro_routes/settings.py:494 | Admin |
| POST | `/settings/pro-presets` | `pulse_pro.register.<locals>.settings_profiles` | pulse_pro_routes/settings.py:456 | Admin |
| POST | `/settings/pro-roles` | `pulse_pro.register.<locals>.settings_roles` | pulse_pro_routes/settings.py:430 | Admin |
| POST | `/settings/pro-save` | `pulse_pro.register.<locals>.settings_save` | pulse_pro_routes/settings.py:422 | Admin |
| POST | `/settings/pro-warn-roles` | `pulse_pro.register.<locals>.settings_warn_roles` | pulse_pro_routes/settings.py:468 | Admin |
| POST | `/settings/pro-warn-sync` | `pulse_pro.register.<locals>.settings_warn_sync` | pulse_pro_routes/settings.py:487 | Admin |

### `/setup` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/setup` | `pulse_web.administration.setup_wizard` | pulse_web/administration.py:8 | Admin |

### `/shift` (4)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| POST | `/shift/action` | `pulse_web.dashboard.handle_shift_action` | pulse_web/dashboard_shifts.py:32 | can_view_dashboard |
| POST | `/shift/admin-end` | `pulse_pro.register.<locals>.admin_end_shift` | pulse_pro_routes/melonly.py:249 | can_view_dashboard |
| POST | `/shift/history/confirm-duration` | `pulse_pro.register.<locals>.confirm_auto_closed_shift_duration` | pulse_pro_routes/melonly.py:195 | can_view_dashboard (+ can_promote, is_admin) |
| POST | `/shift/notes` | `pulse_pro.register.<locals>.add_shift_note_dashboard` | pulse_pro_routes/melonly.py:148 | angemeldet (+ can_add_notes, is_admin) |

### `/sicherheit` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/sicherheit` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/sitemap.xml` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/sitemap.xml` | `pulse_public_site.register.<locals>.sitemap` | pulse_public_site.py:839 | — (öffentlich/keine erkennbare Prüfung) |

### `/social` (7)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/social` | `pulse_social_dashboard.register.<locals>.social_page` | pulse_social_dashboard.py:60 | angemeldet + eigene Prüfung |
| POST | `/social/add` | `pulse_social_dashboard.register.<locals>.social_add_link` | pulse_social_dashboard.py:185 | angemeldet + eigene Prüfung |
| POST | `/social/announce-latest` | `pulse_social_dashboard.register.<locals>.social_announce_latest` | pulse_social_dashboard.py:232 | angemeldet + eigene Prüfung |
| POST | `/social/remove` | `pulse_social_dashboard.register.<locals>.social_remove_web` | pulse_social_dashboard.py:222 | angemeldet + eigene Prüfung |
| POST | `/social/test` | `pulse_social_dashboard.register.<locals>.social_test_web` | pulse_social_dashboard.py:241 | angemeldet + eigene Prüfung |
| POST | `/social/toggle` | `pulse_social_dashboard.register.<locals>.social_toggle_web` | pulse_social_dashboard.py:213 | angemeldet + eigene Prüfung |
| POST | `/social/update` | `pulse_social_dashboard.register.<locals>.social_update` | pulse_social_dashboard.py:201 | angemeldet + eigene Prüfung |

### `/static` (7)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/static/appearance.css` | `pulse_public_site.register.<locals>.add_static.<locals>.handler` | pulse_public_site.py:850 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/static/appearance.js` | `pulse_public_site.register.<locals>.add_static.<locals>.handler` | pulse_public_site.py:850 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/static/public.css` | `pulse_public_site.register.<locals>.add_static.<locals>.handler` | pulse_public_site.py:850 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/static/public.js` | `pulse_public_site.register.<locals>.add_static.<locals>.handler` | pulse_public_site.py:850 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/static/pulse.css` | `pulse_web.ui.static_pulse_css` | pulse_web/ui.py:881 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/static/seasonal.css` | `pulse_public_site.register.<locals>.add_static.<locals>.handler` | pulse_public_site.py:850 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/static/seasonal.js` | `pulse_public_site.register.<locals>.add_static.<locals>.handler` | pulse_public_site.py:850 | — (öffentlich/keine erkennbare Prüfung) |

### `/stats` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/stats` | `pulse_pro.register.<locals>.stats_v5` | pulse_pro_routes/calendar.py:13 | can_view_analytics |

### `/status` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/status` | `pulse_phase7.register.<locals>.public_status_page` | pulse_phase7.py:550 | — (öffentlich/keine erkennbare Prüfung) |

### `/status.json` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/status.json` | `pulse_phase7.register.<locals>.public_status_json` | pulse_phase7.py:542 | — (öffentlich/keine erkennbare Prüfung) |

### `/suite` (44)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/suite` | `cogs.pulse_suite.register_routes.<locals>.leadership` | cogs/pulse_suite_routes/leadership.py:13 | can_view_dashboard |
| GET | `/suite/achievements` | `cogs.pulse_suite.register_routes.<locals>.achievements_page` | cogs/pulse_suite_routes/achievements.py:11 | can_view_dashboard |
| GET | `/suite/api/search` | `cogs.pulse_suite.register_routes.<locals>.search_api` | cogs/pulse_suite_routes/audit.py:68 | can_view_dashboard |
| GET | `/suite/applications` | `cogs.pulse_suite.register_routes.<locals>.applications_page` | cogs/pulse_suite_routes/applications.py:13 | can_view_dashboard |
| GET | `/suite/applications/{app_id}` | `cogs.pulse_suite.register_routes.<locals>.application_page` | cogs/pulse_suite_routes/applications.py:27 | can_view_dashboard |
| POST | `/suite/applications/{app_id}/update` | `cogs.pulse_suite.register_routes.<locals>.application_update` | cogs/pulse_suite_routes/applications.py:39 | can_view_dashboard |
| GET | `/suite/audit` | `cogs.pulse_suite.register_routes.<locals>.audit_page` | cogs/pulse_suite_routes/audit.py:11 | can_view_dashboard |
| GET | `/suite/audit.csv` | `cogs.pulse_suite.register_routes.<locals>.audit_csv` | cogs/pulse_suite_routes/audit.py:51 | can_view_dashboard |
| GET | `/suite/calendar` | `cogs.pulse_suite.register_routes.<locals>.calendar_page` | cogs/pulse_suite_routes/calendar.py:12 | can_view_dashboard |
| POST | `/suite/calendar/create` | `cogs.pulse_suite.register_routes.<locals>.calendar_create` | cogs/pulse_suite_routes/calendar.py:25 | can_view_dashboard |
| GET | `/suite/cases` | `cogs.pulse_suite.register_routes.<locals>.cases_page` | cogs/pulse_suite_routes/cases.py:11 | can_view_dashboard |
| POST | `/suite/cases/{case_id}/action` | `cogs.pulse_suite.register_routes.<locals>.case_action` | cogs/pulse_suite_routes/cases.py:52 | can_view_dashboard |
| GET | `/suite/forecast` | `cogs.pulse_suite.register_routes.<locals>.staffing_forecast_page` | cogs/pulse_suite_routes/staffing.py:11 | can_view_dashboard |
| POST | `/suite/forecast/settings` | `cogs.pulse_suite.register_routes.<locals>.staffing_forecast_settings` | cogs/pulse_suite_routes/staffing.py:105 | can_view_dashboard |
| GET | `/suite/interview/create` | `cogs.pulse_suite.register_routes.<locals>.interview_form` | cogs/pulse_suite_routes/applications.py:65 | can_view_dashboard |
| POST | `/suite/interview/create` | `cogs.pulse_suite.register_routes.<locals>.interview_create` | cogs/pulse_suite_routes/applications.py:71 | can_view_dashboard |
| GET | `/suite/interviews` | `cogs.pulse_suite.register_routes.<locals>.interviews_page` | cogs/pulse_suite_routes/applications.py:57 | can_view_dashboard |
| GET | `/suite/member/{member_id}` | `cogs.pulse_suite.register_routes.<locals>.member_page` | cogs/pulse_suite_routes/leadership.py:76 | can_view_dashboard |
| POST | `/suite/member/{member_id}/note` | `cogs.pulse_suite.register_routes.<locals>.member_note` | cogs/pulse_suite_routes/leadership.py:90 | can_view_dashboard |
| GET | `/suite/my-schedule` | `cogs.pulse_suite.register_routes.<locals>.my_schedule` | cogs/pulse_suite_routes/schedule.py:22 | can_view_dashboard |
| GET | `/suite/news` | `cogs.pulse_suite.register_routes.<locals>.news_page` | cogs/pulse_suite_routes/tasks.py:57 | can_view_dashboard |
| POST | `/suite/news/create` | `cogs.pulse_suite.register_routes.<locals>.news_create` | cogs/pulse_suite_routes/tasks.py:61 | can_view_dashboard |
| GET | `/suite/promotions` | `cogs.pulse_suite.register_routes.<locals>.promotions_page` | cogs/pulse_suite_routes/promotions.py:14 | can_view_dashboard |
| POST | `/suite/promotions/create` | `cogs.pulse_suite.register_routes.<locals>.promotions_create` | cogs/pulse_suite_routes/promotions.py:21 | can_view_dashboard (+ is_admin) |
| POST | `/suite/promotions/{pid}/action` | `cogs.pulse_suite.register_routes.<locals>.promotions_action` | cogs/pulse_suite_routes/promotions.py:36 | can_view_dashboard (+ is_admin) |
| GET | `/suite/schedule` | `cogs.pulse_suite.register_routes.<locals>.schedule_page` | cogs/pulse_suite_routes/schedule.py:100 | can_view_dashboard |
| POST | `/suite/schedule/create` | `cogs.pulse_suite.register_routes.<locals>.schedule_create` | cogs/pulse_suite_routes/schedule.py:149 | can_view_dashboard |
| POST | `/suite/schedule/minimums/add` | `cogs.pulse_suite.register_routes.<locals>.schedule_minimum_add` | cogs/pulse_suite_routes/schedule.py:183 | can_view_dashboard |
| POST | `/suite/schedule/minimums/{rule_id}/delete` | `cogs.pulse_suite.register_routes.<locals>.schedule_minimum_delete` | cogs/pulse_suite_routes/schedule.py:197 | can_view_dashboard |
| POST | `/suite/schedule/reminder-lead` | `cogs.pulse_suite.register_routes.<locals>.schedule_reminder_lead` | cogs/pulse_suite_routes/schedule.py:138 | can_view_dashboard |
| POST | `/suite/schedule/swaps/create` | `cogs.pulse_suite.register_routes.<locals>.schedule_swap_create` | cogs/pulse_suite_routes/staffing.py:122 | can_view_dashboard |
| POST | `/suite/schedule/swaps/{request_id}/cancel` | `cogs.pulse_suite.register_routes.<locals>.schedule_swap_cancel` | cogs/pulse_suite_routes/staffing.py:179 | can_view_dashboard |
| POST | `/suite/schedule/swaps/{request_id}/decision` | `cogs.pulse_suite.register_routes.<locals>.schedule_swap_decision` | cogs/pulse_suite_routes/staffing.py:187 | can_view_dashboard |
| POST | `/suite/schedule/swaps/{request_id}/respond` | `cogs.pulse_suite.register_routes.<locals>.schedule_swap_respond` | cogs/pulse_suite_routes/staffing.py:150 | can_view_dashboard |
| POST | `/suite/schedule/{shift_id}/delete` | `cogs.pulse_suite.register_routes.<locals>.schedule_delete` | cogs/pulse_suite_routes/schedule.py:169 | can_view_dashboard |
| GET | `/suite/search` | `cogs.pulse_suite.register_routes.<locals>.search_page` | cogs/pulse_suite_routes/audit.py:63 | can_view_dashboard |
| GET | `/suite/task/{task_id}` | `cogs.pulse_suite.register_routes.<locals>.task_detail` | cogs/pulse_suite_routes/tasks.py:23 | can_view_dashboard |
| POST | `/suite/task/{task_id}/meta` | `cogs.pulse_suite.register_routes.<locals>.task_meta` | cogs/pulse_suite_routes/tasks.py:32 | can_view_dashboard |
| GET | `/suite/tasks` | `cogs.pulse_suite.register_routes.<locals>.tasks_page` | cogs/pulse_suite_routes/tasks.py:12 | can_view_dashboard |
| POST | `/suite/tasks/{task_id}/move` | `cogs.pulse_suite.register_routes.<locals>.task_move` | cogs/pulse_suite_routes/tasks.py:48 | can_view_dashboard |
| GET | `/suite/team` | `cogs.pulse_suite.register_routes.<locals>.team_page` | cogs/pulse_suite_routes/leadership.py:41 | can_view_dashboard |
| GET | `/suite/time` | `cogs.pulse_suite.register_routes.<locals>.time_page` | cogs/pulse_suite_routes/schedule.py:14 | can_view_dashboard |
| GET | `/suite/training` | `cogs.pulse_suite.register_routes.<locals>.training_page` | cogs/pulse_suite_routes/promotions.py:85 | can_view_dashboard |
| POST | `/suite/training/assign` | `cogs.pulse_suite.register_routes.<locals>.training_assign` | cogs/pulse_suite_routes/promotions.py:93 | can_view_dashboard |

### `/sw.js` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/sw.js` | `pulse_pro.register.<locals>.service_worker` | pulse_pro_routes/system.py:129 | — (öffentlich/keine erkennbare Prüfung) |

### `/system` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/system` | `pulse_pro.register.<locals>.system_v5` | pulse_pro_routes/system.py:11 | Admin |

### `/tasks` (4)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/tasks` | `pulse_pro.register.<locals>.tasks_v5` | pulse_pro_routes/tasks.py:11 | can_view_dashboard (+ can_manage_tasks, can_promote, is_admin) |
| POST | `/tasks/create` | `pulse_features.register.<locals>.task_create` | pulse_features.py:61 | angemeldet |
| POST | `/tasks/distribute` | `pulse_features.register.<locals>.tasks_distribute` | pulse_features.py:23 | angemeldet (+ can_manage_tasks, can_promote, is_admin) |
| POST | `/tasks/update` | `pulse_pro.register.<locals>.update_task_v5` | pulse_pro_routes/tasks.py:34 | can_view_dashboard |

### `/team` (14)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/team` | `pulse_web.team.team_list_page` | pulse_web/team.py:10 | can_view_dashboard (+ can_promote, is_admin) |
| GET | `/team/capacity` | `pulse_phase7.register.<locals>.capacity_page` | pulse_phase7.py:291 | angemeldet (+ can_promote, can_view_analytics, is_admin) |
| GET | `/team/checklists` | `pulse_web.tickets.team_checklists_page` | pulse_web/tickets_categories.py:100 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/team/checklists/mentor` | `pulse_web.tickets.team_checklists_mentor` | pulse_web/tickets_categories.py:161 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/team/checklists/toggle` | `pulse_web.tickets.team_checklists_toggle` | pulse_web/tickets_categories.py:145 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/team/intelligenz` | `pulse_teamakte_pages.register.<locals>.team_intelligence` | pulse_teamakte_pages.py:296 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/team/planung` | `pulse_teamakte_pages.register.<locals>.team_planning` | pulse_teamakte_pages.py:285 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/team/readiness` | `pulse_phase7.register.<locals>.readiness_page` | pulse_phase7.py:326 | angemeldet (+ can_promote, can_warn, is_admin) |
| POST | `/team/readiness/criteria` | `pulse_phase7.register.<locals>.readiness_criteria` | pulse_phase7.py:373 | angemeldet (+ can_promote, is_admin) |
| POST | `/team/voice-support/audio` | `pulse_web.team.manage_voice_support_audio` | pulse_web/team_voice.py:8 | can_promote |
| POST | `/team/{user_id}/entwicklung/neu` | `pulse_teamakte_pages.register.<locals>.goal_create` | pulse_teamakte_pages.py:323 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/team/{user_id}/entwicklung/{goal_id}/status` | `pulse_teamakte_pages.register.<locals>.goal_status` | pulse_teamakte_pages.py:335 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/team/{user_id}/roles` | `pulse_web.team.team_role_manager` | pulse_web/team_voice.py:18 | can_promote (+ is_admin) |
| POST | `/team/{user_id}/roles` | `pulse_web.team.team_role_manager_save` | pulse_web/team_voice.py:49 | can_promote (+ is_admin) |

### `/team-login` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/team-login` | `pulse_web.dashboard.team_login_page` | pulse_web/dashboard.py:27 | — (öffentlich/keine erkennbare Prüfung) |

### `/team-status` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/team-status` | `pulse_pro.register.<locals>.team_status_page` | pulse_pro_routes/team.py:13 | can_view_dashboard (+ can_view_team_status) |
| POST | `/team-status/set` | `pulse_pro.register.<locals>.set_team_status` | pulse_pro_routes/team.py:84 | can_view_dashboard |

### `/team-vorstellung` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/team-vorstellung` | `pulse_public_site.register.<locals>.add_page.<locals>.handler` | pulse_public_site.py:793 | — (öffentlich/keine erkennbare Prüfung) |

### `/ticket` (3)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/ticket/transcript/{filename}` | `pulse_features.register.<locals>.ticket_transcript` | pulse_features.py:73 | ctx (+ can_manage_tickets, is_admin) |
| GET | `/ticket/{ticket_id}` | `pulse_pro.register.<locals>.ticket_detail_v5` | pulse_pro_routes/reports.py:13 | can_manage_tickets |
| GET | `/ticket/{ticket_id}/summary` | `pulse_pro.register.<locals>.ticket_summary_v5` | pulse_pro_routes/reports.py:22 | can_manage_tickets |

### `/tickets` (20)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/tickets` | `pulse_pro.register.<locals>.tickets_v5` | pulse_pro_routes/tickets.py:11 | can_view_dashboard (+ can_manage_tickets, can_promote, is_admin) |
| POST | `/tickets/action` | `pulse_web.tickets.pulse_tickets_dashboard_action` | pulse_web/tickets_evidence.py:213 | can_manage_tickets (+ is_admin) |
| POST | `/tickets/automation` | `pulse_web.tickets.pulse_ticket_automation_save` | pulse_web/tickets_panels.py:66 | Admin |
| POST | `/tickets/categories/delete` | `pulse_web.tickets.pulse_ticket_category_delete` | pulse_web/tickets_categories.py:8 | Admin |
| POST | `/tickets/categories/save` | `pulse_web.tickets.pulse_ticket_category_save` | pulse_web/tickets_panels.py:179 | Admin |
| GET | `/tickets/panels` | `pulse_web.tickets.pulse_tickets_dashboard` | pulse_web/tickets.py:252 | can_manage_tickets (+ is_admin) |
| POST | `/tickets/panels/delete` | `pulse_web.tickets.pulse_ticket_panel_delete` | pulse_web/tickets_panels.py:147 | Admin |
| POST | `/tickets/panels/duplicate` | `pulse_web.tickets.pulse_ticket_panel_duplicate` | pulse_web/tickets_panels.py:48 | Admin |
| GET | `/tickets/panels/media/{filename}` | `pulse_web.tickets.pulse_ticket_panel_media` | pulse_web/tickets_panels.py:36 | Admin |
| POST | `/tickets/panels/publish` | `pulse_web.tickets.pulse_ticket_panel_publish` | pulse_web/tickets_panels.py:124 | Admin |
| POST | `/tickets/panels/save` | `pulse_web.tickets.pulse_ticket_panel_save` | pulse_web/tickets_configuration.py:102 | Admin |
| POST | `/tickets/rate` | `pulse_features.register.<locals>.ticket_rate` | pulse_features.py:87 | ctx |
| POST | `/tickets/settings` | `pulse_web.tickets.pulse_tickets_dashboard_settings` | pulse_web/tickets_configuration.py:8 | Admin |
| POST | `/tickets/setup-panels` | `pulse_web.tickets.pulse_ticket_panels_setup` | pulse_web/tickets_configuration.py:79 | Admin |
| GET | `/tickets/tools` | `pulse_web.tickets.pulse_ticket_tools` | pulse_web/tickets_evidence.py:135 | can_manage_tickets (+ is_admin) |
| POST | `/tickets/tools/replies` | `pulse_web.tickets.pulse_ticket_tools_replies` | pulse_web/tickets_evidence.py:183 | Admin |
| POST | `/tickets/tools/unblock` | `pulse_web.tickets.pulse_ticket_tools_unblock` | pulse_web/tickets_evidence.py:202 | can_manage_tickets |
| GET | `/tickets/transcript/{ticket_id}` | `pulse_web.tickets.pulse_ticket_transcript` | pulse_web/tickets_categories.py:44 | can_manage_tickets |
| GET | `/tickets/transcript/{ticket_id}/view` | `pulse_web.tickets.pulse_ticket_transcript_view` | pulse_web/tickets_categories.py:69 | can_manage_tickets |
| POST | `/tickets/update` | `pulse_pro.register.<locals>.ticket_update_v5` | pulse_pro_routes/tickets.py:21 | can_view_dashboard (+ can_manage_tickets, can_promote, is_admin) |

### `/training` (12)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/training` | `pulse_features.register.<locals>.training_page` | pulse_features.py:203 | ctx (+ can_manage_training, can_promote, is_admin) |
| GET | `/training/certificate/{code}` | `pulse_features.register.<locals>.training_certificate_verify` | pulse_features.py:672 | ctx (+ can_manage_training, can_promote, is_admin) |
| POST | `/training/create` | `pulse_features.register.<locals>.training_create` | pulse_features.py:566 | angemeldet (+ can_manage_training, can_promote, is_admin) |
| GET | `/training/matrix` | `pulse_features.register.<locals>.training_competency_matrix` | pulse_features.py:384 | angemeldet (+ can_manage_training, can_promote, is_admin) |
| POST | `/training/paths/save` | `pulse_features.register.<locals>.training_path_save` | pulse_features.py:532 | angemeldet (+ can_manage_training, can_promote, is_admin) |
| GET | `/training/{training_id}` | `pulse_features.register.<locals>.training_detail` | pulse_features.py:582 | ctx (+ can_manage_training, can_promote, is_admin) |
| POST | `/training/{training_id}/feedback` | `pulse_features.register.<locals>.training_feedback_submit` | pulse_features.py:725 | ctx |
| POST | `/training/{training_id}/refresher` | `pulse_features.register.<locals>.training_refresher_save` | pulse_features.py:658 | ctx (+ can_manage_training, can_promote, is_admin) |
| POST | `/training/{training_id}/submit` | `pulse_features.register.<locals>.training_submit` | pulse_features.py:692 | ctx |
| GET | `/training/{training_id}/verwaltung` | `pulse_quiz_admin.register.<locals>.quiz_admin_page` | pulse_quiz_admin.py:167 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/training/{training_id}/verwaltung/einstellungen` | `pulse_quiz_admin.register.<locals>.quiz_admin_settings` | pulse_quiz_admin.py:205 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/training/{training_id}/verwaltung/frage` | `pulse_quiz_admin.register.<locals>.quiz_admin_question` | pulse_quiz_admin.py:218 | — (öffentlich/keine erkennbare Prüfung) |

### `/ultimate` (116)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/ultimate` | `pulse_web.dashboard.ultimate_dashboard` | pulse_web/dashboard_overview.py:298 | can_view_dashboard (+ can_promote, can_warn, is_admin) |
| GET | `/ultimate` | `pulse_ultimate.register.<locals>.ultimate_home` | pulse_ultimate_routes/overview.py:11 | can_view_dashboard |
| GET | `/ultimate/achievements` | `pulse_next.register.<locals>.achievements` | pulse_next.py:1144 | can_view_dashboard |
| GET | `/ultimate/analytics` | `pulse_ultimate.register.<locals>.ultimate_analytics` | pulse_ultimate_routes/analytics.py:12 | can_view_analytics |
| GET | `/ultimate/announcements` | `pulse_next.register.<locals>.announcements` | pulse_next.py:1031 | can_view_dashboard |
| POST | `/ultimate/announcements/create` | `pulse_next.register.<locals>.announcements_create` | pulse_next.py:1054 | can_view_dashboard |
| POST | `/ultimate/announcements/{announcement_id}/read` | `pulse_next.register.<locals>.announcement_read` | pulse_next.py:1068 | can_view_dashboard |
| GET | `/ultimate/api/case/{case_id}` | `pulse_ultimate.register.<locals>.ultimate_api_case` | pulse_ultimate_routes/api.py:48 | can_view_dashboard |
| GET | `/ultimate/api/copilot` | `pulse_intelligence.register.<locals>.pulse_copilot_api` | pulse_intelligence.py:664 | can_view_dashboard |
| POST | `/ultimate/api/feedback/{feedback_id}` | `pulse_ultimate.register.<locals>.ultimate_api_feedback` | pulse_ultimate_routes/api.py:59 | can_view_dashboard |
| GET | `/ultimate/api/monitor` | `pulse_ultimate.register.<locals>.ultimate_api_monitor` | pulse_ultimate_routes/api_v2.py:96 | can_view_dashboard |
| GET | `/ultimate/api/overview` | `pulse_ultimate.register.<locals>.ultimate_api_overview` | pulse_ultimate_routes/api.py:11 | can_view_dashboard |
| GET | `/ultimate/api/system-twin` | `pulse_intelligence.register.<locals>.pulse_system_twin_api` | pulse_intelligence.py:721 | can_view_dashboard |
| GET | `/ultimate/api/team` | `pulse_ultimate.register.<locals>.ultimate_api_team` | pulse_ultimate_routes/api.py:31 | can_view_dashboard |
| GET | `/ultimate/api/v2/overview` | `pulse_ultimate.register.<locals>.ultimate_api_v2_overview` | pulse_ultimate_routes/api_v2.py:44 | API-Schlüssel (X-Pulse-API-Key) |
| GET | `/ultimate/api/v2/team` | `pulse_ultimate.register.<locals>.ultimate_api_v2_team` | pulse_ultimate_routes/api_v2.py:66 | API-Schlüssel (X-Pulse-API-Key) |
| GET | `/ultimate/approvals` | `pulse_next.register.<locals>.approvals` | pulse_next.py:971 | can_view_dashboard, require_perm |
| POST | `/ultimate/approvals/{approval_id}/decide` | `pulse_next.register.<locals>.approval_decide` | pulse_next.py:1002 | can_view_dashboard |
| GET | `/ultimate/automations` | `pulse_ultimate.register.<locals>.ultimate_automations` | pulse_ultimate_routes/automations.py:12 | can_view_dashboard (+ can_promote) |
| POST | `/ultimate/automations/approvals/{request_id}/cancel` | `pulse_workflows.register.<locals>.ultimate_automation_approval_cancel` | pulse_workflows.py:895 | can_view_dashboard |
| POST | `/ultimate/automations/approvals/{request_id}/decide` | `pulse_workflows.register.<locals>.ultimate_automation_approval_decide` | pulse_workflows.py:862 | can_view_dashboard (+ can_promote) |
| POST | `/ultimate/automations/create` | `pulse_ultimate.register.<locals>.ultimate_automation_create` | pulse_ultimate_routes/automations.py:261 | can_view_dashboard |
| POST | `/ultimate/automations/retries/{retry_id}/cancel` | `pulse_workflows.register.<locals>.ultimate_automation_retry_cancel` | pulse_workflows.py:933 | can_view_dashboard |
| POST | `/ultimate/automations/retries/{retry_id}/resume` | `pulse_workflows.register.<locals>.ultimate_automation_retry_resume` | pulse_workflows.py:919 | can_view_dashboard |
| POST | `/ultimate/automations/save` | `pulse_ultimate.register.<locals>.ultimate_automation_save` | pulse_ultimate_routes/automations.py:237 | can_view_dashboard |
| GET | `/ultimate/automations/vorlagen` | `pulse_ultimate.register.<locals>.ultimate_automation_templates` | pulse_ultimate_routes/automations.py:202 | can_view_dashboard |
| POST | `/ultimate/automations/vorlagen/{template_id}` | `pulse_ultimate.register.<locals>.ultimate_automation_template_use` | pulse_ultimate_routes/automations.py:221 | can_view_dashboard |
| POST | `/ultimate/automations/{automation_id}/delete` | `pulse_ultimate.register.<locals>.ultimate_automation_delete` | pulse_ultimate_routes/automations.py:315 | can_view_dashboard |
| POST | `/ultimate/automations/{automation_id}/run` | `pulse_ultimate.register.<locals>.ultimate_automation_run` | pulse_ultimate_routes/automations.py:353 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/ultimate/automations/{automation_id}/test` | `pulse_ultimate.register.<locals>.ultimate_automation_test` | pulse_ultimate_routes/automations.py:349 | — (öffentlich/keine erkennbare Prüfung) |
| POST | `/ultimate/automations/{automation_id}/toggle` | `pulse_ultimate.register.<locals>.ultimate_automation_toggle` | pulse_ultimate_routes/automations.py:292 | can_view_dashboard |
| GET | `/ultimate/automations/{automation_id}/versions` | `pulse_workflows.register.<locals>.ultimate_automation_versions` | pulse_workflows.py:792 | can_view_dashboard |
| POST | `/ultimate/automations/{automation_id}/versions/{version}/restore` | `pulse_workflows.register.<locals>.ultimate_automation_version_restore` | pulse_workflows.py:834 | can_view_dashboard |
| GET | `/ultimate/awards` | `pulse_ultimate.register.<locals>.ultimate_awards` | pulse_ultimate_routes/awards.py:12 | can_view_dashboard |
| POST | `/ultimate/awards/create` | `pulse_ultimate.register.<locals>.ultimate_award_create` | pulse_ultimate_routes/awards.py:26 | can_view_dashboard |
| GET | `/ultimate/backup` | `pulse_next.register.<locals>.backup` | pulse_next.py:1278 | can_view_dashboard |
| POST | `/ultimate/backup/create` | `pulse_next.register.<locals>.backup_create` | pulse_next.py:1286 | can_view_dashboard |
| GET | `/ultimate/backup/{name}` | `pulse_next.register.<locals>.backup_download` | pulse_next.py:1292 | can_view_dashboard (+ is_admin) |
| POST | `/ultimate/backup/{name}/restore` | `pulse_next.register.<locals>.backup_restore` | pulse_next.py:1301 | can_view_dashboard (+ is_admin) |
| GET | `/ultimate/calendar` | `pulse_ultimate.register.<locals>.ultimate_calendar` | pulse_ultimate_routes/calendar.py:11 | can_view_dashboard (+ can_promote, is_admin) |
| POST | `/ultimate/calendar/create` | `pulse_ultimate.register.<locals>.ultimate_calendar_create` | pulse_ultimate_routes/calendar.py:102 | can_view_dashboard |
| GET | `/ultimate/calendar/{event_id}/delete` | `pulse_ultimate.register.<locals>.ultimate_calendar_delete_link` | pulse_ultimate_routes/calendar.py:126 | can_view_dashboard |
| POST | `/ultimate/calendar/{event_id}/delete` | `pulse_ultimate.register.<locals>.ultimate_calendar_delete` | pulse_ultimate_routes/calendar.py:132 | can_view_dashboard |
| POST | `/ultimate/calendar/{event_id}/rsvp` | `pulse_ultimate.register.<locals>.ultimate_calendar_rsvp` | pulse_ultimate_routes/calendar.py:86 | can_view_dashboard |
| GET | `/ultimate/cases` | `pulse_ultimate.register.<locals>.ultimate_cases` | pulse_ultimate_routes/cases.py:13 | can_view_dashboard |
| POST | `/ultimate/cases/create` | `pulse_ultimate.register.<locals>.ultimate_case_create` | pulse_ultimate_routes/cases.py:43 | can_view_dashboard |
| GET | `/ultimate/cases/{case_id}` | `pulse_ultimate.register.<locals>.ultimate_case_detail` | pulse_ultimate_routes/cases.py:95 | can_view_dashboard |
| GET | `/ultimate/cases/{case_id}/abschluss` | `pulse_case_report.register.<locals>.closing_form` | pulse_case_report.py:95 | can_view_dashboard |
| POST | `/ultimate/cases/{case_id}/abschluss` | `pulse_case_report.register.<locals>.closing_save` | pulse_case_report.py:112 | can_view_dashboard |
| GET | `/ultimate/cases/{case_id}/attachments/{attachment_id}` | `pulse_ultimate.register.<locals>.ultimate_attachment_download` | pulse_ultimate_routes/keys.py:37 | can_view_dashboard |
| POST | `/ultimate/cases/{case_id}/notiz` | `pulse_case_report.register.<locals>.internal_note` | pulse_case_report.py:126 | can_view_dashboard |
| POST | `/ultimate/cases/{case_id}/players/add` | `pulse_ultimate.register.<locals>.ultimate_case_player_add` | pulse_ultimate_routes/cases.py:261 | can_view_dashboard |
| POST | `/ultimate/cases/{case_id}/realm` | `pulse_ultimate.register.<locals>.ultimate_case_realm` | pulse_ultimate_routes/cases.py:77 | can_view_dashboard |
| POST | `/ultimate/cases/{case_id}/update` | `pulse_ultimate.register.<locals>.ultimate_case_update` | pulse_ultimate_routes/cases.py:141 | can_view_dashboard |
| GET | `/ultimate/cases/{case_id}/upload` | `pulse_ultimate.register.<locals>.ultimate_upload_page` | pulse_ultimate_routes/cases.py:163 | can_view_dashboard |
| POST | `/ultimate/cases/{case_id}/upload` | `pulse_ultimate.register.<locals>.ultimate_upload` | pulse_ultimate_routes/cases.py:170 | can_view_dashboard |
| POST | `/ultimate/certificates/create` | `pulse_ultimate.register.<locals>.ultimate_certificate_create` | pulse_ultimate_routes/analytics.py:61 | can_view_dashboard |
| GET | `/ultimate/copilot` | `pulse_intelligence.register.<locals>.pulse_copilot_page` | pulse_intelligence.py:653 | can_view_dashboard |
| POST | `/ultimate/copilot` | `pulse_intelligence.register.<locals>.pulse_copilot_ask` | pulse_intelligence.py:658 | can_view_dashboard |
| GET | `/ultimate/departments` | `pulse_ultimate.register.<locals>.ultimate_departments` | pulse_ultimate_routes/departments.py:11 | can_view_dashboard |
| POST | `/ultimate/departments/create` | `pulse_ultimate.register.<locals>.ultimate_department_create` | pulse_ultimate_routes/departments.py:31 | can_view_dashboard |
| GET | `/ultimate/departments/{department_id}` | `pulse_ultimate.register.<locals>.ultimate_department_detail` | pulse_ultimate_routes/departments.py:52 | can_view_dashboard |
| POST | `/ultimate/departments/{department_id}/add` | `pulse_ultimate.register.<locals>.ultimate_department_add` | pulse_ultimate_routes/departments.py:74 | can_view_dashboard |
| POST | `/ultimate/departments/{department_id}/remove` | `pulse_ultimate.register.<locals>.ultimate_department_remove` | pulse_ultimate_routes/departments.py:93 | can_view_dashboard |
| GET | `/ultimate/export.json` | `pulse_next.register.<locals>.export_json` | pulse_next.py:1448 | can_view_analytics |
| GET | `/ultimate/feedback` | `pulse_ultimate.register.<locals>.ultimate_feedback` | pulse_ultimate_routes/feedback.py:13 | can_view_dashboard (+ can_promote, is_admin) |
| POST | `/ultimate/feedback/create` | `pulse_ultimate.register.<locals>.ultimate_feedback_create` | pulse_ultimate_routes/feedback.py:47 | can_view_dashboard |
| GET | `/ultimate/goals` | `pulse_next.register.<locals>.goals` | pulse_next.py:1108 | can_view_dashboard |
| POST | `/ultimate/goals/create` | `pulse_next.register.<locals>.goals_create` | pulse_next.py:1125 | can_view_dashboard |
| POST | `/ultimate/goals/{goal_id}/update` | `pulse_next.register.<locals>.goals_update` | pulse_next.py:1133 | can_view_dashboard |
| GET | `/ultimate/handovers` | `pulse_ultimate.register.<locals>.ultimate_handovers` | pulse_ultimate_routes/feedback.py:65 | can_view_dashboard (+ can_promote, is_admin) |
| POST | `/ultimate/handovers/create` | `pulse_ultimate.register.<locals>.ultimate_handover_create` | pulse_ultimate_routes/feedback.py:91 | can_view_dashboard |
| POST | `/ultimate/handovers/{handover_id}/close` | `pulse_ultimate.register.<locals>.ultimate_handover_close` | pulse_ultimate_routes/feedback.py:112 | can_view_dashboard (+ can_promote, is_admin) |
| GET | `/ultimate/health-detail` | `pulse_next.register.<locals>.health_detail` | pulse_next.py:1351 | can_view_dashboard |
| GET | `/ultimate/ideas` | `pulse_next.register.<locals>.ideas` | pulse_next.py:1077 | can_view_dashboard |
| POST | `/ultimate/ideas/create` | `pulse_next.register.<locals>.ideas_create` | pulse_next.py:1092 | can_view_dashboard |
| POST | `/ultimate/ideas/{idea_id}/vote` | `pulse_next.register.<locals>.idea_vote` | pulse_next.py:1100 | can_view_dashboard |
| GET | `/ultimate/metrics` | `pulse_ultimate.register.<locals>.ultimate_metrics` | pulse_ultimate_routes/api_v2.py:85 | can_view_analytics |
| GET | `/ultimate/onboarding` | `pulse_next.register.<locals>.onboarding` | pulse_next.py:1218 | can_view_dashboard |
| GET | `/ultimate/orgchart` | `pulse_next.register.<locals>.orgchart` | pulse_next.py:1233 | can_view_dashboard |
| GET | `/ultimate/permissions` | `pulse_next.register.<locals>.permissions` | pulse_next.py:1177 | can_view_dashboard |
| POST | `/ultimate/permissions/save` | `pulse_next.register.<locals>.permissions_save` | pulse_next.py:1189 | can_view_dashboard (+ is_admin) |
| GET | `/ultimate/person/{user_id}` | `pulse_next.register.<locals>.person` | pulse_next.py:905 | can_view_dashboard (+ can_promote) |
| GET | `/ultimate/person/{user_id}/export` | `pulse_next.register.<locals>.person_export` | pulse_next.py:959 | can_view_dashboard (+ can_promote, is_admin) |
| GET | `/ultimate/polls` | `pulse_ultimate.register.<locals>.ultimate_polls` | pulse_ultimate_routes/polls.py:11 | can_view_dashboard (+ can_promote, is_admin) |
| POST | `/ultimate/polls/create` | `pulse_ultimate.register.<locals>.ultimate_poll_create` | pulse_ultimate_routes/polls.py:40 | can_view_dashboard |
| POST | `/ultimate/polls/{poll_id}/vote` | `pulse_ultimate.register.<locals>.ultimate_poll_vote` | pulse_ultimate_routes/polls.py:60 | can_view_dashboard |
| POST | `/ultimate/promotions/create` | `pulse_next.register.<locals>.promotions_create` | pulse_next.py:985 | can_view_dashboard |
| GET | `/ultimate/reports` | `pulse_next.register.<locals>.reports` | pulse_next.py:1255 | can_view_analytics |
| GET | `/ultimate/reports.csv` | `pulse_next.register.<locals>.reports_csv` | pulse_next.py:1270 | can_view_analytics |
| GET | `/ultimate/roblox` | `pulse_ultimate.register.<locals>.ultimate_roblox` | pulse_ultimate_routes/cases.py:214 | can_view_dashboard |
| POST | `/ultimate/roblox/save` | `pulse_ultimate.register.<locals>.ultimate_roblox_save` | pulse_ultimate_routes/cases.py:237 | can_view_dashboard |
| GET | `/ultimate/sandbox` | `pulse_intelligence.register.<locals>.pulse_sandbox_page` | pulse_intelligence.py:813 | can_view_dashboard |
| POST | `/ultimate/sandbox` | `pulse_intelligence.register.<locals>.pulse_sandbox_validate` | pulse_intelligence.py:818 | can_view_dashboard |
| GET | `/ultimate/scoreboard` | `pulse_next.register.<locals>.scoreboard` | pulse_next.py:1375 | can_view_analytics |
| GET | `/ultimate/search` | `pulse_next.register.<locals>.global_search` | pulse_next.py:1008 | can_view_dashboard |
| GET | `/ultimate/security` | `pulse_next.register.<locals>.security_center` | pulse_next.py:1463 | can_view_dashboard |
| GET | `/ultimate/shifts` | `pulse_next.register.<locals>.shifts` | pulse_next.py:1339 | can_view_dashboard |
| GET | `/ultimate/simulator` | `pulse_intelligence.register.<locals>.pulse_simulator_page` | pulse_intelligence.py:761 | can_view_dashboard |
| POST | `/ultimate/simulator/run` | `pulse_intelligence.register.<locals>.pulse_simulator_run` | pulse_intelligence.py:766 | can_view_dashboard |
| GET | `/ultimate/status` | `pulse_ultimate.register.<locals>.ultimate_public_status` | pulse_ultimate_routes/analytics.py:84 | — (öffentlich/keine erkennbare Prüfung) |
| GET | `/ultimate/support` | `pulse_next.register.<locals>.support` | pulse_next.py:1387 | can_view_analytics |
| GET | `/ultimate/system` | `pulse_ultimate.register.<locals>.ultimate_system` | pulse_ultimate_routes/system.py:11 | can_view_dashboard |
| GET | `/ultimate/system-twin` | `pulse_intelligence.register.<locals>.pulse_system_twin` | pulse_intelligence.py:670 | can_view_dashboard |
| POST | `/ultimate/system/api-key` | `pulse_ultimate.register.<locals>.ultimate_api_key_create` | pulse_ultimate_routes/api_v2.py:11 | can_view_dashboard (+ is_admin) |
| POST | `/ultimate/system/api-key/{key_id}/revoke` | `pulse_ultimate.register.<locals>.ultimate_api_key_revoke` | pulse_ultimate_routes/keys.py:27 | Admin |
| GET | `/ultimate/system/api-keys` | `pulse_ultimate.register.<locals>.ultimate_api_keys` | pulse_ultimate_routes/keys.py:13 | can_view_dashboard (+ is_admin) |
| POST | `/ultimate/system/branding` | `pulse_ultimate.register.<locals>.ultimate_branding` | pulse_ultimate_routes/keys.py:60 | can_view_dashboard |
| GET | `/ultimate/tasks` | `pulse_next.register.<locals>.taskboard` | pulse_next.py:1403 | can_view_dashboard |
| GET | `/ultimate/team` | `pulse_ultimate.register.<locals>.ultimate_team` | pulse_ultimate_routes/overview.py:99 | can_view_dashboard |
| GET | `/ultimate/team-trends` | `pulse_next.register.<locals>.team_trends` | pulse_next.py:1432 | can_view_analytics |
| POST | `/ultimate/team/status` | `pulse_ultimate.register.<locals>.ultimate_team_status` | pulse_ultimate_routes/analytics.py:41 | can_view_dashboard |
| GET | `/ultimate/team/{user_id}` | `pulse_ultimate.register.<locals>.ultimate_member` | pulse_ultimate_routes/overview.py:152 | can_view_dashboard (+ can_promote, is_admin) |
| POST | `/ultimate/team/{user_id}/update` | `pulse_ultimate.register.<locals>.ultimate_member_update` | pulse_ultimate_routes/overview.py:208 | can_view_dashboard (+ is_admin) |
| GET | `/ultimate/workflows` | `pulse_next.register.<locals>.workflows` | pulse_next.py:1311 | can_view_dashboard |
| POST | `/ultimate/workflows/create` | `pulse_next.register.<locals>.workflows_create` | pulse_next.py:1324 | can_view_dashboard |

### `/voice-support` (2)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/voice-support` | `pulse_pro.register.<locals>.voice_support_v5` | pulse_pro_routes/voice.py:11 | can_view_dashboard (+ can_manage_tickets, can_promote, is_admin) |
| POST | `/voice-support/save` | `pulse_pro.register.<locals>.voice_support_save` | pulse_pro_routes/voice.py:137 | Admin |

### `/vorlagen` (7)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/vorlagen` | `pulse_templates_pages.register.<locals>.templates_page` | pulse_templates_pages.py:51 | can_view_dashboard (+ is_admin) |
| POST | `/vorlagen/import` | `pulse_templates_pages.register.<locals>.template_import` | pulse_templates_pages.py:172 | Admin |
| POST | `/vorlagen/neu` | `pulse_templates_pages.register.<locals>.template_create` | pulse_templates_pages.py:114 | can_view_dashboard |
| GET | `/vorlagen/{template_id}` | `pulse_templates_pages.register.<locals>.template_detail` | pulse_templates_pages.py:87 | can_view_dashboard |
| POST | `/vorlagen/{template_id}/archivieren` | `pulse_templates_pages.register.<locals>.toggle.<locals>.handler` | pulse_templates_pages.py:153 | can_view_dashboard |
| POST | `/vorlagen/{template_id}/speichern` | `pulse_templates_pages.register.<locals>.template_save` | pulse_templates_pages.py:130 | can_view_dashboard |
| POST | `/vorlagen/{template_id}/wiederherstellen` | `pulse_templates_pages.register.<locals>.toggle.<locals>.handler` | pulse_templates_pages.py:153 | can_view_dashboard |

### `/warns` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/warns` | `pulse_pro.register.<locals>.warns_v5` | pulse_pro_routes/warnings.py:32 | angemeldet (+ can_manage_team_warnings) |

### `/warns.csv` (1)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/warns.csv` | `pulse_pro.register.<locals>.warns_csv` | pulse_pro_routes/warnings.py:71 | angemeldet (+ can_manage_team_warnings) |

### `/wiki` (4)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/wiki` | `pulse_features.register.<locals>.wiki_page` | pulse_features.py:97 | ctx (+ can_manage_wiki, can_promote, is_admin) |
| POST | `/wiki/save` | `pulse_features.register.<locals>.wiki_save` | pulse_features.py:159 | angemeldet (+ can_manage_wiki, can_promote, is_admin) |
| GET | `/wiki/{page_id}` | `pulse_features.register.<locals>.wiki_detail` | pulse_features.py:109 | ctx (+ can_manage_wiki, can_promote, is_admin) |
| POST | `/wiki/{page_id}/restore/{version_number}` | `pulse_features.register.<locals>.wiki_restore_version` | pulse_features.py:181 | angemeldet (+ can_manage_wiki, can_promote, is_admin) |

### `/wissen` (4)

| Methode | Pfad | Handler | Ort | Prüfung |
|---|---|---|---|---|
| GET | `/wissen` | `pulse_wiki_pages.register.<locals>.wiki_search_page` | pulse_wiki_pages.py:92 | can_view_dashboard |
| POST | `/wissen/{page_id}/freigabe` | `pulse_wiki_pages.register.<locals>.wiki_review_action` | pulse_wiki_pages.py:122 | angemeldet |
| POST | `/wissen/{page_id}/gelesen` | `pulse_wiki_pages.register.<locals>.wiki_acknowledge` | pulse_wiki_pages.py:113 | can_view_dashboard |
| POST | `/wissen/{page_id}/pflicht` | `pulse_wiki_pages.register.<locals>.wiki_set_required` | pulse_wiki_pages.py:149 | angemeldet |


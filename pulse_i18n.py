"""Dependency-light locale support for Pulse Discord responses.

User preference is stored per Discord user. The auto preference follows the Discord
client locale when supported and otherwise safely falls back to German.
"""
from __future__ import annotations

LANGUAGES = {"de": "Deutsch", "en": "English"}
PREFERENCE_CHOICES = {
    "auto": "Automatisch (Discord)",
    "de": "Deutsch",
    "en": "English",
}
DEFAULT_LOCALE = "de"
SETTING_PREFIX = "pulse_locale"


def setting_key(user_id) -> str:
    return f"{SETTING_PREFIX}:{str(user_id)}"


def normalize_preference(value) -> str:
    """Normalize a stored or requested preference to auto, de or en."""
    raw = str(value or "auto").strip().lower().replace("_", "-")
    if raw in {"", "auto", "automatic", "system"}:
        return "auto"
    language = raw.split("-", 1)[0]
    if language in LANGUAGES:
        return language
    raise ValueError("Unterstützte Sprachen sind automatisch, Deutsch und English.")


def _locale_language(value) -> str | None:
    raw = getattr(value, "value", value)
    language = str(raw or "").strip().lower().replace("_", "-").split("-", 1)[0]
    return language if language in LANGUAGES else None


def resolve_locale(preference="auto", discord_locale=None) -> str:
    """Resolve a preference; unsupported Discord locales always fall back to German."""
    selected = normalize_preference(preference)
    if selected != "auto":
        return selected
    return _locale_language(discord_locale) or DEFAULT_LOCALE


def get_preference(user_id) -> str:
    """Load only this user's locale preference; broken/missing storage means auto."""
    if user_id is None:
        return "auto"
    try:
        import pulse_db
        return normalize_preference(pulse_db.get_setting(setting_key(user_id), "auto"))
    except Exception:
        return "auto"


def get_locale(user_id, discord_locale=None) -> str:
    return resolve_locale(get_preference(user_id), discord_locale)


def set_locale(user_id, preference) -> str:
    """Persist a validated preference for exactly one Discord user."""
    if user_id is None:
        raise ValueError("Für die Spracheinstellung wird eine Discord-Nutzer-ID benötigt.")
    selected = normalize_preference(preference)
    import pulse_db
    pulse_db.set_setting(setting_key(user_id), selected)
    return selected


MESSAGES = {
    "de": {
        "guild_only": "Nur auf dem Server verfügbar.",
        "no_access": "❌ Du hast keinen Zugriff auf Pulse.",
        "language_title": "🌐 Pulse-Sprache",
        "language_saved": "Deine Pulse-Sprache wurde auf **{language}** gesetzt.",
        "language_auto": "Deine Pulse-Sprache folgt jetzt der unterstützten Sprache deines Discord-Clients. Nicht unterstützte Sprachen verwenden Deutsch.",
        "language_error": "Deine Spracheinstellung konnte gerade nicht gespeichert werden.",
        "profile_title": "👤 Dein Pulse-Profil · {display_name}",
        "profile_description": "Deine persönlichen Team- und Arbeitsinformationen. Nur für dich sichtbar.",
        "profile_role": "Teamrolle",
        "role_none": "Keine Teamrolle",
        "profile_duty": "Dienststatus",
        "duty_online": "🟢 Im Dienst",
        "duty_break": "☕ In Pause",
        "duty_offline": "⚪ Nicht im Dienst",
        "profile_week": "Wochenzeit",
        "profile_week_value": "{duration} von {goal:g} h · {percent} %",
        "profile_tasks": "Offene Aufgaben",
        "profile_tickets": "Übernommene Tickets",
        "profile_training": "Bestandene Schulungen",
        "profile_dashboard": "Mein Pulse",
        "profile_open_dashboard": "Persönliche Übersicht öffnen",
        "profile_footer": "Pulse Pro · Persönliche Ansicht",
        "profile_error": "Dein Pulse-Profil konnte gerade nicht geladen werden.",
        "help_title": "📖 Pulse-Hilfe",
        "help_dashboard": "Alles Wichtige findest du auch im Dashboard: [Mein Pulse]({url})",
        "help_continued": " (Forts.)",
        "help_overflow": "\nNicht alle Befehle passen in diese Nachricht – Discord zeigt alle unter „/“.",
        "help_footer": "Es werden nur Befehle angezeigt, die zu deinen Rechten passen.",
        "section_duty": "⏱ Dienst & ich",
        "section_team": "🧭 Team",
        "section_moderation": "⚠ Moderation",
        "section_leadership": "🛡 Führung",
        "section_setup": "⚙ Einrichtung & Wartung",
        "duty_team_only": "❌ Den Dienst können nur Teammitglieder starten und beenden.",
        "duty_action_unavailable": "Diese Aktion ist gerade nicht möglich.",
        "duty_start_already_running": "Du hast bereits eine laufende Schicht.",
        "duty_start_warning_lock": "Schicht-Start gesperrt: Du hast bereits 5 aktive Verwarnungen!",
        "duty_start_success": "Schicht gestartet – viel Erfolg!",
        "duty_start_leave_active": "Schicht gestartet. Deine Abmeldung bleibt bis {date} hinterlegt und wird nicht automatisch beendet.",
        "duty_break_success": "Pause gestartet.",
        "duty_resume_success": "Schicht fortgesetzt.",
        "duty_end_success": "Schicht beendet – {duration} gutgeschrieben.",
        "duty_status_offline": "Du bist nicht im Dienst. Diese Woche: {week}.",
        "duty_status_online": "Du bist im Dienst seit {duration}. Diese Woche: {week}.",
        "duty_status_break": "Du bist in der Pause seit {duration}. Diese Woche: {week}.",
        "duty_note_team_only": "❌ Schichtnotizen können nur Teammitglieder verwenden.",
        "duty_note_permission": "❌ Dir fehlt die Berechtigung zum Erstellen von Schichtnotizen.",
        "duty_note_required": "❌ Bitte gib eine Notiz ein.",
        "duty_note_too_long": "❌ Eine Schichtnotiz darf höchstens 1.000 Zeichen enthalten.",
        "duty_note_read_error": "❌ Der aktuelle Dienststatus konnte nicht gelesen werden ({error_type}).",
        "duty_note_inactive": "❌ Du bist aktuell nicht im Dienst. Starte zuerst mit /dienst start eine Schicht.",
        "duty_note_saved": "✅ Schichtnotiz wurde privat gespeichert und deiner laufenden Schicht zugeordnet.",
        "duty_notes_team_only": "❌ Schichtnotizen können nur Teammitglieder einsehen.",
        "duty_notes_lead_only": "❌ Schichtnotizen anderer Teammitglieder sind nur für die Leitung freigegeben.",
        "duty_notes_none": "📝 Für **{name}** liegen noch keine Schichtnotizen vor.",
        "duty_notes_title": "**Schichtnotizen für {name}**",
        "duty_notes_more_hidden": "… weitere Einträge ausgeblendet.",
        "duty_panel_admin_only": "❌ Nur Admins können das Dienst-Panel veröffentlichen.",
        "duty_panel_send_error": "❌ Pulse kann hier nicht senden ({error_type}). Kanalrechte prüfen.",
        "ticket_team_only": "Nur das Ticket-Team kann das nutzen.",
        "ticket_open_only": "Bitte in einem offenen Ticket-Kanal verwenden.",
        "ticket_note_team_only": "Nur das Ticket-Team kann interne Notizen speichern.",
        "ticket_note_context": "Das Ticket ist nicht mehr offen oder der Kontext stimmt nicht.",
        "ticket_note_saved": "🔒 Interne Notiz gespeichert. Sie wurde nicht im Ticket-Kanal veröffentlicht.",
        "ticket_notes_empty": "Für dieses Ticket gibt es auf dieser Seite keine internen Notizen.",
        "ticket_links_empty": "Für dieses Ticket gibt es keine Verknüpfungen auf dieser Seite.",
        "ticket_channel_unavailable": "Kanal nicht verfügbar",
        "ticket_unlink_success": "🔓 Ticket-Verknüpfung entfernt.",
        "ticket_unlink_missing": "Diese Ticket-Verknüpfung bestand nicht.",
        "ticket_summary_read_error": "Der Ticketverlauf konnte nicht gelesen werden. Bitte die Kanal-Berechtigungen prüfen.",
        "ticket_summary_empty": "Es gibt noch keine auswertbaren Textnachrichten für eine Zusammenfassung.",
        "ticket_summary_saved": "Die Zusammenfassung wurde zusätzlich als interne Ticketnotiz gespeichert.",
        "ticket_quick_reply_missing": "Diese Schnellantwort gibt es für die Kategorie nicht (Dashboard → Ticket-Werkzeuge).",
        "ticket_handover_permission": "Übergeben geht nur an Teammitglieder mit Ticket-Recht.",
        "ticket_ban_team_only": "Nur das Ticket-Team kann Ticket-Sperren setzen.",
        "ticket_ban_citizen_only": "Ticket-Sperren gelten nur für Bürger – nicht für Teammitglieder, Bots oder dich selbst.",
        "ticket_unban_team_only": "Nur das Ticket-Team kann Ticket-Sperren aufheben.",
        "ticket_unban_success": "✅ Sperre aufgehoben.",
        "ticket_unban_missing": "Für diese Person gab es keine Sperre.",
        "ticket_note_modal_title": "Interne Ticketnotiz",
        "ticket_note_modal_label": "Notiz (nur für berechtigtes Team)",
        "ticket_note_modal_placeholder": "Interne Information für die weitere Ticketbearbeitung …",
        "ticket_notes_title": "🔒 Interne Notizen · Ticket {ticket_id}",
        "ticket_notes_footer": "Seite {page} · jeweils zwei Notizen",
        "ticket_link_already": "🔗 Ticket **{ticket_id}** ist bereits mit diesem Ticket verknüpft.",
        "ticket_link_success": "🔗 Ticket **{ticket_id}** und **{related_id}** wurden intern verknüpft.",
        "ticket_links_title": "🔗 Verknüpfte Tickets · {ticket_id}",
        "ticket_links_footer": "Seite {page}{more}",
        "ticket_links_more": " · weitere Einträge vorhanden",
        "ticket_summary_title": "🧾 Übergabe-Zusammenfassung · {ticket_id}",
        "ticket_summary_save_error": "Die interne Notiz konnte nicht gespeichert werden: {error}",
        "ticket_similar_title": "🔎 Ähnliche Tickets · {ticket_id}",
        "ticket_similar_footer": "Lokaler Textvergleich archivierter Transkripte · keine externe KI",
        "ticket_handover_title": "🔁 **Übergabe** an {assignee} durch {actor}",
        "ticket_handover_note": "📝 {note}",
        "ticket_ban_until": "🚫 {member} kann bis {date} keine neuen Tickets öffnen.",
        "duty_panel_published": "✅ Dienst-Panel veröffentlicht.",
    },
    "en": {
        "guild_only": "This command is only available in a server.",
        "no_access": "❌ You do not have access to Pulse.",
        "language_title": "🌐 Pulse language",
        "language_saved": "Your Pulse language is now **{language}**.",
        "language_auto": "Pulse will now follow your Discord client's supported language. Unsupported languages fall back to German.",
        "language_error": "Your language preference could not be saved right now.",
        "profile_title": "👤 Your Pulse profile · {display_name}",
        "profile_description": "Your personal team and work information. Only visible to you.",
        "profile_role": "Team role",
        "role_none": "No team role",
        "profile_duty": "Duty status",
        "duty_online": "🟢 On duty",
        "duty_break": "☕ On break",
        "duty_offline": "⚪ Off duty",
        "profile_week": "Weekly time",
        "profile_week_value": "{duration} of {goal:g} h · {percent} %",
        "profile_tasks": "Open tasks",
        "profile_tickets": "Assigned tickets",
        "profile_training": "Completed training",
        "profile_dashboard": "My Pulse",
        "profile_open_dashboard": "Open personal overview",
        "profile_footer": "Pulse Pro · Personal view",
        "profile_error": "Your Pulse profile could not be loaded right now.",
        "help_title": "📖 Pulse help",
        "help_dashboard": "You can also find everything important in the dashboard: [My Pulse]({url})",
        "help_continued": " (continued)",
        "help_overflow": "\nNot all commands fit in this message – Discord lists all commands under “/”.",
        "help_footer": "Only commands available to your permissions are shown.",
        "section_duty": "⏱ Duty & me",
        "section_team": "🧭 Team",
        "section_moderation": "⚠ Moderation",
        "section_leadership": "🛡 Leadership",
        "section_setup": "⚙ Setup & maintenance",
        "duty_team_only": "❌ Only team members can start or end a shift.",
        "duty_action_unavailable": "This action is not available right now.",
        "duty_start_already_running": "You already have an active shift.",
        "duty_start_warning_lock": "Shift start blocked: you have 5 active warnings.",
        "duty_start_success": "Shift started – good luck!",
        "duty_start_leave_active": "Shift started. Your leave remains recorded until {date} and will not be ended automatically.",
        "duty_break_success": "Break started.",
        "duty_resume_success": "Shift resumed.",
        "duty_end_success": "Shift ended – {duration} credited.",
        "duty_status_offline": "You are off duty. This week: {week}.",
        "duty_status_online": "You have been on duty for {duration}. This week: {week}.",
        "duty_status_break": "You have been on break for {duration}. This week: {week}.",
        "duty_note_team_only": "❌ Only team members can use shift notes.",
        "duty_note_permission": "❌ You do not have permission to create shift notes.",
        "duty_note_required": "❌ Please enter a note.",
        "duty_note_too_long": "❌ A shift note may contain no more than 1,000 characters.",
        "duty_note_read_error": "❌ The current shift status could not be read ({error_type}).",
        "duty_note_inactive": "❌ You are currently off duty. Start a shift with /dienst start first.",
        "duty_note_saved": "✅ Shift note saved privately and linked to your active shift.",
        "duty_notes_team_only": "❌ Only team members can view shift notes.",
        "duty_notes_lead_only": "❌ Shift notes for other team members are only available to leadership.",
        "duty_notes_none": "📝 There are no shift notes for **{name}** yet.",
        "duty_notes_title": "**Shift notes for {name}**",
        "duty_notes_more_hidden": "… additional entries hidden.",
        "duty_panel_admin_only": "❌ Only admins can publish the duty panel.",
        "duty_panel_send_error": "❌ Pulse cannot send messages here ({error_type}). Check channel permissions.",
        "ticket_team_only": "Only the ticket team can use this.",
        "ticket_open_only": "Please use this command in an open ticket channel.",
        "ticket_note_team_only": "Only the ticket team can save internal notes.",
        "ticket_note_context": "The ticket is no longer open or the context does not match.",
        "ticket_note_saved": "🔒 Internal note saved. It was not posted in the ticket channel.",
        "ticket_notes_empty": "There are no internal notes for this ticket on this page.",
        "ticket_links_empty": "There are no linked tickets for this ticket on this page.",
        "ticket_channel_unavailable": "Channel unavailable",
        "ticket_unlink_success": "🔓 Ticket link removed.",
        "ticket_unlink_missing": "This ticket link did not exist.",
        "ticket_summary_read_error": "The ticket history could not be read. Please check channel permissions.",
        "ticket_summary_empty": "There are no readable text messages to summarize yet.",
        "ticket_summary_saved": "The summary was also saved as an internal ticket note.",
        "ticket_quick_reply_missing": "This quick reply is not available for this category (Dashboard → Ticket tools).",
        "ticket_handover_permission": "Tickets can only be handed over to team members with ticket permissions.",
        "ticket_ban_team_only": "Only the ticket team can issue ticket blocks.",
        "ticket_ban_citizen_only": "Ticket blocks apply to citizens only – not team members, bots or yourself.",
        "ticket_unban_team_only": "Only the ticket team can lift ticket blocks.",
        "ticket_unban_success": "✅ Ticket block lifted.",
        "ticket_unban_missing": "This person did not have a ticket block.",
        "ticket_note_modal_title": "Internal ticket note",
        "ticket_note_modal_label": "Note (authorized team only)",
        "ticket_note_modal_placeholder": "Internal information for continued ticket handling …",
        "ticket_notes_title": "🔒 Internal notes · Ticket {ticket_id}",
        "ticket_notes_footer": "Page {page} · two notes per page",
        "ticket_link_already": "🔗 Ticket **{ticket_id}** is already linked to this ticket.",
        "ticket_link_success": "🔗 Ticket **{ticket_id}** and **{related_id}** were linked internally.",
        "ticket_links_title": "🔗 Linked tickets · {ticket_id}",
        "ticket_links_footer": "Page {page}{more}",
        "ticket_links_more": " · more entries available",
        "ticket_summary_title": "🧾 Handover summary · {ticket_id}",
        "ticket_summary_save_error": "The internal note could not be saved: {error}",
        "ticket_similar_title": "🔎 Similar tickets · {ticket_id}",
        "ticket_similar_footer": "Local comparison of archived transcripts · no external AI",
        "ticket_handover_title": "🔁 **Handover** to {assignee} by {actor}",
        "ticket_handover_note": "📝 {note}",
        "ticket_ban_until": "🚫 {member} cannot open new tickets until {date}.",
        "duty_panel_published": "✅ Duty panel published.",
    },
}


_DUTY_FIXED_MESSAGES = {
    "Du hast bereits eine laufende Schicht.": "duty_start_already_running",
    "Schicht-Start gesperrt: Du hast bereits 5 aktive Verwarnungen!": "duty_start_warning_lock",
    "Schicht gestartet – viel Erfolg!": "duty_start_success",
    "Pause gestartet.": "duty_break_success",
    "Schicht fortgesetzt.": "duty_resume_success",
    "Diese Aktion ist gerade nicht möglich.": "duty_action_unavailable",
}


def translate_duty_message(locale, message: str) -> str:
    """Translate the shared /dienst result returned by webserver without changing shift logic."""
    text = str(message or "")
    if _locale_language(locale) != "en":
        return text
    key = _DUTY_FIXED_MESSAGES.get(text)
    if key:
        return translate(locale, key)
    leave_prefix = "Schicht gestartet. Deine Abmeldung bleibt bis "
    leave_suffix = " hinterlegt und wird nicht automatisch beendet."
    if text.startswith(leave_prefix) and text.endswith(leave_suffix):
        date = text[len(leave_prefix):-len(leave_suffix)]
        return translate(locale, "duty_start_leave_active", date=date)
    end_prefix = "Schicht beendet – "
    end_marker = " gutgeschrieben."
    if text.startswith(end_prefix) and end_marker in text:
        duration, tail = text[len(end_prefix):].split(end_marker, 1)
        # Keep any optional handover details intact; only translate the stable result sentence.
        return translate(locale, "duty_end_success", duration=duration) + tail
    status_offline = "Du bist nicht im Dienst. Diese Woche: "
    if text.startswith(status_offline) and text.endswith("."):
        week = text[len(status_offline):-1]
        return translate(locale, "duty_status_offline", week=week)
    status_online = "Du bist im Dienst seit "
    if text.startswith(status_online) and ". Diese Woche: " in text and text.endswith("."):
        duration, week = text[len(status_online):].rsplit(". Diese Woche: ", 1)
        return translate(locale, "duty_status_online", duration=duration, week=week[:-1])
    status_break = "Du bist in der Pause seit "
    if text.startswith(status_break) and ". Diese Woche: " in text and text.endswith("."):
        duration, week = text[len(status_break):].rsplit(". Diese Woche: ", 1)
        return translate(locale, "duty_status_break", duration=duration, week=week[:-1])
    return text


_TICKET_FIXED_MESSAGES = {
    "Nur das Ticket-Team kann das nutzen.": "ticket_team_only",
    "Bitte in einem offenen Ticket-Kanal verwenden.": "ticket_open_only",
    "Nur das Ticket-Team kann interne Notizen speichern.": "ticket_note_team_only",
    "Das Ticket ist nicht mehr offen oder der Kontext stimmt nicht.": "ticket_note_context",
    "🔒 Interne Notiz gespeichert. Sie wurde nicht im Ticket-Kanal veröffentlicht.": "ticket_note_saved",
    "Für dieses Ticket gibt es auf dieser Seite keine internen Notizen.": "ticket_notes_empty",
    "Für dieses Ticket gibt es keine Verknüpfungen auf dieser Seite.": "ticket_links_empty",
    "Kanal nicht verfügbar": "ticket_channel_unavailable",
    "🔓 Ticket-Verknüpfung entfernt.": "ticket_unlink_success",
    "Diese Ticket-Verknüpfung bestand nicht.": "ticket_unlink_missing",
    "Der Ticketverlauf konnte nicht gelesen werden. Bitte die Kanal-Berechtigungen prüfen.": "ticket_summary_read_error",
    "Es gibt noch keine auswertbaren Textnachrichten für eine Zusammenfassung.": "ticket_summary_empty",
    "Die Zusammenfassung wurde zusätzlich als interne Ticketnotiz gespeichert.": "ticket_summary_saved",
    "Keine ausreichend ähnlichen archivierten Tickets mit lesbarem Transkript gefunden.": "ticket_similar_empty",
    "Diese Schnellantwort gibt es für die Kategorie nicht (Dashboard → Ticket-Werkzeuge).": "ticket_quick_reply_missing",
    "Übergeben geht nur an Teammitglieder mit Ticket-Recht.": "ticket_handover_permission",
    "Nur das Ticket-Team kann Ticket-Sperren setzen.": "ticket_ban_team_only",
    "Ticket-Sperren gelten nur für Bürger – nicht für Teammitglieder, Bots oder dich selbst.": "ticket_ban_citizen_only",
    "Nur das Ticket-Team kann Ticket-Sperren aufheben.": "ticket_unban_team_only",
    "✅ Sperre aufgehoben.": "ticket_unban_success",
    "Für diese Person gab es keine Sperre.": "ticket_unban_missing",
}


def translate_ticket_message(locale, message: str) -> str:
    """Translate stable ticket-tool responses; keep German fallback for unknown backend errors."""
    text = str(message or "")
    if _locale_language(locale) != "en":
        return text
    key = _TICKET_FIXED_MESSAGES.get(text)
    return translate(locale, key) if key else text


_SECTION_KEYS = {
    "⏱ Dienst & ich": "section_duty",
    "🧭 Team": "section_team",
    "⚠ Moderation": "section_moderation",
    "🛡 Führung": "section_leadership",
    "⚙ Einrichtung & Wartung": "section_setup",
}


def translate(locale, key: str, **values) -> str:
    """Translate a known message and safely fall back to its German source string."""
    language = _locale_language(locale) or DEFAULT_LOCALE
    template = MESSAGES.get(language, MESSAGES[DEFAULT_LOCALE]).get(
        key, MESSAGES[DEFAULT_LOCALE].get(key, key)
    )
    try:
        return template.format(**values)
    except (KeyError, ValueError):
        return template


def translate_help_section(locale, title: str) -> str:
    key = _SECTION_KEYS.get(str(title or ""))
    return translate(locale, key) if key else str(title or "")


# --------------------------------------------------------------------------- #10: häufige Bot-Antworten (zentral übersetzt)
# Exakte deutsche Sätze, die viele Befehle gemeinsam verwenden, samt den Antworten der neueren Befehle. Unbekannte Texte bleiben
# unverändert (deutsch). Übersetzt wird nur für Personen mit englischer Sprache; nichts davon ändert Rechte oder Inhalte.
COMMON_EN = {
    "Nur auf dem Server verfügbar.": "Only available on the server.",
    "❌ Nur auf einem Server verfügbar.": "❌ Only available on a server.",
    "❌ Nur auf dem Server.": "❌ Only available on the server.",
    "❌ Nur auf einem Discord-Server verfügbar.": "❌ Only available on a Discord server.",
    "Dieser Befehl ist nur auf einem Discord-Server verfügbar.": "This command is only available on a Discord server.",
    "Dieser Befehl funktioniert nur auf dem Server.": "This command only works on the server.",
    "❌ Kein Zugriff.": "❌ No access.",
    "❌ Keine Berechtigung.": "❌ You do not have permission.",
    "❌ Dafür fehlt dir die Berechtigung.": "❌ You do not have the permission for this.",
    "❌ Dafür fehlt dir ein Moderationsrecht.": "❌ You need a moderation permission for this.",
    "❌ Aktion nicht erlaubt.": "❌ Action not allowed.",
    "❌ Nur Administratoren.": "❌ Administrators only.",
    "❌ Kein Zugriff auf Fallakten.": "❌ No access to case files.",
    "❌ Du hast keinen Zugriff auf Pulse.": "❌ You do not have access to Pulse.",
    "❌ Kein Teamzugriff.": "❌ No team access.",
    "Ticket nicht gefunden.": "Ticket not found.",
    "Dieser Supportfall ist bereits geschlossen.": "This support case is already closed.",
    "⏳ Wird bereits ausgeführt.": "⏳ Already in progress.",
    "❌ Aufgabe nicht gefunden.": "❌ Task not found.",
    "Die Aufgabe ist bereits erledigt.": "The task is already done.",
    "❌ Du bist nicht für diese Aufgabe zuständig.": "❌ You are not responsible for this task.",
    "❌ Bots können keine Team-Aufgaben erhalten.": "❌ Bots cannot receive team tasks.",
    "Bots können keine Team-Aufgaben erhalten.": "Bots cannot receive team tasks.",
    "Das ausgewählte Mitglied ist kein Teammitglied.": "The selected member is not a team member.",
    "Titel und Nachricht dürfen nicht leer sein.": "Title and message must not be empty.",
    "✅ Du hast nichts zu bestätigen.": "✅ You have nothing to confirm.",
    "Dazu habe ich keine Stelle im Regelwerk gefunden. Frag im Zweifel das Serverteam.": "I found no passage in the rules for that. If in doubt, ask the server team.",
    "❌ Diese Karte ist für das Team.": "❌ This card is for the team.",
    "❌ Diese Umfrage ist für das Team.": "❌ This poll is for the team.",
    "❌ Dieser Termin kann keine Zu-/Absagen sammeln.": "❌ This event cannot collect RSVPs.",
    "Termin nicht gefunden.": "Event not found.",
    "📅 Du hast aktuell keine kommenden Event- oder Meeting-Anmeldungen.": "📅 You have no upcoming event or meeting sign-ups.",
    "🎫 Du hast auf diesem Server noch keine Tickets erstellt.": "🎫 You have not created any tickets on this server yet.",
    "🔔 Erinnerung wurde gesendet.": "🔔 Reminder sent.",
    "🔒 Ticket wird archiviert …": "🔒 Archiving ticket …",
    "Moderationsentscheidung anfechten": "Appeal a moderation decision",
    "Warum möchtest du Einspruch einlegen?": "Why do you want to appeal?",
    "Beschreibe sachlich, warum die Entscheidung geprüft werden sollte …": "Briefly explain why the decision should be reviewed …",
    "Interne Ticketnotiz": "Internal ticket note",
    "Notiz (nur für berechtigtes Team)": "Note (authorized team only)",
    "Interne Information für die weitere Ticketbearbeitung …": "Internal information for continued ticket handling …",
}

_ERROR_PATTERNS_EN = (
    (r"^❌ Dafür fehlen dir Discord-Rechte: (.+)\.$", "❌ You are missing Discord permissions: {0}."),
    (r"^❌ Pulse fehlen auf diesem Server Rechte: (.+)\. Bitte ein Admin prüfen lassen\.$", "❌ Pulse is missing permissions on this server: {0}. Please ask an admin to check."),
    (r"^❌ Dir fehlt die nötige Rolle für diesen Befehl\.$", "❌ You do not have the required role for this command."),
    (r"^⏳ Bitte warte noch \*\*(\d+) s\*\*, bevor du den Befehl erneut nutzt\.$", "⏳ Please wait **{0} s** before using the command again."),
    (r"^❌ Dieser Befehl funktioniert nur auf dem Server, nicht in Direktnachrichten\.$", "❌ This command only works on the server, not in direct messages."),
    (r"^❌ Ungültige Eingabe: (.+) passt nicht zum erwarteten Wert\.$", "❌ Invalid input: {0} does not match the expected value."),
    (r"^❌ Du darfst diesen Befehl hier nicht verwenden\.$", "❌ You may not use this command here."),
    (r"^❌ Discord hat Pulse die Aktion verweigert \(Rechte/Rollenreihenfolge\)\. Fehler-ID (.+)\.$", "❌ Discord refused the action (permissions/role order). Error ID {0}."),
    (r"^❌ Dabei ist ein unerwarteter Fehler aufgetreten\. Fehler-ID (.+) – das Team findet sie im Log\.$", "❌ An unexpected error occurred. Error ID {0} – the team can find it in the log."),
)


def translate_common(locale, message):
    """English text for a known German sentence when ``locale`` is English; everything else is returned unchanged."""
    if (_locale_language(locale) or DEFAULT_LOCALE) != "en" or not isinstance(message, str):
        return message
    if message in COMMON_EN:
        return COMMON_EN[message]
    import re
    for pattern, template in _ERROR_PATTERNS_EN:
        match = re.match(pattern, message)
        if match:
            return template.format(*match.groups())
    return message


_installed = False


def install_response_translation() -> bool:
    """Wrap ``discord.InteractionResponse.send_message`` once so known German sentences reach English users in English.
    Idempotent; only exact known sentences are changed and a failing lookup always sends the original text."""
    global _installed
    if _installed:
        return False
    import discord
    original_send_message = discord.InteractionResponse.send_message
    original_send_modal = discord.InteractionResponse.send_modal

    def _response_locale(response):
        parent = getattr(response, "_parent", None)
        return get_locale(
            getattr(getattr(parent, "user", None), "id", None),
            getattr(parent, "locale", None),
        )

    async def send_message(self, content=None, *args, **kwargs):
        try:
            text = content if content is not None else kwargs.get("content")
            if isinstance(text, str) and (text in COMMON_EN or text.startswith("❌")):
                locale = _response_locale(self)
                translated = translate_common(locale, text)
                if translated != text:
                    if content is not None:
                        content = translated
                    else:
                        kwargs["content"] = translated
        except Exception:  # noqa: BLE001 - translation must never block an answer
            pass
        return await original_send_message(self, content, *args, **kwargs)

    async def send_modal(self, modal, *args, **kwargs):
        try:
            locale = _response_locale(self)
            if _locale_language(locale) == "en":
                title = getattr(modal, "title", None)
                if isinstance(title, str):
                    translated_title = translate_common(locale, title)
                    if translated_title != title:
                        modal.title = translated_title
                for item in list(getattr(modal, "children", ()) or ()):
                    for attribute in ("label", "placeholder", "description"):
                        value = getattr(item, attribute, None)
                        if isinstance(value, str):
                            translated_value = translate_common(locale, value)
                            if translated_value != value:
                                setattr(item, attribute, translated_value)
        except Exception:  # noqa: BLE001 - a failing translation must never block a modal
            pass
        return await original_send_modal(self, modal, *args, **kwargs)

    discord.InteractionResponse.send_message = send_message
    discord.InteractionResponse.send_modal = send_modal
    _installed = True
    return True

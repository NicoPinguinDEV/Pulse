"""Dashboard meetings action handlers."""

async def handle_meetings_actions(action, actor, actor_id, announce, clear_topics, guild, is_manager, meeting_datetime, meeting_desc, meeting_title, reset_rsvps, rsvp_status, topic_details, topic_id, topic_title):
    import webserver as ws

    if action == "meeting_rsvp":
        if rsvp_status not in ("accepted", "declined"):
            return ws.back("/meetings", "Ungültiger Status.", False)
        meetings = ws.load_meetings()
        meetings["rsvps"][actor_id] = {"name": actor, "status": rsvp_status}
        ws.save_json(ws.MEETINGS_FILE, meetings)
        return ws.back("/meetings", "Zusage gespeichert." if rsvp_status == "accepted" else "Absage gespeichert.")

    if action == "add_meeting_topic":
        title, details = (topic_title or "").strip()[:100], (topic_details or "").strip()[:600]
        if not title or not details:
            return ws.back("/meetings", "Titel und Beschreibung sind Pflicht.", False)
        meetings = ws.load_meetings()
        meetings["topics"].append({"id": f"topic_{ws.uuid.uuid4().hex[:6]}", "title": title, "details": details,
                                   "by": actor, "by_id": actor_id})
        ws.save_json(ws.MEETINGS_FILE, meetings)
        return ws.back("/meetings", "Thema hinzugefügt.")

    if action == "delete_meeting_topic":
        meetings = ws.load_meetings()
        topic = next((t for t in meetings["topics"] if t.get("id") == topic_id), None)
        if not topic:
            return ws.back("/meetings", "Thema nicht gefunden.", False)
        if not (is_manager or topic.get("by_id") == actor_id):
            return ws.back("/meetings", "Du darfst nur eigene Themen entfernen.", False)
        meetings["topics"] = [t for t in meetings["topics"] if t.get("id") != topic_id]
        ws.save_json(ws.MEETINGS_FILE, meetings)
        return ws.back("/meetings", "Thema entfernt.")

    if action == "set_meeting_info":
        title, when = (meeting_title or "").strip()[:100], (meeting_datetime or "").strip()[:100]
        if not title or not when:
            return ws.back("/meetings", "Titel und Zeitpunkt sind Pflicht.", False)
        meetings = ws.load_meetings()
        # Vorherige Besprechung automatisch archivieren, sobald eine neue angesetzt wird.
        try:
            previous_title = meetings.get("title")
            previous_when = meetings.get("date_time")
            if previous_title and previous_when and previous_when != "Noch nicht angesetzt":
                ws.pulse_db.save_meeting_history(previous_title, previous_when, meetings.get("description", ""), "", meetings.get("rsvps", {}))
        except Exception as e:
            print(f"Meeting-Historie konnte nicht gespeichert werden: {e}")
        meetings.update({"title": title, "date_time": when, "description": (meeting_desc or "").strip()[:500]})
        if reset_rsvps:
            meetings["rsvps"] = {}
        if clear_topics:
            meetings["topics"] = []
        ws.save_json(ws.MEETINGS_FILE, meetings)
        ws.log_audit(actor, actor_id, "Meeting Aktualisiert", title)
        if announce:
            await ws.send_team_update_embed(guild, "🎙️ Teambesprechung angesetzt",
                f"**{title}**\n📅 {when}\n{meetings['description']}\n\nZu-/Absagen im Dashboard unter *Teambesprechung*.", ws._pulse_color("info"))
        return ws.back("/meetings", "Besprechung gespeichert.")

    if action == "reset_support_case_period":
        try:
            completed_period = ws.pulse_db.finish_support_case_period(actor_id, actor)
            ws.log_audit(
                actor, actor_id, "Supportfall-Zeitraum abgeschlossen",
                f"{completed_period['total']} abgeschlossene Pulse-Tickets · "
                f"{completed_period['start_at']} bis {completed_period['end_at']}",
            )
            return ws.back(
                "/meetings",
                f"Teammeeting-Zeitraum archiviert: {completed_period['total']} abgeschlossene Supportfälle. "
                "Die neue Zählung läuft ab jetzt.",
            )
        except Exception as exc:
            print(f"Supportfall-Zeitraum konnte nicht zurückgesetzt werden: {type(exc).__name__}: {exc}")
            return ws.back("/meetings", "Der Supportfall-Zeitraum konnte nicht gespeichert werden. Bitte erneut versuchen.", False)
    return None

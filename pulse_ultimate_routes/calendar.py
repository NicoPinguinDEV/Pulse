"""Calendar routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/calendar", response_class=ultimate.HTMLResponse)
    async def ultimate_calendar(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        with ultimate.cx() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM ultimate_calendar WHERE start_at>=? ORDER BY start_at LIMIT 100",
                (ultimate.iso(),),
            ).fetchall()]
            event_ids = [str(row["id"]) for row in rows]
            rsvps = []
            if event_ids:
                placeholders = ",".join("?" for _ in event_ids)
                rsvps = [dict(row) for row in c.execute(
                    f"SELECT event_id,user_id,display_name,response FROM ultimate_calendar_rsvps "
                    f"WHERE event_id IN ({placeholders}) ORDER BY display_name LIMIT 5000",
                    event_ids,
                ).fetchall()]
        by_event = {}
        for rsvp in rsvps:
            by_event.setdefault(str(rsvp["event_id"]), []).append(rsvp)

        items = []
        for event in rows:
            event_id = str(event["id"])
            event_kind = str(event.get("kind") or "").strip().casefold()
            attendance_enabled = event_kind in ultimate.RSVP_EVENT_KINDS
            attendees = by_event.get(event_id, []) if attendance_enabled else []
            going = [entry for entry in attendees if entry["response"] == "going"]
            declined = [entry for entry in attendees if entry["response"] == "declined"]
            current = next((entry["response"] for entry in attendees if str(entry["user_id"]) == str(ctx.user["id"])), "")
            attendee_rows = "".join(
                f"<div class='row'><span>{ultimate.esc(entry['display_name'])}</span>"
                f"<span class='pill'>{'✅ Dabei' if entry['response'] == 'going' else '❌ Abgesagt'}</span></div>"
                for entry in attendees
            )
            attendance = ""
            if attendance_enabled:
                choice = (
                    "<span class='pill'>Du bist dabei</span>" if current == "going"
                    else "<span class='pill'>Du hast abgesagt</span>" if current == "declined"
                    else "<span class='pill'>Noch keine Rückmeldung</span>"
                )
                attendance = (
                    f"<div class='card' style='margin-top:10px'><div class='row'>"
                    f"<b>Teilnehmerliste</b><span class='pill'>✅ {len(going)} Zusagen · ❌ {len(declined)} Absagen</span></div>"
                    f"{attendee_rows or '<div class=tiny>Noch keine Rückmeldungen.</div>'}"
                    f"<div class='row' style='margin-top:8px'>{choice}</div>"
                    f"<form method='post' action='/ultimate/calendar/{ultimate.esc(event_id)}/rsvp' class='flex flex-wrap gap-2'>"
                    f"<button class='btn primary' name='response' value='going' type='submit'>✅ Zusagen</button>"
                    f"<button class='btn' name='response' value='declined' type='submit'>❌ Absagen</button>"
                    f"<button class='btn' name='response' value='remove' type='submit'>Rückmeldung löschen</button></form></div>"
                )
            delete_form = (
                f"<form method='post' action='/ultimate/calendar/{ultimate.esc(event_id)}/delete' style='margin:0'>"
                "<button class='btn' type='submit'>Löschen</button></form>"
                if ctx.perms.get("can_promote") or ctx.perms.get("is_admin") else ""
            )
            items.append(ultimate.card(
                f"<div class=row><div><b>{ultimate.esc(event['title'])}</b>"
                f"<div class=tiny>{ultimate.esc(event['kind'])} · {ultimate.esc(event['start_at'])}</div></div>{delete_form}</div>"
                f"<div class=tiny>{ultimate.esc(event['description'])}</div>"
                f"<div class=tiny>{ultimate.esc(event.get('location') or '')}</div>{attendance}"
            ))

        body = f"""<div class="card"><h3>🗓 Termin erstellen</h3><form class="form" method="post" action="/ultimate/calendar/create">
          <input class="input" name="title" placeholder="Meeting / Schulung / Event" required>
          <input class="input" name="kind" placeholder="meeting · event · training · deadline">
          <input class="input" name="start_at" placeholder="2026-10-05T19:00:00+02:00" required><input class="input" name="end_at" placeholder="optional">
          <input class="input span2" name="location" placeholder="Ort / Discord-Kanal">
          <textarea class="ta span2" name="description" placeholder="Beschreibung"></textarea>
          <button class="btn primary span2">Termin speichern</button></form>
          <div class="tiny">Wer zusagt, erhält innerhalb der letzten 24 Stunden vor dem Termin eine persönliche Pulse-Erinnerung. Optionale Direktnachrichten folgen den persönlichen Benachrichtigungs- und Ruhezeiteinstellungen.</div></div>
          <div class="grid g2" style="margin-top:13px">{''.join(items) or ultimate.card("<div class=tiny>Keine kommenden Termine.</div>")}</div>"""
        return ultimate.page(ctx, "calendar", "Team-Kalender", "Meetings, Schulungen, Events, Fristen und Übergaben.", body)

    @app.post("/ultimate/calendar/{event_id}/rsvp")
    async def ultimate_calendar_rsvp(
        request: Request, event_id: str, response: str = ultimate.Form(...),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session)
        response = str(response or "").strip().casefold()
        display_name = str(ctx.user.get("global_name") or ctx.user.get("username") or "Teammitglied")
        try:
            event = ultimate.set_calendar_rsvp(event_id, ctx.user["id"], display_name, response)
        except ultimate.CalendarRsvpError as exc:
            raise ultimate.HTTPException(exc.status, exc.message)
        label = {"going": "zugesagt", "declined": "abgesagt", "remove": "zurückgezogen"}[response]
        ultimate.audit(ctx, "Kalenderteilnahme geändert", event_id, str(event["title"]), label)
        return ultimate.RedirectResponse("/ultimate/calendar", status_code=303)

    @app.post("/ultimate/calendar/create")
    async def ultimate_calendar_create(
        request: Request, title: str = ultimate.Form(...), kind: str = ultimate.Form("event"),
        start_at: str = ultimate.Form(...), end_at: str = ultimate.Form(""),
        location: str = ultimate.Form(""), description: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        try:
            ultimate.datetime.fromisoformat(start_at.replace("Z", "+00:00"))
        except ValueError:
            raise ultimate.HTTPException(400, "Ungültiges Startdatum.")
        kind = str(kind or "event").strip()[:40]
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_calendar VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ultimate.uid("cal"), title.strip()[:160], kind, start_at.strip()[:80],
                 end_at.strip()[:80] or None, description[:2000], location[:300],
                 None, str(ctx.user["id"]),
                 ctx.user.get("global_name") or ctx.user.get("username") or "Team", ultimate.iso()),
            )
        ultimate.audit(ctx, "Kalendertermin erstellt", "", title.strip(), start_at)
        return ultimate.RedirectResponse("/ultimate/calendar", status_code=303)

    @app.get("/ultimate/calendar/{event_id}/delete")
    async def ultimate_calendar_delete_link(request: Request, event_id: str, user_session: str = ultimate.Cookie(None)):
        # Old bookmarks/links must not delete anything: deleting via GET is CSRF-prone.
        ultimate.ctx_auth(request, user_session, manager=True)
        return ultimate.RedirectResponse("/ultimate/calendar", status_code=303)

    @app.post("/ultimate/calendar/{event_id}/delete")
    async def ultimate_calendar_delete(request: Request, event_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            c.execute("DELETE FROM ultimate_calendar_rsvps WHERE event_id=?", (event_id,))
            c.execute("DELETE FROM ultimate_calendar WHERE id=?", (event_id,))
        ultimate.audit(ctx, "Kalendertermin gelöscht", event_id, "", "")
        return ultimate.RedirectResponse("/ultimate/calendar", status_code=303)

    preserve_endpoint_names((ultimate_calendar, ultimate_calendar_rsvp, ultimate_calendar_create, ultimate_calendar_delete_link, ultimate_calendar_delete,), "pulse_ultimate")

"""Storage operations for Ultimate calendar RSVPs and poll votes.

The service is deliberately independent of the dashboard, Discord and
pulse_ultimate. The caller injects the database connection factory, schema
initialization and clock so tests can run against an isolated database and
deterministic time.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any


RSVP_EVENT_KINDS = frozenset({"event", "meeting", "training", "besprechung", "schulung"})
RSVP_RESPONSES = frozenset({"going", "declined", "remove"})


class CalendarRsvpError(Exception):
    """Validation error for a calendar RSVP; status mirrors the dashboard's HTTP code."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class PollError(Exception):
    """Validation error for a poll action; status mirrors the dashboard's HTTP code."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class UltimateCalendarStore:
    """Persist calendar RSVP and poll-vote state through injected dependencies."""

    def __init__(
        self,
        *,
        connect: Callable[[], Any],
        initialize: Callable[[], None],
        iso: Callable[[], str],
        utcnow: Callable[[], datetime],
    ) -> None:
        self._connect = connect
        self._initialize = initialize
        self._iso = iso
        self._utcnow = utcnow

    def set_calendar_rsvp(
        self,
        event_id: object,
        user_id: object,
        display_name: object,
        response: object,
        *,
        require_upcoming: bool = False,
    ) -> dict[str, Any]:
        """Save, change or withdraw one person's RSVP. Only the caller's row is written."""
        normalized_response = str(response or "").strip().casefold()
        if normalized_response not in RSVP_RESPONSES:
            raise CalendarRsvpError(400, "Ungültige Rückmeldung.")
        user = str(user_id or "").strip()
        if not user:
            raise CalendarRsvpError(400, "Unbekannte Person.")

        self._initialize()
        with self._connect() as connection:
            event = connection.execute(
                "SELECT id,title,kind,start_at FROM ultimate_calendar WHERE id=?",
                (str(event_id or ""),),
            ).fetchone()
            if not event:
                raise CalendarRsvpError(404, "Termin nicht gefunden.")
            if str(event["kind"] or "").strip().casefold() not in RSVP_EVENT_KINDS:
                raise CalendarRsvpError(400, "Für diese Terminart ist keine Teilnehmerliste aktiviert.")
            if require_upcoming and str(event["start_at"] or "") < self._iso():
                raise CalendarRsvpError(400, "Der Termin hat bereits begonnen.")
            if normalized_response == "remove":
                connection.execute(
                    "DELETE FROM ultimate_calendar_rsvps WHERE event_id=? AND user_id=?",
                    (event["id"], user),
                )
            else:
                now = self._iso()
                connection.execute(
                    """
                    INSERT INTO ultimate_calendar_rsvps
                        (event_id,user_id,display_name,response,created_at,updated_at)
                    VALUES(?,?,?,?,?,?)
                    ON CONFLICT(event_id,user_id) DO UPDATE SET
                        display_name=excluded.display_name,
                        response=excluded.response,
                        updated_at=excluded.updated_at
                    """,
                    (
                        event["id"],
                        user,
                        str(display_name or "Teammitglied")[:100],
                        normalized_response,
                        now,
                        now,
                    ),
                )
            return dict(event)

    def cast_poll_vote(self, poll_id: object, user_id: object, choices: Iterable[object]) -> list[int]:
        """Save one person's vote, replacing their earlier choices."""
        self._initialize()
        normalized_poll_id = str(poll_id)
        with self._connect() as connection:
            poll = connection.execute(
                "SELECT * FROM ultimate_polls WHERE id=? AND active=1",
                (normalized_poll_id,),
            ).fetchone()
        if not poll:
            raise PollError(404, "Abstimmung nicht gefunden.")
        if poll["ends_at"]:
            try:
                if datetime.fromisoformat(str(poll["ends_at"]).replace("Z", "+00:00")) <= self._utcnow():
                    with self._connect() as connection:
                        connection.execute(
                            "UPDATE ultimate_polls SET active=0 WHERE id=?",
                            (normalized_poll_id,),
                        )
                    raise PollError(410, "Diese Abstimmung ist bereits beendet.")
            except ValueError:
                pass

        options = json.loads(poll["options_json"])
        selected = sorted({
            int(choice)
            for choice in choices
            if str(choice).isdigit() and int(choice) < len(options)
        })
        if not selected:
            raise PollError(400, "Keine Option ausgewählt.")
        if poll["poll_type"] == "single":
            selected = selected[:1]

        user = str(user_id)
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM ultimate_poll_votes WHERE poll_id=? AND user_id=?",
                (normalized_poll_id, user),
            )
            for index in selected:
                connection.execute(
                    "INSERT INTO ultimate_poll_votes VALUES(?,?,?,?)",
                    (normalized_poll_id, user, index, self._iso()),
                )
        return selected

    def list_upcoming_rsvp_events(self, query: object = "", limit: object = 25) -> list[dict[str, Any]]:
        """List upcoming RSVP events without attendee data."""
        try:
            bounded_limit = max(1, min(int(limit), 25))
        except (TypeError, ValueError):
            bounded_limit = 25
        needle = str(query or "").strip().casefold()[:100]
        self._initialize()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id,title,kind,start_at FROM ultimate_calendar "
                "WHERE start_at>=? ORDER BY start_at ASC LIMIT 200",
                (self._iso(),),
            ).fetchall()

        result = []
        for row in rows:
            if str(row["kind"] or "").strip().casefold() not in RSVP_EVENT_KINDS:
                continue
            if needle and needle not in str(row["title"] or "").casefold():
                continue
            result.append(dict(row))
            if len(result) >= bounded_limit:
                break
        return result

    def list_user_calendar_rsvps(self, user_id: object, limit: object = 10) -> list[dict[str, Any]]:
        """Return only this user's upcoming calendar responses, never other attendees."""
        user = str(user_id or "").strip()
        if not user:
            return []
        try:
            bounded_limit = max(1, min(int(limit), 20))
        except (TypeError, ValueError):
            bounded_limit = 10
        self._initialize()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT event.id AS event_id, event.title, event.kind, event.start_at,
                       event.location, rsvp.response
                FROM ultimate_calendar_rsvps AS rsvp
                INNER JOIN ultimate_calendar AS event ON event.id = rsvp.event_id
                WHERE rsvp.user_id=? AND event.start_at>=?
                ORDER BY event.start_at ASC
                LIMIT ?
                """,
                (user, self._iso(), bounded_limit),
            ).fetchall()
            return [dict(row) for row in rows]

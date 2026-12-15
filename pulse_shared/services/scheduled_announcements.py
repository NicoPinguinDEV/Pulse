"""Persistence service for scheduled team announcements.

This module owns the scheduled-announcement lifecycle:
draft creation, two-person approval, claiming due work, and final delivery
state. It deliberately knows nothing about FastAPI, Discord, or the global
Pulse database module. Database access, ID generation, and the clock are
provided by the composition layer.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any


class ScheduledAnnouncementStore:
    """Store scheduled announcements using injected database and runtime dependencies."""

    def __init__(
        self,
        *,
        connect: Callable[[], Any],
        make_id: Callable[[str], str],
        utcnow: Callable[[], datetime],
        now_iso: Callable[[], str],
    ) -> None:
        self._connect = connect
        self._make_id = make_id
        self._utcnow = utcnow
        self._now_iso = now_iso

    def create(
        self,
        guild_id: object,
        title: object,
        content: object,
        author_id: object,
        author_name: object,
        kind: object,
        scheduled_at: object,
    ) -> dict:
        guild = str(guild_id or "").strip()
        author = str(author_id or "").strip()
        safe_title = str(title or "").strip()[:160]
        safe_content = str(content or "").strip()[:4000]
        safe_kind = str(kind or "info").strip().lower()
        scheduled = str(scheduled_at or "").strip()

        if not guild.isdigit() or not author.isdigit() or not safe_title or not safe_content:
            raise ValueError("Server, Verfasser, Titel und Inhalt müssen gültig sein.")
        if safe_kind not in {"info", "warning", "urgent"}:
            raise ValueError("Unbekannte Ankündigungspriorität.")

        try:
            parsed = datetime.fromisoformat(scheduled.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Der Veröffentlichungszeitpunkt ist ungültig.") from exc
        if parsed.tzinfo is None:
            raise ValueError("Der Veröffentlichungszeitpunkt muss eine Zeitzone enthalten.")

        scheduled_utc = parsed.astimezone(timezone.utc).isoformat(timespec="seconds")
        announcement_id = self._make_id("scheduled_announcement")
        with self._connect() as db:
            db.execute(
                """INSERT INTO scheduled_announcements(
                    id,guild_id,title,content,kind,author_id,author_name,status,
                    scheduled_at,created_at,approved_by_id,approved_by_name,approved_at,
                    publishing_at,published_at,discord_message_id,last_error
                ) VALUES (?,?,?,?,?,?,?,'draft',?,?,NULL,NULL,NULL,NULL,NULL,NULL,'')""",
                (
                    announcement_id,
                    guild,
                    safe_title,
                    safe_content,
                    safe_kind,
                    author,
                    str(author_name or author)[:100],
                    scheduled_utc,
                    self._now_iso(),
                ),
            )
            row = db.execute(
                "SELECT * FROM scheduled_announcements WHERE id=?",
                (announcement_id,),
            ).fetchone()
        return dict(row)

    def approve(
        self,
        announcement_id: object,
        guild_id: object,
        reviewer_id: object,
        reviewer_name: object,
    ) -> dict:
        safe_announcement_id = str(announcement_id or "").strip()
        guild = str(guild_id or "").strip()
        reviewer = str(reviewer_id or "").strip()
        if not safe_announcement_id or not guild.isdigit() or not reviewer.isdigit():
            raise ValueError("Ankündigungs-ID, Server und Freigebender müssen gültig sein.")

        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM scheduled_announcements WHERE id=? AND guild_id=?",
                (safe_announcement_id, guild),
            ).fetchone()
            if row is None:
                raise ValueError("Geplante Ankündigung wurde nicht gefunden.")
            if row["status"] != "draft":
                raise ValueError("Diese Ankündigung ist kein offener Entwurf mehr.")
            if str(row["author_id"]) == reviewer:
                raise ValueError("Der Verfasser darf seinen eigenen Entwurf nicht freigeben.")

            now = self._utcnow()
            scheduled = datetime.fromisoformat(str(row["scheduled_at"]).replace("Z", "+00:00"))
            if scheduled <= now:
                raise ValueError(
                    "Der geplante Zeitpunkt liegt bereits in der Vergangenheit. Bitte neuen Entwurf erstellen."
                )

            cursor = db.execute(
                """UPDATE scheduled_announcements
                   SET status='approved', approved_by_id=?, approved_by_name=?, approved_at=?, last_error=''
                   WHERE id=? AND guild_id=? AND status='draft'""",
                (
                    reviewer,
                    str(reviewer_name or reviewer)[:100],
                    now.isoformat(timespec="seconds"),
                    safe_announcement_id,
                    guild,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("Der Entwurf wurde zwischenzeitlich geändert.")

            updated = db.execute(
                "SELECT * FROM scheduled_announcements WHERE id=?",
                (safe_announcement_id,),
            ).fetchone()
        return dict(updated)

    def list_for_guild(self, guild_id: object, limit: object = 25) -> list[dict]:
        guild = str(guild_id or "").strip()
        if not guild.isdigit():
            return []

        try:
            safe_limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            safe_limit = 25

        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM scheduled_announcements
                   WHERE guild_id=?
                   ORDER BY CASE status
                       WHEN 'draft' THEN 0 WHEN 'approved' THEN 1 WHEN 'publishing' THEN 2
                       WHEN 'failed' THEN 3 WHEN 'published' THEN 4 ELSE 5 END,
                       scheduled_at ASC
                   LIMIT ?""",
                (guild, safe_limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def cancel(self, announcement_id: object, guild_id: object) -> bool:
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE scheduled_announcements
                   SET status='cancelled'
                   WHERE id=? AND guild_id=? AND status IN ('draft','approved')""",
                (
                    str(announcement_id or "").strip(),
                    str(guild_id or "").strip(),
                ),
            )
            return cursor.rowcount == 1

    def claim_due(self, now: datetime | None = None, limit: object = 25) -> list[dict]:
        current = now or self._utcnow()
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        current_iso = current.astimezone(timezone.utc).isoformat(timespec="seconds")

        try:
            safe_limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            safe_limit = 25

        claimed = []
        with self._connect() as db:
            rows = db.execute(
                """SELECT id FROM scheduled_announcements
                   WHERE status='approved' AND scheduled_at<=?
                   ORDER BY scheduled_at ASC LIMIT ?""",
                (current_iso, safe_limit),
            ).fetchall()
            for row in rows:
                cursor = db.execute(
                    """UPDATE scheduled_announcements
                       SET status='publishing', publishing_at=?, last_error=''
                       WHERE id=? AND status='approved'""",
                    (current_iso, row["id"]),
                )
                if cursor.rowcount == 1:
                    claimed_row = db.execute(
                        "SELECT * FROM scheduled_announcements WHERE id=?",
                        (row["id"],),
                    ).fetchone()
                    claimed.append(dict(claimed_row))
        return claimed

    def fail(self, announcement_id: object, error: object) -> bool:
        """Expose a failed delivery; never retry an ambiguous Discord send automatically."""
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE scheduled_announcements
                   SET status='failed', last_error=?
                   WHERE id=? AND status='publishing'""",
                (
                    str(error or "Veröffentlichung fehlgeschlagen")[:500],
                    str(announcement_id),
                ),
            )
            return cursor.rowcount == 1

    def complete(self, announcement_id: object, discord_message_id: object) -> str | None:
        """Atomically mark an announcement published and append it to regular history."""
        safe_announcement_id = str(announcement_id)
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM scheduled_announcements WHERE id=? AND status='publishing'",
                (safe_announcement_id,),
            ).fetchone()
            if row is None:
                return None

            history_id = self._make_id("announcement")
            published_at = self._now_iso()
            db.execute(
                "INSERT INTO announcements VALUES (?,?,?,?,?,?,?,?)",
                (
                    history_id,
                    row["title"],
                    row["content"],
                    row["author_id"],
                    row["author_name"],
                    row["kind"],
                    str(discord_message_id),
                    published_at,
                ),
            )
            cursor = db.execute(
                """UPDATE scheduled_announcements
                   SET status='published', published_at=?, discord_message_id=?, last_error=''
                   WHERE id=? AND status='publishing'""",
                (published_at, str(discord_message_id), safe_announcement_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Geplante Ankündigung konnte nicht finalisiert werden.")
        return history_id

"""Shared persistence service for Pulse inbox notifications.

This service owns only notification storage. Notification policy, category
preferences, URL validation and DM delivery remain in the composition layer.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class NotificationStore:
    """Persist inbox notifications using an injected database connection and clock."""

    def __init__(
        self,
        *,
        connect: Callable[[], Any],
        make_id: Callable[[str], str],
        now: Callable[[], str],
    ) -> None:
        self._connect = connect
        self._make_id = make_id
        self._now = now

    def create(
        self,
        user_id,
        title,
        body,
        kind="info",
        url="/pulse-inbox",
        dedupe_key=None,
        dedupe_window_seconds=21600,
        unread=True,
    ) -> str:
        """Create a notification or return a recent duplicate's existing identifier."""
        uid = str(user_id)
        timestamp = self._now()
        with self._connect() as db:
            if dedupe_key:
                existing = db.execute(
                    "SELECT id FROM notifications WHERE user_id=? AND dedupe_key=? "
                    "AND julianday(created_at) >= julianday(?, ?) "
                    "ORDER BY created_at DESC LIMIT 1",
                    (uid, str(dedupe_key), timestamp, f"-{int(dedupe_window_seconds)} seconds"),
                ).fetchone()
                if existing:
                    return existing[0]
            notification_id = self._make_id("notif")
            db.execute(
                "INSERT INTO notifications(id,user_id,title,body,kind,url,read_at,created_at,dedupe_key) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    notification_id,
                    uid,
                    title,
                    body,
                    kind,
                    url,
                    None if unread else timestamp,
                    timestamp,
                    str(dedupe_key) if dedupe_key else None,
                ),
            )
        return notification_id

    def list_for_user(self, user_id, limit=50) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                (str(user_id), max(1, min(int(limit), 500))),
            ).fetchall()
            return [dict(row) for row in rows]

    def unread_count(self, user_id) -> int:
        with self._connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL",
                (str(user_id),),
            ).fetchone()[0]

    def mark_read(self, user_id, notification_id=None) -> None:
        with self._connect() as db:
            now = self._now()
            if notification_id:
                db.execute(
                    "UPDATE notifications SET read_at=? WHERE id=? AND user_id=?",
                    (now, notification_id, str(user_id)),
                )
            else:
                db.execute(
                    "UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL",
                    (now, str(user_id)),
                )

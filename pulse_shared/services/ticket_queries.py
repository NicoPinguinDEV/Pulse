"""Read-only SQLite queries for tickets and their dashboard aggregates."""

import json
from datetime import datetime, timezone


_TICKET_TIMEZONE_SUFFIX_SQL = """(
    substr(opened_at,20) LIKE '%+%'
    OR substr(opened_at,20) LIKE '%-%'
    OR substr(opened_at,20) LIKE '%Z%'
)"""


_TICKET_SLA_MINUTES_SQL = """CASE COALESCE(NULLIF(priority,''),'normal')
    WHEN 'urgent' THEN 30.0
    WHEN 'high' THEN 240.0
    ELSE 1440.0
END"""


def _utc_ticket_time(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


# SQLite timestamps have millisecond resolution. Round the Julian-day difference
# at that precision to avoid float drift at exact SLA boundaries.
_TICKET_AGE_MS_SQL = "ROUND((julianday(?) - julianday(opened_at)) * 86400000)"


class TicketQueries:
    def __init__(self, *, read_connect):
        self._read_connect = read_connect

    def get_ticket(self, ticket_id=None, channel_id=None):
        with self._read_connect() as db:
            if ticket_id:
                row = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
            else:
                row = db.execute("SELECT * FROM tickets WHERE channel_id=?", (str(channel_id),)).fetchone()
            return dict(row) if row else None

    def open_ticket_for_user(self, guild_id, user_id):
        """P-13: the user's open ticket via index instead of filtering thousands of rows in Python."""
        with self._read_connect() as db:
            row = db.execute(
                "SELECT * FROM tickets WHERE user_id=? AND guild_id=? AND status!='closed' ORDER BY opened_at DESC LIMIT 1",
                (str(user_id), str(guild_id)),
            ).fetchone()
            return dict(row) if row else None

    def user_has_ticket_since(self, guild_id, user_id, since, *, category_keys, panel_ids):
        """Find matching tickets that are open or were active during the given period."""
        with self._read_connect() as db:
            return db.execute(
                """SELECT 1 FROM tickets
                   WHERE guild_id=? AND user_id=?
                     AND (status!='closed'
                       OR julianday(opened_at)>=julianday(?)
                       OR julianday(closed_at)>=julianday(?))
                     AND (category IN (SELECT value FROM json_each(?))
                          OR panel_id IN (SELECT value FROM json_each(?)))
                   LIMIT 1""",
                (str(guild_id), str(user_id), since, since,
                 json.dumps(sorted(category_keys)), json.dumps(sorted(panel_ids))),
            ).fetchone() is not None

    def list_tickets(self, status=None, limit=200, claimed_by_id=None, open_only=False):
        with self._read_connect() as db:
            sql = "SELECT * FROM tickets WHERE 1=1"
            args = []
            if open_only:  # filter in SQL, so the limit cannot push older open tickets out of the window
                sql += " AND status!='closed'"
            if status:
                sql += " AND status=?"
                args.append(status)
            if claimed_by_id:
                sql += " AND claimed_by_id=?"
                args.append(str(claimed_by_id))
            sql += " ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, opened_at DESC LIMIT ?"
            args.append(max(1, min(int(limit), 2000)))
            return [dict(r) for r in db.execute(sql, args).fetchall()]

    def heatmap_inputs(self, start_at, end_at) -> tuple[list[dict], list[dict]]:
        """Return only ticket/voice timestamps inside a heatmap window, without UI list caps."""
        def bound(value):
            return value.isoformat(timespec="microseconds") if hasattr(value, "isoformat") else str(value or "")

        start_value, end_value = bound(start_at), bound(end_at)
        with self._read_connect() as connection:
            ticket_rows = connection.execute(
                """
                SELECT opened_at
                FROM tickets
                WHERE julianday(opened_at) IS NOT NULL
                  AND julianday(opened_at) >= julianday(?)
                  AND julianday(opened_at) <= julianday(?)
                ORDER BY julianday(opened_at)
                """,
                (start_value, end_value),
            ).fetchall()
            voice_rows = connection.execute(
                """
                SELECT created_at, support_started_at, closed_at
                FROM voice_support_case_history
                WHERE julianday(COALESCE(
                        NULLIF(created_at,''), NULLIF(support_started_at,''), NULLIF(closed_at,'')
                      )) IS NOT NULL
                  AND julianday(COALESCE(
                        NULLIF(created_at,''), NULLIF(support_started_at,''), NULLIF(closed_at,'')
                      )) >= julianday(?)
                  AND julianday(COALESCE(
                        NULLIF(created_at,''), NULLIF(support_started_at,''), NULLIF(closed_at,'')
                      )) <= julianday(?)
                ORDER BY julianday(COALESCE(
                    NULLIF(created_at,''), NULLIF(support_started_at,''), NULLIF(closed_at,'')
                ))
                """,
                (start_value, end_value),
            ).fetchall()
        return (
            [{"opened_at": row["opened_at"]} for row in ticket_rows],
            [dict(row) for row in voice_rows],
        )

    def open_ticket_counts(self, claimed_by_ids, *, guild_id):
        """Return complete open-ticket counts for supplied assignees in one Discord guild."""
        return self._open_ticket_counts_by("claimed_by_id", claimed_by_ids, guild_id)

    def open_ticket_category_counts(self, category_keys, *, guild_id):
        """Return complete open-ticket counts for the requested categories in one Discord guild."""
        return self._open_ticket_counts_by("category", category_keys, guild_id)

    def _open_ticket_counts_by(self, column, values, guild_id):
        counts = dict.fromkeys(
            (str(value).strip() for value in (values or []) if value is not None and str(value).strip()),
            0,
        )
        guild_key = str(guild_id or "").strip()
        if not counts or not guild_key:
            return counts

        # The column is supplied by the two methods above. Bind all caller-provided values.
        with self._read_connect() as db:
            rows = db.execute(
                f"""
                SELECT {column} AS group_key, COUNT(*) AS open_count
                FROM tickets
                WHERE guild_id=? AND {column} IN (SELECT value FROM json_each(?))
                  AND COALESCE(status, '') != 'closed'
                GROUP BY {column}
                """,
                (guild_key, json.dumps(list(counts))),
            )
            counts.update((row["group_key"], row["open_count"]) for row in rows)
        return counts

    def list_open_ticket_channel_refs(self) -> list[tuple[str, str]]:
        """Return every open ticket's ID and channel ID for consistency checks, without loading ticket payloads."""
        with self._read_connect() as db:
            rows = db.execute(
                "SELECT id, channel_id FROM tickets WHERE COALESCE(status,'')!='closed'"
            ).fetchall()
        return [(str(row["id"]), str(row["channel_id"] or "")) for row in rows]

    def count_open_tickets(self) -> int:
        """Count every non-closed ticket without the bounded list API's 2,000-row cap."""
        with self._read_connect() as db:
            row = db.execute("SELECT COUNT(*) FROM tickets WHERE COALESCE(status,'')!='closed'").fetchone()
        return int(row[0] or 0)

    def count_tickets(self) -> int:
        """Count every ticket, without the bounded list API's 2,000-row cap."""
        with self._read_connect() as db:
            row = db.execute("SELECT COUNT(*) FROM tickets").fetchone()
        return int(row[0] or 0)

    def sla_ticket_counts(self, now: datetime | None = None) -> tuple[int, int]:
        """Return (valid open tickets, SLA-overdue open tickets) across the complete database."""
        now_iso = _utc_ticket_time(now).isoformat(timespec="microseconds")
        with self._read_connect() as db:
            row = db.execute(
                f"""
                SELECT
                    SUM(CASE WHEN julianday(opened_at) IS NOT NULL
                                  AND {_TICKET_TIMEZONE_SUFFIX_SQL}
                             THEN 1 ELSE 0 END) AS valid_open,
                    SUM(CASE WHEN julianday(opened_at) IS NOT NULL
                                  AND {_TICKET_TIMEZONE_SUFFIX_SQL}
                                  AND {_TICKET_AGE_MS_SQL} >= {_TICKET_SLA_MINUTES_SQL} * 60000
                             THEN 1 ELSE 0 END) AS overdue
                FROM tickets
                WHERE COALESCE(status,'')!='closed'
                """,
                (now_iso,),
            ).fetchone()
        return int(row["valid_open"] or 0), int(row["overdue"] or 0)

    def list_sla_overdue_tickets(self, now: datetime | None = None, limit: int = 20) -> list[tuple[dict, float, float]]:
        """Return the oldest SLA-overdue open ticket details, bounded for dashboard display."""
        now_iso = _utc_ticket_time(now).isoformat(timespec="microseconds")
        bounded_limit = max(1, min(int(limit), 100))
        with self._read_connect() as db:
            rows = db.execute(
                f"""
                SELECT tickets.*,
                       {_TICKET_AGE_MS_SQL} / 60000.0 AS age_minutes,
                       {_TICKET_SLA_MINUTES_SQL} AS sla_minutes
                FROM tickets
                WHERE COALESCE(status,'')!='closed'
                  AND julianday(opened_at) IS NOT NULL
                  AND {_TICKET_TIMEZONE_SUFFIX_SQL}
                  AND {_TICKET_AGE_MS_SQL} >= {_TICKET_SLA_MINUTES_SQL} * 60000
                ORDER BY julianday(opened_at) ASC
                LIMIT ?
                """,
                (now_iso, now_iso, bounded_limit),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            age = float(item.pop("age_minutes"))
            sla = float(item.pop("sla_minutes"))
            result.append((item, age, sla))
        return result

    def user_achievement_counts(self, user_id) -> tuple[int, int]:
        """Return complete closed-ticket and completed-task counts for one user in a single indexed DB read."""
        uid = str(user_id or "").strip()
        if not uid:
            return 0, 0
        with self._read_connect() as db:
            row = db.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM tickets WHERE claimed_by_id=? AND status='closed') AS tickets_closed,
                    (SELECT COUNT(*) FROM tasks WHERE assignee_id=? AND status='done') AS tasks_done
                """,
                (uid, uid),
            ).fetchone()
        if row is None:
            return 0, 0
        return int(row["tickets_closed"] or 0), int(row["tasks_done"] or 0)

    def ticket_totals_by_assignee(self) -> tuple[dict[str, int], dict[str, int]]:
        """Aggregate all tickets by assignee for team performance stats without loading ticket rows."""
        with self._read_connect() as db:
            rows = db.execute(
                """
                SELECT claimed_by_id,
                       COUNT(*) AS total,
                       SUM(CASE WHEN status='closed' THEN 1 ELSE 0 END) AS closed
                FROM tickets
                GROUP BY claimed_by_id
                """
            ).fetchall()
        claimed = {str(row["claimed_by_id"]): int(row["total"] or 0) for row in rows}
        closed = {str(row["claimed_by_id"]): int(row["closed"] or 0) for row in rows}
        return claimed, closed

    def closed_ticket_totals_by_assignee(self) -> dict[str, int]:
        """Count all closed tickets per handler without applying the UI list limit."""
        with self._read_connect() as db:
            rows = db.execute(
                """
                SELECT claimed_by_id, COUNT(*) AS closed
                FROM tickets
                WHERE status='closed' AND claimed_by_id IS NOT NULL AND claimed_by_id!=''
                GROUP BY claimed_by_id
                """
            ).fetchall()
        return {str(row["claimed_by_id"]): int(row["closed"] or 0) for row in rows}

    def list_user_tickets(self, guild_id, user_id, limit=10, open_only=False):
        """Return a bounded, metadata-only list of tickets created by this user in this guild."""
        guild = str(guild_id or "").strip()
        user = str(user_id or "").strip()
        if not guild or not user:
            return []
        try:
            bounded_limit = max(1, min(int(limit), 25))
        except (TypeError, ValueError):
            bounded_limit = 10
        status_filter = " AND status!='closed'" if open_only else ""
        with self._read_connect() as db:
            rows = db.execute(
                f"""
                SELECT id, channel_id, category, status, priority, opened_at, closed_at
                FROM tickets
                WHERE guild_id=? AND user_id=?{status_filter}
                ORDER BY opened_at DESC
                LIMIT ?
                """,
                (guild, user, bounded_limit),
            ).fetchall()
            return [dict(row) for row in rows]

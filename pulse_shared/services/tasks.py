"""Shared persistence service for Pulse task management.

The service owns task lifecycle queries and fair assignment logic while keeping
Discord, FastAPI, and the global Pulse database module out of its dependencies.
The composition layer injects the database connection, ID generator, and clock.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


_TASK_ORDER: str = (
    "CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 "
    "WHEN 'normal' THEN 2 ELSE 3 END, due_at IS NULL, due_at, created_at DESC"
)


class TaskStore:
    """Persist tasks and their history using injected runtime dependencies."""

    TASK_ORDER = _TASK_ORDER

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

    def create_task(
        self,
        title,
        description,
        assignee_id,
        assignee_name,
        creator_id,
        creator_name,
        priority="normal",
        due_at=None,
    ) -> str:
        with self._connect() as db:
            task_id = self._make_id("task")
            now = self._now()
            db.execute(
                "INSERT INTO tasks(id,title,description,assignee_id,assignee_name,creator_id,creator_name,"
                "status,priority,due_at,created_at,updated_at,archived_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                (
                    task_id,
                    title,
                    description or "",
                    str(assignee_id) if assignee_id else None,
                    assignee_name or "",
                    str(creator_id),
                    creator_name,
                    "open",
                    priority,
                    due_at,
                    now,
                    now,
                ),
            )
            return task_id

    def list_tasks(self, status=None, assignee_id=None, limit=200, include_archived=False) -> list[dict[str, Any]]:
        with self._connect() as db:
            sql = "SELECT * FROM tasks WHERE 1=1"
            args = []
            if not include_archived:
                sql += " AND (status!='archived' OR status IS NULL)"
            if status:
                sql += " AND status=?"
                args.append(status)
            if assignee_id:
                sql += " AND assignee_id=?"
                args.append(str(assignee_id))
            sql += f" ORDER BY {_TASK_ORDER} LIMIT ?"
            args.append(max(1, min(int(limit), 1000)))
            return [dict(row) for row in db.execute(sql, args).fetchall()]

    def task_totals_by_assignee(self, limit_per_assignee=1000, assignee_ids=None) -> dict[str, tuple[int, int]]:
        """Return capped per-assignee task totals in one query."""
        selected = None if assignee_ids is None else list(dict.fromkeys(str(value) for value in assignee_ids))
        if selected == []:
            return {}
        assignee_filter, params = "", []
        if selected is not None:
            placeholders = ",".join("?" for _ in selected)
            assignee_filter = f" AND assignee_id IN ({placeholders})"
            params.extend(selected)
        params.append(max(1, min(int(limit_per_assignee), 1000)))
        with self._connect() as db:
            rows = db.execute(
                f"""SELECT assignee_id, COUNT(*), SUM(status IN ('done','archived')) FROM (
                      SELECT assignee_id, status,
                             ROW_NUMBER() OVER (PARTITION BY assignee_id ORDER BY {_TASK_ORDER}) AS rn
                      FROM tasks WHERE assignee_id IS NOT NULL AND assignee_id != ''{assignee_filter})
                    WHERE rn <= ? GROUP BY assignee_id""",
                params,
            ).fetchall()
        return {str(row[0]): (int(row[1]), int(row[2] or 0)) for row in rows}

    def auto_distribute_unassigned_tasks(self, candidates, actor_id, actor_name, limit=100) -> list[dict[str, str]]:
        """Assign unowned active tasks to the least-loaded eligible team members atomically.

        Existing task ownership is never changed. Current open task and claimed-ticket loads
        are counted with bounded, priority-weighted work units.
        """
        if not isinstance(candidates, (list, tuple)):
            return []
        normalized = {}
        for candidate in candidates[:100]:
            if not isinstance(candidate, dict):
                continue
            user_id = str(candidate.get("id") or "").strip()
            name = str(candidate.get("name") or "Teammitglied").strip()[:100]
            if not (user_id.isdigit() and 15 <= len(user_id) <= 22) or user_id in normalized:
                continue
            normalized[user_id] = name or "Teammitglied"
        if not normalized:
            return []
        try:
            limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            limit = 100

        weights = {"urgent": 3, "high": 2, "normal": 1, "low": 1}

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            ids = sorted(normalized)
            placeholders = ",".join("?" for _ in ids)
            load_score = {user_id: 0 for user_id in ids}
            open_work = {user_id: 0 for user_id in ids}
            current_tasks = connection.execute(
                f"""SELECT assignee_id,priority FROM tasks
                    WHERE assignee_id IN ({placeholders})
                      AND status NOT IN ('done','archived')
                      AND (archived_at IS NULL OR archived_at='')""",
                ids,
            ).fetchall()
            for row in current_tasks:
                user_id = str(row["assignee_id"])
                load_score[user_id] += weights.get(str(row["priority"] or "normal"), 1)
                open_work[user_id] += 1
            current_tickets = connection.execute(
                f"""SELECT claimed_by_id,priority FROM tickets
                    WHERE claimed_by_id IN ({placeholders}) AND status!='closed'""",
                ids,
            ).fetchall()
            for row in current_tickets:
                user_id = str(row["claimed_by_id"])
                load_score[user_id] += weights.get(str(row["priority"] or "normal"), 1)
                open_work[user_id] += 1

            tasks = connection.execute(
                f"""SELECT id,title,priority,status FROM tasks
                    WHERE (assignee_id IS NULL OR TRIM(assignee_id)='')
                      AND status NOT IN ('done','archived')
                      AND (archived_at IS NULL OR archived_at='')
                    ORDER BY {_TASK_ORDER} LIMIT ?""",
                (limit,),
            ).fetchall()
            now = self._now()
            assignments = []
            for task in tasks:
                user_id = min(ids, key=lambda item: (load_score[item], open_work[item], item))
                name = normalized[user_id]
                weight = weights.get(str(task["priority"] or "normal"), 1)
                updated = connection.execute(
                    """UPDATE tasks SET assignee_id=?,assignee_name=?,updated_at=?
                       WHERE id=? AND (assignee_id IS NULL OR TRIM(assignee_id)='')
                         AND status NOT IN ('done','archived')""",
                    (user_id, name, now, str(task["id"])),
                )
                if updated.rowcount != 1:
                    continue
                connection.execute(
                    "INSERT INTO task_history VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        self._make_id("th"),
                        str(task["id"]),
                        str(actor_id),
                        str(actor_name or "System")[:100],
                        str(task["status"] or "open"),
                        str(task["status"] or "open"),
                        str(task["priority"] or "normal"),
                        str(task["priority"] or "normal"),
                        "Automatische Arbeitslastverteilung: unzugewiesene Aufgabe fair zugeteilt.",
                        now,
                    ),
                )
                load_score[user_id] += weight
                open_work[user_id] += 1
                assignments.append(
                    {
                        "task_id": str(task["id"]),
                        "title": str(task["title"] or ""),
                        "assignee_id": user_id,
                        "assignee_name": name,
                        "priority": str(task["priority"] or "normal"),
                    }
                )
            return assignments

    def get_task(self, task_id) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            return dict(row) if row else None

    def update_task(
        self,
        task_id,
        status=None,
        priority=None,
        due_at=None,
        assignee_id=None,
        assignee_name=None,
        actor_id=None,
        actor_name=None,
        note="",
    ) -> bool:
        with self._connect() as db:
            current = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not current:
                return False
            fields, args = [], []
            old_status, old_priority = current["status"], current["priority"]
            if status is not None:
                fields.append("status=?")
                args.append(status)
                if status == "done":
                    fields.append("archived_at=?")
                    args.append(self._now())
                elif status != "archived":
                    fields.append("archived_at=NULL")
            if priority is not None:
                fields.append("priority=?")
                args.append(priority)
            if due_at is not None:
                fields.append("due_at=?")
                args.append(due_at)
            if assignee_id is not None:
                fields.append("assignee_id=?")
                args.append(str(assignee_id) if assignee_id else None)
            if assignee_name is not None:
                fields.append("assignee_name=?")
                args.append(assignee_name)
            if not fields:
                return True
            fields.append("updated_at=?")
            args.append(self._now())
            args.append(task_id)
            db.execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id=?", args)
            if actor_id:
                db.execute(
                    "INSERT INTO task_history VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        self._make_id("th"),
                        task_id,
                        str(actor_id),
                        actor_name or "System",
                        old_status,
                        status if status is not None else old_status,
                        old_priority,
                        priority if priority is not None else old_priority,
                        note or "",
                        self._now(),
                    ),
                )
            return True

    def task_history(self, task_id, limit=100) -> list[dict[str, Any]]:
        with self._connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM task_history WHERE task_id=? ORDER BY created_at DESC LIMIT ?",
                    (task_id, limit),
                ).fetchall()
            ]

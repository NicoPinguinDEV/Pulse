"""Shared persistence service for wiki pages and immutable revision history.

The service is deliberately independent of Discord, FastAPI and the global
Pulse database module. The composition layer injects the database connection,
ID generator and UTC clock, while pulse_db keeps the legacy public functions.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


class WikiStore:
    """Persist wiki pages and immutable revisions using injected dependencies."""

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

    def insert_version(
        self,
        db: Any,
        page_id: object,
        version_number: int,
        title: object,
        category: object,
        content: object,
        author_id: object,
        author_name: object,
        created_at: object | None = None,
        restored_from_version: object | None = None,
    ) -> None:
        db.execute(
            """INSERT INTO wiki_page_versions
               (version_id,page_id,version_number,title,category,content,author_id,author_name,created_at,restored_from_version)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                self._make_id("wikiver"),
                str(page_id),
                int(version_number),
                str(title),
                str(category),
                str(content),
                str(author_id),
                str(author_name or "Team")[:100],
                str(created_at or self._now()),
                int(restored_from_version) if restored_from_version else None,
            ),
        )

    def ensure_baseline(self, db: Any, page: dict) -> None:
        """Give legacy pages a first immutable snapshot before their first versioned edit."""
        existing = db.execute(
            "SELECT 1 FROM wiki_page_versions WHERE page_id=? LIMIT 1",
            (str(page["id"]),),
        ).fetchone()
        if existing:
            return
        self.insert_version(
            db,
            page["id"],
            1,
            page["title"],
            page["category"],
            page["content"],
            page["author_id"],
            page["author_name"],
            page.get("updated_at") or page.get("created_at") or self._now(),
        )

    def save(
        self,
        title: object,
        category: object,
        content: object,
        author_id: object,
        author_name: object,
        page_id: object | None = None,
    ) -> str:
        """Create a page or add an immutable revision while preserving the previous text."""
        with self._connect() as db:
            now = self._now()
            if page_id:
                row = db.execute(
                    "SELECT * FROM wiki_pages WHERE id=?",
                    (str(page_id),),
                ).fetchone()
                if row is None:
                    raise ValueError("Wiki-Seite nicht gefunden.")
                page = dict(row)
                self.ensure_baseline(db, page)
                latest = db.execute(
                    "SELECT COALESCE(MAX(version_number),0) "
                    "FROM wiki_page_versions WHERE page_id=?",
                    (str(page_id),),
                ).fetchone()[0]
                version_number = int(latest or 0) + 1
                db.execute(
                    "UPDATE wiki_pages SET title=?,category=?,content=?,author_id=?,author_name=?,updated_at=? WHERE id=?",
                    (
                        str(title),
                        str(category),
                        str(content),
                        str(author_id),
                        str(author_name),
                        now,
                        str(page_id),
                    ),
                )
                self.insert_version(
                    db,
                    page_id,
                    version_number,
                    title,
                    category,
                    content,
                    author_id,
                    author_name,
                    now,
                )
                return str(page_id)

            new_page_id = self._make_id("wiki")
            db.execute(
                "INSERT INTO wiki_pages VALUES (?,?,?,?,?,?,?,?)",
                (
                    new_page_id,
                    title,
                    category,
                    content,
                    str(author_id),
                    author_name,
                    now,
                    now,
                ),
            )
            self.insert_version(
                db,
                new_page_id,
                1,
                title,
                category,
                content,
                author_id,
                author_name,
                now,
            )
            return new_page_id

    def pages(self) -> list[dict]:
        with self._connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM wiki_pages ORDER BY category,title"
                ).fetchall()
            ]

    def get(self, page_id: object) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM wiki_pages WHERE id=?",
                (str(page_id),),
            ).fetchone()
            return dict(row) if row else None

    def versions(self, page_id: object, limit: object = 50) -> list[dict]:
        """Return immutable article snapshots newest-first; legacy pages are shown as revision 1."""
        safe_limit = max(1, min(100, int(limit or 50)))
        with self._connect() as db:
            page = db.execute(
                "SELECT * FROM wiki_pages WHERE id=?",
                (str(page_id),),
            ).fetchone()
            if page is None:
                return []
            rows = db.execute(
                "SELECT * FROM wiki_page_versions "
                "WHERE page_id=? ORDER BY version_number DESC LIMIT ?",
                (str(page_id), safe_limit),
            ).fetchall()
            if rows:
                return [dict(row) for row in rows]

            legacy = dict(page)
            return [
                {
                    "version_id": "",
                    "page_id": str(page_id),
                    "version_number": 1,
                    "title": legacy["title"],
                    "category": legacy["category"],
                    "content": legacy["content"],
                    "author_id": legacy["author_id"],
                    "author_name": legacy["author_name"],
                    "created_at": legacy.get("updated_at") or legacy.get("created_at") or "",
                    "restored_from_version": None,
                }
            ]

    def restore(
        self,
        page_id: object,
        version_number: object,
        actor_id: object,
        actor_name: object,
    ) -> int:
        """Restore an old snapshot by creating a new version; history is never overwritten."""
        safe_page_id = str(page_id)
        safe_version_number = int(version_number)
        with self._connect() as db:
            current = db.execute(
                "SELECT * FROM wiki_pages WHERE id=?",
                (safe_page_id,),
            ).fetchone()
            if current is None:
                raise ValueError("Wiki-Seite nicht gefunden.")
            target = db.execute(
                "SELECT * FROM wiki_page_versions WHERE page_id=? AND version_number=?",
                (safe_page_id, safe_version_number),
            ).fetchone()
            if target is None:
                # Legacy pages have no snapshot yet; their visible content is revision 1.
                self.ensure_baseline(db, dict(current))
                target = db.execute(
                    "SELECT * FROM wiki_page_versions WHERE page_id=? AND version_number=1",
                    (safe_page_id,),
                ).fetchone()
            if target is None or int(target["version_number"]) != safe_version_number:
                raise ValueError("Diese Wiki-Version wurde nicht gefunden.")

            self.ensure_baseline(db, dict(current))
            latest = db.execute(
                "SELECT COALESCE(MAX(version_number),0) "
                "FROM wiki_page_versions WHERE page_id=?",
                (safe_page_id,),
            ).fetchone()[0]
            next_version = int(latest or 0) + 1
            now = self._now()
            restored = dict(target)
            db.execute(
                "UPDATE wiki_pages SET title=?,category=?,content=?,author_id=?,author_name=?,updated_at=? WHERE id=?",
                (
                    restored["title"],
                    restored["category"],
                    restored["content"],
                    str(actor_id),
                    str(actor_name or "Team")[:100],
                    now,
                    safe_page_id,
                ),
            )
            self.insert_version(
                db,
                safe_page_id,
                next_version,
                restored["title"],
                restored["category"],
                restored["content"],
                actor_id,
                actor_name,
                now,
                restored["version_number"],
            )
            return next_version

    def delete(self, page_id: object) -> bool:
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM wiki_pages WHERE id=?",
                (str(page_id),),
            )
            return cursor.rowcount > 0

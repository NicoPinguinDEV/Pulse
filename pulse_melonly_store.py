"""Transactional SQLite repository for Melonly moderation records.

This module is deliberately opt-in: importing it creates no files and changes no
runtime backend. Production callers continue using logs.json until a separately
reviewed migration and activation step is implemented.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping


_SCHEMA = """
CREATE TABLE IF NOT EXISTS melonly_logs (
    seq             INTEGER PRIMARY KEY AUTOINCREMENT,
    log_id          TEXT,
    target_user     TEXT,
    target_user_key TEXT,
    roblox_id       TEXT,
    roblox_id_key   TEXT,
    action_type     TEXT,
    created_at      TEXT,
    moderator_id    TEXT,
    payload         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_melonly_logs_log_id
    ON melonly_logs(log_id, seq);
CREATE INDEX IF NOT EXISTS idx_melonly_logs_roblox_id
    ON melonly_logs(roblox_id, seq);
CREATE INDEX IF NOT EXISTS idx_melonly_logs_target_user
    ON melonly_logs(target_user_key, seq);
CREATE INDEX IF NOT EXISTS idx_melonly_logs_action
    ON melonly_logs(action_type, seq);
CREATE TABLE IF NOT EXISTS melonly_logs_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_META_DEFAULTS = {
    "format_version": "1",
    "generation": "",
    "active_backend": "json",
    "revision": "0",
    "import_source_sha256": "",
    "import_count": "0",
}


class MelonlyStoreError(RuntimeError):
    """Base error for a failed Melonly storage operation."""


class MelonlyStoreNotEmpty(MelonlyStoreError):
    """Raised when an import would overwrite an existing SQLite dataset."""


class MelonlyStore:
    """Small connection-per-operation repository backed by one SQLite file."""

    def __init__(self, db_path: str | os.PathLike[str], *, timeout: float = 15.0):
        self.db_path = os.fspath(db_path)
        self.timeout = max(0.1, float(timeout))

    def _connect(self) -> sqlite3.Connection:
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)
        con = sqlite3.connect(self.db_path, timeout=self.timeout, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)}")
        con.execute("PRAGMA foreign_keys=ON")
        return con

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection]:
        con = self._connect()
        try:
            yield con
        finally:
            con.close()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        con = self._connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=False)

    @staticmethod
    def _index_values(entry: Any) -> tuple[str | None, ...]:
        if not isinstance(entry, Mapping):
            return (None, None, None, None, None, None, None, None)
        target = entry.get("target_user")
        target_text = None if target is None else str(target)
        target_key = (target_text or "").strip().lstrip("@").casefold() or None
        roblox_id = entry.get("roblox_id")
        roblox_text = None if roblox_id is None else str(roblox_id)
        roblox_key = str(roblox_id or "").strip()
        if not roblox_key.isdigit():
            roblox_key = None
        values = (
            entry.get("id"),
            target_text,
            target_key,
            roblox_text,
            roblox_key,
            entry.get("type"),
            entry.get("created_at"),
            entry.get("moderator_id"),
        )
        return tuple(None if value is None else str(value) for value in values)

    @staticmethod
    def _has_roblox_id_key(con: sqlite3.Connection) -> bool:
        return any(
            str(row[1]) == "roblox_id_key"
            for row in con.execute("PRAGMA table_info(melonly_logs)").fetchall()
        )

    @classmethod
    def _insert(
        cls,
        con: sqlite3.Connection,
        entry: Any,
        seq: int | None = None,
        *,
        has_roblox_id_key: bool | None = None,
    ) -> int:
        values = cls._index_values(entry)
        payload = cls._json(entry)
        has_id_key = (
            cls._has_roblox_id_key(con)
            if has_roblox_id_key is None else has_roblox_id_key
        )
        if has_id_key:
            columns = (
                "log_id,target_user,target_user_key,roblox_id,roblox_id_key,"
                "action_type,created_at,moderator_id,payload"
            )
            stored_values = (*values, payload)
        else:
            # Old explicitly-activated databases remain writable until their
            # separately-reviewed offline schema upgrade is performed.
            columns = (
                "log_id,target_user,target_user_key,roblox_id,"
                "action_type,created_at,moderator_id,payload"
            )
            stored_values = (*values[:4], *values[5:], payload)
        placeholders = ",".join("?" for _ in stored_values)
        if seq is None:
            cursor = con.execute(
                f"INSERT INTO melonly_logs ({columns}) VALUES ({placeholders})",
                stored_values,
            )
            return int(cursor.lastrowid)
        con.execute(
            f"INSERT INTO melonly_logs (seq,{columns}) VALUES (?,{placeholders})",
            (int(seq), *stored_values),
        )
        return int(seq)

    @staticmethod
    def _ensure_roblox_id_key_index(con: sqlite3.Connection) -> None:
        """Add/backfill a normal indexed column (no connection-local SQLite UDF)."""
        columns = {
            str(row[1])
            for row in con.execute("PRAGMA table_info(melonly_logs)").fetchall()
        }
        if "roblox_id_key" not in columns:
            con.execute("ALTER TABLE melonly_logs ADD COLUMN roblox_id_key TEXT")

        index_exists = con.execute(
            """SELECT 1 FROM sqlite_master
               WHERE type='index' AND name='idx_melonly_logs_player_id_key'"""
        ).fetchone()
        if not index_exists:
            cursor = con.execute("SELECT seq,payload FROM melonly_logs ORDER BY seq ASC")
            while True:
                rows = cursor.fetchmany(2000)
                if not rows:
                    break
                updates = []
                for row in rows:
                    entry = json.loads(row[1])
                    original_id = entry.get("roblox_id") if isinstance(entry, Mapping) else None
                    raw = str(original_id or "").strip()
                    updates.append((raw if raw.isdigit() else None, int(row[0])))
                con.executemany(
                    "UPDATE melonly_logs SET roblox_id_key=? WHERE seq=?", updates
                )
            con.execute(
                """CREATE INDEX IF NOT EXISTS idx_melonly_logs_player_id_key
                   ON melonly_logs(roblox_id_key,seq)"""
            )

    @staticmethod
    def initialize_in_transaction(con: sqlite3.Connection) -> None:
        """Create the repository schema inside a caller-owned transaction."""
        for statement in _SCHEMA.split(";"):
            statement = statement.strip()
            if statement:
                con.execute(statement)
        MelonlyStore._ensure_roblox_id_key_index(con)
        for key, value in _META_DEFAULTS.items():
            if key == "generation":
                value = uuid.uuid4().hex
            con.execute(
                "INSERT OR IGNORE INTO melonly_logs_meta(key,value) VALUES (?,?)",
                (key, value),
            )

    def initialize(self) -> None:
        """Create the additive schema. Safe to call repeatedly."""
        con = self._connect()
        try:
            con.executescript(_SCHEMA)
            con.execute("BEGIN IMMEDIATE")
            self._ensure_roblox_id_key_index(con)
            for key, value in _META_DEFAULTS.items():
                if key == "generation":
                    value = uuid.uuid4().hex
                con.execute(
                    "INSERT OR IGNORE INTO melonly_logs_meta(key,value) VALUES (?,?)",
                    (key, value),
                )
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    def count(self) -> int:
        with self._read() as con:
            row = con.execute("SELECT COUNT(*) FROM melonly_logs").fetchone()
            return int(row[0])

    def count_by_type(self) -> dict[str, int]:
        with self._read() as con:
            rows = con.execute(
                """SELECT COALESCE(action_type, '') AS action_type, COUNT(*) AS amount
                   FROM melonly_logs GROUP BY action_type ORDER BY action_type"""
            ).fetchall()
            return {str(row["action_type"]): int(row["amount"]) for row in rows}

    def latest(self, limit: int = 50) -> list[Any]:
        safe_limit = max(0, min(int(limit), 10000))
        with self._read() as con:
            rows = con.execute(
                "SELECT payload FROM melonly_logs ORDER BY seq DESC LIMIT ?", (safe_limit,)
            ).fetchall()
            return [json.loads(row["payload"]) for row in reversed(rows)]

    def latest_matching_types(
        self,
        log_types: Iterable[str],
        limit: int | None = 120,
        offset: int = 0,
    ) -> list[Any]:
        """Return a newest-first page; stored history has no fixed maximum size."""
        raw_allowed = tuple(log_types)
        allowed = tuple(dict.fromkeys(str(value) for value in raw_allowed))
        safe_offset = max(0, int(offset))
        safe_limit = None if limit is None else max(0, int(limit))
        if not allowed or safe_limit == 0:
            return []
        placeholders = ",".join("?" for _ in allowed)

        # The production action types are strings. Filtering on JSON's actual type
        # preserves Python equality for legacy rows while SQLite applies pagination
        # before materializing the page instead of loading the complete history.
        if all(isinstance(value, str) for value in raw_allowed):
            with self._read() as con:
                if safe_limit is None:
                    rows = con.execute(
                        f"SELECT payload FROM melonly_logs WHERE action_type IN ({placeholders}) "
                        "AND json_type(payload, '$.type') = 'text' "
                        "ORDER BY seq DESC LIMIT -1 OFFSET ?",
                        (*allowed, safe_offset),
                    ).fetchall()
                else:
                    rows = con.execute(
                        f"SELECT payload FROM melonly_logs WHERE action_type IN ({placeholders}) "
                        "AND json_type(payload, '$.type') = 'text' "
                        "ORDER BY seq DESC LIMIT ? OFFSET ?",
                        (*allowed, safe_limit, safe_offset),
                    ).fetchall()
            return [json.loads(row["payload"]) for row in rows]

        # Preserve the legacy Python equality semantics for non-string action types.
        with self._read() as con:
            rows = con.execute(
                f"SELECT payload FROM melonly_logs WHERE action_type IN ({placeholders}) "
                "ORDER BY seq DESC",
                allowed,
            ).fetchall()
        matched = [
            entry for row in rows
            if isinstance((entry := json.loads(row["payload"])), Mapping)
            and entry.get("type") in raw_allowed
        ]
        end = None if safe_limit is None else safe_offset + safe_limit
        return matched[safe_offset:end]

    def append(self, entry: Mapping[str, Any]) -> int:
        if not isinstance(entry, Mapping):
            raise TypeError("Melonly entries must be mappings")
        with self._write() as con:
            seq = self._insert(con, dict(entry))
            self._bump_revision(con)
            return seq

    def find_first_by_id(self, log_id: str) -> tuple[int, Any] | None:
        """Resolve IDs with the legacy Python equality rule (no numeric-to-string coercion)."""
        with self._read() as con:
            rows = con.execute(
                "SELECT seq,payload FROM melonly_logs WHERE log_id=? ORDER BY seq ASC",
                (str(log_id),),
            ).fetchall()
            for row in rows:
                entry = json.loads(row["payload"])
                if isinstance(entry, Mapping) and entry.get("id") == log_id:
                    return int(row["seq"]), entry
            return None

    def update_by_seq(self, seq: int, entry: Mapping[str, Any]) -> bool:
        if not isinstance(entry, Mapping):
            raise TypeError("Melonly entries must be mappings")
        values = self._index_values(entry)
        with self._write() as con:
            if self._has_roblox_id_key(con):
                cursor = con.execute(
                    """UPDATE melonly_logs SET log_id=?,target_user=?,target_user_key=?,roblox_id=?,
                       roblox_id_key=?,action_type=?,created_at=?,moderator_id=?,payload=? WHERE seq=?""",
                    (*values, self._json(dict(entry)), int(seq)),
                )
            else:
                cursor = con.execute(
                    """UPDATE melonly_logs SET log_id=?,target_user=?,target_user_key=?,roblox_id=?,
                       action_type=?,created_at=?,moderator_id=?,payload=? WHERE seq=?""",
                    (*values[:4], *values[5:], self._json(dict(entry)), int(seq)),
                )
            changed = cursor.rowcount == 1
            if changed:
                self._bump_revision(con)
            return changed

    def delete_by_seq(self, seq: int) -> bool:
        with self._write() as con:
            cursor = con.execute("DELETE FROM melonly_logs WHERE seq=?", (int(seq),))
            changed = cursor.rowcount == 1
            if changed:
                self._bump_revision(con)
            return changed

    def delete_all_by_id(self, log_id: str) -> int:
        """Match the legacy delete route, including its strict payload-ID equality."""
        with self._write() as con:
            candidates = con.execute(
                "SELECT seq,payload FROM melonly_logs WHERE log_id=? ORDER BY seq ASC",
                (str(log_id),),
            ).fetchall()
            seqs = [
                int(row["seq"])
                for row in candidates
                if isinstance((entry := json.loads(row["payload"])), Mapping)
                and entry.get("id") == log_id
            ]
            if not seqs:
                return 0
            con.executemany("DELETE FROM melonly_logs WHERE seq=?", [(seq,) for seq in seqs])
            self._bump_revision(con)
            return len(seqs)

    def export_all(self) -> list[Any]:
        with self._read() as con:
            rows = con.execute("SELECT payload FROM melonly_logs ORDER BY seq ASC").fetchall()
            return [json.loads(row["payload"]) for row in rows]

    def iter_all(self, batch_size: int = 500) -> Iterator[Any]:
        size = max(1, min(int(batch_size), 5000))
        with self._read() as con:
            cursor = con.execute("SELECT payload FROM melonly_logs ORDER BY seq ASC")
            while True:
                rows = cursor.fetchmany(size)
                if not rows:
                    break
                for row in rows:
                    yield json.loads(row["payload"])

    def import_entries(
        self,
        entries: Iterable[Any],
        *,
        source_sha256: str = "",
        active_backend: str = "json",
    ) -> int:
        """Import once into an empty table; caller must verify source bytes and backup first."""
        if active_backend != "json":
            raise ValueError("This foundation phase cannot activate SQLite; active_backend must remain 'json'")
        materialized = list(entries)
        with self._write() as con:
            existing = int(con.execute("SELECT COUNT(*) FROM melonly_logs").fetchone()[0])
            marker = con.execute(
                "SELECT value FROM melonly_logs_meta WHERE key='import_source_sha256'"
            ).fetchone()
            if existing or (marker and marker[0]):
                raise MelonlyStoreNotEmpty("Melonly SQLite storage already contains an import")
            has_id_key = self._has_roblox_id_key(con)
            for position, entry in enumerate(materialized, start=1):
                self._insert(
                    con, entry, seq=position, has_roblox_id_key=has_id_key
                )
            meta = {
                "format_version": "1",
                "generation": uuid.uuid4().hex,
                "active_backend": active_backend,
                "revision": "0",
                "import_source_sha256": str(source_sha256),
                "import_count": str(len(materialized)),
            }
            for key, value in meta.items():
                con.execute(
                    """INSERT INTO melonly_logs_meta(key,value) VALUES (?,?)
                       ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                    (key, value),
                )
            return len(materialized)

    def metadata(self) -> dict[str, str]:
        with self._read() as con:
            return {str(row["key"]): str(row["value"]) for row in con.execute(
                "SELECT key,value FROM melonly_logs_meta"
            ).fetchall()}

    def set_active_backend(
        self,
        backend: str,
        *,
        expected_generation: str | None = None,
        expected_revision: str | None = None,
    ) -> None:
        """Mark JSON active only after a verified SQLite-to-JSON rollback export."""
        if backend != "json":
            raise ValueError("This method only supports the explicit SQLite-to-JSON rollback.")
        with self._write() as con:
            values = {str(row["key"]): str(row["value"]) for row in con.execute(
                "SELECT key,value FROM melonly_logs_meta"
            ).fetchall()}
            if values.get("active_backend") != "sqlite":
                raise ValueError("SQLite is not the currently active Melonly backend.")
            if expected_generation is not None and values.get("generation") != str(expected_generation):
                raise ValueError("Melonly generation changed during rollback.")
            if expected_revision is not None and values.get("revision") != str(expected_revision):
                raise ValueError("Melonly revision changed during rollback.")
            con.execute(
                "UPDATE melonly_logs_meta SET value='json' WHERE key='active_backend'"
            )

    @staticmethod
    def _bump_revision(con: sqlite3.Connection) -> None:
        con.execute(
            """INSERT INTO melonly_logs_meta(key,value) VALUES ('revision','1')
               ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1"""
        )


    def player_history(self, query: str) -> list[Any]:
        """Return complete player history through normalized, indexed lookup columns."""
        needle = str(query or "").strip()[:80].lstrip("@").strip().casefold()
        if not needle:
            return []

        def player_name(entry: Any) -> str:
            if not isinstance(entry, Mapping):
                return ""
            return str(entry.get("target_user") or "").strip().lstrip("@").casefold()

        def player_id(entry: Any) -> str:
            if not isinstance(entry, Mapping):
                return ""
            value = str(entry.get("roblox_id") or "").strip()
            return value if value.isdigit() else ""

        with self._read() as con:
            columns = {
                str(row[1])
                for row in con.execute("PRAGMA table_info(melonly_logs)").fetchall()
            }
            has_id_index_column = "roblox_id_key" in columns
            candidates = []
            if needle.isdigit() and has_id_index_column:
                candidate_rows = con.execute(
                    """SELECT payload FROM melonly_logs
                       WHERE roblox_id_key=?
                       ORDER BY seq ASC""",
                    (needle,),
                ).fetchall()
                candidates = [
                    entry for row in candidate_rows
                    if player_id(entry := json.loads(row["payload"])) == needle
                ]
            elif needle.isdigit():
                # Existing activated databases are not altered on startup.
                # Until an operator performs the explicit offline schema upgrade,
                # retain the old correct path rather than referencing a missing column.
                candidate_rows = con.execute(
                    "SELECT payload FROM melonly_logs ORDER BY seq ASC"
                ).fetchall()
                candidates = [
                    entry for row in candidate_rows
                    if player_id(entry := json.loads(row["payload"])) == needle
                ]

            if not candidates:
                exact_rows = con.execute(
                    """SELECT payload FROM melonly_logs
                       WHERE target_user_key=?
                       ORDER BY seq ASC""",
                    (needle,),
                ).fetchall()
                exact = [
                    entry for row in exact_rows
                    if player_name(entry := json.loads(row["payload"])) == needle
                ]
                if exact:
                    candidates = exact
                else:
                    partial_rows = con.execute(
                        """SELECT payload FROM melonly_logs
                           WHERE target_user_key IS NOT NULL
                             AND instr(target_user_key,?)>0
                           ORDER BY seq ASC""",
                        (needle,),
                    ).fetchall()
                    candidates = [
                        entry for row in partial_rows
                        if needle in player_name(entry := json.loads(row["payload"]))
                    ]

            names = {player_name(entry) for entry in candidates if player_name(entry)}
            ids = {player_id(entry) for entry in candidates if player_id(entry)}
            if not names and not ids:
                return []

            if not has_id_index_column:
                # Compatibility branch for older SQLite files without the
                # explicitly-added normalized ID column.
                rows = con.execute(
                    "SELECT payload FROM melonly_logs ORDER BY seq ASC"
                ).fetchall()
                return [
                    entry for row in rows
                    if (
                        (name := player_name(entry := json.loads(row["payload"])))
                        and name in names
                    ) or (
                        (player := player_id(entry))
                        and player in ids
                    )
                ]

            # Temporary key tables avoid SQLite's bind-parameter limit when a
            # partial name resolves to many distinct users at 100k+ records.
            con.execute(
                "CREATE TEMP TABLE melonly_player_names(value TEXT PRIMARY KEY) WITHOUT ROWID"
            )
            con.execute(
                "CREATE TEMP TABLE melonly_player_ids(value TEXT PRIMARY KEY) WITHOUT ROWID"
            )
            if names:
                con.executemany(
                    "INSERT OR IGNORE INTO melonly_player_names(value) VALUES (?)",
                    ((value,) for value in names),
                )
            if ids:
                con.executemany(
                    "INSERT OR IGNORE INTO melonly_player_ids(value) VALUES (?)",
                    ((value,) for value in ids),
                )
            rows = con.execute(
                """SELECT payload FROM melonly_logs
                   WHERE target_user_key IN (SELECT value FROM melonly_player_names)
                      OR roblox_id_key IN (SELECT value FROM melonly_player_ids)
                   ORDER BY seq ASC"""
            ).fetchall()
            matches = []
            for row in rows:
                entry = json.loads(row["payload"])
                name, player = player_name(entry), player_id(entry)
                if (name and name in names) or (player and player in ids):
                    matches.append(entry)
            return matches

    def roblox_user_history(self, roblox_id: str, username: str) -> list[Any]:
        """Use indexed candidates, then apply the original Python predicate exactly."""
        id_value, name_value = str(roblox_id), str(username).lower()
        name_key = name_value.strip().lstrip("@").casefold()
        clauses = ["roblox_id=?"]
        params: list[str] = [id_value]
        if id_value == "None":
            clauses.append("roblox_id IS NULL")
        if name_key:
            clauses.append("target_user_key=?")
            params.append(name_key)
        else:
            clauses.append("target_user_key IS NULL")
        if name_value == "none":
            # Explicit JSON null values stringify to "None" in the legacy
            # predicate, while their normalized lookup key is SQL NULL.
            clauses.append("target_user_key IS NULL")

        with self._read() as con:
            rows = con.execute(
                "SELECT payload FROM melonly_logs WHERE (" + " OR ".join(clauses) + ") ORDER BY seq ASC",
                params,
            ).fetchall()
        matches = []
        for row in rows:
            entry = json.loads(row["payload"])
            if isinstance(entry, Mapping) and (
                str(entry.get("roblox_id")) == id_value
                or str(entry.get("target_user", "")).lower() == name_value
            ):
                matches.append(entry)
        return matches

    def roblox_suggestions(self, limit: int = 5000) -> list[Any]:
        """Return the newest bounded candidate window, newest entry first."""
        safe_limit = max(0, min(int(limit), 5000))
        if not safe_limit:
            return []
        with self._read() as con:
            rows = con.execute(
                "SELECT payload FROM melonly_logs ORDER BY seq DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
            return [json.loads(row["payload"]) for row in rows]

    def search_payload(self, query: str) -> list[Any]:
        """Search serialized payloads with the legacy case-insensitive substring rule."""
        needle = str(query or "").lower().strip()
        if not needle:
            return []
        with self._read() as con:
            rows = con.execute(
                "SELECT payload FROM melonly_logs ORDER BY seq ASC"
            ).fetchall()
        matches = []
        for row in rows:
            entry = json.loads(row["payload"])
            if needle in json.dumps(entry, ensure_ascii=False).lower():
                matches.append(entry)
        return matches

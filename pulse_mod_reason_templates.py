"""Versioned, guild-scoped reason templates for citizen moderation.

Each edit creates an immutable new version. A moderation case stores both the selected
version and a copy of the rendered reason, so future edits never rewrite historical cases.
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

import pulse_db

ACTIONS = ("warn", "timeout", "kick", "ban")
MAX_TITLE_LENGTH = 80
MAX_BODY_LENGTH = 900
TEMPLATE_TOKEN_PREFIX = "@modtpl:"
_TEMPLATE_ID_RE = re.compile(r"^MRT-[A-F0-9]{8}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ensure_tables(db) -> None:
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS mod_reason_templates (
            id TEXT PRIMARY KEY,
            guild_id TEXT NOT NULL,
            action TEXT NOT NULL,
            current_version INTEGER NOT NULL,
            created_by_id TEXT NOT NULL,
            created_by_name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            archived_at TEXT,
            archived_by_id TEXT,
            archived_by_name TEXT
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS mod_reason_template_versions (
            template_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            created_by_id TEXT NOT NULL,
            created_by_name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (template_id, version),
            FOREIGN KEY (template_id) REFERENCES mod_reason_templates(id) ON DELETE CASCADE
        )
        """
    )
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_mod_reason_templates_guild_action "
        "ON mod_reason_templates(guild_id, action, archived_at)"
    )


def _clean_action(action: str) -> str:
    value = str(action or "").strip().lower()
    if value not in ACTIONS:
        raise ValueError("Unbekannte Moderationsaktion.")
    return value


def _clean_content(title: str, body: str) -> tuple[str, str]:
    title = str(title or "").strip()
    body = str(body or "").strip()
    if not title or len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"Der Vorlagentitel muss 1 bis {MAX_TITLE_LENGTH} Zeichen enthalten.")
    if len(body) < 5 or len(body) > MAX_BODY_LENGTH:
        raise ValueError(f"Der Vorlagentext muss 5 bis {MAX_BODY_LENGTH} Zeichen enthalten.")
    if "{" in body or "}" in body:
        raise ValueError("Vorlagentexte dürfen keine nicht unterstützten Platzhalter enthalten.")
    return title, body


def create_template(guild_id, action: str, title: str, body: str, actor_id, actor_name: str) -> dict:
    guild = str(guild_id or "").strip()
    actor = str(actor_id or "").strip()
    action = _clean_action(action)
    title, body = _clean_content(title, body)
    if not guild or not actor:
        raise ValueError("Server und ausführendes Teammitglied müssen angegeben werden.")
    template_id = "MRT-" + secrets.token_hex(4).upper()
    created = _now()
    name = str(actor_name or "Teammitglied").strip()[:100] or "Teammitglied"
    with pulse_db.connect() as db:
        _ensure_tables(db)
        db.execute(
            "INSERT INTO mod_reason_templates "
            "(id,guild_id,action,current_version,created_by_id,created_by_name,created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (template_id, guild, action, 1, actor, name, created),
        )
        db.execute(
            "INSERT INTO mod_reason_template_versions "
            "(template_id,version,title,body,created_by_id,created_by_name,created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (template_id, 1, title, body, actor, name, created),
        )
    return get_template(guild, template_id)


def update_template(guild_id, template_id: str, title: str, body: str, actor_id, actor_name: str) -> dict:
    guild = str(guild_id or "").strip()
    template_id = str(template_id or "").strip().upper()
    if template_id.startswith("TPL-"):
        import pulse_templates

        current = get_template(guild, template_id)
        if current is None or current.get("archived_at"):
            raise ValueError("Diese Moderationsvorlage wurde nicht gefunden oder ist archiviert.")
        updated = pulse_templates.update(
            {"is_admin": True},
            guild,
            template_id,
            title,
            body,
            actor_id,
            actor_name,
            expected_version=current["current_version"],
        )
        return get_template(guild, template_id, updated["version"])
    actor = str(actor_id or "").strip()
    title, body = _clean_content(title, body)
    if not _TEMPLATE_ID_RE.fullmatch(template_id):
        raise ValueError("Ungültige Vorlagen-ID.")
    if not guild or not actor:
        raise ValueError("Server und ausführendes Teammitglied müssen angegeben werden.")
    name = str(actor_name or "Teammitglied").strip()[:100] or "Teammitglied"
    created = _now()
    with pulse_db.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        _ensure_tables(db)
        row = db.execute(
            "SELECT current_version,archived_at FROM mod_reason_templates WHERE id=? AND guild_id=?",
            (template_id, guild),
        ).fetchone()
        if row is None:
            raise ValueError("Diese Vorlage wurde nicht gefunden.")
        if row["archived_at"]:
            raise ValueError("Archivierte Vorlagen können nicht bearbeitet werden.")
        version = int(row["current_version"]) + 1
        db.execute(
            "INSERT INTO mod_reason_template_versions "
            "(template_id,version,title,body,created_by_id,created_by_name,created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (template_id, version, title, body, actor, name, created),
        )
        db.execute(
            "UPDATE mod_reason_templates SET current_version=? WHERE id=? AND guild_id=?",
            (version, template_id, guild),
        )
    return get_template(guild, template_id)


def archive_template(guild_id, template_id: str, actor_id, actor_name: str) -> bool:
    guild = str(guild_id or "").strip()
    template_id = str(template_id or "").strip().upper()
    if template_id.startswith("TPL-"):
        import pulse_templates

        return pulse_templates.archive({"is_admin": True}, guild, template_id, actor_id, actor_name)
    if not _TEMPLATE_ID_RE.fullmatch(template_id):
        raise ValueError("Ungültige Vorlagen-ID.")
    with pulse_db.connect() as db:
        _ensure_tables(db)
        cursor = db.execute(
            """
            UPDATE mod_reason_templates
            SET archived_at=?, archived_by_id=?, archived_by_name=?
            WHERE id=? AND guild_id=? AND archived_at IS NULL
            """,
            (_now(), str(actor_id or ""), str(actor_name or "")[:100], template_id, guild),
        )
        return cursor.rowcount == 1


def get_template(guild_id, template_id: str, version: int | None = None) -> dict | None:
    guild = str(guild_id or "").strip()
    template_id = str(template_id or "").strip().upper()
    if template_id.startswith("TPL-"):
        import pulse_templates

        item = pulse_templates.get({"is_admin": True}, guild, template_id, version)
        if item is None or item.get("kind") != "moderation_reason":
            return None
        return {
            "id": item["id"],
            "guild_id": item["guild_id"],
            "action": item["scope"],
            "current_version": item["current_version"],
            "version": item["version"],
            "created_by_id": item["created_by_id"],
            "created_by_name": item["created_by_name"],
            "created_at": item["created_at"],
            "archived_at": item.get("archived_at"),
            "archived_by_id": item.get("archived_by_id"),
            "archived_by_name": item.get("archived_by_name"),
            "title": item["title"],
            "body": item["body"],
            "version_created_by_id": item.get("edited_by_id") or item["created_by_id"],
            "version_created_by_name": item.get("edited_by_name") or item["created_by_name"],
            "version_created_at": item.get("edited_at") or item["created_at"],
            "central_library": True,
        }
    with pulse_db.connect() as db:
        _ensure_tables(db)
        row = db.execute(
            "SELECT * FROM mod_reason_templates WHERE id=? AND guild_id=?",
            (template_id, guild),
        ).fetchone()
        if row is None:
            return None
        selected_version = int(version) if version is not None else int(row["current_version"])
        revision = db.execute(
            "SELECT * FROM mod_reason_template_versions WHERE template_id=? AND version=?",
            (template_id, selected_version),
        ).fetchone()
    if revision is None:
        return None
    result = dict(row)
    result.update({f"version_{key}": value for key, value in dict(revision).items() if key != "template_id"})
    result["version"] = selected_version
    result["title"] = revision["title"]
    result["body"] = revision["body"]
    return result


def list_templates(
    guild_id,
    action: str | None = None,
    *,
    include_archived: bool = False,
    include_central: bool = True,
    limit: int = 100,
) -> list[dict]:
    guild = str(guild_id or "").strip()
    if not guild:
        return []
    action = _clean_action(action) if action else None
    try:
        page_size = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        page_size = 100
    query = (
        "SELECT t.id,t.guild_id,t.action,t.current_version,t.created_by_id,t.created_by_name,"
        "t.created_at,t.archived_at,v.title,v.body,v.created_by_id AS version_created_by_id,"
        "v.created_by_name AS version_created_by_name,v.created_at AS version_created_at "
        "FROM mod_reason_templates t JOIN mod_reason_template_versions v "
        "ON v.template_id=t.id AND v.version=t.current_version WHERE t.guild_id=?"
    )
    params: list[object] = [guild]
    if not include_archived:
        query += " AND t.archived_at IS NULL"
    if action:
        query += " AND t.action=?"
        params.append(action)
    query += " ORDER BY t.action,t.id LIMIT ?"
    params.append(page_size)
    with pulse_db.connect() as db:
        _ensure_tables(db)
        rows = db.execute(query, params).fetchall()
    legacy = [dict(row) for row in rows]
    if not include_central:
        return legacy[:page_size]
    try:
        # The central library is an additional reader. Moderation permission is checked
        # by the calling command first; the service reader is restricted to this guild.
        import pulse_templates

        central_all = pulse_templates.lookup(
            {"is_admin": True},
            guild,
            "moderation_reason",
            scopes=(ACTIONS if action is None else (action,)),
            include_archived=True,
        )
    except Exception as exc:  # noqa: BLE001 - the established MRT store remains a safe fallback
        print(f"⚠️ Moderationsvorlagen: zentrale Bibliothek nicht verfügbar ({type(exc).__name__}).")
        central_all = []
    central_names = {
        (item["scope"], item["title"].casefold())
        for item in central_all
    }
    central = central_all if include_archived else [
        item for item in central_all if not item.get("archived_at")
    ]
    central_rows = []
    for item in central:
        mapped = {
            "id": item["id"],
            "guild_id": item["guild_id"],
            "action": item["scope"],
            "current_version": item["current_version"],
            "created_by_id": item["created_by_id"],
            "created_by_name": item["created_by_name"],
            "created_at": item["created_at"],
            "archived_at": item.get("archived_at"),
            "archived_by_id": item.get("archived_by_id"),
            "archived_by_name": item.get("archived_by_name"),
            "title": item["title"],
            "body": item["body"],
            "version_created_by_id": item.get("edited_by_id") or item["created_by_id"],
            "version_created_by_name": item.get("edited_by_name") or item["created_by_name"],
            "version_created_at": item.get("edited_at") or item["created_at"],
            "central_library": True,
        }
        central_rows.append(mapped)
    # An imported mirror replaces the corresponding legacy entry in autocomplete,
    # but the MRT record and old case references remain addressable by ID.
    legacy = [
        item for item in legacy
        if (item["action"], item["title"].casefold()) not in central_names
    ]
    combined = legacy + central_rows
    combined.sort(key=lambda item: (item["action"], item["title"].casefold(), item["id"]))
    return combined[:page_size]


def list_versions(guild_id, template_id: str, limit: int = 50) -> list[dict]:
    guild = str(guild_id or "").strip()
    template_id = str(template_id or "").strip().upper()
    if template_id.startswith("TPL-"):
        import pulse_templates

        rows = pulse_templates.versions({"is_admin": True}, guild, template_id, limit=limit)
        return [
            {
                "template_id": row["template_id"],
                "version": row["version"],
                "title": row["title"],
                "body": row["body"],
                "created_by_id": row["created_by_id"],
                "created_by_name": row["created_by_name"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    try:
        page_size = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        page_size = 50
    with pulse_db.connect() as db:
        _ensure_tables(db)
        exists = db.execute(
            "SELECT 1 FROM mod_reason_templates WHERE id=? AND guild_id=?",
            (template_id, guild),
        ).fetchone()
        if not exists:
            return []
        rows = db.execute(
            "SELECT template_id,version,title,body,created_by_id,created_by_name,created_at "
            "FROM mod_reason_template_versions WHERE template_id=? ORDER BY version DESC LIMIT ?",
            (template_id, page_size),
        ).fetchall()
    return [dict(row) for row in rows]


def selection_token(template_id: str, version: int) -> str:
    return f"{TEMPLATE_TOKEN_PREFIX}{str(template_id).upper()}:{int(version)}"


def resolve_reason(
    guild_id,
    action: str,
    value: str,
    *,
    values: dict | None = None,
) -> tuple[str, str | None, int | None]:
    """Resolve an immutable MRT or central-library version; plain text stays plain text."""
    text = str(value or "").strip()
    if not text.startswith(TEMPLATE_TOKEN_PREFIX):
        return text, None, None
    match = re.fullmatch(r"@modtpl:((?:MRT|TPL)-[A-F0-9]{8}):(\d{1,6})", text)
    if not match:
        raise ValueError("Ungültige Moderationsvorlagen-Auswahl. Bitte erneut aus der Liste auswählen.")
    template_id, version = match.group(1), int(match.group(2))
    clean_action = _clean_action(action)
    if template_id.startswith("TPL-"):
        import pulse_templates

        perms = {"is_admin": True}
        template = pulse_templates.get(perms, guild_id, template_id, version)
        if (
            template is None
            or template.get("kind") != "moderation_reason"
            or template.get("scope") != clean_action
            or template.get("archived_at")
        ):
            raise ValueError("Diese Vorlagenversion ist nicht mehr verfügbar. Bitte eine aktuelle Vorlage auswählen.")
        rendered = pulse_templates.render(perms, guild_id, template_id, values or {}, version=version)
        return rendered["text"], rendered["template_id"], int(rendered["version"])
    template = get_template(guild_id, template_id, version)
    if template is None or template["action"] != clean_action or template.get("archived_at"):
        raise ValueError("Diese Vorlagenversion ist nicht mehr verfügbar. Bitte eine aktuelle Vorlage auswählen.")
    return template["body"], template["id"], int(template["version"])

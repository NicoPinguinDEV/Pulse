import asyncio
from pulse_file_io import read_json_file, write_json_file

"""Discord structure backups, full backups, restore workflows and their routes."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

# =============================================================
# DISCORD BACKUP SYSTEM (nur Admins, mit Auto-Backup)
# =============================================================
BACKUP_NAME_RE = ws.re.compile(r"^(?:(?:auto_|pre_restore_|uploaded_))?backup_[0-9_\-]+\.json$")


def safe_backup_path(filename: str):
    """Verhindert Path-Traversal (vorher: filename=../../.env möglich)."""
    name = ws.os.path.basename(filename or "")
    if not BACKUP_NAME_RE.fullmatch(name):
        return None
    path = ws.contained_file(ws.BACKUP_DIR, name)
    return path if path and ws.os.path.isfile(path) else None


def _overwrites(channel):
    out = []
    for target, ow in channel.overwrites.items():
        allow, deny = ow.pair()
        out.append({
            "type": "role" if isinstance(target, ws.discord.Role) else "member",
            "id": int(target.id),
            "name": getattr(target, "name", str(target)),
            "allow": int(allow.value),
            "deny": int(deny.value),
        })
    return out


def _enum_int(value, default=None):
    raw = getattr(value, "value", value)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _channel_dict(ch):
    """Serialize restorable channel structure without message history."""
    data = {
        "id": int(ch.id),
        "name": str(ch.name),
        "type": str(ch.type),
        "topic": getattr(ch, "topic", None),
        "position": int(getattr(ch, "position", 0) or 0),
        "nsfw": getattr(ch, "nsfw", None),
        "slowmode": getattr(ch, "slowmode_delay", None),
        "overwrites": ws._overwrites(ch),
        "category_id": int(ch.category_id) if getattr(ch, "category_id", None) else None,
        "bitrate": getattr(ch, "bitrate", None),
        "user_limit": getattr(ch, "user_limit", None),
        "rtc_region": getattr(ch, "rtc_region", None),
        "video_quality_mode": ws._enum_int(getattr(ch, "video_quality_mode", None)),
        "default_auto_archive_duration": getattr(ch, "default_auto_archive_duration", None),
        "default_thread_slowmode_delay": getattr(ch, "default_thread_slowmode_delay", None),
        "default_sort_order": ws._enum_int(getattr(ch, "default_sort_order", None)),
        "default_layout": ws._enum_int(getattr(ch, "default_layout", None)),
    }
    available_tags = getattr(ch, "available_tags", None)
    if available_tags is not None:
        data["available_tags"] = [
            {
                "name": str(tag.name),
                "moderated": bool(getattr(tag, "moderated", False)),
                "emoji_name": getattr(getattr(tag, "emoji", None), "name", None),
                "emoji_id": getattr(getattr(tag, "emoji", None), "id", None),
            }
            for tag in available_tags
        ]
    return data


def build_backup(guild, guild_icon_base64: str | None = None) -> dict:
    """Build a JSON-safe snapshot of Pulse data and Discord's restorable structure."""
    return ws.add_panel_data(ws.build_discord_structure(guild, guild_icon_base64))


def build_discord_structure(guild, guild_icon_base64: str | None = None) -> dict:
    """D-03: Discord part of the backup – reads discord.py caches, so it runs in the event loop."""
    icon = getattr(guild, "icon", None)
    data = {
        "backup_version": 3,
        "pulse_version": ws.PULSE_VERSION,
        "guild_name": guild.name,
        "guild_id": int(guild.id),
        "created_at": ws.now_de().strftime("%Y-%m-%d_%H-%M-%S"),
        "guild_settings": {
            "name": guild.name,
            "description": getattr(guild, "description", None),
            "verification_level": ws._enum_int(getattr(guild, "verification_level", None)),
            "default_notifications": ws._enum_int(getattr(guild, "default_notifications", None)),
            "explicit_content_filter": ws._enum_int(getattr(guild, "explicit_content_filter", None)),
            "afk_timeout": ws._enum_int(getattr(guild, "afk_timeout", None)),
            "preferred_locale": str(getattr(guild, "preferred_locale", "") or ""),
            "premium_progress_bar_enabled": getattr(guild, "premium_progress_bar_enabled", None),
            "system_channel_id": getattr(getattr(guild, "system_channel", None), "id", None),
            "rules_channel_id": getattr(getattr(guild, "rules_channel", None), "id", None),
            "public_updates_channel_id": getattr(getattr(guild, "public_updates_channel", None), "id", None),
            "afk_channel_id": getattr(getattr(guild, "afk_channel", None), "id", None),
            "system_channel_flags": ws._enum_int(getattr(guild, "system_channel_flags", None)),
            "icon_base64": guild_icon_base64,
            "icon_key": getattr(icon, "key", None),
            "icon_restored_from_backup": bool(guild_icon_base64),
        },
        "roles": [],
        "categories": [],
        "uncategorized_channels": [],
        "member_assignments": [],
        "panel_data": {},
    }

    for role in guild.roles:
        if role.is_default():
            continue
        data["roles"].append({
            "id": int(role.id),
            "name": str(role.name),
            "color": int(role.color.value),
            "permissions": int(role.permissions.value),
            "hoist": bool(role.hoist),
            "mentionable": bool(role.mentionable),
            "position": int(role.position),
            "managed": bool(role.managed),
            "unicode_emoji": getattr(role, "unicode_emoji", None),
        })

    for category in guild.categories:
        data["categories"].append({
            "id": int(category.id),
            "name": str(category.name),
            "position": int(category.position),
            "overwrites": ws._overwrites(category),
            "channels": [ws._channel_dict(ch) for ch in category.channels],
        })

    data["uncategorized_channels"] = [
        ws._channel_dict(ch) for ch in guild.channels
        if ch.category is None and not isinstance(ch, ws.discord.CategoryChannel)
    ]

    # Membership is never recreated or kicked. Existing members' role assignments
    # and server nicknames can, however, be restored by a privileged administrator.
    data["member_assignments"] = [
        {
            "id": int(member.id),
            "nick": member.nick,
            "role_ids": [int(role.id) for role in member.roles if not role.is_default()],
        }
        for member in guild.members
    ]

    return data


def add_panel_data(data: dict) -> dict:
    """D-03: file/database part of the backup – no Discord objects, safe in a worker thread."""
    backup_defaults = {
        "team_data": {}, "config": {}, "logs": [],
        "shifts": {}, "meetings": {}, "applications": {},
    }
    for key, path in (("team_data", ws.DATA_FILE), ("config", ws.CONFIG_FILE),
                      ("shifts", ws.SHIFTS_FILE), ("meetings", ws.MEETINGS_FILE), ("applications", ws.APPS_FILE)):
        data["panel_data"][key] = ws.load_json(path, backup_defaults[key])

    # The legacy server-structure backup stores an exported view of the active
    # Melonly repository. It must never serialize a stale logs.json in SQLite mode.
    melonly_repository = ws.get_melonly_repository()
    with ws._io_lock:
        data["panel_data"]["logs"] = melonly_repository.export_all()
        data["panel_data"]["melonly_storage"] = {
            "backend": melonly_repository.backend_name,
            "metadata": (
                melonly_repository.metadata()
                if melonly_repository.backend_name == "sqlite" else {}
            ),
        }

    try:
        data["panel_data"]["pulse_db"] = ws.pulse_db.export_state()
    except Exception as exc:
        # Fail closed rather than claiming this backup contains a database that
        # could not be read. The UI surfaces this as a warning to the operator.
        data["panel_data"]["pulse_db_error"] = f"{type(exc).__name__}: {exc}"

    # The Activity Check database includes immutable participant snapshots and
    # warning idempotency state, so it must travel with the backup as well.
    sqlite_files = {}
    for db_name in ("activity_check.db",):
        db_path = str(ws.DATA_DIR / db_name)
        if not ws.os.path.isfile(db_path):
            continue
        try:
            with ws.closing(ws.sqlite3.connect(db_path, timeout=3.0)) as checkpoint_db, checkpoint_db:
                checkpoint_db.execute("PRAGMA wal_checkpoint(FULL)")
            if ws.os.path.getsize(db_path) <= 20 * 1024 * 1024:
                with open(db_path, "rb") as fh:
                    sqlite_files[db_name] = ws.base64.b64encode(fh.read()).decode("ascii")
        except (OSError, ws.sqlite3.Error):
            continue
    data["panel_data"]["sqlite_files_base64"] = sqlite_files

    # Ticket transcripts are included within a combined size budget, preventing
    # a large transcript directory from exhausting memory during backup creation.
    transcripts = {}
    transcript_bytes = 0
    transcript_dir = ws.os.path.join(ws.DATA_DIR, "transcripts")
    if ws.os.path.isdir(transcript_dir):
        for name in sorted(ws.os.listdir(transcript_dir)):
            path = ws.os.path.join(transcript_dir, name)
            if not (name.endswith(".txt") and ws.os.path.isfile(path)):
                continue
            try:
                size = ws.os.path.getsize(path)
                if size > 2 * 1024 * 1024 or transcript_bytes + size > 10 * 1024 * 1024:
                    continue
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    transcripts[name] = fh.read()
                transcript_bytes += size
            except OSError:
                continue
    data["panel_data"]["transcripts"] = transcripts

    try:
        with ws.pulse_sqlite.connect_readonly(ws.DB_ABMELDUNGEN, timeout=3.0) as conn:
            rows = conn.execute(
                "SELECT user_id,user_name,grund,von,bis,original_nick,guild_id FROM abmeldungen"
            ).fetchall()
        data["panel_data"]["loas"] = [
            dict(zip(["user_id", "user_name", "grund", "von", "bis", "original_nick", "guild_id"], row))
            for row in rows
        ]
    except Exception:
        data["panel_data"]["loas"] = []

    return data


def ensure_panel_backup_restore_backend_compatible(repository) -> None:
    """Prevent the legacy JSON/Discord-structure restore from overwriting live SQLite Melonly."""
    if getattr(repository, "backend_name", "json") == "sqlite":
        raise ValueError(
            "Das Serverstruktur-Backup kann das aktive SQLite-Melonly-Schema nicht wiederherstellen. "
            "Bitte das geprüfte vollständige ZIP-Backup verwenden."
        )


def validate_backup_document(backup: dict, guild_id: int | None = None) -> None:
    """Validate imported/local backup shape before it can touch runtime data."""
    if not isinstance(backup, dict) or not isinstance(backup.get("panel_data"), dict):
        raise ValueError("Kein gültiges Pulse-Backup: Panel-Daten fehlen.")
    try:
        version = int(backup.get("backup_version", 1))
    except (TypeError, ValueError) as exc:
        raise ValueError("Ungültige Backup-Version.") from exc
    if version < 1 or version > 3:
        raise ValueError(f"Nicht unterstützte Backup-Version: {version}")
    stored_guild_id = backup.get("guild_id")
    if guild_id is not None and str(stored_guild_id) != str(guild_id):
        raise ValueError("Dieses Backup gehört zu einem anderen Discord-Server; Wiederherstellung abgebrochen.")

    panel = backup["panel_data"]
    expected_types = {
        "team_data": dict, "config": dict, "logs": list,
        "shifts": dict, "meetings": dict, "applications": dict,
        "pulse_db": dict, "loas": list, "transcripts": dict,
        "sqlite_files_base64": dict, "melonly_storage": dict,
    }
    if "melonly_storage" in panel:
        storage = panel["melonly_storage"]
        if storage.get("backend") not in {"json", "sqlite"}:
            raise ValueError("Ungültiges Melonly-Backend im Server-Backup.")
        if not isinstance(storage.get("metadata", {}), dict):
            raise ValueError("Ungültige Melonly-Metadaten im Server-Backup.")
    if panel.get("logs") == {}:
        panel["logs"] = []
    for key, expected_type in expected_types.items():
        if key in panel and not isinstance(panel[key], expected_type):
            raise ValueError(f"Ungültiger Datentyp im Backup-Feld: {key}")

    # Bound collection counts before any API calls.
    roles = backup.get("roles", [])
    categories = backup.get("categories", [])
    channels = backup.get("uncategorized_channels", [])
    members = backup.get("member_assignments", [])
    settings = backup.get("guild_settings", {})
    if not isinstance(roles, list) or len(roles) > 250:
        raise ValueError("Ungültige Rollenliste im Backup.")
    if not isinstance(categories, list) or len(categories) > 500:
        raise ValueError("Ungültige Kategorienliste im Backup.")
    if not isinstance(channels, list) or len(channels) > 5000:
        raise ValueError("Ungültige Kanalliste im Backup.")
    if not isinstance(members, list) or len(members) > 100000:
        raise ValueError("Ungültige Mitgliederliste im Backup.")
    if not isinstance(settings, dict):
        raise ValueError("Ungültige Servereinstellungen im Backup.")
    for role in roles:
        if not isinstance(role, dict) or not isinstance(role.get("name"), str) or not role["name"] or len(role["name"]) > 100:
            raise ValueError("Ungültiger Rolleneintrag im Backup.")
    total_channels = len(channels)
    for category in categories:
        if not isinstance(category, dict) or not isinstance(category.get("name"), str):
            raise ValueError("Ungültiger Kategorieeintrag im Backup.")
        category_channels = category.get("channels", [])
        if not isinstance(category_channels, list) or len(category_channels) > 5000:
            raise ValueError("Ungültige Kanalliste in einer Kategorie.")
        total_channels += len(category_channels)
        if any(not isinstance(channel, dict) or not isinstance(channel.get("name"), str) for channel in category_channels):
            raise ValueError("Ungültiger Kanal in einer Kategorie.")
    if total_channels > 5000:
        raise ValueError("Das Backup enthält zu viele Kanäle für eine sichere Wiederherstellung.")
    if any(not isinstance(channel, dict) or not isinstance(channel.get("name"), str) for channel in channels):
        raise ValueError("Ungültiger nicht kategorisierter Kanal im Backup.")
    if any(not isinstance(member, dict) or not str(member.get("id", "")).isdigit() for member in members):
        raise ValueError("Ungültiger Mitgliedseintrag im Backup.")
    for role in roles:
        if not str(role.get("id", "")).isdigit():
            raise ValueError("Ungültige Rollen-ID im Backup.")
        for key in ("color", "permissions", "position"):
            if key in role and not isinstance(role[key], (int, float)):
                raise ValueError(f"Ungültiger Rollenwert: {key}.")
    for category in categories:
        if "id" in category and not str(category.get("id", "")).isdigit():
            raise ValueError("Ungültige Kategorie-ID im Backup.")
        for channel in category.get("channels", []):
            if "id" in channel and not str(channel.get("id", "")).isdigit():
                raise ValueError("Ungültige Kanal-ID im Backup.")
            if "overwrites" in channel and not isinstance(channel["overwrites"], list):
                raise ValueError("Ungültige Kanalrechte im Backup.")
    for channel in channels:
        if "id" in channel and not str(channel.get("id", "")).isdigit():
            raise ValueError("Ungültige Kanal-ID im Backup.")
        if "overwrites" in channel and not isinstance(channel["overwrites"], list):
            raise ValueError("Ungültige Kanalrechte im Backup.")
    for member in members:
        role_ids = member.get("role_ids", [])
        if not isinstance(role_ids, list) or any(not str(role_id).isdigit() for role_id in role_ids):
            raise ValueError("Ungültige Rollenliste eines Mitglieds im Backup.")
    sqlite_files = panel.get("sqlite_files_base64", {})
    if isinstance(sqlite_files, dict) and any(key != "activity_check.db" for key in sqlite_files):
        raise ValueError("Das Backup enthält eine nicht zulässige Datenbankdatei.")


def prune_auto_backups():
    autos = sorted(
        (name for name in ws.os.listdir(ws.BACKUP_DIR) if name.startswith("auto_") and name.endswith(".json")),
        key=lambda name: ws.os.path.getmtime(ws.os.path.join(ws.BACKUP_DIR, name)),
        reverse=True,
    )
    for old in autos[ws.MAX_BACKUPS:]:
        try:
            ws.os.remove(ws.os.path.join(ws.BACKUP_DIR, old))
        except OSError:
            pass


def create_backup_file(guild, prefix: str = "") -> str:
    """Synchronous compatibility helper; new UI/automatic backups use the async version."""
    filename = f"{prefix}backup_{ws.now_de().strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
    ws.save_json(ws.os.path.join(ws.BACKUP_DIR, filename), ws.build_backup(guild))
    if prefix == "auto_":
        ws.prune_auto_backups()
    return filename


async def create_backup_file_async(guild, prefix: str = "") -> str:
    """Create a richer snapshot, including server icon bytes when Discord allows it."""
    icon_base64 = None
    icon = getattr(guild, "icon", None)
    if icon is not None:
        try:
            image_bytes = await asyncio.wait_for((icon.replace(format="png") if hasattr(icon, "replace") else icon).read(), timeout=10.0)
            if image_bytes and len(image_bytes) <= 8 * 1024 * 1024:
                icon_base64 = ws.base64.b64encode(image_bytes).decode("ascii")
        except Exception as exc:
            print(f"⚠️ Server-Icon konnte nicht gesichert werden ({type(exc).__name__}).")
    filename = f"{prefix}backup_{ws.now_de().strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
    # D-03: discord.py caches are not thread-safe – copy the structure in the loop, files in a thread.
    snapshot = ws.build_discord_structure(guild, icon_base64)
    await asyncio.to_thread(ws.add_panel_data, snapshot)
    path = ws.os.path.join(ws.BACKUP_DIR, filename)
    await asyncio.to_thread(ws.save_json, path, snapshot)
    for warning in snapshot.get("snapshot_warnings", []):
        print(f"⚠️ Backup-Hinweis: {warning}")
    if prefix == "auto_":
        await asyncio.to_thread(ws.prune_auto_backups)
    return filename


def _backup_channel_type(channel_data: dict) -> str:
    return str(channel_data.get("type") or "text").lower()



"""Backups roles routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

def _make_permission_overwrites(guild, entries, role_map, backup_guild_id: int, warnings: list[str]):
    overwrites = {}
    if not isinstance(entries, list):
        return overwrites
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            target_id = int(entry.get("id"))
            if entry.get("type") == "role":
                target = role_map.get(target_id)
                if target is None and target_id == backup_guild_id:
                    target = guild.default_role
                if target is None:
                    target = guild.get_role(target_id)
            elif entry.get("type") == "member":
                target = guild.get_member(target_id)
            else:
                continue
            if target is None:
                warnings.append(f"Überschreibung für nicht vorhandene Rolle/Mitglied {target_id} übersprungen.")
                continue
            allow = ws.discord.Permissions(int(entry.get("allow", 0)))
            deny = ws.discord.Permissions(int(entry.get("deny", 0)))
            overwrites[target] = ws.discord.PermissionOverwrite.from_pair(allow, deny)
        except (TypeError, ValueError):
            warnings.append("Ungültige Kanalberechtigung im Backup übersprungen.")
        except Exception as exc:
            warnings.append(f"Kanalberechtigung konnte nicht gelesen werden ({type(exc).__name__}).")
    return overwrites


async def _create_restored_channel(guild, source: dict, category, overwrites, warnings: list[str]):
    name = str(source.get("name") or "restored-channel")[:100]
    kind = ws._backup_channel_type(source)
    position = max(0, int(source.get("position", 0) or 0))
    reason = "Pulse Server-Backup wiederherstellen"

    if kind == "category":
        return await guild.create_category(
            name, overwrites=overwrites, position=position, reason=reason
        )

    if kind in ("voice", "stage_voice"):
        kwargs = {
            "category": category, "overwrites": overwrites, "position": position,
            "reason": reason,
        }
        if source.get("bitrate") is not None:
            kwargs["bitrate"] = max(8000, min(384000, int(source["bitrate"])))
        if source.get("user_limit") is not None:
            kwargs["user_limit"] = max(0, min(99, int(source["user_limit"])))
        if source.get("rtc_region") is not None:
            kwargs["rtc_region"] = str(source["rtc_region"])
        if source.get("nsfw") is not None:
            kwargs["nsfw"] = bool(source["nsfw"])
        if kind == "stage_voice" and hasattr(guild, "create_stage_channel"):
            # Stage APIs need a topic and don't accept the ordinary voice bitrate/user limit.
            stage_kwargs = {
                "topic": str(source.get("topic") or "Stage-Kanal wiederhergestellt")[:120],
                "category": category,
                "overwrites": overwrites,
                "position": position,
                "reason": reason,
            }
            try:
                return await guild.create_stage_channel(name, **stage_kwargs)
            except TypeError:
                # Compatibility fallback for older supported discord.py releases.
                warnings.append(f"Stage-Kanal {name}: API-Signatur nicht kompatibel, als Sprachkanal erstellt.")
        if kind == "stage_voice":
            warnings.append(f"Stage-Kanal {name}: API nicht verfügbar, als Sprachkanal erstellt.")
        return await guild.create_voice_channel(name, **kwargs)

    if kind in ("forum", "media") and hasattr(guild, "create_forum"):
        kwargs = {
            "category": category, "overwrites": overwrites, "position": position,
            "reason": reason, "nsfw": bool(source.get("nsfw", False)),
        }
        if source.get("topic") is not None:
            kwargs["topic"] = str(source["topic"])[:1024]
        if source.get("slowmode") is not None:
            kwargs["slowmode_delay"] = max(0, min(21600, int(source["slowmode"])))
        if source.get("default_auto_archive_duration") is not None:
            kwargs["default_auto_archive_duration"] = int(source["default_auto_archive_duration"])
        if source.get("default_thread_slowmode_delay") is not None:
            kwargs["default_thread_slowmode_delay"] = int(source["default_thread_slowmode_delay"])
        tags = []
        for tag in source.get("available_tags", [])[:20]:
            if not isinstance(tag, dict) or not tag.get("name"):
                continue
            emoji = None
            if tag.get("emoji_id"):
                try:
                    emoji = ws.discord.PartialEmoji(name=tag.get("emoji_name") or "emoji", id=int(tag["emoji_id"]))
                except (TypeError, ValueError):
                    emoji = None
            elif tag.get("emoji_name"):
                emoji = str(tag["emoji_name"])
            try:
                tags.append(ws.discord.ForumTag(name=str(tag["name"])[:20], moderated=bool(tag.get("moderated")), emoji=emoji))
            except (TypeError, ValueError):
                warnings.append(f"Forum-Tag in {name} wurde übersprungen.")
        if tags:
            kwargs["available_tags"] = tags
        if kind == "media":
            kwargs["media"] = True
        try:
            return await guild.create_forum(name, **kwargs)
        except TypeError:
            # Older discord.py builds may lack the media flag or advanced forum fields.
            kwargs.pop("media", None)
            kwargs.pop("available_tags", None)
            return await guild.create_forum(name, **kwargs)

    if kind == "news":
        creator = getattr(guild, "create_news_channel", None)
        kwargs = {
            "category": category, "overwrites": overwrites, "position": position,
            "reason": reason, "nsfw": bool(source.get("nsfw", False)),
        }
        if source.get("topic") is not None:
            kwargs["topic"] = str(source["topic"])[:1024]
        if source.get("slowmode") is not None:
            kwargs["slowmode_delay"] = max(0, min(21600, int(source["slowmode"])))
        if creator is not None:
            return await creator(name, **kwargs)
        warnings.append(f"Ankündigungskanal {name}: API nicht verfügbar, als Textkanal erstellt.")
        kind = "text"

    if kind in ("text", "news", "store"):
        kwargs = {
            "category": category, "overwrites": overwrites, "position": position,
            "reason": reason, "nsfw": bool(source.get("nsfw", False)),
        }
        if source.get("topic") is not None:
            kwargs["topic"] = str(source["topic"])[:1024]
        if source.get("slowmode") is not None:
            kwargs["slowmode_delay"] = max(0, min(21600, int(source["slowmode"])))
        if source.get("default_auto_archive_duration") is not None:
            kwargs["default_auto_archive_duration"] = int(source["default_auto_archive_duration"])
        if source.get("default_thread_slowmode_delay") is not None:
            kwargs["default_thread_slowmode_delay"] = int(source["default_thread_slowmode_delay"])
        return await guild.create_text_channel(name, **kwargs)

    warnings.append(f"Kanaltyp {kind} ({name}) wird von diesem Restore nicht automatisch angelegt.")
    return None


async def _edit_restored_channel(channel, source: dict, category, overwrites):
    """Apply only real differences, avoiding hundreds of no-op PATCH requests."""
    kwargs = {}
    desired_name = str(source.get("name") or channel.name)[:100]
    desired_position = max(0, int(source.get("position", 0) or 0))
    if channel.name != desired_name:
        kwargs["name"] = desired_name
    if int(getattr(channel, "position", 0) or 0) != desired_position:
        kwargs["position"] = desired_position
    if dict(getattr(channel, "overwrites", {}) or {}) != overwrites:
        kwargs["overwrites"] = overwrites

    if isinstance(channel, ws.discord.CategoryChannel):
        if kwargs:
            kwargs["reason"] = "Pulse Server-Backup wiederherstellen"
            await channel.edit(**kwargs)
        return channel

    desired_category_id = category.id if category else None
    if getattr(channel, "category_id", None) != desired_category_id:
        kwargs["category"] = category
    if hasattr(channel, "topic") and getattr(channel, "topic", None) != source.get("topic"):
        kwargs["topic"] = source.get("topic")
    if hasattr(channel, "nsfw") and bool(getattr(channel, "nsfw", False)) != bool(source.get("nsfw", False)):
        kwargs["nsfw"] = bool(source.get("nsfw", False))
    if hasattr(channel, "slowmode_delay") and source.get("slowmode") is not None:
        desired = max(0, min(21600, int(source["slowmode"])))
        if int(getattr(channel, "slowmode_delay", 0) or 0) != desired:
            kwargs["slowmode_delay"] = desired
    if hasattr(channel, "bitrate") and source.get("bitrate") is not None:
        desired = max(8000, min(384000, int(source["bitrate"])))
        if int(getattr(channel, "bitrate", 0) or 0) != desired:
            kwargs["bitrate"] = desired
    if hasattr(channel, "user_limit") and source.get("user_limit") is not None:
        desired = max(0, min(99, int(source["user_limit"])))
        if int(getattr(channel, "user_limit", 0) or 0) != desired:
            kwargs["user_limit"] = desired
    if hasattr(channel, "rtc_region") and getattr(channel, "rtc_region", None) != source.get("rtc_region"):
        kwargs["rtc_region"] = source.get("rtc_region")
    if hasattr(channel, "default_auto_archive_duration") and source.get("default_auto_archive_duration") is not None:
        desired = int(source["default_auto_archive_duration"])
        if int(getattr(channel, "default_auto_archive_duration", 0) or 0) != desired:
            kwargs["default_auto_archive_duration"] = desired
    if hasattr(channel, "default_thread_slowmode_delay") and source.get("default_thread_slowmode_delay") is not None:
        desired = int(source["default_thread_slowmode_delay"])
        if int(getattr(channel, "default_thread_slowmode_delay", 0) or 0) != desired:
            kwargs["default_thread_slowmode_delay"] = desired

    if hasattr(channel, "available_tags") and isinstance(source.get("available_tags"), list):
        desired_tags = []
        for tag in source.get("available_tags", [])[:20]:
            if not isinstance(tag, dict) or not tag.get("name"):
                continue
            emoji = None
            if tag.get("emoji_id"):
                try:
                    emoji = ws.discord.PartialEmoji(name=tag.get("emoji_name") or "emoji", id=int(tag["emoji_id"]))
                except (TypeError, ValueError):
                    emoji = None
            elif tag.get("emoji_name"):
                emoji = str(tag["emoji_name"])
            try:
                desired_tags.append(ws.discord.ForumTag(name=str(tag["name"])[:20], moderated=bool(tag.get("moderated")), emoji=emoji))
            except (TypeError, ValueError):
                continue
        current_tags = list(getattr(channel, "available_tags", []) or [])
        current_signature = [(tag.name, bool(tag.moderated), getattr(tag.emoji, "name", None), getattr(tag.emoji, "id", None)) for tag in current_tags]
        desired_signature = [(tag.name, bool(tag.moderated), getattr(tag.emoji, "name", None), getattr(tag.emoji, "id", None)) for tag in desired_tags]
        if current_signature != desired_signature:
            kwargs["available_tags"] = desired_tags

    if kwargs:
        kwargs["reason"] = "Pulse Server-Backup wiederherstellen"
        await channel.edit(**kwargs)
    return channel

async def restore_guild_structure(guild, backup: dict, exact_restore: bool = False) -> dict:
    """Restore roles, categories/channels, overwrites, server settings and known member assignments."""
    ws.validate_backup_document(backup, guild.id)
    backup_guild_id = int(backup["guild_id"])
    warnings: list[str] = []
    role_map = {backup_guild_id: guild.default_role}
    channel_map = {}
    restored_object_ids = set()
    restored_roles = 0
    restored_channels = 0
    restored_members = 0
    skipped_members = 0

    current_roles_by_id = {int(role.id): role for role in guild.roles}
    current_roles_by_name = {role.name: role for role in guild.roles}
    role_records = backup.get("roles", [])
    for source in role_records:
        old_id = int(source.get("id", 0) or 0)
        name = str(source.get("name") or "restored-role")[:100]
        role = current_roles_by_id.get(old_id) or current_roles_by_name.get(name)
        is_managed = bool(source.get("managed"))
        if role is None and is_managed:
            warnings.append(f"Verwaltete Discord-Rolle {name} kann nicht neu erstellt werden.")
            continue
        try:
            if role is None:
                role = await guild.create_role(
                    name=name,
                    colour=ws.discord.Colour(int(source.get("color", 0) or 0)),
                    permissions=ws.discord.Permissions(int(source.get("permissions", 0) or 0)),
                    hoist=bool(source.get("hoist", False)),
                    mentionable=bool(source.get("mentionable", False)),
                    reason="Pulse Server-Backup wiederherstellen",
                )
                restored_roles += 1
            elif not role.managed:
                desired = {
                    "name": name,
                    "colour": ws.discord.Colour(int(source.get("color", 0) or 0)),
                    "permissions": ws.discord.Permissions(int(source.get("permissions", 0) or 0)),
                    "hoist": bool(source.get("hoist", False)),
                    "mentionable": bool(source.get("mentionable", False)),
                }
                if (
                    role.name != desired["name"]
                    or role.color.value != desired["colour"].value
                    or role.permissions.value != desired["permissions"].value
                    or role.hoist != desired["hoist"]
                    or role.mentionable != desired["mentionable"]
                ):
                    await role.edit(reason="Pulse Server-Backup wiederherstellen", **desired)
                    restored_roles += 1
            role_map[old_id] = role
        except (ws.discord.Forbidden, ws.discord.HTTPException, ValueError, TypeError) as exc:
            if role is not None:
                role_map[old_id] = role
            warnings.append(f"Rolle {name} konnte nicht wiederhergestellt werden ({type(exc).__name__}).")

    try:
        positions = {}
        position_changed = False
        for source in role_records:
            role = role_map.get(int(source.get("id", 0) or 0))
            if role is not None and not role.managed and not role.is_default():
                desired_position = max(1, int(source.get("position", 1) or 1))
                positions[role] = desired_position
                if int(role.position) != desired_position:
                    position_changed = True
        if positions and position_changed:
            await guild.edit_role_positions(positions=positions, reason="Pulse Server-Backup wiederherstellen")
    except (ws.discord.Forbidden, ws.discord.HTTPException, ValueError, TypeError) as exc:
        warnings.append(f"Rollenreihenfolge konnte nicht vollständig wiederhergestellt werden ({type(exc).__name__}).")

    category_records = backup.get("categories", [])
    current_channels_by_id = {int(channel.id): channel for channel in guild.channels}
    current_categories_by_name = {channel.name: channel for channel in guild.categories}
    for source in category_records:
        old_id = int(source.get("id", 0) or 0)
        name = str(source.get("name") or "restored-category")[:100]
        category = current_channels_by_id.get(old_id)
        if not isinstance(category, ws.discord.CategoryChannel):
            possible = current_categories_by_name.get(name)
            category = possible if isinstance(possible, ws.discord.CategoryChannel) else None
        overwrites = ws._make_permission_overwrites(guild, source.get("overwrites", []), role_map, backup_guild_id, warnings)
        if category is not None:
            restored_object_ids.add(id(category))
            if old_id:
                channel_map[old_id] = category
        try:
            if category is None:
                category = await guild.create_category(
                    name, overwrites=overwrites,
                    position=max(0, int(source.get("position", 0) or 0)),
                    reason="Pulse Server-Backup wiederherstellen",
                )
                restored_channels += 1
            else:
                await ws._edit_restored_channel(category, source, None, overwrites)
            restored_object_ids.add(id(category))
            if old_id:
                channel_map[old_id] = category
        except (ws.discord.Forbidden, ws.discord.HTTPException, ValueError, TypeError) as exc:
            if category is not None:
                restored_object_ids.add(id(category))
                if old_id:
                    channel_map[old_id] = category
            warnings.append(f"Kategorie {name} konnte nicht wiederhergestellt werden ({type(exc).__name__}).")

    all_channel_records = []
    for category in category_records:
        parent_id = int(category.get("id", 0) or 0)
        for child in category.get("channels", []):
            if isinstance(child, dict):
                child_copy = dict(child)
                if not child_copy.get("category_id") and parent_id:
                    child_copy["category_id"] = parent_id
                child_copy["category_name"] = str(category.get("name") or "")
                all_channel_records.append(child_copy)
    all_channel_records.extend(backup.get("uncategorized_channels", []))

    for source in all_channel_records:
        if not isinstance(source, dict):
            continue
        old_id = int(source.get("id", 0) or 0)
        name = str(source.get("name") or "restored-channel")[:100]
        kind = ws._backup_channel_type(source)
        parent_id = int(source.get("category_id", 0) or 0)
        category = channel_map.get(parent_id)
        if category is None and parent_id:
            candidate = guild.get_channel(parent_id)
            category = candidate if isinstance(candidate, ws.discord.CategoryChannel) else None
        if category is None and source.get("category_name"):
            category = next(
                (item for item in guild.categories if item.name == str(source["category_name"])),
                None,
            )
        overwrites = ws._make_permission_overwrites(guild, source.get("overwrites", []), role_map, backup_guild_id, warnings)

        channel = guild.get_channel(old_id) if old_id else None
        expected_type = kind
        if isinstance(channel, ws.discord.CategoryChannel) or channel is not None and str(channel.type) != expected_type:
            channel = None
        if channel is None:
            channel = next(
                (
                    item for item in guild.channels
                    if not isinstance(item, ws.discord.CategoryChannel)
                    and item.name == name
                    and str(item.type) == expected_type
                    and (getattr(item, "category_id", None) or 0) == (category.id if category else 0)
                ),
                None,
            )
        if channel is not None:
            restored_object_ids.add(id(channel))
            if old_id:
                channel_map[old_id] = channel
        try:
            if channel is None:
                channel = await ws._create_restored_channel(guild, source, category, overwrites, warnings)
                if channel is not None:
                    restored_channels += 1
            else:
                await ws._edit_restored_channel(channel, source, category, overwrites)
                restored_channels += 1
            if channel is not None:
                restored_object_ids.add(id(channel))
                if old_id:
                    channel_map[old_id] = channel
        except (ws.discord.Forbidden, ws.discord.HTTPException, ValueError, TypeError) as exc:
            if channel is not None:
                restored_object_ids.add(id(channel))
                if old_id:
                    channel_map[old_id] = channel
            warnings.append(f"Kanal {name} konnte nicht wiederhergestellt werden ({type(exc).__name__}).")

    # Restore server properties only after the channels they refer to exist.
    settings = backup.get("guild_settings", {}) if isinstance(backup.get("guild_settings"), dict) else {}
    settings_kwargs = {}
    if settings.get("name") and guild.name != str(settings["name"])[:100]:
        settings_kwargs["name"] = str(settings["name"])[:100]
    if "description" in settings and settings.get("description") != getattr(guild, "description", None):
        settings_kwargs["description"] = settings.get("description")
    enum_fields = (
        ("verification_level", "verification_level", ws.discord.VerificationLevel),
        ("default_notifications", "default_notifications", ws.discord.NotificationLevel),
        ("explicit_content_filter", "explicit_content_filter", ws.discord.ContentFilter),
    )
    for source_key, target_key, enum_type in enum_fields:
        value = settings.get(source_key)
        if value is not None:
            try:
                current_value = ws._enum_int(getattr(guild, target_key, None))
                if current_value != int(value):
                    settings_kwargs[target_key] = enum_type(int(value))
            except (TypeError, ValueError):
                warnings.append(f"Servereinstellung {source_key} war ungültig und wurde übersprungen.")
    if settings.get("afk_timeout") is not None:
        try:
            if ws._enum_int(getattr(guild, "afk_timeout", None)) != int(settings["afk_timeout"]):
                settings_kwargs["afk_timeout"] = int(settings["afk_timeout"])
        except (TypeError, ValueError):
            pass
    if settings.get("premium_progress_bar_enabled") is not None:
        if bool(getattr(guild, "premium_progress_bar_enabled", False)) != bool(settings["premium_progress_bar_enabled"]):
            settings_kwargs["premium_progress_bar_enabled"] = bool(settings["premium_progress_bar_enabled"])
    if settings.get("preferred_locale"):
        try:
            restored_locale = ws.discord.Locale(str(settings["preferred_locale"]))
            if str(getattr(guild, "preferred_locale", "")) != str(restored_locale):
                settings_kwargs["preferred_locale"] = restored_locale
        except (TypeError, ValueError):
            warnings.append("Server-Sprache wurde nicht wiederhergestellt (unbekannte Discord-Locale).")

    for key, source_key in (
        ("system_channel", "system_channel_id"),
        ("rules_channel", "rules_channel_id"),
        ("public_updates_channel", "public_updates_channel_id"),
        ("afk_channel", "afk_channel_id"),
    ):
        if source_key not in settings:
            continue
        old_channel_id = settings.get(source_key)
        if old_channel_id is None:
            if getattr(guild, key, None) is not None:
                settings_kwargs[key] = None
            continue
        mapped = channel_map.get(int(old_channel_id))
        if mapped is None:
            mapped = guild.get_channel(int(old_channel_id))
        if mapped is not None and getattr(guild, key, None) != mapped:
            settings_kwargs[key] = mapped

    if settings_kwargs:
        try:
            await guild.edit(reason="Pulse Server-Backup wiederherstellen", **settings_kwargs)
        except (ws.discord.Forbidden, ws.discord.HTTPException, TypeError, ValueError) as exc:
            warnings.append(f"Servereinstellungen konnten nicht vollständig gesetzt werden ({type(exc).__name__}).")
            for key, value in settings_kwargs.items():
                try:
                    await guild.edit(reason="Pulse Server-Backup wiederherstellen", **{key: value})
                except (ws.discord.Forbidden, ws.discord.HTTPException, TypeError, ValueError):
                    warnings.append(f"Servereinstellung {key} konnte nicht wiederhergestellt werden.")

    icon_b64 = settings.get("icon_base64")
    stored_icon_key = settings.get("icon_key")
    current_icon_key = getattr(getattr(guild, "icon", None), "key", None)
    if isinstance(icon_b64, str) and icon_b64 and stored_icon_key != current_icon_key:
        try:
            icon_bytes = ws.base64.b64decode(icon_b64, validate=True)
            if 0 < len(icon_bytes) <= 8 * 1024 * 1024:
                await guild.edit(icon=icon_bytes, reason="Pulse Server-Backup wiederherstellen")
            else:
                warnings.append("Server-Icon im Backup überschreitet das erlaubte Größenlimit.")
        except (ValueError, TypeError, ws.discord.Forbidden, ws.discord.HTTPException) as exc:
            warnings.append(f"Server-Icon konnte nicht wiederhergestellt werden ({type(exc).__name__}).")
    elif "icon_base64" in settings and "icon_key" in settings and not icon_b64 and stored_icon_key is None and current_icon_key is not None:
        try:
            await guild.edit(icon=None, reason="Pulse Server-Backup wiederherstellen")
        except (TypeError, ws.discord.Forbidden, ws.discord.HTTPException) as exc:
            warnings.append(f"Server-Icon konnte nicht zurückgesetzt werden ({type(exc).__name__}).")

    mapped_channels = set(restored_object_ids)
    mapped_channels.update(id(channel) for channel in channel_map.values())
    mapped_roles = {id(role) for role in role_map.values()}
    if exact_restore:
        bot_member = guild.me
        bot_top = bot_member.top_role.position if bot_member else 0
        extra_channels = [
            channel for channel in guild.channels
            if id(channel) not in mapped_channels
        ]
        extra_channels.sort(key=lambda item: isinstance(item, ws.discord.CategoryChannel))
        for channel in extra_channels:
            try:
                await channel.delete(reason="Pulse exakte Server-Backup-Wiederherstellung")
            except (ws.discord.Forbidden, ws.discord.HTTPException):
                warnings.append(f"Zusätzlicher Kanal {channel.name} konnte nicht entfernt werden.")
        for role in list(guild.roles):
            if role.is_default() or role.managed or id(role) in mapped_roles:
                continue
            if bot_member and role.position >= bot_top:
                warnings.append(f"Zusätzliche Rolle {role.name} bleibt wegen der Bot-Rollenhierarchie erhalten.")
                continue
            try:
                await role.delete(reason="Pulse exakte Server-Backup-Wiederherstellung")
            except (ws.discord.Forbidden, ws.discord.HTTPException):
                warnings.append(f"Zusätzliche Rolle {role.name} konnte nicht entfernt werden.")

    member_records = backup.get("member_assignments", [])
    if isinstance(member_records, list):
        snapshot_role_objects = {role.id for key, role in role_map.items() if key != backup_guild_id}
        for source in member_records:
            try:
                member_id = int(source.get("id"))
                member = guild.get_member(member_id)
                if member is None:
                    skipped_members += 1
                    continue
                desired_roles = []
                for old_role_id in source.get("role_ids", []):
                    role = role_map.get(int(old_role_id))
                    if role is not None and not role.is_default() and not role.managed and role not in desired_roles:
                        desired_roles.append(role)
                for role in member.roles:
                    if role.is_default() or role in desired_roles:
                        continue
                    # Safe mode is additive for member roles; exact mode may reset
                    # assignable role assignments, but integration-managed roles remain.
                    if role.managed or not exact_restore:
                        desired_roles.append(role)
                current_role_ids = {role.id for role in member.roles if not role.is_default()}
                desired_role_ids = {role.id for role in desired_roles}
                desired_nick = source.get("nick")
                if current_role_ids == desired_role_ids and member.nick == desired_nick:
                    continue
                await member.edit(
                    roles=desired_roles,
                    nick=desired_nick,
                    reason="Pulse Server-Backup wiederherstellen",
                )
                restored_members += 1
            except (ws.discord.Forbidden, ws.discord.HTTPException, TypeError, ValueError) as exc:
                warnings.append(f"Mitgliedsrollen/-name konnten nicht wiederhergestellt werden ({type(exc).__name__}).")

    id_remap = {}
    for old_id, role in role_map.items():
        if role is not None:
            id_remap[str(int(old_id))] = int(role.id)
    for old_id, channel in channel_map.items():
        if channel is not None:
            id_remap[str(int(old_id))] = int(channel.id)

    return {
        "roles_changed": restored_roles,
        "channels_changed": restored_channels,
        "members_changed": restored_members,
        "members_skipped": skipped_members,
        "exact_restore": bool(exact_restore),
        "id_remap": id_remap,
        "warnings": warnings[:50],
        "warning_count": len(warnings),
    }


MAX_BACKUP_UPLOAD_BYTES = 50 * 1024 * 1024



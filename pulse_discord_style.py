"""Send, edit and recognise Pulse messages in Pulse's neutral Components V2 design.

Cogs keep building ordinary discord.Embed objects (business logic unchanged) and hand
them to these helpers:

* send_styled()   – new messages use a clean, bar-free Components V2 card.
* edit_styled()   – edits keep the *existing* message format (Discord cannot convert a
                    message between embed and Components V2), so old tickets/cases keep working.
* upsert_styled() – single status boards/panels: replaced exactly once after a style change.
* card_info() / same_content() – read title, footer and text from embeds *and* containers,
                    so duplicate detection and "nothing changed" checks keep working.
"""
from __future__ import annotations

import json

import discord
from discord import ui
from discord.utils import MISSING

from pulse_discord_icons import PulseEmbed, component_icon, decorate_label
from pulse_embed_design import branding, is_modern, layout_from_spec, layout_text_blocks, truncate

# --------------------------------------------------------------------------- conversion


def embed_to_spec(embed: discord.Embed) -> dict:
    """Plain spec (as used by layout_from_spec) from an existing embed – nothing is dropped."""
    title = embed.title or ""
    description = embed.description or ""
    author = getattr(embed.author, "name", None)
    if author:
        description = f"-# {author}\n{description}" if description else f"-# {author}"
    color = embed.colour.value if embed.colour is not None else 0x5B5CF0
    return {
        "color": color,
        "title": title,
        "title_url": embed.url if title else None,
        "icon_kind": getattr(embed, "icon_kind", None),
        "description": description,
        "fields": [(f.name or "\u200b", f.value or "–", bool(f.inline)) for f in embed.fields],
        "thumbnail_url": getattr(embed.thumbnail, "url", None) or "",
        "image_url": getattr(embed.image, "url", None) or "",
        "footer": getattr(embed.footer, "text", None) or "",
        "timestamp": embed.timestamp,
        "author_name": "",
        "author_icon_url": "",
    }


def view_rows(view) -> list[list]:
    """Group the items of a classic ui.View into action rows (5 buttons or 1 select per row)."""
    if view is None:
        return []
    rows: dict[int, list] = {}
    auto_row = 100
    for item in list(view.children):
        for component in (item, *getattr(item, "options", ())):
            emoji = getattr(component, "emoji", None)
            if emoji is not None and emoji.id is None:
                updated = component_icon(emoji.name)
                if updated != emoji.name:
                    component.emoji = updated
        is_select = not isinstance(item, ui.Button)
        row = item.row if item.row is not None else None
        if row is None:
            target = auto_row
            if is_select or len(rows.get(target, [])) >= 5 or any(not isinstance(i, ui.Button) for i in rows.get(target, [])):
                auto_row += 1
                target = auto_row
            rows.setdefault(target, []).append(item)
            if is_select:
                auto_row += 1
        else:
            rows.setdefault(row, []).append(item)
    return [items for _, items in sorted(rows.items()) if items][:5]


def layout_from_embed(embed: discord.Embed, *, content: str | None = "", view=None) -> ui.LayoutView:
    """Components V2 version of an embed message; buttons of `view` move into the container."""
    spec = embed_to_spec(embed)
    rows = view_rows(view)
    for items in rows:
        for item in items:
            # Items keep their original callbacks; detach them from the classic view first.
            item._view = None
            item._parent = None
    return layout_from_spec(spec, mention_line=truncate(content or "", 1000), action_rows=rows)


def layout_from_embeds(embeds) -> ui.LayoutView:
    """Combine up to ten existing embeds into one Components V2 message without changing their order."""
    items = list(embeds or ())
    if not 1 <= len(items) <= 10:
        raise ValueError("Eine Discord-Nachricht muss zwischen 1 und 10 Karten enthalten.")
    layout = ui.LayoutView(timeout=None)
    for embed in items:
        if not isinstance(embed, discord.Embed):
            raise TypeError("Alle Einträge müssen discord.Embed-Objekte sein.")
        single = layout_from_embed(embed)
        for child in list(single.children):
            # A component can belong to only one LayoutView. Detach the container before re-parenting it.
            child._view = None
            child._parent = None
            layout.add_item(child)
    return layout


def text_layout(text: str) -> ui.LayoutView:
    layout = ui.LayoutView(timeout=None)
    text = truncate(text, 3900)
    layout.add_item(ui.Container(ui.TextDisplay(decorate_label(text, room=3900 - len(text), limit=3900))))
    return layout


def is_v2(message) -> bool:
    flags = getattr(message, "flags", None)
    return bool(getattr(flags, "components_v2", False))


def _bar_free(embed: discord.Embed) -> discord.Embed:
    """Copy a classic embed without Discord's colored left rail."""
    clean = embed.copy() if isinstance(embed, PulseEmbed) else PulseEmbed.from_dict(embed.to_dict())
    clean.color = None
    return clean


def classic_batch(embeds) -> list[discord.Embed]:
    """Spend only the room available across all embeds in one Discord message."""
    room = max(0, 6000 - sum(map(len, embeds)))
    result = []
    for embed in embeds:
        if isinstance(embed, PulseEmbed):
            styled = discord.Embed.from_dict(embed.wire_dict(room=room))
            room -= len(styled) - len(embed)
        else:
            styled = embed
        result.append(styled)
    return result


# --------------------------------------------------------------------------- reading
def _component_texts(components) -> list[str]:
    texts = []
    for component in components or []:
        content = getattr(component, "content", None)
        if isinstance(content, str):
            texts.append(content)
        texts.extend(_component_texts(getattr(component, "children", None)))
        texts.extend(_component_texts(getattr(component, "components", None)))
    return texts


def _dict_texts(data) -> list[str]:
    texts = []
    if isinstance(data, dict):
        if data.get("type") == 10 and isinstance(data.get("content"), str):
            texts.append(data["content"])
        for value in data.values():
            if isinstance(value, (list, dict)):
                texts.extend(_dict_texts(value))
    elif isinstance(data, list):
        for value in data:
            texts.extend(_dict_texts(value))
    return texts


def _card_from_texts(texts: list[str]) -> dict:
    title = ""
    footer = ""
    for text in texts:
        for line in text.splitlines():
            if not title and (line.startswith("## ") or line.startswith("### ")):
                title = line[3 if line.startswith("## ") else 4:].strip()
    if texts and texts[-1].startswith("-# "):
        footer = texts[-1][3:].split(" · <t:", 1)[0].strip()
    return {"title": title, "footer": footer, "text": "\n".join(texts)}


def message_texts(message) -> list[str]:
    """All visible text of a Components V2 message (used for transcripts and recognition)."""
    return _component_texts(getattr(message, "components", None))


def card_info(message) -> dict | None:
    """{'title','footer','text'} for a classic embed message or a modern container message."""
    if message is None:
        return None
    if getattr(message, "embeds", None):
        embed = message.embeds[0]
        return {"title": embed.title or "", "footer": getattr(embed.footer, "text", None) or "",
                "text": json.dumps(embed.to_dict(), sort_keys=True, default=str)}
    if is_v2(message):
        return _card_from_texts(message_texts(message))
    return None


def same_content(message, embed: discord.Embed) -> bool:
    """True if `message` already shows exactly this embed in its own format (skip the edit)."""
    if message is None:
        return False
    if getattr(message, "embeds", None) and not is_v2(message):
        return message.embeds[0].to_dict() == _bar_free(embed).to_dict()
    if is_v2(message):
        wanted = _dict_texts(layout_from_embed(embed).to_components())
        return message_texts(message) == wanted
    return False


# --------------------------------------------------------------------------- sending
async def send_styled(destination, *, content: str | None = None, embed: discord.Embed | None = None,
                      view=None, files=None, file=None, allowed_mentions=None, modern: bool | None = None,
                      layout=None, **kwargs):
    """Send an embed message in the configured style. Without an embed, nothing changes.

    layout: a ready-made LayoutView for messages with their own modern design (ticket panels).
    """
    use_modern = is_modern() if modern is None else modern
    extra = dict(kwargs)
    if files is not None:
        extra["files"] = files
    if file is not None:
        extra["file"] = file
    if allowed_mentions is not None:
        extra["allowed_mentions"] = allowed_mentions
    if embed is None or not use_modern:
        if content is not None:
            extra["content"] = content
        if embed is not None:
            extra["embed"] = _bar_free(embed)
        if view is not None:
            extra["view"] = view
        return await destination.send(**extra)
    if allowed_mentions is None:
        # Mentions inside an embed never pinged; in a container they would. Only allow what the
        # former plain-text content pinged, never the embed text.
        extra["allowed_mentions"] = mentions_from_content(content)
    return await destination.send(view=layout or layout_from_embed(embed, content=content, view=view), **extra)


async def send_styled_many(destination, *, embeds, allowed_mentions=None, modern: bool | None = None):
    """Send up to ten embeds as one batch, using one modern container per card when enabled.

    Classic mode keeps Discord's original multi-embed payload. Modern mode preserves the
    same message count, card order and explicit AllowedMentions policy.
    """
    items = list(embeds or ())
    if not items:
        return None
    if len(items) > 10:
        raise ValueError("Discord erlaubt höchstens 10 Embeds pro Nachricht.")
    if any(not isinstance(embed, discord.Embed) for embed in items):
        raise TypeError("Alle Einträge müssen discord.Embed-Objekte sein.")
    use_modern = is_modern() if modern is None else modern
    mentions = allowed_mentions if allowed_mentions is not None else discord.AllowedMentions.none()

    async def send_classic():
        return await destination.send(embeds=classic_batch([_bar_free(embed) for embed in items]),
                                      allowed_mentions=mentions)

    if not use_modern:
        return await send_classic()
    raw_text_chars = 0
    for embed in items:
        spec = embed_to_spec(embed)
        blocks = layout_text_blocks(spec, heading="##")
        title = spec.get("title") or ""
        body = str(spec.get("description") or "")
        fields = sum(
            len(f"**{name}**\n{value}")
            for name, value, _inline in spec.get("fields", [])
        )
        footer = str(spec.get("footer") or "")
        if footer or spec.get("timestamp"):
            # Reserve enough room for the rendered timestamp and Markdown separators.
            footer += " " * (40 if spec.get("timestamp") else 3)
        raw_size = len(title) + len(spec.get("title_url") or "") + len(body) + fields + len(footer) + 12
        rendered_size = len(blocks["main"]) + sum(map(len, blocks["fields"])) + len(blocks["footer"])
        raw_text_chars += max(raw_size, rendered_size)
    if raw_text_chars > 4000:
        # Check the untruncated source: layout_text_blocks() intentionally truncates descriptions.
        return await send_classic()
    try:
        layout = layout_from_embeds(items)
        # Keep a generous guard for Discord's message-wide component budget.
        if sum(1 for _ in layout.walk_children()) > 40:
            return await send_classic()
    except ValueError:
        # A modern component tree that exceeds a platform limit falls back without dropping cards.
        return await send_classic()
    return await destination.send(view=layout, allowed_mentions=mentions)


def mentions_from_content(content: str | None) -> discord.AllowedMentions:
    import re
    text = str(content or "")
    users = [discord.Object(id=int(x)) for x in re.findall(r"<@!?(\d{15,22})>", text)]
    roles = [discord.Object(id=int(x)) for x in re.findall(r"<@&(\d{15,22})>", text)]
    return discord.AllowedMentions(everyone=False, users=users or False, roles=roles or False, replied_user=False)


async def edit_styled(message, *, embed=MISSING, content=MISSING, view=MISSING, allowed_mentions=None, layout=None,
                      **kwargs):
    """Edit keeping the message's own format (embed stays embed, container stays container).

    Arguments that are not passed stay unchanged on classic messages. A container is always
    rebuilt completely, so callers pass `view` whenever the message carries buttons.
    """
    extra = dict(kwargs)
    if allowed_mentions is not None:
        extra["allowed_mentions"] = allowed_mentions
    if is_v2(message):
        extra.setdefault("allowed_mentions", discord.AllowedMentions.none())
        text = content if isinstance(content, str) else ""
        rows_view = view if view not in (MISSING, None) else None
        if layout is not None:
            pass
        elif isinstance(embed, discord.Embed):
            layout = layout_from_embed(embed, content=text, view=rows_view)
        else:
            layout = text_layout(text or "–")
        return await message.edit(view=layout, **extra)
    if isinstance(embed, discord.Embed):
        embed = _bar_free(embed)
    return await message.edit(content=content, embed=embed, view=view, **extra)


async def upsert_styled(channel, message, *, embed: discord.Embed, view=MISSING, allowed_mentions=None, content=MISSING,
                        layout=None):
    """Edit the board/panel in place, or replace it exactly once when the style changed."""
    if message is not None and is_v2(message) != is_modern():
        try:
            await message.delete()
        except discord.NotFound:
            pass
        message = None
    if message is None:
        return await send_styled(channel, content=None if content is MISSING else content, embed=embed,
                                 view=None if view is MISSING else view, allowed_mentions=allowed_mentions,
                                 layout=layout)
    await edit_styled(message, embed=embed, content=content, view=view, allowed_mentions=allowed_mentions, layout=layout)
    return message


async def respond_edit_styled(interaction, *, text: str, view=None):
    """interaction.response.edit_message for a plain confirmation, matching the message format."""
    if is_v2(getattr(interaction, "message", None)):
        await interaction.response.edit_message(view=text_layout(text))
    else:
        await interaction.response.edit_message(content=text, view=view)


def current_style() -> str:
    return branding().get("style", "modern")

"""Discord entry points for the Ingame duty workflows."""
from __future__ import annotations

from dataclasses import dataclass

import discord

import pulse_ids
import pulse_ingame_operations as ops
from pulse_discord_style import send_styled
from pulse_embed_design import make_embed
from pulse_team_roles import canonical_team_role_name


@dataclass
class Duty:
    state: dict
    segments: dict[int, str]
    entitled: set[int]
    trainees: set[int]
    blocked: set[int]
    role: discord.Role
    channel: discord.TextChannel


async def reply(interaction, text: str):
    method = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
    await method(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def _channel_problem(guild, channel, role):
    if not isinstance(channel, discord.TextChannel) or channel.permissions_for(guild.default_role).view_channel:
        return "Wähle einen privaten Textkanal, den @everyone nicht sehen kann."
    if not channel.permissions_for(role).view_channel:
        return "Die Rolle mit Ingame-Rechten muss den Anfragenkanal sehen können."
    me = guild.me
    if not me:
        return "Pulse ist auf dem Discord-Server noch nicht verfügbar."
    permissions = channel.permissions_for(me)
    if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
        return "Pulse braucht im Anfragenkanal Sicht-, Schreib- und Embed-Rechte."
    if not role.mentionable and not permissions.mention_everyone:
        return "Pulse muss die Ingame-Rolle im privaten Anfragenkanal erwähnen können."
    return ""


def configure_for(guild, member, role, channel):
    import webserver as ws

    if guild is None or guild.id != ws.GUILD_ID or not member or not member.guild_permissions.administrator:
        raise ops.OperationDenied("Nur Administratoren des Pulse-Teamservers können Ingame einrichten.")
    if role is None or role.is_default() or role.managed:
        raise ops.OperationError("Wähle die Discord-Rolle, die tatsächliche Ingame-Rechte kennzeichnet.")
    problem = _channel_problem(guild, channel, role)
    if problem:
        raise ops.OperationError(problem)
    state = ops.load(guild.id)
    state["config"] = {"role_id": role.id, "channel_id": channel.id}
    ops.save(guild.id, state)
    return f"Ingame eingerichtet · {role.name} · #{channel.name}"


async def configure(interaction, role, channel):
    await reply(interaction, configure_for(interaction.guild, interaction.user, role, channel))


def duty_for(guild, member, *, shifts=None, ws_config=None) -> Duty:
    import webserver as ws
    from cogs.dienst import may_use_duty

    if guild is None or guild.id != ws.GUILD_ID or not member or not may_use_duty(guild, member.id):
        raise ops.OperationDenied("Diese Funktion ist für Teammitglieder des Pulse-Teamservers.")
    state = ops.load(guild.id)
    config = state["config"]
    ws_config = ws.load_config() if ws_config is None else ws_config
    role = guild.get_role(ws.resolve_backup_role_id(config.get("role_id", 0), ws_config))
    channel = guild.get_channel(config.get("channel_id", 0))
    if role is None or channel is None:
        raise ops.OperationError("Ingame ist noch nicht eingerichtet. Ein Admin kann /dienst ingame-einrichten verwenden.")
    team_ids = set(map(int, ws_config.get("team_role_ids", [])))
    if not member.guild_permissions.administrator and not any(r.id in team_ids for r in member.roles):
        raise ops.OperationDenied("Du brauchst eine konfigurierte Team-Rangrolle.")
    lock_ids = {pulse_ids.WARN_IC_LOCK_ROLE_ID, ws.resolve_backup_role_id(pulse_ids.WARN_IC_LOCK_ROLE_ID, ws_config)}
    member_ids, entitled, trainees, blocked = set(), set(), set(), set()
    if shifts is None:
        shifts = ws.load_shift_state().get("active_shifts", {})
    for user_id in shifts:
        member = guild.get_member(int(user_id)) if str(user_id).isdigit() else None
        if not member or member.bot:
            continue
        member_roles = {r.id for r in member.roles}
        if not member_roles & team_ids:
            continue
        member_ids.add(member.id)
        if member_roles & lock_ids:
            blocked.add(member.id)
        elif role.id in member_roles:
            entitled.add(member.id)
        if any(r.id in team_ids and canonical_team_role_name(r.name) == "Test Supporter" for r in member.roles):
            trainees.add(member.id)
    return Duty(state, ops.duty_segments(shifts, member_ids), entitled, trainees, blocked, role, channel)


def _duty(interaction) -> Duty:
    return duty_for(interaction.guild, interaction.user)


def nametag_for(client, guild, member):
    from cogs.roblox_team_roster import notruf_hamburg_commands

    roster = client.get_cog("RobloxTeamRosterCog") if client else None
    if roster:
        entry = roster.get_entry(guild.id, member.id)
        rank = roster.team_role_for(member)
        if entry and rank:
            try:
                command, _ = notruf_hamburg_commands(
                    entry.get("roblox_username"), member.display_name, rank.name, in_character=True,
                )
            except ValueError:
                return None
            return command
    return None


async def status(interaction, in_character):
    duty = _duty(interaction)
    change_status_for(interaction.guild, interaction.user, duty, in_character)
    if not in_character:
        return await reply(interaction, "Du bist jetzt **OOC**.")
    command = nametag_for(interaction.client, interaction.guild, interaction.user)
    detail = f"**IC-Nametag für Roblox**\n```\n{command}\n```" if command else "Hinterlege einen gültigen Roblox-Namen in der Teamliste, um deinen Nametag zu sehen."
    await reply(interaction, f"Du bist jetzt **IC**.\n{detail}")


def change_status_for(guild, member, duty, in_character):
    ops.change_status(duty.state, member.id, in_character, duty.segments, duty.entitled, duty.blocked)
    ops.save(guild.id, duty.state)


async def overview(interaction, page):
    duty = _duty(interaction)
    ic = ops.active_ic(duty.state, duty.segments, duty.blocked)
    ooc = duty.segments.keys() - ic
    eligible_ooc = len(ooc & duty.entitled)
    ic_ids, ooc_ids = sorted(ic), sorted(ooc)
    crews = sorted(ops.active_crews(duty.state, duty.segments, duty.entitled, duty.trainees).values(),
                   key=lambda crew: crew["name"].casefold())
    page_size = 12
    last = max(1, (max(len(ic_ids), len(ooc_ids), len(crews)) + page_size - 1) // page_size)
    if page > last:
        raise ops.OperationError(f"Die Einsatzlage hat {last} Seite(n).")
    start = (page - 1) * page_size

    def people(ids):
        return "\n".join(f"<@{uid}>" + (" · Ingame-Rechte" if uid in duty.entitled else "")
                         for uid in ids[start:start + page_size]) or "–"

    fleet = "\n".join(
        f"**{discord.utils.escape_markdown(crew['name'])}** · <@{crew['lead']}> + <@{crew['trainee']}>"
        for crew in crews[start:start + page_size]
    ) or "–"
    embed = make_embed("info", title="Ingame-Einsatzlage",
                       description=f"OOC mit Ingame-Rechten **{eligible_ooc}** · Mindestbesetzung **{ops.MIN_OOC}**",
                       fields=[(f"IC · {len(ic)}", people(ic_ids), True), (f"OOC · {len(ooc)}", people(ooc_ids), True),
                               (f"Fahrzeugbesatzungen · {len(crews)}", fleet, False)],
                       footer=f"Seite {page}/{last}")
    await interaction.response.send_message(embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def can_dispatch(member, duty):
    return member.id in duty.entitled or member.guild_permissions.administrator


def vehicle_for(guild, member, duty, name, lead_id=None, trainee_id=None):
    if not can_dispatch(member, duty):
        raise ops.OperationDenied("Fahrzeuge können Teammitglieder mit Ingame-Rechten im Dienst oder Admins zuweisen.")
    if lead_id is not None and trainee_id is not None:
        ops.assign_vehicle(duty.state, name, lead_id, trainee_id, duty.segments, duty.entitled, duty.trainees)
        result = "Die Fahrzeugbesatzung wurde eingetragen."
    else:
        key = " ".join(name.split()).casefold()
        if duty.state["crews"].pop(key, None) is None:
            raise ops.OperationError("Diese Fahrzeugkennung ist nicht zugeteilt.")
        result = "Das Fahrzeug ist wieder frei."
    ops.save(guild.id, duty.state)
    return result


async def vehicle(interaction, name, lead=None, trainee=None):
    duty = _duty(interaction)
    result = vehicle_for(interaction.guild, interaction.user, duty, name,
                         lead.id if lead else None, trainee.id if trainee else None)
    await reply(interaction, result)


async def request_support(interaction, summary):
    await interaction.response.defer(ephemeral=True)
    duty = _duty(interaction)
    _, result = await submit_request(interaction.guild, interaction.user, duty, summary)
    await reply(interaction, result)


async def submit_request(guild, member, duty, summary):
    problem = _channel_problem(guild, duty.channel, duty.role)
    if problem:
        raise ops.OperationError(problem)
    key = ops.create_request(duty.state, member.id, summary)
    ops.save(guild.id, duty.state)
    summary = discord.utils.escape_markdown(summary.strip())
    embed = make_embed("info", title=f"Ingame-Anfrage {key}", description=summary,
                       fields=[("Angefragt von", member.mention, False),
                               ("Übernehmen", f"`/dienst anfrage-annehmen id:{key}`", False)])
    try:
        await send_styled(duty.channel, content=duty.role.mention, embed=embed,
                          allowed_mentions=discord.AllowedMentions(roles=[duty.role], users=False, everyone=False))
    except discord.HTTPException:
        return False, f"Anfrage {key} gespeichert. Discord konnte den Ping nicht senden."
    return True, f"Anfrage {key} gespeichert und die zuständige Rolle benachrichtigt."


def visible_requests(actor, duty):
    authorized = duty.role in actor.roles or actor.guild_permissions.administrator
    return [(key, item) for key, item in reversed(duty.state["requests"].items())
            if authorized or item["author"] == actor.id]


async def requests(interaction, page):
    duty = _duty(interaction)
    actor = interaction.user
    rows = visible_requests(actor, duty)
    size = 6
    last = max(1, (len(rows) + size - 1) // size)
    if page > last:
        raise ops.OperationError(f"Die Anfragenliste hat {last} Seite(n).")
    fields = []
    for key, item in rows[(page - 1) * size:page * size]:
        marker = {"open": "Offen", "claimed": "Übernommen", "closed": "Abgeschlossen"}[item["status"]]
        text = f"<@{item['author']}> · {discord.utils.escape_markdown(item['summary'][:220])}"
        if "assignee" in item:
            text += f"\nZuständig: <@{item['assignee']}>"
        if "result" in item:
            text += "\n" + discord.utils.escape_markdown(item["result"][:160])
        fields.append((f"{key} · {marker}", text, False))
    embed = make_embed("info", title="Ingame-Anfragen", description="" if rows else "Keine Anfragen.",
                       fields=fields, footer=f"Seite {page}/{last}")
    await interaction.response.send_message(embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def request_action_for(guild, actor, duty, key, note=None):
    if duty.role not in actor.roles:
        raise ops.OperationDenied("Du brauchst Ingame-Rechte, um Anfragen zu bearbeiten.")
    if note is None:
        ic = ops.active_ic(duty.state, duty.segments, duty.blocked)
        if actor.id not in duty.entitled or actor.id not in duty.segments or actor.id in ic:
            raise ops.OperationError("Eine Anfrage kann nur im laufenden OOC-Dienst übernommen werden.")
    ops.change_request(duty.state, key, actor.id, close=note is not None, note=note or "")
    ops.save(guild.id, duty.state)
    return "Die Anfrage wurde übernommen." if note is None else "Die Anfrage wurde abgeschlossen."


async def request_action(interaction, key, note=None):
    result = request_action_for(interaction.guild, interaction.user, _duty(interaction), key, note)
    await reply(interaction, result)


def release_request_for(guild, actor, duty, key):
    ops.release_request(duty.state, key, actor.id, administrator=actor.guild_permissions.administrator)
    ops.save(guild.id, duty.state)
    return "Die Anfrage ist wieder offen."


async def release_request(interaction, key):
    duty = _duty(interaction)
    await reply(interaction, release_request_for(interaction.guild, interaction.user, duty, key))

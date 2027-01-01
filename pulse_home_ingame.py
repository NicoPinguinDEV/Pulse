"""Compact Ingame controls on Mein Pulse, backed by the Discord duty services."""
from __future__ import annotations

import discord

import pulse_ingame_discord as ingame
import pulse_ingame_operations as ops


RETURN_TO = "/me#me-ingame"
PANELS = frozenset({"team", "requests", "vehicles", "setup", "ranks"})

INGAME_HEAD = """
<style>
.me-ingame .pulse-card-b { display:grid; gap:14px; }
.me-ingame-controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.me-ingame-panel { border-top:1px solid var(--border); }
.me-ingame-panel summary { cursor:pointer; padding:12px 0; font-weight:650; }
.me-ingame-content { display:grid; gap:12px; padding:0 0 12px; }
.me-ingame-form { display:grid; gap:8px; }
.me-ingame-fields { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr)); gap:8px; }
.me-ingame-fields label { display:grid; gap:5px; font-size:13px; }
.me-ingame-form :is(select,input,textarea) { width:100%; min-width:0; }
.me-ingame-form textarea { resize:vertical; }
.me-ingame-form button { justify-self:start; }
.me-ingame button:disabled { opacity:.55; cursor:not-allowed; }
.me-ingame-list { max-height:24rem; overflow:auto; overflow-wrap:anywhere; }
.me-ingame-nametag { display:block; white-space:pre-wrap; overflow-wrap:anywhere; padding:8px; background:var(--surface2); border-radius:8px; }
.me-ingame-facts { color:var(--muted); font-size:13px; }
</style>
"""


def _form(action, content, panel="", extra=""):
    return (
        '<form action="/me/ingame" method="post" class="me-ingame-form">'
        f'<input type="hidden" name="action" value="{action}"><input type="hidden" name="panel" value="{panel}">'
        f'{extra}{content}</form>'
    )


def _button(text, primary=False, disabled=False):
    return (f'<button type="submit" class="pulse-btn{" primary" if primary else " ghost"}"'
            f'{" disabled" if disabled else ""}>{text}</button>')


def _section(name, title, body, panel):
    return (f'<details class="me-ingame-panel"{" open" if panel == name else ""}>'
            f'<summary>{title}</summary><div class="me-ingame-content">{body}</div></details>')


def _select(name, label, values, esc, selected=None):
    options = '<option value="">Bitte auswählen</option>' + "".join(
        f'<option value="{int(item_id)}"{" selected" if item_id == selected else ""}>{esc(text)}</option>'
        for item_id, text in values
    )
    return f'<label>{label}<select name="{name}" class="pulse-input" required>{options}</select></label>'


def _member_name(guild, member_id):
    member = guild.get_member(member_id)
    return member.display_name if member else f"Mitglied {member_id}"


def _setup(ctx, selected_panel, esc):
    guild = ctx.guild
    state = ops.load(guild.id)["config"]
    roles = [(r.id, r.name) for r in reversed(guild.roles) if not r.is_default() and not r.managed]
    channels = [(c.id, f"#{c.name}") for c in guild.text_channels
                if isinstance(c, discord.TextChannel) and not c.permissions_for(guild.default_role).view_channel]
    form = _form("setup", '<div class="me-ingame-fields">'
                 + _select("role_id", "Rolle mit Ingame-Rechten", roles, esc, state.get("role_id"))
                 + _select("channel_id", "Privater Anfragenkanal", channels, esc, state.get("channel_id"))
                 + '</div>' + _button("Einrichtung speichern", True), "setup")
    return _section("setup", "Einrichtung", form, selected_panel)


def _ranks(ctx, selected_panel, esc, ws):
    if not (ctx.perms.get("can_promote") or ctx.perms.get("is_admin")):
        return ""
    guild = ctx.guild
    rank_ids = ws.ordered_team_role_ids(guild, ctx.config.get("team_role_ids", []))
    own_rank = ws.team_rank(ctx.member, rank_ids, guild)
    targets = []
    for member in guild.members:
        if member.bot or member.id in {ctx.member.id, guild.owner_id}:
            continue
        rank = ws.team_rank(member, rank_ids, guild)
        if rank >= 0 and (ctx.perms.get("is_admin") or rank < own_rank):
            targets.append((member.id, member.display_name))
    if not targets:
        return ""
    form = (
        '<form action="/action" method="post" class="me-ingame-form">'
        '<input type="hidden" name="return_to" value="/me">'
        '<div class="me-ingame-fields">'
        + _select("user_id", "Teammitglied", sorted(targets, key=lambda row: row[1].casefold()), esc)
        + '<label>Änderung<select class="pulse-input" name="action" required>'
          '<option value="promote">Befördern</option><option value="demote">Degradieren</option></select></label>'
          '<label>Probezeit bei Beförderung<select class="pulse-input" name="probation_days">'
          '<option value="3">3 Tage</option><option value="7">7 Tage</option></select></label></div>'
          '<label>Begründung<input class="pulse-input" name="action_reason" maxlength="500" required></label>'
        + _button("Rang ändern") + '</form>'
    )
    return _section("ranks", "Rangwechsel", form, selected_panel)


def _vehicles(guild, member, duty, selected_panel, esc):
    crews = sorted(ops.active_crews(duty.state, duty.segments, duty.entitled, duty.trainees).values(),
                   key=lambda row: row["name"].casefold())
    can_dispatch = ingame.can_dispatch(member, duty)
    rows = []
    for crew in crews:
        name = esc(crew["name"])
        lead = esc(_member_name(guild, crew["lead"]))
        trainee = esc(_member_name(guild, crew["trainee"]))
        release = (_form("vehicle_release", _button("Freigeben"), "vehicles",
                         f'<input type="hidden" name="name" value="{name}">') if can_dispatch else "")
        rows.append(f'<div class="pulse-row"><div class="pulse-row-main"><strong>{name}</strong>'
                    f'<div class="pulse-row-meta">{lead} · {trainee}</div></div>{release}</div>')
    body = '<div class="me-ingame-list">' + ("".join(rows) or "Aktuell sind keine Fahrzeuge besetzt.") + '</div>'
    if can_dispatch:
        leads = [(uid, _member_name(guild, uid)) for uid in sorted(duty.entitled & duty.segments.keys())]
        trainees = [(uid, _member_name(guild, uid)) for uid in sorted(duty.trainees & duty.segments.keys())]
        if leads and trainees:
            fields = ('<div class="me-ingame-fields">'
                      '<label>Fahrzeugkennung<input class="pulse-input" name="name" maxlength="40" required></label>'
                      + _select("lead_id", "Person mit Ingame-Rechten", leads, esc)
                      + _select("trainee_id", "Test-Supporter", trainees, esc) + '</div>')
            body += _form("vehicle_assign", fields + _button("Besatzung zuweisen", True), "vehicles")
        else:
            body += '<p class="me-ingame-facts">Eine Besatzung braucht beide Rollen in einer laufenden Schicht.</p>'
    return _section("vehicles", f"Fahrzeuge · {len(crews)}", body, selected_panel)


def _requests(guild, member, duty, selected_panel, page, esc):
    requests = ingame.visible_requests(member, duty)
    requests.sort(key=lambda pair: pair[1]["status"] == "closed")
    ic = ops.active_ic(duty.state, duty.segments, duty.blocked)
    can_claim = member.id in duty.entitled & duty.segments.keys() and member.id not in ic
    size = 8
    last = max(1, (len(requests) + size - 1) // size)
    page = max(1, min(last, page))
    labels = {"open": "Offen", "claimed": "Übernommen", "closed": "Abgeschlossen"}
    rows = []
    for key, item in requests[(page - 1) * size:page * size]:
        state = item["status"]
        assignee = item.get("assignee")
        hidden = f'<input type="hidden" name="key" value="{esc(key)}">'
        details = f'<div class="pulse-row-meta">{esc(_member_name(guild, item["author"]))} · {esc(key)}</div>'
        if assignee:
            details += f'<div class="pulse-row-meta">Zuständig: {esc(_member_name(guild, assignee))}</div>'
        if item.get("result"):
            details += f'<p>{esc(item["result"])}</p>'
        if state == "open" and can_claim:
            details += _form("claim", _button("Übernehmen"), "requests", hidden)
        if state == "claimed" and assignee == member.id and duty.role in member.roles:
            details += _form("close", '<label>Ergebnis<input class="pulse-input" name="note" maxlength="500" required></label>'
                             + _button("Abschließen"), "requests", hidden)
        if state == "claimed" and (assignee == member.id or member.guild_permissions.administrator):
            details += _form("release", _button("Wieder freigeben"), "requests", hidden)
        rows.append(f'<div class="pulse-row"><div class="pulse-row-main"><strong>{labels[state]}</strong>'
                    f'<p>{esc(item["summary"])}</p>{details}</div></div>')
    pager = ""
    if last > 1:
        links = [f'<a class="pulse-btn ghost" href="/me?ingame=requests&amp;ingame_page={n}#me-ingame">{label}</a>'
                 for n, label in ((page - 1, "Zurück"), (page + 1, "Weiter")) if 1 <= n <= last]
        pager = f'<nav class="me-ingame-controls" aria-label="Anfragenseiten">Seite {page}/{last} {"".join(links)}</nav>'
    create = _form("request", '<label for="me-ingame-request">Neue Ingame-Anfrage</label>'
                   '<textarea class="pulse-input" id="me-ingame-request" name="summary" rows="2" maxlength="500" required></textarea>'
                   + _button("Anfrage senden", True), "requests")
    body = create + '<div class="me-ingame-list">' + ("".join(rows) or "Keine Anfragen.") + '</div>' + pager
    return _section("requests", f"Anfragen · {sum(row['status'] != 'closed' for _, row in requests)} offen", body, selected_panel)


def render(ctx, active_shifts, bot, ws, selected_panel="", page=1):
    guild, member = ctx.guild, ctx.member
    if guild is None or guild.id != ws.GUILD_ID or member is None:
        return ""
    setup = ""
    is_admin = member.guild_permissions.administrator
    ranks = _ranks(ctx, selected_panel, ws.esc, ws)
    try:
        if is_admin:
            setup = _setup(ctx, selected_panel, ws.esc)
        duty = ingame.duty_for(guild, member, shifts=active_shifts, ws_config=ctx.config)
    except ops.OperationError:
        if not setup and not ranks:
            return ""
        content = ('<p class="me-ingame-facts">Lege die Ingame-Rolle und den Anfragenkanal fest.</p>'
                   if setup else "") + ranks + setup
    else:
        ic = ops.active_ic(duty.state, duty.segments, duty.blocked)
        ooc = duty.segments.keys() - ic
        ooc_available = len(ooc & duty.entitled)
        current = "IC" if member.id in ic else "OOC" if member.id in ooc else "Außer Dienst"
        controls = f'<div class="me-ingame-controls"><strong>{current}</strong>'
        if member.id in duty.segments:
            if member.id in ic:
                controls += _form("ooc", _button("Zu OOC wechseln", True))
            else:
                controls += _form("ic", _button("Zu IC wechseln", True,
                                                ooc_available <= ops.MIN_OOC or member.id in duty.blocked))
        controls += '</div>'
        nametag = ingame.nametag_for(bot, guild, member) if member.id in ic else None
        roster = ""
        for label, ids in (("IC", ic), ("OOC", ooc)):
            names = ", ".join(ws.esc(_member_name(guild, uid)) for uid in sorted(ids)) or "–"
            roster += f'<div><strong>{label} · {len(ids)}</strong><p>{names}</p></div>'
        content = (
            controls + f'<p class="me-ingame-facts">OOC mit Ingame-Rechten: {ooc_available} · Mindestbesetzung: {ops.MIN_OOC}</p>'
            + (f'<div><small>IC-Nametag für Roblox</small><code class="me-ingame-nametag">{ws.esc(nametag)}</code></div>'
               if nametag else '<p class="me-ingame-facts">Hinterlege einen gültigen Roblox-Namen in der Teamliste.</p>'
               if member.id in ic else "")
            + _section("team", "Einsatzlage", f'<div class="me-ingame-fields me-ingame-list">{roster}</div>', selected_panel)
            + _vehicles(guild, member, duty, selected_panel, ws.esc)
            + _requests(guild, member, duty, selected_panel, page, ws.esc)
            + ranks + setup
        )
    return ('<section id="me-ingame" class="pulse-card me-ingame">'
            '<div class="pulse-card-h"><h2 class="pulse-section-title">Ingame-Dienst</h2></div>'
            f'<div class="pulse-card-b">{content}</div></section>')


def _id(data, name):
    value = str(data.get(name) or "")
    if not value.isascii() or not value.isdecimal() or len(value) > 22:
        raise ops.OperationError("Bitte wähle einen gültigen Eintrag.")
    return int(value)


async def apply(ctx, form):
    action = str(form.get("action") or "")
    if action not in {"setup", "ic", "ooc", "vehicle_assign", "vehicle_release", "request", "claim", "close", "release"}:
        raise ops.OperationDenied("Diese Ingame-Aktion ist nicht zugelassen.")
    guild, member = ctx.guild, ctx.member
    if action == "setup":
        role = guild.get_role(_id(form, "role_id"))
        channel = guild.get_channel(_id(form, "channel_id"))
        return True, ingame.configure_for(guild, member, role, channel)
    duty = ingame.duty_for(guild, member)
    text = lambda name: str(form.get(name) or "")
    if action in ("ic", "ooc"):
        ingame.change_status_for(guild, member, duty, action == "ic")
        return True, f"Du bist jetzt {action.upper()}."
    if action == "vehicle_assign":
        return True, ingame.vehicle_for(guild, member, duty, text("name"), _id(form, "lead_id"), _id(form, "trainee_id"))
    if action == "vehicle_release":
        return True, ingame.vehicle_for(guild, member, duty, text("name"))
    if action == "request":
        return await ingame.submit_request(guild, member, duty, text("summary"))
    if action == "claim":
        return True, ingame.request_action_for(guild, member, duty, text("key"))
    if action == "close":
        return True, ingame.request_action_for(guild, member, duty, text("key"), text("note"))
    return True, ingame.release_request_for(guild, member, duty, text("key"))

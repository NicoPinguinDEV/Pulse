"""Self-service IC/OOC and vehicle rosters on Mein Pulse."""
from __future__ import annotations

from uuid import uuid4

import pulse_db
from pulse_ingame_operations import OperationDenied, OperationError


RETURN_TO = "/me#me-ingame"
MODES = {"ic": "IC", "ooc": "OOC"}
MAX_VEHICLES = 60

INGAME_HEAD = """
<style>
.me-ingame .pulse-card-b { display:grid; gap:16px; }
.me-ingame-status, .me-ingame-actions { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
.me-ingame-status strong { margin-inline-end:6px; }
.me-ingame-columns { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr)); gap:12px; }
.me-ingame-group { min-width:0; border:1px solid var(--border); border-radius:12px; padding:12px; }
.me-ingame-group h3, .me-ingame-fleet h3 { font-weight:700; margin:0 0 6px; }
.me-ingame-group p, .me-ingame-crew p { margin:0; overflow-wrap:anywhere; }
.me-ingame-fleet { min-width:0; border-top:1px solid var(--border); padding-top:14px; }
.me-ingame-rows { max-height:26rem; overflow:auto; }
.me-ingame-crew { display:flex; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; gap:8px 14px; padding:10px 0; border-bottom:1px solid var(--border); }
.me-ingame-crew > div:first-child { flex:1 1 11rem; min-width:0; overflow-wrap:anywhere; }
.me-ingame-create { display:grid; gap:6px; margin-top:12px; }
.me-ingame-create-row { display:flex; flex-wrap:wrap; gap:8px; }
.me-ingame-create-row input { flex:1 1 12rem; min-width:0; }
.me-ingame-status button[aria-pressed="true"] { border-color:var(--p); }
.me-ingame-muted { color:var(--muted); font-size:13px; }
</style>
<script>
document.addEventListener("DOMContentLoaded", () => {
  let busy = false;
  const editing = (board) => board.contains(document.activeElement)
      || Boolean(board.querySelector("#me-vehicle-name")?.value);
  const refresh = async () => {
    const board = document.getElementById("me-ingame");
    if (!board || busy || document.hidden || editing(board)) return;
    busy = true;
    try {
      const response = await fetch("/me/ingame", {cache: "no-store"});
      if (!response.ok || response.redirected) return;
      const html = await response.text();
      const next = new DOMParser().parseFromString(html, "text/html").getElementById("me-ingame");
      if (next && board.isConnected && !editing(board)
          && board.innerHTML !== next.innerHTML) board.replaceWith(next);
    } catch { /* The next visible poll can retry. */ }
    finally { busy = false; }
  };
  window.setInterval(refresh, 15000);
  document.addEventListener("visibilitychange", refresh);
});
</script>
"""


def _key(guild_id):
    return f"home_patrols:{guild_id}"


def _load(guild_id):
    state = pulse_db.get_setting(_key(guild_id), {})
    if not isinstance(state, dict) or any(not isinstance(state.get(k, {}), dict) for k in ("status", "vehicles")):
        raise OperationError("Die Ingame-Übersicht ist gerade nicht verfügbar.")
    return {"status": state.get("status", {}), "vehicles": state.get("vehicles", {})}


def _form(action, content, extra=""):
    return ('<form action="/me/ingame" method="post">'
            f'<input type="hidden" name="action" value="{action}">{extra}{content}</form>')


def _button(text, *, selected=None, primary=False):
    style = "primary" if primary or selected else "ghost"
    pressed = "" if selected is None else f' aria-pressed="{str(selected).lower()}"'
    return f'<button type="submit" class="pulse-btn {style}"{pressed}>{text}</button>'


def _remove_from_vehicles(vehicles, user_id):
    for vehicle in vehicles.values():
        vehicle["members"] = [uid for uid in vehicle["members"] if uid != user_id]


def _join(vehicles, key, user_id):
    if key not in vehicles:
        raise OperationError("Dieses Fahrzeug gibt es nicht mehr.")
    if user_id not in vehicles[key]["members"]:
        _remove_from_vehicles(vehicles, user_id)
        vehicles[key]["members"].append(user_id)


def _create(vehicles, name, user_id):
    name = " ".join(name.split())
    if not name or len(name) > 40:
        raise OperationError("Gib einen Fahrzeugnamen mit 1–40 Zeichen ein.")
    if any(vehicle["name"].casefold() == name.casefold() for vehicle in vehicles.values()):
        raise OperationError("Dieses Fahrzeug gibt es bereits. Wähle es in der Liste aus.")
    if len(vehicles) >= MAX_VEHICLES:
        raise OperationError("Die Fahrzeugliste ist voll. Bitte räume ein leeres Fahrzeug aus der Liste.")
    key = uuid4().hex[:12]
    while key in vehicles:
        key = uuid4().hex[:12]
    vehicles[key] = {"name": name, "created_by": user_id, "members": []}
    _join(vehicles, key, user_id)


def _vehicles(guild, viewer, state, esc):
    rows = []
    vehicles = sorted(state["vehicles"].items(), key=lambda pair: pair[1]["name"].casefold())
    for key, vehicle in vehicles:
        names = []
        for uid in vehicle["members"]:
            member = guild.get_member(int(uid))
            mode = MODES.get(state["status"].get(uid))
            if member:
                name = esc(member.display_name)
                names.append(f"{name} ({mode})" if mode else name)
        members = ", ".join(names) or "Keine Besatzung"
        hidden = f'<input type="hidden" name="vehicle" value="{esc(key)}">'
        aboard = viewer in vehicle["members"]
        controls = _form("leave" if aboard else "join", _button("Aussteigen" if aboard else "Einsteigen"), hidden)
        if not vehicle["members"] and viewer == vehicle["created_by"]:
            controls += _form("remove", _button("Entfernen"), hidden)
        rows.append(f'<div class="me-ingame-crew"><div><strong>{esc(vehicle["name"])}</strong>'
                    f'<p class="me-ingame-muted">{members}</p></div><div class="me-ingame-actions">{controls}</div></div>')
    return '<div class="me-ingame-rows">' + ("".join(rows) or "Es gibt noch keine Fahrzeuge.") + '</div>'


def render(ctx, esc):
    if ctx.guild is None or ctx.member is None:
        return ""
    try:
        state = _load(ctx.guild.id)
    except OperationError as error:
        content = f'<p>{esc(error)}</p>'
    else:
        viewer = str(ctx.member.id)
        mode = state["status"].get(viewer)
        current = MODES.get(mode, "Nicht unterwegs")
        buttons = "".join(_form(key, _button(label, selected=mode == key)) for key, label in MODES.items())
        aboard = any(viewer in vehicle["members"] for vehicle in state["vehicles"].values())
        if mode or aboard:
            buttons += _form("off", _button("Abmelden"))
        groups = []
        for key, label in MODES.items():
            members = [ctx.guild.get_member(int(uid)) for uid, value in state["status"].items() if value == key]
            names = sorted((m.display_name for m in members if m), key=str.casefold)
            groups.append(f'<div class="me-ingame-group"><h3>{label} · {len(names)}</h3>'
                          f'<p>{", ".join(map(esc, names)) or "Niemand unterwegs"}</p></div>')
        create = _form("create", '<div class="me-ingame-create">'
                       '<label for="me-vehicle-name">Fahrzeugname</label><div class="me-ingame-create-row">'
                       '<input id="me-vehicle-name" name="name" class="pulse-input" maxlength="40" required>'
                       + _button("Erstellen und einsteigen", primary=True) + '</div></div>')
        content = (f'<div class="me-ingame-status" role="group" aria-label="Dein Ingame-Status"><strong>Du bist: {current}</strong>'
                   + buttons + '</div><div class="me-ingame-columns">' + "".join(groups) + '</div>'
                   '<div class="me-ingame-fleet"><h3>Fahrzeuge</h3>' + _vehicles(ctx.guild, viewer, state, esc)
                   + create + '</div>')
    return ('<section id="me-ingame" class="pulse-card me-ingame" aria-labelledby="me-ingame-title">'
            '<div class="pulse-card-h"><h2 class="pulse-section-title" id="me-ingame-title">Unterwegs im Spiel</h2></div>'
            f'<div class="pulse-card-b">{content}</div></section>')


def apply(ctx, form):
    action = str(form.get("action") or "")
    if ctx.guild is None or ctx.member is None or action not in {*MODES, "off", "create", "join", "leave", "remove"}:
        raise OperationDenied("Diese Aktion ist nicht zugelassen.")
    state = _load(ctx.guild.id)
    user_id = str(ctx.member.id)
    vehicles = state["vehicles"]
    key = str(form.get("vehicle") or "")
    if action in MODES:
        state["status"][user_id] = action
        message = f"Du bist jetzt {MODES[action]} unterwegs."
    elif action == "off":
        state["status"].pop(user_id, None)
        _remove_from_vehicles(vehicles, user_id)
        message = "Du bist abgemeldet."
    elif action == "create":
        _create(vehicles, str(form.get("name") or ""), user_id)
        message = "Fahrzeug erstellt. Du bist eingestiegen."
    elif action == "join":
        _join(vehicles, key, user_id)
        message = "Du bist eingestiegen."
    else:
        vehicle = vehicles.get(key)
        if not vehicle:
            raise OperationError("Dieses Fahrzeug gibt es nicht mehr.")
        if action == "leave":
            if user_id not in vehicle["members"]:
                raise OperationDenied("Du sitzt nicht in diesem Fahrzeug.")
            vehicle["members"].remove(user_id)
            message = "Du bist ausgestiegen."
        elif vehicle["created_by"] == user_id and not vehicle["members"]:
            del vehicles[key]
            message = "Das leere Fahrzeug wurde entfernt."
        else:
            raise OperationDenied("Nur die erstellende Person kann ein leeres Fahrzeug entfernen.")
    pulse_db.set_setting(_key(ctx.guild.id), state)
    return message

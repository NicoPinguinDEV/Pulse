"""Shared rules for the Ingame duty board and its persisted Discord workflows."""
from __future__ import annotations

from uuid import uuid4

import pulse_db

MIN_OOC = 3
MAX_REQUESTS = 100


class OperationError(ValueError):
    """A rejected operation with a message suitable for an ephemeral reply."""


class OperationDenied(OperationError):
    """The actor lacks authorization for this operation."""


def load(guild_id):
    value = pulse_db.get_setting(f"ingame_operations:{guild_id}", {})
    keys = ("config", "ic", "crews", "requests")
    if not isinstance(value, dict) or any(not isinstance(value.get(key, {}), dict) for key in keys):
        raise OperationError("Die Ingame-Daten konnten nicht gelesen werden. Bitte die Teamleitung informieren.")
    return {key: value.get(key, {}) for key in keys}


def save(guild_id, state):
    pulse_db.set_setting(f"ingame_operations:{guild_id}", state)


def duty_segments(shifts, member_ids):
    """Only live work segments count. Resuming a shift starts a new OOC segment."""
    return {
        int(user_id): shift["segment_start_iso"]
        for user_id, shift in shifts.items()
        if str(user_id).isdigit() and int(user_id) in member_ids
        and shift.get("status") == "online" and shift.get("segment_start_iso")
    }


def active_ic(state, segments, blocked):
    return {
        user_id for user_id, segment in segments.items()
        if user_id not in blocked and state["ic"].get(str(user_id)) == segment
    }


def change_status(state, user_id, to_ic, segments, entitled, blocked):
    if user_id not in segments:
        raise OperationError("Starte deine Schicht oder beende deine Pause, um den Status zu wechseln.")
    current_ic = active_ic(state, segments, blocked)
    if to_ic and user_id not in current_ic:
        if user_id in blocked:
            raise OperationError("Für dich gilt derzeit eine IC-Sperre.")
        if len((entitled & segments.keys()) - current_ic) <= MIN_OOC:
            raise OperationError(f"IC-Wechsel gesperrt. Mindestens {MIN_OOC} Personen mit Ingame-Rechten bleiben OOC.")
        current_ic.add(user_id)
    elif not to_ic:
        current_ic.discard(user_id)
    state["ic"] = {str(uid): segments[uid] for uid in current_ic}


def active_crews(state, segments, entitled, trainees):
    return {
        key: crew for key, crew in state["crews"].items()
        if crew["lead"] in entitled and crew["trainee"] in trainees
        and all(segments.get(uid) == segment for uid, segment in zip(
            (crew["lead"], crew["trainee"]), crew["segments"], strict=True,
        ))
    }


def assign_vehicle(state, name, lead, trainee, segments, entitled, trainees):
    name = " ".join(name.split())
    if not name or len(name) > 40:
        raise OperationError("Gib eine Fahrzeugkennung mit 1–40 Zeichen an.")
    if lead == trainee or lead not in entitled or trainee not in trainees:
        raise OperationError("Die Besatzung braucht zwei Personen: eine mit Ingame-Rechten und einen Test-Supporter.")
    if lead not in segments or trainee not in segments:
        raise OperationError("Beide Personen müssen im laufenden Dienst sein.")
    key = name.casefold()
    crews = active_crews(state, segments, entitled, trainees)
    if any({lead, trainee} & {crew["lead"], crew["trainee"]}
           for other, crew in crews.items() if other != key):
        raise OperationError("Mindestens eine Person ist bereits einem anderen Fahrzeug zugeteilt.")
    crews[key] = {"name": name, "lead": lead, "trainee": trainee,
                  "segments": [segments[lead], segments[trainee]]}
    state["crews"] = crews


def create_request(state, author, summary):
    summary = summary.strip()
    if not summary or len(summary) > 500:
        raise OperationError("Beschreibe die Anfrage in 1–500 Zeichen.")
    requests = state["requests"]
    unresolved = {key: item for key, item in requests.items() if item["status"] != "closed"}
    if len(unresolved) >= MAX_REQUESTS:
        raise OperationError("Zu viele offene Anfragen. Bitte erledigte Fälle zuerst abschließen.")
    if sum(item["author"] == author for item in unresolved.values()) >= 3:
        raise OperationError("Du hast bereits drei offene Anfragen.")
    closed = [(key, item) for key, item in requests.items() if item["status"] == "closed"]
    state["requests"] = dict(closed[-MAX_REQUESTS:] + list(unresolved.items()))
    key = uuid4().hex[:12]
    while key in state["requests"]:
        key = uuid4().hex[:12]
    state["requests"][key] = {"author": author, "summary": summary, "status": "open"}
    return key


def change_request(state, key, actor, *, close=False, note=""):
    request = state["requests"].get(key.casefold())
    if not request:
        raise OperationError("Diese Anfrage wurde nicht gefunden.")
    if close:
        if request["status"] != "claimed" or request.get("assignee") != actor:
            raise OperationDenied("Nur die Person, die die Anfrage übernommen hat, kann sie abschließen.")
        if not note.strip() or len(note) > 500:
            raise OperationError("Trage ein Ergebnis mit 1–500 Zeichen ein.")
        request.update(status="closed", result=note.strip())
    else:
        if request["status"] != "open":
            raise OperationError("Diese Anfrage ist nicht mehr frei.")
        request.update(status="claimed", assignee=actor)
    return request


def release_request(state, key, actor, *, administrator=False):
    request = state["requests"].get(key.casefold())
    if not request or request["status"] != "claimed":
        raise OperationError("Diese Anfrage ist nicht übernommen.")
    if request["assignee"] != actor and not administrator:
        raise OperationDenied("Nur zuständige Personen oder Admins können die Anfrage wieder freigeben.")
    request["status"] = "open"
    del request["assignee"]

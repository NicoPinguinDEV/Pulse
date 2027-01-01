"""Pulse Pro v5 – UI, operations center, team workflow and security upgrades."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import re
import shutil
from pathlib import Path
import sqlite3
from contextlib import closing
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import quote, urlencode, urlparse

import discord
from pulse_discord_icons import PulseEmbed
from pulse_discord_style import send_styled
from pulse_embed_design import color as _pulse_color
from fastapi import Cookie, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from pulse_route_registration import remove_and_add
from starlette.middleware.base import BaseHTTPMiddleware

import pulse_db as db
import pulse_pro_shell
from pulse_nickname_utils import normalize_role_prefix
from pulse_team_roles import canonical_team_role_name, team_role_group
from pulse_pro_styles import PRO_CSS, PULSE_INTERACTION_CSS
from pulse_pro_scripts import PRO_JS, PARTICLE_JS, PULSE_INTERACTION_JS
from pulse_version import PULSE_VERSION
from pulse_shift_utils import credited_shift_seconds, needs_duration_confirmation
from pulse_voice_support_utils import DAYS, DAY_NAMES, DEFAULT_HOURS

VERSION = PULSE_VERSION
RECENT_EVENT_LABELS = {
    "AutoMod-Maßnahme": "AutoMod: Nachricht moderiert",
    "Anti-Nuke-Aktion erkannt": "Anti-Nuke: Serveraktion erkannt",
    "Anti-Nuke: Akteur gesperrt": "Anti-Nuke: Akteur gesperrt",
    "ticket_claimed_dashboard": "Ticket übernommen",
    "ticket_closed_dashboard": "Ticket geschlossen",
    "ticket_reopened_dashboard": "Ticket wieder geöffnet",
    "ticket_priority_dashboard": "Ticketpriorität geändert",
    "ticket_archive_failed": "Ticketarchivierung fehlgeschlagen",
    "task_created": "Aufgabe erstellt",
    "task_completed": "Aufgabe abgeschlossen",
    "status_changed": "Teamstatus geändert",
    "handover_created": "Übergabe erstellt",
    "announcement_created": "Ankündigung erstellt",
    "promotion_created": "Beförderung vorgeschlagen",
    "promotion_decided": "Beförderung entschieden",
}
EXTRA_PERMS = (
    "can_manage_announcements",
    "can_manage_handover",
    "can_manage_promotions",
    "can_view_team_status",
    "can_manage_checkins",
    "can_moderate_kicks",
    "can_moderate_bans",
    "can_moderate_bolo",
    "can_manage_server",
)


def open_handover_tickets(limit: int = 100) -> list[dict]:
    """Return open tickets for the handover page, applying the status filter before LIMIT in SQLite."""
    return db.list_tickets(limit=limit, open_only=True)


def is_recommended_team_lead_role_name(role_name: object) -> bool:
    """Only the current Teamleitung ranks receive the team-lead permission profile."""
    return canonical_team_role_name(role_name) in {"Teamleitung", "Stv.Teamleitung"}


def recent_event_title(event_type: str | None) -> str:
    """Render a readable activity label instead of exposing serialized event payloads."""
    name = str(event_type or "Ereignis").strip()
    return RECENT_EVENT_LABELS.get(name, name.replace("_", " ").capitalize())

# Labels of the dashboard permissions (settings page and the audit text when a profile is saved).
PERMISSION_LABELS = {
    'can_view_dashboard':'Dashboard öffnen',
    'can_warn':'Melonly: Warn',
    'can_moderate_kicks':'Melonly: Kick',
    'can_moderate_bans':'Melonly: Ban',
    'can_moderate_bolo':'Melonly: Ban-BOLO',
    'can_add_notes':'Melonly: Notizen',
    'can_promote':'Teamaktionen (Befördern/Degradieren)',
    'can_manage_tickets':'Tickets verwalten',
    'can_manage_applications':'Bewerbungen verwalten',
    'can_manage_tasks':'Aufgaben verwalten',
    'can_manage_training':'Schulungen verwalten',
    'can_manage_wiki':'Team-Wiki verwalten',
    'can_view_analytics':'Analytics ansehen',
    'can_manage_announcements':'Ankündigungen verwalten',
    'can_manage_handover':'Übergaben verwalten',
    'can_manage_promotions':'Beförderungsanträge verwalten',
    'can_view_team_status':'Teamstatus ansehen/verwalten',
    'can_manage_checkins':'Activity Check verwalten',
    'can_manage_server':'Server Control Center (Deploy, Neustart, Logs)',
}



# Phase 12: interactive particle background (browser only, no server work). One canvas behind the page
# (pointer-events:none), one requestAnimationFrame loop, paused in hidden tabs, static under
# prefers-reduced-motion, fewer particles on small/touch screens; the mouse pushes particles away.


def replace_paths(app, paths):
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) not in paths]


def initials(name: str) -> str:
    bits = [x for x in str(name).strip().split() if x]
    return ("".join(x[0] for x in bits[:2]) or "?").upper()


def fmt_dt(value: str | None) -> str:
    if not value:
        return "—"
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return d.astimezone().strftime("%d.%m.%Y %H:%M")
    except Exception:
        return str(value)[:16].replace("T", " ")


def parse_due(value: str | None):
    if not value:
        return None
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.astimezone()
        return d
    except Exception:
        return None


def status_meta(status: str):
    return {
        "available": ("🟢", "Verfügbar", "good"),
        "busy": ("🟠", "Beschäftigt", "warn"),
        "away": ("🟡", "Abwesend", "warn"),
        "dnd": ("🔴", "Nicht stören", "bad"),
        "offline": ("⚪", "Offline", ""),
    }.get(status, ("⚪", "Offline", ""))


def pro_head_extra(title: str):
    return pulse_pro_shell.render_head_extra(
        title, pro_css=PRO_CSS, pro_js=PRO_JS, particle_js=PARTICLE_JS
    )


def pro_audit_mirror(actor_name, actor_id, action, details):
    return pulse_pro_shell.mirror_audit(db.record_event, actor_name, actor_id, action, details)


def _nav_item(key, href, icon, label, active, badge_text=""):
    return pulse_pro_shell.nav_item(key, href, icon, label, active, badge_text)


def pro_sidebar_html(guild_name, current_page="dashboard", current_user=None, perms=None):
    import webserver as ws
    return pulse_pro_shell.render_sidebar(
        guild_name, current_page, current_user, perms, ws=ws, db=db, version=VERSION
    )


def pro_body_extra():
    """The interaction layer, first-run guide and global live-change listener for every shared-shell page."""
    return (
        PULSE_INTERACTION_CSS
        + PULSE_INTERACTION_JS
        + __import__("pulse_live_refresh").script_for("*")
        + __import__("pulse_tutorial").assets()
    )


def make_shell_helpers(ws):
    """A-01a: register the Pro shell hooks explicitly; webserver's functions are no longer replaced.
    Idempotent (same functions again are a no-op). A-03: ws.compute_perms is not replaced either –
    pulse_permissions covers the extra permissions."""
    ws.register_shell_hook("head_extra", pro_head_extra)
    ws.register_shell_hook("sidebar", pro_sidebar_html)
    ws.register_shell_hook("audit_listener", pro_audit_mirror)
    ws.register_shell_hook("body_extra", pro_body_extra)


def build_command_modal(ws, perms=None):
    return pulse_pro_shell.build_command_modal(ws, perms)


def voice_waiting(guild) -> int:
    """U-08: people (no bots) currently in the configured voice-support waiting room."""
    try:
        cfg=db.get_setting('voice_support_config',{}) or {}
        channel=guild.get_channel(int(cfg.get('waiting_room_channel_id') or 0)) if isinstance(cfg,dict) else None
        return sum(1 for m in (getattr(channel,'members',None) or []) if not getattr(m,'bot',False))
    except Exception:
        return 0




def render_pro_page(ws, title, ctx, page, body, extra=""):
    import pulse_flags
    import pulse_keys
    user = getattr(ctx, "user", None) or {}
    user_id = user.get("id", "") if isinstance(user, dict) else getattr(user, "id", "")
    tutorial_completed = __import__("pulse_tutorial").is_completed(user_id)
    account_marker = (
        '<span id="pulseTutorialAccount" data-pulse-user="' + ws.esc(user_id)
        + '" data-pulse-tutorial-completed="' + ("1" if tutorial_completed else "0") + '" hidden></span>'
    )
    body = (
        '<div class="pulse-shell">' + account_marker
        + __import__("pulse_testmode").banner_html(ws.esc)
        + pulse_flags.banner_html(ws.esc)
        + body
        + '<div class="pulse-footer">Pulse TeamOS v' + VERSION + ' · interne Teamverwaltung' + pulse_keys.button_html() + '</div></div>'
        + pulse_keys.dialog_html()
        + build_command_modal(ws, getattr(ctx, "perms", None))
    )
    return ws.render_page(title, ctx, page, body, extra)


def register(app):
    import webserver as ws
    # Phase 9 (A-04): tables are created by webserver.init_runtime / pulse_db.connect, not while registering routes.
    __import__("pulse_tutorial").register(app, ws)
    make_shell_helpers(ws)

    # U-13: security headers and the same-origin guard live in one middleware (webserver.security_headers,
    # pulse_security). Unexpected errors are logged by the global handler (P-11).

    team = lambda guild, ids: sorted([m for m in guild.members if not m.bot and any(r.id in ids for r in m.roles)], key=lambda m: m.display_name.lower())

    def cctx(request, session, perm=None, admin=False):
        return ws.auth(request, session, perm=perm, admin=admin)

    def e(v): return ws.esc(v)
    def card(title, inner, icon="◆"):
        return f'<section class="pulse-card"><div class="pulse-card-h"><div><div class="pulse-section-title">{icon} {title}</div></div></div><div class="pulse-card-b">{inner}</div></section>'
    def pill(text, kind=""):
        return f'<span class="pulse-pill {kind}">{e(text)}</span>'
    def member_role(m, ids):
        roles = [r for r in m.roles if r.id in ids]
        return max(roles, key=lambda r:r.position).name if roles else "Team"
    LIVE_CACHE={'at':0.0,'data':None}; LIVE_CACHE_SECONDS=15

    def work_stats(c):
        shifts=ws.load_shift_state(); active=shifts.get("active_shifts",{}); hist=shifts.get("history",[])
        logs_count=ws.get_melonly_repository().count(); apps=ws.load_json(ws.APPS_FILE,{}); loas=ws.get_loas()
        tickets=db.list_tickets(limit=2000); tasks=db.list_tasks(limit=2000); promos=db.promotion_requests("pending",200)
        current=active.get(str(c.user["id"]))
        weekly=(ws.calculate_weekly_seconds(str(c.user["id"]),hist,active) if "history" in shifts
                else ws.calculate_weekly_seconds_for_member(str(c.user["id"]),active))
        active_count=sum(1 for s in active.values() if s.get("status") in ("online","break"))
        return {"active":active_count,"logs":logs_count,"apps":sum(1 for a in apps.values() if a.get("status")=="pending"),"loas":sum(1 for l in loas.values() if l.get("active")),"tickets":tickets,"tasks":tasks,"promos":promos,"weekly":weekly,"current":current}

    def legacy_recommended_role_profile(role):
        """Version-1 defaults, used only to detect profiles not manually customized."""
        keys = tuple(dict.fromkeys((*ws.PERM_KEYS, *EXTRA_PERMS)))
        profile = {key: False for key in keys}
        profile["can_view_dashboard"] = True
        name = str(getattr(role, "name", "") or "").casefold()
        support_role = any(word in name for word in ("support", "supporter", "lowteam", "low team", "teamler", "ticket"))
        leadership_role = any(word in name for word in (
            "highteam", "high team", "führungsebene", "fuehrungsebene", "führung",
            "fuehrung", "administrator", "admin", "owner", "inhaber", "management", "manager",
            "serverleitung", "teamleitung", "leitungsebene", "direktor", "director",
        )) or ("leitung" in name and not support_role)
        moderator_role = any(word in name for word in ("moderator", "moderation")) or name.strip() in {"mod", "team-mod", "team mod"}
        if leadership_role:
            for key in keys: profile[key] = True
        elif moderator_role:
            for key in ("can_manage_tickets", "can_manage_tasks", "can_manage_training", "can_manage_wiki",
                        "can_add_notes", "can_warn", "can_moderate_kicks", "can_view_team_status"):
                if key in profile: profile[key] = True
        elif support_role:
            for key in ("can_manage_tickets", "can_manage_tasks", "can_manage_training", "can_manage_wiki",
                        "can_add_notes", "can_view_team_status"):
                if key in profile: profile[key] = True
        elif any(word in name for word in ("ausbildung", "probezeit", "bewerber", "trainee", "praktikant")):
            for key in ("can_manage_tickets", "can_manage_training", "can_manage_wiki"):
                if key in profile: profile[key] = True
        else:
            for key in ("can_manage_tickets", "can_manage_tasks", "can_manage_training", "can_manage_wiki"):
                if key in profile: profile[key] = True
        return profile

    def recommended_role_profile(role):
        """Suggest a least-surprise profile for the current BOCHUM role catalogue."""
        keys = tuple(dict.fromkeys((*ws.PERM_KEYS, *EXTRA_PERMS)))
        profile = {key: False for key in keys}
        profile["can_view_dashboard"] = True
        canonical = canonical_team_role_name(getattr(role, "name", ""))
        group = team_role_group(canonical) if canonical else None

        def allow(*permissions):
            for key in permissions:
                if key in profile:
                    profile[key] = True

        if group == "fuehrungsebene" or canonical in {"Management", "Stv.Management"}:
            for key in keys:
                profile[key] = True
        elif canonical in {"Teamleitung", "Stv.Teamleitung"}:
            # Teamleitung leads day-to-day operations; bans, BOLOs and server control
            # remain with the top leadership group.
            allow(
                "can_warn", "can_moderate_kicks", "can_add_notes", "can_promote",
                "can_manage_tickets", "can_manage_applications", "can_manage_tasks",
                "can_manage_training", "can_manage_wiki", "can_manage_announcements",
                "can_manage_handover", "can_manage_promotions", "can_view_team_status",
                "can_manage_checkins",
            )
        elif canonical in {
            "Sr.Admin", "Admin", "Jr.Admin",
            "Sr.Moderator", "Moderator", "Jr.Moderator",
        }:
            allow(
                "can_manage_tickets", "can_manage_tasks", "can_manage_training",
                "can_manage_wiki", "can_add_notes", "can_warn",
                "can_moderate_kicks", "can_view_team_status",
            )
        elif canonical in {"Sr.Supporter", "Supporter", "Test Supporter"}:
            allow(
                "can_manage_tickets", "can_manage_tasks", "can_manage_training",
                "can_manage_wiki", "can_add_notes", "can_view_team_status",
            )
        elif canonical == "Ausbilder":
            allow("can_manage_tasks", "can_manage_training", "can_manage_wiki",
                  "can_add_notes", "can_view_team_status")
        elif canonical == "Eventleitung":
            allow("can_manage_tasks", "can_manage_announcements", "can_add_notes",
                  "can_view_team_status")
        else:
            # Fraktionsverwaltung has its own role-name based capability; it is
            # deliberately not granted broad dashboard administration here.
            allow("can_manage_tickets", "can_manage_tasks", "can_manage_training", "can_manage_wiki")
        return profile

    def apply_recommended_role_profiles(c):
        configured_ids = c.config.get("team_role_ids", [])
        permission_map = c.config.setdefault("permissions", {})
        changed = []
        for raw_id in configured_ids:
            try:
                role_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            role = c.guild.get_role(role_id)
            if not role or role.managed or role.is_default():
                continue
            permission_map[str(role_id)] = recommended_role_profile(role)
            changed.append(role)
        c.config["permissions_profile_version"] = 3
        c.config["all_role_permissions_disabled"] = False
        ws.save_json(ws.CONFIG_FILE, c.config)
        ws.log_audit(
            c.user.get("global_name") or c.user.get("username"),
            c.user["id"],
            "Empfohlene Rollenrechte angewendet",
            ", ".join(f"{role.name} ({role.id})" for role in changed) or "Keine gültigen Teamrollen",
        )
        return changed


    def clear_all_role_permissions(c):
        """Revoke all Pulse permission flags from every current and previously configured role."""
        keys = tuple(dict.fromkeys((*ws.PERM_KEYS, *EXTRA_PERMS)))
        permission_map = c.config.get("permissions")
        if not isinstance(permission_map, dict):
            permission_map = {}
            c.config["permissions"] = permission_map

        role_ids = {str(role_id) for role_id in permission_map}
        role_ids.update(str(role.id) for role in c.guild.roles if not role.is_default())
        for raw_id in c.config.get("team_role_ids", []):
            try:
                role_id = int(raw_id)
            except (TypeError, ValueError):
                continue
            if role_id > 0:
                role_ids.add(str(role_id))

        no_rights = {key: False for key in keys}
        for role_id in role_ids:
            permission_map[role_id] = dict(no_rights)

        # Keep the team-role selection, warning roles and other settings intact.
        # This one-time versioned migration also prevents legacy defaults from being restored.
        c.config["permissions_profile_version"] = 3
        c.config["all_role_permissions_disabled"] = True
        ws.save_json(ws.CONFIG_FILE, c.config)
        actor = c.user.get("global_name") or c.user.get("username") or "Unbekannt"
        ws.log_audit(
            actor, c.user["id"], "Alle Rollenrechte entzogen",
            f"{len(role_ids)} Rollenprofile auf keine Pulse-Rechte gesetzt",
        )
        return len(role_ids)


    async def team_update(guild, title, content, color=None):
        color = color or _pulse_color("info")
        channel = guild.get_channel(ws.TEAM_UPDATE_CHANNEL_ID)
        if not channel:
            print(f"Team-Updates-Kanal nicht erreichbar: {ws.TEAM_UPDATE_CHANNEL_ID}")
            return None
        embed=PulseEmbed(title=title,description=content,color=color,timestamp=discord.utils.utcnow())
        embed.set_footer(text=f"{guild.name} · Pulse TeamOS")
        try:
            return await send_styled(channel, embed=embed)
        except Exception as exc:
            print(f"Team-Update konnte nicht gesendet werden: {exc}")
            return None

    # ---------------- Melonly / Roblox Moderation ----------------
    ALL_MELONLY_TYPES=(("Warn","⚠️ Warn"),("Kick","🚪 Kick"),("Ban","🚫 Ban"),("Notiz","📝 Notiz"),("Ban BOLO","🚨 Ban BOLO"))

    def melonly_types_for(c):
        """Action types this member may manage - the same rule for the page and the player-file API."""
        return tuple((key,label) for key,label in ALL_MELONLY_TYPES if ws.can_manage_melonly_entry(c,{"type":key}))

    def melonly_entry_html(c, x, melonly_types, edit_log_id, file_id="", page=1):
        """One stored entry (global list or personal file). Edit/delete stay permission-checked per entry."""
        lt=x.get("type","Log")
        log_id=str(x.get("id") or "")
        kind={"Ban":"bad","Kick":"warn","Notiz":"","Ban BOLO":"bad"}.get(lt,"")
        # Keep the current global history page open after editing/deleting an entry.
        current_page=max(1,int(page))
        back_url=("/melonly?player_file="+file_id if file_id else
                  (f"/melonly?page={current_page}" if current_page > 1 else "/melonly"))
        query_prefix=("player_file="+file_id+"&" if file_id else
                      (f"page={current_page}&" if current_page > 1 else ""))
        edit_query=query_prefix+"edit_log="+quote(log_id,safe="")
        can_edit=bool(log_id and ws.can_manage_melonly_entry(c,x))
        actions=""
        if can_edit:
            edit_url="/melonly?"+edit_query+"#melonly-entry-"+quote(log_id,safe="")
            actions=f'<div class="flex flex-wrap items-center gap-2 mt-2"><a href="{e(edit_url)}" class="pulse-btn ghost">✏️ Bearbeiten</a><form action="/log/delete" method="post" data-confirm="Diesen Melonly-Eintrag wirklich dauerhaft löschen?"><input type="hidden" name="log_id" value="{e(log_id)}"><input type="hidden" name="return_to" value="{e(back_url)}"><button type="submit" class="pulse-btn bad">🗑️ Löschen</button></form></div>'
        edit_form=""
        if can_edit and edit_log_id==log_id:
            edit_options="".join(f'<option value="{e(key)}" {"selected" if lt==key else ""}>{e(label)}</option>' for key,label in melonly_types)
            edit_form=f"""
              <form action="/log/edit" method="post" class="mt-3 pt-3 border-t space-y-3" id="edit-melonly-{e(log_id)}">
                <input type="hidden" name="log_id" value="{e(log_id)}">
                <input type="hidden" name="return_to" value="{e(back_url)}">
                <div><label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Roblox Username</label><input class="pulse-input mt-1" name="target_user" maxlength="50" value="{e(x.get('target_user',''))}" required></div>
                <div><label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Roblox Player ID</label><input class="pulse-input mt-1" name="roblox_id" maxlength="15" value="{e(x.get('roblox_id','N/A'))}" inputmode="numeric" pattern="[0-9]+" required></div>
                <div><label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Aktion</label><select class="pulse-input mt-1" name="log_type" required>{edit_options}</select></div>
                <div><label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Grund</label><textarea class="pulse-input pulse-textarea mt-1" name="reason" maxlength="1000" required>{e(x.get('reason',''))}</textarea></div>
                <div class="flex flex-wrap gap-2"><button class="pulse-btn primary" type="submit">💾 Änderungen speichern</button><a class="pulse-btn ghost" href="{e(back_url)}#melonly-entry-{quote(log_id,safe='')}">Abbrechen</a></div>
              </form>"""
        return (
            f'<article id="melonly-entry-{e(log_id)}" class="pulse-row items-start"><div class="flex items-start gap-3 min-w-0 flex-1"><div class="pulse-avatar">{e(initials(x.get("target_user") or "?"))}</div><div class="pulse-row-main min-w-0"><div class="pulse-row-title"><span class="pulse-pill {kind}">{e(lt)}</span> {e(x.get("target_user"))}</div><div class="pulse-row-meta">Roblox ID: {e(x.get("roblox_id","N/A"))} · {e(x.get("created_at"))}</div><div class="pulse-row-meta break-words">{e(x.get("reason"))}</div><div class="pulse-row-meta">von {e(x.get("moderator"))}</div>{actions}{edit_form}</div></div></article>'
        )

    def melonly_player_file(roblox_id, username=""):
        """Personal file of exactly one player: filtered on the server by the Roblox player id (see pulse_melonly)."""
        from pulse_melonly import build_player_file
        repository=ws.get_melonly_repository()
        name=str(username or "").strip().lstrip("@")[:50]
        file=build_player_file(repository.roblox_user_history(roblox_id,name),roblox_id,name)
        if not name and file["username"]:
            # Opened by id only (e.g. after saving): pick up older entries that only carry the same name.
            name=file["username"]
            file=build_player_file(repository.roblox_user_history(roblox_id,name),roblox_id,name)
        return file

    def melonly_player_file_html(c, file, melonly_types, edit_log_id=""):
        counts=file["counts"]
        pid=file["roblox_id"]
        name=file["username"] or "Unbekannt"
        tiles=(("🚫","Bans / BOLOs",counts["bans"]),("🚪","Kicks",counts["kicks"]),("⚠️","Verwarnungen",counts["warns"]),("📝","Notizen",counts["notes"]),("📚","Alle Vorgänge",counts["total"]))
        stats="".join(f'<div class="pulse-stat"><div class="icon">{icon}</div><div class="label">{e(label)}</div><div class="value">{value}</div></div>' for icon,label,value in tiles)
        if file["entries"]:
            entries="".join(melonly_entry_html(c,x,melonly_types,edit_log_id,pid) for x in file["entries"])
        else:
            entries='<div class="pulse-empty">Für diesen Spieler liegen noch keine Vorgänge vor.</div>'
        facts=[f"Roblox ID: {pid}"]
        if file["first_at"]:
            facts.append(f"Erster Vorgang: {file['first_at']}")
        if file["last_at"] and file["last_at"]!=file["first_at"]:
            facts.append(f"Letzter Vorgang: {file['last_at']}")
        notes=""
        if file["other_names"]:
            notes+=f'<div class="pulse-row-meta">Früher eingetragene Namen: {e(", ".join(file["other_names"]))}</div>'
        if file["name_matched"]:
            notes+=f'<div class="pulse-row-meta text-amber-500">{file["name_matched"]} ältere(r) Eintrag/Einträge ohne Player ID wurde(n) über den exakten Namen zugeordnet.</div>'
        return (
            f'<section class="pulse-card" id="melonlyFileCard" data-roblox-id="{e(pid)}" data-username="{e(name)}">'
            f'<div class="pulse-card-h"><div><div class="pulse-section-title">🗂️ Spielerakte – {e(name)}</div><div class="pulse-section-sub">{e(" · ".join(facts))}</div></div>'
            f'<a href="/melonly" class="pulse-btn ghost" data-melonly-close>Akte schließen</a></div>'
            f'<div class="pulse-card-b"><div class="pulse-stat-grid" style="margin:0 0 14px">{stats}</div>{notes}'
            f'<div class="pulse-section-sub" style="margin:10px 0 8px">Vorgangshistorie · neueste zuerst · nur dieser Spieler</div>'
            f'<div class="space-y-2">{entries}</div></div></section>'
        )

    from pulse_pro_routes.melonly import register as _register_melonly
    (add_shift_note_dashboard, admin_end_shift, confirm_auto_closed_shift_duration, melonly_page, melonly_player_file_api,) = _register_melonly(ALL_MELONLY_TYPES, card, cctx, e, melonly_entry_html, melonly_player_file, melonly_player_file_html, melonly_types_for, ws)
    from pulse_pro_routes.dashboard import register as _register_dashboard
    (dashboard_v5, inbox_read_all, inbox_read_one, inbox_server_quiet, inbox_settings, inbox_v5,) = _register_dashboard(card, cctx, e, member_role, pill, work_stats, ws)
    from pulse_pro_routes.activity import register as _register_activity
    (activity_check_page, activity_check_setup,) = _register_activity(card, cctx, e, member_role, pill, team, ws)
    from pulse_pro_routes.team import register as _register_team
    (discord_status_api, set_team_status, team_status_page,) = _register_team(card, cctx, e, member_role, pill, team, ws)
    from pulse_pro_routes.handover import register as _register_handover
    (announcements_page, create_announcement, create_handover, handover_page,) = _register_handover(card, cctx, e, pill, team, team_update, ws)
    from pulse_pro_routes.promotions import register as _register_promotions
    (approvals_page, create_promotion, decide_promotion, promotions_page,) = _register_promotions(card, cctx, e, pill, team, ws)
    from pulse_pro_routes.tasks import register as _register_tasks
    (tasks_v5, update_task_v5,) = _register_tasks(card, cctx, e, pill, team, ws)
    from pulse_pro_routes.tickets import register as _register_tickets
    (ticket_update_v5, tickets_v5,) = _register_tickets(cctx, ws)
    from pulse_pro_routes.voice import register as _register_voice
    (voice_support_save, voice_support_v5,) = _register_voice(cctx, e, ws)
    from pulse_pro_routes.calendar import register as _register_calendar
    (calendar_v5, can_see_member_notes, can_see_member_warnings, create_calendar_event_v5, search_v5, stats_v5,) = _register_calendar(card, cctx, e, pill, team, work_stats, ws)
    from pulse_pro_routes.members import register as _register_members
    (member_v5,) = _register_members(can_see_member_notes, can_see_member_warnings, card, cctx, e, member_role, pill, ws)
    from pulse_pro_routes.warnings import register as _register_warnings
    (warns_csv, warns_v5,) = _register_warnings(card, cctx, e, pill, team, ws)
    from pulse_pro_routes.reports import register as _register_reports
    (achievements_v5, meetings_history_v5, ticket_detail_v5, ticket_summary_v5,) = _register_reports(card, cctx, e, pill, ws)
    from pulse_pro_routes.settings import register as _register_settings
    (settings_clear_all_permissions, settings_dashboard_profile_delete, settings_dashboard_profile_save, settings_goal, settings_nickname_prefix_default, settings_nickname_prefix_delete, settings_nickname_prefix_save, settings_nickname_prefix_sync, settings_profiles, settings_roles, settings_save, settings_v5, settings_warn_roles, settings_warn_sync,) = _register_settings(apply_recommended_role_profiles, cctx, clear_all_role_permissions, e, legacy_recommended_role_profile, pill, recommended_role_profile, ws)
    from pulse_pro_routes.system import register as _register_system
    _register_system(LIVE_CACHE, LIVE_CACHE_SECONDS, achievements_v5, activity_check_page, activity_check_setup, add_shift_note_dashboard, admin_end_shift, announcements_page, app, approvals_page, calendar_v5, card, cctx, confirm_auto_closed_shift_duration, create_announcement, create_calendar_event_v5, create_handover, create_promotion, dashboard_v5, decide_promotion, discord_status_api, e, handover_page, inbox_read_all, inbox_read_one, inbox_server_quiet, inbox_settings, inbox_v5, meetings_history_v5, melonly_page, melonly_player_file_api, member_role, member_v5, promotions_page, search_v5, set_team_status, settings_clear_all_permissions, settings_dashboard_profile_delete, settings_dashboard_profile_save, settings_goal, settings_nickname_prefix_default, settings_nickname_prefix_delete, settings_nickname_prefix_save, settings_nickname_prefix_sync, settings_profiles, settings_roles, settings_save, settings_v5, settings_warn_roles, settings_warn_sync, stats_v5, tasks_v5, team, team_status_page, ticket_detail_v5, ticket_summary_v5, ticket_update_v5, tickets_v5, update_task_v5, voice_support_save, voice_support_v5, warns_csv, warns_v5, work_stats, ws)


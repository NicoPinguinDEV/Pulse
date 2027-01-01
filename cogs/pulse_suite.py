"""Pulse TeamOS Suite: unified management, recruiting, time, planning, audit, automation and security."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import sqlite3
from contextlib import closing
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from urllib.parse import quote

import discord
from pulse_discord_icons import PulseEmbed
from pulse_interactions import PulseView  # BOT-01: error IDs, double-click guard, timeout
from pulse_discord_style import send_styled
from pulse_embed_design import color as _pulse_color
from discord import app_commands
from discord.ext import commands, tasks
from fastapi import Cookie, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

import pulse_db as db
import pulse_paths
import pulse_shared.utils.staffing_forecast as staffing_forecast
import pulse_shared.utils.shift_reminders as shift_reminders_logic
import pulse_shared.utils.schedule_rules as schedule_rules
import pulse_sqlite
from pulse_shared.services.training_assignments import mark_training_assignment_result as _mark_training_assignment_result
import pulse_jobs
from pulse_jobs import tracked
from pulse_env_validation import safe_int
from pulse_safety import approved_action_operation, rank_role_ids_after_change
from pulse_hire_roles import RoleBundleError, apply_rank_bundle
from pulse_rank_guard import actor_rank_change_problem

BASE = str(pulse_paths.DATA_DIR)  # Phase 13: data directory (pulse_suite.db, activity_check.db)
DB_PATH = os.path.join(BASE, "pulse_suite.db")
GUILD_ID = safe_int("DISCORD_GUILD_ID", 0, 0, 2**63 - 1)
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
REPORT_HOUR = 20
PROBATION_DAYS = 14
INACTIVITY_NOTICE_DAYS = 8
INACTIVITY_WARNING_DAYS = 14

CSS = """
:root{--a:#6366f1;--a-soft:rgba(99,102,241,.14);--bg:#060a10;--panel:#0d1623;--panel-2:#0a111b;--line:#1d2a3b;--muted:#91a0b5;--text:#f7f9fc;--good:#10b981;--warn:#f59e0b;--bad:#ef4444}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:radial-gradient(1100px 520px at 10% -10%,rgba(99,102,241,.25),transparent 62%),radial-gradient(900px 480px at 100% 8%,rgba(6,182,212,.10),transparent 60%),linear-gradient(180deg,#050810,#08111c 55%,#060b12);color:var(--text);font:14px Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;min-height:100vh}
body:before{content:"";position:fixed;inset:0;pointer-events:none;background-image:linear-gradient(rgba(255,255,255,.015) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.012) 1px,transparent 1px);background-size:42px 42px;mask-image:linear-gradient(to bottom,black,transparent 78%)}
a{color:inherit;text-decoration:none}.shell{display:flex;min-height:100vh}
.side{position:fixed;inset:0 auto 0 0;width:268px;padding:18px 14px;background:rgba(5,9,15,.84);border-right:1px solid rgba(148,163,184,.12);backdrop-filter:blur(22px);z-index:30;display:flex;flex-direction:column}
.brand{display:flex;align-items:center;gap:11px;padding:8px 10px 18px;font-size:20px;font-weight:950;letter-spacing:-.03em}.brand-mark{width:38px;height:38px;border-radius:13px;display:grid;place-items:center;background:linear-gradient(135deg,var(--a),#06b6d4);box-shadow:0 10px 28px rgba(99,102,241,.28);font-size:19px}.brand-main{display:flex;align-items:center;gap:6px}.brand small{display:block;color:var(--muted);font-size:10px;font-weight:650;letter-spacing:.05em;margin-top:3px}
.nav{overflow:auto;padding-right:3px}.nav::-webkit-scrollbar{width:4px}.nav::-webkit-scrollbar-thumb{background:#26364b;border-radius:99px}.nav a{display:flex;align-items:center;gap:9px;padding:10px 11px;margin:4px 0;border:1px solid transparent;border-radius:12px;color:#bdc8d7;font-weight:720;font-size:12px;transition:background .18s ease,border-color .18s ease,color .18s ease}.nav a:hover{background:rgba(255,255,255,.04);border-color:rgba(148,163,184,.08);color:#fff}.nav a.active{background:linear-gradient(90deg,var(--a-soft),rgba(6,182,212,.05));border-color:rgba(99,102,241,.24);color:#fff;box-shadow:0 10px 24px rgba(0,0,0,.14)}
.side-bottom{margin-top:auto;border-top:1px solid rgba(148,163,184,.10);padding:14px 6px 0}.profile{display:flex;align-items:center;gap:9px;padding:9px;border-radius:12px;background:rgba(255,255,255,.025);border:1px solid rgba(255,255,255,.05)}.profile-dot{width:8px;height:8px;border-radius:50%;background:#10b981;box-shadow:0 0 0 4px rgba(16,185,129,.08);margin-left:auto}.side-actions{display:flex;gap:7px;margin-bottom:9px}.side-actions .btn{flex:1;text-align:center;padding:8px 7px}
.main{margin-left:268px;width:calc(100% - 268px);padding:30px;max-width:1700px}
.top{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;margin-bottom:22px;position:sticky;top:0;z-index:20;padding:10px 0 16px;background:linear-gradient(180deg,#050810f5 66%,transparent)}.top h1{margin:0 0 4px;font-size:30px;letter-spacing:-.035em;line-height:1.05}.top .muted{font-size:12px}.top-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.muted,.tiny{color:var(--muted)}.tiny{font-size:10px}.kicker{font-size:10px;text-transform:uppercase;letter-spacing:.18em;font-weight:900;color:#8da0b8;margin-bottom:5px}
.grid{display:grid;gap:14px}.g4{grid-template-columns:repeat(4,1fr)}.g3{grid-template-columns:repeat(3,1fr)}.g2{grid-template-columns:repeat(2,1fr)}
.card{position:relative;background:linear-gradient(180deg,rgba(14,24,38,.92),rgba(9,17,28,.92));border:1px solid rgba(148,163,184,.11);border-radius:18px;padding:17px;box-shadow:0 20px 50px rgba(0,0,0,.24);overflow:hidden}.card:after{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(135deg,rgba(255,255,255,.025),transparent 35%,transparent 65%,rgba(255,255,255,.012))}.card:hover{border-color:rgba(148,163,184,.18)}
.metric{font-size:30px;font-weight:950;letter-spacing:-.03em;margin:7px 0}.row{display:flex;justify-content:space-between;gap:10px;align-items:center;padding:10px 12px;border:1px solid rgba(148,163,184,.09);border-radius:12px;background:rgba(4,10,17,.52);margin:7px 0}
.badge{display:inline-flex;align-items:center;gap:5px;border-radius:999px;border:1px solid var(--line);padding:4px 8px;font-size:10px;font-weight:850}.ok{color:#a7f3d0;background:#092319;border-color:#145c40}.warn{color:#fde68a;background:#2a1f0e;border-color:#6b5118}.bad{color:#fecaca;background:#2b1116;border-color:#6f1f2a}.blue{color:#c7d2fe;background:#17183b;border-color:#303380}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;border:1px solid rgba(148,163,184,.14);background:rgba(17,28,43,.84);color:#dce5ef;border-radius:11px;padding:9px 12px;font-weight:800;font-size:11px;cursor:pointer;transition:border-color .17s ease,background .17s ease,box-shadow .17s ease;box-shadow:0 7px 20px rgba(0,0,0,.12)}.btn:hover{border-color:rgba(99,102,241,.42);background:#152338}.primary{background:linear-gradient(135deg,var(--a),#4f46e5);border-color:transparent;color:white;box-shadow:0 10px 26px rgba(99,102,241,.22)}.danger{background:#2b1116;color:#fecaca;border-color:#682331}
.input,.select,.ta{width:100%;padding:10px 11px;border-radius:11px;border:1px solid #29384d;background:rgba(5,12,20,.76);color:#fff;outline:none;transition:.16s}.input:focus,.select:focus,.ta:focus{border-color:rgba(99,102,241,.6);box-shadow:0 0 0 4px rgba(99,102,241,.10)}.ta{min-height:110px;resize:vertical}
.form{display:grid;grid-template-columns:repeat(2,1fr);gap:11px}.span2{grid-column:span 2}.table{width:100%;border-collapse:separate;border-spacing:0}.table th,.table td{padding:11px 10px;border-bottom:1px solid rgba(148,163,184,.08);text-align:left;font-size:11px}.table th{color:#9eacc0;text-transform:uppercase;letter-spacing:.08em;font-size:9px;background:#0a111b}.scroll{overflow:auto}
.kan{display:grid;grid-template-columns:repeat(5,250px);gap:11px;overflow:auto;padding-bottom:2px}.col{background:rgba(6,13,21,.72);border:1px solid var(--line);border-radius:15px;padding:11px;min-height:250px}.notice{border:1px solid var(--line);border-radius:13px;padding:12px;background:rgba(9,19,31,.82);margin:8px 0}.timeline{padding-left:19px;border-left:1px solid #263448}.event{margin-bottom:15px}
.search{position:fixed;inset:0;background:rgba(1,4,8,.72);backdrop-filter:blur(12px);display:none;align-items:flex-start;justify-content:center;padding:10vh 16px;z-index:99}.search>div{width:min(860px,100%);background:linear-gradient(180deg,#0d1827,#09111c);border:1px solid #2f425a;border-radius:18px;padding:14px;box-shadow:0 30px 90px rgba(0,0,0,.5)}.result{display:block;padding:11px 12px;border-radius:11px}.result:hover{background:rgba(255,255,255,.05)}
.hero{border:1px solid rgba(99,102,241,.20);background:radial-gradient(700px 280px at 0% 0%,rgba(99,102,241,.18),transparent 62%),linear-gradient(135deg,rgba(13,23,38,.96),rgba(7,14,24,.96));border-radius:22px;padding:22px;margin-bottom:14px;box-shadow:0 24px 70px rgba(0,0,0,.24)}
@keyframes rise{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
@media(max-width:1200px){.g4{grid-template-columns:repeat(2,1fr)}.side{width:232px}.main{margin-left:232px;width:calc(100% - 232px);padding:22px}}
@media(max-width:850px){.shell{display:block}.side{position:relative;width:100%;height:auto;border-right:0;border-bottom:1px solid rgba(148,163,184,.10);padding:12px}.brand{padding-bottom:10px}.nav{display:flex;gap:6px;overflow-x:auto;-webkit-overflow-scrolling:touch;padding-bottom:6px}.nav a{flex:0 0 auto;margin:0;white-space:nowrap}.nav a:hover{transform:none}.side-bottom{margin-top:9px}.side-bottom .profile{display:none}.main{margin:0;width:100%;padding:15px}.top{position:static;flex-direction:column;padding:4px 0 14px}.top h1{font-size:24px}.top-actions{width:100%}.top-actions .btn{flex:1}.g4{grid-template-columns:repeat(2,minmax(0,1fr))}.g3,.g2,.form{grid-template-columns:1fr}.span2{grid-column:auto}.kan{grid-template-columns:repeat(5,220px)}.row{flex-wrap:wrap}.input,.select,.ta{font-size:16px}}
"""

def cx():
    c = pulse_sqlite.connect(DB_PATH, timeout=3)
    c.execute("PRAGMA busy_timeout=3000")
    return c


def mark_training_assignment_result(training_id, user_id, passed: bool) -> int:
    """Compatibility facade for existing Cog callers."""
    return _mark_training_assignment_result(training_id, user_id, passed, db_path=DB_PATH)


def init_db():
    with cx() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS suite_members(user_id TEXT PRIMARY KEY,joined_at TEXT,archived_at TEXT,last_seen TEXT,internal_rating INTEGER DEFAULT 80,notes TEXT DEFAULT '',probation_end TEXT);
        CREATE TABLE IF NOT EXISTS suite_promotions(id TEXT PRIMARY KEY,target_id TEXT,target_name TEXT,current_role TEXT,current_role_id TEXT,target_role TEXT,target_role_id TEXT,reason TEXT,performance TEXT,activity TEXT,warnings TEXT,score INTEGER DEFAULT 0,status TEXT DEFAULT 'pending',required_approvals INTEGER DEFAULT 1,approvals_json TEXT DEFAULT '[]',created_by_id TEXT,created_by_name TEXT,decision_note TEXT DEFAULT '',created_at TEXT,updated_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_schedule(id TEXT PRIMARY KEY,guild_id TEXT,date TEXT,shift_name TEXT,start_time TEXT,end_time TEXT,assignee_id TEXT,assignee_name TEXT,created_by_id TEXT,created_by_name TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_schedule_swap_requests(
            id TEXT PRIMARY KEY,guild_id TEXT NOT NULL,request_shift_id TEXT NOT NULL,target_shift_id TEXT NOT NULL,
            requester_id TEXT NOT NULL,requester_name TEXT NOT NULL,target_id TEXT NOT NULL,target_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending_peer',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
            decided_by_id TEXT,decided_by_name TEXT,decision_note TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_suite_schedule_swap_status
            ON suite_schedule_swap_requests(guild_id,status,created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_suite_schedule_swap_requester
            ON suite_schedule_swap_requests(guild_id,requester_id,created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_suite_schedule_swap_target
            ON suite_schedule_swap_requests(guild_id,target_id,status,created_at DESC);
        CREATE TABLE IF NOT EXISTS suite_events(id TEXT PRIMARY KEY,guild_id TEXT,title TEXT,kind TEXT,start_at TEXT,end_at TEXT,description TEXT,member_id TEXT,created_by_id TEXT,created_by_name TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_interviews(id TEXT PRIMARY KEY,application_id TEXT,applicant_id TEXT,applicant_name TEXT,scores_json TEXT,overall INTEGER,recommendation TEXT,notes TEXT,interviewer_id TEXT,interviewer_name TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_training_assignments(id TEXT PRIMARY KEY,training_id TEXT,user_id TEXT,user_name TEXT,status TEXT,assigned_by_id TEXT,assigned_by_name TEXT,assigned_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_task_meta(task_id TEXT PRIMARY KEY,board_status TEXT DEFAULT 'backlog',assignees_json TEXT DEFAULT '[]',checklist_json TEXT DEFAULT '[]',comments_json TEXT DEFAULT '[]',attachments_json TEXT DEFAULT '[]',updated_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_cases(id TEXT PRIMARY KEY,reporter_id TEXT,reporter_name TEXT,category TEXT,description TEXT,status TEXT DEFAULT 'open',priority TEXT DEFAULT 'normal',assignee_id TEXT,assignee_name TEXT,created_at TEXT,updated_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_actions(id TEXT PRIMARY KEY,kind TEXT,payload_json TEXT,status TEXT,created_by_id TEXT,created_by_name TEXT,approved_by_id TEXT,approved_by_name TEXT,created_at TEXT,updated_at TEXT);
        CREATE TABLE IF NOT EXISTS suite_audit(id TEXT PRIMARY KEY,guild_id TEXT,occurred_at TEXT,actor_id TEXT,actor_name TEXT,target_id TEXT,target_name TEXT,action TEXT,details TEXT,request_id TEXT,prev_hash TEXT,hash TEXT);
        CREATE TABLE IF NOT EXISTS suite_achievements(key TEXT,user_id TEXT,unlocked_at TEXT,PRIMARY KEY(key,user_id));
        CREATE TABLE IF NOT EXISTS suite_settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE INDEX IF NOT EXISTS idx_suite_audit_time ON suite_audit(occurred_at DESC);
        CREATE INDEX IF NOT EXISTS idx_suite_schedule_date ON suite_schedule(date);
        CREATE TABLE IF NOT EXISTS suite_schedule_minimums(id TEXT PRIMARY KEY,guild_id TEXT NOT NULL,weekday INTEGER,start_time TEXT NOT NULL,end_time TEXT NOT NULL,min_staff INTEGER NOT NULL,created_by_id TEXT,created_by_name TEXT,created_at TEXT);
        CREATE INDEX IF NOT EXISTS idx_suite_schedule_minimums_guild ON suite_schedule_minimums(guild_id);
        """)

def setting(key,default=None):
    with cx() as c:r=c.execute("SELECT value FROM suite_settings WHERE key=?",(key,)).fetchone()
    if not r:return default
    try:return json.loads(r[0])
    except Exception:return r[0]

def set_setting(key,value):
    with cx() as c:c.execute("INSERT OR REPLACE INTO suite_settings(key,value) VALUES(?,?)",(key,json.dumps(value,ensure_ascii=False)))

def seed():
    vals={"emergency_lock":False,"command_roles":{},"weekly_goal_hours":3.0,"shift_reminder_minutes":shift_reminders_logic.DEFAULT_LEAD_MINUTES,"report_channel_id":safe_int("PULSE_REPORT_CHANNEL_ID", 0, 0, 2**63 - 1),"last_daily":"","last_weekly":""}
    for k,v in vals.items():
        if setting(k,None) is None:set_setting(k,v)

def now():return datetime.now(timezone.utc)
def iso():return now().isoformat(timespec="seconds")

ACTION_TTL_HOURS = 24  # DISC-2: lifetime of an action that waits for its second approval

def action_expired(created_at, ttl_hours: int = ACTION_TTL_HOURS) -> bool:
    """True when a pending action is older than its lifetime (or its timestamp is unreadable: fail closed)."""
    try:
        created = datetime.fromisoformat(str(created_at))
        if created.tzinfo is None:
            created = created.replace(tzinfo=now().tzinfo)
        return now() - created > timedelta(hours=ttl_hours)
    except (TypeError, ValueError):
        return True
def _schedule_interval(row):
    """Parse local BOCHUM-RP shift times into UTC, rejecting ambiguous/nonexistent DST hours."""
    day = datetime.strptime(str(row["date"]), "%Y-%m-%d").date()
    start_time = datetime.strptime(str(row["start_time"]), "%H:%M").time()
    end_time = datetime.strptime(str(row["end_time"]), "%H:%M").time()
    zone = ZoneInfo("Europe/Berlin")

    def as_utc(local_day, local_time):
        wall_time = datetime.combine(local_day, local_time)
        first = wall_time.replace(tzinfo=zone, fold=0)
        first_roundtrip = first.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if first_roundtrip != wall_time:
            raise ValueError("Die Schicht enthält eine Uhrzeit, die durch die Zeitumstellung nicht existiert.")
        second = wall_time.replace(tzinfo=zone, fold=1)
        if second.utcoffset() != first.utcoffset():
            second_roundtrip = second.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
            if second_roundtrip == wall_time:
                raise ValueError("Die Schicht enthält eine doppelte Uhrzeit während der Zeitumstellung.")
        return first.astimezone(timezone.utc)

    end_day = day + timedelta(days=1) if end_time <= start_time else day
    start = as_utc(day, start_time)
    end = as_utc(end_day, end_time)
    if end <= start:
        raise ValueError("Die Schicht hat keine gültige zeitliche Dauer.")
    return start, end


def _intervals_overlap(left, right):
    return left[0] < right[1] and right[0] < left[1]


def create_schedule_swap_request(guild_id, request_shift_id, target_shift_id, requester_id, requester_name):
    """Create a peer-confirmed swap request for two future shifts in the same guild."""
    request_shift_id = str(request_shift_id or "").strip()
    target_shift_id = str(target_shift_id or "").strip()
    requester_id = str(requester_id or "")
    if not request_shift_id or not target_shift_id or request_shift_id == target_shift_id:
        raise ValueError("Bitte zwei unterschiedliche Schichten auswählen.")
    with cx() as connection:
        connection.execute("BEGIN IMMEDIATE")
        own = connection.execute(
            "SELECT * FROM suite_schedule WHERE id=? AND guild_id=?",
            (request_shift_id, str(guild_id)),
        ).fetchone()
        target = connection.execute(
            "SELECT * FROM suite_schedule WHERE id=? AND guild_id=?",
            (target_shift_id, str(guild_id)),
        ).fetchone()
        if not own or not target:
            raise ValueError("Eine der ausgewählten Schichten wurde nicht gefunden.")
        if str(own["assignee_id"] or "") != requester_id:
            raise PermissionError("Du kannst nur deine eigenen Schichten zum Tausch anbieten.")
        target_id = str(target["assignee_id"] or "")
        if not target_id or target_id == requester_id:
            raise ValueError("Die Gegenschicht muss einem anderen Teammitglied zugewiesen sein.")
        own_interval = _schedule_interval(dict(own))
        target_interval = _schedule_interval(dict(target))
        current = now()
        if own_interval[0] <= current or target_interval[0] <= current:
            raise ValueError("Nur zukünftige Schichten können getauscht werden.")
        duplicate = connection.execute(
            """SELECT 1 FROM suite_schedule_swap_requests
               WHERE guild_id=? AND status IN ('pending_peer','pending_manager')
                 AND ((request_shift_id=? AND target_shift_id=?) OR
                      (request_shift_id=? AND target_shift_id=?))
               LIMIT 1""",
            (str(guild_id), request_shift_id, target_shift_id, target_shift_id, request_shift_id),
        ).fetchone()
        if duplicate:
            raise ValueError("Für diese Schichten besteht bereits eine offene Tauschanfrage.")
        request_id = "swap_" + uuid.uuid4().hex[:12]
        timestamp = iso()
        connection.execute(
            """INSERT INTO suite_schedule_swap_requests
               (id,guild_id,request_shift_id,target_shift_id,requester_id,requester_name,
                target_id,target_name,status,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,'pending_peer',?,?)""",
            (
                request_id, str(guild_id), request_shift_id, target_shift_id,
                requester_id, str(requester_name or "Teammitglied")[:100],
                target_id, str(target["assignee_name"] or "Teammitglied")[:100],
                timestamp, timestamp,
            ),
        )
        return request_id


def schedule_swap_requests(guild_id, user_id=None, status=None, limit=50):
    query = """SELECT r.*,a.date AS request_date,a.shift_name AS request_shift_name,
                      a.start_time AS request_start,a.end_time AS request_end,
                      b.date AS target_date,b.shift_name AS target_shift_name,
                      b.start_time AS target_start,b.end_time AS target_end
               FROM suite_schedule_swap_requests r
               LEFT JOIN suite_schedule a ON a.id=r.request_shift_id AND a.guild_id=r.guild_id
               LEFT JOIN suite_schedule b ON b.id=r.target_shift_id AND b.guild_id=r.guild_id
               WHERE r.guild_id=?"""
    params = [str(guild_id)]
    if user_id is not None:
        query += " AND (r.requester_id=? OR r.target_id=?)"
        params.extend([str(user_id), str(user_id)])
    if status:
        statuses = [status] if isinstance(status, str) else list(status)
        statuses = [str(value) for value in statuses if str(value) in {
            "pending_peer", "pending_manager", "approved", "rejected", "cancelled"
        }]
        if not statuses:
            return []
        marks = ",".join("?" for _ in statuses)
        query += f" AND r.status IN ({marks})"
        params.extend(statuses)
    query += " ORDER BY r.created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 100)))
    with cx() as connection:
        return [dict(row) for row in connection.execute(query, params).fetchall()]


def respond_schedule_swap_request(request_id, guild_id, target_user_id, accepted):
    """Only the person receiving the proposed shift can accept or reject it."""
    with cx() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT * FROM suite_schedule_swap_requests WHERE id=? AND guild_id=?",
            (str(request_id), str(guild_id)),
        ).fetchone()
        if not row or str(row["target_id"]) != str(target_user_id):
            raise PermissionError("Diese Tauschanfrage gehört nicht zu deinem Konto.")
        if row["status"] != "pending_peer":
            raise ValueError("Diese Tauschanfrage wurde bereits beantwortet.")
        status = "pending_manager" if accepted else "rejected"
        connection.execute(
            "UPDATE suite_schedule_swap_requests SET status=?,updated_at=?,decision_note=? WHERE id=? AND status='pending_peer'",
            (status, iso(), "Gegenseite hat zugestimmt." if accepted else "Gegenseite hat abgelehnt.", str(request_id)),
        )
        return status


def _member_has_schedule_conflict(connection, guild_id, member_id, proposed_interval, excluded_ids):
    marks = ",".join("?" for _ in excluded_ids)
    rows = connection.execute(
        f"""SELECT * FROM suite_schedule WHERE guild_id=? AND assignee_id=?
            AND id NOT IN ({marks})""",
        [str(guild_id), str(member_id), *[str(value) for value in excluded_ids]],
    ).fetchall()
    for row in rows:
        try:
            if _intervals_overlap(proposed_interval, _schedule_interval(dict(row))):
                return True
        except (KeyError, TypeError, ValueError):
            # Unknown existing schedule times cannot be safely declared non-conflicting.
            raise ValueError("Ein bestehender Dienst konnte zeitlich nicht geprüft werden.")
    return False


def decide_schedule_swap_request(request_id, guild_id, actor_id, actor_name, approve, note=""):
    """Manager decision; approval atomically swaps both owners after schedule/conflict checks."""
    with cx() as connection:
        connection.execute("BEGIN IMMEDIATE")
        request = connection.execute(
            "SELECT * FROM suite_schedule_swap_requests WHERE id=? AND guild_id=?",
            (str(request_id), str(guild_id)),
        ).fetchone()
        if not request:
            raise ValueError("Tauschanfrage nicht gefunden.")
        if request["status"] != "pending_manager":
            raise ValueError("Die Gegenseite muss erst zustimmen; die Anfrage ist nicht entscheidungsreif.")
        if not approve:
            connection.execute(
                """UPDATE suite_schedule_swap_requests
                   SET status='rejected',updated_at=?,decided_by_id=?,decided_by_name=?,decision_note=?
                   WHERE id=? AND status='pending_manager'""",
                (iso(), str(actor_id), str(actor_name or "Leitung")[:100], str(note or "Abgelehnt")[:500], str(request_id)),
            )
            return {"status": "rejected", "request": dict(request)}

        own = connection.execute(
            "SELECT * FROM suite_schedule WHERE id=? AND guild_id=?",
            (str(request["request_shift_id"]), str(guild_id)),
        ).fetchone()
        target = connection.execute(
            "SELECT * FROM suite_schedule WHERE id=? AND guild_id=?",
            (str(request["target_shift_id"]), str(guild_id)),
        ).fetchone()
        if not own or not target:
            raise ValueError("Eine der Schichten existiert nicht mehr.")
        if (str(own["assignee_id"] or "") != str(request["requester_id"])
                or str(target["assignee_id"] or "") != str(request["target_id"])):
            raise ValueError("Die Schichtzuweisung hat sich seit der Anfrage geändert.")
        own_interval = _schedule_interval(dict(own))
        target_interval = _schedule_interval(dict(target))
        current = now()
        if own_interval[0] <= current or target_interval[0] <= current:
            raise ValueError("Eine Schicht liegt inzwischen in der Vergangenheit.")
        excluded = [str(own["id"]), str(target["id"])]
        if _member_has_schedule_conflict(connection, guild_id, request["target_id"], own_interval, excluded):
            raise ValueError("Das neue Zeitfenster überschneidet sich mit einem anderen Dienst der Gegenseite.")
        if _member_has_schedule_conflict(connection, guild_id, request["requester_id"], target_interval, excluded):
            raise ValueError("Das neue Zeitfenster überschneidet sich mit einem deiner anderen Dienste.")

        first = connection.execute(
            """UPDATE suite_schedule SET assignee_id=?,assignee_name=?
               WHERE id=? AND guild_id=? AND assignee_id=?""",
            (str(request["target_id"]), str(target["assignee_name"]), str(own["id"]),
             str(guild_id), str(request["requester_id"])),
        )
        second = connection.execute(
            """UPDATE suite_schedule SET assignee_id=?,assignee_name=?
               WHERE id=? AND guild_id=? AND assignee_id=?""",
            (str(request["requester_id"]), str(own["assignee_name"]), str(target["id"]),
             str(guild_id), str(request["target_id"])),
        )
        if first.rowcount != 1 or second.rowcount != 1:
            raise ValueError("Die Schichtzuweisung wurde parallel geändert; bitte erneut prüfen.")
        connection.execute(
            """UPDATE suite_schedule_swap_requests
               SET status='approved',updated_at=?,decided_by_id=?,decided_by_name=?,decision_note=?
               WHERE id=? AND status='pending_manager'""",
            (iso(), str(actor_id), str(actor_name or "Leitung")[:100],
             str(note or "Schichttausch genehmigt")[:500], str(request_id)),
        )
        connection.execute(
            """UPDATE suite_schedule_swap_requests
               SET status='cancelled',updated_at=?,decision_note='Schicht wurde durch einen anderen Tausch geändert.'
               WHERE guild_id=? AND id!=? AND status IN ('pending_peer','pending_manager')
                 AND (request_shift_id IN (?,?) OR target_shift_id IN (?,?))""",
            (iso(), str(guild_id), str(request_id), *excluded, *excluded),
        )
        return {"status": "approved", "request": dict(request)}


def cancel_schedule_swap_request(request_id, guild_id, requester_id):
    with cx() as connection:
        result = connection.execute(
            """UPDATE suite_schedule_swap_requests SET status='cancelled',updated_at=?,
               decision_note='Vom Antragsteller zurückgezogen.'
               WHERE id=? AND guild_id=? AND requester_id=? AND status IN ('pending_peer','pending_manager')""",
            (iso(), str(request_id), str(guild_id), str(requester_id)),
        )
        return result.rowcount == 1


def local(v):
    if not v:return None
    try:
        x=datetime.fromisoformat(str(v).replace("Z","+00:00"));return x if x.tzinfo else x.replace(tzinfo=timezone.utc)
    except Exception:return None
def esc(v):
    import html
    return html.escape("" if v is None else str(v),quote=True)
def secfmt(s):
    s=max(0,int(s or 0));return f"{s//3600}h {(s%3600)//60}m"

def members(guild,web,config=None):
    # Accept a shared snapshot so callers that also calculate permissions do not
    # reread the JSON configuration for every member.
    config = web.load_config() if config is None else config
    ids={int(x) for x in config.get("team_role_ids",[])}
    return [m for m in guild.members if not m.bot and any(r.id in ids for r in m.roles)]

def managers(guild,web):
    config = web.load_config()
    out=[]
    for m in members(guild,web,config=config):
        p,_=web.compute_perms(guild,m.id,config)
        if p.get("can_promote") or p.get("is_admin"):out.append(m)
    return out

def member_row(uid):
    with cx() as c:r=c.execute("SELECT * FROM suite_members WHERE user_id=?",(str(uid),)).fetchone()
    return dict(r) if r else None

def member_rows():
    """Load the small suite member directory once for list pages."""
    with cx() as c:
        rows=c.execute("SELECT * FROM suite_members").fetchall()
    return {str(row["user_id"]): dict(row) for row in rows}

def upsert_member(m):
    joined = iso()
    with cx() as c:
        if c.execute("SELECT 1 FROM suite_members WHERE user_id=?", (str(m.id),)).fetchone():
            c.execute("UPDATE suite_members SET last_seen=?,archived_at=NULL WHERE user_id=?", (joined, str(m.id)))
        else:
            c.execute(
                "INSERT INTO suite_members(user_id,joined_at,last_seen,internal_rating,notes,probation_end) VALUES(?,?,?,?,?,?)",
                (str(m.id), joined, joined, 80, "", (now()+timedelta(days=PROBATION_DAYS)).isoformat(timespec="seconds"))
            )

def upsert_members_batch(member_rows):
    """Synchronisiert Teammitglieder in einer einzigen SQLite-Transaktion."""
    if not member_rows:
        return 0
    with cx() as c:
        for uid, joined_at, probation_end in member_rows:
            row = c.execute("SELECT 1 FROM suite_members WHERE user_id=?", (str(uid),)).fetchone()
            if row:
                c.execute(
                    "UPDATE suite_members SET last_seen=?,archived_at=NULL WHERE user_id=?",
                    (joined_at, str(uid))
                )
            else:
                c.execute(
                    "INSERT INTO suite_members(user_id,joined_at,last_seen,internal_rating,notes,probation_end) VALUES(?,?,?,?,?,?)",
                    (str(uid), joined_at, joined_at, 80, "", probation_end)
                )
    return len(member_rows)

def warns(m,web,team_data=None):
    """Read a team record from an optional per-request snapshot to avoid repeated file loads."""
    td=team_data if team_data is not None else web.load_json(web.DATA_FILE,{})
    return web.active_warns(web.user_entry(td,str(m.id)))

def total_time(m,web,shift_state=None,credited_totals=None):
    uid=str(m.id);s=shift_state if shift_state is not None else web.load_shift_state()
    active=s.get("active_shifts",{}).get(uid)
    if credited_totals is not None:
        total=credited_totals.get(uid,0)
    elif "history" in s:
        total=sum(web.credited_shift_seconds(x) for x in s.get("history",[])
                  if isinstance(x,dict) and str(x.get("mod_id"))==uid)
    else:
        total=web.shift_total_credited_seconds(uid)
    return total+(web.shift_elapsed(active) if active else 0)

def weekly(m,web,shift_state=None,weekly_totals=None):
    uid=str(m.id);s=shift_state if shift_state is not None else web.load_shift_state()
    if weekly_totals is not None:
        return web.calculate_weekly_seconds_from_totals(uid,weekly_totals,s.get("active_shifts",{}))
    return (web.calculate_weekly_seconds(uid,s.get("history",[]),s.get("active_shifts",{}))
            if "history" in s else web.calculate_weekly_seconds_for_member(uid,s.get("active_shifts",{})))

def team_score(m,web,task_rows=None,ticket_rows=None,team_data=None,*,shift_state=None,weekly_totals=None,
               task_totals=None,ticket_totals=None,passed_attempts=None,weekly_goal_seconds=None):
    uid=str(m.id)
    w=weekly(m,web,shift_state,weekly_totals)
    goal=max(1,float(setting("weekly_goal_hours",3))*3600) if weekly_goal_seconds is None else max(1,float(weekly_goal_seconds))
    activity=min(100,int(w/goal*100))
    if task_totals is not None:
        task_count,done=task_totals.get(uid,(0,0))
        reliability=100 if not task_count else int(done/task_count*100)
    else:
        ts=(
            db.list_tasks(assignee_id=m.id,limit=1000,include_archived=True)
            if task_rows is None
            else [t for t in task_rows if str(t.get("assignee_id"))==uid]
        )
        done=sum(t.get("status") in {"done","archived"} for t in ts)
        reliability=100 if not ts else int(done/len(ts)*100)
    if ticket_totals is not None:
        closed_tickets=ticket_totals.get(uid,0)
    else:
        ticket_source=db.list_tickets(limit=2000) if ticket_rows is None else ticket_rows
        closed_tickets=sum(1 for t in ticket_source
                           if str(t.get("claimed_by_id"))==uid and t.get("status")=="closed")
    support=min(100,closed_tickets*5)
    discipline=max(0,100-len(warns(m,web,team_data))*30)
    passed=(passed_attempts.get(uid,0) if passed_attempts is not None
            else sum(1 for x in db.attempts(user_id=m.id,limit=200) if x.get("passed")))
    training=min(100,passed*25)
    return {"score":int(activity*.30+reliability*.20+support*.15+discipline*.20+training*.15),
            "activity":activity,"reliability":reliability,"support":support,"discipline":discipline,"training":training}

def rank_progress(m,web):
    ids={int(x) for x in web.load_config().get("team_role_ids",[])};rs=sorted([r for r in m.guild.roles if r.id in ids],key=lambda r:r.position)
    if not rs:return 50
    idx=max([i for i,r in enumerate(rs) if r in m.roles],default=0);return min(100,int(idx/max(1,len(rs)-1)*65+team_score(m,web)["score"]*.35))

def audit(gid,actor_id,actor_name,target_id,target_name,action,details):
    rid="ACT-"+uuid.uuid4().hex[:4].upper();eid="audit_"+uuid.uuid4().hex[:10];at=iso()
    with cx() as c:
        p=c.execute("SELECT hash FROM suite_audit ORDER BY rowid DESC LIMIT 1").fetchone();prev=p[0] if p else "GENESIS"
        raw="|".join(map(str,[eid,gid,at,actor_id,actor_name,target_id or "",target_name or "",action,details[:3000],rid,prev]));h=hashlib.sha256(raw.encode()).hexdigest()
        c.execute("INSERT INTO suite_audit VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(eid,str(gid),at,str(actor_id),actor_name,str(target_id or ""),target_name or "",action,details[:3000],rid,prev,h))
    try:db.record_event(action,"suite",target_id,actor_id,actor_name,{"request_id":rid,"details":details},correlation_id=rid)
    except Exception:pass
    return rid

def audit_ok():
    with cx() as c:rows=[dict(x) for x in c.execute("SELECT * FROM suite_audit ORDER BY rowid").fetchall()]
    prev="GENESIS"
    for i,r in enumerate(rows,1):
        raw="|".join(map(str,[r["id"],r["guild_id"],r["occurred_at"],r["actor_id"],r["actor_name"],r["target_id"],r["target_name"],r["action"],r["details"],r["request_id"],prev]))
        if r["prev_hash"]!=prev or r["hash"]!=hashlib.sha256(raw.encode()).hexdigest():return False,i
        prev=r["hash"]
    return True,len(rows)

AUDIT_LIST_LIMIT=5000  # U-05: the page is paginated now, so more history is reachable than the former 1000/500

def audit_rows(q="", *, perms=None):
    from pulse_audit_access import can_view_action
    """Suite audit chain, newest first, optionally filtered by a search text."""
    with cx() as c:rows=[dict(x) for x in c.execute("SELECT * FROM suite_audit ORDER BY rowid DESC LIMIT ?",(AUDIT_LIST_LIMIT,)).fetchall()]
    q=(q or "").lower()
    return [
        x for x in rows if can_view_action(x.get("action"), perms)
        and (not q or q in json.dumps(x, ensure_ascii=False).lower())
    ]

def legacy_audit_rows(q="", *, perms=None):
    from pulse_audit_access import can_view_action
    """Older dashboard actions from audit_logs.json, newest first."""
    source=__import__("webserver").load_json(__import__("webserver").AUDIT_FILE,[])
    rows=[x for x in source[-AUDIT_LIST_LIMIT:] if isinstance(x,dict)][::-1] if isinstance(source,list) else []
    q=(q or "").lower()
    return [
        x for x in rows if can_view_action(x.get("action"), perms)
        and (not q or q in json.dumps(x, ensure_ascii=False).lower())
    ]

def auth(request,session,manager=False,perm="can_view_dashboard"):
    web=__import__("webserver");ctx=web.auth(request,session,perm=None if manager else perm)
    if manager and not (ctx.perms.get("can_promote") or ctx.perms.get("is_admin")):raise HTTPException(403,"Nur Führungskräfte.")
    if ctx.member:upsert_member(ctx.member)
    return ctx

def can_edit_task(ctx,t):
    """Wie /tasks/update (pulse_pro): Aufgabenverwaltung/Führung/Admin oder die zugewiesene Person."""
    p=ctx.perms
    return bool(p.get("can_manage_tasks") or p.get("can_promote") or p.get("is_admin") or str(t.get("assignee_id") or "")==str(ctx.user["id"]))

def allowed(i,key,web):
    if not i.guild or not isinstance(i.user,discord.Member):return False
    p,_=web.compute_perms(i.guild,i.user.id,web.load_config())
    if p.get("is_admin") and key not in {"warn", "warns", "warn-remove"}:return True
    # During a warning-abuse lockout, prevent rank changes, kicks and warn withdrawal
    # from being used as an alternate route around the temporary safety restriction.
    if key in {"warn-remove","server-exit","team-exit","kick","team-kick","promote","demote"}:
        safety_state = web.pulse_db.get_team_safety_state(i.guild.id, i.user.id)
        if safety_state and safety_state.get("locked"):
            decision = web.pulse_db.check_team_safety_action(i.guild.id, i.user.id, key)
            # allowed() is synchronous, so schedule the Discord-side lockout alert /
            # automatic team-role removal on the active gateway event loop.
            try:
                from pulse_tasks import spawn  # P-07: referenced and logged, not fire-and-forget
                spawn(
                    web._notify_team_safety_incident(
                        i.guild, i.user, i.user, web.load_config(), decision,
                        source=f"Slash /{key}",
                    ),
                    name="team-safety-incident",
                    critical=True,
                )
            except RuntimeError:
                pass
            return False
    if key in {"warn", "warns", "warn-remove"}:
        return bool(p.get("can_manage_team_warnings"))
    need={"warn":"can_manage_team_warnings","warns":"can_manage_team_warnings","warn-remove":"can_manage_team_warnings","server-exit":"can_promote","team-exit":"can_promote","kick":"can_promote","team-kick":"can_promote","promote":"can_promote","demote":"can_promote","team-ping":"can_promote","pulse-ticket":"can_manage_tickets","melden":"can_view_dashboard","pulse-panel":"can_view_dashboard","pulse-lock":"is_admin","pulse-unlock":"is_admin","pulse-permission":"is_admin","activity-check":"can_view_dashboard","pulse-suite":"can_view_dashboard"}.get(key,"can_view_dashboard")
    rm=setting("command_roles",{}) or {};ids={int(x) for x in rm.get(key,[]) if str(x).isdigit()}
    return bool(p.get(need)) or any(r.id in ids for r in i.user.roles)

def locked():return bool(setting("emergency_lock",False))

def action_record(kind,payload,actor):
    aid="ACT-"+uuid.uuid4().hex[:8].upper()
    with cx() as c:c.execute("INSERT INTO suite_actions(id,kind,payload_json,status,created_by_id,created_by_name,approved_by_id,approved_by_name,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(aid,kind,json.dumps(payload,ensure_ascii=False),"awaiting_second",str(actor.id),actor.display_name,"","",iso(),iso()))
    return aid

def nav(active, manager=False):
    items=[("suite","/suite","⌂ Command Center"),("team","/suite/team","👥 Teamakten"),("time","/suite/time","⏱ Dienstzeit"),("schedule","/suite/schedule","🗓 Dienstplan"),("myschedule","/suite/my-schedule","👤 Mein Dienstplan"),("calendar","/suite/calendar","📅 Kalender"),("apps","/suite/applications","📝 Recruiting"),("interviews","/suite/interviews","🎤 Gespräche"),("training","/suite/training","🎓 Schulungen"),("tasks","/suite/tasks","📋 Aufgaben"),("news","/suite/news","📢 Team-News"),("audit","/suite/audit","🛡 Audit"),("search","/suite/search","⌕ Suche"),("cases","/suite/cases","🚨 Meldungen"),("ach","/suite/achievements","🏆 Erfolge")]
    if manager:
        items.insert(4,("forecast","/suite/forecast","📈 Personalbedarf"))
    if not manager:
        # Hide restricted personnel files and leadership controls from ordinary dashboard users.
        items=[item for item in items if item[0] not in {"suite","team","apps","interviews","training","audit","cases","ach","forecast"}]
    return "".join('<a class="{}" href="{}">{}</a>'.format("active" if k==active else "",p,label) for k,p,label in items)

def page(ctx,active,title,subtitle,body,js=""):
    """Render a Suite page inside the shared Pulse shell (one navigation, light/dark)."""
    web=__import__("webserver")
    from pulse_design import legacy_page
    perms=getattr(ctx,"perms",{}) or {}
    has_leadership=bool(perms.get("can_promote") or perms.get("is_admin"))
    top_actions=(
        '<button class=btn onclick=openSearch()>⌕ Suche</button><a class=btn href=/ultimate>⚡ Command Center</a><a class="btn primary" href=/suite>Führung</a>'
        if has_leadership else
        '<button class=btn onclick=openSearch()>⌕ Suche</button><a class="btn primary" href=/suite/tasks>Meine Aufgaben</a><a class=btn href=/suite/my-schedule>Mein Dienstplan</a>'
    )
    # Suite search stays available via its button; Ctrl+K opens the shared command palette.
    scripts=(
        """<div id=search class=pulse-search-overlay><div><div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px"><div><div class="kicker" style="font-size:10px;letter-spacing:.16em;text-transform:uppercase;color:var(--muted)">Pulse Search</div><b>Alles im TeamOS finden</b></div><button class="pulse-btn ghost" onclick=closeSearch()>Esc</button></div><input id=sq class=pulse-input placeholder="Teamler, ID, Warn-ID, Ticket, Aufgabe, Bewerbung, Audit, Roblox …" oninput=doSearch(this.value)><div id=sr style="margin-top:8px"></div></div></div><script>
function openSearch(){document.getElementById('search').style.display='flex';document.getElementById('sq').focus()}
function closeSearch(){document.getElementById('search').style.display='none'}
document.addEventListener('keydown',e=>{if(e.key=='Escape')closeSearch()})
document.getElementById('search').addEventListener('click',e=>{if(e.target.id=='search')closeSearch()})
async function doSearch(q){if(q.trim().length<2){document.getElementById('sr').innerHTML='';return}document.getElementById('sr').innerHTML='<div class="pulse-empty">Suche…</div>';try{let d=await (await fetch('/suite/api/search?q='+encodeURIComponent(q))).json();const h=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),u=v=>String(v||'').startsWith('/')&&!String(v).startsWith('//')?String(v):'#';document.getElementById('sr').innerHTML=(d.results||[]).map(x=>'<a class=result href="'+h(u(x.url))+'"><b>'+h(x.title)+'</b><div class="text-[11px] text-slate-400">'+h(x.type)+' · '+h(x.meta)+'</div></a>').join('')||'<div class="pulse-empty">Keine Treffer.</div>'}catch(e){document.getElementById('sr').innerHTML='<div class="pulse-empty">Suche nicht verfügbar.</div>'}}
"""
        + js
        + """</script>"""
    )
    return legacy_page(web,ctx,"s:"+str(active),title,subtitle,body,actions=top_actions,scripts=scripts,kicker="Pulse TeamOS · Operations Suite")


_ROUTES=False
def register_routes():
    global _ROUTES
    if _ROUTES:return
    webserver=__import__("webserver");app=webserver.app;init_db();seed()

    from cogs.pulse_suite_routes.leadership import register as _register_leadership
    _register_leadership(app, webserver)
    from cogs.pulse_suite_routes.schedule import register as _register_schedule
    _register_schedule(app, webserver)
    from cogs.pulse_suite_routes.staffing import register as _register_staffing
    _register_staffing(app)
    from cogs.pulse_suite_routes.calendar import register as _register_calendar
    _register_calendar(app, webserver)
    from cogs.pulse_suite_routes.applications import register as _register_applications
    _register_applications(app, webserver)
    from cogs.pulse_suite_routes.promotions import register as _register_promotions
    _register_promotions(app, webserver)
    from cogs.pulse_suite_routes.tasks import register as _register_tasks
    _register_tasks(app, webserver)
    from cogs.pulse_suite_routes.audit import register as _register_audit
    _register_audit(app)
    from cogs.pulse_suite_routes.cases import register as _register_cases
    _register_cases(app, webserver)
    from cogs.pulse_suite_routes.achievements import register as _register_achievements
    _register_achievements(app, webserver)
    _ROUTES=True

def appname(aid,item):return str(item.get("name") or item.get("discord_name") or item.get("username") or aid)

def _promos(status=None):
    with cx() as c:
        q="SELECT * FROM suite_promotions";args=[]
        if status:q+=" WHERE status=?";args.append(status)
        q+=" ORDER BY created_at DESC";return [dict(x) for x in c.execute(q,args).fetchall()]

def search_all(q,ctx):
    from pulse_audit_access import can_view_action
    q=(q or "").lower().strip();web=__import__("webserver");out=[]
    if not q:return out
    for m in members(ctx.guild,web):
        if q in m.display_name.lower() or q in str(m.id):out.append({"type":"Teammitglied","title":m.display_name,"meta":str(m.id),"url":f"/suite/member/{m.id}"})
    td=web.load_json(web.DATA_FILE,{})
    for uid,e in td.items():
        # E-3: warnings (and their reasons) only for the person themself and can_warn/admins.
        if isinstance(e,dict) and web.can_see_warnings(ctx.perms,ctx.user.get("id"),uid):
            for w in e.get("warns_list",[]):
                if q in str(w).lower() or q in str(w.get("id","")).lower():out.append({"type":"Warnung","title":str(w.get("id","Warn")),"meta":str(w.get("reason","")),"url":f"/suite/member/{uid}"})
    if web.can_review_applications(ctx):
        apps=web.load_json(web.APPS_FILE,{})
        for aid,a in apps.items():
            if q in json.dumps(a,ensure_ascii=False).lower():out.append({"type":"Bewerbung","title":appname(aid,a),"meta":aid,"url":f"/suite/applications/{aid}"})
    from pulse_ticket_access import filter_tickets  # AUTHZ-1
    _tp=ctx.perms or {}
    for t in (filter_tickets(ctx,db.list_tickets(limit=3000)) if (_tp.get('can_manage_tickets') or _tp.get('can_promote') or _tp.get('is_admin')) else []):
        if q in json.dumps(t,ensure_ascii=False).lower():out.append({"type":"Ticket","title":f"Ticket {t.get('id')}","meta":str(t.get('category','')),"url":"/tickets"})
    for t in db.list_tasks(limit=3000,include_archived=True):
        if q in json.dumps(t,ensure_ascii=False).lower():out.append({"type":"Aufgabe","title":t.get("title","Aufgabe"),"meta":t.get("id"),"url":"/suite/tasks"})
    searchable_tables = [
        ("suite_events","Kalender","title","/suite/calendar"),
        ("suite_audit","Audit","action","/suite/audit"),
        ("suite_cases","Fall","id","/suite/cases"),
    ]
    if web.can_review_applications(ctx):
        searchable_tables.append(("suite_interviews","Gespräch","applicant_name","/suite/interviews"))
    # AUTHZ-9: cases are a leadership page (manager) -> not searchable for everyone else. The audit trail is a
    # leadership page too; below leadership only recruiters find its recruiting-related rows (see the loop).
    is_lead=bool(ctx.perms.get("can_promote") or ctx.perms.get("is_admin"))
    if not is_lead:
        searchable_tables=[t for t in searchable_tables if t[0]!="suite_cases"]
    with cx() as c:
        for table,typ,col,url in searchable_tables:
            for r in c.execute(f"SELECT * FROM {table} ORDER BY rowid DESC LIMIT 500").fetchall():
                d=dict(r)
                if table == "suite_audit" and not can_view_action(d.get("action"), ctx.perms):
                    continue
                if table in {"suite_audit", "suite_events"}:
                    # Audit actions such as "application_updated" contain no German display
                    # keyword. Classify structured action names as sensitive as well as payloads.
                    recruiting_text = json.dumps(d, ensure_ascii=False).casefold()
                    recruiting_action = str(d.get("action") or d.get("kind") or "").casefold()
                    sensitive_action = any(
                        term in recruiting_action
                        for term in ("application", "bewerbung", "interview", "gespräch", "recruit")
                    )
                    sensitive_payload = any(
                        term in recruiting_text
                        for term in ("bewerbung", "interview", "gespräch", "applicant", "recruit", "application")
                    )
                    recruiting_row = sensitive_action or sensitive_payload
                    can_recruit = web.can_review_applications(ctx)
                    if not can_recruit and recruiting_row:
                        continue
                    if table == "suite_audit" and not is_lead and not (can_recruit and recruiting_row):
                        continue  # AUTHZ-9: no search oracle for the leadership audit trail
                if q in json.dumps(d,ensure_ascii=False).lower():out.append({"type":typ,"title":str(d.get(col,"")),"meta":str(d.get("request_id") or d.get("id") or ""),"url":url})
    if web.can_access_melonly(ctx):
        for x in web.get_melonly_repository().search_payload(q):
            out.append({"type": "Roblox/MOD", "title": str(x.get("target_user", "Spieler")),
                        "meta": str(x.get("roblox_id", "N/A")), "url": "/melonly"})
    # #62: Wissensdatenbank (wie /wiki für alle Dashboard-Nutzer lesbar) sowie – nur Führung – frühere Artikelversionen und das alte Audit.
    try:
        pages=db.wiki_pages()[:300]
        for pg in pages:
            if q in f"{pg.get('title','')} {pg.get('category','')} {pg.get('content','')}".lower():
                out.append({"type":"Wiki","title":str(pg.get("title","")),"meta":str(pg.get("category","")),"url":f"/wiki/{pg.get('id')}"})
        if ctx.perms.get("can_promote") or ctx.perms.get("is_admin"):
            for pg in pages[:100]:
                for ver in db.wiki_page_versions(pg.get("id"),10)[1:]:  # newest = current text, already searched above
                    if q in f"{ver.get('title','')} {ver.get('content','')}".lower():
                        out.append({"type":"Wiki-Version","title":str(ver.get("title","")),"meta":f"Version {ver.get('version_number')}","url":f"/wiki/{pg.get('id')}"})
            for row in legacy_audit_rows(q, perms=ctx.perms)[:30]:
                out.append({"type":"Audit (alt)","title":str(row.get("action","")),"meta":str(row.get("actor") or ""),"url":"/suite/audit"})
    except Exception as exc:  # a search source must never break the whole search
        print(f"⚠️ Suche: Wiki/Audit nicht durchsucht ({type(exc).__name__})")
    seen=set();res=[]
    for x in out:
        k=(x["type"],x["title"],x.get("meta"))
        if k not in seen:seen.add(k);res.append(x)
    return res[:80]

def achievement_texts(team_members, web):
    """Build all team achievement cards from one shared snapshot and one batched write."""
    team_members = list(team_members or ())
    if not team_members:
        return {}

    closed_ticket_counts = db.closed_ticket_totals_by_assignee()
    shift_state = web.load_shift_state()
    credited_totals = web.shift_total_credited_seconds_by_member()
    applications = web.load_json(web.APPS_FILE, {})
    team_data = web.load_json(web.DATA_FILE, {})

    closed_ticket_counts = closed_ticket_counts if isinstance(closed_ticket_counts, dict) else {}
    shift_state = shift_state if isinstance(shift_state, dict) else {}
    credited_totals = credited_totals if isinstance(credited_totals, dict) else {}
    applications = applications if isinstance(applications, dict) else {}
    team_data = team_data if isinstance(team_data, dict) else {}

    application_counts = {}
    for application in applications.values():
        if not isinstance(application, dict):
            continue
        if str(application.get("status")) not in {"accepted", "rejected"}:
            continue
        processor_id = str(application.get("processor_id") or "")
        if processor_id:
            application_counts[processor_id] = application_counts.get(processor_id, 0) + 1

    rendered = {}
    earned_rows = []
    earned_at = iso()

    for member in team_members:
        user_id = str(member.id)
        tickets = int(closed_ticket_counts.get(user_id, 0) or 0)
        hours = total_time(
            member, web, shift_state=shift_state, credited_totals=credited_totals
        ) / 3600
        apps = application_counts.get(user_id, 0)
        clean = not warns(member, web, team_data=team_data)
        items = [
            ("tickets", "🏆", "100 Tickets", tickets >= 100),
            ("hours", "🔥", "50 Dienststunden", hours >= 50),
            ("applications", "⭐", "30 Bewerbungen", apps >= 30),
            ("warnings", "🛡", "0 aktive Warnungen", clean),
        ]
        earned_rows.extend(
            (key, user_id, earned_at)
            for key, _emoji, _name, unlocked in items
            if unlocked
        )
        rendered[user_id] = " · ".join(
            ("✅ " if unlocked else "⏳ ") + emoji + " " + name
            for _key, emoji, name, unlocked in items
        )

    if earned_rows:
        with cx() as connection:
            connection.executemany(
                "INSERT OR IGNORE INTO suite_achievements VALUES(?,?,?)",
                earned_rows,
            )
    return rendered


def achievement_text(member, web):
    """Compatibility wrapper for callers that need a single member's achievement text."""
    return achievement_texts([member], web).get(str(member.id), "")

class _AnsweredResponse:
    """K-09: the click is answered at once; later `response.*` calls of a callback edit that answer instead."""
    def __init__(self,i):self._i=i
    def is_done(self):return True
    async def edit_message(self,**kwargs):return await self._i.edit_original_response(**kwargs)
    async def send_message(self,content=None,**kwargs):
        kwargs.pop("ephemeral",None);return await self._i.followup.send(content,ephemeral=True,**kwargs)
    async def defer(self,**_):return None

class _AnsweredInteraction:
    def __init__(self,i):self._i=i;self.response=_AnsweredResponse(i)
    def __getattr__(self,name):return getattr(self._i,name)

class Confirm(PulseView):
    def __init__(self,owner,callback,key=None,origin=None):
        super().__init__(timeout=45);self.owner=owner;self.cb=callback;self.key=key;self.origin=origin;self.used=False
    async def on_timeout(self):
        # K-09: expired confirmations say so instead of leaving clickable buttons that fail.
        if self.used or self.origin is None:return
        try:await self.origin.edit_original_response(content="⌛ Bestätigung abgelaufen – es wurde nichts ausgeführt.",view=None)
        except (discord.HTTPException,AttributeError):pass
    @discord.ui.button(label="Bestätigen",style=discord.ButtonStyle.danger,emoji="✅")
    async def yes(self,i,b):
        if i.user.id!=self.owner:return await i.response.send_message("Nur der Ersteller kann bestätigen.",ephemeral=True)
        if self.used:return await i.response.send_message("⏳ Wird bereits ausgeführt.",ephemeral=True)
        self.used=True;self.stop()
        if self.key and (locked() or not allowed(i,self.key,__import__("webserver"))):
            return await i.response.edit_message(content="❌ Abgebrochen: Berechtigung fehlt oder Pulse Emergency Lock ist aktiv.",embed=None,view=None)
        await i.response.edit_message(content="⏳ Wird ausgeführt …",embed=None,view=None)
        try:await self.cb(_AnsweredInteraction(i))
        except Exception as e:
            error_id=uuid.uuid4().hex[:6].upper();print(f"❌ Pulse Suite: Bestätigung fehlgeschlagen [Fehler-ID {error_id}]: {type(e).__name__}: {e}")
            try:await i.edit_original_response(content=f"❌ Dabei ist ein Fehler aufgetreten. Fehler-ID **{error_id}** – das Team findet sie im Log.")
            except discord.HTTPException:pass
    @discord.ui.button(label="Abbrechen",style=discord.ButtonStyle.secondary,emoji="❌")
    async def no(self,i,b):
        if i.user.id!=self.owner:return await i.response.send_message("Nur der Ersteller kann abbrechen.",ephemeral=True)
        if self.used:return await i.response.send_message("⏳ Wird bereits ausgeführt.",ephemeral=True)
        self.used=True;await i.response.edit_message(content="❌ Abgebrochen.",embed=None,view=None);self.stop()

def can_access_suite_ticket(guild, member, ticket, web) -> bool:
    """Apply the shared ticket category ACL to persistent Pulse Suite buttons."""
    if guild is None or member is None or not isinstance(ticket, dict):
        return False
    if str(ticket.get("guild_id") or "") != str(guild.id):
        return False
    try:
        from pulse_ticket_access import can_access_ticket

        perms, _ = web.compute_perms(guild, member.id, web.load_config())
        ctx = SimpleNamespace(guild=guild, member=member, perms=perms)
        return can_access_ticket(ctx, ticket)
    except Exception:
        return False


async def suite_ticket_action(i,action,tid):
    web=__import__("webserver")
    if action not in {"claim", "close", "transfer"}:
        return await i.response.send_message("❌ Unbekannte Ticketaktion.",ephemeral=True)
    if not allowed(i,"pulse-ticket",web):
        return await i.response.send_message("❌ Keine Berechtigung.",ephemeral=True)
    ticket=db.get_ticket(ticket_id=str(tid))
    if not can_access_suite_ticket(i.guild,i.user,ticket,web):
        return await i.response.send_message("❌ Ticket nicht gefunden oder keine Berechtigung.",ephemeral=True)

    if action=="claim":
        if not db.claim_ticket(tid,i.user.id,i.user.display_name):
            return await i.response.send_message("❌ Ticket ist geschlossen oder bereits übernommen.",ephemeral=True)
        audit(i.guild.id,i.user.id,i.user.display_name,tid,"","ticket_claimed","Ticket übernommen")
        return await i.response.send_message("✅ Ticket übernommen.",ephemeral=True)

    if action=="close":
        if not db.close_ticket(tid,"Per Discord geschlossen",closed_by_id=i.user.id,closed_by_name=i.user.display_name):
            return await i.response.send_message("❌ Ticket konnte nicht geschlossen werden.",ephemeral=True)
        audit(i.guild.id,i.user.id,i.user.display_name,tid,"","ticket_closed","Ticket geschlossen")
        return await i.response.send_message("✅ Ticket geschlossen.",ephemeral=True)

    eligible = [
        member for member in managers(i.guild,web)
        if member.id != i.user.id
        and allowed(SimpleNamespace(guild=i.guild,user=member),"pulse-ticket",web)
        and can_access_suite_ticket(i.guild,member,ticket,web)
    ]
    if not eligible:
        return await i.response.send_message("❌ Keine andere berechtigte Führungskraft für diese Ticketkategorie.",ephemeral=True)
    loads = db.open_ticket_counts([candidate.id for candidate in eligible], guild_id=i.guild.id)
    member=min(eligible,key=lambda candidate:loads.get(str(candidate.id),0))
    if not db.transfer_ticket(tid,member.id,member.display_name,actor_id=i.user.id,actor_name=i.user.display_name):
        return await i.response.send_message("❌ Ticket konnte nicht übergeben werden (bereits zugewiesen oder geschlossen).",ephemeral=True)
    db.notify(member.id,"👤 Ticket übergeben",f"{tid} wurde dir zugewiesen.","info","/tickets",f"transfer:{tid}:{member.id}",21600)
    audit(i.guild.id,i.user.id,i.user.display_name,tid,"","ticket_transferred",member.display_name)
    return await i.response.send_message("✅ Ticket übergeben.",ephemeral=True)

# K-07: the case ID lives in the custom_id, so the buttons keep working after a restart.
SUITE_TICKET_BUTTONS={"claim":("Ticket übernehmen",discord.ButtonStyle.success,"🎫"),"close":("Schließen",discord.ButtonStyle.danger,"🔒"),"transfer":("Übergeben",discord.ButtonStyle.secondary,"👤")}
SUITE_TICKET_LABEL_ACTIONS={label:action for action,(label,_,_) in SUITE_TICKET_BUTTONS.items()}
SUITE_TICKET_TITLE="🎫 Fall "

class SuiteTicketButton(discord.ui.DynamicItem[discord.ui.Button],template=r"pulse:suite-ticket:(?P<action>claim|close|transfer):(?P<tid>[A-Za-z0-9_-]{1,60})"):
    def __init__(self,action,tid):
        label,style,emoji=SUITE_TICKET_BUTTONS[action]
        super().__init__(discord.ui.Button(label=label,style=style,emoji=emoji,custom_id=f"pulse:suite-ticket:{action}:{tid}"))
        self.action=action;self.tid=tid
    @classmethod
    async def from_custom_id(cls,interaction,item,match):return cls(match["action"],match["tid"])
    async def callback(self,i):await suite_ticket_action(i,self.action,self.tid)

class TicketView(PulseView):
    def __init__(self,tid):
        super().__init__(timeout=None);self.tid=tid
        for action in SUITE_TICKET_BUTTONS:self.add_item(SuiteTicketButton(action,tid))

def legacy_suite_ticket_action(message,custom_id):
    """(action, case id) for a button of a case posted before K-07 (random custom_id), else None."""
    embeds=getattr(message,"embeds",None) or []
    title=str(getattr(embeds[0],"title","") or "") if embeds else ""
    if not title.startswith(SUITE_TICKET_TITLE) or str(custom_id).startswith("pulse:"):return None
    for row in getattr(message,"components",None) or []:
        for child in getattr(row,"children",None) or []:
            if getattr(child,"custom_id",None)==custom_id and getattr(child,"label",None) in SUITE_TICKET_LABEL_ACTIONS:
                return SUITE_TICKET_LABEL_ACTIONS[child.label],title[len(SUITE_TICKET_TITLE):].strip()
    return None

def _suite_category_choices(interaction, current: str, permission_key: str | None = None):
    """Return active, configured ticket categories without changing accepted free-text values."""
    if interaction.guild is None:
        return []
    if permission_key:
        web = __import__("webserver")
        if not allowed(interaction, permission_key, web):
            return []
    try:
        from cogs.tickets import ticket_category_definitions
        definitions = ticket_category_definitions()
    except (sqlite3.Error, OSError):
        return []
    needle = str(current or "").strip().casefold()
    choices = []
    for key, definition in sorted(
        definitions.items(),
        key=lambda item: (
            str(item[1].get("name") or item[0]).casefold(),
            str(item[0]),
        ),
    ):
        if not isinstance(definition, dict) or not definition.get("active", True):
            continue
        category_key = str(key or "").strip()
        if not category_key:
            continue
        display_name = " ".join(str(definition.get("name") or category_key).split())
        description = " ".join(str(definition.get("description") or "").split())
        if needle and needle not in " ".join((category_key, display_name, description)).casefold():
            continue
        label = display_name if display_name.casefold() == category_key.casefold() else f"{display_name} · {category_key}"
        choices.append(app_commands.Choice(name=label[:100], value=category_key[:100]))
        if len(choices) >= 25:
            break
    return choices


def _suite_priority_choices(current: str):
    options = (
        ("Niedrig", "low"),
        ("Normal", "normal"),
        ("Hoch", "high"),
        ("Dringend", "urgent"),
    )
    needle = str(current or "").strip().casefold()
    return [
        app_commands.Choice(name=label, value=value)
        for label, value in options
        if not needle or needle in label.casefold() or needle in value
    ]


class CommunitySuggestionModal(discord.ui.Modal, title="BOCHUM RP · Community-Vorschlag"):
    """Collect a Discord suggestion and store it for the originating guild only."""

    def __init__(self, category: str, anonymous: bool, kind: str = "suggestion"):
        heading = "Community-Vorschlag" if kind == "suggestion" else "Community-Feedback"
        super().__init__(title=f"BOCHUM RP · {heading}", timeout=300)
        self.category = str(category or "general")
        self.anonymous = bool(anonymous)
        self.kind = kind
        self.suggestion_title = discord.ui.TextInput(
            label="Titel", placeholder="Worum geht es?", min_length=3, max_length=120
        )
        self.suggestion_content = discord.ui.TextInput(
            label="Beschreibung",
            placeholder="Was sollte verbessert oder ergänzt werden?",
            style=discord.TextStyle.paragraph,
            min_length=20,
            max_length=3000,
        )
        self.add_item(self.suggestion_title)
        self.add_item(self.suggestion_content)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Vorschläge können nur auf einem Discord-Server eingereicht werden.",
                ephemeral=True,
            )
            return
        try:
            import pulse_community_feedback
            row = pulse_community_feedback.submit_feedback(
                interaction.guild.id,
                interaction.user.id,
                getattr(interaction.user, "display_name", None) or str(interaction.user.id),
                self.category,
                str(self.suggestion_title.value),
                str(self.suggestion_content.value),
                anonymous=self.anonymous,
                kind=self.kind,
            )
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        except Exception as exc:
            print(f"Community suggestion could not be stored: {type(exc).__name__}")
            await interaction.response.send_message(
                "❌ Dein Vorschlag konnte gerade nicht gespeichert werden. Bitte versuche es später erneut.",
                ephemeral=True,
            )
            return
        try:
            web = __import__("webserver")
            for manager in managers(interaction.guild, web):
                db.notify(
                    manager.id,
                    "💡 Neuer Community-Vorschlag",
                    f"{row['category']} · {row['title']}",
                    "info",
                    "/ultimate/feedback",
                    f"community-feedback:{row['id']}:{manager.id}",
                    86400,
                )
        except Exception as exc:
            print(f"Community suggestion notification failed: {type(exc).__name__}")
        visibility = "anonym eingereicht" if self.anonymous else "eingereicht"
        noun = "Vorschlag" if self.kind == "suggestion" else "Feedback"
        embed = PulseEmbed(
            title=f"✅ {noun} gespeichert",
            description=(
                f"Dein {noun.lower()} **{discord.utils.escape_markdown(row['title'])}** wurde {visibility}.\n"
                "Die Führung kann es im Pulse-Dashboard unter Feedback prüfen."
            ),
            color=_pulse_color("success"),
        )
        embed.set_footer(text=f"Vorschlags-ID: {row['id']}")
        await interaction.response.send_message(embed=embed, ephemeral=True)


def team_ping_message(members_list, limit: int = 30) -> str:
    """Build the /team-ping response, including a visible empty state."""
    mentions = " ".join(member.mention for member in members_list[:limit])
    return f"📣 {mentions}" if mentions else "📣 Keine passenden Teamler."


class PulseSuite(commands.Cog):
    def __init__(self,bot):self.bot=bot;init_db();seed();register_routes();self.auto.start()

    async def cog_load(self):
        self.bot.add_dynamic_items(SuiteTicketButton)

    async def cog_unload(self):
        self.auto.cancel()  # Phase 9: the 5-min loop ran on after a reload/shutdown (second loop after a reload)
        self.bot.remove_dynamic_items(SuiteTicketButton)

    @commands.Cog.listener()
    async def on_interaction(self,i):
        # K-07 fallback: case messages from before the update carry random custom_ids that no view knows after a restart.
        if i.type!=discord.InteractionType.component or i.message is None or getattr(i.message.author,"id",None)!=getattr(self.bot.user,"id",None):return
        legacy=legacy_suite_ticket_action(i.message,(i.data or {}).get("custom_id",""))
        if not legacy:return
        try:await suite_ticket_action(i,*legacy)
        except discord.HTTPException as e:print("⚠️ Pulse Suite: alter Fall-Button fehlgeschlagen:",type(e).__name__)

    def guild(self):return self.bot.get_guild(GUILD_ID) if GUILD_ID else (self.bot.guilds[0] if self.bot.guilds else None)

    @tasks.loop(minutes=5)
    @tracked("Suite-Automatik (5 min)",300)  # P-06
    async def auto(self):
        g=self.guild()
        if not g:return
        # Phase 14.6: one failing step (e.g. Discord 403 in sync_members) skipped all later steps and was only printed.
        for step in (self.sync_members,self.warn_sync,self.reminders,self.activity_reminder,self.long_shift_check,self.inactivity,self.reports,self.shift_reminders,self.update_presence):
            try:await step(g)
            except Exception as e:print("⚠️ Pulse Suite:",e);pulse_jobs.record_error("Suite-Automatik (5 min)",e)

    @auto.before_loop
    async def before_auto(self):await self.bot.wait_until_ready()

    async def sync_members(self,g):
        web=__import__("webserver");ids={int(x) for x in web.load_config().get("team_role_ids",[])}
        stamp=iso()
        rows=[]
        for m in g.members:
            if not m.bot and any(r.id in ids for r in m.roles):
                rows.append((str(m.id), stamp, (now()+timedelta(days=PROBATION_DAYS)).isoformat(timespec="seconds")))
        await asyncio.to_thread(upsert_members_batch, rows)

    async def warn_sync(self,g):
        web=__import__("webserver")
        try:
            r=await web.reconcile_warning_roles(g,web.load_config())
            if r.get("failed"):print("⚠️ Warnrollen:",r)
        except Exception as e:print("⚠️ Warnrollensync:",e)

    async def reminders(self,g):
        web=__import__("webserver");n=now()
        # Resolve role permissions once per pass instead of once per stale application/promotion.
        manager_cache=managers(g,web)
        for t in db.list_tasks(limit=1000):
            d=local(t.get("due_at"))
            if d and d<=n and t.get("status") not in {"done","archived"} and t.get("assignee_id"):db.notify(t["assignee_id"],"⏰ Aufgabe überfällig",f'{t["title"]} ist überfällig.',"warning","/suite/tasks",f"overdue:{t['id']}",21600)
        for aid,a in web.load_json(web.APPS_FILE,{}).items():
            if a.get("status")!="pending":continue  # entschiedene Bewerbungen nicht mehr anmahnen
            d=local(a.get("created_at"))
            if d and (n-d).total_seconds()>172800:
                for m in manager_cache:db.notify(m.id,"📝 Bewerbung wartet",f"{appname(aid,a)} wartet seit über 48h.","warning","/suite/applications",f"staleapp:{aid}",86400)
        for p in _promos():
            if p["status"] in {"pending","revision"}:
                for m in manager_cache:db.notify(m.id,"📈 Beförderung wartet",f'{p["target_name"]} wartet auf eine Freigabe.',"warning","/suite/promotions",f"promo:{p['id']}",86400)

    async def activity_reminder(self,g):
        path=os.path.join(BASE,"activity_check.db")
        if not os.path.exists(path):return
        try:
            with closing(sqlite3.connect(path)) as c, c:
                c.row_factory=sqlite3.Row;x=c.execute("SELECT * FROM checks WHERE guild_id=? ORDER BY id DESC LIMIT 1",(g.id,)).fetchone()
                if not x:return
                created=local(x["created_at"]);age=(now()-created).total_seconds() if created else 0;opened={r[0] for r in c.execute("SELECT user_id FROM check_members WHERE check_id=? AND user_id NOT IN (SELECT user_id FROM responses WHERE check_id=?)",(x["id"],x["id"])).fetchall()}
            if age>=900:
                for uid in opened:db.notify(uid,"⏳ Activity Check offen","Bitte bestätige deinen Activity Check.","warning","/dashboard",f"activity:{x['id']}:{uid}",21600)
            if age>=1800 and opened and not setting("activity_report:"+str(x["id"]),False):
                for m in managers(g,__import__("webserver")):db.notify(m.id,"🚨 Activity Check Abschluss",f"Noch {len(opened)} Teamler offen.","warning","/dashboard",f"activity-report:{x['id']}",21600)
                set_setting("activity_report:"+str(x["id"]),True)
        except Exception:pass

    async def long_shift_check(self,g):
        web=__import__("webserver")
        sh=web.load_shifts()
        manager_cache=managers(g,web)
        for uid,s in sh.get("active_shifts",{}).items():
            elapsed=web.shift_elapsed(s)
            if elapsed>=8*3600 and not setting("long_shift:"+str(uid)+":"+str(s.get("date")),False):
                # Shift records carry no name; resolve it so leaders don't see a raw ID.
                member=g.get_member(int(uid)) if str(uid).isdigit() else None
                name=member.display_name if member else s.get("mod_name",uid)
                for m in manager_cache:
                    db.notify(m.id,"⏱ Ungewöhnlich lange Schicht",f"{name} ist seit {secfmt(elapsed)} im Dienst. Prüfe bei Bedarf die Schicht.","warning","/suite/member/"+str(uid),f"longshift:{uid}:{s.get('date')}",86400)
                set_setting("long_shift:"+str(uid)+":"+str(s.get("date")),True)
                # One friendly DM per shift: most long shifts are simply forgotten clock-outs.
                if member:
                    db.notify(member.id,"⏱ Noch im Dienst?",f"Deine Schicht läuft seit {secfmt(elapsed)}. Vergessen auszustempeln?","warning","/me",f"longshift-self:{uid}:{s.get('date')}",86400)
                    link=f"\n👉 {PUBLIC_BASE_URL}/me" if PUBLIC_BASE_URL else ""
                    # BOT-12: through the DM queue – not at night (quiet hours), bundled with other notes
                    import pulse_notify_prefs
                    if not pulse_notify_prefs.load(member.id).get("dm"):  # with DMs on, notify() above already queued it
                        pulse_notify_prefs.queue_dm(member.id,"⏱ Noch im Dienst?",f"Hey {member.display_name}, deine Pulse-Schicht läuft schon seit **{secfmt(elapsed)}**. Falls du vergessen hast auszustempeln, beende sie mit `/dienst ende` oder in Pulse.{link}","")
            # BOT-03: a second, clear reminder well before the automatic end (inbox; DM per the person's settings, U-11)
            limit_h=int(getattr(web,"AUTO_SHIFT_END_HOURS",24))
            if elapsed>=(limit_h-4)*3600 and not setting("long_shift_late:"+str(uid)+":"+str(s.get("date")),False):
                set_setting("long_shift_late:"+str(uid)+":"+str(s.get("date")),True)
                if str(uid).isdigit():
                    db.notify(int(uid),"⏱ Schicht endet bald automatisch",f"Deine Schicht läuft seit {secfmt(elapsed)} und wird nach {limit_h} h automatisch beendet. Beende sie mit /dienst ende oder im Dashboard.","warning","/me",f"longshift-late:{uid}:{s.get('date')}",86400)

    async def inactivity(self,g):
        # Alle Operationen in dieser Prüfung sind synchron (Discord-Cache,
        # JSON-Dateien und SQLite). In einem Worker ausführen, damit langsame
        # Datenbankzugriffe keinen Discord-Gateway-Heartbeat blockieren.
        await asyncio.to_thread(self._inactivity_sync, g)

    def _inactivity_sync(self,g):
        web=__import__("webserver");n=now();loas=web.get_loas()
        team_members = members(g,web)
        team_managers = managers(g,web)
        for m in team_members:
            sm=member_row(m.id);last=local(sm.get("last_seen") if sm else None) or n;days=(n-last).days
            if days>=INACTIVITY_NOTICE_DAYS and not loas.get(str(m.id),{}).get("active") and not loas.get(m.id,{}).get("active"):
                level="🔴 Inaktiv" if days>=INACTIVITY_WARNING_DAYS else "🟡 Aufmerksamkeit"
                for x in team_managers:db.notify(x.id,"⚠️ Inaktivität",f"{m.display_name}: {days} Tage · {level}.","warning","/suite/member/"+str(m.id),f"inactive:{m.id}:{n.date()}:{level}",86400)
            if sm and sm.get("probation_end") and local(sm["probation_end"])<=n+timedelta(hours=24):
                for x in team_managers:db.notify(x.id,"🎯 Probezeit",f"Probezeit von {m.display_name} endet bald.","info","/suite/member/"+str(m.id),f"probation:{m.id}:{sm['probation_end']}",86400)
        achievement_texts(team_members, web)

    async def reports(self,g):
        web=__import__("webserver");tz=getattr(web,"TZ",None);n=datetime.now(tz) if tz else now()
        if n.hour>=REPORT_HOUR and setting("last_daily","")!=n.date().isoformat():await self.daily(g);set_setting("last_daily",n.date().isoformat())
        week=n.isocalendar().week
        if n.weekday()==0 and n.hour>=9 and str(setting("last_weekly",""))!=str(week):await self.weekly_report(g);set_setting("last_weekly",str(week))

    async def shift_reminders(self,g):
        """Audit #86: remind people shortly before their planned shift (selection logic: pulse_shared.utils.shift_reminders)."""
        web=__import__("webserver");tz=getattr(web,"TZ",None) or timezone.utc;n=datetime.now(tz)
        lead=shift_reminders_logic.normalize_lead(setting("shift_reminder_minutes",shift_reminders_logic.DEFAULT_LEAD_MINUTES))
        dates=shift_reminders_logic.candidate_dates(n,lead)
        marks=",".join("?"*len(dates))
        with cx() as c:
            rows=[dict(x) for x in c.execute(f"SELECT * FROM suite_schedule WHERE guild_id=? AND date IN ({marks})",(str(g.id),*dates)).fetchall()]
        for item in shift_reminders_logic.due_reminders(rows,n,lead):
            db.notify(item["assignee_id"],item["title"],item["text"],"info","/suite/schedule",item["dedupe_key"],shift_reminders_logic.DEDUPE_SECONDS)

    async def daily(self,g):
        web=__import__("webserver");ms=members(g,web);sh=web.load_shifts();d=now().date().isoformat();sec=sum(web.credited_shift_seconds(x) for x in sh.get("history",[]) if x.get("date")==d)+sum(web.shift_elapsed(x) for x in sh.get("active_shifts",{}).values() if x.get("date")==d)
        e=PulseEmbed(title="📊 Pulse Daily Report",color=_pulse_color("info"));e.add_field(name="👥 Team",value=str(len(ms)));e.add_field(name="🟢 Aktiv",value=str(sum(str(m.status) in {"online","idle","dnd"} for m in ms)));e.add_field(name="⏱ Dienstzeit",value=secfmt(sec));e.add_field(name="🎫 Tickets",value=str(sum(x.get("status")!="closed" for x in db.list_tickets(limit=3000))));e.add_field(name="📝 Bewerbungen",value=str(sum(str(a.get("status","pending")) in {"pending","in_review","interview"} for a in web.load_json(web.APPS_FILE,{}).values())));e.add_field(name="⚠ Warnungen",value=str(sum(len(warns(m,web)) for m in ms)));await self._report(g,e)

    async def weekly_report(self,g):
        # Sent on Monday morning: summarise the last *complete* week (the running week
        # has barely started) and compare it with the week before.
        from pulse_cockpit_utils import previous_full_weeks,seconds_per_member,trend
        web=__import__("webserver");ms=members(g,web);ids={str(m.id) for m in ms}
        today=web.now_de().date();(ls,le),(ps,pe)=previous_full_weeks(today)
        history=web.load_shifts().get("history",[])
        last=seconds_per_member(history,ls,le);prev=seconds_per_member(history,ps,pe)
        total=sum(v for k,v in last.items() if k in ids);total_prev=sum(v for k,v in prev.items() if k in ids)
        active=sum(1 for k,v in last.items() if k in ids and v>0);active_prev=sum(1 for k,v in prev.items() if k in ids and v>0)
        def closed_in(start,end):
            n=0
            for t in db.list_tickets(limit=3000):
                d=local(t.get("closed_at"))
                if d and start<=d.date()<=end:n+=1
            return n
        closed=closed_in(ls,le);closed_prev=closed_in(ps,pe)
        goal=float(web.load_config().get("weekly_goal_hours",setting("weekly_goal_hours",3)) or 0)*3600
        reached=sum(1 for m in ms if goal and last.get(str(m.id),0)>=goal)
        def tr(a,b):arrow,label=trend(a,b);return f"{arrow} {label}"
        e=PulseEmbed(title="📈 Team-Wochenbericht",description=f"Woche **{ls.strftime('%d.%m.')} – {le.strftime('%d.%m.%Y')}** im Vergleich zur Vorwoche.",color=_pulse_color("info"))
        e.add_field(name="⏱ Teamstunden",value=f"**{secfmt(total)}**\n{tr(total,total_prev)}")
        e.add_field(name="👥 Aktive Teamler",value=f"**{active}/{len(ms)}**\n{tr(active,active_prev)}")
        e.add_field(name="🎫 Tickets geschlossen",value=f"**{closed}**\n{tr(closed,closed_prev)}")
        e.add_field(name="🎯 Wochenziel erreicht",value=f"**{reached}/{len(ms)}**",inline=True)
        ranked=sorted((m for m in ms if last.get(str(m.id),0)>0),key=lambda m:last.get(str(m.id),0),reverse=True)[:5]
        if ranked:e.add_field(name="🏆 Top 5 der Woche",value="\n".join(f"{['🥇','🥈','🥉','4.','5.'][i]} **{m.display_name}** · {secfmt(last.get(str(m.id),0))}" for i,m in enumerate(ranked)),inline=False)
        inactive=sum(1 for m in ms if not last.get(str(m.id)) and not web.get_loas().get(str(m.id),{}).get("active"))
        if inactive:e.add_field(name="💤 Ohne Schicht",value=f"{inactive} Teamler {'hatte' if inactive==1 else 'hatten'} letzte Woche keine Schicht (Abgemeldete ausgenommen).",inline=False)
        if PUBLIC_BASE_URL:e.add_field(name="🔗 Details",value=f"[Leitungs-Cockpit öffnen]({PUBLIC_BASE_URL}/cockpit)",inline=False)
        e.set_footer(text="Pulse TeamOS · automatischer Wochenbericht")
        await self._report(g,e)

    async def _report(self,g,e):
        cid=int(setting("report_channel_id",0) or 0) or getattr(__import__("webserver"),"TEAM_UPDATE_CHANNEL_ID",0);ch=g.get_channel(cid) if cid else None
        if ch:
            try:await send_styled(ch, embed=e)
            except Exception:pass

    async def update_presence(self,g):
        import pulse_presence  # BOT-13: one place, at most every 5 min, only when the text changed
        await pulse_presence.update(self.bot)

    async def security_check(self,g):
        web=__import__("webserver");issues=[]
        if not g.me or not g.me.guild_permissions.manage_roles:issues.append("Bot hat keine Rollen verwalten-Berechtigung.")
        if g.me:
            for rid in web.load_config().get("team_role_ids",[]):
                r=g.get_role(int(rid))
                if not r:issues.append("Teamrolle "+str(rid)+" fehlt.")
                elif r.managed or r.is_default():issues.append("Teamrolle "+r.name+" ist nicht verwaltbar.")
                elif r.position>=g.me.top_role.position:issues.append("Teamrolle "+r.name+" steht über/gleich dem Bot.")
        try:
            for r in web.warning_role_health(g,web.load_config()):
                if not r["ok"]:issues.append(f"Warn {r['level']}: {r['detail']}")
        except Exception as e:issues.append("Warnrollentest: "+str(e))
        fp=hashlib.sha256("|".join(sorted(issues)).encode()).hexdigest();old=setting("role_health_fp","")
        if issues and fp!=old:await self._report(g,PulseEmbed(title="🛡️ Pulse Rollen-Sicherheitsprüfung",description="\n".join("🔴 "+x for x in issues),color=_pulse_color("danger")));set_setting("role_health_fp",fp)
        elif not issues and old:set_setting("role_health_fp","")

    def safe_target(self,i,m):
        return i.guild and isinstance(m,discord.Member) and not m.bot and m.id!=i.user.id and m.top_role<i.user.top_role

    def _rank_change_error(self, interaction, member, role, role_ids, action):
        if not interaction.guild or not self.safe_target(interaction, member):
            return "Zielmitglied ist nicht in deiner zulässigen Rollen-Hierarchie."
        if role.id not in role_ids or role.is_default() or role.managed:
            return "Bitte wähle eine verwaltbare Team-Rangrolle aus."
        # DISC-1: actor-side hierarchy (same rules as the Dashboard) before anything else.
        web = __import__("webserver")
        perms, _ = web.compute_perms(interaction.guild, interaction.user.id, web.load_config())
        actor_problem = actor_rank_change_problem(
            actor=interaction.user,
            actor_is_admin=bool(perms.get("is_admin")),
            target=member,
            role=role,
            ordered_team_role_ids=web.ordered_team_role_ids(interaction.guild, role_ids),
            action=action,
        )
        if actor_problem:
            return actor_problem
        bot_member = interaction.guild.me
        if not bot_member or not bot_member.guild_permissions.manage_roles:
            return "Dem Bot fehlt die Berechtigung „Rollen verwalten“."
        if member.top_role >= bot_member.top_role:
            return "Das Zielmitglied liegt auf oder über der höchsten Bot-Rolle."
        if role.position >= bot_member.top_role.position:
            return "Der Bot kann diese Rangrolle nicht verwalten (Rollenhierarchie prüfen)."
        current_team_roles = [r for r in member.roles if r.id in role_ids and not r.is_default()]
        if any(r.position >= bot_member.top_role.position for r in current_team_roles):
            return "Mindestens eine bestehende Teamrolle liegt auf oder über der Bot-Rolle."
        current_rank = max((r.position for r in current_team_roles), default=0)
        if action == "promote" and role.position <= current_rank:
            return "Die Zielrolle ist nicht höher als der aktuelle Teamrang."
        if action == "demote" and (not current_team_roles or role.position >= current_rank):
            return "Die Zielrolle ist nicht niedriger als der aktuelle Teamrang."
        return ""

    async def _confirm_rank_change(self, interaction, member, role, grund, action, web, role_ids, probation_days=None):
        if interaction.guild:
            member = interaction.guild.get_member(member.id) or member
        error = self._rank_change_error(interaction, member, role, role_ids, action)
        if error or locked() or not allowed(interaction, action, web):
            await interaction.response.edit_message(
                content="❌ Rangwechsel abgebrochen: " + (error or "Berechtigung fehlt oder Pulse Emergency Lock ist aktiv."),
                embed=None,
                view=None,
            )
            return
        old_team_roles = [r for r in member.roles if r.id in role_ids and not r.is_default()]
        old_names = ", ".join(r.name for r in old_team_roles) or "Kein Teamrang"
        planned_ids = set(
            rank_role_ids_after_change(
                [r.id for r in member.roles],
                role_ids,
                role.id,
            )
        )
        desired_roles = [r for r in member.roles if r.id in planned_ids and not r.is_default()]
        if not any(r.id == role.id for r in desired_roles):
            desired_roles.append(role)
        try:
            reason = f"Pulse {action} · {grund}"[:512]
            config = web.load_config()
            if not await apply_rank_bundle(
                interaction.guild, member, role, role_ids, reason=reason, actor=interaction.user,
                actor_is_admin=interaction.user.guild_permissions.administrator, config=config,
            ):
                await member.edit(roles=desired_roles, reason=reason)
        except RoleBundleError as exc:
            await interaction.response.edit_message(content=f"Rangwechsel abgebrochen. {exc}", embed=None, view=None)
            return
        except (discord.Forbidden, discord.HTTPException) as exc:
            await interaction.response.edit_message(
                content=f"❌ Rangwechsel fehlgeschlagen ({type(exc).__name__}). Die bestehende Rollenliste wurde nicht absichtlich verändert.",
                embed=None,
                view=None,
            )
            return

        label = "Beförderung" if action == "promote" else "Degradierung"
        audit(
            interaction.guild.id,
            interaction.user.id,
            interaction.user.display_name,
            member.id,
            member.display_name,
            action,
            f"{old_names} → {role.name} · Grund: {grund}",
        )
        # BOT-05: same follow-up as the dashboard – probation (was missing for /promote), DM, team update, audit log.
        previous_role = max(old_team_roles, key=lambda r: r.position) if old_team_roles else None
        probation_note = ""
        try:
            if action == "promote":
                done = await web.finish_promotion(
                    interaction.guild, member=member, previous_role=previous_role, new_role=role,
                    probation_days=probation_days or 7, actor_name=interaction.user.display_name,
                    actor_id=str(interaction.user.id), reason=grund, source="Slash /promote",
                )
                probation_note = f" Probezeit: {done['probation_text']}."
            else:
                await web.finish_demotion(
                    interaction.guild, member=member, previous_role=previous_role, new_role=role,
                    actor_name=interaction.user.display_name, actor_id=str(interaction.user.id), reason=grund,
                    source="Slash /demote",
                )
        except Exception as exc:
            print(f"⚠️ Pulse {label}: Nacharbeiten (Probezeit/DM/Team-Update) fehlgeschlagen ({type(exc).__name__}).")
            probation_note = " ⚠️ Probezeit/Team-Update konnten nicht vollständig gespeichert werden – bitte prüfen."
        await interaction.response.edit_message(
            content=f"✅ {label} ausgeführt: **{member.display_name}** → {role.mention}.{probation_note}",
            embed=None,
            view=None,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.Cog.listener()
    async def on_ready(self):
        from pulse_ready import first_ready
        if not first_ready(self.bot,"suite-security-check"):return  # P-08
        g=self.guild()
        if g:
            try:await self.security_check(g)
            except Exception as e:print("⚠️ Pulse Security:",e)

    @app_commands.command(name="pulse-suite",description="Öffnet die neue Pulse Operations Suite.")
    async def pulse_suite(self,i):
        web=__import__("webserver")
        if not allowed(i,"pulse-suite",web):return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        await i.response.send_message("⚡ Pulse Operations Suite\n"+(PUBLIC_BASE_URL+"/suite" if PUBLIC_BASE_URL else "/suite"),ephemeral=True)

    @app_commands.command(name="warn",description="Verwarnt ein Teammitglied nach Bestätigung.")
    @app_commands.describe(grund="Pflichtgrund (mind. 5 Zeichen)",dauer_tage="Gültigkeit in Tagen (1–365, Standard 7)",beweis="Link zum Beweis (optional)")
    async def warn_cmd(self,i,member:discord.Member,grund:str,dauer_tage:app_commands.Range[int,1,365]=7,beweis:str=""):
        web=__import__("webserver")
        if not allowed(i,"warn",web) or locked() or not self.safe_target(i,member) or member not in members(i.guild,web):return await i.response.send_message("❌ Warnung nicht erlaubt.",ephemeral=True)
        grund = str(grund or "").strip()
        if len(grund) < 5:
            return await i.response.send_message("❌ Bitte gib einen nachvollziehbaren Pflichtgrund mit mindestens 5 Zeichen an.",ephemeral=True)
        async def do(x):
            # BOT-05: the same domain function as the dashboard (checks, K-04 save, roles, consequences,
            # team update, DM to the person, 5/5 escalation). Before, /warn had its own copy without DM,
            # escalation, duration or proof.
            config=web.load_config()
            actor_perms,_=web.compute_perms(i.guild,i.user.id,config)
            result=await web.issue_team_warning(
                i.guild,actor_member=i.user,actor_name=i.user.display_name,actor_id=str(i.user.id),member=member,
                reason=grund,duration_days=dauer_tage,proof=beweis,config=config,
                actor_is_admin=bool(actor_perms.get("is_admin")),source="Slash /warn",
            )
            if not result.get("stored"):
                return await x.response.edit_message(content="❌ "+result["message"],embed=None,view=None)
            w=result["warn"]
            audit(i.guild.id,i.user.id,i.user.display_name,member.id,member.display_name,"warning_created",w["id"]+" · "+grund)
            prefix="✅ " if result["ok"] else "⚠️ "
            await x.response.edit_message(content=prefix+"Warnung "+w["id"]+": "+result["message"]+" Gültig bis "+w["expires_at"][:10]+".",embed=None,view=None)
        await i.response.send_message(f"⚠️ {member.display_name}\n{grund}\nGültigkeit: {dauer_tage} Tage\n\nWirklich verwarnen?",view=Confirm(i.user.id,do,key="warn",origin=i),ephemeral=True)

    @app_commands.command(name="warns",description="Zeigt aktive Warnungen eines Teammitglieds.")
    async def warns_cmd(self,i,member:discord.Member):
        web=__import__("webserver")
        if not allowed(i,"warn",web):return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        ws=warns(member,web);e=PulseEmbed(title=f"⚠ Warnungen · {member.display_name}",description="\n".join(f'{x["id"]} · {x.get("date")} · {x.get("reason")}' for x in ws) or "Keine aktiven Warnungen.",color=_pulse_color("warning"));await i.response.send_message(embed=e,ephemeral=True)

    @app_commands.command(name="warn-remove",description="Zieht eine Warnung nach Bestätigung zurück.")
    async def warn_remove(self,i,member:discord.Member,warn_id:str,grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für die Rücknahme an.",ephemeral=True)
        web=__import__("webserver")
        td=web.load_json(web.DATA_FILE,{})
        entry=web.user_entry(td,str(member.id))
        warn_entry=next((x for x in entry.get("warns_list",[]) if x.get("id")==warn_id and x.get("active",True)),None)
        if not allowed(i,"warn-remove",web) or locked() or not warn_entry:
            return await i.response.send_message("❌ Warnung nicht gefunden / keine Berechtigung.",ephemeral=True)
        async def do(x):
            # BOT-05: same withdrawal as the dashboard – before, the slash path did not lift the temporary
            # consequences (uprank/IC lock), rewrote the whole team file and posted no team update.
            config=web.load_config()
            actor_perms,_=web.compute_perms(i.guild,i.user.id,config)
            result=await web.revoke_team_warning(
                i.guild,member=member,warn_id=warn_id,revoke_reason=grund,actor_name=i.user.display_name,
                actor_id=str(i.user.id),config=config,source="Slash /warn-remove",
                actor_member=i.user,actor_is_admin=bool(actor_perms.get("is_admin")),
            )
            if not result.get("stored"):
                return await x.response.edit_message(content="❌ "+result["message"],embed=None,view=None)
            audit(i.guild.id,i.user.id,i.user.display_name,member.id,member.display_name,"warning_withdrawn",warn_id+" · "+grund.strip())
            await x.response.edit_message(content=("✅ " if result["ok"] else "⚠️ ")+warn_id+": "+result["message"],embed=None,view=None)
        await i.response.send_message(
            f"Warnung {warn_id} von {member.display_name} wirklich zurückziehen?\nGrund: {grund.strip()}",
            view=Confirm(i.user.id,do,key="warn-remove",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="kick",description="Server-Kick mit verpflichtendem Grund und Zweitfreigabe.")
    async def kick_cmd(self,i,member:discord.Member,grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für den Server-Kick an.",ephemeral=True)
        web=__import__("webserver")
        if not allowed(i,"kick",web) or locked() or not self.safe_target(i,member):
            return await i.response.send_message("❌ Aktion nicht erlaubt.",ephemeral=True)
        async def do(x):
            approvers=[m for m in managers(i.guild,web) if m.id!=i.user.id]
            if not approvers:
                return await x.response.edit_message(content="❌ Keine andere berechtigte Führungskraft kann den Vorgang freigeben. Es wurde nichts angelegt.",embed=None,view=None)
            aid=action_record("server-exit",{"target_id":member.id,"reason":grund.strip()[:1000]},i.user)
            for manager in approvers:
                if manager.id!=i.user.id:
                    db.notify(manager.id,"🔐 Zweite Freigabe",f"Server-Kick {aid} für {member.display_name} · /pulse-approve {aid}","warning","/suite/audit","approve:"+aid,21600)
            await x.response.edit_message(content="🔐 Server-Kick "+aid+" vorbereitet. Eine andere berechtigte Führungskraft muss ihn mit /pulse-approve freigeben.",embed=None,view=None)
        await i.response.send_message(
            f"🚨 **Server-Kick**\n{member.display_name} wird nach einer zweiten Freigabe vom Discord-Server entfernt.\nGrund: {grund.strip()}\n\nVorgang vorbereiten?",
            view=Confirm(i.user.id,do,key="kick",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="team-kick",description="Entfernt alle Rollen außer Bürgerrolle und Ex-Teamler; kein Server-Kick.")
    async def team_kick_cmd(self,i,member:discord.Member,grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für den Team-Kick an.",ephemeral=True)
        web=__import__("webserver")
        if not allowed(i,"team-kick",web) or locked() or not self.safe_target(i,member):
            return await i.response.send_message("❌ Aktion nicht erlaubt.",ephemeral=True)
        if member not in members(i.guild,web):
            return await i.response.send_message("❌ Das Zielmitglied besitzt aktuell keine konfigurierte Teamrolle.",ephemeral=True)
        async def do(x):
            approvers=[m for m in managers(i.guild,web) if m.id!=i.user.id]
            if not approvers:
                return await x.response.edit_message(content="❌ Keine andere berechtigte Führungskraft kann den Vorgang freigeben. Es wurde nichts angelegt.",embed=None,view=None)
            aid=action_record("team-exit",{"target_id":member.id,"reason":grund.strip()[:1000]},i.user)
            for manager in approvers:
                if manager.id!=i.user.id:
                    db.notify(manager.id,"🔐 Zweite Freigabe",f"Team-Offboarding {aid} für {member.display_name} · /pulse-approve {aid}","warning","/suite/audit","approve:"+aid,21600)
            await x.response.edit_message(content="🔐 Team-Kick "+aid+" vorbereitet. Die Person bleibt auf dem Discord-Server; eine andere berechtigte Führungskraft muss freigeben.",embed=None,view=None)
        await i.response.send_message(
            f"🚪 **Team-Kick**\n{member.display_name} behält nach einer zweiten Freigabe nur Bürgerrolle und Ex-Teamler-Rolle. Alle anderen Rollen werden entfernt; kein Server-Kick.\nGrund: {grund.strip()}\n\nVorgang vorbereiten?",
            view=Confirm(i.user.id,do,key="team-kick",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="server-exit",description="Server-Kick mit Pflichtgrund und Zweitfreigabe.")
    async def server_exit(self,i,member:discord.Member,grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für den Server-Kick an.",ephemeral=True)
        web=__import__("webserver")
        if not allowed(i,"server-exit",web) or locked() or not self.safe_target(i,member):
            return await i.response.send_message("❌ Aktion nicht erlaubt.",ephemeral=True)
        async def do(x):
            approvers=[m for m in managers(i.guild,web) if m.id!=i.user.id]
            if not approvers:
                return await x.response.edit_message(content="❌ Keine andere berechtigte Führungskraft kann den Vorgang freigeben. Es wurde nichts angelegt.",embed=None,view=None)
            aid=action_record("server-exit",{"target_id":member.id,"reason":grund.strip()[:1000]},i.user)
            for manager in approvers:
                if manager.id!=i.user.id:
                    db.notify(manager.id,"🔐 Zweite Freigabe",f"Server-Kick {aid} für {member.display_name} · /pulse-approve {aid}","warning","/suite/audit","approve:"+aid,21600)
            await x.response.edit_message(content="🔐 Server-Kick "+aid+" vorbereitet. Eine andere berechtigte Führungskraft muss ihn mit /pulse-approve freigeben.",embed=None,view=None)
        await i.response.send_message(
            f"🚨 **Server-Kick**\n{member.display_name} wird nach einer zweiten Freigabe vom Discord-Server entfernt.\nGrund: {grund.strip()}\n\nVorgang vorbereiten?",
            view=Confirm(i.user.id,do,key="server-exit",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="team-exit",description="Entfernt bei Zweitfreigabe alle Rollen außer Bürgerrolle und Ex-Teamler; kein Server-Kick.")
    async def team_exit(self,i,member:discord.Member,grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für das Team-Offboarding an.",ephemeral=True)
        web=__import__("webserver")
        if not allowed(i,"team-exit",web) or locked() or not self.safe_target(i,member):
            return await i.response.send_message("❌ Aktion nicht erlaubt.",ephemeral=True)
        if member not in members(i.guild,web):
            return await i.response.send_message("❌ Das Zielmitglied besitzt aktuell keine konfigurierte Teamrolle.",ephemeral=True)
        async def do(x):
            approvers=[m for m in managers(i.guild,web) if m.id!=i.user.id]
            if not approvers:
                return await x.response.edit_message(content="❌ Keine andere berechtigte Führungskraft kann den Vorgang freigeben. Es wurde nichts angelegt.",embed=None,view=None)
            aid=action_record("team-exit",{"target_id":member.id,"reason":grund.strip()[:1000]},i.user)
            for manager in approvers:
                if manager.id!=i.user.id:
                    db.notify(manager.id,"🔐 Zweite Freigabe",f"Team-Offboarding {aid} · /pulse-approve {aid}","warning","/suite/audit","approve:"+aid,21600)
            await x.response.edit_message(content="🔐 Team-Offboarding "+aid+" vorbereitet. Die Person bleibt auf dem Server; eine andere berechtigte Führungskraft muss freigeben.",embed=None,view=None)
        await i.response.send_message(
            f"🚪 **Team-Offboarding**\n{member.display_name} behält nach einer zweiten Freigabe nur Bürgerrolle und Ex-Teamler-Rolle. Alle anderen Rollen werden entfernt.\nGrund: {grund.strip()}\n\nVorgang vorbereiten?",
            view=Confirm(i.user.id,do,key="team-exit",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="promote",description="Befördert mit Pflichtgrund, Hierarchieschutz und Bestätigung.")
    @app_commands.describe(probezeit="Pflicht wie im Dashboard: 3 oder 7 Tage",grund="Pflichtgrund")
    @app_commands.choices(probezeit=[app_commands.Choice(name="3 Tage",value=3),app_commands.Choice(name="7 Tage",value=7)])
    async def promote_cmd(self,i,member:discord.Member,rolle:discord.Role,probezeit:app_commands.Choice[int],grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für die Beförderung an.",ephemeral=True)
        web=__import__("webserver")
        role_ids={int(x) for x in web.load_config().get("team_role_ids",[]) if str(x).isdigit()}
        error=self._rank_change_error(i,member,rolle,role_ids,"promote")
        if not allowed(i,"promote",web) or locked() or error:
            return await i.response.send_message("❌ Beförderung blockiert: "+(error or "Berechtigung fehlt oder Pulse Emergency Lock ist aktiv."),ephemeral=True)
        async def do(x):
            await self._confirm_rank_change(x,member,rolle,grund.strip()[:1000],"promote",web,role_ids,probation_days=probezeit.value)
        await i.response.send_message(
            f"📈 **Beförderung vorbereiten**\n{member.display_name}: **{rolle.name}**\nProbezeit: {probezeit.value} Tage\nGrund: {grund.strip()}\n\nBestehende Team-Rangrollen werden durch den neuen Rang ersetzt. Fortfahren?",
            view=Confirm(i.user.id,do,key="promote",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="demote",description="Degradiert mit Pflichtgrund, Hierarchieschutz und Bestätigung.")
    async def demote_cmd(self,i,member:discord.Member,rolle:discord.Role,grund:str=""):
        if not grund.strip():
            return await i.response.send_message("❌ Bitte gib einen Pflichtgrund für die Degradierung an.",ephemeral=True)
        web=__import__("webserver")
        role_ids={int(x) for x in web.load_config().get("team_role_ids",[]) if str(x).isdigit()}
        error=self._rank_change_error(i,member,rolle,role_ids,"demote")
        if not allowed(i,"demote",web) or locked() or error:
            return await i.response.send_message("❌ Degradierung blockiert: "+(error or "Berechtigung fehlt oder Pulse Emergency Lock ist aktiv."),ephemeral=True)
        async def do(x):
            await self._confirm_rank_change(x,member,rolle,grund.strip()[:1000],"demote",web,role_ids)
        await i.response.send_message(
            f"📉 **Degradierung vorbereiten**\n{member.display_name}: **{rolle.name}**\nGrund: {grund.strip()}\n\nBestehende Team-Rangrollen werden durch den neuen Rang ersetzt. Fortfahren?",
            view=Confirm(i.user.id,do,key="demote",origin=i),
            ephemeral=True,
        )

    @app_commands.command(name="pulse-approve",description="Führt einen freizugebenden Server-Kick oder Team-Austritt aus.")
    async def approve_cmd(self,i,action_id:str):
        if not i.guild:
            return await i.response.send_message("Dieser Befehl funktioniert nur auf dem Server.",ephemeral=True)
        web=__import__("webserver")
        p,_=web.compute_perms(i.guild,i.user.id,web.load_config())
        if not p.get("can_promote") and not p.get("is_admin"):
            return await i.response.send_message("❌ Nur berechtigte Führungskräfte dürfen freigeben.",ephemeral=True)

        team_role_ids={int(x) for x in web.load_config().get("team_role_ids",[]) if str(x).isdigit()}
        with cx() as c:
            row=c.execute("SELECT * FROM suite_actions WHERE id=?",(action_id,)).fetchone()
            if not row or row["status"]!="awaiting_second" or row["created_by_id"]==str(i.user.id):
                return await i.response.send_message("❌ Kein freigabefähiger Vorgang oder du bist dessen Ersteller.",ephemeral=True)
            # DISC-2: pending actions expire, and the creator must still be entitled to the action at approval time
            # (a stale request from a since-demoted/removed creator must not be executed by a second person).
            if action_expired(row["created_at"]):
                c.execute("UPDATE suite_actions SET status='expired',updated_at=? WHERE id=? AND status='awaiting_second'",(iso(),action_id))
                return await i.response.send_message(f"❌ Dieser Vorgang ist nach {ACTION_TTL_HOURS} Stunden abgelaufen und wurde ungültig. Bitte neu anlegen.",ephemeral=True)
            creator=i.guild.get_member(int(row["created_by_id"])) if str(row["created_by_id"]).isdigit() else None
            creator_perms,_c=web.compute_perms(i.guild,int(row["created_by_id"]),web.load_config()) if creator else ({},None)
            if not creator or not (creator_perms.get("can_promote") or creator_perms.get("is_admin")):
                c.execute("UPDATE suite_actions SET status='cancelled',updated_at=? WHERE id=? AND status='awaiting_second'",(iso(),action_id))
                return await i.response.send_message("❌ Der Ersteller ist nicht mehr berechtigt oder nicht mehr auf dem Server – der Vorgang wurde verworfen.",ephemeral=True)
            try:
                payload=json.loads(row["payload_json"])
                target_id=int(payload["target_id"])
                reason=str(payload.get("reason","")).strip()
            except (ValueError,TypeError,KeyError,json.JSONDecodeError):
                return await i.response.send_message("❌ Der Vorgang enthält ungültige Daten.",ephemeral=True)
            operation=approved_action_operation(str(row["kind"]))
            # SEC-10: the second approval is subject to the same gates as creating the action – the
            # emergency lock, the warn-abuse safety lockout (allowed) and, for a real server kick, the
            # Discord permission of the approver.
            if locked() or not allowed(i,str(row["kind"]),web):
                return await i.response.send_message("❌ Freigabe blockiert: Berechtigung fehlt, Schutzsperre oder Pulse Emergency Lock ist aktiv.",ephemeral=True)
            if operation=="kick_member" and not (p.get("is_admin") or i.user.guild_permissions.kick_members):
                return await i.response.send_message("❌ Für einen echten Server-Kick brauchst du die Discord-Berechtigung „Mitglieder kicken“.",ephemeral=True)
            target=i.guild.get_member(target_id)
            if operation is None or not target or not reason:
                return await i.response.send_message("❌ Vorgang, Zielmitglied oder Pflichtgrund ist ungültig.",ephemeral=True)
            if target.top_role>=i.user.top_role:
                return await i.response.send_message("❌ Zielmitglied liegt auf oder über deiner höchsten Rolle.",ephemeral=True)

            bot_member=i.guild.me
            if bot_member is None:
                return await i.response.send_message("❌ Bot-Mitglied konnte nicht ermittelt werden.",ephemeral=True)
            if target.top_role>=bot_member.top_role:
                return await i.response.send_message("❌ Das Zielmitglied liegt auf oder über der höchsten Bot-Rolle; die Aktion wurde blockiert.",ephemeral=True)
            if operation=="kick_member" and not bot_member.guild_permissions.kick_members:
                return await i.response.send_message("❌ Dem Bot fehlt die Berechtigung „Mitglieder kicken“.",ephemeral=True)
            if operation=="remove_team_roles" and not bot_member.guild_permissions.manage_roles:
                return await i.response.send_message("❌ Dem Bot fehlt die Berechtigung „Rollen verwalten“.",ephemeral=True)
            team_roles=[r for r in target.roles if r.id in team_role_ids and not r.is_default()]
            if operation=="remove_team_roles":
                if not team_roles:
                    return await i.response.send_message("❌ Das Mitglied besitzt keine konfigurierten Teamrollen mehr.",ephemeral=True)
                if any(r.position>=bot_member.top_role.position for r in team_roles):
                    return await i.response.send_message("❌ Mindestens eine Teamrolle liegt auf oder über der Bot-Rolle.",ephemeral=True)

            if operation=="kick_member":
                # DISC-6: per-moderator kick/ban limit at the source (Anti-Nuke trusts the bot's own actions).
                import pulse_sanction_guard
                _lim_ok,_lim_msg=pulse_sanction_guard.reserve(i.guild.id,i.user.id,"kick",owner_id=i.guild.owner_id)
                if not _lim_ok:return await i.response.send_message("❌ "+_lim_msg,ephemeral=True)
            claimed=c.execute(
                "UPDATE suite_actions SET status='executing',approved_by_id=?,approved_by_name=?,updated_at=? WHERE id=? AND status='awaiting_second'",
                (str(i.user.id),i.user.display_name,iso(),action_id),
            ).rowcount
            if claimed!=1:
                return await i.response.send_message("❌ Dieser Vorgang wird bereits ausgeführt oder wurde schon freigegeben.",ephemeral=True)

        await i.response.defer(ephemeral=True,thinking=True)
        try:
            if operation=="kick_member":
                await target.kick(reason=f"Pulse Server-Kick {action_id} · {reason}"[:512])
                outcome=f"{target.display_name} wurde nach Zweitfreigabe vom Discord-Server gekickt."
            else:
                kick_result = await web.apply_team_kick_role_reset(
                    i.guild,
                    target,
                    web.load_config(),
                    f"Pulse Team-Kick {action_id} · {reason}",
                    actor=i.user,
                    actor_is_admin=bool(p.get("is_admin")),
                )
                if not kick_result.get("ok"):
                    failure = str(kick_result.get("message") or "Rollen konnten nicht sicher zurückgesetzt werden.")
                    with cx() as c:
                        c.execute(
                            "UPDATE suite_actions SET status='failed',updated_at=? WHERE id=? AND status='executing'",
                            (iso(), action_id),
                        )
                    audit(i.guild.id, i.user.id, i.user.display_name, target.id, target.display_name,
                          "action_failed", f"{action_id} · {failure}")
                    await i.followup.send("❌ " + failure, ephemeral=True)
                    return
                keep_roles = kick_result.get("keep_roles", [])
                keep_text = ", ".join(role.mention for role in keep_roles) or "Bürgerrolle und Ex-Teamler-Rolle"
                outcome = (
                    f"{target.display_name} wurde aus dem Team entfernt. "
                    f"Alle anderen Rollen wurden entfernt; behalten: {keep_text}. "
                    "Die Person bleibt auf dem Discord-Server."
                )

            with cx() as c:
                c.execute(
                    "UPDATE suite_actions SET status='approved',updated_at=? WHERE id=? AND status='executing'",
                    (iso(),action_id),
                )
            audit(i.guild.id,i.user.id,i.user.display_name,target.id,target.display_name,row["kind"],f"Zweitfreigabe {action_id} · Grund: {reason}")
            await i.followup.send("✅ "+action_id+" ausgeführt. "+outcome,ephemeral=True)
        except Exception as exc:
            with cx() as c:
                c.execute(
                    "UPDATE suite_actions SET status='failed',updated_at=? WHERE id=? AND status='executing'",
                    (iso(),action_id),
                )
            audit(i.guild.id,i.user.id,i.user.display_name,target.id,target.display_name,"action_failed",f"{action_id} · {type(exc).__name__}")
            await i.followup.send(
                f"❌ Ausführung von {action_id} fehlgeschlagen oder Ergebnis unklar ({type(exc).__name__}). Es erfolgt kein automatischer Wiederholungsversuch. Bitte Mitgliedschaft und Rollen prüfen, bevor ein neuer Vorgang angelegt wird.",
                ephemeral=True,
            )

    @app_commands.command(name="team-ping",description="Ping für alle, Führung, Aktive oder Diensthabende.")
    async def team_ping(self,i,scope:str="all",rolle:discord.Role=None):
        web=__import__("webserver")
        if not allowed(i,"team-ping",web):return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        if web.rate_limited(f"team-ping:{i.guild.id}:{i.user.id}",limit=1,window=60):
            return await i.response.send_message(
                "⏳ Du hast das Team gerade erst angepingt. Bitte warte 60 Sekunden, bevor du erneut einen Team-Ping sendest.",
                ephemeral=True,
            )
        ms=members(i.guild,web)
        if rolle:ms=[m for m in ms if rolle in m.roles]
        if scope=="leadership":ms=managers(i.guild,web)
        elif scope=="active":ms=[m for m in ms if str(m.status) in {"online","idle","dnd"}]
        elif scope=="duty":ms=[m for m in ms if str(m.id) in web.load_shifts().get("active_shifts",{})]
        await i.response.send_message(team_ping_message(ms))

    @app_commands.command(name="pulse-ticket",description="Erstellt ein internes Pulse-Ticket.")
    async def pulse_ticket(self,i,kategorie:str,beschreibung:str,prioritaet:str="normal"):
        web=__import__("webserver")
        if not allowed(i,"pulse-ticket",web):return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        tid=db.create_ticket(str(i.channel.id),str(i.guild.id),str(i.user.id),i.user.display_name,kategorie[:80],prioritaet)
        ms=managers(i.guild,web)
        loads=db.open_ticket_counts([manager.id for manager in ms],guild_id=i.guild.id)
        ms.sort(key=lambda manager:loads.get(str(manager.id),0))
        if ms:db.notify(ms[0].id,"🎫 Ticket zugewiesen",f"{tid} · {kategorie}","warning","/tickets",f"auto:{tid}",21600)
        e=PulseEmbed(title=f"🎫 Fall {tid}",description=beschreibung[:3500],color=_pulse_color("info"));e.add_field(name="Kategorie",value=kategorie[:80]);e.add_field(name="Priorität",value=prioritaet);await i.response.send_message(embed=e,view=TicketView(tid));audit(i.guild.id,i.user.id,i.user.display_name,tid,"","ticket_created",kategorie)

    @pulse_ticket.autocomplete("kategorie")
    async def pulse_ticket_category_autocomplete(self, i, current: str):
        return _suite_category_choices(i, current, permission_key="pulse-ticket")

    @pulse_ticket.autocomplete("prioritaet")
    async def pulse_ticket_priority_autocomplete(self, i, current: str):
        web = __import__("webserver")
        if not allowed(i, "pulse-ticket", web):
            return []
        return _suite_priority_choices(current)

    @app_commands.command(name="melden",description="Erstellt einen internen Modmail-/Meldungsfall.")
    async def melden(self,i,kategorie:str,beschreibung:str,prioritaet:str="normal"):
        aid="CASE-"+uuid.uuid4().hex[:4].upper()
        with cx() as c:c.execute("INSERT INTO suite_cases VALUES(?,?,?,?,?,?,?,?,?,?,?)",(aid,str(i.user.id),i.user.display_name,kategorie[:80],beschreibung[:3500],"open",prioritaet,"","",iso(),iso()))
        web=__import__("webserver")
        for m in managers(i.guild,web):db.notify(m.id,"🚨 Neuer Meldefall",f"{aid} · {kategorie}","warning","/suite/cases",f"case:{aid}",86400)
        audit(i.guild.id,i.user.id,i.user.display_name,aid,aid,"case_created",f"{kategorie} · {prioritaet}");await i.response.send_message("✅ Meldung wurde intern an die Führung übergeben.",ephemeral=True)

    @app_commands.command(
        name="vorschlag",
        description="Reiche anonym oder mit Namen einen Community-Vorschlag ein.",
    )
    @app_commands.describe(
        kategorie="Thema deines Vorschlags",
        anonym="Dein Name wird nicht in der Vorschlagsübersicht angezeigt",
    )
    @app_commands.choices(kategorie=[
        app_commands.Choice(name="Allgemein", value="general"),
        app_commands.Choice(name="Gameplay / Roleplay", value="gameplay"),
        app_commands.Choice(name="Support", value="support"),
        app_commands.Choice(name="Regelwerk", value="rules"),
        app_commands.Choice(name="Technik / Bug", value="technical"),
        app_commands.Choice(name="Neue Funktion", value="feature"),
    ])
    async def vorschlag(
        self,
        interaction: discord.Interaction,
        kategorie: app_commands.Choice[str],
        anonym: bool = False,
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Dieser Befehl ist nur auf einem Discord-Server verfügbar.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(CommunitySuggestionModal(kategorie.value, anonym))

    @app_commands.command(
        name="feedback",
        description="Reiche anonym oder mit Namen Feedback zu BOCHUM RP ein.",
    )
    @app_commands.describe(
        kategorie="Thema deines Feedbacks",
        anonym="Dein Name wird nicht in der Feedbackübersicht angezeigt",
    )
    @app_commands.choices(kategorie=[
        app_commands.Choice(name="Allgemein", value="general"),
        app_commands.Choice(name="Gameplay / Roleplay", value="gameplay"),
        app_commands.Choice(name="Support", value="support"),
        app_commands.Choice(name="Regelwerk", value="rules"),
        app_commands.Choice(name="Technik / Bug", value="technical"),
        app_commands.Choice(name="Neue Funktion", value="feature"),
    ])
    async def community_feedback(
        self,
        interaction: discord.Interaction,
        kategorie: app_commands.Choice[str],
        anonym: bool = False,
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Feedback kann nur auf einem Discord-Server eingereicht werden.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(
            CommunitySuggestionModal(kategorie.value, anonym, kind="feedback")
        )

    @app_commands.command(
        name="vorschlaege",
        description="Zeigt alle von der Führung freigegebenen Community-Abstimmungen.",
    )
    async def vorschlaege(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Abstimmungen sind nur auf einem Discord-Server verfügbar.",
                ephemeral=True,
            )
            return
        import pulse_community_feedback
        rows = pulse_community_feedback.list_voting_feedback(interaction.guild.id, limit=10)
        embed = PulseEmbed(
            title="🗳️ Community-Abstimmungen",
            description="Stimme mit `/vorschlag-abstimmen` für oder gegen einen freigegebenen Vorschlag."
            if rows else "Aktuell gibt es keine offenen Community-Abstimmungen.",
            color=_pulse_color("info"),
        )
        for row in rows:
            embed.add_field(
                name=f"{row['title']} · {row['id']}"[:256],
                value=(
                    f"**Kategorie:** {row['category']}\n"
                    f"{row['content'][:260]}\n"
                    f"**Dafür:** 👍 {row['votes_for']} · **Dagegen:** 👎 {row['votes_against']}"
                )[:1024],
                inline=False,
            )
        await interaction.response.send_message(embed=embed, ephemeral=False)

    @app_commands.command(
        name="vorschlag-abstimmen",
        description="Stimme für oder gegen einen freigegebenen Community-Vorschlag.",
    )
    @app_commands.describe(
        vorschlag="Der Vorschlag, über den du abstimmen möchtest",
        stimme="Deine Stimme",
    )
    @app_commands.choices(stimme=[
        app_commands.Choice(name="👍 Dafür", value="for"),
        app_commands.Choice(name="👎 Dagegen", value="against"),
    ])
    async def vorschlag_abstimmen(
        self,
        interaction: discord.Interaction,
        vorschlag: str,
        stimme: app_commands.Choice[str],
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Abstimmungen sind nur auf einem Discord-Server verfügbar.",
                ephemeral=True,
            )
            return
        import pulse_community_feedback
        try:
            result = pulse_community_feedback.cast_vote(
                interaction.guild.id,
                vorschlag,
                interaction.user.id,
                stimme.value,
            )
        except KeyError:
            await interaction.response.send_message(
                "❌ Dieser Vorschlag ist nicht (mehr) zur Abstimmung freigegeben.",
                ephemeral=True,
            )
            return
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        embed = PulseEmbed(
            title="✅ Stimme gespeichert",
            description=(
                f"Deine Stimme: **{'Dafür' if result['vote'] == 'for' else 'Dagegen'}**\n"
                f"**Dafür:** 👍 {result['for']} · **Dagegen:** 👎 {result['against']}\n"
                "Du kannst deine Stimme ändern, indem du erneut abstimmst."
            ),
            color=_pulse_color("success"),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @vorschlag_abstimmen.autocomplete("vorschlag")
    async def vorschlag_vote_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if interaction.guild is None:
            return []
        import pulse_community_feedback
        try:
            rows = pulse_community_feedback.list_voting_feedback(interaction.guild.id, limit=25)
        except (sqlite3.Error, OSError):
            return []
        needle = str(current or "").strip().casefold()
        choices = []
        for row in rows:
            haystack = f"{row['id']} {row['title']} {row['category']}".casefold()
            if needle and needle not in haystack:
                continue
            label = (
                f"{row['title'][:55]} · 👍{row['votes_for']} 👎{row['votes_against']} · {row['id'][-6:]}"
            )[:100]
            choices.append(app_commands.Choice(name=label, value=row["id"][:100]))
            if len(choices) >= 25:
                break
        return choices


    @melden.autocomplete("kategorie")
    async def melden_category_autocomplete(self, i, current: str):
        return _suite_category_choices(i, current)

    @melden.autocomplete("prioritaet")
    async def melden_priority_autocomplete(self, i, current: str):
        if i.guild is None:
            return []
        return _suite_priority_choices(current)

    @app_commands.command(
        name="spieler-meldung",
        description="Melde einen Spieler strukturiert und optional mit Beleg an das Team.",
    )
    @app_commands.describe(
        ziel="Name oder eindeutige Kennung des gemeldeten Spielerprofils",
        kategorie="Art des möglichen Regelverstoßes",
        beschreibung="Was ist passiert? Bitte sachlich und nachvollziehbar beschreiben.",
        prioritaet="Wie dringend ist eine Prüfung?",
        beleg="Optionaler Screenshot, PDF oder MP4-Beleg (maximal 10 MB)",
        bereich="IC = im Spiel, OOC = Discord/außerhalb des Spiels (optional, wird sonst vom Team zugeordnet)",
    )
    @app_commands.choices(kategorie=[
        app_commands.Choice(name="Regelverstoß", value="rule_violation"),
        app_commands.Choice(name="Cheating / Exploit", value="cheating"),
        app_commands.Choice(name="Belästigung", value="harassment"),
        app_commands.Choice(name="Sonstiges", value="other"),
    ])
    @app_commands.choices(prioritaet=[
        app_commands.Choice(name="Niedrig", value="low"),
        app_commands.Choice(name="Normal", value="normal"),
        app_commands.Choice(name="Hoch", value="high"),
        app_commands.Choice(name="Dringend", value="urgent"),
    ])
    @app_commands.choices(bereich=[
        app_commands.Choice(name="IC (im Spiel)", value="ic"),
        app_commands.Choice(name="OOC (Discord / außerhalb des Spiels)", value="ooc"),
    ])
    async def spieler_meldung(
        self,
        i: discord.Interaction,
        ziel: str,
        kategorie: app_commands.Choice[str],
        beschreibung: str,
        prioritaet: app_commands.Choice[str],
        beleg: discord.Attachment | None = None,
        bereich: app_commands.Choice[str] | None = None,
    ):
        if i.guild is None:
            await i.response.send_message(
                "❌ Spielermeldungen können nur auf einem Discord-Server eingereicht werden.",
                ephemeral=True,
            )
            return
        evidence = None
        if beleg is not None:
            evidence = {
                "filename": beleg.filename,
                "content_type": beleg.content_type,
                "size": beleg.size,
                "url": str(beleg.url),
            }
        try:
            import pulse_player_reports
            row = pulse_player_reports.create_report(
                i.guild.id, i.user.id, i.user.display_name, ziel,
                kategorie.value, beschreibung, prioritaet.value, evidence, bereich.value if bereich else "",
            )
        except ValueError as exc:
            await i.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        except sqlite3.Error as exc:
            print(f"Spielermeldung konnte nicht gespeichert werden: {type(exc).__name__}")
            await i.response.send_message(
                "❌ Deine Meldung konnte wegen eines Datenbankfehlers nicht gespeichert werden.",
                ephemeral=True,
            )
            return
        web = __import__("webserver")
        try:
            for manager in managers(i.guild, web):
                db.notify(
                    manager.id, "🚨 Neue Spielermeldung",
                    f"{row['id']} · {row['target_name']}", "warning",
                    "/suite/cases", f"player-report:{row['id']}:{manager.id}", 86400,
                )
        except Exception as exc:
            print(f"Spielermeldung-Hinweis konnte nicht versendet werden: {type(exc).__name__}")
        audit(
            i.guild.id, i.user.id, i.user.display_name, row["id"],
            row["target_name"], "player_report_created",
            f"{row['category']} · {row['priority']}",
        )
        await i.response.send_message(
            f"✅ Deine Spielermeldung **{row['id']}** wurde vertraulich an das Team übergeben. "
            "Den Bearbeitungsstand findest du mit /meine-meldungen.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(
        name="meine-meldungen",
        description="Zeigt dir den Bearbeitungsstand deiner eigenen Spielermeldungen.",
    )
    async def meine_meldungen(self, i: discord.Interaction):
        if i.guild is None:
            await i.response.send_message("❌ Nur auf einem Discord-Server verfügbar.", ephemeral=True)
            return
        import pulse_player_reports
        rows = pulse_player_reports.list_user_reports(i.guild.id, i.user.id, limit=10)
        embed = PulseEmbed(
            title="📋 Meine Spielermeldungen",
            description="Hier siehst nur du den Bearbeitungsstand deiner letzten Meldungen."
            if rows else "Du hast in diesem Server noch keine Spielermeldungen eingereicht.",
            color=_pulse_color("info"),
        )
        for row in rows:
            embed.add_field(
                name=f"{row['id']} · {row['target_name']}"[:256],
                value=f"**Status:** {row['status']} · **Priorität:** {row['priority']}\n{row['description'][:650]}"[:1024],
                inline=False,
            )
        await i.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="pulse-home",description="Öffnet das Pulse TeamOS Command Center.")
    async def pulse_home(self,i):
        web=__import__("webserver")
        if not allowed(i,"pulse-suite",web):
            return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        if not PUBLIC_BASE_URL:
            return await i.response.send_message("⚠️ PUBLIC_BASE_URL fehlt. Setze die öffentliche Dashboard-URL für Discord-Linkbuttons.",ephemeral=True)
        url=PUBLIC_BASE_URL+"/ultimate"
        v=discord.ui.View(timeout=120)
        v.add_item(discord.ui.Button(label="Command Center öffnen",style=discord.ButtonStyle.link,emoji="⚡",url=url))
        await i.response.send_message("⚡ Pulse TeamOS Command Center",view=v,ephemeral=True)

    @app_commands.command(name="pulse-panel",description="Zeigt das Pulse TeamOS Discord-Control-Panel.")
    async def pulse_panel(self,i):
        web=__import__("webserver")
        if not allowed(i,"pulse-panel",web):return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        if not PUBLIC_BASE_URL:return await i.response.send_message("⚠️ PUBLIC_BASE_URL fehlt. Setze die öffentliche Dashboard-URL für Discord-Linkbuttons.",ephemeral=True)
        v=discord.ui.View(timeout=None)
        for label,path,em in [("Command Center","/ultimate","⚡"),("Führung","/suite","🎯"),("Team","/suite/team","👥"),("Warnungen","/warns","⚠️"),("Tickets","/tickets","🎫"),("Aufgaben","/suite/tasks","📋"),("Bewerbungen","/suite/applications","📝"),("Audit","/suite/audit","🛡")]:v.add_item(discord.ui.Button(label=label,style=discord.ButtonStyle.link,emoji=em,url=PUBLIC_BASE_URL+path))
        await i.response.send_message("⚡ Pulse TeamOS Control Panel",view=v,ephemeral=True)

    @app_commands.command(name="pulse-lock",description="Sperrt kritische Pulse-Teamaktionen.")
    async def pulse_lock(self,i):
        web=__import__("webserver");p,_=web.compute_perms(i.guild,i.user.id,web.load_config())
        if not p.get("is_admin"):return await i.response.send_message("❌ Nur Administratoren.",ephemeral=True)
        set_setting("emergency_lock",True);audit(i.guild.id,i.user.id,i.user.display_name,"","Pulse","emergency_lock","Emergency Lock aktiviert");await i.response.send_message("🚨 Emergency Lock aktiv.",ephemeral=True)

    @app_commands.command(name="pulse-unlock",description="Entsperrt kritische Pulse-Teamaktionen.")
    async def pulse_unlock(self,i):
        web=__import__("webserver");p,_=web.compute_perms(i.guild,i.user.id,web.load_config())
        if not p.get("is_admin"):return await i.response.send_message("❌ Nur Administratoren.",ephemeral=True)
        set_setting("emergency_lock",False);audit(i.guild.id,i.user.id,i.user.display_name,"","Pulse","emergency_unlock","Emergency Lock deaktiviert");await i.response.send_message("✅ Emergency Lock deaktiviert.",ephemeral=True)

    @app_commands.command(name="pulse-permission",description="Ordnet eine zusätzliche Rolle einem Pulse-Befehl zu.")
    async def pulse_permission(self,i,befehl:str,rolle:discord.Role):
        web=__import__("webserver");p,_=web.compute_perms(i.guild,i.user.id,web.load_config())
        if not p.get("is_admin"):return await i.response.send_message("❌ Nur Administratoren.",ephemeral=True)
        r=setting("command_roles",{}) or {};r.setdefault(befehl,[]);r[befehl]=sorted(set(r[befehl]+[rolle.id]));set_setting("command_roles",r);audit(i.guild.id,i.user.id,i.user.display_name,"",befehl,"permission_changed",rolle.name);await i.response.send_message(f"✅ {rolle.mention} darf /{befehl} verwenden.",ephemeral=True)

    @app_commands.command(name="activity-check",description="Startet sofort einen Activity Check 2.0.")
    async def activity_check(self,i):
        web=__import__("webserver")
        if not allowed(i,"activity-check",web):return await i.response.send_message("❌ Kein Zugriff.",ephemeral=True)
        cog=self.bot.get_cog("ActivityCheckCog")
        if not cog:return await i.response.send_message("❌ Activity Check Cog nicht geladen.",ephemeral=True)
        msg=await cog.send_check_message(i.channel);await i.response.send_message("✅ Activity Check gestartet." if msg else "⚠️ Heute existiert bereits einer.",ephemeral=True)

    @commands.Cog.listener()
    async def on_member_update(self,before,after):
        web=__import__("webserver");ids={int(x) for x in web.load_config().get("team_role_ids",[])};bt=any(r.id in ids for r in before.roles);at=any(r.id in ids for r in after.roles)
        if at and not bt:
            upsert_member(after);ts=db.training_list()[:1]
            if ts:
                with cx() as c:
                    if not c.execute("SELECT 1 FROM suite_training_assignments WHERE training_id=? AND user_id=?",(ts[0]["id"],str(after.id))).fetchone():c.execute("INSERT INTO suite_training_assignments VALUES(?,?,?,?,?,?,?,?)",(f"asg_{uuid.uuid4().hex[:10]}",ts[0]["id"],str(after.id),after.display_name,"assigned","0","Pulse Onboarding",iso()))
            try:
                db.create_task("Pulse-Onboarding · "+after.display_name,"Profil prüfen, Rollen/Channels prüfen, erste Schulung abschließen und Teamregeln bestätigen.",str(after.id),after.display_name,"0","Pulse Onboarding")
            except Exception:
                pass
            db.notify(after.id,"🎉 Willkommen im Team",f"Dein Pulse-Onboarding für {after.guild.name} wurde eingerichtet.","info",f"/suite/member/{after.id}",f"onboard:{after.id}",86400)
            try:  # BOT-11: onboarding checklist (roles, channels, training, mentor, probation, rules)
                import pulse_checklists
                pulse_checklists.start(after.id,after.display_name,"onboarding")
            except Exception as exc:
                print(f"⚠️ Onboarding-Checkliste nicht angelegt: {type(exc).__name__}")
            for m in managers(after.guild,web):
                if m.id!=after.id:db.notify(m.id,"👋 Neues Teammitglied",f"{after.display_name} wurde automatisch eingerichtet.","info",f"/suite/member/{after.id}",f"newteam:{after.id}",86400)
        elif bt and not at:
            with cx() as c:c.execute("UPDATE suite_members SET archived_at=?,last_seen=? WHERE user_id=?",(iso(),iso(),str(after.id)))
            ms=managers(after.guild,web);replacement=ms[0] if ms else None
            if replacement:
                for t in db.list_tickets(limit=3000):
                    if str(t.get("claimed_by_id"))==str(after.id) and t.get("status")!="closed":
                        db.claim_ticket(t["id"],replacement.id,replacement.display_name)
            sh=web.load_shifts()
            live=sh.get("active_shifts",{}).pop(str(after.id),None)
            if live:
                live["duration_seconds"]=web.shift_elapsed(live);live["auto_closed"]=True;live["auto_closed_reason"]=web.OFFBOARDING_CLOSE_REASON
                sh.setdefault("history",[]).append(live);web.save_json(web.SHIFTS_FILE,sh)
            for m in ms:db.notify(m.id,"🚪 Offboarding",f"{after.display_name} hat das Team verlassen. Offene Tickets wurden übertragen und die laufende Schicht beendet.","warning","/suite/team",f"offboard:{after.id}",86400)
            try:  # BOT-11: offboarding checklist; what Pulse just did is ticked already
                import pulse_checklists
                pulse_checklists.start(after.id,after.display_name,"offboarding",
                                       {"roles_removed":True,"tickets":bool(replacement),"shift":True})
            except Exception as exc:
                print(f"⚠️ Offboarding-Checkliste nicht angelegt: {type(exc).__name__}")

    @commands.Cog.listener()
    async def on_member_remove(self,member):
        if member.bot:return
        with cx() as c:c.execute("UPDATE suite_members SET archived_at=?,last_seen=? WHERE user_id=?",(iso(),iso(),str(member.id)))
        web=__import__("webserver");ms=managers(member.guild,web);replacement=ms[0] if ms else None
        if replacement:
            for t in db.list_tickets(limit=3000):
                if str(t.get("claimed_by_id"))==str(member.id) and t.get("status")!="closed":db.claim_ticket(t["id"],replacement.id,replacement.display_name)
        for m in ms:db.notify(m.id,"🚪 Teammitglied offline",f"{member.display_name} hat den Server verlassen. Offene Vorgänge prüfen.","warning","/suite/team",f"left:{member.id}",86400)

async def setup(bot):await bot.add_cog(PulseSuite(bot))


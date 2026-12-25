"""Local UI preview (development only): the real dashboard with a fake Discord server and fake login.

    python tools/preview_server.py [--port 8765] [--role admin|team]

* Binds to 127.0.0.1 only, uses temporary copies of all data files, never connects to Discord.
* `auth` is replaced by a fake login (admin or plain team member) – this file is never imported by
  main.py or the bot; it exists so UI changes can be checked in a browser (desktop and mobile).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _register_e2e_hooks(app) -> None:
    """Failure switches for tests/test_e2e_dashboard.py – only with --e2e-hooks, only in this preview process.

    * POST /__preview/maintenance {"on": true|false}: the real restore lock (pulse_backup), so every save_json
      raises JsonWriteBlocked and the real 503 page is shown.
    * GET /__preview/fail: an unexpected exception, rendered by the real 500 handler (error ID).
    """
    import pulse_backup
    from fastapi import Body
    from fastapi.responses import JSONResponse

    @app.post("/__preview/maintenance")
    async def preview_maintenance(on: bool = Body(embed=True)):  # no Request annotation: __future__ annotations
        (pulse_backup._MAINTENANCE.set if on else pulse_backup._MAINTENANCE.clear)()
        return JSONResponse({"ok": True, "maintenance": pulse_backup.maintenance_active()})

    @app.post("/__preview/apps-unreadable")
    async def preview_apps_unreadable(on: bool = Body(embed=True)):
        """Application data cannot be read (real read error inside ws.load_json) - the board must show its error state."""
        import webserver as ws
        if on and not getattr(ws, "_e2e_real_load_json", None):
            ws._e2e_real_load_json = ws.load_json

            def broken(filepath, default):
                if os.path.abspath(filepath) == os.path.abspath(ws.APPS_FILE):
                    raise OSError("E2E: Bewerbungsdaten nicht lesbar")
                return ws._e2e_real_load_json(filepath, default)
            ws.load_json = broken
        elif not on and getattr(ws, "_e2e_real_load_json", None):
            ws.load_json = ws._e2e_real_load_json
            ws._e2e_real_load_json = None
        return JSONResponse({"ok": True, "unreadable": on})

    @app.post("/__preview/flag")
    async def preview_flag(key: str = Body(embed=True), on: bool = Body(embed=True)):
        import pulse_flags
        pulse_flags.set_enabled(key, on)
        return JSONResponse({"ok": True, key: pulse_flags.enabled(key)})

    @app.get("/__preview/fail")
    async def preview_fail():
        raise RuntimeError("E2E: absichtlich ausgelöster Serverfehler")


def _seed_applications(ws) -> None:
    """Synthetic board data: every column filled, one overdue card, one card assigned to the admin, review/answer
    texts of *other* reviewers that must never appear on the board (E2E checks that)."""
    now = datetime.now(timezone.utc)

    def ago(days):
        return (now - timedelta(days=days)).isoformat()
    secret = {"practical_answers": [{"title": "Praxisaufgabe 1", "prompt": "Synthetische Aufgabe", "answer": "GEHEIME-ANTWORT-4711", "review_guide": "-"}],
              "reviews": {"3": {"reviewer_id": "3", "reviewer_name": "Lena Leitung", "ratings": {"fachwissen": 5, "auftreten": 2},
                                "comment": "GEHEIME-BEWERTUNG-0815", "updated_at": ago(1)}}}
    apps = {
        "e2e-eingang": {"status": "pending", "user_id": "9001", "name": "Erika Eingang", "career_label": "Support",
                        "created_at": ago(1), "reviews": {}},
        "e2e-ueberfaellig": {"status": "pending", "user_id": "9002", "name": "Ulf Überfällig", "career_label": "Support",
                             "created_at": ago(12), "reviews": {}},
        "e2e-pruefung": {"status": "pending", "user_id": "9003", "name": "Paula Prüfung", "career_label": "Moderation",
                         "created_at": ago(4), "assignments": [{"reviewer_id": "1", "reviewer_name": "Admin Anna"},
                                                                {"reviewer_id": "3", "reviewer_name": "Lena Leitung"}], **secret},
        "e2e-gespraech": {"status": "interview", "user_id": "9004", "name": "Gerd Gespräch", "career_label": "Support",
                          "created_at": ago(9), "interview_invited_at": ago(2), "reviews": {}},
        "e2e-probezeit": {"status": "hired", "user_id": "9005", "name": "Paul Probezeit", "career_label": "Support",
                          "created_at": ago(20), "decided_at": ago(5), "decided_by": "Admin Anna"},
        "e2e-team": {"status": "accepted", "user_id": "9006", "name": "Tina Team", "career_label": "Support",
                     "created_at": ago(20), "decided_at": ago(3), "decided_by": "Admin Anna"},
        "e2e-abgelehnt": {"status": "rejected", "user_id": "9007", "name": "Anton Abgelehnt", "career_label": "Support",
                          "created_at": ago(15), "decided_at": ago(2), "decided_by": "Admin Anna", **secret},
    }
    ws.save_json(ws.APPS_FILE, apps)
    import pulse_flags  # the board is a switchable function (default off, route answers 404): the preview switches it on
    pulse_flags.set_enabled("application_board", True)
    ws.save_json(ws.DATA_FILE, {"9005": {"probation": {"active": True, "started_at": ago(5)}}})


def _seed_interviews(ws) -> None:
    """Synthetic interview data (#99): applications in the interview phase, two of them already booked with a
    calendar row, plus a plain team event. Fake names only; reviewer 3 (Lena Leitung) is shared on purpose."""
    import pulse_db
    import pulse_interviews as iv
    tz = ws.now_de().tzinfo
    midnight = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)

    def person(user_id, name, reviewers):
        return {"status": "interview", "user_id": user_id, "name": name, "career_label": "Support", "created_at": midnight.isoformat(),
                "interview_invited_at": midnight.isoformat(), "reviews": {},
                "assignments": [{"reviewer_id": r, "reviewer_name": n} for r, n in reviewers]}
    lena, rita = [("3", "Lena Leitung")], [("4", "Rita Recruiting")]
    apps = {"iv-anna": person("9101", "Anna Alpha", lena), "iv-bernd": person("9102", "Bernd Beta", lena),
            "iv-cora": person("9103", "Cora Gamma", rita), "iv-fest": person("9104", "Fritz Fest", lena),
            "iv-absage": person("9105", "Anja Absage", rita), "iv-mobil": person("9106", "Mona Mobil", []),
            "iv-leer": {"status": "pending", "user_id": "9107", "name": "Pia Prüfung", "created_at": midnight.isoformat(), "reviews": {}}}

    def book(app_id, days, hour, lead="3", lead_name="Lena Leitung"):
        iv.schedule(apps, app_id, start=midnight + timedelta(days=days, hours=hour), minutes=30, lead_id=lead, lead_name=lead_name,
                    actor_id="1", actor_name="Admin Anna", save=lambda data: ws.save_json(ws.APPS_FILE, data), db=pulse_db)
    book("iv-fest", 5, 14)
    book("iv-absage", 6, 16)
    ws.save_json(ws.APPS_FILE, apps)
    soon = (midnight + timedelta(days=5, hours=9)).astimezone(timezone.utc)
    pulse_db.create_calendar_event("Teammeeting", soon.isoformat(timespec="seconds"), None, "meeting", "Discord", "Allgemein", "1", "Admin Anna")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--role", choices=("admin", "recruiter", "team"), default="admin")
    parser.add_argument("--e2e-hooks", action="store_true",
                        help="Test-only routes under /__preview/ to provoke server-side failures (E2E tests)")
    parser.add_argument("--seed-applications", action="store_true",
                        help="Synthetic applications for the recruiting board (fake names, no real data)")
    parser.add_argument("--seed-interviews", action="store_true",
                        help="Synthetic interview appointments and calendar rows (#99; fake names, no real data)")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252; the start messages use emoji
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    tmp = tempfile.mkdtemp(prefix="pulse-preview-")
    os.environ["PULSE_DB_PATH"] = str(Path(tmp) / "pulse.db")
    sys.path.insert(0, str(ROOT))
    os.chdir(tmp)  # relative runtime files (backups/, shifts.json …) land in the temp folder

    import uvicorn
    import webserver as ws
    from tests.fakes import FakeChannel, FakeGuild, FakeMember, FakeRole

    for name in ("DATA_FILE", "CONFIG_FILE", "LOGS_FILE", "SHIFTS_FILE", "MEETINGS_FILE", "APPS_FILE", "AUDIT_FILE"):
        setattr(ws, name, str(Path(tmp) / Path(getattr(ws, name)).name))
    ws.BASE_DIR = Path(tmp)
    ws.DATA_DIR = Path(tmp)  # Phase 13: runtime data root
    ws.VOICE_SUPPORT_AUDIO_DIR = ws.DATA_DIR / "uploads" / "voice_support_audio"
    # Guard (P8-06): webserver.py changed into the repository on import until Phase 9 – stay in the temp folder, so
    # relative runtime files (backups/, logs/, …) never land in the checkout, which may hold real data.
    os.chdir(tmp)
    ws.BACKUP_DIR = str(Path(tmp) / "backups")
    ws.DB_ABMELDUNGEN = str(Path(tmp) / "abmeldungen.db")
    # Phase 10: computed from the checkout on import – /team and /activity-check opened (and created) it there
    ws.ACTIVITY_DB = str(Path(tmp) / "activity_check.db")

    team = FakeRole(100, "Supporter", position=3)
    lead = FakeRole(101, "Leitung", position=5)
    recruiting = FakeRole(102, "Recruiting", position=4)
    members = [FakeMember(1, "Admin Anna", roles=[lead], admin=True),
               FakeMember(2, "Max Muster", roles=[team]), FakeMember(3, "Lena Leitung", roles=[lead]),
               FakeMember(4, "Rita Recruiting", roles=[recruiting])]
    for m in members:
        m.status, m.activity, m.activities, m.nick, m.joined_at = "online", None, (), None, None
        m.top_role = m.roles[0] if m.roles else team
        m.color = SimpleNamespace(value=0x5B5CF0)
    guild = FakeGuild(gid=ws.GUILD_ID, members=members, roles=[team, lead, recruiting],
                      channels=[FakeChannel(10, "allgemein"), FakeChannel(11, "team-logs")], owner_id=1)
    guild.categories = []
    for m in members:
        m.guild = guild  # the role manager reads member.guild
    import discord  # Phase 7: @everyone with real permissions for the visibility check, a bot for /status
    guild.default_role = SimpleNamespace(id=guild.id, name="@everyone", permissions=discord.Permissions(view_channel=True))
    for role in guild.roles:
        role.permissions = discord.Permissions.none()
    for channel in guild.channels:
        channel.overwrites = {}
    # Offline stand-in: no cogs loaded and never "ready", so pages show their honest offline state.
    ws.app.state.bot = SimpleNamespace(get_guild=lambda _: guild, get_user=lambda _: None, cogs={},
                                       get_cog=lambda _name: None, is_ready=lambda: False,
                                       is_closed=lambda: False, latency=0.0, guilds=[guild], user=None,
                                       intents=discord.Intents.default())
    ws.init_runtime()
    ws.save_json(ws.CONFIG_FILE, {"team_role_ids": [100, 101, 102],
                                  "permissions": {"101": {k: True for k in ws.PERM_KEYS},
                                                  # recruiting staff: may decide applications, but is not leadership
                                                  "102": {"can_view_dashboard": True, "can_manage_applications": True}}})
    if args.seed_applications:
        _seed_applications(ws)
    if args.seed_interviews:
        _seed_interviews(ws)

    user = {"admin": members[0], "recruiter": members[3]}.get(args.role, members[1])

    def fake_auth(request, session, perm="can_view_dashboard", admin=False):
        from fastapi import HTTPException
        config = ws.load_config()
        perms, member = ws.compute_perms(guild, user.id, config)
        if admin and not perms.get("is_admin"):
            raise HTTPException(status_code=403, detail="Dieser Bereich ist nur für Administratoren.")
        if perm and not perms.get(perm) and not perms.get("is_admin"):
            raise HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung.")
        q = request.query_params
        return SimpleNamespace(user={"id": str(user.id), "global_name": user.display_name, "username": user.name},
                               guild=guild, guild_name=guild.name, perms=perms, config=config, member=member,
                               msg=q.get("msg", ""), msg_ok=q.get("t", "ok") != "err")

    ws.auth = fake_auth
    if args.e2e_hooks:
        _register_e2e_hooks(ws.app)
    print(f"Pulse-Vorschau: http://127.0.0.1:{args.port}/me  (Rolle: {args.role}, Daten: {tmp})")
    uvicorn.run(ws.app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

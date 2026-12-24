"""Api V2 routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.post("/ultimate/system/api-key")
    async def ultimate_api_key_create(
        request: Request,
        name: str = ultimate.Form(...),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        # Externe Schlüssel überdauern Teamaustritte (Sessions nicht) – deshalb nur Administratoren.
        if not ctx.perms.get("is_admin"):
            raise ultimate.HTTPException(status_code=403, detail="API-Keys dürfen nur Administratoren erstellen.")
        form = await request.form()
        scopes = [x for x in form.getlist("scopes") if x in ultimate.API_SCOPES] if "scopes_sent" in form else list(ultimate.API_SCOPES)
        if not scopes:
            return ultimate.HTMLResponse("<p>Bitte mindestens einen Bereich wählen. <a href='/ultimate/system'>Zurück</a></p>", status_code=400)
        days = ultimate.API_EXPIRY_CHOICES.get(str(form.get("expires_days") or "365"), 365)
        expires = ultimate.iso(ultimate.utcnow() + ultimate.timedelta(days=days)) if days else None
        raw = "pulse_" + ultimate.secrets.token_urlsafe(32)
        token_hash = ultimate.hashlib.sha256(raw.encode()).hexdigest()
        with ultimate.cx() as c:
            c.execute(
                "INSERT INTO ultimate_api_keys(id,name,token_hash,created_by_id,created_at,revoked_at,scopes,expires_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (ultimate.uid("key"), name.strip()[:100], token_hash, str(ctx.user["id"]), ultimate.iso(), None, ",".join(scopes), expires),
            )
        ultimate.audit(ctx, "API-Key erstellt", f"{name.strip()[:100]} · {','.join(scopes)} · " + (f"bis {expires[:10]}" if expires else "unbefristet"))
        # Token is returned exactly once.
        return ultimate.HTMLResponse(
            f"<html><body style='font-family:system-ui;padding:30px;background:#070b12;color:#fff'>"  # design-lint: standalone (einmalige API-Key-Seite ohne Dashboard-Shell)
            f"<h2>API-Key erstellt</h2><p>Speichere diesen Schlüssel jetzt sicher:</p>"
            f"<code style='display:block;padding:15px;background:#111b2a;border-radius:10px'>{ultimate.esc(raw)}</code>"  # design-lint: standalone (einmalige API-Key-Seite ohne Dashboard-Shell)
            f"<p>Der Token wird danach nicht erneut angezeigt.</p><a href='/ultimate/system'>Zurück</a></body></html>"
        )

    @app.get("/ultimate/api/v2/overview")
    async def ultimate_api_v2_overview(request: Request):
        ultimate.require_api_key(request, "overview")  # U-14
        import webserver
        guild = getattr(request.app.state, "bot", None).get_guild(webserver.GUILD_ID) if getattr(request.app.state, "bot", None) else None
        if not guild:
            raise ultimate.HTTPException(503, "Discord nicht bereit.")
        members = ultimate.team_members(guild)
        cases = ultimate.case_rows(500)
        with ultimate.cx() as c:
            feedback = c.execute("SELECT COUNT(*) FROM ultimate_feedback WHERE status IN ('new','reviewing')").fetchone()[0]
            polls = c.execute("SELECT COUNT(*) FROM ultimate_polls WHERE active=1").fetchone()[0]
        return ultimate.JSONResponse({
            "version": getattr(webserver, "PULSE_VERSION", "unknown"),
            "team_total": len(members),
            "online": sum(str(m.status) in {"online","idle","dnd"} for m in members),
            "in_service": len(webserver.load_shifts().get("active_shifts", {})),
            "open_cases": sum(x["status"] not in ("closed","resolved") for x in cases),
            "open_feedback": feedback,
            "active_polls": polls,
        })

    @app.get("/ultimate/api/v2/team")
    async def ultimate_api_v2_team(request: Request):
        ultimate.require_api_key(request, "team")  # U-14
        import webserver
        bot = getattr(request.app.state, "bot", None)
        guild = bot.get_guild(webserver.GUILD_ID) if bot else None
        if not guild:
            raise ultimate.HTTPException(503, "Discord nicht bereit.")
        rows = []
        shared = ultimate.stats_context()
        for m in ultimate.team_members(guild):
            s = ultimate.member_stats(m, shared)
            rows.append({
                "id": m.id, "name": m.display_name, "status": str(m.status),
                "score": s["score"], "weekly_hours": round(s["weekly_seconds"]/3600, 2),
                "warnings": s["warnings"], "activity_pct": s["activity_pct"],
            })
        return ultimate.JSONResponse({"ok": True, "members": rows})

    @app.get("/ultimate/metrics")
    async def ultimate_metrics(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, perm="can_view_analytics")
        members = ultimate.team_members(ctx.guild)
        data = []
        shared = ultimate.stats_context()
        for m in members:
            s = ultimate.member_stats(m, shared)
            data.append({"id":m.id,"name":m.display_name,"score":s["score"],"weekly_hours":round(s["weekly_seconds"]/3600,2),"tickets":s["closed_tickets"],"warnings":(s["warnings"] if __import__("webserver").can_see_warnings(ctx.perms,ctx.user.get("id"),m.id) else None)})
        return ultimate.JSONResponse({"generated_at":ultimate.iso(),"members":data})

    @app.get("/ultimate/api/monitor")
    async def ultimate_api_monitor(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        import platform
        import shutil
        import webserver

        bot = getattr(request.app.state, "bot", None)
        guild = ctx.guild
        ultimate_db_ok = False
        pulse_db_ok = False
        enabled_automations = 0
        automation_failures_24h = 0
        try:
            with ultimate.cx() as c:
                c.execute("SELECT 1").fetchone()
            ultimate_db_ok = True
            with ultimate.cx() as c:
                enabled_automations = int(c.execute(
                    "SELECT COUNT(*) FROM ultimate_automations WHERE enabled=1"
                ).fetchone()[0])
                cutoff = ultimate.iso(ultimate.utcnow() - ultimate.timedelta(hours=24))
                automation_failures_24h = int(c.execute(
                    "SELECT COUNT(*) FROM ultimate_automation_runs WHERE status='error' AND started_at>=?",
                    (cutoff,),
                ).fetchone()[0])
        except Exception:
            ultimate_db_ok = False
        try:
            with ultimate.db.connect() as c:
                c.execute("SELECT 1").fetchone()
            pulse_db_ok = True
        except Exception:
            pulse_db_ok = False

        backup_dir = ultimate.Path(webserver.BACKUP_DIR)
        backup_files = []
        try:
            backup_files = sorted(
                (name for name in ultimate.os.listdir(backup_dir)
                 if webserver.BACKUP_NAME_RE.fullmatch(name)),
                key=lambda name: (backup_dir / name).stat().st_mtime,
                reverse=True,
            )
        except OSError:
            backup_files = []

        disk_free_mb = 0
        disk_used_percent = 100.0
        try:
            disk = shutil.disk_usage(str(webserver.DATA_DIR))
            disk_free_mb = round(disk.free / (1024 * 1024))
            disk_used_percent = round((disk.total - disk.free) * 100 / max(1, disk.total), 1)
        except OSError:
            pass

        mod = bot.get_cog("AIModeration") if bot else None
        mod_queue = getattr(mod, "queue", None)
        ai_moderation = {
            "enabled": bool(mod and getattr(mod, "enabled", False)
                            and getattr(mod, "api_key", "")
                            and getattr(mod, "review_channel_id", 0)),
            "queue": int(mod_queue.qsize()) if mod_queue else 0,
            "queue_max": int(getattr(mod, "max_queue_size", 0)) if mod else 0,
            "queue_drops": int(getattr(mod, "_queue_drops", 0)) if mod else 0,
            "paused_queue_drops": int(getattr(mod, "_paused_queue_drops", 0)) if mod else 0,
            "paused_seconds": max(0, int(getattr(mod, "_paused_until", 0) - ultimate.time.monotonic())) if mod else 0,
            "rate_limit_failures": int(getattr(mod, "_rate_limit_failures", 0)) if mod else 0,
            "review_channel_ready": bool(guild and mod and guild.get_channel(getattr(mod, "review_channel_id", 0))),
        }
        support = bot.get_cog("SupportAssistant") if bot else None
        ai_support = {
            "enabled": bool(support and getattr(support, "enabled", False) and getattr(support, "api_key", "")),
            "history_count": len(getattr(support, "_history", {})) if support else 0,
            "tracked_users": len(getattr(support, "_user_last_request", {})) if support else 0,
            "paused_seconds": max(0, int(getattr(support, "_api_paused_until", 0) - ultimate.time.monotonic())) if support else 0,
        }
        discord_ready = bool(bot and bot.is_ready() and guild)
        return ultimate.JSONResponse({
            "ok": discord_ready and ultimate_db_ok and pulse_db_ok and disk_used_percent < 95,
            "timestamp": ultimate.iso(),
            "version": getattr(webserver, "PULSE_VERSION", "unknown"),
            "python": platform.python_version(),
            "process_rss_mb": ultimate.process_rss_mb(),
            "container_memory_mb": ultimate.container_memory_mb(),
            "process_peak_rss_mb": ultimate.process_peak_rss_mb(),
            "ram_guard": {
                "level": ultimate.memory_guard_level(ultimate.container_memory_mb()),
                "warn_mb": ultimate.RAM_WARN_MB,
                "critical_mb": ultimate.RAM_CRITICAL_MB,
                "emergency_mb": ultimate.RAM_EMERGENCY_MB,
                "recovery_mb": ultimate.RAM_RECOVERY_MB,
            },
            "ram_trend": ultimate.ram_trend_snapshot(),
            "discord_cached_messages": len(getattr(bot, "cached_messages", ())) if bot else 0,
            "discord_message_cache_limit": getattr(bot, "pulse_message_cache_limit", None) if bot else None,
            "discord_ready": discord_ready,
            "discord_latency_ms": round(float(bot.latency) * 1000, 1) if bot and bot.is_ready() else None,
            "ultimate_db_ok": ultimate_db_ok,
            "pulse_db_ok": pulse_db_ok,
            "disk_free_mb": disk_free_mb,
            "disk_used_percent": disk_used_percent,
            "backup_count": len(backup_files),
            "backup_last": backup_files[0] if backup_files else None,
            "automations_enabled": enabled_automations,
            "automation_failures_24h": automation_failures_24h,
            "ai_moderation": ai_moderation,
            "ai_support": ai_support,
        })

    app.state.pulse_ultimate_registered = True

    preserve_endpoint_names((ultimate_api_key_create, ultimate_api_v2_overview, ultimate_api_v2_team, ultimate_metrics, ultimate_api_monitor,), "pulse_ultimate")

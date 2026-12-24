"""Api routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/api/overview")
    async def ultimate_api_overview(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        members = ultimate.team_members(ctx.guild)
        cases = ultimate.case_rows(500)
        with ultimate.cx() as c:
            feedback = c.execute("SELECT COUNT(*) FROM ultimate_feedback WHERE status IN ('new','reviewing')").fetchone()[0]
            active_polls = c.execute("SELECT COUNT(*) FROM ultimate_polls WHERE active=1").fetchone()[0]
            handovers = c.execute("SELECT COUNT(*) FROM ultimate_handovers WHERE status='open'").fetchone()[0]
        return ultimate.JSONResponse({
            "version": getattr(__import__("webserver"), "PULSE_VERSION", "unknown"),
            "team_total": len(members),
            "online": sum(str(m.status) in {"online","idle","dnd"} for m in members),
            "open_cases": sum(x["status"] not in ("closed","resolved") for x in cases),
            "urgent_cases": sum(x["priority"]=="urgent" and x["status"] not in ("closed","resolved") for x in cases),
            "open_feedback": feedback,
            "active_polls": active_polls,
            "open_handovers": handovers,
        })

    @app.get("/ultimate/api/team")
    async def ultimate_api_team(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session)
        rows = []
        shared = ultimate.stats_context()
        for m in ultimate.team_members(ctx.guild):
            s = ultimate.member_stats(m, shared)
            rows.append({
                "id": m.id, "name": m.display_name, "discord_status": str(m.status),
                "score": s["score"], "weekly_seconds": s["weekly_seconds"],
                "warnings": s["warnings"] if __import__("webserver").can_see_warnings(ctx.perms, ctx.user.get("id"), m.id) else None,  # E-3
                "activity_pct": s["activity_pct"],
                "internal_status": s["profile"].get("internal_status", "available"),
            })
        rows.sort(key=lambda x: (-x["score"], x["name"].lower()))
        return ultimate.JSONResponse({"ok": True, "members": rows})

    @app.get("/ultimate/api/case/{case_id}")
    async def ultimate_api_case(request: Request, case_id: str, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            case = c.execute("SELECT * FROM ultimate_cases WHERE id=?", (case_id,)).fetchone()
            events = c.execute("SELECT * FROM ultimate_case_events WHERE case_id=? ORDER BY created_at", (case_id,)).fetchall()
            attachments = c.execute("SELECT original_name,size_bytes,sha256,created_at FROM ultimate_attachments WHERE owner_type='case' AND owner_id=? ORDER BY created_at", (case_id,)).fetchall()
        if not case:
            raise ultimate.HTTPException(404, "Fall nicht gefunden.")
        return ultimate.JSONResponse({"case":dict(case),"events":[dict(x) for x in events],"attachments":[dict(x) for x in attachments]})

    @app.post("/ultimate/api/feedback/{feedback_id}")
    async def ultimate_api_feedback(
        request: Request, feedback_id: str,
        status: str = ultimate.Form(...), manager_note: str = ultimate.Form(""),
        user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        if status not in ultimate._FEEDBACK_STATUS:
            raise ultimate.HTTPException(400, "Ungültiger Feedbackstatus.")
        if feedback_id.startswith("dcf_"):
            import pulse_community_feedback
            try:
                row = pulse_community_feedback.update_feedback(
                    ctx.guild.id,
                    feedback_id,
                    status,
                    manager_note,
                    ctx.user["id"],
                    ctx.user.get("global_name") or ctx.user.get("username") or "Leitung",
                )
            except KeyError:
                raise ultimate.HTTPException(404, "Discord-Vorschlag nicht gefunden.")
            except ValueError as exc:
                raise ultimate.HTTPException(400, str(exc))
            ultimate.audit(
                ctx, "Discord-Community-Vorschlag bearbeitet", feedback_id, row["title"],
                f"guild={ctx.guild.id}; {status}: {manager_note[:300]}",
            )
            return ultimate.RedirectResponse("/ultimate/feedback", status_code=303)
        with ultimate.cx() as c:
            c.execute(
                "UPDATE ultimate_feedback SET status=?,manager_note=?,updated_at=? WHERE id=?",
                (status, manager_note[:2000], ultimate.iso(), feedback_id),
            )
        ultimate.audit(ctx, "Feedback bearbeitet", feedback_id, "", f"{status}: {manager_note[:300]}")
        return ultimate.RedirectResponse("/ultimate/feedback", status_code=303)

    preserve_endpoint_names((ultimate_api_overview, ultimate_api_team, ultimate_api_case, ultimate_api_feedback,), "pulse_ultimate")

"""Cases routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app, webserver):
    @app.get("/suite/cases",response_class=suite.HTMLResponse)
    async def cases_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        with suite.cx() as c:rows=[dict(x) for x in c.execute("SELECT * FROM suite_cases ORDER BY created_at DESC LIMIT 300").fetchall()]
        import pulse_player_reports
        player_rows = pulse_player_reports.list_reports(ctx.guild.id, limit=200)
        opts=''.join(f'<option value="{m.id}">{suite.esc(m.display_name)}</option>' for m in suite.managers(ctx.guild,webserver))
        cards=''.join(
            f'<div class=card><div class=row><b>{suite.esc(x["id"])}</b><span class=badge>{suite.esc(x["status"])}</span></div><div class=tiny>{suite.esc(x["category"])} · {suite.esc(x["created_at"])} · {suite.esc(x["reporter_name"])}</div><p>{suite.esc(x["description"])}</p><form method=post action="/suite/cases/{x["id"]}/action"><select class=select name=status><option>open</option><option>in_progress</option><option>closed</option></select><select class=select name=assignee_id><option value="">Auto</option>{opts}</select><button class=btn>Speichern</button></form></div>'
            for x in rows
        )
        report_cards=[]
        for report in player_rows:
            status_options=''.join(
                f'<option {"selected" if value == report["status"] else ""}>{value}</option>'
                for value in ("open", "in_progress", "closed")
            )
            evidence_html=' · '.join(
                f'<a href="{suite.esc(item["url"])}" target="_blank" rel="noopener noreferrer">{suite.esc(item["filename"])}</a>'
                for item in report["evidence"]
            )
            report_cards.append(
                f'<div class=card><div class=row><b>{suite.esc(report["id"])}</b><span class=badge>{suite.esc(report["status"])}</span></div>'
                f'<div class=tiny>{suite.esc(report["category"])} · {suite.esc(report["priority"])} · {suite.esc(report["created_at"])}</div>'
                f'<p><b>Gemeldetes Spielerprofil:</b> {suite.esc(report["target_name"])}<br>'
                f'<b>Von:</b> {suite.esc(report["reporter_name"])} · <b>Grund:</b> {suite.esc(report["description"])}</p>'
                f'<div class=tiny>{evidence_html or "Kein Beleg angehängt."}</div>'
                f'<form method=post action="/suite/cases/{suite.esc(report["id"])}/action">'
                f'<select class=select name=status>{status_options}</select>'
                f'<select class=select name=assignee_id><option value="">Auto</option>{opts}</select>'
                f'<button class=btn>Spielermeldung aktualisieren</button></form></div>'
            )
        combined = cards + ''.join(report_cards)
        if not combined:
            combined = "Keine Fälle oder Spielermeldungen."
        return suite.page(
            ctx, "cases", "Meldungen / Modmail",
            "Interne Fälle und servergebundene Spielermeldungen mit Belegen, Bearbeiter und Status",
            combined,
        )

    @app.post("/suite/cases/{case_id}/action")
    async def case_action(request:Request,case_id:str,status:str=suite.Form(...),assignee_id:str=suite.Form(""),user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True);m=ctx.guild.get_member(int(assignee_id)) if assignee_id.isdigit() else None
        if status not in {"open","in_progress","closed"}:raise suite.HTTPException(400,"Ungültig")
        if case_id.startswith("RPT-"):
            import pulse_player_reports
            try:
                row = pulse_player_reports.update_report(
                    ctx.guild.id, case_id, status, str(m.id) if m else "",
                    m.display_name if m else "", ctx.user["id"],
                    ctx.user.get("global_name") or ctx.user.get("username") or "Leitung",
                )
            except KeyError:
                raise suite.HTTPException(404, "Spielermeldung nicht gefunden.")
            except ValueError as exc:
                raise suite.HTTPException(400, str(exc))
            suite.audit(
                ctx.guild.id, ctx.user["id"], ctx.user.get("global_name", ""),
                case_id, row["target_name"], "player_report_updated",
                f"{status} · {m.display_name if m else 'Auto'}",
            )
            return suite.RedirectResponse("/suite/cases",303)
        with suite.cx() as c:c.execute("UPDATE suite_cases SET status=?,assignee_id=?,assignee_name=?,updated_at=? WHERE id=?",(status,str(m.id) if m else "",m.display_name if m else "",suite.iso(),case_id))
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),case_id,case_id,"case_updated",f"{status} · {m.display_name if m else 'Auto'}");return suite.RedirectResponse("/suite/cases",303)

    preserve_endpoint_names((cases_page, case_action,), "cogs.pulse_suite", "register_routes")

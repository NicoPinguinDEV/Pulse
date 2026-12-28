"""Audit routes for the Pulse suite."""

import cogs.pulse_suite as suite
from cogs.pulse_suite import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/suite/audit",response_class=suite.HTMLResponse)
    async def audit_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session,manager=True)
        import pulse_lists  # U-05: pages instead of up to 1,500 entries at once, CSV export
        ok,count=suite.audit_ok()
        q=request.query_params.get("q","").lower()
        sp=pulse_lists.params(request.query_params); lp=pulse_lists.params(request.query_params,"l")
        rows,meta=pulse_lists.paginate(suite.audit_rows(q, perms=ctx.perms),sp["page"],sp["per"])
        listing=''.join(
            f'<div class=event><b>{suite.esc(x["occurred_at"])}</b> · <b>{suite.esc(x["action"])}</b>'
            f'<div class=tiny>👤 {suite.esc(x["target_name"])} · 🛡 {suite.esc(x["actor_name"])} · 🆔 {suite.esc(x["request_id"])}</div>'
            f'<div>{suite.esc(x["details"])}</div></div>'
            for x in rows
        )

        # Several legacy dashboard routes write to audit_logs.json while newer
        # modules use the hash-chained suite_audit table. Show both stores so
        # older management actions are not hidden from the central Audit Center.
        legacy_rows,lmeta=pulse_lists.paginate(suite.legacy_audit_rows(q, perms=ctx.perms),lp["page"],lp["per"])
        keep={"q":q,"page":meta["page"],"lpage":lmeta["page"]}
        legacy_listing=''.join(
            f'<div class=event><b>{suite.esc(x.get("timestamp","—"))}</b> · <b>{suite.esc(x.get("action","Aktion"))}</b>'
            f'<div class=tiny>👤 {suite.esc(x.get("actor","Unbekannt"))} · 🆔 {suite.esc(x.get("actor_id","—"))} · Quelle: Legacy-Webpanel</div>'
            f'<div>{suite.esc(x.get("details",""))}</div></div>'
            for x in legacy_rows
        )
        body=(
            f'<div class=card><span class="badge {"ok" if ok else "bad"}">'
            f'{"✅ Suite-Hashkette intakt" if ok else "🚨 Suite-Hashkette: Manipulation erkannt"}</span> '
            f'<span class="badge blue">{count} geprüft</span>'
            f'<form style="margin-top:10px" role="search"><label class="sr-only" for="auditQ">Audit durchsuchen</label><input id="auditQ" class=input name=q value="{suite.esc(q)}" placeholder="Audit, Vorgang, Spieler, Aktion…"></form>'
            f'<a class=btn style="margin-top:8px;display:inline-block" href="/suite/audit.csv{("?q="+suite.quote(q)) if q else ""}">⬇ CSV-Export{" (Suchtreffer)" if q else ""}</a>'
            f'<h3 style="margin-top:14px" id="suite">🔐 Verifizierte Suite-Auditkette</h3>'
            f'<div class=timeline style="margin-top:13px">{listing or "Keine Treffer."}</div>{pulse_lists.pager("/suite/audit",meta,keep,anchor="#suite")}</div>'
            f'<div class=card style="margin-top:13px"><h3 id="legacy">🧾 Zusätzliche ältere Dashboard-Aktionen</h3>'
            f'<div class=tiny>Quelle: audit_logs.json · Diese historischen Einträge besitzen keine Suite-Hashkettenprüfung.</div>'
            f'<div class=timeline style="margin-top:13px">{legacy_listing or "Keine zusätzlichen Treffer."}</div>{pulse_lists.pager("/suite/audit",lmeta,keep,prefix="l",anchor="#legacy")}</div>'
        )
        return suite.page(ctx,"audit","Audit Center 2.0","Verifizierte Suite-Historie und zusätzliche Aktionen aus dem älteren Dashboard",body)

    @app.get("/suite/audit.csv")
    async def audit_csv(request:Request,user_session:str=suite.Cookie(None)):
        """U-05: both audit stores as one CSV (search applies), every cell through csv_safe."""
        ctx=suite.auth(request,user_session,manager=True)
        import pulse_lists
        q=request.query_params.get("q","").lower()
        rows=[(x.get("occurred_at"),"Suite",x.get("action"),x.get("actor_name"),x.get("target_name"),x.get("details"),x.get("request_id")) for x in suite.audit_rows(q, perms=ctx.perms)]
        rows+=[(x.get("timestamp"),"Legacy",x.get("action"),x.get("actor"),"",x.get("details"),"") for x in suite.legacy_audit_rows(q, perms=ctx.perms)]
        suite.audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),"audit","Audit-Export","audit_exported","gefiltert" if q else "alle")
        return pulse_lists.csv_response(f"pulse_audit_{suite.datetime.now().strftime('%Y-%m-%d')}.csv",
                                        ["Zeit","Quelle","Aktion","Ausgeführt von","Betroffen","Details","Vorgang"],rows)

    @app.get("/suite/search",response_class=suite.HTMLResponse)
    async def search_page(request:Request,user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);q=request.query_params.get("q","");res=suite.search_all(q,ctx);listing=''.join(f'<a class=result href="{suite.esc(x["url"])}"><b>{suite.esc(x["title"])}</b><div class=tiny>{suite.esc(x["type"])} · {suite.esc(x.get("meta",""))}</div></a>' for x in res) or "Noch keine Treffer."
        return suite.page(ctx,"search","Globale Suche","Ctrl+K · Teamler · Warn-ID · Bewerbung · Ticket · Aufgabe · Kalender · Schulung · Audit · Roblox",f'<div class=card><form><input class=input name=q value="{suite.esc(q)}" placeholder="Alles durchsuchen…"></form><div style="margin-top:10px">{listing}</div></div>')

    @app.get("/suite/api/search")
    async def search_api(request:Request,q:str="",user_session:str=suite.Cookie(None)):
        ctx=suite.auth(request,user_session);return suite.JSONResponse({"results":suite.search_all(q,ctx)})

    preserve_endpoint_names((audit_page, audit_csv, search_page, search_api,), "cogs.pulse_suite", "register_routes")

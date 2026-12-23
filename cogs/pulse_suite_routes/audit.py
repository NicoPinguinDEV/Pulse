"""Audit routes for the Pulse suite."""

from cogs.pulse_suite import (
    Cookie,
    HTMLResponse,
    JSONResponse,
    Request,
    audit,
    audit_ok,
    audit_rows,
    auth,
    datetime,
    esc,
    legacy_audit_rows,
    page,
    quote,
    search_all,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/suite/audit",response_class=HTMLResponse)
    async def audit_page(request:Request,user_session:str=Cookie(None)):
        ctx=auth(request,user_session,manager=True)
        import pulse_lists  # U-05: pages instead of up to 1,500 entries at once, CSV export
        ok,count=audit_ok()
        q=request.query_params.get("q","").lower()
        sp=pulse_lists.params(request.query_params); lp=pulse_lists.params(request.query_params,"l")
        rows,meta=pulse_lists.paginate(audit_rows(q),sp["page"],sp["per"])
        listing=''.join(
            f'<div class=event><b>{esc(x["occurred_at"])}</b> · <b>{esc(x["action"])}</b>'
            f'<div class=tiny>👤 {esc(x["target_name"])} · 🛡 {esc(x["actor_name"])} · 🆔 {esc(x["request_id"])}</div>'
            f'<div>{esc(x["details"])}</div></div>'
            for x in rows
        )

        # Several legacy dashboard routes write to audit_logs.json while newer
        # modules use the hash-chained suite_audit table. Show both stores so
        # older management actions are not hidden from the central Audit Center.
        legacy_rows,lmeta=pulse_lists.paginate(legacy_audit_rows(q),lp["page"],lp["per"])
        keep={"q":q,"page":meta["page"],"lpage":lmeta["page"]}
        legacy_listing=''.join(
            f'<div class=event><b>{esc(x.get("timestamp","—"))}</b> · <b>{esc(x.get("action","Aktion"))}</b>'
            f'<div class=tiny>👤 {esc(x.get("actor","Unbekannt"))} · 🆔 {esc(x.get("actor_id","—"))} · Quelle: Legacy-Webpanel</div>'
            f'<div>{esc(x.get("details",""))}</div></div>'
            for x in legacy_rows
        )
        body=(
            f'<div class=card><span class="badge {"ok" if ok else "bad"}">'
            f'{"✅ Suite-Hashkette intakt" if ok else "🚨 Suite-Hashkette: Manipulation erkannt"}</span> '
            f'<span class="badge blue">{count} geprüft</span>'
            f'<form style="margin-top:10px" role="search"><label class="sr-only" for="auditQ">Audit durchsuchen</label><input id="auditQ" class=input name=q value="{esc(q)}" placeholder="Audit, Vorgang, Spieler, Aktion…"></form>'
            f'<a class=btn style="margin-top:8px;display:inline-block" href="/suite/audit.csv{("?q="+quote(q)) if q else ""}">⬇ CSV-Export{" (Suchtreffer)" if q else ""}</a>'
            f'<h3 style="margin-top:14px" id="suite">🔐 Verifizierte Suite-Auditkette</h3>'
            f'<div class=timeline style="margin-top:13px">{listing or "Keine Treffer."}</div>{pulse_lists.pager("/suite/audit",meta,keep,anchor="#suite")}</div>'
            f'<div class=card style="margin-top:13px"><h3 id="legacy">🧾 Zusätzliche ältere Dashboard-Aktionen</h3>'
            f'<div class=tiny>Quelle: audit_logs.json · Diese historischen Einträge besitzen keine Suite-Hashkettenprüfung.</div>'
            f'<div class=timeline style="margin-top:13px">{legacy_listing or "Keine zusätzlichen Treffer."}</div>{pulse_lists.pager("/suite/audit",lmeta,keep,prefix="l",anchor="#legacy")}</div>'
        )
        return page(ctx,"audit","Audit Center 2.0","Verifizierte Suite-Historie und zusätzliche Aktionen aus dem älteren Dashboard",body)

    @app.get("/suite/audit.csv")
    async def audit_csv(request:Request,user_session:str=Cookie(None)):
        """U-05: both audit stores as one CSV (search applies), every cell through csv_safe."""
        ctx=auth(request,user_session,manager=True)
        import pulse_lists
        q=request.query_params.get("q","").lower()
        rows=[(x.get("occurred_at"),"Suite",x.get("action"),x.get("actor_name"),x.get("target_name"),x.get("details"),x.get("request_id")) for x in audit_rows(q)]
        rows+=[(x.get("timestamp"),"Legacy",x.get("action"),x.get("actor"),"",x.get("details"),"") for x in legacy_audit_rows(q)]
        audit(ctx.guild.id,ctx.user["id"],ctx.user.get("global_name",""),"audit","Audit-Export","audit_exported",q or "alle")
        return pulse_lists.csv_response(f"pulse_audit_{datetime.now().strftime('%Y-%m-%d')}.csv",
                                        ["Zeit","Quelle","Aktion","Ausgeführt von","Betroffen","Details","Vorgang"],rows)

    @app.get("/suite/search",response_class=HTMLResponse)
    async def search_page(request:Request,user_session:str=Cookie(None)):
        ctx=auth(request,user_session);q=request.query_params.get("q","");res=search_all(q,ctx);listing=''.join(f'<a class=result href="{esc(x["url"])}"><b>{esc(x["title"])}</b><div class=tiny>{esc(x["type"])} · {esc(x.get("meta",""))}</div></a>' for x in res) or "Noch keine Treffer."
        return page(ctx,"search","Globale Suche","Ctrl+K · Teamler · Warn-ID · Bewerbung · Ticket · Aufgabe · Kalender · Schulung · Audit · Roblox",f'<div class=card><form><input class=input name=q value="{esc(q)}" placeholder="Alles durchsuchen…"></form><div style="margin-top:10px">{listing}</div></div>')

    @app.get("/suite/api/search")
    async def search_api(request:Request,q:str="",user_session:str=Cookie(None)):
        ctx=auth(request,user_session);return JSONResponse({"results":search_all(q,ctx)})

    preserve_endpoint_names((audit_page, audit_csv, search_page, search_api,), "cogs.pulse_suite", "register_routes")

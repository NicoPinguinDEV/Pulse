"""Keys routes for pulse_ultimate."""

import pulse_ultimate as ultimate
from pulse_ultimate import (
    Request,
    esc,
    iso,
)
from pulse_registration_identity import preserve_endpoint_names


def register(app):
    @app.get("/ultimate/system/api-keys", response_class=ultimate.HTMLResponse)
    async def ultimate_api_keys(request: Request, user_session: str = ultimate.Cookie(None)):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        with ultimate.cx() as c:
            keys = [dict(r) for r in c.execute(
                "SELECT id,name,created_at,revoked_at,scopes,expires_at,last_used_at FROM ultimate_api_keys ORDER BY created_at DESC"
            ).fetchall()]
        rows = "".join(
            ultimate.card(f"<div class=row><div><b>{esc(k['name'])}</b><div class='tiny'>erstellt {esc(k['created_at'])} · Bereiche: {esc(k['scopes'] or 'alle (älterer Schlüssel)')} · {('gültig bis ' + esc(k['expires_at'][:10])) if k['expires_at'] else 'unbefristet'} · zuletzt benutzt: {esc(k['last_used_at'] or 'nie')}</div></div><span class='pill'>{'widerrufen' if k['revoked_at'] else ('abgelaufen' if k['expires_at'] and k['expires_at'] <= iso() else 'aktiv')}</span></div>{'' if k['revoked_at'] or not ctx.perms.get('is_admin') else f"<form method='post' action='/ultimate/system/api-key/{k['id']}/revoke'><button class='btn danger'>Widerrufen</button></form>"}")
            for k in keys
        ) or ultimate.card("<div class='tiny'>Keine API-Keys.</div>")
        body = f"<div class='grid g2'>{rows}</div><div style='margin-top:13px'><a class='btn primary' href='/ultimate/system'>← System</a></div>"
        return ultimate.page(ctx, "system", "API-Keys", "Verwaltung externer Pulse-Integrationen.", body)

    @app.post("/ultimate/system/api-key/{key_id}/revoke")
    async def ultimate_api_key_revoke(request: Request, key_id: str, user_session: str = ultimate.Cookie(None)):
        import webserver

        ctx = webserver.auth(request, user_session, perm=None, admin=True)
        with ultimate.cx() as c:
            c.execute("UPDATE ultimate_api_keys SET revoked_at=? WHERE id=? AND revoked_at IS NULL", (ultimate.iso(), key_id))
        ultimate.audit(ctx, "API-Key widerrufen", key_id)
        return ultimate.RedirectResponse("/ultimate/system/api-keys", status_code=303)

    @app.get("/ultimate/cases/{case_id}/attachments/{attachment_id}")
    async def ultimate_attachment_download(
        request: Request, case_id: str, attachment_id: str, user_session: str = ultimate.Cookie(None)
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        from fastapi.responses import FileResponse
        with ultimate.cx() as c:
            row = c.execute(
                "SELECT * FROM ultimate_attachments WHERE id=? AND owner_type='case' AND owner_id=?",
                (attachment_id, case_id),
            ).fetchone()
        if not row:
            raise ultimate.HTTPException(404, "Datei nicht gefunden.")
        path = ultimate.ATTACHMENTS_DIR / row["stored_name"]
        if not path.exists():
            raise ultimate.HTTPException(404, "Datei fehlt auf dem Datenträger.")
        # SEC-15: the stored type is what the uploader's browser claimed. Serve only harmless types as such;
        # HTML/SVG/JS & co. always as a plain download (also for rows stored before this fix – no migration).
        media_type = str(row["content_type"] or "").split(";", 1)[0].strip().lower()
        if media_type not in ultimate.SAFE_ATTACHMENT_TYPES:
            media_type = "application/octet-stream"
        return FileResponse(path, filename=row["original_name"], media_type=media_type)

    @app.post("/ultimate/system/branding")
    async def ultimate_branding(
        request: Request, name: str = ultimate.Form(...), accent: str = ultimate.Form("#B94732"),
        logo_url: str = ultimate.Form(""), user_session: str = ultimate.Cookie(None),
    ):
        ctx = ultimate.ctx_auth(request, user_session, manager=True)
        if not ultimate.re.fullmatch(r"#[0-9A-Fa-f]{6}", accent.strip()):
            raise ultimate.HTTPException(400, "Ungültige Akzentfarbe.")
        ultimate.set_setting("branding", {"name": name.strip()[:80], "accent": accent.strip(), "logo_url": logo_url.strip()[:500]})
        ultimate.audit(ctx, "Branding aktualisiert", "", name.strip(), accent.strip())
        return ultimate.RedirectResponse("/ultimate/system", status_code=303)

    preserve_endpoint_names((ultimate_api_keys, ultimate_api_key_revoke, ultimate_attachment_download, ultimate_branding,), "pulse_ultimate")

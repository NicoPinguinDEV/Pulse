"""Independent mobile-first Pulse dashboard.

This module adds its own route and compact layout. Existing desktop pages,
routes, navigation and data stores remain unchanged.
"""
import base64

from fastapi import Cookie, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse


def can_view_mobile_shifts(perms):
    """Match the existing /team-status visibility rule."""
    return bool(perms.get("can_view_team_status") or perms.get("can_promote") or perms.get("is_admin"))


def mobile_navigation(perms, melonly_allowed, shifts_allowed=None):
    if shifts_allowed is None:
        shifts_allowed = can_view_mobile_shifts(perms)
    items = [
        ("home", "Start", "/mobile", "⌂"),
        ("team", "Team", "/mobile?view=team", "♟"),
    ]
    if shifts_allowed:
        items.append(("shifts", "Schichten", "/mobile?view=shifts", "◷"))
    if melonly_allowed:
        items.append(("melonly", "Melonly", "/melonly", "▣"))
    return tuple(items)


def _records(ws, ctx):
    guild = ctx.guild
    roles = ws.ordered_team_role_ids(guild, ctx.config.get("team_role_ids", []))
    allowed = set(roles)
    shifts = ws.load_shifts()
    active = shifts.get("active_shifts", {}) if isinstance(shifts, dict) else {}
    if not isinstance(active, dict):
        active = {}
    actor_rank = ws.team_rank(ctx.member, roles, guild) if ctx.member else -1
    admin = bool(ctx.perms.get("is_admin"))
    result = []
    for member in getattr(guild, "members", ()) or ():
        if getattr(member, "bot", False):
            continue
        member_roles = [role for role in (getattr(member, "roles", ()) or ()) if getattr(role, "id", None) in allowed]
        if not member_roles:
            continue
        role = max(member_roles, key=lambda item: getattr(item, "position", 0))
        rank = ws.team_rank(member, roles, guild)
        shift = active.get(str(member.id))
        result.append({
            "id": int(member.id),
            "name": str(getattr(member, "display_name", None) or getattr(member, "name", "Mitglied")),
            "role": str(getattr(role, "name", "Team")),
            "rank": rank,
            "shift": shift if isinstance(shift, dict) else None,
            "can_manage": bool(ctx.perms.get("can_promote") and (admin or (ctx.member and actor_rank > rank))),
        })
    result.sort(key=lambda item: (-item["rank"], item["name"].casefold()))
    return result, active


def _duration(ws, shift):
    if not shift:
        return "Nicht im Dienst"
    label = "Pause" if shift.get("status") == "break" else "Im Dienst"
    try:
        return f"{label} · {ws.fmt_duration(ws.shift_elapsed(shift))}"
    except Exception:
        return label


def _layout(title, active, user_name, guild_name, body, navigation):
    import html
    e = html.escape
    nav = []
    for key, label, href, icon in navigation:
        cls = " active" if key == active else ""
        current = ' aria-current="page"' if key == active else ""
        nav.append(f'<a class="nav{cls}" href="{e(href, quote=True)}"{current}><b>{e(icon)}</b><span>{e(label)}</span></a>')
    css = """
    :root{color-scheme:dark;--bg:#0d1118;--panel:#171d27;--line:#2b3544;--text:#f4f6f9;--muted:#9ba8b8;--accent:#ff8069;--green:#42c58b;--amber:#eab45b}
    *{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 10% -15%,rgba(255,128,105,.13),transparent 42%),var(--bg);color:var(--text);font:15px/1.5 system-ui,sans-serif}
    a{color:inherit;text-decoration:none}button,input{font:inherit}.page{max-width:760px;margin:auto;padding:22px 16px 104px}
    .head{display:flex;align-items:center;justify-content:space-between;margin-bottom:26px}.brand{display:flex;align-items:center;gap:10px}
    .logo{width:42px;height:42px;border-radius:14px;background:linear-gradient(145deg,#ff9a80,#eb5f4e);display:grid;place-items:center;color:#17191e;font-weight:950}
    .brandname{font-size:14px;font-weight:850}.sub{font-size:11px;color:var(--muted)}.head-actions{display:flex;align-items:center;gap:8px}.desktop{font-size:12px;color:#ffad9c;border:1px solid #70483f;padding:8px 11px;border-radius:12px}.install{min-height:40px;padding:8px 11px;border:1px solid #70483f;border-radius:12px;background:#302321;color:#ffb19f;font-size:12px;font-weight:800}.install[hidden],.install-help[hidden]{display:none}.install-help{margin:-12px 0 18px;padding:12px 14px;border:1px solid #70483f;border-radius:12px;background:#291d1b;color:#ffc0b3;font-size:12px}
    .eyebrow{font-size:10px;font-weight:850;letter-spacing:.16em;text-transform:uppercase;color:var(--accent)}
    h1{font-size:clamp(25px,7vw,34px);line-height:1.12;margin:7px 0}.intro{font-size:13px;color:var(--muted);margin:0}
    .stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:22px 0}.stat,.card,.member,.shift{background:var(--panel);border:1px solid var(--line);border-radius:17px;padding:14px}
    .stat small{display:block;color:var(--muted);font-size:11px}.stat strong{font-size:24px}.cards,.list{display:grid;gap:10px}
    .card{display:flex;align-items:center;gap:13px;min-height:84px}.ico{width:44px;height:44px;border-radius:14px;background:#3b2727;color:#ff9b88;display:grid;place-items:center;font-size:21px}
    .grow{flex:1;min-width:0}.card strong{display:block;font-size:14px}.card small{display:block;color:var(--muted);font-size:12px;margin-top:3px}
    .section{display:flex;align-items:center;justify-content:space-between;margin:24px 2px 11px}.section h2{font-size:16px;margin:0}.muted{color:var(--muted);font-size:11px}
    .search{width:100%;min-height:46px;margin:14px 0;padding:12px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--text)}
    .row{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.name{font-weight:800;font-size:14px}.role{font-size:12px;color:var(--muted);margin-top:3px}
    .pill{font-size:10px;border:1px solid var(--line);border-radius:99px;padding:5px 8px;white-space:nowrap;color:var(--muted)}
    .pill.on{color:var(--green)}.pill.break{color:var(--amber)}.actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}
    .btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:9px 12px;border:1px solid var(--line);border-radius:11px;background:#202936;font-size:12px;font-weight:750;touch-action:manipulation}
    .primary{background:var(--accent);border-color:var(--accent);color:#211613}.empty,.notice{padding:16px;border:1px dashed #3b4656;border-radius:14px;color:var(--muted);font-size:12px}
    .notice{border-style:solid;border-color:#70483f;background:#291d1b;color:#ffc0b3;margin:14px 0}
    .back{display:inline-block;color:#ffad9c;font-size:12px;margin-bottom:15px}.bottom{position:fixed;left:0;right:0;bottom:0;background:#10151df2;border-top:1px solid var(--line);padding:9px 8px calc(9px + env(safe-area-inset-bottom));display:grid;grid-template-columns:repeat(auto-fit,minmax(0,1fr));gap:3px}
    .nav{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:48px;border-radius:10px;padding:6px 2px;color:var(--muted);font-size:10px;font-weight:750;touch-action:manipulation}.nav b{font-size:19px}.nav.active{color:#ff9b88;background:#382522}
    .footer{text-align:center;color:#667487;font-size:10px;margin-top:22px}@media(min-width:620px){.cards{grid-template-columns:repeat(2,1fr)}.stats{grid-template-columns:repeat(3,1fr)}}@media(max-width:420px){.head{align-items:flex-start}.head-actions{flex-direction:column;align-items:flex-end;gap:6px}.install,.desktop{font-size:11px;padding:7px 9px}}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
    """
    install_script = r"""
    (function () {
      const button = document.getElementById("installApp");
      const help = document.getElementById("installHelp");

      if ("serviceWorker" in navigator) {
        const registerWorker = () => navigator.serviceWorker
          .register("/mobile/sw.js", { scope: "/mobile" })
          .catch(() => {});
        if (document.readyState === "complete") registerWorker();
        else window.addEventListener("load", registerWorker, { once: true });
      }

      if (!button || !help) return;
      const installed = window.matchMedia("(display-mode: standalone)").matches
        || navigator.standalone === true;
      if (installed) {
        button.hidden = true;
        return;
      }

      const ua = navigator.userAgent || "";
      const isAppleMobile = /iPad|iPhone|iPod/.test(ua)
        || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      const isAndroid = /Android/i.test(ua);
      let installPrompt = null;

      button.hidden = false;
      button.textContent = isAppleMobile ? "Zum Home-Bildschirm" : "App installieren";

      const showHelp = (message) => {
        help.textContent = message;
        help.hidden = false;
      };

      button.addEventListener("click", async () => {
        if (installPrompt) {
          try {
            await installPrompt.prompt();
            const choice = await installPrompt.userChoice;
            if (choice && choice.outcome === "accepted") {
              button.hidden = true;
              help.hidden = true;
            }
          } catch (_) {
            showHelp("Öffne das Browser-Menü und wähle „App installieren“ oder „Zum Startbildschirm hinzufügen“.");
          } finally {
            installPrompt = null;
          }
          return;
        }

        if (isAppleMobile) {
          showHelp("Tippe in Safari auf „Teilen“ und wähle anschließend „Zum Home-Bildschirm“.");
        } else if (isAndroid) {
          showHelp("Öffne das Browser-Menü (⋮) und wähle „App installieren“ oder „Zum Startbildschirm hinzufügen“.");
        } else {
          showHelp("Öffne das Browser-Menü und wähle „Pulse installieren“ oder „App installieren“.");
        }
      });

      window.addEventListener("beforeinstallprompt", (event) => {
        event.preventDefault();
        installPrompt = event;
        button.textContent = "App installieren";
        button.hidden = false;
      });

      window.addEventListener("appinstalled", () => {
        button.hidden = true;
        help.hidden = true;
      });
    })();
    """
    return HTMLResponse(
        '<!doctype html><html lang="de"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="theme-color" content="#11151d"><meta name="robots" content="noindex,nofollow">'
        '<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Pulse">'
        '<link rel="manifest" href="/mobile/manifest.webmanifest"><link rel="icon" href="/mobile/icon.svg" type="image/svg+xml">'
        '<link rel="apple-touch-icon" href="/mobile/icon-192.png">'
        f'<title>{e(title)} · Pulse Mobile</title><style>{css}</style></head><body>'
        f'<main class="page"><header class="head"><div class="brand"><div class="logo">P</div><div><div class="brandname">PULSE MOBILE</div>'
        f'<div class="sub">{e(guild_name)} · {e(user_name)}</div></div></div><div class="head-actions"><button id="installApp" class="install" type="button" hidden>App installieren</button><a class="desktop" href="/dashboard">Desktop ↗</a></div></header>'
        '<div id="installHelp" class="install-help" role="status" aria-live="polite" hidden></div>'
        f'{body}<div class="footer">Pulse TeamOS · Mobile-Oberfläche</div></main>'
        f'<nav class="bottom" aria-label="Mobile Navigation">{"".join(nav)}</nav><script>{install_script}</script></body></html>',
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"},
    )


MOBILE_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<defs><linearGradient id="pulse" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff9a80"/><stop offset="1" stop-color="#eb5f4e"/></linearGradient></defs>
<rect width="512" height="512" rx="112" fill="#0d1118"/>
<rect x="34" y="34" width="444" height="444" rx="104" fill="url(#pulse)"/>
<path d="M170 368V144h105c72 0 112 37 112 97s-40 98-112 98h-42v29h-63zm63-90h43c31 0 47-13 47-37s-16-36-47-36h-43v73z" fill="#211613"/>
</svg>"""

MOBILE_ICON_PNG_192 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAADKUlEQVR42u3csVEyURSGYThDakAm"
    "RdiJiUWQUBCJRZjQCUVQBgaOM4yB44C79979nqcAWZfz7rnML//6aft8XUGocgsQAAgABAACAAGA"
    "AEAAIAAQAAgABACLsBn1wi+HV+9eZ3bH03DXvB7lr0ENvCDiAjD0YogLwNCLITIAgy+EFsrwk/y+"
    "N90ABp/W26AMP8nbYPYNYPDpaRuU4Sd5G5ThJzmCMvwkR1CGn+QIyvCTHEEZfpIjKMNPcgS+EEO0"
    "GqFSmGq+yvCTHIEjEI5Anv6kboEy/CRH4AiEI5CnP6lbwAbABgABOP4QeAyyAbABQACOPwQeg2wA"
    "bAAQAAjA+Z+szwE2ADYACAAEAAIAAYAAYOE2bsFq9fL+MdnPPu/fZnvd314LAcw+/N8//3sw53gt"
    "QQggLrK/vK4YBCBCMfgQzFcMrbaSAIg/mgkA20AA2AYCQAQCwJFIANgGAkAEAkAEAgABYAsIABEI"
    "ABEIAASALfCPfB+gAy3+Pv+RQb79lpsAGGrwf752+p9EOwI1Gr5enqD3XstSwhFA0FN/xOsSgOF3"
    "fQIw/D1e5xKOQQIw/NGbQABEE4Cn6UPXPfoxSADYAHj6p34WEAA2ADxi5M8BAsAGAAGAAEAAIAAe"
    "N/q/kvqf4WDhfCVyQv4l2AYAAYAAQAAgABAACAAEAAIAAYAAQAAgABAACAAEAAIAAYAAQAAgABAA"
    "CAAEAAIAAYAAQAAgABAACAAEAAJAACAAEAAIAAQAAgABgABAACAAEAAIYCHO+zdTEGzjFojABgAB"
    "gABAACAAEAAIAARwa3c8uXN05565tAGwAUAAIACfA8g5/9sA2ABuAQJwDCLw+GMDYAO4BQjAMYjA"
    "448NgA3QQ4XQau6qp4uBuefNEQhHIFuAxKf/JBtABIwy/I5AOAKNUClMNVc10sVi+IcJQASMMEc1"
    "8sVj+If4ECwCep2bWtIvg+HvNgAR0OOcrJ+2z9cWv+Tl8OqdpvkDspJ+WQx/NxvANqCHB2G5CSS/"
    "711sANvA4AtADIZeAGIw9AIQhIEXAMzBF2IQAAgABAACAAGAAEAAIAAQAAgAFuQT75T/Ryxn7gQA"
    "AAAASUVORK5CYII="
)
MOBILE_ICON_PNG_512 = base64.b64decode(
    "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"
)

MOBILE_SERVICE_WORKER = r"""
const CACHE_NAME = "pulse-mobile-offline-v1";
const OFFLINE_KEY = "/mobile/__offline__";
const OFFLINE_HTML = '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#11151d"><title>Pulse – offline</title><body style="margin:0;background:#0d1118;color:#f4f6f9;font:16px/1.5 system-ui,sans-serif;padding:32px"><main style="max-width:420px;margin:12vh auto"><h1>Pulse ist gerade offline.</h1><p>Für Teamdaten und Aktionen wird eine aktive Verbindung benötigt. Sobald du wieder online bist, kannst du Pulse erneut laden.</p><p><a href="/mobile" style="color:#ff9b88">Erneut versuchen</a></p></main></body></html>';

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    await cache.put(OFFLINE_KEY, new Response(OFFLINE_HTML, {
      headers: { "Content-Type": "text/html; charset=utf-8" }
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((key) => key.startsWith("pulse-mobile-offline-") && key !== CACHE_NAME)
      .map((key) => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  const isMobilePath = url.pathname === "/mobile" || url.pathname.startsWith("/mobile/");
  if (url.origin !== self.location.origin || !isMobilePath) return;
  if (request.method !== "GET" || request.mode !== "navigate") return;

  // Authenticated HTML and all user data stay network-only; only the generic offline page is cached.
  event.respondWith(fetch(request).catch(async () => {
    const cache = await caches.open(CACHE_NAME);
    return await cache.match(OFFLINE_KEY) || new Response(OFFLINE_HTML, {
      status: 503,
      headers: { "Content-Type": "text/html; charset=utf-8" }
    });
  }));
});
"""


def mobile_manifest_payload():
    """PWA metadata isolated to /mobile; the desktop manifest stays untouched."""
    return {
        "id": "/mobile",
        "name": "Pulse TeamOS – Mobile",
        "short_name": "Pulse",
        "description": "Mobiles Team-Dashboard von Pulse TeamOS",
        "start_url": "/mobile",
        "scope": "/mobile",
        "display": "standalone",
        "display_override": ["standalone", "minimal-ui"],
        "prefer_related_applications": False,
        "orientation": "any",
        "background_color": "#0d1118",
        "theme_color": "#11151d",
        "lang": "de",
        "categories": ["productivity", "business"],
        "icons": [
            {"src": "/mobile/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/mobile/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
            {"src": "/mobile/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}
        ],
    }


def mobile_service_worker_source():
    """Return a path-scoped worker that never caches authenticated content."""
    return MOBILE_SERVICE_WORKER


def register(app):
    import webserver as ws

    @app.get("/mobile/manifest.webmanifest", include_in_schema=False)
    async def mobile_manifest():
        return JSONResponse(
            mobile_manifest_payload(),
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/mobile/sw.js", include_in_schema=False)
    async def mobile_service_worker():
        from fastapi.responses import Response

        return Response(
            mobile_service_worker_source(),
            media_type="application/javascript",
            headers={
                "Cache-Control": "no-cache",
                "Service-Worker-Allowed": "/mobile",
            },
        )

    @app.get("/mobile/icon-192.png", include_in_schema=False)
    async def mobile_icon_192():
        from fastapi.responses import Response

        return Response(
            MOBILE_ICON_PNG_192,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/mobile/icon-512.png", include_in_schema=False)
    async def mobile_icon_512():
        from fastapi.responses import Response

        return Response(
            MOBILE_ICON_PNG_512,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/mobile/icon.svg", include_in_schema=False)
    async def mobile_icon():
        from fastapi.responses import Response

        return Response(
            MOBILE_ICON_SVG,
            media_type="image/svg+xml",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/mobile", response_class=HTMLResponse)
    async def mobile_dashboard(request: Request, view: str = "home", user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        perms = ctx.perms or {}
        melonly_allowed = bool(ws.can_access_melonly(ctx))
        shifts_allowed = can_view_mobile_shifts(perms)
        navigation = mobile_navigation(perms, melonly_allowed, shifts_allowed)
        records, active_shifts = _records(ws, ctx)
        user_name = ctx.user.get("global_name") or ctx.user.get("username") or "Teammitglied"
        e = __import__("html").escape

        if view == "team":
            rows = []
            for item in records:
                shift = item["shift"]
                shift_class = "break" if shift and shift.get("status") == "break" else ("on" if shift else "")
                actions = f'<a class="btn" href="/member/{item["id"]}">Teamakte</a>'
                if item["can_manage"]:
                    actions += f'<a class="btn" href="/team/{item["id"]}/roles">Rollen verwalten</a>'
                search = e((item["name"] + " " + item["role"]).casefold(), quote=True)
                rows.append(
                    f'<article class="member" data-search="{search}"><div class="row"><div><div class="name">{e(item["name"])}</div>'
                    f'<div class="role">{e(item["role"])}</div></div><span class="pill {shift_class}">{e(_duration(ws, shift))}</span></div>'
                    f'<div class="actions">{actions}</div></article>'
                )
            listing = "".join(rows) or '<div class="empty">Keine Mitglieder mit konfigurierten Teamrollen gefunden.</div>'
            body = (
                '<a class="back" href="/mobile">← Startseite</a><div class="eyebrow">Teamverwaltung</div><h1>Teamliste</h1>'
                '<p class="intro">Kompakte Mitgliederübersicht mit Suche, Teamakten und berechtigter Rollenverwaltung.</p>'
                '<input id="teamSearch" class="search" type="search" placeholder="Teammitglied suchen …" aria-label="Teammitglied suchen">'
                f'<div class="section"><h2>Mitglieder</h2><span class="muted">{len(records)} insgesamt</span></div>'
                f'<div class="list">{listing}</div>'
                '<div class="notice">Beförderungen, Degradierungen und Team-Kicks bleiben in der vollständigen Teamverwaltung verfügbar.</div>'
                '<a class="btn primary" href="/team">Vollständige Teamverwaltung öffnen</a>'
                '<script>(function(){const i=document.getElementById("teamSearch");if(!i)return;i.addEventListener("input",function(){'
                'const q=i.value.trim().toLocaleLowerCase("de");document.querySelectorAll("[data-search]").forEach(function(r){r.hidden=!r.dataset.search.includes(q);});});})();</script>'
            )
            active, title = "team", "Teamliste"

        elif view == "shifts":
            if not shifts_allowed:
                raise HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für die Schichtübersicht.")
            running = [item for item in records if item["shift"]]
            rows = []
            for item in running:
                shift = item["shift"]
                status = "break" if shift.get("status") == "break" else "on"
                label = "Pause" if status == "break" else "Im Dienst"
                rows.append(
                    f'<article class="shift"><div class="row"><div><div class="name">{e(item["name"])}</div>'
                    f'<div class="role">{e(item["role"])}</div></div><span class="pill {status}">{label}</span></div>'
                    f'<div class="role">{e(_duration(ws, shift))}</div></article>'
                )
            own = active_shifts.get(str(ctx.user["id"]))
            if not own:
                controls = '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="start"><button class="btn primary">Dienst starten</button></form>'
            elif own.get("status") == "break":
                controls = (
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="resume"><button class="btn primary">Pause beenden</button></form>'
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="end"><button class="btn">Dienst beenden</button></form>'
                )
            else:
                controls = (
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="break"><button class="btn">Pause starten</button></form>'
                    '<form method="post" action="/mobile/shift/action"><input type="hidden" name="shift_action" value="end"><button class="btn primary">Dienst beenden</button></form>'
                )
            listing = "".join(rows) or '<div class="empty">Aktuell ist niemand aus dem Team im Dienst.</div>'
            pauses = sum(1 for item in running if item["shift"].get("status") == "break")
            body = (
                '<a class="back" href="/mobile">← Startseite</a><div class="eyebrow">Dienstzeiten</div><h1>Schichtübersicht</h1>'
                '<p class="intro">Dienste, Pausen und die eigene Schicht direkt am Handy verwalten.</p>'
                f'<div class="stats"><div class="stat"><small>Aktive Schichten</small><strong>{len(running)}</strong></div>'
                f'<div class="stat"><small>Pausen</small><strong>{pauses}</strong></div></div>'
                '<div class="section"><h2>Meine Schicht</h2></div>'
                f'<div class="shift"><div class="name">{e(_duration(ws, own))}</div><div class="actions">{controls}</div></div>'
                '<div class="section"><h2>Team im Dienst</h2></div>'
                f'<div class="list">{listing}</div><a class="btn primary" style="margin-top:14px" href="/team-status">Teamstatus öffnen</a>'
            )
            active, title = "shifts", "Schichtzeiten"

        else:
            count_active = sum(1 for item in records if item["shift"])
            cards = [
                ("Teamliste & Verwaltung", "Mitglieder, Teamakten und Rollen verwalten.", "/mobile?view=team", "♟"),
            ]
            if shifts_allowed:
                cards.append(("Schichtzeiten", "Dienste, Pausen und eigene Schichtaktionen.", "/mobile?view=shifts", "◷"))
            if melonly_allowed:
                cards.append(("Melonly", "Spielerakten, Einträge und vollständige Historie.", "/melonly", "▣"))
            quick = "".join(
                f'<a class="card" href="{e(href, quote=True)}"><span class="ico">{e(icon)}</span><span class="grow">'
                f'<strong>{e(label)}</strong><small>{e(description)}</small></span><b>›</b></a>'
                for label, description, href, icon in cards
            )
            body = (
                f'<div class="eyebrow">{e(ctx.guild_name)} · TEAMOS</div><h1>Hallo, {e(str(user_name))}.</h1>'
                '<p class="intro">Die wichtigsten Pulse-Funktionen – kompakt für unterwegs.</p>'
                f'<div class="stats"><div class="stat"><small>Teammitglieder</small><strong>{len(records)}</strong></div>'
                f'<div class="stat"><small>Im Dienst</small><strong>{count_active}</strong></div>'
                '<div class="stat"><small>Ansicht</small><strong>Mobile</strong></div></div>'
                '<div class="section"><h2>Schnellzugriff</h2><span class="muted">Mobile Ansicht</span></div>'
                f'<div class="cards">{quick}</div>'
                '<div class="section"><h2>Desktop-Version</h2></div>'
                '<p class="intro">Das normale Dashboard bleibt unverändert und ist über den Desktop-Link erreichbar.</p>'
                '<a class="btn primary" style="margin-top:14px" href="/dashboard">Normales Dashboard öffnen</a>'
            )
            active, title = "home", "Mobiles Dashboard"

        flash = f'<div class="notice" role="status">{e(ctx.msg)}</div>' if ctx.msg else ""
        return _layout(title, active, str(user_name), str(ctx.guild_name), flash + body, navigation)

    @app.post("/mobile/shift/action")
    async def mobile_shift_action(request: Request, shift_action: str = Form(...), user_session: str = Cookie(None)):
        ctx = ws.auth(request, user_session)
        if not can_view_mobile_shifts(ctx.perms):
            raise HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für die Schichtübersicht.")
        if shift_action not in {"start", "break", "resume", "end"}:
            raise HTTPException(status_code=400, detail="Unbekannte Schichtaktion.")
        ok, message = ws.apply_shift_action(ctx.user["id"], shift_action)
        if ok:
            await ws.sync_duty_after_shift(getattr(request.app.state, "bot", None), ctx.guild, ctx.user["id"])
        return ws.back("/mobile?view=shifts", message, ok)

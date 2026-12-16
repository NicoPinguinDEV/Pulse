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
    "iVBORw0KGgoAAAANSUhEUgAAAgAAAAIAAQMAAADOtka5AAAABlBMVEUNERj1cFuxXSviAACCC0lE"
    "QVR4AQEAgv99AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAA///////////////////////////////////////wAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAP///////////////////////////////////////////wAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA///////////////////////////////////////"
    "///////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/////////////////////////////"
    "//////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA///////////////////"
    "/////////////////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf////////"
    "////////////////////////////////////////+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AP//////////////////////////////////////////////////AAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAH///////////////////////////////////////////////////gAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAD////////////////////////////////////////////////////wA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA////////////////////////////////////////////"
    "/////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/////////////////////////////////"
    "////////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD///////////////////////"
    "///////////////////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/////////////"
    "//////////////////////////////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP//"
    "/////////////////////////////////////////////////////wAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAD////////////////////////////////////////////////////////wAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAf////////////////////////////////////////////////////////g"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAH///////////////////////////////////////////////"
    "//////////gAAAAAAAAAAAAAAAAAAAAAAAAAAAA/////////////////////////////////////"
    "/////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAP//////////////////////////"
    "////////////////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAB////////////////"
    "//////////////////////////////////////////+AAAAAAAAAAAAAAAAAAAAAAAAAAAf/////"
    "/////////////////////////////////////////////////////+AAAAAAAAAAAAAAAAAAAAAA"
    "AAAAD///////////////////////////////////////////////////////////8AAAAAAAAAAA"
    "AAAAAAAAAAAAAAAf///////////////////////////////////////////////////////////4"
    "AAAAAAAAAAAAAAAAAAAAAAAAAH//////////////////////////////////////////////////"
    "//////////4AAAAAAAAAAAAAAAAAAAAAAAAA////////////////////////////////////////"
    "/////////////////////wAAAAAAAAAAAAAAAAAAAAAAAAH/////////////////////////////"
    "////////////////////////////////gAAAAAAAAAAAAAAAAAAAAAAAA///////////////////"
    "///////////////////////////////////////////AAAAAAAAAAAAAAAAAAAAAAAAH////////"
    "/////////////////////////////////////////////////////+AAAAAAAAAAAAAAAAAAAAAA"
    "AA//////////////////////////////////////////////////////////////8AAAAAAAAAAA"
    "AAAAAAAAAAAAP//////////////////////////////////////////////////////////////8"
    "AAAAAAAAAAAAAAAAAAAAAAB/////////////////////////////////////////////////////"
    "//////////4AAAAAAAAAAAAAAAAAAAAAAP//////////////////////////////////////////"
    "/////////////////////wAAAAAAAAAAAAAAAAAAAAAB////////////////////////////////"
    "////////////////////////////////gAAAAAAAAAAAAAAAAAAAAAH/////////////////////"
    "//////////////////////////////////////////+AAAAAAAAAAAAAAAAAAAAAA///////////"
    "/////////////////////////////////////////////////////8AAAAAAAAAAAAAAAAAAAAAH"
    "////////////////////////////////////////////////////////////////4AAAAAAAAAAA"
    "AAAAAAAAAA/////////////////////////////////////////////////////////////////w"
    "AAAAAAAAAAAAAAAAAAAAH///////////////////////////////////////////////////////"
    "//////////gAAAAAAAAAAAAAAAAAAAA/////////////////////////////////////////////"
    "/////////////////////AAAAAAAAAAAAAAAAAAAAH//////////////////////////////////"
    "///////////////////////////////+AAAAAAAAAAAAAAAAAAAAf///////////////////////"
    "//////////////////////////////////////////4AAAAAAAAAAAAAAAAAAAD/////////////"
    "/////////////////////////////////////////////////////wAAAAAAAAAAAAAAAAAAAf//"
    "////////////////////////////////////////////////////////////////gAAAAAAAAAAA"
    "AAAAAAAD///////////////////////////////////////////////////////////////////A"
    "AAAAAAAAAAAAAAAAAAP/////////////////////////////////////////////////////////"
    "/////////8AAAAAAAAAAAAAAAAAAB///////////////////////////////////////////////"
    "////////////////////4AAAAAAAAAAAAAAAAAAP////////////////////////////////////"
    "///////////////////////////////wAAAAAAAAAAAAAAAAAA//////////////////////////"
    "//////////////////////////////////////////AAAAAAAAAAAAAAAAAAH///////////////"
    "////////////////////////////////////////////////////+AAAAAAAAAAAAAAAAAA/////"
    "///////////////////////////////////////////////////////////////8AAAAAAAAAAAA"
    "AAAAAD////////////////////////////////////////////////////////////////////wA"
    "AAAAAAAAAAAAAAAAf///////////////////////////////////////////////////////////"
    "/////////gAAAAAAAAAAAAAAAAD/////////////////////////////////////////////////"
    "////////////////////AAAAAAAAAAAAAAAAAP//////////////////////////////////////"
    "//////////////////////////////8AAAAAAAAAAAAAAAAB////////////////////////////"
    "/////////////////////////////////////////4AAAAAAAAAAAAAAAAH/////////////////"
    "////////////////////////////////////////////////////gAAAAAAAAAAAAAAAA///////"
    "///////////////////////////////////////////////////////////////AAAAAAAAAAAAA"
    "AAAD/////////////////////////////////////////////////////////////////////8AA"
    "AAAAAAAAAAAAAAf/////////////////////////////////////////////////////////////"
    "////////4AAAAAAAAAAAAAAAB///////////////////////////////////////////////////"
    "///////////////////gAAAAAAAAAAAAAAAP////////////////////////////////////////"
    "//////////////////////////////AAAAAAAAAAAAAAAA//////////////////////////////"
    "////////////////////////////////////////8AAAAAAAAAAAAAAAH///////////////////"
    "///////////////////////////////////////////////////4AAAAAAAAAAAAAAAf////////"
    "//////////////////////////////////////////////////////////////gAAAAAAAAAAAAA"
    "AD///////////////////////////////////////////////////////////////////////AAA"
    "AAAAAAAAAAAAP///////////////////////////////////////////////////////////////"
    "///////8AAAAAAAAAAAAAAA/////////////////////////////////////////////////////"
    "//////////////////wAAAAAAAAAAAAAAH//////////////////////////////////////////"
    "/////////////////////////////gAAAAAAAAAAAAAAf///////////////////////////////"
    "///////////////////////////////////////+AAAAAAAAAAAAAAB/////////////////////"
    "//////////////////////////////////////////////////4AAAAAAAAAAAAAAP//////////"
    "/////////////////////////////////////////////////////////////wAAAAAAAAAAAAAA"
    "////////////////////////////////////////////////////////////////////////AAAA"
    "AAAAAAAAAAD/////////////////////////////////////////////////////////////////"
    "//////8AAAAAAAAAAAAAAf//////////////////////////////////////////////////////"
    "/////////////////4AAAAAAAAAAAAAB////////////////////////////////////////////"
    "////////////////////////////gAAAAAAAAAAAAAH/////////////////////////////////"
    "//////////////////////////////////////+AAAAAAAAAAAAAA///////////////////////"
    "/////////////////////////////////////////////////8AAAAAAAAAAAAAD////////////"
    "////////////////////////////////////////////////////////////wAAAAAAAAAAAAAP/"
    "///////////////////////////////////////////////////////////////////////AAAAA"
    "AAAAAAAAA///////////////////////////////////////////////////////////////////"
    "/////8AAAAAAAAAAAAAH////////////////////////////////////////////////////////"
    "////////////////4AAAAAAAAAAAAAf/////////////////////////////////////////////"
    "///////////////////////////gAAAAAAAAAAAAB///////////////////////////////////"
    "/////////////////////////////////////+AAAAAAAAAAAAAH////////////////////////"
    "////////////////////////////////////////////////4AAAAAAAAAAAAA//////////////"
    "///////////////////////////////////////////////////////////wAAAAAAAAAAAAD///"
    "//////////////////////////////////////////////////////////////////////AAAAAA"
    "AAAAAAAP////////////////////////////////////////////////////////////////////"
    "////8AAAAAAAAAAAAA//////////////////////////////////////////////////////////"
    "///////////////wAAAAAAAAAAAAD///////////////////////////////////////////////"
    "//////////////////////////AAAAAAAAAAAAAP////////////////////////////////////"
    "////////////////////////////////////8AAAAAAAAAAAAB//////////////////////////"
    "///////////////////////////////////////////////4AAAAAAAAAAAAH///////////////"
    "////wAAAAAAAAAAAf//////AAAAD//////////////////////////////gAAAAAAAAAAAAf////"
    "///////////////AAAAAAAAAAAB////+AAAAAAAAf///////////////////////////+AAAAAAA"
    "AAAAAB///////////////////8AAAAAAAAAAAH///8AAAAAAAAAD////////////////////////"
    "///4AAAAAAAAAAAAH///////////////////wAAAAAAAAAAAf//8AAAAAAAAAAA/////////////"
    "//////////////gAAAAAAAAAAAAf///////////////////AAAAAAAAAAAB//+AAAAAAAAAAAAf/"
    "////////////////////////+AAAAAAAAAAAAB///////////////////8AAAAAAAAAAAH//AAAA"
    "AAAAAAAAAP/////////////////////////4AAAAAAAAAAAAH///////////////////wAAAAAAA"
    "AAAAf/wAAAAAAAAAAAAAP/////////////////////////gAAAAAAAAAAAAf////////////////"
    "///AAAAAAAAAAAB/8AAAAAAAAAAAAAAP////////////////////////+AAAAAAAAAAAAB//////"
    "/////////////8AAAAAAAAAAAH/AAAAAAAAAAAAAAAP////////////////////////4AAAAAAAA"
    "AAAAH///////////////////wAAAAAAAAAAAfwAAAAAAAAAAAAAAAP//////////////////////"
    "//gAAAAAAAAAAAAf///////////////////AAAAAAAAAAAB8AAAAAAAAAAAAAAAAP///////////"
    "////////////+AAAAAAAAAAAAB///////////////////8AAAAAAAAAAAHAAAAAAAAAAAAAAAAAP"
    "///////////////////////4AAAAAAAAAAAAH///////////////////wAAAAAAAAAAAYAAAAAAA"
    "AAAAAAAAAAf///////////////////////gAAAAAAAAAAAA////////////////////AAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAf///////////////////////AAAAAAAAAAAAD//////////////////"
    "/8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA///////////////////////8AAAAAAAAAAAAP///////"
    "////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB///////////////////////wAAAAAAAAA"
    "AAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////////////"
    "/AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD///////////"
    "///////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH"
    "//////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAP//////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAf/////////////////////8AAAAAAAAAAAAP///////////////////"
    "wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//////////////////////wAAAAAAAAAAAA/////////"
    "///////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////////////AAAAAAAAAAA"
    "AD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/////////////////////8"
    "AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH///////////"
    "//////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP"
    "/////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAf////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAA/////////////////////wAAAAAAAAAAAA////////////////////A"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/////////////////////AAAAAAAAAAAAD//////////"
    "/////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH////////////////////8AAAAAAAAAAAA"
    "P///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP////////////////////wA"
    "AAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf///////////"
    "/////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/"
    "///////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAD////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAH////////////////////AAAAAAAAAAAAD///////////////////8AA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf///////////////////8AAAAAAAAAAAAP///////////"
    "////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA////////////////////wAAAAAAAAAAAA/"
    "///////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD////////////////////AAA"
    "AAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH////////////"
    "///////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf/"
    "//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAA////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAP///////////////////wAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH///////////////////wAAAAAAAAAAAA/////////////"
    "///////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf///////////////////AAAAAAAAAAAAD//"
    "/////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA///////////////////8AAAA"
    "AAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/////////////"
    "//////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH//"
    "/////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAf//////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAB///////////////////wAAAAAAAAAAAA////////////////////AAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAD///////////////////AAAAAAAAAAAAD//////////////"
    "/////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP//////////////////8AAAAAAAAAAAAP///"
    "////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA///////////////////wAAAAA"
    "AAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////"
    "/////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH///"
    "///////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAB///////"
    "//8AAAAf//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAA"
    "AAP///////////4AAB///////////////////AAAAAAAAAAAAD///////////////////8AAAAAA"
    "AAAAAAAAAAAAD////////////4AAD//////////////////8AAAAAAAAAAAAP///////////////"
    "////wAAAAAAAAAAAAAAAAAA/////////////4AAP//////////////////wAAAAAAAAAAAA/////"
    "///////////////AAAAAAAAAAAAAAAAAAP/////////////4AA///////////////////AAAAAAA"
    "AAAAAD///////////////////8AAAAAAAAAAAAAAAAAD//////////////4AD///////////////"
    "///8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAf//////////////wAP////"
    "//////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAD///////////"
    "////gAf//////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAf"
    "///////////////AB//////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAA"
    "AAAAAAAAAD///////////////+AH//////////////////wAAAAAAAAAAAA/////////////////"
    "///AAAAAAAAAAAAAAAAAf///////////////8Af//////////////////AAAAAAAAAAAAD//////"
    "/////////////8AAAAAAAAAAAAAAAAB////////////////wB//////////////////8AAAAAAAA"
    "AAAAP///////////////////wAAAAAAAAAAAAAAAAP////////////////gH////////////////"
    "//wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAA////////////////+Af/////"
    "/////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAH/////////////"
    "///8B//////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAf//"
    "//////////////wH//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAA"
    "AAAAAAAD/////////////////gf//////////////////AAAAAAAAAAAAD//////////////////"
    "/8AAAAAAAAAAAAAAAAP////////////////+B//////////////////8AAAAAAAAAAAAP///////"
    "////////////wAAAAAAAAAAAAAAAB/////////////////8D//////////////////wAAAAAAAAA"
    "AAA////////////////////AAAAAAAAAAAAAAAAH/////////////////wP/////////////////"
    "/AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAf/////////////////A///////"
    "///////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAB///////////////"
    "//8D//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAH////"
    "/////////////wP//////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAA"
    "AAAAAAf/////////////////A//////////////////8AAAAAAAAAAAAP///////////////////"
    "wAAAAAAAAAAAAAAAB/////////////////8D//////////////////wAAAAAAAAAAAA/////////"
    "///////////AAAAAAAAAAAAAAAAP/////////////////4P//////////////////AAAAAAAAAAA"
    "AD///////////////////8AAAAAAAAAAAAAAAA//////////////////g//////////////////8"
    "AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAD/////////////////+D////////"
    "//////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAP////////////////"
    "/4P//////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAf/////"
    "////////////A//////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAA"
    "AAAAB/////////////////8D//////////////////wAAAAAAAAAAAA////////////////////A"
    "AAAAAAAAAAAAAAAH/////////////////wP//////////////////AAAAAAAAAAAAD//////////"
    "/////////8AAAAAAAAAAAAAAAAf/////////////////A//////////////////8AAAAAAAAAAAA"
    "P///////////////////wAAAAAAAAAAAAAAAB/////////////////8D//////////////////wA"
    "AAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAH/////////////////wP/////////"
    "/////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAf/////////////////"
    "A//////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAA///////"
    "//////////4H//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAA"
    "AAAD/////////////////gf//////////////////AAAAAAAAAAAAD///////////////////8AA"
    "AAAAAAAAAAAAAAH////////////////8B//////////////////8AAAAAAAAAAAAP///////////"
    "////////wAAAAAAAAAAAAAAAAf////////////////wH//////////////////wAAAAAAAAAAAA/"
    "///////////////////AAAAAAAAAAAAAAAAA////////////////+Af//////////////////AAA"
    "AAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAD////////////////4B///////////"
    "///////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAH////////////////AH"
    "//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAf///////"
    "////////8Af//////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAA"
    "AAA////////////////gB//////////////////8AAAAAAAAAAAAP///////////////////wAAA"
    "AAAAAAAAAAAAAB///////////////8AH//////////////////wAAAAAAAAAAAA/////////////"
    "///////AAAAAAAAAAAAAAAAAD///////////////gAf//////////////////AAAAAAAAAAAAD//"
    "/////////////////8AAAAAAAAAAAAAAAAAH//////////////8AD//////////////////8AAAA"
    "AAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAP//////////////gAP////////////"
    "//////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAP/////////////4AA//"
    "/////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAP///////"
    "/////+AAD//////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAA"
    "AAAP////////////gAAP//////////////////wAAAAAAAAAAAA////////////////////AAAAA"
    "AAAAAAAAAAAAAAP///////////4AAB///////////////////AAAAAAAAAAAAD//////////////"
    "/////8AAAAAAAAAAAAAAAAAAAAf/////////AAAAH//////////////////8AAAAAAAAAAAAP///"
    "////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf//////////////////wAAAAA"
    "AAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////"
    "/////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP///"
    "///////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAA///////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAD///////////////////AAAAAAAAAAAAD///////////////////8AAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAf//////////////////8AAAAAAAAAAAAP///////////////"
    "////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB///////////////////wAAAAAAAAAAAA/////"
    "///////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH///////////////////AAAAAAA"
    "AAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA////////////////"
    "///8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/////"
    "//////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAf///////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAB///////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAP///////////////////wAAAAAAAAAAAA/////////////////"
    "///AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA////////////////////AAAAAAAAAAAAD//////"
    "/////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH///////////////////8AAAAAAAA"
    "AAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf/////////////////"
    "//wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD///////"
    "/////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAP///////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAB////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAH////////////////////AAAAAAAAAAAAD//////////////////"
    "/8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA////////////////////8AAAAAAAAAAAAP///////"
    "////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH////////////////////wAAAAAAAAA"
    "AAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf///////////////////"
    "/AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/////////"
    "///////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "Af////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAD/////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAP////////////////////8AAAAAAAAAAAAP///////////////////"
    "wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/////////////////////wAAAAAAAAAAAA/////////"
    "///////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/////////////////////AAAAAAAAAAA"
    "AD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/////////////////////8"
    "AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP///////////"
    "//////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/"
    "/////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAP/////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAB//////////////////////wAAAAAAAAAAAA////////////////////A"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP//////////////////////AAAAAAAAAAAAD//////////"
    "/////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////////////8AAAAAAAAAAAA"
    "P///////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP//////////////////////wA"
    "AAAAAAAAAAA////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////"
    "/////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf///"
    "///////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAD///////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAf///////////////////////AAAAAAAAAAAAD///////////////////8AA"
    "AAAAAAAAAGAAAAAAAAAAAAAAAAAH///////////////////////8AAAAAAAAAAAAP///////////"
    "////////wAAAAAAAAAAAcAAAAAAAAAAAAAAAAA////////////////////////wAAAAAAAAAAAA/"
    "///////////////////AAAAAAAAAAAB8AAAAAAAAAAAAAAAAP////////////////////////AAA"
    "AAAAAAAAAD///////////////////8AAAAAAAAAAAH8AAAAAAAAAAAAAAAD/////////////////"
    "///////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf8AAAAAAAAAAAAAAA///////"
    "//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/8AAAAAAAAAAA"
    "AAAP/////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH/8"
    "AAAAAAAAAAAAAD/////////////////////////8AAAAAAAAAAAAP///////////////////wAAA"
    "AAAAAAAAf/8AAAAAAAAAAAAA//////////////////////////wAAAAAAAAAAAA/////////////"
    "///////AAAAAAAAAAAB//+AAAAAAAAAAAAf//////////////////////////AAAAAAAAAAAAD//"
    "/////////////////8AAAAAAAAAAAH///AAAAAAAAAAAP//////////////////////////8AAAA"
    "AAAAAAAAP///////////////////wAAAAAAAAAAAf///wAAAAAAAAAP/////////////////////"
    "//////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB////+AAAAAAAAf///////////"
    "/////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////wAAAA///"
    "///////////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///"
    "//////////////////////////////////////wAAAAAAAAAAAA////////////////////AAAAA"
    "AAAAAAB//////////////////////////////////////////AAAAAAAAAAAAD//////////////"
    "/////8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///"
    "////////////////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAA"
    "AAAAAAA////////////////////AAAAAAAAAAAB/////////////////////////////////////"
    "/////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////"
    "///////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////"
    "//////////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////"
    "/////////////////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAA"
    "AAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///////////////"
    "////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAAAAAAAAA/////"
    "///////////////AAAAAAAAAAAB//////////////////////////////////////////AAAAAAA"
    "AAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////////////////"
    "///8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////////////"
    "//////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////"
    "/////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////"
    "///////////////////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAA"
    "AAAAf/////////////////////////////////////////wAAAAAAAAAAAA/////////////////"
    "///AAAAAAAAAAAB//////////////////////////////////////////AAAAAAAAAAAAD//////"
    "/////////////8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAA"
    "AAAAP///////////////////wAAAAAAAAAAAf///////////////////////////////////////"
    "//wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////////////////"
    "/////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////"
    "///////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////"
    "//////////////////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAA"
    "AAB//////////////////////////////////////////AAAAAAAAAAAAD//////////////////"
    "/8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///////"
    "////////////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAAAAAA"
    "AAA////////////////////AAAAAAAAAAAB/////////////////////////////////////////"
    "/AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////////"
    "///////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////"
    "//////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////"
    "/////////////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAA"
    "AH/////////////////////////////////////////8AAAAAAAAAAAAP///////////////////"
    "wAAAAAAAAAAAf/////////////////////////////////////////wAAAAAAAAAAAA/////////"
    "///////////AAAAAAAAAAAB//////////////////////////////////////////AAAAAAAAAAA"
    "AD///////////////////8AAAAAAAAAAAH/////////////////////////////////////////8"
    "AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////////////////"
    "//////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////////"
    "/////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////"
    "///////////////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAA"
    "f/////////////////////////////////////////wAAAAAAAAAAAA////////////////////A"
    "AAAAAAAAAAB//////////////////////////////////////////AAAAAAAAAAAAD//////////"
    "/////////8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAAAAAA"
    "P///////////////////wAAAAAAAAAAAf/////////////////////////////////////////wA"
    "AAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////////////////////"
    "/////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////////"
    "///////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////"
    "//////////////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/"
    "/////////////////////////////////////////AAAAAAAAAAAAD///////////////////8AA"
    "AAAAAAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///////////"
    "////////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAAAAAAAAA/"
    "///////////////////AAAAAAAAAAAB//////////////////////////////////////////AAA"
    "AAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////////////"
    "///////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////////"
    "//////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////"
    "/////////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//"
    "///////////////////////////////////////8AAAAAAAAAAAAP///////////////////wAAA"
    "AAAAAAAAf/////////////////////////////////////////wAAAAAAAAAAAA/////////////"
    "///////AAAAAAAAAAAB//////////////////////////////////////////AAAAAAAAAAAAD//"
    "/////////////////8AAAAAAAAAAAH/////////////////////////////////////////8AAAA"
    "AAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////////////////////"
    "//////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////////////"
    "/////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////"
    "///////////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///"
    "//////////////////////////////////////wAAAAAAAAAAAA////////////////////AAAAA"
    "AAAAAAB//////////////////////////////////////////AAAAAAAAAAAAD//////////////"
    "/////8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///"
    "////////////////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAA"
    "AAAAAAA////////////////////AAAAAAAAAAAB/////////////////////////////////////"
    "/////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////"
    "///////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////"
    "//////////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////"
    "/////////////////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAA"
    "AAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///////////////"
    "////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAAAAAAAAA/////"
    "///////////////AAAAAAAAAAAB//////////////////////////////////////////AAAAAAA"
    "AAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////////////////"
    "///8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////////////"
    "//////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////"
    "/////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////"
    "///////////////////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAA"
    "AAAAf/////////////////////////////////////////wAAAAAAAAAAAA/////////////////"
    "///AAAAAAAAAAAB//////////////////////////////////////////AAAAAAAAAAAAD//////"
    "/////////////8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAA"
    "AAAAP///////////////////wAAAAAAAAAAAf///////////////////////////////////////"
    "//wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////////////////////////"
    "/////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////"
    "///////////////////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////"
    "//////////////////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAA"
    "AAB//////////////////////////////////////////AAAAAAAAAAAAD//////////////////"
    "/8AAAAAAAAAAAH/////////////////////////////////////////8AAAAAAAAAAAAP///////"
    "////////////wAAAAAAAAAAAf/////////////////////////////////////////wAAAAAAAAA"
    "AAA////////////////////AAAAAAAAAAAB/////////////////////////////////////////"
    "/AAAAAAAAAAAAD///////////////////8AAAAAAAAAAAH//////////////////////////////"
    "///////////8AAAAAAAAAAAAP///////////////////wAAAAAAAAAAAf///////////////////"
    "//////////////////////wAAAAAAAAAAAA////////////////////AAAAAAAAAAAB/////////"
    "/////////////////////////////////AAAAAAAAAAAAD///////////////////8AAAAAAAAAA"
    "AH/////////////////////////////////////////8AAAAAAAAAAAAH///////////////////"
    "wAAAAAAAAAAAf/////////////////////////////////////////gAAAAAAAAAAAAf////////"
    "///////////AAAAAAAAAAAB/////////////////////////////////////////+AAAAAAAAAAA"
    "AB///////////////////8AAAAAAAAAAAH/////////////////////////////////////////4"
    "AAAAAAAAAAAAH///////////////////wAAAAAAAAAAAf///////////////////////////////"
    "//////////gAAAAAAAAAAAAf///////////////////AAAAAAAAAAAB/////////////////////"
    "////////////////////+AAAAAAAAAAAAB///////////////////8AAAAAAAAAAAH//////////"
    "///////////////////////////////4AAAAAAAAAAAAH///////////////////wAAAAAAAAAAA"
    "f/////////////////////////////////////////gAAAAAAAAAAAAf///////////////////A"
    "AAAAAAAAAAB/////////////////////////////////////////+AAAAAAAAAAAAB//////////"
    "/////////8AAAAAAAAAAAH/////////////////////////////////////////4AAAAAAAAAAAA"
    "H///////////////////wAAAAAAAAAAAf/////////////////////////////////////////gA"
    "AAAAAAAAAAAf///////////////////AAAAAAAAAAAB/////////////////////////////////"
    "////////+AAAAAAAAAAAAB///////////////////8AAAAAAAAAAAH//////////////////////"
    "///////////////////4AAAAAAAAAAAAH///////////////////wAAAAAAAAAAAf///////////"
    "//////////////////////////////gAAAAAAAAAAAAf///////////////////AAAAAAAAAAAB/"
    "////////////////////////////////////////+AAAAAAAAAAAAA//////////////////////"
    "///////////////////////////////////////////////////wAAAAAAAAAAAAD///////////"
    "//////////////////////////////////////////////////////////////AAAAAAAAAAAAAP"
    "////////////////////////////////////////////////////////////////////////8AAA"
    "AAAAAAAAAA//////////////////////////////////////////////////////////////////"
    "///////wAAAAAAAAAAAAD///////////////////////////////////////////////////////"
    "//////////////////AAAAAAAAAAAAAP////////////////////////////////////////////"
    "////////////////////////////8AAAAAAAAAAAAAf/////////////////////////////////"
    "///////////////////////////////////////gAAAAAAAAAAAAB///////////////////////"
    "/////////////////////////////////////////////////+AAAAAAAAAAAAAH////////////"
    "////////////////////////////////////////////////////////////4AAAAAAAAAAAAAf/"
    "///////////////////////////////////////////////////////////////////////gAAAA"
    "AAAAAAAAA///////////////////////////////////////////////////////////////////"
    "/////8AAAAAAAAAAAAAD////////////////////////////////////////////////////////"
    "////////////////wAAAAAAAAAAAAAP/////////////////////////////////////////////"
    "///////////////////////////AAAAAAAAAAAAAA///////////////////////////////////"
    "/////////////////////////////////////8AAAAAAAAAAAAAB////////////////////////"
    "////////////////////////////////////////////////gAAAAAAAAAAAAAH/////////////"
    "//////////////////////////////////////////////////////////+AAAAAAAAAAAAAAf//"
    "/////////////////////////////////////////////////////////////////////4AAAAAA"
    "AAAAAAAA////////////////////////////////////////////////////////////////////"
    "////AAAAAAAAAAAAAAD/////////////////////////////////////////////////////////"
    "//////////////8AAAAAAAAAAAAAAP//////////////////////////////////////////////"
    "/////////////////////////wAAAAAAAAAAAAAAf///////////////////////////////////"
    "///////////////////////////////////+AAAAAAAAAAAAAAB/////////////////////////"
    "//////////////////////////////////////////////4AAAAAAAAAAAAAAH//////////////"
    "/////////////////////////////////////////////////////////gAAAAAAAAAAAAAAP///"
    "///////////////////////////////////////////////////////////////////8AAAAAAAA"
    "AAAAAAA/////////////////////////////////////////////////////////////////////"
    "//wAAAAAAAAAAAAAAD//////////////////////////////////////////////////////////"
    "/////////////AAAAAAAAAAAAAAAH///////////////////////////////////////////////"
    "///////////////////////4AAAAAAAAAAAAAAAf////////////////////////////////////"
    "//////////////////////////////////gAAAAAAAAAAAAAAA//////////////////////////"
    "////////////////////////////////////////////8AAAAAAAAAAAAAAAD///////////////"
    "///////////////////////////////////////////////////////wAAAAAAAAAAAAAAAH////"
    "/////////////////////////////////////////////////////////////////+AAAAAAAAAA"
    "AAAAAAf/////////////////////////////////////////////////////////////////////"
    "4AAAAAAAAAAAAAAAA///////////////////////////////////////////////////////////"
    "///////////AAAAAAAAAAAAAAAAD////////////////////////////////////////////////"
    "/////////////////////8AAAAAAAAAAAAAAAAH/////////////////////////////////////"
    "////////////////////////////////gAAAAAAAAAAAAAAAAf//////////////////////////"
    "//////////////////////////////////////////+AAAAAAAAAAAAAAAAA////////////////"
    "/////////////////////////////////////////////////////wAAAAAAAAAAAAAAAAD/////"
    "////////////////////////////////////////////////////////////////AAAAAAAAAAAA"
    "AAAAAH////////////////////////////////////////////////////////////////////4A"
    "AAAAAAAAAAAAAAAAP///////////////////////////////////////////////////////////"
    "/////////AAAAAAAAAAAAAAAAAA/////////////////////////////////////////////////"
    "///////////////////8AAAAAAAAAAAAAAAAAB//////////////////////////////////////"
    "//////////////////////////////gAAAAAAAAAAAAAAAAAD///////////////////////////"
    "////////////////////////////////////////8AAAAAAAAAAAAAAAAAAP////////////////"
    "///////////////////////////////////////////////////wAAAAAAAAAAAAAAAAAAf/////"
    "/////////////////////////////////////////////////////////////+AAAAAAAAAAAAAA"
    "AAAAA///////////////////////////////////////////////////////////////////wAAA"
    "AAAAAAAAAAAAAAAD////////////////////////////////////////////////////////////"
    "///////AAAAAAAAAAAAAAAAAAAH/////////////////////////////////////////////////"
    "/////////////////4AAAAAAAAAAAAAAAAAAAP//////////////////////////////////////"
    "////////////////////////////AAAAAAAAAAAAAAAAAAAAf///////////////////////////"
    "//////////////////////////////////////4AAAAAAAAAAAAAAAAAAAB/////////////////"
    "/////////////////////////////////////////////////gAAAAAAAAAAAAAAAAAAAD//////"
    "///////////////////////////////////////////////////////////8AAAAAAAAAAAAAAAA"
    "AAAAH/////////////////////////////////////////////////////////////////gAAAAA"
    "AAAAAAAAAAAAAAAP////////////////////////////////////////////////////////////"
    "////8AAAAAAAAAAAAAAAAAAAAAf/////////////////////////////////////////////////"
    "///////////////gAAAAAAAAAAAAAAAAAAAAA///////////////////////////////////////"
    "/////////////////////////8AAAAAAAAAAAAAAAAAAAAAB////////////////////////////"
    "////////////////////////////////////gAAAAAAAAAAAAAAAAAAAAAH/////////////////"
    "//////////////////////////////////////////////+AAAAAAAAAAAAAAAAAAAAAAP//////"
    "/////////////////////////////////////////////////////////wAAAAAAAAAAAAAAAAAA"
    "AAAAf//////////////////////////////////////////////////////////////+AAAAAAAA"
    "AAAAAAAAAAAAAAA/////////////////////////////////////////////////////////////"
    "//wAAAAAAAAAAAAAAAAAAAAAAA//////////////////////////////////////////////////"
    "////////////8AAAAAAAAAAAAAAAAAAAAAAAB///////////////////////////////////////"
    "///////////////////////gAAAAAAAAAAAAAAAAAAAAAAAD////////////////////////////"
    "/////////////////////////////////8AAAAAAAAAAAAAAAAAAAAAAAAH/////////////////"
    "////////////////////////////////////////////gAAAAAAAAAAAAAAAAAAAAAAAAP//////"
    "//////////////////////////////////////////////////////8AAAAAAAAAAAAAAAAAAAAA"
    "AAAAf////////////////////////////////////////////////////////////gAAAAAAAAAA"
    "AAAAAAAAAAAAAAAf///////////////////////////////////////////////////////////4"
    "AAAAAAAAAAAAAAAAAAAAAAAAAA//////////////////////////////////////////////////"
    "//////////AAAAAAAAAAAAAAAAAAAAAAAAAAB///////////////////////////////////////"
    "////////////////////4AAAAAAAAAAAAAAAAAAAAAAAAAAB////////////////////////////"
    "//////////////////////////////+AAAAAAAAAAAAAAAAAAAAAAAAAAAD/////////////////"
    "/////////////////////////////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAD//////"
    "///////////////////////////////////////////////////8AAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAH/////////////////////////////////////////////////////////gAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAH////////////////////////////////////////////////////////4AAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAP/////////////////////////////////////////////////"
    "///////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP//////////////////////////////////////"
    "/////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP///////////////////////////"
    "///////////////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP////////////////"
    "//////////////////////////////////////AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/////"
    "////////////////////////////////////////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAP////////////////////////////////////////////////////8AAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAP////////////////////////////////////////////////////AAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAH////////////////////////////////////////////////"
    "///gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/////////////////////////////////////"
    "/////////////wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB//////////////////////////"
    "///////////////////////4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA///////////////"
    "/////////////////////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP///"
    "///////////////////////////////////////////8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAD/////////////////////////////////////////////8AAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAP///////////////////////////////////////////wAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP//////////////////////////////////////8AAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "ANDlxfpvMF/TAAAAAElFTkSuQmCC"
)

MOBILE_SERVICE_WORKER = r"""
const CACHE_NAME = "pulse-mobile-offline-v1";
const OFFLINE_KEY = "/mobile/__offline__";
const OFFLINE_HTML = '<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#11151d"><title>Pulse – offline</title><style>:root{color-scheme:dark;background:#0d1118;color:#f4f6f9;font:16px/1.5 system-ui,sans-serif}body{margin:0;padding:32px}.offline-main{max-width:420px;margin:12vh auto}.offline-link{color:#ff9b88}</style></head><body><main class="offline-main"><h1>Pulse ist gerade offline.</h1><p>Für Teamdaten und Aktionen wird eine aktive Verbindung benötigt. Sobald du wieder online bist, kannst du Pulse erneut laden.</p><p><a class="offline-link" href="/mobile">Erneut versuchen</a></p></main></body></html>';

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

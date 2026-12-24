"""Public entry, OAuth callbacks, dashboard pages, shift actions and activity helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.get("/", response_class=ws.HTMLResponse)
async def home(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Show the public homepage only after explicit release; otherwise enter the private TeamOS."""
    if not ws.pulse_public_site.public_access_enabled():
        session = ws.dashboard_session(user_session)
        if session:
            return ws.RedirectResponse(url=ws.start_page_for(session.get("id")), status_code=303)
        response = ws.RedirectResponse(url="/team-login", status_code=303)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if user_session:
            response.delete_cookie(key="user_session")
        return response

    response = ws.pulse_public_site.home_response(request)
    if user_session and not ws.dashboard_session(user_session):
        response.delete_cookie(key="user_session")
    return response


@router.get("/team-login", response_class=ws.HTMLResponse)
async def team_login_page(user_session: str = ws.Cookie(None)):
    session = ws.dashboard_session(user_session)
    if session:
        return ws.RedirectResponse(url=ws.start_page_for(session.get("id")), status_code=303)
    apply_cta = (
        '<div class="mt-6 pt-6 border-t border-slate-100 dark:border-slate-800">'
        '<a href="/apply" class="pulse-login-link text-xs text-indigo-600 dark:text-indigo-400 hover:underline font-medium">Du möchtest dich ins Team bewerben? Hier klicken!</a></div>'
        if ws.pulse_public_site.public_access_enabled() else ""
    )
    page = f"""
    <!DOCTYPE html>
    <html lang="de">
    <head>{ws.get_head_html("Bochum RP Panel Login")}</head>
    <body class="bg-slate-50 dark:bg-[#0b0e14] text-slate-900 dark:text-white min-h-screen flex items-center justify-center p-4 font-sans transition-colors duration-200">
        <div class="absolute top-6 right-6">
            <button onclick="toggleTheme()" class="px-3 py-2 rounded-xl bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-800 text-xs shadow-sm font-medium">
                <span class="dark:hidden">🌙 Dark</span><span class="hidden dark:inline">☀️ Light</span>
            </button>
        </div>
        <div class="{ws.CARD} pulse-login-card p-8 shadow-xl w-full max-w-md text-center">
            <div class="flex justify-center mb-4">
                <div class="pulse-login-mark" aria-hidden="true">P</div>
            </div>
            <div class="text-[10px] font-bold uppercase tracking-widest text-slate-500 dark:text-slate-400 mb-2">Pulse TeamOS</div>
            <h1 class="text-2xl font-bold tracking-tight mb-2">Team Management Panel</h1>
            <p class="text-slate-500 dark:text-slate-400 text-xs mb-5">Melde dich mit deinem Discord-Account an, um Zugriff zu erhalten.</p>
            <p class="text-slate-500 dark:text-slate-400 text-[11px] leading-relaxed mb-4">Für Kontosicherheit protokolliert Pulse erfolgreiche Dashboard-Anmeldungen mit IP-Adresse, Zeitpunkt und Browserkennung. Nur Administratoren sehen die Einträge; Daten, die älter als 30 Tage sind, werden bei der nächsten Anmeldung oder Datenschutzprüfung bereinigt. Details: Verwaltung → Datenschutz.</p>
            <a href="/login" class="pulse-login-btn inline-flex items-center justify-center gap-3 w-full bg-[#5865F2] hover:bg-[#4752C4] text-white font-semibold py-3 px-4 rounded-xl transition shadow-lg shadow-[#5865F2]/20 text-sm">
                Mit Discord anmelden
            </a>
            {apply_cta}
        </div>
    </body>
    </html>
    """
    response = ws.HTMLResponse(page)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    if user_session:
        response.delete_cookie(key="user_session")  # ended or revoked session: clear it, show the login
    return response


@router.get("/login")
async def login(request: ws.Request):
    if ws.rate_limited(ws.request_rate_key(request, "oauth-login"), limit=15, window=600):
        return ws.rate_limit_response("Zu viele Login-Versuche. Bitte in einer Minute erneut versuchen.")
    state = ws.secrets.token_urlsafe(24)  # CSRF-Schutz für den OAuth-Ablauf
    redirect_uri = ws.oauth_redirect_uri(request)
    url = (f"https://discord.com/oauth2/authorize?client_id={ws.CLIENT_ID}"
           f"&redirect_uri={ws.quote(redirect_uri, safe='')}&response_type=code&scope=identify&state={state}")
    response = ws.RedirectResponse(url=url, status_code=303)
    response.set_cookie("oauth_state", state, max_age=600, httponly=True, samesite="lax",
                        secure=ws.oauth_cookie_secure(request))
    return response


@router.get("/logout", response_class=ws.HTMLResponse)
async def logout_confirm():
    """U-13: GET no longer logs out (a foreign page could otherwise do it via an image link);
    existing /logout links show a one-click confirmation that posts the form."""
    form = ('<form method="post" action="/logout" class="inline"><button class="px-4 py-2 rounded-xl bg-indigo-600 '
            'text-white font-semibold" autofocus>Jetzt abmelden</button></form>'
            '<a href="/me" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">Abbrechen</a>')
    return ws.HTMLResponse(ws.simple_page("↤", "Abmelden", "Möchtest du dich vom Pulse-Dashboard abmelden?", form))


@router.post("/logout")
async def logout(user_session: str = ws.Cookie(None)):
    data = ws.verify_session_token(user_session, ws.TOKEN_DASHBOARD) if user_session else None
    if data:
        try:
            import pulse_sessions  # U-14: the server-side session ends too
            if data.get("sid"):
                pulse_sessions.revoke(data["id"], data["sid"])
            else:  # SEC-03: a copied cookie without sid must not outlive the logout either
                pulse_sessions.revoke_unbound(data["id"])
        except Exception as exc:  # P-10
            ws.pulse_logging.report_error("sessions", f"Sitzung beim Logout nicht widerrufen: {type(exc).__name__}")
    response = ws.RedirectResponse(url="/", status_code=303)
    response.delete_cookie(key="user_session")
    response.delete_cookie(key="apply_session")  # AUTH-5: signing out of the dashboard also ends a shared-device application session
    return response


@router.post("/apply/logout")
async def apply_logout():
    """AUTH-5: applicants can end their (stateless, max. 12 h) application session on a shared device."""
    response = ws.RedirectResponse(url="/apply", status_code=303)
    response.delete_cookie(key="apply_session")
    return response


@router.get("/callback")
async def callback(request: ws.Request, code: str = None, state: str = None, error: str = None,
                   oauth_state: str = ws.Cookie(None), apply_oauth_state: str = ws.Cookie(None),
                   recovery_oauth_state: str = ws.Cookie(None)):
    if ws.rate_limited(ws.request_rate_key(request, "oauth-callback"), limit=30, window=600):
        return ws.rate_limit_response("Zu viele Anmeldeversuche. Bitte in einer Minute erneut versuchen.")
    application_flow = bool(
        state and apply_oauth_state and ws.hmac.compare_digest(state, apply_oauth_state)
    )
    recovery_flow = bool(
        state and recovery_oauth_state and ws.hmac.compare_digest(state, recovery_oauth_state)
    )
    retry = (
        '<a href="/apply" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Zur Bewerbung</a>'
        if application_flow else
        '<a href="/" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Erneut versuchen</a>'
    )
    if error or not code:
        title = ("Bewerbungs-Login fehlgeschlagen" if application_flow else
                 "Backup-Freigabe abgebrochen" if recovery_oauth_state else "Login abgebrochen")
        response = ws.HTMLResponse(ws.simple_page("❌", title, "Du hast die Anmeldung nicht bestätigt. Bitte erneut versuchen.", retry))
        if recovery_oauth_state:
            response.delete_cookie("recovery_oauth_state")
        return response
    state_valid = application_flow or recovery_flow or bool(
        state and oauth_state and ws.hmac.compare_digest(state, oauth_state)
    )
    if not state_valid:
        title = ("Bewerbungs-Login fehlgeschlagen" if apply_oauth_state else
                 "Backup-Freigabe fehlgeschlagen" if recovery_oauth_state else "Login fehlgeschlagen")
        response = ws.HTMLResponse(ws.simple_page("❌", title, "Ungültiger Sicherheits-Token. Bitte erneut anmelden.", retry), status_code=400)
        if recovery_oauth_state:
            response.delete_cookie("recovery_oauth_state")
        return response

    if recovery_flow:
        import pulse_recovery
        recovery_ok, recovery_message, _ = await pulse_recovery.complete_consent(
            code, ws.oauth_redirect_uri(request), getattr(request.app.state, "bot", None)
        )
        recovery_action = '<a href="/" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Zurück zu Pulse</a>'
        response = ws.HTMLResponse(ws.simple_page(
            "🛡️" if recovery_ok else "❌",
            "Backup-Zugang eingerichtet" if recovery_ok else "Backup-Zugang nicht eingerichtet",
            recovery_message,
            recovery_action,
        ), status_code=200 if recovery_ok else 400)
        response.delete_cookie("recovery_oauth_state")
        return response

    redirect_uri = ws.oauth_redirect_uri(request, application=application_flow)
    user_data, problem = await ws.discord_oauth_identify(code, redirect_uri)  # P-12
    if user_data is None:
        title = "Bewerbungs-Login fehlgeschlagen" if application_flow else "Login fehlgeschlagen"
        return ws.HTMLResponse(ws.simple_page("❌", title, problem, retry), status_code=502)

    if application_flow:
        application_session = {
            "id": str(user_data.get("id")),
            "username": user_data.get("username"),
            "global_name": user_data.get("global_name") or user_data.get("username"),
        }
        response = ws.RedirectResponse(url="/apply", status_code=303)
        response.headers["location"] = ws.apply_return_path(request)
        ws.set_apply_session_cookie(response, request, application_session)
        response.delete_cookie("apply_oauth_state")
        response.delete_cookie(ws.APPLY_RETURN_COOKIE)
        return response

    # Nur Mitglieder mit Dashboard-Recht dürfen überhaupt eine Session bekommen
    bot = getattr(request.app.state, "bot", None)
    guild = bot.get_guild(ws.GUILD_ID) if bot else None
    if not guild:
        return ws.HTMLResponse(ws.simple_page("⏳", "Bot startet noch", "Bitte in ein paar Sekunden erneut versuchen.", retry), status_code=503)
    perms, _ = ws.compute_perms(guild, user_data.get("id"), ws.load_config())
    if not perms["can_view_dashboard"]:
        return ws.HTMLResponse(ws.simple_page("🔒", "Kein Zugriff", "Du bist nicht im Team oder deine Rolle darf das Dashboard nicht sehen.",
                                        '<a href="/" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">Zurück</a>'), status_code=403)

    # Privacy-aware security telemetry: record successful dashboard logins only, not page views.
    # request.client.host respects only the trusted reverse-proxy configuration in main.py.
    try:
        import pulse_ip_audit
        peer = request.client.host if request.client else ""
        pulse_ip_audit.record_login(
            str(user_data.get("id")), str(user_data.get("global_name") or user_data.get("username") or ""),
            peer, request.headers.get("user-agent", ""),
        )
    except Exception as exc:
        ws.pulse_logging.report_error("ip-audit", f"Dashboard-Anmeldeprotokoll konnte nicht gespeichert werden ({type(exc).__name__}).")

    session = {
        "id": str(user_data.get("id")),
        "username": user_data.get("username"),
        "global_name": user_data.get("global_name") or user_data.get("username"),
        "avatar": user_data.get("avatar"),
        "exp": int(ws.time.time() + ws.SESSION_DAYS * 86400),
    }
    try:
        import pulse_sessions  # U-14: server-side session for the session list
        session["sid"] = pulse_sessions.create(session["id"], request.headers.get("user-agent", ""))
    except Exception as exc:
        # SEC-03: without a server-side session the cookie could be neither ended on logout nor by the
        # idle timeout – refuse the login (fail closed) instead of issuing an unrevocable 7-day cookie.
        ws.pulse_logging.report_error("sessions", f"Sitzung konnte nicht gespeichert werden: {type(exc).__name__}")
        return ws.HTMLResponse(ws.simple_page("⏳", "Anmeldung gerade nicht möglich",
                                        "Die Sitzung konnte nicht gespeichert werden. Bitte gleich erneut versuchen.", retry),
                            status_code=503)
    response = ws.RedirectResponse(url=ws.start_page_for(session["id"]), status_code=303)  # U-02
    response.set_cookie(
        "user_session",
        ws.sign_payload(session, typ=ws.TOKEN_DASHBOARD),
        httponly=True,
        samesite="lax",
        secure=ws.oauth_cookie_secure(request),
        max_age=ws.SESSION_DAYS * 86400,
    )
    response.delete_cookie("oauth_state")
    return response

# =============================================================
# GEMEINSAME KLEINTEILE
# =============================================================
def display_of(guild, uid) -> str:
    try:
        m = guild.get_member(int(uid))
    except Exception:
        m = None
    return m.display_name if m else f"User {uid}"


def role_hex(role) -> str:
    return f"#{role.color.value:06x}" if role.color.value else "#6366f1"


def stat_card(icon, label, value, tint):
    return f"""
    <div class="{ws.CARD} p-4 flex items-center gap-3">
        <div class="w-10 h-10 rounded-xl bg-{tint}-500/10 text-{tint}-500 flex items-center justify-center font-bold text-lg">{icon}</div>
        <div>
            <div class="text-xs text-slate-400 font-medium">{label}</div>
            <div class="text-xl font-bold text-slate-900 dark:text-white">{value}</div>
        </div>
    </div>"""


LOG_TYPE_STYLE = {
    "Ban": "bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/30",
    "Kick": "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30",
    "Warn": "bg-yellow-500/10 text-yellow-600 dark:text-yellow-400 border-yellow-500/30",
    "Notiz": "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border-indigo-500/30",
    "Ban BOLO": "bg-fuchsia-500/10 text-fuchsia-600 dark:text-fuchsia-400 border-fuchsia-500/30",
}

DASHBOARD_HEAD = """
<style>
    .type-chip { cursor:pointer; transition:.15s; }
    .type-chip.active { background:#4f46e5 !important; color:#fff !important; border-color:#4f46e5 !important; }
    .pulse-glass{background:linear-gradient(135deg,rgba(255,255,255,.82),rgba(248,250,252,.68));backdrop-filter:blur(18px);border:1px solid rgba(148,163,184,.20)}
    .dark .pulse-glass{background:linear-gradient(135deg,rgba(20,24,36,.88),rgba(11,14,20,.78));border-color:rgba(148,163,184,.12)}
    .pulse-hero{background:radial-gradient(700px 260px at 0% 0%,rgba(99,102,241,.22),transparent 60%),radial-gradient(500px 240px at 100% 100%,rgba(6,182,212,.14),transparent 60%),linear-gradient(135deg,rgba(99,102,241,.08),rgba(6,182,212,.05))}
    .dark .pulse-hero{background:radial-gradient(700px 260px at 0% 0%,rgba(99,102,241,.28),transparent 60%),radial-gradient(500px 240px at 100% 100%,rgba(6,182,212,.16),transparent 60%),linear-gradient(135deg,rgba(15,23,42,.92),rgba(8,15,27,.96))}
    .pulse-hover{transition:transform .18s ease,box-shadow .18s ease,border-color .18s ease}
    .pulse-hover:hover{transform:translateY(-2px);box-shadow:0 16px 40px rgba(15,23,42,.10)}
    .dark .pulse-hover:hover{box-shadow:0 18px 44px rgba(0,0,0,.28)}
    .pulse-ring{box-shadow:0 0 0 1px rgba(99,102,241,.10),0 12px 32px rgba(99,102,241,.10)}
    .pulse-dot{box-shadow:0 0 0 4px rgba(16,185,129,.08)}
    @keyframes pulseFloat{from{transform:translateY(0)}to{transform:translateY(-3px)}}
    .pulse-float{animation:pulseFloat 2.8s ease-in-out infinite alternate}
    @media(max-width:800px){.pulse-hide-mobile{display:none}.pulse-grid-mobile{grid-template-columns:1fr}}
</style>
<script>
    document.addEventListener("DOMContentLoaded", function () {
        const el = document.getElementById("liveShiftTimer");
        if (!el) return;
        const base = parseInt(el.dataset.base || "0", 10);
        const running = el.dataset.running === "1";
        const t0 = Date.now();
        function tick() {
            const s = base + (running ? Math.floor((Date.now() - t0) / 1000) : 0);
            el.innerText = Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m " + (s % 60) + "s";
        }
        tick();
        if (running) setInterval(tick, 1000);
    });

    let activeType = "all";
    function setTypeFilter(t) {
        activeType = t;
        document.querySelectorAll(".type-chip").forEach(c => c.classList.toggle("active", c.dataset.type === t));
        filterLogs();
    }
    function filterLogs() {
        const q = (document.getElementById("logSearch").value || "").toLowerCase();
        document.querySelectorAll(".log-card").forEach(card => {
            const okType = activeType === "all" || card.dataset.type === activeType;
            const okText = (card.dataset.search || "").includes(q);
            card.style.display = (okType && okText) ? "" : "none";
        });
    }

    // Pulse Command Palette (Ctrl/Cmd+K)
    document.addEventListener("keydown", function(e){
        if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();const q=prompt("Pulse Suche – Name, Ticket, Aufgabe, Bewerbung oder Wiki:");if(q) window.location.href="/search?q="+encodeURIComponent(q);}
    });
    function pulseClock(){
        const el=document.getElementById("pulseLiveClock");
        if(!el) return;
        const d=new Date();
        el.textContent=d.toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit",second:"2-digit"});
    }
    pulseClock(); setInterval(pulseClock,1000);
    // PWA
    if("serviceWorker" in navigator){ navigator.serviceWorker.register("/sw.js").catch(()=>{}); }

    let robloxSearchTimeout = null;
    let robloxSearchRequestId = 0;
    let lookupTimeout = null;
    let lookupRequestId = 0;
    let resolvedRobloxUsername = "";

    function normalizedRobloxInput(value) {
        return String(value || "").trim().replace(/^@+/, "").toLowerCase();
    }

    function searchRobloxUsers(val) {
        clearTimeout(robloxSearchTimeout);
        const input = String(val || "").trim().replace(/^@+/, "");
        const list = document.getElementById("robloxUserSuggestions");
        const panel = document.getElementById("robloxSuggestionPanel");
        const requestId = ++robloxSearchRequestId;
        if (!list || input.length < 2) {
            if (list) list.innerHTML = "";
            if (panel) { panel.replaceChildren(); panel.classList.add("hidden"); }
            return;
        }
        robloxSearchTimeout = setTimeout(() => {
            fetch("/api/roblox-search?query=" + encodeURIComponent(input), {cache: "no-store"})
                .then(r => r.json())
                .then(data => {
                    if (requestId !== robloxSearchRequestId) return;
                    const usernameInput = document.getElementById("robloxUsernameInput");
                    if (!usernameInput || normalizedRobloxInput(usernameInput.value) !== input.toLowerCase()) return;
                    if (!data.success) {
                        list.innerHTML = "";
                        if (panel) { panel.replaceChildren(); panel.classList.add("hidden"); }
                        return;
                    }
                    const users = Array.isArray(data.users) ? data.users : [];
                    list.innerHTML = users.map(u => '<option value="' + escapeHtml(u.name) + '">' + escapeHtml(u.displayName || u.name) + " · ID " + escapeHtml(u.id) + "</option>").join("");
                    if (panel) {
                        panel.replaceChildren();
                        users.forEach((u, index) => {
                            const username = String(u.name || "").trim();
                            if (!username) return;
                            const button = document.createElement("button");
                            button.type = "button";
                            button.className = "flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left hover:bg-indigo-50 dark:hover:bg-indigo-950/40 border-b last:border-b-0 border-slate-100 dark:border-slate-800 focus:outline-none focus:bg-indigo-50 dark:focus:bg-indigo-950/40";
                            button.setAttribute("role", "option");
                            const left = document.createElement("span");
                            left.className = "min-w-0 flex flex-col";
                            const name = document.createElement("span");
                            name.className = "font-semibold text-xs text-slate-900 dark:text-white truncate";
                            name.textContent = (index === 0 ? "⭐ " : "") + username;
                            const display = document.createElement("span");
                            display.className = "text-[10px] text-slate-500 dark:text-slate-400 truncate";
                            display.textContent = String(u.displayName || username);
                            left.append(name, display);
                            const right = document.createElement("span");
                            right.className = "shrink-0 text-[10px] font-mono text-indigo-600 dark:text-indigo-300";
                            right.textContent = (index === 0 ? "Bester Treffer · " : "") + "ID " + String(u.id || "unbekannt");
                            button.append(left, right);
                            button.addEventListener("click", () => selectRobloxSuggestion(u));
                            panel.appendChild(button);
                        });
                        panel.classList.toggle("hidden", panel.childElementCount === 0);
                    }
                    const exact = users.find(u => String(u.name || "").toLowerCase() === input.toLowerCase());
                    const idInput = document.getElementById("robloxIdInput");
                    if (exact && idInput && /^\\d+$/.test(String(exact.id || ""))) {
                        idInput.value = String(exact.id);
                        resolvedRobloxUsername = String(exact.name).toLowerCase();
                    }
                })
                .catch(() => {
                    if (requestId !== robloxSearchRequestId) return;
                    list.innerHTML = "";
                    if (panel) { panel.replaceChildren(); panel.classList.add("hidden"); }
                });
        }, 220);
    }

    function selectRobloxSuggestion(user) {
        const username = String(user && user.name || "").trim();
        if (!username) return;
        const usernameInput = document.getElementById("robloxUsernameInput");
        const idInput = document.getElementById("robloxIdInput");
        const panel = document.getElementById("robloxSuggestionPanel");
        clearTimeout(robloxSearchTimeout);
        robloxSearchRequestId += 1;
        if (usernameInput) usernameInput.value = username;
        if (idInput) idInput.value = /^\\d+$/.test(String(user.id || "")) ? String(user.id) : "";
        resolvedRobloxUsername = username.toLowerCase();
        if (panel) { panel.replaceChildren(); panel.classList.add("hidden"); }
        lookupRobloxUser(username, true);
    }

    function renderRobloxPreview(data) {
        const infoDiv = document.getElementById("robloxUserPreview");
        if (!infoDiv) return;
        const prev = Number(data.previous_total || 0) > 0
            ? '<div class="text-[10px] text-amber-600 dark:text-amber-400 font-semibold mt-0.5">⚠️ ' + Number(data.previous_total) + ' frühere Logs (' + escapeHtml(data.previous_summary || "") + ')</div>'
            : '<div class="text-[10px] text-emerald-600 dark:text-emerald-400 mt-0.5">✔ Keine früheren Logs</div>';
        infoDiv.innerHTML =
            '<div class="flex items-center gap-3 p-2.5 bg-indigo-50/50 dark:bg-indigo-950/20 border border-indigo-200 dark:border-indigo-800/50 rounded-xl">' +
                (data.avatarUrl ? '<img src="' + escapeHtml(data.avatarUrl) + '" class="w-9 h-9 rounded-full border border-indigo-300 dark:border-indigo-700">' : '') +
                '<div class="truncate">' +
                    '<div class="font-bold text-slate-900 dark:text-white text-xs">' + escapeHtml(data.displayName || data.username || data.name || "") +
                    ' <span class="text-slate-400 text-[10px]">(@' + escapeHtml(data.username || data.name || "") + ')</span></div>' +
                    '<div class="text-[10px] text-indigo-600 dark:text-indigo-400 font-mono font-semibold">Roblox ID: ' + escapeHtml(data.id || "") + '</div>' +
                    (data.previous_total === undefined ? '' : prev) +
                '</div>' +
            '</div>';
        infoDiv.classList.remove("hidden");
    }

    function lookupRobloxUser(val, fromSuggestion) {
        val = String(val || "").trim().replace(/^@+/, "");
        const usernameInput = document.getElementById("robloxUsernameInput");
        const idInput = document.getElementById("robloxIdInput");
        const infoDiv = document.getElementById("robloxUserPreview");
        if (!fromSuggestion) {
            searchRobloxUsers(val);
            if (resolvedRobloxUsername && normalizedRobloxInput(val) !== resolvedRobloxUsername) {
                resolvedRobloxUsername = "";
                if (idInput) idInput.value = "";
            }
            if (infoDiv) infoDiv.classList.add("hidden");
        } else {
            clearTimeout(robloxSearchTimeout);
            robloxSearchRequestId += 1;
        }
        clearTimeout(lookupTimeout);
        const requestId = ++lookupRequestId;
        if (!val || val.length < 3) {
            if (infoDiv) infoDiv.classList.add("hidden");
            return;
        }
        lookupTimeout = setTimeout(() => {
            fetch("/api/roblox-user?username=" + encodeURIComponent(val), {cache: "no-store"})
                .then(r => r.json())
                .then(data => {
                    if (requestId !== lookupRequestId) return;
                    if (!usernameInput || normalizedRobloxInput(usernameInput.value) !== val.toLowerCase()) return;
                    if (data.success) {
                        if (idInput) idInput.value = String(data.id || "");
                        resolvedRobloxUsername = String(data.username || val).toLowerCase();
                        renderRobloxPreview(data);
                    } else if (fromSuggestion) {
                        renderRobloxPreview({name: val, username: val, id: idInput ? idInput.value : "", displayName: val});
                    } else {
                        const panel = document.getElementById("robloxSuggestionPanel");
                        if (panel && !panel.classList.contains("hidden")) return;
                        if (infoDiv) {
                            infoDiv.innerHTML = '<span class="text-rose-500 text-[11px] block px-1">⚠️ ' + escapeHtml(data.message || "Roblox-Nutzer nicht gefunden") + '</span>';
                            infoDiv.classList.remove("hidden");
                        }
                    }
                })
                .catch(() => {
                    if (requestId !== lookupRequestId) return;
                    if (fromSuggestion && idInput && idInput.value) {
                        renderRobloxPreview({name: val, username: val, id: idInput.value, displayName: val});
                    } else if (infoDiv) {
                        infoDiv.classList.add("hidden");
                    }
                });
        }, fromSuggestion ? 80 : 380);
    }
</script>
"""


# =============================================================
# ROUTE 1: HAUPT-DASHBOARD
# =============================================================

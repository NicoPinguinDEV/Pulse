"""UI layout, shared page rendering, health checks and the protected live console."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()



# UI-BAUSTEINE
# =============================================================
CARD = "bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-800 rounded-2xl shadow-sm"
INPUT = ("w-full bg-slate-50 dark:bg-[#0b0e14] border border-slate-300 dark:border-slate-700 rounded-xl "
         "p-3 text-slate-900 dark:text-white focus:outline-none focus:border-indigo-500")
BTN = "bg-indigo-600 hover:bg-indigo-500 text-white font-semibold rounded-xl transition shadow-md shadow-indigo-600/20"
BADGE_OK = "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/30"
BADGE_BAD = "bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/30"
BADGE_WARN = "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30"

SCROLL_RESTORE_SCRIPT = "<script>\n(function () {\n    const key = \"pulse:scroll-restore:v1\";\n    function clearSavedPosition() {\n        try { sessionStorage.removeItem(key); } catch (_) {}\n    }\n\n    // Restore only when a form redirect returns to the same page, never on unrelated navigation.\n    try {\n        const raw = sessionStorage.getItem(key);\n        if (raw) {\n            const saved = JSON.parse(raw);\n            const now = Date.now();\n            const fresh = saved && typeof saved.at === \"number\" && now >= saved.at && now - saved.at < 120000;\n            if (fresh && saved.path === location.pathname && Number.isFinite(saved.y)) {\n                clearSavedPosition();\n                const restore = () => requestAnimationFrame(() => requestAnimationFrame(() => {\n                    window.scrollTo(Number(saved.x) || 0, Number(saved.y) || 0);\n                }));\n                if (document.readyState === \"complete\") restore();\n                else window.addEventListener(\"load\", restore, { once: true });\n            } else {\n                clearSavedPosition();\n            }\n        }\n    } catch (_) {\n        clearSavedPosition();\n    }\n\n    // Save the viewport before ordinary form navigation (save buttons, filters and actions).\n    document.addEventListener(\"submit\", function (event) {\n        const form = event.target;\n        if (!(form instanceof HTMLFormElement) || form.dataset.noScrollRestore === \"true\") return;\n        if (form.target && form.target.toLowerCase() !== \"_self\") return;\n        try {\n            sessionStorage.setItem(key, JSON.stringify({\n                path: location.pathname,\n                x: window.scrollX,\n                y: window.scrollY,\n                at: Date.now()\n            }));\n        } catch (_) {}\n    }, true);\n})();\n</script>"

# U-03: Tailwind is built once with the standalone CLI (tools/build_css.py) and served from
# /static/pulse.css. Only if that file is missing (E-10: fall back and warn) the old Play-CDN is used.
STATIC_CSS = ws.BASE_DIR / "static" / "pulse.css"


def _static_css_version() -> str:
    import hashlib
    try:
        return hashlib.sha256(STATIC_CSS.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


STATIC_CSS_VERSION = _static_css_version()
if STATIC_CSS_VERSION:
    TAILWIND_TAG = f'<link rel="stylesheet" href="/static/pulse.css?v={STATIC_CSS_VERSION}">'
else:
    print("⚠️ static/pulse.css fehlt – Dashboard wird ohne externe CDN-Ersatzressource ausgeliefert. tools/build_css.py ausführen.")
    TAILWIND_TAG = ""

HEAD_SCRIPT = TAILWIND_TAG + """
<script>
    // Phase 12: the black/red design is the primary look; light stays available via the theme switch.
    let pulseInitialTheme = 'dark';
    try { pulseInitialTheme = localStorage.getItem('theme'); } catch (_) {}
    document.documentElement.classList.toggle('dark', pulseInitialTheme !== 'light');
    function toggleTheme() {
        const dark = document.documentElement.classList.toggle('dark');
        try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch (_) {}
    }
    function toggleSidebar() {
        const s = document.getElementById('sidebar'), b = document.getElementById('sidebarBackdrop');
        if (!s || !b) return;
        s.classList.toggle('hidden'); s.classList.toggle('flex'); b.classList.toggle('hidden');
        const button = document.querySelector('[aria-controls="sidebar"]');
        if (button) button.setAttribute('aria-expanded', String(!s.classList.contains('hidden')));
    }
    function escapeHtml(v) {
        return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
</script>
""" + SCROLL_RESTORE_SCRIPT

APPEARANCE_ASSETS = (
    f'<link rel="stylesheet" href="/static/appearance.css?v={ws.pulse_public_site.asset_version("appearance.css")}">'
    f'<script src="/static/appearance.js?v={ws.pulse_public_site.asset_version("appearance.js")}" defer></script>'
)


def _appearance_dialog(user_id):
    color_fields = ""
    for name, label in (
        ("accent", "Individueller Akzent"),
        ("background", "Seitenhintergrund"),
        ("surface", "Karten und Eingabefelder"),
        ("sidebar", "Farbe der Seitenleiste"),
        ("header", "Farbe der Kopfzeile"),
        ("banner", "Farbe des Seitenbanners"),
        ("text", "Haupttext"),
        ("muted", "Nebentext"),
        ("border", "Rahmen"),
    ):
        color_fields += f"""
            <div class="pulse-color-field">
                <label for="pulseColor-{name}">{label} (Hex)</label>
                <div class="pulse-color-inputs">
                    <input type="color" aria-label="{label} auswählen" data-appearance-picker>
                    <input id="pulseColor-{name}" class="pulse-input" type="text" data-appearance-color="{name}"
                           aria-describedby="pulseColorHelp pulseColorError-{name}"
                           placeholder="Standard" maxlength="7" spellcheck="false" autocomplete="off">
                </div>
                <p id="pulseColorError-{name}" data-appearance-color-error hidden>Ungültiger Hex-Code.</p>
            </div>"""
    return f"""
    <dialog id="pulseAppearance" class="pulse-appearance" aria-labelledby="pulseAppearanceTitle"
            data-account="{ws.esc(user_id or 'guest')}">
        <form method="dialog" class="pulse-appearance-head" data-no-scroll-restore="true">
            <div class="pulse-appearance-heading">
                <span class="pulse-appearance-mark" aria-hidden="true">P</span>
                <h2 id="pulseAppearanceTitle">Persönliche Einstellungen</h2>
            </div>
            <button type="submit" class="pulse-icon-btn" aria-label="Einstellungen schließen" autofocus>✕</button>
        </form>
        <div class="pulse-appearance-scroll">
            <div class="pulse-appearance-body">
                <nav class="pulse-appearance-nav" aria-label="Einstellungsbereiche">
                    <a href="#pulseAppearance-presets">Pulse Original</a>
                    <a href="#pulseAppearance-design">Design</a>
                    <a href="#pulseAppearance-colors">Eigene Farben</a>
                    <a href="#pulseAppearance-surfaces">Flächen</a>
                    <a href="#pulseAppearance-layout">Layout</a>
                    <a href="#pulseAppearance-effects">Zeiger und Effekte</a>
                    <a href="#pulseAppearance-home">Startseite</a>
                </nav>
                <aside class="pulse-appearance-preview" aria-labelledby="pulseAppearancePreviewTitle">
                    <div class="pulse-appearance-preview-head">
                        <h3 id="pulseAppearancePreviewTitle">Live-Vorschau</h3>
                        <div class="pulse-appearance-switch" role="group" aria-label="Design vergleichen">
                            <button type="button" data-appearance-view="before" aria-pressed="false">Vorher</button>
                            <button type="button" data-appearance-view="current" aria-pressed="true">Aktuell</button>
                        </div>
                    </div>
                    <div class="pulse-appearance-demo" data-appearance-demo aria-hidden="true">
                        <div class="pulse-demo-bar"><strong>P</strong> Pulse TeamOS <span>Mein Pulse</span></div>
                        <div class="pulse-demo-shell">
                            <div class="pulse-demo-nav"><b>Übersicht</b><span>Inbox</span><span>Team</span></div>
                            <div class="pulse-demo-content">
                                <div class="pulse-demo-hero"><span>Mein Pulse</span><strong>Willkommen zurück</strong></div>
                                <div class="pulse-demo-cards">
                                    <div><span>Wochenziel</span><strong>4 von 5 h</strong><i></i></div>
                                    <div><span>Inbox</span><strong>3 offen</strong></div>
                                </div>
                            </div>
                        </div>
                        <span class="pulse-demo-effect">✦</span>
                        <span class="pulse-demo-cursor">↖</span>
                    </div>
                    <p class="pulse-appearance-preview-detail" data-appearance-preview-detail></p>
                </aside>
                <div class="pulse-appearance-controls">
                    <label class="pulse-appearance-search">Einstellungen suchen
                        <input class="pulse-input" type="search" data-appearance-search placeholder="z. B. Akzentfarbe">
                    </label>
                    <p class="pulse-appearance-note">Änderungen werden in diesem Browser für dein Konto gespeichert.</p>
                    <p role="status" data-appearance-status></p>
                    <p data-appearance-no-results hidden>Keine passenden Einstellungen gefunden.</p>
                    <section id="pulseAppearance-presets" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Pulse Original</h3>
                        <button type="button" class="pulse-btn ghost" data-appearance-reset>Design zurücksetzen</button>
                        <div class="pulse-appearance-template-row" data-appearance-saved-template hidden>
                            <label>Eigene Vorlagen
                                <select class="pulse-input" data-appearance-templates>
                                    <option value="">Vorlage auswählen</option>
                                </select>
                            </label>
                            <button type="button" class="pulse-btn ghost" data-appearance-template-delete disabled>Löschen</button>
                        </div>
                        <form class="pulse-appearance-template-row" data-appearance-template-form data-no-scroll-restore="true">
                            <label>Name für die aktuelle Auswahl
                                <input class="pulse-input" name="templateName" maxlength="40" required placeholder="z. B. Dunkel und kompakt">
                            </label>
                            <button type="submit" class="pulse-btn ghost">Vorlage speichern</button>
                        </form>
                    </section>
                    <section id="pulseAppearance-design" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Design</h3>
                        <div class="pulse-appearance-grid">
                            <label>Helligkeit<select class="pulse-input" name="theme">
                                <option value="dark">Dunkel</option><option value="light">Hell</option>
                                <option value="system">Systemeinstellung</option>
                            </select></label>
                            <label>Akzentfarbe<select class="pulse-input" name="accent">
                                <option value="pulse">Pulse-Rot</option><option value="ocean">Ozeanblau</option>
                                <option value="forest">Waldgrün</option><option value="violet">Violett</option><option value="ink">Schwarz</option>
                            </select></label>
                            <label>Schriftstil<select class="pulse-input" name="type">
                                <option value="sans">Serifenlos</option><option value="serif">Serif</option>
                                <option value="mono">Monospace</option>
                            </select></label>
                            <label>Hintergrund<select class="pulse-input" name="backdrop">
                                <option value="standard">Pulse Original</option><option value="plain">Einfarbig</option>
                                <option value="grid">Feines Raster</option><option value="glow">Farbverlauf</option>
                            </select></label>
                        </div>
                        <button type="button" class="pulse-btn ghost" data-appearance-reset-section>Farben und Schrift zurücksetzen</button>
                    </section>
                    <section id="pulseAppearance-colors" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Eigene Farben</h3>
                        <p id="pulseColorHelp">Wähle eine Farbe oder gib einen Hex-Code ein, zum Beispiel #36C7A4. Leere Felder folgen deinem gewählten Design.</p>
                        <div class="pulse-appearance-grid">{color_fields}</div>
                        <button type="button" class="pulse-btn ghost" data-appearance-reset-colors>Eigene Farben zurücksetzen</button>
                    </section>
                    <section id="pulseAppearance-surfaces" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Flächen</h3>
                        <div class="pulse-appearance-grid">
                            <label>Kartenfläche<select class="pulse-input" name="cardSurface">
                                <option value="standard">Original</option><option value="solid">Matt</option><option value="glass">Glas</option>
                            </select></label>
                            <label>Fläche der Seitenleiste<select class="pulse-input" name="sidebarSurface">
                                <option value="standard">Original</option><option value="solid">Matt</option><option value="glass">Glas</option>
                            </select></label>
                            <label>Fläche der Kopfzeile<select class="pulse-input" name="headerSurface">
                                <option value="standard">Original</option><option value="solid">Matt</option><option value="glass">Glas</option>
                            </select></label>
                            <label>Seitenbanner<select class="pulse-input" name="bannerSurface">
                                <option value="standard">Original</option><option value="solid">Matt</option>
                            </select></label>
                        </div>
                        <button type="button" class="pulse-btn ghost" data-appearance-reset-section>Flächen zurücksetzen</button>
                    </section>
                    <section id="pulseAppearance-layout" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Layout</h3>
                        <div class="pulse-appearance-grid">
                            <label>Kartenstil<select class="pulse-input" name="cards">
                                <option value="classic">Abgerundet</option><option value="flat">Geradlinig</option>
                            </select></label>
                            <label>Seitenbreite<select class="pulse-input" name="width">
                                <option value="standard">Standard</option><option value="focused">Zentriert</option>
                                <option value="wide">Gesamte Breite</option>
                            </select></label>
                            <label>Abstände<select class="pulse-input" name="density">
                                <option value="standard">Normal</option><option value="compact">Kompakt</option>
                            </select></label>
                            <label>Navigation<select class="pulse-input" name="navigation">
                                <option value="standard">Pulse Original</option><option value="lined">Mit Trennlinien</option>
                                <option value="soft">Weich abgesetzt</option>
                            </select></label>
                            <label>Kopfzeile<select class="pulse-input" name="header">
                                <option value="sticky">Beim Scrollen sichtbar</option><option value="static">Scrollt mit</option>
                            </select></label>
                            <label>Seitenleiste am Desktop<select class="pulse-input" name="sidebar">
                                <option value="left">Links</option><option value="right">Rechts</option>
                            </select></label>
                        </div>
                        <button type="button" class="pulse-btn ghost" data-appearance-reset-section>Layout zurücksetzen</button>
                    </section>
                    <section id="pulseAppearance-effects" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Zeiger und Effekte</h3>
                        <div class="pulse-appearance-grid">
                            <label>Mauszeiger<select class="pulse-input" name="cursor">
                                <option value="system">Normaler Mauszeiger</option><option value="ring">Pulse-Ring</option>
                                <option value="dot">Pulse-Punkt</option>
                            </select></label>
                            <label>Animationen<select class="pulse-input" name="motion">
                                <option value="on">An</option><option value="off">Aus</option>
                            </select></label>
                            <label>Hintergrundpartikel<select class="pulse-input" name="particles">
                                <option value="on">An</option><option value="off">Aus</option>
                            </select></label>
                        </div>
                        <label class="pulse-appearance-effects">
                            <input type="checkbox" name="effects" checked> Schneeflocken und Konfetti anzeigen
                        </label>
                        <p>Animationen berücksichtigen die Bewegungseinstellung deines Geräts.</p>
                        <button type="button" class="pulse-btn ghost" data-appearance-reset-section>Zeiger und Effekte zurücksetzen</button>
                    </section>
                    <section id="pulseAppearance-home" class="pulse-appearance-section" data-appearance-section tabindex="-1">
                        <h3>Startseite</h3>
                        <a class="pulse-btn ghost" href="/me/layouts">Startseiten-Module anordnen</a>
                    </section>
                </div>
            </div>
        </div>
    </dialog>"""


def get_head_html(title: str):
    extra = ws._shell_hooks.get("head_extra")
    return ws._base_head_html(title) + (extra(title) if extra is not None else "")


def _base_head_html(title: str):
    return (
        '<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        '<meta name="color-scheme" content="light dark">\n'
        '<style>:focus-visible{outline:3px solid #6366f1!important;outline-offset:3px}'
        '@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important;'
        'animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important}}'
        '</style>\n'
        f"<title>{ws.esc(title)}</title>\n" + HEAD_SCRIPT + APPEARANCE_ASSETS + ws.pulse_public_site.SEASONAL_ASSETS
    )


def get_sidebar_html(guild_name, current_page="dashboard", current_user=None, perms=None):
    renderer = ws._shell_hooks.get("sidebar")
    if renderer is not None:
        return renderer(guild_name, current_page, current_user, perms) + _appearance_dialog((current_user or {}).get("id"))
    perms = perms or {}
    user_name = ws.esc(current_user.get("global_name", "Team Mitglied")) if current_user else "Gast"
    avatar_id = current_user.get("avatar") if current_user else None
    user_id = current_user.get("id") if current_user else None
    avatar_url = (f"https://cdn.discordapp.com/avatars/{ws.esc(user_id)}/{ws.esc(avatar_id)}.png"
                  if avatar_id and user_id else "https://cdn.discordapp.com/embed/avatars/0.png")
    try:
        unread = ws.pulse_db.unread_count(user_id) if user_id else 0
    except Exception:
        unread = 0

    inbox_label = "Pulse Inbox" + (f" <span class='ml-auto text-[9px] rounded-full bg-rose-500 text-white px-1.5 py-0.5'>{unread}</span>" if unread else "")
    main_items = [
        ("dashboard", "/dashboard", "🛡️", "Moderatoren-Panel"),
        ("melonly", "/melonly", "🎮", "Melonly"),
        ("team", "/team", "👥", "Teamliste"),
        ("inbox", "/pulse-inbox", "📥", inbox_label),
        ("tasks", "/tasks", "📋", "Aufgaben"),
        ("tickets", "/tickets", "🎫", "Tickets"),
        ("meetings", "/meetings", "🎙️", "Teambesprechung"),
        ("meeting_history", "/meetings-history", "🗂️", "Meeting-Historie"),
        ("calendar", "/calendar", "🗓️", "Team-Kalender"),
        ("loa", "/loa", "🌴", "Abmeldungen (LOA)"),
        ("apps", "/applications", "📝", "Bewerbungen"),
        *([("factions", "/factions", "⚑", "Fraktionsverwaltung")] if perms.get("can_manage_factions") else []),
        ("wiki", "/wiki", "📚", "Team-Wiki"),
        ("training", "/training", "🎓", "Schulungen"),
        ("achievements", "/achievements", "🏅", "Achievements"),
        ("stats", "/stats", "📊", "Statistiken"),
    ]
    admin_items = [
        ("backups", "/backups", "💾", "Server Backups"),
        ("system", "/system", "🩺", "Systemstatus"),
        ("setup", "/setup", "🧭", "Einrichtungsassistent"),
        ("security", "/admin/security", "🛡️", "AutoMod & Anti-Nuke"),
        ("search", "/search", "🔎", "Globale Suche"),
        ("settings", "/settings", "⚙️", "Rechte & Audit-Log"),
        ("live-console", "/admin/live-console", "🖥️", "Live-Konsole"),
    ] if perms.get("is_admin") else [("search", "/search", "🔎", "Globale Suche")]

    def link(key, href, icon, label):
        cls = ("bg-indigo-600/10 text-indigo-600 dark:text-indigo-400 font-semibold border border-indigo-500/20 shadow-sm"
               if current_page == key else
               "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/50 hover:text-slate-900 dark:hover:text-slate-200")
        return (f'<a href="{href}" class="flex items-center gap-2.5 px-3 py-2.5 rounded-xl {cls} transition">'
                f'{icon} <span>{label}</span></a>')

    nav = '<div class="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wider px-2 mb-2">Hauptmenü</div>'
    nav += "".join(link(*i) for i in main_items)
    if admin_items:
        nav += '<div class="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wider px-2 mt-5 mb-2">Verwaltung</div>'
        nav += "".join(link(*i) for i in admin_items)

    return f"""
    <button onclick="toggleSidebar()" aria-label="Menü" aria-controls="sidebar" aria-expanded="false" class="md:hidden fixed top-3 left-3 z-50 w-10 h-10 rounded-xl bg-white dark:bg-[#141824] border border-slate-200 dark:border-slate-700 shadow text-lg">☰</button>
    <div id="sidebarBackdrop" onclick="toggleSidebar()" class="hidden fixed inset-0 bg-black/50 z-30 md:hidden"></div>
    <aside id="sidebar" aria-label="Hauptnavigation" class="hidden md:flex fixed md:sticky top-0 left-0 z-40 h-screen w-64 overflow-y-auto bg-white dark:bg-[#141824] border-r border-slate-200 dark:border-slate-800/80 flex-col justify-between p-4 shrink-0 transition-colors duration-200">
        <div class="space-y-6">
            <div class="flex items-center gap-3 px-2">
                <div class="w-9 h-9 rounded-xl bg-indigo-600 flex items-center justify-center font-bold text-white shadow-md shadow-indigo-600/20">B</div>
                <div>
                    <h2 class="font-bold text-slate-900 dark:text-white leading-none">{ws.esc(guild_name)}</h2>
                    <span class="text-[10px] text-slate-500 dark:text-slate-400 font-mono">Pulse v7 TeamOS</span>
                </div>
            </div>
            <div class="bg-slate-100 dark:bg-[#0b0e14] border border-slate-200 dark:border-slate-800 rounded-xl p-2.5 flex items-center gap-2 shadow-inner">
                <span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                <span class="text-xs font-semibold text-slate-700 dark:text-slate-200 truncate">{ws.esc(guild_name)}</span>
            </div>
            <nav class="space-y-1 text-xs">{nav}</nav>
        </div>
        <div class="border-t border-slate-200 dark:border-slate-800/80 pt-4 px-1 space-y-3 mt-6">
            <button type="button" data-appearance-open aria-haspopup="dialog" class="pulse-btn ghost w-full">Persönliche Einstellungen</button>
            <div class="flex items-center justify-between pt-1">
                <div class="flex items-center gap-2.5 truncate">
                    <img src="{avatar_url}" alt="" class="w-7 h-7 rounded-full border border-slate-200 dark:border-slate-700 object-cover">
                    <span class="text-xs font-medium text-slate-700 dark:text-slate-300 truncate">{user_name}</span>
                </div>
                <a href="/logout" class="text-xs text-slate-400 hover:text-rose-500 dark:hover:text-rose-400 transition font-medium">↤ Abmelden</a>
            </div>
        </div>
    </aside>
    """ + _appearance_dialog(user_id)


def render_page(title: str, ctx, page: str, body: str, extra_head: str = "") -> str:
    """Gemeinsamer Seitenrahmen (vorher in jeder Route kopiert) inkl. Toast-Meldung."""
    body_hook = ws.shell_hook("body_extra")
    if body_hook is not None:
        body = body_hook() + body
    toast = ""
    if getattr(ctx, "msg", ""):
        color = BADGE_OK if ctx.msg_ok else BADGE_BAD
        icon = "✅" if ctx.msg_ok else "⚠️"
        # U-04: the message sticks to the top of the viewport (forms scroll back to their position after
        # submitting) and errors stay until closed instead of vanishing after 6 seconds.
        auto_close = 'setTimeout(()=>{const t=document.getElementById("toast"); if(t) t.remove();}, 6000);' if ctx.msg_ok else ""
        toast = (f'<div id="toast" role="{"status" if ctx.msg_ok else "alert"}" class="pulse-toast mb-5 rounded-xl shadow-lg">'
                 f'<div class="border {color} rounded-xl px-4 py-3 text-xs font-semibold flex items-center justify-between gap-3">'
                 f'<span>{icon} {ws.esc(ctx.msg)}</span>'
                 f'<button onclick="document.getElementById(\'toast\').remove()" class="opacity-60 hover:opacity-100" aria-label="Meldung schließen">✕</button></div></div>'
                 f'<script>{auto_close}history.replaceState(null,"",location.pathname+location.hash);</script>')
    return f"""<!DOCTYPE html>
    <html lang="de">
    <head>{ws.get_head_html(f"{title} - {ctx.guild_name}")}{extra_head}</head>
    <body class="bg-slate-50 dark:bg-[#0b0e14] text-slate-800 dark:text-slate-200 font-sans min-h-screen flex transition-colors duration-200">
        <a href="#main-content" class="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-xl focus:bg-white focus:px-4 focus:py-3 focus:text-indigo-700 focus:shadow-lg">Zum Hauptinhalt springen</a>
        {ws.get_sidebar_html(ctx.guild_name, page, ctx.user, ctx.perms)}
        <main id="main-content" tabindex="-1" class="flex-1 min-w-0 p-4 pt-16 md:p-8 md:pt-8">
            {toast}
            <div class="pulse-shell" data-pulse-season-host></div>
            {body}
        </main>
    </body>
    </html>"""


def time_tag(value) -> str:
    """U-09: a time shown as "vor 5 Min." in the browser, with the exact Berlin time as tooltip/fallback."""
    parsed = ws.parse_timestamp(value)
    if parsed is None:
        return ws.esc(str(value or "–"))
    exact = ws.display(parsed)
    return f'<time datetime="{ws.esc(parsed.isoformat())}" data-relative title="{ws.esc(exact)}">{ws.esc(exact)}</time>'


def empty_state(text: str, icon: str = "📭") -> str:
    """U-09: one look for "nothing here yet" across pages."""
    return f'<div class="pulse-empty-state" role="status"><span class="icon" aria-hidden="true">{icon}</span><span>{ws.esc(text)}</span></div>'


def simple_page(icon: str, title: str, message: str, links: str = "") -> str:
    return f"""<!DOCTYPE html>
    <html lang="de"><head>{ws.get_head_html(title)}</head>
    <body class="bg-slate-50 dark:bg-[#0b0e14] text-slate-900 dark:text-white min-h-screen flex items-center justify-center p-4 font-sans">
        <div class="{CARD} p-8 max-w-md w-full text-center space-y-4">
            <div class="text-4xl">{icon}</div>
            <h1 class="text-lg font-bold">{ws.esc(title)}</h1>
            <p class="text-xs text-slate-500 dark:text-slate-400">{ws.esc(message)}</p>
            <div class="flex justify-center gap-3 text-xs pt-2">{links}</div>
        </div>
    </body></html>"""


@ws.app.exception_handler(ws.StarletteHTTPException)
async def http_exception_handler(request: ws.Request, exc: ws.StarletteHTTPException):
    if exc.status_code in (301, 302, 303, 307) and exc.headers and "Location" in exc.headers:
        return ws.RedirectResponse(url=exc.headers["Location"], status_code=303)
    icons = {400: "⚠️", 403: "🔒", 404: "🔍", 503: "⏳"}
    if exc.status_code in icons:
        links = ('<a href="/dashboard" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Zum Dashboard</a>'
                 '<a href="/logout" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">Abmelden</a>')
        return ws.HTMLResponse(ws.simple_page(icons[exc.status_code], f"Fehler {exc.status_code}", str(exc.detail), links),
                            status_code=exc.status_code)
    return ws.JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@ws.app.exception_handler(Exception)
async def unexpected_error_handler(request: ws.Request, exc: Exception):
    """P-11: friendly page with an error ID instead of "Internal Server Error"; the traceback goes to the log only."""
    import traceback as _traceback
    error_id = ws.secrets.token_hex(3).upper()
    print(f"❌ Dashboard-Fehler [Fehler-ID {error_id}] {request.method} {request.url.path}: {type(exc).__name__}: {exc}")
    import pulse_logging
    pulse_logging.report_error(f"web.{request.method} {request.url.path}", f"{type(exc).__name__}: {exc}", error_id)
    _traceback.print_exception(type(exc), exc, exc.__traceback__)
    wants_json = request.url.path.startswith(("/api/", "/ultimate/api/", "/suite/api/")) or \
        "application/json" in request.headers.get("accept", "")
    if wants_json:
        return ws.JSONResponse({"detail": "Interner Fehler", "error_id": error_id}, status_code=500)
    links = ('<a href="/dashboard" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Zum Dashboard</a>'
             '<a href="javascript:history.back()" class="px-4 py-2 rounded-xl bg-slate-100 dark:bg-slate-800">Zurück</a>')
    return ws.HTMLResponse(ws.simple_page("⚠️", "Da ist etwas schiefgelaufen",
                                    f"Ein unerwarteter Fehler ist aufgetreten. Fehler-ID {error_id} – das Team findet sie im Log. "
                                    "Deine letzte Aktion wurde eventuell nicht ausgeführt.", links), status_code=500)


@ws.app.exception_handler(ws.JsonWriteBlocked)
async def json_write_blocked_handler(request: ws.Request, exc: ws.JsonWriteBlocked):
    links = '<a href="/system" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Systemstatus</a>'
    return ws.HTMLResponse(ws.simple_page("🛑", "Änderung nicht gespeichert",
                                    f"{exc}. Die Änderung wurde nicht gespeichert, damit keine Daten verloren gehen. "
                                    "Bitte die Datei reparieren oder aus einem Backup wiederherstellen.", links),
                        status_code=503)


# =============================================================
# API-ROUTE: ROBLOX LIVE USER LOOKUP (nur eingeloggt, mit Cache)
# =============================================================
# Small bounded LRU cache: both expiry and size are enforced so a stream of
# unique Roblox usernames cannot grow process memory without limit.
_ROBLOX_CACHE_TTL_SECONDS = 300
_ROBLOX_CACHE_MAX_ENTRIES = 300
_roblox_cache: ws.OrderedDict[str, tuple[float, dict]] = ws.OrderedDict()


def _prune_roblox_cache(now: float | None = None) -> None:
    now = ws.time.time() if now is None else now
    expired = [
        key for key, (created_at, _value) in _roblox_cache.items()
        if now - created_at >= _ROBLOX_CACHE_TTL_SECONDS
    ]
    for key in expired:
        _roblox_cache.pop(key, None)
    while len(_roblox_cache) > _ROBLOX_CACHE_MAX_ENTRIES:
        _roblox_cache.popitem(last=False)


def _roblox_http_client() -> ws.httpx.AsyncClient:
    """Reuse a low-concurrency HTTP pool instead of opening a client per lookup."""
    client = getattr(ws.app.state, "roblox_http_client", None)
    if client is None or client.is_closed:
        client = ws.httpx.AsyncClient(
            timeout=ws.httpx.Timeout(5.0, connect=3.0),
            limits=ws.httpx.Limits(
                max_connections=4,
                max_keepalive_connections=2,
                keepalive_expiry=15.0,
            ),
        )
        ws.app.state.roblox_http_client = client
    return client


@router.get("/api/roblox-user")
async def roblox_user_lookup(request: ws.Request, username: str, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    if not ws.can_access_melonly(ctx):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für Melonly.")
    user = ctx.user
    client_key = f"roblox-lookup:{user.get('id')}:{request.client.host if request.client else 'unknown'}"
    if ws.rate_limited(client_key, limit=60, window=60):
        return ws.JSONResponse({"success": False, "message": "Zu viele Roblox-Abfragen. Bitte kurz warten."}, status_code=429)
    name = (username or "").strip()
    if not ws.re.fullmatch(r"[A-Za-z0-9_]{3,20}", name):
        return ws.JSONResponse({"success": False, "message": "Ungültiger Roblox-Name (3-20 Zeichen, A-Z, 0-9, _)"})

    cache_key = name.lower()
    cached = _roblox_cache.get(cache_key)
    now = ws.time.time()
    if cached and now - cached[0] < _ROBLOX_CACHE_TTL_SECONDS:
        _roblox_cache.move_to_end(cache_key)
        info = dict(cached[1])
    else:
        if cached:
            _roblox_cache.pop(cache_key, None)
        client = ws._roblox_http_client()
        try:
            res = await client.post(
                "https://users.roblox.com/v1/usernames/users",
                json={"usernames": [name], "excludeBannedUsers": False}, timeout=5.0)
            res.raise_for_status()
            data = res.json()
            if not data.get("data"):
                return ws.JSONResponse({"success": False, "message": "Nutzer auf Roblox nicht gefunden"})
            u = data["data"][0]
            avatar_url = "https://www.roblox.com/headshot-thumbnail/image"
            try:
                thumb = await client.get(
                    f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={u['id']}&size=150x150&format=Png&isCircular=true",
                    timeout=5.0)
                thumb.raise_for_status()
                td = thumb.json()
                if td.get("data"):
                    avatar_url = td["data"][0].get("imageUrl", avatar_url)
            except Exception:
                pass
            info = {"success": True, "id": str(u["id"]), "username": u["name"],
                    "displayName": u.get("displayName", u["name"]), "avatarUrl": avatar_url}
            _roblox_cache[cache_key] = (ws.time.time(), info)
            _roblox_cache.move_to_end(cache_key)
            ws._prune_roblox_cache()
        except Exception:
            return ws.JSONResponse({"success": False, "message": "Roblox ist gerade nicht erreichbar"})

    # Vorstrafen-Hinweis aus dem aktiven Melonly-Repository.
    previous = ws.get_melonly_repository().roblox_user_history(info["id"], info["username"])
    counts = {}
    for l in previous:
        counts[l.get("type", "Log")] = counts.get(l.get("type", "Log"), 0) + 1
    info["previous_total"] = len(previous)
    info["previous_summary"] = ", ".join(f"{v}x {k}" for k, v in counts.items())
    return ws.JSONResponse(info)


# =============================================================
# API: ROBLOX SUCHVORSCHLÄGE FÜR MELOONLY
# =============================================================
@router.get("/api/roblox-search")
async def roblox_search(request: ws.Request, query: str, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    if not ws.can_access_melonly(ctx):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für Melonly.")
    user = ctx.user
    client_key = f"roblox-search:{user.get('id')}:{request.client.host if request.client else 'unknown'}"
    if ws.rate_limited(client_key, limit=120, window=60):
        return ws.JSONResponse({"success": False, "users": [], "message": "Zu viele Roblox-Suchanfragen. Bitte kurz warten."}, status_code=429)
    clean = (query or "").strip().lstrip("@")
    if not ws.re.fullmatch(r"[A-Za-z0-9_]{2,20}", clean):
        return ws.JSONResponse({"success": True, "users": []})

    # Lokale Einträge fangen Roblox-Ausfälle ab; fuzzy Treffer helfen auch bei Tippfehlern.
    users_map = {}
    query_lower = clean.lower()
    for entry in ws.get_melonly_repository().roblox_suggestions(5000):
        saved_name = str(entry.get("target_user") or "").strip()
        saved_id = str(entry.get("roblox_id") or "")
        if not saved_name:
            continue
        if query_lower not in saved_name.lower() and ws.roblox_similarity_score(clean, saved_name) < 0.42:
            continue
        users_map.setdefault(saved_name.lower(), {
            "id": saved_id,
            "name": saved_name,
            "displayName": saved_name,
        })

    try:
        client = ws._roblox_http_client()
        res = await client.get(
            "https://users.roblox.com/v1/users/search",
            params={"keyword": clean, "limit": 8},
            timeout=5.0,
        )
        res.raise_for_status()
        data = res.json()
        for u in data.get("data", [])[:8]:
            name = str(u.get("name") or "")
            if not name:
                continue
            users_map[name.lower()] = {
                "id": str(u.get("id", "")),
                "name": name,
                "displayName": str(u.get("displayName") or name),
            }
    except Exception:
        # Bereits protokollierte ähnliche Namen werden bei Roblox-Ausfällen weiterhin angezeigt.
        pass

    ranked_users = ws.rank_roblox_candidates(clean, list(users_map.values()), limit=8)
    return ws.JSONResponse({
        "success": True,
        "users": ranked_users,
        "best_match": ranked_users[0] if ranked_users else None,
    })


# =============================================================
# ADMINISTRATOR: SICHERE LIVE-KONSOLE
# =============================================================
# Intentionally no shell/eval/subprocess execution here. Commands are allowlisted.
from collections import deque as _console_deque
import logging as _console_logging

_CONSOLE_LOG_LIMIT = 250
_console_log_buffer = _console_deque(maxlen=_CONSOLE_LOG_LIMIT)
_console_log_lock = ws.threading.Lock()
_console_handler_installed = False
_CONSOLE_COMMANDS = {"help", "status", "health", "version", "logs", "sync"}


class _PulseConsoleLogHandler(_console_logging.Handler):
    def emit(self, record):
        try:
            item = {
                "time": ws.datetime.fromtimestamp(record.created).astimezone().strftime("%H:%M:%S"),
                "level": record.levelname,
                "logger": record.name[:80],
                "message": self.format(record)[:1200],
            }
            with _console_log_lock:
                _console_log_buffer.append(item)
        except Exception:
            pass


def _ensure_console_log_handler():
    global _console_handler_installed
    if _console_handler_installed:
        return
    with _console_log_lock:
        if _console_handler_installed:
            return
        handler = _PulseConsoleLogHandler()
        handler.setLevel(_console_logging.INFO)
        handler.setFormatter(_console_logging.Formatter("%(message)s"))
        _console_logging.getLogger().addHandler(handler)
        _console_handler_installed = True


def _console_logs(limit=100):
    ws._ensure_console_log_handler()
    with _console_log_lock:
        return list(_console_log_buffer)[-max(1, min(int(limit), _CONSOLE_LOG_LIMIT)):]


def _console_result(command, ctx, bot=None):
    bot = bot or getattr(ctx, "bot", None)
    if command == "help":
        return "Erlaubte Befehle: help, status, health, version, logs, sync"
    if command == "version":
        return f"Pulse TeamOS {ws.PULSE_VERSION}"
    if command in {"status", "health"}:
        bot = getattr(ctx, "bot", None)
        ready = bool(bot and bot.is_ready())
        guild = bot.get_guild(ws.GUILD_ID) if bot else None
        try:
            with ws.pulse_db.connect() as db:
                db.execute("SELECT 1")
            db_ok = True
        except Exception:
            db_ok = False
        return (
            f"Version: {ws.PULSE_VERSION}\nBot bereit: {ready}\n"
            f"Discord-Server verfügbar: {bool(guild)}\n"
            f"Datenbank erreichbar: {db_ok}\n"
            f"Mitglieder im Cache: {len(guild.members) if guild else 0}"
        )
    return "Befehl kann hier nicht direkt ausgeführt werden."


@router.get("/admin/live-console", response_class=ws.HTMLResponse)
async def admin_live_console(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    ws._ensure_console_log_handler()
    logs = ws._console_logs(80)
    rows = "".join(
        '<div class="border-b border-slate-800/70 py-1.5">'
        f'<span class="text-slate-500">{ws.esc(item["time"])}</span> '
        f'<span class="text-indigo-300">{ws.esc(item["level"])}</span> '
        f'<span class="text-slate-400">{ws.esc(item["logger"])}</span> '
        f'<span>{ws.esc(item["message"])}</span></div>'
        for item in logs
    ) or '<div class="text-slate-400 p-4">Noch keine Python-Logmeldungen seit Aktivierung der Konsole.</div>'
    body = f"""
    <div class="max-w-6xl mx-auto space-y-6">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div><div class="text-xs uppercase tracking-widest text-indigo-400 font-bold">Administrator · Systemzugriff</div>
        <h1 class="text-3xl font-black mt-2">🖥️ Live-Konsole</h1>
        <p class="text-slate-500 mt-2">Live-Anwendungslogs und sichere Diagnosebefehle für Pulse.</p></div>
        <span class="px-3 py-2 rounded-xl bg-emerald-500/10 text-emerald-400 text-sm">● Admin-Zugriff aktiv</span>
      </div>
      <div class="grid md:grid-cols-3 gap-3">
        <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-4"><div class="text-sm text-slate-500">Version</div><div class="text-xl font-bold mt-1">{ws.esc(ws.PULSE_VERSION)}</div></div>
        <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-4"><div class="text-sm text-slate-500">Logpuffer</div><div class="text-xl font-bold mt-1">{len(logs)} / {_CONSOLE_LOG_LIMIT}</div></div>
        <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-4"><div class="text-sm text-slate-500">Befehle</div><div class="text-xl font-bold mt-1">6 freigegebene</div></div>
      </div>
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
        <h2 class="text-lg font-bold">Befehl ausführen</h2>
        <p class="text-sm text-slate-500">Erlaubt: <code>help</code>, <code>status</code>, <code>health</code>, <code>version</code>, <code>logs</code>, <code>sync</code>. Keine beliebigen Linux-/Shell-Befehle.</p>
        <form method="post" action="/admin/live-console/command" class="flex flex-col sm:flex-row gap-3">
          <input name="command" maxlength="40" required autocomplete="off" placeholder="z. B. status"
            class="flex-1 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-4 py-3 font-mono">
          <button class="rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold px-5 py-3">Ausführen</button>
        </form>
        <div class="text-xs text-slate-500">Jeder Befehl wird protokolliert. Synchronisieren ist auf höchstens einmal je 10 Minuten begrenzt.</div>
      </div>
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div class="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <h2 class="font-bold">Anwendungslogs</h2>
          <div class="flex gap-2"><button type="button" onclick="refreshConsole()" class="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm">Jetzt aktualisieren</button>
          <label class="flex items-center gap-2 text-sm"><input id="autoRefresh" type="checkbox" checked> Auto-Refresh</label></div>
        </div>
        <div id="consoleLogs" class="bg-slate-950 text-slate-200 p-4 font-mono text-xs leading-5 max-h-[520px] overflow-auto">{rows}</div>
      </div>
      <div class="text-xs text-slate-500">Hinweis: Die Webkonsole zeigt Python-Anwendungslogs ab Aktivierung. Für vollständige Docker-Startlogs weiterhin die Serverkonsole verwenden.</div>
    </div>
    <script>
    async function refreshConsole() {{
      try {{
        const r = await fetch('/admin/live-console/logs', {{credentials:'same-origin',cache:'no-store'}});
        if (!r.ok) return;
        const data = await r.json();
        const root = document.getElementById('consoleLogs');
        root.replaceChildren();
        for (const item of data.logs || []) {{
          const row = document.createElement('div');
          row.className = 'border-b border-slate-800/70 py-1.5';
          for (const [value, cls] of [[item.time,'text-slate-500'],[item.level,'text-indigo-300'],[item.logger,'text-slate-400'],[item.message,'']]) {{
            const span = document.createElement('span'); span.className = cls; span.textContent = value || '';
            row.appendChild(span); row.appendChild(document.createTextNode(' '));
          }}
          root.appendChild(row);
        }}
        root.scrollTop = root.scrollHeight;
      }} catch (_) {{}}
    }}
    setInterval(() => {{ if (document.getElementById('autoRefresh')?.checked) refreshConsole(); }}, 3000);
    </script>
    """
    return ws.HTMLResponse(ws.render_page("Live-Konsole", ctx, "live-console", body))


@router.get("/admin/live-console/logs")
async def admin_live_console_logs(request: ws.Request, user_session: str = ws.Cookie(None)):
    ws.auth(request, user_session, perm=None, admin=True)
    return ws.JSONResponse({"logs": ws._console_logs(150), "limit": _CONSOLE_LOG_LIMIT})


@router.post("/admin/live-console/command", response_class=ws.HTMLResponse)
async def admin_live_console_command(
    request: ws.Request, command: str = ws.Form(...), user_session: str = ws.Cookie(None)
):
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    normalized = str(command or "").strip().lower()
    if len(normalized) > 40 or normalized not in _CONSOLE_COMMANDS:
        ws.log_audit(ctx.user.get("global_name", "Administrator"), ctx.user["id"],
                  "Live-Konsole: abgelehnt", f"Nicht erlaubter Befehl: {normalized[:40]!r}")
        raise ws.HTTPException(status_code=400, detail="Befehl nicht erlaubt. Nutze help für die Befehlsliste.")
    if ws.rate_limited(f"live-console:{ctx.user['id']}", limit=30, window=60):
        raise ws.HTTPException(status_code=429, detail="Zu viele Konsolenbefehle. Bitte kurz warten.")
    result = ""
    ok = True
    if normalized == "logs":
        result = "\n".join(
            f'[{item["time"]}] {item["level"]} {item["logger"]}: {item["message"]}'
            for item in ws._console_logs(50)
        ) or "Noch keine Anwendungslogs vorhanden."
    elif normalized == "sync":
        if ws.rate_limited(f"live-console-sync:{ctx.user['id']}", limit=1, window=600):
            result, ok = "Synchronisierung wurde aus Sicherheitsgründen auf einmal je 10 Minuten begrenzt.", False
        else:
            bot = getattr(request.app.state, "bot", None)
            if not bot or not bot.is_ready():
                result, ok = "Bot ist nicht bereit; Synchronisierung nicht ausgeführt.", False
            else:
                try:
                    synced = await bot.tree.sync(guild=ws.discord.Object(id=ws.GUILD_ID))
                    result = f"Discord-Befehle synchronisiert: {len(synced)}"
                except Exception as exc:
                    ws.pulse_logging.report_error("live-console", f"Discord-Befehle synchronisieren: {type(exc).__name__}: {str(exc)[:240]}")
                    result, ok = f"Synchronisierung fehlgeschlagen ({type(exc).__name__}). Details: Befehl „logs“.", False
    else:
        result = ws._console_result(normalized, ctx, getattr(request.app.state, "bot", None))
    ws.log_audit(ctx.user.get("global_name", "Administrator"), ctx.user["id"],
              "Live-Konsole: " + normalized, result[:1000])
    escaped = ws.esc(result)
    status_class = "text-emerald-500" if ok else "text-amber-500"
    body = f"""
    <div class="max-w-5xl mx-auto space-y-5">
      <a href="/admin/live-console" class="text-indigo-500 hover:underline">← Zurück zur Live-Konsole</a>
      <h1 class="text-3xl font-black">Konsolenausgabe</h1>
      <div class="rounded-2xl border border-slate-200 dark:border-slate-800 p-5">
        <div class="text-sm text-slate-500 mb-2">Befehl: <code>{ws.esc(normalized)}</code></div>
        <pre class="whitespace-pre-wrap break-words bg-slate-950 text-slate-100 rounded-xl p-4 overflow-auto">{escaped}</pre>
        <div class="mt-3 font-semibold {status_class}">{"Erfolgreich" if ok else "Nicht erfolgreich"}</div>
      </div>
      <a href="/admin/live-console" class="inline-flex rounded-xl bg-indigo-600 text-white px-4 py-3 font-semibold">Zur Konsole</a>
    </div>
    """
    return ws.HTMLResponse(ws.render_page("Konsolenausgabe", ctx, "live-console", body))



# =============================================================
# HEALTH CHECK
# =============================================================
def _system_alert(key: str, message: str) -> None:
    """O-07: throttled alert in PULSE_SYSTEM_ALERT_CHANNEL_ID (posted by the automation loop)."""
    try:
        import pulse_alerts
        pulse_alerts.raise_alert(key, message)
    except Exception:
        pass


# A-01/A-02: GET "/healthz" lives in pulse_health_api.py; same URL, same position, same status contract.
import pulse_health_api  # noqa: E402

pulse_health_api.register(ws.app)
ws.pulse_public_site.register(ws.app)
healthz = pulse_health_api.healthz


# =============================================================
# ROUTEN: LOGIN, LOGOUT & OAUTH CALLBACK
# =============================================================
# U-02: every team member chooses their own start page (default: Mein Pulse).
START_PAGES = {"/me": "Mein Pulse", "/dashboard": "Übersicht", "/cockpit": "Leitungs-Cockpit",
               "/ultimate": "Command Center", "/suite": "Operations Suite", "/tickets": "Tickets"}
DEFAULT_START_PAGE = "/me"


def start_page_for(user_id) -> str:
    try:
        chosen = ws.pulse_db.get_setting(f"start_page:{user_id}", DEFAULT_START_PAGE)
    except Exception:
        chosen = DEFAULT_START_PAGE
    return chosen if chosen in START_PAGES else DEFAULT_START_PAGE


@router.get("/static/pulse.css")
async def static_pulse_css():
    """U-03: the prebuilt Tailwind CSS; the ?v=<hash> in the link changes with every rebuild."""
    if not STATIC_CSS.is_file():
        raise ws.HTTPException(status_code=404)
    return ws.FileResponse(STATIC_CSS, media_type="text/css", headers={"Cache-Control": "public, max-age=604800, immutable"})

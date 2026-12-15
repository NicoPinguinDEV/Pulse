"""Presentation helpers for the Pulse Pro shared dashboard shell.

The public pulse_pro module remains the compatibility facade. Runtime
dependencies (webserver escaping, database reads and release metadata) are
supplied by the composition root instead of imported as hidden globals.
"""
from __future__ import annotations

def render_head_extra(title: str, *, pro_css: str, pro_js: str, particle_js: str):
    """Shell hook "head_extra": appended by webserver.get_head_html (A-01a)."""
    return '<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#08090B"><meta name="mobile-web-app-capable" content="yes">' + pro_css + pro_js + particle_js


def mirror_audit(record_event, actor_name, actor_id, action, details):
    """Shell hook "audit_listener": mirrors every saved audit entry into the event table (A-01a)."""
    try:
        record_event("audit", "panel", "", actor_id, actor_name or "System", {"action": action, "details": details})
    except Exception:
        pass


def nav_item(key, href, icon, label, active, badge_text=""):
    cls = "nav-active" if active else ""
    badge = f'<span class="ml-auto min-w-5 text-center text-[9px] rounded-full bg-rose-500 text-white px-1.5 py-0.5">{badge_text}</span>' if badge_text else ""
    return f'<a href="{href}" aria-label="{label}" title="{label}" class="{cls} flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-xs font-medium transition hover:bg-slate-100 dark:hover:bg-slate-800/60">{icon}<span>{label}</span>{badge}</a>'

def render_sidebar(guild_name, current_page="dashboard", current_user=None, perms=None, *, ws, db, version):
    """Shell hook "sidebar": the TeamOS navigation rendered by webserver.get_sidebar_html (A-01a)."""
    perms = perms or {}; current_user = current_user or {}
    uid = current_user.get("id")
    try: unread = db.unread_count(uid) if uid else 0
    except Exception: unread = 0
    groups = [
        ("Mein Bereich", [
            ("me","/me","★","Mein Pulse",True,False),
            ("dashboard","/dashboard","⌂","Übersicht",True,False),
            ("inbox","/pulse-inbox","◈","Inbox",True,False),
            ("cockpit","/cockpit","◆","Leitungs-Cockpit",perms.get("can_promote") or perms.get("is_admin"),False),
        ]),
        ("Team", [
            ("team","/team","◌","Teamliste",True,False),
            ("team-status","/team-status","◉","Teamstatus",perms.get("can_view_team_status",True),False),
            ("activity-check","/activity-check","✓","Activity Check",perms.get("can_manage_checkins") or perms.get("is_admin"),False),
            ("melonly","/melonly","🛡️","Melonly",perms.get("can_warn") or perms.get("can_add_notes") or perms.get("is_admin"),False),
            ("warns","/warns","⚠","Verwarnungszentrale",perms.get("can_manage_team_warnings") or perms.get("is_admin"),False),
            ("wiki","/wiki","▤","Team-Wiki",True,False),
            ("factions","/factions","⚑","Fraktionsverwaltung",perms.get("can_manage_factions"),False),
        ]),
        ("Support", [
            ("tickets","/tickets","▣","Tickets",True,False),
            ("voice-support","/voice-support","🎧","Sprach-Support",perms.get("can_manage_tickets") or perms.get("can_promote") or perms.get("is_admin"),False),
        ]),
        ("Recruiting", [
            ("applications","/applications","✎","Bewerbungen",True,False),
        ]),
        ("Planung", [
            ("meetings","/meetings","◫","Meetings",True,False),
            ("meeting-history","/meetings-history","▤","Meeting-Historie",True,False),
            ("calendar","/calendar","□","Kalender",True,False),
            ("loa","/loa","☾","Abmeldungen",True,False),
            ("training","/training","◇","Schulungen",True,False),
        ]),
        ("Auswertung", [
            ("stats","/stats","◒","Analytics",perms.get("can_view_analytics",False),False),
            ("achievements","/achievements","◆","Achievements",True,False),
        ]),
    ]
    # Two clearly separated areas: daily team work vs. administration/configuration.
    # The switch only mirrors permissions; every admin route authorizes server-side.
    from pulse_admin import ADMIN_PAGE_KEYS, admin_sections
    admin_entries = admin_sections(perms)
    admin_mode = bool(admin_entries) and current_page in ADMIN_PAGE_KEYS
    nav = []
    if admin_entries:
        nav.append('<div class="pulse-area-switch" role="tablist">'
                   f'<a href="/me" role="tab" class="{"" if admin_mode else "on"}" aria-selected="{"false" if admin_mode else "true"}">👥 Team</a>'
                   f'<a href="/admin" role="tab" class="{"on" if admin_mode else ""}" aria-selected="{"true" if admin_mode else "false"}">🛠 Verwaltung</a></div>')
    if admin_mode:
        from pulse_admin import SERVER_SECTION_KEYS
        groups = [("Verwaltung", [("admin", "/admin", "◆", "Übersicht", True, False)]
                   + [(key, href, icon, label, True, False) for key, href, icon, label, _ in admin_entries
                      if key not in SERVER_SECTION_KEYS]),
                  ("Serververwaltung", [(key, href, icon, label, True, False) for key, href, icon, label, _ in admin_entries
                                        if key in SERVER_SECTION_KEYS])]
    for group, items in groups:
        visible = [x for x in items if x[4]]
        if not visible:
            continue
        is_open = any(item[0] == current_page for item in visible)
        links = "".join(
            nav_item(
                key, href, icon, label, current_page == key,
                str(unread if key == "inbox" and unread else "")
            )
            for key, href, icon, label, _shown, _ in visible
        )
        nav.append(
            f'<details class="pulse-nav-group pulse-primary-group"{" open" if is_open else ""}>'
            f'<summary>{group}</summary><div class="pulse-primary-content">{links}</div></details>'
        )
    # Erweiterte Funktionen bleiben vollständig erreichbar, beanspruchen aber nicht länger
    # zwei dauerhaft sichtbare Navigationsblöcke. Die aktive Untergruppe öffnet sich automatisch.
    from pulse_design import SUITE_NAV, ULTIMATE_NAV, visible_nav
    leader = bool(perms.get("can_promote") or perms.get("is_admin"))
    if not admin_mode:
        advanced = []
        advanced_count = 0
        for prefix, group, items in (("u", "Command Center", ULTIMATE_NAV), ("s", "Operations Suite", SUITE_NAV)):
            # Aufgaben, Freigaben und Übergaben bleiben über ihre URLs erreichbar,
            # werden aber auf Wunsch nicht als zusätzliche Sidebar-Menüpunkte geführt.
            hidden_keys = {"handover", "approvals", "tasks2"} if prefix == "u" else {"tasks"}
            entries = [item for item in visible_nav(items, leader) if item[0] not in hidden_keys]
            if not entries:
                continue
            advanced_count += len(entries)
            is_open = str(current_page).startswith(prefix + ":")
            links = "".join(
                nav_item(
                    f"{prefix}:{key}", href, label.split(" ", 1)[0],
                    label.split(" ", 1)[1] if " " in label else label,
                    current_page == f"{prefix}:{key}"
                )
                for key, href, label, _ in entries
            )
            advanced.append(
                f'<details class="pulse-nav-group pulse-nav-subgroup"{" open" if is_open else ""}>'
                f'<summary>{group}</summary><div class="pulse-sidebar-sub">{links}</div></details>'
            )
        if advanced:
            is_open = str(current_page).startswith(("u:", "s:"))
            nav.append(
                f'<details class="pulse-nav-group pulse-advanced-group"{" open" if is_open else ""}>'
                f'<summary>Erweiterte Funktionen <span class="pulse-nav-count">{advanced_count}</span></summary>'
                f'<div class="pulse-advanced-content">{"".join(advanced)}</div></details>'
            )
    user_name = ws.esc(current_user.get("global_name") or current_user.get("username") or "Team")
    avatar_id=current_user.get("avatar"); user_id=current_user.get("id")
    avatar_url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_id}.png" if avatar_id and user_id else "https://cdn.discordapp.com/embed/avatars/0.png"
    return f'''<style>
        #pulseSidebar{{transition:transform .18s ease,width .18s ease}}#pulseSidebar .nav-active{{background:linear-gradient(90deg,rgba(255,118,92,.12),rgba(255,148,123,.06));color:#B94732;border:1px solid rgba(255,118,92,.14);box-shadow:0 7px 20px rgba(255,118,92,.07)}}
        .dark #pulseSidebar .nav-active{{color:#FF947B}}
        .pulse-area-switch{{display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:4px;border-radius:14px;background:rgba(148,163,184,.12);margin-bottom:6px}}
        .pulse-area-switch a{{text-align:center;font-size:11px;font-weight:800;padding:8px 6px;border-radius:10px;color:#64748b}}
        .pulse-area-switch a.on{{background:#fff;color:#B94732;box-shadow:0 2px 8px rgba(15,23,42,.08)}}.dark .pulse-area-switch a.on{{background:#1b2133;color:#FF947B}}@media(max-width:767px){{#pulseSidebar .pulse-sidebar-collapse-btn{{display:none!important}}}}@media(min-width:768px){{#pulseSidebar{{display:flex!important}}#pulseMobileBtn,#pulseBackdrop{{display:none!important}}#pulseSidebar .pulse-sidebar-collapse-btn{{display:grid!important}}}}
        </style>
        <button id="pulseMobileBtn" onclick="pulseOpenNav()" aria-label="Navigation öffnen" aria-controls="pulseSidebar" aria-expanded="false" class="md:hidden fixed top-3 left-3 z-50 w-10 h-10 rounded-xl bg-white dark:bg-[#111522] border border-slate-200 dark:border-slate-700 shadow-lg">☰</button>
        <div id="pulseBackdrop" onclick="pulseCloseNav()" aria-hidden="true" class="hidden fixed inset-0 bg-black/55 z-40"></div>
        <aside id="pulseSidebar" aria-label="Hauptnavigation" class="hidden fixed md:sticky top-0 left-0 z-50 h-screen w-[276px] overflow-y-auto bg-white dark:bg-[#111522] border-r border-slate-200 dark:border-slate-800 flex-col justify-between p-4 shrink-0">
          <div>
            <div class="flex items-center gap-3 px-1 mb-5"><div class="pulse-brand-mark">P</div><div class="pulse-brand-copy min-w-0 flex-1"><div class="text-sm font-extrabold truncate">Pulse TeamOS</div><div class="text-[10px] text-slate-400 truncate">{ws.esc(guild_name)} · v{version}</div></div><button type="button" id="pulseSidebarCollapseBtn" onclick="pulseToggleSidebarCollapsed()" aria-label="Sidebar einklappen" aria-pressed="false" title="Sidebar einklappen" class="pulse-sidebar-collapse-btn hidden md:grid w-8 h-8 place-items-center rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-slate-900 dark:hover:text-white">‹</button></div>
            <button onclick="pulseTogglePalette(true)" class="w-full flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0c101a] px-3 py-2.5 text-xs text-slate-400 text-left mb-4"><span>⌕</span><span class="flex-1">Schnell suchen…</span><kbd class="text-[9px] border border-slate-200 dark:border-slate-700 rounded px-1.5 py-0.5">Ctrl K</kbd></button>
            <nav>{''.join(nav)}</nav>
          </div>
          <div class="mt-5 pt-4 border-t border-slate-200 dark:border-slate-800 space-y-3">
            <div class="flex items-center gap-2.5"><img src="{avatar_url}" class="w-8 h-8 rounded-full border border-slate-200 dark:border-slate-700" alt=""><div class="min-w-0 flex-1"><div class="text-xs font-bold truncate">{user_name}</div><div class="text-[9px] text-slate-400">Angemeldet</div></div><button onclick="pulseToggleTheme()" title="Theme wechseln" class="pulse-icon-btn">◐</button></div>
            <a href="/logout" class="flex items-center justify-center gap-2 w-full px-3 py-2 rounded-xl text-xs font-semibold bg-slate-100 dark:bg-slate-800/70 hover:bg-rose-50 dark:hover:bg-rose-950/20 text-slate-600 dark:text-slate-300">↤ Abmelden</a>
          </div>
        </aside>
        <script>
        function pulseOpenNav(){{document.getElementById('pulseSidebar').classList.remove('hidden');document.getElementById('pulseSidebar').classList.add('flex');document.getElementById('pulseBackdrop').classList.remove('hidden');document.getElementById('pulseMobileBtn').setAttribute('aria-expanded','true')}}
        function pulseCloseNav(){{document.getElementById('pulseSidebar').classList.add('hidden');document.getElementById('pulseSidebar').classList.remove('flex');document.getElementById('pulseBackdrop').classList.add('hidden');document.getElementById('pulseMobileBtn').setAttribute('aria-expanded','false')}}
        function pulseToggleSidebarCollapsed(){{
          const sidebar=document.getElementById('pulseSidebar'),button=document.getElementById('pulseSidebarCollapseBtn');
          if(!sidebar||!button)return;
          const collapsed=sidebar.classList.toggle('pulse-sidebar-collapsed');
          try{{localStorage.setItem('pulse.sidebar.collapsed',collapsed?'1':'0')}}catch(_){{}}
          button.setAttribute('aria-pressed',String(collapsed));
          button.setAttribute('aria-label',collapsed?'Sidebar ausklappen':'Sidebar einklappen');
          button.setAttribute('title',collapsed?'Sidebar ausklappen':'Sidebar einklappen');
        }}
        (function(){{
          let collapsed=false;
          try{{collapsed=localStorage.getItem('pulse.sidebar.collapsed')==='1'}}catch(_){{}}
          if(collapsed&&window.matchMedia('(min-width: 768px)').matches){{
            const apply=()=>{{const sidebar=document.getElementById('pulseSidebar'),button=document.getElementById('pulseSidebarCollapseBtn');if(!sidebar||!button)return;sidebar.classList.add('pulse-sidebar-collapsed');button.setAttribute('aria-pressed','true');button.setAttribute('aria-label','Sidebar ausklappen');button.setAttribute('title','Sidebar ausklappen')}};
            if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',apply,{{once:true}});else apply();
          }}
        }})();
        document.addEventListener('keydown',function(e){{if(e.key==='Escape')pulseCloseNav()}})
        </script>
        '''

def build_command_modal(ws, perms=None):
    permissions = perms or {}
    # Mirror the role-filtered primary sidebar. Hidden admin actions are never exposed
    # here; destinations still perform their own route-level checks.
    items = [
        ("★", "Mein Pulse", "/me", True),
        ("⌂", "Übersicht", "/dashboard", True),
        ("◈", "Inbox", "/pulse-inbox", True),
        ("◆", "Leitungs-Cockpit", "/cockpit", bool(permissions.get("can_promote") or permissions.get("is_admin"))),
        ("◌", "Teamliste", "/team", True),
        ("◉", "Teamstatus", "/team-status", bool(permissions.get("can_view_team_status", True))),
        ("✓", "Activity Check", "/activity-check", bool(permissions.get("can_manage_checkins") or permissions.get("is_admin"))),
        ("🛡️", "Melonly", "/melonly", bool(permissions.get("can_warn") or permissions.get("can_add_notes") or permissions.get("is_admin"))),
        ("⚠", "Verwarnungszentrale", "/warns", bool(permissions.get("can_manage_team_warnings") or permissions.get("is_admin"))),
        ("▤", "Team-Wiki", "/wiki", True),
        ("⚑", "Fraktionsverwaltung", "/factions", bool(permissions.get("can_manage_factions"))),
        ("▣", "Tickets", "/tickets", True),
        ("🎧", "Sprach-Support", "/voice-support", bool(permissions.get("can_manage_tickets") or permissions.get("can_promote") or permissions.get("is_admin"))),
        ("✎", "Bewerbungen", "/applications", True),
        ("◫", "Meetings", "/meetings", True),
        ("▤", "Meeting-Historie", "/meetings-history", True),
        ("□", "Kalender", "/calendar", True),
        ("☾", "Abmeldungen", "/loa", True),
        ("◇", "Schulungen", "/training", True),
        ("◒", "Analytics", "/stats", bool(permissions.get("can_view_analytics", False))),
        ("◆", "Achievements", "/achievements", True),
    ]
    # Extended functions follow the same visibility policy as the shared sidebar.
    from pulse_design import SUITE_NAV, ULTIMATE_NAV, visible_nav
    leader = bool(permissions.get("can_promote") or permissions.get("is_admin"))
    for nav_items in (ULTIMATE_NAV, SUITE_NAV):
        hidden = {"handover", "approvals", "tasks2"} if nav_items is ULTIMATE_NAV else {"tasks"}
        for key, href, label, _leader_only in visible_nav(nav_items, leader):
            if key in hidden:
                continue
            icon, _, title = label.partition(" ")
            items.append((icon, title or label, href, True))

    # Administration shortcuts only for people who may open them (routes check again server-side).
    from pulse_admin import admin_sections
    sections = admin_sections(permissions)
    if sections:
        items.append(("🛠", "Verwaltung", "/admin", True))
        items.extend((icon, label, href, True) for _, href, icon, label, _ in sections)

    unique = {}
    for icon, label, href, allowed in items:
        if allowed and href.startswith("/") and not href.startswith("//"):
            unique.setdefault(href, (icon, label, href))
    rows = "".join(
        f'<a href="{ws.esc(href)}" class="pulse-command-item" role="option">'
        f'<span class="pulse-avatar">{ws.esc(icon)}</span><span>{ws.esc(label)}</span>'
        f'<span class="pulse-key">Öffnen</span></a>'
        for icon, label, href in unique.values()
    )
    return f'''<div id="pulseCommandModal" class="pulse-modal-backdrop" aria-hidden="true"><div class="pulse-modal" role="dialog" aria-modal="true" aria-labelledby="pulseCommandTitle"><div class="pulse-modal-head"><div><div id="pulseCommandTitle" class="text-sm font-extrabold">Pulse Schnellzugriff</div><div class="text-[10px] text-slate-400 mt-0.5">Seiten und Funktionen durchsuchen · Strg+K</div></div><button onclick="pulseTogglePalette(false)" class="pulse-icon-btn" aria-label="Schnellzugriff schließen">✕</button></div><div class="p-3"><div class="pulse-search" style="max-width:none"><span>⌕</span><input id="pulseCmdFilter" type="search" role="combobox" aria-controls="pulseCmdList" aria-expanded="true" aria-label="Pulse-Seiten und Funktionen suchen" oninput="pulseFilterCmd(this.value)" placeholder="Bereich oder Funktion suchen…"></div><div id="pulseCmdEmpty" class="pulse-empty" hidden>Keine passenden Funktionen gefunden.</div></div><div id="pulseCmdList" class="pulse-command-list" role="listbox">{rows}</div></div></div><script>
function pulseFilterCmd(value){{
 const query=String(value||'').trim().toLocaleLowerCase('de');
 const items=Array.from(document.querySelectorAll('#pulseCmdList .pulse-command-item'));
 let visible=0;
 items.forEach(item=>{{
   const match=item.textContent.toLocaleLowerCase('de').includes(query);
   item.style.display=match?'':'none';
   item.setAttribute('aria-hidden',String(!match));
   if(match)visible++;
 }});
 const empty=document.getElementById('pulseCmdEmpty');
 if(empty)empty.hidden=visible!==0;
}}
(function(){{
 const input=document.getElementById('pulseCmdFilter');
 const modal=document.getElementById('pulseCommandModal');
 if(!input||!modal)return;
 input.addEventListener('keydown',event=>{{
   if(event.key!=='ArrowDown'&&event.key!=='ArrowUp')return;
   const visible=Array.from(modal.querySelectorAll('.pulse-command-item')).filter(item=>item.style.display!=='none');
   if(!visible.length)return;
   const current=visible.indexOf(document.activeElement);
   const next=event.key==='ArrowDown'?Math.min(visible.length-1,current+1):Math.max(0,current<0?0:current-1);
   event.preventDefault();visible[next].focus();
 }});
 modal.addEventListener('keydown',event=>{{
   if(event.key!=='ArrowDown'&&event.key!=='ArrowUp')return;
   const visible=Array.from(modal.querySelectorAll('.pulse-command-item')).filter(item=>item.style.display!=='none');
   if(!visible.length)return;
   const current=visible.indexOf(document.activeElement);
   const next=event.key==='ArrowDown'?Math.min(visible.length-1,current+1):Math.max(0,current-1);
   event.preventDefault();visible[next].focus();
 }});
}})();
</script>'''

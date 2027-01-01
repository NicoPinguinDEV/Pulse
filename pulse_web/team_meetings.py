"""Team meetings routes and helpers."""

import webserver as ws
from pulse_discord_icons import PulseEmbed
from fastapi import APIRouter

router = APIRouter()

@router.get("/meetings", response_class=ws.HTMLResponse)
async def meetings_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    guild = ctx.guild
    meetings = ws.load_meetings()
    support_period_start = ws.pulse_db.get_support_case_period_start()
    support_counts = ws.pulse_db.support_case_counts(support_period_start)
    support_period_total = sum(support_counts.values())
    support_period_start_label = ws.format_support_case_period_start(support_period_start)
    uid = ctx.user["id"]
    rsvps = meetings["rsvps"]
    user_status = rsvps.get(uid, {}).get("status", "none")
    is_manager = ctx.perms["can_promote"] or ctx.perms["is_admin"]

    accepted = [v.get("name") for v in rsvps.values() if v.get("status") == "accepted"]
    declined = [v.get("name") for v in rsvps.values() if v.get("status") == "declined"]

    # Wer hat noch nicht geantwortet?
    team_role_ids = ctx.config.get("team_role_ids", [])
    pending = sorted(m.display_name for m in guild.members
                     if any(r.id in team_role_ids for r in m.roles) and str(m.id) not in rsvps)

    def li(names, color):
        return "".join(f"<li class='{color}'>• {ws.esc(n)}</li>" for n in names)

    topics_html = ""
    for t in meetings["topics"]:
        can_del = is_manager or t.get("by_id") == uid
        del_btn = f"""
            <form action="/action" method="post" onsubmit="return confirm('Thema entfernen?');">
                <input type="hidden" name="action" value="delete_meeting_topic"><input type="hidden" name="topic_id" value="{ws.esc(t.get('id'))}">
                <button class="text-rose-500 hover:underline">🗑️</button>
            </form>""" if can_del else ""
        topics_html += f"""
        <div class="bg-slate-50 dark:bg-[#0b0e14] p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-1">
            <div class="flex justify-between items-center font-semibold text-slate-900 dark:text-white gap-2">
                <span>📌 {ws.esc(t.get('title'))}</span>
                <span class="flex items-center gap-2 text-[10px] text-slate-400 font-mono">Von: {ws.esc(t.get('by'))}{del_btn}</span>
            </div>
            <p class="text-slate-600 dark:text-slate-300 break-words">{ws.esc(t.get('details'))}</p>
        </div>"""

    def rsvp_btn(value, label, active_cls, idle_cls):
        return f'<button name="rsvp_status" value="{value}" class="{active_cls if user_status == value else idle_cls} px-4 py-2 rounded-xl text-xs transition">{label}</button>'

    support_period_action = f"""
        <form action="/action" method="post" onsubmit="return confirm('Teammeeting als abgeschlossen markieren und einen neuen Supportfall-Zeitraum starten? Die bisherige Zählung wird archiviert.');">
            <input type="hidden" name="action" value="reset_support_case_period">
            <button class="{ws.BTN} px-4 py-2.5">✅ Teammeeting abgeschlossen · neue Support-Woche starten</button>
        </form>""" if is_manager else '<p class="text-[11px] text-slate-500">Die nächste Support-Woche kann nach dem Teammeeting durch die Teamleitung gestartet werden.</p>'
    support_period_card = f"""
        <div class="{ws.CARD} p-5 space-y-3">
            <div class="flex items-start justify-between gap-3">
                <div>
                    <h3 class="text-sm font-bold text-slate-900 dark:text-white">🎧 Supportfälle zwischen Teammeetings</h3>
                    <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">Gezählt werden abgeschlossene Pulse-Tickets, die einem Teammitglied zugeordnet sind.</p>
                    <p class="text-[11px] text-slate-500 dark:text-slate-400 mt-2">Aktueller Zeitraum seit <strong>{ws.esc(support_period_start_label)}</strong></p>
                </div>
                <div class="text-3xl font-extrabold text-sky-600 dark:text-sky-400">{support_period_total}</div>
            </div>
            {support_period_action}
        </div>"""

    admin_card = f"""
    <div class="{ws.CARD} p-6 space-y-3 text-xs">
        <h3 class="text-sm font-bold text-slate-900 dark:text-white">⚙️ Besprechung ansetzen</h3>
        <form action="/action" method="post" class="space-y-3">
            <input type="hidden" name="action" value="set_meeting_info">
            <input type="text" name="meeting_title" maxlength="100" placeholder="Titel..." required class="{ws.INPUT}">
            <input type="text" name="meeting_datetime" maxlength="100" placeholder="z. B. Sonntag, 18:00 Uhr" required class="{ws.INPUT}">
            <textarea name="meeting_desc" maxlength="500" placeholder="Kurze Beschreibung..." class="{ws.INPUT} h-16"></textarea>
            <label class="flex items-center gap-2"><input type="checkbox" name="reset_rsvps" checked class="rounded"> Zu-/Absagen zurücksetzen</label>
            <label class="flex items-center gap-2"><input type="checkbox" name="clear_topics" class="rounded"> Themenliste leeren</label>
            <label class="flex items-center gap-2"><input type="checkbox" name="announce" checked class="rounded"> Im Team-Update-Kanal ankündigen</label>
            <button class="w-full {ws.BTN} py-2.5">Besprechung speichern</button>
        </form>
    </div>""" if is_manager else ""

    body = f"""
    <h1 class="text-2xl font-bold text-slate-900 dark:text-white mb-6">🎙️ Team-Besprechungs-Tool</h1>
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div class="lg:col-span-2 space-y-6">
            <div class="{ws.CARD} p-6 space-y-4">
                <div class="flex justify-between items-start border-b border-slate-100 dark:border-slate-800 pb-4 gap-3">
                    <div>
                        <h2 class="text-lg font-bold text-slate-900 dark:text-white">{ws.esc(meetings['title'])}</h2>
                        <p class="text-xs text-indigo-600 dark:text-indigo-400 font-mono mt-1">📅 {ws.esc(meetings['date_time'])}</p>
                    </div>
                    <span class="bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border border-indigo-500/20 text-xs px-3 py-1 rounded-full font-semibold shrink-0">Anstehend</span>
                </div>
                <p class="text-xs text-slate-600 dark:text-slate-300 break-words">{ws.esc(meetings['description'])}</p>
                <div class="pt-2">
                    <label class="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">Dein Status für die Besprechung:</label>
                    <form action="/action" method="post" class="flex gap-3">
                        <input type="hidden" name="action" value="meeting_rsvp">
                        {rsvp_btn("accepted", "✅ Zusage", "bg-emerald-600 text-white font-bold", "bg-emerald-500/10 text-emerald-600 border border-emerald-500/30")}
                        {rsvp_btn("declined", "❌ Absage", "bg-rose-600 text-white font-bold", "bg-rose-500/10 text-rose-600 border border-rose-500/30")}
                    </form>
                </div>
            </div>
            {support_period_card}
            <div class="{ws.CARD} p-6 space-y-4">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white">💡 Themenvorschläge einreichen</h3>
                <form action="/action" method="post" class="space-y-3 text-xs">
                    <input type="hidden" name="action" value="add_meeting_topic">
                    <input type="text" name="topic_title" maxlength="100" placeholder="Thema / Titel..." required class="{ws.INPUT}">
                    <textarea name="topic_details" maxlength="600" placeholder="Beschreibung / Details zum Thema..." required class="{ws.INPUT} h-20"></textarea>
                    <button class="{ws.BTN} px-4 py-2.5">Thema auf Tagesordnung setzen</button>
                </form>
                <div class="pt-4 border-t border-slate-100 dark:border-slate-800 space-y-2">
                    <h4 class="text-xs font-bold text-slate-900 dark:text-white">Eingereichte Themenvorschläge ({len(meetings['topics'])})</h4>
                    <div class="space-y-2 max-h-72 overflow-y-auto">{topics_html or "<p class='text-xs text-slate-400 italic'>Noch keine Themenvorschläge eingereicht.</p>"}</div>
                </div>
            </div>
        </div>
        <div class="space-y-6">
            <div class="{ws.CARD} p-6 space-y-4 text-xs">
                <h3 class="text-sm font-bold text-slate-900 dark:text-white border-b border-slate-100 dark:border-slate-800 pb-2">Teilnehmer-Übersicht</h3>
                <div><div class="font-bold text-emerald-600 dark:text-emerald-400 mb-1">Zugesagt ({len(accepted)})</div>
                    <ul class="space-y-1">{li(accepted, 'text-emerald-600 dark:text-emerald-400') or "<li class='text-slate-400 italic'>Niemand</li>"}</ul></div>
                <hr class="border-slate-100 dark:border-slate-800">
                <div><div class="font-bold text-rose-600 dark:text-rose-400 mb-1">Abgesagt ({len(declined)})</div>
                    <ul class="space-y-1">{li(declined, 'text-rose-600 dark:text-rose-400') or "<li class='text-slate-400 italic'>Niemand</li>"}</ul></div>
                <hr class="border-slate-100 dark:border-slate-800">
                <div><div class="font-bold text-slate-500 mb-1">Noch keine Antwort ({len(pending)})</div>
                    <ul class="space-y-1">{li(pending, 'text-slate-500 dark:text-slate-400') or "<li class='text-slate-400 italic'>Alle haben geantwortet 🎉</li>"}</ul></div>
            </div>
            {admin_card}
        </div>
    </div>"""
    return ws.render_page("Teambesprechung", ctx, "meetings", body)


# =============================================================
# ROUTE: ABWESENHEITEN (LOA)
# =============================================================
@router.get("/loa", response_class=ws.HTMLResponse)
async def loa_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session)
    guild = ctx.guild
    is_manager = ctx.perms["can_promote"] or ctx.perms["is_admin"]
    uid = ctx.user["id"]
    team_role_ids = ctx.config.get("team_role_ids", [])

    entries = sorted(ws.get_loas().values(), key=lambda l: (not l["active"], str(l["bis"])))
    entries_html = ""
    for l in entries:
        member = guild.get_member(l["user_id"])
        name = member.display_name if member else l["name"]
        can_cancel = is_manager or str(l["user_id"]) == uid
        state = (f'<span class="border {ws.BADGE_WARN} text-[10px] px-2 py-0.5 rounded-full font-semibold">Aktiv</span>' if l["active"]
                 else '<span class="border border-slate-300 dark:border-slate-700 text-slate-400 text-[10px] px-2 py-0.5 rounded-full font-semibold">Abgelaufen</span>')
        btn = f"""
            <form action="/action" method="post" onsubmit="return confirm('Abmeldung wirklich beenden?');">
                <input type="hidden" name="action" value="cancel_loa"><input type="hidden" name="target_user_id" value="{l['user_id']}">
                <button class="bg-rose-500/10 hover:bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30 text-xs px-3.5 py-2 rounded-xl font-medium transition">{'Beenden' if l['active'] else 'Entfernen'}</button>
            </form>""" if can_cancel else ""
        entries_html += f"""
        <div class="{ws.CARD} p-4 flex justify-between items-center gap-3 {'' if l['active'] else 'opacity-60'}">
            <div class="min-w-0">
                <div class="font-bold text-slate-900 dark:text-white text-sm flex items-center gap-2">{ws.esc(name)} {state}</div>
                <div class="text-xs text-slate-400 mt-0.5">📅 {ws.esc(ws.fmt_date(l['von']))} bis {ws.esc(ws.fmt_date(l['bis']))}</div>
                <div class="text-xs text-slate-600 dark:text-slate-300 mt-1.5 break-words"><strong>Grund:</strong> {ws.esc(l['grund'])}</div>
            </div>{btn}
        </div>"""

    # Auswahl: Manager sehen alle Teammitglieder, alle anderen nur sich selbst
    if is_manager:
        options = sorted(((m.display_name, m.id) for m in guild.members if any(r.id in team_role_ids for r in m.roles)),
                         key=lambda x: x[0].lower())
        if int(uid) not in [o[1] for o in options]:
            options.insert(0, (ctx.user.get("global_name", "Ich"), int(uid)))
    else:
        options = [(ctx.user.get("global_name", "Ich"), int(uid))]
    options_html = "".join(f'<option value="{i}" {"selected" if str(i) == uid else ""}>{ws.esc(n)}</option>' for n, i in options)
    today = ws.now_de().strftime("%Y-%m-%d")

    body = f"""
    <h1 class="text-2xl font-bold text-slate-900 dark:text-white mb-6">Abwesenheiten (LOA)</h1>
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div class="{ws.CARD} p-6 space-y-4">
            <h2 class="text-base font-bold text-slate-900 dark:text-white">Neue Abmeldung eintragen</h2>
            <form action="/action" method="post" class="space-y-3.5 text-xs">
                <input type="hidden" name="action" value="submit_loa">
                <div><label class="block text-slate-500 dark:text-slate-400 mb-1 font-medium">Mitglied</label>
                    <select name="user_id" required class="{ws.INPUT}">{options_html}</select></div>
                <div class="grid grid-cols-2 gap-3">
                    <div><label class="block text-slate-500 dark:text-slate-400 mb-1 font-medium">Startdatum</label>
                        <input type="date" name="loa_start" value="{today}" min="{today}" required class="{ws.INPUT}"></div>
                    <div><label class="block text-slate-500 dark:text-slate-400 mb-1 font-medium">Enddatum</label>
                        <input type="date" name="loa_end" min="{today}" required class="{ws.INPUT}"></div>
                </div>
                <div><label class="block text-slate-500 dark:text-slate-400 mb-1 font-medium">Grund</label>
                    <textarea name="loa_reason" maxlength="300" placeholder="Grund für die Abmeldung..." required class="{ws.INPUT} h-24"></textarea></div>
                <button class="w-full {ws.BTN} py-3">Abmeldung speichern</button>
            </form>
        </div>
        <div class="space-y-4">
            <h2 class="text-base font-bold text-slate-900 dark:text-white">Abmeldungen</h2>
            <div class="space-y-3">{entries_html or f"<div class='text-xs text-slate-400 italic {ws.CARD} p-6'>Keine Abmeldungen vorhanden.</div>"}</div>
        </div>
    </div>"""
    return ws.render_page("Abmeldungen (LOA)", ctx, "loa", body)


async def verify_application_member(request: ws.Request, applicant_id) -> tuple[bool, int, str, str]:
    """Fail-closed eligibility check for the public recruitment form."""
    bot = getattr(request.app.state, "bot", None)
    if bot is None:
        return False, 503, "", "Pulse ist noch nicht bereit. Bitte versuche es gleich erneut."

    guild = bot.get_guild(ws.GUILD_ID)
    if guild is None:
        return False, 503, "", "Der Discord-Server konnte gerade nicht geprüft werden."

    eligible_role = guild.get_role(ws.APPLICATION_REQUIRED_ROLE_ID)
    if eligible_role is None:
        return False, 503, "", "Die für Bewerbungen erforderliche Discord-Rolle wurde nicht gefunden. Bitte informiere die Serverleitung."

    try:
        uid = int(applicant_id)
    except (TypeError, ValueError):
        return False, 403, eligible_role.name, "Bitte verbinde zuerst deinen Discord-Account."

    member = guild.get_member(uid)
    if member is None:
        try:
            member = await guild.fetch_member(uid)
        except ws.discord.NotFound:
            return False, 403, eligible_role.name, "Du musst dem Discord-Server beitreten und die erforderliche Mitgliedsrolle besitzen."
        except (ws.discord.Forbidden, ws.discord.HTTPException):
            return False, 503, eligible_role.name, "Deine Mitgliedschaft konnte gerade nicht sicher geprüft werden. Bitte versuche es erneut."

    if member.bot:
        return False, 403, eligible_role.name, "Bot-Accounts können keine Bewerbung einreichen."
    if not any(role.id == ws.APPLICATION_REQUIRED_ROLE_ID for role in member.roles):
        return False, 403, eligible_role.name, f"Dieses Bewerbungsformular ist nur für Mitglieder mit der Rolle „{eligible_role.name}“ freigeschaltet."

    return True, 200, eligible_role.name, ""


async def dm_applicant(request: ws.Request, user_id, template: str, actor=None, **values) -> bool:
    """BOT-10: DM to an applicant from a template; applicants may not be server members yet.

    #100: every attempt - sent or failed - is written to the applicant communication journal
    (``actor`` = (id, name) of the person who caused it, default: the system)."""
    import pulse_app_comms
    import pulse_app_journal
    bot = getattr(request.app.state, "bot", None)
    guild = bot.get_guild(ws.GUILD_ID) if bot is not None else None
    resolved = pulse_app_comms.resolve_for_guild(
        template, getattr(guild, "id", None), server=getattr(guild, "name", "dem Server"), **values)
    text, template_ref = resolved["text"], resolved["template_ref"]
    actor_id, actor_name = actor or ("0", "System")

    def journal(ok: bool, reason: str = "") -> bool:
        pulse_app_journal.record_safe(values.get("id"), template, "sent" if ok else "failed", text, detail="" if ok else reason,
                                      actor_id=actor_id, actor_name=actor_name, template_ref=template_ref)
        return ok
    if bot is None:
        return journal(False, "bot_unavailable")
    if not str(user_id or "").isdigit():
        return journal(False, "no_discord_id")
    try:
        user = (guild.get_member(int(user_id)) if guild else None) or bot.get_user(int(user_id)) or await bot.fetch_user(int(user_id))
    except (ws.discord.NotFound, ws.discord.HTTPException):
        return journal(False, "user_not_found")
    return journal(bool(await ws.send_dm_notification(user, text)), "dm_not_delivered")


async def send_applicant_notice(user, text: str, *, app_id, kind: str, actor_id="0", actor_name="System", template_ref=None) -> bool:
    """#100: DM to an applicant that is already a Discord member object (or ``None``) - sent and journaled."""
    import pulse_app_journal
    ok, reason = False, "user_not_found" if user is None else "dm_not_delivered"
    if user is not None:
        try:
            ok = bool(await ws.send_dm_notification(user, text))
        except Exception:  # noqa: BLE001 - recorded as failed, the decision flow continues as before
            ok, reason = False, "error"
    pulse_app_journal.record_safe(app_id, kind, "sent" if ok else "failed", text, detail="" if ok else reason,
                                  actor_id=str(actor_id), actor_name=str(actor_name), template_ref=str(template_ref or f"legacy:{kind}"))
    return ok


async def notify_new_application(request: ws.Request, application_id: str, application: dict) -> bool:
    """Notify the configured team channel, pinging only the recruitment alert role."""
    bot = getattr(request.app.state, "bot", None)
    guild = bot.get_guild(ws.GUILD_ID) if bot else None
    if guild is None:
        print("⚠️ Neue Bewerbung gespeichert, aber Team-Benachrichtigung übersprungen: Discord-Server nicht verfügbar.")
        return False

    channel = guild.get_channel(ws.APPLICATION_ALERT_CHANNEL_ID)
    if channel is None:
        try:
            channel = await bot.fetch_channel(ws.APPLICATION_ALERT_CHANNEL_ID)
        except (ws.discord.NotFound, ws.discord.Forbidden, ws.discord.HTTPException) as exc:
            print(f"⚠️ Neue Bewerbung gespeichert, aber Bewerbungs-Kanal nicht erreichbar: {type(exc).__name__}.")
            return False

    channel_guild = getattr(channel, "guild", None)
    if channel_guild is not None and channel_guild.id != ws.GUILD_ID:
        print("⚠️ Bewerbungs-Benachrichtigung abgebrochen: Der konfigurierte Kanal liegt auf einem anderen Server.")
        return False
    if not callable(getattr(channel, "send", None)):
        print("⚠️ Bewerbungs-Benachrichtigung abgebrochen: Der konfigurierte Kanal kann keine Nachrichten empfangen.")
        return False

    alert_role = guild.get_role(ws.APPLICATION_ALERT_ROLE_ID)
    applicant_id = str(application.get("user_id") or "")
    applicant_name = str(application.get("name") or "Unbekannt")[:80]
    career_label = str(application.get("career_label") or "Nicht angegeben")[:100]
    score = int(application.get("test_score") or 0)
    total = max(0, int(application.get("test_total") or 0))
    percent = max(0, min(100, int(application.get("test_percent") or 0)))
    result_label = "Richtwert erreicht" if application.get("test_passed") else "Richtwert nicht erreicht"

    embed = PulseEmbed(
        title="📝 Neue Bewerbung eingegangen",
        description="Eine neue Bewerbung wurde über das externe Pulse-Bewerbungsformular eingereicht.",
        color=ws._pulse_color("info"),
        timestamp=ws.now_de(),
    )
    # SEC-04: the name comes from the public form – Discord markdown (masked links, mentions) is escaped,
    # so nobody can put a phishing link into the team alert. The ID is digits only.
    embed.add_field(name="Bewerber", value=f"{ws.discord_text(applicant_name)}\nDiscord-ID: `{ws.re.sub(r'[^0-9]', '', applicant_id)}`",
                    inline=True)
    embed.add_field(name="Laufbahn", value=ws.discord_text(career_label), inline=True)
    embed.add_field(name="Online-Test", value=f"{score}/{total} richtig ({percent} %)\n{result_label}", inline=True)
    embed.add_field(
        name="Bewerbung öffnen",
        value=f"[In Pulse zur Bewerbungsübersicht]({ws.request_origin(request)}/applications)",
        inline=False,
    )
    embed.set_footer(text=f"Pulse Recruiting · Bewerbungs-ID {application_id}")

    content = alert_role.mention if alert_role else f"<@&{ws.APPLICATION_ALERT_ROLE_ID}>"
    try:
        await ws.send_styled(
            channel,
            content=content,
            embed=embed,
            allowed_mentions=ws.discord.AllowedMentions(
                roles=[alert_role] if alert_role else [],
                users=False,
                everyone=False,
                replied_user=False,
            ),
        )
        if alert_role is None:
            print(f"⚠️ Neue Bewerbung wurde gemeldet, aber Ping-Rolle {ws.APPLICATION_ALERT_ROLE_ID} wurde im Server nicht gefunden.")
        return True
    except (ws.discord.Forbidden, ws.discord.HTTPException) as exc:
        print(f"⚠️ Bewerbung {application_id} wurde gespeichert, aber Team-Benachrichtigung fehlgeschlagen: {type(exc).__name__}.")
        return False


# =============================================================
# ROUTE: ÖFFENTLICHES BEWERBUNGSFORMULAR MIT LAUFBAHN-TEST
# =============================================================

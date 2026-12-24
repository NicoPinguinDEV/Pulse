"""Applications interviews routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.post("/applications/interview-slot")
async def application_interview_slot(request: ws.Request, user_session: str = ws.Cookie(None)):
    """#99: create or change an interview (start, duration, responsible leader) with conflict check and calendar entry."""
    import pulse_app_comms
    import pulse_interviews as interviews
    ctx = ws.auth(request, user_session, perm=None)
    if not ws._interview_staff(ctx):
        raise ws.HTTPException(status_code=403, detail="Dir fehlt die Berechtigung für Bewerbungen.")
    form = await request.form()
    app_id = str(form.get("app_id") or "")
    target = f"/applications#app-{app_id}"
    try:
        when = pulse_app_comms.parse_slot(str(form.get("interview_at") or ""), ws.now_de().tzinfo)
    except ValueError as exc:
        return ws.back("/applications", str(exc), False)
    apps = ws.load_json(ws.APPS_FILE, {})
    item = apps.get(app_id) if isinstance(apps, dict) else None
    if not isinstance(item, dict) or (item.get("guild_id") not in (None, "") and str(item.get("guild_id")) != str(ctx.guild.id)):
        return ws.back("/applications", "Bewerbung wurde nicht gefunden.", False)
    current_window = interviews.window(item) if interviews.is_scheduled(item) else None
    minutes = form.get("duration") or (int((current_window[1] - current_window[0]).total_seconds() // 60) if current_window else interviews.DEFAULT_MINUTES)
    lead_id, lead_name = str(item.get("interview_lead_id") or ""), str(item.get("interview_lead_name") or "")
    if "lead_id" in form:
        lead_id, lead_name = str(form.get("lead_id") or "").strip(), ""
        if lead_id:
            member = ctx.guild.get_member(int(lead_id)) if lead_id.isdigit() else None
            lead_perms = ws.compute_perms(ctx.guild, member.id, ws.load_config())[0] if member is not None and not getattr(member, "bot", False) else {}
            if not ws.pulse_policy.can(lead_perms, "application.assign_reviewers"):
                return ws.back(target, "Die gewählte Führungskraft ist nicht auf dem Server oder hat keine Leitungsrechte.", False)
            lead_name = str(member.display_name)[:80]
    actor = str(ctx.user.get("global_name") or ctx.user.get("username") or "Team")
    try:
        result = interviews.schedule(
            apps, app_id, start=when, minutes=minutes, lead_id=lead_id, lead_name=lead_name, actor_id=str(ctx.user["id"]), actor_name=actor,
            save=lambda data: ws.save_json(ws.APPS_FILE, data), db=ws.pulse_db, expected_revision=form.get("expected_revision"),
            load=lambda: ws.load_json(ws.APPS_FILE, {}))
    except interviews.InterviewConflict as exc:
        ws.log_audit(actor, ctx.user["id"], "Bewerbungsgespräch: Terminkonflikt abgelehnt", f"{app_id} · {len(exc.conflicts)} Konflikt(e)")
        return ws.back(target, interviews.describe_conflicts(exc.conflicts, ws.now_de().tzinfo), False)
    except interviews.InterviewError as exc:
        return ws.back(target, str(exc), False)
    termin = ws._interview_local(when)
    if result["action"] == "unchanged":
        return ws.back(target, "Der Termin ist unverändert.", True)
    moved = result["action"] == "moved"
    item = result["item"]
    revision = interviews.revision(item)
    ws._interview_notify_team(app_id, result["notify"], "🎙️ Bewerbungsgespräch verschoben" if moved else "🎙️ Bewerbungsgespräch geplant",
                           f"{item.get('name') or app_id} am {termin}", f"slot{revision}")
    sent = await ws._interview_dm(request, item.get("user_id"), "rescheduled" if moved else "scheduled", id=app_id, termin=termin,
                               actor=(str(ctx.user["id"]), actor))
    ws._interview_record_delivery(app_id, revision, "applicant_notice", sent)
    length = int((result["end"] - result["start"].astimezone(ws._UTC)).total_seconds() // 60)
    ws.log_audit(actor, ctx.user["id"], "Bewerbungsgespräch verschoben" if moved else "Bewerbungsgespräch geplant",
              f"{app_id} · {termin} · {length} Min." + (f" · vorher {ws._interview_local(result['old_start'])}" if moved and result.get("old_start") else ""))
    return ws.back(target, f"Gesprächstermin {termin} gespeichert" + ("" if sent else " – DM an den Bewerber nicht zustellbar") + ".", sent)


@router.post("/applications/interview-cancel")
async def application_interview_cancel(request: ws.Request, user_session: str = ws.Cookie(None)):
    """#99: cancel an interview – calendar entry removed, no further reminders, applicant informed once."""
    import pulse_interviews as interviews
    ctx = ws.auth(request, user_session, perm=None)
    if not ws._interview_staff(ctx):
        raise ws.HTTPException(status_code=403, detail="Dir fehlt die Berechtigung für Bewerbungen.")
    form = await request.form()
    app_id = str(form.get("app_id") or "")
    target = f"/applications#app-{app_id}"
    apps = ws.load_json(ws.APPS_FILE, {})
    item = apps.get(app_id) if isinstance(apps, dict) else None
    if not isinstance(item, dict) or (item.get("guild_id") not in (None, "") and str(item.get("guild_id")) != str(ctx.guild.id)):
        return ws.back("/applications", "Bewerbung wurde nicht gefunden.", False)
    actor = str(ctx.user.get("global_name") or ctx.user.get("username") or "Team")
    try:
        result = interviews.cancel(apps, app_id, actor_id=str(ctx.user["id"]), actor_name=actor, save=lambda data: ws.save_json(ws.APPS_FILE, data),
                                   db=ws.pulse_db, reason=str(form.get("reason") or ""), expected_revision=form.get("expected_revision"),
                                   load=lambda: ws.load_json(ws.APPS_FILE, {}))
    except interviews.InterviewError as exc:
        return ws.back(target, str(exc), False)
    termin = ws._interview_local(result["old_start"]) if result.get("old_start") else ""
    item = result["item"]
    revision = interviews.revision(item)
    ws._interview_notify_team(app_id, result["notify"], "🎙️ Bewerbungsgespräch abgesagt", f"{item.get('name') or app_id} ({termin})", f"cancel{revision}")
    sent = await ws._interview_dm(request, item.get("user_id"), "cancelled", id=app_id, actor=(str(ctx.user["id"]), actor))
    ws._interview_record_delivery(app_id, revision, "applicant_notice", sent)
    ws.log_audit(actor, ctx.user["id"], "Bewerbungsgespräch abgesagt", f"{app_id} · {termin}")
    return ws.back(target, "Gesprächstermin abgesagt." + ("" if sent else " – DM an den Bewerber nicht zustellbar."), sent)


@router.post("/applications/templates")
async def application_templates_save(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_app_comms
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    form = await request.form()
    actor_name = str(ctx.user.get("global_name") or "")
    pulse_app_comms.save({key: form.get(f"tpl_{key}", "") for key in pulse_app_comms.DEFAULTS}, actor=actor_name)
    try:
        pulse_app_comms.sync_library(str(ctx.guild.id), ctx.perms, str(ctx.user["id"]), actor_name)
    except Exception as exc:  # noqa: BLE001 - the legacy editor save remains successful if library sync is unavailable
        print(f"⚠️ Bewerber-Vorlagen konnten nicht in die zentrale Bibliothek gespiegelt werden: {type(exc).__name__}")
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Bewerber-Nachrichten geändert", "Vorlagen")
    return ws.back("/applications/config", "Vorlagen gespeichert.")


@router.post("/applications/templates/restore")
async def application_templates_restore(request: ws.Request, user_session: str = ws.Cookie(None)):
    """#103: restore an earlier version of one applicant message (admins only)."""
    import pulse_app_comms
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    form = await request.form()
    key, _, number = str(form.get("restore") or "").partition(":")
    try:
        restored_text = pulse_app_comms.restore(key, int(number or 0), actor=str(ctx.user.get("global_name") or ""))
    except (ValueError, TypeError):
        return ws.back("/applications/config", "Diese Vorlagenversion gibt es nicht.", False)
    try:
        # Keep central edits to other applicant-message scopes intact when one legacy version is restored.
        current_values = pulse_app_comms.load_for_guild(str(ctx.guild.id), ctx.perms)
        current_values[key] = restored_text
        pulse_app_comms.sync_library(str(ctx.guild.id), ctx.perms, str(ctx.user["id"]),
                                     str(ctx.user.get("global_name") or ""), values=current_values)
    except Exception as exc:  # noqa: BLE001 - restore is already stored in the legacy version history
        print(f"⚠️ Wiederhergestellte Bewerber-Vorlage konnte nicht gespiegelt werden: {type(exc).__name__}")
    ws.log_audit(ctx.user.get("global_name"), ctx.user["id"], "Bewerber-Nachricht wiederhergestellt", f"{key} v{number}")
    return ws.back("/applications/config", "Vorlagenversion wiederhergestellt.")


def send_stale_application_reminders() -> int:
    """#101: dashboard reminder (once per day and person, via the notification dedupe) to the assigned reviewers
    of applications that wait too long. Internal notifications only - no Discord message, no retry loop."""
    import pulse_recruiting_stats as rs
    apps = ws.load_json(ws.APPS_FILE, {})
    sent = 0
    for row in rs.stale_applications(apps if isinstance(apps, dict) else {}, ws.now_de().replace(tzinfo=None)):
        label = "wartet auf Prüfung" if row["status"] == "pending" else "wartet auf Entscheidung nach Gespräch"
        for person in row["reviewers"]:
            try:
                ws.pulse_db.notify(person, "📝 Bewerbung überfällig", f"{row['name']} {label} (seit {row['days']} Tagen).",
                                "warning", "/applications", f"app-stale:{row['id']}:{person}", 86400)
                sent += 1
            except Exception as exc:  # noqa: BLE001
                print(f"⚠️ Bewerbungs-Erinnerung fehlgeschlagen: {type(exc).__name__}")
    return sent


async def send_interview_reminders(bot) -> int:
    """BOT-10/#99: called by the existing automation loop. Reminder ≤ 1 h before (applicant DM + team), team heads-up
    ≤ 24 h before. Each is claimed in the record *before* sending, so a slow or failing DM is never repeated."""
    import pulse_app_comms
    import pulse_interviews as interviews
    guild = bot.get_guild(ws.GUILD_ID) if bot else None
    now_utc = ws.datetime.now(ws._UTC)
    try:  # appointments of applications decided in the meantime, calendar rows without an application
        interviews.reconcile(ws.load_json(ws.APPS_FILE, {}), save=lambda data: ws.save_json(ws.APPS_FILE, data), db=ws.pulse_db, now=now_utc)
    except Exception as exc:
        print(f"⚠️ Interview-Kalenderabgleich fehlgeschlagen: {type(exc).__name__}")
    sent_reminders = 0
    for app_id, kind in interviews.due_notices(ws.load_json(ws.APPS_FILE, {}), now_utc):
        apps = ws.load_json(ws.APPS_FILE, {})
        item = apps.get(app_id)
        if not isinstance(item, dict) or (app_id, kind) not in interviews.due_notices({app_id: item}, now_utc):
            continue
        item["interview_heads_up"] = True
        if kind == "reminder":
            item["interview_reminded"] = True
        ws.save_json(ws.APPS_FILE, apps)  # claim first: no double sending, no retry storm
        span = interviews.window(item)
        local = span[0].astimezone(ws.now_de().tzinfo) if span else None
        who = item.get("name") or app_id
        revision = interviews.revision(item)
        if kind == "heads_up":
            ws._interview_notify_team(app_id, interviews.team_ids(item), "🎙️ Bewerbungsgespräch bevorstehend",
                                   f"{who} am {local.strftime('%d.%m. %H:%M') if local else ''}", f"headsup{revision}")
            continue
        termin = local.strftime("%H:%M") if local else ""
        import pulse_app_journal
        ok, reason = False, "dm_not_delivered"
        resolved = pulse_app_comms.resolve_for_guild("reminder", getattr(guild, "id", None),
                                                     server=getattr(guild, "name", "dem Server"), id=app_id, termin=termin)
        text = resolved["text"]
        try:
            user = (guild.get_member(int(item.get("user_id"))) if guild else None) or await bot.fetch_user(int(item.get("user_id")))
            ok = bool(await ws.send_dm_notification(user, text))
        except (ws.discord.HTTPException, TypeError, ValueError, AttributeError):
            ok, reason = False, "user_not_found"  # recorded below; never retried
        pulse_app_journal.record_safe(app_id, "reminder", "sent" if ok else "failed", text, detail="" if ok else reason,
                                      actor_id="0", actor_name="System", template_ref=resolved["template_ref"])
        ws._interview_notify_team(app_id, interviews.team_ids(item), "🎙️ Bewerbungsgespräch gleich", f"{who} um {termin}", f"remind{revision}", 7200)
        ws._interview_record_delivery(app_id, revision, "applicant_reminder", ok)
        sent_reminders += 1
    return sent_reminders


@router.post("/applications/review")
async def save_application_review(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None)
    can_manage = ws.can_review_applications(ctx)
    if not can_manage:
        raise ws.HTTPException(status_code=403, detail="Dir fehlt die Berechtigung, Bewerbungen zu bewerten.")

    form = await request.form()
    app_id = str(form.get("app_id") or "").strip()
    apps = ws.load_json(ws.APPS_FILE, {})
    item = apps.get(app_id) if isinstance(apps, dict) else None
    if not isinstance(item, dict):
        return ws.back("/applications", "Bewerbung wurde nicht gefunden.", False)
    if item.get("status") not in {"pending", "interview"}:
        return ws.back("/applications", "Abgeschlossene Bewerbungen können nicht mehr bewertet werden.", False)

    ratings = {}
    for criterion_key, criterion_label in ws.APPLICATION_REVIEW_CRITERIA:
        try:
            score = int(str(form.get(f"rating_{criterion_key}") or "").strip())
        except (TypeError, ValueError):
            return ws.back("/applications", f"Bitte bewerte „{criterion_label}“.", False)
        if score not in range(1, 6):
            return ws.back("/applications", f"Ungültiger Wert für „{criterion_label}“.", False)
        ratings[criterion_key] = score

    reviewer_id = str(ctx.user.get("id") or "")
    if not reviewer_id:
        raise ws.HTTPException(status_code=403, detail="Die Reviewer-ID konnte nicht ermittelt werden.")
    reviewer_name = str(ctx.user.get("global_name") or ctx.user.get("username") or "Teammitglied")[:80]
    notes = str(form.get("review_notes") or "").strip()[:1000]
    reviews = item.setdefault("reviews", {})
    if not isinstance(reviews, dict):
        reviews = {}
        item["reviews"] = reviews
    reviews[reviewer_id] = {
        "reviewer_id": reviewer_id,
        "reviewer_name": reviewer_name,
        "ratings": ratings,
        "notes": notes,
        "updated_at": ws.now_de().strftime("%d.%m.%Y %H:%M"),
    }
    import pulse_application_review as app_review
    recommendation = app_review.normalize_recommendation(form.get("recommendation"))
    if recommendation:
        reviews[reviewer_id]["recommendation"] = recommendation
    ws.save_json(ws.APPS_FILE, apps)
    average = sum(ratings.values()) / len(ratings)
    ws.log_audit(
        reviewer_name,
        reviewer_id,
        "Bewerbung bewertet",
        f"{item.get('name', 'Unbekannt')} · {item.get('career_label', 'Laufbahn unbekannt')} · eigener Score {average:.1f}/5",
    )
    return ws.back("/applications", f"Bewertung gespeichert: {average:.1f}/5. Deine Bewertung bleibt separat von der anderer Reviewer.")



@router.post("/applications/assign")
async def assign_application_reviewers(request: ws.Request, user_session: str = ws.Cookie(None)):
    """Audit #96: leadership assigns up to MAX_ASSIGNED reviewers; existing reviews stay untouched."""
    import pulse_application_review as app_review
    ctx = ws.auth(request, user_session, perm=None)
    if not ws.pulse_policy.can(ctx.perms, "application.assign_reviewers"):
        raise ws.HTTPException(status_code=403, detail="Prüfer zuweisen darf nur die Leitung.")
    form = await request.form()
    app_id = str(form.get("app_id") or "").strip()
    import pulse_board
    app_return = pulse_board.safe_return(form.get("return_to"))
    apps = ws.load_json(ws.APPS_FILE, {})
    item = apps.get(app_id) if isinstance(apps, dict) else None
    if not isinstance(item, dict) or (item.get("guild_id") not in (None, "") and str(item.get("guild_id")) != str(ctx.guild.id)):
        return ws.back(app_return, "Bewerbung wurde nicht gefunden.", False)
    stale_message = pulse_board.stale_reason(item, form.get("expected_status"))
    if stale_message:
        return ws.back(app_return, stale_message, False)
    if item.get("status") not in app_review.OPEN_STATUSES:
        return ws.back(app_return, "Abgeschlossenen Bewerbungen können keine Prüfer mehr zugewiesen werden.", False)
    chosen = []
    for raw_id in form.getlist("reviewer_ids")[: app_review.MAX_ASSIGNED + 1]:
        member = ctx.guild.get_member(int(raw_id)) if str(raw_id).isdigit() else None
        if member is None or getattr(member, "bot", False):
            return ws.back(app_return, "Eine ausgewählte Person ist nicht auf dem Server.", False)
        member_perms, _ = ws.compute_perms(ctx.guild, member.id, ws.load_config())
        if not ws.pulse_policy.can(member_perms, "application.manage"):
            return ws.back(app_return, f"{member.display_name} darf keine Bewerbungen prüfen.", False)
        if str(member.id) == str(item.get("user_id")):
            return ws.back(app_return, "Bewerber dürfen ihre eigene Bewerbung nicht prüfen.", False)
        chosen.append((str(member.id), member.display_name))
    actor_name = str(ctx.user.get("global_name") or ctx.user.get("username") or "Leitung")[:80]
    try:
        assigned = app_review.assign(item, chosen, actor_name, ws.now_de().strftime("%d.%m.%Y %H:%M"))
    except ValueError as exc:
        return ws.back(app_return, str(exc), False)
    ws.save_json(ws.APPS_FILE, apps)
    for entry in assigned:
        try:
            ws.pulse_db.notify(entry["reviewer_id"], "📝 Bewerbung zugewiesen", f"{item.get('name', 'Bewerbung')} wartet auf deine Bewertung.",
                            "info", "/applications", f"app-assign:{app_id}:{entry['reviewer_id']}", 86400)
        except Exception as exc:
            print(f"⚠️ Zuweisungs-Benachrichtigung fehlgeschlagen: {type(exc).__name__}")
    ws.log_audit(actor_name, ctx.user["id"], "Bewerbung zugewiesen", f"{item.get('name', 'Unbekannt')} → {', '.join(n for _, n in chosen)}")
    return ws.back(app_return, f"{len(assigned)} Prüfer zugewiesen.")


@router.post("/applications/review-policy")
async def save_application_review_policy(request: ws.Request, user_session: str = ws.Cookie(None)):
    import pulse_application_review as app_review
    ctx = ws.auth(request, user_session, perm=None, admin=True)
    form = await request.form()
    try:
        minimum = int(str(form.get("min_reviews") or "0").strip())
    except ValueError:
        return ws.back("/applications", "Bitte eine ganze Zahl angeben.", False)
    if not 0 <= minimum <= app_review.MAX_MIN_REVIEWS:
        return ws.back("/applications", f"Die Mindestzahl muss zwischen 0 und {app_review.MAX_MIN_REVIEWS} liegen (0 = keine Vorgabe).", False)
    ws.pulse_db.set_setting(app_review.POLICY_KEY, {"min_reviews": minimum})
    ws.log_audit(str(ctx.user.get("global_name") or ctx.user.get("username")), ctx.user["id"], "Bewerbungs-Prüfpolicy geändert", f"Mindestbewertungen: {minimum}")
    return ws.back("/applications", "Policy gespeichert.")


@router.get("/applications/statistik", response_class=ws.HTMLResponse)
async def application_stats_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    """#102: recruiting statistics (recruiting staff only); ``?days=30|90|365`` limits the period."""
    ctx = ws.auth(request, user_session, perm=None)
    if not ws.can_review_applications(ctx):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für Bewerbungen.")
    import pulse_recruiting_stats as rs
    raw = str(request.query_params.get("days") or "")
    days = int(raw) if raw in ("30", "90", "365") else None
    apps = ws.load_json(ws.APPS_FILE, {})
    data = rs.compute(apps if isinstance(apps, dict) else {}, ws.now_de().replace(tzinfo=None), days)

    def hours(block):
        if not block["n"]:
            return "–"
        return (f'Ø {block["avg_h"]} h · Median {block["median_h"]} h · max. {block["max_h"]} h '
                f'<span class="text-slate-400">(n={block["n"]})</span>')

    def pct(value):
        return "–" if value is None else f"{value} %"
    d, c = data["durations"], data["conversion"]
    tiles = "".join(
        f'<div class="{ws.CARD} p-4"><div class="text-[11px] text-slate-400">{ws.esc(label)}</div><div class="text-xl font-bold">{ws.esc(str(value))}</div></div>'
        for label, value in (("Bewerbungen", data["total"]), ("Offen", data["status"]["pending"] + data["status"]["interview"]),
                             ("Angenommen", data["status"]["hired"]), ("Abgelehnt", data["status"]["rejected"])))
    rows = "".join(f'<tr><td class="py-1 pr-3">{ws.esc(r["name"])}</td><td>{r["assigned"]}</td><td>{r["reviewed"]}</td><td>{pct(r["completion_pct"])}</td></tr>'
                   for r in data["reviewers"]) or '<tr><td colspan="4" class="text-slate-400 py-2">Keine Zuweisungen im Zeitraum.</td></tr>'
    nav = " · ".join(f'<a class="underline" href="/applications/statistik{q}">{label}</a>'
                     for q, label in (("", "Gesamt"), ("?days=30", "30 Tage"), ("?days=90", "90 Tage"), ("?days=365", "1 Jahr")))
    body = (f'<div class="max-w-3xl space-y-4"><div class="flex flex-wrap items-center justify-between gap-3"><h1 class="text-2xl font-bold">Recruiting-Statistik</h1>'
            f'<a href="/applications" class="px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700">← Zur Bewerbungsübersicht</a></div>'
            f'<p class="text-xs text-slate-400">Zeitraum: {nav}. Durchschnitte sind Richtwerte und nennen die Zahl der zugrunde liegenden Bewerbungen.</p>'
            f'<div class="grid grid-cols-2 sm:grid-cols-4 gap-3">{tiles}</div>'
            f'<div class="{ws.CARD} p-4 text-xs space-y-1"><div>Bis zum Gespräch gekommen: <b>{pct(c["interview_pct"])}</b> · '
            f'Angenommen (von entschieden): <b>{pct(c["hired_of_decided_pct"])}</b> · Angenommen (von allen): <b>{pct(c["hired_of_total_pct"])}</b></div>'
            f'<div>Wartezeit bis Einladung: {hours(d["to_invite"])}</div><div>Dauer bis Entscheidung: {hours(d["to_decision"])}</div>'
            f'<div>Gespräch bis Entscheidung: {hours(d["interview_to_decision"])}</div><div>Alter offener Bewerbungen: {hours(d["open_age"])}</div></div>'
            f'<div class="{ws.CARD} p-4 overflow-x-auto"><h2 class="text-sm font-bold mb-2">Prüfer-Auslastung</h2><table class="text-xs w-full text-left">'
            f'<thead><tr class="text-slate-400"><th>Prüfer</th><th>Zugewiesen</th><th>Bewertet</th><th>Quote</th></tr></thead><tbody>{rows}</tbody></table></div></div>')
    return ws.render_page("Recruiting-Statistik", ctx, "apps", body)


@router.get("/applications/journal/{app_id}", response_class=ws.HTMLResponse)
async def application_comm_journal_page(app_id: str, request: ws.Request, user_session: str = ws.Cookie(None)):
    """#100: read-only communication journal of one application (recruiting staff only)."""
    ctx = ws.auth(request, user_session, perm=None)
    if not ws.can_review_applications(ctx):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für Bewerbungen.")
    apps = ws.load_json(ws.APPS_FILE, {})
    if not isinstance(apps, dict) or app_id not in apps:
        raise ws.HTTPException(status_code=404, detail="Bewerbung nicht gefunden.")
    import pulse_app_journal
    rows = pulse_app_journal.entries(app_id, limit=pulse_app_journal.MAX_LIST, newest_first=False)
    check = pulse_app_journal.verify(app_id)
    verdict = ('<span class="text-emerald-600 dark:text-emerald-400">Verkettung geprüft – unverändert</span>' if check["ok"] else
               f'<span class="text-rose-600 dark:text-rose-400">Prüfung fehlgeschlagen ab Eintrag {check["broken_at"]}: {ws.esc(check["reason"])}</span>')
    cards = "".join(
        f'<div class="{ws.CARD} p-4 space-y-1"><div class="flex flex-wrap items-center justify-between gap-2 text-xs">'
        f'<b>#{int(r["seq"])} · {ws.esc(r["kind"])}</b><span class="{ws.BADGE_OK if r["outcome"] == "sent" else ws.BADGE_BAD} rounded-full border px-2 py-0.5">'
        f'{"zugestellt" if r["outcome"] == "sent" else "fehlgeschlagen: " + ws.esc(r["detail"])}</span></div>'
        f'<div class="text-[11px] text-slate-500">{ws.esc(r["at"])} · {ws.esc(r["actor_name"] or "System")}</div>'
        f'<div class="text-xs whitespace-pre-wrap text-slate-700 dark:text-slate-200">{ws.esc(r["text"] or "")}</div></div>'
        for r in rows) or '<p class="text-xs text-slate-500">Noch keine Nachrichten an diese Person protokolliert.</p>'
    body = (f'<div class="max-w-3xl space-y-4"><div class="flex flex-wrap items-center justify-between gap-3">'
            f'<h1 class="text-2xl font-bold">Kommunikationsjournal {ws.esc(app_id)}</h1>'
            f'<a href="/applications" class="px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700">← Zur Bewerbungsübersicht</a></div>'
            f'<p class="text-xs">{verdict}</p>{cards}</div>')
    return ws.render_page("Kommunikationsjournal", ctx, "apps", body)


@router.get("/applications/config", response_class=ws.HTMLResponse)
async def application_modules_config_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None)
    can_manage = ws.can_review_applications(ctx)
    if not can_manage:
        raise ws.HTTPException(status_code=403, detail="Dir fehlt die Berechtigung, Bewerbungsmodule zu verwalten.")

    states = ws.application_module_states(ctx.config)
    module_cards = []
    for key, career in ws.APPLICATION_CAREERS.items():
        enabled = states.get(key, True)
        checkbox = "checked" if enabled else ""
        status_class = "text-emerald-600 dark:text-emerald-400" if enabled else "text-amber-600 dark:text-amber-300"
        status_label = "Aktiv" if enabled else "Pausiert"
        module_cards.append(
            f'<label class="{ws.CARD} p-5 flex items-start gap-4 cursor-pointer hover:border-indigo-400 transition">'
            f'<input type="checkbox" name="module_{ws.esc(key)}" value="1" {checkbox} class="mt-1 h-4 w-4 accent-indigo-600">'
            f'<span class="flex-1 min-w-0"><span class="flex flex-wrap items-center gap-2 font-bold">{ws.esc(career["label"])}'
            f'<span class="text-[10px] {status_class}">{status_label}</span></span>'
            f'<span class="block text-xs text-slate-500 dark:text-slate-400 mt-2">{ws.esc(career["description"])}</span>'
            f'<span class="block text-[10px] text-slate-400 mt-3">{len(career["questions"])} automatische Testfragen · '
            f'{len(ws.APPLICATION_PRACTICAL_TASKS.get(key, []))} manuell geprüfte Praxisaufgaben</span></span></label>'
        )
    body = f"""
    <div class="max-w-3xl space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-3">
            <div><h1 class="text-2xl font-bold text-slate-900 dark:text-white">Bewerbungsmodule</h1>
            <p class="text-xs text-slate-500 dark:text-slate-400 mt-2">Schalte jede Laufbahn unabhängig frei oder pausiere sie, ohne bestehende Bewerbungen zu löschen.</p></div>
            <a href="/applications" class="px-3.5 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700">← Zur Bewerbungsübersicht</a>
        </div>
        <form action="/applications/config" method="post" class="space-y-4">
            <div class="grid gap-3">{"".join(module_cards)}</div>
            <div class="rounded-2xl bg-indigo-500/10 border border-indigo-500/20 p-4 text-xs text-slate-500 dark:text-slate-300">
                Ausgeschaltete Module verschwinden aus der öffentlichen Auswahl. Direkte Links und manipulierte Einreichungen werden serverseitig blockiert. Bereits eingereichte Bewerbungen bleiben erhalten.
            </div>
            <button class="bg-indigo-600 hover:bg-indigo-500 text-white font-semibold px-5 py-3 rounded-xl">Änderungen speichern</button>
        </form>
    </div>
    """
    body += ws.application_templates_section(ctx)  # BOT-10
    return ws.render_page("Bewerbungsmodule", ctx, "apps", body)


@router.post("/applications/config")
async def save_application_modules_config(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None)
    can_manage = ws.can_review_applications(ctx)
    if not can_manage:
        raise ws.HTTPException(status_code=403, detail="Dir fehlt die Berechtigung, Bewerbungsmodule zu verwalten.")

    form = await request.form()
    states = {key: bool(form.get(f"module_{key}")) for key in ws.APPLICATION_CAREERS}
    ctx.config["application_modules"] = states
    ws.save_json(ws.CONFIG_FILE, ctx.config)
    enabled_count = sum(states.values())
    ws.log_audit(
        ctx.user.get("global_name") or ctx.user.get("username") or "Unbekannt",
        str(ctx.user.get("id") or ""),
        "Bewerbungsmodule geändert",
        ", ".join(f"{ws.APPLICATION_CAREERS[key]['label']}: {'aktiv' if enabled else 'pausiert'}" for key, enabled in states.items()),
    )
    return ws.back("/applications/config", f"Bewerbungsmodule gespeichert: {enabled_count} von {len(states)} aktiv.")




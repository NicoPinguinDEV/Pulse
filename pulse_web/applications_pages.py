"""Applications pages routes and helpers."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

@router.get("/applications", response_class=ws.HTMLResponse)
async def applications_page(request: ws.Request, user_session: str = ws.Cookie(None)):
    ctx = ws.auth(request, user_session, perm=None)
    if not ws.pulse_policy.can(ctx.perms, "application.view"):
        raise ws.HTTPException(status_code=403, detail="Dafür fehlt dir die Berechtigung für Bewerbungen.")
    uid = ctx.user["id"]
    show_history = request.query_params.get("view") == "history"
    can_review = ws.can_review_applications(ctx)
    can_decide = can_review
    apps = ws.load_json(ws.APPS_FILE, {})

    active_application_statuses = {"pending", "interview"}
    items = [(k, v) for k, v in apps.items() if (v.get("status") not in active_application_statuses) == show_history]
    items.reverse()  # neueste zuerst

    apps_html = ""
    import pulse_shared.utils.application_duplicates as duplicate_detection
    duplicate_index = duplicate_detection.build_duplicate_index(apps) if can_review else {}
    import pulse_application_review as app_review
    review_leadership = ws.pulse_policy.can(ctx.perms, "application.assign_reviewers")
    reviewer_candidates: list[tuple[str, str]] = []
    reviewer_load: dict = {}
    if can_review and review_leadership and not show_history:
        for member in list(getattr(ctx.guild, "members", []) or [])[:500]:
            if getattr(member, "bot", False):
                continue
            try:
                member_perms, _ = ws.compute_perms(ctx.guild, member.id, ws.load_config())
            except Exception:
                continue
            if ws.pulse_policy.can(member_perms, "application.manage"):
                reviewer_candidates.append((str(member.id), str(getattr(member, "display_name", member.id))[:80]))
        reviewer_load = app_review.workload(apps, [rid for rid, _ in reviewer_candidates])
    review_policy = app_review.normalize_policy(ws.get_setting_safe(app_review.POLICY_KEY))
    interview_leads = (ws._interview_lead_candidates(ctx.guild)
                       if can_decide and not show_history and any(v.get("status") == "interview" for _, v in items) else [])
    for app_id, item in items:
        duplicate_notice = (
            duplicate_detection.render_duplicate_notice(
                apps, app_id, ws.esc, duplicate_index=duplicate_index,
            )
            if can_review else ""
        )
        up, down = item.get("upvotes", []), item.get("downvotes", [])
        voted_up, voted_down = uid in up, uid in down
        career_summary = (
            f'<span class="rounded-full bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 px-2.5 py-1">🧭 Laufbahn: {ws.esc(item.get("career_label") or "Nicht angegeben")}</span>'
        )
        test_summary = ""
        test_review_html = ""
        if can_review and item.get("test_percent") is not None:
            test_passed = bool(item.get("test_passed"))
            test_badge_class = ws.BADGE_OK if test_passed else ws.BADGE_BAD
            test_status_label = "Richtwert erreicht" if test_passed else "Richtwert nicht erreicht"
            test_summary = (
                f'<span class="rounded-full border px-2.5 py-1 {test_badge_class}">'
                f'🧪 Online-Test: {int(item.get("test_score", 0))}/{int(item.get("test_total", 0))} '
                f'({int(item.get("test_percent", 0))} %) · {test_status_label}</span>'
            )
            detail_parts = []
            for index, detail in enumerate(item.get("test_details", []), start=1):
                correct_answer_html = ""
                if not detail.get("correct"):
                    correct_answer_html = (
                        f'<p class="text-emerald-600 dark:text-emerald-400">'
                        f'Richtige Antwort: {ws.esc(detail.get("correct_answer", "—"))}</p>'
                    )
                detail_parts.append(
                    f'<div class="rounded-xl bg-slate-50 dark:bg-[#0b0e14] border border-slate-200 dark:border-slate-800 p-3 space-y-1">'
                    f'<p class="font-semibold">{index}. {ws.esc(detail.get("question", ""))}</p>'
                    f'<p class="text-slate-600 dark:text-slate-300">Antwort: {ws.esc(detail.get("selected_answer", "—"))} '
                    f'{"✅" if detail.get("correct") else "❌"}</p>'
                    f'{correct_answer_html}</div>'
                )
            if detail_parts:
                test_review_html = (
                    f'<details class="mt-3"><summary class="cursor-pointer text-xs font-semibold text-indigo-600 dark:text-indigo-300">'
                    f'Online-Testantworten anzeigen</summary><div class="grid gap-2 mt-3">{"".join(detail_parts)}</div></details>'
                )
        # #135: structured overview for reviewers only – facts and quotes, never a rating or recommendation.
        application_summary_html = ws.pulse_summaries.application_summary_html(item) if can_review else ""
        practical_answers = item.get("practical_answers", []) if can_review else []
        practical_review_html = ""
        if practical_answers:
            practical_parts = []
            for practical_index, detail in enumerate(practical_answers, start=1):
                practical_parts.append(
                    '<div class="rounded-xl bg-slate-50 dark:bg-[#0b0e14] border border-slate-200 dark:border-slate-800 p-3 space-y-2">'
                    f'<p class="font-bold">{practical_index}. {ws.esc(detail.get("title", "Praxisaufgabe"))}</p>'
                    f'<p class="text-slate-600 dark:text-slate-300">{ws.esc(detail.get("prompt", ""))}</p>'
                    f'<div class="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-3 whitespace-pre-wrap break-words">{ws.esc(detail.get("answer", ""))}</div>'
                    f'<p class="text-[10px] text-amber-600 dark:text-amber-300">Prüfhilfe: {ws.esc(detail.get("review_guide", ""))}</p>'
                    '</div>'
                )
            practical_review_html = (
                '<details class="mt-3"><summary class="cursor-pointer text-xs font-semibold text-amber-600 dark:text-amber-300">'
                'Praxisaufgaben prüfen · manuelle Bewertung erforderlich</summary><div class="grid gap-2 mt-3">'
                + "".join(practical_parts) + '</div></details>'
            )

        reviews = app_review.visible_reviews(item, uid, review_leadership) if can_review else {}
        own_review_done = str(uid) in app_review.completed_reviews(item)
        all_scores = [
            int(value)
            for review in reviews.values() if isinstance(review, dict)
            for value in (review.get("ratings", {}) or {}).values()
            if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5
        ]
        if all_scores:
            review_average = sum(all_scores) / len(all_scores)
            review_summary_html = (
                f'<span class="rounded-full border border-violet-500/25 bg-violet-500/10 px-2.5 py-1 text-violet-700 dark:text-violet-300">'
                f'★ Team-Score: {review_average:.1f}/5 · {len(reviews)} Review(s)</span>'
            )
        else:
            blind_note = ("Bewertungen anderer werden nach deiner eigenen Bewertung sichtbar"
                          if can_review and not own_review_done and app_review.completed_reviews(item) else "Noch keine strukturierte Team-Bewertung")
            review_summary_html = (
                '<span class="rounded-full border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-slate-500">'
                + ws.esc(blind_note) + '</span>'
            )
        assignment_html = ""
        if can_review and not show_history:
            progress = app_review.progress(item)
            names = ", ".join(ws.esc(a["reviewer_name"] or a["reviewer_id"]) for a in app_review.assignments(item)) or "niemand zugewiesen"
            tally = ""
            if review_leadership and progress["tally"]:
                tally = " · Empfehlungen: " + ", ".join(f"{ws.esc(app_review.RECOMMENDATIONS[k])} {v}" for k, v in sorted(progress["tally"].items()))
            gate = f' · Entscheidung ab {review_policy["min_reviews"]} Bewertungen' if review_policy["min_reviews"] else ""
            assignment_html = (f'<span class="rounded-full border border-sky-500/25 bg-sky-500/10 px-2.5 py-1 text-sky-700 dark:text-sky-300">'
                               f'👥 Prüfer: {names} · {progress["completed"]} Bewertung(en){tally}{gate}</span>')
            if review_leadership and reviewer_candidates:
                current = {a["reviewer_id"] for a in app_review.assignments(item)}
                suggestion = set(app_review.suggest(apps, [rid for rid, _ in reviewer_candidates], 2, exclude=[str(item.get("user_id"))]))
                options = "".join(
                    f'<option value="{ws.esc(rid)}" {"selected" if rid in current else ""}>{ws.esc(name)} · Last {int(reviewer_load.get(rid, 0))}'
                    f'{" · empfohlen" if rid in suggestion and not current else ""}</option>'
                    for rid, name in reviewer_candidates if rid != str(item.get("user_id")))
                assignment_html += (
                    '<details class="mt-2"><summary class="cursor-pointer text-[11px] font-semibold text-sky-600">Prüfer zuweisen</summary>'
                    '<form action="/applications/assign" method="post" class="mt-2 flex flex-wrap gap-2 items-end">'
                    f'<input type="hidden" name="app_id" value="{ws.esc(app_id)}">'
                    f'<select name="reviewer_ids" multiple size="5" required aria-label="Prüfer" class="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-2 text-xs">{options}</select>'
                    f'<button class="rounded-xl bg-sky-600 px-3 py-2 text-xs font-semibold text-white">Zuweisen (max. {app_review.MAX_ASSIGNED})</button></form></details>')
        review_summary_html += assignment_html

        review_form_html = ""
        if can_decide and not show_history and item.get("status") in {"pending", "interview"}:
            my_review = reviews.get(str(uid), {})
            if not isinstance(my_review, dict):
                my_review = {}
            my_ratings = my_review.get("ratings", {})
            if not isinstance(my_ratings, dict):
                my_ratings = {}
            rating_controls = []
            for criterion_key, criterion_label in ws.APPLICATION_REVIEW_CRITERIA:
                selected_value = my_ratings.get(criterion_key)
                choices = '<option value="">Wert wählen …</option>' + "".join(
                    f'<option value="{score}" {"selected" if selected_value == score else ""}>{score} / 5'
                    f' · {("Unter Erwartung", "Ausbaufähig", "Solide", "Stark", "Hervorragend")[score - 1]}</option>'
                    for score in range(1, 6)
                )
                rating_controls.append(
                    f'<label class="block text-[11px] font-semibold">{ws.esc(criterion_label)}'
                    f'<select name="rating_{ws.esc(criterion_key)}" required class="mt-1 w-full rounded-xl border border-slate-200 '
                    f'dark:border-slate-700 bg-white dark:bg-slate-900 p-2 text-xs">{choices}</select></label>'
                )
            review_notes = ws.esc(str(my_review.get("notes") or "")[:1000])
            review_updated = ws.esc(str(my_review.get("updated_at") or "Noch nicht bewertet"))
            review_form_html = (
                '<details class="mt-3 rounded-2xl border border-violet-500/20 p-4">'
                '<summary class="cursor-pointer text-xs font-bold text-violet-600 dark:text-violet-300">Bewertungsmatrix öffnen · 5 Kompetenzen</summary>'
                '<div class="mt-3 space-y-3"><p class="text-[10px] text-slate-500">Bewerte anhand der Antworten und belegbarer Beobachtungen. 1 = Unter Erwartung, 5 = Hervorragend. Deine letzte Bewertung: '
                + review_updated
                + '</p><form action="/applications/review" method="post" class="space-y-3">'
                f'<input type="hidden" name="app_id" value="{ws.esc(app_id)}">'
                f'<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">{"".join(rating_controls)}</div>'
                '<label class="block text-[11px] font-semibold">Deine Empfehlung (optional)'
                '<select name="recommendation" class="mt-1 w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-2 text-xs">'
                '<option value="">Keine Angabe</option>'
                + "".join(f'<option value="{k}" {"selected" if my_review.get("recommendation") == k else ""}>{ws.esc(v)}</option>' for k, v in app_review.RECOMMENDATIONS.items())
                + '</select></label>'
                '<label class="block text-[11px] font-semibold">Interne Beobachtungen (optional)'
                f'<textarea name="review_notes" maxlength="1000" class="mt-1 w-full min-h-24 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-3 text-xs" placeholder="Stärken, offene Punkte, konkrete Beispiele …">{review_notes}</textarea></label>'
                '<button class="rounded-xl bg-violet-600 hover:bg-violet-500 px-4 py-2.5 text-xs font-semibold text-white">Bewertung für mich speichern</button>'
                '</form></div></details>'
            )
        if show_history:
            hired = item.get("status") in {"hired", "accepted"}  # accepted = Altbestand aus früherer Version
            history_label = "✅ Eingestellt" if hired else "❌ Abgelehnt"
            footer = f'<span class="text-xs font-semibold border px-3 py-1 rounded-full {ws.BADGE_OK if hired else ws.BADGE_BAD}">{history_label}{(" von " + ws.esc(item.get("decided_by"))) if item.get("decided_by") else ""}</span>'
        elif item.get("status") == "interview":
            interview_form = f"""
                <form action="/action" method="post" class="flex flex-wrap gap-2 items-center" onsubmit="return confirm('Wurde das verpflichtende Bewerbungsgespräch durchgeführt?');">
                    <input type="hidden" name="action" value="decide_app"><input type="hidden" name="app_id" value="{ws.esc(app_id)}">
                    <select name="hire_role_id" class="{ws.INPUT} py-1.5 text-[11px] w-auto min-w-44" required>
                        <option value="">Team-Einstiegsrolle nach Gespräch wählen…</option>
                        {''.join(f'<option value="{r.id}">{ws.esc(r.name)}</option>' for r in sorted((ctx.guild.get_role(x) for x in ctx.config.get("team_role_ids", []) if str(x) != str(ws.APPLICATION_ROLE_ID)), key=lambda z: z.position if z else -1) if r and r.id != ws.APPLICATION_ROLE_ID)}
                    </select>
                    <input type="text" name="action_reason" maxlength="500" placeholder="Gesprächsnotiz / Entscheidungsgrund..." required class="{ws.INPUT} py-1.5 min-w-56">
                    <button name="decision" value="hire_after_interview" class="bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 text-xs px-3.5 py-1.5 rounded-xl font-semibold transition">✅ Gespräch geführt – einstellen</button>
                    <button name="decision" value="reject_after_interview" class="bg-rose-500/10 hover:bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30 text-xs px-3.5 py-1.5 rounded-xl font-semibold transition">Nach Gespräch ablehnen</button>
                </form>"""
            footer = f'<div class="w-full space-y-3"><span class="inline-flex text-xs font-semibold border px-3 py-1 rounded-full border-amber-500/30 text-amber-600">🎙️ Bewerbungsgespräch erforderlich · noch keine Einstellung</span>{ws.interview_slot_html(app_id, item, interview_leads) if can_decide else ""}{interview_form if can_decide else ""}</div>'
        else:
            decide = f"""
                <form action="/action" method="post" class="flex flex-wrap gap-2 items-center" onsubmit="return confirm('Bewerber zum verpflichtenden Bewerbungsgespräch einladen?');">
                    <input type="hidden" name="action" value="decide_app"><input type="hidden" name="app_id" value="{ws.esc(app_id)}">
                    <input type="text" name="action_reason" maxlength="500" placeholder="Grund für Einladung oder Ablehnung..." required class="{ws.INPUT} py-1.5 min-w-56">
                    <button name="decision" value="accept" class="bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30 text-xs px-3.5 py-1.5 rounded-xl font-semibold transition">🎙️ Zum Bewerbungsgespräch einladen</button>
                    <button name="decision" value="reject" class="bg-rose-500/10 hover:bg-rose-500/20 text-rose-600 dark:text-rose-400 border border-rose-500/30 text-xs px-3.5 py-1.5 rounded-xl font-semibold transition">Ablehnen</button>
                </form>""" if can_decide else ""
            footer = f"""
                <form action="/action" method="post" class="flex gap-2">
                    <input type="hidden" name="action" value="vote_app"><input type="hidden" name="app_id" value="{ws.esc(app_id)}">
                    <button name="vote" value="up" class="{'bg-emerald-600 text-white' if voted_up else 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'} text-xs px-3 py-1.5 rounded-xl transition shadow-sm font-medium">👍 Dafür</button>
                    <button name="vote" value="down" class="{'bg-rose-600 text-white' if voted_down else 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'} text-xs px-3 py-1.5 rounded-xl transition shadow-sm font-medium">👎 Dagegen</button>
                </form>{decide}"""
        apps_html += f"""
        <div id="app-{ws.esc(app_id)}" class="{ws.CARD} p-5 space-y-3.5">
            <div class="flex justify-between items-center">
                <div>
                    <h3 class="font-bold text-slate-900 dark:text-white text-sm">{ws.esc(item.get('name'))}</h3>
                    <span class="text-[10px] text-slate-400 font-mono">{'ID: ' + ws.esc(item.get('user_id')) + ' · ' if can_review else ''}{ws.esc(item.get('created_at'))}</span>
                    <div class="flex flex-wrap gap-2 mt-2 text-[10px]">{career_summary}{test_summary}</div>
                </div>
                <div class="flex items-center gap-2 text-xs font-semibold">
                    <span class="text-emerald-600 dark:text-emerald-400">👍 {len(up)}</span>
                    <span class="text-rose-600 dark:text-rose-400">👎 {len(down)}</span>
                </div>
            </div>
            {duplicate_notice}
            {f'<p class="text-xs text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-[#0b0e14] p-3.5 rounded-xl border border-slate-200 dark:border-slate-800/80 whitespace-pre-wrap break-words">{ws.esc(item.get("text"))}</p>' if can_review else '<p class="text-xs text-slate-500">Motivation, Testantworten und interne Bewertungen sind nur für Recruiting-Berechtigte sichtbar.</p>'}
            {application_summary_html}
            {review_summary_html}
            {test_review_html}
            {practical_review_html}
            {review_form_html}
            <div class="flex flex-wrap justify-between items-center gap-2 pt-2 border-t border-slate-100 dark:border-slate-800/80">{footer}</div>
        </div>"""

    def tab(label, href, active):
        cls = "bg-indigo-600 text-white" if active else "bg-white dark:bg-[#141824] text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-700"
        return f'<a href="{href}" class="px-3.5 py-1.5 rounded-xl text-xs font-semibold {cls}">{label}</a>'

    empty = "Noch keine entschiedenen Bewerbungen." if show_history else "Keine offenen Bewerbungen vorhanden."
    module_settings_link = (
        '<a href="/applications/statistik" class="px-3.5 py-1.5 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700">📊 Statistik</a> <a href="/applications/config" class="px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-indigo-600 text-white">⚙️ Module verwalten</a>'
        if can_decide else ""
    )
    body = f"""
    <div class="flex flex-wrap items-center justify-between gap-3 mb-6 max-w-3xl">
        <h1 class="text-2xl font-bold text-slate-900 dark:text-white">{'Bewerbungs-Verlauf' if show_history else 'Offene Bewerbungen'}</h1>
        <div class="flex flex-wrap gap-2">{module_settings_link}{tab('Offen', '/applications', not show_history)}{tab('Verlauf', '/applications?view=history', show_history)}</div>
    </div>
    <div class="max-w-3xl">{__import__("pulse_views").bar("/applications", ctx.user["id"], request.query_params.multi_items())}</div>
    <div class="space-y-4 max-w-3xl">{apps_html or f"<p class='text-xs text-slate-400 italic {ws.CARD} p-6'>{empty}</p>"}</div>"""
    return ws.render_page("Bewerbungen", ctx, "apps", body)



# BOT-10: UTC for calendar entries and reminder checks (webserver imports no 'timezone' name)
_UTC = __import__("datetime").timezone.utc


def interview_slot_html(app_id: str, item: dict, leads: list | None = None) -> str:
    """BOT-10/#99: set, move or cancel the interview (start, duration, responsible leader, participants overview)."""
    import pulse_interviews as interviews
    tz = ws.now_de().tzinfo
    scheduled = interviews.is_scheduled(item)
    span = interviews.window(item) if scheduled else None
    shown = span[0].astimezone(tz).strftime("%d.%m.%Y %H:%M") if span else ""
    value = span[0].astimezone(tz).strftime("%Y-%m-%dT%H:%M") if span else ""
    minutes = int((span[1] - span[0]).total_seconds() // 60) if span else interviews.DEFAULT_MINUTES
    options = sorted(set(interviews.DURATIONS) | {minutes})
    duration_html = "".join(f'<option value="{m}"{" selected" if m == minutes else ""}>{m} Min.</option>' for m in options)
    current_lead = str(item.get("interview_lead_id") or "")
    lead_list = list(leads or [])
    if current_lead and current_lead not in {rid for rid, _ in lead_list}:
        lead_list.append((current_lead, str(item.get("interview_lead_name") or current_lead)))
    lead_html = '<option value="">– keine –</option>' + "".join(
        f'<option value="{ws.esc(rid)}"{" selected" if rid == current_lead else ""}>{ws.esc(name)}</option>' for rid, name in lead_list
        if rid != str(item.get("user_id")))
    revision = interviews.revision(item)
    people = interviews.participants(item) if scheduled else []
    roles = interviews.ROLE_LABELS
    people_html = ""
    if people:
        people_html = ('<ul class="text-[11px] text-slate-500 flex flex-wrap gap-x-3 gap-y-1" aria-label="Gesprächsteilnehmer">'
                       + "".join(f'<li>{ws.esc(p["name"] or "Unbekannt")} <span class="text-slate-400">({ws.esc(", ".join(roles[r] for r in p["roles"]))})</span></li>' for p in people)
                       + "</ul>")
    notes = ""
    delivery = item.get("interview_delivery") if isinstance(item.get("interview_delivery"), dict) else {}
    for key, label in (("applicant_notice", "Terminnachricht"), ("applicant_reminder", "Erinnerung")):
        if isinstance(delivery.get(key), dict) and not delivery[key].get("ok"):
            notes += f'<span class="text-[11px] text-amber-600" role="status">⚠️ {label} per DM nicht zustellbar</span> '
    if item.get("interview_state") == "cancelled" and not scheduled:
        notes += f'<span class="text-[11px] text-rose-600">Letztes Gespräch abgesagt{(": " + ws.esc(item.get("interview_cancel_reason"))) if item.get("interview_cancel_reason") else ""}</span>'
    cancel_html = ""
    if scheduled:
        cancel_html = (f'<form action="/applications/interview-cancel" method="post" class="flex flex-wrap gap-2 items-center" data-interview-cancel onsubmit="return confirm(\'Gesprächstermin wirklich absagen? Der Bewerber wird benachrichtigt.\');">'
                       f'<input type="hidden" name="app_id" value="{ws.esc(app_id)}"><input type="hidden" name="expected_revision" value="{revision}">'
                       f'<input name="reason" maxlength="200" placeholder="Grund (optional)" aria-label="Grund der Absage" class="{ws.INPUT} py-1.5 w-auto text-xs">'
                       f'<button class="text-xs px-3.5 py-1.5 rounded-xl border border-rose-500/30 text-rose-600 font-semibold">Gespräch absagen</button></form>')
    return (f'<div class="space-y-2" data-interview-box><form action="/applications/interview-slot" method="post" class="flex flex-wrap gap-2 items-end">'
            f'<input type="hidden" name="app_id" value="{ws.esc(app_id)}"><input type="hidden" name="expected_revision" value="{revision}">'
            f'<label class="text-[11px] font-semibold">🗓️ Gesprächstermin <input type="datetime-local" name="interview_at" value="{ws.esc(value)}" required class="{ws.INPUT} py-1.5 w-auto"></label>'
            f'<label class="text-[11px] font-semibold">Dauer <select name="duration" class="{ws.INPUT} py-1.5 w-auto">{duration_html}</select></label>'
            f'<label class="text-[11px] font-semibold">Führungskraft <select name="lead_id" class="{ws.INPUT} py-1.5 w-auto">{lead_html}</select></label>'
            f'<button class="text-xs px-3.5 py-1.5 rounded-xl border border-indigo-500/30 text-indigo-600 font-semibold">{"Termin ändern" if shown else "Termin festlegen"}</button>'
            f'{f"<span class=\"text-[11px] text-slate-400\">aktuell: {ws.esc(shown)} · {minutes} Min.</span>" if shown else ""}</form>'
            f'{people_html}{cancel_html}{f"<div>{notes}</div>" if notes else ""}</div>')


def _template_history_html(key: str) -> str:
    """#103: earlier versions of one template with a restore button each (the section itself is admin-only)."""
    import pulse_app_comms
    rows = pulse_app_comms.history(key)[:5]
    if not rows:
        return ""
    items = "".join(
        f'<li class="flex flex-wrap items-center gap-2"><span>v{r["version"]} · {ws.esc(r["at"][:16].replace("T", " "))} · {ws.esc(r["actor"] or "–")}</span>'
        f'<button formaction="/applications/templates/restore" formmethod="post" name="restore" value="{ws.esc(key)}:{r["version"]}" '
        f'class="underline text-indigo-500" formnovalidate>wiederherstellen</button></li>' for r in rows)
    return f'<details class="text-[11px] text-slate-400"><summary>Frühere Versionen</summary><ul class="mt-1 space-y-1">{items}</ul></details>'


def application_templates_section(ctx) -> str:
    """BOT-10: edit the DM texts (admins); empty field = built-in text."""
    import pulse_app_comms
    if not ctx.perms.get("is_admin"):
        return ""
    current = pulse_app_comms.load_for_guild(getattr(getattr(ctx, "guild", None), "id", None), ctx.perms)
    fields = "".join(
        f'<label class="grid gap-1 text-xs font-semibold">{ws.esc(label)}'
        f'<textarea name="tpl_{key}" rows="2" class="{ws.INPUT} text-xs">{ws.esc(current[key])}</textarea></label>'
        + _template_history_html(key)
        for key, label in pulse_app_comms.LABELS.items())
    return (f'<form method="post" action="/applications/templates" class="{ws.CARD} p-5 mt-5 space-y-3">'
            f'<h2 class="text-sm font-bold">✉️ Nachrichten an Bewerber</h2>'
            f'<p class="text-xs text-slate-400">Platzhalter: {ws.esc(pulse_app_comms.PLACEHOLDERS)}. Ein geleertes Feld nutzt wieder den Standardtext.</p>'
            f'{fields}<button class="{ws.BTN} px-4 py-2 text-xs">Vorlagen speichern</button></form>')


def _interview_staff(ctx) -> bool:
    return ws.can_review_applications(ctx)


def _interview_lead_candidates(guild) -> list[tuple[str, str]]:
    """Members who may be the responsible leader of an interview: leadership (promote right) or admins."""
    found = []
    config = ws.load_config()
    for member in list(getattr(guild, "members", []) or [])[:500]:
        if getattr(member, "bot", False):
            continue
        try:
            member_perms, _ = ws.compute_perms(guild, member.id, config)
        except Exception:
            continue
        if ws.pulse_policy.can(member_perms, "application.assign_reviewers"):
            found.append((str(member.id), str(getattr(member, "display_name", member.id))[:80]))
    return found


def _interview_notify_team(app_id: str, ids, title: str, text: str, key: str, ttl: int = 86400) -> None:
    """Dashboard notification (personal preferences apply inside pulse_db.notify); one try, no retry loop."""
    for person_id in ids:
        try:
            ws.pulse_db.notify(person_id, title, text, "info", "/calendar", f"interview:{app_id}:{key}:{person_id}", ttl)
        except Exception as exc:
            print(f"⚠️ Interview-Benachrichtigung fehlgeschlagen: {type(exc).__name__}")


async def _interview_dm(request: ws.Request, user_id, template: str, **values) -> bool:
    """One DM attempt to the applicant. The appointment is already saved, so no failure here may turn into an error page."""
    try:
        return bool(await ws.dm_applicant(request, user_id, template, **values))
    except Exception as exc:
        print(f"⚠️ Interview-DM fehlgeschlagen: {type(exc).__name__}")
        return False


def _interview_local(moment) -> str:
    return moment.astimezone(ws.now_de().tzinfo).strftime("%d.%m.%Y %H:%M")


def _interview_record_delivery(app_id: str, revision: int, kind: str, ok: bool) -> None:
    import pulse_interviews as interviews
    fresh = ws.load_json(ws.APPS_FILE, {})  # no await between this load and the save
    if isinstance(fresh.get(app_id), dict) and interviews.revision(fresh[app_id]) == revision:
        interviews.record_delivery(fresh[app_id], kind, ok)
        ws.save_json(ws.APPS_FILE, fresh)



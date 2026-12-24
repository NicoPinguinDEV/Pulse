"""Melonly routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(ALL_MELONLY_TYPES, card, cctx, e, melonly_entry_html, melonly_player_file, melonly_player_file_html, melonly_types_for, ws):
    async def melonly_player_file_api(request: Request, roblox_id: str="", username: str="", user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session)
        if not ws.can_access_melonly(c):
            raise pro.HTTPException(403,"Dafür fehlt dir die Berechtigung für Melonly.")
        melonly_types=melonly_types_for(c)
        if not melonly_types:
            raise pro.HTTPException(403,"Dafür fehlt dir eine Melonly-Berechtigung. Bitte wende dich an die Führungsebene.")
        client_key=f"melonly-file:{c.user.get('id')}:{request.client.host if request.client else 'unknown'}"
        if ws.rate_limited(client_key,limit=120,window=60):
            return pro.JSONResponse({"success":False,"message":"Zu viele Abfragen. Bitte kurz warten."},status_code=429)
        from pulse_melonly import is_player_id
        rid=str(roblox_id or "").strip()
        if not is_player_id(rid):
            return pro.JSONResponse({"success":False,"message":"Ungültige Roblox Player ID."},status_code=400)
        file=melonly_player_file(rid,username)
        edit_log_id=str(request.query_params.get("edit_log") or "")
        return pro.JSONResponse({"success":True,"roblox_id":rid,"username":file["username"],"counts":file["counts"],
                             "html":melonly_player_file_html(c,file,melonly_types,edit_log_id)},
                            headers={"Cache-Control":"no-store"})

    async def melonly_page(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session)
        if not ws.can_access_melonly(c):
            raise pro.HTTPException(403,"Dafür fehlt dir die Berechtigung für Melonly.")
        melonly_types=melonly_types_for(c)
        if not melonly_types:
            raise pro.HTTPException(403,"Dafür fehlt dir eine Melonly-Berechtigung. Bitte wende dich an die Führungsebene.")

        repository=ws.get_melonly_repository()
        # Listing visibility remains the complete historical Melonly log, as before.
        # Per-action permissions still control create/edit/delete controls below.
        visible_log_types=tuple(key for key,_label in ALL_MELONLY_TYPES)
        type_counts=repository.count_by_type()
        total_entries=sum(int(type_counts.get(log_type,0)) for log_type in visible_log_types)

        # The total history is unbounded. Only one 120-entry page is rendered at a
        # time so large moderation logs do not produce multi-megabyte HTML responses.
        page_size=120
        try:
            requested_page=max(1,int(request.query_params.get("page") or 1))
        except (TypeError,ValueError):
            requested_page=1
        total_pages=max(1,(total_entries+page_size-1)//page_size)
        current_page=min(requested_page,total_pages)
        offset=(current_page-1)*page_size
        relevant=repository.latest_matching_types(
            visible_log_types, page_size, offset=offset
        )

        edit_log_id=str(request.query_params.get("edit_log") or "")
        items=[melonly_entry_html(c,x,melonly_types,edit_log_id,page=current_page) for x in relevant]
        history="".join(items) or '<div class="pulse-empty">Noch keine Spieler-Vorgänge eingetragen.</div>'

        first_entry=offset+1 if relevant else 0
        last_entry=offset+len(relevant)
        previous_link=(
            f'<a href="/melonly?page={current_page-1}" class="pulse-btn ghost">← Neuere</a>'
            if current_page > 1 else
            '<span class="pulse-btn ghost opacity-40 pointer-events-none">← Neuere</span>'
        )
        next_link=(
            f'<a href="/melonly?page={current_page+1}" class="pulse-btn ghost">Ältere →</a>'
            if current_page < total_pages else
            '<span class="pulse-btn ghost opacity-40 pointer-events-none">Ältere →</span>'
        )
        history_navigation=(
            '<div class="flex flex-wrap items-center justify-between gap-3 mt-4 pt-3 border-t border-slate-200 dark:border-slate-700">'
            f'<span class="text-[11px] text-slate-400">Einträge {first_entry}–{last_entry} von {total_entries} · Seite {current_page} von {total_pages}</span>'
            f'<div class="flex flex-wrap items-center gap-2">{previous_link}{next_link}</div></div>'
        )
        history += history_navigation
        ban_count=sum(int(type_counts.get(key,0)) for key in ("Ban","Ban BOLO") if key in visible_log_types)
        kick_count=int(type_counts.get("Kick",0)) if "Kick" in visible_log_types else 0
        note_count=int(type_counts.get("Notiz",0)) if "Notiz" in visible_log_types else 0

        # Personal player file: opened by id (e.g. after saving an entry). Without the parameter the global list stays.
        from pulse_melonly import is_player_id
        file_id=str(request.query_params.get("player_file") or "").strip()
        file_html=""
        if is_player_id(file_id):
            file_html=melonly_player_file_html(c,melonly_player_file(file_id),melonly_types,edit_log_id)
        file_open=bool(file_html)

        form_html=f'''
        <form action="/log/create" method="post" id="melonlyForm" class="space-y-4">
          <input type="hidden" name="return_to" value="/melonly" id="melonlyReturnTo">
          <div class="relative">
            <label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Roblox Username</label>
            <input id="melonlyName" name="target_user" required maxlength="50" autocomplete="off" class="pulse-input mt-1" placeholder="@Username">
            <div id="melonlySuggestions" class="absolute left-0 right-0 top-full mt-1 z-30 rounded-xl overflow-hidden bg-[var(--surface)] border border-slate-200 dark:border-slate-700 shadow-xl hidden"></div>
          </div>
          <div id="melonlyPreview" class="hidden"></div>
          <div>
            <label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Roblox Player ID</label>
            <input id="melonlyId" name="roblox_id" required inputmode="numeric" pattern="[0-9]+" class="pulse-input mt-1" placeholder="Wird automatisch eingetragen">
          </div>
          <div>
            <label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Aktion</label>
            <select name="log_type" required class="pulse-input mt-1">
              {''.join(f'<option value="{e(key)}">{e(label)}</option>' for key,label in melonly_types)}
            </select>
          </div>
          <div>
            <label class="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Grund</label>
            <textarea name="reason" required maxlength="1000" class="pulse-input pulse-textarea mt-1" placeholder="Begründung / Notiz…"></textarea>
          </div>
          <button class="pulse-btn primary w-full">✓ Spieler-Vorgang eintragen</button>
        </form>
        <div class="text-[10px] text-slate-400 mt-4">
          Der Eintrag wird im Pulse-Moderationsprotokoll gespeichert. Ban/Kick sind hier Protokoll-Aktionen und keine automatische Roblox-API-Sperre.
        </div>'''

        body=f'''
        <div class="pulse-topbar">
          <div><div class="pulse-section-title">🛡️ Melonly</div><div class="pulse-section-sub">Roblox-Spieler direkt suchen, ID übernehmen und Moderationsvorgänge sauber dokumentieren.</div></div>
          <a href="/dashboard" class="pulse-btn ghost">← Übersicht</a>
        </div>
        <div class="pulse-stat-grid">
          <div class="pulse-stat"><div class="icon">🚫</div><div class="label">Bans / BOLOs</div><div class="value">{ban_count}</div></div>
          <div class="pulse-stat"><div class="icon">🚪</div><div class="label">Kicks</div><div class="value">{kick_count}</div></div>
          <div class="pulse-stat"><div class="icon">📝</div><div class="label">Notizen</div><div class="value">{note_count}</div></div>
          <div class="pulse-stat"><div class="icon">📚</div><div class="label">Gesamte Einträge</div><div class="value">{total_entries}</div></div>
        </div>
        <div class="pulse-grid">
          <div>{card("Spieler eintragen",form_html,"🛡️")}</div>
          <div>
            <div id="melonlyFile" class="{'' if file_open else 'hidden'}" aria-live="polite">{file_html}</div>
            <div id="melonlyGlobal" class="{'hidden' if file_open else ''}"{' data-lazy="1"' if file_open else ''}>{'' if file_open else card("Spieler-Vorgänge",history,"▣")}</div>
          </div>
        </div>
        '''

        head=r'''<script>
        // This extra script is inserted into <head>, so wait until Melonly's form exists.
        document.addEventListener("DOMContentLoaded", function(){
          (function(){
          const name=document.getElementById("melonlyName");
          const id=document.getElementById("melonlyId");
          const box=document.getElementById("melonlySuggestions");
          const preview=document.getElementById("melonlyPreview");
          let searchTimer=null, exactTimer=null, latestSearchRequest=0, latestExactRequest=0;

          function norm(v){ return String(v || "").trim().replace(/^@+/, ""); }
          function hideSuggestions(){
            if(!box) return;
            box.classList.add("hidden");
            box.innerHTML="";
          }
          function pickUser(u){
            name.value=u.name || "";
            id.value=u.id || "";
            hideSuggestions();
            fileCtl.typing(norm(u.name || ""));
            loadExact(u.name || "");
          }
          function showSuggestions(users){
            box.innerHTML="";
            if(!users || !users.length){ hideSuggestions(); return; }
            users.forEach(function(u,index){
              const b=document.createElement("button");
              b.type="button";
              b.className="w-full flex items-center justify-between gap-3 text-left px-3 py-2.5 hover:bg-slate-100 dark:hover:bg-slate-800 border-b last:border-b-0 border-slate-100 dark:border-slate-700";
              const left=document.createElement("div");
              left.className="min-w-0";
              const title=document.createElement("div");
              title.className="text-xs font-bold text-slate-900 dark:text-white";
              title.textContent=(index===0 ? "⭐ " : "")+(u.name || u.displayName || "");
              const display=document.createElement("div");
              display.className="text-[10px] text-slate-400";
              display.textContent=u.displayName || u.name || "";
              left.appendChild(title);
              left.appendChild(display);
              const sub=document.createElement("div");
              sub.className="text-[10px] text-indigo-500 shrink-0 text-right";
              sub.textContent=(index===0 ? "Bester Treffer · " : "")+"ID "+(u.id||"unbekannt");
              b.appendChild(left);
              b.appendChild(sub);
              b.addEventListener("click",function(){pickUser(u);});
              box.appendChild(b);
            });
            box.classList.remove("hidden");
          }
          function searchUsers(v){
            clearTimeout(searchTimer);
            const q=norm(v), requestId=++latestSearchRequest;
            if(q.length<2){hideSuggestions();return;}
            searchTimer=setTimeout(function(){
              fetch("/api/roblox-search?query="+encodeURIComponent(q),{cache:"no-store",credentials:"same-origin"})
                .then(function(r){return r.json();})
                .then(function(d){
                  if(requestId!==latestSearchRequest || norm(name.value).toLowerCase()!==q.toLowerCase())return;
                  showSuggestions(d.success ? d.users : []);
                  const exact=(d.users||[]).find(function(u){return String(u.name||"").toLowerCase()===q.toLowerCase();});
                  if(exact && /^\d+$/.test(String(exact.id||"")))id.value=String(exact.id);
                })
                .catch(function(){if(requestId===latestSearchRequest)hideSuggestions();});
            },220);
          }
          // Personal player file: while a player name is typed the global list is hidden and only the file of the
          // resolved Roblox player id is shown. Every change bumps fileToken, so a late answer for an earlier
          // name can never overwrite the current one.
          const globalPanel=document.getElementById("melonlyGlobal");
          const filePanel=document.getElementById("melonlyFile");
          const returnTo=document.getElementById("melonlyReturnTo");
          const form=document.getElementById("melonlyForm");
          let fileToken=0;
          function fileStatus(text,isError){
            if(!filePanel||!globalPanel)return;
            filePanel.innerHTML="";
            const box=document.createElement("div");
            box.className="pulse-empty"+(isError ? " text-rose-500" : "");
            box.textContent=text;
            filePanel.appendChild(box);
            filePanel.classList.remove("hidden");
            globalPanel.classList.add("hidden");
          }
          const fileCtl={
            global:function(){
              fileToken++;
              if(!filePanel||!globalPanel)return;
              if(globalPanel.dataset.lazy){location.assign("/melonly");return;}  // opened as a player file: the list was not sent
              filePanel.classList.add("hidden");
              filePanel.innerHTML="";
              globalPanel.classList.remove("hidden");
            },
            typing:function(q){
              fileToken++;
              if(!q){fileCtl.global();return;}
              fileStatus(q.length<3 ? "Bitte mindestens 3 Zeichen des Roblox-Namens eingeben …" : "Spieler wird gesucht …",false);
            },
            failed:function(message){
              fileToken++;
              fileStatus(message || "Roblox-Nutzer nicht gefunden.",true);
            },
            resolved:function(user){
              const rid=String(user.id||"");
              if(!/^\d{1,15}$/.test(rid)){fileCtl.failed("Roblox-Nutzer nicht gefunden.");return;}
              const token=++fileToken;
              fileStatus("Spielerakte wird geladen …",false);
              fetch("/api/melonly/player-file?roblox_id="+encodeURIComponent(rid)+"&username="+encodeURIComponent(user.username||user.name||""),{cache:"no-store",credentials:"same-origin"})
                .then(function(r){return r.json().catch(function(){return {success:false};});})
                .then(function(d){
                  if(token!==fileToken)return;
                  if(!d.success){fileStatus(d.message || "Die Spielerakte konnte nicht geladen werden.",true);return;}
                  filePanel.innerHTML=d.html;
                  filePanel.classList.remove("hidden");
                  globalPanel.classList.add("hidden");
                })
                .catch(function(){if(token===fileToken)fileStatus("Die Spielerakte konnte nicht geladen werden. Bitte erneut versuchen.",true);});
            }
          };
          // Opened with ?player_file=<id>: the server already rendered the file, mirror it in the form.
          const openCard=document.getElementById("melonlyFileCard");
          if(openCard&&name&&id){
            if(openCard.dataset.username)name.value=openCard.dataset.username;
            id.value=openCard.dataset.robloxId||"";
          }
          // After saving, return to the personal file of the entered player id.
          if(form&&returnTo){
            form.addEventListener("submit",function(){
              returnTo.value=/^\d{1,15}$/.test(id.value.trim()) ? "/melonly?player_file="+id.value.trim() : "/melonly";
            });
          }
          function loadExact(v){
            clearTimeout(exactTimer);
            const q=norm(v), requestId=++latestExactRequest;
            if(q.length<3){
              if(preview){preview.classList.add("hidden");preview.innerHTML="";}
              return;
            }
            exactTimer=setTimeout(function(){
              fetch("/api/roblox-user?username="+encodeURIComponent(q),{cache:"no-store"})
                .then(function(r){return r.json();})
                .then(function(d){
                  if(requestId!==latestExactRequest || norm(name.value).toLowerCase()!==q.toLowerCase())return;
                  if(!d.success){fileCtl.failed(d.message);return;}
                  id.value=d.id || "";
                  fileCtl.resolved(d);
                  if(preview){
                    preview.innerHTML="";
                    const row=document.createElement("div");
                    row.className="pulse-row";
                    const img=document.createElement("img");
                    img.src=d.avatarUrl || "";
                    img.className="w-9 h-9 rounded-full";
                    const wrap=document.createElement("div");
                    wrap.className="min-w-0";
                    const title=document.createElement("div");
                    title.className="text-xs font-bold";
                    title.textContent=d.displayName || d.username;
                    const sub=document.createElement("div");
                    sub.className="text-[10px] text-slate-400";
                    sub.textContent="@"+(d.username||q)+" · ID "+(d.id||"");
                    const old=document.createElement("div");
                    old.className="text-[10px] text-amber-500 mt-1";
                    if((d.previous_total||0)>0)old.textContent="⚠️ "+d.previous_total+" frühere Vorgänge";
                    wrap.appendChild(title);
                    wrap.appendChild(sub);
                    if(old.textContent)wrap.appendChild(old);
                    row.appendChild(img);
                    row.appendChild(wrap);
                    preview.appendChild(row);
                    preview.classList.remove("hidden");
                  }
                })
                .catch(function(){
                  if(requestId===latestExactRequest)fileCtl.failed("Roblox ist gerade nicht erreichbar – bitte kurz warten und erneut versuchen.");
                });
            },300);
          }
          name.addEventListener("input",function(){
            const q=norm(name.value);
            if(name.value!==q)name.value=q;
            searchUsers(q);
            fileCtl.typing(q);
            loadExact(q);
          });
          name.addEventListener("blur",function(){setTimeout(hideSuggestions,180);});
          })();
        });
        </script>''';

        return pro.render_pro_page(ws,"Melonly",c,"melonly",body,head)

    async def add_shift_note_dashboard(
        request: Request,
        note: str = pro.Form(...),
        return_to: str = pro.Form(""),
        user_session: str = pro.Cookie(None),
    ):
        """Create a note for the signed-in member's currently active shift."""
        c = cctx(request, user_session, perm=None)
        actor_id = str(c.user.get("id") or "")
        # Only the explicit same-origin personal page is accepted; all other callers
        # return to the actor's own teamakte, never to a user-supplied URL.
        back_url = "/me" if str(return_to or "").strip() == "/me" else (f"/member/{actor_id}" if actor_id else "/team")
        if not (c.perms.get("can_add_notes") or c.perms.get("is_admin")):
            raise pro.HTTPException(403, "Dafür fehlt dir die Berechtigung zum Erstellen von Schichtnotizen.")
        content = str(note or "").strip()
        if not content:
            return ws.back(back_url, "Bitte gib eine Schichtnotiz ein.", False)
        if len(content) > 1000:
            return ws.back(back_url, "Eine Schichtnotiz darf höchstens 1.000 Zeichen enthalten.", False)
        try:
            import pulse_shift_history
            import pulse_shift_utils
            state = pulse_shift_history.load_member_view(ws, actor_id)
            active_shifts = state.get("active_shifts", {}) if isinstance(state, dict) else {}
            active_shift = active_shifts.get(actor_id) if isinstance(active_shifts, dict) else None
        except Exception as exc:
            return ws.back(back_url, f"Der Dienststatus konnte nicht gelesen werden ({type(exc).__name__}).", False)
        if not isinstance(active_shift, dict) or not active_shift.get("started_at_iso"):
            return ws.back(back_url, "Du musst im Dienst sein, um eine Schichtnotiz zu speichern.", False)
        event_id = str(
            active_shift.get("shift_event_id")
            or pulse_shift_utils.shift_event_id(actor_id, active_shift.get("started_at_iso"))
        )
        try:
            note_id = pro.db.create_shift_note(
                event_id, c.guild.id, actor_id,
                c.user.get("global_name") or c.user.get("username") or "Teammitglied",
                content,
            )
        except ValueError as exc:
            return ws.back(back_url, str(exc), False)
        ws.log_audit(
            c.user.get("global_name") or c.user.get("username") or actor_id,
            actor_id, "Schichtnotiz erstellt", f"Notiz-ID {note_id} · Schicht {event_id}",
        )
        return ws.back(back_url, "Schichtnotiz wurde gespeichert.", True)

    async def confirm_auto_closed_shift_duration(
        request: Request,
        target_user_id: int = pro.Form(...),
        shift_event_id: str = pro.Form(...),
        duration_minutes: int = pro.Form(...),
        reason: str = pro.Form(...),
        user_session: str = pro.Cookie(None),
    ):
        """E-2: a higher-ranked leader confirms the real duration of a shift closed automatically after 24 h."""
        c = cctx(request, user_session)
        actor_id = int(c.user["id"])
        target = c.guild.get_member(int(target_user_id))
        if not target or target.bot or target.id == actor_id:
            raise pro.HTTPException(404, "Teammitglied nicht gefunden.")
        if not (c.perms.get("can_promote") or c.perms.get("is_admin")):
            raise pro.HTTPException(403, "Nur die Führungsebene darf eine Schichtdauer bestätigen.")
        role_ids = c.config.get("team_role_ids", [])
        if not c.perms.get("is_admin") and ws.team_rank(c.member, role_ids) <= ws.team_rank(target, role_ids):
            raise pro.HTTPException(403, "Du darfst nur die Schichtdauer eines niedriger eingestuften Teammitglieds bestätigen.")
        back_url = f"/member/{target.id}#shift-history"
        reason_text = str(reason or "").strip()
        if len(reason_text) < 5:
            return ws.back(back_url, "Bitte gib einen nachvollziehbaren Bestätigungsgrund mit mindestens 5 Zeichen an.", False)
        max_minutes = int(ws.MAX_CONFIRMED_SHIFT_HOURS * 60)
        minutes = int(duration_minutes)
        if minutes < 0 or minutes > max_minutes:
            return ws.back(back_url, f"Die bestätigte Dauer muss zwischen 0 und {max_minutes} Minuten liegen.", False)

        # Load → change → save without an await in between: no other flow can interleave (K-04).
        shifts_db = ws.load_shifts_raw()
        event = next((item for item in shifts_db.setdefault("history", [])
                      if isinstance(item, dict) and str(item.get("mod_id")) == str(target.id) and item.get("auto_closed")
                      and str(item.get("shift_event_id") or ws.shift_event_id(target.id, item.get("started_at_iso"))) == str(shift_event_id)),
                     None)
        if event is None:
            return ws.back(back_url, "Automatischer Schichtabschluss nicht gefunden. Bitte die Seite aktualisieren.", False)
        if event.get("duration_confirmed"):
            return ws.back(back_url, "Diese Schichtdauer wurde bereits bestätigt.", False)
        event.update({
            "duration_seconds": minutes * 60,
            "duration_confirmed": True,
            "duration_confirmed_by": str(actor_id),
            "duration_confirmed_by_name": str(c.user.get("global_name") or c.user.get("username") or actor_id),
            "duration_confirmed_at": ws.now_de().isoformat(timespec="seconds"),
            "duration_confirmation_reason": reason_text[:500],
        })
        ws.save_json(ws.SHIFTS_FILE, shifts_db)
        ws.log_audit(
            c.user.get("global_name") or c.user.get("username") or str(actor_id), str(actor_id),
            "Automatische Schichtdauer bestätigt",
            f"{target.display_name} ({target.id}) · {minutes} Minuten · Schicht {shift_event_id} · Grund: {reason_text[:300]}",
        )
        return ws.back(back_url, f"Schichtdauer bestätigt: {ws.fmt_duration(minutes * 60)}.", True)

    async def admin_end_shift(
        request: Request,
        target_user_id: int = pro.Form(...),
        reason: str = pro.Form("Manuell durch Führungskraft beendet"),
        user_session: str = pro.Cookie(None),
    ):
        c=cctx(request,user_session)
        if not (c.perms.get("can_promote") or c.perms.get("is_admin")):
            raise pro.HTTPException(403,"Nur die Führungsebene darf fremde Schichten beenden.")
        target=c.guild.get_member(int(target_user_id))
        if not target or target.bot:
            return ws.back("/team-status","Teammitglied wurde nicht gefunden.",False)
        # AC-02: same rank rule as confirm_auto_closed_shift_duration – only shifts of lower-ranked members (admins excepted).
        role_ids = c.config.get("team_role_ids", [])
        if not c.perms.get("is_admin") and ws.team_rank(c.member, role_ids) <= ws.team_rank(target, role_ids):
            raise pro.HTTPException(403,"Du darfst nur die Schicht eines niedriger eingestuften Teammitglieds beenden.")
        shifts_db=ws.load_shifts()
        active=shifts_db.setdefault("active_shifts",{})
        shift=active.get(str(target.id))
        if not shift:
            return ws.back("/team-status",f"{target.display_name} hat keine laufende Schicht.",False)
        now=ws.now_de()
        duration=ws.shift_elapsed(shift)
        reason=(reason or "Manuell durch Führungskraft beendet").strip()[:300]
        shifts_db.setdefault("history",[]).append({
            "mod_id":str(target.id),
            "date":shift.get("date"),
            "started_at_iso":shift.get("started_at_iso"),
            "ended_at_iso":now.isoformat(timespec="seconds"),
            "duration_seconds":duration,
            "admin_closed":True,
            "closed_by_id":str(c.user["id"]),
            "closed_by_name":c.user.get("global_name") or c.user.get("username") or "Führungskraft",
            "close_reason":reason,
        })
        del active[str(target.id)]
        ws.save_json(ws.SHIFTS_FILE,shifts_db)
        try:
            bot = getattr(request.app.state, "bot", None)
            voice_support = bot.get_cog("VoiceSupport") if bot else None
            if voice_support:
                await voice_support.sync_member_duty_role(c.guild, target.id)
                await voice_support._refresh_duty_status(c.guild)
        except Exception as exc:
            print(f"⚠️ Voice-Support: Bereitschaft nach administrativem Schichtende nicht aktualisiert: {exc}")
        actor=c.user.get("global_name") or c.user.get("username") or str(c.user["id"])
        ws.log_audit(actor,str(c.user["id"]),"Fremde Schicht beendet",
                     f"{target.display_name} ({target.id}) · {ws.fmt_duration(duration)} · Grund: {reason}")
        await ws.send_dm_notification(target,
            f"⏹ Deine Schicht wurde von {actor} beendet.\n**Dauer:** {ws.fmt_duration(duration)}\n**Grund:** {reason}")
        return ws.back("/team-status",f"Schicht von {target.display_name} wurde beendet ({ws.fmt_duration(duration)}).")

    # ---------------- Dashboard ----------------

    preserve_endpoint_names((melonly_player_file_api, melonly_page, add_shift_note_dashboard, confirm_auto_closed_shift_duration, admin_end_shift,), "pulse_pro")
    return (add_shift_note_dashboard, admin_end_shift, confirm_auto_closed_shift_duration, melonly_page, melonly_player_file_api,)

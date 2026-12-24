"""Public recruiting flow, applications, interviews, evaluation and reminders."""

import webserver as ws
from fastapi import APIRouter

router = APIRouter()

import pulse_policy

def apply_draft_key(applicant_id, career_path: str) -> str:
    # Embedded in a <script>: only a numeric Discord ID and a configured career key may end up there.
    applicant = int(applicant_id) if str(applicant_id or "").isdigit() else 0
    return f"pulse:apply-draft:v1:{applicant}:{ws.known_career(career_path)}"


# K-01: browser-side draft (localStorage, per Discord ID + career) and session keep-alive.
APPLY_DRAFT_SCRIPT = """
<div id="applyDraftNote" hidden class="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-[11px]">
  <span id="applyDraftMessage"></span>
  <button id="applyDraftDelete" type="button" hidden class="ml-2 underline font-semibold">Gespeicherten Entwurf löschen</button>
</div>
<div id="applySessionNote" hidden class="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-[11px]"></div>
<script>
(function(){
  const form=document.querySelector('[data-apply-wizard]'); if(!form)return;
  const KEY=__KEY__, LOGIN=__LOGIN__, TTL_MS=__TTL_MS__;
  const note=document.getElementById('applyDraftNote');
  const message=document.getElementById('applyDraftMessage');
  const removeButton=document.getElementById('applyDraftDelete');
  const sess=document.getElementById('applySessionNote');
  const skip=new Set(['action','applicant_id','applicant_name','career_path']);
  const fields=()=>Array.from(form.querySelectorAll('input,textarea,select')).filter(el=>el.name&&!skip.has(el.name));
  function showDraft(text, removable){
    note.hidden=false;
    message.textContent=text;
    removeButton.hidden=!removable;
  }
  function removeStoredDraft(){
    try{localStorage.removeItem(KEY);}catch(_){}
  }
  function store(){
    try{
      const data={};
      fields().forEach(el=>{
        if(el.type==='radio'||el.type==='checkbox'){ if(el.checked)(data[el.name]=data[el.name]||[]).push(el.value); }
        else data[el.name]=el.value;
      });
      localStorage.setItem(KEY,JSON.stringify({at:Date.now(),data:data}));
      showDraft('Dein Entwurf wird nur in diesem Browser gespeichert. Nach 30 Tagen ohne Änderung gilt er als abgelaufen und wird beim nächsten Öffnen des Formulars entfernt.',true);
    }catch(_){}
  }
  function restore(){
    let payload;
    try{
      const raw=localStorage.getItem(KEY);
      if(!raw)return false;
      payload=JSON.parse(raw);
    }catch(_){
      removeStoredDraft();
      return false;
    }
    const savedAt=Number(payload && payload.at);
    if(!Number.isFinite(savedAt)||savedAt<=0||savedAt>Date.now()+5*60*1000||Date.now()-savedAt>TTL_MS){
      removeStoredDraft();
      return false;
    }
    const saved=payload.data&&typeof payload.data==='object'?payload.data:{};
    let n=0;
    fields().forEach(el=>{
      if(!(el.name in saved))return;
      const v=saved[el.name];
      if(el.type==='radio'||el.type==='checkbox')el.checked=Array.isArray(v)&&v.indexOf(el.value)>=0;
      else el.value=String(v??'');
      n++;
    });
    return n>0;
  }
  let timer=null, active=false, restoring=false;
  form.addEventListener('input',()=>{active=true;clearTimeout(timer);timer=setTimeout(store,400);});
  form.addEventListener('change',()=>{if(restoring)return;active=true;store();});
  form.addEventListener('submit',store);
  removeButton.addEventListener('click',()=>{
    clearTimeout(timer);
    active=false;
    removeStoredDraft();
    showDraft('Der lokal gespeicherte Entwurf wurde gelöscht. Bereits abgesendete Bewerbungsdaten sind davon nicht betroffen.',false);
  });
  if(restore()){
    showDraft('Dein gespeicherter Entwurf wurde wiederhergestellt. Wenn du ihn 30 Tage nicht änderst, wird er beim nächsten Öffnen des Formulars entfernt.',true);
    restoring=true;
    form.dispatchEvent(new Event('change'));
    restoring=false;
  }
  async function keepAlive(){
    if(!active)return;
    active=false;
    try{
      const r=await fetch('/apply/keepalive',{method:'POST',credentials:'same-origin'});
      if(r.status===401){
        sess.hidden=false;
        sess.innerHTML='⌛ Deine Sitzung ist abgelaufen. Deine Antworten sind in diesem Browser gespeichert. '
          +'<a class="underline font-semibold" href="'+LOGIN+'">Neu mit Discord verbinden</a> – danach ist alles wieder da.';
      }
    }catch(_){}
  }
  setInterval(keepAlive,10*60*1000);
})();
</script>"""

APPLY_DRAFT_CLEAR_SCRIPT = "<script>try{localStorage.removeItem(__KEY__)}catch(_){}</script>"


@router.get("/apply", response_class=ws.HTMLResponse)
async def public_apply_page(request: ws.Request, apply_session: str = ws.Cookie(None)):
    if not ws.pulse_public_site.public_access_enabled():
        raise ws.HTTPException(status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    bot = getattr(request.app.state, "bot", None)
    application_guild = bot.get_guild(ws.GUILD_ID) if bot else None
    required_role_obj = application_guild.get_role(ws.APPLICATION_REQUIRED_ROLE_ID) if application_guild else None
    required_role_display = ws.esc(required_role_obj.name if required_role_obj else f"Discord-Rolle {ws.APPLICATION_REQUIRED_ROLE_ID}")
    applicant = ws.verify_session_token(apply_session, ws.TOKEN_APPLY)
    if applicant:
        eligible, eligibility_status, eligibility_role, eligibility_message = await ws.verify_application_member(
            request, applicant.get("id")
        )
        if not eligible:
            retry_link = '<a href="/apply" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Erneut prüfen</a>'
            if eligibility_status == 503:
                return ws.HTMLResponse(
                    ws.simple_page("⏳", "Bewerbung gerade nicht verfügbar", eligibility_message, retry_link),
                    status_code=503,
                )
            return ws.HTMLResponse(
                ws.simple_page("🔒", "Bewerbung nicht freigegeben", eligibility_message, retry_link),
                status_code=403,
            )
    if not applicant:
        return f"""
        <!DOCTYPE html><html lang="de"><head>{ws.get_head_html("Team-Bewerbung")}</head>
        <body class="bg-slate-50 dark:bg-[#0b0e14] text-slate-900 dark:text-white min-h-screen flex items-center justify-center p-4 font-sans">
        <div class="{ws.CARD} p-8 shadow-xl w-full max-w-lg text-center space-y-5">
            <div class="text-4xl">📝</div><h1 class="text-xl font-bold">Team-Bewerbung</h1>
            <p class="text-xs text-slate-500 dark:text-slate-400">Dieses Formular ist ausschließlich für Discord-Mitglieder mit der Rolle <strong>{required_role_display}</strong> freigeschaltet. Verbinde deinen Discord-Account, damit Pulse deine Mitgliedschaft prüfen kann. Danach kannst du deine Laufbahn auswählen und den passenden Eignungstest online absolvieren.</p>
            <a href="/apply/login" class="block w-full bg-[#5865F2] hover:bg-[#4752C4] text-white font-semibold py-3 rounded-xl">Mit Discord verbinden</a>
            <a href="/" class="text-xs text-slate-400 hover:underline">← Zurück</a>
        </div></body></html>"""

    requested_career_path = (request.query_params.get("career") or "").strip()
    module_states = ws.application_module_states(ws.load_config())
    if requested_career_path in ws.APPLICATION_CAREERS and not module_states.get(requested_career_path, True):
        return ws.HTMLResponse(
            ws.simple_page("⏸️", "Bewerbung derzeit geschlossen", "Diese Laufbahn nimmt aktuell keine Bewerbungen an. Bitte wähle eine andere aktive Laufbahn oder schau später wieder vorbei.", '<a href="/apply" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Aktive Laufbahnen</a>'),
            status_code=404,
        )
    career_path = requested_career_path if requested_career_path in ws.APPLICATION_CAREERS else ""

    applicant_name = applicant.get("global_name") or applicant.get("username") or "Discord-Mitglied"
    applicant_id = ws.esc(applicant.get("id"))
    applicant_initial = ws.esc((applicant_name.strip()[:1] or "?").upper())

    if not career_path:
        career_cards = ""
        for key, career in ws.APPLICATION_CAREERS.items():
            if not module_states.get(key, True):
                continue
            career_cards += f"""
            <a href="/apply?career={key}" class="block text-left rounded-2xl border border-slate-200 dark:border-slate-700 p-4 hover:border-indigo-500 hover:shadow-md transition">
                <div class="flex items-center justify-between gap-3">
                    <h2 class="font-bold text-base">{ws.esc(career["label"])}</h2>
                    <span class="text-[10px] font-bold rounded-full bg-indigo-500/10 text-indigo-600 dark:text-indigo-300 px-2.5 py-1">Eignungstest + Praxis</span>
                </div>
                <p class="text-xs text-slate-500 dark:text-slate-400 mt-2">{ws.esc(career["description"])}</p>
                <p class="text-[10px] text-slate-400 mt-3">{len(career["questions"])} Testfragen · {len(ws.APPLICATION_PRACTICAL_TASKS.get(key, []))} Praxisaufgaben · Bestehens-Richtwert: {career["pass_percent"]}%</p>
            </a>"""
        if not career_cards:
            return ws.HTMLResponse(ws.simple_page("⏸️", "Aktuell keine Bewerbungen geöffnet", "Die Leitung hat vorübergehend alle Bewerbungsmodule deaktiviert. Bitte schau später wieder vorbei."), status_code=503)
        return f"""
        <!DOCTYPE html><html lang="de"><head>{ws.get_head_html("Laufbahn wählen · Team-Bewerbung")}</head>
        <body class="bg-slate-50 dark:bg-[#0b0e14] text-slate-900 dark:text-white min-h-screen flex items-center justify-center p-4 font-sans">
        <main class="w-full max-w-2xl space-y-5">
            <div class="{ws.CARD} p-6 sm:p-8 space-y-5">
                <div class="flex items-center gap-3">
                    <span class="w-11 h-11 rounded-full bg-indigo-500/10 text-indigo-500 flex items-center justify-center font-bold" aria-hidden="true">{applicant_initial}</span>
                    <div><div class="font-bold">{ws.esc(applicant_name)}</div><div class="text-[10px] text-slate-400">Discord verifiziert · ID {applicant_id}</div></div>
                </div>
                <div><div class="text-xs uppercase tracking-widest font-bold text-indigo-500">Pulse Recruiting</div>
                    <h1 class="text-2xl font-bold mt-1">Welche Laufbahn möchtest du einschlagen?</h1>
                    <p class="text-xs text-slate-500 dark:text-slate-400 mt-2">Wähle die Ebene, für die du dich bewerben möchtest. Jede Laufbahn hat eigene Fragen. Dein Ergebnis wird automatisch ausgewertet und zusammen mit deiner Bewerbung an das Team übermittelt.</p>
                </div>
                <div class="grid gap-3">{career_cards}</div>
                <p class="text-[10px] text-slate-400">Hinweis: Die Auswahl und das Testergebnis vergeben keine Discord-Rollen. Über eine Einstellung und die passende Rolle entscheidet weiterhin die zuständige Führungsebene.</p>
                <div class="text-center"><a href="/" class="text-xs text-slate-400 hover:underline">← Zurück</a></div>
            </div>
        </main></body></html>"""

    career = ws.APPLICATION_CAREERS[career_path]
    question_markup = ws.render_career_test(career_path)
    practical_markup = ws.render_practical_tasks(career_path)
    import pulse_retention
    privacy_notice = pulse_retention.privacy_notice_html(ws.esc)  # D-08
    draft_ttl_ms = pulse_retention.APPLICATION_DRAFT_TTL_DAYS * 24 * 60 * 60 * 1000
    draft_script = (APPLY_DRAFT_SCRIPT
                    .replace("__KEY__", ws.json.dumps(ws.apply_draft_key(applicant.get("id"), career_path)))
                    .replace("__LOGIN__", ws.json.dumps(f"/apply/login?career={ws.quote(career_path)}"))
                    .replace("__TTL_MS__", str(draft_ttl_ms)))
    page = f"""
    <!DOCTYPE html><html lang="de"><head>{ws.get_head_html("Online-Eignungstest · " + career["label"])}</head>
    <body class="bg-slate-50 dark:bg-[#0b0e14] text-slate-900 dark:text-white min-h-screen p-4 sm:p-6 font-sans">
        <main class="mx-auto w-full max-w-3xl space-y-5">
            <div class="{ws.CARD} p-6 sm:p-8 space-y-5">
                <div class="flex items-center gap-3">
                    <span class="w-11 h-11 rounded-full bg-indigo-500/10 text-indigo-500 flex items-center justify-center font-bold" aria-hidden="true">{applicant_initial}</span>
                    <div><div class="font-bold">{ws.esc(applicant_name)}</div><div class="text-[10px] text-slate-400">Discord verifiziert</div></div>
                    <a href="/apply" class="ml-auto text-xs text-indigo-500 hover:underline">Laufbahn ändern</a>
                </div>
                <div class="rounded-2xl bg-indigo-500/10 border border-indigo-500/20 p-4">
                    <div class="text-[10px] uppercase tracking-widest font-bold text-indigo-500">Deine Bewerbung</div>
                    <h1 class="text-2xl font-bold mt-1">{ws.esc(career["label"])}</h1>
                    <p class="text-xs text-slate-500 dark:text-slate-400 mt-2">{ws.esc(career["description"])}</p>
                    <p class="text-[10px] text-slate-500 dark:text-slate-400 mt-3">{len(career["questions"])} Fragen · Bestehens-Richtwert: {career["pass_percent"]}%</p>
                </div>
                <form action="/action" method="post" class="space-y-5 text-xs" data-apply-wizard novalidate>
                    <input type="hidden" name="action" value="submit_application">
                    <input type="hidden" name="applicant_id" value="{applicant_id}">
                    <input type="hidden" name="applicant_name" value="{ws.esc(applicant_name)}">
                    <input type="hidden" name="career_path" value="{career_path}">
                    <div class="rounded-2xl border border-indigo-500/20 bg-gradient-to-r from-indigo-500/10 to-violet-500/10 p-4 space-y-3">
                        <div class="flex flex-wrap items-center justify-between gap-2">
                            <div><p class="text-[10px] uppercase tracking-widest font-bold text-indigo-500">Pulse Candidate Experience</p>
                            <p id="applicationProgressLabel" class="text-sm font-bold mt-1">Dein Fortschritt · Vorbereitung</p></div>
                            <span id="applicationProgressPercent" class="text-lg font-extrabold text-indigo-500">0%</span>
                        </div>
                        <div class="h-2 rounded-full overflow-hidden bg-slate-200 dark:bg-slate-800"><div id="applicationProgressBar" class="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300" style="width:0%"></div></div>
                        <div class="grid grid-cols-3 gap-2">
                            <div data-apply-step-indicator="0" class="rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-2"><p class="text-[10px] font-bold">01 · Profil</p><p class="text-[10px] text-slate-500 mt-1">Motivation</p></div>
                            <div data-apply-step-indicator="1" class="rounded-xl border border-slate-200 dark:border-slate-700 p-2"><p class="text-[10px] font-bold">02 · Wissen</p><p class="text-[10px] text-slate-500 mt-1">Regeltest</p></div>
                            <div data-apply-step-indicator="2" class="rounded-xl border border-slate-200 dark:border-slate-700 p-2"><p class="text-[10px] font-bold">03 · Praxis</p><p class="text-[10px] text-slate-500 mt-1">Fallsimulation</p></div>
                        </div>
                        <p class="text-[10px] text-slate-500 dark:text-slate-400">Deine Angaben bleiben bis zum Absenden in diesem Formular. Die Praxisantworten werden von Menschen geprüft — keine automatische Einstellungsentscheidung.</p>
                    </div>
                    <section data-apply-step="0" class="space-y-2">
                        <h2 class="font-bold text-base">1. Motivation</h2>
                        <label for="applicant_text" class="block text-slate-500 dark:text-slate-400">Warum möchtest du diese Laufbahn einschlagen? Beschreibe kurz deine Erfahrung, Stärken und Motivation.</label>
                        <textarea id="applicant_text" name="applicant_text" maxlength="2000" placeholder="Erzähle etwas über dich, deine Erfahrung und deine Motivation…" required class="{ws.INPUT} h-32"></textarea>
                    </section>
                    <section data-apply-step="1" class="space-y-3">
                        <div><h2 class="font-bold text-base">2. Online-Eignungstest</h2>
                            <p class="text-slate-500 dark:text-slate-400 mt-1">Beantworte alle Fragen. Das System prüft deine Antworten automatisch. Das Ergebnis ist eine Entscheidungshilfe und führt nicht allein automatisch zur Annahme oder Ablehnung.</p>
                        </div>
                        {question_markup}
                    </section>
                    {practical_markup}
                    {privacy_notice}
                    <div class="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-200 dark:border-slate-800">
                        <button type="button" id="applicationPrev" hidden class="px-4 py-3 rounded-xl border border-slate-200 dark:border-slate-700 font-semibold">← Zurück</button>
                        <span id="applicationStepLabel" class="text-[10px] text-slate-500 dark:text-slate-400">Schritt 1 von 3</span>
                        <div class="ml-auto flex gap-2">
                            <button type="button" id="applicationNext" hidden class="px-5 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-semibold">Weiter <span aria-hidden="true">→</span></button>
                            <button type="submit" id="applicationSubmit" class="px-5 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 font-semibold text-white">Bewerbung abschicken ✓</button>
                        </div>
                    </div>
                    <script>
                    (function(){{
                        const form=document.querySelector('[data-apply-wizard]');
                        if(!form)return;
                        const panels=Array.from(form.querySelectorAll('[data-apply-step]'));
                        const prev=document.getElementById('applicationPrev');
                        const next=document.getElementById('applicationNext');
                        const submit=document.getElementById('applicationSubmit');
                        const stepLabel=document.getElementById('applicationStepLabel');
                        const progressLabel=document.getElementById('applicationProgressLabel');
                        const progressPercent=document.getElementById('applicationProgressPercent');
                        const progressBar=document.getElementById('applicationProgressBar');
                        const indicators=Array.from(form.querySelectorAll('[data-apply-step-indicator]'));
                        const names=['Profil & Motivation','Regelwissen','Praxis-Simulation'];
                        let active=0;
                        function updateProgress(){{
                            const controls=Array.from(form.querySelectorAll('[required]'));
                            const groups=new Map();
                            controls.forEach((el,index)=>{{
                                const key=el.type==='radio'?'radio:'+el.name:(el.name||'field:'+index);
                                if(!groups.has(key))groups.set(key,[]);
                                groups.get(key).push(el);
                            }});
                            let complete=0;
                            groups.forEach((group)=>{{
                                const first=group[0];
                                const done=first.type==='radio'?group.some(el=>el.checked):
                                    first.tagName==='SELECT'?Boolean(first.value):
                                    Boolean(String(first.value||'').trim())&&first.checkValidity();
                                if(done)complete++;
                            }});
                            const total=Math.max(1,groups.size);
                            const pct=Math.round(complete/total*100);
                            progressPercent.textContent=pct+'%';
                            progressBar.style.width=pct+'%';
                            progressLabel.textContent=complete+' von '+groups.size+' Pflichtfeldern erledigt';
                        }}
                        function showStep(index){{
                            active=Math.max(0,Math.min(index,panels.length-1));
                            panels.forEach((panel,i)=>panel.hidden=i!==active);
                            prev.hidden=active===0;
                            next.hidden=active===panels.length-1;
                            submit.hidden=active!==panels.length-1;
                            stepLabel.textContent='Schritt '+(active+1)+' von '+panels.length;
                            progressLabel.dataset.activeStep=String(active);
                            indicators.forEach((el,i)=>{{
                                el.classList.toggle('border-indigo-500/40',i===active);
                                el.classList.toggle('bg-indigo-500/10',i===active);
                                el.classList.toggle('border-slate-200',i!==active);
                            }});
                            const heading=panels[active].querySelector('h2,legend');
                            const label=heading?heading.textContent.trim():names[active];
                            stepLabel.setAttribute('aria-label',label);
                            window.scrollTo({{top:0,behavior:'smooth'}});
                            updateProgress();
                        }}
                        function firstInvalid(panel){{
                            return Array.from(panel.querySelectorAll('input,textarea,select')).find(el=>el.required&&!el.checkValidity());
                        }}
                        function validatePanel(panel){{
                            const invalid=firstInvalid(panel);
                            if(invalid){{invalid.reportValidity();invalid.focus({{preventScroll:true}});return false;}}
                            return true;
                        }}
                        prev.addEventListener('click',()=>showStep(active-1));
                        next.addEventListener('click',()=>{{
                            if(validatePanel(panels[active]))showStep(active+1);
                        }});
                        form.addEventListener('input',updateProgress);
                        form.addEventListener('change',updateProgress);
                        form.addEventListener('submit',event=>{{
                            for(let i=0;i<panels.length;i++){{
                                if(!validatePanel(panels[i])){{
                                    event.preventDefault();
                                    showStep(i);
                                    const invalid=firstInvalid(panels[i]);
                                    if(invalid)invalid.reportValidity();
                                    return;
                                }}
                            }}
                            submit.disabled=true;
                            submit.textContent='Wird sicher übermittelt …';
                        }});
                        showStep(0);
                    }})();
                    </script>
                </form>
                {draft_script}
                <div class="text-center"><a href="/" class="text-xs text-slate-400 hover:underline">← Zurück</a></div>
            </div>
        </main>
    </body></html>"""
    response = ws.HTMLResponse(page)
    ws.set_apply_session_cookie(response, request, applicant)  # sliding 3-hour session (E-12)
    return response


@router.get("/apply/login")
async def apply_login(request: ws.Request, career: str = ""):
    if not ws.pulse_public_site.public_access_enabled():
        raise ws.HTTPException(status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    if ws.rate_limited(ws.request_rate_key(request, "apply-oauth-login"), limit=15, window=600):
        return ws.rate_limit_response("Zu viele Bewerbungs-Login-Versuche. Bitte in einer Minute erneut versuchen.")
    state = ws.secrets.token_urlsafe(24)
    redirect_apply = ws.oauth_redirect_uri(request, application=True)
    url = (f"https://discord.com/oauth2/authorize?client_id={ws.CLIENT_ID}"
           f"&redirect_uri={ws.quote(redirect_apply, safe='')}"
           f"&response_type=code&scope=identify&state={state}")
    response=ws.RedirectResponse(url=url,status_code=303)
    response.set_cookie("apply_oauth_state",state,max_age=600,httponly=True,samesite="lax",secure=ws.oauth_cookie_secure(request))
    if ws.known_career(career):
        response.set_cookie(ws.APPLY_RETURN_COOKIE,ws.known_career(career),max_age=600,httponly=True,samesite="lax",secure=ws.oauth_cookie_secure(request))
    return response


@router.get("/apply/callback")
async def apply_callback(request: ws.Request, code: str=None, state: str=None, error: str=None, apply_oauth_state: str=ws.Cookie(None)):
    if not ws.pulse_public_site.public_access_enabled():
        raise ws.HTTPException(status_code=404, headers={"X-Robots-Tag": "noindex, nofollow"})
    if ws.rate_limited(ws.request_rate_key(request, "apply-oauth-callback"), limit=30, window=600):
        return ws.rate_limit_response("Zu viele Bewerbungs-Anmeldeversuche. Bitte in einer Minute erneut versuchen.")
    retry='<a href="/apply" class="px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold">Zur Bewerbung</a>'
    if error or not code or not state or not apply_oauth_state or not ws.hmac.compare_digest(state,apply_oauth_state):
        return ws.HTMLResponse(ws.simple_page('❌','Bewerbungs-Login fehlgeschlagen','Bitte erneut versuchen.',retry),status_code=400)
    redirect_apply=ws.oauth_redirect_uri(request, application=True)
    ud, problem = await ws.discord_oauth_identify(code, redirect_apply)  # P-12
    if ud is None: return ws.HTMLResponse(ws.simple_page('❌','Bewerbungs-Login fehlgeschlagen',problem,retry),status_code=502)
    session={'id':str(ud.get('id')),'username':ud.get('username'),'global_name':ud.get('global_name') or ud.get('username')}
    response=ws.RedirectResponse(ws.apply_return_path(request),status_code=303); ws.set_apply_session_cookie(response, request, session); response.delete_cookie('apply_oauth_state'); response.delete_cookie(ws.APPLY_RETURN_COOKIE); return response


@router.post("/apply/keepalive")
async def apply_keepalive(request: ws.Request, apply_session: str = ws.Cookie(None)):
    """K-01: renews the 3-hour application session while the applicant is typing (sliding expiry)."""
    if not ws.pulse_public_site.public_access_enabled():
        return ws.JSONResponse({"ok": False, "disabled": True}, status_code=403)
    applicant = ws.verify_session_token(apply_session, ws.TOKEN_APPLY)
    if not applicant:
        return ws.JSONResponse({"ok": False, "expired": True}, status_code=401)
    response = ws.JSONResponse({"ok": True, "expires_in": ws.APPLY_SESSION_SECONDS})
    ws.set_apply_session_cookie(response, request, applicant)
    return response


# =============================================================
# ROUTE: BEWERBUNGEN ÜBERSICHT (offen + Verlauf)
# =============================================================

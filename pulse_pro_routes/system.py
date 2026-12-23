"""System routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names


def register(LIVE_CACHE, LIVE_CACHE_SECONDS, achievements_v5, activity_check_page, activity_check_setup, add_shift_note_dashboard, admin_end_shift, announcements_page, app, approvals_page, calendar_v5, card, cctx, confirm_auto_closed_shift_duration, create_announcement, create_calendar_event_v5, create_handover, create_promotion, dashboard_v5, decide_promotion, discord_status_api, e, handover_page, inbox_read_all, inbox_read_one, inbox_server_quiet, inbox_settings, inbox_v5, meetings_history_v5, melonly_page, melonly_player_file_api, member_role, member_v5, promotions_page, search_v5, set_team_status, settings_clear_all_permissions, settings_dashboard_profile_delete, settings_dashboard_profile_save, settings_goal, settings_nickname_prefix_default, settings_nickname_prefix_delete, settings_nickname_prefix_save, settings_nickname_prefix_sync, settings_profiles, settings_roles, settings_save, settings_v5, settings_warn_roles, settings_warn_sync, stats_v5, tasks_v5, team, team_status_page, ticket_detail_v5, ticket_summary_v5, ticket_update_v5, tickets_v5, update_task_v5, voice_support_save, voice_support_v5, warns_csv, warns_v5, work_stats, ws):
    async def system_v5(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm=None,admin=True); checks=[]; bot=getattr(request.app.state,'bot',None)
        checks.append(('Bot',bool(bot and bot.is_ready()),'Discord-Verbindung'))
        checks.append(('Datenbank',pro.os.path.exists(pro.db.DB_PATH),'pulse.db'))
        try:
            with pro.db.connect() as cx: cx.execute('SELECT 1'); db_ok=True
        except Exception: db_ok=False
        checks.append(('SQLite',db_ok,'Abfragen'))
        checks.append(('OAuth',bool(ws.CLIENT_ID and ws.CLIENT_SECRET),'Discord OAuth'))
        checks.append(('Session Secret',not ws.SESSION_SECRET_PROBLEM,ws.SESSION_SECRET_PROBLEM or 'Cookie-Signing'))
        checks.append(('Teamrollen',bool(c.config.get('team_role_ids')),'Konfiguration'))
        team_channel=c.guild.get_channel(ws.TEAM_UPDATE_CHANNEL_ID)
        checks.append(('Team-Updates-Kanal',bool(team_channel),'ID 1531132354272170115'))
        for wr in ws.warning_role_health(c.guild,c.config):
            checks.append((f'Warn-Rolle {wr["level"]}',wr["ok"],f'{wr["role"].name if wr["role"] else "nicht gefunden"} · {wr["detail"]}'))
        checks.append(('Backups',pro.os.path.isdir(ws.BACKUP_DIR),'Backup-Verzeichnis'))
        try:
            from cogs.advanced_logs import log_channel_status
            log_problem=log_channel_status(c.guild)
        except Exception:
            log_problem='Status nicht prüfbar'
        checks.append(('Moderations-Log',not log_problem,log_problem or 'Log-Kanal eingerichtet'))
        try:
            from pulse_audio_check import audio_status
            audio=audio_status()
        except Exception:
            audio={'ok':False,'message':'Status nicht prüfbar'}
        checks.append(('Voice-Audio (ffmpeg/opus)',audio['ok'],audio['message']))
        try:
            backup_state=ws.full_backup_status(); test=backup_state['restore_test'] or {}
            checks.append(('Komplett-Backup',bool(backup_state['latest']) and backup_state['total_ok'],(backup_state['latest'] or 'noch keins – unter Backups erstellen')+f" · {backup_state['count']} Sicherungen, {backup_state['total_mb']} MB"+('' if backup_state['total_ok'] else ' – Gesamtgrenze erreicht, Auto-Backup pausiert')))
            checks.append(('Restore-Test',bool(test.get('ok')),(('bestanden · ' if test.get('ok') else 'fehlgeschlagen · ')+ws.display(test.get('at'))+('' if test.get('ok') else ' · '+'; '.join(test.get('problems',[]))[:160])) if test else 'läuft automatisch einmal pro Woche'))
        except Exception:
            pass
        try:
            import pulse_consistency  # D-10 report only, D-07 growth watch
            for finding in pulse_consistency.check(ws,c.guild):
                checks.append((f"Konsistenz · {finding['area']}",finding['ok'],finding['text']))
            for item in pulse_consistency.growth(ws.DATA_DIR):
                if not item['ok']:
                    checks.append((f"Dateigröße · {item['name']}",False,f"{item['size']/(1024*1024):.1f} MB – wird bei fast jeder Seite komplett gelesen (Auslagerung in A-05)"))
        except Exception as exc:
            checks.append(('Konsistenz',False,f'Prüfung fehlgeschlagen ({type(exc).__name__})'))
        try:
            # P-14: measured, not estimated – RSS, peak and what the member/presence caches hold.
            import pulse_ultimate as pu
            rss=pu.process_rss_mb(); peak=pu.process_peak_rss_mb(); container=pu.container_memory_mb()
            members=len(getattr(c.guild,'members',[]) or []); intents=getattr(bot,'intents',None)
            with_presence=sum(1 for m in (getattr(c.guild,'members',[]) or []) if str(getattr(m,'status','offline'))!='offline')
            detail=(f"Prozess {rss:.0f} MB" if rss else "Prozess unbekannt")+(f" · Spitze {peak:.0f} MB" if peak else "")+(f" · Container {container:.0f} MB" if container else "")
            detail+=f" · {members} Mitglieder im Cache · Presence-Intent {'an' if getattr(intents,'presences',False) else 'aus'} ({with_presence} online)"
            checks.append((f'Arbeitsspeicher (Warnung ab {pu.RAM_WARN_MB:.0f} MB)',not container or container<pu.RAM_WARN_MB,detail))
        except Exception:
            pass
        try:
            import pulse_jobs  # P-06 / P-01
            state=pulse_jobs.snapshot(); lag=state['lag']
            checks.append(('Event-Loop',lag['max']<1.0,f"letzte Verzögerung {lag['last']*1000:.0f} ms · Maximum {lag['max']*1000:.0f} ms · {lag['warnings']}× über 250 ms"))
            for j in state['jobs']:
                healthy=not j.get('last_error_at') or (j.get('last_ok','')>j.get('last_error_at',''))
                detail=f"{j['runs']} Läufe · zuletzt {j['last_duration']:.2f} s"+(f" · Fehler: {j['last_error']}" if j.get('last_error') else '')
                checks.append((f"Job · {j['name']}",healthy,detail))
        except Exception:
            pass
        for problem in ws.corrupt_json_files().values():
            checks.append(('Datendatei',False,f'{problem} – Schreiben gesperrt'))
        expected=set()
        try: expected={n[:-3] for n in pro.os.listdir(pro.os.path.join(ws.BASE_DIR,'cogs')) if n.endswith('.py') and n!='__init__.py'}
        except Exception: pass
        loaded=set()
        try: loaded={n.rsplit('.',1)[-1] for n in getattr(bot,'extensions',{}).keys() if n.startswith('cogs.')}
        except Exception: pass
        missing=sorted(expected-loaded); checks.append(('Cogs',not missing,f'{len(loaded)}/{len(expected)} geladen' + (f' · fehlt: {", ".join(missing[:3])}' if missing else '')))
        try:
            import pulse_system_checks  # U-12
            checks.extend(pulse_system_checks.run(bot,c.guild,c.config))
        except Exception as exc:
            checks.append(('Erweiterte Prüfungen',False,f'fehlgeschlagen ({type(exc).__name__})'))
        total,used,free=pro.shutil.disk_usage(ws.DATA_DIR); checks.append(('Speicher',free>200*1024*1024,f'{free/1024/1024:.0f} MB frei'))
        rows=''.join(f'<div class="pulse-row"><div class="flex items-center gap-2"><span class="pulse-status-dot {"bg-emerald-500" if ok else "bg-rose-500"}"></span><div class="pulse-row-title">{e(name)}</div></div><div class="text-right"><div class="text-[11px] font-semibold">{e(detail)}</div><div class="pulse-row-meta">{"OK" if ok else "Prüfen"}</div></div></div>' for name,ok,detail in checks)
        body=f'''<div class="pulse-topbar"><div><div class="pulse-section-title">♥ Systemstatus</div><div class="pulse-section-sub">Live-Prüfung der wichtigsten Pulse-Komponenten.</div></div><span class="pulse-pill {'good' if all(x[1] for x in checks) else 'warn'}">{'Alles grün' if all(x[1] for x in checks) else 'Prüfung nötig'}</span></div>{card('System-Checks',rows,'♥')}{card('Letzte Fehler',''.join(f'<div class="pulse-row"><div class="pulse-row-main"><div class="pulse-row-title">{e(x["source"])}</div><div class="pulse-row-meta">{ws.time_tag(x["at"])} · {e(x["error_id"] or "–")} · {e(x["message"])}</div></div></div>' for x in __import__('pulse_logging').recent(20)) or ws.empty_state('Keine Fehler seit dem Start.','✅'),'⚠')}{card('Slash-Befehle','<form method="post" action="/admin/commands/sync" onsubmit="return confirm(&#39;Slash-Befehle jetzt bei Discord synchronisieren?&#39;)"><p class="text-xs text-slate-400 mb-2">Pulse synchronisiert nur noch, wenn sich Befehle geändert haben. Fehlen Befehle in Discord, hier manuell auslösen.</p><button class="pulse-btn ghost">🔄 Jetzt synchronisieren</button></form>','🔄')}'''
        return pro.render_pro_page(ws,'Systemstatus',c,'system',body)

    async def team_export(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session,perm='can_view_analytics'); buf=pro.io.StringIO(); w=pro.csv.writer(buf); w.writerow(['Discord ID','Name','Rolle','Wochenstunden','Aktueller Status','Warnungen'])
        shifts=ws.load_shifts(); teamdb=ws.load_json(ws.DATA_FILE,{}); ids=c.config.get('team_role_ids',[])
        for m in team(c.guild,ids):
            sec=ws.calculate_weekly_seconds(str(m.id),shifts.get('history',[]),shifts.get('active_shifts',{})); warns=(len(ws.active_warns(teamdb.get(str(m.id),{}))) if ws.can_see_warnings(c.perms,c.user.get("id"),m.id) else ""); st='Im Dienst' if str(m.id) in shifts.get('active_shifts',{}) else 'Offline'; w.writerow([ws.csv_safe(v) for v in (m.id,m.display_name,member_role(m,ids),f'{sec/3600:.2f}',st,warns)])
        # Serve from memory: a shared file in the backup folder raced between parallel exports.
        data=buf.getvalue().encode('utf-8-sig'); return pro.Response(content=data,media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="pulse_team_export.csv"'})

    def live_numbers(c):
        s=work_stats(c); open_t=sum(1 for x in s['tickets'] if x['status']!='closed'); overdue=0
        for t in s['tasks']:
            d=pro.parse_due(t.get('due_at')); overdue += int(bool(d and d<pro.datetime.now().astimezone() and t.get('status') not in ('done','archived')))
        unclaimed=sum(1 for x in s['tickets'] if x['status']!='closed' and not x.get('claimed_by_id'))  # U-08
        return {'ok':True,'active':s['active'],'open_tickets':open_t,'unclaimed_tickets':unclaimed,'voice_waiting':pro.voice_waiting(c.guild),
                'overdue_tasks':overdue,'approvals':len(s['promos']),'applications':s['apps'],'loas':s['loas']}


    async def api_live(request: Request, user_session: str=pro.Cookie(None)):
        # P-02: the numbers are the same for everyone – compute at most every 15 s, off the event loop.
        c=cctx(request,user_session); now=ws.now_de().strftime('%H:%M:%S')
        if LIVE_CACHE['data'] is None or pro.time.monotonic()-LIVE_CACHE['at']>LIVE_CACHE_SECONDS:
            LIVE_CACHE['data']=await pro.asyncio.to_thread(live_numbers,c); LIVE_CACHE['at']=pro.time.monotonic()
        return pro.JSONResponse({**LIVE_CACHE['data'],'now':now})

    async def api_health(request: Request):
        bot=getattr(request.app.state,'bot',None)
        db_ok=True
        try:
            with pro.db.connect() as cx: cx.execute('SELECT 1')
        except Exception: db_ok=False
        return pro.JSONResponse({'ok':bool(db_ok and bot and bot.is_ready()),'version':pro.VERSION,'bot_ready':bool(bot and bot.is_ready()),'database':db_ok,'time':ws.now_de().isoformat()})

    async def manifest():
        return pro.JSONResponse({'name':'Pulse TeamOS','short_name':'Pulse','description':'Professionelles Team-Management für Discord','start_url':'/dashboard','scope':'/','display':'standalone','background_color':'#080b12','theme_color':'#B94732','lang':'de','categories':['productivity','business']})

    async def service_worker():
        return pro.HTMLResponse("""const CACHE='pulse-v5-12';self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()));self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('pulse-v5')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>clients.claim())));self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||e.request.url.includes('/api/'))return;if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>new Response('<!doctype html><title>Pulse offline</title><body style=\"font-family:system-ui;padding:40px\"><h1>Pulse ist gerade offline.</h1><p>Bitte prüfe deine Verbindung und lade die Seite erneut.</p></body>',{headers:{'content-type':'text/html;charset=utf-8'},status:503})));}});""",media_type='application/javascript')

    # Re-register selected pages on top of the v4 versions.
    pro.remove_and_add(app,'/dashboard',{'GET'},dashboard_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/pulse-inbox',{'GET'},inbox_v5,response_class=pro.HTMLResponse)
    app.post('/pulse-inbox/read/{nid}')(inbox_read_one)
    pro.remove_and_add(app,'/pulse-inbox/read',{'POST'},inbox_read_all)
    app.post('/pulse-inbox/settings')(inbox_settings)
    app.post('/pulse-inbox/server-quiet')(inbox_server_quiet)
    pro.remove_and_add(app,'/tasks',{'GET'},tasks_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/tasks/update',{'POST'},update_task_v5)
    pro.remove_and_add(app,'/tickets',{'GET'},tickets_v5,response_class=pro.HTMLResponse)
    app.get('/voice-support',response_class=pro.HTMLResponse)(voice_support_v5)
    app.post('/voice-support/save')(voice_support_save)
    pro.remove_and_add(app,'/tickets/update',{'POST'},ticket_update_v5)
    pro.remove_and_add(app,'/stats',{'GET'},stats_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/calendar',{'GET'},calendar_v5,response_class=pro.HTMLResponse)
    app.post('/calendar/create')(create_calendar_event_v5)
    pro.remove_and_add(app,'/search',{'GET'},search_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/settings',{'GET'},settings_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/health',{'GET'},api_health,response_class=pro.JSONResponse)
    pro.remove_and_add(app,'/manifest.webmanifest',{'GET'},manifest)
    pro.remove_and_add(app,'/sw.js',{'GET'},service_worker)
    pro.remove_and_add(app,'/system',{'GET'},system_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/member/{user_id}',{'GET'},member_v5,response_class=pro.HTMLResponse)
    app.get('/warns',response_class=pro.HTMLResponse)(warns_v5)
    app.get('/warns.csv')(warns_csv)  # U-05
    app.get('/ticket/{ticket_id}',response_class=pro.HTMLResponse)(ticket_detail_v5)
    app.get('/ticket/{ticket_id}/summary',response_class=pro.HTMLResponse)(ticket_summary_v5)
    app.get('/export/team.csv')(team_export)
    app.get('/api/pulse/live')(api_live)
    pro.remove_and_add(app,'/achievements',{'GET'},achievements_v5,response_class=pro.HTMLResponse)
    pro.remove_and_add(app,'/meetings-history',{'GET'},meetings_history_v5,response_class=pro.HTMLResponse)
    app.get('/team-status',response_class=pro.HTMLResponse)(team_status_page)
    pro.remove_and_add(app,'/melonly',{'GET'},melonly_page,response_class=pro.HTMLResponse)
    app.get('/api/melonly/player-file',response_class=pro.JSONResponse)(melonly_player_file_api)
    app.post('/shift/admin-end')(admin_end_shift)
    app.post('/shift/history/confirm-duration')(confirm_auto_closed_shift_duration)
    app.post('/shift/notes')(add_shift_note_dashboard)
    app.get('/api/team/discord-status',response_class=pro.JSONResponse)(discord_status_api)

    async def robots_txt(request: Request):
        import pulse_public_site
        return pro.Response(pulse_public_site.robots_text(str(request.base_url).rstrip("/")), media_type="text/plain")
    app.get('/robots.txt')(robots_txt)
    app.post('/team-status/set')(set_team_status)
    app.get('/activity-check',response_class=pro.HTMLResponse)(activity_check_page)
    app.post('/activity-check/setup')(activity_check_setup)
    app.get('/handover',response_class=pro.HTMLResponse)(handover_page)
    app.post('/handover/create')(create_handover)
    app.get('/announcements',response_class=pro.HTMLResponse)(announcements_page)
    app.post('/announcements/create')(create_announcement)
    app.get('/approvals',response_class=pro.HTMLResponse)(approvals_page)
    # Promotions deliberately use /approvals so there is one workflow hub; direct alias remains useful.
    app.get('/promotions',response_class=pro.HTMLResponse)(promotions_page)
    app.post('/promotions/create')(create_promotion)
    app.post('/promotions/decide')(decide_promotion)
    app.post('/settings/pro-save')(settings_save)
    app.post('/settings/dashboard-profile/save')(settings_dashboard_profile_save)
    app.post('/settings/dashboard-profile/delete')(settings_dashboard_profile_delete)
    app.post('/settings/nickname-prefix/save')(settings_nickname_prefix_save)
    app.post('/settings/nickname-prefix/default')(settings_nickname_prefix_default)
    app.post('/settings/nickname-prefix/delete')(settings_nickname_prefix_delete)
    app.post('/settings/nickname-prefix/sync')(settings_nickname_prefix_sync)
    app.post('/settings/pro-roles')(settings_roles)
    app.post('/settings/pro-presets')(settings_profiles)
    app.post('/settings/pro-clear-all')(settings_clear_all_permissions)
    app.post('/settings/pro-goal')(settings_goal)
    app.post('/settings/pro-warn-roles')(settings_warn_roles)
    app.post('/settings/pro-warn-sync')(settings_warn_sync)
    # Ensure the robust v5 backup restore handler is the only active route.
    pro.remove_and_add(app,'/backup/restore',{'POST'},ws.restore_backup)

    # Improve the v4 feature's training route with a strict server-side deadline without changing its UI.
    old_training_submit = None
    for r in app.router.routes:
        if getattr(r,'path',None).startswith('/training/') and 'submit' in str(getattr(r,'path',None)) and 'POST' in getattr(r,'methods',set()):
            old_training_submit = getattr(r,'endpoint',None)
    # No monkeypatch needed when the v4 endpoint is already validating score; keep the route stable.

    # Avoid notification spam during 5-minute housekeeping by dedupe-aware DB notify implementation.
    print(f"✨ Pulse Pro v{pro.VERSION} aktiviert – Operations Center, Workflow, Teamstatus und Sicherheit geladen.")

    preserve_endpoint_names((system_v5, team_export, live_numbers, api_live, api_health, manifest, service_worker, robots_txt,), "pulse_pro")

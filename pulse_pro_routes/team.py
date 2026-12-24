"""Team routes for pulse_pro."""

import pulse_pro as pro
from pulse_pro import (
    Request,
)
from pulse_registration_identity import preserve_endpoint_names
from pulse_shift_access import can_end_member_shift, can_manage_member_shifts
from pulse_shift_clock import shift_clock, shift_clock_head


def register(card, cctx, e, member_role, pill, team, ws):
    async def team_status_page(request: Request, user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session)
        can_view = bool(c.perms.get("can_view_team_status") or can_manage_member_shifts(c))
        if not can_view:
            raise pro.HTTPException(403,"Dafür fehlt dir die Berechtigung für den Teamstatus.")
        ids=c.config.get("team_role_ids",[])
        members=team(c.guild,ids)
        shifts=ws.load_shifts().get("active_shifts",{})
        now = ws.now_de()

        def discord_meta(m):
            raw=str(getattr(m,"status",pro.discord.Status.offline))
            return {"online":("🟢","Online","good"),"idle":("🟡","Abwesend / AFK","warn"),"dnd":("🔴","Nicht stören","bad"),"offline":("⚪","Offline","")}.get(raw,("⚪","Offline",""))

        def activity_name(m):
            for a in (getattr(m,"activities",[]) or []):
                value=getattr(a,"name",None) or getattr(a,"state",None)
                if value: return str(value)
            return ""

        status_counts={"online":0,"idle":0,"dnd":0,"offline":0}
        rows=[]
        for m in members:
            raw=str(getattr(m,"status",pro.discord.Status.offline))
            if raw not in status_counts: raw="offline"
            status_counts[raw]+=1
            ico,lab,kind=discord_meta(m)
            act=activity_name(m)
            sh=shifts.get(str(m.id))
            act_html=f" · {e(act)}" if act else ""
            duty=pill("Pause","warn") if sh and sh.get("status")=="break" else (pill("Im Dienst","good") if sh else pill("Keine Schicht"))
            shift_meta=""
            shift_stop=""
            if sh:
                shift_meta=f'<div class="pulse-row-meta">Schichtdauer: {shift_clock(ws, sh, now, "pulse-time")}</div>'
                if can_end_member_shift(c, m):
                    expected = ws.shift_event_id(m.id, sh.get("started_at_iso"))
                    shift_stop=f'<form action="/shift/admin-end" method="post" class="mt-2" data-confirm="Schicht von {e(m.display_name)} wirklich beenden?"><input type="hidden" name="target_user_id" value="{m.id}"><input type="hidden" name="expected_shift" value="{e(expected)}"><button type="submit" class="pulse-btn bad">⏹ Schicht beenden</button></form>'
            rows.append(f'<div class="pulse-row items-start" data-discord-user="{m.id}"><div class="flex items-start gap-3 min-w-0 flex-1"><div class="pulse-avatar">{e(pro.initials(m.display_name))}</div><div class="pulse-row-main"><div class="pulse-row-title">{e(m.display_name)}</div><div class="pulse-row-meta">{e(member_role(m,ids))} · <span data-status-label="{m.id}">{e(lab)}</span>{act_html}</div>{shift_meta}{shift_stop}</div></div><div class="text-right shrink-0"><div data-status-pill="{m.id}">{pill(ico+" "+lab,kind)}</div><div class="mt-1">{duty}</div></div></div>')

        team_html="".join(rows) or '<div class="pulse-empty">Keine Teamrollen konfiguriert.</div>'
        body=f"""
        <div class="pulse-topbar"><div><div class="pulse-section-title">◉ Teamstatus</div><div class="pulse-section-sub">Der Status wird direkt aus der Discord-Presence des jeweiligen Mitglieds gelesen. Die Schicht wird separat angezeigt.</div></div><span class="pulse-pill good" role="status" aria-live="polite">Live · zuletzt <span id="statusUpdated">…</span></span></div>
        <div class="pulse-stat-grid">
          <div class="pulse-stat"><div class="icon">🟢</div><div class="label">Online</div><div id="countOnline" class="value">{status_counts["online"]}</div></div>
          <div class="pulse-stat"><div class="icon">🟡</div><div class="label">AFK</div><div id="countIdle" class="value">{status_counts["idle"]}</div></div>
          <div class="pulse-stat"><div class="icon">🔴</div><div class="label">Nicht stören</div><div id="countDnd" class="value">{status_counts["dnd"]}</div></div>
          <div class="pulse-stat"><div class="icon">⚪</div><div class="label">Offline</div><div id="countOffline" class="value">{status_counts["offline"]}</div></div>
        </div>
        {card("Discord-Teamstatus",team_html,"◉")}
        """
        head="<script>\nlet pulseStatusTimer=null;async function refreshDiscordStatuses(){try{const r=await fetch('/api/team/discord-status',{credentials:'same-origin',cache:'no-store'});if(r.status===401||r.status===403||r.redirected){clearTimeout(pulseStatusTimer);pulseStatusTimer=null;return;}const d=await r.json();if(!d.ok)return false;const t=document.getElementById('statusUpdated');if(t)t.textContent=new Date().toLocaleTimeString('de-DE');const counts={online:0,idle:0,dnd:0,offline:0};for(const x of d.members){counts[x.status]=(counts[x.status]||0)+1;const p=document.querySelector('[data-status-pill=\"'+x.id+'\"]');const l=document.querySelector('[data-status-label=\"'+x.id+'\"]');if(p)p.innerHTML=x.pill;if(l)l.textContent=x.label;}['online','idle','dnd','offline'].forEach(k=>{const el=document.getElementById('count'+k.charAt(0).toUpperCase()+k.slice(1));if(el)el.textContent=counts[k]||0;});return true;}catch(e){return false;}}\nlet pulseStatusDelay=10000;function scheduleStatuses(){clearTimeout(pulseStatusTimer);pulseStatusTimer=setTimeout(async()=>{if(document.visibilityState!=='hidden'){const ok=await refreshDiscordStatuses();pulseStatusDelay=ok===false?Math.min(pulseStatusDelay*2,300000):10000;}if(pulseStatusTimer!==null)scheduleStatuses();},pulseStatusDelay);}\ndocument.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')refreshDiscordStatuses();});\nrefreshDiscordStatuses();scheduleStatuses();\n</script>"
        return pro.render_pro_page(ws,"Teamstatus",c,"team-status",body,head + shift_clock_head(ws.now_de()))

    async def discord_status_api(request: Request, user_session: str=pro.Cookie(None)):
        # Same rule as the /team-status page itself; otherwise leaders saw the page while its
        # live refresh failed with 403 every 10 seconds.
        c=cctx(request,user_session,perm=None)
        if not (c.perms.get("can_view_team_status") or can_manage_member_shifts(c)):
            raise pro.HTTPException(403,"Dafür fehlt dir die Berechtigung für den Teamstatus.")
        ids=c.config.get("team_role_ids",[]); members=team(c.guild,ids)
        mapping={"online":("🟢","Online","good"),"idle":("🟡","Abwesend / AFK","warn"),"dnd":("🔴","Nicht stören","bad"),"offline":("⚪","Offline","")}
        out=[]
        for m in members:
            st=str(getattr(m,"status",pro.discord.Status.offline)); ico,lab,kind=mapping.get(st,("⚪","Offline","")); act=""
            for a in (getattr(m,"activities",[]) or []):
                act=str(getattr(a,"name",None) or getattr(a,"state",None) or "")
                if act: break
            out.append({"id":m.id,"status":st,"label":lab,"activity":act,"pill":pill(ico+" "+lab,kind)})
        return pro.JSONResponse({"ok":True,"members":out,"updated_at":ws.now_de().isoformat()})

    async def set_team_status(request: Request, status: str=pro.Form(...), message: str=pro.Form(""), user_session: str=pro.Cookie(None)):
        c=cctx(request,user_session); pro.db.set_team_status(c.user['id'],c.user.get('global_name') or c.user.get('username') or 'Team',status,message.strip()[:160]); pro.db.record_event('status_changed','user',c.user['id'],c.user['id'],c.user.get('global_name') or 'Team',{'status':status,'message':message.strip()[:160]}); return ws.back('/team-status','Status gespeichert.')

    # ---------------- Handover ----------------

    preserve_endpoint_names((team_status_page, discord_status_api, set_team_status,), "pulse_pro")
    return (discord_status_api, set_team_status, team_status_page,)

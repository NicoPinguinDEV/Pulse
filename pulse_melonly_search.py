"""Shared Roblox suggestions, profile preview and player file for Melonly forms."""

MELOONLY_SEARCH_HEAD = r'''<script>
// This extra script is inserted into <head>, so wait until Melonly's form exists.
document.addEventListener("DOMContentLoaded", function(){
  const name=document.getElementById("melonlyName");
  if(!name)return;
  const id=document.getElementById("melonlyId");
  const box=document.getElementById("melonlySuggestions");
  const preview=document.getElementById("melonlyPreview");
  let searchTimer=null, exactTimer=null, latestSearchRequest=0, latestExactRequest=0;

  function norm(v){ return String(v || "").trim().replace(/^@+/, ""); }
  function hideSuggestions(){
    clearTimeout(searchTimer);
    latestSearchRequest++;
    box.hidden=true;
    box.innerHTML="";
  }
  function pickUser(u){
    name.value=u.name || "";
    id.value=u.id || "";
    hideSuggestions();
    name.focus();
    fileCtl.typing(norm(u.name || ""));
    loadExact(u.name || "", u);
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
    box.hidden=false;
  }
  function searchUsers(v){
    clearTimeout(searchTimer);
    const q=norm(v), requestId=++latestSearchRequest;
    if(q.length<2)return;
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
  const onHome=form.dataset.melonlyHome!==undefined;
  let fileToken=0;
  function fileStatus(text,isError){
    if(!filePanel||!globalPanel)return;
    filePanel.innerHTML="";
    const box=document.createElement("div");
    box.className="pulse-empty"+(isError ? " text-rose-500" : "");
    box.textContent=text;
    filePanel.appendChild(box);
    filePanel.hidden=false;
    globalPanel.hidden=true;
  }
  const fileCtl={
    global:function(){
      fileToken++;
      if(!filePanel||!globalPanel)return;
      if(globalPanel.dataset.lazy){location.assign("/melonly");return;}  // opened as a player file: the list was not sent
      filePanel.hidden=true;
      filePanel.innerHTML="";
      globalPanel.hidden=false;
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
          filePanel.hidden=false;
          globalPanel.hidden=true;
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
  if(!onHome&&returnTo){
    form.addEventListener("submit",function(){
      returnTo.value=/^\d{1,15}$/.test(id.value.trim()) ? "/melonly?player_file="+id.value.trim() : "/melonly";
    });
  }
  function loadExact(v, selectedUser){
    clearTimeout(exactTimer);
    const q=norm(v), requestId=++latestExactRequest;
    const hasSelectedId=selectedUser && /^\d{1,15}$/.test(String(selectedUser.id||""));
    function isCurrent(){
      return requestId===latestExactRequest && norm(name.value).toLowerCase()===q.toLowerCase();
    }
    function exactFailed(message){
      if(hasSelectedId)fileCtl.resolved(selectedUser);
      else fileCtl.failed(message);
    }
    preview.hidden=true;
    preview.replaceChildren();
    if(q.length<3){
      if(hasSelectedId)fileCtl.resolved(selectedUser);
      return;
    }
    exactTimer=setTimeout(function(){
      fetch("/api/roblox-user?username="+encodeURIComponent(q),{cache:"no-store"})
        .then(function(r){return r.json();})
        .then(function(d){
          if(!isCurrent())return;
          if(!d.success){exactFailed(d.message);return;}
          id.value=d.id || "";
          fileCtl.resolved(d);
          if(preview){
            preview.innerHTML="";
            const row=document.createElement("div");
            row.className="pulse-row";
            const img=document.createElement("img");
            if(d.avatarUrl)img.src=d.avatarUrl;
            img.alt="";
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
            preview.hidden=false;
          }
        })
        .catch(function(){
          if(isCurrent())exactFailed("Roblox ist gerade nicht erreichbar – bitte kurz warten und erneut versuchen.");
        });
    },300);
  }
  name.addEventListener("input",function(){
    const q=norm(name.value);
    if(name.value!==q)name.value=q;
    id.value="";
    hideSuggestions();
    searchUsers(q);
    fileCtl.typing(q);
    loadExact(q);
  });
  form.addEventListener("keydown",function(event){
    if(event.key==="Escape" && !box.hidden){
      hideSuggestions();
      name.focus();
    }
  });
  form.addEventListener("focusout",function(event){
    if(!box.contains(event.relatedTarget) && event.relatedTarget!==name &&
       (event.target===name || box.contains(event.target))){
      setTimeout(function(){
        if(document.activeElement!==name && !box.contains(document.activeElement))hideSuggestions();
      },180);
    }
  });
  if(onHome){
    filePanel.addEventListener("click",function(event){
      if(!event.target.closest("[data-melonly-close]"))return;
      event.preventDefault();
      clearTimeout(exactTimer);
      latestExactRequest++;
      name.value="";
      name.dispatchEvent(new Event("input"));
      name.focus();
    });
  }
});
</script>'''

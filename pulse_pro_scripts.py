"""Embedded dashboard scripts for Pulse Pro."""

PRO_JS = r"""
<script>
(function(){
  const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>Array.from(r.querySelectorAll(s));
  let paletteOpener=null;
  window.pulseTogglePalette=function(open=true){
    const m=$('#pulseCommandModal');
    if(!m)return;
    if(open){
      paletteOpener=document.activeElement;
      m.classList.add('show');m.setAttribute('aria-hidden','false');
      const input=$('#pulseCmdFilter',m);
      if(input){input.value='';if(typeof window.pulseFilterCmd==='function')window.pulseFilterCmd('');input.focus();}
    }else{
      m.classList.remove('show');m.setAttribute('aria-hidden','true');
      if(paletteOpener&&paletteOpener.isConnected&&typeof paletteOpener.focus==='function')paletteOpener.focus();
      paletteOpener=null;
    }
  };
  document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();pulseTogglePalette(true)} if(e.key==='Escape')pulseTogglePalette(false)});
  document.addEventListener('click',e=>{const modal=$('#pulseCommandModal'); if(e.target===modal)pulseTogglePalette(false);});
  // P-02: no polling in background tabs, back-off after errors (30 s -> max. 5 min).
  // U-08: pages with a live view ([data-live-view]) refresh every 15 s (= server cache), others every 30 s.
  const liveBase=()=>document.querySelector('[data-live-view]')?15000:30000;
  let liveDelay=liveBase(), liveTimer=null;
  function liveSchedule(){clearTimeout(liveTimer); liveTimer=setTimeout(live,liveDelay);}
  function liveStale(on){$$('[data-live-view]').forEach(el=>el.classList.toggle('pulse-live-stale',on));}
  function live(){if(document.visibilityState==='hidden'){liveSchedule();return;}
    fetch('/api/pulse/live',{credentials:'same-origin'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json();}).then(d=>{liveDelay=liveBase(); liveStale(false); $$('[data-live]').forEach(el=>{const k=el.dataset.live;if(d[k]!==undefined)el.textContent=d[k]}); if(d.now){$$('[data-live-time]').forEach(el=>el.textContent=d.now)}}).catch(()=>{liveDelay=Math.min(liveDelay*2,300000); liveStale(true);}).finally(liveSchedule);}
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')live();});
  // This script runs in <head>: decide after the page exists whether it has a live view (then fetch at once).
  const liveStart=()=>{liveDelay=liveBase(); if(document.querySelector('[data-live-view]'))live(); else liveSchedule();};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',liveStart); else liveStart();
  window.pulseLive=live;
  if('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(()=>{});
  // Delegated: this script runs in <head>, a direct lookup found no forms (log delete and shift end had no question).
  document.addEventListener('submit',e=>{const f=e.target; if(f instanceof HTMLFormElement&&f.dataset.confirm&&!confirm(f.dataset.confirm))e.preventDefault();},true);

  // U-04: no double submit, visible progress; inputs survive an error redirect (?t=err)
  const FORM_KEY='pulse:form:'+location.pathname;
  const params=new URLSearchParams(location.search);
  function formId(f,i){return (f.getAttribute('action')||location.pathname)+'#'+i;}
  function restorable(el){return el.name&&!['hidden','password','file','submit','button'].includes(el.type)&&!el.closest('[data-no-restore]');}
  function restoreForms(){  // runs after the page is parsed (this script lives in <head>)
    try{
      if(params.get('t')==='err'){
        const saved=JSON.parse(sessionStorage.getItem(FORM_KEY)||'{}');
        $$('form').forEach((f,i)=>{const data=saved[formId(f,i)]; if(!data)return;
          Array.from(f.elements).filter(restorable).forEach(el=>{if(!(el.name in data))return; const v=data[el.name];
            if(el.type==='checkbox'||el.type==='radio')el.checked=Array.isArray(v)?v.includes(el.value):!!v;
            else if(el.tagName==='SELECT'&&!Array.from(el.options).some(o=>o.value===v)){}
            else el.value=v;});});
      }
      if(params.get('t')==='ok')sessionStorage.removeItem(FORM_KEY);
    }catch(_){}
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',restoreForms); else restoreForms();
  document.addEventListener('submit',e=>{
    const f=e.target; if(!(f instanceof HTMLFormElement))return;
    setTimeout(()=>{ if(e.defaultPrevented)return;
      try{const all=JSON.parse(sessionStorage.getItem(FORM_KEY)||'{}'); const i=$$('form').indexOf(f); const data={};
        Array.from(f.elements).filter(restorable).forEach(el=>{if(el.type==='checkbox'||el.type==='radio'){if(el.checked)(data[el.name]=data[el.name]||[]).push(el.value);}else data[el.name]=el.value;});
        all[formId(f,i)]=data; sessionStorage.setItem(FORM_KEY,JSON.stringify(all));}catch(_){}
      $$('button[type=submit],button:not([type])',f).forEach(b=>{b.dataset.busy='1'; b.disabled=true; b.dataset.label=b.innerHTML; b.innerHTML='⏳ '+b.innerHTML;});
      setTimeout(()=>$$('button[data-busy="1"]',f).forEach(b=>{b.disabled=false; b.dataset.busy=''; if(b.dataset.label)b.innerHTML=b.dataset.label;}),8000);
    },0);
  });
  // U-09: relative times ("vor 5 Min.") with the exact time as tooltip
  function rel(iso){const t=new Date(iso); if(isNaN(t))return null; const s=Math.round((Date.now()-t)/1000); const a=Math.abs(s), f=s>=0?'vor ':'in ';
    if(a<45)return s>=0?'gerade eben':'gleich'; if(a<3600)return f+Math.round(a/60)+' Min.'; if(a<86400)return f+Math.round(a/3600)+' Std.'; if(a<86400*30)return f+Math.round(a/86400)+' Tg.'; return null;}
  function relTimes(){$$('time[data-relative]').forEach(el=>{const r=rel(el.getAttribute('datetime')); if(r)el.textContent=r;});}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',relTimes); else relTimes();
  setInterval(relTimes,60000);
})();
</script>
"""


PARTICLE_JS = r"""
<script>
(function(){
  if(window.PulseParticles)return;
  const RM=window.matchMedia('(prefers-reduced-motion: reduce)'), FINE=window.matchMedia('(pointer: fine)');
  const root=document.documentElement;
  let cv=null, ctx=null, W=0, H=0, dpr=1, parts=[], raf=0, running=false, sprite=null, resizeQ=0, linkD=130;
  let customColor='', customRgb='';
  const mouse={x:-1e4,y:-1e4,on:false,r:150};
  function makeSprite(){  // pre-rendered glow instead of canvas shadows (cheap drawImage per particle)
    const s=document.createElement('canvas'); s.width=s.height=64; const g=s.getContext('2d');
    const r=g.createRadialGradient(32,32,0,32,32,32);
    const glow=customRgb||'240,49,76', center=customRgb||'255,104,121';
    r.addColorStop(0,'rgba('+center+',1)'); r.addColorStop(.18,'rgba('+glow+',.85)'); r.addColorStop(.45,'rgba('+glow+',.22)'); r.addColorStop(1,'rgba('+glow+',0)');
    g.fillStyle=r; g.fillRect(0,0,64,64); return s;
  }
  function count(){
    const small=W<768||!FINE.matches, area=W*H;
    let n=Math.round(area/(small?26000:21000));
    n=Math.min(n,small?36:100); n=Math.max(n,small?16:32);
    if((navigator.hardwareConcurrency||8)<=4)n=Math.round(n*.7);
    return n;
  }
  function spawn(){
    const z=.35+Math.random()*.65, a=Math.random()*Math.PI*2, sp=(.06+Math.random()*.16)*z;
    const x=Math.random()*W, y=Math.random()*H;
    return {hx:x,hy:y,x:x,y:y,vx:0,vy:0,dx:Math.cos(a)*sp,dy:Math.sin(a)*sp,z:z,s:(.6+Math.random()*1.5)*z+.35,
            dark:Math.random()<.35,ph:Math.random()*6.283};
  }
  function resize(){
    resizeQ=0; if(!cv)return;
    W=window.innerWidth; H=window.innerHeight;
    dpr=Math.min(window.devicePixelRatio||1,W<768?1.5:1.75);
    cv.width=Math.round(W*dpr); cv.height=Math.round(H*dpr); ctx.setTransform(dpr,0,0,dpr,0,0);
    linkD=W<768?95:Math.min(150,110+W/64); mouse.r=W<768?110:150;
    const n=count();
    for(const p of parts){if(p.hx>W)p.hx=p.x=Math.random()*W; if(p.hy>H)p.hy=p.y=Math.random()*H;}
    while(parts.length<n)parts.push(spawn()); if(parts.length>n)parts.length=n;
    if(!running)draw(0);
  }
  function step(t){
    const R=mouse.r, R2=R*R;
    for(const p of parts){
      // home drifts slowly and wraps; the visible particle is spring-bound to its home
      p.hx+=p.dx; p.hy+=p.dy;
      if(p.hx<-20){p.hx+=W+40;p.x+=W+40;} else if(p.hx>W+20){p.hx-=W+40;p.x-=W+40;}
      if(p.hy<-20){p.hy+=H+40;p.y+=H+40;} else if(p.hy>H+20){p.hy-=H+40;p.y-=H+40;}
      p.vx+=(p.hx-p.x)*.0065; p.vy+=(p.hy-p.y)*.0065;
      if(mouse.on){
        const ex=p.x-mouse.x, ey=p.y-mouse.y, d2=ex*ex+ey*ey;
        if(d2<R2){const d=Math.sqrt(d2)||.01, f=1-d/R; const k=(f*f*2.4+(d<R*.55?f*1.6:0))*(.6+p.z*.4); p.vx+=ex/d*k; p.vy+=ey/d*k;}
      }
      p.vx*=.885; p.vy*=.885; p.x+=p.vx; p.y+=p.vy;
    }
  }
  function draw(t){
    const dark=document.documentElement.classList.contains('dark');
    ctx.clearRect(0,0,W,H);
    const L=linkD, L2=L*L, n=parts.length, lineColor=customRgb||(dark?'255,45,55':'220,30,40'), la=dark?.25:.14, R=mouse.r;
    ctx.lineWidth=.7;
    for(let i=0;i<n;i++){const a=parts[i];
      for(let j=i+1;j<n;j++){const b=parts[j], ex=a.x-b.x; if(ex>L||ex<-L)continue; const ey=a.y-b.y; if(ey>L||ey<-L)continue;
        const d2=ex*ex+ey*ey; if(d2>L2)continue;
        let al=(1-Math.sqrt(d2)/L)*la*Math.min(a.z,b.z);
        if(mouse.on){const mx=(a.x+b.x)/2-mouse.x, my=(a.y+b.y)/2-mouse.y, md=Math.sqrt(mx*mx+my*my); if(md<R)al*=Math.max(0,(md-R*.45)/(R*.55));}
        if(al<.01)continue;
        ctx.strokeStyle='rgba('+lineColor+','+al.toFixed(3)+')'; ctx.beginPath(); ctx.moveTo(a.x,a.y); ctx.lineTo(b.x,b.y); ctx.stroke();}}
    for(const p of parts){
      const tw=.75+.25*Math.sin(t*.0012+p.ph), al=(dark?.52:.32)*p.z*tw;
      if(p.s>1.3){ctx.globalAlpha=al*(dark?.7:.30); const g=p.s*7; ctx.drawImage(sprite,p.x-g/2,p.y-g/2,g,g);}
      ctx.globalAlpha=Math.min(1,al+.2); ctx.fillStyle=customColor||(p.dark?'#911A30':(dark?'#F0314C':'#B21C32'));
      ctx.beginPath(); ctx.arc(p.x,p.y,p.s,0,6.283); ctx.fill();
    }
    ctx.globalAlpha=1;
  }
  function frame(t){
    if(!cv||!cv.isConnected){destroy();return;}  // canvas removed/replaced: release everything
    step(t); draw(t); raf=requestAnimationFrame(frame);
  }
  function backgroundHidden(){const data=document.documentElement.dataset;return data.appearanceMotion==='off'||data.appearanceParticles==='off';}
  function start(){if(running||RM.matches||backgroundHidden()||document.visibilityState==='hidden')return; running=true; raf=requestAnimationFrame(frame);}
  function stop(){running=false; cancelAnimationFrame(raf); raf=0;}
  function onMove(e){if(e.pointerType&&e.pointerType!=='mouse'&&e.pointerType!=='pen')return; mouse.x=e.clientX; mouse.y=e.clientY; mouse.on=true;}
  function onOut(e){if(!e.relatedTarget)mouse.on=false;}
  function onResize(){if(!resizeQ)resizeQ=requestAnimationFrame(resize);}
  function onVis(){document.visibilityState==='hidden'?stop():start();}
  function onMotion(){if(RM.matches){stop(); mouse.on=false; draw(0);} else start();}
  function updateColor(){
    const color=root.style.getPropertyValue('--user-accent');
    const next=/^#[0-9a-f]{6}$/.test(color)?color:'';
    if(sprite&&next===customColor)return;
    customColor=next;
    customRgb=next?root.style.getPropertyValue('--user-accent-rgb'):'';
    sprite=makeSprite();
  }
  function onAppearance(){
    updateColor();
    backgroundHidden()?stop():start();
    if(!running&&!backgroundHidden())draw(0);
  }
  function destroy(){
    stop(); cancelAnimationFrame(resizeQ);
    window.removeEventListener('pointermove',onMove); document.removeEventListener('pointerout',onOut);
    window.removeEventListener('resize',onResize); document.removeEventListener('visibilitychange',onVis);
    document.removeEventListener('pulse:appearance-change',onAppearance);
    if(RM.removeEventListener)RM.removeEventListener('change',onMotion);
    if(cv&&cv.isConnected)cv.remove(); cv=ctx=null; parts=[]; window.PulseParticles=null;
  }
  function init(){
    if(cv||!document.body||!window.HTMLCanvasElement)return;
    cv=document.createElement('canvas'); cv.id='pulseParticles'; cv.setAttribute('aria-hidden','true');
    ctx=cv.getContext('2d',{alpha:true}); if(!ctx){cv=null;return;}
    updateColor(); document.body.insertBefore(cv,document.body.firstChild); resize();
    window.addEventListener('pointermove',onMove,{passive:true}); document.addEventListener('pointerout',onOut,{passive:true});
    window.addEventListener('resize',onResize,{passive:true}); document.addEventListener('visibilitychange',onVis);
    document.addEventListener('pulse:appearance-change',onAppearance);
    if(RM.addEventListener)RM.addEventListener('change',onMotion);
    draw(0); start();
  }
  window.PulseParticles={destroy:destroy,stats:()=>({count:parts.length,running:running,dpr:dpr,mouse:mouse.on,
      maxOffset:parts.reduce((m,p)=>Math.max(m,Math.hypot(p.x-p.hx,p.y-p.hy)),0)}),
    near:(x,y,r)=>parts.filter(p=>(p.x-x)**2+(p.y-y)**2<r*r).length};  // read-only probe for tests
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true}); else init();
})();
</script>
"""


PULSE_INTERACTION_JS = r"""
<script>
(function(){
  if(window.PulseCustomCursor||!window.matchMedia||!document.body)return;
  const reduced=window.matchMedia("(prefers-reduced-motion: reduce)");
  const fine=window.matchMedia("(pointer: fine)");
  const hover=window.matchMedia("(hover: hover)");
  if(reduced.matches||!fine.matches||!hover.matches)return;

  const root=document.createElement("div");
  root.id="pulseCustomCursor";
  root.setAttribute("aria-hidden","true");
  root.innerHTML='<span class="pulse-cursor-ring"></span><span class="pulse-cursor-dot"></span>';
  document.body.appendChild(root);
  document.body.classList.add("pulse-cursor-enabled");
  let active=true;

  function elementFrom(node){
    if(!node)return null;
    return node.nodeType===1?node:node.parentElement||null;
  }
  function setHover(node){
    const el=elementFrom(node);
    if(!el){document.body.classList.remove("pulse-cursor-hover","pulse-cursor-text");return;}
    const textEntry=el.closest('input:not([type="checkbox"]):not([type="radio"]):not([type="button"]):not([type="submit"]):not([type="file"]),textarea,[contenteditable="true"]');
    const interactive=el.closest('a[href],button:not([disabled]),summary,[role="button"],[aria-haspopup],input[type="submit"],input[type="button"],.pulse-btn,.pulse-icon-btn,.pulse-command-item,[data-cursor-hover]');
    document.body.classList.toggle("pulse-cursor-text",!!textEntry);
    document.body.classList.toggle("pulse-cursor-hover",!!interactive&&!textEntry);
  }
  function move(event){
    if(document.documentElement.dataset.appearanceCursor==="system")return;
    if(event.pointerType&&event.pointerType!=="mouse"){
      root.classList.remove("is-visible");
      setHover(null);
      return;
    }
    root.style.setProperty("--pulse-cursor-x",Math.round(event.clientX)+"px");
    root.style.setProperty("--pulse-cursor-y",Math.round(event.clientY)+"px");
    root.classList.add("is-visible");
    setHover(event.target);
  }
  function pointerOver(event){setHover(event.target);}
  function pointerOut(event){
    if(!event.relatedTarget){
      root.classList.remove("is-visible");
      setHover(null);
    }else setHover(event.relatedTarget);
  }
  function pointerDown(event){
    if(!event.pointerType||event.pointerType==="mouse")document.body.classList.add("pulse-cursor-pressed");
  }
  function pointerUp(){document.body.classList.remove("pulse-cursor-pressed");}
  function hide(){
    root.classList.remove("is-visible");
    document.body.classList.remove("pulse-cursor-hover","pulse-cursor-text","pulse-cursor-pressed");
  }
  function destroy(){
    if(!active)return;
    active=false;
    window.removeEventListener("pointermove",move);
    window.removeEventListener("blur",hide);
    document.removeEventListener("pointerout",pointerOut,true);
    document.removeEventListener("pointerover",pointerOver,true);
    document.removeEventListener("pointerdown",pointerDown,true);
    document.removeEventListener("pointerup",pointerUp,true);
    document.removeEventListener("pointercancel",pointerUp,true);
    document.removeEventListener("visibilitychange",onVisibility);
    window.removeEventListener("pagehide",destroy);
    if(reduced.removeEventListener)reduced.removeEventListener("change",onPreferenceChange);
    else if(reduced.removeListener)reduced.removeListener(onPreferenceChange);
    if(fine.removeEventListener)fine.removeEventListener("change",onPreferenceChange);
    else if(fine.removeListener)fine.removeListener(onPreferenceChange);
    if(hover.removeEventListener)hover.removeEventListener("change",onPreferenceChange);
    else if(hover.removeListener)hover.removeListener(onPreferenceChange);
    root.remove();
    document.body.classList.remove("pulse-cursor-enabled","pulse-cursor-hover","pulse-cursor-text","pulse-cursor-pressed");
    delete window.PulseCustomCursor;
  }
  function onVisibility(){if(document.visibilityState==="hidden")hide();}
  function onPreferenceChange(){if(reduced.matches||!fine.matches||!hover.matches)destroy();}
  window.addEventListener("pointermove",move,{passive:true});
  window.addEventListener("blur",hide);
  document.addEventListener("pointerout",pointerOut,true);
  document.addEventListener("pointerover",pointerOver,true);
  document.addEventListener("pointerdown",pointerDown,true);
  document.addEventListener("pointerup",pointerUp,true);
  document.addEventListener("pointercancel",pointerUp,true);
  document.addEventListener("visibilitychange",onVisibility);
  window.addEventListener("pagehide",destroy,{once:true});
  if(reduced.addEventListener)reduced.addEventListener("change",onPreferenceChange);
  else if(reduced.addListener)reduced.addListener(onPreferenceChange);
  if(fine.addEventListener)fine.addEventListener("change",onPreferenceChange);
  else if(fine.addListener)fine.addListener(onPreferenceChange);
  if(hover.addEventListener)hover.addEventListener("change",onPreferenceChange);
  else if(hover.addListener)hover.addListener(onPreferenceChange);
  window.PulseCustomCursor={destroy:destroy};
})();
</script>
"""

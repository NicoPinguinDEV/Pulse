"""Embedded dashboard styles for Pulse Pro."""

PRO_CSS = r"""
<style>
:root{--p:#B21C32;--p2:#C01D36;--p3:#F0314C;--bg:#F4F4F5;--surface:#FFFFFF;--surface2:#F7F7F8;--surface3:#EFEFF1;--border:#E4E4E7;--text:#18181B;--muted:#71717A;--good:#12B76A;--warn:#F79009;--bad:#F04438;--glow:rgba(240,49,76,.14);--shadow:0 18px 50px rgba(24,24,27,.07)}
.dark{--p:#FF6879;--p2:#F0314C;--p3:#FF6879;--bg:#08090B;--bg2:#0E1014;--surface:#13161B;--surface2:#191D24;--surface3:#1F242C;--border:rgba(255,255,255,.07);--text:#F5F5F5;--muted:#A1A1AA;--glow:rgba(240,49,76,.20);--shadow:0 18px 60px rgba(0,0,0,.45)}
html{scroll-behavior:smooth}body{background:var(--bg)!important;color:var(--text)}
.pulse-shell{max-width:1480px;margin:0 auto;width:100%}.pulse-topbar{position:sticky;top:12px;z-index:25;display:flex;align-items:center;justify-content:space-between;gap:14px;padding:12px 14px;margin-bottom:22px;border:1px solid var(--border);background:color-mix(in srgb,var(--surface) 88%,transparent);backdrop-filter:blur(18px);border-radius:18px;box-shadow:var(--shadow)}
.pulse-brand{display:flex;align-items:center;gap:10px}.pulse-brand-mark{width:38px;height:38px;border-radius:13px;display:grid;place-items:center;background:linear-gradient(135deg,var(--p),var(--p2));color:white;font-weight:800;box-shadow:0 10px 24px rgba(var(--user-accent-rgb,240,49,76),.28)}
.pulse-search{display:flex;align-items:center;gap:10px;flex:1;max-width:560px;border:1px solid var(--border);background:var(--surface2);border-radius:13px;padding:10px 12px;color:var(--muted)}.pulse-search input{border:0;outline:0;background:transparent;width:100%;color:var(--text);font-size:13px}
.pulse-icon-btn{width:38px;height:38px;border:1px solid var(--border);background:var(--surface2);border-radius:12px;display:grid;place-items:center;transition:border-color .18s ease,background .18s ease,color .18s ease}.pulse-icon-btn:hover{border-color:var(--user-accent,#FF6879)}.pulse-hero{position:relative;overflow:hidden;border:1px solid rgba(var(--user-accent-rgb,240,49,76),.18);border-radius:26px;padding:28px;background:linear-gradient(135deg,rgba(25,29,35,.98),rgba(178,28,50,.92));color:white;box-shadow:0 24px 60px rgba(0,0,0,.22)}.pulse-hero:after{content:"";position:absolute;width:240px;height:240px;border-radius:50%;right:-80px;top:-100px;background:rgba(255,255,255,.09);box-shadow:0 0 0 28px rgba(255,255,255,.035),0 0 0 56px rgba(255,255,255,.02)}
.pulse-hero-grid{position:relative;z-index:2;display:grid;grid-template-columns:minmax(0,1.4fr) minmax(280px,.6fr);gap:20px;align-items:end}.pulse-kicker{font-size:11px;letter-spacing:.12em;text-transform:uppercase;opacity:.72;font-weight:700}.pulse-title{font-size:31px;line-height:1.05;font-weight:850;margin-top:7px}.pulse-sub{font-size:13px;line-height:1.6;opacity:.82;max-width:700px;margin-top:10px}.pulse-hero-box{border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);border-radius:18px;padding:16px}.pulse-hero-box .label{font-size:10px;opacity:.72}.pulse-hero-box .value{font-size:27px;font-weight:850;margin-top:5px}.pulse-stat-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:16px 0 22px}.pulse-stat{padding:15px;border:1px solid var(--border);background:var(--surface);border-radius:17px;box-shadow:0 6px 24px rgba(15,23,42,.04)}.pulse-stat .icon{font-size:18px}.pulse-stat .label{font-size:10px;color:var(--muted);margin-top:9px}.pulse-stat .value{font-size:21px;font-weight:800;margin-top:2px}.pulse-grid{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(320px,.7fr);gap:18px}.pulse-two{display:grid;grid-template-columns:1fr 1fr;gap:18px}.pulse-card{background:var(--surface);border:1px solid var(--border);border-radius:19px;box-shadow:0 7px 26px rgba(15,23,42,.045)}.pulse-card-h{padding:16px 17px;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:12px}.pulse-card-b{padding:17px}.pulse-section-title{font-size:14px;font-weight:800}.pulse-section-sub{font-size:11px;color:var(--muted);margin-top:2px}.pulse-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:10px 13px;border-radius:12px;border:1px solid var(--border);font-size:12px;font-weight:750;transition:.18s}.pulse-btn:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.42)}.pulse-btn.primary{background:linear-gradient(135deg,var(--p),var(--p2));color:white;border-color:transparent;box-shadow:0 10px 22px rgba(var(--user-accent-rgb,240,49,76),.18)}.pulse-btn.ghost{background:var(--surface2);color:var(--text)}.pulse-btn.good{background:rgba(18,183,106,.1);color:#079455;border-color:rgba(18,183,106,.2)}.pulse-btn.bad{background:rgba(240,68,56,.1);color:#d92d20;border-color:rgba(240,68,56,.2)}.dark .pulse-btn.good{color:#75e2b0}.dark .pulse-btn.bad{color:#ff9d96}
.pulse-list{display:flex;flex-direction:column;gap:9px}.pulse-row{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:12px;border-radius:14px;background:var(--surface2);border:1px solid var(--border)}.pulse-row-main{min-width:0}.pulse-row-title{font-size:12px;font-weight:750}.pulse-row-meta{font-size:10px;color:var(--muted);margin-top:3px}.pulse-avatar{width:34px;height:34px;border-radius:11px;display:grid;place-items:center;background:linear-gradient(135deg,rgba(var(--user-accent-rgb,240,49,76),.15),rgba(var(--user-accent-rgb,255,104,121),.15));color:var(--p);font-weight:850;flex:0 0 auto}.pulse-status-dot{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:7px}.pulse-progress{height:8px;border-radius:999px;background:var(--surface2);overflow:hidden;border:1px solid var(--border)}.pulse-progress>span{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,var(--p),var(--p2))}.pulse-pill{display:inline-flex;align-items:center;gap:5px;padding:5px 8px;border-radius:999px;font-size:10px;font-weight:750;background:var(--surface2);border:1px solid var(--border)}.pulse-pill.good{background:rgba(18,183,106,.08);color:#079455;border-color:rgba(18,183,106,.18)}.pulse-pill.warn{background:rgba(247,144,9,.09);color:#b54708;border-color:rgba(247,144,9,.2)}.pulse-pill.bad{background:rgba(240,68,56,.08);color:#d92d20;border-color:rgba(240,68,56,.2)}.dark .pulse-pill.good{color:#75e2b0}.dark .pulse-pill.warn{color:#fdba74}.dark .pulse-pill.bad{color:#ff9d96}
.pulse-empty{padding:32px 16px;text-align:center;color:var(--muted);font-size:12px;border:1px dashed var(--border);border-radius:15px}.pulse-alert{padding:12px 13px;border-radius:14px;border:1px solid var(--border);background:var(--surface2);font-size:11px}.pulse-alert + .pulse-alert{margin-top:8px}.pulse-alert strong{font-weight:800}.pulse-time{font-variant-numeric:tabular-nums;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}.pulse-table{width:100%;border-collapse:separate;border-spacing:0 7px;font-size:11px}.pulse-table th{color:var(--muted);font-size:9px;text-transform:uppercase;letter-spacing:.08em;text-align:left;padding:0 10px 3px}.pulse-table td{background:var(--surface2);border-top:1px solid var(--border);border-bottom:1px solid var(--border);padding:11px 10px}.pulse-table td:first-child{border-left:1px solid var(--border);border-radius:12px 0 0 12px}.pulse-table td:last-child{border-right:1px solid var(--border);border-radius:0 12px 12px 0}.pulse-filter{display:flex;flex-wrap:wrap;gap:7px}.pulse-input{width:100%;border:1px solid var(--border);background:var(--surface2);color:var(--text);border-radius:12px;padding:10px 12px;font-size:12px;outline:0}.pulse-input:focus{border-color:var(--user-accent,#FF6879);box-shadow:0 0 0 4px rgba(var(--user-accent-rgb,240,49,76),.08)}.pulse-textarea{min-height:100px;resize:vertical}.pulse-modal-backdrop{position:fixed;inset:0;background:rgba(2,6,23,.55);backdrop-filter:blur(4px);z-index:70;display:none;align-items:flex-start;justify-content:center;padding:8vh 16px}.pulse-modal-backdrop.show{display:flex}.pulse-modal{width:min(760px,100%);background:var(--surface);border:1px solid var(--border);border-radius:22px;box-shadow:0 30px 90px rgba(0,0,0,.25);overflow:hidden}.pulse-modal-head{display:flex;align-items:center;justify-content:space-between;padding:15px 18px;border-bottom:1px solid var(--border)}.pulse-command-list{max-height:55vh;overflow:auto;padding:8px}.pulse-command-item{display:flex;align-items:center;gap:12px;padding:12px;border-radius:13px;font-size:12px}.pulse-command-item:hover{background:var(--surface2)}.pulse-key{margin-left:auto;font-size:9px;color:var(--muted);border:1px solid var(--border);padding:3px 6px;border-radius:7px}.pulse-footer{color:var(--muted);font-size:10px;padding:24px 0 10px;text-align:center}.pulse-shimmer{animation:pulseShimmer 1.6s infinite linear;background:linear-gradient(90deg,var(--surface2) 25%,rgba(255,255,255,.45) 50%,var(--surface2) 75%);background-size:200% 100%}@keyframes pulseShimmer{to{background-position:-200% 0}}
.pulse-nav-group summary{list-style:none;cursor:pointer;user-select:none}.pulse-nav-group summary::-webkit-details-marker{display:none}.pulse-nav-group summary:after{content:"▸";float:right;transition:transform .15s}.pulse-nav-group[open] summary:after{transform:rotate(90deg)}
@media(max-width:1200px){.pulse-stat-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.pulse-grid{grid-template-columns:1fr}.pulse-hero-grid{grid-template-columns:1fr}}
@media(max-width:767px){.pulse-topbar{padding-left:62px}.pulse-brand{min-width:0}}
@media(max-width:639px){.pulse-topbar .pulse-btn.hidden{display:none}}
@media(max-width:800px){input:not([type=checkbox]):not([type=radio]):not([type=range]),select,textarea{font-size:16px!important}.pulse-card-b{overflow-x:auto}.pulse-row{flex-wrap:wrap}.pulse-card-h{flex-wrap:wrap}.pulse-search{display:none}.pulse-stat-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.pulse-two{grid-template-columns:1fr}.pulse-title{font-size:25px}.pulse-topbar{top:7px}.pulse-hero{padding:22px;border-radius:20px}}
@media(max-width:520px){.pulse-stat-grid{grid-template-columns:1fr 1fr;gap:9px}.pulse-stat{padding:12px}.pulse-stat .value{font-size:18px}.pulse-hero-box .value{font-size:22px}.pulse-btn{font-size:11px;padding:9px 10px}}
/* U-06: visible keyboard focus and reduced motion */
:focus-visible{outline:2px solid var(--p);outline-offset:2px;border-radius:8px}
@media (prefers-reduced-motion: reduce){*,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
/* U-07: touch targets >= 44 px and tables that scroll instead of breaking the layout on phones */
.pulse-live-error{display:none;color:#f43f5e}.pulse-live-stale .pulse-live-error{display:inline}.pulse-live-stale [data-live]{opacity:.55}
@media (max-width:640px){.pulse-btn,.pulse-input,.pulse-check,button,select{min-height:44px}.pulse-card table,main table{display:block;max-width:100%;overflow-x:auto}}
/* U-04 / U-09: submit in progress, shared empty state, relative times */
button[data-busy="1"]{opacity:.65;cursor:progress}
.pulse-empty-state{display:flex;flex-direction:column;align-items:center;gap:6px;padding:22px 12px;text-align:center;color:var(--muted);font-size:12px}
.pulse-empty-state .icon{font-size:22px}
time[data-relative]{cursor:help}
.pulse-toast{position:sticky;top:12px;z-index:45;background:var(--surface)}
@media (max-width:767px){.pulse-toast{top:62px}}

/* Pulse OpenClaw visual system – shared by every authenticated dashboard page. */
.pulse-shell{max-width:1600px}
.pulse-topbar{border-color:var(--border);background:color-mix(in srgb,var(--surface) 92%,transparent);border-radius:16px;box-shadow:0 12px 34px rgba(0,0,0,.08)}
.pulse-brand-mark{background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#C01D36));box-shadow:0 8px 20px rgba(var(--user-accent-rgb,240,49,76),.20)}
.pulse-hero{border-color:rgba(var(--user-accent-rgb,240,49,76),.22);background:linear-gradient(115deg,#191D23 0%,#15191F 60%,#202229 100%);box-shadow:0 22px 55px rgba(0,0,0,.16)}
.pulse-hero:after{background:rgba(var(--user-accent-rgb,240,49,76),.10);box-shadow:0 0 0 28px rgba(var(--user-accent-rgb,240,49,76),.035),0 0 0 56px rgba(var(--user-accent-rgb,240,49,76),.018)}
.pulse-hero .pulse-kicker{color:var(--user-accent,#FF6879);opacity:1}
.pulse-hero .pulse-sub{color:#D1D5DB;opacity:1}
.pulse-hero-box{background:rgba(255,255,255,.055);border-color:rgba(255,255,255,.12)}
.pulse-stat,.pulse-card{border-color:var(--border);box-shadow:0 8px 24px rgba(0,0,0,.055)}
.pulse-stat{border-radius:15px}
.pulse-card{border-radius:17px}
.pulse-card-h{border-color:var(--border)}
.pulse-btn.primary{background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#B21C32));box-shadow:0 8px 20px rgba(var(--user-accent-rgb,240,49,76),.18)}
.pulse-btn.primary:hover{background:linear-gradient(135deg,var(--user-accent,#FF6879),var(--user-accent,#B21C32))}
.pulse-btn.ghost:hover,.pulse-icon-btn:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.48);color:var(--p)}
.pulse-avatar{background:rgba(var(--user-accent-rgb,240,49,76),.11);color:var(--p)}
.pulse-progress>span{background:linear-gradient(90deg,var(--user-accent,#B21C32),var(--user-accent,#FF6879))}
.pulse-input:focus{border-color:var(--p);box-shadow:0 0 0 3px rgba(var(--user-accent-rgb,240,49,76),.12)}
:focus-visible{outline-color:var(--p)!important}
.pulse-pill{border-radius:8px}
.pulse-area-switch{background:var(--surface2);border:1px solid var(--border)}
.pulse-area-switch a{color:var(--muted)}
.pulse-area-switch a.on{background:rgba(var(--user-accent-rgb,240,49,76),.13);color:var(--p);box-shadow:none}
.dark .pulse-area-switch a.on{background:rgba(var(--user-accent-rgb,240,49,76),.14);color:var(--user-accent,#FF6879)}
#pulseSidebar{background:var(--surface)!important;border-color:var(--border)!important;color:var(--text)}
#pulseSidebar nav a{color:var(--muted);border:1px solid transparent}
#pulseSidebar nav a:hover{background:var(--surface2);color:var(--text)}
#pulseSidebar nav .nav-active{background:rgba(var(--user-accent-rgb,240,49,76),.105)!important;color:var(--user-accent,#B21C32)!important;border-color:rgba(var(--user-accent-rgb,240,49,76),.20)!important;box-shadow:none!important}
.dark #pulseSidebar nav .nav-active{color:var(--user-accent,#FF6879)!important}
#pulseSidebar .pulse-nav-group{margin-top:12px}
#pulseSidebar .pulse-nav-group>summary{display:flex;align-items:center;gap:8px;padding:8px 9px;margin-bottom:5px;border-radius:9px;color:var(--muted);font-size:10px;font-weight:800;letter-spacing:.09em;text-transform:uppercase}
#pulseSidebar .pulse-nav-group>summary:hover{background:var(--surface2);color:var(--text)}
#pulseSidebar .pulse-primary-group{margin-top:7px}
#pulseSidebar .pulse-primary-content{display:flex;flex-direction:column;gap:3px;padding:1px 0 4px}
#pulseSidebar.pulse-sidebar-collapsed{width:76px!important;padding-left:10px!important;padding-right:10px!important}
#pulseSidebar.pulse-sidebar-collapsed .pulse-brand-copy,
#pulseSidebar.pulse-sidebar-collapsed .pulse-area-switch,
#pulseSidebar.pulse-sidebar-collapsed .pulse-nav-group>summary{display:none!important}
#pulseSidebar.pulse-sidebar-collapsed .pulse-brand-mark{margin:0 auto}
#pulseSidebar.pulse-sidebar-collapsed .pulse-sidebar-collapse-btn{margin:0 auto;transform:rotate(180deg)}
#pulseSidebar.pulse-sidebar-collapsed nav a{justify-content:center;padding-left:8px;padding-right:8px}
#pulseSidebar.pulse-sidebar-collapsed nav a>span:first-of-type,
#pulseSidebar.pulse-sidebar-collapsed nav a .ml-auto{display:none!important}
#pulseSidebar.pulse-sidebar-collapsed .pulse-primary-content{padding:0;margin:0;border:0}
#pulseSidebar.pulse-sidebar-collapsed details:not([open])>.pulse-primary-content{display:flex!important;flex-direction:column;gap:3px}
#pulseSidebar.pulse-sidebar-collapsed .mt-5 .min-w-0{display:none}
#pulseSidebar.pulse-sidebar-collapsed .mt-5>a{width:38px;height:38px;padding:0;margin:0 auto;font-size:0}
#pulseSidebar.pulse-sidebar-collapsed .mt-5>a:before{content:"↤";font-size:16px}
#pulseSidebar .pulse-nav-group>summary:after{margin-left:auto;float:none;font-size:12px}
.pulse-legacy .hero{border-color:rgba(var(--user-accent-rgb,240,49,76),.18);background:linear-gradient(135deg,rgba(var(--user-accent-rgb,240,49,76),.10),rgba(var(--user-accent-rgb,255,104,121),.035)),var(--surface)}
.pulse-legacy .blue{color:var(--p);background:rgba(var(--user-accent-rgb,240,49,76),.09);border-color:rgba(var(--user-accent-rgb,240,49,76),.2)}
.pulse-legacy .primary{background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#C01D36));border-color:transparent}
.pulse-legacy .btn:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.45)}
.pulse-legacy .input:focus,.pulse-legacy .select:focus,.pulse-legacy .ta:focus{border-color:var(--p);box-shadow:0 0 0 3px rgba(var(--user-accent-rgb,240,49,76),.12)}
@media(max-width:767px){.pulse-shell{width:100%}#pulseSidebar{box-shadow:18px 0 48px rgba(0,0,0,.20)}.pulse-grid{grid-template-columns:1fr}.pulse-hero-grid{grid-template-columns:1fr}}

/* Pulse Red Particle Experience (Phase 12) – anthracite/red identity on the shared tokens; light mode keeps its own tokens. */
html{background:var(--bg)}body{background:transparent!important}
.dark body{background-image:radial-gradient(1200px 600px at 85% -10%,rgba(var(--user-accent-rgb,240,49,76),.09),transparent 60%),radial-gradient(900px 500px at -10% 110%,rgba(var(--user-accent-rgb,240,49,76),.05),transparent 60%)!important;background-attachment:fixed!important}
#pulseParticles{position:fixed;inset:0;width:100vw;height:100vh;z-index:-1;pointer-events:none;display:block}
::selection{background:rgba(var(--user-accent-rgb,240,49,76),.32);color:inherit}
.dark{color-scheme:dark}.dark ::-webkit-scrollbar{width:10px;height:10px}.dark ::-webkit-scrollbar-track{background:transparent}.dark ::-webkit-scrollbar-thumb{background:#22262E;border-radius:10px;border:2px solid var(--bg)}.dark ::-webkit-scrollbar-thumb:hover{background:#3A1418}
/* Sidebar: deep black, hairline separators, red active marker */
.dark #pulseSidebar{background:linear-gradient(180deg,#07080A 0%,#0A0B0E 100%)!important;border-right:1px solid rgba(255,255,255,.06)!important}
.dark #pulseSidebar .border-t,.dark #pulseSidebar button.w-full{border-color:rgba(255,255,255,.06)!important}
.dark #pulseSidebar button.w-full{background:rgba(255,255,255,.025)!important}
.dark #pulseMobileBtn{background:rgba(14,16,20,.85)!important;border-color:rgba(255,255,255,.09)!important;color:#F5F5F5;backdrop-filter:blur(10px)}
.dark #pulseSidebar a[href="/logout"]{background:rgba(255,255,255,.04)!important;border:1px solid rgba(255,255,255,.06);color:#D4D4D8!important}.dark #pulseSidebar a[href="/logout"]:hover{background:rgba(var(--user-accent-rgb,240,49,76),.10)!important;border-color:rgba(var(--user-accent-rgb,240,49,76),.25);color:var(--user-accent,#FF6879)!important}
#pulseSidebar nav a{position:relative;transition:background .18s ease,color .18s ease,border-color .18s ease}
#pulseSidebar nav a:hover{transform:none}
#pulseSidebar nav .nav-active{background:linear-gradient(90deg,rgba(var(--user-accent-rgb,240,49,76),.16),rgba(var(--user-accent-rgb,240,49,76),.035))!important;color:var(--user-accent,#B21C32)!important;border-color:rgba(var(--user-accent-rgb,240,49,76),.22)!important;box-shadow:0 0 22px -6px var(--glow)!important}
.dark #pulseSidebar nav .nav-active{color:var(--user-accent,#FF6879)!important}
#pulseSidebar nav .nav-active:before{content:"";position:absolute;left:-1px;top:22%;bottom:22%;width:3px;border-radius:0 3px 3px 0;background:var(--p);box-shadow:0 0 10px rgba(var(--user-accent-rgb,240,49,76),.75)}
#pulseSidebar .pulse-nav-group>summary{transition:background .18s ease,color .18s ease}
.pulse-area-switch a.on{box-shadow:inset 0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.22)!important}
/* Topbar: translucent, blurred glass with red hairline */
.pulse-topbar{background:color-mix(in srgb,var(--surface) 72%,transparent);backdrop-filter:blur(18px) saturate(140%);-webkit-backdrop-filter:blur(18px) saturate(140%)}
.dark .pulse-topbar{background:rgba(14,16,20,.68);border-color:rgba(255,255,255,.07);box-shadow:0 14px 40px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.03)}
.dark .pulse-topbar:after{content:"";position:absolute;left:24px;right:24px;bottom:-1px;height:1px;background:linear-gradient(90deg,transparent,rgba(var(--user-accent-rgb,240,49,76),.45),transparent);pointer-events:none}
.pulse-search{transition:border-color .18s ease,box-shadow .18s ease}.pulse-search:focus-within{border-color:rgba(var(--user-accent-rgb,240,49,76),.5);box-shadow:0 0 0 3px rgba(var(--user-accent-rgb,240,49,76),.12)}
.pulse-brand-mark{background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#C01D36))!important;box-shadow:0 0 0 1px rgba(var(--user-accent-rgb,255,104,121),.35),0 8px 24px rgba(var(--user-accent-rgb,240,49,76),.35)!important}
/* Cards and stats: dark surfaces, subtle depth, small red accent line */
.dark .pulse-card,.dark .pulse-stat,.dark .pulse-legacy .card{background:linear-gradient(180deg,rgba(25,29,36,.80),rgba(19,22,27,.84));border-color:rgba(255,255,255,.07);box-shadow:0 1px 0 rgba(255,255,255,.03) inset,0 14px 34px rgba(0,0,0,.35)}
.pulse-card,.pulse-stat{position:relative}.pulse-card,.pulse-stat,.pulse-legacy .card{transition:border-color .22s ease,box-shadow .22s ease}
.pulse-stat:before,.pulse-card:before{content:"";position:absolute;left:18px;top:-1px;width:34px;height:2px;border-radius:0 0 2px 2px;background:linear-gradient(90deg,var(--p),transparent);opacity:.85;pointer-events:none}
.pulse-stat:hover,.pulse-legacy .card:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.28)}
.dark .pulse-stat:hover,.dark .pulse-legacy .card:hover{box-shadow:0 18px 40px rgba(0,0,0,.45),0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.08),0 0 32px -12px var(--glow)}
.pulse-card:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.20)}
.pulse-stat .value{letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.pulse-stat .label,.pulse-kicker{letter-spacing:.11em;text-transform:uppercase;font-weight:750}
.dark .pulse-row,.dark .pulse-table td,.dark .pulse-legacy .row{background:rgba(255,255,255,.022);border-color:rgba(255,255,255,.06)}
.pulse-row{transition:border-color .18s ease,background .18s ease}a.pulse-row:hover,.pulse-alert:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.30)}
.dark .pulse-alert{background:rgba(var(--user-accent-rgb,240,49,76),.045);border-color:rgba(var(--user-accent-rgb,240,49,76),.16)}
/* Dashboard header (hero): black glass with red light reflection */
.pulse-hero{border-color:rgba(var(--user-accent-rgb,240,49,76),.24)!important;background:radial-gradient(700px 260px at 100% 0%,rgba(var(--user-accent-rgb,240,49,76),.22),transparent 65%),linear-gradient(120deg,#0C0D10 0%,#121419 55%,#17191F 100%)!important;box-shadow:0 24px 60px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.04)!important}
.pulse-hero:before{content:"";position:absolute;left:0;right:0;top:0;height:1px;background:linear-gradient(90deg,transparent,rgba(var(--user-accent-rgb,240,49,76),.7),transparent)}
.pulse-hero:after{background:radial-gradient(circle,rgba(var(--user-accent-rgb,240,49,76),.16),transparent 70%)!important;box-shadow:0 0 0 28px rgba(var(--user-accent-rgb,240,49,76),.03),0 0 0 56px rgba(var(--user-accent-rgb,240,49,76),.015)!important}
.pulse-hero .pulse-kicker{color:var(--user-accent,#FF6879)}.pulse-hero .pulse-title{letter-spacing:-.03em}
.pulse-hero-box{background:rgba(255,255,255,.035)!important;border-color:rgba(255,255,255,.09)!important;backdrop-filter:blur(6px)}
.pulse-legacy .hero{border-color:rgba(var(--user-accent-rgb,240,49,76),.20);background:radial-gradient(600px 220px at 100% 0%,rgba(var(--user-accent-rgb,240,49,76),.14),transparent 65%),var(--surface)}
/* Buttons: red primary with soft glow on hover */
.pulse-btn,.pulse-legacy .btn{transition:box-shadow .18s ease,background .18s ease,border-color .18s ease,color .18s ease}
.pulse-btn.primary,.pulse-legacy .primary{background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#C01D36) 55%,var(--user-accent,#B21C32))!important;color:#fff!important;border-color:rgba(var(--user-accent-rgb,255,104,121),.35)!important;box-shadow:0 8px 22px rgba(var(--user-accent-rgb,240,49,76),.25)}
.pulse-btn.primary:hover,.pulse-legacy .primary:hover{background:linear-gradient(135deg,var(--user-accent,#C01D36),var(--user-accent,#B21C32) 55%,var(--user-accent,#C01D36))!important;box-shadow:0 10px 28px rgba(var(--user-accent-rgb,240,49,76),.38),0 0 0 3px rgba(var(--user-accent-rgb,240,49,76),.12)}
.dark .pulse-btn.ghost,.dark .pulse-icon-btn,.dark .pulse-legacy .btn:not(.primary):not(.danger){background:rgba(255,255,255,.035);border-color:rgba(255,255,255,.08)}
.pulse-btn.ghost:hover,.pulse-icon-btn:hover{box-shadow:0 0 18px -6px var(--glow)}
/* Forms, tables, modals, dropdowns, badges */
.dark .pulse-input,.dark .pulse-legacy .input,.dark .pulse-legacy .select,.dark .pulse-legacy .ta,.dark main select,.dark main input[type=text],.dark main input[type=number],.dark main input[type=search],.dark main input[type=date],.dark main input[type=datetime-local],.dark main textarea{background-color:#0E1014;border-color:rgba(255,255,255,.08)}
.dark main select:focus,.dark main input:focus,.dark main textarea:focus{border-color:rgba(var(--user-accent-rgb,240,49,76),.55)!important;box-shadow:0 0 0 3px rgba(var(--user-accent-rgb,240,49,76),.14)!important;outline:none}
.pulse-table th,.pulse-legacy .table th{letter-spacing:.1em}
.dark .pulse-legacy .table tr:hover td{background:rgba(var(--user-accent-rgb,240,49,76),.035)}
.pulse-modal-backdrop,.pulse-search-overlay{background:rgba(3,3,5,.68)!important;backdrop-filter:blur(8px)!important}
.dark .pulse-modal,.dark .pulse-search-overlay>div{background:linear-gradient(180deg,#171A20,#111317);border-color:rgba(255,255,255,.08);box-shadow:0 40px 120px rgba(0,0,0,.6),0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.08),0 0 60px -20px var(--glow)}
.pulse-command-item:hover,.pulse-search-overlay .result:hover{background:rgba(var(--user-accent-rgb,240,49,76),.08)!important}
.pulse-command-item:hover .pulse-avatar{box-shadow:0 0 14px -2px var(--glow)}
.pulse-avatar{background:rgba(var(--user-accent-rgb,240,49,76),.10)!important;color:var(--p3)!important;border:1px solid rgba(var(--user-accent-rgb,240,49,76),.16)}
.pulse-progress>span,.pulse-legacy .progress>div{background:linear-gradient(90deg,#A63A2B,var(--user-accent,#F0314C))!important;box-shadow:0 0 12px rgba(var(--user-accent-rgb,240,49,76),.45)}
.dark .pulse-pill:not(.good):not(.warn):not(.bad),.dark .pulse-legacy .badge:not(.ok):not(.warn):not(.bad),.dark .pulse-legacy .pill:not(.ok):not(.warn):not(.bad){background:rgba(255,255,255,.04);border-color:rgba(255,255,255,.08)}
.pulse-footer{letter-spacing:.06em}
/* Login: red Pulse identity around the existing Discord sign-in */
.pulse-login-card{position:relative;overflow:hidden}
.dark .pulse-login-card{background:linear-gradient(180deg,rgba(25,29,36,.86),rgba(14,16,20,.92))!important;border-color:rgba(255,255,255,.08)!important;box-shadow:0 40px 100px rgba(0,0,0,.55),0 0 80px -30px var(--glow)!important;backdrop-filter:blur(10px)}
.pulse-login-card:before{content:"";position:absolute;left:0;right:0;top:0;height:2px;background:linear-gradient(90deg,transparent,var(--user-accent,#F0314C),transparent)}
.pulse-login-mark{width:52px;height:52px;border-radius:16px;display:grid;place-items:center;font-size:22px;font-weight:850;color:#fff;background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#C01D36));box-shadow:0 0 0 1px rgba(var(--user-accent-rgb,255,104,121),.35),0 10px 30px rgba(var(--user-accent-rgb,240,49,76),.40)}
.pulse-login-btn{background:linear-gradient(135deg,var(--user-accent,#B21C32),var(--user-accent,#C01D36) 55%,var(--user-accent,#B21C32))!important;box-shadow:0 10px 26px rgba(var(--user-accent-rgb,240,49,76),.30)!important}
.pulse-login-btn:hover{background:linear-gradient(135deg,var(--user-accent,#C01D36),var(--user-accent,#B21C32) 55%,var(--user-accent,#C01D36))!important;box-shadow:0 12px 32px rgba(var(--user-accent-rgb,240,49,76),.42),0 0 0 3px rgba(var(--user-accent-rgb,240,49,76),.14)!important}
.pulse-login-link{color:var(--p)!important}.dark .pulse-login-link{color:var(--user-accent,#FF6879)!important}
/* Indigo/violet were the old Tailwind accent (not a status colour): map those utilities onto the Pulse red. */
body .text-indigo-400,body .text-indigo-500,body .text-violet-500,body .group:hover .group-hover\:text-indigo-500{color:var(--user-accent,#B21C32)}
body .text-indigo-600,body .text-indigo-700,body .text-violet-600,body .text-violet-700{color:var(--user-accent,#B21C32)}
.dark body .text-indigo-400,.dark body .text-indigo-500,.dark body .text-violet-500,.dark body .dark\:text-indigo-300,.dark body .dark\:text-indigo-400,.dark body .dark\:text-violet-300,.dark body .dark\:text-violet-400,.dark body .group:hover .group-hover\:text-indigo-500{color:var(--user-accent,#FF6879)}
body .bg-indigo-500,body .bg-indigo-600,body .bg-violet-500,body .bg-violet-600{background-color:var(--user-accent,#B21C32)}
body .hover\:bg-indigo-500:hover,body .hover\:bg-indigo-600:hover,body .hover\:bg-indigo-700:hover,body .hover\:bg-violet-500:hover{background-color:var(--user-accent,#B21C32)}
body .bg-indigo-500\/10,body .bg-indigo-600\/10,body .bg-violet-500\/10,body .hover\:bg-indigo-500\/10:hover{background-color:rgba(var(--user-accent-rgb,240,49,76),.10)}
body .bg-indigo-500\/5,body .bg-indigo-50\/50{background-color:rgba(var(--user-accent-rgb,240,49,76),.05)}
body .bg-indigo-50,body .hover\:bg-indigo-50:hover,body .focus\:bg-indigo-50:focus{background-color:#FEF2F2}
.dark body .dark\:bg-indigo-950\/20{background-color:rgba(var(--user-accent-rgb,240,49,76),.07)}.dark body .dark\:hover\:bg-indigo-950\/40:hover,.dark body .dark\:focus\:bg-indigo-950\/40:focus{background-color:rgba(var(--user-accent-rgb,240,49,76),.12)}
body .border-indigo-200,body .border-indigo-300{border-color:rgba(var(--user-accent-rgb,240,49,76),.28)}
body .border-indigo-500\/15,body .border-indigo-500\/20,body .border-violet-500\/20,body .border-violet-500\/25{border-color:rgba(var(--user-accent-rgb,240,49,76),.20)}
body .border-indigo-500\/30,body .border-indigo-500\/40,body .border-violet-500\/30,body .border-indigo-500,body .border-violet-500,body .hover\:border-indigo-400:hover,body .hover\:border-indigo-500:hover,body .focus\:border-indigo-500:focus{border-color:rgba(var(--user-accent-rgb,240,49,76),.45)}
.dark body .dark\:border-indigo-700,.dark body .dark\:border-indigo-800\/50,.dark body .dark\:border-indigo-800\/70{border-color:rgba(var(--user-accent-rgb,240,49,76),.30)}
body .from-indigo-500{--tw-gradient-from:var(--user-accent,#B21C32) var(--tw-gradient-from-position);--tw-gradient-to:rgba(var(--user-accent-rgb,240,49,76),0) var(--tw-gradient-to-position);--tw-gradient-stops:var(--tw-gradient-from),var(--tw-gradient-to)}
body .from-indigo-500\/10{--tw-gradient-from:rgba(var(--user-accent-rgb,240,49,76),.10) var(--tw-gradient-from-position);--tw-gradient-to:rgba(var(--user-accent-rgb,240,49,76),0) var(--tw-gradient-to-position);--tw-gradient-stops:var(--tw-gradient-from),var(--tw-gradient-to)}
body .to-violet-500{--tw-gradient-to:var(--user-accent,#C01D36) var(--tw-gradient-to-position)}body .to-violet-500\/10{--tw-gradient-to:rgba(var(--user-accent-rgb,255,104,121),.10) var(--tw-gradient-to-position)}
body .shadow-indigo-600\/20,body .shadow-indigo-600\/30{--tw-shadow-color:rgba(var(--user-accent-rgb,240,49,76),.25);--tw-shadow:var(--tw-shadow-colored)}
body .accent-indigo-600{accent-color:var(--user-accent,#B21C32)}
@media (prefers-reduced-motion: reduce){#pulseSidebar nav a:hover,.pulse-stat:hover{transform:none}}
@media (hover:none){.pulse-stat:hover,#pulseSidebar nav a:hover{transform:none}}
/* Audit #64/#66: Kontrast im hellen Modus (WCAG AA >= 4.5:1) und Touch-Ziele auf Mobilgeräten */
html:not(.dark) .text-slate-400:not(.pulse-hero *):not(.pulse-hero-box *){color:#5b6779}
html:not(.dark) .text-amber-400:not(.pulse-hero *),html:not(.dark) .text-amber-500:not(.pulse-hero *),html:not(.dark) .text-amber-600:not(.pulse-hero *),html:not(.dark) .text-yellow-500:not(.pulse-hero *){color:#b45309}
html:not(.dark) .pulse-hero .pulse-pill:not(.good):not(.warn):not(.bad){color:#fff;background:rgba(255,255,255,.14);border-color:rgba(255,255,255,.32)}
html:not(.dark) .an-warn{color:#b54708}
.pulse-crumb{color:#94a3b8}
.pulse-term{white-space:pre-wrap;overflow:auto;background:#0b1020;color:#cbd5e1;padding:14px;border-radius:10px;font:11px/1.5 ui-monospace,monospace}
.pulse-term.ok{color:#d1fae5;font-size:12px;max-height:320px;margin-top:12px}
.pulse-term.log{max-height:420px}
.pulse-text-good{color:#12b76a}
.pulse-text-bad{color:#f04438}
html:not(.dark) .pulse-crumb,html:not(.dark) [style*="color:#94a3b8"]{color:#5b6779!important}
html:not(.dark) .pill[style*="color:#eab308"],html:not(.dark) [style*="color:#eab308"]{color:#a16207!important}
@media (pointer:coarse){
  main .pulse-crumb a,main .pulse-card-h a,main a[class*="text-[11px]"],main a.underline{display:inline-block;padding:8px 4px;margin:-8px -4px}
  .pulse-area-switch a{min-height:36px;display:inline-flex;align-items:center;justify-content:center}
  main input[type=file],main select{min-height:36px}
  main input[type=checkbox],main input[type=radio]{width:24px;height:24px;min-width:24px;min-height:24px}
}
</style>
"""


PULSE_INTERACTION_CSS = r"""
<style>
/* Phase 16.0 – cursor-first interaction layer. The existing red/black Pulse tokens remain authoritative. */
@media (pointer:fine) and (hover:hover) and (prefers-reduced-motion:no-preference) {
  /* The custom cursor lives outside the browser's modal top layer. */
  :where(html:not([data-appearance-cursor="system"])) body.pulse-cursor-enabled:where(:not(:has(dialog:modal))),
  :where(html:not([data-appearance-cursor="system"])) body.pulse-cursor-enabled:where(:not(:has(dialog:modal))) *{cursor:none!important}
  :where(html:not([data-appearance-cursor="system"])) body.pulse-cursor-enabled input:not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button]):not([type=file]),
  :where(html:not([data-appearance-cursor="system"])) body.pulse-cursor-enabled :is(textarea,[contenteditable="true"]){cursor:text!important}
}
#pulseCustomCursor{--pulse-cursor-x:-100px;--pulse-cursor-y:-100px;position:fixed;inset:0;z-index:10000;pointer-events:none;opacity:0;contain:layout style;transition:opacity .14s ease}
#pulseCustomCursor.is-visible{opacity:1}
body:has(dialog:modal) #pulseCustomCursor{visibility:hidden}
[data-appearance-cursor="system"] #pulseCustomCursor{display:none}
[data-appearance-cursor="dot"] #pulseCustomCursor .pulse-cursor-ring{display:none}
#pulseCustomCursor .pulse-cursor-ring,#pulseCustomCursor .pulse-cursor-dot{position:absolute;left:var(--pulse-cursor-x);top:var(--pulse-cursor-y);border-radius:50%;pointer-events:none;transform:translate(-50%,-50%)}
#pulseCustomCursor .pulse-cursor-ring{width:34px;height:34px;border:1px solid rgba(var(--user-accent-rgb,255,104,121),.68);background:rgba(var(--user-accent-rgb,240,49,76),.035);box-shadow:0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.045),0 0 22px rgba(var(--user-accent-rgb,240,49,76),.12);transition:left .13s cubic-bezier(.2,.8,.2,1),top .13s cubic-bezier(.2,.8,.2,1),width .18s ease,height .18s ease,border-color .18s ease,background .18s ease,box-shadow .18s ease}
#pulseCustomCursor .pulse-cursor-dot{width:5px;height:5px;background:var(--user-accent,#FF6879);box-shadow:0 0 12px rgba(var(--user-accent-rgb,255,104,121),.72)}
body.pulse-cursor-hover #pulseCustomCursor .pulse-cursor-ring{width:48px;height:48px;border-color:rgba(var(--user-accent-rgb,255,104,121),.95);background:rgba(var(--user-accent-rgb,240,49,76),.09);box-shadow:0 0 0 5px rgba(var(--user-accent-rgb,240,49,76),.045),0 0 30px rgba(var(--user-accent-rgb,240,49,76),.2)}
body.pulse-cursor-pressed #pulseCustomCursor .pulse-cursor-ring{width:25px;height:25px;background:rgba(var(--user-accent-rgb,240,49,76),.17)}
body.pulse-cursor-text #pulseCustomCursor{opacity:0}
@media (hover:none),(pointer:coarse),(prefers-reduced-motion:reduce){#pulseCustomCursor{display:none!important}}

/* Navigation: clearer hierarchy, calmer surfaces and an intentional active state. */
#pulseSidebar nav a{min-height:42px;padding:10px 12px!important;border-radius:12px!important;letter-spacing:-.01em;transition:background .18s ease,color .18s ease,border-color .18s ease,box-shadow .18s ease}
#pulseSidebar nav a:hover:not(.nav-active){background:color-mix(in srgb,var(--surface2) 82%,var(--p) 18%)!important;border-color:rgba(var(--user-accent-rgb,240,49,76),.14)!important;color:var(--text)!important}
#pulseSidebar nav .nav-active{background:linear-gradient(100deg,rgba(var(--user-accent-rgb,240,49,76),.17),rgba(var(--user-accent-rgb,240,49,76),.045))!important;border-color:rgba(var(--user-accent-rgb,240,49,76),.24)!important;box-shadow:inset 0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.035),0 5px 18px rgba(var(--user-accent-rgb,240,49,76),.055)!important}
#pulseSidebar .pulse-nav-group>summary{padding:10px 11px;margin:8px 0 5px;border:1px solid transparent;border-radius:11px;letter-spacing:.12em;font-size:9px;font-weight:850;transition:background .18s ease,border-color .18s ease,color .18s ease}
#pulseSidebar .pulse-nav-group>summary:hover{background:var(--surface2);border-color:var(--border);color:var(--text)}
#pulseSidebar .pulse-nav-group>summary:after{content:"+";float:none;margin-left:auto;font-size:14px;line-height:1;font-weight:500;opacity:.72;transform:none;transition:color .18s ease,opacity .18s ease}
#pulseSidebar .pulse-nav-group[open]>summary:after{content:"−";color:var(--p);opacity:1;transform:none}
#pulseSidebar .pulse-primary-content{gap:4px;padding-bottom:7px}
#pulseSidebar .pulse-area-switch{padding:4px;border-radius:12px}
#pulseSidebar .pulse-area-switch a{min-height:36px;display:flex;align-items:center;justify-content:center;border-radius:9px;transition:background .18s ease,color .18s ease,box-shadow .18s ease}
#pulseSidebar .pulse-area-switch a:hover{color:var(--text);background:var(--surface3)}
#pulseSidebar .pulse-area-switch a.on{background:rgba(var(--user-accent-rgb,240,49,76),.13);color:var(--p);box-shadow:inset 0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.20)}

/* Topbar and page surfaces: consistent elevation, responsive transitions and refined focus. */
.pulse-topbar{position:sticky;top:10px;z-index:30;min-height:60px;padding:12px 16px;border-radius:17px;border-color:rgba(255,255,255,.075);box-shadow:0 15px 42px rgba(0,0,0,.11),inset 0 1px 0 rgba(255,255,255,.025)}
.pulse-topbar:after{content:"";position:absolute;left:18px;top:-1px;width:44px;height:2px;border-radius:0 0 4px 4px;background:linear-gradient(90deg,var(--user-accent,#B21C32),var(--user-accent,#FF6879));box-shadow:0 0 16px rgba(var(--user-accent-rgb,240,49,76),.55);pointer-events:none}
.pulse-topbar .pulse-section-title{font-size:15px;font-weight:850;letter-spacing:-.025em}
.pulse-topbar .pulse-section-sub{line-height:1.55}
.pulse-card,.pulse-stat{transition:border-color .2s ease,box-shadow .2s ease}
.pulse-card:hover,.pulse-stat:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.24)!important;box-shadow:0 15px 36px rgba(0,0,0,.105),0 0 0 1px rgba(var(--user-accent-rgb,240,49,76),.035)}
.pulse-row{transition:background .16s ease,border-color .16s ease}
.pulse-row:hover{border-color:rgba(var(--user-accent-rgb,240,49,76),.22)!important;background:color-mix(in srgb,var(--surface2) 91%,var(--p) 9%)}
.pulse-btn,.pulse-icon-btn{transition:border-color .16s ease,background .16s ease,color .16s ease,box-shadow .16s ease}
.pulse-btn.primary{box-shadow:0 8px 22px rgba(var(--user-accent-rgb,240,49,76),.17),inset 0 1px 0 rgba(255,255,255,.13)}
.pulse-btn.primary:hover{box-shadow:0 12px 28px rgba(var(--user-accent-rgb,240,49,76),.25),inset 0 1px 0 rgba(255,255,255,.16)}
.pulse-input,.pulse-table td,.pulse-pill{transition:border-color .16s ease,background .16s ease,box-shadow .16s ease}
.pulse-table tbody tr:hover td{background:var(--surface3);border-color:rgba(var(--user-accent-rgb,240,49,76),.17)}
.pulse-modal{backdrop-filter:blur(22px);border-color:rgba(255,255,255,.10)}
.pulse-command-item{transition:background .16s ease,color .16s ease}
.pulse-command-item:hover{background:rgba(var(--user-accent-rgb,240,49,76),.09);color:var(--text)}
.pulse-key{background:var(--surface2);border-radius:7px}
#main-content{min-width:0}
.pulse-admin-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:16px;margin-top:2px;min-width:0}
.pulse-admin-card{height:100%;min-width:0;overflow-wrap:anywhere;transition:border-color .18s ease,box-shadow .18s ease}
.pulse-admin-card .pulse-section-title{line-height:1.3}
.pulse-btn:hover,.pulse-icon-btn:hover,.pulse-btn:active,.pulse-icon-btn:active{transform:none!important}
.pulse-hero-grid>*{min-width:0}
.pulse-hero-box{max-width:100%}
@media(max-width:767px){.pulse-admin-grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px}.pulse-admin-card{padding:16px!important}.pulse-title{font-size:clamp(22px,6vw,28px);line-height:1.12}}
@media(max-width:767px){#pulseSidebar nav a:hover{transform:none}.pulse-card:hover,.pulse-stat:hover{transform:none}.pulse-topbar{top:7px}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto!important}*,*::before,*::after{animation:none!important;scroll-behavior:auto!important;transition:none!important}#pulseCustomCursor{display:none!important}.pulse-card,.pulse-stat,.pulse-row,.pulse-btn,.pulse-icon-btn,#pulseSidebar nav a{transform:none!important}}
</style>
"""

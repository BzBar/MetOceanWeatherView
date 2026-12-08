"""Modern web app served at / (PHASE3_DESIGN §1-§3): header, tabs, theme, MetOcean Overview."""
from web_dashboard import WEB_DASHBOARD_HTML

# Desktop-faithful SVG instruments are lifted verbatim from the Classic page script (one copy, Classic unchanged).
_WIDGET_NAMES = ("RAMP", "clamp", "pt", "p2", "line", "label", "face", "needle", "compass", "ramp", "speedDial",
                 "baroDial", "vscale", "finite", "waterLevelGauge", "conductivityDial", "CUR_COLORS", "txt",
                 "curCaption", "curRose", "motionDial", "motionTank")


def _widgets_js() -> str:
    lines, out = WEB_DASHBOARD_HTML.split("<script>")[1].split("\n"), []
    for name in _WIDGET_NAMES:
        start = next(n for n, l in enumerate(lines) if l.startswith((f"function {name}(", f"const {name}=")))
        end = start
        if lines[start].endswith("{"):
            end = next(n for n in range(start, len(lines)) if lines[n] == "}")
        out += lines[start:end + 1]
    return "\n".join(out)


_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MetOcean Overview</title>
<style>
:root{--hmax:#F28C00;--bg:#EDEDEE;--panel:#FFFFFF;--text:#0B2D71;--muted:#6B6D6F;--line:#DBDCDD;--accent:#009DD9;--s2:#FAAB18;--navy:#0B2D71;--red:#E21836;--amber:#B87500;--green:#5E7525}
:root[data-theme="dark"]{--bg:#0b1220;--panel:#121c2f;--text:#e6ebf4;--muted:#8a97ad;--line:#22304a;--amber:#FAAB18;--green:#769231}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.4 "Segoe UI",system-ui,sans-serif}
header{display:flex;align-items:center;gap:18px;padding:5px 20px;background:#0B2D71;color:#fff;border-bottom:4px solid #E21836}
header h1{margin:0;font-size:20px;flex:1;letter-spacing:.02em}
header button,header a.link{color:#fff;border-color:rgba(255,255,255,.45)}
#clock{color:#C9D3E8;font-variant-numeric:tabular-nums}
#sources-chip{padding:2px 10px;border:1px solid rgba(255,255,255,.45);border-radius:12px;color:#C9D3E8}
button,a.link{background:none;border:1px solid var(--line);color:var(--text);border-radius:4px;padding:4px 10px;font:inherit;cursor:pointer;text-decoration:none}
nav{display:flex;gap:4px;padding:0 20px;border-bottom:1px solid var(--line);background:var(--panel)}
nav button{border:0;border-bottom:3px solid transparent;border-radius:0;padding:5px 18px;color:var(--muted)}
nav button.active{color:var(--text);font-weight:700;border-bottom-color:var(--red)}
body.embed header,body.embed nav{display:none}
body.embed{user-select:none;-webkit-user-select:none}
html,body{height:100%}
body{display:flex;flex-direction:column;overflow:hidden}
main{padding:20px;flex:1;min-height:0}
main[hidden]{display:none}
main#overview:not([hidden]){display:flex;flex-direction:column;gap:6px;padding:6px 12px}
#ov-top{display:flex;flex-direction:column;gap:3px}
#limits-strip{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
#limits-strip:empty,#health:empty{display:none}
.chip{padding:3px 12px;border:1px solid var(--line);border-radius:14px;font-variant-numeric:tabular-nums;white-space:nowrap}
.chip.s-green{border-color:var(--green);color:var(--green)}.chip.s-amber{border-color:var(--amber);color:var(--amber)}
.chip.s-red{border-color:var(--red);color:var(--red)}.chip.s-unknown{color:var(--muted)}
.chip.badge{font-weight:700;color:#fff;border:0}
.badge.s-green{background:var(--green)}.badge.s-amber{background:var(--amber);color:#13203a}.badge.s-red{background:var(--red)}.badge.s-unknown{background:var(--muted)}
.tile.stale>*:not(h2):not(.stale-tag){opacity:.35;filter:grayscale(1)}
.stale-tag{position:absolute;top:8px;right:12px;font-size:12px;font-weight:700;color:var(--amber)}
.row{display:flex;align-items:center;gap:10px;margin:6px 0}
.big{font-size:34px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1.1}
.mid{font-size:22px;font-variant-numeric:tabular-nums}
.unit{font-size:13px;color:var(--muted);margin-left:3px}
.lbl{font-size:12px;color:var(--muted);min-width:56px}
.inst{display:flex;align-items:center;justify-content:space-around;gap:10px;margin:4px 0}
.iv svg{height:var(--ih,100px);width:auto;display:block}
.iv{flex:none;text-align:center}
:root[data-theme="dark"] .iv{background:#fff;border-radius:10px;padding:2px}
main.pg{outline:none}
.tile .inst{margin:8px 0}
.tag{font-size:11px;font-weight:700;border:1px solid var(--accent);color:var(--accent);border-radius:3px;padding:0 4px;margin-left:6px}
.sub{font-size:13px;color:var(--muted)}
.s-green{color:var(--green)}.s-amber{color:var(--amber)}.s-red{color:var(--red)}.s-unknown{color:var(--muted)}
.tile h2 .tag{letter-spacing:0}
main.pg:not([hidden]){display:grid;grid-template-columns:repeat(6,1fr);gap:12px;align-content:start;grid-auto-rows:max-content;overflow:auto;padding:12px 20px}
.tile{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 14px;min-width:0;overflow:hidden}
.tile h2{margin:0 0 8px;font-size:13px;letter-spacing:.08em;color:var(--muted);font-weight:600}
.s2{grid-column:span 2}.s3{grid-column:span 3}.s4{grid-column:span 4}.s6{grid-column:span 6}
.tile .chart{height:200px}.tile .chart.tall{height:260px}
.tile .chart svg{width:100%;height:100%;display:block}
.kv{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}.kv td,.kv th{padding:4px 8px;text-align:right;border-bottom:1px solid var(--line)}.kv td:first-child,.kv th:first-child{text-align:left;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
#health{display:flex;gap:6px}
#health .chip{padding:0 10px;font-size:13px;background:var(--panel)}
#health .chip.stale{color:var(--muted);filter:grayscale(1)}
#ov-grid{flex:1;min-height:0;display:grid;grid-template-columns:37fr 63fr;gap:6px}
#ov-wind{display:grid;grid-template-columns:1fr 1fr;gap:6px;min-height:0}
#ov-right{display:grid;grid-template-rows:55fr 45fr;gap:6px;min-height:0;min-width:0}
#ov-wx{display:grid;grid-template-columns:1fr 1.5fr;gap:6px;min-height:0}
#ov-sea{display:grid;grid-template-columns:1.15fr 1.15fr 1.1fr;gap:6px;min-height:0}
#ov-tables{display:grid;grid-template-columns:2.5fr 2.3fr 1.35fr 1.35fr;gap:6px}
.pn{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:5px 10px;min-height:0;min-width:0;overflow:hidden;display:flex;flex-direction:column;gap:3px}
.pn h2{margin:0;text-align:center;font-size:15px;letter-spacing:.04em;font-weight:700;white-space:nowrap}
.pn h2 .sub{display:block;font-size:12px;font-weight:400;letter-spacing:0;line-height:1.1}
.pn.stale>*:not(h2):not(.stale-tag){opacity:.35;filter:grayscale(1)}
.pn .stale-tag{top:5px}
.fig{position:relative;flex:1 1 0;min-height:0;min-width:0}
.fig svg{position:absolute;inset:0;width:100%;height:100%}
:root[data-theme="dark"] .fig svg{background:#fff;border-radius:8px}
.row2{flex:1;min-height:0;display:flex;gap:6px}
.ctr{display:flex;flex-direction:column;align-items:center;gap:1px;font-size:clamp(14px,1vw,19px);font-weight:600}
.duo{display:flex;justify-content:space-around;gap:6px}
.sc{flex:1 1 0;display:flex;flex-direction:column;gap:3px;min-width:0;min-height:0;align-items:stretch}
.hd{display:flex;justify-content:space-around;align-items:baseline;gap:8px;font-weight:600;white-space:nowrap}
.hd small{font-size:13px;font-weight:600;margin-right:4px}
.hd .hv{font-size:clamp(18px,1.3vw,26px);font-variant-numeric:tabular-nums}
.vl small{font-size:12px;font-weight:400}.vl{white-space:nowrap}
.vbx{display:inline-block;min-width:64px;text-align:center;padding:1px 8px;border:1px solid var(--muted);border-radius:3px;font-size:clamp(18px,1.25vw,24px);font-weight:600;font-variant-numeric:tabular-nums;background:var(--panel)}
.vbx.s-green,.vbx.s-amber,.vbx.s-red{border-color:currentColor}
.vbx .unit{font-size:14px}
.vc{text-align:center}
.tend{text-align:center;font-size:16px;font-weight:600;color:var(--muted)}
.cap{text-align:center;font-size:15px;font-variant-numeric:tabular-nums}.cap small{display:block;font-size:12px;color:var(--muted)}
.tb{padding-bottom:4px}
.tb h2{overflow:hidden;text-overflow:ellipsis;font-size:clamp(11px,.73vw,14px);font-weight:600;text-align:left}
.ot{width:100%;border-collapse:collapse;font-size:clamp(11px,.73vw,14px);font-variant-numeric:tabular-nums;table-layout:auto}
.ot td{border:1px solid var(--line);padding:2px 6px;white-space:nowrap}
@media(max-width:1600px){.vl small{display:none}}
.ot td.v{text-align:right;font-weight:600}
main#weather:not([hidden]){display:flex;flex-direction:column;gap:6px;padding:6px 12px}
#wx-grid{flex:1;min-height:0;display:grid;grid-template-columns:1fr 1fr 1.1fr;grid-template-rows:41fr 36fr 23fr;gap:6px}
#w-a1{grid-area:1/1}#w-a2{grid-area:1/2}#w-ws{grid-area:1/3}#w-r1{grid-area:2/1}#w-r2{grid-area:2/2}
#w-trends{grid-area:2/3/4/4}#w-wind-trend{grid-area:3/1/4/3}
main#waves:not([hidden]){display:grid;grid-template-columns:1fr 1fr 1.1fr;grid-template-rows:41fr 32fr 27fr;gap:6px;padding:6px 12px}
#v-trend-h{grid-column:1/3}
main#current:not([hidden]){display:grid;grid-template-columns:1fr .9fr 1.3fr;gap:6px;padding:6px 12px}
#current .wcol>.pn{flex:1 1 0}
.hero2{flex:1;min-height:0;display:flex}
.hero{flex:1;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:14px;padding:0 20px;min-width:0}
.hero+.hero{border-left:1px solid var(--line)}
.hl{font-size:15px;color:var(--muted);letter-spacing:.03em}.hl b{font-size:24px;margin-right:4px}
.hv2{font-size:clamp(56px,4.8vw,92px);font-weight:700;line-height:1;font-variant-numeric:tabular-nums}.hv2 small{font-size:.32em;margin-left:6px;color:var(--muted);font-weight:600}
.tube{width:92%;display:flex;align-items:center;gap:8px}.lbar{position:relative;flex:1;height:10px;border-radius:5px;background:var(--line)}.lbar.wend{border-right:3px solid var(--red)}
.wl{flex:none;font-size:13px;font-weight:600;color:var(--red);white-space:nowrap}
.lbar i{position:absolute;left:0;top:0;bottom:0;border-radius:5px}
.hs{font-size:14px;color:var(--muted);font-variant-numeric:tabular-nums}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 2px;vertical-align:-1px}
#v-params .ot{font-size:15px;flex:1;height:100%}#v-params .ot td{padding:3px 8px}
.pill{font:inherit;font-size:12px;font-weight:600;letter-spacing:0;padding:0 10px;margin-left:8px;border:1px solid var(--navy);border-radius:10px;color:var(--navy);background:none;cursor:pointer;vertical-align:middle}
.pill.on{background:var(--navy);color:#fff}
.wcol{display:flex;flex-direction:column;gap:6px;min-height:0;min-width:0}
#w-tp,#w-tt,#w-th{flex:1 1 0}
.rdesc{flex:none;text-align:center;font-size:13px;color:var(--muted);line-height:1.35;padding:0 6px}.rdesc b{color:var(--text)}
.sh{text-align:center;font-size:13px;font-weight:600;color:var(--muted);white-space:nowrap}
.ft{text-align:center;font-size:13px;color:var(--muted)}
</style>
</head>
<body>
<header>
<h1 id="title">MetOcean Overview</h1>
<span id="clock"></span>
<span id="sources-chip">-- sources live</span>
<button id="theme-toggle" type="button">Theme</button>
<a class="link" href="/classic">Classic view</a>
</header>
<nav>
<button type="button" data-tab="overview">Overview</button>
<button type="button" data-tab="weather">Weather</button>
<button type="button" data-tab="waves">Waves &amp; Tide</button>
<button type="button" data-tab="current">Current</button>
<button type="button" data-tab="motion">Motion</button>
</nav>
<main id="overview">
<div id="ov-top"><div id="limits-strip"></div><div id="health"></div></div>
<div id="ov-grid">
<div id="ov-wind"><section class="pn" id="ov-a1"></section><section class="pn" id="ov-a2"></section></div>
<div id="ov-right">
<div id="ov-wx"><section class="pn" id="ov-baro"></section><section class="pn" id="ov-env"></section></div>
<div id="ov-sea"><section class="pn" id="ov-wave"></section><section class="pn" id="ov-tide"></section><section class="pn" id="ov-cur"></section></div>
</div>
</div>
<div id="ov-tables"><section class="pn tb" id="t-met"></section><section class="pn tb" id="t-wave"></section><section class="pn tb" id="t-tide"></section><section class="pn tb" id="t-cur"></section></div>
</main>
<main id="weather" hidden>
<div id="wx-grid">
<section class="pn" id="w-a1"></section><section class="pn" id="w-a2"></section><section class="pn" id="w-ws"></section>
<section class="pn" id="w-r1"></section><section class="pn" id="w-r2"></section>
<div class="wcol" id="w-trends"><section class="pn" id="w-tp"></section><section class="pn" id="w-tt"></section><section class="pn" id="w-th"></section></div>
<section class="pn" id="w-wind-trend"></section>
</div>
</main>
<main id="waves" hidden>
<section class="pn" id="v-sea"></section><section class="pn" id="v-dir"></section><section class="pn" id="v-cur"></section>
<section class="pn" id="v-trend-h"></section><section class="pn" id="v-tide"></section>
<section class="pn tb" id="v-params"></section><section class="pn" id="v-wave-sub"></section><section class="pn" id="v-tide-sub"></section>
</main>
<main id="current" hidden>
<section class="pn" id="c-depth"></section>
<div class="wcol"><section class="pn" id="c-surf"></section><section class="pn" id="c-mid"></section><section class="pn" id="c-deep"></section></div>
<div class="wcol"><section class="pn" id="c-h-surf"></section><section class="pn" id="c-h-mid"></section><section class="pn" id="c-h-deep"></section></div>
</main>
<main id="motion" class="pg" hidden>
<section id="m-now"></section><section id="m-dials"></section><section id="m-cap"></section>
<section id="m-trend-incl"></section><section id="m-trend-heave"></section><section id="m-stats"></section>
</main>
<script>
/*WIDGETS*/
const TABS=['overview','weather','waves','current','motion'];
// desktop app tabs: #embed = Overview, #embed-<tab> = that tab (hash, not a query string: the server routes exact paths)
const EMBED=location.hash.startsWith('#embed'),EMBED_TAB=TABS.includes(location.hash.slice(7))?location.hash.slice(7):'overview';
if(EMBED)document.body.classList.add('embed');
function setTheme(name){document.documentElement.dataset.theme=name;try{localStorage.setItem('theme',name);}catch(e){}}
function setTab(){
  const name=EMBED?EMBED_TAB:TABS.includes(location.hash.slice(1))?location.hash.slice(1):'overview';
  TABS.forEach(t=>{document.getElementById(t).hidden=t!==name;});
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===name));
  tab=name;pollHist24();renderAll();
}
function tick(){
  const now=new Date(),p=n=>String(n).padStart(2,'0');
  document.getElementById('clock').textContent=
    `${p(now.getUTCHours())}:${p(now.getUTCMinutes())} UTC (${p(now.getHours())}:${p(now.getMinutes())} local)`;
}
let state=null,hist24=null,tab='overview';
const SRC={met:['Met',x=>x.data_age_seconds],wave_tide:['Wave/Tide',x=>x.wave_tide&&x.wave_tide.age_seconds],
  current:['Current',x=>x.current&&x.current.age_seconds],motion:['Motion',x=>x.motion&&x.motion.age_seconds]};
const esc=v=>String(v).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fin=v=>typeof v==='number'&&isFinite(v);
const fmt=(v,d)=>fin(v)?v.toFixed(d):'—';
const val=(v,d,u)=>`<span>${fmt(v,d)}</span>${u&&fin(v)?`<span class="unit">${u}</span>`:''}`;
const field=(rec,name)=>{const f=rec&&rec.fields.find(f=>f.name.toLowerCase()===name.toLowerCase());return f&&fin(f.value)?f.value:null;};
function stat(s,key){const it=s.limits&&s.limits.items.find(i=>i.key===key);return it?it.status:'';}
const fresh=(s,src)=>!(s.stale&&s.stale[src]);
const iv=(svg,h)=>`<div class="iv" style="--ih:${h}px">${svg}</div>`;
const stCol=(st,d)=>({red:'var(--red)',amber:'var(--s2)',green:'var(--green)'}[st]||d);
const lvl=s=>{const wt=s.wave_tide,tide=wt&&wt.latest_tide,depth=tide&&tide.fields.find(f=>f.name==='Depth');
  return depth&&fin(depth.value)&&fin(s.tide_sensor_depth)&&!(s.stale&&s.stale.wave_tide)?depth.value-s.tide_sensor_depth:null;};
function smaxOf(s){
  const c=s.current,bins=((c&&c.latest&&c.latest.bins)||[]).map(b=>b.speed_kts),hr=((c&&c.history)||[]).flatMap(r=>[r[1],r[3],r[5]]);
  const p=Math.max(0,...bins.concat(hr).filter(fin));return p<=2?2:Math.ceil(p);
}
function motionInst(s,lat,h){
  const fr=fresh(s,'motion'),v=k=>lat?lat[k]:null;
  return iv(motionDial('Pitch Clinometer',v('pitch'),!fr,stCol(stat(s,'PitchLimit'),'#E21836')),h)+iv(motionDial('Roll Clinometer',v('roll'),!fr,stCol(stat(s,'RollLimit'),'#3B3D40')),h)+iv(motionTank(v('heave'),!fr),h);
}
function card(id,title,s,src,body,cls){
  const stale=s.stale&&s.stale[src],age=SRC[src][1](s),el=document.getElementById(id);
  el.className=(cls||'card')+(stale?' stale':'');
  el.innerHTML=`<h2>${title}</h2>${stale?`<span class="stale-tag">${fin(age)?'Stale · '+Math.round(age)+' s':'No Data'}</span>`:''}${body}`;
}
function renderLimits(s){
  const l=s.limits;
  document.getElementById('limits-strip').innerHTML=!l?'':
    `<span class="chip badge s-${esc(l.overall)}">Limits ${esc(l.overall.charAt(0).toUpperCase()+l.overall.slice(1))}</span>`+
    l.items.map(i=>`<span class="chip s-${esc(i.status)}">${esc(i.label)} ${i.value==null?'—':fmt(i.value,i.unit==='kts'?0:1)}/${esc(i.limit)} ${esc(i.unit)}</span>`).join('');
}
function tendText(t){
  return t.state==='building'||!t.state?'Building…':t.rapid_fall?'↓↓ Rapid Fall':{rising:'↑ Rising',falling:'↓ Falling',steady:'→ Steady'}[t.state];
}
const fig=(svg,f)=>`<div class="fig"${f?` style="flex-grow:${f}"`:''}>${svg}</div>`;
const ctr=(label,color,html,cls)=>`<div class="ctr"><span class="vl" style="color:${color}">${label}</span><span class="vbx${cls||''}">${html}</span></div>`;
const vc=(html,color)=>`<div class="vc"><span class="vbx" style="color:${color}">${html}</span></div>`;
const sc=(s,k)=>{const t=stat(s,k);return t&&t!=='unknown'?' s-'+t:'';};
const vu=(v,d,u)=>fin(v)?fmt(v,d)+' '+u:'\u2014';
const utc=iso=>iso&&isFinite(Date.parse(iso))?new Date(iso).toISOString().slice(11,19)+' UTC':'\u2014';
function anem(i,s,w,fm){
  const dir=w['wind_direction_'+i],spd=w['wind_speed_'+i],gu=w['wind_gust_'+i];
  card('ov-a'+i,`Anemometer ${i}<span class="sub">${i===1?'Starboard':'Port'}</span>`,s,'met',
    fig(windCompass(dir,fm),1.5)+ctr('Wind Direction<span class="tag">REL</span>&nbsp;<small>From</small>','#0066B2',val(dir,0,'\u00b0'))+
    fig(halfDial(spd,gu,fm))+`<div class="duo">${ctr('Wind Speed','#0066B2',val(spd,1,'kts'),sc(s,'WindSpeedLimit'))}${ctr('Wind Gust','var(--red)',val(gu,1,'kts'),sc(s,'WindGustLimit'))}</div>`,'pn');
}
// pairs [label,text]; cols 2 fills column-major like the desktop table
function table(id,title,at,s,src,pairs,cols){
  const n=Math.ceil(pairs.length/cols);let rows='';
  for(let r=0;r<n;r++)rows+='<tr>'+[...Array(cols).keys()].map(c=>{const p=pairs[r+c*n];return p?`<td>${p[0]}</td><td class="v">${p[1]}</td>`:'<td></td><td></td>';}).join('')+'</tr>';
  card(id,`${title}${at?' at '+at:''}`,s,src,`<table class="ot">${rows}</table>`,'pn tb');
}
function minuteMet(rows){
  const last=rows.length?rows[rows.length-1][0]:null,r=rows.filter(x=>fin(x[0])&&x[0]>last-60);
  const avg=i=>{const v=r.map(x=>x[i]).filter(fin);return v.length?v.reduce((a,b)=>a+b,0)/v.length:null;};
  const mx=i=>{const v=r.map(x=>x[i]).filter(fin);return v.length?Math.max(...v):null;};
  const dir=i=>{const v=r.map(x=>x[i]).filter(fin);if(!v.length)return null;const R=Math.PI/180;
    return (Math.atan2(v.reduce((a,b)=>a+Math.sin(b*R),0),v.reduce((a,b)=>a+Math.cos(b*R),0))/R+360)%360;};
  return {t:last==null?null:utc(new Date(last*1000).toISOString()),s1:avg(1),s2:avg(2),g1:mx(3),g2:mx(4),d1:dir(5),d2:dir(6),p:avg(7),T:avg(8),h:avg(9)};
}
// compass with a clear FROM pointer: arrowhead + ring marker at the FROM bearing, short grey tail (Classic compass() unchanged)
function windCompass(dir,fresh){
  const hub='<circle cx="150" cy="150" r="7" fill="#6B6D6F"/></svg>',s=compass(NaN,fresh);
  if(!fin(dir))return s;
  const c=150,col=fresh?'#769231':'#FAAB18',P=(r,d)=>pt(c,c,r,d),side=(p,w)=>[pt(p[0],p[1],w,dir+90),pt(p[0],p[1],w,dir-90)];
  const tip=P(105,dir),neck=P(73,dir),[h1,h2]=side(neck,14),mb=P(148,dir),[m1,m2]=side(mb,9);
  const ptr=line(P(22,dir+180),[c,c],'#8C8F93',5)+line([c,c],neck,col,5)+
    `<polygon class="from-head" points="${[tip,h1,h2].map(p2).join(' ')}" fill="${col}"/><polygon class="from-mark" points="${[P(133,dir),m1,m2].map(p2).join(' ')}" fill="${col}"/>`;
  return s.slice(0,-hub.length)+ptr+hub;
}
// 180 deg wind dial 0-60 kts; bands: 25-30 yellow, 30-40 orange, 40-60 red, rest neutral
function halfDial(speed,gust,fresh,max=60){
  const c=150,r=128,angle=v=>-90+180*clamp(v/max,0,1);
  let g='<svg viewBox="0 0 300 172">';
  [[0,25,'#C9CCD1'],[25,30,'#F2C500'],[30,40,'#E5601F'],[40,60,'#E21836']].forEach(([a,b,col])=>{
    g+=`<path d="M${p2(pt(c,c,r,angle(a)))} A${r} ${r} 0 0 1 ${p2(pt(c,c,r,angle(b)))}" fill="none" stroke="${col}" stroke-width="14"/>`;});
  for(let v=0;v<=max;v+=5){const maj=v%10===0;
    g+=line(pt(c,c,r-10,angle(v)),pt(c,c,r-(maj?22:16),angle(v)),'#0B2D71',maj?2:1);
    if(maj)g+=label(pt(c,c,r-38,angle(v)),v,13,'#6B6D6F',false);}
  g+=label([150,166],'kts',12,'#6B6D6F',false);
  if(fin(gust))g+=needle(c,c,angle(gust),r-14,3,fresh?'#E21836':'#FAAB18',0);
  if(fin(speed))g+=needle(c,c,angle(speed),r-14,4,fresh?'#0066B2':'#FAAB18',0);
  return g+`<circle cx="${c}" cy="${c}" r="6" fill="#6B6D6F"/></svg>`;
}
// hourly rain: 24 buckets ending at the newest row (last = newest hour); increase of the cumulative counter, a reset (negative step) counts 0
function rainHourly(rows){
  const r=rows.filter(x=>fin(x[0])&&fin(x[10])),out=new Array(24).fill(0);
  if(!r.length)return out;
  const t1=r[r.length-1][0];
  for(let i=1;i<r.length;i++){const k=23-Math.floor((t1-r[i][0])/3600);if(k>=0&&k<24)out[k]+=Math.max(0,r[i][10]-r[i-1][10]);}
  return out;
}
function rainBars(rows){
  const v=rainHourly(rows),W=330,H=250,L=34,R=8,T=18,B=22,m=Math.max(1,Math.ceil(Math.max(...v))),bw=(W-L-R)/24,Y=x=>T+(1-x/m)*(H-T-B);
  let g=`<svg viewBox="0 0 ${W} ${H}"><text x="${L}" y="11" font-size="12" fill="var(--muted)">mm/h · Previous 24 h</text>`;
  for(let k=0;k<=4;k++){const y=Y(m*k/4).toFixed(1);g+=`<line x1="${L}" x2="${W-R}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="${L-5}" y="${(+y+4).toFixed(1)}" text-anchor="end" font-size="12" fill="var(--muted)">${+(m*k/4).toFixed(2)}</text>`;}
  v.forEach((x,k)=>{if(x>0)g+=`<rect x="${(L+k*bw+1).toFixed(1)}" y="${Y(x).toFixed(1)}" width="${(bw-2).toFixed(1)}" height="${(Y(0)-Y(x)).toFixed(1)}" fill="#0066B2"/>`;});
  [['-24 h',0,'start'],['-12 h',12,'middle'],['now',24,'end']].forEach(([t,k,a])=>{g+=`<text x="${(L+k*bw).toFixed(1)}" y="${H-5}" text-anchor="${a}" font-size="12" fill="var(--muted)">${t}</text>`;});
  return g+'</svg>';
}
const sliceIdx=(n,sec,ms)=>n?Math.floor(ms/1000/sec)%n:0;
// speed (X) vs depth (Y) profile; row `act` is highlighted
function curProfile(bins,act,smax){
  const W=130,H=250,L=34,R=8,T=18,B=22,d0=bins.length?bins[0].depth:0,d1=bins.length?bins[bins.length-1].depth:1,every=Math.ceil(bins.length/6);
  const X=v=>L+clamp(v/smax,0,1)*(W-L-R),Y=d=>T+(d1>d0?(d-d0)/(d1-d0):0.5)*(H-T-B);
  let g=`<svg viewBox="0 0 ${W} ${H}"><text x="${L}" y="11" font-size="12" fill="var(--muted)">Depth (m) · kts</text>`;
  if(!bins.length)return g+`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="14" fill="var(--muted)">—</text></svg>`;
  for(let k=0;k<=2;k++)g+=`<line x1="${X(smax*k/2).toFixed(1)}" x2="${X(smax*k/2).toFixed(1)}" y1="${T}" y2="${H-B}" stroke="var(--line)"/><text x="${X(smax*k/2).toFixed(1)}" y="${H-6}" text-anchor="${['start','middle','end'][k]}" font-size="12" fill="var(--muted)">${+(smax*k/2).toFixed(1)}</text>`;
  g+=`<polyline points="${bins.map(b=>X(b.speed_kts).toFixed(1)+','+Y(b.depth).toFixed(1)).join(' ')}" fill="none" stroke="#0066B2" stroke-width="2"/>`;
  bins.forEach((b,n)=>{const y=Y(b.depth).toFixed(1),on=n===act;
    g+=`<circle cx="${X(b.speed_kts).toFixed(1)}" cy="${y}" r="${on?6:2.5}" fill="${on?CUR_COLORS.surface:'#0066B2'}"/>`;
    if(on||n%every===0&&Math.abs(n-act)>1)g+=`<text x="${L-5}" y="${(+y+4).toFixed(1)}" text-anchor="end" font-size="12" font-weight="${on?700:400}" fill="${on?CUR_COLORS.surface:'var(--muted)'}">${Math.round(b.depth)}</text>`;});
  return g+'</svg>';
}
function renderPanels(s){
  const w=s.weather||{},wt=s.wave_tide,wave=wt&&wt.latest_wave,tide=wt&&wt.latest_tide,fm=fresh(s,'met');
  anem(1,s,w,fm);anem(2,s,w,fm);
  const t=s.pressure_tendency||{state:'building'};
  const wr24=(hist24&&hist24.weather)||[];
  card('ov-baro','Barometric Pressure',s,'met',fig(baroDial(w.pressure,fm),1.3)+vc(val(w.pressure,1,'hPa'),'var(--text)')+
    `<div class="tend ${t.rapid_fall?'s-amber':''}">${tendText(t)} ${fin(t.delta_hpa)?fmt(t.delta_hpa,1)+' hPa / 3 h':''}</div>`+
    fig(chart2(wr24,[{i:7,color:'var(--accent)',name:'Pressure'}],{w:380,h:130,win:86400,now:1,leg:false,unit:'hPa'}),.7),'pn');
  card('ov-env','Temperature · Humidity · Rainfall',s,'met',`<div class="row2">`+
    `<div class="sc" style="flex:.7">${fig(vscale(w.temperature,0,50,10,'#E5601F','#E21836',true))}${vc(val(w.temperature,1,'°C'),'var(--red)')}<div class="tend">Temperature</div></div>`+
    `<div class="sc" style="flex:.7">${fig(vscale(w.humidity,0,100,20,'#009DD9','#0066B2',false))}${vc(val(w.humidity,0,'%'),'#0066B2')}<div class="tend">Humidity</div></div>`+
    `<div class="sc" style="flex:1.9">${fig(rainBars(wr24))}${vc(val(w.rainfall,1,'mm'),'#0066B2')}<div class="tend">Cumulative</div></div></div>`,'pn');
  const at=r=>Date.parse(r.received_at)/1000,wr=(hist24&&hist24.wave)||[],hd=(l,c,v,k)=>`<span><small style="color:${c}">${l}</small><span class="hv ${stat(s,k)?'s-'+stat(s,k):''}">${vu(v,2,'m')}</span></span>`;
  const tr=((wt&&wt.tide_history)||[]).map(r=>{const d=field(r,'Depth');return [at(r),fin(d)&&fin(s.tide_sensor_depth)?d-s.tide_sensor_depth:null];});
  card('ov-wave','Wave Height (m) · Hs / Hmax',s,'wave_tide',`<div class="hd">${hd('Hs','var(--accent)',field(wave,'SigWaveHeight'),'HsLimit')}${hd('Hmax','var(--hmax)',field(wave,'MaxWaveHeight'),'HmaxLimit')}</div>`+
    fig(chart2(wr,[{i:1,color:'var(--accent)',name:'Hs'},{i:2,color:'var(--hmax)',name:'Hmax'}],
    {w:400,h:260,min:0,win:86400,pts:1,now:1,leg:false,unit:'m',lims:limLines(s,['HsLimit','HmaxLimit'],'Warning')})),'pn');
  card('ov-tide','Tide Level (m Above CD)',s,'wave_tide',`<div class="hd"><span><span class="hv">${vu(lvl(s),2,'m')}</span></span></div>`+
    fig(chart2(tr,[{i:1,color:'var(--accent)',name:'Water Level'}],{w:400,h:260,win:86400,pts:1,now:1,leg:false,unit:'m'})),'pn');
  const cur=s.current&&s.current.latest,rose=(cur&&cur.rose)||{},sf=rose.surface,tv=n=>field(tide,n);
  const bins=((cur&&cur.bins)||[]).filter(b=>fin(b.depth)&&fin(b.speed_kts)).sort((a,b)=>a.depth-b.depth),
    ai=sliceIdx(bins.length,(s.display&&s.display.current_slice_seconds)||10,Date.now()),ab=bins[ai],
    act=ab?{depth:ab.depth,speed:ab.speed_kts,direction:ab.dir_deg}:sf;
  card('ov-cur','Current (To) · Depth',s,'current',`<div class="row2">${fig(curProfile(bins,ai,smaxOf(s)),.6)}${fig(curRose('surface',act,smaxOf(s)),1)}</div>`+
    `<div class="cap" style="color:${CUR_COLORS.surface}"><b>${act&&fin(act.depth)?Math.round(act.depth)+' m':'—'}: ${vu(act&&act.speed,1,'kts')} → ${fin(act&&act.direction)?fmt(act.direction,0)+'°':'—'}</b>`+
    `<small>ADCP Data At ${cur&&cur.record_time?esc(cur.record_time):utc(cur&&cur.received_at)}</small></div>`,'pn');
  const m=minuteMet((hist24&&hist24.weather)||[]);
  table('t-met','One-Minute Meteorology Summary',m.t,s,'met',[['Mean Wind Speed 1',vu(m.s1,1,'kts')],['Mean Wind Direction 1',vu(m.d1,0,'\u00b0')],['Maximum Wind Gust 1',vu(m.g1,1,'kts')],
    ['Mean Temperature',vu(m.T,1,'\u00b0C')],['Mean Humidity',vu(m.h,0,'%')],['Mean Wind Speed 2',vu(m.s2,1,'kts')],['Mean Wind Direction 2',vu(m.d2,0,'\u00b0')],
    ['Maximum Wind Gust 2',vu(m.g2,1,'kts')],['Mean Barometric Pressure',vu(m.p,0,'hPa')],['Accumulated Rainfall',vu(w.rainfall,1,'')]],2);
  const wv=n=>field(wave,n);
  table('t-wave','Wave Data',utc(wave&&wave.received_at),s,'wave_tide',[['Significant Wave Height',vu(wv('SigWaveHeight'),3,'m')],['Maximum Wave Height',vu(wv('MaxWaveHeight'),3,'m')],
    ['Max Elev Above Mean',vu(wv('ETAMax'),3,'m')],['Min Elev Below Mean',vu(wv('ETAMin'),3,'m')],['Mean Period',vu(wv('MeanWavePeriod'),3,'s')],
    ['Mean Zero Up-Xing Period',vu(wv('ZeroUpPeriod'),3,'s')],['Spectral Peak Period',vu(wv('SpecPeakPeriod'),3,'s')],['Peak Direction',vu(wv('PeakDirection'),0,'\u00b0')],
    ['Peak Frequency',vu(wv('PeakFrequency'),3,'Hz')],['Mean Direction',vu(wv('MeanDirection'),0,'\u00b0')]],2);
  table('t-tide','Tide / Misc Data',utc(tide&&tide.received_at),s,'wave_tide',[['Tide Above Datum',vu(lvl(s),2,'m')],['Mean Water Level',vu(tv('Depth'),2,'m')],
    ['Sea Surface Temp',vu(tv('Temperature'),1,'\u00b0C')],['Mean Conductivity',vu(tv('Conductivity'),2,'mS/cm')],['Mean Turbidity',vu(tv('Turbidity'),2,'')]],1);
  const rs=k=>rose[k];
  table('t-cur','Surface Current',cur&&cur.record_time?esc(cur.record_time):utc(cur&&cur.received_at),s,'current',[['Current Speed',vu(sf&&sf.speed,2,'kts')],['Current Direction (To)',vu(sf&&sf.direction,0,'\u00b0')],
    ['Mid Speed',vu(rs('middle')&&rs('middle').speed,2,'kts')],['Deep Speed',vu(rs('deepest')&&rs('deepest').speed,2,'kts')],['Sensor Temp',vu(cur&&cur.temperature,1,'\u00b0C')]],1);
}
// rows [t,...]; series [{i,color,name,dash}]; o {w,h,min,max,win,dots,lims:[{v,color}],bands:[[lo,hi,color]]}
function chart2(rows,series,o){
  o=o||{};
  const W=o.w||900,H=o.h||200,L=50,R=o.y2?46:10,T=(o.leg===false?8:26)+(o.unit&&o.leg===false?20:0),B=22,lims=o.lims||[],bands=o.bands||[];
  const pts=rows.filter(r=>fin(r[0])),vals=pts.flatMap(r=>series.map(x=>r[x.i]).filter(fin));
  const ext=pts.flatMap(r=>series.filter(x=>x.ax!==2).map(x=>r[x.i]).filter(fin)).concat(lims.map(l=>l.v),bands.flatMap(b=>[b[0],b[1]]).filter(fin));
  let lo=fin(o.min)?o.min:Math.min(...ext),hi=fin(o.max)?o.max:Math.max(...ext);
  if(!ext.length){lo=0;hi=1;}
  if(hi-lo<1e-6){lo-=0.5;hi+=0.5;}
  const pad=(hi-lo)*0.08;if(!fin(o.min))lo-=pad;if(!fin(o.max))hi+=pad;
  const t1=pts.length?pts[pts.length-1][0]:0,win=o.win||(pts.length?Math.max(t1-pts[0][0],60):60),t0=t1-win;
  const X=t=>L+(t-t0)/win*(W-L-R),Y=v=>T+(1-(v-lo)/(hi-lo))*(H-T-B),Y2=v=>T+(1-(v-o.y2.min)/(o.y2.max-o.y2.min))*(H-T-B),dec=fin(o.dec)?o.dec:hi-lo<5?2:hi-lo<50?1:0;
  let g=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">`;
  bands.forEach(b=>{const a=Y(Math.min(b[1],hi)),c=Y(Math.max(b[0],lo));if(c>a)g+=`<rect x="${L}" y="${a.toFixed(1)}" width="${W-L-R}" height="${(c-a).toFixed(1)}" fill="${b[2]}" opacity=".15"/>`;});
  const nt=o.ticks||4;for(let k=0;k<=nt;k++){const v=lo+(hi-lo)*k/nt,y=Y(v);g+=`<line x1="${L}" x2="${W-R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--line)"/><text x="${L-6}" y="${(y+4).toFixed(1)}" text-anchor="end" font-size="12" fill="var(--muted)">${v.toFixed(dec)}</text>`;}
  if(o.y2){for(let k=0;k<=nt;k++){const v=o.y2.min+(o.y2.max-o.y2.min)*k/nt;g+=`<text x="${W-R+6}" y="${(Y2(v)+4).toFixed(1)}" font-size="12" fill="var(--muted)">${Math.round(v)}</text>`;}
    if(o.y2.unit)g+=`<text class="y2-unit" x="${W-R+6}" y="${T-12}" font-size="12" font-weight="600" fill="var(--muted)">${esc(o.y2.unit)}</text>`;}
  for(let k=0;k<=4;k++){const t=t0+win*k/4;g+=`<text x="${X(t).toFixed(1)}" y="${H-5}" text-anchor="${k?k<4?'middle':'end':'start'}" font-size="12" fill="var(--muted)">${vals.length?o.now&&k===4?'now':new Date(t*1000).toISOString().slice(11,win<900?19:16):''}</text>`;}
  lims.forEach(l=>{g+=`<line x1="${L}" x2="${W-R}" y1="${Y(l.v).toFixed(1)}" y2="${Y(l.v).toFixed(1)}" stroke="${l.color}" stroke-dasharray="6 4" stroke-width="1.5"/>`+
    (l.label?`<text class="lim-lbl" x="${W-R-4}" y="${(Y(l.v)-5).toFixed(1)}" text-anchor="end" font-size="12" font-weight="600" fill="${l.color}">${esc(l.label)}</text>`:'');});
  series.forEach(x=>{
    const p=pts.filter(r=>fin(r[x.i])&&r[0]>=t0),dots=o.dots||x.dots,YY=x.ax===2?Y2:Y;
    if(p.length>1&&!dots)g+=`<path d="${p.map((r,n)=>(n?'L':'M')+X(r[0]).toFixed(1)+' '+YY(r[x.i]).toFixed(1)).join('')}" fill="none" stroke="${x.color}" stroke-width="2"${x.dash?` stroke-dasharray="${x.dash}"`:''}/>`;
    if(p.length>1&&dots&&x.dash)g+=`<path class="dot-link" d="${p.map((r,n)=>(n?'L':'M')+X(r[0]).toFixed(1)+' '+YY(r[x.i]).toFixed(1)).join('')}" fill="none" stroke="${x.color}" stroke-width="1.2" stroke-dasharray="${x.dash}"/>`;
    if(dots||o.pts||p.length===1)g+=p.map(r=>`<circle cx="${X(r[0]).toFixed(1)}" cy="${YY(r[x.i]).toFixed(1)}" r="${o.pts?2:2.5}" fill="${x.color}"/>`).join('');
  });
  if(!vals.length)g+=`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="16" fill="var(--muted)">No History Yet</text>`;
  if(o.unit)g+=`<text class="y-unit" x="${L-6}" y="${T-12}" text-anchor="end" font-size="12" font-weight="600" fill="var(--muted)">${esc(o.unit)}</text>`;
  if(o.leg!==false)g+=`<text x="${L+8}" y="14" font-size="12">${series.map(x=>`<tspan fill="${x.color}">${x.name}</tspan>`).join(' / ')}</text>`;
  return g+'</svg>';
}
// 16-sector frequency rose of directions (degrees, "from")
function rose(dirs,color){
  const d=dirs.filter(fin),c=new Array(16).fill(0);
  d.forEach(v=>{c[Math.floor((((v%360)+360)%360+11.25)/22.5)%16]++;});
  const mx=Math.max(...c,1),P=(r,a)=>`${(r*Math.sin(a*Math.PI/180)).toFixed(1)} ${(-r*Math.cos(a*Math.PI/180)).toFixed(1)}`;
  let g='<svg viewBox="-110 -110 220 220" preserveAspectRatio="xMidYMid meet"><circle r="80" fill="none" stroke="var(--line)"/><circle r="40" fill="none" stroke="var(--line)"/><path class="rose-cross" d="M0 -80V80M-80 0H80" stroke="var(--line)"/>';
  c.forEach((n,i)=>{if(!n)return;const r=80*n/mx,a=i*22.5;g+=`<path d="M0 0L${P(r,a-11.25)}L${P(r,a+11.25)}Z" fill="${color}" opacity=".8"/>`;});
  [['N',0],['E',90],['S',180],['W',270]].forEach(([t,a])=>{g+=`<text x="${P(96,a).split(' ')[0]}" y="${+P(96,a).split(' ')[1]+4}" text-anchor="middle" font-size="12" fill="var(--muted)">${t}</text>`;});
  return g+(d.length?'':'<text y="4" text-anchor="middle" font-size="14" fill="var(--muted)">No History Yet</text>')+'</svg>';
}
const tile=(id,span,title,s,src,body)=>card(id,title,s,src,body,'tile s'+span);
const limLines=(s,keys,word='Limit')=>keys.map(k=>{const it=s.limits&&s.limits.items.find(i=>i.key===k);return it?{v:it.limit,color:'var(--red)',label:`${it.label} ${word} ${it.limit} ${it.unit}`}:null;}).filter(Boolean);
function limChip(s,key,lbl){
  const it=s.limits&&s.limits.items.find(i=>i.key===key);
  return it?`<span class="chip s-${esc(it.status)}">${lbl} ${it.value==null?'—':fmt(it.value,1)}/${esc(it.limit)} ${esc(it.unit)}</span>`:'';
}
// suffix SVG ids so a tab's gradients do not resolve to the same id inside a hidden tab (Chrome draws nothing then)
const uid=(svg,sfx)=>svg.replace(/id="([^"]+)"/g,`id="$1${sfx}"`).replace(/url\(#([^)]+)\)/g,`url(#$1${sfx})`);
let wxSub=(()=>{try{return localStorage.getItem('wxSub')==='rain'?'rain':'hum';}catch(e){return 'hum';}})();
function setWxSub(v){wxSub=v;try{localStorage.setItem('wxSub',v);}catch(e){}renderWeather();}
const keep=(k,ok,d)=>{try{const v=localStorage.getItem(k);return ok.includes(v)?v:d;}catch(e){return d;}};
let windSub=keep('windSub',['speed','gust'],'speed'),tideSub=keep('tideSub',['level','temp','cond'],'level'),waveSub=keep('waveSub',['period','dir'],'period');
function setTideSub(v){tideSub=v;try{localStorage.setItem('tideSub',v);}catch(e){}renderWaves();}
function setWindSub(v){windSub=v;try{localStorage.setItem('windSub',v);}catch(e){}renderWeather();}
function setWaveSub(v){waveSub=v;try{localStorage.setItem('waveSub',v);}catch(e){}renderWaves();}
// round up to a tidy ring scale (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8 x 10^n)
const niceMax=v=>{if(!fin(v)||v<=0)return 1;const e=10**Math.floor(Math.log10(v));return [1,1.5,2,2.5,3,4,5,6,8,10].map(m=>m*e).find(m=>m>=v*1.02);};
// Modern polar base for the wave / current petal plots: rings labelled 0..max, 8 spokes, N in red
function polar(max,unit,body){
  const P=(r,a)=>[r*Math.sin(a*Math.PI/180),-r*Math.cos(a*Math.PI/180)],R=90;
  let g='<svg viewBox="-122 -116 244 232" preserveAspectRatio="xMidYMid meet"><circle r="90" fill="var(--panel)" stroke="var(--muted)" stroke-width="1"/>';
  for(let a=0;a<360;a+=45){const q=P(R,a);g+=`<line x2="${q[0].toFixed(1)}" y2="${q[1].toFixed(1)}" stroke="var(--line)" stroke-width="${a%90?.6:1.2}"/>`;}
  [1/4,1/2,3/4].forEach(k=>{g+=`<circle r="${(R*k).toFixed(1)}" fill="none" stroke="var(--line)"${k===.5?'':' stroke-dasharray="2 3"'}/>`;});
  [1/2,1].forEach(k=>{g+=`<text x="3" y="${(-R*k+9).toFixed(1)}" font-size="8" fill="var(--muted)">${+(max*k).toFixed(3)}</text>`;});
  ['N','NE','E','SE','S','SW','W','NW'].forEach((t,i)=>{const q=P(R+13,i*45);g+=`<text x="${q[0].toFixed(1)}" y="${(q[1]+3.5).toFixed(1)}" text-anchor="middle" font-size="${i%2?8:10}" font-weight="600" fill="${t==='N'?'var(--red)':'var(--text)'}">${t}</text>`;});
  return g+`<text x="-120" y="113" font-size="8" fill="var(--muted)">Rings 0–${max} ${unit}</text>`+body+'<circle r="3" fill="var(--muted)"/></svg>';
}
// wave height petals pointing to the direction the waves come FROM (Hmax under Hs)
function wavePetal(hs,hmax,dir,max){
  const P=(r,a)=>`${(r*Math.sin(a*Math.PI/180)).toFixed(1)} ${(-r*Math.cos(a*Math.PI/180)).toFixed(1)}`;
  const w=(v,c,cls)=>{if(!fin(v)||!fin(dir))return '';const r=90*Math.min(v/max,1);return `<path class="${cls}" d="M0 0L${P(r,dir-7)}A${r.toFixed(1)} ${r.toFixed(1)} 0 0 1 ${P(r,dir+7)}Z" fill="${c}" fill-opacity=".85" stroke="var(--panel)" stroke-width=".8"/>`;};
  return polar(max,'m',w(hmax,'var(--hmax)','petal-hmax')+w(hs,'var(--accent)','petal-hs'));
}
// current arrow pointing TOWARDS the direction of flow
function currentPetal(v,max,color){
  if(!v||!fin(v.speed)||!fin(v.direction))return polar(max,'kts','');
  const d=v.direction,r=Math.max(26,90*Math.min(v.speed/max,1)),P=(q,a)=>[q*Math.sin(a*Math.PI/180),-q*Math.cos(a*Math.PI/180)],f=p=>p.map(n=>n.toFixed(1)).join(' ');
  const tip=P(r,d),h1=P(r-11,d-9*90/r),h2=P(r-11,d+9*90/r),neck=P(r-9,d);
  return polar(max,'kts',`<line class="cur-arrow" x2="${neck[0].toFixed(1)}" y2="${neck[1].toFixed(1)}" stroke="${color}" stroke-width="4" stroke-linecap="round"/><polygon points="${f(tip)} ${f(h1)} ${f(h2)}" fill="${color}"/>`);
}
function renderWeather(){
  const s=state||{},w=s.weather||{},rows=(hist24&&hist24.weather)||[],win=(hist24&&hist24.window_s)||86400,fm=fresh(s,'met');
  [1,2].forEach(i=>{
    const dir=w['wind_direction_'+i],spd=w['wind_speed_'+i],gu=w['wind_gust_'+i],dirs=rows.map(r=>r[i+4]).filter(fin);
    card('w-a'+i,`Anemometer ${i}<span class="sub">${i===1?'Starboard':'Port'}</span>`,s,'met',
      `<div class="row2"><div class="sc">${fig(windCompass(dir,fm))}${ctr('Wind Direction<span class="tag">REL</span>&nbsp;<small>From</small>','#0066B2',val(dir,0,'°'))}</div>`+
      `<div class="sc">${fig(halfDial(spd,gu,fm))}<div class="duo">${ctr('Wind Speed','#0066B2',val(spd,1,'kts'),sc(s,'WindSpeedLimit'))}${ctr('Wind Gust','var(--red)',val(gu,1,'kts'),sc(s,'WindGustLimit'))}</div></div></div>`,'pn');
    card('w-r'+i,`Wind Rose ${i} · Direction From · 24 h`,s,'met',
      fig(rose(dirs,i===1?'var(--accent)':'var(--s2)'))+`<div class="rdesc">Longer Petal = Wind Came <b>From</b> That Direction More Often · REL To Heading · ${dirs.length} Samples</div>`,'pn');
  });
  const t=s.pressure_tendency||{state:'building'};
  card('w-ws','Barometric Pressure · Temperature · Humidity',s,'met',
    `<div class="row2"><div class="sc" style="flex:1.5">${fig(baroDial(w.pressure,fm))}${ctr('Pressure','var(--text)',val(w.pressure,1,'hPa'))}</div>`+
    `<div class="sc" style="flex:.7">${fig(uid(vscale(w.temperature,0,50,10,'#E5601F','#E21836',true),'-w'))}${ctr('Temperature','var(--red)',val(w.temperature,1,'°C'))}</div>`+
    `<div class="sc" style="flex:.7">${fig(uid(vscale(w.humidity,0,100,20,'#009DD9','#0066B2',false),'-w'))}${ctr('Humidity','#0066B2',val(w.humidity,0,'%'))}</div></div>`,'pn');
  const trend=(id,title,i,color,o)=>card(id,title,s,'met',fig(chart2(rows,[{i,color,name:title}],Object.assign({w:640,h:140,win,now:1,leg:false,ticks:4},o))),'pn');
  trend('w-tp',`Pressure (hPa) · 24 h · <span class="${t.rapid_fall?'s-amber':''}">${tendText(t)}${fin(t.delta_hpa)?' '+fmt(t.delta_hpa,1)+' hPa / 3 h':''}</span>`,7,'var(--accent)',{dec:1,unit:'hPa'});
  trend('w-tt','Temperature (°C) · 24 h',8,'var(--red)',{dec:1,unit:'°C'});
  // Humidity and Rainfall share one card; small pills switch the view (choice kept in localStorage)
  const pill=(k,l)=>`<button type="button" class="pill${wxSub===k?' on':''}" onclick="setWxSub('${k}')">${l}</button>`,pills=pill('hum','Humidity')+pill('rain','Rainfall');
  if(wxSub==='rain')trend('w-th',`Rainfall · Cumulative (mm) · 24 h · Now ${vu(w.rainfall,1,'mm')}${pills}`,10,'#0066B2',{min:0,dec:1,unit:'mm'});
  else trend('w-th',`Humidity (%) · 24 h${pills}`,9,'#0066B2',{dec:0,unit:'%'});
  // Wind Speed and Wind Gust share one card; Anemometer 1 / 2 in each view, pills switch the view
  const wsp=[['speed','Wind Speed'],['gust','Wind Gust']].map(([k,l])=>`<button type="button" class="pill${windSub===k?' on':''}" onclick="setWindSub('${k}')">${l}</button>`).join('');
  const g=windSub==='gust',wk=g?'WindGustLimit':'WindSpeedLimit';
  card('w-wind-trend',`${g?'Wind Gust':'Wind Speed'} (kts) · 24 h · Anemometer 1 / 2${wsp}`,s,'met',fig(chart2(rows,
    [{i:g?3:1,color:'#0066B2',name:'Anemometer 1'},{i:g?4:2,color:'var(--s2)',name:'Anemometer 2'}],
    {w:1240,h:150,min:0,win,now:1,dec:0,unit:'kts',lims:limLines(s,[wk])})),'pn');
}
function renderWaves(){
  const s=state||{},wt=s.wave_tide,wave=wt&&wt.latest_wave,at=r=>Date.parse(r.received_at)/1000,fw=fresh(s,'wave_tide'),tide=wt&&wt.latest_tide,tv=n=>field(tide,n),wf=n=>field(wave,n),win=86400;
  const wr=((wt&&wt.wave_history)||[]).map(r=>[at(r),field(r,'SigWaveHeight'),field(r,'MaxWaveHeight'),field(r,'SpecPeakPeriod'),field(r,'MeanWavePeriod'),field(r,'PeakDirection'),field(r,'MeanDirection')]);
  const tr=((wt&&wt.tide_history)||[]).map(r=>{const d=field(r,'Depth');return [at(r),fin(d)&&fin(s.tide_sensor_depth)?d-s.tide_sensor_depth:null,field(r,'Temperature'),field(r,'Conductivity')];});
  const trend=(id,title,rows,series,o)=>card(id,title,s,'wave_tide',fig(chart2(rows,series,Object.assign({w:640,h:150,win,now:1,leg:false,ticks:4},o))),'pn');
  const pk=wf('PeakDirection'),mn=wf('MeanDirection'),hs=wf('SigWaveHeight'),hm=wf('MaxWaveHeight');
  const mx=i=>{const v=wr.map(r=>r[i]).filter(fin);return v.length?Math.max(...v):null;},lim=k=>{const it=s.limits&&s.limits.items.find(i=>i.key===k);return it&&fin(it.limit)?it.limit:null;};
  // Hs / Hmax hero: big value in the warning status colour; the tube runs 0 .. warning, so its end is the warning level
  const hero=(tag,sub,v,key,col,m24)=>{const L=lim(key),st=stat(s,key),c=stCol(st,col),sc=L||niceMax(Math.max(m24||0,v||0)),over=L&&fin(v)&&v>=L,pc=x=>Math.max(0,Math.min(100,100*x/sc)).toFixed(1);
    return `<div class="hero"><div class="hl"><b style="color:${col}">${tag}</b>${sub}</div>`+
      `<div class="hv2${st?' s-'+st:''}" style="color:${c}">${fin(v)?fmt(v,2):'—'}<small>m</small></div>`+
      `<div class="tube"><div class="lbar${L?' wend':''}"><i style="width:${fin(v)?pc(v):0}%;background:${over?'var(--red)':c}"></i></div>${L?`<span class="wl">Warning ${fmt(L,1)} m</span>`:''}</div>`+
      `<div class="hs">24 h Max ${vu(m24,2,'m')}</div></div>`;};
  card('v-sea','Sea State · Wave Height',s,'wave_tide',`<div class="hero2">${hero('Hs','Significant Wave Height',hs,'HsLimit','var(--accent)',mx(1))}${hero('Hmax','Maximum Wave Height',hm,'HmaxLimit','var(--hmax)',mx(2))}</div>`,'pn');
  const wmax=niceMax(Math.max(mx(2)||0,hm||0,hs||0));
  card('v-dir','Wave Height And Direction · From',s,'wave_tide',fig(wavePetal(hs,hm,pk,wmax))+
    `<div class="rdesc">From <b>${fin(pk)?fmt(pk,0)+'°':'—'}</b> (Peak) · <i class="sw" style="background:var(--accent)"></i>Hs <b>${vu(hs,2,'m')}</b> · <i class="sw" style="background:var(--hmax)"></i>Hmax <b>${vu(hm,2,'m')}</b></div>`,'pn');
  const cur=s.current&&s.current.latest,sf=cur&&cur.rose&&cur.rose.surface,cs=((cur&&cur.bins)||[]).map(b=>b.speed_kts).concat(((s.current&&s.current.history)||[]).map(r=>r[1])).filter(fin);
  const cmax=niceMax(Math.max(0,...cs,sf&&fin(sf.speed)?sf.speed:0));
  card('v-cur','Current Speed And Direction · Towards',s,'current',fig(currentPetal(sf,cmax,CUR_COLORS.surface))+
    `<div class="rdesc"><i class="sw" style="background:${CUR_COLORS.surface}"></i>Surface${sf&&fin(sf.depth)?' ('+Math.round(sf.depth)+' m)':''} · <b>${vu(sf&&sf.speed,2,'kts')}</b> Towards <b>${sf&&fin(sf.direction)?fmt(sf.direction,0)+'°':'—'}</b></div>`,'pn');
  const tcol=(svg,box,f)=>`<div class="sc" style="flex:${f}">${fig(svg)}${box}</div>`;
  card('v-tide','Tide · Water Level · Temperature · Conductivity',s,'wave_tide',
    `<div class="row2">`+tcol(waterLevelGauge(tv('Depth'),s.tide_sensor_depth,fw),ctr('Level Above CD','var(--text)',val(lvl(s),2,'m')),1.5)+
    tcol(uid(vscale(tv('Temperature'),0,40,5,'#E5601F','#E21836',true),'-v'),ctr('Temperature','var(--red)',val(tv('Temperature'),1,'°C')),.7)+
    tcol(conductivityDial(tv('Conductivity'),fw,0,60),ctr('Conductivity','#0066B2',val(tv('Conductivity'),2,'mS/cm')),1.2)+`</div>`,'pn');
  trend('v-trend-h','Wave Height (m) · Hs / Hmax · 24 h · Dashed = Warning Levels',wr,[{i:1,color:'var(--accent)',name:'Hs'},{i:2,color:'var(--hmax)',name:'Hmax'}],{w:1240,h:260,min:0,unit:'m',lims:limLines(s,['HsLimit','HmaxLimit'],'Warning')});
  table('v-params','Wave Parameters',utc(wave&&wave.received_at),s,'wave_tide',[['Mean Water Level H',vu(wf('WaterLevel'),2,'m')],['ETAmax (Above Mean)',vu(wf('ETAMax'),3,'m')],
    ['ETAmin (Below Mean)',vu(wf('ETAMin'),3,'m')],['Peak Frequency',vu(wf('PeakFrequency'),3,'Hz')],['Peak Dir (From)',vu(pk,0,'°')],
    ['Mean Period T1',vu(wf('MeanWavePeriod'),2,'s')],['Zero-Up Period Tz',vu(wf('ZeroUpPeriod'),2,'s')],['Peak Period Tp',vu(wf('SpecPeakPeriod'),2,'s')],['Mean Dir (From)',vu(mn,0,'°')]],2);
  const pills=(cur,set,opts)=>opts.map(([k,l])=>`<button type="button" class="pill${cur===k?' on':''}" onclick="${set}('${k}')">${l}</button>`).join('');
  const wp=pills(waveSub,'setWaveSub',[['period','Period'],['dir','Direction']]);
  if(waveSub==='dir')trend('v-wave-sub',`Wave Direction (°, From) · 24 h${wp}`,wr,[{i:5,color:'var(--accent)',name:'Peak'},{i:6,color:'var(--s2)',name:'Mean'}],{min:0,max:360,dots:true,h:205,unit:'°'});
  else trend('v-wave-sub',`Wave Period (s) · Tp / T1 · 24 h${wp}`,wr,[{i:3,color:'var(--accent)',name:'Tp'},{i:4,color:'var(--s2)',name:'T1 Mean'}],{min:0,h:205,unit:'s'});
  const tp=pills(tideSub,'setTideSub',[['level','Level'],['temp','Temperature'],['cond','Conductivity']]);
  if(tideSub==='cond')trend('v-tide-sub',`Tide Conductivity (mS/cm) · 24 h${tp}`,tr,[{i:3,color:'#0066B2',name:'Conductivity'}],{h:205,unit:'mS/cm'});
  else if(tideSub==='temp')trend('v-tide-sub',`Tide Temperature (°C) · 24 h${tp}`,tr,[{i:2,color:'var(--red)',name:'Temperature'}],{h:205,unit:'°C'});
  else trend('v-tide-sub',`Tide Level (m Above CD) · 24 h${tp}`,tr,[{i:1,color:'var(--accent)',name:'Water Level'}],{h:205,unit:'m'});
}
const LEVELS=[['surface','Surface','c-surf','c-h-surf',5],['middle','Mid','c-mid','c-h-mid',3],['deepest','Deep','c-deep','c-h-deep',1]];
// one depth axis for both lanes: speed (polyline, dots, kts axis, limit line) left, direction arrow per bin (towards) right; Surface/Mid/Deep bins get a band
function depthProfile(bins,rose,smax,lim){
  const W=600,H=980,T=64,B=44,L=72,XR=380,AX=466,d0=bins.length?bins[0].depth:0,d1=bins.length?bins[bins.length-1].depth:1,mu='var(--muted)',
    X=v=>L+clamp(v/smax,0,1)*(XR-L),Y=d=>T+(d1>d0?(d-d0)/(d1-d0):.5)*(H-T-B),lvOf=d=>LEVELS.find(l=>rose[l[0]]&&rose[l[0]].depth===d);
  let g=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet"><text x="4" y="18" font-size="14" font-weight="600" fill="${mu}">m Below CD</text><text x="${AX}" y="${T-8}" text-anchor="middle" font-size="14" font-weight="600" fill="${mu}">° Towards</text>`;
  if(!bins.length)return g+`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="16" fill="${mu}">—</text></svg>`;
  bins.forEach(b=>{const l=lvOf(b.depth);if(l)g+=`<rect x="0" y="${(Y(b.depth)-13).toFixed(1)}" width="${W}" height="26" fill="${CUR_COLORS[l[0]]}" opacity=".15"/>`;});
  const nt=d1>d0?4:0;
  for(let k=0;k<=nt;k++){const d=d0+(d1-d0)*k/(nt||1),y=Y(d);g+=`<line x1="${L}" x2="${W-10}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--line)"/><text x="${L-8}" y="${(y+4).toFixed(1)}" text-anchor="end" font-size="13" fill="${mu}">${Math.round(d)} m</text>`;}
  for(let k=0;k<=4;k++){const x=X(smax*k/4).toFixed(1);g+=`<line x1="${x}" x2="${x}" y1="${T}" y2="${H-B}" stroke="var(--line)"/><text x="${x}" y="${H-B+18}" text-anchor="middle" font-size="13" fill="${mu}">${+(smax*k/4).toFixed(2)}</text>`;}
  g+=`<text x="${(L+XR)/2}" y="${H-6}" text-anchor="middle" font-size="13" font-weight="600" fill="${mu}">kts</text>`;
  if(lim)g+=`<line x1="${X(lim.v).toFixed(1)}" x2="${X(lim.v).toFixed(1)}" y1="${T}" y2="${H-B}" stroke="var(--red)" stroke-dasharray="6 4" stroke-width="1.5"/><text x="${(X(lim.v)-4).toFixed(1)}" y="${T-8}" text-anchor="end" font-size="13" font-weight="600" fill="var(--red)">${esc(lim.label)}</text>`;
  const sp=bins.filter(b=>fin(b.speed_kts));
  if(sp.length>1)g+=`<polyline points="${sp.map(b=>X(b.speed_kts).toFixed(1)+','+Y(b.depth).toFixed(1)).join(' ')}" fill="none" stroke="${mu}" stroke-width="2"/>`;
  sp.forEach(b=>{const l=lvOf(b.depth),c=l?CUR_COLORS[l[0]]:mu,x=X(b.speed_kts).toFixed(1),y=Y(b.depth).toFixed(1);
    g+=`<circle cx="${x}" cy="${y}" r="${l?8:3.5}" fill="${c}"/>`+(l?`<text x="${(+x+13).toFixed(1)}" y="${(+y+4).toFixed(1)}" font-size="13" font-weight="600" fill="${c}">${l[1]}</text>`:'');});
  bins.forEach(b=>{if(!fin(b.dir_deg))return;const l=lvOf(b.depth),c=l?CUR_COLORS[l[0]]:mu,y=Y(b.depth).toFixed(1);
    g+=`<g transform="translate(${AX} ${y}) rotate(${b.dir_deg})"><path d="M0-11L7 9L0 5L-7 9Z" fill="${c}"/></g><text x="${AX+20}" y="${(+y+4).toFixed(1)}" font-size="13" font-weight="${l?700:400}" fill="${l?c:mu}">${Math.round(b.dir_deg)}°</text>`;});
  return g+'</svg>';
}
function renderCurrent(){
  const s=state||{},cur=s.current,lat=cur&&cur.latest,rose=(lat&&lat.rose)||{},hr=(cur&&cur.history)||[];  // no current limit on this tab (owner, T39 round 2)
  const bins=((lat&&lat.bins)||[]).filter(b=>fin(b.depth)).sort((a,b)=>a.depth-b.depth);
  // one ring / axis scale for all 3 levels
  const mx=niceMax(Math.max(0,...bins.map(b=>b.speed_kts).filter(fin),...hr.flatMap(r=>[r[1],r[3],r[5]]).filter(fin)));
  card('c-depth','Speed & Direction By Depth',s,'current',fig(depthProfile(bins,rose,mx,null)),'pn');
  LEVELS.forEach(([k,n,id,hid,hi])=>{
    const r=rose[k],col=CUR_COLORS[k],sp=r&&fin(r.speed)?r.speed:null,c=col,
      dm=r&&fin(r.depth)?Math.round(r.depth)+' m':'—';
    card(id,`${n} · ${dm}`,s,'current',`<div class="row2">${fig(currentPetal(r,mx,col),1.2)}<div class="hero" style="gap:10px;padding:0 8px">`+
      `<div class="hv2" style="color:${c};font-size:clamp(40px,3.4vw,64px)">${fmt(sp,2)}<small>kts</small></div>`+
      `<div class="hl">→ ${r&&fin(r.direction)?fmt(r.direction,0)+'°':'—'} Towards</div><div class="hs">${dm} Below CD</div></div></div>`,'pn');
    card(hid,`${n} · Speed & Direction · Last 30 Records`,s,'current',fig(chart2(hr,[{i:hi,color:col,name:'Speed'},{i:hi+1,color:'var(--muted)',name:'Direction',ax:2,dots:true,dash:'4 4'}],
      {w:740,h:250,unit:'kts',y2:{min:0,max:360,unit:'°'}})),'pn');
  });
}
function renderMotion(){
  const s=state||{},m=s.motion||{},lat=m.latest,cap=m.cap437,ch=(svg,c)=>`<div class="chart${c?' '+c:''}">${svg}</div>`;
  const lm=k=>{const it=s.limits&&s.limits.items.find(i=>i.key===k);return it?it.limit:0;};
  const mr=(l,k,v,u)=>`<div class="row"><span class="lbl">${l}</span><span class="big s-${stat(s,k)}">${val(v,2,u)}</span></div>`;
  const set=!lat||lat.sensor_settled==null?['unknown','Settled —']:lat.sensor_settled?['green','Settled']:['amber','Not Settled'];
  tile('m-now',2,'Tanker Motion',s,'motion',mr('Pitch','PitchLimit',lat&&lat.pitch,'°')+mr('Roll','RollLimit',lat&&lat.roll,'°')+mr('Heave','HeaveLimit',lat&&lat.heave,'m')+
    `<div class="chips"><span class="chip s-${set[0]}">${set[1]}</span>${limChip(s,'PitchLimit','Pitch')}${limChip(s,'RollLimit','Roll')}${limChip(s,'HeaveLimit','Heave')}</div>`);
  tile('m-dials',2,'Clinometers · Heave Tank',s,'motion',`<div class="inst">${motionInst(s,lat,180)}</div>`);
  tile('m-cap',2,'CAP 437 Maxima',s,'motion',cap?`<table class="kv"><tr><td>Roll Max / Min</td><td>${fmt(cap.roll_max,2)} / ${fmt(cap.roll_min,2)} °</td></tr>`+
    `<tr><td>Pitch Max / Min</td><td>${fmt(cap.pitch_max,2)} / ${fmt(cap.pitch_min,2)} °</td></tr><tr><td>Max Heave</td><td>${fmt(cap.max_heave,2)} m</td></tr>`+
    `<tr><td>Entries / Minutes</td><td>${fin(cap.entries)?cap.entries:'—'} / ${fin(cap.minutes)?+cap.minutes.toFixed(1):'—'}</td></tr></table>`:'<div class="sub">CAP 437 —</div>');
  const hr=((m.history)||[]).map(p=>[Date.parse(p.time)/1000,p.pitch,p.roll,p.heave]);
  const bands=(k)=>lm(k)?[[lm(k),Infinity,'var(--red)'],[-Infinity,-lm(k),'var(--red)']]:[];
  tile('m-trend-incl',3,'Pitch / Roll (°) · Previous 60 s · Limit Bands',s,'motion',ch(chart2(hr,[{i:1,color:'var(--accent)',name:'Pitch'},{i:2,color:'var(--s2)',name:'Roll'}],
    {win:60,unit:'°',bands:bands('PitchLimit').concat(bands('RollLimit')),lims:limLines(s,['PitchLimit','RollLimit'])}),'tall'));
  tile('m-trend-heave',3,'Heave (m) · Previous 60 s · Limit Band',s,'motion',ch(chart2(hr,[{i:3,color:'var(--accent)',name:'Heave'}],
    {win:60,unit:'m',bands:bands('HeaveLimit'),lims:limLines(s,['HeaveLimit'])}),'tall'));
  const st=m.statistics||{},w=st.window,lmn=st.last_minute,cell=(x,k)=>x?['min','avg','max'].map(f=>`<td>${fmt(x[k+'_'+f],2)}</td>`).join(''):'<td>—</td><td>—</td><td>—</td>';
  tile('m-stats',6,'Window / Last-Minute Statistics',s,'motion',`<table class="kv"><tr><th></th><th colspan="3">Window${w?' ('+esc(w.count)+')':''}</th><th colspan="3">Last Minute${lmn?' ('+esc(lmn.count)+')':''}</th></tr>`+
    `<tr><th></th>${'<th>Min</th><th>Avg</th><th>Max</th>'.repeat(2)}</tr>`+
    [['Pitch °','pitch'],['Roll °','roll'],['Heave m','heave']].map(([l,k])=>`<tr><td>${l}</td>${cell(w,k)}${cell(lmn,k)}</tr>`).join('')+'</table>');
}
function renderAll(){renderOverview();if(tab==='weather')renderWeather();if(tab==='waves')renderWaves();if(tab==='current')renderCurrent();if(tab==='motion')renderMotion();}
function renderHealth(s){
  document.getElementById('health').innerHTML=Object.keys(SRC).map(k=>{
    const stale=!s.stale||s.stale[k],age=SRC[k][1](s);
    return `<span class="chip${stale?' stale':''}">${SRC[k][0]}: ${stale?(fin(age)?'Stale · '+Math.round(age)+' s':'No Data'):'Live · '+Math.round(age)+' s'}</span>`;}).join('');
}
function renderOverview(){
  const s=state||{};
  const name=s.location_name||'MetRTGen2',flags=Object.values(s.stale||{});
  document.getElementById('title').textContent='MetOcean Overview · '+name;
  document.getElementById('sources-chip').textContent=`${flags.filter(x=>!x).length}/${flags.length||Object.keys(SRC).length} sources live`;
  renderLimits(s);renderPanels(s);renderHealth(s);
}
async function poll(){
  try{
    const r=await fetch('/api/modern',{cache:'no-store'});
    if(!r.ok)throw new Error('HTTP '+r.status);
    state=await r.json();
  }catch(e){state=null;}
  renderAll();
}
async function pollHist24(){
  if(tab!=='weather'&&tab!=='overview')return;
  try{
    const r=await fetch('/api/history/24h',{cache:'no-store'});
    if(!r.ok)throw new Error('HTTP '+r.status);
    hist24=await r.json();
  }catch(e){hist24=null;}
  renderAll();
}
let saved=null;try{saved=localStorage.getItem('theme');}catch(e){}
setTheme(saved==='dark'?'dark':'light');
document.getElementById('theme-toggle').onclick=()=>setTheme(document.documentElement.dataset.theme==='light'?'dark':'light');
document.querySelectorAll('nav button').forEach(b=>{b.onclick=()=>{location.hash=b.dataset.tab;};});
window.addEventListener('hashchange',setTab);
setTab();tick();poll();
setInterval(tick,1000);setInterval(poll,1000);setInterval(pollHist24,10000);
</script>
</body>
</html>
"""

MODERN_HTML = _TEMPLATE.replace("/*WIDGETS*/", _widgets_js())

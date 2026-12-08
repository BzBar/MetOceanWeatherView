"""Stdlib-only read-only web dashboard: one HTML page plus /api/state (SPEC 6.B)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Optional

from config import OperationalLimits
from motion_view import motion_view
from operational_limits import evaluate
from shared_model import SharedInputModel
from wave_tide import (CURRENT_PARAMETER_DEFINITIONS, TIDE_PARAMETER_DEFINITIONS,
                       WAVE_PARAMETER_DEFINITIONS, WaveTideRecord, derive_current_vector,
                       display_unit)

DEFAULT_FRESHNESS_SECONDS = 60.0

# Single-file page (SPEC 6.B §2, §5, §6); raw string, never .format()ed.
WEB_DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MetRTGen2 | Meteorology</title>
<style>
:root{color-scheme:light;--bg:#EDEDEE;--panel:#FFFFFF;--line:#DBDCDD;--text:#0B2D71;--muted:#6B6D6F;--accent:#0B2D71;--chevron-red:#E21836;--stale:#FAAB18;--ok:#769231;--bad:#E21836;--speed:#0066B2;--gust:#E21836}
*{box-sizing:border-box}
body{margin:0;font:15px/1.4 "Segoe UI",sans-serif;color:var(--text);background:linear-gradient(145deg,#EDEDEE,#EDEDEE 60%,#EDEDEE);min-height:100vh}
header{background:#0B2D71;color:#FFFFFF;padding:22px clamp(18px,5vw,64px) 14px;border-bottom:4px solid #E21836}
.eyebrow{color:#009DD9;font-size:12px;font-weight:700;letter-spacing:.14em}
h1{margin:4px 0 0;font-size:clamp(25px,4vw,38px);letter-spacing:.02em}
nav{display:flex;gap:8px;padding:0 clamp(18px,5vw,64px);border-bottom:1px solid var(--line);background:var(--panel)}
nav button{padding:12px 16px;border:0;border-bottom:2px solid transparent;background:none;color:var(--muted);font:inherit;cursor:pointer}
nav button.active{color:var(--accent);font-weight:700;border-bottom-color:var(--chevron-red)}
main{max-width:1500px;margin:auto;padding:clamp(14px,3vw,32px) clamp(14px,4vw,48px)}
[hidden]{display:none!important}
h2,h3{margin:0 0 8px}
.status{display:flex;flex-wrap:wrap;gap:18px;align-items:center;margin-bottom:14px;color:var(--muted)}
.status strong{color:var(--text)}
.dot{color:var(--ok)}
.dot.bad{color:var(--bad)}
.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:12px}
.panel h2{font-size:14px;letter-spacing:.08em}
.panels .panel{background:rgba(255,255,255,.95);border:1px solid var(--line);border-radius:10px;padding:16px;text-align:center}
.panels .panel h2{font-size:16px;letter-spacing:.08em;margin:0}
.panels svg{display:block;width:100%;max-width:240px;margin:8px auto}
.sub{color:var(--muted);font-size:12px}
.readout{font-size:26px;font-weight:700}
.pair{display:flex;justify-content:center;gap:18px;font-size:20px;font-weight:700}
.speed{color:var(--speed)}
.gust{color:var(--gust)}
.stale{color:var(--stale)!important}
.caption{font-size:12px;color:var(--muted)}
.label{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.1em;color:var(--muted)}
.scales{display:flex;justify-content:center;gap:12px}
.scales>div{flex:1}
.scales svg{max-width:150px}
.scales #thermo svg,.scales #humid svg{max-width:110px}
.summary{margin-top:14px;background:rgba(255,255,255,.95);border:1px solid var(--line);border-radius:10px;padding:14px}
.summary-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;margin-bottom:10px}
.summary-head h3{margin:0;font-size:16px}
.leds{display:flex;flex-wrap:wrap;align-items:center;gap:16px;font-size:13px;color:var(--muted)}
.led{display:inline-block;width:12px;height:12px;border-radius:50%;background:#DBDCDD;margin-right:6px;vertical-align:middle}
.led.on{background:#76B82A;box-shadow:0 0 6px #76B82A}
.led.off{background:var(--bad)}
#motion .led{background:#BFC2C6}
#motion .led.on{background:#76B82A;box-shadow:0 0 6px #76B82A}
#motion .led.off{background:var(--bad)}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse}
th{background:#0B2D71;color:#FFFFFF;padding:8px;font-size:12px;letter-spacing:.06em}
td{padding:8px;text-align:center;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
.summary table{min-width:760px}
.message{margin-top:12px;color:var(--muted)}
.error{color:var(--bad)}
.card{background:rgba(255,255,255,.92);border:1px solid var(--line);border-radius:6px;padding:16px;min-height:110px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.kpis.primary{grid-template-columns:repeat(2,minmax(0,1fr))}
.value{font-size:clamp(24px,3.3vw,38px);font-weight:700}
.kpis.primary .value{font-size:clamp(34px,4vw,50px)}
.kpis.secondary .value{font-size:17px}
.unit{font-size:14px;margin-left:5px;color:var(--muted);font-weight:400}
.kpis.secondary .unit{font-size:11px}
.wt-panel{background:rgba(255,255,255,.95);border:1px solid var(--line);border-radius:10px;padding:16px;margin-bottom:14px}
.wave-layout{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.rose svg{display:block;width:100%;max-width:340px;margin:auto}
.rose-bar{height:18px;margin:6px 0;border-radius:3px;color:#FFFFFF;font-size:12px;padding-left:6px}
.rose-bar.hs{background:#009DD9}
.rose-bar.hmax{background:#FAAB18}
.current-row{display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--line)}
.trend-row{display:grid;grid-template-columns:minmax(120px,190px) 1fr;align-items:center;gap:8px}
.tide-layout{display:grid;grid-template-columns:minmax(280px,2fr) minmax(0,5fr);gap:14px}
.tide-gauges{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;text-align:center}
.tide-gauges svg{display:block;width:100%;max-width:280px;margin:auto}
#tide-temp svg{max-width:120px}
.tide-table td:nth-child(2){text-align:right;font-weight:700;font-variant-numeric:tabular-nums}
.tide-table td:nth-child(3){text-align:left;color:var(--muted)}
.cur-layout{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(0,1fr) minmax(0,1.1fr) minmax(0,1.2fr);gap:12px}
.cur-layout svg{display:block;width:100%}
.mo-layout{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,4fr);gap:12px}
.mo-col{display:grid;gap:12px;align-content:start}
.mo-stats,.mo-dials{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.mo-col svg{display:block;width:100%;margin:auto}
#motion-tank svg{max-width:220px}
#motion th{background:#F3F4F6;color:var(--text)}
.mo-read{font-size:30px;font-weight:700;font-variant-numeric:tabular-nums}
.mo-name{font-size:16px;font-weight:600}
.mo-cap td{font-size:18px;font-weight:600}
@media (max-width:1180px){.cur-layout{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:980px){.tide-layout,.mo-layout{grid-template-columns:1fr}}
@media (max-width:820px){.wave-layout{grid-template-columns:1fr}}
@media (max-width:700px){.cur-layout{grid-template-columns:1fr}}
@media (max-width:560px){header{padding-top:18px}main{padding:16px 12px}nav{padding:0 12px}nav button{padding:10px 11px}.card{padding:12px;min-height:96px}.kpis.primary{grid-template-columns:1fr}}
</style>
</head>
<body>
<header><div class="eyebrow">METRTGEN2 / LOCAL READ-ONLY VIEW</div><h1>Meteorology</h1></header>
<nav><button class="active" data-page="meteorology">Meteorology</button><button data-page="wave">Wave</button><button data-page="tide">Tide</button><button data-page="current">Current</button><button data-page="motion">Motion</button></nav>
<main id="meteorology" class="page">
<div class="status"><span id="connection"><span class="dot bad">●</span> N/A</span><span>Age: <strong id="age">N/A</strong></span><span>Updated: <strong id="updated">N/A</strong></span></div>
<section class="panels">
<article class="panel"><h2>ANEMOMETER 1</h2><div class="sub">Starboard</div><div id="compass1"></div><div class="readout" id="direction1">--</div><div class="caption">Wind Direction (from)</div><div id="dial1"></div><div class="pair"><span class="speed" id="wind1">Speed -- kts</span><span class="gust" id="gust1">Gust -- kts</span></div></article>
<article class="panel"><h2>ANEMOMETER 2</h2><div class="sub">Port</div><div id="compass2"></div><div class="readout" id="direction2">--</div><div class="caption">Wind Direction (from)</div><div id="dial2"></div><div class="pair"><span class="speed" id="wind2">Speed -- kts</span><span class="gust" id="gust2">Gust -- kts</span></div></article>
<article class="panel"><h2>WEATHER STATION</h2><div class="sub">Pressure / Temperature / Humidity</div><div id="baro"></div><div class="readout" id="pressure">--</div><div class="caption">Barometric Pressure</div><div class="scales"><div><div id="thermo"></div><div class="readout" id="temperature">--</div></div><div><div id="humid"></div><div class="readout" id="humidity">--</div></div></div></article>
</section>
<section class="summary">
<div class="summary-head"><h3 id="summary-title">Rolling Summary: waiting for data</h3><div class="leds"><span><span class="led" id="led-timeout"></span>Port Timeout</span><span><span class="led"></span>Logging: N/A</span></div></div>
<div class="table-wrap"><table><thead><tr><th>AVG TEMP<br>°C</th><th>AVG PRESSURE<br>hPa</th><th>AVG HUMIDITY<br>%</th><th>RAINFALL<br>(cum)</th><th>AVG WIND<br>SPEED 1</th><th>AVG WIND<br>DIR 1</th><th>WIND<br>GUST 1</th><th>AVG WIND<br>SPEED 2</th><th>AVG WIND<br>DIR 2</th><th>WIND<br>GUST 2</th></tr></thead><tbody><tr id="summary-row"><td colspan="10">--</td></tr></tbody></table></div>
</section>
<div id="notice" class="message">Waiting for SharedInputModel...</div>
</main>
<main id="wave" class="page" hidden>
<div class="status"><span id="wave-status">Wave source: N/A</span><span>Age: <strong id="wave-age">N/A</strong></span><span>Updated: <strong id="wave-updated">N/A</strong></span></div>
<section class="wt-panel"><h2>SEA STATE</h2><div class="sub" id="sea-state">No wave record available</div><div class="kpis primary"><div class="card"><div class="label">Significant Wave Height (Hs)</div><div class="value" id="wave-hs">N/A</div></div><div class="card"><div class="label">Maximum Wave Height (Hmax)</div><div class="value" id="wave-hmax">N/A</div></div></div></section>
<div class="wave-layout">
<section class="wt-panel"><h2>WAVE HEIGHT AND DIRECTION (FROM)</h2><div class="rose" id="wave-rose"></div><div class="caption" id="wave-rose-note"></div></section>
<section class="wt-panel"><h2>CURRENT SPEED AND DIRECTION (TOWARDS)</h2><div class="rose" id="current-rose"></div><div class="caption" id="current-rose-note"></div><div id="current-parameters" class="current-rows"></div></section>
</div>
<section class="wt-panel"><h2>WAVE PARAMETERS</h2><div id="wave-parameters" class="kpis secondary"></div></section>
<section class="wt-panel"><h2>WAVE TRENDS</h2><div id="wave-trends"></div></section>
</main>
<main id="tide" class="page" hidden>
<div class="status"><span id="tide-status">Tide source: N/A</span><span>Age: <strong id="tide-age">N/A</strong></span><span>Updated: <strong id="tide-updated">N/A</strong></span></div>
<div class="tide-layout">
<section class="wt-panel"><h2 id="tide-title">TIDE DATA</h2><table class="tide-table"><thead><tr><th>Parameter</th><th>Value</th><th>Unit</th></tr></thead><tbody id="tide-rows"></tbody></table></section>
<section class="wt-panel tide-gauges"><div><h2>WATER LEVEL / CHART DATUM</h2><div id="tide-level"></div></div><div><h2>TEMPERATURE</h2><div id="tide-temp"></div><div class="readout" id="tide-temp-value">--</div></div><div><h2>CONDUCTIVITY</h2><div id="tide-cond"></div><div class="readout" id="tide-cond-value">--</div></div></section>
</div>
</main>
<main id="current" class="page" hidden>
<div class="status"><span id="current-status">Current source: N/A</span><span>Age: <strong id="current-age">N/A</strong></span><span>Updated: <strong id="current-updated">N/A</strong></span><span>Water Temperature: <strong id="current-temp">N/A</strong></span></div>
<div id="current-error" class="message error"></div>
<div class="cur-layout">
<section class="panel"><h2>SPEED AND DIRECTION HISTORY</h2><div id="current-trends"></div></section>
<section class="panel"><h2>CURRENT (TOWARDS)</h2><div id="current-roses"></div></section>
<section class="panel"><h2>CURRENT PROFILE</h2><table><thead><tr><th>Water Depth</th><th>Current Speed</th><th>Current Dir (to)</th></tr></thead><tbody id="current-rows"><tr><td colspan="3">--</td></tr></tbody></table><div id="current-footer" class="sub">Current Profile: no record</div></section>
<section class="panel"><h2>DEPTH PROFILE</h2><div id="current-profile"></div></section>
</div>
</main>
<main id="motion" class="page" hidden>
<div class="status"><span id="motion-status">Motion source: N/A</span><span>Age: <strong id="motion-age">N/A</strong></span><span>Updated: <strong id="motion-updated">N/A</strong></span></div>
<div id="motion-error" class="message error"></div>
<div class="mo-layout">
<div class="mo-col">
<section class="panel"><h2>PITCH AND ROLL</h2><div id="motion-trend-incl"></div></section>
<section class="panel"><h2>HEAVE</h2><div class="leds"><span><span class="led" id="motion-settled-led"></span>Sensor Settled: <strong id="motion-settled">N/A</strong></span></div><div id="motion-trend-heave"></div></section>
<div class="mo-stats">
<section class="panel"><h2>CURRENT WINDOW</h2><table><thead><tr><th></th><th>AVG</th><th>MIN</th><th>MAX</th></tr></thead><tbody id="motion-window-rows"></tbody></table></section>
<section class="panel"><h2>LAST MINUTE SUMMARY</h2><table><thead><tr><th></th><th>AVG</th><th>MIN</th><th>MAX</th></tr></thead><tbody id="motion-last-rows"></tbody></table></section>
</div>
</div>
<div class="mo-col">
<section class="panel"><h2>INCLINATION</h2><div class="mo-dials"><div><div class="mo-name">Pitch</div><div class="mo-read" id="motion-pitch">N/A</div><div id="motion-dial-pitch"></div></div><div><div class="mo-name">Roll</div><div class="mo-read" id="motion-roll">N/A</div><div id="motion-dial-roll"></div></div></div></section>
<section class="panel"><h2>HEAVE AT SENSOR</h2><div id="motion-tank"></div><div class="mo-name">Heave (at sensor)</div><div class="mo-read" id="motion-heave">N/A</div><div class="leds"><span><span class="led" id="motion-logging-led"></span>Logging Enabled: <strong id="motion-logging">N/A</strong></span></div></section>
<section class="panel"><h2 id="motion-cap437">CAP 437: N/A</h2><table class="mo-cap"><thead><tr><th>ROLL PORT</th><th>ROLL STBD</th><th>PITCH UP</th><th>PITCH DOWN</th><th>HEAVE</th></tr></thead><tbody id="motion-cap437-rows"></tbody></table></section>
</div>
</div>
</main>
<script>
const history=[];
const RAMP=[[0,[118,146,49]],[0.3,[118,146,49]],[0.5,[250,171,24]],[0.67,[229,96,31]],[0.83,[226,24,54]],[1,[226,24,54]]];
function text(id, html){const el=document.getElementById(id);if(el)el.innerHTML=html;}
function mark(id, cls){const el=document.getElementById(id);if(el)el.className=cls;}
function fmt(n,d=1){return n===null||n===undefined?'--':Number(n).toFixed(d);}
function escapeHtml(value){return String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);}
function setPage(name){
  document.querySelectorAll('.page').forEach(p=>{p.hidden=p.id!==name;});
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.page===name));
}
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>setPage(b.dataset.page)));
function clamp(v,lo,hi){return Math.min(Math.max(v,lo),hi);}
function pt(cx,cy,r,deg){const rad=(deg-90)*Math.PI/180;return [cx+r*Math.cos(rad),cy+r*Math.sin(rad)];}
function p2(p){return p[0].toFixed(1)+','+p[1].toFixed(1);}
function line(a,b,color,width){return `<line x1="${a[0].toFixed(1)}" y1="${a[1].toFixed(1)}" x2="${b[0].toFixed(1)}" y2="${b[1].toFixed(1)}" stroke="${color}" stroke-width="${width}"/>`;}
function label(p,txt,size,color,bold){return `<text x="${p[0].toFixed(1)}" y="${p[1].toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="${size}"${bold?' font-weight="bold"':''} fill="${color}">${txt}</text>`;}
function face(cx,cy,r){
  return `<defs><radialGradient id="f${r}"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#FFFFFF"/></radialGradient></defs>`+
    `<circle cx="${cx}" cy="${cy}" r="${r}" fill="url(#f${r})" stroke="#8C8F93" stroke-width="2"/>`;
}
function needle(cx,cy,deg,len,width,color,tail){
  const pts=[pt(cx,cy,len,deg),pt(cx,cy,width,deg+90),pt(cx,cy,tail,deg+180),pt(cx,cy,width,deg-90)];
  return `<polygon points="${pts.map(p2).join(' ')}" fill="${color}"/>`;
}
function compass(dir,fresh){
  const c=150,r=135;
  let s='<svg viewBox="0 0 300 300">'+face(c,c,r);
  for(let a=0;a<360;a+=5){
    const major=a%45===0,len=major?12:a%15===0?7:3;
    s+=line(pt(c,c,r,a),pt(c,c,r-len,a),major?'#0B2D71':'#6B6D6F',major?2:1);
  }
  ['N','NE','E','SE','S','SW','W','NW'].forEach((l,i)=>{s+=label(pt(c,c,r-28,i*45),l,14,l==='N'?'#E21836':'#0B2D71',true);});
  s+='<path d="M150 108 C173 128 173 192 166 192 L134 192 C127 192 127 128 150 108 Z" fill="rgba(0,102,178,.10)" stroke="#8C8F93"/>';
  if(Number.isFinite(dir))s+=needle(c,c,dir,r-30,5,fresh?'#769231':'#FAAB18',74);
  return s+`<circle cx="${c}" cy="${c}" r="7" fill="#6B6D6F"/></svg>`;
}
function ramp(t){
  for(let i=1;i<RAMP.length;i++){
    const [t0,c0]=RAMP[i-1],[t1,c1]=RAMP[i];
    if(t<=t1){const k=t1===t0?0:(t-t0)/(t1-t0);return `rgb(${c0.map((v,j)=>Math.round(v+(c1[j]-v)*k)).join(',')})`;}
  }
  return 'rgb(226,24,54)';
}
function speedDial(speed,gust,fresh,max=30){
  const c=150,r=120,angle=v=>-120+240*clamp(v/max,0,1);
  let s='<svg viewBox="0 0 300 235">';
  for(let i=0;i<60;i++){
    const a=pt(c,c,r,-120+4*i),b=pt(c,c,r,-116+4*i);
    s+=`<path d="M${p2(a)} A${r} ${r} 0 0 1 ${p2(b)}" fill="none" stroke="${ramp((i+0.5)/60)}" stroke-width="9"/>`;
  }
  for(let v=0;v<=max;v+=5){
    s+=line(pt(c,c,r-10,angle(v)),pt(c,c,r-20,angle(v)),'#0B2D71',2);
    s+=label(pt(c,c,r-34,angle(v)),v,12,'#6B6D6F',false);
  }
  s+=label([150,188],'kts',12,'#6B6D6F',false);
  if(Number.isFinite(gust))s+=needle(c,c,angle(gust),r-14,3,fresh?'#E21836':'#FAAB18',0);
  if(Number.isFinite(speed))s+=needle(c,c,angle(speed),r-14,4,fresh?'#0066B2':'#FAAB18',0);
  return s+`<circle cx="${c}" cy="${c}" r="6" fill="#6B6D6F"/></svg>`;
}
function baroDial(p,fresh,min=900,max=1040){
  const c=150,r=130,angle=v=>-135+270*clamp((v-min)/(max-min),0,1);
  let s='<svg viewBox="0 0 300 300">'+face(c,c,r);
  for(let v=min;v<=max;v+=2){
    const major=v%10===0;
    s+=line(pt(c,c,r-4,angle(v)),pt(c,c,major?r-15:r-9,angle(v)),major?'#0B2D71':'#6B6D6F',major?2:1);
    if(v%20===0)s+=label(pt(c,c,r-32,angle(v)),v,12,'#0B2D71',false);
  }
  if(Number.isFinite(p))s+=needle(c,c,angle(p),r-20,4,fresh?'#E5601F':'#FAAB18',14);
  return s+`<circle cx="${c}" cy="${c}" r="7" fill="#6B6D6F"/></svg>`;
}
function vscale(value,min,max,step,top,bottom,bulb){
  const yTop=25,yBot=bulb?215:245,id='g'+top.slice(1)+bottom.slice(1);
  const y=v=>yBot-(clamp(v,min,max)-min)/(max-min)*(yBot-yTop);
  let s=`<svg viewBox="0 0 150 ${bulb?270:265}"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${top}"/><stop offset="1" stop-color="${bottom}"/></linearGradient></defs>`;
  s+=`<rect x="65" y="10" width="20" height="${bulb?225:250}" rx="10" fill="#FFFFFF" stroke="#8C8F93" stroke-width="2"/>`;
  if(bulb)s+='<circle cx="75" cy="245" r="20" fill="#FFFFFF" stroke="#8C8F93" stroke-width="2"/>';
  for(let v=min;v<=max;v+=step){
    s+=line([54,y(v)],[62,y(v)],'#6B6D6F',1);
    s+=`<text x="50" y="${y(v).toFixed(1)}" text-anchor="end" dominant-baseline="central" font-size="11" fill="#6B6D6F">${v}</text>`;
  }
  if(Number.isFinite(value)){
    const yv=y(value),end=bulb?245:yBot;
    s+=`<rect x="70" y="${yv.toFixed(1)}" width="10" height="${(end-yv).toFixed(1)}" rx="5" fill="url(#${id})"/>`;
  }
  if(bulb)s+=`<circle cx="75" cy="245" r="15" fill="${bottom}"/>`;
  return s+'</svg>';
}
function render(state){
  const w=state.weather||{};
  const fresh=state.data_age_seconds!==null&&state.data_age_seconds<=10;
  const stale=fresh?'':' stale';
  text('connection',`<span class="dot${state.connection_status==='connected'?'':' bad'}">●</span> ${escapeHtml(state.connection_status)}`);
  text('age',state.data_age_seconds===null?'N/A':`${Math.floor(state.data_age_seconds)} s`);
  text('updated',state.last_update_time||'N/A');
  [1,2].forEach(i=>{
    const dir=w['wind_direction_'+i],speed=w['wind_speed_'+i],gust=w['wind_gust_'+i];
    text('compass'+i,compass(dir,fresh));
    text('direction'+i,Number.isFinite(dir)?fmt(dir,0)+'°':'--');
    text('dial'+i,speedDial(speed,gust,fresh));
    text('wind'+i,'Speed '+fmt(speed)+' kts');
    text('gust'+i,'Gust '+fmt(gust)+' kts');
    mark('direction'+i,'readout'+stale);
    mark('wind'+i,'speed'+stale);
    mark('gust'+i,'gust'+stale);
  });
  text('baro',baroDial(w.pressure,fresh));
  text('pressure',w.pressure==null?'--':fmt(w.pressure)+' hPa');
  text('thermo',vscale(w.temperature,0,50,10,'#E5601F','#E21836',true));
  text('temperature',w.temperature==null?'--':fmt(w.temperature)+' °C');
  text('humid',vscale(w.humidity,0,100,20,'#009DD9','#0066B2',false));
  text('humidity',w.humidity==null?'--':fmt(w.humidity)+' %');
  ['pressure','temperature','humidity'].forEach(id=>mark(id,'readout'+stale));
  document.getElementById('led-timeout').style.background=fresh?'#DBDCDD':'#E21836';
  text('notice',state.weather?'Live values are read from the shared acquisition snapshot.':'No valid weather snapshot is available.');
}
function finite(values){return values.filter(Number.isFinite);}
function mean(values){const v=finite(values);return v.length?v.reduce((a,b)=>a+b,0)/v.length:null;}
function maxOf(values){const v=finite(values);return v.length?Math.max(...v):null;}
function dirMean(values){
  const v=finite(values);
  if(!v.length)return null;
  const sin=v.reduce((a,d)=>a+Math.sin(d*Math.PI/180),0),cos=v.reduce((a,d)=>a+Math.cos(d*Math.PI/180),0);
  return (Math.atan2(sin,cos)*180/Math.PI+360)%360;
}
function summarize(weather){
  if(!weather)return;
  const last=history[history.length-1];
  if(!last||last.observed_time!==weather.observed_time){history.push(weather);if(history.length>360)history.shift();}
  const col=key=>history.map(h=>h[key]);
  const cells=[mean(col('temperature')),mean(col('pressure')),mean(col('humidity')),weather.rainfall,
    mean(col('wind_speed_1')),dirMean(col('wind_direction_1')),maxOf(col('wind_gust_1')),
    mean(col('wind_speed_2')),dirMean(col('wind_direction_2')),maxOf(col('wind_gust_2'))];
  text('summary-row',cells.map(v=>`<td>${fmt(v)}</td>`).join(''));
  text('summary-title',`Rolling Summary (${history.length} samples) at ${weather.observed_time}`);
}
function field(record,name){
  if(!record)return undefined;
  const key=String(name).toLowerCase();
  return (record.fields||[]).find(f=>String(f.name).toLowerCase()===key);
}
function parameterField(record,def){
  for(const alias of def.aliases){const f=field(record,alias);if(f)return f;}
  return undefined;
}
function renderField(item){
  if(!item)return 'N/A';
  const v=Number(item.value).toFixed(3).replace(/0+$/,'').replace(/\.$/,'');
  return `${v}<span class="unit">${escapeHtml(item.display_unit||'unit not established')}</span>`;
}
function niceCeil(raw){
  if(!(raw>0))return 1;
  const magnitude=Math.pow(10,Math.floor(Math.log10(raw)));
  return [1,2,2.5,5,10].map(m=>m*magnitude).find(v=>v>=raw);
}
function renderRose(id,series,names,colors,emptyText,mode){
  const note=id+'-note',directed=series.filter(r=>Number.isFinite(r[0]));
  if(!directed.length){
    const last=series[series.length-1],values=last?last.slice(1):[],maxValue=Math.max(...finite(values));
    if(finite(values).length){
      text(id,values.map((v,i)=>Number.isFinite(v)?`<div class="rose-bar ${['hs','hmax'][i]}" style="width:${Math.max(3,v/maxValue*100)}%">${escapeHtml(names[i])} ${v.toFixed(3)}</div>`:'').join('')+'<div class="message">No wave direction from source</div>');
      text(note,'Height values available; directional field unavailable');
    }else{
      text(id,`<div class="message">${emptyText}</div>`);
      text(note,emptyText);
    }
    return;
  }
  const max=niceCeil(Math.max(0,...directed.flatMap(r=>finite(r.slice(1))))),latest=directed[directed.length-1],dir=latest[0];
  const c=170,r=118;
  let s=`<svg viewBox="0 0 340 340"><circle cx="${c}" cy="${c}" r="${r}" fill="#FFFFFF"/>`;
  for(let a=0;a<360;a+=45)s+=line([c,c],pt(c,c,r,a),'#DBDCDD',1);
  [0.33,0.66,1].forEach(k=>{
    s+=`<circle cx="${c}" cy="${c}" r="${(r*k).toFixed(1)}" fill="none" stroke="#8C8F93"/>`;
    s+=`<text x="${c+4}" y="${(c-r*k+12).toFixed(1)}" font-size="11" fill="#6B6D6F">${(max*k).toFixed(2)}</text>`;
  });
  ['N','NE','E','SE','S','SW','W','NW'].forEach((l,i)=>{s+=label(pt(c,c,r+16,i*45),l,13,l==='N'?'#E21836':'#0B2D71',true);});
  // Draw the largest value first so smaller wedges stay visible on top.
  latest.slice(1).map((v,i)=>[v,i]).filter(e=>Number.isFinite(e[0])).sort((a,b)=>b[0]-a[0]).forEach(([v,i])=>{
    const len=r*v/max;
    if(mode==='wave'){
      const pts=[[c,c]];
      for(let k=0;k<=5;k++)pts.push(pt(c,c,len,dir-5+2*k));
      s+=`<polygon points="${pts.map(p2).join(' ')}" fill="${colors[i]}" fill-opacity=".76"/>`;
    }else{
      const tip=pt(c,c,len,dir),size=Math.min(15,Math.max(8,len*.22));
      s+=`<line x1="${c}" y1="${c}" x2="${tip[0].toFixed(1)}" y2="${tip[1].toFixed(1)}" stroke="${colors[i]}" stroke-width="4" stroke-linecap="round"/>`;
      s+=`<polygon points="${[tip,pt(tip[0],tip[1],size,dir+150),pt(tip[0],tip[1],size,dir-150)].map(p2).join(' ')}" fill="${colors[i]}"/>`;
    }
  });
  s+=`<text x="8" y="18" font-size="12" font-weight="bold" fill="#0B2D71">${mode==='wave'?'From':'Towards'} ${dir.toFixed(1)}°</text>`;
  names.forEach((n,i)=>{
    const v=latest[i+1];
    s+=`<rect x="8" y="${28+i*16}" width="10" height="10" fill="${colors[i]}"/><text x="22" y="${37+i*16}" font-size="11" fill="#0B2D71">${escapeHtml(n)} ${Number.isFinite(v)?v.toFixed(3):'N/A'}</text>`;
  });
  s+=`<text x="8" y="332" font-size="11" fill="#6B6D6F">Ring scale 0 - ${max}</text></svg>`;
  text(id,s);
  text(note,`Latest sample of ${directed.length}; ring scale from ${names.join(' / ')} history`);
}
function drawTrend(records,def,color){
  const points=records.map(r=>{const f=parameterField(r,def);return [Date.parse(r.received_at),f?f.value:null,f?f.display_unit:null];}).filter(p=>Number.isFinite(p[0])&&Number.isFinite(p[1]));
  if(points.length<2)return '<span class="message">Waiting for samples</span>';
  const el=document.getElementById('wave-trends'),W=Math.max(360,(el?el.clientWidth-210:0)||800-210),H=120,L=58,R=W-10,T=8,B=92;
  const ts=points.map(p=>p[0]),vs=points.map(p=>p[1]);
  const t0=Math.min(...ts),t1=Math.max(...ts),lo=Math.min(...vs),hi=Math.max(...vs);
  const x=t=>L+(t-t0)/((t1-t0)||1)*(R-L),y=v=>B-(v-lo)/((hi-lo)||1)*(B-T);
  let s=`<svg viewBox="0 0 ${W} ${H}" width="100%">`;
  [lo,(lo+hi)/2,hi].forEach(v=>{
    s+=`<line x1="${L}" y1="${y(v).toFixed(1)}" x2="${R}" y2="${y(v).toFixed(1)}" stroke="#DBDCDD" stroke-dasharray="3 3"/>`;
    s+=`<text x="${L-4}" y="${y(v).toFixed(1)}" text-anchor="end" dominant-baseline="central" font-size="10" fill="#6B6D6F">${v.toFixed(2)}</text>`;
  });
  [0,.5,1].forEach(k=>{
    const t=t0+(t1-t0)*k;
    s+=`<text x="${x(t).toFixed(1)}" y="${B+18}" text-anchor="${['start','middle','end'][k*2]}" font-size="10" fill="#6B6D6F">${new Date(t).toISOString().slice(11,19)}</text>`;
  });
  s+=`<text x="4" y="${T+10}" font-size="10" fill="#6B6D6F">${escapeHtml(points[points.length-1][2]||'')}</text>`;
  s+=`<polyline points="${points.map(p=>x(p[0]).toFixed(1)+','+y(p[1]).toFixed(1)).join(' ')}" fill="none" stroke="${color}" stroke-width="2"/>`;
  return s+'</svg>';
}
function waterLevelGauge(depth,sensorDepth,fresh){
  const surface=Number.isFinite(sensorDepth)&&Number.isFinite(depth)?sensorDepth-depth:NaN,marks=finite([-5,15,surface,sensorDepth]);
  const top=Math.floor((Math.min(...marks)-1)/5)*5,bottom=Math.ceil((Math.max(...marks)+1)/5)*5;
  const X=70,Wd=30,Y0=10,Ht=250,y=v=>Y0+(v-top)/(bottom-top)*Ht;
  let s='<svg viewBox="0 0 300 300"><defs><linearGradient id="tideWater" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#009DD9"/><stop offset="1" stop-color="#0B2D71"/></linearGradient></defs>';
  s+=`<rect x="${X}" y="${Y0}" width="${Wd}" height="${Ht}" rx="8" fill="#FFFFFF" stroke="#8C8F93" stroke-width="2"/>`;
  if(Number.isFinite(surface)){
    const ys=y(surface);
    s+=`<rect x="${X}" y="${ys.toFixed(1)}" width="${Wd}" height="${(Y0+Ht-ys).toFixed(1)}" rx="8" fill="url(#tideWater)"/>`;
    s+=line([X-6,ys],[X+Wd+6,ys],'#0066B2',2);
    s+=`<text x="${X+Wd+10}" y="${ys.toFixed(1)}" dominant-baseline="central" font-size="11" fill="#0066B2">Surface ${Math.abs(surface).toFixed(2)} m ${surface<0?'above':'below'} CD</text>`;
  }
  for(let v=top;v<=bottom;v++){
    const major=v%5===0;
    s+=line([X-(major?10:5),y(v)],[X,y(v)],'#6B6D6F',1);
    if(major)s+=`<text x="${X-13}" y="${y(v).toFixed(1)}" text-anchor="end" dominant-baseline="central" font-size="11" fill="#6B6D6F">${v}</text>`;
  }
  s+=`<line x1="${X-10}" y1="${y(0).toFixed(1)}" x2="${X+Wd+10}" y2="${y(0).toFixed(1)}" stroke="#FAAB18" stroke-width="2" stroke-dasharray="5 4"/>`;
  s+=`<text x="${X+Wd+14}" y="${(y(0)+14).toFixed(1)}" font-size="11" font-weight="bold" fill="#FAAB18">Chart Datum</text>`;
  if(Number.isFinite(sensorDepth)){
    const yd=y(sensorDepth);
    s+=`<rect x="${X+3}" y="${(yd-7).toFixed(1)}" width="${Wd-6}" height="14" rx="7" fill="#003653"/><circle cx="${X+Wd/2}" cy="${yd.toFixed(1)}" r="4" fill="${fresh?'#769231':'#FAAB18'}"/>`;
    s+=`<text x="${X+Wd+10}" y="${yd.toFixed(1)}" dominant-baseline="central" font-size="11" fill="#003653">Sensor ${sensorDepth.toFixed(1)} m below CD</text>`;
  }
  s+=`<text x="150" y="288" text-anchor="middle" font-size="15" font-weight="bold" fill="${fresh?'#0B2D71':'#FAAB18'}">${Number.isFinite(depth)?'Depth '+depth.toFixed(3)+' m':'--'}</text>`;
  return s+'</svg>';
}
function conductivityDial(value,fresh,min=0,max=60){
  const c=150,r=120,angle=v=>-120+240*clamp((v-min)/(max-min),0,1);
  const arc=(a0,a1)=>`M${p2(pt(c,c,r,a0))} A${r} ${r} 0 ${a1-a0>180?1:0} 1 ${p2(pt(c,c,r,a1))}`;
  let s='<svg viewBox="0 0 300 240"><defs><linearGradient id="condArc" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#00B2BD"/><stop offset="1" stop-color="#00708C"/></linearGradient></defs>';
  s+=`<path d="${arc(-120,120)}" fill="none" stroke="#DBDCDD" stroke-width="12" stroke-linecap="round"/>`;
  if(Number.isFinite(value)&&angle(value)>-120)s+=`<path d="${arc(-120,angle(value))}" fill="none" stroke="url(#condArc)" stroke-width="12" stroke-linecap="round"/>`;
  for(let v=min;v<=max;v+=2){
    const major=v%10===0;
    s+=line(pt(c,c,r-10,angle(v)),pt(c,c,major?r-22:r-16,angle(v)),major?'#0B2D71':'#6B6D6F',major?2:1);
    if(major)s+=label(pt(c,c,r-36,angle(v)),v,12,'#0B2D71',false);
  }
  if(Number.isFinite(value))s+=needle(c,c,angle(value),r-18,4,fresh?'#E21836':'#FAAB18',0);
  return s+`<circle cx="${c}" cy="${c}" r="7" fill="#0B2D71"/>${label([150,215],'mS/cm',13,'#6B6D6F',false)}</svg>`;
}
function renderWave(state){
  const ws=state.wave_tide,defs=state.parameter_definitions||{wave:[],current:[],tide:[]};
  const wave=ws?ws.latest_wave:null,tide=ws?ws.latest_tide:null;
  const age=ws&&ws.age_seconds!==null?`${Math.floor(ws.age_seconds)} s`:'N/A',updated=(ws&&ws.last_update_time)||'N/A';
  const W=defs.wave,byLabel=(list,l)=>list.find(d=>d.label===l)||{aliases:[]};
  const hsDef=byLabel(W,'Significant Wave Height (Hs)'),hmaxDef=byLabel(W,'Maximum Wave Height (Hmax)'),tpDef=byLabel(W,'Spectral Peak Period (Tp)');
  text('wave-status',ws?escapeHtml(`${(wave&&wave.source_format)||(tide&&tide.source_format)||'Tide/Wave'} source: ${ws.status}`):'Wave/Tide source: N/A');
  text('wave-age',age);
  text('wave-updated',updated);
  text('sea-state',wave?`Latest ${escapeHtml(wave.source_format)} wave record at ${wave.received_at.slice(11,19)} UTC`:'No wave record available');
  text('wave-hs',renderField(parameterField(wave,hsDef)));
  text('wave-hmax',renderField(parameterField(wave,hmaxDef)));
  text('wave-tp',renderField(parameterField(wave,tpDef)));
  text('wave-direction',renderField(field(wave,'PeakDirection')));
  const primary=new Set(['hs','sigwaveheight','hmax','maxwaveheight','peakdirection','meandirection','peakfrequency']);
  text('wave-parameters',W.filter(d=>!d.aliases.some(a=>primary.has(a.toLowerCase())))
    .map(d=>`<div class="card"><div class="label">${escapeHtml(d.label)}</div><div class="value">${renderField(parameterField(wave,d))}</div></div>`).join(''));
  const waveHistory=ws?ws.wave_history:[],tideHistory=ws?ws.tide_history:[];
  const value=(r,d)=>{const f=parameterField(r,d);return f?f.value:null;};
  const pdir=r=>{const f=field(r,'PeakDirection');return f?f.value:null;};
  renderRose('wave-rose',waveHistory.map(r=>[pdir(r),value(r,hsDef),value(r,hmaxDef)]).filter(r=>finite(r.slice(1)).length),
    ['Hs','Hmax'],['#009DD9','#FAAB18'],'Wave direction unavailable in fixture','wave');
  const vectors=(wave&&wave.source_format==='MidasDWR'?tideHistory:waveHistory).filter(r=>r.current_vector);
  renderRose('current-rose',vectors.map(r=>[r.current_vector.direction,r.current_vector.speed]),
    ['Current Speed'],['#E21836'],'Current speed/direction unavailable in fixture','current');
  const current=wave&&wave.source_format==='730D'?wave:wave&&wave.source_format==='MidasDWR'?tide:null;
  const cv=current?current.current_vector:null;
  const rows=[['Current Speed',cv?{value:cv.speed,display_unit:'kts'}:undefined],['Current Direction',cv?{value:cv.direction,display_unit:'degree'}:undefined]]
    .concat(defs.current.slice(0,3).map(d=>[d.label,parameterField(current,d)]));
  text('current-parameters',rows.map(([l,item])=>`<div class="current-row"><span>${escapeHtml(l)}</span><strong>${renderField(item)}</strong></div>`).join(''));
  text('wave-trends',[[hsDef,'#009DD9'],[hmaxDef,'#FAAB18'],[tpDef,'#769231']]
    .map(([d,color])=>`<div class="trend-row"><div class="label">${escapeHtml(d.label||'')}</div><div>${drawTrend(waveHistory,d,color)}</div></div>`).join(''));
  // Tide page
  text('tide-status',tide?escapeHtml(`${tide.source_format} tide source: ${ws.status}`):'Tide source: N/A');
  text('tide-age',age);
  text('tide-updated',updated);
  text('tide-title',tide?`TIDE DATA AT ${tide.received_at.slice(11,19)} UTC`:'TIDE DATA');
  text('tide-rows',defs.tide.map(d=>{const f=parameterField(tide,d);return `<tr><td>${escapeHtml(d.label)}</td><td>${f?Number(f.value).toFixed(3):''}</td><td>${f&&f.display_unit?escapeHtml(f.display_unit):''}</td></tr>`;}).join(''));
  const tideFresh=!!ws&&ws.status==='connected';
  const tv=aliases=>{const f=parameterField(tide,{aliases});return f?f.value:null;};
  const depth=tv(['Depth','p']),temp=tv(['Temperature','T']),cond=tv(['Conductivity','C']);
  text('tide-level',waterLevelGauge(depth,state.tide_sensor_depth,tideFresh));
  text('tide-temp',vscale(temp,0,40,5,'#E5601F','#E21836',true));
  text('tide-temp-value',Number.isFinite(temp)?`${temp.toFixed(2)} °C`:'--');
  text('tide-cond',conductivityDial(cond,tideFresh,0,60));
  text('tide-cond-value',Number.isFinite(cond)?`${cond.toFixed(3)} mS/cm`:'--');
}
const CUR_COLORS={surface:'#E020E0',middle:'#F28C00',deepest:'#8A8AC8'};
const CUR_COLS={deepest:[1,2],middle:[3,4],surface:[5,6]};
function txt(x,y,s,color,anchor,size=10){return `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" dominant-baseline="central" font-size="${size}" fill="${color}">${s}</text>`;}
function curCaption(depth){return `${Number.isFinite(depth)?Math.round(depth)+'m':'--'} below CD`;}
function curTrend(level,history,depth,smax){
  const [si,di]=CUR_COLS[level],color=CUR_COLORS[level],rows=(history||[]).filter(r=>r.length>di);
  if(!rows.length)return '<span class="message">Waiting for samples</span>';
  const L=46,R=394,T=8,B=146,t0=rows[0][0],t1=Math.max(rows[rows.length-1][0],t0+60);
  const x=t=>L+(t-t0)/(t1-t0)*(R-L),y=f=>B-clamp(f,0,1)*(B-T);
  let s=`<svg viewBox="0 0 440 190"><rect x="${L}" y="${T}" width="${R-L}" height="${B-T}" fill="#D0D0D0"/>`;
  for(let i=0;i<5;i++){
    const f=i/4,t=t0+(t1-t0)*f;
    s+=line([L,y(f)],[R,y(f)],'#2E8B2E',1)+txt(L-4,y(f),(smax*f).toFixed(1),'#1F4FD8','end')+txt(R+4,y(f),Math.round(360*f),'#E21836','start');
    s+=txt(x(t),B+12,new Date(t*1000).toISOString().slice(11,19),'#0B2D71',['start','middle','middle','middle','end'][i]);
  }
  s+=txt(2,182,curCaption(depth),color,'start',11)+txt(438,182,curCaption(depth),color,'end',11);
  const sp=rows.filter(r=>Number.isFinite(r[si])),dp=rows.filter(r=>Number.isFinite(r[di]));
  s+=`<polyline points="${sp.map(r=>p2([x(r[0]),y(r[si]/smax)])).join(' ')}" fill="none" stroke="#1F4FD8" stroke-width="1.5"/>`;
  s+=dp.map(r=>`<rect x="${(x(r[0])-2.5).toFixed(1)}" y="${(y(r[di]/360)-2.5).toFixed(1)}" width="5" height="5" fill="#FFFFFF" stroke="#E21836"/>`).join('');
  return s+'</svg>';
}
function curRose(level,value,smax){
  const c=[110,100],r=76;
  let s=`<svg viewBox="0 0 220 218"><circle cx="110" cy="100" r="${r}" fill="#2F8CFF" stroke="#1F4FD8" stroke-width="1.5"/><circle cx="110" cy="100" r="${r/2}" fill="none" stroke="#1038A0" stroke-width="2"/>`;
  ['N','NE','E','SE','S','SW','W','NW'].forEach((n,i)=>{s+=line(c,pt(110,100,r,i*45),'#1038A0',1)+label(pt(110,100,r+10,i*45),n,11,'#0B2D71',true);});
  s+=label(pt(110,100,r-10,112.5),`${smax}kts`,10,'#FFFFFF')+label(pt(110,100,r/2-10,112.5),`${smax/2}kt`,10,'#FFFFFF');
  if(value&&Number.isFinite(value.speed)&&Number.isFinite(value.direction))
    s+=line(c,pt(110,100,r*clamp(value.speed/smax,0,1),value.direction),'#E21836',2);
  return s+label([110,206],curCaption(value?value.depth:null),12,CUR_COLORS[level],true)+'</svg>';
}
function curTable(grid){
  if(!grid||!grid.length)return '<tr><td colspan="3">--</td></tr>';
  const last=grid.length-1,mid=Math.floor(last/2);
  return grid.map((row,i)=>{
    const color=i===0?CUR_COLORS.surface:i===last?CUR_COLORS.deepest:i===mid?CUR_COLORS.middle:'';
    return `<tr${color?` style="color:${color};font-weight:700"`:''}>${row.map(v=>`<td>${escapeHtml(v)}</td>`).join('')}</tr>`;
  }).join('');
}
function curProfile(bins,dmax,smax){
  const L=52,R=238,T=34,B=384,y=d=>T+d/dmax*(B-T),xs=v=>L+clamp(v/smax,0,1)*(R-L),xd=v=>L+clamp(v/360,0,1)*(R-L),step=dmax<=60?5:10;
  let s=`<svg viewBox="0 0 250 420"><rect x="${L}" y="${T}" width="${R-L}" height="${B-T}" fill="#D0D0D0"/>`;
  for(let d=0;d<=dmax;d+=step)s+=line([L,y(d)],[R,y(d)],'#2E8B2E',0.5)+txt(L-4,y(d),d,'#0B2D71','end');
  for(let i=0;i<5;i++){const f=i/4,x=L+f*(R-L);s+=txt(x,T-8,(smax*f).toFixed(1),'#1F4FD8','middle')+txt(x,B+10,Math.round(360*f),'#E21836','middle');}
  s+=txt(145,10,'Current Speed (kts)','#1F4FD8','middle',11)+txt(145,412,'Current Direction To (°)','#E21836','middle',11);
  s+=`<text x="12" y="${(T+B)/2}" text-anchor="middle" dominant-baseline="central" font-size="11" fill="#0B2D71" transform="rotate(-90 12 ${(T+B)/2})">Depth Below Chart Datum (m)</text>`;
  const ok=(bins||[]).filter(b=>Number.isFinite(b.depth));
  if(ok.length){
    s+=`<polyline points="${ok.filter(b=>Number.isFinite(b.speed_kts)).map(b=>p2([xs(b.speed_kts),y(b.depth)])).join(' ')}" fill="none" stroke="#1F4FD8" stroke-width="1.5"/>`;
    s+=`<polyline points="${ok.filter(b=>Number.isFinite(b.dir_deg)).map(b=>p2([xd(b.dir_deg),y(b.depth)])).join(' ')}" fill="none" stroke="#E21836" stroke-width="1.5"/>`;
  }
  return s+'</svg>';
}
function renderCurrent(state){
  const cur=state.current,latest=cur?cur.latest:null;
  text('current-status',cur?escapeHtml(`${latest?latest.data_format+' · ':''}Current source: ${cur.status}`):'Current source: N/A');
  text('current-age',cur&&cur.age_seconds!==null?`${Math.floor(cur.age_seconds)} s`:'N/A');
  text('current-updated',(cur&&cur.last_update_time)||'N/A');
  text('current-temp',latest&&Number.isFinite(latest.temperature)?`${latest.temperature.toFixed(2)} °C`:'N/A');
  text('current-error',cur&&cur.error?`Last frame problem: ${escapeHtml(cur.error)}`:'');
  const bins=latest?latest.bins:[],history=cur?cur.history:[],rose=latest?latest.rose:{};
  const peak=Math.max(0,...finite(bins.map(b=>b.speed_kts).concat(history.flatMap(r=>[r[1],r[3],r[5]]))));
  const smax=peak<=2?2:Math.ceil(peak),dmax=Math.max(10,Math.ceil(Math.max(0,...finite(bins.map(b=>b.depth)))/10)*10);
  const levels=['surface','middle','deepest'];
  text('current-trends',levels.map(l=>curTrend(l,history,rose[l]?rose[l].depth:null,smax)).join(''));
  text('current-roses',levels.map(l=>curRose(l,rose[l],smax)).join(''));
  text('current-rows',curTable(latest?latest.grid:[]));
  text('current-profile',curProfile(bins,dmax,smax));
  text('current-footer',latest?`Current Profile at ${escapeHtml(latest.record_time||(latest.received_at.slice(11,19)+' UTC'))}`:'Current Profile: no record');
}
function motionNum(v,d,unit=''){return Number.isFinite(v)?v.toFixed(d)+unit:'N/A';}
function motionLed(id,value){mark(id,value===true?'led on':value===false?'led off':'led');}
function motionTrend(unit,history,series,digits){
  const L=50,R=408,T=28,B=160,pts=(history||[]).map(p=>[Date.parse(p.time)/1000,p]).filter(p=>Number.isFinite(p[0]));
  let s=`<svg viewBox="0 0 420 190"><rect x="${L}" y="${T}" width="${R-L}" height="${B-T}" rx="6" fill="#F7F8FA" stroke="#DBDCDD"/>`;
  s+=`<text x="2" y="16" font-size="11" fill="#6B6D6F">${unit}</text>`;
  s+=`<text x="${R}" y="16" text-anchor="end" font-size="11" font-weight="bold">${series.map(([,n,c])=>`<tspan fill="${c}">${n}</tspan>`).join(' ')}</text>`;
  s+=txt((L+R)/2,180,'Previous Sixty Seconds','#6B6D6F','middle',11);
  const vals=finite(pts.flatMap(([,p])=>series.map(([k])=>p[k])));
  if(!vals.length)return s+txt((L+R)/2,(T+B)/2,'N/A','#6B6D6F','middle',14)+'</svg>';
  let lo=Math.min(...vals),hi=Math.max(...vals);
  if(hi===lo){lo-=0.5;hi+=0.5;}else{const pad=(hi-lo)*0.1;lo-=pad;hi+=pad;}
  const t0=pts[0][0],t1=Math.max(pts[pts.length-1][0],t0+60),x=t=>L+(t-t0)/(t1-t0)*(R-L),y=v=>B-(v-lo)/(hi-lo)*(B-T);
  for(let i=0;i<5;i++){const v=lo+(hi-lo)*i/4;s+=line([L,y(v)],[R,y(v)],'#E3E5E8',1)+txt(L-4,y(v),v.toFixed(digits),'#6B6D6F','end');}
  series.forEach(([k,,c])=>{
    const segs=[];let prev=null;
    pts.filter(([,p])=>Number.isFinite(p[k])).forEach(([t,p])=>{if(prev===null||t-prev>1)segs.push([]);segs[segs.length-1].push([x(t),y(p[k])]);prev=t;});
    segs.forEach(g=>{s+=g.length===1?`<circle cx="${g[0][0].toFixed(1)}" cy="${g[0][1].toFixed(1)}" r="1.5" fill="${c}"/>`
      :`<polyline points="${g.map(p2).join(' ')}" fill="none" stroke="${c}" stroke-width="1.8"/>`;});
  });
  return s+'</svg>';
}
function motionDial(title,value,stale,color){
  const c=100,r=90,at=(v,len)=>{const a=clamp(v/20,-1,1)*Math.PI/2;return [c+len*Math.sin(a),c+len*Math.cos(a)];};
  const id='md'+title.split(' ')[0];
  let s=`<svg viewBox="0 0 200 200"><defs><radialGradient id="${id}"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#E6E8EB"/></radialGradient></defs>`;
  s+=`<circle cx="${c}" cy="${c}" r="${r}" fill="url(#${id})" stroke="#C9CCD0" stroke-width="3"/>`+label([c,c-45],title,12,'#0B2D71',true);
  for(let i=-10;i<=10;i++){
    const major=i%5===0;
    s+=line(at(i*2,r-4),at(i*2,major?r-16:r-10),'#0B2D71',major?2:1);
    if(major)s+=label(at(i*2,r-28),i*2,11,'#0B2D71');
  }
  if(Number.isFinite(value)){
    const a=clamp(value/20,-1,1)*Math.PI/2,tip=at(value,r-22),w=[4*Math.cos(a),-4*Math.sin(a)],tail=at(value,-10);
    s+=`<polygon points="${[tip,[c+w[0],c+w[1]],tail,[c-w[0],c-w[1]]].map(p2).join(' ')}" fill="${stale?'#FAAB18':color}"/>`;
  }
  return s+`<circle cx="${c}" cy="${c}" r="7" fill="#6B6D6F" stroke="#FFFFFF" stroke-width="2"/></svg>`;
}
function motionTank(value,stale){
  const X=70,W=50,T=20,B=190,y=v=>T+(2-clamp(v,-2,2))/4*(B-T);
  let s=`<svg viewBox="0 0 170 220"><defs><linearGradient id="mtank" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${stale?'#FAAB18':'#2F6BFF'}"/><stop offset="1" stop-color="#0B2D71"/></linearGradient></defs>`;
  s+=`<rect x="${X}" y="${T}" width="${W}" height="${B-T}" rx="4" fill="#FFFFFF" stroke="#C9CCD0" stroke-width="2"/>`;
  if(Number.isFinite(value))s+=`<rect x="${X}" y="${y(value).toFixed(1)}" width="${W}" height="${(B-y(value)).toFixed(1)}" rx="4" fill="url(#mtank)"/>`;
  for(let v=-2;v<=2;v++)s+=line([X-8,y(v)],[X,y(v)],'#0B2D71',1)+txt(X-12,y(v),v,'#0B2D71','end',11);
  s+=`<line x1="${X}" y1="${y(0)}" x2="${X+W}" y2="${y(0)}" stroke="#0B2D71" stroke-dasharray="4 3"/>`;
  return s+label([85,208],'Heave',12,'#0B2D71',true)+'</svg>';
}
function renderMotion(state){
  const m=state.motion,latest=m?m.latest:null,stale=!!(m&&m.stale);
  text('motion-status',m?escapeHtml(`${m.source_format?m.source_format+' ':''}Motion source: ${m.status}${m.stale&&latest?' (STALE)':''}`):'Motion source: N/A');
  text('motion-age',m&&m.age_seconds!==null?`${Math.floor(m.age_seconds)} s`:'N/A');
  text('motion-updated',(m&&m.last_update_time)||'N/A');
  text('motion-error',m&&m.error?escapeHtml(m.error):'');
  const v=k=>latest?latest[k]:null;
  text('motion-pitch',motionNum(v('pitch'),2,' °'));
  text('motion-roll',motionNum(v('roll'),2,' °'));
  text('motion-heave',motionNum(v('heave'),2,' m'));
  const settled=latest?!!latest.sensor_settled:null,logging=m&&m.logging_enabled!=null?!!m.logging_enabled:null;
  text('motion-settled',settled===null?'N/A':settled?'Yes':'No');
  motionLed('motion-settled-led',settled);
  text('motion-logging',logging===null?'N/A':logging?'Yes':'No');
  motionLed('motion-logging-led',logging);
  const history=m?m.history:[];
  text('motion-trend-incl',motionTrend('(°)',history,[['pitch','Pitch','#E21836'],['roll','Roll','#3B3D40']],2));
  text('motion-trend-heave',motionTrend('(m)',history,[['heave','Heave','#1F4FD8']],2));
  text('motion-dial-pitch',motionDial('Pitch Clinometer',v('pitch'),stale,'#E21836'));
  text('motion-dial-roll',motionDial('Roll Clinometer',v('roll'),stale,'#3B3D40'));
  text('motion-tank',motionTank(v('heave'),stale));
  const stats=m?m.statistics:{},rows=sum=>[['Heave (m)','heave',2],['Pitch (°)','pitch',1],['Roll (°)','roll',1]]
    .map(([l,k,d])=>`<tr><td>${l}</td>${['avg','min','max'].map(f=>`<td>${motionNum(sum?sum[`${k}_${f}`]:null,d)}</td>`).join('')}</tr>`).join('');
  text('motion-window-rows',rows(stats.window));
  text('motion-last-rows',rows(stats.last_minute));
  const cap=m?m.cap437:null;
  text('motion-cap437',cap?escapeHtml(cap.text):'CAP 437: N/A');
  text('motion-cap437-rows',`<tr>${[['roll_min',1,'°'],['roll_max',1,'°'],['pitch_max',1,'°'],['pitch_min',1,'°'],['max_heave',2,' m']]
    .map(([k,d,u])=>`<td>${motionNum(cap?cap[k]:null,d,u)}</td>`).join('')}</tr>`);
}
async function refresh(){
  try{
    const response=await fetch('/api/state',{cache:'no-store'});
    if(!response.ok)throw new Error('HTTP '+response.status);
    const state=await response.json();
    render(state);
    summarize(state.weather);
    renderWave(state);
    renderCurrent(state);
    renderMotion(state);
  }catch(error){
    text('notice','<span class="error">Dashboard connection unavailable.</span>');
  }
}
refresh(); setInterval(refresh, 1000);
</script>
</body>
</html>
"""

_WEATHER_KEYS = ("wind_speed_1", "wind_direction_1", "wind_gust_1", "wind_speed_2",
                 "wind_direction_2", "wind_gust_2", "temperature", "humidity", "pressure", "rainfall")


def _utc(ts: datetime) -> datetime:
    # Naive timestamps are assumed UTC.
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)


def _age_seconds(ts: Optional[datetime], now: Optional[datetime] = None) -> Optional[float]:
    if ts is None:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (_utc(now) - _utc(ts)).total_seconds())


def _time_utc(ts: Optional[datetime]) -> Optional[str]:
    return None if ts is None else _utc(ts).strftime("%H:%M:%S UTC")


def _wave_tide_record_payload(record: Optional[WaveTideRecord]) -> Optional[dict]:
    if record is None:
        return None
    return {
        "kind": record.kind,
        "source_format": record.source_format,
        "received_at": _utc(record.received_at).isoformat(),
        "fields": [{"name": f.name, "value": f.value, "unit": f.unit,
                    "display_unit": display_unit(record, f.name)} for f in record.fields],
        "current_vector": derive_current_vector(record),
    }


def _rose_value(value) -> Optional[dict]:
    return None if value is None else {"depth": value.depth, "speed": value.speed,
                                       "direction": value.direction}


def _current_payload(current) -> Optional[dict]:
    if current is None:
        return None
    sample = current.latest
    latest = None
    if sample is not None:
        record, display = sample.record, sample.display
        latest = {
            "data_format": record.data_format.value,
            "received_at": _utc(sample.received_at).isoformat(),
            "record_time": (record.record_time.strftime("%H:%M:%S %d-%b-%Y")
                            if record.record_time else None),
            "temperature": record.temperature,
            "bins": [{"depth": b.depth, "speed_kts": b.speed_kts, "dir_deg": b.dir_deg}
                     for b in record.bins],
            "rose": {level: _rose_value(display.rose.get(level))
                     for level in ("deepest", "middle", "surface")},
            "grid": [list(row) for row in display.grid],
        }
    return {
        "status": current.status,
        "error": current.error,
        "age_seconds": _age_seconds(current.last_update_utc),
        "last_update_time": _time_utc(current.last_update_utc),
        "history": [list(row) for row in current.history],
        "latest": latest,
    }


def _wave_tide_payload(wt) -> Optional[dict]:
    if wt is None:
        return None
    return {
        "status": wt.status,
        "error": wt.error,
        "age_seconds": _age_seconds(wt.last_update_utc),
        "last_update_time": _time_utc(wt.last_update_utc),
        "latest_wave": _wave_tide_record_payload(wt.latest_wave),
        "latest_tide": _wave_tide_record_payload(wt.latest_tide),
        "wave_history": [_wave_tide_record_payload(r) for r in wt.wave_history],
        "tide_history": [_wave_tide_record_payload(r) for r in wt.tide_history],
    }


def _definitions(defs) -> list:
    return [{"label": d["label"], "aliases": list(d["aliases"])} for d in defs]


def snapshot_payload(model: SharedInputModel, tide_sensor_depth: Optional[float] = None,
                     motion_freshness_seconds: float = DEFAULT_FRESHNESS_SECONDS,
                     limits: Optional[OperationalLimits] = None) -> dict:
    """JSON-ready state; raw messages and last_error are never included."""
    snapshot = model.snapshot()
    weather = snapshot.weather
    weather_payload = None
    if weather is not None:
        weather_payload = {key: getattr(weather, key) for key in _WEATHER_KEYS}
        weather_payload["observed_time"] = weather.observed_at.strftime("%H:%M:%S %d-%b-%Y")
    return {
        "connection_status": snapshot.connection_status,
        "data_age_seconds": _age_seconds(snapshot.last_weather_update_utc),
        "last_update_time": _time_utc(snapshot.last_weather_update_utc),
        "weather": weather_payload,
        "wave_tide": _wave_tide_payload(snapshot.wave_tide),
        "current": _current_payload(snapshot.current),
        "motion": motion_view(snapshot.motion, motion_freshness_seconds, limits=limits),
        "tide_sensor_depth": tide_sensor_depth,
        "parameter_definitions": {
            "wave": _definitions(WAVE_PARAMETER_DEFINITIONS),
            "current": _definitions(CURRENT_PARAMETER_DEFINITIONS),
            "tide": _definitions(TIDE_PARAMETER_DEFINITIONS),
        },
    }


# Shipped-INI FreshnessThresholdSeconds per source (PHASE3_DESIGN §5); motion is overridden by the caller.
DEFAULT_SOURCE_FRESHNESS = {"met": 5.0, "wave_tide": 1800.0, "current": 900.0, "motion": DEFAULT_FRESHNESS_SECONDS}


def modern_payload(model: SharedInputModel, tide_sensor_depth: Optional[float], location_name: str,
                   freshness_seconds: dict, limits: Optional[OperationalLimits] = None,
                   current_slice_seconds: float = 10.0) -> dict:
    payload = snapshot_payload(model, tide_sensor_depth, freshness_seconds["motion"], limits)
    ages = {"met": payload["data_age_seconds"],
            "wave_tide": (payload["wave_tide"] or {}).get("age_seconds"),
            "current": (payload["current"] or {}).get("age_seconds"),
            "motion": (payload["motion"] or {}).get("age_seconds")}
    payload["location_name"] = location_name
    payload["freshness_seconds"] = freshness_seconds
    payload["display"] = {"current_slice_seconds": current_slice_seconds}
    payload["pressure_tendency"] = model.weather_history.pressure_tendency()
    payload["stale"] = {key: ages[key] is None or ages[key] > freshness_seconds[key] for key in ages}
    payload["limits"] = (None if limits is None else
                         evaluate(model.snapshot(), limits, freshness_seconds, datetime.now(timezone.utc)))
    return payload


_HISTORY_WINDOWS = {"/api/history/3h": 3 * 3600, "/api/history/24h": 24 * 3600}


def history_payload(model: SharedInputModel, window_s: int) -> dict:
    """Weather rows from the 24 h ring plus Hs/Hmax/Tp from the wave history; no raw messages."""
    wave = []
    for r in model.snapshot().wave_tide.wave_history:
        wave.append([_utc(r.received_at).timestamp(), r.value("SigWaveHeight"), r.value("MaxWaveHeight"),
                     r.value("SpecPeakPeriod")])
    if wave:
        cutoff = max(r[0] for r in wave) - window_s
        wave = [r for r in wave if r[0] >= cutoff]
    return {"window_s": window_s, "weather": model.weather_history.series(window_s), "wave": wave}


def _handler_type(model: SharedInputModel, tide_sensor_depth: Optional[float],
                  freshness_seconds: dict, location_name: str,
                  limits: Optional[OperationalLimits] = None, current_slice_seconds: float = 10.0) -> type:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            # Exact match: query strings and other paths are 404.
            if self.path == "/":
                from web_modern import MODERN_HTML  # lazy: web_modern reads WEB_DASHBOARD_HTML at import
                self._send(200, "text/html; charset=utf-8", MODERN_HTML.encode("utf-8"))
            elif self.path == "/classic":
                self._send(200, "text/html; charset=utf-8", WEB_DASHBOARD_HTML.encode("utf-8"))
            elif self.path in _HISTORY_WINDOWS:
                body = json.dumps(history_payload(model, _HISTORY_WINDOWS[self.path]),
                                  separators=(",", ":")).encode("utf-8")
                self._send(200, "application/json; charset=utf-8", body)
            elif self.path in ("/api/state", "/api/modern"):
                if self.path == "/api/state":
                    payload = snapshot_payload(model, tide_sensor_depth, freshness_seconds["motion"])
                else:
                    payload = modern_payload(model, tide_sensor_depth, location_name, freshness_seconds, limits,
                                             current_slice_seconds)
                body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
                self._send(200, "application/json; charset=utf-8", body)
            else:
                self._send(404, "text/plain; charset=utf-8", b"Not found")

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args) -> None:
            pass

    return Handler


class LocalWebDashboard:
    def __init__(self, model: SharedInputModel, bind_address: str, port: int,
                 tide_sensor_depth: Optional[float] = None,
                 motion_freshness_seconds: float = DEFAULT_FRESHNESS_SECONDS,
                 location_name: str = "", freshness_seconds: Optional[dict] = None,
                 limits: Optional[OperationalLimits] = None, current_slice_seconds: float = 10.0):
        freshness = {**DEFAULT_SOURCE_FRESHNESS, "motion": motion_freshness_seconds,
                     **(freshness_seconds or {})}
        self._server = ThreadingHTTPServer(
            (bind_address, port), _handler_type(model, tide_sensor_depth, freshness, location_name, limits, current_slice_seconds))
        self._server.daemon_threads = True
        self._thread = Thread(target=self._server.serve_forever, name="metrtgen2-web-dashboard",
                              daemon=True)

    @property
    def address(self) -> str:
        host, port = self._server.server_address[:2]
        if host in ("0.0.0.0", "::"):
            host = "localhost"
        return f"http://{host}:{port}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

"""Modern web app served at / (PHASE3_DESIGN §1-§3): header, tabs, theme, MetOcean Overview."""

MODERN_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MetOcean Overview</title>
<style>
:root{--bg:#0b1220;--panel:#121c2f;--text:#e6ebf4;--muted:#8a97ad;--line:#22304a;--accent:#009DD9;--navy:#0B2D71;--red:#E21836;--amber:#FAAB18;--green:#769231}
:root[data-theme="light"]{--bg:#f2f4f8;--panel:#ffffff;--text:#13203a;--muted:#5d6b84;--line:#d3d9e4;--amber:#B87500;--green:#5E7525}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.4 "Segoe UI",system-ui,sans-serif}
header{display:flex;align-items:center;gap:18px;padding:10px 20px;background:var(--panel);border-bottom:1px solid var(--line)}
header h1{margin:0;font-size:20px;flex:1}
#clock{color:var(--muted);font-variant-numeric:tabular-nums}
#sources-chip{padding:2px 10px;border:1px solid var(--line);border-radius:12px;color:var(--muted)}
button,a.link{background:none;border:1px solid var(--line);color:var(--text);border-radius:4px;padding:4px 10px;font:inherit;cursor:pointer;text-decoration:none}
nav{display:flex;gap:4px;padding:8px 20px 0;border-bottom:1px solid var(--line)}
nav button{border:0;border-bottom:3px solid transparent;border-radius:0;padding:8px 18px;color:var(--muted)}
nav button.active{color:var(--text);border-bottom-color:var(--red)}
html,body{height:100%}
body{display:flex;flex-direction:column;overflow:hidden}
main{padding:20px;flex:1;min-height:0}
main[hidden]{display:none}
main#overview:not([hidden]){display:flex;flex-direction:column;gap:12px;padding:12px 20px}
#limits-strip{display:flex;flex-wrap:wrap;align-items:center;gap:8px;min-height:34px}
#limits-strip:empty{display:none}
.chip{padding:3px 12px;border:1px solid var(--line);border-radius:14px;font-variant-numeric:tabular-nums;white-space:nowrap}
.chip.s-green{border-color:var(--green);color:var(--green)}.chip.s-amber{border-color:var(--amber);color:var(--amber)}
.chip.s-red{border-color:var(--red);color:var(--red)}.chip.s-unknown{color:var(--muted)}
.chip.badge{font-weight:700;color:#fff;border:0}
.badge.s-green{background:var(--green)}.badge.s-amber{background:var(--amber);color:#13203a}.badge.s-red{background:var(--red)}.badge.s-unknown{background:var(--muted)}
#cards{display:grid;grid-template-columns:1.25fr 1fr 1fr 1fr 1fr;gap:12px;flex:0 0 auto}
.card{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:10px 14px;height:250px;overflow:hidden}
.card h2{margin:0 0 8px;font-size:13px;letter-spacing:.08em;color:var(--muted);font-weight:600}
.card.stale>*:not(h2):not(.stale-tag),.tile.stale>*:not(h2):not(.stale-tag){opacity:.35;filter:grayscale(1)}
.stale-tag{position:absolute;top:8px;right:12px;font-size:12px;font-weight:700;color:var(--amber)}
.row{display:flex;align-items:center;gap:10px;margin:6px 0}
.big{font-size:34px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1.1}
.mid{font-size:22px;font-variant-numeric:tabular-nums}
.unit{font-size:13px;color:var(--muted);margin-left:3px}
.lbl{font-size:12px;color:var(--muted);min-width:56px}
.tag{font-size:11px;font-weight:700;border:1px solid var(--accent);color:var(--accent);border-radius:3px;padding:0 4px;margin-left:6px}
.arr{width:34px;height:34px;color:var(--accent);flex:none}
.sub{font-size:13px;color:var(--muted)}
.s-green{color:var(--green)}.s-amber{color:var(--amber)}.s-red{color:var(--red)}.s-unknown{color:var(--muted)}
#trends{flex:1;min-height:0;display:grid;grid-template-columns:1fr 1fr;gap:12px}
.trend{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:8px 12px;min-height:0;display:flex;flex-direction:column}
.trend h2{margin:0;font-size:13px;letter-spacing:.08em;color:var(--muted);font-weight:600}
.trend .chart{flex:1;min-height:0}
.trend svg{width:100%;height:100%;display:block}
#range-toggle{position:absolute;top:6px;right:10px;padding:2px 10px}
.card h2 .tag,.tile h2 .tag{letter-spacing:0}
main.pg:not([hidden]){display:grid;grid-template-columns:repeat(6,1fr);gap:12px;align-content:start;overflow:auto;padding:12px 20px}
.tile{position:relative;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:10px 14px;min-width:0;overflow:hidden}
.tile h2{margin:0 0 8px;font-size:13px;letter-spacing:.08em;color:var(--muted);font-weight:600}
.s2{grid-column:span 2}.s3{grid-column:span 3}.s4{grid-column:span 4}.s6{grid-column:span 6}
.tile .chart{height:200px}.tile .chart.tall{height:260px}.tile .chart.xtall{height:440px}
.tile .chart svg{width:100%;height:100%;display:block}
.kv{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}.kv td,.kv th{padding:4px 8px;text-align:right;border-bottom:1px solid var(--line)}.kv td:first-child,.kv th:first-child{text-align:left;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
#health{display:flex;gap:12px;flex:0 0 auto}
#health .chip{flex:1;text-align:center;background:var(--panel)}
#health .chip.stale{color:var(--muted);filter:grayscale(1)}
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
<div id="limits-strip"></div>
<div id="cards">
<section class="card" id="card-wind"></section>
<section class="card" id="card-sea"></section>
<section class="card" id="card-weather"></section>
<section class="card" id="card-motion"></section>
<section class="card" id="card-current"></section>
</div>
<div id="trends">
<div class="trend"><h2>WIND TREND (kts)</h2><button type="button" id="range-toggle">3 h</button><div class="chart" id="trend-wind"></div></div>
<div class="trend"><h2>WAVE TREND (m)</h2><div class="chart" id="trend-sea"></div></div>
</div>
<div id="health"></div>
</main>
<main id="weather" class="pg" hidden>
<section id="w-wind"></section><section id="w-rose1"></section><section id="w-rose2"></section>
<section id="w-trend-wind"></section><section id="w-trend-pressure"></section>
<section id="w-trend-temp"></section><section id="w-trend-hum"></section><section id="w-rain"></section>
</main>
<main id="waves" class="pg" hidden>
<section id="v-now"></section><section id="v-trend-h"></section>
<section id="v-trend-period"></section><section id="v-trend-dir"></section><section id="v-tide-level"></section>
<section id="v-tide-temp"></section><section id="v-tide-cond"></section>
</main>
<main id="current" class="pg" hidden>
<section id="c-levels"></section><section id="c-profile"></section><section id="c-arrows"></section><section id="c-trend"></section>
</main>
<main id="motion" class="pg" hidden>
<section id="m-now"></section><section id="m-dials"></section><section id="m-cap"></section>
<section id="m-trend-incl"></section><section id="m-trend-heave"></section><section id="m-stats"></section>
</main>
<script>
const TABS=['overview','weather','waves','current','motion'];
function setTheme(name){document.documentElement.dataset.theme=name;try{localStorage.setItem('theme',name);}catch(e){}}
function setTab(){
  const name=TABS.includes(location.hash.slice(1))?location.hash.slice(1):'overview';
  TABS.forEach(t=>{document.getElementById(t).hidden=t!==name;});
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===name));
  tab=name;pollHist24();renderAll();
}
function tick(){
  const now=new Date(),p=n=>String(n).padStart(2,'0');
  document.getElementById('clock').textContent=
    `${p(now.getUTCHours())}:${p(now.getUTCMinutes())} UTC (${p(now.getHours())}:${p(now.getMinutes())} local)`;
}
let state=null,hist=null,hist24=null,range='3h',tab='overview';
const SRC={met:['Met',x=>x.data_age_seconds],wave_tide:['Wave/Tide',x=>x.wave_tide&&x.wave_tide.age_seconds],
  current:['Current',x=>x.current&&x.current.age_seconds],motion:['Motion',x=>x.motion&&x.motion.age_seconds]};
const esc=v=>String(v).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fin=v=>typeof v==='number'&&isFinite(v);
const fmt=(v,d)=>fin(v)?v.toFixed(d):'—';
const val=(v,d,u)=>`<span>${fmt(v,d)}</span>${u&&fin(v)?`<span class="unit">${u}</span>`:''}`;
// dir: degrees the arrow points to (0 = up/north); null -> no arrow
const arrow=dir=>fin(dir)?`<svg class="arr" viewBox="-12 -12 24 24" style="transform:rotate(${dir}deg)"><path d="M0-10L6 8L0 4L-6 8Z" fill="currentColor"/></svg>`:'';
const field=(rec,name)=>{const f=rec&&rec.fields.find(f=>f.name.toLowerCase()===name.toLowerCase());return f&&fin(f.value)?f.value:null;};
function stat(s,key){const it=s.limits&&s.limits.items.find(i=>i.key===key);return it?it.status:'';}
function card(id,title,s,src,body,cls){
  const stale=s.stale&&s.stale[src],age=SRC[src][1](s),el=document.getElementById(id);
  el.className=(cls||'card')+(stale?' stale':'');
  el.innerHTML=`<h2>${title}</h2>${stale?`<span class="stale-tag">${fin(age)?'STALE · '+Math.round(age)+' s':'NO DATA'}</span>`:''}${body}`;
}
function renderLimits(s){
  const l=s.limits;
  document.getElementById('limits-strip').innerHTML=!l?'':
    `<span class="chip badge s-${esc(l.overall)}">LIMITS ${esc(l.overall.toUpperCase())}</span>`+
    l.items.map(i=>`<span class="chip s-${esc(i.status)}">${esc(i.label)} ${i.value==null?'—':fmt(i.value,i.unit==='kts'?0:1)}/${esc(i.limit)} ${esc(i.unit)}</span>`).join('');
}
function windRow(name,sub,spd,gust,dir){
  return `<div class="row">${arrow(fin(dir)?dir+180:null)}<div><div class="sub">${name} · ${sub}</div>`+
    `<div class="big">${val(spd,1,'kts')}</div><div class="sub">Gust ${val(gust,1,'kts')} · ${fmt(dir,0)}°<span class="tag">REL</span> from</div></div></div>`;
}
function tendText(t){
  return t.state==='building'||!t.state?'building…':t.rapid_fall?'↓↓ rapid fall':{rising:'↑ rising',falling:'↓ falling',steady:'→ steady'}[t.state];
}
function renderCards(s){
  const w=s.weather||{},wt=s.wave_tide,wave=wt&&wt.latest_wave,tide=wt&&wt.latest_tide,m=s.motion||{},lat=m.latest,cap=m.cap437;
  card('card-wind','WIND',s,'met',windRow('Anemometer 1','Starboard',w.wind_speed_1,w.wind_gust_1,w.wind_direction_1)+
    windRow('Anemometer 2','Port',w.wind_speed_2,w.wind_gust_2,w.wind_direction_2));
  const pk=field(wave,'PeakDirection');
  card('card-sea','SEA STATE',s,'wave_tide',
    `<div class="row"><span class="lbl">Hs</span><span class="big s-${stat(s,'HsLimit')}">${val(field(wave,'SigWaveHeight'),2,'m')}</span></div>`+
    `<div class="row"><span class="lbl">Hmax</span><span class="big s-${stat(s,'HmaxLimit')}">${val(field(wave,'MaxWaveHeight'),2,'m')}</span></div>`+
    `<div class="row"><span class="lbl">Tp</span><span class="mid">${val(field(wave,'SpecPeakPeriod'),1,'s')}</span></div>`+
    `<div class="row"><span class="lbl">Peak dir</span>${arrow(fin(pk)?pk+180:null)}<span class="mid">${fmt(pk,0)}°</span><span class="sub">from</span></div>`);
  const t=s.pressure_tendency||{state:'building'},rf=t.rapid_fall,tend=tendText(t);
  card('card-weather','WEATHER',s,'met',
    `<div class="row"><span class="big">${val(w.pressure,1,'hPa')}</span></div>`+
    `<div class="row"><span class="mid ${rf?'s-amber':''}">${tend}</span><span class="sub">${fin(t.delta_hpa)?fmt(t.delta_hpa,1)+' hPa / 3 h':''}</span></div>`+
    `<div class="row"><span class="lbl">Temp</span><span class="mid">${val(w.temperature,1,'°C')}</span></div>`+
    `<div class="row"><span class="lbl">Humidity</span><span class="mid">${val(w.humidity,0,'%')}</span></div>`);
  const mr=(l,k,v,c)=>`<div class="row"><span class="lbl">${l}</span><span class="big s-${stat(s,k)}">${val(v,2,c)}</span></div>`;
  card('card-motion','TANKER MOTION',s,'motion',
    mr('Pitch','PitchLimit',lat&&lat.pitch,'°')+mr('Roll','RollLimit',lat&&lat.roll,'°')+mr('Heave','HeaveLimit',lat&&lat.heave,'m')+
    `<div class="sub">${cap?`CAP 437 max · Roll ${fmt(cap.roll_max,2)} · Pitch ${fmt(cap.pitch_max,2)} · Heave ${fmt(cap.max_heave,2)}`:'CAP 437 —'}</div>`);
  const cur=s.current&&s.current.latest,sf=cur&&cur.rose&&cur.rose.surface;
  const depth=tide&&tide.fields.find(f=>f.name==='Depth'),lvl=depth&&fin(depth.value)&&fin(s.tide_sensor_depth)&&!(s.stale&&s.stale.wave_tide)?depth.value-s.tide_sensor_depth:null;
  card('card-current','CURRENT / TIDE',s,'current',
    `<div class="row"><span class="lbl">Surface</span>${arrow(sf&&fin(sf.direction)?sf.direction:null)}<span class="big s-${stat(s,'CurrentSpeedLimit')}">${val(sf&&sf.speed,2,'kts')}</span></div>`+
    `<div class="sub">to ${fmt(sf&&sf.direction,0)}°</div>`+
    `<div class="row"><span class="lbl">Water level</span><span class="mid">${val(lvl,2,'m')}</span></div><div class="sub">above chart datum</div>`);
}
// rows: [t, v...]; series: [{i,color,dash}]; limits: [{v,color}]
function chart(rows,series,lims,windowS){
  const W=900,H=560,L=44,R=10,T=10,B=24;
  const pts=rows.filter(r=>fin(r[0])),t1=pts.length?pts[pts.length-1][0]:0,t0=t1-windowS;
  let max=Math.max(...lims.map(l=>l.v*1.05),...pts.flatMap(r=>series.map(x=>r[x.i]).filter(fin)),1);
  max=Math.ceil(max);
  const X=t=>L+(t-t0)/windowS*(W-L-R),Y=v=>T+(1-v/max)*(H-T-B);
  let g=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">`;
  for(let k=0;k<=4;k++){const v=max*k/4,y=Y(v);g+=`<line x1="${L}" x2="${W-R}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="${L-6}" y="${y+4}" text-anchor="end" font-size="12" fill="var(--muted)">${v.toFixed(max<8?1:0)}</text>`;}
  const hrs=windowS/3600,step=hrs>6?6:1;
  for(let h=0;h<=hrs;h+=step){const x=X(t1-h*3600);g+=`<text x="${x}" y="${H-6}" text-anchor="${h===0?'end':h===hrs?'start':'middle'}" font-size="12" fill="var(--muted)">${h===0?'now':'-'+h+' h'}</text>`;}
  lims.forEach(l=>{g+=`<line x1="${L}" x2="${W-R}" y1="${Y(l.v)}" y2="${Y(l.v)}" stroke="${l.color}" stroke-dasharray="6 4" stroke-width="1.5"/>`;});
  series.forEach(x=>{
    const d=pts.filter(r=>fin(r[x.i])&&r[0]>=t0).map((r,n)=>(n?'L':'M')+X(r[0]).toFixed(1)+' '+Y(r[x.i]).toFixed(1)).join('');
    g+=d?`<path d="${d}" fill="none" stroke="${x.color}" stroke-width="2"/>`:'';
  });
  if(!pts.length)g+=`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="16" fill="var(--muted)">No history yet</text>`;
  g+=`<text x="${L+8}" y="${T+14}" font-size="12" fill="var(--muted)">${series.map(x=>x.name).join(' / ')}</text>`;
  return g+'</svg>';
}
function renderTrends(s,h){
  const lim=k=>{const it=s.limits&&s.limits.items.find(i=>i.key===k);return it?[{v:it.limit,color:'var(--red)'}]:[];};
  const win=h&&h.window_s||3*3600,mx=(a,b)=>fin(a)&&fin(b)?Math.max(a,b):fin(a)?a:fin(b)?b:null;
  const wind=((h&&h.weather)||[]).map(r=>[r[0],mx(r[1],r[2]),mx(r[3],r[4])]);
  document.getElementById('trend-wind').innerHTML=chart(wind,[{i:1,color:'var(--accent)',name:'Wind'},{i:2,color:'var(--amber)',name:'Gust'}],lim('WindSpeedLimit').concat(lim('WindGustLimit')),win);
  document.getElementById('trend-sea').innerHTML=chart((h&&h.wave)||[],[{i:1,color:'var(--accent)',name:'Hs'},{i:2,color:'var(--amber)',name:'Hmax'}],lim('HsLimit').concat(lim('HmaxLimit')),win);
}
// rows [t,...]; series [{i,color,name,dash}]; o {w,h,min,max,win,dots,lims:[{v,color}],bands:[[lo,hi,color]]}
function chart2(rows,series,o){
  o=o||{};
  const W=o.w||900,H=o.h||200,L=50,R=10,T=14,B=22,lims=o.lims||[],bands=o.bands||[];
  const pts=rows.filter(r=>fin(r[0])),vals=pts.flatMap(r=>series.map(x=>r[x.i]).filter(fin));
  const ext=vals.concat(lims.map(l=>l.v),bands.flatMap(b=>[b[0],b[1]]).filter(fin));
  let lo=fin(o.min)?o.min:Math.min(...ext),hi=fin(o.max)?o.max:Math.max(...ext);
  if(!ext.length){lo=0;hi=1;}
  if(hi-lo<1e-6){lo-=0.5;hi+=0.5;}
  const pad=(hi-lo)*0.08;if(!fin(o.min))lo-=pad;if(!fin(o.max))hi+=pad;
  const t1=pts.length?pts[pts.length-1][0]:0,win=o.win||(pts.length?Math.max(t1-pts[0][0],60):60),t0=t1-win;
  const X=t=>L+(t-t0)/win*(W-L-R),Y=v=>T+(1-(v-lo)/(hi-lo))*(H-T-B),dec=hi-lo<5?2:hi-lo<50?1:0;
  let g=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">`;
  bands.forEach(b=>{const a=Y(Math.min(b[1],hi)),c=Y(Math.max(b[0],lo));if(c>a)g+=`<rect x="${L}" y="${a.toFixed(1)}" width="${W-L-R}" height="${(c-a).toFixed(1)}" fill="${b[2]}" opacity=".15"/>`;});
  for(let k=0;k<=4;k++){const v=lo+(hi-lo)*k/4,y=Y(v);g+=`<line x1="${L}" x2="${W-R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--line)"/><text x="${L-6}" y="${(y+4).toFixed(1)}" text-anchor="end" font-size="12" fill="var(--muted)">${v.toFixed(dec)}</text>`;}
  for(let k=0;k<=4;k++){const t=t0+win*k/4;g+=`<text x="${X(t).toFixed(1)}" y="${H-5}" text-anchor="${k?k<4?'middle':'end':'start'}" font-size="12" fill="var(--muted)">${vals.length?new Date(t*1000).toISOString().slice(11,win<900?19:16):''}</text>`;}
  lims.forEach(l=>{g+=`<line x1="${L}" x2="${W-R}" y1="${Y(l.v).toFixed(1)}" y2="${Y(l.v).toFixed(1)}" stroke="${l.color}" stroke-dasharray="6 4" stroke-width="1.5"/>`;});
  series.forEach(x=>{
    const p=pts.filter(r=>fin(r[x.i])&&r[0]>=t0);
    if(o.dots)g+=p.map(r=>`<circle cx="${X(r[0]).toFixed(1)}" cy="${Y(r[x.i]).toFixed(1)}" r="2.5" fill="${x.color}"/>`).join('');
    else if(p.length)g+=`<path d="${p.map((r,n)=>(n?'L':'M')+X(r[0]).toFixed(1)+' '+Y(r[x.i]).toFixed(1)).join('')}" fill="none" stroke="${x.color}" stroke-width="2"${x.dash?` stroke-dasharray="${x.dash}"`:''}/>`;
  });
  if(!vals.length)g+=`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="16" fill="var(--muted)">No history yet</text>`;
  g+=`<text x="${L+8}" y="${T}" font-size="12">${series.map(x=>`<tspan fill="${x.color}">${x.name}</tspan>`).join(' / ')}</text>`;
  return g+'</svg>';
}
// 16-sector frequency rose of directions (degrees, "from")
function rose(dirs,color){
  const d=dirs.filter(fin),c=new Array(16).fill(0);
  d.forEach(v=>{c[Math.floor((((v%360)+360)%360+11.25)/22.5)%16]++;});
  const mx=Math.max(...c,1),P=(r,a)=>`${(r*Math.sin(a*Math.PI/180)).toFixed(1)} ${(-r*Math.cos(a*Math.PI/180)).toFixed(1)}`;
  let g='<svg viewBox="-110 -110 220 220" preserveAspectRatio="xMidYMid meet"><circle r="80" fill="none" stroke="var(--line)"/><circle r="40" fill="none" stroke="var(--line)"/>';
  c.forEach((n,i)=>{if(!n)return;const r=80*n/mx,a=i*22.5;g+=`<path d="M0 0L${P(r,a-11.25)}L${P(r,a+11.25)}Z" fill="${color}" opacity=".8"/>`;});
  [['N',0],['E',90],['S',180],['W',270]].forEach(([t,a])=>{g+=`<text x="${P(96,a).split(' ')[0]}" y="${+P(96,a).split(' ')[1]+4}" text-anchor="middle" font-size="12" fill="var(--muted)">${t}</text>`;});
  return g+(d.length?`<text y="4" text-anchor="middle" font-size="11" fill="var(--muted)">n=${d.length}</text>`:'<text y="4" text-anchor="middle" font-size="14" fill="var(--muted)">No history yet</text>')+'</svg>';
}
const tile=(id,span,title,s,src,body)=>card(id,title,s,src,body,'tile s'+span);
const limLines=(s,keys)=>keys.map(k=>{const it=s.limits&&s.limits.items.find(i=>i.key===k);return it?{v:it.limit,color:'var(--red)'}:null;}).filter(Boolean);
function limChip(s,key,lbl){
  const it=s.limits&&s.limits.items.find(i=>i.key===key);
  return it?`<span class="chip s-${esc(it.status)}">${lbl} ${it.value==null?'—':fmt(it.value,1)}/${esc(it.limit)} ${esc(it.unit)}</span>`:'';
}
function renderWeather(){
  const s=state||{},w=s.weather||{},rows=(hist24&&hist24.weather)||[],win=(hist24&&hist24.window_s)||86400;
  const dl=(a,b)=>fin(a)&&fin(b)?(a>=b?'+':'')+(a-b).toFixed(1):'—',ch=(svg,c)=>`<div class="chart${c?' '+c:''}">${svg}</div>`;
  tile('w-wind',2,'WIND · ANEMOMETER COMPARISON',s,'met',
    windRow('Anemometer 1','Starboard',w.wind_speed_1,w.wind_gust_1,w.wind_direction_1)+
    windRow('Anemometer 2','Port',w.wind_speed_2,w.wind_gust_2,w.wind_direction_2)+
    `<div class="sub">A1 − A2: speed ${dl(w.wind_speed_1,w.wind_speed_2)} kts · gust ${dl(w.wind_gust_1,w.wind_gust_2)} kts · dir ${dl(w.wind_direction_1,w.wind_direction_2)}°</div>`+
    `<div class="chips">${limChip(s,'WindSpeedLimit','Wind max')}${limChip(s,'WindGustLimit','Gust max')}</div>`);
  tile('w-rose1',2,'ANEMOMETER 1 ROSE · 24 h · FROM<span class="tag">REL</span>',s,'met',ch(rose(rows.map(r=>r[5]),'var(--accent)')));
  tile('w-rose2',2,'ANEMOMETER 2 ROSE · 24 h · FROM<span class="tag">REL</span>',s,'met',ch(rose(rows.map(r=>r[6]),'var(--amber)')));
  tile('w-trend-wind',3,'WIND SPEED / GUST (kts) · 24 h · solid A1, dashed A2',s,'met',ch(chart2(rows,
    [{i:1,color:'var(--accent)',name:'Speed 1'},{i:2,color:'var(--accent)',name:'Speed 2',dash:'6 3'},{i:3,color:'var(--amber)',name:'Gust 1'},{i:4,color:'var(--amber)',name:'Gust 2',dash:'6 3'}],
    {win,min:0,lims:limLines(s,['WindSpeedLimit','WindGustLimit'])}),'tall'));
  const t=s.pressure_tendency||{state:'building'};
  tile('w-trend-pressure',3,'PRESSURE (hPa) · 24 h',s,'met',
    `<div class="row"><span class="mid">${val(w.pressure,1,'hPa')}</span><span class="mid ${t.rapid_fall?'s-amber':''}">${tendText(t)}</span><span class="sub">${fin(t.delta_hpa)?fmt(t.delta_hpa,1)+' hPa / 3 h':''}</span></div>`+
    ch(chart2(rows,[{i:7,color:'var(--accent)',name:'Pressure'}],{win,h:170})));
  tile('w-trend-temp',2,'TEMPERATURE (°C) · 24 h',s,'met',`<div class="row"><span class="mid">${val(w.temperature,1,'°C')}</span></div>`+ch(chart2(rows,[{i:8,color:'var(--amber)',name:'Temperature'}],{win,w:600,h:170})));
  tile('w-trend-hum',2,'HUMIDITY (%) · 24 h',s,'met',`<div class="row"><span class="mid">${val(w.humidity,0,'%')}</span></div>`+ch(chart2(rows,[{i:9,color:'var(--accent)',name:'Humidity'}],{win,w:600,h:170,min:0,max:100})));
  tile('w-rain',2,'RAINFALL',s,'met',`<div class="row"><span class="big">${val(w.rainfall,1,'')}</span></div><div class="sub">Cumulative, as reported by the sensor. No history is kept for rainfall.</div>`);
}
function renderWaves(){
  const s=state||{},wt=s.wave_tide,wave=wt&&wt.latest_wave,ch=(svg,c)=>`<div class="chart${c?' '+c:''}">${svg}</div>`,at=r=>Date.parse(r.received_at)/1000;
  const wr=((wt&&wt.wave_history)||[]).map(r=>[at(r),field(r,'SigWaveHeight'),field(r,'MaxWaveHeight'),field(r,'SpecPeakPeriod'),field(r,'MeanWavePeriod'),field(r,'PeakDirection'),field(r,'MeanDirection')]);
  const tr=((wt&&wt.tide_history)||[]).map(r=>{const d=field(r,'Depth');return [at(r),fin(d)&&fin(s.tide_sensor_depth)?d-s.tide_sensor_depth:null,field(r,'Temperature'),field(r,'Conductivity')];});
  const pk=field(wave,'PeakDirection'),mn=field(wave,'MeanDirection'),dr=(l,d)=>`<div class="row"><span class="lbl">${l}</span>${arrow(fin(d)?d+180:null)}<span class="mid">${fmt(d,0)}°</span><span class="sub">from</span></div>`;
  const big=(l,k,v,u)=>`<div class="row"><span class="lbl">${l}</span><span class="big s-${stat(s,k)}">${val(v,2,u)}</span></div>`;
  tile('v-now',2,'SEA STATE',s,'wave_tide',big('Hs','HsLimit',field(wave,'SigWaveHeight'),'m')+big('Hmax','HmaxLimit',field(wave,'MaxWaveHeight'),'m')+
    `<div class="row"><span class="lbl">Tp</span><span class="mid">${val(field(wave,'SpecPeakPeriod'),1,'s')}</span></div>`+dr('Peak dir',pk)+dr('Mean dir',mn)+
    `<div class="chips">${limChip(s,'HsLimit','Hs')}${limChip(s,'HmaxLimit','Hmax')}</div>`);
  tile('v-trend-h',4,'WAVE HEIGHT (m) · Hs / Hmax',s,'wave_tide',ch(chart2(wr,[{i:1,color:'var(--accent)',name:'Hs'},{i:2,color:'var(--amber)',name:'Hmax'}],
    {w:1200,min:0,lims:limLines(s,['HsLimit','HmaxLimit'])}),'tall'));
  tile('v-trend-period',2,'WAVE PERIOD (s) · Tp / T1',s,'wave_tide',ch(chart2(wr,[{i:3,color:'var(--accent)',name:'Tp'},{i:4,color:'var(--amber)',name:'T1 mean'}],{w:600,min:0})));
  tile('v-trend-dir',2,'WAVE DIRECTION (°) · peak / mean, from',s,'wave_tide',ch(chart2(wr,[{i:5,color:'var(--accent)',name:'Peak'},{i:6,color:'var(--amber)',name:'Mean'}],{w:600,min:0,max:360,dots:true})));
  tile('v-tide-level',2,'TIDE WATER LEVEL (m above chart datum)',s,'wave_tide',ch(chart2(tr,[{i:1,color:'var(--accent)',name:'Water level'}],{w:600})));
  tile('v-tide-temp',3,'TIDE SENSOR TEMPERATURE (°C)',s,'wave_tide',ch(chart2(tr,[{i:2,color:'var(--amber)',name:'Temperature'}],{h:170})));
  tile('v-tide-cond',3,'TIDE SENSOR CONDUCTIVITY (mS/cm)',s,'wave_tide',ch(chart2(tr,[{i:3,color:'var(--accent)',name:'Conductivity'}],{h:170})));
}
const LEVELS=[['surface','Surface','var(--accent)'],['middle','Mid','var(--amber)'],['deepest','Deep','#b38cff']];
function renderCurrent(){
  const s=state||{},cur=s.current,lat=cur&&cur.latest,rose=(lat&&lat.rose)||{},ch=(svg,c)=>`<div class="chart${c?' '+c:''}">${svg}</div>`;
  const bins=((lat&&lat.bins)||[]).filter(b=>fin(b.depth)).sort((a,b)=>a.depth-b.depth);
  const lvOf=d=>LEVELS.find(l=>rose[l[0]]&&rose[l[0]].depth===d);
  tile('c-levels',2,'SURFACE / MID / DEEP',s,'current',LEVELS.map(([k,n,c])=>{const r=rose[k];
    return `<div class="row"><span class="lbl" style="color:${c}">${n}</span>${arrow(r&&fin(r.direction)?r.direction:null)}<span class="big ${k==='surface'?'s-'+stat(s,'CurrentSpeedLimit'):''}">${val(r&&r.speed,2,'kts')}</span><span class="sub">to ${fmt(r&&r.direction,0)}° · ${fin(r&&r.depth)?Math.round(r.depth)+' m':'—'}</span></div>`;}).join('')+
    `<div class="chips">${limChip(s,'CurrentSpeedLimit','Surface')}</div>`);
  const W=400,H=440,T=14,B=26,pd=bins.length?Math.max(...bins.map(b=>b.depth)):1,d0=bins.length?bins[0].depth:0,Y=d=>T+(pd>d0?(d-d0)/(pd-d0):0)*(H-T-B);
  const sp=bins.filter(b=>fin(b.speed_kts)),lim=limLines(s,['CurrentSpeedLimit'])[0];
  const sx=Math.max(0.5,Math.ceil(2*Math.max(0,...sp.map(b=>b.speed_kts),lim?lim.v*1.05:0))/2),X=v=>50+v/sx*(W-60);
  let g=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">`;
  if(!sp.length)g+=`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="16" fill="var(--muted)">No data</text>`;
  else{
    for(let k=0;k<=4;k++){const v=sx*k/4;g+=`<line x1="${X(v)}" x2="${X(v)}" y1="${T}" y2="${H-B}" stroke="var(--line)"/><text x="${X(v)}" y="${H-8}" text-anchor="middle" font-size="12" fill="var(--muted)">${v.toFixed(2)}</text>`;
      const d=d0+(pd-d0)*k/4;g+=`<text x="44" y="${Y(d)+4}" text-anchor="end" font-size="12" fill="var(--muted)">${Math.round(d)} m</text>`;}
    if(lim)g+=`<line x1="${X(lim.v)}" x2="${X(lim.v)}" y1="${T}" y2="${H-B}" stroke="var(--red)" stroke-dasharray="6 4" stroke-width="1.5"/>`;
    g+=`<path d="${sp.map((b,n)=>(n?'L':'M')+X(b.speed_kts).toFixed(1)+' '+Y(b.depth).toFixed(1)).join('')}" fill="none" stroke="var(--muted)" stroke-width="2"/>`;
    sp.forEach(b=>{const l=lvOf(b.depth);g+=`<circle cx="${X(b.speed_kts).toFixed(1)}" cy="${Y(b.depth).toFixed(1)}" r="${l?7:3}" fill="${l?l[2]:'var(--muted)'}"/>`;
      if(l)g+=`<text x="${(X(b.speed_kts)+11).toFixed(1)}" y="${(Y(b.depth)+4).toFixed(1)}" font-size="12" fill="${l[2]}">${l[1]}</text>`;});
  }
  tile('c-profile',2,'SPEED PROFILE (kts) BY DEPTH',s,'current',ch(g+'</svg>','xtall'));
  let a=`<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">`;
  if(!bins.length)a+=`<text x="${W/2}" y="${H/2}" text-anchor="middle" font-size="16" fill="var(--muted)">No data</text>`;
  bins.forEach(b=>{const l=lvOf(b.depth),y=Y(b.depth),c=l?l[2]:'var(--accent)';
    a+=`<text x="44" y="${(y+4).toFixed(1)}" text-anchor="end" font-size="11" fill="${l?c:'var(--muted)'}">${Math.round(b.depth)} m</text>`;
    if(fin(b.dir_deg))a+=`<g transform="translate(${W/2} ${y.toFixed(1)}) rotate(${b.dir_deg})" opacity="${l?1:.6}"><path d="M0-10L6 8L0 4L-6 8Z" fill="${c}"/></g><text x="${W/2+20}" y="${(y+4).toFixed(1)}" font-size="11" fill="${c}">${Math.round(b.dir_deg)}°</text>`;});
  tile('c-arrows',2,'DIRECTION BY DEPTH (° towards)',s,'current',ch(a+'</svg>','xtall'));
  const hr=(cur&&cur.history)||[];
  tile('c-trend',6,'CURRENT SPEED (kts) · surface / mid / deep',s,'current',ch(chart2(hr,LEVELS.map(([k,n,c],i)=>({i:[5,3,1][i],color:c,name:n})),
    {w:1800,min:0,lims:limLines(s,['CurrentSpeedLimit'])}),'tall'));
}
// half-circle clinometer, +/-sc degrees; red sectors beyond +/-lim; needle coloured by limit status
function dial(title,v,sc,lim,st){
  const P=(r,a)=>`${(100+r*Math.sin(a*Math.PI/180)).toFixed(1)} ${(105-r*Math.cos(a*Math.PI/180)).toFixed(1)}`,A=x=>Math.max(-1,Math.min(1,x/sc))*90;
  const arc=(r,a,b,c,w)=>`<path d="M${P(r,a)}A${r} ${r} 0 0 1 ${P(r,b)}" fill="none" stroke="${c}" stroke-width="${w}"/>`;
  let g='<svg viewBox="0 0 200 130" preserveAspectRatio="xMidYMid meet">'+arc(80,-90,90,'var(--line)',10);
  if(lim&&lim<sc)g+=arc(80,-90,-A(lim),'var(--red)',10)+arc(80,A(lim),90,'var(--red)',10);
  for(let k=-2;k<=2;k++)g+=`<text x="${P(96,k*45).split(' ')[0]}" y="${+P(96,k*45).split(' ')[1]+4}" text-anchor="middle" font-size="11" fill="var(--muted)">${+(k*sc/2).toFixed(1)}</text>`;
  if(fin(v))g+=`<g class="s-${st}"><line x1="100" y1="105" x2="${P(70,A(v)).replace(' ','" y2="')}" stroke="currentColor" stroke-width="3"/><circle cx="100" cy="105" r="5" fill="currentColor"/></g>`;
  return g+`<text x="100" y="124" text-anchor="middle" font-size="13" fill="var(--text)">${title} ${fmt(v,2)}°</text></svg>`;
}
function renderMotion(){
  const s=state||{},m=s.motion||{},lat=m.latest,cap=m.cap437,ch=(svg,c)=>`<div class="chart${c?' '+c:''}">${svg}</div>`;
  const lm=k=>{const it=s.limits&&s.limits.items.find(i=>i.key===k);return it?it.limit:0;};
  const mr=(l,k,v,u)=>`<div class="row"><span class="lbl">${l}</span><span class="big s-${stat(s,k)}">${val(v,2,u)}</span></div>`;
  const set=!lat||lat.sensor_settled==null?['unknown','SETTLED —']:lat.sensor_settled?['green','SETTLED']:['amber','NOT SETTLED'];
  tile('m-now',2,'TANKER MOTION',s,'motion',mr('Pitch','PitchLimit',lat&&lat.pitch,'°')+mr('Roll','RollLimit',lat&&lat.roll,'°')+mr('Heave','HeaveLimit',lat&&lat.heave,'m')+
    `<div class="chips"><span class="chip s-${set[0]}">${set[1]}</span>${limChip(s,'PitchLimit','Pitch')}${limChip(s,'RollLimit','Roll')}${limChip(s,'HeaveLimit','Heave')}</div>`);
  const sc=k=>lm(k)?Math.max(5,Math.ceil(lm(k)*3)):20;
  tile('m-dials',2,'CLINOMETERS (limit sectors in red)',s,'motion',`<div class="row" style="justify-content:space-around"><div class="chart" style="width:48%">${dial('Pitch',lat&&lat.pitch,sc('PitchLimit'),lm('PitchLimit'),stat(s,'PitchLimit'))}</div>`+
    `<div class="chart" style="width:48%">${dial('Roll',lat&&lat.roll,sc('RollLimit'),lm('RollLimit'),stat(s,'RollLimit'))}</div></div>`);
  tile('m-cap',2,'CAP 437 MAXIMA',s,'motion',cap?`<table class="kv"><tr><td>Roll max / min</td><td>${fmt(cap.roll_max,2)} / ${fmt(cap.roll_min,2)} °</td></tr>`+
    `<tr><td>Pitch max / min</td><td>${fmt(cap.pitch_max,2)} / ${fmt(cap.pitch_min,2)} °</td></tr><tr><td>Max heave</td><td>${fmt(cap.max_heave,2)} m</td></tr>`+
    `<tr><td>Entries / minutes</td><td>${fin(cap.entries)?cap.entries:'—'} / ${fin(cap.minutes)?cap.minutes:'—'}</td></tr></table>`:'<div class="sub">CAP 437 —</div>');
  const hr=((m.history)||[]).map(p=>[Date.parse(p.time)/1000,p.pitch,p.roll,p.heave]);
  const bands=(k)=>lm(k)?[[lm(k),Infinity,'var(--red)'],[-Infinity,-lm(k),'var(--red)']]:[];
  tile('m-trend-incl',3,'PITCH / ROLL (°) · previous 60 s · limit bands',s,'motion',ch(chart2(hr,[{i:1,color:'var(--accent)',name:'Pitch'},{i:2,color:'var(--amber)',name:'Roll'}],
    {win:60,bands:bands('PitchLimit').concat(bands('RollLimit')),lims:limLines(s,['PitchLimit','RollLimit'])}),'tall'));
  tile('m-trend-heave',3,'HEAVE (m) · previous 60 s · limit band',s,'motion',ch(chart2(hr,[{i:3,color:'var(--accent)',name:'Heave'}],
    {win:60,bands:bands('HeaveLimit'),lims:limLines(s,['HeaveLimit'])}),'tall'));
  const st=m.statistics||{},w=st.window,lmn=st.last_minute,cell=(x,k)=>x?['min','avg','max'].map(f=>`<td>${fmt(x[k+'_'+f],2)}</td>`).join(''):'<td>—</td><td>—</td><td>—</td>';
  tile('m-stats',6,'WINDOW / LAST-MINUTE STATISTICS',s,'motion',`<table class="kv"><tr><th></th><th colspan="3">Window${w?' ('+esc(w.count)+')':''}</th><th colspan="3">Last minute${lmn?' ('+esc(lmn.count)+')':''}</th></tr>`+
    `<tr><th></th>${'<th>min</th><th>avg</th><th>max</th>'.repeat(2)}</tr>`+
    [['Pitch °','pitch'],['Roll °','roll'],['Heave m','heave']].map(([l,k])=>`<tr><td>${l}</td>${cell(w,k)}${cell(lmn,k)}</tr>`).join('')+'</table>');
}
function renderAll(){renderOverview();if(tab==='weather')renderWeather();if(tab==='waves')renderWaves();if(tab==='current')renderCurrent();if(tab==='motion')renderMotion();}
function renderHealth(s){
  document.getElementById('health').innerHTML=Object.keys(SRC).map(k=>{
    const stale=!s.stale||s.stale[k],age=SRC[k][1](s);
    return `<span class="chip${stale?' stale':''}">${SRC[k][0]}: ${stale?(fin(age)?'STALE · '+Math.round(age)+' s':'NO DATA'):'LIVE · '+Math.round(age)+' s'}</span>`;}).join('');
}
function renderOverview(){
  const s=state||{};
  const name=s.location_name||'MetRTGen2',flags=Object.values(s.stale||{});
  document.getElementById('title').textContent='MetOcean Overview · '+name;
  document.getElementById('sources-chip').textContent=`${flags.filter(x=>!x).length}/${flags.length||Object.keys(SRC).length} sources live`;
  renderLimits(s);renderCards(s);renderTrends(s,hist);renderHealth(s);
  document.getElementById('range-toggle').textContent=range==='3h'?'3 h':'24 h';
}
async function poll(){
  try{
    const r=await fetch('/api/modern',{cache:'no-store'});
    if(!r.ok)throw new Error('HTTP '+r.status);
    state=await r.json();
  }catch(e){state=null;}
  renderAll();
}
async function pollHistory(){
  try{
    const r=await fetch('/api/history/'+range,{cache:'no-store'});
    if(!r.ok)throw new Error('HTTP '+r.status);
    hist=await r.json();
  }catch(e){hist=null;}
  renderAll();
}
async function pollHist24(){
  if(tab!=='weather')return;
  try{
    const r=await fetch('/api/history/24h',{cache:'no-store'});
    if(!r.ok)throw new Error('HTTP '+r.status);
    hist24=await r.json();
  }catch(e){hist24=null;}
  renderAll();
}
let saved=null;try{saved=localStorage.getItem('theme');}catch(e){}
setTheme(saved==='light'?'light':'dark');
document.getElementById('theme-toggle').onclick=()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark');
document.getElementById('range-toggle').onclick=()=>{range=range==='3h'?'24h':'3h';pollHistory();};
document.querySelectorAll('nav button').forEach(b=>{b.onclick=()=>{location.hash=b.dataset.tab;};});
window.addEventListener('hashchange',setTab);
setTab();tick();poll();pollHistory();
setInterval(tick,1000);setInterval(poll,1000);setInterval(pollHistory,10000);setInterval(pollHist24,30000);
</script>
</body>
</html>
"""

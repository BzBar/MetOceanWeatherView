"""Modern web app shell served at / (PHASE3_DESIGN §1-§2): header, tabs, theme; page content comes later."""

MODERN_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MetOcean Overview</title>
<style>
:root{--bg:#0b1220;--panel:#121c2f;--text:#e6ebf4;--muted:#8a97ad;--line:#22304a;--accent:#009DD9;--navy:#0B2D71;--red:#E21836;--amber:#FAAB18;--green:#769231}
:root[data-theme="light"]{--bg:#f2f4f8;--panel:#ffffff;--text:#13203a;--muted:#5d6b84;--line:#d3d9e4}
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
main{padding:20px}
main[hidden]{display:none}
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
<main id="overview"></main>
<main id="weather" hidden></main>
<main id="waves" hidden></main>
<main id="current" hidden></main>
<main id="motion" hidden></main>
<script>
const TABS=['overview','weather','waves','current','motion'];
function setTheme(name){document.documentElement.dataset.theme=name;try{localStorage.setItem('theme',name);}catch(e){}}
function setTab(){
  const name=TABS.includes(location.hash.slice(1))?location.hash.slice(1):'overview';
  TABS.forEach(t=>{document.getElementById(t).hidden=t!==name;});
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===name));
}
function tick(){
  const now=new Date(),p=n=>String(n).padStart(2,'0');
  document.getElementById('clock').textContent=
    `${p(now.getUTCHours())}:${p(now.getUTCMinutes())} UTC (${p(now.getHours())}:${p(now.getMinutes())} local)`;
}
let state=null;
async function poll(){
  try{
    const r=await fetch('/api/modern',{cache:'no-store'});
    if(!r.ok)throw new Error('HTTP '+r.status);
    state=await r.json();
    document.getElementById('title').textContent='MetOcean Overview · '+(state.location_name||'MetRTGen2');
    const flags=Object.values(state.stale);
    document.getElementById('sources-chip').textContent=`${flags.filter(s=>!s).length}/${flags.length} sources live`;
  }catch(e){state=null;}
}
let saved=null;try{saved=localStorage.getItem('theme');}catch(e){}
setTheme(saved==='light'?'light':'dark');
document.getElementById('theme-toggle').onclick=()=>setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark');
document.querySelectorAll('nav button').forEach(b=>{b.onclick=()=>{location.hash=b.dataset.tab;};});
window.addEventListener('hashchange',setTab);
setTab();tick();poll();
setInterval(tick,1000);setInterval(poll,1000);
</script>
</body>
</html>
"""

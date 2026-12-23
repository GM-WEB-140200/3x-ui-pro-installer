#!/usr/bin/env python3
"""Generate original MediaBox cover site and self-contained network diagnostics."""
import argparse
import os
import sys

MEDIA_ROOT = "/var/www/mediabox"
DIAG_ROOT = "/var/www/netdiag"


def mediabox_html() -> str:
    return """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta content="width=device-width,initial-scale=1,viewport-fit=cover" name="viewport">
<meta name="color-scheme" content="dark">
<meta name="description" content="MediaBox — каталог фильмов, сериалов и аниме. Поиск, фильтры, рейтинги.">
<title>MediaBox — медиатека</title>
<style>
:root{--bg:#0d1117;--panel:#151b24;--line:#273242;--ink:#e8edf5;--dim:#8c99ad;--teal:#2dd4bf;--gold:#fbbf24}
*{box-sizing:border-box;margin:0;padding:0}
body{font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
a{color:inherit;text-decoration:none}
.topbar{position:sticky;top:0;z-index:20;background:#0d1117ee;border-bottom:1px solid var(--line);backdrop-filter:blur(10px)}
.topbar .row{max-width:1180px;margin:auto;padding:14px 20px;display:flex;align-items:center;gap:24px;flex-wrap:wrap}
.brand{font-size:20px;font-weight:800;letter-spacing:-.4px;display:flex;gap:9px;align-items:center}
.brand b{display:inline-grid;place-items:center;width:30px;height:30px;border-radius:8px;background:linear-gradient(135deg,#14b8a6,#0ea5e9);color:#04121a;font-size:15px}
.tabs{display:flex;gap:6px;flex-wrap:wrap}
.tabs button{background:transparent;border:1px solid transparent;color:var(--dim);padding:7px 13px;border-radius:99px;cursor:pointer;font:inherit;font-weight:600}
.tabs button:hover,.tabs button.on{color:var(--ink);background:var(--panel);border-color:var(--line)}
.find{margin-left:auto;display:flex;align-items:center;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:7px 11px}
.find input{background:none;border:0;color:var(--ink);outline:none;width:190px;font:inherit}
.hero{max-width:1180px;margin:26px auto 0;padding:0 20px}
.hero .card{position:relative;border-radius:18px;border:1px solid var(--line);min-height:290px;padding:34px;display:flex;flex-direction:column;justify-content:flex-end;overflow:hidden;
background:radial-gradient(circle at 85% 15%,#14b8a644,transparent 45%),linear-gradient(125deg,#13202e,#101824 60%,#151b24)}
.hero .kicker{color:var(--teal);font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;margin-bottom:10px}
.hero h1{font-size:clamp(28px,4vw,46px);line-height:1.1;max-width:620px;letter-spacing:-1px}
.hero p{color:var(--dim);max-width:540px;margin:10px 0 20px}
.cta{border:0;border-radius:10px;padding:11px 20px;font:inherit;font-weight:700;cursor:pointer;background:var(--teal);color:#05201d;align-self:flex-start}
.wrap{max-width:1180px;margin:32px auto 60px;padding:0 20px}
.head{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:16px;gap:12px;flex-wrap:wrap}
.head h2{font-size:20px}
.head span{color:var(--dim);font-size:13px}
.shelf{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:16px}
.item{background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden;cursor:pointer;transition:transform .2s,border-color .2s}
.item:hover{transform:translateY(-4px);border-color:var(--teal)}
.art{height:240px;position:relative;padding:12px;display:flex;align-items:flex-end}
.art .score{position:absolute;top:10px;right:10px;background:#080d14cc;border:1px solid var(--line);border-radius:7px;padding:2px 7px;color:var(--gold);font-size:12px;font-weight:700}
.art .kind{position:absolute;top:10px;left:10px;background:#080d14cc;border:1px solid var(--line);border-radius:7px;padding:2px 7px;font-size:11px;color:var(--dim)}
.art .mono{font-size:40px;font-weight:800;opacity:.85;letter-spacing:-2px}
.cap{padding:12px}
.cap h3{font-size:15px;margin-bottom:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cap small{color:var(--dim);font-size:12px}
footer{border-top:1px solid var(--line);padding:22px 20px;color:var(--dim);font-size:13px}
footer .row{max-width:1180px;margin:auto;display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap}
.viewer{position:fixed;inset:0;background:#05080cdd;display:none;place-items:center;padding:20px;z-index:50}
.viewer.open{display:grid}
.sheet{background:var(--panel);border:1px solid var(--line);border-radius:16px;max-width:660px;width:100%;overflow:hidden}
.stage{height:300px;display:grid;place-items:center;position:relative}
.stage button{width:66px;height:66px;border-radius:50%;border:2px solid #ffffff88;background:#ffffff1a;color:#fff;font-size:24px;cursor:pointer}
.meta{padding:18px 22px 22px}
.meta h2{margin-bottom:6px}
.meta p{color:var(--dim);font-size:14px;margin-bottom:14px}
.track{height:5px;background:var(--line);border-radius:99px;overflow:hidden}
.track i{display:block;height:100%;width:0;background:var(--teal)}
.shut{position:absolute;top:12px;right:14px;background:#0b1018cc;border:1px solid var(--line);color:var(--ink);border-radius:8px;width:32px;height:32px;cursor:pointer}
@media(max-width:620px){.find input{width:130px}.hero .card{padding:24px;min-height:240px}.art{height:195px}.stage{height:210px}}
</style>
</head>
<body>
<header class="topbar"><div class="row">
  <a class="brand" href="#"><b>▶</b>MediaBox</a>
  <nav class="tabs" id="tabs"></nav>
  <label class="find"><input id="q" type="search" placeholder="Найти тайтл..." autocomplete="off"></label>
</div></header>

<section class="hero"><div class="card">
  <div class="kicker">Выбор редакции · 4K</div>
  <h1>Кино, сериалы и аниме в одной медиатеке</h1>
  <p>Простой каталог с поиском, фильтрами по жанрам и рейтингами. Никаких лишних сервисов.</p>
  <button class="cta" id="featured">Смотреть подборку</button>
</div></section>

<main class="wrap">
  <div class="head"><h2 id="caption">Популярное</h2><span id="count"></span></div>
  <div class="shelf" id="shelf"></div>
</main>

<footer><div class="row"><span>MediaBox · медиа-каталог</span><span>Обновляется ежедневно</span></div></footer>

<div class="viewer" id="viewer"><div class="sheet">
  <button class="shut" id="shut">×</button>
  <div class="stage" id="stage"><button id="toggle">▶</button></div>
  <div class="meta"><h2 id="vt"></h2><p id="vd"></p><div class="track"><i id="bar"></i></div></div>
</div></div>

<script>
const CATALOG=[
 {t:"Северный ветер",k:"Фильмы",y:2026,r:"8.6",m:"2 ч 06 мин",g:"linear-gradient(140deg,#0f766e,#0ea5e9)",c:"СВ",d:"Экспедиция в высокие широты и тайна, скрытая во льдах."},
 {t:"Обратный отсчёт",k:"Фильмы",y:2025,r:"8.2",m:"1 ч 54 мин",g:"linear-gradient(140deg,#4338ca,#db2777)",c:"ОО",d:"Инженер получает сигнал из будущего за сутки до события."},
 {t:"Двор на окраине",k:"Сериалы",y:2026,r:"9.0",m:"8 серий",g:"linear-gradient(140deg,#7c2d12,#f59e0b)",c:"ДО",d:"Истории жителей одного двора, связанных давней тайной."},
 {t:"Бумажные следы",k:"Сериалы",y:2024,r:"8.7",m:"6 серий",g:"linear-gradient(140deg,#334155,#64748b)",c:"БС",d:"Архивариус расследует исчезновение целого выпуска газет."},
 {t:"Остров облаков",k:"Аниме",y:2025,r:"9.2",m:"12 серий",g:"linear-gradient(140deg,#0d9488,#a3e635)",c:"ОО",d:"Путешествие по парящим островам в поисках утраченного лета."},
 {t:"Механический дневник",k:"Аниме",y:2026,r:"8.9",m:"13 серий",g:"linear-gradient(140deg,#1e3a8a,#38bdf8)",c:"МД",d:"Юный мастер и старый робот в городе на краю пустыни."},
 {t:"Ночная волна",k:"Фильмы",y:2025,r:"8.0",m:"2 ч 11 мин",g:"linear-gradient(140deg,#155e75,#22d3ee)",c:"НВ",d:"Портовый город, радиоэфир и одна ночь без сна."},
 {t:"Тихий сигнал",k:"Сериалы",y:2026,r:"8.8",m:"10 серий",g:"linear-gradient(140deg,#581c87,#c084fc)",c:"ТС",d:"Связист ловит запрещённую частоту и начинает своё расследование."},
 {t:"Сад фонарей",k:"Аниме",y:2024,r:"8.5",m:"11 серий",g:"linear-gradient(140deg,#9a3412,#fb923c)",c:"СФ",d:"Праздник фонарей, который повторяется каждую весну."},
 {t:"Глубина",k:"Фильмы",y:2026,r:"8.4",m:"1 ч 48 мин",g:"linear-gradient(140deg,#0c4a6e,#38bdf8)",c:"ГЛ",d:"Океанская станция теряет связь с берегом."}
];
const KINDS=["Все","Фильмы","Сериалы","Аниме"];
let kind="Все", timer=null, ticks=0;
const el=id=>document.getElementById(id);
function draw(){
  const q=el('q').value.trim().toLowerCase();
  const rows=CATALOG.filter(x=>(kind==="Все"||x.k===kind)&&(!q||(x.t+x.d).toLowerCase().includes(q)));
  el('caption').textContent=kind==="Все"?"Популярное":kind;
  el('count').textContent=rows.length+" тайтлов";
  el('shelf').innerHTML=rows.map(x=>'<article class="item" data-title="'+x.t.replace(/"/g,'&quot;')+'">'+
   '<div class="art" style="background:'+x.g+'"><span class="kind">'+x.k+'</span><span class="score">★ '+x.r+'</span><span class="mono">'+x.c+'</span></div>'+
   '<div class="cap"><h3>'+x.t+'</h3><small>'+x.y+' · '+x.m+'</small></div></article>').join('')||
   '<p style="color:var(--dim)">Ничего не найдено.</p>';
  document.querySelectorAll('.item').forEach(n=>n.onclick=()=>show(n.dataset.title));
}
el('tabs').innerHTML=KINDS.map(k=>'<button data-kind="'+k+'"'+(k===kind?' class="on"':'')+'>'+k+'</button>').join('');
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{
  kind=b.dataset.kind;
  document.querySelectorAll('#tabs button').forEach(x=>x.classList.toggle('on',x===b));
  draw();
});
el('q').oninput=draw;
el('featured').onclick=()=>show(CATALOG[0].t);
function show(title){
  const x=CATALOG.find(v=>v.t===title)||CATALOG[0];
  el('vt').textContent=x.t+' ('+x.y+')'; el('vd').textContent=x.d;
  el('stage').style.background=x.g; el('viewer').classList.add('open');
  el('toggle').textContent='▶'; el('bar').style.width='0%'; ticks=0;
  clearInterval(timer); timer=null;
}
function hide(){el('viewer').classList.remove('open');clearInterval(timer);timer=null;}
el('shut').onclick=hide;
el('viewer').onclick=e=>{if(e.target===el('viewer'))hide();};
document.onkeydown=e=>{if(e.key==='Escape')hide();};
el('toggle').onclick=()=>{
  if(timer){clearInterval(timer);timer=null;el('toggle').textContent='▶';return;}
  el('toggle').textContent='❚❚';
  timer=setInterval(()=>{ticks++;el('bar').style.width=(ticks%100)+'%';},900);
};
draw();
</script>
</body>
</html>
"""


def diagnostics_html(diag_path: str, domain: str, ip: str) -> str:
    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8"><meta content="width=device-width,initial-scale=1" name="viewport">
<title>Network diagnostics</title>
<style>
body{{font:15px/1.5 system-ui,sans-serif;background:#0d1117;color:#e8edf5;margin:0;padding:28px}}
main{{max-width:820px;margin:auto}}
h1{{font-size:22px;margin-bottom:6px}} p{{color:#8c99ad}}
.card{{background:#151b24;border:1px solid #273242;border-radius:12px;padding:18px;margin:16px 0}}
button{{background:#2dd4bf;color:#05201d;border:0;border-radius:8px;padding:9px 16px;font:inherit;font-weight:700;cursor:pointer}}
pre{{background:#0b1018;padding:12px;border-radius:8px;overflow:auto;white-space:pre-wrap;font-size:12px}}
code{{color:#2dd4bf}}
</style>
</head>
<body><main>
<h1>Network diagnostics</h1>
<p>Node: <code>{domain}</code> · IPv4: <code>{ip}</code></p>
<div class="card"><h2>MTR trace</h2><button id="run">Run MTR</button><pre id="out">Press Run MTR</pre></div>
<div class="card"><h2>Download check</h2><button id="dl">Test 100 MB</button><pre id="speed">Idle</pre></div>
</main>
<script>
const P='{diag_path}api/';
document.getElementById('run').onclick=async()=>{{
 const o=document.getElementById('out');o.textContent='Running...';
 try{{const r=await fetch(P+'mtr?host=1.1.1.1');o.textContent=await r.text();}}
 catch(e){{o.textContent='Error: '+e;}}
}};
document.getElementById('dl').onclick=async()=>{{
 const o=document.getElementById('speed');o.textContent='Testing...';
 const t0=performance.now();
 try{{const r=await fetch('{diag_path}downloads/test-100m.bin');await r.arrayBuffer();
 const s=(performance.now()-t0)/1000;o.textContent=(100/s).toFixed(1)+' MB/s ('+s.toFixed(1)+' s)';}}
 catch(e){{o.textContent='Error: '+e;}}
}};
</script>
</body></html>
"""


def diag_backend(port: str, diag_path: str) -> str:
    return f"""#!/usr/bin/env python3
\"\"\"Lightweight diagnostics API: MTR trace, client IP and Clash YAML rendering.\"\"\"
import http.server
import json
import os
import subprocess
import urllib.parse

PORT = {port}
DIAG_PREFIX = {diag_path!r}
CLASH_TPL = "/var/www/subpage/clash.yaml.tpl"


class Handler(http.server.BaseHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/mtr":
            host = urllib.parse.parse_qs(url.query).get("host", ["1.1.1.1"])[0]
            if not all(c in "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-" for c in host):
                return self._json(400, {{"error": "invalid host"}})
            try:
                out = subprocess.check_output(
                    ["mtr", "-rw", "-c", "5", host], text=True, timeout=60, stderr=subprocess.STDOUT
                )
            except Exception as exc:
                out = f"mtr error: {{exc}}"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(out.encode())
            return
        if url.path == "/ip":
            return self._json(200, {{"ip": self.client_address[0]}})
        if url.path == "/clash":
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
"""


def apply():
    os.makedirs(MEDIA_ROOT, exist_ok=True)
    os.makedirs(f"{DIAG_ROOT}/downloads", exist_ok=True)
    os.makedirs("/var/www/subpage", exist_ok=True)
    with open(f"{MEDIA_ROOT}/index.html", "w", encoding="utf-8") as fh:
        fh.write(mediabox_html())
    with open(f"{DIAG_ROOT}/index.html", "w", encoding="utf-8") as fh:
        fh.write(diagnostics_html(env("DIAG_PATH"), env("PRIMARY_DOMAIN"), env("SERVER_IPV4", "")))
    backend = "/usr/local/lib/xui-diag/diag_api.py"
    os.makedirs(os.path.dirname(backend), exist_ok=True)
    with open(backend, "w", encoding="utf-8") as fh:
        fh.write(diag_backend(env("PORT_MTR"), env("DIAG_PATH")))
    os.chmod(backend, 0o755)
    print("assets: MediaBox + diagnostics written")


def dry_run():
    docs = [mediabox_html(), diagnostics_html("/net-test/", "example.com", "192.0.2.1"),
            diag_backend("9999", "/net-test/")]
    assert "<!doctype html>" in docs[0] and "<!doctype html>" in docs[1] and "ThreadingHTTPServer" in docs[2]
    assert "http://" not in docs[0] and "https://" not in docs[0], "MediaBox must be asset-free"
    print(f"assets: {len(docs)} documents generated and validated (MediaBox asset-free), OK")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--apply", action="store_true")
    group.add_argument("--dry-run", action="store_true")
    ap.parse_args()
    (apply if "--apply" in sys.argv else dry_run)()

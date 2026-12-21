"""Page HTML de l'interface web (autonome, sans dépendance externe)."""

INDEX_HTML = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>repo-agent</title>
<style>
:root { --bg:#fafafa; --fg:#1b1b1f; --card:#fff; --line:#dcdce2; --accent:#4f46e5; --muted:#6b6b76; --tool:#f1f0ff; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#131316; --fg:#ececf1; --card:#1c1c21; --line:#33333b; --accent:#8b83ff; --muted:#9a9aa6; --tool:#25243a; }
}
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.55 system-ui, sans-serif; display:flex; flex-direction:column; height:100vh; }
header { padding:12px 18px; border-bottom:1px solid var(--line); display:flex; gap:12px; align-items:center; }
header h1 { font-size:16px; margin:0; }
header small { color:var(--muted); }
#log { flex:1; overflow-y:auto; padding:18px; display:flex; flex-direction:column; gap:12px; max-width:860px; width:100%; margin:0 auto; }
.msg { padding:10px 14px; border-radius:12px; border:1px solid var(--line); background:var(--card); white-space:pre-wrap; word-wrap:break-word; }
.user { align-self:flex-end; background:var(--accent); color:#fff; border-color:var(--accent); max-width:80%; }
.tool { font:12px ui-monospace, monospace; color:var(--muted); background:var(--tool); border-style:dashed; }
.error { border-color:#d33; color:#d33; }
form { display:flex; gap:8px; padding:14px 18px; border-top:1px solid var(--line); max-width:860px; width:100%; margin:0 auto; }
textarea { flex:1; resize:none; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:var(--card); color:var(--fg); font:inherit; }
button { padding:0 18px; border-radius:10px; border:0; background:var(--accent); color:#fff; font:inherit; cursor:pointer; }
button:disabled { opacity:.5; cursor:wait; }
</style>
</head>
<body>
<header><h1>🤖 repo-agent</h1><small id="info"></small></header>
<div id="log"></div>
<form id="form">
  <textarea id="input" rows="2" placeholder="Posez une question sur le projet… (Entrée pour envoyer)" autofocus></textarea>
  <button id="send">Envoyer</button>
</form>
<script>
const log = document.getElementById('log'), input = document.getElementById('input'),
      send = document.getElementById('send'), form = document.getElementById('form');
const params = new URLSearchParams(location.search);
let token = params.get('token') || sessionStorage.getItem('ra_token') || '';
if (token) sessionStorage.setItem('ra_token', token);
if (params.has('token')) history.replaceState(null, '', location.pathname);
let sessionId = null;

function add(cls, text) {
  const d = document.createElement('div');
  d.className = 'msg ' + cls; d.textContent = text;
  log.appendChild(d); log.scrollTop = log.scrollHeight; return d;
}
async function ask(message) {
  add('user', message);
  let current = null;
  send.disabled = true;
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', ...(token ? {Authorization: 'Bearer ' + token} : {})},
      body: JSON.stringify({message, session_id: sessionId})
    });
    if (!res.ok) { add('error', 'Erreur ' + res.status + ' : ' + ((await res.json().catch(() => ({}))).error || '')); return; }
    const reader = res.body.getReader(), dec = new TextDecoder(); let buf = '';
    for (;;) {
      const {value, done} = await reader.read(); if (done) break;
      buf += dec.decode(value, {stream: true});
      let i;
      while ((i = buf.indexOf('\\n\\n')) >= 0) {
        const line = buf.slice(0, i).replace(/^data: /, ''); buf = buf.slice(i + 2);
        const ev = JSON.parse(line);
        if (ev.type === 'text') { current = current || add('', ''); current.textContent += ev.text; }
        else if (ev.type === 'tool') { current = null; add('tool', '🔧 ' + ev.name + ' ' + JSON.stringify(ev.input)); }
        else if (ev.type === 'error') { add('error', ev.message); }
        else if (ev.type === 'done') { sessionId = ev.session_id; document.getElementById('info').textContent = 'session ' + sessionId; }
        log.scrollTop = log.scrollHeight;
      }
    }
  } catch (e) { add('error', String(e)); }
  finally { send.disabled = false; input.focus(); }
}
form.addEventListener('submit', e => { e.preventDefault(); const m = input.value.trim(); if (m && !send.disabled) { input.value = ''; ask(m); } });
input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
fetch('/api/health').then(r => r.json()).then(h => { document.getElementById('info').textContent = h.model; }).catch(() => {});
</script>
</body>
</html>
"""

#!/usr/bin/env python3
"""Apex Council Web UI — professional consulting workspace."""

import sys
import json
import secrets
import traceback
import threading
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse, quote
from html import escape

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from apex_council.config import settings
from apex_council.graph.workflow import run_council
from apex_council.agents.specialists import list_available_agent_ids, BUILTIN
from apex_council.utils.memory import load_client_memory, get_relevant_memory
from apex_council.utils.metering import usage_summary
from apex_council.utils.custom_agents import load_custom_agents, add_custom_agent, remove_custom_agent
from apex_council.utils.export import (
    generate_markdown_report, generate_json_report, save_report,
    apply_summary_depth, DEPTHS,
)
from apex_council.utils.branding import load_brand, save_brand
from apex_council.utils.playbooks import load_playbooks, get_playbook, add_playbook
from apex_council.utils.deliverables import list_deliverables, DELIVERABLES
from apex_council.utils.security import (
    verify_password, csrf_token, csrf_ok, rate_limit, hash_password,
)
from apex_council.utils.workspace import (
    list_clients, add_engagement, get_engagement, add_comment,
    approve_engagement, create_share_token, resolve_share, add_kpi,
    load_client, list_versions,
)

PORT = 8765

def get_sid(handler) -> str:
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith("apex_sid="):
            return part.split("=", 1)[1]
    return ""


def set_sid_header(sid: str) -> dict:
    return {"Set-Cookie": f"apex_sid={sid}; Path=/; HttpOnly; SameSite=Lax"}


def csrf_field(sid: str) -> str:
    tok = csrf_token(settings.session_secret, sid or "anon")
    return f'<input type="hidden" name="csrf" value="{tok}">'



SESSIONS = {}
LAST_RESULTS = {}
JOBS = {}

STYLE = """
:root {
  --bg:#0b1220; --card:#141c2b; --text:#e8eef7; --muted:#8b9bb4;
  --accent:#5b9fd4; --ok:#3ecf8e; --border:#243044; --err:#f07178; --soft:#1a2435;
}
[data-theme="light"] {
  --bg:#f4f6f9; --card:#ffffff; --text:#1a2332; --muted:#5c6b80;
  --accent:#2b7bbf; --ok:#1a9c5b; --border:#d5dde8; --err:#c0392b; --soft:#eef2f7;
}
* { box-sizing:border-box; }
body { margin:0; font-family:"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--text); line-height:1.6; }
.wrap { max-width:960px; margin:0 auto; padding:28px 18px 80px; }
h1 { font-size:1.55rem; margin:0 0 4px; font-weight:650; }
.sub { color:var(--muted); margin:0 0 12px; font-size:0.95rem; }
nav { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:16px; align-items:center; }
nav a { color:var(--muted); text-decoration:none; font-size:0.86rem; padding:6px 11px; border-radius:8px; }
nav a:hover, nav a.active { color:var(--text); background:var(--soft); }
.card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:20px; margin-bottom:14px; }
label { display:block; font-size:0.8rem; color:var(--muted); margin-bottom:5px; font-weight:500; }
textarea,input,select { width:100%; background:var(--bg); border:1px solid var(--border); color:var(--text);
  border-radius:10px; padding:10px 12px; font:inherit; margin-bottom:12px; }
textarea { min-height:96px; resize:vertical; }
.row { display:grid; grid-template-columns:1fr 1fr 1fr; gap:10px; }
.row2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
@media(max-width:720px){ .row,.row2{ grid-template-columns:1fr; } }
button,.btn { background:var(--accent); color:#fff; border:none; border-radius:10px; padding:10px 16px;
  font-weight:600; cursor:pointer; font-size:0.92rem; text-decoration:none; display:inline-block; }
button.secondary,.btn.secondary { background:transparent; color:var(--text); border:1px solid var(--border); }
button:disabled { opacity:0.55; }
.pill { display:inline-block; background:var(--soft); color:var(--muted); font-size:0.72rem; padding:3px 10px;
  border-radius:999px; margin-bottom:10px; border:1px solid var(--border); }
.checks { display:flex; flex-wrap:wrap; gap:8px 14px; margin-bottom:12px; }
.checks label { display:inline-flex; align-items:center; gap:6px; color:var(--text); font-size:0.85rem; margin:0; }
.report { white-space:pre-wrap; word-break:break-word; background:var(--bg); border-radius:12px; padding:16px;
  border:1px solid var(--border); font-size:0.9rem; }
.meta { color:var(--muted); font-size:0.88rem; }
.ok { color:var(--ok); } .err { color:var(--err); }
table { width:100%; border-collapse:collapse; font-size:0.87rem; }
th,td { border:1px solid var(--border); padding:8px 10px; text-align:left; }
th { background:var(--bg); color:var(--muted); }
.status-line { display:flex; align-items:center; gap:8px; color:var(--muted); font-size:0.9rem; }
.status-dot { width:8px; height:8px; border-radius:50%; background:var(--ok); }
h2 { font-size:1.05rem; margin:0 0 10px; }
h3 { font-size:0.92rem; margin:14px 0 8px; color:var(--muted); }
.onboard { border-left:3px solid var(--accent); padding-left:12px; }
.kbd { font-size:0.75rem; border:1px solid var(--border); padding:1px 6px; border-radius:4px; color:var(--muted); }
"""


def check_auth(handler) -> str:
    if not settings.auth_enabled:
        return "anonymous"
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith("apex_session="):
            return SESSIONS.get(part.split("=", 1)[1], "")
    return ""


def page(title, body, user="", active=""):
    brand = load_brand()
    def nl(href, label, key):
        return f'<a class="{"active" if active==key else ""}" href="{href}">{label}</a>'
    auth = ""
    if settings.auth_enabled:
        auth = f'<a href="/logout">Logout ({escape(user)})</a>' if user else '<a href="/login">Login</a>'
    return f"""<!DOCTYPE html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · {escape(brand.get('firm_name','Apex Council'))}</title>
<style>{STYLE}</style>
<script>
(function(){{var t=localStorage.getItem('apex_theme');if(t)document.documentElement.setAttribute('data-theme',t);}})();
function toggleTheme(){{var c=document.documentElement.getAttribute('data-theme')==='light'?'dark':'light';
document.documentElement.setAttribute('data-theme',c==='dark'?'':c);localStorage.setItem('apex_theme',c==='dark'?'':c);}}
document.addEventListener('keydown',function(e){{
  if(e.target && ['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)) return;
  if(e.key==='n') location.href='/';
  if(e.key==='h') location.href='/history';
  if(e.key==='w') location.href='/workspace';
  if(e.key==='t') toggleTheme();
}});
</script></head><body><div class="wrap">
<header>
  <h1>{escape(brand.get('firm_name','Apex Council'))}</h1>
  <p class="sub">{escape(brand.get('tagline','Clear answers from a team of specialists'))}</p>
  <nav>
    {nl('/','Home','run')}
    {nl('/workspace','Workspace','workspace')}
    {nl('/history','History','history')}
    {nl('/playbooks','Playbooks','playbooks')}
    {nl('/agents','Team','agents')}
    {nl('/brand','Brand','brand')}
    {nl('/usage','Usage','usage')}
    <a href="#" onclick="toggleTheme();return false;">Theme</a>
    {auth}
  </nav>
</header>
{body}
<p class="meta" style="margin-top:24px">Shortcuts: <span class="kbd">n</span> new · <span class="kbd">w</span> workspace · <span class="kbd">h</span> history · <span class="kbd">t</span> theme</p>
</div></body></html>"""


def progress_page(user, job_id):
    body = f"""
    <div class="card">
      <h2>Working</h2>
      <div class="status-line"><span class="status-dot"></span> <span id="status">Starting…</span></div>
      <ul id="log" class="meta" style="line-height:1.8"></ul>
    </div>
    <script>
    const jobId="{job_id}";
    async function tick(){{
      try{{
        const r=await fetch("/api/progress?id="+jobId); const j=await r.json();
        document.getElementById("status").textContent=j.message||j.status||"…";
        document.getElementById("log").innerHTML=(j.events||[]).map(e=>"<li>"+e+"</li>").join("");
        if(j.status==="done"&&j.result_key){{ location="/result?key="+encodeURIComponent(j.result_key); return; }}
        if(j.status==="error"){{ document.getElementById("status").textContent="Error: "+(j.error||""); return; }}
      }}catch(e){{}}
      setTimeout(tick,600);
    }}
    tick();
    </script>"""
    return page("Working", body, user, "run")


def run_form(user, prefill=None, sid="anon"):
    prefill = prefill or {}
    agents = list_available_agent_ids()
    default_on = set(settings.agent_list())
    checks = "".join(
        f'<label><input type="checkbox" name="agents" value="{a}" {"checked" if a in default_on else ""}> {a}</label>'
        for a in agents if a != "orchestrator"
    )
    dopts = "".join(
        f'<option value="{k}" {"selected" if prefill.get("deliverable")==k else ""}>{escape(v)}</option>'
        for k, v in list_deliverables()
    )
    playbooks = load_playbooks()
    popts = '<option value="">— none —</option>' + "".join(
        f'<option value="{escape(p["id"])}">{escape(p["name"])}</option>' for p in playbooks
    )
    onboard = """
    <div class="card onboard" id="onboard">
      <h2>Welcome — quick setup</h2>
      <ol class="meta">
        <li>Describe the client problem (or pick a playbook)</li>
        <li>Add intake details for better recommendations</li>
        <li>Choose deliverable type and specialists</li>
        <li>Download or share the result when ready</li>
      </ol>
      <button type="button" class="secondary" onclick="localStorage.setItem('apex_onboard','1');document.getElementById('onboard').style.display='none'">Got it</button>
    </div>
    <script>if(localStorage.getItem('apex_onboard'))document.getElementById('onboard').style.display='none';</script>
    """
    mode = "Offline demo" if settings.demo_mode else "Live"
    body = f"""
    {onboard}
    <div class="card">
      <span class="pill">{mode}</span>
      <form method="POST" action="/run" id="form">
        {csrf_field(sid)}
        <label>Playbook (optional)</label>
        <select name="playbook" id="playbook" onchange="applyPlaybook()">
          {popts}
        </select>
        <label>What do you need help with?</label>
        <textarea name="problem" id="problem" required>{escape(prefill.get('problem',''))}</textarea>
        <label>Background</label>
        <textarea name="context" id="context">{escape(prefill.get('context',''))}</textarea>
        <h3>Case intake</h3>
        <div class="row">
          <div><label>Industry</label><input name="industry" value="{escape(prefill.get('industry',''))}" placeholder="B2B SaaS"></div>
          <div><label>Team size</label><input name="team_size" value="{escape(prefill.get('team_size',''))}" placeholder="45"></div>
          <div><label>ARR / revenue</label><input name="arr" value="{escape(prefill.get('arr',''))}" placeholder="$4.2M"></div>
        </div>
        <div class="row2">
          <div><label>Primary goal</label><input name="goal" value="{escape(prefill.get('goal',''))}" placeholder="Cut handle time 30%"></div>
          <div><label>Constraint</label><input name="constraint" value="{escape(prefill.get('constraint',''))}" placeholder="No new headcount"></div>
        </div>
        <div class="row">
          <div><label>Client ID</label><input name="client_id" value="{escape(prefill.get('client_id',''))}" placeholder="acme"></div>
          <div><label>Deliverable</label><select name="deliverable">{dopts}</select></div>
          <div><label>How thorough?</label>
            <select name="rounds"><option value="1">Quick</option><option value="2" selected>Standard</option><option value="3">Thorough</option></select>
          </div>
        </div>
        <div class="row2">
          <div><label>Mode</label><select name="demo"><option value="1">Demo</option><option value="0">Live</option></select></div>
          <div><label>Specialists</label><div class="checks">{checks}</div></div>
        </div>
        <label><input type="checkbox" name="hitl" value="1"> Ask me before finalizing if the team disagrees</label><br><br>
        <button type="submit" id="btn">Get recommendation</button>
      </form>
    </div>
    <script>
    const PLAYBOOKS = {json.dumps({p['id']: p for p in playbooks})};
    function applyPlaybook(){{
      const id=document.getElementById('playbook').value; const p=PLAYBOOKS[id]; if(!p) return;
      document.getElementById('problem').value=p.problem||'';
      document.getElementById('context').value=p.context||'';
      const d=document.querySelector('[name=deliverable]'); if(p.deliverable&&d) d.value=p.deliverable;
    }}
    document.getElementById('form').onsubmit=function(){{
      var b=document.getElementById('btn'); b.disabled=true; b.textContent='Working…';
    }};
    </script>
    """
    return page("Home", body, user, "run")


def result_page(user, key, stored, sid="anon"):
    csrf = csrf_field(sid)
    synthesis = stored.get("synthesis", "")
    preview = apply_summary_depth(synthesis, "summary")
    assumptions = stored.get("assumptions") or []
    dissent = stored.get("dissent") or ""
    citations = stored.get("citations") or []
    client_id = stored.get("client_id") or ""
    eng_id = stored.get("eng_id") or ""
    approved = stored.get("approved", False)
    comments = stored.get("comments") or []
    share = stored.get("share_token")

    ass_html = "".join(f"<li>{escape(a)}</li>" for a in assumptions) or "<li class='meta'>None listed</li>"
    cit_html = "".join(f"<li>{escape(c)}</li>" for c in citations) or "<li class='meta'>No external sources this run</li>"
    com_html = "".join(
        f"<li><strong>{escape(c.get('author',''))}</strong>: {escape(c.get('text',''))} <span class='meta'>{escape((c.get('ts') or '')[:16])}</span></li>"
        for c in comments
    ) or "<li class='meta'>No comments yet</li>"

    body = f"""
    <div class="card">
      <div class="status-line"><span class="status-dot"></span>
        Ready{" · Approved" if approved else ""} · {escape((stored.get("deliverable") or "strategy_memo").replace("_"," "))}
      </div>
      <h2>Recommendation</h2>
      <div class="report">{escape(preview)}</div>
    </div>
    <div class="card">
      <h2>Assumptions</h2><ul>{ass_html}</ul>
      <h3>Where the team differed</h3>
      <p class="meta">{escape(dissent)}</p>
      <h3>Sources</h3><ul>{cit_html}</ul>
    </div>
    <div class="card">
      <h2>Download</h2>
      <form method="POST" action="/download">
        {csrf}
        <input type="hidden" name="key" value="{escape(key)}">
        <div class="row2">
          <div><label>Detail level</label>
            <select name="depth">
              <option value="shallow">Shallow</option>
              <option value="light">Light</option>
              <option value="summary" selected>Summary</option>
              <option value="deep">Deep</option>
            </select></div>
          <div><label>Process notes</label>
            <select name="include_process">
              <option value="0" selected>No — clean client version</option>
              <option value="1">Yes — internal</option>
            </select></div>
        </div>
        <label>Formats</label>
        <div class="checks">
          <label><input type="checkbox" name="fmt" value="md" checked> Markdown</label>
          <label><input type="checkbox" name="fmt" value="pdf" checked> PDF</label>
          <label><input type="checkbox" name="fmt" value="txt"> Text</label>
          <label><input type="checkbox" name="fmt" value="json"> JSON</label>
          <label><input type="checkbox" name="fmt" value="notion"> Notion paste</label>
        </div>
        <button type="submit">Download</button>
        <a class="btn secondary" href="/">New request</a>
      </form>
      <p class="meta" style="margin-top:10px">Notion: download “Notion paste” and paste into a Notion page. Google Docs: open Markdown and paste.</p>
    </div>
    <div class="card">
      <h2>Review & share</h2>
      <form method="POST" action="/comment" style="margin-bottom:12px">
        {csrf}
        <input type="hidden" name="key" value="{escape(key)}">
        <label>Comment</label>
        <input name="text" placeholder="Internal note before client send…">
        <button type="submit" class="secondary">Add comment</button>
      </form>
      <ul>{com_html}</ul>
      <form method="POST" action="/approve" style="display:inline">
        {csrf}
        <input type="hidden" name="key" value="{escape(key)}">
        <button type="submit">{"Approved ✓" if approved else "Mark approved for client"}</button>
      </form>
      <form method="POST" action="/share" style="display:inline;margin-left:8px">
        {csrf}
        <input type="hidden" name="key" value="{escape(key)}">
        <button type="submit" class="secondary">Create share link</button>
      </form>
      {f'<p class="meta">Share: <code>/share/{escape(share)}</code></p>' if share else ''}
      {f'<p><a class="btn secondary" href="/continue?client={escape(client_id)}">Continue client</a></p>' if client_id else ''}
    </div>
    """
    return page("Result", body, user, "run")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[web] {args[0]}")

    def _send(self, html, code=200, headers=None, raw=None, content_type="text/html; charset=utf-8"):
        data = raw if raw is not None else html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _read_form(self):
        n = int(self.headers.get("Content-Length", 0))
        return parse_qs(self.rfile.read(n).decode("utf-8"))

    def do_GET(self):
        path = urlparse(self.path).path
        user = check_auth(self)
        sid = get_sid(self)
        extra_headers = None
        if not sid:
            sid = secrets.token_hex(16)
            extra_headers = set_sid_header(sid)
        self._sid = sid

        # Public share page (no auth)
        if path.startswith("/share/"):
            token = path.split("/share/", 1)[-1].strip("/")
            return self._share_view(token)

        if settings.auth_enabled and not user and path not in ("/login",):
            return self._send(self._login())

        if path == "/login":
            return self._send(self._login())
        if path == "/logout":
            return self._send(self._login(), headers={"Set-Cookie": "apex_session=; Path=/; Max-Age=0"})
        if path == "/api/progress":
            return self._api_progress()
        if path == "/progress":
            jid = (parse_qs(urlparse(self.path).query).get("id") or [""])[0]
            return self._send(progress_page(user, jid))
        if path == "/result":
            key = (parse_qs(urlparse(self.path).query).get("key") or [""])[0]
            stored = LAST_RESULTS.get(key)
            if not stored:
                return self._send(page("Result", "<div class='card'><p class='err'>Expired. Run again.</p></div>", user))
            return self._send(result_page(user, key, stored, sid))
        if path == "/workspace":
            return self._workspace(user)
        if path == "/history":
            return self._history(user)
        if path == "/playbooks":
            return self._playbooks(user)
        if path == "/agents":
            return self._agents(user)
        if path == "/brand":
            return self._brand(user)
        if path == "/usage":
            body = f"<div class='card'><h2>Usage</h2><pre class='report'>{escape(json.dumps(usage_summary(), indent=2))}</pre></div>"
            return self._send(page("Usage", body, user, "usage"))
        if path.startswith("/continue"):
            cid = (parse_qs(urlparse(self.path).query).get("client") or [""])[0]
            mem = load_client_memory(cid) if cid else {}
            rec = (mem.get("open_recommendations") or ["Continue prior work"])[0]
            return self._send(run_form(user, {
                "client_id": cid,
                "problem": f"Follow-up: {rec}",
                "context": get_relevant_memory(cid)[:1200] if cid else "",
            }))
        if path.startswith("/files/"):
            return self._serve_file(path)
        return self._send(run_form(user, sid=sid), headers=extra_headers)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self._read_form()
        sid = get_sid(self) or secrets.token_hex(16)
        self._sid = sid
        # CSRF check for all POST except login (login issues cookie first)
        if path != "/login":
            token = (data.get("csrf") or [""])[0]
            if not csrf_ok(settings.session_secret, sid, token):
                return self._send(page("Forbidden", "<div class='card'><p class='err'>Invalid or missing CSRF token. Reload the page and try again.</p></div>", check_auth(self)), 403)
        if path == "/login":
            users = settings.parse_users()
            u = (data.get("username") or [""])[0]
            p = (data.get("password") or [""])[0]
            if u in users and verify_password(p, users[u]):
                token = secrets.token_hex(16)
                SESSIONS[token] = u
                sid = secrets.token_hex(16)
                html = run_form(u, sid=sid)
                data = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Set-Cookie", f"apex_session={token}; Path=/; HttpOnly; SameSite=Lax")
                self.send_header("Set-Cookie", f"apex_sid={sid}; Path=/; HttpOnly; SameSite=Lax")
                self.end_headers()
                self.wfile.write(data)
                return
            return self._send(self._login("Invalid credentials"))

        user = check_auth(self)
        if settings.auth_enabled and not user:
            return self._send(self._login())

        routes = {
            "/run": self._run,
            "/download": self._download,
            "/comment": self._comment,
            "/approve": self._approve,
            "/share": self._share_create,
            "/agents/add": self._agent_add,
            "/agents/remove": self._agent_remove,
            "/brand/save": self._brand_save,
            "/playbooks/add": self._playbook_add,
            "/kpi/add": self._kpi_add,
        }
        fn = routes.get(path)
        if fn:
            return fn(data, user)
        return self._send(page("404", "<div class='card'><p>Not found</p></div>", user), 404)

    def _login(self, err=""):
        body = f"""<div class="card"><h2>Sign in</h2>
        {'<p class="err">'+escape(err)+'</p>' if err else ''}
        <form method="POST" action="/login">
          <label>Username</label><input name="username" required>
          <label>Password</label><input name="password" type="password" required>
          <button type="submit">Continue</button>
        </form></div>"""
        return page("Sign in", body)

    def _api_progress(self):
        jid = (parse_qs(urlparse(self.path).query).get("id") or [""])[0]
        job = JOBS.get(jid) or {"status": "unknown", "events": [], "message": "Unknown job"}
        payload = json.dumps(job).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _run(self, data, user):
        # Rate limit by user + IP-ish
        ip = self.client_address[0] if self.client_address else "unknown"
        ok, msg = rate_limit(f"run:{(user or 'anon')}:{ip}", limit=settings.rate_limit_run, window_sec=settings.rate_limit_window)
        if not ok:
            return self._send(page("Slow down", f"<div class='card'><p class='err'>{escape(msg)}</p></div>", user), 429)
        problem = (data.get("problem") or [""])[0].strip()
        if not problem:
            return self._send(page("Home", "<div class='card'><p class='err'>Please describe the problem.</p></div>", user))
        context = (data.get("context") or [""])[0].strip()
        client_id = (data.get("client_id") or [""])[0].strip() or None
        rounds = int((data.get("rounds") or ["2"])[0] or 2)
        demo = (data.get("demo") or ["1"])[0] == "1"
        hitl = (data.get("hitl") or [""])[0] == "1"
        agents = data.get("agents") or settings.agent_list()
        deliverable = (data.get("deliverable") or ["strategy_memo"])[0]
        intake = {
            "industry": (data.get("industry") or [""])[0].strip(),
            "team_size": (data.get("team_size") or [""])[0].strip(),
            "arr": (data.get("arr") or [""])[0].strip(),
            "goal": (data.get("goal") or [""])[0].strip(),
            "constraint": (data.get("constraint") or [""])[0].strip(),
        }

        job_id = secrets.token_hex(8)
        JOBS[job_id] = {"status": "running", "message": "Starting…", "events": ["Queued"], "result_key": None, "error": None}

        def worker():
            events = ["Queued"]
            def on_progress(msg, payload):
                events.append(msg)
                JOBS[job_id] = {"status": "running", "message": msg, "events": list(events[-30:]), "result_key": None, "error": None}
            try:
                if demo:
                    settings.demo_mode = True
                result = run_council(
                    problem=problem, client_context=context, max_rounds=rounds,
                    client_id=client_id, force_demo=demo, agent_ids=list(agents),
                    hitl=hitl, user=user or "web", notify=False, on_progress=on_progress,
                    deliverable=deliverable, intake=intake,
                )
                key = secrets.token_hex(8)
                eng_id = None
                if client_id:
                    eng = add_engagement(
                        client_id, problem, result.get("final_synthesis", ""),
                        deliverable=deliverable, score=result.get("consensus_score") or 0,
                        assumptions=result.get("assumptions") or [],
                        dissent=result.get("dissent") or "",
                        citations=result.get("citations") or [],
                        intake=intake,
                    )
                    eng_id = eng.get("id")
                LAST_RESULTS[key] = {
                    "problem": problem, "context": context, "client_id": client_id,
                    "synthesis": result.get("final_synthesis", ""),
                    "votes": result.get("votes", {}), "score": result.get("consensus_score", 0),
                    "rounds": result.get("current_round", 0),
                    "debate_history": result.get("debate_history", []),
                    "evaluation": result.get("evaluation", {}),
                    "assumptions": result.get("assumptions") or [],
                    "dissent": result.get("dissent") or "",
                    "citations": result.get("citations") or [],
                    "deliverable": deliverable, "intake": intake,
                    "eng_id": eng_id, "approved": False, "comments": [], "share_token": None,
                }
                events.append("Done")
                JOBS[job_id] = {"status": "done", "message": "Done", "events": list(events[-30:]), "result_key": key, "error": None}
            except Exception as e:
                JOBS[job_id] = {"status": "error", "message": "Error", "events": list(events[-30:]), "result_key": None, "error": str(e)}

        threading.Thread(target=worker, daemon=True).start()
        return self._send(progress_page(user, job_id))

    def _download(self, data, user):
        key = (data.get("key") or [""])[0]
        depth = (data.get("depth") or ["summary"])[0]
        include_process = (data.get("include_process") or ["0"])[0] == "1"
        fmts = data.get("fmt") or ["md"]
        stored = LAST_RESULTS.get(key)
        if not stored:
            return self._send(page("Download", "<div class='card'><p class='err'>Session expired.</p></div>", user))
        if depth not in DEPTHS:
            depth = "summary"
        md = generate_markdown_report(
            problem=stored["problem"], final_synthesis=stored["synthesis"],
            votes=stored.get("votes") or {}, consensus_score=stored.get("score") or 0,
            debate_history=stored.get("debate_history") or [],
            client_context=stored.get("context") or "", client_id=stored.get("client_id"),
            rounds=stored.get("rounds") or 0, depth=depth, include_process=include_process,
            assumptions=stored.get("assumptions"), dissent=stored.get("dissent") or "",
            citations=stored.get("citations"), deliverable=stored.get("deliverable") or "strategy_memo",
            intake=stored.get("intake"),
        )
        saved = save_report(md, formats=[f for f in fmts if f != "json"])
        if "json" in fmts:
            saved.update(save_report(generate_json_report(
                stored["problem"], stored["synthesis"], depth,
                stored.get("client_id"), stored.get("score") or 0,
            ), formats=["json"]))
        links = "".join(f'<li><a class="btn secondary" href="/files/{quote(p.name)}">{escape(p.name)}</a></li>' for p in saved.values())
        body = f"<div class='card'><h2>Your files</h2><ul>{links}</ul><p><a class='btn' href='/'>Home</a></p></div>"
        self._send(page("Download", body, user))

    def _comment(self, data, user):
        key = (data.get("key") or [""])[0]
        text = (data.get("text") or [""])[0].strip()
        stored = LAST_RESULTS.get(key)
        if stored and text:
            stored.setdefault("comments", []).append({"author": user or "user", "text": text, "ts": __import__("datetime").datetime.now().isoformat()})
            if stored.get("client_id") and stored.get("eng_id"):
                add_comment(stored["client_id"], stored["eng_id"], user or "user", text)
        return self._send(result_page(user, key, stored or {}, getattr(self, '_sid', 'anon')))

    def _approve(self, data, user):
        key = (data.get("key") or [""])[0]
        stored = LAST_RESULTS.get(key)
        if stored:
            stored["approved"] = True
            if stored.get("client_id") and stored.get("eng_id"):
                approve_engagement(stored["client_id"], stored["eng_id"])
        return self._send(result_page(user, key, stored or {}, getattr(self, '_sid', 'anon')))

    def _share_create(self, data, user):
        key = (data.get("key") or [""])[0]
        stored = LAST_RESULTS.get(key)
        if stored and stored.get("client_id") and stored.get("eng_id"):
            token = create_share_token(stored["client_id"], stored["eng_id"])
            stored["share_token"] = token
        return self._send(result_page(user, key, stored or {}, getattr(self, '_sid', 'anon')))

    def _share_view(self, token):
        ref = resolve_share(token)
        if not ref:
            return self._send(page("Share", "<div class='card'><p class='err'>Link invalid or expired.</p></div>"))
        eng = ref["engagement"]
        body = f"""<div class="card">
          <span class="pill">Shared view</span>
          <h2>{escape(ref['client_id'])}</h2>
          <p class="meta">{escape(eng.get('problem','')[:300])}</p>
          <div class="report">{escape(apply_summary_depth(eng.get('synthesis',''),'summary'))}</div>
        </div>"""
        return self._send(page("Shared", body))

    def _workspace(self, user):
        csrf = csrf_field(getattr(self, '_sid', 'anon'))
        sid = getattr(self, '_sid', 'anon')
        clients = list_clients()
        rows = "".join(
            f"<tr><td>{escape(c['client_id'])}</td><td>{c['engagements']}</td><td>{c['approved']}</td>"
            f"<td>{escape((c.get('last') or '')[:16])}</td>"
            f"<td><a class='btn secondary' href='/continue?client={escape(c['client_id'])}'>Open</a></td></tr>"
            for c in clients
        ) or "<tr><td colspan='5'>No clients yet — run with a Client ID</td></tr>"
        body = f"""<div class="card"><h2>Client workspace</h2>
        <table><tr><th>Client</th><th>Engagements</th><th>Approved</th><th>Last</th><th></th></tr>{rows}</table></div>
        <div class="card"><h2>Add KPI</h2>
        <form method="POST" action="/kpi/add" class="row">{csrf}
          <div><label>Client ID</label><input name="client_id" required></div>
          <div><label>KPI name</label><input name="name" required placeholder="Handle time"></div>
          <div><label>Target</label><input name="target" required placeholder="-30% in 90 days"></div>
          <div style="grid-column:1/-1"><button type="submit">Save KPI</button></div>
        </form></div>"""
        self._send(page("Workspace", body, user, "workspace"))

    def _history(self, user):
        return self._workspace(user)

    def _playbooks(self, user):
        csrf = csrf_field(getattr(self, '_sid', 'anon'))
        sid = getattr(self, '_sid', 'anon')
        items = load_playbooks()
        lis = "".join(f"<li><strong>{escape(p['name'])}</strong> — {escape(p.get('deliverable',''))} "
                      f"<a href='/?playbook={escape(p['id'])}'>Use</a></li>" for p in items)
        body = f"""<div class="card"><h2>Playbooks</h2><ul>{lis}</ul></div>
        <div class="card"><h2>Save playbook</h2>
        <form method="POST" action="/playbooks/add">
          {csrf}
          <div class="row"><div><label>ID</label><input name="id" required></div>
          <div><label>Name</label><input name="name" required></div>
          <div><label>Deliverable</label><input name="deliverable" value="strategy_memo"></div></div>
          <label>Problem template</label><textarea name="problem" required></textarea>
          <label>Context template</label><textarea name="context"></textarea>
          <button type="submit">Save</button>
        </form></div>"""
        self._send(page("Playbooks", body, user, "playbooks"))

    def _playbook_add(self, data, user):
        add_playbook({
            "id": (data.get("id") or [""])[0],
            "name": (data.get("name") or [""])[0],
            "problem": (data.get("problem") or [""])[0],
            "context": (data.get("context") or [""])[0],
            "deliverable": (data.get("deliverable") or ["strategy_memo"])[0],
        })
        return self._playbooks(user)

    def _agents(self, user):
        csrf = csrf_field(getattr(self, '_sid', 'anon'))
        sid = getattr(self, '_sid', 'anon')
        builtin = ", ".join(k for k in BUILTIN if k != "orchestrator")
        custom = load_custom_agents()
        parts = []
        for a in custom:
            parts.append(
                "<li>%s (%s) <form style='display:inline' method='POST' action='/agents/remove'>%s"
                "<input type='hidden' name='id' value='%s'>"
                "<button class='secondary' type='submit'>Remove</button></form></li>" % (
                    escape(a.get("name") or ""),
                    escape(a.get("id") or ""),
                    csrf,
                    escape(a.get("id") or ""),
                )
            )
        clist = "".join(parts)
        body = f"""<div class="card"><h2>Core team</h2><p class="meta">{escape(builtin)}</p></div>
        <div class="card"><h2>Custom</h2><ul>{clist or '<li class="meta">None</li>'}</ul>
        <form method="POST" action="/agents/add">
          {csrf}
          <div class="row"><div><label>ID</label><input name="id" required></div>
          <div><label>Name</label><input name="name" required></div>
          <div><label>Role</label><input name="role" required></div></div>
          <label>Instructions</label><textarea name="prompt" required></textarea>
          <button type="submit">Add</button>
        </form></div>"""
        self._send(page("Team", body, user, "agents"))

    def _agent_add(self, data, user):
        add_custom_agent((data.get("id") or [""])[0], (data.get("name") or [""])[0],
                         (data.get("role") or [""])[0], (data.get("prompt") or [""])[0])
        return self._agents(user)

    def _agent_remove(self, data, user):
        remove_custom_agent((data.get("id") or [""])[0])
        return self._agents(user)

    def _brand(self, user):
        csrf = csrf_field(getattr(self, '_sid', 'anon'))
        sid = getattr(self, '_sid', 'anon')
        b = load_brand()
        body = f"""<div class="card"><h2>Brand settings</h2>
        <form method="POST" action="/brand/save">
          {csrf}
          <div class="row2">
            <div><label>Firm name</label><input name="firm_name" value="{escape(b.get('firm_name',''))}"></div>
            <div><label>Tagline</label><input name="tagline" value="{escape(b.get('tagline',''))}"></div>
          </div>
          <label>Footer</label><input name="footer" value="{escape(b.get('footer',''))}">
          <button type="submit">Save brand</button>
        </form>
        <p class="meta">Branding appears on reports and the header.</p></div>"""
        self._send(page("Brand", body, user, "brand"))

    def _brand_save(self, data, user):
        save_brand({
            "firm_name": (data.get("firm_name") or [""])[0],
            "tagline": (data.get("tagline") or [""])[0],
            "footer": (data.get("footer") or [""])[0],
        })
        return self._brand(user)

    def _kpi_add(self, data, user):
        add_kpi((data.get("client_id") or [""])[0], (data.get("name") or [""])[0], (data.get("target") or [""])[0])
        return self._workspace(user)

    def _serve_file(self, path):
        name = Path(path.split("/files/", 1)[-1]).name
        fp = Path("reports") / name
        if not fp.exists():
            return self._send(page("Missing", "<div class='card'><p>Not found</p></div>"), 404)
        data = fp.read_bytes()
        ctype = "application/octet-stream"
        if name.endswith(".md"):
            ctype = "text/markdown; charset=utf-8"
        elif name.endswith(".txt"):
            ctype = "text/plain; charset=utf-8"
        elif name.endswith(".json"):
            ctype = "application/json"
        elif name.endswith(".pdf"):
            ctype = "application/pdf"
        self._send("", raw=data, content_type=ctype,
                   headers={"Content-Disposition": f'attachment; filename="{name}"'})


def main():
    if not settings.openai_api_key:
        settings.demo_mode = True
    print(f"Apex Council → http://127.0.0.1:{PORT}")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

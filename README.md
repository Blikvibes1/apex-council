# Apex Council v2.3.1
### Full multi-agent AI consulting system

Parallel analysis → debate → vote → synthesize → eval → export (MD/PDF)  
Offline demo **or** live LLM. CLI + Web UI. Docker-ready.

---

## Features

| Area | Capabilities |
|------|----------------|
| Core | Parallel agents, debate, voting, consensus, self-critique |
| Tools | Web search (stdlib fallback), calculate, fetch URL, multi-step tool loop |
| Memory | Multi-turn client memory, profile, open recs, thread, TF-IDF RAG |
| Quality | Eval checklist (grade A–D), debate metrics |
| Export | Markdown + pure-Python PDF |
| Web UI | Run form, progress, history, continue-client, agent builder, usage |
| Auth | Optional username/password sessions |
| Notify | Slack webhook + SMTP email |
| Metering | Per-user run/token estimates |
| Roster | Enable/disable agents; custom agents via JSON/CLI/UI |
| Models | Per-agent model routing via env |
| HITL | Pause / inject guidance when consensus fails |
| Deploy | Hardened Docker (non-root, healthcheck) |
| Live progress | Web UI polls job status while agents run |
| Tests | `python -m unittest discover -s tests` |
| PDF | Headers, footers, page numbers |

---

## Quick start

```bash
cd Apex_Council

# Offline demo (no installs required)
python main.py demo

# Web UI
python web.py
# → http://127.0.0.1:8765

# Custom run
python main.py run "Your problem" --demo --client acme --agents auditor,forecaster,ideator

# Docker
docker compose up --build
```

---

## CLI commands

```bash
python main.py demo
python main.py run "problem" [--demo] [--client ID] [--agents a,b] [--hitl] [--notify]
python main.py agents
python main.py memory CLIENT_ID
python main.py usage
python main.py add-agent ID NAME ROLE "system prompt"
python main.py version
```

---

## Web UI routes

- `/` — run council (roster, HITL, notify)
- `/history` — client sessions + **Continue**
- `/agents` — built-in + custom agent builder
- `/usage` — metering summary
- `/login` — auth when `AUTH_ENABLED=true`

---

## Layout

```
Apex_Council/
├── main.py / web.py
├── Dockerfile / docker-compose.yml
├── apex_council/
│   ├── agents/   graph/   prompts/   utils/
│   └── config.py
├── logs/  reports/  memory/  data/
└── requirements.txt
```

---

**Python 3.10+ · Demo needs no packages · Live: pip install langchain langchain-openai**


## Professional features (v2.3)

Branding, case intake, deliverable types, client workspace, share links, comments, approval, playbooks, assumptions/dissent, KPI tracking, onboarding, shortcuts, theme toggle, Notion export.

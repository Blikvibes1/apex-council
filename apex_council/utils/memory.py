"""
Persistent multi-turn client memory for Apex Council.
Stores profile, sessions, open recommendations, and key insights.
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

MEMORY_DIR = Path("memory")
MEMORY_DIR.mkdir(exist_ok=True)


def _client_file(client_id: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in client_id)
    return MEMORY_DIR / f"{safe}.json"


def _empty(client_id: str) -> Dict[str, Any]:
    return {
        "client_id": client_id,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "profile": {
            "company": "",
            "industry": "",
            "size": "",
            "stack": [],
            "notes": "",
        },
        "sessions": [],
        "open_recommendations": [],   # still active / not yet done
        "key_insights": [],
        "thread": [],                 # short running narrative for multi-turn
    }


def load_client_memory(client_id: str) -> Dict[str, Any]:
    path = _client_file(client_id)
    if not path.exists():
        return _empty(client_id)
    with open(path) as f:
        data = json.load(f)
    # Backfill new fields for older files
    base = _empty(client_id)
    for k, v in base.items():
        data.setdefault(k, v)
    if "profile" in data:
        for pk, pv in base["profile"].items():
            data["profile"].setdefault(pk, pv)
    return data


def save_client_memory(client_id: str, data: Dict[str, Any]) -> None:
    data["updated_at"] = datetime.now().isoformat()
    with open(_client_file(client_id), "w") as f:
        json.dump(data, f, indent=2)


def update_profile(client_id: str, **fields) -> None:
    """Update company profile fields (company, industry, size, stack, notes)."""
    mem = load_client_memory(client_id)
    for k, v in fields.items():
        if k in mem["profile"] and v is not None:
            mem["profile"][k] = v
    save_client_memory(client_id, mem)


def add_session_summary(
    client_id: str,
    problem: str,
    consensus_score: float,
    summary: str,
    key_recommendations: Optional[List[str]] = None,
) -> None:
    mem = load_client_memory(client_id)
    recs = key_recommendations or _extract_recommendations(summary)

    mem["sessions"].append({
        "timestamp": datetime.now().isoformat(),
        "problem": problem,
        "consensus_score": consensus_score,
        "summary": summary[:2500],
        "key_recommendations": recs[:8],
    })
    mem["sessions"] = mem["sessions"][-25:]

    # Merge into open recommendations (dedupe roughly)
    existing = {r.lower().strip() for r in mem.get("open_recommendations", [])}
    for r in recs:
        if r.lower().strip() not in existing:
            mem.setdefault("open_recommendations", []).append(r)
            existing.add(r.lower().strip())
    mem["open_recommendations"] = mem["open_recommendations"][-15:]

    # Thread: short running log
    mem.setdefault("thread", []).append({
        "ts": datetime.now().isoformat()[:16],
        "problem": problem[:160],
        "score": consensus_score,
        "takeaway": (summary[:220].replace("\n", " ") + "..."),
    })
    mem["thread"] = mem["thread"][-12:]

    # Key insights: pull short strong lines
    for line in summary.splitlines():
        line = line.strip()
        if any(k in line.lower() for k in ("waste", "roi", "payback", "do not", "recommend", "phase")):
            if len(line) > 40 and line not in mem["key_insights"]:
                mem["key_insights"].append(line[:240])
    mem["key_insights"] = mem["key_insights"][-20:]

    save_client_memory(client_id, mem)


def _extract_recommendations(text: str) -> List[str]:
    recs = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("- ", "* ", "• ")) and len(s) > 25:
            recs.append(s.lstrip("-*• ").strip())
        elif s.lower().startswith(("phase ", "do:", "authorize", "start with")):
            recs.append(s)
    return recs[:8]


def get_relevant_memory(client_id: str, max_sessions: int = 4) -> str:
    """Return a rich context string for agent prompts (multi-turn aware)."""
    mem = load_client_memory(client_id)
    parts = [f"Client ID: {client_id}"]

    prof = mem.get("profile") or {}
    if any(prof.get(k) for k in ("company", "industry", "size", "stack", "notes")):
        parts.append("Profile:")
        if prof.get("company"):
            parts.append(f"  Company: {prof['company']}")
        if prof.get("industry"):
            parts.append(f"  Industry: {prof['industry']}")
        if prof.get("size"):
            parts.append(f"  Size: {prof['size']}")
        if prof.get("stack"):
            stack = prof["stack"] if isinstance(prof["stack"], str) else ", ".join(prof["stack"])
            parts.append(f"  Stack: {stack}")
        if prof.get("notes"):
            parts.append(f"  Notes: {prof['notes']}")

    sessions = mem.get("sessions") or []
    parts.append(f"Past sessions: {len(sessions)}")
    for s in sessions[-max_sessions:]:
        parts.append(
            f"\n— {s.get('timestamp', '')[:10]} | score {s.get('consensus_score', 0):.2f}\n"
            f"  Problem: {s.get('problem', '')[:200]}\n"
            f"  Summary: {s.get('summary', '')[:350]}"
        )
        if s.get("key_recommendations"):
            parts.append("  Recs: " + "; ".join(s["key_recommendations"][:3]))

    if mem.get("open_recommendations"):
        parts.append("\nOpen recommendations (still active):")
        for r in mem["open_recommendations"][-8:]:
            parts.append(f"  • {r}")

    if mem.get("key_insights"):
        parts.append("\nKey insights:")
        for i in mem["key_insights"][-6:]:
            parts.append(f"  • {i}")

    if mem.get("thread"):
        parts.append("\nRecent thread:")
        for t in mem["thread"][-5:]:
            parts.append(f"  [{t.get('ts')}] {t.get('problem', '')} → {t.get('takeaway', '')}")

    return "\n".join(parts)


def mark_recommendation_done(client_id: str, text_match: str) -> bool:
    """Remove an open recommendation containing text_match (case-insensitive)."""
    mem = load_client_memory(client_id)
    before = len(mem.get("open_recommendations", []))
    mem["open_recommendations"] = [
        r for r in mem.get("open_recommendations", [])
        if text_match.lower() not in r.lower()
    ]
    save_client_memory(client_id, mem)
    return len(mem["open_recommendations"]) < before

"""Multi-client workspace, versions, approval, comments, shares, KPIs."""
import json
import secrets
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional

DATA = Path("data/workspace")
DATA.mkdir(parents=True, exist_ok=True)


def _client_path(client_id: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in client_id)[:80]
    return DATA / f"{safe}.json"


def load_client(client_id: str) -> Dict[str, Any]:
    p = _client_path(client_id)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return {
        "client_id": client_id,
        "created": datetime.now().isoformat(),
        "engagements": [],
        "kpis": [],
        "notes": "",
    }


def save_client(data: Dict[str, Any]) -> None:
    cid = data.get("client_id") or "unknown"
    p = _client_path(cid)
    p.write_text(json.dumps(data, indent=2))


def list_clients() -> List[Dict[str, Any]]:
    out = []
    for p in sorted(DATA.glob("*.json")):
        if p.name == "shares.json":
            continue
        try:
            d = json.loads(p.read_text())
            eng = d.get("engagements") or []
            out.append({
                "client_id": d.get("client_id", p.stem),
                "engagements": len(eng),
                "last": (eng[-1].get("timestamp") if eng else ""),
                "approved": sum(1 for e in eng if e.get("approved")),
            })
        except Exception:
            continue
    return out


def add_engagement(
    client_id: str,
    problem: str,
    synthesis: str,
    deliverable: str = "strategy_memo",
    score: float = 0.0,
    assumptions: Optional[List[str]] = None,
    dissent: str = "",
    citations: Optional[List[str]] = None,
    intake: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    data = load_client(client_id)
    versions = [e for e in data["engagements"] if e.get("problem") == problem]
    version = len(versions) + 1
    entry = {
        "id": secrets.token_hex(6),
        "timestamp": datetime.now().isoformat(),
        "problem": problem,
        "synthesis": synthesis,
        "deliverable": deliverable,
        "score": score,
        "version": version,
        "approved": False,
        "comments": [],
        "assumptions": assumptions or [],
        "dissent": dissent,
        "citations": citations or [],
        "intake": intake or {},
        "share_token": None,
    }
    data["engagements"].append(entry)
    save_client(data)
    return entry


def get_engagement(client_id: str, eng_id: str) -> Optional[Dict[str, Any]]:
    data = load_client(client_id)
    for e in data.get("engagements") or []:
        if e.get("id") == eng_id:
            return e
    return None


def update_engagement(client_id: str, eng_id: str, **fields) -> Optional[Dict[str, Any]]:
    data = load_client(client_id)
    for e in data.get("engagements") or []:
        if e.get("id") == eng_id:
            e.update(fields)
            save_client(data)
            return e
    return None


def add_comment(client_id: str, eng_id: str, author: str, text: str) -> bool:
    data = load_client(client_id)
    for e in data.get("engagements") or []:
        if e.get("id") == eng_id:
            e.setdefault("comments", []).append({
                "author": author,
                "text": text,
                "ts": datetime.now().isoformat(),
            })
            save_client(data)
            return True
    return False


def approve_engagement(client_id: str, eng_id: str) -> bool:
    return update_engagement(client_id, eng_id, approved=True) is not None


def create_share_token(client_id: str, eng_id: str) -> Optional[str]:
    token = secrets.token_urlsafe(16)
    if update_engagement(client_id, eng_id, share_token=token):
        # index token
        idx = DATA / "shares.json"
        shares = {}
        if idx.exists():
            try:
                shares = json.loads(idx.read_text())
            except Exception:
                shares = {}
        shares[token] = {"client_id": client_id, "eng_id": eng_id}
        idx.write_text(json.dumps(shares, indent=2))
        return token
    return None


def resolve_share(token: str) -> Optional[Dict[str, Any]]:
    idx = DATA / "shares.json"
    if not idx.exists():
        return None
    try:
        shares = json.loads(idx.read_text())
    except Exception:
        return None
    ref = shares.get(token)
    if not ref:
        return None
    eng = get_engagement(ref["client_id"], ref["eng_id"])
    if not eng:
        return None
    return {"client_id": ref["client_id"], "engagement": eng}


def add_kpi(client_id: str, name: str, target: str, status: str = "open") -> None:
    data = load_client(client_id)
    data.setdefault("kpis", []).append({
        "name": name,
        "target": target,
        "status": status,
        "ts": datetime.now().isoformat(),
    })
    save_client(data)


def list_versions(client_id: str, problem_prefix: str = "") -> List[Dict[str, Any]]:
    data = load_client(client_id)
    eng = data.get("engagements") or []
    if problem_prefix:
        eng = [e for e in eng if problem_prefix.lower() in (e.get("problem") or "").lower()]
    return sorted(eng, key=lambda e: (e.get("problem") or "", e.get("version") or 0))

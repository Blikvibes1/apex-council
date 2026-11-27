"""Usage metering — track runs, tokens estimate, per-user stats."""

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional

METER_PATH = Path("data/usage.json")
METER_PATH.parent.mkdir(parents=True, exist_ok=True)


def _load() -> Dict[str, Any]:
    if not METER_PATH.exists():
        return {"runs": [], "users": {}}
    try:
        return json.loads(METER_PATH.read_text())
    except Exception:
        return {"runs": [], "users": {}}


def _save(data: Dict[str, Any]) -> None:
    METER_PATH.parent.mkdir(parents=True, exist_ok=True)
    METER_PATH.write_text(json.dumps(data, indent=2))


def record_run(
    user: str = "anonymous",
    client_id: Optional[str] = None,
    problem: str = "",
    agents: int = 0,
    rounds: int = 0,
    demo: bool = True,
    consensus_score: float = 0.0,
    chars_out: int = 0,
) -> None:
    data = _load()
    # rough token estimate ~4 chars/token
    tokens_est = max(1, chars_out // 4)
    entry = {
        "ts": datetime.now().isoformat(),
        "user": user,
        "client_id": client_id,
        "problem": problem[:120],
        "agents": agents,
        "rounds": rounds,
        "demo": demo,
        "consensus_score": consensus_score,
        "chars_out": chars_out,
        "tokens_est": tokens_est,
    }
    data.setdefault("runs", []).append(entry)
    data["runs"] = data["runs"][-500:]
    u = data.setdefault("users", {}).setdefault(user, {"runs": 0, "tokens_est": 0})
    u["runs"] += 1
    u["tokens_est"] += tokens_est
    u["last_run"] = entry["ts"]
    _save(data)


def usage_summary(user: Optional[str] = None) -> Dict[str, Any]:
    data = _load()
    runs = data.get("runs", [])
    if user:
        runs = [r for r in runs if r.get("user") == user]
        u = data.get("users", {}).get(user, {})
        return {"user": user, "runs": u.get("runs", 0), "tokens_est": u.get("tokens_est", 0), "recent": runs[-10:]}
    return {
        "total_runs": len(data.get("runs", [])),
        "users": data.get("users", {}),
        "recent": data.get("runs", [])[-15:],
    }

"""Custom agent builder — define new specialists via JSON."""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional

CUSTOM_PATH = Path("data/custom_agents.json")
CUSTOM_PATH.parent.mkdir(parents=True, exist_ok=True)


def load_custom_agents() -> List[Dict[str, Any]]:
    if not CUSTOM_PATH.exists():
        return []
    try:
        return json.loads(CUSTOM_PATH.read_text())
    except Exception:
        return []


def save_custom_agents(agents: List[Dict[str, Any]]) -> None:
    CUSTOM_PATH.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_PATH.write_text(json.dumps(agents, indent=2))


def add_custom_agent(
    agent_id: str,
    name: str,
    role: str,
    system_prompt: str,
    temperature: float = 0.5,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    agents = load_custom_agents()
    agents = [a for a in agents if a.get("id") != agent_id]
    entry = {
        "id": agent_id,
        "name": name,
        "role": role,
        "system_prompt": system_prompt,
        "temperature": temperature,
        "model": model,
    }
    agents.append(entry)
    save_custom_agents(agents)
    return entry


def remove_custom_agent(agent_id: str) -> bool:
    agents = load_custom_agents()
    new = [a for a in agents if a.get("id") != agent_id]
    if len(new) == len(agents):
        return False
    save_custom_agents(new)
    return True


def get_custom_agent(agent_id: str) -> Optional[Dict[str, Any]]:
    for a in load_custom_agents():
        if a.get("id") == agent_id:
            return a
    return None

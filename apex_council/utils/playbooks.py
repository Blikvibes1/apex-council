"""Saved playbooks / prompt templates."""
import json
from pathlib import Path
from typing import List, Dict, Any, Optional

PATH = Path("data/playbooks.json")

DEFAULTS = [
    {
        "id": "cs_overload",
        "name": "Customer Success overload",
        "problem": "Our customer success team is drowning in tickets, response times are slipping, and churn risk is rising. Design a practical AI-enabled intervention.",
        "context": "B2B SaaS. Mixed tools (CRM + helpdesk + docs). Leadership wants ROI within two quarters.",
        "deliverable": "strategy_memo",
    },
    {
        "id": "pricing_redesign",
        "name": "Pricing redesign",
        "problem": "Our pricing is outdated and sales discounting is eroding margin. Propose a clearer packaging and pricing strategy.",
        "context": "Subscription business. Three tiers. High discount variance.",
        "deliverable": "pricing_proposal",
    },
    {
        "id": "ops_risk",
        "name": "Operational risk brief",
        "problem": "We need a clear view of operational risks in our delivery process and what to fix first.",
        "context": "Growing headcount. Process debt. Limited instrumentation.",
        "deliverable": "risk_brief",
    },
    {
        "id": "90_day_roadmap",
        "name": "90-day roadmap",
        "problem": "Build a 90-day execution roadmap to improve retention and reduce support load.",
        "context": "Prioritize speed to value and measurable KPIs.",
        "deliverable": "roadmap",
    },
]


def load_playbooks() -> List[Dict[str, Any]]:
    if not PATH.exists():
        save_playbooks(DEFAULTS)
        return list(DEFAULTS)
    try:
        return json.loads(PATH.read_text())
    except Exception:
        return list(DEFAULTS)


def save_playbooks(items: List[Dict[str, Any]]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(items, indent=2))


def add_playbook(item: Dict[str, Any]) -> None:
    items = load_playbooks()
    items = [p for p in items if p.get("id") != item.get("id")]
    items.append(item)
    save_playbooks(items)


def get_playbook(pid: str) -> Optional[Dict[str, Any]]:
    for p in load_playbooks():
        if p.get("id") == pid:
            return p
    return None

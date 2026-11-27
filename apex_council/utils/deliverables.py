"""Deliverable type templates that shape the final report structure."""

DELIVERABLES = {
    "strategy_memo": {
        "label": "Strategy memo",
        "sections": [
            "Executive diagnosis",
            "Critical gaps",
            "Recommended strategy",
            "Implementation pathway",
            "ROI & metrics",
            "Guardrails",
            "Next move",
        ],
        "instruction": "Write a crisp executive strategy memo. Prioritize decisions, tradeoffs, and a clear next move.",
    },
    "roadmap": {
        "label": "90-day roadmap",
        "sections": [
            "Outcome targets",
            "Workstreams",
            "30/60/90 milestones",
            "Owners & dependencies",
            "Risks",
            "Success metrics",
            "First-week actions",
        ],
        "instruction": "Write an execution roadmap with 30/60/90 milestones, owners, and measurable outcomes.",
    },
    "risk_brief": {
        "label": "Risk brief",
        "sections": [
            "Risk landscape",
            "Top risks (ranked)",
            "Early warning signals",
            "Mitigations",
            "Residual risk",
            "Monitoring plan",
            "Immediate actions",
        ],
        "instruction": "Write a risk brief. Rank risks by impact and likelihood. Be specific about mitigations.",
    },
    "pricing_proposal": {
        "label": "Pricing proposal",
        "sections": [
            "Commercial diagnosis",
            "Packaging options",
            "Price architecture",
            "Discount policy",
            "Migration path",
            "Revenue impact",
            "Go-to-market next steps",
        ],
        "instruction": "Write a commercial pricing proposal with packaging, guardrails, and migration steps.",
    },
}


def deliverable_prompt_block(deliverable: str) -> str:
    d = DELIVERABLES.get(deliverable) or DELIVERABLES["strategy_memo"]
    secs = "\n".join(f"- {s}" for s in d["sections"])
    return f"Deliverable type: {d['label']}\n{d['instruction']}\nStructure sections:\n{secs}\n"


def list_deliverables():
    return [(k, v["label"]) for k, v in DELIVERABLES.items()]

from typing import Dict, List, Any
import re

def compute_debate_metrics(initial_analyses, revised_positions, votes, debate_history) -> Dict[str, Any]:
    metrics = {
        "num_agents": len(initial_analyses),
        "num_rounds": len(debate_history),
        "yes_votes": sum(1 for v in votes.values() if v.get("agree")),
        "no_votes": sum(1 for v in votes.values() if not v.get("agree")),
        "avg_score": 0.0,
        "position_change_estimate": {},
    }
    scores = [v.get("score", 0.5) for v in votes.values()]
    if scores:
        metrics["avg_score"] = sum(scores) / len(scores)

    for name in initial_analyses:
        initial = initial_analyses.get(name, "")
        revised = revised_positions.get(name, "")
        len_change = abs(len(revised) - len(initial)) / max(len(initial), 1)
        iw = set(re.findall(r"\w+", initial.lower()))
        rw = set(re.findall(r"\w+", revised.lower()))
        word_diff = len(iw.symmetric_difference(rw)) / max(len(iw), 1)
        metrics["position_change_estimate"][name] = round(min(1.0, len_change * 0.4 + word_diff * 0.6), 3)
    return metrics


def format_metrics(m: Dict[str, Any]) -> str:
    lines = [
        f"Agents: {m['num_agents']} | Rounds: {m['num_rounds']}",
        f"Votes: {m['yes_votes']} YES / {m['no_votes']} NO | Avg Score: {m['avg_score']:.2f}",
        "Position change (0=none, 1=major):",
    ]
    for n, s in m.get("position_change_estimate", {}).items():
        lines.append(f"  - {n}: {s:.2f}")
    return "\n".join(lines)

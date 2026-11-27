"""Simple quality eval checklist for final deliverables."""

import re
from typing import Dict, Any


def evaluate_deliverable(text: str, problem: str = "") -> Dict[str, Any]:
    t = text.lower()
    checks = {
        "has_diagnosis": bool(re.search(r"diagnosis|current state|bottleneck|waste", t)),
        "has_roi_or_numbers": bool(re.search(r"\d+%|\$\d|\d+\s*month|roi|payback", t)),
        "has_implementation_path": bool(re.search(r"phase|pathway|implement|week|roadmap", t)),
        "has_do_and_dont": bool(re.search(r"do not|don't|do's|dos and|guardrail", t)),
        "has_next_action": bool(re.search(r"next move|recommend|authorize|this week|immediate", t)),
        "specific_not_vague": len(re.findall(r"\d+", text)) >= 3,
        "adequate_length": len(text) >= 800,
        "addresses_problem": any(w in t for w in problem.lower().split()[:6]) if problem else True,
    }
    score = sum(1 for v in checks.values() if v) / max(len(checks), 1)
    grade = "A" if score >= 0.85 else "B" if score >= 0.7 else "C" if score >= 0.5 else "D"
    return {
        "checks": checks,
        "score": round(score, 2),
        "grade": grade,
        "passed": score >= 0.7,
        "summary": f"Eval {grade} ({score:.0%}) — " + ", ".join(
            k for k, v in checks.items() if not v
        ) or "all checks passed",
    }

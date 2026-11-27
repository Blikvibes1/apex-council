"""Council runner with progress callback + professional metadata."""

from typing import Optional, Dict, Any, List, Callable
from ..config import settings
from .nodes import (
    initial_analysis,
    debate_round,
    voting_round,
    human_review,
    synthesize,
)

ProgressCb = Optional[Callable[[str, Dict[str, Any]], None]]


def _emit(cb: ProgressCb, event: str, state: Dict[str, Any]) -> None:
    if not cb:
        return
    try:
        cb(event, {
            "phase": state.get("phase"),
            "round": state.get("current_round"),
            "progress": list(state.get("progress") or []),
            "consensus_score": state.get("consensus_score"),
            "message": event,
        })
    except Exception:
        pass


def run_council(
    problem: str,
    client_context: str = "",
    max_rounds: int = None,
    client_id: Optional[str] = None,
    force_demo: bool = False,
    agent_ids: Optional[List[str]] = None,
    hitl: bool = False,
    human_feedback: Optional[str] = None,
    user: str = "anonymous",
    notify: bool = False,
    on_progress: ProgressCb = None,
    deliverable: str = "strategy_memo",
    intake: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if force_demo:
        settings.demo_mode = True

    # Enrich context with intake
    ctx = client_context or ""
    if intake:
        bits = [f"{k}: {v}" for k, v in intake.items() if v]
        if bits:
            ctx = (ctx + "\n" if ctx else "") + "Intake → " + "; ".join(bits)

    state: Dict[str, Any] = {
        "problem": problem,
        "client_context": ctx,
        "client_id": client_id,
        "agent_ids": agent_ids or settings.agent_list(),
        "hitl": hitl,
        "user": user,
        "notify": notify,
        "deliverable": deliverable or "strategy_memo",
        "intake": intake or {},
        "initial_analyses": {},
        "debate_history": [],
        "critiques": {},
        "revised_positions": {},
        "votes": {},
        "consensus_reached": False,
        "consensus_score": 0.0,
        "final_synthesis": "",
        "evaluation": {},
        "assumptions": [],
        "dissent": "",
        "citations": [],
        "confidence": 0.0,
        "human_feedback": human_feedback,
        "awaiting_human": False,
        "human_approved": False,
        "current_round": 0,
        "max_rounds": max_rounds or settings.max_debate_rounds,
        "phase": "analyze",
        "progress": [],
    }

    _emit(on_progress, "Starting analysis…", state)
    state = initial_analysis(state)
    _emit(on_progress, "Analysis complete", state)

    while True:
        _emit(on_progress, f"Debate round {(state.get('current_round') or 0) + 1}…", state)
        state = debate_round(state)
        _emit(on_progress, "Voting…", state)
        state = voting_round(state)

        if state.get("consensus_reached") or state["current_round"] >= state["max_rounds"]:
            break
        if state.get("phase") == "human_review" or state.get("awaiting_human"):
            state = human_review(state)
            if state.get("phase") != "debate":
                break
        else:
            break

    _emit(on_progress, "Writing recommendation…", state)
    state = synthesize(state)
    _emit(on_progress, "Done", state)
    return state

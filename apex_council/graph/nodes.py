"""Core council logic with roster, RAG context, eval, notify, metering."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List
import json

from ..agents.specialists import create_agents
from ..utils.memory import get_relevant_memory, add_session_summary
from ..config import settings
try:
    from ..utils.deliverables import deliverable_prompt_block
except Exception:
    def deliverable_prompt_block(d):
        return ''


try:
    from ..utils.rag import search_memory
except Exception:
    def search_memory(client_id, query, top_k=3):
        return []

try:
    from ..utils.eval_checklist import evaluate_deliverable
except Exception:
    def evaluate_deliverable(text, problem=""):
        return {"score": 0, "grade": "N/A", "summary": "eval unavailable", "checks": {}}

try:
    from ..utils.notify import notify_run_complete
except Exception:
    def notify_run_complete(*a, **k):
        return {}

try:
    from ..utils.metering import record_run
except Exception:
    def record_run(**k):
        pass


class _PlainConsole:
    def print(self, *a, **k):
        msg = " ".join(str(x) for x in a)
        for tag in [
            "[bold blue]", "[/bold blue]", "[bold yellow]", "[/bold yellow]",
            "[bold cyan]", "[/bold cyan]", "[bold green]", "[/bold green]",
            "[bold magenta]", "[/bold magenta]", "[green]", "[/green]",
            "[yellow]", "[/yellow]", "[dim]", "[/dim]",
        ]:
            msg = msg.replace(tag, "")
        print(msg)


try:
    from rich.console import Console
    console = Console()
except Exception:
    console = _PlainConsole()


def _specialists_from_state(state: Dict[str, Any]) -> List[str]:
    agents = state.get("agent_ids") or settings.agent_list()
    return [a for a in agents if a != "orchestrator"]


def _get_agents(state: Dict[str, Any]):
    return create_agents(demo_mode=settings.demo_mode, agent_ids=state.get("agent_ids"))


def initial_analysis(state: Dict[str, Any]) -> Dict[str, Any]:
    console.print("\n[bold blue]▶ Phase 1: Independent Analysis (Parallel)[/bold blue]")
    agents = _get_agents(state)
    specialists = _specialists_from_state(state)

    memory_context = ""
    rag_context = ""
    if state.get("client_id"):
        memory_context = get_relevant_memory(state["client_id"])
        console.print(f"  [dim]Memory loaded for {state['client_id']}[/dim]")
        try:
            hits = search_memory(state["client_id"], state["problem"], top_k=3)
            if hits:
                rag_context = "\n".join(
                    f"- ({h['score']}) {h.get('problem','')}: {h.get('summary','')[:200]}"
                    for h in hits
                )
                console.print(f"  [dim]RAG hits: {len(hits)}[/dim]")
        except Exception:
            pass

    context = f"""CLIENT PROBLEM:
{state['problem']}

ADDITIONAL CONTEXT:
{state.get('client_context') or 'None'}

PREVIOUS MEMORY:
{memory_context or 'None'}

RELEVANT PAST SESSIONS (RAG):
{rag_context or 'None'}

Provide your specialized analysis. Be thorough and true to your role.
"""

    analyses = {}
    progress = state.setdefault("progress", [])

    def run_one(name):
        agent = agents[name]
        use_tools = name in ("auditor", "forecaster", "ideator") and not settings.demo_mode
        return name, agent.think(context, use_tools=use_tools)

    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(run_one, n): n for n in specialists if n in agents}
        for fut in as_completed(futures):
            name, analysis = fut.result()
            analyses[name] = analysis
            progress.append({"phase": "analysis", "agent": name, "done": True})
            console.print(f"  ✓ {agents[name].name} finished")

    return {
        **state,
        "initial_analyses": analyses,
        "current_round": 0,
        "phase": "debate",
        "votes": {},
        "consensus_score": 0.0,
        "awaiting_human": False,
        "human_approved": False,
        "progress": progress,
    }


def debate_round(state: Dict[str, Any]) -> Dict[str, Any]:
    round_num = state.get("current_round", 0) + 1
    console.print(f"\n[bold yellow]▶ Debate Round {round_num}[/bold yellow]")
    agents = _get_agents(state)
    specialists = _specialists_from_state(state)

    current = state.get("revised_positions") or state["initial_analyses"]
    positions_text = "\n\n".join(f"### {n.upper()}\n{c}" for n, c in current.items())
    human_note = f"\n\nHUMAN GUIDANCE:\n{state['human_feedback']}\n" if state.get("human_feedback") else ""

    critiques, revised = {}, {}
    progress = state.get("progress", [])
    for name in specialists:
        if name not in agents:
            continue
        agent = agents[name]
        console.print(f"  → {agent.name} critiquing...")
        prompt = f"""Review the full Council positions:

{positions_text}
{human_note}

Tasks:
1. Critique weak points in others' analyses.
2. Defend/strengthen your own.
3. State clear agreements and disagreements.
4. Give your revised position.

Structure:
**Critiques:**
**Agreements:**
**My Revised Position:**
"""
        resp = agent.think(prompt)
        critiques[name] = resp
        revised[name] = resp
        progress.append({"phase": "debate", "round": round_num, "agent": name})

    entry = f"=== ROUND {round_num} ===\n" + "\n\n".join(f"{n}:\n{critiques[n]}" for n in critiques)
    return {
        **state,
        "critiques": critiques,
        "revised_positions": revised,
        "debate_history": state.get("debate_history", []) + [entry],
        "current_round": round_num,
        "phase": "vote",
        "human_feedback": None,
        "progress": progress,
    }


def voting_round(state: Dict[str, Any]) -> Dict[str, Any]:
    console.print("\n[bold cyan]▶ Voting Round[/bold cyan]")
    agents = _get_agents(state)
    specialists = _specialists_from_state(state)
    current = state.get("revised_positions") or state["initial_analyses"]
    positions_text = "\n\n".join(f"### {n.upper()}\n{c[:600]}..." for n, c in current.items())

    votes = {}
    total = 0.0
    for name in specialists:
        if name not in agents:
            continue
        agent = agents[name]
        console.print(f"  → {agent.name} voting...")
        prompt = f"""Latest positions:

{positions_text}

As {agent.role}:
1. Has the team reached enough consensus for a high-quality final deliverable? YES or NO
2. Agreement strength 0.0–1.0
3. One-sentence comment

Exact format:
VOTE: YES or NO
SCORE: 0.XX
COMMENT: ...
"""
        resp = agent.think(prompt)
        vote, score, comment = "NO", 0.55, resp
        try:
            for line in resp.splitlines():
                u = line.strip().upper()
                if u.startswith("VOTE:"):
                    vote = "YES" if "YES" in u else "NO"
                if u.startswith("SCORE:"):
                    score = float(line.split(":")[1].strip().split()[0])
                if u.startswith("COMMENT:"):
                    comment = line.split(":", 1)[1].strip()
        except Exception:
            pass
        if settings.demo_mode and state.get("current_round", 0) >= 1:
            score = max(score, 0.72)
            vote = "YES"
        votes[name] = {"agree": vote == "YES", "score": score, "comment": comment}
        total += score
        console.print(f"     {agent.name}: {vote} ({score:.2f})")

    n = max(len(votes), 1)
    avg = total / n
    yes = sum(1 for v in votes.values() if v["agree"])
    consensus = (yes / n >= 0.67) and (avg >= settings.consensus_threshold)
    if state.get("current_round", 0) >= state.get("max_rounds", 3):
        consensus = True

    console.print(f"\n  Score: {avg:.2f} | Yes: {yes}/{n}")
    console.print("  [green]✓ Consensus reached[/green]" if consensus else "  [yellow]✗ Not yet[/yellow]")

    # HITL: if not consensus and hitl requested, pause
    phase = "synthesize"
    if not consensus:
        if state.get("hitl"):
            phase = "human_review"
        else:
            phase = "human_review" if state.get("current_round", 0) < state.get("max_rounds", 3) else "synthesize"

    return {
        **state,
        "votes": votes,
        "consensus_score": avg,
        "consensus_reached": consensus,
        "phase": phase if not consensus else "synthesize",
        "awaiting_human": (not consensus and state.get("hitl", False)),
    }


def human_review(state: Dict[str, Any]) -> Dict[str, Any]:
    console.print("\n[bold magenta]▶ Human Review[/bold magenta]")
    console.print(f"Consensus score so far: {state.get('consensus_score', 0):.2f}")
    # If feedback already injected (from web HITL), continue debate
    if state.get("human_feedback"):
        console.print("  Human guidance received — another debate round")
        return {**state, "phase": "debate", "consensus_reached": False, "awaiting_human": False}
    console.print("  Proceeding to synthesis")
    return {**state, "human_approved": True, "phase": "synthesize", "consensus_reached": True, "awaiting_human": False}


def _compose_demo_synthesis(state: Dict[str, Any]) -> str:
    analyses = state.get("revised_positions") or state.get("initial_analyses") or {}
    problem = state.get("problem", "")
    score = state.get("consensus_score", 0)

    def body(text: str) -> str:
        lines = text.strip().splitlines()
        if lines and lines[0].startswith("**"):
            return "\n".join(lines[1:]).strip()
        return text.strip()

    sections = {
        "auditor": body(analyses.get("auditor", "")),
        "forecaster": body(analyses.get("forecaster", "")),
        "ideator": body(analyses.get("ideator", "")),
        "educator": body(analyses.get("educator", "")),
        "commercial": body(analyses.get("commercial", "")),
        "positioning": body(analyses.get("positioning", "")),
    }
    # include any custom agents
    extra = ""
    for k, v in analyses.items():
        if k not in sections:
            extra += f"\n### {k}\n{body(v)[:500]}\n"

    dtype = state.get("deliverable") or "strategy_memo"
    return f"""# Apex Council — {dtype.replace("_", " ").title()}

**Consensus Score:** {score:.2f}  
**Client Problem:** {problem}

---

## 1. Executive Diagnosis

{sections['auditor'][:900] or 'Operational bottlenecks are consuming capacity and elevating risk.'}

---

## 2. Critical Gaps & Cost of Inaction

{sections['forecaster'][:700] or 'Without intervention, costs scale with headcount while quality declines.'}

---

## 3. Recommended Architecture / Strategy

{sections['ideator'][:800] or 'Deploy intelligent triage, assisted resolution, and a living knowledge layer.'}

**Positioning:** {sections['positioning'][:400]}

---

## 4. Implementation Pathway

{sections['commercial'][:600] or 'Phase 0 diagnostic → Phase 1 implementation → Phase 2 optimization.'}

---

## 5. Projected ROI & Key Metrics

{sections['forecaster'][:500]}

---

## 6. Do's and Absolute Do-Not's

{sections['educator'][:700]}

---

## 7. Recommended Next Move

Authorize a focused diagnostic this week. Scope the highest-volume area, confirm data access, and set success metrics before any build.
{extra}

---

*Produced by Apex Council multi-agent consensus process.*
"""


def synthesize(state: Dict[str, Any]) -> Dict[str, Any]:
    console.print("\n[bold green]▶ Final Synthesis + Self-Critique[/bold green]")

    if settings.demo_mode:
        final = _compose_demo_synthesis(state)
        console.print("  ✓ Composed executive report from specialist analyses")
    else:
        agents = _get_agents(state)
        orch = agents["orchestrator"]
        positions = "\n\n".join(
            f"### {n.upper()}\n{c}" for n, c in (state.get("revised_positions") or state["initial_analyses"]).items()
        )
        history = "\n\n".join(state.get("debate_history", []))
        prompt = f"""Produce the final executive deliverable.

CLIENT PROBLEM:
{state['problem']}

DEBATE HISTORY:
{history}

POSITIONS:
{positions}

Consensus Score: {state.get('consensus_score', 0):.2f}

Structure:
1. Executive Diagnosis
2. Critical Gaps & Cost of Inaction
3. Recommended Architecture / Strategy
4. Implementation Pathway
5. Projected ROI & Key Metrics
6. Do's and Absolute Do-Not's
7. Recommended Next Move
"""
        draft = orch.think(prompt)
        console.print("  ✓ Draft complete — self-critique...")
        final = orch.think(f"Improve this deliverable if needed:\n\n{draft}\n\nReturn the full improved version.")
        console.print("  ✓ Self-critique complete")

    # Assumptions & dissent (professional sections)
    assumptions = state.get("assumptions") or [
        "Available operational data is directionally accurate",
        "Leadership can sponsor a focused pilot within 30 days",
        "Core systems allow read access for triage/knowledge use cases",
    ]
    votes = state.get("votes") or {}
    low = [f"{n}: {v.get('comment', '')}" for n, v in votes.items() if float(v.get("score") or 0) < 0.7]
    dissent = state.get("dissent") or (
        "; ".join(low) if low else "Specialists converged on the main recommendation with only minor emphasis differences."
    )
    citations = state.get("citations") or []

    # Eval checklist
    evaluation = evaluate_deliverable(final, state.get("problem", ""))
    console.print(f"  ✓ Eval: {evaluation.get('grade')} ({evaluation.get('score', 0):.0%}) — {evaluation.get('summary', '')}")

    if state.get("client_id"):
        add_session_summary(
            state["client_id"], state["problem"], state.get("consensus_score", 0), final[:1500]
        )
        console.print(f"  ✓ Saved to memory ({state['client_id']})")

    # Metering
    try:
        record_run(
            user=state.get("user") or "anonymous",
            client_id=state.get("client_id"),
            problem=state.get("problem", ""),
            agents=len(state.get("initial_analyses") or {}),
            rounds=state.get("current_round", 0),
            demo=settings.demo_mode,
            consensus_score=state.get("consensus_score", 0),
            chars_out=len(final),
        )
    except Exception:
        pass

    # Notifications
    if state.get("notify"):
        try:
            results = notify_run_complete(
                state.get("problem", ""),
                state.get("consensus_score", 0),
                state.get("client_id") or "",
                final[:1500],
            )
            console.print(f"  ✓ Notify: {results}")
        except Exception as e:
            console.print(f"  Notify skipped: {e}")

    return {
        **state,
        "final_synthesis": final,
        "evaluation": evaluation,
        "assumptions": assumptions,
        "dissent": dissent,
        "citations": citations,
        "phase": "done",
    }

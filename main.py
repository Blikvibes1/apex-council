#!/usr/bin/env python3
"""Apex Council CLI — full feature set."""

import sys
import argparse
import json
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from apex_council.config import settings
from apex_council.graph.workflow import run_council
from apex_council.utils.export import generate_markdown_report, save_report
from apex_council.utils.metrics import compute_debate_metrics, format_metrics
from apex_council.agents.specialists import list_available_agent_ids


def main():
    parser = argparse.ArgumentParser(description="Apex Council — Multi-Agent Consulting System")
    sub = parser.add_subparsers(dest="cmd")

    run_p = sub.add_parser("run", help="Run the council")
    run_p.add_argument("problem", help="Client problem")
    run_p.add_argument("-c", "--context", default="")
    run_p.add_argument("-r", "--rounds", type=int, default=2)
    run_p.add_argument("--client", default=None)
    run_p.add_argument("--demo", action="store_true")
    run_p.add_argument("--no-save", action="store_true")
    run_p.add_argument("--agents", default=None, help="Comma-separated agent ids")
    run_p.add_argument("--hitl", action="store_true", help="Enable human-in-the-loop pauses")
    run_p.add_argument("--notify", action="store_true", help="Send Slack/email on completion")
    run_p.add_argument("--user", default="cli")

    sub.add_parser("demo", help="Built-in offline demo")
    sub.add_parser("version", help="Version")
    sub.add_parser("agents", help="List available agents")
    sub.add_parser("usage", help="Show usage metering summary")

    mem_p = sub.add_parser("memory", help="Show client memory")
    mem_p.add_argument("client_id")

    ca_p = sub.add_parser("add-agent", help="Add custom agent")
    ca_p.add_argument("id")
    ca_p.add_argument("name")
    ca_p.add_argument("role")
    ca_p.add_argument("prompt")
    ca_p.add_argument("--temperature", type=float, default=0.5)

    args = parser.parse_args()

    if args.cmd == "version":
        from apex_council import __version__
        print(f"Apex Council v{__version__}")
        return

    if args.cmd == "agents":
        print("Available agents:", ", ".join(list_available_agent_ids()))
        return

    if args.cmd == "usage":
        from apex_council.utils.metering import usage_summary
        print(json.dumps(usage_summary(), indent=2))
        return

    if args.cmd == "memory":
        from apex_council.utils.memory import get_relevant_memory
        print(get_relevant_memory(args.client_id))
        return

    if args.cmd == "add-agent":
        from apex_council.utils.custom_agents import add_custom_agent
        a = add_custom_agent(args.id, args.name, args.role, args.prompt, args.temperature)
        print("Added:", a)
        return

    if args.cmd == "demo":
        problem = (
            "We are a 45-person B2B SaaS company at $4.2M ARR. "
            "Customer success is drowning in tickets, churn is rising, "
            "and leadership has no clear AI strategy. Design the intervention."
        )
        context = "Remote-first. HubSpot + Intercom + Notion. Series A."
        rounds, client_id, save, force_demo = 2, "demo-saas", True, True
        agent_ids, hitl, notify, user = None, False, False, "demo"
    elif args.cmd == "run":
        problem, context = args.problem, args.context
        rounds, client_id = args.rounds, args.client
        save, force_demo = not args.no_save, args.demo
        agent_ids = [a.strip() for a in args.agents.split(",")] if args.agents else None
        hitl, notify, user = args.hitl, args.notify, args.user
    else:
        parser.print_help()
        return

    if force_demo:
        settings.demo_mode = True
    mode = "DEMO" if settings.demo_mode else "LIVE"
    print("=" * 64)
    print(f"  APEX COUNCIL  |  Mode: {mode}")
    print("=" * 64)
    print(f"\nProblem: {problem}")
    if client_id:
        print(f"Client:  {client_id}")
    if agent_ids:
        print(f"Agents:  {agent_ids}")

    result = run_council(
        problem=problem,
        client_context=context,
        max_rounds=rounds,
        client_id=client_id,
        force_demo=force_demo,
        agent_ids=agent_ids,
        hitl=hitl,
        user=user,
        notify=notify,
    )

    print("\n" + "=" * 64)
    print("FINAL CONSENSUS DELIVERABLE")
    print("=" * 64)
    print(result.get("final_synthesis", ""))
    score = result.get("consensus_score", 0)
    print(f"\nConsensus: {score:.2f} | Rounds: {result.get('current_round', 0)}")
    ev = result.get("evaluation") or {}
    if ev:
        print(f"Eval: {ev.get('grade')} ({ev.get('score', 0):.0%}) — {ev.get('summary', '')}")

    if save:
        Path("logs").mkdir(exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = Path("logs") / f"council_{ts}.md"
        log_path.write_text(
            f"# Apex Council — {ts}\n\n**Problem:** {problem}\n\n"
            f"**Score:** {score:.2f}\n\n## Final\n\n{result.get('final_synthesis', '')}",
            encoding="utf-8",
        )
        report = generate_markdown_report(
            problem=problem,
            final_synthesis=result.get("final_synthesis", ""),
            votes=result.get("votes", {}),
            consensus_score=score,
            debate_history=result.get("debate_history", []),
            client_context=context,
            client_id=client_id,
            rounds=result.get("current_round", 0),
        )
        saved = save_report(report)
        print(f"✓ Transcript → {log_path}")
        for p in saved.values():
            print(f"✓ Report → {p}")


if __name__ == "__main__":
    main()

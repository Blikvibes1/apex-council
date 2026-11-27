from typing import List, Optional, Dict
from .base import BaseAgent
from ..prompts.agents import *
from ..config import settings

try:
    from ..utils.tools import get_available_tools
    tools = get_available_tools()
except Exception:
    tools = []

try:
    from ..utils.custom_agents import load_custom_agents
except Exception:
    def load_custom_agents():
        return []

BUILTIN = {
    "orchestrator": ("Orchestrator", "Moderator & Final Synthesizer", ORCHESTRATOR_PROMPT, "orchestrator_model", 0.3),
    "auditor": ("Auditor", "Operational Reality Mapper", AUDITOR_PROMPT, "auditor_model", 0.2),
    "forecaster": ("Forecaster", "Predictive Analyst", FORECASTER_PROMPT, "forecaster_model", 0.3),
    "ideator": ("Ideator", "Chief Innovation Officer", IDEATOR_PROMPT, "ideator_model", 0.7),
    "educator": ("Educator", "Translator & Risk Guardian", EDUCATOR_PROMPT, "educator_model", 0.4),
    "commercial": ("Commercial Strategist", "Revenue Architect", COMMERCIAL_PROMPT, "commercial_model", 0.5),
    "positioning": ("Positioning Expert", "Longevity & Differentiation", POSITIONING_PROMPT, "positioning_model", 0.4),
}


def create_agents(
    demo_mode: bool = None,
    agent_ids: Optional[List[str]] = None,
) -> Dict[str, BaseAgent]:
    if demo_mode is None:
        demo_mode = settings.demo_mode

    # Always include orchestrator
    ids = list(agent_ids) if agent_ids else settings.agent_list()
    if "orchestrator" not in ids:
        ids = ["orchestrator"] + ids

    agents = {}
    for aid in ids:
        if aid in BUILTIN:
            name, role, prompt, model_attr, temp = BUILTIN[aid]
            agents[aid] = BaseAgent(
                name=name,
                role=role,
                system_prompt=prompt,
                model_name=getattr(settings, model_attr, None),
                temperature=temp,
                tools=tools,
                demo_mode=demo_mode,
            )
        else:
            # custom agent
            for ca in load_custom_agents():
                if ca.get("id") == aid:
                    agents[aid] = BaseAgent(
                        name=ca.get("name", aid),
                        role=ca.get("role", "Custom Specialist"),
                        system_prompt=ca.get("system_prompt", "You are a helpful specialist."),
                        model_name=ca.get("model"),
                        temperature=float(ca.get("temperature", 0.5)),
                        tools=tools,
                        demo_mode=demo_mode,
                    )
                    break
    # Ensure orchestrator exists
    if "orchestrator" not in agents:
        name, role, prompt, model_attr, temp = BUILTIN["orchestrator"]
        agents["orchestrator"] = BaseAgent(
            name=name, role=role, system_prompt=prompt,
            model_name=getattr(settings, model_attr, None),
            temperature=temp, tools=tools, demo_mode=demo_mode,
        )
    return agents


def list_available_agent_ids() -> List[str]:
    ids = list(BUILTIN.keys())
    for ca in load_custom_agents():
        if ca.get("id") and ca["id"] not in ids:
            ids.append(ca["id"])
    return ids

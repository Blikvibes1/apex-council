"""Base agent with real LLM support, multi-step tools, and offline Demo mode."""

from typing import Optional, List, Dict, Any
import json
import random
import time

try:
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage
    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False


class BaseAgent:
    def __init__(
        self,
        name: str,
        role: str,
        system_prompt: str,
        model_name: Optional[str] = None,
        temperature: float = 0.4,
        tools: Optional[List] = None,
        demo_mode: bool = False,
    ):
        self.name = name
        self.role = role
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.tools = tools or []
        self.demo_mode = demo_mode
        self.tool_map = {getattr(t, "name", getattr(t, "__name__", str(t))): t for t in self.tools}
        self.llm = None
        self.llm_with_tools = None

        if not demo_mode and HAS_LANGCHAIN:
            from apex_council.config import settings
            model = model_name or settings.default_model
            self.llm = ChatOpenAI(
                model=model,
                temperature=temperature,
                api_key=settings.openai_api_key or "sk-dummy",
                base_url=settings.openai_base_url,
            )
            if self.tools:
                try:
                    self.llm_with_tools = self.llm.bind_tools(self.tools)
                except Exception:
                    self.llm_with_tools = self.llm
            else:
                self.llm_with_tools = self.llm

    def _demo_response(self, context: str) -> str:
        time.sleep(0.15 + random.random() * 0.25)
        templates = {
            "Orchestrator": (
                "1. Executive Diagnosis\nCustomer Success is the bottleneck. Manual triage, tribal knowledge, "
                "and disconnected tools create linear cost growth against revenue.\n\n"
                "2. Critical Gaps & Cost of Inaction\n18–22 hrs/week lost; ~$180–260k/year waste; churn rising.\n\n"
                "3. Recommended Architecture\nIntelligent triage, Resolution Copilot, self-healing knowledge base.\n\n"
                "4. Implementation Pathway\nPhase 0 diagnostic → Phase 1 focused build → Phase 2 retainer.\n\n"
                "5. Projected ROI\n35–45% handle-time cut in 9 months; payback < 5 months.\n\n"
                "6. Do's and Do-Not's\nDo measure handle-time + CSAT; human-in-loop 90 days. "
                "Do-Not invent policy or ship ungrounded chatbots.\n\n"
                "7. Recommended Next Move\nAuthorize a focused diagnostic this week."
            ),
            "Auditor": (
                "Current State Architecture findings:\n\n"
                "1. Heavy manual hand-offs Sales → CS → Support (18–22 hrs/week coordination).\n"
                "2. Reactive triage — high-value accounts wait as long as low-value.\n"
                "3. Tribal knowledge; seniors spend ~30% time on repeat questions.\n"
                "4. HubSpot/Intercom/Notion disconnected; stale duplicated data.\n\n"
                "Estimated annual waste: $180k–$260k fully-loaded headcount cost."
            ),
            "Forecaster": (
                "12/24/36-month outlook (no intervention):\n"
                "- Ticket volume +28–35% YoY with headcount.\n"
                "- CS gross margin −4–6 pts by month 24.\n"
                "- Churn risk rises as response times slip.\n\n"
                "With AI intervention (triage + knowledge + assisted resolution):\n"
                "- 35–45% handle-time reduction in 9 months.\n"
                "- Payback < 5 months on $45–60k implementation.\n"
                "- Confidence: 0.72 assuming clean data access."
            ),
            "Ideator": (
                "Paradigm-level moves:\n"
                "1. Account Health Twin — predict risk 30 days out. Viability 0.78 | Difficulty 0.65 | ROI 4.2x\n"
                "2. Resolution Copilot — draft + knowledge + next-best-action. Viability 0.85 | Diff 0.45 | ROI 3.1x\n"
                "3. Self-healing Knowledge Base from resolved tickets. Viability 0.70 | Diff 0.55 | ROI 2.8x\n"
                "Unfair advantage: prediction + generation + closed-loop learning."
            ),
            "Educator": (
                "You need three capabilities: intelligent triage, assisted resolution, living knowledge layer.\n\n"
                "Do's:\n- Start with one high-volume ticket category; measure handle-time + CSAT.\n"
                "- Human-in-the-loop for 90 days on customer-facing output.\n\n"
                "Do-Not's:\n- Do not let the model invent policy or pricing.\n"
                "- Do not deploy without an audit trail.\n"
                "- Do not buy a generic chatbot and call it strategy."
            ),
            "Commercial Strategist": (
                "Phase 0 – $5–7.5k Diagnostic (2 weeks).\n"
                "Phase 1 – $35–50k Implementation (8–10 weeks): triage + copilot + knowledge for one segment.\n"
                "Phase 2 – $4–6k/mo Optimization Retainer.\n"
                "Cost of inaction: $200k+/year. $50k engagement pays back in under two quarters."
            ),
            "Positioning Expert": (
                "Most vendors sell AI chat. We sell Bandwidth Preservation and recovered operational capacity.\n"
                "Differentiate: audit-first, quantify cost of status quo before architecture.\n"
                "5–10 year relevance: own the feedback loop tickets → knowledge → better triage → fewer tickets."
            ),
        }
        for key, text in templates.items():
            if key.lower() in self.name.lower() or key.lower() in self.role.lower():
                return f"**{self.name} ({self.role})**\n\n{text}"
        return f"**{self.name}**\n\nAnalysis as {self.role}. Context chars: {len(context)}. Ready for debate."

    def _execute_tool(self, tool_call: Dict[str, Any]) -> str:
        name = tool_call.get("name")
        args = tool_call.get("args") or tool_call.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {"query": args}
        tool = self.tool_map.get(name)
        if not tool:
            return f"Tool '{name}' not found."
        try:
            if hasattr(tool, "invoke"):
                return str(tool.invoke(args))
            return str(tool(**args) if isinstance(args, dict) else tool(args))
        except Exception as e:
            return f"Tool error ({name}): {e}"

    def think(self, context: str, use_tools: bool = False, max_tool_rounds: int = 3) -> str:
        if self.demo_mode or not self.llm:
            return self._demo_response(context)

        from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage

        messages = [
            SystemMessage(content=self.system_prompt + (
                "\nYou may call tools when facts, numbers, or web data would improve accuracy."
                if use_tools and self.tools else ""
            )),
            HumanMessage(content=context),
        ]

        if not use_tools or not self.tools or not self.llm_with_tools:
            return self.llm.invoke(messages).content

        for _ in range(max_tool_rounds):
            response = self.llm_with_tools.invoke(messages)
            tool_calls = getattr(response, "tool_calls", None) or []
            if not tool_calls:
                return response.content
            messages.append(response)
            for tc in tool_calls:
                result = self._execute_tool(tc if isinstance(tc, dict) else {
                    "name": getattr(tc, "name", ""),
                    "args": getattr(tc, "args", {}),
                    "id": getattr(tc, "id", "unknown"),
                })
                messages.append(ToolMessage(
                    content=result,
                    tool_call_id=tc.get("id", "unknown") if isinstance(tc, dict) else getattr(tc, "id", "unknown"),
                ))

        return self.llm.invoke(messages).content

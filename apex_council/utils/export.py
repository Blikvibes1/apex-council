"""Report generation with summary depth, branding, professional sections."""

from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
import re
import json

from .pdf_export import write_pdf
from .branding import load_brand

DEPTHS = ("shallow", "light", "summary", "deep")


def _extract_sections(text: str) -> Dict[str, str]:
    sections: Dict[str, str] = {}
    current = "_preamble"
    buf: List[str] = []
    for line in text.splitlines():
        m = re.match(r"^#{1,3}\s+(.+)", line)
        if m:
            if buf:
                sections[current] = "\n".join(buf).strip()
            current = m.group(1).strip()
            buf = []
        else:
            buf.append(line)
    if buf:
        sections[current] = "\n".join(buf).strip()
    return sections


def apply_summary_depth(final_synthesis: str, depth: str = "summary") -> str:
    depth = (depth or "summary").lower()
    if depth not in DEPTHS:
        depth = "summary"
    if depth == "deep":
        return final_synthesis

    secs = _extract_sections(final_synthesis)

    def find(*keys):
        for k, v in secs.items():
            kl = k.lower()
            if any(x in kl for x in keys):
                return v
        return ""

    diagnosis = find("diagnosis", "executive", "landscape", "commercial")
    gaps = find("gap", "inaction", "risk")
    architecture = find("architecture", "strategy", "approach", "packaging", "mitigation", "workstream")
    pathway = find("implement", "pathway", "phase", "milestone", "migration", "30")
    roi = find("roi", "metric", "projected", "revenue", "success")
    dos = find("do", "don't", "guard", "residual", "monitor")
    nxt = find("next", "move", "recommend", "first-week", "immediate")

    def trim(s: str, n: int) -> str:
        s = (s or "").strip()
        if len(s) <= n:
            return s
        return s[: n - 1].rsplit(" ", 1)[0] + "…"

    if depth == "shallow":
        return (
            "# Executive Snapshot\n\n"
            f"**Diagnosis:** {trim(diagnosis, 280) or 'See full analysis.'}\n\n"
            f"**Next move:** {trim(nxt, 280) or 'Schedule a focused diagnostic.'}\n"
        )
    if depth == "light":
        return (
            "# Executive Brief\n\n"
            f"## Diagnosis\n{trim(diagnosis, 500)}\n\n"
            f"## Priority actions\n{trim(dos, 400)}\n\n"
            f"## Next move\n{trim(nxt, 350)}\n"
        )
    return (
        "# Executive Summary\n\n"
        f"## 1. Diagnosis\n{trim(diagnosis, 700)}\n\n"
        f"## 2. Gaps\n{trim(gaps, 500)}\n\n"
        f"## 3. Recommended approach\n{trim(architecture, 600)}\n\n"
        f"## 4. Implementation\n{trim(pathway, 450)}\n\n"
        f"## 5. Metrics\n{trim(roi, 400)}\n\n"
        f"## 6. Guardrails\n{trim(dos, 400)}\n\n"
        f"## 7. Next move\n{trim(nxt, 350)}\n"
    )


def generate_markdown_report(
    problem: str,
    final_synthesis: str,
    votes: Dict[str, Dict],
    consensus_score: float,
    debate_history: list,
    client_context: str = "",
    client_id: Optional[str] = None,
    rounds: int = 0,
    depth: str = "summary",
    include_process: bool = False,
    assumptions: Optional[List[str]] = None,
    dissent: str = "",
    citations: Optional[List[str]] = None,
    deliverable: str = "strategy_memo",
    intake: Optional[Dict[str, Any]] = None,
) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    brand = load_brand()
    body = apply_summary_depth(final_synthesis, depth)

    md = f"""# {brand.get('firm_name', 'Apex Council')} Report
**{brand.get('tagline', '')}**  
**Date:** {ts}  
**Depth:** {depth}  
**Deliverable:** {deliverable.replace('_', ' ')}

---

## Client problem

{problem}

"""
    if intake:
        md += "## Intake profile\n\n"
        for k, v in intake.items():
            if v:
                md += f"- **{k.replace('_', ' ').title()}:** {v}\n"
        md += "\n"
    if client_context:
        md += f"## Context\n\n{client_context}\n\n"
    if client_id:
        md += f"**Client:** `{client_id}`\n\n"

    md += f"---\n\n{body}\n"

    if assumptions:
        md += "\n---\n\n## Assumptions\n\n"
        for a in assumptions:
            md += f"- {a}\n"

    if dissent:
        md += f"\n---\n\n## Where the team differed\n\n{dissent}\n"

    if citations:
        md += "\n---\n\n## Sources\n\n"
        for c in citations:
            md += f"- {c}\n"

    if include_process:
        yes = sum(1 for v in votes.values() if v.get("agree"))
        total = len(votes) or 1
        md += f"\n---\n\n## Process notes (internal)\n\nAgreement: {consensus_score:.0%} ({yes}/{total}) · Rounds: {rounds}\n"

    md += f"\n---\n\n*{brand.get('footer', 'Prepared by Apex Council')}*\n"
    return md


def generate_txt_report(md_content: str) -> str:
    text = re.sub(r"^#+\s*", "", md_content, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text


def generate_json_report(
    problem: str,
    final_synthesis: str,
    depth: str,
    client_id: Optional[str] = None,
    consensus_score: float = 0.0,
) -> str:
    body = apply_summary_depth(final_synthesis, depth)
    payload = {
        "problem": problem,
        "client_id": client_id,
        "depth": depth,
        "agreement": consensus_score,
        "report": body,
        "generated_at": datetime.now().isoformat(),
        "brand": load_brand(),
    }
    return json.dumps(payload, indent=2)


def generate_notion_markdown(md_content: str) -> str:
    """Notion-friendly markdown (paste into Notion)."""
    return md_content.replace("---", "")


def save_report(
    content: str,
    prefix: str = "apex_report",
    formats: Optional[List[str]] = None,
) -> Dict[str, Path]:
    if formats is None:
        formats = ["md", "pdf"]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path("reports")
    out.mkdir(exist_ok=True)
    saved: Dict[str, Path] = {}

    if "md" in formats:
        p = out / f"{prefix}_{ts}.md"
        p.write_text(content, encoding="utf-8")
        saved["md"] = p
    if "pdf" in formats:
        p = out / f"{prefix}_{ts}.pdf"
        brand = load_brand()
        write_pdf(content, p, title=f"{brand.get('firm_name', 'Apex Council')} Report")
        saved["pdf"] = p
    if "txt" in formats:
        p = out / f"{prefix}_{ts}.txt"
        p.write_text(generate_txt_report(content), encoding="utf-8")
        saved["txt"] = p
    if "json" in formats:
        p = out / f"{prefix}_{ts}.json"
        try:
            json.loads(content)
            p.write_text(content, encoding="utf-8")
        except Exception:
            p.write_text(json.dumps({"report": content}, indent=2), encoding="utf-8")
        saved["json"] = p
    if "notion" in formats:
        p = out / f"{prefix}_{ts}_notion.md"
        p.write_text(generate_notion_markdown(content), encoding="utf-8")
        saved["notion"] = p
    return saved

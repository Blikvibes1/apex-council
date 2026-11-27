"""Lightweight TF-IDF style RAG over past session reports (no external deps)."""

import re
import math
from pathlib import Path
from typing import List, Dict, Tuple
from .memory import load_client_memory, MEMORY_DIR


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]{3,}", text.lower())


def _tf(tokens: List[str]) -> Dict[str, float]:
    n = len(tokens) or 1
    d: Dict[str, float] = {}
    for t in tokens:
        d[t] = d.get(t, 0) + 1
    return {k: v / n for k, v in d.items()}


def search_memory(client_id: str, query: str, top_k: int = 3) -> List[Dict]:
    """Search past sessions for a client by simple TF overlap."""
    mem = load_client_memory(client_id)
    sessions = mem.get("sessions") or []
    if not sessions:
        return []
    q_tf = _tf(_tokenize(query))
    scored: List[Tuple[float, Dict]] = []
    for s in sessions:
        doc = (s.get("problem", "") + " " + s.get("summary", "") + " " + " ".join(s.get("key_recommendations") or []))
        d_tf = _tf(_tokenize(doc))
        # cosine-ish
        dot = sum(q_tf.get(t, 0) * d_tf.get(t, 0) for t in q_tf)
        scored.append((dot, s))
    scored.sort(key=lambda x: x[0], reverse=True)
    results = []
    for score, s in scored[:top_k]:
        if score <= 0:
            continue
        results.append({
            "score": round(score, 4),
            "timestamp": s.get("timestamp"),
            "problem": s.get("problem", "")[:200],
            "summary": s.get("summary", "")[:500],
            "recommendations": s.get("key_recommendations", [])[:5],
        })
    return results


def search_all_reports(query: str, top_k: int = 5) -> List[Dict]:
    """Search across all client memory files + reports/ markdown."""
    results = []
    q_tf = _tf(_tokenize(query))
    # memory files
    if MEMORY_DIR.exists():
        for path in MEMORY_DIR.glob("*.json"):
            try:
                import json
                mem = json.loads(path.read_text())
                cid = mem.get("client_id", path.stem)
                for s in mem.get("sessions") or []:
                    doc = s.get("problem", "") + " " + s.get("summary", "")
                    d_tf = _tf(_tokenize(doc))
                    dot = sum(q_tf.get(t, 0) * d_tf.get(t, 0) for t in q_tf)
                    if dot > 0:
                        results.append({
                            "score": round(dot, 4),
                            "source": f"memory:{cid}",
                            "problem": s.get("problem", "")[:180],
                            "snippet": s.get("summary", "")[:350],
                        })
            except Exception:
                continue
    # report markdown files
    reports = Path("reports")
    if reports.exists():
        for path in reports.glob("*.md"):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")[:8000]
                d_tf = _tf(_tokenize(text))
                dot = sum(q_tf.get(t, 0) * d_tf.get(t, 0) for t in q_tf)
                if dot > 0:
                    results.append({
                        "score": round(dot, 4),
                        "source": f"report:{path.name}",
                        "problem": path.name,
                        "snippet": text[:350].replace("\n", " "),
                    })
            except Exception:
                continue
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]

"""
Tools for Apex Council agents.
Works offline with stdlib fallbacks; uses optional packages when present.
"""

from typing import List, Optional
import json
import re
import urllib.request
import urllib.parse
import urllib.error

# Optional LangChain tool decorator
try:
    from langchain_core.tools import tool as lc_tool
    HAS_LC = True
except ImportError:
    HAS_LC = False

    def lc_tool(fn):
        fn.name = fn.__name__
        fn.description = (fn.__doc__ or "").strip()
        return fn


def _http_get(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ApexCouncil/1.4 (research agent)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _search_duckduckgo_html(query: str, max_results: int = 5) -> str:
    """Stdlib fallback: scrape DuckDuckGo HTML results."""
    q = urllib.parse.quote_plus(query)
    url = f"https://html.duckduckgo.com/html/?q={q}"
    try:
        html = _http_get(url)
    except Exception as e:
        return f"Search failed: {e}"

    # Extract result blocks
    results = []
    # titles + snippets
    for m in re.finditer(
        r'class="result__a"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</(?:a|td|div)',
        html,
        re.DOTALL | re.IGNORECASE,
    ):
        title = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        snippet = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if title:
            results.append(f"- {title}: {snippet[:280]}")
        if len(results) >= max_results:
            break

    if not results:
        # looser fallback
        for m in re.finditer(r'class="result__a"[^>]*>(.*?)</a>', html, re.DOTALL):
            title = re.sub(r"<[^>]+>", "", m.group(1)).strip()
            if title:
                results.append(f"- {title}")
            if len(results) >= max_results:
                break

    return "\n".join(results) if results else "No results found."


@lc_tool
def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for current information, market data, trends, or facts.
    Use when you need up-to-date information beyond training data.
    """
    max_results = max(1, min(int(max_results or 5), 8))

    # 1) Prefer duckduckgo-search package
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            rows = list(ddgs.text(query, max_results=max_results))
        if rows:
            return "\n".join(
                f"- {r.get('title', '')}: {r.get('body', '')[:280]} ({r.get('href', '')})"
                for r in rows
            )
    except Exception:
        pass

    # 2) Stdlib HTML fallback
    return _search_duckduckgo_html(query, max_results)


@lc_tool
def calculate(expression: str) -> str:
    """Evaluate a basic arithmetic expression (numbers and + - * / % ( ) only)."""
    from apex_council.utils.security import safe_calculate
    return safe_calculate(expression)


@lc_tool
def fetch_url(url: str) -> str:
    """Fetch text from a public http(s) URL. Blocks private/internal targets (SSRF guard)."""
    from apex_council.utils.security import is_safe_url
    ok, reason = is_safe_url(url or "")
    if not ok:
        return f"Blocked URL: {reason}"
    try:
        text = _http_get(url, timeout=12)
        text = re.sub(r"(?is)<script.*?>.*?</script>", " ", text)
        text = re.sub(r"(?is)<style.*?>.*?</style>", " ", text)
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:6000] + ("..." if len(text) > 6000 else "")
    except Exception as e:
        return f"Fetch failed: {e}"


def get_available_tools() -> List:
    return [web_search, calculate, fetch_url]

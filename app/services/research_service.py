"""Shared helpers for the AI jobs that search the web (Fill with AI on Categories, Research with sources in Faceless).

Two rules keep these jobs honest:
  * an answer only counts when it names a web address the AI really opened in that run,
  * anything the AI could not prove is dropped or marked unknown, never guessed.
"""
import os
from typing import Dict, List
from urllib.parse import urlparse

from app.engine import claude_util

PROVIDERS = {"claude": "Claude", "gemini": "Gemini", "deepseek": "DeepSeek"}


def clean_url(u: str) -> str:
    """The same page written two ways compares equal (no scheme, no www, no tracking, no trailing slash)."""
    try:
        p = urlparse((u or "").strip())
        host = (p.netloc or "").lower().removeprefix("www.")
        path = (p.path or "").rstrip("/")
        q = "&".join(x for x in (p.query or "").split("&") if x and not x.lower().startswith(("utm_", "ref", "fbclid", "gclid")))
        return f"{host}{path}" + (f"?{q}" if q else "")
    except Exception:
        return ""


def provider_info() -> List[Dict]:
    """Which AI can search the web now, and which models each offers."""
    from app.engine import web_research as wr
    return [
        {"id": "claude", "name": "Claude", "ready": claude_util.ready(), "why": "" if claude_util.ready() else "Needs the Claude key.", "model": claude_util.research_model(),
         "how": "Claude's own web search reads the pages.", "models": [m["id"] for m in claude_util.list_models()]},
        {"id": "gemini", "name": "Gemini", "ready": wr.gemini_ready(), "why": "" if wr.gemini_ready() else "Needs the Gemini key.", "model": wr.gemini_models()[0],
         "how": "Gemini searches Google and reads the pages.", "models": wr.gemini_models()},
        {"id": "deepseek", "name": "DeepSeek", "ready": wr.deepseek_ready() and wr.search_ready(),
         "why": "" if wr.deepseek_ready() and wr.search_ready() else ("Needs the DeepSeek key." if not wr.deepseek_ready() else "DeepSeek cannot browse: add a free search key (Tavily or Brave Search) in Settings."),
         "model": wr.deepseek_models()[0], "how": "DeepSeek writes the searches, a search service (Tavily or Brave, free key) finds the pages, the studio downloads them and DeepSeek reads them. Gemini is not used.", "models": wr.deepseek_models()},
    ]


def default_provider() -> str:
    p = (os.environ.get("RESEARCH_PROVIDER") or "claude").strip().lower()
    return p if p in PROVIDERS else "claude"

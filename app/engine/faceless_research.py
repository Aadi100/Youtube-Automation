"""Research for a faceless channel plan: the AI searches the web for what is trending in the niche and for specific, well-documented video ideas, each with the page it came from.

Nothing the AI says is trusted:
  * an idea is kept only when its source page is one the AI really opened (the same rule the Find ideas research uses; Gemini may cite a sibling page of a site it read),
  * links must be plain http(s), notes are cut short, titles that repeat an earlier video are dropped,
  * ideas with no verifiable page are thrown away and counted, so the owner sees how many were not good enough.
The searching AI is the one chosen for the research page (AI -> AI keys -> "AI for clipping research") or the next one that is ready.
"""
import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

SYSTEM = (
    "You are a careful researcher for a faceless YouTube Shorts channel. You use web search to find what is currently interesting in the channel's niche and to find specific video ideas "
    "that are well documented on real pages. Rules you must follow:\n"
    "- Only state what the pages you opened actually say. Never fill gaps from memory and never invent a fact, number, name or link.\n"
    "- Every idea needs the exact web address of a page you opened and a short note (max 25 words) copied or closely taken from that page that supports it.\n"
    "- Prefer reputable pages: encyclopedias, science or research organisations, museums, universities, official sites, established news organisations.\n"
    "- Ideas must be safe for all ages. No real people's private lives, no medical, legal or financial advice, nothing hateful or harmful.")


def _request(plan: Dict, existing: List[str], n: int) -> str:
    return (f'Today is {datetime.utcnow().strftime("%Y-%m-%d")}. The channel niche is "{plan.get("niche")}" (language: {plan.get("language") or "en"}). Search the web for (a) what is trending or newly interesting in this niche right now, '
            f"and (b) {n} specific, surprising, well-documented video ideas a faceless Shorts channel could make, each backed by a page you opened.\n"
            f"Do not repeat these videos that already exist: {json.dumps(existing[-40:])}\n"
            'Answer with ONE JSON object and nothing else: {"summary": "ONE sentence: what is trending or new in this niche right now", "themes": ["3 to 6 short themes that are popular in this niche"], '
            '"ideas": [{"title": "a curiosity-driven video title, at most 70 characters", "angle": "one sentence: what the video would say", "url": "the exact page you opened", '
            '"note": "max 25 words from that page that supports the idea"}]}')


def _json(text: str) -> Dict:
    a, b = (text or "").find("{"), (text or "").rfind("}")
    if a < 0 or b <= a:
        raise RuntimeError("The AI answer could not be understood.")
    try:
        d = json.loads(text[a:b + 1])
    except ValueError:
        raise RuntimeError("The AI answer could not be understood.")
    return d if isinstance(d, dict) else {}


def _s(v, n: int) -> str:
    return " ".join(re.sub(r"[\r\n\t]+", " ", str(v or "")).split())[:n].strip()


def clean(d: Dict, known: set, existing: List[str], similar) -> Dict:
    """The suggestions in a safe shape: only ideas with a page the AI really opened. Returns {summary, themes, ideas, dropped}."""
    from app.services import research_service as rs
    ideas, dropped, seen = [], 0, list(existing)
    for it in (d.get("ideas") if isinstance(d.get("ideas"), list) else [])[:30]:
        if not isinstance(it, dict):
            continue
        url = _s(it.get("url"), 300)
        cu = rs.clean_url(url)
        title, angle, note = _s(it.get("title"), 70), _s(it.get("angle"), 160), _s(it.get("note"), 200)
        ok_url = url.startswith(("http://", "https://")) and cu and (cu in known or ("host:" + cu.split("/")[0].split("?")[0]) in known)
        if len(title) < 8 or not note or not ok_url or any(similar(title, e) for e in seen):
            dropped += 1
            continue
        seen.append(title)
        ideas.append({"title": title, "angle": angle, "url": url, "note": note})
    themes = []
    for t in (d.get("themes") if isinstance(d.get("themes"), list) else [])[:6]:
        t = _s(t, 40)
        if len(t) >= 3 and t.lower() not in [x.lower() for x in themes]:
            themes.append(t)
    return {"summary": _s(d.get("summary"), 260), "themes": themes, "ideas": ideas[:16], "dropped": dropped}


def _ask(plan: Dict, existing: List[str], n: int) -> Tuple[str, List[str], str]:
    """(answer text, the web addresses the AI really used, which AI did it). Raises RuntimeError when no searching AI is ready."""
    from app.engine import claude_util
    from app.engine import web_research as wr
    from app.services import research_service as rs
    info = {p["id"]: p for p in rs.provider_info()}
    order = list(dict.fromkeys([rs.default_provider(), "claude", "gemini", "deepseek"]))
    pick = next((p for p in order if info[p]["ready"]), "")
    if not pick:
        raise RuntimeError("Research needs an AI that can search the web: add a Claude key or a Gemini key, or a DeepSeek key with a free Tavily or Brave search key (AI -> AI keys).")
    user = _request(plan, existing, n)
    if pick == "claude":
        text, sources, _ = claude_util.ask_with_search("research", SYSTEM, user, max_searches=8, max_tokens=5000, timeout=300, model_id=info["claude"]["model"])
        return text, sources, "Claude"
    if pick == "gemini":
        text, sources, _, _, _ = wr.gemini_search(SYSTEM, user, info["gemini"]["model"], 6000, 300)
        return text, sources, "Gemini"
    text, sources, _, _, _ = wr.deepseek_research(SYSTEM, f'Find what is trending in the niche "{plan.get("niche")}" and well-documented video ideas for it.', user, 8, info["deepseek"]["model"], 6000, 300)
    return text, sources, "DeepSeek"


def research(plan: Dict, existing: List[str], similar, n: int = 12) -> Dict:
    """Run one research. Returns {summary, themes, ideas, dropped, pages, who}. Raises RuntimeError with a message the page can show."""
    from app.services import research_service as rs
    text, sources, who = _ask(plan, existing, n)
    known = {rs.clean_url(u) for u in sources}
    pages = len(known)
    if who == "Gemini":                        # Gemini names its pages through redirects and may cite a sibling page of the same site: the site must be one it really used
        known |= {"host:" + rs.clean_url(u).split("/")[0].split("?")[0] for u in sources}
    out = clean(_json(text), known, existing, similar)
    if not out["ideas"]:
        raise RuntimeError("The AI found no idea backed by a page it really opened" + (f" ({out['dropped']} were thrown away)" if out["dropped"] else "") + ". Try again, or write your own topics.")
    out["pages"], out["who"] = pages, who
    return out

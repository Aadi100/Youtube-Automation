"""Fill in the "Add a category" form from a name (a video game or any other topic): the AI searches the web for what is current and popular for that game and suggests the thumbnail label,
the exact Twitch categories, the YouTube searches and the hashtags. Nothing it says is trusted: every field is cleaned in code, and the Twitch category names
are checked against Twitch itself when the Twitch keys are saved.

The AI that does the research is the one chosen for the research page (AI -> AI keys -> "AI for clipping research"), or the next one that is ready.
"""
import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

SYSTEM = (
    "You set up a category for a YouTube channel that clips videos and live streams. A category is either a video game or any other topic (cooking, space, fitness, music, news, ...). "
    "You use web search to find what is CURRENT for it: for a game the latest season, patch, update or release; for a topic the latest news, trends and popular formats; and what viewers are watching and searching for right now, and the hashtags people really use. Only use what the pages say; never invent a name. "
    "Never put streamer names, web addresses or @handles in the searches or hashtags.")


def _request(name: str, types: Optional[List[Dict]] = None) -> str:
    names = " | ".join(t["name"] for t in (types or [{"name": "Video game"}, {"name": "Any other topic"}]))
    return (f'Today is {datetime.utcnow().strftime("%Y-%m-%d")}. The category is "{name}": a video game or any other topic. Decide which type it is. Search the web for its latest news, season or update, what is trending around it this month, and, if it is on Twitch, the exact name '
            "of its category on Twitch (as listed on twitch.tv/directory).\nAnswer with ONE JSON object and nothing else:\n"
            '{"type": "exactly one of: ' + names + '", "game": "the official name of the game or topic", "thumb_label": "a short punchy label for thumbnails, ALL CAPS, at most 20 characters (usually the short name)", '
            '"twitch_categories": ["the exact Twitch category name(s), at most 3, only names you saw on Twitch or a reliable page; an empty list when the topic has no Twitch category"], '
            '"youtube_searches": ["4 to 6 different YouTube searches (3 to 8 words each) that find fresh, popular videos of this category: for a game funny moments, best plays, fails and what is new (season, update); for a topic the best, most watched and newest videos"], '
            '"hashtags": ["6 to 10 hashtags without the # sign: the game\'s own tags and the ones that trend with it"], '
            '"trending": "ONE sentence: what is current right now (season, patch, event, news) and what videos are popular"}')


def _json(text: str) -> Dict:
    a, b = (text or "").find("{"), (text or "").rfind("}")
    if a < 0 or b <= a:
        raise RuntimeError("The AI answer could not be understood.")
    try:
        d = json.loads(text[a:b + 1])
    except ValueError:
        raise RuntimeError("The AI answer could not be understood.")
    return d if isinstance(d, dict) else {}


def _line(v, n: int) -> str:
    s = re.sub(r"https?://\S+|www\.\S+|@\w+", "", str(v or ""))
    s = re.sub(r"[\r\n\t]+", " ", s)
    return " ".join(s.split())[:n].strip()


def clean(d: Dict, name: str, types: Optional[List[Dict]] = None) -> Dict:
    """Only what is valid: short strings, no links or handles, no duplicates, sensible counts."""
    d = d if isinstance(d, dict) else {}
    def many(v, count: int, width: int, minlen: int = 3) -> List[str]:
        out: List[str] = []
        for x in (v if isinstance(v, list) else []):
            t = _line(x, width)
            if len(t) >= minlen and t.lower() not in [o.lower() for o in out]:
                out.append(t)
        return out[:count]
    tags: List[str] = []
    for x in (d.get("hashtags") if isinstance(d.get("hashtags"), list) else re.split(r"[,\s]+", str(d.get("hashtags") or ""))):
        t = re.sub(r"[^A-Za-z0-9_]", "", str(x))
        if 2 <= len(t) <= 30 and t.lower() not in [o.lower() for o in tags]:
            tags.append(t)
    label = _line(d.get("thumb_label"), 20).upper() or name.upper()[:20]
    kind = _kind(str(d.get("type") or d.get("kind") or ""), types)
    return {"kind": kind, "game": _line(d.get("game"), 60) or name, "thumb_label": label, "twitch_categories": many(d.get("twitch_categories"), 3, 60, 2),
            "youtube_searches": many(d.get("youtube_searches"), 6, 70, 6), "hashtags": tags[:10], "trending": _line(d.get("trending"), 260)}


def _kind(answer: str, types: Optional[List[Dict]]) -> str:
    """The type id for the AI's answer (a type name, or the old 'game' / 'topic'). Unknown answers are a game, like before types existed."""
    a = answer.strip().lower()
    for t in (types or []):
        if a in (t["name"].lower(), t["id"].lower()):
            return t["id"]
    return "topic" if a in ("topic", "any other topic") else "game"


def check_twitch(cats: List[str], name: str) -> Tuple[List[str], str]:
    """Keep the category names Twitch really has. Returns (names, a note). Without Twitch keys nothing is checked."""
    from app.engine import discovery
    try:
        hdr = discovery._twitch_headers()
    except Exception:
        return cats, "Twitch is not set up, so the category names were not checked."
    good, bad = [], []
    for c in cats or [name]:
        try:
            (good if discovery.twitch_category_id(c, hdr) else bad).append(c)
        except Exception:
            return cats, "Twitch could not be reached, so the category names were not checked."
    if not good and name not in cats:
        try:
            if discovery.twitch_category_id(name, hdr):
                good = [name]
        except Exception:
            pass
    if good:
        return good, "Twitch category checked." + (f" Left out (Twitch has no category with that name): {', '.join(bad)}." if bad else "")
    return cats, f"Twitch has no category named {', '.join(repr(c) for c in (cats or [name]))}. Check the exact spelling on twitch.tv/directory."


def _research(name: str, types: Optional[List[Dict]] = None) -> Tuple[str, str, int]:
    """(answer text, which AI did it, web pages used). Falls back to what the AI knows when no searching AI is ready."""
    from app.engine import claude_util
    from app.engine import web_research as wr
    from app.services import research_service as rs
    info = {p["id"]: p for p in rs.provider_info()}
    order = list(dict.fromkeys([rs.default_provider(), "claude", "gemini", "deepseek"]))
    pick = next((p for p in order if info[p]["ready"]), "")
    user = _request(name, types)
    if pick == "claude":
        text, sources, _ = claude_util.ask_with_search("research", SYSTEM, user, max_searches=5, max_tokens=3000, timeout=180, model_id=info["claude"]["model"])
        return text, "Claude", len(sources)
    if pick == "gemini":
        text, sources, _, _, _ = wr.gemini_search(SYSTEM, user, info["gemini"]["model"], 3000, 180)
        return text, "Gemini", len(sources)
    if pick == "deepseek":
        text, sources, _, _, _ = wr.deepseek_research(SYSTEM, f'Find the latest news, season or update and the trending videos for "{name}" (a video game or any topic) and its exact Twitch category name, if it has one.', user, 6, info["deepseek"]["model"], 3000, 180)
        return text, "DeepSeek", len(sources)
    from app.engine import llm
    return llm.generate("metadata", SYSTEM + "\n\n" + user, json_mode=True, timeout=90), "", 0


def fill(name: str, types: Optional[List[Dict]] = None) -> Dict:
    """The suggestions for one game name. Raises RuntimeError with a message the page can show."""
    name = _line(name, 60)
    if len(name) < 2:
        raise RuntimeError("Type the name of the category first.")
    text, who, pages = _research(name, types)
    out = clean(_json(text), name, types)
    if not out["youtube_searches"] and not out["twitch_categories"]:
        raise RuntimeError("The AI found nothing usable for this name. Check the spelling, or fill the form by hand.")
    from app.engine import subject
    if not subject.get_type(out["kind"])["twitch"] and not out["twitch_categories"]:
        cats, note = [], "This topic is not on Twitch, so only YouTube will be searched."
    else:
        cats, note = check_twitch(out["twitch_categories"], out["game"] if out["game"].lower() == name.lower() else name)
    out["twitch_categories"] = cats
    notes = [note]
    notes.append(f"{who} read {pages} web page{'s' if pages != 1 else ''}." if who and pages else "No web search was available, so this comes from what the AI already knows: please check it." if not who else f"{who} answered.")
    out["notes"] = notes
    out["ai"] = who or "AI"
    return out

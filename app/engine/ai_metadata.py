"""Title, description, tags and thumbnail words for one video. The writing and checking is done by the video-title-writer package
(github.com/Aadi100/video-title-writer); this file only gives it the facts of the video and keeps Clip Studio's own rules around it:
the member's own title (DIY_*), the game's hashtags, the legal note with the contact e-mail, and the AI routing, budget and billing
(the AI call still goes through llm.generate, so the owner's AI choices and the token receipt work as before)."""
import os
from typing import Dict, List, Optional

from video_title_writer import TitleWriter

from app.config import CONTACT_EMAIL


def _disclaimer(game_name: str, kind: str = "game") -> str:
    contact = (f"\nIf you are a featured creator and want a clip removed or credited differently, contact: {CONTACT_EMAIL}"
               if CONTACT_EMAIL else "")
    return (f"Clips are shown with original commentary for commentary/entertainment purposes.\n"
            f"All rights belong to their respective owners ({game_name + ' publisher and ' if kind == 'game' else ''}the featured creators).{contact}")


def _llm(prompt: str, *, system: Optional[str] = None, images=None, json: bool = False, max_tokens=None, temperature=None) -> str:
    """The package's AI call, sent through Clip Studio's own router (owner's AI choices, token budget, usage records)."""
    from app.engine import llm
    return llm.generate("metadata", (system + "\n\n" if system else "") + prompt, json_mode=json, timeout=90)


def _headline_from(title: str) -> str:
    words = [w for w in title.replace("#Shorts", "").split() if w.isalnum()][:3]
    return " ".join(words).upper()[:20]


def generate_seo_metadata(
    video_type: str,  # 'short' or 'compilation'
    topic: str,
    streamers: Optional[List[str]] = None,
    chapters: Optional[List[str]] = None,
    api_key: Optional[str] = None,
    game: Optional[Dict] = None,
    credits: Optional[List[Dict]] = None,
    context: str = "",
    extra_examples: Optional[List[str]] = None,
) -> Dict:
    """Title, description (hook, story, comment question, credits + links), tags and thumbnail text/scene for one video.
    `context` = what really happens in the clip (AI hook + spoken words) so the packaging is specific, never invented."""
    game = game or {}
    gname = game.get("name") or "Videos"
    label = (game.get("thumb_label") or gname).upper()[:20]
    game_tags = [t.lstrip("#") for t in game.get("hashtags", []) if t]
    detail = (context or "").strip()[:900] or topic
    if video_type == "compilation" and chapters:
        detail = (detail + "\nThe clips, in order:\n" + "\n".join(chapters))[:1400]
    own_title = (os.environ.get("DIY_TITLE") or "").strip()                   # the member wrote their own: no AI call, no tokens
    own_about = (os.environ.get("DIY_DESCRIPTION") or "").strip()[:1500]
    have_ai = bool(api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"))
    facts = {"topic": gname, "kind": video_type, "what_happens": own_about or detail, "creator": list(streamers or []) or None, "language": "en",
             "keywords": [gname], "hashtags": game_tags, "chapters": list(chapters or []), "disclaimer": _disclaimer(gname, game.get("kind") or "game"),
             "call_to_action": f"Subscribe for daily {gname} moments, new videos every day!"}
    writer = TitleWriter(_llm if (have_ai and not own_title) else None, examples=list(extra_examples or []))
    r = writer.package(facts, credits=credits or [], thumbnail=True)
    for note in r.notes:
        print(f"[AI Metadata] {note}", flush=True)
    title, tags, headline = r.title, list(r.tags), r.thumb_headline
    if own_title:
        title = own_title[:90]
        own_tags = [t.strip().lstrip("#") for t in (os.environ.get("DIY_TAGS") or "").split(",") if t.strip()][:30]
        tags = own_tags or tags
        headline = (os.environ.get("DIY_THUMB_TEXT") or _headline_from(own_title)).upper()[:20]
    seen = {t.replace(" ", "").lower() for t in tags}
    for t in reversed(game_tags):                                              # the game's own hashtags always come first
        if t.replace(" ", "").lower() not in seen:
            tags.insert(0, t)
    return {
        "title": (title or f"This {gname} moment went completely wrong")[:100],
        "description": r.description,
        "tags": tags,
        "thumb_headline": (headline or ("UNREAL MOMENT!" if video_type == "short" else "CAN'T BELIEVE THIS!")).upper()[:24],
        "thumb_scene": r.thumb_scene or "",
        "thumb_subtext": label,
        "privacy_status": "unlisted",  # always upload unlisted first to check Content ID
    }

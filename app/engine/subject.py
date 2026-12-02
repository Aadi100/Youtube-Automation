"""What a category is about, in words an AI prompt can use. A category has a **type**: the built-in *Video game* or *Any other topic*, or a type the person added
(cooking, news, fitness ...) with its own wording.

Prompts and picture prompts ask this module, so a topic is never called a game and a game keeps its game-specific wording (its look, vehicles, characters).
The type id is stored on the category (`kind`); older categories have none and count as games. A type says how the AI should name its categories
(`ai_about`) and how the pictures should look (`ai_art`); `{name}` in either is replaced by the category.
"""
import re
from typing import Dict, List, Optional

BUILTIN: Dict[str, Dict] = {
    "game": {"id": "game", "name": "Video game", "ai_about": "the video game {name}", "ai_art": "in the style of the video game {name}", "twitch": True, "builtin": True},
    "topic": {"id": "topic", "name": "Any other topic", "ai_about": "{name}", "ai_art": "about {name}, in a vivid cinematic photographic style", "twitch": False, "builtin": True},
}
DEFAULT_ABOUT = "{name} ({type} content)"
DEFAULT_ART = "about {name}, in a vivid cinematic photographic style"


def _fill(tpl: str, name: str, type_name: str = "") -> str:
    return str(tpl).replace("{name}", name).replace("{type}", type_name)


def get_type(tid: Optional[str]) -> Dict:
    """The type with this id (a built-in or one a person added). An unknown or missing id is a game, like before types existed."""
    if tid in BUILTIN:
        return BUILTIN[tid]
    if tid:
        try:
            from app.models import CategoryType
            d = CategoryType.objects(id=str(tid)).first()
            if d:
                return {"id": str(d.id), "name": d.name or "Topic", "ai_about": d.ai_about or DEFAULT_ABOUT, "ai_art": d.ai_art or DEFAULT_ART, "twitch": bool(d.twitch), "builtin": False}
        except Exception:
            pass
    return BUILTIN["game"]


def types_for(uid: Optional[str]) -> List[Dict]:
    """The built-in types, then the ones this person added."""
    out = [dict(t) for t in BUILTIN.values()]
    try:
        from app.models import CategoryType
        for d in CategoryType.objects(user_id=str(uid)).order_by("created_at") if uid else []:
            out.append({"id": str(d.id), "name": d.name, "ai_about": d.ai_about or DEFAULT_ABOUT, "ai_art": d.ai_art or DEFAULT_ART, "twitch": bool(d.twitch), "builtin": False})
    except Exception:
        pass
    return out


def type_exists(tid: str, uid: Optional[str]) -> bool:
    return tid in BUILTIN or any(t["id"] == tid for t in types_for(uid))


def kind_of(name: str, kind: Optional[str] = None) -> str:
    """The type id of a category name ('game' for an empty name or an older category with no type)."""
    if kind:
        return kind
    if not name:
        return "game"
    try:
        from app.models import Game, scope
        g = Game.objects(name=name, **scope(None)).first() or Game.objects(name=name).first()
        k = getattr(g, "kind", None) if g else None
        return k or "game"
    except Exception:
        return "game"


def about(name: str, kind: Optional[str] = None) -> str:
    """'the video game Fortnite', 'cooking', or whatever the type says."""
    t = get_type(kind_of(name, kind))
    return _fill(t["ai_about"], str(name or "this topic"), t["name"])


def noun(name: str, kind: Optional[str] = None) -> str:
    return get_type(kind_of(name, kind))["name"]


def art_style(name: str, kind: Optional[str] = None, cleaned: Optional[str] = None) -> str:
    """The picture-prompt part: 'in the style of the video game X' or the type's own style."""
    n = re.sub(r"\s+", " ", (cleaned if cleaned is not None else name) or "").strip() or "video game"
    t = get_type(kind_of(name, kind))
    return _fill(t["ai_art"], n, t["name"])
